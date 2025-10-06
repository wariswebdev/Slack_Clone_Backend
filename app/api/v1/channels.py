"""Channels API endpoints with Clerk authentication and Prisma."""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from prisma import Prisma
from prisma.errors import PrismaError

from app.core.database import get_db
from app.core.logging import logger
from app.core.clerk_auth import get_current_user
from app.core.cache import get_cached_channel_data, cache_channel_data, invalidate_channel_cache
from app.schemas.workspace import (
    ChannelResponse, ChannelCreate, ChannelListResponse, 
    ChannelTicketLinkCreate, ChannelTicketLinkResponse, ChannelLinkedTicketsResponse
)

router = APIRouter()

# Superadmin email constant
SUPERADMIN_EMAIL = "abdullah.bajwa.co@gmail.com"


def is_superadmin(current_user: dict) -> bool:
    """Check if the current user is a superadmin."""
    return current_user.get("email") == SUPERADMIN_EMAIL


@router.get("/", response_model=ChannelListResponse)
async def list_channels(
    workspace_id: str = Query(..., description="Workspace ID"),
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    search: Optional[str] = Query(None, max_length=255),
    channel_type: Optional[str] = Query(None, pattern="^(public|private|dm)$"),
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """List channels in workspace."""
    try:
        # Check if user has access to workspace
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

        # Build where clause
        where_clause = {"workspaceId": workspace_id}
        
        if search:
            where_clause["OR"] = [
                {"name": {"contains": search, "mode": "insensitive"}},
                {"description": {"contains": search, "mode": "insensitive"}}
            ]
        
        if channel_type:
            where_clause["channelType"] = channel_type
        
        # For private channels, only show channels user is member of (unless superadmin)
        if not is_superadmin(current_user):
            if channel_type == "private" or not channel_type:
                user_channel_ids = [
                    member.channelId for member in await db.channelmember.find_many(
                        where={"userId": current_user["user_id"]}
                    )
                ]
                if channel_type == "private":
                    where_clause["id"] = {"in": user_channel_ids}
                else:
                    # Show public channels and private channels user is member of
                    where_clause["OR"] = [
                        {"channelType": "public"},
                        {"id": {"in": user_channel_ids}}
                    ]

        # Get total count
        total = await db.channel.count(where=where_clause)
        
        # Apply pagination
        skip = (page - 1) * size
        channels = await db.channel.find_many(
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
        
        # Calculate pages
        pages = (total + size - 1) // size
        
        # Format response
        channel_responses = []
        for channel in channels:
            # Get member count
            member_count = await db.channelmember.count(
                where={"channelId": channel.id}
            )
            
            channel_responses.append(ChannelResponse(
                id=channel.id,
                name=channel.name,
                description=channel.description,
                channel_type=channel.channelType,
                is_private=channel.isPrivate,
                allow_file_sharing=channel.allowFileSharing,
                allow_threads=channel.allowThreads,
                allow_reactions=channel.allowReactions,
                workspace_id=channel.workspaceId,
                created_by=channel.createdBy,
                is_archived=channel.isArchived,
                member_count=member_count,
                created_at=channel.createdAt.isoformat(),
                updated_at=channel.updatedAt.isoformat()
            ))
        
        return ChannelListResponse(
            channels=channel_responses,
            total=total,
            page=page,
            size=size,
            pages=pages,
            has_more=page < pages
        )

    except HTTPException:
        raise
    except PrismaError as e:
        logger.error(f"Database error in list_channels: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in list_channels: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
        )


@router.post("/", response_model=ChannelResponse, status_code=status.HTTP_201_CREATED)
async def create_channel(
    channel_data: ChannelCreate,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Create a new channel."""
    try:
        # Check if workspace exists and user has access
        workspace = await db.workspace.find_unique(
            where={"id": channel_data.workspace_id}
        )
        
        if not workspace:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Workspace not found"
            )
        
        # Check if user has access to workspace
        user_workspace = await db.userworkspace.find_first(
            where={
                "userId": current_user["user_id"],
                "workspaceId": channel_data.workspace_id,
                "isActive": True
            }
        )
        
        if not user_workspace:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this workspace"
            )
        
        # Check if channel name already exists in workspace
        existing_channel = await db.channel.find_first(
            where={
                "name": channel_data.name,
                "workspaceId": channel_data.workspace_id
            }
        )
        
        if existing_channel:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Channel name already exists in this workspace"
            )
        
        # Create channel
        channel = await db.channel.create(
            data={
                "name": channel_data.name,
                "description": channel_data.description,
                "channelType": channel_data.channel_type,
                "isPrivate": channel_data.is_private,
                "allowFileSharing": channel_data.allow_file_sharing,
                "allowThreads": channel_data.allow_threads,
                "allowReactions": channel_data.allow_reactions,
                "workspaceId": channel_data.workspace_id,
                "createdBy": current_user["user_id"]
            }
        )
        
        # Add creator as admin member
        await db.channelmember.create(
            data={
                "channelId": channel.id,
                "userId": current_user["user_id"],
                "isAdmin": True
            }
        )
        
        # Add specified members to the channel
        member_count = 1  # Start with creator
        if channel_data.members:
            # Filter out the creator to avoid duplicate member entries
            members_to_add = [user_id for user_id in channel_data.members if user_id != current_user["user_id"]]
            for user_id in members_to_add:
                try:
                    # Validate user exists
                    user = await db.user.find_unique(where={"id": user_id})
                    if not user:
                        logger.warning(f"User {user_id} not found, skipping member addition")
                        continue
                    
                    # Add member to channel
                    await db.channelmember.create(
                        data={
                            "channelId": channel.id,
                            "userId": user_id,
                            "isAdmin": False
                        }
                    )
                    
                    # Send notification to the added user
                    try:
                        from app.services.notification_service import get_notification_service
                        notification_service = get_notification_service(db)
                        
                        await notification_service.create_notification(
                            user_id=user_id,
                            notification_type="channel_member_added",
                            title="You've been added to a new channel",
                            message=f"You've been added to #{channel.name}",
                            entity_id=channel.id,
                            entity_type="channel"
                        )
                        
                        logger.info(f"Sent channel creation notification to user {user_id} for channel {channel.id}")
                        
                    except Exception as e:
                        logger.error(f"Failed to send channel creation notification: {str(e)}")
                        # Don't fail the request if notification fails
                    
                    member_count += 1
                except HTTPException:
                    # Skip invalid users but continue with others
                    logger.warning(f"Skipping invalid user {user_id} for channel {channel.id}")
                    continue
                except Exception as e:
                    # Handle unique constraint violations and other errors
                    if "Unique constraint failed" in str(e):
                        logger.warning(f"User {user_id} is already a member of channel {channel.id}, skipping")
                    else:
                        logger.error(f"Failed to add user {user_id} to channel {channel.id}: {str(e)}")
                    continue
        
        return ChannelResponse(
            id=channel.id,
            name=channel.name,
            description=channel.description,
            channel_type=channel.channelType,
            is_private=channel.isPrivate,
            allow_file_sharing=channel.allowFileSharing,
            allow_threads=channel.allowThreads,
            allow_reactions=channel.allowReactions,
            workspace_id=channel.workspaceId,
            created_by=channel.createdBy,
            is_archived=channel.isArchived,
            member_count=member_count,
            created_at=channel.createdAt.isoformat(),
            updated_at=channel.updatedAt.isoformat()
        )

    except HTTPException:
        raise
    except PrismaError as e:
        logger.error(f"Database error in create_channel: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in create_channel: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
        )


@router.get("/{channel_id}", response_model=ChannelResponse)
async def get_channel(
    channel_id: str,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Get channel by ID."""
    try:
        # Get channel
        channel = await db.channel.find_unique(
            where={"id": channel_id},
            include={"workspace": True}
        )
        
        if not channel:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Channel not found"
            )
        
        # Check if user has access to workspace
        user_workspace = await db.userworkspace.find_first(
            where={
                "userId": current_user["user_id"],
                "workspaceId": channel.workspaceId,
                "isActive": True
            }
        )
        
        if not user_workspace:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this workspace"
            )
        
        # Get member count
        member_count = await db.channelmember.count(
            where={"channelId": channel.id}
        )
        
        return ChannelResponse(
            id=channel.id,
            name=channel.name,
            description=channel.description,
            channel_type=channel.channelType,
            allow_file_sharing=channel.allowFileSharing,
            allow_threads=channel.allowThreads,
            allow_reactions=channel.allowReactions,
            workspace_id=channel.workspaceId,
            created_by=channel.createdBy,
            is_archived=channel.isArchived,
            member_count=member_count,
            created_at=channel.createdAt.isoformat(),
            updated_at=channel.updatedAt.isoformat()
        )

    except HTTPException:
        raise
    except PrismaError as e:
        logger.error(f"Database error in get_channel: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in get_channel: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
        )


@router.put("/{channel_id}", response_model=ChannelResponse)
async def update_channel(
    channel_id: str,
    channel_data: dict,  # Would need ChannelUpdate schema
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Update channel."""
    try:
        # Get existing channel
        channel = await db.channel.find_unique(
            where={"id": channel_id},
            include={"workspace": True}
        )
        
        if not channel:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Channel not found"
            )
        
        # Check if user is channel admin or workspace owner
        is_channel_admin = await db.channelmember.find_first(
            where={
                "channelId": channel_id,
                "userId": current_user["user_id"],
                "isAdmin": True
            }
        )
        
        is_workspace_owner = channel.workspace.ownerId == current_user["user_id"]
        
        if not (is_channel_admin or is_workspace_owner):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only channel admins or workspace owners can update channels"
            )
        
        # Check if new name already exists in workspace (if being changed)
        if "name" in channel_data and channel_data["name"] != channel.name:
            existing_channel = await db.channel.find_first(
                where={
                    "name": channel_data["name"],
                    "workspaceId": channel.workspaceId
                }
            )
            
            if existing_channel:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Channel name already exists in this workspace"
                )
        
        # Build update data
        update_data = {}
        field_mapping = {
            "name": "name",
            "description": "description",
            "channel_type": "channelType",
            "is_archived": "isArchived",
            "allow_file_sharing": "allowFileSharing",
            "allow_threads": "allowThreads",
            "allow_reactions": "allowReactions"
        }
        
        for key, value in channel_data.items():
            if key in field_mapping and value is not None:
                update_data[field_mapping[key]] = value
        
        # Update channel
        updated_channel = await db.channel.update(
            where={"id": channel_id},
            data=update_data
        )
        
        # Get member count
        member_count = await db.channelmember.count(
            where={"channelId": channel.id}
        )
        
        return ChannelResponse(
            id=updated_channel.id,
            name=updated_channel.name,
            description=updated_channel.description,
            channel_type=updated_channel.channelType,
            allow_file_sharing=updated_channel.allowFileSharing,
            allow_threads=updated_channel.allowThreads,
            allow_reactions=updated_channel.allowReactions,
            workspace_id=updated_channel.workspaceId,
            created_by=updated_channel.createdBy,
            is_archived=updated_channel.isArchived,
            member_count=member_count,
            created_at=updated_channel.createdAt.isoformat(),
            updated_at=updated_channel.updatedAt.isoformat()
        )

    except HTTPException:
        raise
    except PrismaError as e:
        logger.error(f"Database error in update_channel: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in update_channel: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
        )


@router.delete("/{channel_id}")
async def delete_channel(
    channel_id: str,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Delete channel."""
    try:
        # Get existing channel
        channel = await db.channel.find_unique(
            where={"id": channel_id},
            include={"workspace": True}
        )
        
        if not channel:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Channel not found"
            )
        
        # Only workspace owner can delete channels
        if channel.workspace.ownerId != current_user["user_id"]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only workspace owners can delete channels"
            )
        
        # Delete channel (cascade will handle related records)
        await db.channel.delete(where={"id": channel_id})
        
        return {"message": "Channel deleted successfully"}

    except HTTPException:
        raise
    except PrismaError as e:
        logger.error(f"Database error in delete_channel: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in delete_channel: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
        )


