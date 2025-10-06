"""
User service for managing Clerk user data in the database.
"""

import os
import httpx
from typing import Dict, Any, Optional
from prisma import Prisma
import structlog
from app.core.config import settings
from app.core.user_cache import user_cache, get_user_cache_key, get_user_by_id_cache_key, get_user_by_email_cache_key
import asyncio
from datetime import datetime, timedelta

logger = structlog.get_logger(__name__)

class UserService:
    """Service for managing user operations with Clerk integration."""
    
    def __init__(self):
        self.clerk_secret_key = settings.CLERK_SECRET_KEY
        if not self.clerk_secret_key:
            raise ValueError("CLERK_SECRET_KEY environment variable is required")
        
        # Cache for Clerk user data (clerk_id -> (data, timestamp))
        self._clerk_cache: Dict[str, tuple] = {}
        self._cache_ttl = timedelta(minutes=5)  # Cache for 5 minutes
    
    async def fetch_user_from_clerk(self, clerk_id: str) -> Dict[str, Any]:
        """Fetch full user profile from Clerk API with caching."""
        # Check cache first
        if clerk_id in self._clerk_cache:
            data, timestamp = self._clerk_cache[clerk_id]
            if datetime.now() - timestamp < self._cache_ttl:
                logger.info(f"Using cached Clerk user data for {clerk_id}")
                return data
            else:
                # Cache expired, remove it
                del self._clerk_cache[clerk_id]
        
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:  # Add timeout
                headers = {
                    "Authorization": f"Bearer {self.clerk_secret_key}",
                    "Content-Type": "application/json"
                }
                
                response = await client.get(
                    f"https://api.clerk.com/v1/users/{clerk_id}",
                    headers=headers
                )
                
                if response.status_code == 200:
                    user_data = response.json()
                    # Cache the result
                    self._clerk_cache[clerk_id] = (user_data, datetime.now())
                    logger.info(f"Fetched and cached Clerk user data for {clerk_id}")
                    return user_data
                else:
                    logger.error(f"Failed to fetch user from Clerk API: {response.status_code} - {response.text}")
                    raise Exception(f"Clerk API error: {response.status_code}")
                    
        except Exception as e:
            logger.error(
                "Error fetching user from Clerk",
                clerk_id=clerk_id,
                error_type=type(e).__name__,
                error_message=str(e),
                error_details=repr(e)
            )
            
            # Handle event loop closed error specifically
            if "Event loop is closed" in str(e) or "RuntimeError" in str(type(e).__name__):
                logger.warning("Event loop error in fetch_user_from_clerk, will use fallback user creation")
                # Re-raise with a more specific error message
                raise RuntimeError("Event loop closed during Clerk API call - fallback needed")
            
            raise
    
    def extract_primary_email(self, clerk_user_data: Dict[str, Any]) -> str:
        """Extract primary email address from Clerk user data."""
        email_addresses = clerk_user_data.get("email_addresses", [])
        
        if not email_addresses:
            raise ValueError("No email addresses found for user")
        
        # Try to find primary email first
        primary_email_id = clerk_user_data.get("primary_email_address_id")
        if primary_email_id:
            primary_email = next(
                (email["email_address"] for email in email_addresses if email.get("id") == primary_email_id),
                None
            )
            if primary_email:
                logger.info(f"Found primary email: {primary_email}")
                return primary_email
        
        # Fallback: use first email address
        first_email = email_addresses[0]["email_address"]
        logger.info(f"Using first email address: {first_email}")
        return first_email
    
    def extract_user_info(self, clerk_user_data: Dict[str, Any]) -> Dict[str, Any]:
        """Extract user information from Clerk user data."""
        email = self.extract_primary_email(clerk_user_data)
        
        # Extract name information
        first_name = clerk_user_data.get("first_name", "")
        last_name = clerk_user_data.get("last_name", "")
        full_name = f"{first_name} {last_name}".strip() if first_name or last_name else None
        
        # Extract other info
        username = clerk_user_data.get("username")
        image_url = clerk_user_data.get("image_url")
        
        return {
            "email": email,
            "fullName": full_name,
            "username": username,
            "avatarUrl": image_url,
        }
    
    async def get_user_by_clerk_id(self, db: Prisma, clerk_id: str, use_cache: bool = True) -> Optional[Any]:
        """Get user by Clerk ID with optional caching."""
        if use_cache:
            # Check cache first
            cache_key = get_user_cache_key(clerk_id)
            cached_user = user_cache.get(cache_key)
            if cached_user:
                logger.debug("User found in cache", clerk_id=clerk_id)
                return cached_user
        
        # Fetch from database
        user = await db.user.find_unique(where={"clerkId": clerk_id})
        
        if user and use_cache:
            # Cache the result
            cache_key = get_user_cache_key(clerk_id)
            user_cache.set(cache_key, user, ttl=300)  # 5 minutes TTL
        
        return user
    
    async def create_user(self, db: Prisma, clerk_id: str) -> Any:
        """Create new user in database from Clerk data."""
        try:
            # Fetch user data from Clerk
            clerk_user_data = await self.fetch_user_from_clerk(clerk_id)
            
            # Extract user information
            user_info = self.extract_user_info(clerk_user_data)
            
            # Ensure email is present
            if not user_info["email"]:
                raise ValueError("Email is required but not found in Clerk user data")
            
            # Check if user already exists
            existing_user = await db.user.find_unique(where={"clerkId": clerk_id})
            if existing_user:
                logger.info("User already exists, returning existing user", clerk_id=clerk_id)
                return existing_user
            
            # Try to find by email first to avoid duplicate email constraint
            existing_user = await db.user.find_unique(where={"email": user_info["email"]})
            if existing_user:
                # Update the existing user with the new clerkId
                user = await db.user.update(
                    where={"id": existing_user.id},
                    data={
                        "clerkId": clerk_id,
                        "fullName": user_info["fullName"],
                        "username": user_info["username"],
                        "avatarUrl": user_info["avatarUrl"],
                    }
                )
            else:
                # Create new user
                user = await db.user.create(
                    data={
                        "clerkId": clerk_id,
                        "email": user_info["email"],
                        "fullName": user_info["fullName"],
                        "username": user_info["username"],
                        "avatarUrl": user_info["avatarUrl"],
                    }
                )
            
            logger.info(
                "User created successfully",
                clerk_id=clerk_id,
                email=user_info["email"],
                user_id=user.id
            )
            
            # Add user to the default workspace
            await self._ensure_user_in_default_workspace(db, user)
            
            # Cache the new user
            cache_key = get_user_cache_key(clerk_id)
            user_cache.set(cache_key, user, ttl=300)
            
            return user
            
        except Exception as e:
            logger.error(
                "Failed to create user",
                clerk_id=clerk_id,
                error_type=type(e).__name__,
                error_message=str(e),
                error_details=repr(e)
            )
            
            # Handle event loop closed error gracefully with fallback user creation
            if "Event loop is closed" in str(e) or "RuntimeError" in str(type(e).__name__):
                logger.warning("Event loop error detected, creating fallback user without Clerk API call")
                return await self.create_fallback_user(db, clerk_id)
            
            raise
    
    async def create_fallback_user(self, db: Prisma, clerk_id: str) -> Any:
        """Create a minimal user when Clerk API fails due to event loop issues."""
        try:
            logger.info("Creating fallback user due to Clerk API failure", clerk_id=clerk_id)
            
            # Check if user already exists
            existing_user = await db.user.find_unique(where={"clerkId": clerk_id})
            if existing_user:
                logger.info("Fallback: User already exists, returning existing user", clerk_id=clerk_id)
                return existing_user
            
            # Create minimal user with fallback data
            fallback_email = f"user-{clerk_id}@temp.clerk.com"
            fallback_username = f"user_{clerk_id[:8]}"
            fallback_name = f"User {clerk_id[:8]}"
            
            # Check if email already exists (unlikely but safe)
            existing_user = await db.user.find_unique(where={"email": fallback_email})
            if existing_user:
                # Update existing user with clerk_id
                user = await db.user.update(
                    where={"id": existing_user.id},
                    data={
                        "clerkId": clerk_id,
                        "fullName": fallback_name,
                        "username": fallback_username,
                    }
                )
                logger.info("Fallback: Updated existing user with clerk_id", user_id=user.id)
            else:
                # Create new fallback user
                user = await db.user.create(
                    data={
                        "clerkId": clerk_id,
                        "email": fallback_email,
                        "fullName": fallback_name,
                        "username": fallback_username,
                        "avatarUrl": None,
                    }
                )
                logger.info("Fallback: Created new minimal user", user_id=user.id, email=fallback_email)
            
            # Add user to default workspace
            try:
                await self._ensure_user_in_default_workspace(db, user)
            except Exception as workspace_error:
                logger.warning("Failed to add fallback user to workspace", error=str(workspace_error))
            
            # Cache the fallback user
            cache_key = get_user_cache_key(clerk_id)
            user_cache.set(cache_key, user, ttl=300)
            
            return user
            
        except Exception as fallback_error:
            logger.error(
                "Fallback user creation failed",
                clerk_id=clerk_id,
                error=str(fallback_error)
            )
            # If fallback fails, raise the original error to maintain error flow
            raise
    
    async def update_user_profile(self, db: Prisma, clerk_id: str, user_data: Dict[str, Any]) -> Optional[Any]:
        """Update user profile from provided data (used by webhooks)."""
        try:
            user = await db.user.find_unique(where={"clerkId": clerk_id})
            if not user:
                logger.warning("User not found for profile update", clerk_id=clerk_id)
                return None
            
            # Update user profile
            updated_user = await db.user.update(
                where={"id": user.id},
                data=user_data
            )
            
            logger.info("User profile updated", 
                       clerk_id=clerk_id,
                       user_id=updated_user.id,
                       updated_fields=list(user_data.keys()))
            
            # Invalidate cache
            await self.invalidate_user_cache(clerk_id)
            
            return updated_user
            
        except Exception as e:
            logger.error(
                "Failed to update user profile",
                clerk_id=clerk_id,
                error_type=type(e).__name__,
                error_message=str(e),
                error_details=repr(e)
            )
            raise
    
    async def upsert_user(self, db: Prisma, clerk_id: str) -> Any:
        """Create or update user in database from Clerk data (legacy method for compatibility)."""
        # First try to get existing user
        user = await self.get_user_by_clerk_id(db, clerk_id, use_cache=True)
        
        if user:
            # User exists, return cached version
            logger.debug("User found in database/cache", clerk_id=clerk_id, user_id=user.id)
            return user
        
        # User doesn't exist, create new one
        logger.info("User not found, creating new user", clerk_id=clerk_id)
        return await self.create_user(db, clerk_id)
    
    async def invalidate_user_cache(self, clerk_id: str) -> None:
        """Invalidate user cache entries."""
        cache_key = get_user_cache_key(clerk_id)
        user_cache.invalidate(cache_key)
        logger.debug("User cache invalidated", clerk_id=clerk_id)
    
    async def _ensure_user_in_default_workspace(self, db: Prisma, user: Any) -> None:
        """Ensure user is added to the single default workspace '1'."""
        try:
            # Fetch or create default workspace with id '1'
            default_workspace = await db.workspace.find_unique(where={"id": "1"})
            
            if not default_workspace:
                logger.info("Creating default workspace with id '1'")
                default_workspace = await db.workspace.create(
                    data={
                        "id": "1",
                        "name": "Default Workspace",
                        "description": "Default workspace for all users",
                        "slug": "default-workspace",
                        "isDefault": True,
                        "allowGuestAccess": True,
                        "requireApproval": False,
                        "ownerId": "system"
                    }
                )
                logger.info(f"Created default workspace: {default_workspace.name} (ID: {default_workspace.id})")
            else:
                logger.info(f"Found existing default workspace: {default_workspace.name} (ID: {default_workspace.id})")

            # Check if user is already in workspace '1'
            existing_membership = await db.userworkspace.find_first(
                where={
                    "userId": user.id,
                    "workspaceId": "1"
                }
            )
            
            if existing_membership:
                logger.info(f"User {user.id} already in default workspace '1'")
                return
            
            # Add user to workspace '1' as a member
            await db.userworkspace.create(
                data={
                    "userId": user.id,
                    "workspaceId": "1",
                    "role": "MEMBER",
                    "isActive": True
                }
            )
            
            logger.info(f"Added user {user.id} to default workspace '1'")
            
        except Exception as e:
            logger.error(
                "Failed to add user to default workspace",
                user_id=user.id,
                error_type=type(e).__name__,
                error_message=str(e),
                error_details=repr(e)
            )
            # Don't raise here - this shouldn't break user login

# Global instance
user_service = UserService()
