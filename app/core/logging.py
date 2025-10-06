
"""Structured logging configuration."""

import sys
import logging
from typing import Any, Dict

import structlog
from structlog.stdlib import LoggerFactory

from app.core.config import settings


def configure_logging():
    """Configure structured logging with environment-aware settings."""
    
    # Determine log level based on environment
    log_level = settings.LOG_LEVEL.upper()
    if settings.ENVIRONMENT == "production":
        log_level = "ERROR"  # Only log errors in production
    elif settings.ENVIRONMENT == "development":
        log_level = "INFO"   # More verbose in development
    
    # Configure standard library logging
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=getattr(logging, log_level),
    )
    
    # Configure processors based on environment
    processors = [
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
    ]
    
    # Use different renderers based on environment
    if settings.ENVIRONMENT == "development":
        # Human-readable format for development
        processors.append(structlog.dev.ConsoleRenderer(colors=True))
    else:
        # JSON format for production
        processors.append(structlog.processors.JSONRenderer())
    
    # Configure structlog
    structlog.configure(
        processors=processors,
        context_class=dict,
        logger_factory=LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )


# Configure logging on import
configure_logging()

# Create logger instance
logger = structlog.get_logger()


class AuditLogger:
    """Audit logging for security events."""
    
    def __init__(self):
        self.audit_logger = structlog.get_logger("audit")
    
    def log_auth_event(
        self, 
        event_type: str, 
        user_id: str, 
        ip_address: str, 
        success: bool, 
        details: Dict[str, Any] = None
    ):
        """Log authentication events."""
        self.audit_logger.info(
            "Authentication event",
            event_type=event_type,
            user_id=user_id,
            ip_address=ip_address,
            success=success,
            details=details or {}
        )
    
    def log_permission_event(
        self, 
        event_type: str, 
        user_id: str, 
        resource: str, 
        action: str, 
        success: bool,
        details: Dict[str, Any] = None
    ):
        """Log permission/authorization events."""
        self.audit_logger.info(
            "Permission event",
            event_type=event_type,
            user_id=user_id,
            resource=resource,
            action=action,
            success=success,
            details=details or {}
        )
    
    def log_admin_action(
        self, 
        admin_user_id: str, 
        action: str, 
        target_user_id: str, 
        details: Dict[str, Any] = None
    ):
        """Log admin actions."""
        self.audit_logger.info(
            "Admin action",
            admin_user_id=admin_user_id,
            action=action,
            target_user_id=target_user_id,
            details=details or {}
        )
    
    def log_ticket_event(
        self, 
        event_type: str, 
        ticket_id: str, 
        user_id: str, 
        details: Dict[str, Any] = None
    ):
        """Log ticket lifecycle events."""
        self.audit_logger.info(
            "Ticket event",
            event_type=event_type,
            ticket_id=ticket_id,
            user_id=user_id,
            details=details or {}
        )


# Global audit logger instance
audit_logger = AuditLogger()