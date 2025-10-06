"""Threads API endpoints with Clerk authentication and Prisma."""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from prisma import Prisma
from prisma.errors import PrismaError

from app.core.database import get_db
from app.core.logging import logger
from app.core.clerk_auth import get_current_user
from app.schemas.thread import ThreadResponse, ThreadListResponse, ThreadCreate, ThreadUpdate

router = APIRouter()


@router.get("/", response_model=ThreadListResponse)
async def list_threads(
    channel_id: str = Query(..., description="Channel ID"),
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """List threads for a channel."""
    try:
        # Get parent messages (threads) with their replies
        skip = (page - 1) * size
        threads = await db.message.find_many(
            where={
                "channelId": channel_id,
                "parentMessageId": None,  # Parent messages only
                "isDeleted": False
            },
            include={
                "user": True,
                "replies": {
                    "include": {"user": True},
                    "order": [{"createdAt": "asc"}]
                }
            },
            order={"createdAt": "desc"},
            skip=skip,
            take=size
        )

        # Get total count
        total = await db.message.count(
            where={
                "channelId": channel_id,
                "parentMessageId": None,
                "isDeleted": False
            }
        )
        
        # Calculate pages
        pages = (total + size - 1) // size
        
        # Format response
        thread_responses = []
        for thread in threads:
            thread_responses.append(ThreadResponse(
                id=thread.id,
                parent_message={
                    "id": thread.id,
                    "content": thread.content,
                    "message_type": thread.messageType,
                    "user": {
                        "id": thread.user.id,
                        "name": thread.user.fullName or thread.user.email,
                        "avatar": thread.user.avatarUrl,
                        "isOnline": thread.user.status == "online",
                        "role": "MEMBER"
                    },
                    "timestamp": thread.createdAt.isoformat(),
                    "reactions": [],
                    "attachments": [],
                    "is_edited": thread.isEdited,
                    "is_deleted": thread.isDeleted,
                    "edit_count": thread.editCount,
                    "created_at": thread.createdAt.isoformat(),
                    "updated_at": thread.updatedAt.isoformat()
                },
                replies=[
                    {
                        "id": reply.id,
                        "content": reply.content,
                        "message_type": reply.messageType,
                        "user": {
                            "id": reply.user.id,
                            "name": reply.user.fullName or reply.user.email,
                            "avatar": reply.user.avatarUrl,
                            "isOnline": reply.user.status == "online",
                            "role": "MEMBER"
                        },
                        "timestamp": reply.createdAt.isoformat(),
                        "reactions": [],
                        "attachments": [],
                        "is_edited": reply.isEdited,
                        "is_deleted": reply.isDeleted,
                        "edit_count": reply.editCount,
                        "created_at": reply.createdAt.isoformat(),
                        "updated_at": reply.updatedAt.isoformat()
                    }
                    for reply in thread.replies
                ],
                reply_count=len(thread.replies),
                last_activity=thread.updatedAt.isoformat(),
                is_unread=False,  # Would need to track read status
                is_pinned=False,  # Would need to track pinned status
                channel_name="",  # Would need to get from channel
                channel_id=thread.channelId or ""
            ))

        return ThreadListResponse(
            threads=thread_responses,
            total=total,
            page=page,
            size=size,
            pages=pages,
            has_more=page < pages
        )

    except PrismaError as e:
        logger.error(f"Database error in list_threads: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in list_threads: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
        )


@router.get("/{thread_id}", response_model=ThreadResponse)
async def get_thread(
    thread_id: str,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Get a specific thread with all replies."""
    try:
        # Get parent message (thread)
        thread = await db.message.find_unique(
            where={"id": thread_id},
            include={
                "user": True,
                "replies": {
                    "include": {"user": True},
                    "order": [{"createdAt": "asc"}]
                }
            }
        )

        if not thread:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Thread not found"
            )
        
        # Check if it's actually a thread (has parent_message_id as None)
        if thread.parentMessageId is not None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Message is not a thread"
            )
        
        return ThreadResponse(
            id=thread.id,
            parent_message={
                "id": thread.id,
                "content": thread.content,
                "message_type": thread.messageType,
                "user": {
                    "id": thread.user.id,
                    "name": thread.user.fullName or thread.user.email,
                    "avatar": thread.user.avatarUrl,
                    "isOnline": thread.user.status == "online",
                    "role": "MEMBER"
                },
                "timestamp": thread.createdAt.isoformat(),
                "reactions": [],
                "attachments": [],
                "is_edited": thread.isEdited,
                "is_deleted": thread.isDeleted,
                "edit_count": thread.editCount,
                "created_at": thread.createdAt.isoformat(),
                "updated_at": thread.updatedAt.isoformat()
            },
            replies=[
                {
                    "id": reply.id,
                    "content": reply.content,
                    "message_type": reply.messageType,
                    "user": {
                        "id": reply.user.id,
                        "name": reply.user.fullName or reply.user.email,
                        "avatar": reply.user.avatarUrl,
                        "isOnline": reply.user.status == "online",
                        "role": "MEMBER"
                    },
                    "timestamp": reply.createdAt.isoformat(),
                    "reactions": [],
                    "attachments": [],
                    "is_edited": reply.isEdited,
                    "is_deleted": reply.isDeleted,
                    "edit_count": reply.editCount,
                    "created_at": reply.createdAt.isoformat(),
                    "updated_at": reply.updatedAt.isoformat()
                }
                for reply in thread.replies
            ],
            reply_count=len(thread.replies),
            last_activity=thread.updatedAt.isoformat(),
            is_unread=False,
            is_pinned=False,
            channel_name="",
            channel_id=thread.channelId or ""
        )

    except HTTPException:
        raise
    except PrismaError as e:
        logger.error(f"Database error in get_thread: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in get_thread: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
        )


@router.post("/{thread_id}/replies")
async def add_thread_reply(
    thread_id: str,
    reply_data: ThreadCreate,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Add a reply to a thread."""
    try:
        # Verify thread exists
        thread = await db.message.find_unique(
            where={"id": thread_id}
        )

        if not thread:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Thread not found"
            )
        
        # Create reply
        reply = await db.message.create(
            data={
                "content": reply_data.content,
                "messageType": reply_data.message_type,
                "parentMessageId": thread_id,
                "userId": current_user["user_id"],
                "workspaceId": thread.workspaceId,
                "channelId": thread.channelId
            },
            include={"user": True}
        )

        return {
            "id": reply.id,
            "content": reply.content,
            "message_type": reply.messageType,
            "user": {
                "id": reply.user.id,
                "name": reply.user.fullName or reply.user.email,
                "avatar": reply.user.avatarUrl,
                "isOnline": reply.user.status == "online",
                "role": "MEMBER"
            },
            "timestamp": reply.createdAt.isoformat(),
            "reactions": [],
            "attachments": [],
            "is_edited": reply.isEdited,
            "is_deleted": reply.isDeleted,
            "edit_count": reply.editCount,
            "created_at": reply.createdAt.isoformat(),
            "updated_at": reply.updatedAt.isoformat()
        }

    except HTTPException:
        raise
    except PrismaError as e:
        logger.error(f"Database error in add_thread_reply: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in add_thread_reply: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
        )


@router.put("/{thread_id}/replies/{reply_id}")
async def update_thread_reply(
    thread_id: str,
    reply_id: str,
    reply_data: ThreadUpdate,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Update a thread reply."""
    try:
        # Get existing reply
        reply = await db.message.find_unique(
            where={"id": reply_id}
        )

        if not reply:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Reply not found"
            )

        # Check if it's actually a reply to this thread
        if reply.parentMessageId != thread_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Reply does not belong to this thread"
            )

        # Check if user owns the reply
        if reply.userId != current_user["user_id"]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only edit your own replies"
            )

        # Update reply
        updated_reply = await db.message.update(
            where={"id": reply_id},
            data={
                "content": reply_data.content,
                "isEdited": True,
                "editCount": reply.editCount + 1,
                "editedAt": "now()"
            },
            include={"user": True}
        )

        return {
            "id": updated_reply.id,
            "content": updated_reply.content,
            "message_type": updated_reply.messageType,
            "user": {
                "id": updated_reply.user.id,
                "name": updated_reply.user.fullName or updated_reply.user.email,
                "avatar": updated_reply.user.avatarUrl,
                "isOnline": updated_reply.user.status == "online",
                "role": "MEMBER"
            },
            "timestamp": updated_reply.createdAt.isoformat(),
            "reactions": [],
            "attachments": [],
            "is_edited": updated_reply.isEdited,
            "is_deleted": updated_reply.isDeleted,
            "edit_count": updated_reply.editCount,
            "created_at": updated_reply.createdAt.isoformat(),
            "updated_at": updated_reply.updatedAt.isoformat()
        }

    except HTTPException:
        raise
    except PrismaError as e:
        logger.error(f"Database error in update_thread_reply: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in update_thread_reply: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
        )


@router.delete("/{thread_id}/replies/{reply_id}")
async def delete_thread_reply(
    thread_id: str,
    reply_id: str,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Delete a thread reply."""
    try:
        # Get existing reply
        reply = await db.message.find_unique(
            where={"id": reply_id}
        )

        if not reply:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Reply not found"
            )

        # Check if it's actually a reply to this thread
        if reply.parentMessageId != thread_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Reply does not belong to this thread"
            )

        # Check if user owns the reply
        if reply.userId != current_user["user_id"]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only delete your own replies"
            )

        # Soft delete reply
        await db.message.update(
            where={"id": reply_id},
            data={"isDeleted": True}
        )

        return {"message": "Reply deleted successfully"}

    except HTTPException:
        raise
    except PrismaError as e:
        logger.error(f"Database error in delete_thread_reply: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in delete_thread_reply: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
        )


