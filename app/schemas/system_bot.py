"""Pydantic schemas for system bot functionality."""

from typing import List, Optional, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field


class SystemBotMessageCreate(BaseModel):
    """Request schema for creating system bot messages."""
    content: str = Field(..., min_length=1)
    channel_id: Optional[str] = None
    workspace_id: str
    message_type: str = Field(default="system", pattern="^(system|notification|reminder)$")
    metadata: Optional[Dict[str, Any]] = None


class SystemBotMessageResponse(BaseModel):
    """Response schema for system bot messages."""
    id: str
    content: str
    message_type: str
    channel_id: Optional[str] = None
    workspace_id: str
    metadata: Optional[Dict[str, Any]] = None
    created_at: str


class SystemBotUserResponse(BaseModel):
    """Response schema for system bot user info."""
    id: str
    email: str = "system@bajwa.com"
    username: str = "System Bot"
    full_name: str = "System Bot"
    avatar_url: Optional[str] = None
    is_system_bot: bool = True
    status: str = "online"
    created_at: str
