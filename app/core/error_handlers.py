"""
Centralized error handling middleware and utilities for consistent API responses.
"""

import traceback
from typing import Dict, Any, Optional
from fastapi import Request, HTTPException, status
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from prisma.errors import PrismaError
from pydantic import ValidationError
import structlog

logger = structlog.get_logger(__name__)

class APIError(Exception):
    """Custom API error with structured response format."""
    
    def __init__(
        self, 
        message: str, 
        error_code: str = "API_ERROR",
        status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR,
        hint: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        self.message = message
        self.error_code = error_code
        self.status_code = status_code
        self.hint = hint
        self.details = details or {}
        super().__init__(message)

def create_error_response(
    message: str,
    error_code: str = "API_ERROR",
    status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR,
    hint: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None
) -> JSONResponse:
    """Create a consistent error response format."""
    
    error_data = {
        "error": message,
        "error_code": error_code,
        "data": None,
        "success": False
    }
    
    if hint:
        error_data["hint"] = hint
    
    if details:
        error_data["details"] = details
    
    # Only log actual errors, not success responses
    
    return JSONResponse(
        status_code=status_code,
        content=error_data
    )

def create_success_response(
    data: Any,
    message: Optional[str] = None
) -> Dict[str, Any]:
    """Create a consistent success response format."""
    
    response = {
        "data": data,
        "success": True
    }
    
    if message:
        response["message"] = message
    
    return response

async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    """Handle HTTP exceptions with consistent format."""
    
    # Extract error details from HTTPException
    if isinstance(exc.detail, dict):
        error_code = exc.detail.get("error_code", "HTTP_ERROR")
        hint = exc.detail.get("hint")
        details = {k: v for k, v in exc.detail.items() if k not in ["error_code", "hint"]}
        message = exc.detail.get("detail", str(exc.detail))
    else:
        error_code = "HTTP_ERROR"
        hint = None
        details = {}
        message = str(exc.detail)
    
    return create_error_response(
        message=message,
        error_code=error_code,
        status_code=exc.status_code,
        hint=hint,
        details=details
    )

async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Handle request validation errors."""
    
    error_details = []
    for error in exc.errors():
        field = " -> ".join(str(loc) for loc in error["loc"])
        error_details.append(f"{field}: {error['msg']}")
    
    return create_error_response(
        message="Request validation failed",
        error_code="VALIDATION_ERROR",
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        hint="Check the request format and required fields",
        details={"validation_errors": error_details}
    )

async def prisma_exception_handler(request: Request, exc: PrismaError) -> JSONResponse:
    """Handle Prisma database errors."""
    
    error_message = str(exc).lower()
    
    if "connection" in error_message or "timeout" in error_message:
        return create_error_response(
            message="Database connection failed",
            error_code="DATABASE_CONNECTION_ERROR",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            hint="Database is temporarily unavailable. Please try again later.",
            details={"original_error": str(exc)}
        )
    elif "foreign key constraint" in error_message:
        return create_error_response(
            message="Invalid reference in request",
            error_code="INVALID_REFERENCE",
            status_code=status.HTTP_400_BAD_REQUEST,
            hint="One or more referenced entities do not exist.",
            details={"original_error": str(exc)}
        )
    elif "unique constraint" in error_message:
        return create_error_response(
            message="Duplicate entry",
            error_code="DUPLICATE_ENTRY",
            status_code=status.HTTP_409_CONFLICT,
            hint="A record with this information already exists.",
            details={"original_error": str(exc)}
        )
    else:
        return create_error_response(
            message="Database operation failed",
            error_code="DATABASE_ERROR",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            hint="An unexpected database error occurred. Please try again.",
            details={"original_error": str(exc)}
        )

async def general_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Handle general exceptions with consistent format."""
    
    # Log the full traceback for debugging
    logger.error(
        "Unhandled exception",
        error=str(exc),
        error_type=type(exc).__name__,
        traceback=traceback.format_exc(),
        path=request.url.path,
        method=request.method
    )
    
    return create_error_response(
        message="An unexpected error occurred",
        error_code="INTERNAL_SERVER_ERROR",
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        hint="Please try again or contact support if the problem persists.",
        details={"error_type": type(exc).__name__}
    )

async def api_error_handler(request: Request, exc: APIError) -> JSONResponse:
    """Handle custom API errors."""
    
    return create_error_response(
        message=exc.message,
        error_code=exc.error_code,
        status_code=exc.status_code,
        hint=exc.hint,
        details=exc.details
    )

# Error handler registry
ERROR_HANDLERS = {
    HTTPException: http_exception_handler,
    RequestValidationError: validation_exception_handler,
    PrismaError: prisma_exception_handler,
    APIError: api_error_handler,
    Exception: general_exception_handler,
}
