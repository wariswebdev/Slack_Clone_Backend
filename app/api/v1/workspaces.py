"""Workspaces API endpoints with Clerk authentication and Prisma."""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from prisma import Prisma
from prisma.errors import PrismaError

from app.core.database import get_db
from app.core.logging import logger
from app.core.clerk_auth import get_current_user
from app.schemas.workspace import WorkspaceResponse, WorkspaceCreate, WorkspaceListResponse

router = APIRouter()


@router.get("/", response_model=WorkspaceListResponse)
async def list_workspaces(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    search: Optional[str] = Query(None, max_length=255),
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """List workspaces accessible to the current user."""
    try:
        # Build where clause for user's workspaces
        where_clause = {
            "members": {
                "some": {
                    "userId": current_user["user_id"],
                    "isActive": True
                }
            }
        }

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
                "members": {
                    "where": {"userId": current_user["user_id"]},
                    "include": {"user": True}
                }
            },
            order={"createdAt": "desc"},
            skip=skip,
            take=size
        )
        
        # Get total count
        total = await db.workspace.count(where=where_clause)
        pages = (total + size - 1) // size
        
        # Format response
        workspace_responses = []
        for workspace in workspaces:
            user_workspace = workspace.members[0] if workspace.members else None
            # Manually count members for this workspace
            member_count = await db.userworkspace.count(
                where={"workspaceId": workspace.id, "isActive": True}
            )
            workspace_responses.append(WorkspaceResponse(
                id=workspace.id,
                name=workspace.name,
                description=workspace.description,
                slug=workspace.slug,
                is_active=workspace.isActive,
                allow_guest_access=workspace.allowGuestAccess,
                require_approval=workspace.requireApproval,
                owner_id=workspace.ownerId,
                member_count=member_count,
                created_at=workspace.createdAt.isoformat(),
                updated_at=workspace.updatedAt.isoformat()
            ))
        
        return WorkspaceListResponse(
            workspaces=workspace_responses,
            total=total,
            page=page,
            size=size,
            pages=pages,
            has_more=page < pages
        )

    except PrismaError as e:
        logger.error(f"Database error in list_workspaces: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in list_workspaces: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
    )


@router.post("/", response_model=WorkspaceResponse, status_code=status.HTTP_201_CREATED)
async def create_workspace(
    workspace_data: WorkspaceCreate,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Create a new workspace."""
    try:
        # Check if slug is already taken
        existing_workspace = await db.workspace.find_unique(
            where={"slug": workspace_data.slug}
        )
        
        if existing_workspace:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Workspace slug already exists"
            )
        
        # Create workspace
        workspace = await db.workspace.create(
            data={
                "name": workspace_data.name,
                "description": workspace_data.description,
                "slug": workspace_data.slug,
                "allowGuestAccess": workspace_data.allow_guest_access,
                "requireApproval": workspace_data.require_approval,
                "ownerId": current_user["user_id"]
            },
            include={}
        )

        # Add creator as admin member
        await db.userworkspace.create(
            data={
                "userId": current_user["user_id"],
                "workspaceId": workspace.id,
                "role": "ADMIN",
                "isActive": True
            }
        )
        
        return WorkspaceResponse(
            id=workspace.id,
            name=workspace.name,
            description=workspace.description,
            slug=workspace.slug,
            is_active=workspace.isActive,
            allow_guest_access=workspace.allowGuestAccess,
            require_approval=workspace.requireApproval,
            owner_id=workspace.ownerId,
            member_count=1,  # Just the creator
            created_at=workspace.createdAt.isoformat(),
            updated_at=workspace.updatedAt.isoformat()
        )

    except HTTPException:
        raise
    except PrismaError as e:
        logger.error(f"Database error in create_workspace: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in create_workspace: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
    )


@router.get("/{workspace_id}", response_model=WorkspaceResponse)
async def get_workspace(
    workspace_id: str,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Get a specific workspace by ID."""
    try:
        # Get workspace
        workspace = await db.workspace.find_unique(
            where={"id": workspace_id},
            include={}
        )
        
        if not workspace:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Workspace not found"
            )
        
        # Check if user has access to this workspace
        user_workspace = await db.userworkspace.find_first(
            where={
                "userId": current_user["user_id"],
                "workspaceId": workspace_id,
                "isActive": True
            }
        )

        if not user_workspace:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this workspace"
            )
        
        return WorkspaceResponse(
            id=workspace.id,
            name=workspace.name,
            description=workspace.description,
            slug=workspace.slug,
            is_active=workspace.isActive,
            allow_guest_access=workspace.allowGuestAccess,
            require_approval=workspace.requireApproval,
            owner_id=workspace.ownerId,
            member_count=1,  # Default for single workspace
            created_at=workspace.createdAt.isoformat(),
            updated_at=workspace.updatedAt.isoformat()
        )

    except HTTPException:
        raise
    except PrismaError as e:
        logger.error(f"Database error in get_workspace: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in get_workspace: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
    )


