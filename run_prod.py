#!/usr/bin/env python3
"""
Production server runner with automated database setup.
"""

import os
import sys
import signal
import subprocess
import asyncio
from pathlib import Path

# Add the app directory to the Python path
sys.path.append(str(Path(__file__).parent))

from app.core.config import settings
from app.core.logging import logger

def signal_handler(signum, frame):
    """Handle shutdown signals gracefully."""
    logger.info("Received shutdown signal, stopping server...")
    sys.exit(0)

async def setup_database():
    """Automatically setup database if needed."""
    try:
        logger.info("🚀 Starting automated database setup...")
        
        # Call the dedicated setup script
        result = subprocess.run(
            ["python", "scripts/setup_database.py"],
            cwd=Path(__file__).parent,
            capture_output=True,
            text=True
        )
        
        if result.returncode != 0:
            logger.error(f"Database setup failed: {result.stderr}")
            raise Exception(f"Database setup failed: {result.stderr}")
        else:
            logger.info("✅ Database setup completed successfully!")
            
        # Skip migrations on production startup - they should only run once during initial setup
        logger.info("🚀 Production mode: Skipping migrations on startup")
        logger.info("ℹ️ Migrations should be run manually during initial deployment setup")
        
    except Exception as e:
        logger.error(f"Database setup failed: {e}")
        raise

def main():
    """Main production server function."""
    try:
        # Setup signal handlers
        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)
        
        logger.info("🚀 Starting Slack Clone Production Server...")
        logger.info("Configuration loaded", 
                   database_configured=bool(settings.DATABASE_URL),
                   clerk_configured=bool(settings.CLERK_SECRET_KEY),
                   redis_configured=bool(settings.REDIS_URL),
                   log_level=settings.LOG_LEVEL)
        
        # Prisma client is already generated during Docker build
        logger.info("Prisma client already generated during build")
        
        # Ensure Prisma client is available (fallback)
        try:
            from prisma import Prisma
            prisma_client = Prisma()
            logger.info("Prisma client imported successfully")
        except Exception as e:
            logger.error(f"Prisma client import failed: {e}")
            # Try to regenerate as fallback
            logger.info("Attempting to regenerate Prisma client...")
            import subprocess
            result = subprocess.run(
                ["python", "-m", "prisma", "generate"],
                capture_output=True,
                text=True
            )
            if result.returncode != 0:
                logger.error(f"Prisma generate fallback failed: {result.stderr}")
            else:
                logger.info("Prisma client regenerated successfully!")
        
        # Setup default workspace and system data (non-critical)
        logger.info("Setting up default workspace and system data...")
        try:
            import subprocess
            result = subprocess.run(
                ["python", "scripts/create_workspace_1_and_merge_users.py"],
                capture_output=True,
                text=True
            )
            if result.returncode != 0:
                logger.warning(f"Workspace setup failed (non-critical): {result.stderr}")
            else:
                logger.info("Default workspace setup completed successfully")
        except Exception as e:
            logger.warning(f"Failed to setup default workspace (non-critical): {e}")
            # Don't fail the deployment for this - workspace can be created later
            logger.info("Continuing deployment without default workspace setup")
        
        # Skip automatic migrations in production - they should be run manually during initial setup
        logger.info("🚀 Production mode: Skipping automatic migrations")
        logger.info("ℹ️ To run migrations manually, use: python scripts/migrate_new_features.py")
        
        import uvicorn
        
        # Run with production-specific settings
        from app.core.websocket_config import get_websocket_config
        ws_config = get_websocket_config()
        uvicorn_config = ws_config.get_uvicorn_config()
        
        # Override for production
        uvicorn_config.update({
            "reload": False,  # Never reload in production
            "log_level": "error",  # Only log errors
            "access_log": False,  # No access logs in production
            "server_header": False,  # Hide server header for security
            "date_header": False,  # Hide date header for security
            "loop": "asyncio",
            # Production optimizations
            "workers": 1,  # Single worker for now, can be increased with proper setup
            "limit_concurrency": 1000,
            "limit_max_requests": 1000,
            "timeout_keep_alive": 5,
        })
        
        # Final startup health check
        logger.info("🔍 Performing final startup health check...")
        try:
            # Test database connection (synchronous check)
            import asyncio
            from app.core.database import health_check
            
            # Run async health check in sync context
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                db_healthy = loop.run_until_complete(health_check())
            finally:
                loop.close()
                
            if not db_healthy:
                logger.error("❌ Database health check failed")
                raise Exception("Database connection failed")
            logger.info("✅ Database health check passed")
            
            # Test Clerk configuration
            if not settings.CLERK_SECRET_KEY or not settings.CLERK_PUBLISHABLE_KEY:
                logger.error("❌ Clerk configuration missing")
                raise Exception("Clerk configuration incomplete")
            logger.info("✅ Clerk configuration verified")
            
            logger.info("🚀 All startup checks passed - starting server")
        except Exception as health_error:
            logger.error(f"❌ Startup health check failed: {health_error}")
            raise

        uvicorn.run(**uvicorn_config)
        
    except KeyboardInterrupt:
        logger.info("Production server stopped by user")
        sys.exit(0)
    except Exception as e:
        logger.error(f"Production server crashed: {e}", exc_info=True)
        # In production, we want to exit on crash, not restart
        sys.exit(1)

if __name__ == "__main__":
    main()