"""
Database configuration using Prisma ORM.
"""

from typing import Optional
from fastapi import HTTPException
from prisma import Prisma
from prisma.errors import PrismaError
import structlog

logger = structlog.get_logger(__name__)

# Global Prisma client instance with connection pooling
prisma_client: Prisma | None = None
connection_pool_size = 5  # Reduced for Render limits
active_connections = 0
max_connection_retries = 3

async def get_prisma() -> Prisma:
    """Get Prisma client instance from the persistent connection pool."""
    global prisma_client, active_connections
    
    if prisma_client is None:
        logger.info("🔌 Initializing database connection", 
                   max_retries=max_connection_retries,
                   pool_size=connection_pool_size)
        
        for attempt in range(max_connection_retries):
            try:
                # Initialize with connection pooling configuration
                prisma_client = Prisma()
                await prisma_client.connect()
                active_connections = 1
                
                # Test database connection with a simple query
                user_count = await prisma_client.user.count()
                logger.info("✅ Database connection pool initialized", 
                           pool_size=connection_pool_size,
                           total_users=user_count)
                break
            except Exception as e:
                logger.error(f"❌ Failed to connect to database (attempt {attempt + 1}/{max_connection_retries})", 
                           error_type=type(e).__name__,
                           error_message=str(e))
                if attempt == max_connection_retries - 1:
                    prisma_client = None
                    raise
                # Wait before retry
                import asyncio
                await asyncio.sleep(1)
    else:
        logger.debug("♻️ Reusing existing database connection", 
                    active_connections=active_connections)
    
    return prisma_client

async def initialize_database():
    """Initialize the database connection pool at startup."""
    global prisma_client
    if prisma_client is None:
        try:
            prisma_client = Prisma()
            await prisma_client.connect()
            # Database connection pool initialized
        except Exception as e:
            logger.error(f"Failed to initialize database connection pool: {e}")
            raise
    return prisma_client

async def disconnect_prisma():
    """Disconnect Prisma client."""
    global prisma_client
    if prisma_client is not None:
        await prisma_client.disconnect()
        prisma_client = None
        logger.info("Disconnected from database")

async def get_db() -> Prisma:
    """Dependency to get database session from the persistent connection pool."""
    try:
        db = await get_prisma()
        return db
    except PrismaError as e:
        logger.error("Database error in get_db dependency", error=str(e), exc_info=True)
        raise HTTPException(
            status_code=500,
            detail={
                "detail": "Database connection failed",
                "error_code": "DATABASE_CONNECTION_ERROR",
                "hint": "Unable to connect to the database. Please try again later."
            }
        )
    except Exception as e:
        logger.error("Unexpected database error in get_db dependency", error=str(e), exc_info=True)
        raise HTTPException(
            status_code=500,
            detail={
                "detail": "Database connection failed",
                "error_code": "DATABASE_CONNECTION_ERROR",
                "hint": "An unexpected database error occurred. Please try again later."
            }
        )

async def health_check() -> bool:
    """Check database connection health (optimized to reduce overhead)."""
    try:
        db = await get_prisma()
        # Use a lightweight query instead of user.find_first()
        # This reduces database load during health checks
        await db.execute_raw("SELECT 1")
        return True
    except Exception as e:
        logger.error("Database health check failed", error=str(e))
        return False

def get_connection_stats() -> dict:
    """Get connection pool statistics."""
    return {
        "active_connections": active_connections,
        "pool_size": connection_pool_size,
        "pool_utilization": f"{(active_connections / connection_pool_size) * 100:.1f}%" if connection_pool_size > 0 else "0%"
    }