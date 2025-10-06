#!/usr/bin/env python3
"""
Development server runner with automatic database setup.
OPTIMIZED VERSION - No redundant calls, 100% automated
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
            logger.warning(f"Database setup warning: {result.stderr}")
        else:
            logger.info("✅ Database setup completed successfully!")
            
        # Additional workspace migration for development
        logger.info("🏢 Running additional workspace migration...")
        from scripts.create_workspace_1_and_merge_users import main as workspace_migration
        await workspace_migration()
        logger.info("✅ Workspace migration completed")
        # New features migration for development
        logger.info("🆕 Running new features migration...")
        from scripts.migrate_new_features import migrate_database as new_features_migration
        await new_features_migration()
        logger.info("✅ New features migration completed")
        # Multiple assignees migration for development
        logger.info("🆕 Running multiple assignees migration...")
        from scripts.migrate_new_features import migrate_multiple_assignees_only as multiple_assignees_migration
        await multiple_assignees_migration()
        logger.info("✅ Multiple assignees migration completed")
            
    except Exception as e:
        logger.warning(f"Database setup warning: {e}")
        # Don't fail the server startup if database setup fails

def main():
    """Run the development server with automatic setup."""
    # Set up signal handlers
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    # Set development mode defaults if not already set
    os.environ.setdefault("ENVIRONMENT", "development")
    os.environ.setdefault("DEBUG", "true")
    os.environ.setdefault("LOG_LEVEL", "INFO")
    
    logger.info("🚀 Starting development server with auto-setup...")
    logger.info(f"Environment: {os.environ.get('ENVIRONMENT', 'unknown')}")
    logger.info(f"Debug mode: {os.environ.get('DEBUG', 'false')}")
    logger.info(f"Log level: {os.environ.get('LOG_LEVEL', 'INFO')}")
    
    try:
        # Run database setup
        logger.info("Running automated database setup...")
        asyncio.run(setup_database())
        
        import uvicorn
        
        # Run with development-specific settings
        from app.core.websocket_config import get_websocket_config
        ws_config = get_websocket_config()
        uvicorn_config = ws_config.get_uvicorn_config()
        
        # Override for development
        uvicorn_config.update({
            "reload": True,
            "log_level": "info",
            "access_log": True,
            "server_header": False,
            "date_header": False,
            "loop": "asyncio",
            # Development-specific reload settings
            "reload_dirs": ["./app"],
            "reload_excludes": [
                "*.pyc", "*.pyo", "__pycache__", 
                "*.log", "logs/*", "venv/*", ".git/*",
                "node_modules/*", "dist/*", "build/*"
            ],
            # Prevent infinite reload loops
            "reload_delay": 0.25,  # Small delay to prevent rapid reloads
        })
        
        uvicorn.run(**uvicorn_config)
        
    except KeyboardInterrupt:
        logger.info("Development server stopped by user")
        sys.exit(0)
    except Exception as e:
        logger.error(f"Development server crashed: {e}", exc_info=True)
        sys.exit(1)

if __name__ == "__main__":
    main()