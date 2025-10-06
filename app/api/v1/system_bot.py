"""System bot API endpoints."""

from typing import Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status
from prisma import Prisma
from prisma.errors import PrismaError

from app.core.database import get_db
from app.core.logging import logger
from app.core.clerk_auth import get_current_user
from app.schemas.system_bot import SystemBotMessageCreate, SystemBotMessageResponse, SystemBotUserResponse
from app.services.system_bot_service import SystemBotService

router = APIRouter()


@router.get("/user", response_model=SystemBotUserResponse)
async def get_system_bot_user(
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Get system bot user information."""
    try:
        system_bot_service = SystemBotService(db)
        bot_id = await system_bot_service.get_or_create_system_bot()
        
        # Get system bot user details
        system_bot = await db.user.find_unique(
            where={"id": bot_id}
        )
        
        if not system_bot:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="System bot not found"
            )
        
        return SystemBotUserResponse(
            id=system_bot.id,
            email=system_bot.email,
            username=system_bot.username or "system_bot",
            full_name=system_bot.fullName or "System Bot",
            avatar_url=system_bot.avatarUrl,
            is_system_bot=system_bot.isSystemBot,
            status=system_bot.status,
            created_at=system_bot.createdAt.isoformat()
        )
        
    except HTTPException:
        raise
    except PrismaError as e:
        logger.error(f"Database error in get_system_bot_user: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in get_system_bot_user: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
        )


@router.post("/message", response_model=SystemBotMessageResponse, status_code=status.HTTP_201_CREATED)
async def send_system_message(
    message_data: SystemBotMessageCreate,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Send a system message."""
    try:
        system_bot_service = SystemBotService(db)
        
        message_id = await system_bot_service.send_system_message(
            content=message_data.content,
            workspace_id=message_data.workspace_id,
            channel_id=message_data.channel_id,
            message_type=message_data.message_type,
            metadata=message_data.metadata
        )
        
        # Get the created message
        message = await db.message.find_unique(
            where={"id": message_id},
            include={"user": True}
        )
        
        if not message:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Message not found"
            )
        
        return SystemBotMessageResponse(
            id=message.id,
            content=message.content,
            message_type=message.messageType,
            channel_id=message.channelId,
            workspace_id=message.workspaceId,
            metadata=message_data.metadata,
            created_at=message.createdAt.isoformat()
        )
        
    except HTTPException:
        raise
    except PrismaError as e:
        logger.error(f"Database error in send_system_message: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in send_system_message: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
        )


@router.post("/ticket-notification/{ticket_id}")
async def send_ticket_notification(
    ticket_id: str,
    action: str,
    workspace_id: str,
    channel_id: Optional[str] = None,
    additional_info: Optional[Dict[str, Any]] = None,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Send a ticket-related notification."""
    try:
        system_bot_service = SystemBotService(db)
        
        message_id = await system_bot_service.send_ticket_notification(
            ticket_id=ticket_id,
            action=action,
            workspace_id=workspace_id,
            channel_id=channel_id,
            additional_info=additional_info
        )
        
        return {
            "message": "Ticket notification sent successfully",
            "message_id": message_id
        }
        
    except HTTPException:
        raise
    except PrismaError as e:
        logger.error(f"Database error in send_ticket_notification: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in send_ticket_notification: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
        )


@router.post("/channel-notification/{channel_id}")
async def send_channel_notification(
    channel_id: str,
    action: str,
    workspace_id: str,
    additional_info: Optional[Dict[str, Any]] = None,
    current_user: dict = Depends(get_current_user),
    db: Prisma = Depends(get_db)
):
    """Send a channel-related notification."""
    try:
        system_bot_service = SystemBotService(db)
        
        message_id = await system_bot_service.send_channel_notification(
            channel_id=channel_id,
            action=action,
            workspace_id=workspace_id,
            additional_info=additional_info
        )
        
        return {
            "message": "Channel notification sent successfully",
            "message_id": message_id
        }
        
    except HTTPException:
        raise
    except PrismaError as e:
        logger.error(f"Database error in send_channel_notification: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred"
        )
    except Exception as e:
        logger.error(f"Unexpected error in send_channel_notification: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred"
        )
