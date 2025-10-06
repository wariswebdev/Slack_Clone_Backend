"""
Message reaction schemas.
"""
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field

class MessageReactionCreate(BaseModel):
    """Schema for creating a message reaction."""
    emoji: str = Field(..., min_length=1, max_length=10, description="Emoji reaction")

class MessageReactionUpdate(BaseModel):
    """Schema for updating a message reaction."""
    emoji: str = Field(..., min_length=1, max_length=10, description="New emoji reaction")

class UserInfo(BaseModel):
    """User information for reaction response."""
    id: str
    username: Optional[str] = None
    fullName: Optional[str] = None
    avatarUrl: Optional[str] = None

class MessageReactionResponse(BaseModel):
    """Schema for message reaction response."""
    id: str
    messageId: str
    userId: str
    emoji: str
    createdAt: datetime
    user: UserInfo

    class Config:
        from_attributes = True
