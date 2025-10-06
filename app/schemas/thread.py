"""Pydantic schemas for thread-related API requests and responses."""

from typing import List, Optional, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field


class ThreadMessageResponse(BaseModel):
    """Response schema for thread messages."""
    id: str
    content: str
    message_type: str
    user: Dict[str, Any]
    timestamp: str
    reactions: List[Dict[str, Any]] = []
    attachments: List[Dict[str, Any]] = []
    is_edited: bool
    is_deleted: bool
    edit_count: int
    created_at: str
    updated_at: str


class ThreadResponse(BaseModel):
    """Response schema for individual threads."""
    id: str
    parent_message: ThreadMessageResponse
    replies: List[ThreadMessageResponse]
    reply_count: int
    last_activity: str
    is_unread: bool
    is_pinned: bool
    channel_name: str
    channel_id: str


class ThreadListResponse(BaseModel):
    """Response schema for thread lists."""
    threads: List[ThreadResponse]
    total: int
    page: int
    size: int
    pages: int
    has_more: bool


class ThreadCreate(BaseModel):
    """Request schema for creating thread replies."""
    content: str = Field(..., min_length=1)
    message_type: str = Field(default="text", pattern="^(text|file|system)$")
    attachments: Optional[List[Dict[str, Any]]] = []


class ThreadUpdate(BaseModel):
    """Request schema for updating thread messages."""
    content: str = Field(..., min_length=1)
