"""
Notification schemas for API responses.
"""
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


class NotificationResponse(BaseModel):
    """Notification response schema."""
    id: str
    userId: str
    type: str
    title: str
    message: str
    isRead: bool
    entityId: Optional[str] = None
    entityType: Optional[str] = None
    createdAt: datetime
    readAt: Optional[datetime] = None

    class Config:
        from_attributes = True


class NotificationListResponse(BaseModel):
    """Notification list response schema."""
    notifications: list[NotificationResponse]
    total: int
    unread_count: int
    page: int
    size: int


class MarkAsReadRequest(BaseModel):
    """Mark notification as read request."""
    notification_ids: list[str] = Field(..., min_items=1)


class NotificationStats(BaseModel):
    """Notification statistics."""
    total: int
    unread: int
    by_type: dict[str, int]