@router.post("/{channel_id}/tickets", response_model=ChannelTicketLinkResponse, status_code=status.HTTP_201_CREATED)
async def link_ticket_to_channel(
    channel_id: str,
    link_data: ChannelTicketLinkCreate,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Link a ticket to a channel."""
    try:
        # Check if channel exists and user has access
        channel = await db.channel.find_unique(
            where={"id": channel_id},
            include={"workspace": True}
        )
        
        if not channel:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Channel not found"
            )
        
        # Check if user has access to workspace
        user_workspace = await db.userworkspace.find_first(
            where={
                "userId": current_user["user_id"],
                "workspaceId": channel.workspaceId,
                "isActive": True
            }
        )
        
        if not user_workspace and not is_superadmin(current_user):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this workspace"
            )
        
        # Check if ticket exists and user has access
        ticket = await db.ticket.find_unique(
            where={"id": link_data.ticket_id}
        )
        
        if not ticket:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Ticket not found"
            )
        
        # Check if link already exists
        existing_link = await db.ticketchannel.find_first(
            where={
                "ticketId": link_data.ticket_id,
                "channelId": channel_id
            }
        )
        
        if existing_link:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Ticket is already linked to this channel"
            )
        
        # Create the link
        link = await db.ticketchannel.create(
            data={
                "ticketId": link_data.ticket_id,
                "channelId": channel_id
            }
        )
        
        return ChannelTicketLinkResponse(
            id=link.id,
            ticket_id=link.ticketId,
            channel_id=link.channelId,
            created_at=link.createdAt.isoformat()
        )
        
    except HTTPException:
        raise
    except PrismaError as e:
        logger.error(f"Database error in link_ticket_to_channel: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in link_ticket_to_channel: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
        )


@router.get("/{channel_id}/members")
async def get_channel_members(
    channel_id: str,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Get all members of a channel."""
    try:
        # Check if channel exists and user has access
        channel = await db.channel.find_unique(
            where={"id": channel_id},
            include={"workspace": True}
        )
        
        if not channel:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Channel not found"
            )
        
        # Check if user has access to workspace
        user_workspace = await db.userworkspace.find_first(
            where={
                "userId": current_user["user_id"],
                "workspaceId": channel.workspaceId,
                "isActive": True
            }
        )
        
        if not user_workspace and not is_superadmin(current_user):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this channel"
            )
        
        # Get channel members
        members = await db.channelmember.find_many(
            where={"channelId": channel_id},
            include={"user": True}
        )
        
        return {
            "members": [
                {
                    "id": member.id,
                    "userId": member.userId,
                    "isAdmin": member.isAdmin,
                    "joinedAt": member.joinedAt.isoformat(),
                    "user": {
                        "id": member.user.id,
                        "email": member.user.email,
                        "fullName": member.user.fullName,
                        "avatarUrl": member.user.avatarUrl,
                        "status": member.user.status
                    }
                }
                for member in members
            ]
        }
        
    except HTTPException:
        raise
    except PrismaError as e:
        logger.error(f"Database error in get_channel_members: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in get_channel_members: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
        )


