"""Users API endpoints with Clerk authentication and Prisma."""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from prisma import Prisma

from app.core.database import get_db
from app.core.logging import logger
from app.core.clerk_auth import get_current_user
from app.core.error_handlers import create_success_response, APIError
from app.core.cache import get_cached_user_data, cache_user_data, invalidate_user_cache

router = APIRouter()


@router.get("/me")
async def get_current_user_info(
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Get current user information with caching."""
    try:
        user_id = current_user["user_id"]
        
        # Try to get from cache first
        cached_user = await get_cached_user_data(user_id)
        if cached_user:
            logger.debug(f"Cache hit for user {user_id}")
            return create_success_response(
                data=cached_user,
                message="User information retrieved from cache"
            )
        
        # Get user from database
        user = await db.user.find_unique(where={"id": user_id})
        
        if not user:
            raise APIError(
                message="User not found",
                error_code="USER_NOT_FOUND",
                status_code=status.HTTP_404_NOT_FOUND,
                hint="The user account may have been deleted or the ID is invalid."
            )
        
        # Convert to dict and cache
        user_data = {
            "id": user.id,
            "email": user.email,
            "fullName": user.fullName,
            "avatarUrl": user.avatarUrl,
            "status": user.status,
            "createdAt": user.createdAt.isoformat(),
            "updatedAt": user.updatedAt.isoformat()
        }
        
        # Cache the user data for 10 minutes
        await cache_user_data(user_id, user_data, ttl=600)
        logger.debug(f"Cached user data for {user_id}")
        
        return create_success_response(
            data=user_data,
            message="User information retrieved successfully"
        )
    
    except APIError:
        raise
    except Exception as e:
        logger.error("Failed to get current user", error=str(e), user_id=current_user.get("user_id"))
        raise APIError(
            message="Failed to retrieve user information",
            error_code="USER_FETCH_ERROR",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            hint="Database connection or query failed. Please try again.",
            details={"user_id": current_user.get("user_id")}
        )


@router.get("/")
async def list_users(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    search: Optional[str] = Query(None, max_length=255),
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """List users with pagination and filtering."""
    try:
        # Build where clause
        where_clause = {}
        
        if search:
            where_clause = {
                "OR": [
                    {"fullName": {"contains": search, "mode": "insensitive"}},
                    {"email": {"contains": search, "mode": "insensitive"}},
                    {"username": {"contains": search, "mode": "insensitive"}}
                ]
            }
        
        # Get total count
        total = await db.user.count(where=where_clause)
        
        # Get users with pagination
        skip = (page - 1) * size
        users = await db.user.find_many(
            where=where_clause,
            skip=skip,
            take=size,
            order={"createdAt": "desc"}
        )
        
        # Calculate pages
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
                "created_at": user.createdAt.isoformat()
            })
        
        return {
            "users": users_data,
            "total": total,
            "page": page,
            "size": size,
            "pages": pages
        }
    
    except Exception as e:
        logger.error("Failed to list users", error=str(e), user_id=current_user["user_id"])
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to list users"
        )


@router.get("/search")
async def search_users(
    q: str = Query(..., min_length=1, max_length=100, description="Search query"),
    limit: int = Query(10, ge=1, le=20, description="Maximum number of results"),
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Search users for mentions autocomplete."""
    try:
        if len(q.strip()) < 1:
            return {
                "users": [],
                "total": 0,
                "query": q
            }
        
        # Search users by username or email
        users = await db.user.find_many(
            where={
                "OR": [
                    {"username": {"contains": q, "mode": "insensitive"}},
                    {"email": {"contains": q, "mode": "insensitive"}},
                    {"fullName": {"contains": q, "mode": "insensitive"}}
                ]
            },
            take=limit,
            order={"username": "asc"}
        )
        
        # Convert to response format
        user_responses = []
        for user in users:
            user_responses.append({
                "id": user.id,
                "username": user.username,
                "email": user.email,
                "fullName": user.fullName,
                "avatarUrl": user.avatarUrl,
                "status": user.status
            })
        
        return {
            "users": user_responses,
            "total": len(user_responses),
            "query": q
        }
        
    except Exception as e:
        logger.error("Database error searching users", error=str(e), query=q)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to search users"
        )


