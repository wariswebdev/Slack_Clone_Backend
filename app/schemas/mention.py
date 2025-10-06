"""
Mention schemas for API responses and validation.
"""
from datetime import datetime
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field, validator
from enum import Enum

class MentionType(str, Enum):
    """Types of mentions."""
    USER = "user"
    CHANNEL = "channel"
    EVERYONE = "everyone"
    HERE = "here"

class MentionStatus(str, Enum):
    """Status of mentions."""
    UNREAD = "unread"
    READ = "read"
    ARCHIVED = "archived"

class UserInfo(BaseModel):
    """User information for mention response."""
    id: str
    username: Optional[str] = None
    fullName: Optional[str] = None
    avatarUrl: Optional[str] = None

class MessageInfo(BaseModel):
    """Message information for mention response."""
    id: str
    content: str
    createdAt: datetime
    user: Optional[UserInfo] = None
    channel: Optional[Dict[str, Any]] = None

class MentionResponse(BaseModel):
    """Response schema for a mention."""
    id: str
    messageId: str
    userId: str
    createdAt: datetime
    user: UserInfo
    message: MessageInfo
    
    class Config:
        from_attributes = True

class MentionCreate(BaseModel):
    """Schema for creating a mention."""
    messageId: str = Field(..., description="ID of the message being mentioned")
    userId: str = Field(..., description="ID of the user being mentioned")
    
    @validator('messageId', 'userId')
    def validate_ids(cls, v):
        if not v or not isinstance(v, str):
            raise ValueError('ID must be a non-empty string')
        return v

class MentionUpdate(BaseModel):
    """Schema for updating a mention."""
    messageId: Optional[str] = None
    userId: Optional[str] = None
    
    class Config:
        from_attributes = True

class MentionListResponse(BaseModel):
    """Response schema for a list of mentions."""
    mentions: List[MentionResponse]
    total: int
    page: int
    size: int
    pages: int
    
    class Config:
        from_attributes = True