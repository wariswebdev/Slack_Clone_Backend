"""
Mentions API endpoints.
"""
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from prisma import Prisma
from ...core.database import get_db
from ...core.clerk_auth import get_current_user
from ...schemas.mention import MentionCreate, MentionResponse, MentionUpdate
import structlog

logger = structlog.get_logger(__name__)

router = APIRouter()

@router.post("/", response_model=MentionResponse)
async def create_mention(
    mention: MentionCreate,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Create a new mention."""
    try:
        # Creating mention
        
        # Check if message exists
        message = await db.message.find_unique(where={"id": mention.messageId})
        if not message:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Message not found"
            )
        
        # Check if user exists
        user = await db.user.find_unique(where={"id": mention.userId})
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        # Check if mention already exists
        existing_mention = await db.mention.find_first(
            where={
                "messageId": mention.messageId,
                "userId": mention.userId
            }
        )
        
        if existing_mention:
            logger.warning("Mention already exists", 
                          message_id=mention.messageId, 
                          user_id=mention.userId)
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Mention already exists"
            )
        
        # Create mention
        new_mention = await db.mention.create(
            data={
                "messageId": mention.messageId,
                "userId": mention.userId
            },
            include={
                "user": True,
                "message": True
            }
        )
        
        # Mention created successfully
        
        return MentionResponse(
            id=new_mention.id,
            messageId=new_mention.messageId,
            userId=new_mention.userId,
            createdAt=new_mention.createdAt,
            user={
                "id": new_mention.user.id,
                "username": new_mention.user.username,
                "fullName": new_mention.user.fullName,
                "avatarUrl": new_mention.user.avatarUrl
            },
            message={
                "id": new_mention.message.id,
                "content": new_mention.message.content,
                "createdAt": new_mention.message.createdAt
            }
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to create mention", error=str(e), message_id=mention.messageId)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create mention"
        )

@router.get("/", response_model=List[MentionResponse])
async def get_mentions(
    skip: int = 0,
    limit: int = 100,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Get all mentions for the current user."""
    try:
        # Getting mentions for user
        
        mentions = await db.mention.find_many(
            where={"userId": current_user["user_id"]},
            include={
                "user": True,
                "message": {
                    "include": {
                        "user": True,
                        "channel": True
                    }
                }
            },
            order_by={"createdAt": "desc"},
            skip=skip,
            take=limit
        )
        
        # Retrieved mentions
        
        return [
            MentionResponse(
                id=mention.id,
                messageId=mention.messageId,
                userId=mention.userId,
                createdAt=mention.createdAt,
                user={
                    "id": mention.user.id,
                    "username": mention.user.username,
                    "fullName": mention.user.fullName,
                    "avatarUrl": mention.user.avatarUrl
                },
                message={
                    "id": mention.message.id,
                    "content": mention.message.content,
                    "createdAt": mention.message.createdAt,
                    "user": {
                        "id": mention.message.user.id,
                        "username": mention.message.user.username,
                        "fullName": mention.message.user.fullName,
                        "avatarUrl": mention.message.user.avatarUrl
                    },
                    "channel": {
                        "id": mention.message.channel.id if mention.message.channel else None,
                        "name": mention.message.channel.name if mention.message.channel else None
                    } if mention.message.channel else None
                }
            )
            for mention in mentions
        ]
        
    except Exception as e:
        logger.error("Failed to get mentions", error=str(e), user_id=current_user["user_id"])
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get mentions"
        )

@router.get("/{mention_id}", response_model=MentionResponse)
async def get_mention(
    mention_id: str,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Get a specific mention."""
    try:
        # Getting mention
        
        mention = await db.mention.find_unique(
            where={"id": mention_id},
            include={
                "user": True,
                "message": {
                    "include": {
                        "user": True,
                        "channel": True
                    }
                }
            }
        )
        
        if not mention:
            logger.warning("Mention not found", mention_id=mention_id)
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Mention not found"
            )
        
        # Retrieved mention
        
        return MentionResponse(
            id=mention.id,
            messageId=mention.messageId,
            userId=mention.userId,
            createdAt=mention.createdAt,
            user={
                "id": mention.user.id,
                "username": mention.user.username,
                "fullName": mention.user.fullName,
                "avatarUrl": mention.user.avatarUrl
            },
            message={
                "id": mention.message.id,
                "content": mention.message.content,
                "createdAt": mention.message.createdAt,
                "user": {
                    "id": mention.message.user.id,
                    "username": mention.message.user.username,
                    "fullName": mention.message.user.fullName,
                    "avatarUrl": mention.message.user.avatarUrl
                },
                "channel": {
                    "id": mention.message.channel.id if mention.message.channel else None,
                    "name": mention.message.channel.name if mention.message.channel else None
                } if mention.message.channel else None
            }
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to get mention", error=str(e), mention_id=mention_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get mention"
        )

@router.put("/{mention_id}", response_model=MentionResponse)
async def update_mention(
    mention_id: str,
    mention_update: MentionUpdate,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Update a mention."""
    try:
        # Updating mention
        
        # Check if mention exists
        existing_mention = await db.mention.find_unique(where={"id": mention_id})
        if not existing_mention:
            logger.warning("Mention not found for update", mention_id=mention_id)
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Mention not found"
            )
        
        # Update mention
        updated_mention = await db.mention.update(
            where={"id": mention_id},
            data=mention_update.dict(exclude_unset=True),
            include={
                "user": True,
                "message": True
            }
        )
        
        # Mention updated successfully
        
        return MentionResponse(
            id=updated_mention.id,
            messageId=updated_mention.messageId,
            userId=updated_mention.userId,
            createdAt=updated_mention.createdAt,
            user={
                "id": updated_mention.user.id,
                "username": updated_mention.user.username,
                "fullName": updated_mention.user.fullName,
                "avatarUrl": updated_mention.user.avatarUrl
            },
            message={
                "id": updated_mention.message.id,
                "content": updated_mention.message.content,
                "createdAt": updated_mention.message.createdAt
            }
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to update mention", error=str(e), mention_id=mention_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update mention"
        )

@router.delete("/{mention_id}")
async def delete_mention(
    mention_id: str,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Delete a mention."""
    try:
        # Deleting mention
        
        # Check if mention exists
        mention = await db.mention.find_unique(where={"id": mention_id})
        if not mention:
            logger.warning("Mention not found for deletion", mention_id=mention_id)
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Mention not found"
            )
        
        # Delete mention
        await db.mention.delete(where={"id": mention_id})
        
        # Mention deleted successfully
        
        return {"message": "Mention deleted successfully"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to delete mention", error=str(e), mention_id=mention_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete mention"
        )