@router.put("/{workspace_id}", response_model=WorkspaceResponse)
async def update_workspace(
    workspace_id: str,
    workspace_data: dict,  # Would need WorkspaceUpdate schema
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Update a workspace."""
    try:
        # Get existing workspace
        workspace = await db.workspace.find_unique(
            where={"id": workspace_id}
        )
        
        if not workspace:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Workspace not found"
            )
        
        # Check if user is owner or admin
        user_workspace = await db.userworkspace.find_first(
            where={
                "userId": current_user["user_id"],
                "workspaceId": workspace_id,
                "isActive": True,
                "role": {"in": ["ADMIN", "SUPER_ADMIN"]}
            }
        )

        if not user_workspace and workspace.ownerId != current_user["user_id"]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only workspace owners and admins can update workspace settings"
            )

        # Build update data
        update_data = {}
        if "name" in workspace_data:
            update_data["name"] = workspace_data["name"]
        if "description" in workspace_data:
            update_data["description"] = workspace_data["description"]
        if "is_active" in workspace_data:
            update_data["isActive"] = workspace_data["is_active"]
        if "allow_guest_access" in workspace_data:
            update_data["allowGuestAccess"] = workspace_data["allow_guest_access"]
        if "require_approval" in workspace_data:
            update_data["requireApproval"] = workspace_data["require_approval"]

        # Update workspace
        updated_workspace = await db.workspace.update(
            where={"id": workspace_id},
            data=update_data,
            include={}
        )
        
        return WorkspaceResponse(
            id=updated_workspace.id,
            name=updated_workspace.name,
            description=updated_workspace.description,
            slug=updated_workspace.slug,
            is_active=updated_workspace.isActive,
            allow_guest_access=updated_workspace.allowGuestAccess,
            require_approval=updated_workspace.requireApproval,
            owner_id=updated_workspace.ownerId,
            member_count=updated_workspace._count["userWorkspaces"],
            created_at=updated_workspace.createdAt.isoformat(),
            updated_at=updated_workspace.updatedAt.isoformat()
        )

    except HTTPException:
        raise
    except PrismaError as e:
        logger.error(f"Database error in update_workspace: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in update_workspace: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
    )


@router.delete("/{workspace_id}")
async def delete_workspace(
    workspace_id: str,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Delete a workspace (only owner can delete)."""
    try:
        # Get existing workspace
        workspace = await db.workspace.find_unique(
            where={"id": workspace_id}
        )
        
        if not workspace:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Workspace not found"
            )
        
        # Check if user is the owner
        if workspace.ownerId != current_user["user_id"]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only workspace owners can delete workspaces"
            )

        # Delete workspace (cascade will handle related records)
        await db.workspace.delete(where={"id": workspace_id})
        
        return {"message": "Workspace deleted successfully"}

    except HTTPException:
        raise
    except PrismaError as e:
        logger.error(f"Database error in delete_workspace: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in delete_workspace: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
        )


@router.get("/{workspace_id}/members")
async def get_workspace_members(
    workspace_id: str,
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=100),
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Get members of a workspace."""
    try:
        # Check if user has access to this workspace
        user_workspace = await db.userworkspace.find_first(
            where={
                "userId": current_user["user_id"],
                "workspaceId": workspace_id,
                "isActive": True
            }
        )

        if not user_workspace:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this workspace"
            )

        # Get workspace members
        skip = (page - 1) * size
        members = await db.userworkspace.find_many(
            where={"workspaceId": workspace_id, "isActive": True},
            include={"user": True},
            order={"joinedAt": "asc"},
            skip=skip,
            take=size
        )

        # Get total count
        total = await db.userworkspace.count(
            where={"workspaceId": workspace_id, "isActive": True}
        )

        # Calculate pages
        pages = (total + size - 1) // size

        # Format response
        members_data = []
        for member in members:
            members_data.append({
                "id": member.id,
                "user_id": member.userId,
                "workspace_id": member.workspaceId,
                "role": member.role,
                "joined_at": member.joinedAt.isoformat(),
                "is_active": member.isActive,
                "user": {
                    "id": member.user.id,
                    "email": member.user.email,
                    "username": member.user.username,
                    "full_name": member.user.fullName,
                    "avatar_url": member.user.avatarUrl,
                    "status": member.user.status,
                    "last_seen": member.user.lastSeen.isoformat() if member.user.lastSeen else None
                }
            })

        return {
            "members": members_data,
            "total": total,
            "page": page,
            "size": size,
            "pages": pages,
            "has_more": page < pages
        }

    except HTTPException:
        raise
    except PrismaError as e:
        logger.error(f"Database error in get_workspace_members: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in get_workspace_members: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
        )