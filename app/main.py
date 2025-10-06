"""Main FastAPI application with Clerk authentication and Prisma ORM."""

import os
import time
from contextlib import asynccontextmanager
from dotenv import load_dotenv

# Load environment variables first
load_dotenv()

from fastapi import FastAPI, Request, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from prisma import Prisma
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address
import structlog

from app.core.config import settings
from app.core.logging import logger
from app.core.websocket_config import get_websocket_config
from app.services.redis_service import redis_service
from app.core.database import get_prisma, disconnect_prisma, health_check, get_db, initialize_database, get_connection_stats
from app.core.cache import get_cache_stats
from app.core.clerk_auth import get_current_user
from app.core.error_handlers import ERROR_HANDLERS

# Import API routes with debugging
try:
    logger.info("Importing API routes...")
    from app.api.v1 import auth
    logger.info("✓ Auth module imported")
    
    from app.api.v1.tickets import router as tickets_router
    logger.info("✓ Tickets router imported")
    
    from app.api.v1.users import router as users_router
    logger.info("✓ Users router imported")
    
    from app.api.v1.workspaces import router as workspaces_router
    logger.info("✓ Workspaces router imported")
    
    from app.api.v1.channels import router as channels_router
    logger.info("✓ Channels router imported")
    
    from app.api.v1.messages import router as messages_router
    logger.info("✓ Messages router imported")
    
    from app.websocket.chat import router as websocket_router
    logger.info("✓ WebSocket router imported")
    
    from app.api.v1.webhooks import router as webhooks_router
    logger.info("✓ Webhooks router imported")
    
    from app.api.v1.system_bot import router as system_bot_router
    logger.info("✓ System bot router imported")
    
    logger.info("All API routes imported successfully")
except ImportError as e:
    logger.error("Failed to import API routes", error=str(e), error_type=type(e).__name__)
    raise

# Rate limiting
limiter = Limiter(key_func=get_remote_address)

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    # Startup
    logger.info("Starting Slack Clone Backend API with Clerk + Prisma")
    logger.info("Configuration loaded", 
               database_url_configured=bool(settings.DATABASE_URL),
               clerk_secret_configured=bool(settings.CLERK_SECRET_KEY),
               redis_configured=bool(settings.REDIS_URL),
               s3_configured=bool(settings.AWS_ACCESS_KEY_ID),
               log_level=settings.LOG_LEVEL)
    
    # Connect to Redis
    try:
        await redis_service.connect()
        # Connected to Redis
    except Exception as e:
        logger.error(f"Failed to connect to Redis: {e}")
        # Continue without Redis for development
    
    # Initialize database connection pool
    try:
        await initialize_database()
        # Database connection pool initialized
    except Exception as e:
        logger.error(f"Failed to initialize database connection pool: {e}")
        raise
    
    yield
    
    # Shutdown
    logger.info("Shutting down Slack Clone Backend API")
    
    # Disconnect from Redis
    try:
        await redis_service.disconnect()
        logger.info("Disconnected from Redis")
    except Exception as e:
        logger.error(f"Error disconnecting from Redis: {e}")
    
    # Disconnect from database
    try:
        await disconnect_prisma()
        logger.info("Disconnected from database")
    except Exception as e:
        logger.error(f"Error disconnecting from database: {e}")

# Create FastAPI app
app = FastAPI(
    title="Slack Clone API",
    description="A modern Slack clone with Clerk authentication and Prisma ORM",
    version="2.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc"
)

# Add error handlers for consistent error responses
for exception_type, handler in ERROR_HANDLERS.items():
    app.add_exception_handler(exception_type, handler)

# Add rate limiting
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# CORS middleware - strict settings for credentials support
allowed_origins = settings.ALLOWED_ORIGINS.split(",")
# Clean up origins (remove whitespace and filter empty strings)
allowed_origins = [origin.strip() for origin in allowed_origins if origin.strip()]

# Get WebSocket configuration
websocket_config = get_websocket_config()

# Log CORS configuration for debugging
logger.info(f"CORS allowed origins: {allowed_origins}")
logger.info(f"WebSocket URL: {websocket_config.get_websocket_url_for_frontend()}")
logger.info(f"WebSocket secure: {websocket_config.is_secure}")

# Trusted host middleware - MUST be added BEFORE CORS middleware
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=settings.ALLOWED_HOSTS.split(",")
)

# CORS middleware - MUST be added AFTER TrustedHostMiddleware
# Simplified CORS configuration for better compatibility
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,  # Specific origins only, no wildcard
    allow_credentials=True,  # Required for Clerk cookies
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],  # Allow all headers for maximum compatibility
    expose_headers=["*"],  # Expose all headers to frontend
)


