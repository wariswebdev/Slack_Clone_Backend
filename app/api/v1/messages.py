"""Messages API endpoints with Clerk authentication and Prisma."""

import time
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status, Query
from prisma import Prisma
from prisma.errors import PrismaError

from app.core.database import get_db
from app.core.logging import logger
from app.core.clerk_auth import get_current_user
from app.core.error_handlers import create_success_response, APIError
from app.schemas.message import MessageListResponse, MessageResponse, MessageCreate, MessageUpdate, MessageUserResponse, MessageAttachmentResponse

router = APIRouter()



@router.get("/", response_model=MessageListResponse)
async def get_messages(
    channel_id: str = Query(..., description="Channel ID"),
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=100),
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Get messages for a channel."""
    try:
        # Get messages with pagination
        skip = (page - 1) * size
        messages = await db.message.find_many(
            where={"channelId": channel_id, "isDeleted": False},
            include={"user": True, "attachments": True},
            order={"createdAt": "desc"},
            skip=skip,
            take=size
        )
        
        # Get total count
        total = await db.message.count(
            where={"channelId": channel_id, "isDeleted": False}
        )
        
        # Calculate pages
        pages = (total + size - 1) // size
        
        # Format response
        messages_data = []
        if not messages:
            # No messages found for channel
            return MessageListResponse(
                messages=[],
                total=0,
                page=page,
                size=size,
                pages=0,
                has_more=False
            )
        
        for message in messages:
            messages_data.append(MessageResponse(
                id=message.id,
                content=message.content,
                message_type=message.messageType,
                parent_message_id=message.parentMessageId,
                user=MessageUserResponse(
                    id=message.user.id,
                    name=message.user.fullName or message.user.email,
                    avatar=message.user.avatarUrl,
                    isOnline=message.user.status == "online",  # Check user status
                    role="MEMBER"  # Would need to get from workspace membership
                ),
                channel_id=message.channelId or "",
                timestamp=message.createdAt.isoformat(),
                reactions=[],  # Would need separate reactions table
                replies=0,  # Would need to count replies
                isOwn=message.userId == current_user.get("user_id"),
                readStatus="sent",
                attachments=[
                    MessageAttachmentResponse(
                        id=attachment.id,
                        filename=attachment.filename,
                        original_filename=attachment.originalFilename,
                        file_size=attachment.fileSize,
                        mime_type=attachment.mimeType,
                        file_url=attachment.fileUrl,
                        width=attachment.width,
                        height=attachment.height,
                        duration=attachment.duration,
                        created_at=attachment.createdAt.isoformat()
                    )
                    for attachment in message.attachments
                ],
                is_edited=message.isEdited,
                is_deleted=message.isDeleted,
                edit_count=message.editCount,
                created_at=message.createdAt.isoformat(),
                updated_at=message.updatedAt.isoformat(),
                edited_at=message.editedAt.isoformat() if message.editedAt else None
            ))

        return MessageListResponse(
            messages=messages_data,
            total=total,
            page=page,
            size=size,
            pages=pages,
            has_more=page < pages
        )

    except PrismaError as e:
        logger.error(f"Database error in get_messages: {str(e)}")
        raise APIError(
            message="Database error occurred",
            error_code="MESSAGES_FETCH_ERROR",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            hint="Failed to retrieve messages. Please try again.",
            details={"channel_id": channel_id}
        )
    except Exception as e:
        logger.error(f"Unexpected error in get_messages: {str(e)}")
        raise APIError(
            message="An unexpected error occurred",
            error_code="MESSAGES_FETCH_ERROR",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            hint="Please try again or contact support.",
            details={"channel_id": channel_id}
        )


@router.post("/", response_model=MessageResponse)
async def send_message(
    message_data: MessageCreate,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Send a new message."""
    logger.info("📝 MESSAGE SEND STARTED", 
               content=message_data.content, 
               channel_id=message_data.channel_id, 
               user_id=current_user["user_id"])
    try:
        # Validate message content
        if not message_data.content or not message_data.content.strip():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Message content cannot be empty"
            )
        
        # Validate channel exists
        channel = await db.channel.find_unique(where={"id": message_data.channel_id})
        if not channel:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Channel not found"
            )
        # Create message
        message = await db.message.create(
            data={
                "content": message_data.content,
                "messageType": message_data.message_type,
                "parentMessageId": message_data.parent_message_id,
                "userId": current_user["user_id"],
                "workspaceId": "default",  # Would need to get from channel
                "channelId": message_data.channel_id
            },
            include={"user": True, "attachments": True}
        )
        
        # Parse and notify mentions
        try:
            logger.info("🚀 CALLING MENTION PARSING", 
                       content=message_data.content, 
                       message_id=message.id, 
                       author_id=current_user["user_id"])
            from app.services.notification_service import get_notification_service
            notification_service = get_notification_service(db)
            await notification_service.parse_and_notify_mentions(
                content=message_data.content,
                message_id=message.id,
                author_id=current_user["user_id"]
            )
        except Exception as e:
            # Enhanced error logging for debugging
            logger.error("Failed to parse mentions in message", 
                        error=str(e), 
                        message_id=message.id,
                        content=message_data.content[:100],  # First 100 chars only
                        author_id=current_user["user_id"],
                        error_type=type(e).__name__)
            # Don't fail the message creation if mention parsing fails
            # This ensures the message is still sent even if mentions fail

        return MessageResponse(
            id=message.id,
            content=message.content,
            message_type=message.messageType,
            parent_message_id=message.parentMessageId,
            user={
                "id": message.user.id,
                "name": message.user.fullName or message.user.email,
                "avatar": message.user.avatarUrl,
                "isOnline": message.user.status == "online",
                "role": "MEMBER"
            },
            channel_id=message.channelId or "",
            timestamp=message.createdAt.isoformat(),
            reactions=[],
            replies=0,
            isOwn=True,
            readStatus="sent",
            attachments=[
                {
                    "id": attachment.id,
                    "filename": attachment.filename,
                    "original_filename": attachment.originalFilename,
                    "file_size": attachment.fileSize,
                    "mime_type": attachment.mimeType,
                    "file_url": attachment.fileUrl,
                    "width": attachment.width,
                    "height": attachment.height,
                    "duration": attachment.duration,
                    "created_at": attachment.createdAt.isoformat()
                }
                for attachment in message.attachments
            ],
            is_edited=message.isEdited,
            is_deleted=message.isDeleted,
            edit_count=message.editCount,
            created_at=message.createdAt.isoformat(),
            updated_at=message.updatedAt.isoformat(),
            edited_at=message.editedAt.isoformat() if message.editedAt else None
        )

    except HTTPException:
        # Re-raise HTTP exceptions (validation errors, etc.)
        raise
    except PrismaError as e:
        debug_token = f"DB_{int(time.time())}_{hash(str(e)) % 10000:04d}"
        logger.error("Database error in send_message", 
                    error=str(e),
                    debug_token=debug_token,
                    user_id=current_user["user_id"])
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Database error occurred. Debug token: {debug_token}"
        )
    except Exception as e:
        debug_token = f"MSG_{int(time.time())}_{hash(str(e)) % 10000:04d}"
        logger.error("Unexpected error in send_message", 
                    error=str(e),
                    debug_token=debug_token,
                    user_id=current_user["user_id"],
                    error_type=type(e).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"An unexpected error occurred. Debug token: {debug_token}"
        )


