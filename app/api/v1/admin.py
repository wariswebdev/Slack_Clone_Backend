"""Admin API endpoints with Clerk authentication and Prisma."""

from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status, Query
from prisma import Prisma
from prisma.errors import PrismaError

from app.core.database import get_db
from app.core.logging import logger
from app.core.clerk_auth import get_current_user, require_admin, require_super_admin
from app.schemas.admin import (
    AdminStatsResponse, UserManagementResponse, WorkspaceStatsResponse,
    SystemHealthResponse
)

router = APIRouter()


@router.get("/stats", response_model=AdminStatsResponse)
async def get_admin_stats(
    current_user: dict = Depends(require_admin),
    db: Prisma = Depends(get_db)
):
    """Get admin statistics."""
    try:
        # Get user statistics
        total_users = await db.user.count()
        active_users = await db.user.count(where={"status": {"not": "offline"}})
        pending_users = await db.user.count(where={"status": "pending"})

        # Get workspace statistics
        total_workspaces = await db.workspace.count()
        total_channels = await db.channel.count()

        # Get ticket statistics
        total_tickets = await db.ticket.count()
        pending_tickets = await db.ticket.count(where={"status": "pending"})

        # Determine system health
        system_health = "healthy"
        if pending_tickets > total_tickets * 0.5:
            system_health = "warning"
        if pending_tickets > total_tickets * 0.8:
            system_health = "critical"

        return AdminStatsResponse(
            total_users=total_users,
            active_users=active_users,
            pending_users=pending_users,
            total_workspaces=total_workspaces,
            total_channels=total_channels,
            total_tickets=total_tickets,
            pending_tickets=pending_tickets,
            system_health=system_health
        )

    except PrismaError as e:
        logger.error(f"Database error in get_admin_stats: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in get_admin_stats: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
        )


@router.get("/users", response_model=UserManagementResponse)
async def get_user_management_data(
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=100),
    search: Optional[str] = Query(None, max_length=255),
    status_filter: Optional[str] = Query(None),
    current_user: dict = Depends(require_admin),
    db: Prisma = Depends(get_db)
):
    """Get user management data."""
    try:
        # Build where clause
        where_clause = {}
        if search:
            where_clause["OR"] = [
                {"email": {"contains": search, "mode": "insensitive"}},
                {"fullName": {"contains": search, "mode": "insensitive"}},
                {"username": {"contains": search, "mode": "insensitive"}}
            ]
        if status_filter:
            where_clause["status"] = status_filter

        # Get users with pagination
        skip = (page - 1) * size
        users = await db.user.find_many(
            where=where_clause,
            include={
                "userWorkspaces": {
                    "include": {"workspace": True}
                }
            },
            order={"createdAt": "desc"},
            skip=skip,
            take=size
        )

        # Get total count
        total = await db.user.count(where=where_clause)
        pages = (total + size - 1) // size

        # Format response
        users_data = []
        for user in users:
            users_data.append({
                "id": user.id,
                "clerk_id": user.clerkId,
                "email": user.email,
                "username": user.username,
                "full_name": user.fullName,
                "avatar_url": user.avatarUrl,
                "status": user.status,
                "last_seen": user.lastSeen.isoformat() if user.lastSeen else None,
                "last_login": user.lastLogin.isoformat() if user.lastLogin else None,
                "created_at": user.createdAt.isoformat(),
                "workspace_count": len(user.userWorkspaces),
                "workspaces": [
                    {
                        "id": uw.workspace.id,
                        "name": uw.workspace.name,
                        "role": uw.role,
                        "joined_at": uw.joinedAt.isoformat()
                    }
                    for uw in user.userWorkspaces
                ]
            })

        return UserManagementResponse(
            users=users_data,
            total=total,
            page=page,
            size=size,
            pages=pages,
            has_more=page < pages
        )

    except PrismaError as e:
        logger.error(f"Database error in get_user_management_data: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in get_user_management_data: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
        )


