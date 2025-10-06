"""
Clerk JWT authentication and user management using standard JWT validation.
"""
import os
import time
import httpx
from typing import Optional, Dict, Any
from fastapi import HTTPException, Depends, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import jwt, JWTError
from jose.backends import RSAKey
from jwt import PyJWKClient
import structlog
from prisma import Prisma
from .database import get_db
from ..services.user_service import user_service
from .config import settings

logger = structlog.get_logger(__name__)

# Clerk configuration
CLERK_SECRET_KEY = settings.CLERK_SECRET_KEY
CLERK_PUBLISHABLE_KEY = settings.CLERK_PUBLISHABLE_KEY
CLERK_JWKS_URL = settings.CLERK_JWKS_URL

# Log the JWKS URL for debugging
# Clerk JWKS URL initialized

if not CLERK_SECRET_KEY:
    raise ValueError("CLERK_SECRET_KEY environment variable is required")


# HTTP Bearer token security
security = HTTPBearer(auto_error=False)

class ClerkAuth:
    """Clerk authentication handler using standard JWT validation."""
    
    def __init__(self):
        self.jwks_client = PyJWKClient(CLERK_JWKS_URL)
        # Cache for verified tokens to reduce Clerk API calls
        self._token_cache: Dict[str, Dict[str, Any]] = {}
        self._cache_ttl = 300  # 5 minutes
    
    async def verify_token(self, token: str) -> Dict[str, Any]:
        """Verify JWT token and return payload."""
        try:
            # Check cache first to reduce Clerk API calls
            token_hash = str(hash(token))
            if token_hash in self._token_cache:
                cached_data = self._token_cache[token_hash]
                if time.time() - cached_data['timestamp'] < self._cache_ttl:
                    logger.debug("Token verification cache hit", token_hash=token_hash[:8])
                    return cached_data['payload']
                else:
                    # Remove expired cache entry
                    del self._token_cache[token_hash]
            
            # Enhanced debugging for production token issues
            logger.info("🔑 Starting token verification process", 
                       token_length=len(token),
                       jwks_url=CLERK_JWKS_URL,
                       audience=CLERK_PUBLISHABLE_KEY)
            
            # Get the key from JWKS with retry logic for production
            try:
                signing_key = self.jwks_client.get_signing_key_from_jwt(token)
                key = signing_key.key
                logger.info("✅ JWKS key retrieved successfully")
            except Exception as jwks_error:
                logger.warning(
                    "⚠️ JWKS key retrieval failed, retrying with fresh client",
                    error_type=type(jwks_error).__name__,
                    error_message=str(jwks_error)
                )
                # Retry with a fresh JWKS client (common issue on Render)
                self.jwks_client = PyJWKClient(CLERK_JWKS_URL)
                signing_key = self.jwks_client.get_signing_key_from_jwt(token)
                key = signing_key.key
                logger.info("✅ JWKS retry successful")
            except Exception as retry_error:
                logger.error(
                    "❌ JWKS retry also failed, this might be a network issue on Render",
                    error_type=type(retry_error).__name__,
                    error_message=str(retry_error),
                    jwks_url=CLERK_JWKS_URL
                )
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Authentication service temporarily unavailable. Please try again."
                )
            
            # Verify and decode token with enhanced debugging
            logger.info("🔍 Decoding JWT token", 
                       algorithms=["RS256"],
                       audience=CLERK_PUBLISHABLE_KEY)
            
            payload = jwt.decode(
                token,
                key,
                algorithms=["RS256"],
                audience=CLERK_PUBLISHABLE_KEY,
                options={"verify_exp": True, "verify_aud": True}
            )
            
            logger.info("✅ Token decoded successfully", 
                       payload_keys=list(payload.keys()),
                       exp=payload.get("exp"),
                       iat=payload.get("iat"),
                       current_time=int(time.time()))
            
            # Cache the verified token to reduce future Clerk API calls
            self._token_cache[token_hash] = {
                'payload': payload,
                'timestamp': time.time()
            }
            
            # Clean up old cache entries (keep only last 100)
            if len(self._token_cache) > 100:
                oldest_key = min(self._token_cache.keys(), 
                                key=lambda k: self._token_cache[k]['timestamp'])
                del self._token_cache[oldest_key]
            
            return payload
        except JWTError as e:
            logger.error(
                "Token verification failed",
                error_type=type(e).__name__,
                error_message=str(e),
                error_details=repr(e)
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token"
            )
        except Exception as e:
            logger.error(
                "Unexpected error during token verification",
                error_type=type(e).__name__,
                error_message=str(e),
                error_details=repr(e)
            )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Authentication error"
            )

