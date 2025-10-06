"""Pydantic schemas for ticket-related API requests and responses."""

from typing import List, Optional, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field


class TicketCommentResponse(BaseModel):
    """Response schema for ticket comments."""
    id: str
    ticket_id: str
    user_id: str
    user_name: str
    user_avatar: Optional[str] = None
    content: str
    is_internal: bool
    created_at: str
    updated_at: str


class TicketAttachmentResponse(BaseModel):
    """Response schema for ticket attachments."""
    id: str
    filename: str
    original_filename: str
    file_size: int
    mime_type: str
    file_url: str
    created_at: str


class TicketHistoryResponse(BaseModel):
    """Response schema for ticket history."""
    id: str
    ticket_id: str
    user_id: Optional[str] = None
    user_name: Optional[str] = None
    action: str
    old_value: Optional[str] = None
    new_value: Optional[str] = None
    description: Optional[str] = None
    created_at: str


class TicketResponse(BaseModel):
    """Response schema for individual tickets."""
    id: str
    title: str
    description: str
    status: str
    priority: str
    category: Optional[str] = None
    tags: Optional[str] = None
    due_date: Optional[str] = None
    created_by: str
    creator_name: str
    creator_avatar: Optional[str] = None
    assigned_to: Optional[List[str]] = []  # List of assignee user IDs
    assignee_names: Optional[List[str]] = []  # List of assignee names
    assignee_avatars: Optional[List[str]] = []  # List of assignee avatars
    workspace_id: str
    workspace_name: str
    completed_at: Optional[str] = None
    is_overdue: bool
    created_at: str
    updated_at: str
    comments: List[TicketCommentResponse] = []
    attachments: List[TicketAttachmentResponse] = []
    history: List[TicketHistoryResponse] = []


class TicketListResponse(BaseModel):
    """Response schema for ticket lists."""
    tickets: List[TicketResponse]
    total: int
    page: int
    size: int
    pages: int
    has_more: bool


class TicketCreate(BaseModel):
    """Request schema for creating tickets."""
    title: str = Field(..., min_length=1, max_length=255)
    description: str = Field(..., min_length=1)
    priority: str = Field(default="medium", pattern="^(low|medium|high|urgent)$")
    category: Optional[str] = Field(None, max_length=100)
    tags: Optional[str] = Field(None, max_length=500)
    due_date: Optional[datetime] = None
    assigned_to: Optional[List[str]] = []  # List of user IDs for multiple assignees
    linked_channels: Optional[List[str]] = []  # New field for channel linking
    attachments: Optional[List[Dict[str, Any]]] = []


class TicketUpdate(BaseModel):
    """Request schema for updating tickets."""
    title: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = Field(None, min_length=1)
    status: Optional[str] = Field(None, pattern="^(pending|in_progress|submitted|approved|rejected|cancelled)$")
    priority: Optional[str] = Field(None, pattern="^(low|medium|high|urgent)$")
    category: Optional[str] = Field(None, max_length=100)
    tags: Optional[str] = Field(None, max_length=500)
    due_date: Optional[datetime] = None
    assigned_to: Optional[List[str]] = None  # List of user IDs for multiple assignees


class TicketCommentCreate(BaseModel):
    """Request schema for creating ticket comments."""
    content: str = Field(..., min_length=1)
    is_internal: bool = Field(default=False)


class TicketAcknowledge(BaseModel):
    """Request schema for acknowledging tickets."""
    comment: Optional[str] = None


class TicketSubmit(BaseModel):
    """Request schema for submitting tickets."""
    comment: Optional[str] = None
    attachments: Optional[List[Dict[str, Any]]] = []


class TicketApprove(BaseModel):
    """Request schema for approving tickets."""
    comment: Optional[str] = None


class TicketReject(BaseModel):
    """Request schema for rejecting tickets."""
    reason: str = Field(..., min_length=1)
    comment: Optional[str] = None


class TicketDashboardResponse(BaseModel):
    """Response schema for ticket dashboard."""
    stats: Dict[str, Any]
    recent_tickets: List[TicketResponse]
    my_tickets: List[TicketResponse]
    overdue_tickets: List[TicketResponse]