@router.post("/create-from-message/{message_id}")
async def create_thread_from_message(
    message_id: str,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Create a thread from an existing message."""
    try:
        # Get the original message
        message = await db.message.find_unique(
            where={"id": message_id},
            include={"user": True, "channel": True}
        )

        if not message:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Message not found"
            )

        # Check if message is already a thread (has replies)
        existing_replies = await db.message.find_many(
            where={"parentMessageId": message_id}
        )

        if existing_replies:
            # Message already has replies, return existing thread
            return ThreadResponse(
                id=message.id,
                parent_message={
                    "id": message.id,
                    "content": message.content,
                    "message_type": message.messageType,
                    "user": {
                        "id": message.user.id,
                        "name": message.user.fullName or message.user.email,
                        "avatar": message.user.avatarUrl,
                        "isOnline": message.user.status == "online",
                        "role": "MEMBER"
                    },
                    "timestamp": message.createdAt.isoformat(),
                    "reactions": [],
                    "attachments": [],
                    "is_edited": message.isEdited,
                    "is_deleted": message.isDeleted,
                    "edit_count": message.editCount,
                    "created_at": message.createdAt.isoformat(),
                    "updated_at": message.updatedAt.isoformat()
                },
                replies=[],
                reply_count=len(existing_replies),
                last_activity=message.updatedAt.isoformat(),
                is_unread=False,
                is_pinned=False,
                channel_name=message.channel.name if message.channel else "",
                channel_id=message.channelId or ""
            )

        # Create thread response for the message
        thread_response = ThreadResponse(
            id=message.id,
            parent_message={
                "id": message.id,
                "content": message.content,
                "message_type": message.messageType,
                "user": {
                    "id": message.user.id,
                    "name": message.user.fullName or message.user.email,
                    "avatar": message.user.avatarUrl,
                    "isOnline": message.user.status == "online",
                    "role": "MEMBER"
                },
                "timestamp": message.createdAt.isoformat(),
                "reactions": [],
                "attachments": [],
                "is_edited": message.isEdited,
                "is_deleted": message.isDeleted,
                "edit_count": message.editCount,
                "created_at": message.createdAt.isoformat(),
                "updated_at": message.updatedAt.isoformat()
            },
            replies=[],
            reply_count=0,
            last_activity=message.updatedAt.isoformat(),
            is_unread=False,
            is_pinned=False,
            channel_name=message.channel.name if message.channel else "",
            channel_id=message.channelId or ""
        )

        return thread_response

    except HTTPException:
        raise
    except PrismaError as e:
        logger.error(f"Database error in create_thread_from_message: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in create_thread_from_message: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
        )