@router.get("/{user_id}")
async def get_user(
    user_id: str,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Get user by ID."""
    try:
        user = await db.user.find_unique(where={"id": user_id})
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        return {
            "id": user.id,
            "clerk_id": user.clerkId,
            "email": user.email,
            "username": user.username,
            "full_name": user.fullName,
            "avatar_url": user.avatarUrl,
            "bio": user.bio,
            "phone": user.phone,
            "timezone": user.timezone,
            "status": user.status,
            "last_seen": user.lastSeen.isoformat() if user.lastSeen else None,
            "last_login": user.lastLogin.isoformat() if user.lastLogin else None,
            "created_at": user.createdAt.isoformat(),
            "updated_at": user.updatedAt.isoformat()
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to get user", error=str(e), user_id=user_id, current_user_id=current_user["user_id"])
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get user"
        )


@router.put("/{user_id}")
async def update_user(
    user_id: str,
    user_data: dict,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Update user information."""
    try:
        # Check if user exists
        user = await db.user.find_unique(where={"id": user_id})
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        # Users can only update their own profile
        if current_user["user_id"] != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied"
            )
        
        # Prepare update data
        update_data = {}
        allowed_fields = ["username", "fullName", "avatarUrl", "bio", "phone", "timezone", "status"]
        
        for field in allowed_fields:
            if field in user_data:
                update_data[field] = user_data[field]
        
        if not update_data:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No valid fields to update"
            )
        
        # Update user
        updated_user = await db.user.update(
            where={"id": user_id},
            data=update_data
        )
        
        # User updated successfully
        
        return {
            "id": updated_user.id,
            "clerk_id": updated_user.clerkId,
            "email": updated_user.email,
            "username": updated_user.username,
            "full_name": updated_user.fullName,
            "avatar_url": updated_user.avatarUrl,
            "bio": updated_user.bio,
            "phone": updated_user.phone,
            "timezone": updated_user.timezone,
            "status": updated_user.status,
            "last_seen": updated_user.lastSeen.isoformat() if updated_user.lastSeen else None,
            "last_login": updated_user.lastLogin.isoformat() if updated_user.lastLogin else None,
            "created_at": updated_user.createdAt.isoformat(),
            "updated_at": updated_user.updatedAt.isoformat()
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to update user", error=str(e), user_id=user_id, current_user_id=current_user["user_id"])
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update user"
        )


@router.get("/{user_id}/workspaces")
async def get_user_workspaces(
    user_id: str,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Get user's workspaces."""
    try:
        # Check if user exists
        user = await db.user.find_unique(where={"id": user_id})
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        # Users can only view their own workspaces
        if current_user["user_id"] != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied"
            )
        
        # Get user workspaces
        user_workspaces = await db.userworkspace.find_many(
            where={"userId": user_id, "isActive": True},
            include={"workspace": True}
        )
        
        workspaces_data = []
        for uw in user_workspaces:
            workspaces_data.append({
                "id": uw.workspace.id,
                "name": uw.workspace.name,
                "slug": uw.workspace.slug,
                "description": uw.workspace.description,
                "role": uw.role,
                "joined_at": uw.joinedAt.isoformat(),
                "is_active": uw.isActive
            })
        
        return {"workspaces": workspaces_data}
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to get user workspaces", error=str(e), user_id=user_id, current_user_id=current_user["user_id"])
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get user workspaces"
        )


@router.get("/{user_id}/tickets")
async def get_user_tickets(
    user_id: str,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Get user's tickets."""
    try:
        # Check if user exists
        user = await db.user.find_unique(where={"id": user_id})
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        # Users can only view their own tickets
        if current_user["user_id"] != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied"
            )
        
        # Get tickets created by user
        created_tickets = await db.ticket.find_many(
            where={"createdById": user_id},
            order={"createdAt": "desc"}
        )
        
        # Get tickets assigned to user
        assigned_tickets = await db.ticket.find_many(
            where={"assignees": {"some": {"userId": user_id}}},
            order={"createdAt": "desc"}
        )
        
        # Format created tickets
        created_tickets_data = []
        for ticket in created_tickets:
            created_tickets_data.append({
                "id": ticket.id,
                "title": ticket.title,
                "status": ticket.status,
                "priority": ticket.priority,
                "category": ticket.category,
                "created_at": ticket.createdAt.isoformat(),
                "due_date": ticket.dueDate.isoformat() if ticket.dueDate else None,
                "is_overdue": ticket.isOverdue
            })
        
        # Format assigned tickets
        assigned_tickets_data = []
        for ticket in assigned_tickets:
            assigned_tickets_data.append({
                "id": ticket.id,
                "title": ticket.title,
                "status": ticket.status,
                "priority": ticket.priority,
                "category": ticket.category,
                "created_at": ticket.createdAt.isoformat(),
                "due_date": ticket.dueDate.isoformat() if ticket.dueDate else None,
                "is_overdue": ticket.isOverdue
            })
        
        return {
            "created_tickets": created_tickets_data,
            "assigned_tickets": assigned_tickets_data
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to get user tickets", error=str(e), user_id=user_id, current_user_id=current_user["user_id"])
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get user tickets"
        )


@router.get("/search")
async def search_users(
    q: str = Query(..., min_length=1, max_length=100, description="Search query"),
    limit: int = Query(10, ge=1, le=20, description="Maximum number of results"),
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Search users for mentions autocomplete."""
    try:
        if len(q.strip()) < 1:
            return {
                "users": [],
                "total": 0,
                "query": q
            }
        
        # Search users by username or email
        users = await db.user.find_many(
            where={
                "OR": [
                    {"username": {"contains": q, "mode": "insensitive"}},
                    {"email": {"contains": q, "mode": "insensitive"}},
                    {"fullName": {"contains": q, "mode": "insensitive"}}
                ]
            },
            take=limit,
            order={"username": "asc"}
        )
        
        # Convert to response format
        user_responses = []
        for user in users:
            user_responses.append({
                "id": user.id,
                "username": user.username,
                "email": user.email,
                "fullName": user.fullName,
                "avatarUrl": user.avatarUrl,
                "status": user.status
            })
        
        return {
            "users": user_responses,
            "total": len(user_responses),
            "query": q
        }
        
    except Exception as e:
        logger.error("Database error searching users", error=str(e), query=q)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to search users"
        )