@router.put("/{message_id}", response_model=MessageResponse)
async def update_message(
    message_id: str,
    message_data: MessageUpdate,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Update a message."""
    try:
        # Get existing message
        message = await db.message.find_unique(
            where={"id": message_id},
            include={"user": True, "attachments": True}
        )
        
        if not message:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Message not found"
            )
        
        # Check if user owns the message
        if message.userId != current_user["user_id"]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only edit your own messages"
            )
        
        # Update message
        updated_message = await db.message.update(
            where={"id": message_id},
            data={
                "content": message_data.content,
                "isEdited": True,
                "editCount": message.editCount + 1,
                "editedAt": "now()"
            },
            include={"user": True, "attachments": True}
        )

        return MessageResponse(
            id=updated_message.id,
            content=updated_message.content,
            message_type=updated_message.messageType,
            parent_message_id=updated_message.parentMessageId,
            user={
                "id": updated_message.user.id,
                "name": updated_message.user.fullName or updated_message.user.email,
                "avatar": updated_message.user.avatarUrl,
                "isOnline": updated_message.user.status == "online",
                "role": "MEMBER"
            },
            channel_id=updated_message.channelId or "",
            timestamp=updated_message.createdAt.isoformat(),
            reactions=[],
            replies=0,
            isOwn=True,
            readStatus="sent",
            attachments=[
                {
                    "id": attachment.id,
                    "filename": attachment.filename,
                    "original_filename": attachment.originalFilename,
                    "file_size": attachment.fileSize,
                    "mime_type": attachment.mimeType,
                    "file_url": attachment.fileUrl,
                    "width": attachment.width,
                    "height": attachment.height,
                    "duration": attachment.duration,
                    "created_at": attachment.createdAt.isoformat()
                }
                for attachment in updated_message.attachments
            ],
            is_edited=updated_message.isEdited,
            is_deleted=updated_message.isDeleted,
            edit_count=updated_message.editCount,
            created_at=updated_message.createdAt.isoformat(),
            updated_at=updated_message.updatedAt.isoformat(),
            edited_at=updated_message.editedAt.isoformat() if updated_message.editedAt else None
        )

    except HTTPException:
        raise
    except PrismaError as e:
        logger.error(f"Database error in update_message: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in update_message: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
        )


@router.delete("/{message_id}")
async def delete_message(
    message_id: str,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Delete a message (soft delete)."""
    try:
        # Get existing message
        message = await db.message.find_unique(
            where={"id": message_id}
        )
        
        if not message:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Message not found"
            )
        
        # Check if user owns the message
        if message.userId != current_user["user_id"]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only delete your own messages"
            )
        
        # Soft delete message
        await db.message.update(
            where={"id": message_id},
            data={"isDeleted": True}
        )
        
        return {"message": "Message deleted successfully"}

    except HTTPException:
        raise
    except PrismaError as e:
        logger.error(f"Database error in delete_message: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in delete_message: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
    )