# Global Clerk auth instance
clerk_auth = ClerkAuth()

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Prisma = Depends(get_db)
) -> Dict[str, Any]:
    """Get current authenticated user from Clerk token with enhanced debugging."""
    # logger.info("Authentication attempt started", credentials_present=credentials is not None)
    
    if not credentials:
        logger.error("No credentials provided in request")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authorization header required"
        )
    
    try:
        # Enhanced debugging for production issues
        logger.info("🔐 Starting token verification", 
                   token_length=len(credentials.credentials),
                   token_prefix=credentials.credentials[:20] + "..." if len(credentials.credentials) > 20 else credentials.credentials)
        
        # Verify token
        payload = await clerk_auth.verify_token(credentials.credentials)
        logger.info("✅ Token verified successfully", 
                   payload_keys=list(payload.keys()) if payload else [],
                   clerk_id=payload.get("sub") if payload else None,
                   exp=payload.get("exp") if payload else None)
        
        # Extract user info from Clerk payload
        clerk_id = payload.get("sub")
        if not clerk_id:
            logger.error("No clerk_id in token payload", payload=payload)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token payload"
            )
        
        # logger.info("Clerk ID extracted", clerk_id=clerk_id)
        
        # Get or create user in database
        user = await get_or_create_user(db, payload)
        # logger.info("User retrieved/created from database", user_id=user.id, email=user.email)
        
        return {
            "clerk_id": clerk_id,
            "user_id": user.id,
            "email": user.email,
            "username": user.username,
            "full_name": user.fullName,
            "avatar_url": user.avatarUrl,
            "role": "USER",  # Default role, can be enhanced later
            "payload": payload
        }
    
    except HTTPException as e:
        logger.error("Authentication HTTP error", status_code=e.status_code, detail=e.detail)
        raise
    except Exception as e:
        logger.error(
            "Authentication error",
            error_type=type(e).__name__,
            error_message=str(e),
            error_details=repr(e)
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication failed"
        )

async def get_or_create_user(db: Prisma, payload: Dict[str, Any]) -> Any:
    """Get or create user in database from Clerk payload."""
    clerk_id = payload.get("sub")
    
    if not clerk_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid user data in token"
        )
    
    try:
        # First try to get existing user from cache/database
        user = await user_service.get_user_by_clerk_id(db, clerk_id, use_cache=True)
        
        if user:
            logger.debug("User found in cache/database", clerk_id=clerk_id, user_id=user.id)
            return user
        
        # User doesn't exist, create new one
        logger.info("User not found, creating new user via API", clerk_id=clerk_id)
        user = await user_service.create_user(db, clerk_id)
        return user
        
    except ValueError as e:
        # Handle missing email case
        logger.error(f"User validation error: {e}", clerk_id=clerk_id)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"User validation failed: {str(e)}"
        )
    except Exception as e:
        logger.error(
            "Failed to get or create user",
            clerk_id=clerk_id,
            error_type=type(e).__name__,
            error_message=str(e),
            error_details=repr(e)
        )
        # Handle event loop closed error gracefully
        if "Event loop is closed" in str(e):
            logger.error("Event loop closed error - this is a known issue with async operations")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Service temporarily unavailable. Please try again."
            )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create or update user"
        )

async def get_optional_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: Prisma = Depends(get_db)
) -> Optional[Dict[str, Any]]:
    """Get current user if authenticated, otherwise return None."""
    if not credentials:
        return None
    
    try:
        return await get_current_user(credentials, db)
    except HTTPException:
        return None

# Role-based access control helpers
async def require_admin(current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    """Require admin role."""
    # For now, all authenticated users are considered admins
    # This can be enhanced with proper role checking later
    return current_user

async def require_workspace_access(
    workspace_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Prisma = Depends(get_db)
) -> Dict[str, Any]:
    """Require user to have access to workspace."""
    # Check if user is member of workspace
    user_workspace = await db.userworkspace.find_first(
        where={
            "userId": current_user["user_id"],
            "workspaceId": workspace_id,
            "isActive": True
        }
    )
    
    if not user_workspace:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to workspace"
        )
    
    return current_user

async def require_super_admin(current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    """Require super admin role."""
    # logger.info("Checking super admin access", user_id=current_user["user_id"])
    
    # For now, all authenticated users are considered super admins
    # This can be enhanced with proper role checking later
    # logger.info("Super admin access granted", user_id=current_user["user_id"])
    return current_user

async def is_super_admin(current_user: Dict[str, Any]) -> bool:
    """Check if current user is a super admin based on email and database roles."""
    try:
        # Check if user is the designated super admin by email
        superadmin_email = "abdullah.bajwa.co@gmail.com"
        if current_user.get("email") == superadmin_email:
            return True
            
        db = await get_db()
        
        # Check if user is a system bot
        user = await db.user.find_unique(
            where={"id": current_user["user_id"]},
            include={"workspaces": True}
        )
        
        if not user:
            return False
            
        # System bot is always super admin
        if user.isSystemBot:
            return True
            
        # Check if user has OWNER or ADMIN role in any workspace
        for user_workspace in user.workspaces:
            if user_workspace.role in ["OWNER", "ADMIN"]:
                return True
                
        return False
        
    except Exception as e:
        logger.error(f"Error checking super admin status: {e}")
        return False