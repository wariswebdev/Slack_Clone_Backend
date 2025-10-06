"""Pydantic schemas for user-related API requests and responses."""

from typing import List, Optional, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field


class UserResponse(BaseModel):
    """Response schema for individual users."""
    id: str
    clerk_id: str
    email: str
    username: Optional[str] = None
    full_name: Optional[str] = None
    avatar_url: Optional[str] = None
    bio: Optional[str] = None
    phone: Optional[str] = None
    timezone: str
    status: str
    last_seen: Optional[str] = None
    last_login: Optional[str] = None
    created_at: str
    updated_at: str


class UserListResponse(BaseModel):
    """Response schema for user lists."""
    users: List[UserResponse]
    total: int
    page: int
    size: int
    pages: int
    has_more: bool


class UserUpdate(BaseModel):
    """Request schema for updating users."""
    username: Optional[str] = Field(None, max_length=50)
    full_name: Optional[str] = Field(None, max_length=100)
    avatar_url: Optional[str] = None
    bio: Optional[str] = Field(None, max_length=500)
    phone: Optional[str] = Field(None, max_length=20)
    timezone: Optional[str] = Field(None, max_length=50)
    status: Optional[str] = Field(None, pattern="^(online|away|busy|offline)$")


class UserRoleUpdate(BaseModel):
    """Request schema for updating user roles."""
    role: str = Field(..., pattern="^(MEMBER|ADMIN|SUPER_ADMIN)$")


class UserActivation(BaseModel):
    """Request schema for activating/deactivating users."""
    is_active: bool


class UserWorkspaceResponse(BaseModel):
    """Response schema for user workspace memberships."""
    id: str
    user_id: str
    workspace_id: str
    role: str
    joined_at: str
    is_active: bool
    user: UserResponse
    workspace: Dict[str, Any]  # Basic workspace info