@router.post("/{channel_id}/members")
async def add_channel_member(
    channel_id: str,
    user_id: str,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Add a member to a channel."""
    try:
        # Check if channel exists and user has access
        channel = await db.channel.find_unique(
            where={"id": channel_id},
            include={"workspace": True}
        )
        
        if not channel:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Channel not found"
            )
        
        # Check if user has access to workspace
        user_workspace = await db.userworkspace.find_first(
            where={
                "userId": current_user["user_id"],
                "workspaceId": channel.workspaceId,
                "isActive": True
            }
        )
        
        if not user_workspace and not is_superadmin(current_user):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this channel"
            )
        
        # Check if user to be added exists
        user_to_add = await db.user.find_unique(where={"id": user_id})
        if not user_to_add:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        # Check if user is already a member
        existing_member = await db.channelmember.find_first(
            where={
                "channelId": channel_id,
                "userId": user_id
            }
        )
        
        if existing_member:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="User is already a member of this channel"
            )
        
        # Add member to channel
        member = await db.channelmember.create(
            data={
                "channelId": channel_id,
                "userId": user_id,
                "isAdmin": False
            }
        )
        
        # Send notification to the added user
        try:
            from app.services.notification_service import get_notification_service
            notification_service = get_notification_service(db)
            
            await notification_service.create_notification(
                user_id=user_id,
                notification_type="channel_member_added",
                title="You've been added to a channel",
                message=f"You've been added to #{channel.name}",
                entity_id=channel_id,
                entity_type="channel"
            )
            
            logger.info(f"Sent channel membership notification to user {user_id} for channel {channel_id}")
            
        except Exception as e:
            logger.error(f"Failed to send channel membership notification: {str(e)}")
            # Don't fail the request if notification fails
        
        return {
            "id": member.id,
            "userId": member.userId,
            "isAdmin": member.isAdmin,
            "joinedAt": member.joinedAt.isoformat()
        }
        
    except HTTPException:
        raise
    except PrismaError as e:
        logger.error(f"Database error in add_channel_member: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in add_channel_member: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
        )


@router.delete("/{channel_id}/members/{user_id}")
async def remove_channel_member(
    channel_id: str,
    user_id: str,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Remove a member from a channel."""
    try:
        # Check if channel exists and user has access
        channel = await db.channel.find_unique(
            where={"id": channel_id},
            include={"workspace": True}
        )
        
        if not channel:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Channel not found"
            )
        
        # Check if user has access to workspace
        user_workspace = await db.userworkspace.find_first(
            where={
                "userId": current_user["user_id"],
                "workspaceId": channel.workspaceId,
                "isActive": True
            }
        )
        
        if not user_workspace and not is_superadmin(current_user):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this channel"
            )
        
        # Check if member exists
        member = await db.channelmember.find_first(
            where={
                "channelId": channel_id,
                "userId": user_id
            }
        )
        
        if not member:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User is not a member of this channel"
            )
        
        # Remove member from channel
        await db.channelmember.delete(
            where={"id": member.id}
        )
        
        return {"message": "Member removed from channel successfully"}
        
    except HTTPException:
        raise
    except PrismaError as e:
        logger.error(f"Database error in remove_channel_member: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in remove_channel_member: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
        )


