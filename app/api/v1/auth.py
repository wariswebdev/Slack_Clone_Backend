"""Authentication API endpoints for Clerk integration."""

from fastapi import APIRouter, Depends, HTTPException, status
from app.core.clerk_auth import get_current_user

router = APIRouter()


@router.get("/me")
async def get_current_user_info(current_user: dict = Depends(get_current_user)):
    """Get current user information from Clerk."""
    return {
        "user": {
            "clerk_id": current_user["clerk_id"],
            "user_id": current_user["user_id"],
            "email": current_user["email"],
            "full_name": current_user["full_name"],
            "username": current_user.get("username"),
            "avatar_url": current_user.get("avatar_url"),
            "status": current_user.get("status", "online")
        }
    }


@router.post("/refresh")
async def refresh_token(current_user: dict = Depends(get_current_user)):
    """Refresh user token (handled by Clerk)."""
    return {
        "message": "Token refresh handled by Clerk",
        "user": {
            "clerk_id": current_user["clerk_id"],
            "user_id": current_user["user_id"],
            "email": current_user["email"]
        }
    }