# Universal proxy middleware for both Nginx and Cloudflare tunnel
@app.middleware("http")
async def universal_proxy_middleware(request: Request, call_next):
    """Handle protocol detection for both Nginx and Cloudflare tunnel."""
    # Detect proxy type and handle protocol accordingly
    cf_visitor = request.headers.get("CF-Visitor")
    forwarded_proto = request.headers.get("X-Forwarded-Proto")
    x_forwarded_for = request.headers.get("X-Forwarded-For")
    x_real_ip = request.headers.get("X-Real-IP")
    
    # Determine if request is coming through HTTPS proxy
    is_https_request = False
    
    # Check Cloudflare tunnel headers
    if cf_visitor and '"scheme":"https"' in cf_visitor:
        is_https_request = True
        logger.debug("Detected Cloudflare tunnel HTTPS request via CF-Visitor header")
    
    # Check standard reverse proxy headers (Nginx, etc.)
    elif forwarded_proto == "https":
        is_https_request = True
        logger.debug("Detected HTTPS request via X-Forwarded-Proto header")
    
    # Check if we have proxy headers indicating external proxy
    elif x_forwarded_for or x_real_ip:
        # If we have proxy headers but no explicit protocol, assume HTTPS for production
        if settings.ENVIRONMENT == "production":
            is_https_request = True
            logger.debug("Detected proxy request in production, assuming HTTPS")
    
    # Update request scope to use HTTPS
    if is_https_request:
        # Update the scope directly to ensure FastAPI uses HTTPS for redirects
        request.scope["scheme"] = "https"
        
        # Also update the URL for consistency
        if request.url.scheme == "http":
            # Reconstruct URL with HTTPS
            from starlette.datastructures import URL
            new_url = URL(
                scheme="https",
                netloc=request.url.netloc,
                path=request.url.path,
                query=request.url.query,
                fragment=request.url.fragment
            )
            request._url = new_url
            logger.debug(f"Updated request URL to HTTPS: {new_url}")
    
    # Add debug logging for troubleshooting
    if settings.DEBUG:
        logger.debug(f"Proxy headers - CF-Visitor: {cf_visitor}, X-Forwarded-Proto: {forwarded_proto}, X-Forwarded-For: {x_forwarded_for}, X-Real-IP: {x_real_ip}")
        logger.debug(f"Request URL: {request.url}, Scheme: {request.url.scheme}")
    
    response = await call_next(request)
    return response

# Request logging middleware
@app.middleware("http")
async def log_requests(request: Request, call_next):
    """Log all requests with enhanced debugging."""
    start_time = time.time()
    request_id = f"req_{int(time.time() * 1000)}"
    
    # Log request (minimal in production)
    if settings.DEBUG:
        logger.info(
            "Request started",
            request_id=request_id,
            method=request.method,
            url=str(request.url),
            path=request.url.path,
            query_params=dict(request.query_params),
            client_ip=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent"),
            authorization=bool(request.headers.get("authorization")),
            content_type=request.headers.get("content-type"),
            content_length=request.headers.get("content-length")
        )
    
    # Process request
    try:
        response = await call_next(request)
        
        # Add CORS headers for WebSocket upgrade requests
        if request.headers.get("upgrade") == "websocket":
            origin = request.headers.get("origin")
            if origin and origin in allowed_origins:
                response.headers["Access-Control-Allow-Origin"] = origin
                response.headers["Access-Control-Allow-Credentials"] = "true"
                response.headers["Access-Control-Allow-Headers"] = "Authorization, Content-Type, Accept, X-Requested-With"
                # Add WebSocket-specific headers
                response.headers["Upgrade"] = "websocket"
                response.headers["Connection"] = "Upgrade"
        
        # Log response (minimal in production)
        process_time = time.time() - start_time
        if settings.DEBUG:
            logger.info(
                "Request completed",
                request_id=request_id,
                method=request.method,
                url=str(request.url),
                status_code=response.status_code,
                process_time=round(process_time, 3),
                response_size=response.headers.get("content-length", "unknown")
            )
        
        return response
        
    except Exception as e:
        process_time = time.time() - start_time
        logger.error(
            "Request failed",
            request_id=request_id,
            method=request.method,
            url=str(request.url),
            error=str(e),
            error_type=type(e).__name__,
            process_time=round(process_time, 3)
        )
        raise


# Health check endpoint
@app.get("/health")
async def health_check_endpoint():
    """Smart health check endpoint - only checks when needed."""
    from app.websocket.connection_manager import connection_manager
    
    # Check if there are active connections
    active_connections = connection_manager.get_total_connections()
    
    # Only perform database health check if there are active connections
    if active_connections > 0:
        db_healthy = await health_check()
    else:
        # No active connections, assume healthy to reduce overhead
        db_healthy = True
    
    return {
        "status": "healthy" if db_healthy else "unhealthy",
        "database": "connected" if db_healthy else "disconnected",
        "active_connections": active_connections,
        "connection_pool": get_connection_stats(),
        "cache": get_cache_stats(),
        "websocket": {
            "url": websocket_config.get_websocket_url_for_frontend(),
            "secure": websocket_config.is_secure,
            "protocol": "wss" if websocket_config.is_secure else "ws"
        },
        "version": "2.0.0",
        "auth": "clerk"
    }

