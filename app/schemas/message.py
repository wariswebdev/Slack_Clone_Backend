"""Pydantic schemas for message-related API requests and responses."""

from typing import List, Optional, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field


class MessageAttachmentResponse(BaseModel):
    """Response schema for message attachments."""
    id: str
    filename: str
    original_filename: str
    file_size: int
    mime_type: str
    file_url: str
    width: Optional[int] = None
    height: Optional[int] = None
    duration: Optional[int] = None
    created_at: str


class MessageReactionResponse(BaseModel):
    """Response schema for message reactions."""
    id: str
    user_id: str
    emoji: str
    count: int
    users: List[str]
    created_at: str


class MessageUserResponse(BaseModel):
    """Response schema for message user info."""
    id: str
    name: str
    avatar: Optional[str] = None
    isOnline: bool
    role: Optional[str] = None


class MessageResponse(BaseModel):
    """Response schema for individual messages."""
    id: str
    content: str
    message_type: str
    parent_message_id: Optional[str] = None
    user: MessageUserResponse
    channel_id: str
    timestamp: str
    reactions: List[MessageReactionResponse] = []
    replies: int = 0
    isOwn: bool
    readStatus: Optional[str] = None
    attachments: List[MessageAttachmentResponse] = []
    is_edited: bool
    is_deleted: bool
    edit_count: int
    created_at: str
    updated_at: str
    edited_at: Optional[str] = None


class MessageListResponse(BaseModel):
    """Response schema for message lists."""
    messages: List[MessageResponse]
    total: int
    page: int
    size: int
    pages: int
    has_more: bool


class MessageCreate(BaseModel):
    """Request schema for creating messages."""
    channel_id: str
    content: str = Field(..., min_length=1)
    message_type: str = Field(default="text", pattern="^(text|file|system)$")
    parent_message_id: Optional[str] = None
    attachments: Optional[List[Dict[str, Any]]] = []


class MessageUpdate(BaseModel):
    """Request schema for updating messages."""
    content: str = Field(..., min_length=1)


class MessageReactionCreate(BaseModel):
    """Request schema for creating message reactions."""
    emoji: str = Field(..., min_length=1, max_length=10)
