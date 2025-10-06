"""Pydantic schemas for workspace-related API requests and responses."""

from typing import List, Optional, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field


class WorkspaceResponse(BaseModel):
    """Response schema for individual workspaces."""
    id: str
    name: str
    description: Optional[str] = None
    slug: str
    is_active: bool
    allow_guest_access: bool
    require_approval: bool
    owner_id: str
    member_count: int
    created_at: str
    updated_at: str


class WorkspaceListResponse(BaseModel):
    """Response schema for workspace lists."""
    workspaces: List[WorkspaceResponse]
    total: int
    page: int
    size: int
    pages: int
    has_more: bool


class WorkspaceCreate(BaseModel):
    """Request schema for creating workspaces."""
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = Field(None, max_length=500)
    slug: str = Field(..., min_length=1, max_length=50, pattern="^[a-z0-9-]+$")
    allow_guest_access: bool = Field(default=False)
    require_approval: bool = Field(default=False)


class WorkspaceUpdate(BaseModel):
    """Request schema for updating workspaces."""
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = Field(None, max_length=500)
    is_active: Optional[bool] = None
    allow_guest_access: Optional[bool] = None
    require_approval: Optional[bool] = None


class ChannelResponse(BaseModel):
    """Response schema for individual channels."""
    id: str
    name: str
    description: Optional[str] = None
    channel_type: str
    is_private: bool = False  # New field for private channels
    is_archived: bool
    allow_file_sharing: bool
    allow_threads: bool
    allow_reactions: bool
    workspace_id: str
    created_by: str
    member_count: int
    created_at: str
    updated_at: str


class ChannelListResponse(BaseModel):
    """Response schema for channel lists."""
    channels: List[ChannelResponse]
    total: int
    page: int
    size: int
    pages: int
    has_more: bool


class ChannelCreate(BaseModel):
    """Request schema for creating channels."""
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = Field(None, max_length=500)
    channel_type: str = Field(..., pattern="^(public|private|dm)$")
    is_private: bool = Field(default=False)  # New field for private channels
    allow_file_sharing: bool = Field(default=True)
    allow_threads: bool = Field(default=True)
    allow_reactions: bool = Field(default=True)
    workspace_id: str
    members: Optional[List[str]] = Field(default=[], description="List of user IDs to add as members")


class ChannelUpdate(BaseModel):
    """Request schema for updating channels."""
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = Field(None, max_length=500)
    is_archived: Optional[bool] = None
    allow_file_sharing: Optional[bool] = None
    allow_threads: Optional[bool] = None
    allow_reactions: Optional[bool] = None


class ChannelMembersResponse(BaseModel):
    """Response schema for channel members."""
    members: List[Dict[str, Any]]
    total: int
    page: int
    size: int
    pages: int
    has_more: bool


class ChannelTicketLinkCreate(BaseModel):
    """Request schema for linking tickets to channels."""
    ticket_id: str
    channel_id: str


class ChannelTicketLinkResponse(BaseModel):
    """Response schema for channel-ticket links."""
    id: str
    ticket_id: str
    channel_id: str
    created_at: str


class ChannelLinkedTicketsResponse(BaseModel):
    """Response schema for tickets linked to a channel."""
    tickets: List[Dict[str, Any]]
    total: int
    page: int
    size: int
    pages: int
    has_more: bool
