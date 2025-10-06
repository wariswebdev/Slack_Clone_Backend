"""
Configuration management with environment validation.
"""
import os
from typing import Optional, List
from pydantic import validator
from pydantic_settings import BaseSettings
import structlog

logger = structlog.get_logger(__name__)

class Settings(BaseSettings):
    """Application settings with validation."""
    
    # Database
    DATABASE_URL: str
    DATABASE_URL_DIRECT: Optional[str] = None
    
    # Clerk Authentication
    CLERK_SECRET_KEY: str
    CLERK_PUBLISHABLE_KEY: str
    CLERK_JWKS_URL: str
    CLERK_WEBHOOK_SECRET: Optional[str] = None
    
    # Redis
    REDIS_URL: str
    
    # AWS S3
    AWS_ACCESS_KEY_ID: Optional[str] = None
    AWS_SECRET_ACCESS_KEY: Optional[str] = None
    AWS_REGION: str = "us-east-1"
    S3_BUCKET_NAME: Optional[str] = None
    
    # CORS and Security
    ALLOWED_ORIGINS: str
    ALLOWED_HOSTS: str
    
    # WebSocket
    WEBSOCKET_URL: str
    WEBSOCKET_HEARTBEAT_INTERVAL: int = 30  # seconds
    
    # Logging
    LOG_LEVEL: str = "INFO"
    
    # Security
    SECRET_KEY: str
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    
    # Rate Limiting
    RATE_LIMIT_REQUESTS: int = 100
    RATE_LIMIT_WINDOW: int = 60  # seconds
    
    # Additional fields from .env
    DEBUG: bool = False
    ENVIRONMENT: str = "development"
    FRONTEND_URL: str
    BACKEND_URL: str
    
    @validator('DATABASE_URL')
    def validate_database_url(cls, v):
        if not v:
            raise ValueError('DATABASE_URL is required')
        if not v.startswith(('postgresql://', 'postgres://')):
            raise ValueError('DATABASE_URL must be a PostgreSQL connection string')
        return v
    
    @validator('CLERK_SECRET_KEY')
    def validate_clerk_secret_key(cls, v):
        if not v:
            raise ValueError('CLERK_SECRET_KEY is required')
        if not v.startswith('sk_'):
            raise ValueError('CLERK_SECRET_KEY must start with "sk_"')
        return v
    
    @validator('CLERK_PUBLISHABLE_KEY')
    def validate_clerk_publishable_key(cls, v):
        if not v:
            raise ValueError('CLERK_PUBLISHABLE_KEY is required')
        if not v.startswith('pk_'):
            raise ValueError('CLERK_PUBLISHABLE_KEY must start with "pk_"')
        return v
    
    @validator('CLERK_JWKS_URL')
    def validate_clerk_jwks_url(cls, v):
        if not v:
            raise ValueError('CLERK_JWKS_URL is required')
        if not v.startswith('https://'):
            raise ValueError('CLERK_JWKS_URL must be a valid HTTPS URL')
        return v
    
    @validator('REDIS_URL')
    def validate_redis_url(cls, v):
        if not v:
            raise ValueError('REDIS_URL is required')
        if not v.startswith(('redis://', 'rediss://')):
            raise ValueError('REDIS_URL must be a valid Redis connection string')
        return v
    
    @validator('ALLOWED_ORIGINS')
    def validate_allowed_origins(cls, v):
        if not v:
            raise ValueError('ALLOWED_ORIGINS is required')
        return v
    
    @validator('WEBSOCKET_URL')
    def validate_websocket_url(cls, v):
        if not v:
            raise ValueError('WEBSOCKET_URL is required')
        if not v.startswith(('ws://', 'wss://')):
            raise ValueError('WEBSOCKET_URL must be a valid WebSocket URL')
        return v
    
@validator('FRONTEND_URL')
def validate_frontend_url(cls, v):
    if not v:
        raise ValueError('FRONTEND_URL is required')
    if not v.startswith(('http://', 'https://')):
        raise ValueError('FRONTEND_URL must be a valid HTTP/HTTPS URL')
    return v

@validator('BACKEND_URL')
def validate_backend_url(cls, v):
    if not v:
        raise ValueError('BACKEND_URL is required')
    if not v.startswith(('http://', 'https://')):
        raise ValueError('BACKEND_URL must be a valid HTTP/HTTPS URL')
    return v

    
    @validator('SECRET_KEY')
    def validate_secret_key(cls, v):
        if not v:
            raise ValueError('SECRET_KEY is required')
        if len(v) < 32:
            raise ValueError('SECRET_KEY must be at least 32 characters long')
        return v
    
    @validator('LOG_LEVEL')
    def validate_log_level(cls, v):
        valid_levels = ['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL']
        if v.upper() not in valid_levels:
            raise ValueError(f'LOG_LEVEL must be one of: {valid_levels}')
        return v.upper()
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = True
        extra = "ignore"  # Ignore extra fields instead of raising errors

def get_settings() -> Settings:
    """Get application settings with validation."""
    try:
        settings = Settings()
        # logger.info("Configuration loaded successfully", 
        #            database_configured=bool(settings.DATABASE_URL),
        #            clerk_configured=bool(settings.CLERK_SECRET_KEY),
        #            redis_configured=bool(settings.REDIS_URL),
        #            s3_configured=bool(settings.AWS_ACCESS_KEY_ID),
        #            log_level=settings.LOG_LEVEL)
        return settings
    except Exception as e:
        logger.error("Configuration validation failed", error=str(e))
        raise

# Global settings instance
settings = get_settings()