@router.get("/{channel_id}/tickets", response_model=ChannelLinkedTicketsResponse)
async def get_channel_linked_tickets(
    channel_id: str,
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    status_filter: Optional[str] = Query(None, pattern="^(pending|in_progress|submitted|approved|rejected|cancelled)$"),
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Get tickets linked to a channel."""
    try:
        # Check if channel exists and user has access
        channel = await db.channel.find_unique(
            where={"id": channel_id},
            include={"workspace": True}
        )
        
        if not channel:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Channel not found"
            )
        
        # Check if user has access to workspace
        user_workspace = await db.userworkspace.find_first(
            where={
                "userId": current_user["user_id"],
                "workspaceId": channel.workspaceId,
                "isActive": True
            }
        )
        
        if not user_workspace and not is_superadmin(current_user):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this workspace"
            )
        
        # Build where clause for tickets
        where_clause = {
            "linkedChannels": {
                "some": {
                    "channelId": channel_id
                }
            }
        }
        
        if status_filter:
            where_clause["status"] = status_filter
        
        # Get total count
        total = await db.ticket.count(where=where_clause)
        
        # Apply pagination
        skip = (page - 1) * size
        tickets = await db.ticket.find_many(
            where=where_clause,
            include={
                "createdBy": True,
                "assignees": {"include": {"user": True}},
                "workspace": True
            },
            order={"createdAt": "desc"},
            skip=skip,
            take=size
        )
        
        # Calculate pages
        pages = (total + size - 1) // size
        
        # Format response
        ticket_responses = []
        for ticket in tickets:
            ticket_responses.append({
                "id": ticket.id,
                "title": ticket.title,
                "description": ticket.description,
                "status": ticket.status,
                "priority": ticket.priority,
                "category": ticket.category,
                "tags": ticket.tags,
                "due_date": ticket.dueDate.isoformat() if ticket.dueDate else None,
                "created_by": ticket.createdBy.fullName or ticket.createdBy.username or "Unknown",
                "assigned_to": ", ".join([assignee.user.fullName for assignee in ticket.assignees]) if ticket.assignees else None,
                "workspace_name": ticket.workspace.name,
                "is_overdue": ticket.isOverdue,
                "created_at": ticket.createdAt.isoformat(),
                "updated_at": ticket.updatedAt.isoformat()
            })
        
        return ChannelLinkedTicketsResponse(
            tickets=ticket_responses,
            total=total,
            page=page,
            size=size,
            pages=pages,
            has_more=page < pages
        )
        
    except HTTPException:
        raise
    except PrismaError as e:
        logger.error(f"Database error in get_channel_linked_tickets: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in get_channel_linked_tickets: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
        )


@router.delete("/{channel_id}/tickets/{ticket_id}")
async def unlink_ticket_from_channel(
    channel_id: str,
    ticket_id: str,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Unlink a ticket from a channel."""
    try:
        # Check if channel exists and user has access
        channel = await db.channel.find_unique(
            where={"id": channel_id},
            include={"workspace": True}
        )
        
        if not channel:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Channel not found"
            )
        
        # Check if user has access to workspace
        user_workspace = await db.userworkspace.find_first(
            where={
                "userId": current_user["user_id"],
                "workspaceId": channel.workspaceId,
                "isActive": True
            }
        )
        
        if not user_workspace and not is_superadmin(current_user):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this workspace"
            )
        
        # Check if link exists
        link = await db.ticketchannel.find_first(
            where={
                "ticketId": ticket_id,
                "channelId": channel_id
            }
        )
        
        if not link:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Ticket is not linked to this channel"
            )
        
        # Delete the link
        await db.ticketchannel.delete(where={"id": link.id})
        
        return {"message": "Ticket unlinked from channel successfully"}
        
    except HTTPException:
        raise
    except PrismaError as e:
        logger.error(f"Database error in unlink_ticket_from_channel: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in unlink_ticket_from_channel: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
        )