@router.get("/workspaces", response_model=WorkspaceStatsResponse)
async def get_workspace_stats(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    search: Optional[str] = Query(None, max_length=255),
    current_user: dict = Depends(require_admin),
    db: Prisma = Depends(get_db)
):
    """Get workspace statistics."""
    try:
        # Build where clause
        where_clause = {}
        if search:
            where_clause["OR"] = [
                {"name": {"contains": search, "mode": "insensitive"}},
                {"description": {"contains": search, "mode": "insensitive"}}
            ]

        # Get workspaces with pagination
        skip = (page - 1) * size
        workspaces = await db.workspace.find_many(
            where=where_clause,
            include={
                "_count": {
                    "select": {
                        "userWorkspaces": True,
                        "channels": True,
                        "tickets": True
                    }
                },
                "owner": True
            },
            order={"createdAt": "desc"},
            skip=skip,
            take=size
        )

        # Get total count
        total = await db.workspace.count(where=where_clause)
        pages = (total + size - 1) // size

        # Format response
        workspaces_data = []
        for workspace in workspaces:
            workspaces_data.append({
                "id": workspace.id,
                "name": workspace.name,
                "description": workspace.description,
                "slug": workspace.slug,
                "is_active": workspace.isActive,
                "owner": {
                    "id": workspace.owner.id,
                    "email": workspace.owner.email,
                    "full_name": workspace.owner.fullName
                },
                "member_count": workspace._count["userWorkspaces"],
                "channel_count": workspace._count["channels"],
                "ticket_count": workspace._count["tickets"],
                "created_at": workspace.createdAt.isoformat(),
                "updated_at": workspace.updatedAt.isoformat()
            })

        return WorkspaceStatsResponse(
            workspaces=workspaces_data,
            total=total,
            page=page,
            size=size,
            pages=pages,
            has_more=page < pages
        )

    except PrismaError as e:
        logger.error(f"Database error in get_workspace_stats: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in get_workspace_stats: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
        )


@router.get("/health", response_model=SystemHealthResponse)
async def get_system_health(
    current_user: dict = Depends(require_super_admin),
    db: Prisma = Depends(get_db)
):
    """Get system health status."""
    try:
        # Test database connection
        try:
            await db.user.count()
            database_status = "healthy"
        except Exception:
            database_status = "unhealthy"

        # Test Redis connection (would need Redis client)
        redis_status = "healthy"  # Placeholder

        # Get system metrics (placeholder)
        disk_usage = {
            "total": "100GB",
            "used": "45GB",
            "free": "55GB",
            "percentage": 45
        }

        memory_usage = {
            "total": "8GB",
            "used": "3.2GB",
            "free": "4.8GB",
            "percentage": 40
        }

        # Determine overall status
        if database_status == "healthy" and redis_status == "healthy":
            status = "healthy"
            message = "All systems operational"
        else:
            status = "degraded"
            message = "Some services are experiencing issues"

        return SystemHealthResponse(
            status=status,
            message=message,
            timestamp="2024-01-01T00:00:00Z",  # Would use actual timestamp
            services={
                "database": database_status,
                "redis": redis_status,
                "api": "healthy"
            },
            database_status=database_status,
            redis_status=redis_status,
            disk_usage=disk_usage,
            memory_usage=memory_usage
        )

    except Exception as e:
        logger.error(f"Unexpected error in get_system_health: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
        )


@router.post("/users/{user_id}/activate")
async def activate_user(
    user_id: str,
    current_user: dict = Depends(require_admin),
    db: Prisma = Depends(get_db)
):
    """Activate a user account."""
    try:
        # Get user
        user = await db.user.find_unique(where={"id": user_id})
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )

        # Activate user
        await db.user.update(
            where={"id": user_id},
            data={"status": "online"}
        )

        return {"message": "User activated successfully"}

    except HTTPException:
        raise
    except PrismaError as e:
        logger.error(f"Database error in activate_user: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in activate_user: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
        )


@router.post("/users/{user_id}/deactivate")
async def deactivate_user(
    user_id: str,
    current_user: dict = Depends(require_admin),
    db: Prisma = Depends(get_db)
):
    """Deactivate a user account."""
    try:
        # Get user
        user = await db.user.find_unique(where={"id": user_id})
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )

        # Deactivate user
        await db.user.update(
            where={"id": user_id},
            data={"status": "offline"}
        )

        return {"message": "User deactivated successfully"}

    except HTTPException:
        raise
    except PrismaError as e:
        logger.error(f"Database error in deactivate_user: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in deactivate_user: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
        )