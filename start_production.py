#!/usr/bin/env python3
"""
Production startup script for Slack Clone Backend with WebSocket support.
Handles both HTTP/WS and HTTPS/WSS configurations.
"""

import os
import sys
import uvicorn
from pathlib import Path

# Add the app directory to Python path
sys.path.insert(0, str(Path(__file__).parent))

from app.core.config import settings
from app.core.websocket_config import get_websocket_config
from app.core.logging import logger


def main():
    """Main production startup function."""
    try:
        # Load configuration
        logger.info("Starting Slack Clone Backend in production mode")
        logger.info(f"Environment: {settings.ENVIRONMENT}")
        logger.info(f"Debug mode: {settings.DEBUG}")
        
        # Get WebSocket configuration
        ws_config = get_websocket_config()
        uvicorn_config = ws_config.get_uvicorn_config()
        
        # Production-specific overrides
        uvicorn_config.update({
            "reload": False,  # Never reload in production
            "access_log": True,
            "use_colors": False,  # Disable colors in production logs
            "log_config": {
                "version": 1,
                "disable_existing_loggers": False,
                "formatters": {
                    "default": {
                        "format": "[%(asctime)s] %(levelname)s in %(module)s: %(message)s",
                    },
                },
                "handlers": {
                    "default": {
                        "formatter": "default",
                        "class": "logging.StreamHandler",
                        "stream": "ext://sys.stdout",
                    },
                },
                "root": {
                    "level": settings.LOG_LEVEL,
                    "handlers": ["default"],
                },
            }
        })
        
        # Log configuration
        logger.info("Uvicorn configuration:")
        for key, value in uvicorn_config.items():
            if key not in ["ssl_context"]:  # Don't log SSL context
                logger.info(f"  {key}: {value}")
        
        # Start the server
        logger.info("Starting Uvicorn server...")
        uvicorn.run(**uvicorn_config)
        
    except Exception as e:
        logger.error(f"Failed to start production server: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
