"""Pydantic schemas for admin-related API requests and responses."""

from typing import List, Optional, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field


class AdminStatsResponse(BaseModel):
    """Response schema for admin statistics."""
    total_users: int
    active_users: int
    pending_users: int
    total_workspaces: int
    total_channels: int
    total_tickets: int
    pending_tickets: int
    system_health: str


class UserManagementResponse(BaseModel):
    """Response schema for user management data."""
    users: List[Dict[str, Any]]
    total: int
    page: int
    size: int
    pages: int
    has_more: bool


class WorkspaceStatsResponse(BaseModel):
    """Response schema for workspace statistics."""
    workspaces: List[Dict[str, Any]]
    total: int
    page: int
    size: int
    pages: int
    has_more: bool


class SystemHealthResponse(BaseModel):
    """Response schema for system health check."""
    status: str
    message: str
    timestamp: str
    services: Dict[str, str]
    database_status: str
    redis_status: str
    disk_usage: Dict[str, Any]
    memory_usage: Dict[str, Any]
