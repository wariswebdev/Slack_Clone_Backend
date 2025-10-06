"""
WebSocket configuration for production and development environments.
Supports both HTTP/WS and HTTPS/WSS protocols.
"""

import os
from typing import Optional
from app.core.config import settings
from app.core.logging import logger


class WebSocketConfig:
    """WebSocket configuration manager."""
    
    def __init__(self):
        self.websocket_url = settings.WEBSOCKET_URL
        self.is_secure = self.websocket_url.startswith('wss://')
        # SSL context not needed for Render deployment - handled by reverse proxy
    
    # SSL context setup removed - Render handles SSL termination
    
    def get_uvicorn_config(self) -> dict:
        """Get Uvicorn configuration for WebSocket support."""
        config = {
            "app": "app.main:app",
            "host": "0.0.0.0",
            "port": self._extract_port(),
            "reload": settings.DEBUG,
            "log_level": settings.LOG_LEVEL.lower(),
            "ws": "websockets",  # Use websockets library for better WebSocket support
            "ws_ping_interval": settings.WEBSOCKET_HEARTBEAT_INTERVAL,
            "ws_ping_timeout": settings.WEBSOCKET_HEARTBEAT_INTERVAL * 2,
        }
        
        if self.is_secure:
            config["ssl_keyfile"] = os.getenv("SSL_KEYFILE")
            config["ssl_certfile"] = os.getenv("SSL_CERTFILE")
            config["ssl_ca_certs"] = os.getenv("SSL_CA_CERTS")
            
            # Remove ssl_context as it's not supported by current Uvicorn version
            # SSL will be handled by the reverse proxy (Render) in production
            if not all([config["ssl_keyfile"], config["ssl_certfile"]]):
                # Remove SSL configs if no files provided - Render handles SSL
                config.pop("ssl_keyfile", None)
                config.pop("ssl_certfile", None)
                config.pop("ssl_ca_certs", None)
        
        return config
    
    def _extract_port(self) -> int:
        """Extract port number from WebSocket URL."""
        try:
            if self.is_secure:
                # wss://domain.com:443/ws
                url_parts = self.websocket_url.replace('wss://', '').split('/')[0]
            else:
                # ws://domain.com:8000/ws
                url_parts = self.websocket_url.replace('ws://', '').split('/')[0]
            
            if ':' in url_parts:
                return int(url_parts.split(':')[1])
            else:
                # Use Render's PORT environment variable (automatically provided)
                port = os.getenv('PORT')
                if port:
                    return int(port)
                # Fallback to BACKEND_PORT if PORT not available
                port = os.getenv('BACKEND_PORT')
                if port:
                    return int(port)
                raise ValueError("No port configuration found")
                
        except (ValueError, IndexError):
            # Use Render's PORT environment variable (automatically provided)
            port = os.getenv('PORT')
            if port:
                return int(port)
            # Fallback to BACKEND_PORT if PORT not available
            port = os.getenv('BACKEND_PORT')
            if port:
                return int(port)
            raise ValueError("No port configuration found")
    
    def get_websocket_url_for_frontend(self) -> str:
        """Get WebSocket URL formatted for frontend consumption."""
        # Remove trailing slash and ensure proper format
        base_url = self.websocket_url.rstrip('/')
        
        # If it's localhost and not secure, use the configured port
        if 'localhost' in base_url or '127.0.0.1' in base_url:
            return base_url
        
        # For production, ensure the URL is properly formatted
        return base_url
    
    def is_production(self) -> bool:
        """Check if running in production mode."""
        return settings.ENVIRONMENT.lower() in ['production', 'prod']
    
    def get_cors_origins_for_websocket(self) -> list:
        """Get CORS origins specifically for WebSocket connections."""
        origins = settings.ALLOWED_ORIGINS.split(",")
        websocket_origins = []
        
        for origin in origins:
            origin = origin.strip()
            if origin:
                # Convert HTTP origins to WS and HTTPS origins to WSS
                if origin.startswith('https://'):
                    # Keep HTTPS origins as-is for CORS
                    websocket_origins.append(origin)
                elif origin.startswith('http://'):
                    # Keep HTTP origins as-is for CORS
                    websocket_origins.append(origin)
                else:
                    # Add protocol if missing
                    if self.is_secure:
                        websocket_origins.append(f"https://{origin}")
                    else:
                        websocket_origins.append(f"http://{origin}")
        
        return websocket_origins


# Global WebSocket configuration instance
websocket_config = WebSocketConfig()


def get_websocket_config() -> WebSocketConfig:
    """Get WebSocket configuration instance."""
    return websocket_config
