"""
Message reactions API endpoints.
"""
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from prisma import Prisma
from ...core.database import get_db
from ...core.clerk_auth import get_current_user
from ...schemas.reaction import MessageReactionCreate, MessageReactionResponse, MessageReactionUpdate
import structlog

logger = structlog.get_logger(__name__)

router = APIRouter()

@router.post("/messages/{message_id}/reactions", response_model=MessageReactionResponse)
async def add_reaction(
    message_id: str,
    reaction: MessageReactionCreate,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Add a reaction to a message."""
    try:
        # Adding reaction to message
        
        # Check if message exists
        message = await db.message.find_unique(where={"id": message_id})
        if not message:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Message not found"
            )
        
        # Check if user already reacted with this emoji
        existing_reaction = await db.messagereaction.find_first(
            where={
                "messageId": message_id,
                "userId": current_user["user_id"],
                "emoji": reaction.emoji
            }
        )
        
        if existing_reaction:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="User already reacted with this emoji"
            )
        
        # Create reaction
        new_reaction = await db.messagereaction.create(
            data={
                "messageId": message_id,
                "userId": current_user["user_id"],
                "emoji": reaction.emoji
            },
            include={
                "user": True
            }
        )
        
        # logger.info("Reaction added successfully", reaction_id=new_reaction.id)
        
        return MessageReactionResponse(
            id=new_reaction.id,
            messageId=new_reaction.messageId,
            userId=new_reaction.userId,
            emoji=new_reaction.emoji,
            createdAt=new_reaction.createdAt,
            user={
                "id": new_reaction.user.id,
                "username": new_reaction.user.username,
                "fullName": new_reaction.user.fullName,
                "avatarUrl": new_reaction.user.avatarUrl
            }
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to add reaction", error=str(e), message_id=message_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to add reaction"
        )

@router.delete("/messages/{message_id}/reactions/{emoji}")
async def remove_reaction(
    message_id: str,
    emoji: str,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Remove a reaction from a message."""
    try:
        # logger.info("Removing reaction from message", 
        #            message_id=message_id, 
        #            emoji=emoji, 
        #            user_id=current_user["user_id"])
        
        # Find and delete the reaction
        reaction = await db.messagereaction.find_first(
            where={
                "messageId": message_id,
                "userId": current_user["user_id"],
                "emoji": emoji
            }
        )
        
        if not reaction:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Reaction not found"
            )
        
        await db.messagereaction.delete(where={"id": reaction.id})
        
        # logger.info("Reaction removed successfully", reaction_id=reaction.id)
        
        return {"message": "Reaction removed successfully"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to remove reaction", error=str(e), message_id=message_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to remove reaction"
        )

@router.get("/messages/{message_id}/reactions", response_model=List[MessageReactionResponse])
async def get_message_reactions(
    message_id: str,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Get all reactions for a message."""
    try:
        # logger.info("Getting reactions for message", message_id=message_id)
        
        # Check if message exists
        message = await db.message.find_unique(where={"id": message_id})
        if not message:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Message not found"
            )
        
        # Get all reactions for the message
        reactions = await db.messagereaction.find_many(
            where={"messageId": message_id},
            include={"user": True},
            order_by={"createdAt": "asc"}
        )
        
        # logger.info("Retrieved reactions", count=len(reactions), message_id=message_id)
        
        return [
            MessageReactionResponse(
                id=reaction.id,
                messageId=reaction.messageId,
                userId=reaction.userId,
                emoji=reaction.emoji,
                createdAt=reaction.createdAt,
                user={
                    "id": reaction.user.id,
                    "username": reaction.user.username,
                    "fullName": reaction.user.fullName,
                    "avatarUrl": reaction.user.avatarUrl
                }
            )
            for reaction in reactions
        ]
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to get reactions", error=str(e), message_id=message_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get reactions"
        )

@router.get("/users/{user_id}/reactions", response_model=List[MessageReactionResponse])
async def get_user_reactions(
    user_id: str,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Get all reactions by a user."""
    try:
        # logger.info("Getting reactions by user", user_id=user_id)
        
        # Get all reactions by the user
        reactions = await db.messagereaction.find_many(
            where={"userId": user_id},
            include={"user": True},
            order_by={"createdAt": "desc"}
        )
        
        # logger.info("Retrieved user reactions", count=len(reactions), user_id=user_id)
        
        return [
            MessageReactionResponse(
                id=reaction.id,
                messageId=reaction.messageId,
                userId=reaction.userId,
                emoji=reaction.emoji,
                createdAt=reaction.createdAt,
                user={
                    "id": reaction.user.id,
                    "username": reaction.user.username,
                    "fullName": reaction.user.fullName,
                    "avatarUrl": reaction.user.avatarUrl
                }
            )
            for reaction in reactions
        ]
        
    except Exception as e:
        logger.error("Failed to get user reactions", error=str(e), user_id=user_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get user reactions"
        )