# WebSocket health check endpoint
@app.get("/health/websocket")
async def websocket_health_check():
    """WebSocket-specific health check endpoint."""
    return {
        "websocket_url": websocket_config.get_websocket_url_for_frontend(),
        "secure": websocket_config.is_secure,
        "protocol": "wss" if websocket_config.is_secure else "ws",
        "cors_origins": websocket_config.get_cors_origins_for_websocket(),
        "production_mode": websocket_config.is_production()
    }

# Test endpoints for development
@app.get("/test-auth")
async def test_auth(current_user: dict = Depends(get_current_user), db: Prisma = Depends(get_db)):
    """Test Clerk authentication."""
    return {
        "message": "Authentication successful",
        "user": {
            "clerk_id": current_user["clerk_id"],
            "user_id": current_user["user_id"],
            "email": current_user["email"],
            "full_name": current_user["full_name"]
        }
    }

@app.get("/test-workspaces")
async def test_workspaces(db: Prisma = Depends(get_db)):
    """Test workspaces without authentication."""
    try:
        workspaces = await db.workspace.find_many()
        return {
            "message": "Workspaces retrieved successfully",
            "workspaces": [
                {
                    "id": ws.id,
                    "name": ws.name,
                    "slug": ws.slug
                } for ws in workspaces
            ]
        }
    except Exception as e:
        return {"error": str(e)}

@app.get("/test-channels")
async def test_channels(workspace_id: str = "cmfm6kyvq00029nou6x2kna3s", db: Prisma = Depends(get_db)):
    """Test channels without authentication."""
    try:
        channels = await db.channel.find_many(where={"workspaceId": workspace_id})
        return {
            "message": "Channels retrieved successfully",
            "channels": [
                {
                    "id": ch.id,
                    "name": ch.name,
                    "description": ch.description,
                    "workspaceId": ch.workspaceId
                } for ch in channels
            ]
        }
    except Exception as e:
        return {"error": str(e)}

@app.get("/test-cors")
async def test_cors():
    """Test CORS configuration."""
    return {
        "message": "CORS is working",
        "allowed_origins": allowed_origins,
        "credentials_enabled": True
    }

# Include API routes
app.include_router(auth.router, prefix="/api/v1/auth", tags=["Authentication"])
app.include_router(tickets_router, prefix="/api/v1/tickets", tags=["Tickets"])
app.include_router(users_router, prefix="/api/v1/users", tags=["Users"])
app.include_router(workspaces_router, prefix="/api/v1/workspaces", tags=["Workspaces"])
app.include_router(channels_router, prefix="/api/v1/channels", tags=["Channels"])
app.include_router(messages_router, prefix="/api/v1/messages", tags=["Messages"])

# WebSocket endpoint with Clerk authentication
app.include_router(websocket_router, prefix="/ws", tags=["WebSocket"])
app.include_router(webhooks_router, prefix="/api/v1/webhooks", tags=["Webhooks"])
app.include_router(system_bot_router, prefix="/api/v1/system-bot", tags=["System Bot"])

# Include additional API routes with debugging
try:
    logger.info("Importing additional API routes...")
    from app.api.v1 import admin, threads, mentions, reactions, uploads, notifications
    logger.info("✓ Additional modules imported")
    
    app.include_router(admin.router, prefix="/api/v1/admin", tags=["Admin"])
    logger.info("✓ Admin router included")
    
    app.include_router(threads.router, prefix="/api/v1/threads", tags=["Threads"])
    logger.info("✓ Threads router included")
    
    app.include_router(mentions.router, prefix="/api/v1/mentions", tags=["Mentions"])
    logger.info("✓ Mentions router included")
    
    app.include_router(reactions.router, prefix="/api/v1", tags=["Reactions"])
    logger.info("✓ Reactions router included")
    
    app.include_router(uploads.router, prefix="/api/v1/uploads", tags=["Uploads"])
    logger.info("✓ Uploads router included")
    
    app.include_router(notifications.router, prefix="/api/v1/notifications", tags=["Notifications"])
    logger.info("✓ Notifications router included")
    
    # Users router already included above
    logger.info("✓ Users router already included")
    
    logger.info("All additional API routes included successfully")
except ImportError as e:
    logger.error("Failed to import additional API routes", error=str(e), error_type=type(e).__name__)
    raise

if __name__ == "__main__":
    import uvicorn
    
    # Get WebSocket configuration
    ws_config = get_websocket_config()
    uvicorn_config = ws_config.get_uvicorn_config()
    
    # Port is already configured from environment variables via websocket_config
    
    logger.info(f"Starting server with configuration: {uvicorn_config}")
    
    uvicorn.run(**uvicorn_config)