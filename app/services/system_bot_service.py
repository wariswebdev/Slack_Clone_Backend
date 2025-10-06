"""System bot service for automated messages in channels."""

import json
import logging
from typing import List, Optional
from datetime import datetime
from prisma import Prisma
from app.websocket.connection_manager import connection_manager

logger = logging.getLogger(__name__)

class SystemBotService:
    """Service for handling system bot messages and ticket notifications."""
    
    def __init__(self, db: Prisma):
        self.db = db
        self.websocket_manager = connection_manager
    
    async def post_ticket_status_update(self, ticket_id: str, old_status: str, new_status: str, user_name: str = "System") -> None:
        """Post a ticket status update message to all linked channels."""
        try:
            # Get ticket details
            ticket = await self.db.ticket.find_unique(
                where={"id": ticket_id},
                include={
                    "linkedChannels": {
                        "include": {"channel": True}
                    },
                    "workspace": True
                }
            )
            
            if not ticket:
                logger.warning(f"Ticket {ticket_id} not found for status update")
                return
            
            # Create status update message
            status_emoji = self._get_status_emoji(new_status)
            message_content = f"🎫 **Ticket #{ticket_id[:8]}** – {ticket.title} moved to **{new_status.replace('_', ' ').title()}** {status_emoji}\n\n*Updated by {user_name}*"
            
            # Post to all linked channels
            for ticket_channel in ticket.linkedChannels:
                channel = ticket_channel.channel
                await self._post_system_message(
                    channel_id=channel.id,
                    workspace_id=ticket.workspaceId,
                    content=message_content,
                    message_type="system"
                )
                
            logger.info(f"Posted ticket status update for {ticket_id} to {len(ticket.linkedChannels)} channels")
            
        except Exception as e:
            logger.error(f"Failed to post ticket status update: {str(e)}", exc_info=True)
    
    async def post_ticket_created(self, ticket_id: str, user_name: str = "System") -> None:
        """Post a ticket creation message to all linked channels."""
        try:
            # Get ticket details
            ticket = await self.db.ticket.find_unique(
                where={"id": ticket_id},
                include={
                    "linkedChannels": {
                        "include": {"channel": True}
                    },
                    "workspace": True
                }
            )
            
            if not ticket:
                logger.warning(f"Ticket {ticket_id} not found for creation notification")
                return
            
            # Create creation message
            priority_emoji = self._get_priority_emoji(ticket.priority)
            message_content = f"🎫 **New Ticket Created** – {ticket.title} {priority_emoji}\n\n**Priority:** {ticket.priority.title()}\n**Status:** {ticket.status.replace('_', ' ').title()}\n**Created by:** {user_name}"
            
            # Post to all linked channels
            for ticket_channel in ticket.linkedChannels:
                channel = ticket_channel.channel
                await self._post_system_message(
                    channel_id=channel.id,
                    workspace_id=ticket.workspaceId,
                    content=message_content,
                    message_type="system"
                )
                
            logger.info(f"Posted ticket creation notification for {ticket_id} to {len(ticket.linkedChannels)} channels")
            
        except Exception as e:
            logger.error(f"Failed to post ticket creation notification: {str(e)}", exc_info=True)
    
    async def _post_system_message(self, channel_id: str, workspace_id: str, content: str, message_type: str = "system") -> None:
        """Post a system message to a channel."""
        try:
            # Enhanced debugging for system bot user lookup
            logger.info("🤖 Looking for system bot user in database")
            
            # Get system bot user ID from database
            system_bot_user = await self.db.user.find_first(where={"isSystemBot": True})
            
            if not system_bot_user:
                logger.error("❌ System bot user not found in database", 
                           total_users=await self.db.user.count(),
                           system_bot_users=await self.db.user.count(where={"isSystemBot": True}))
                
                # Try to create system bot user if it doesn't exist
                logger.info("🔧 Attempting to create system bot user")
                try:
                    system_bot_user = await self.db.user.create(
                        data={
                            "clerkId": "system_bot",
                            "email": "system@slack-clone.com",
                            "fullName": "System Bot",
                            "username": "system_bot",
                            "isSystemBot": True,
                            "status": "online"
                        }
                    )
                    logger.info("✅ System bot user created successfully", user_id=system_bot_user.id)
                except Exception as create_error:
                    logger.error("❌ Failed to create system bot user", error=str(create_error))
                    return
            else:
                logger.info("✅ System bot user found", user_id=system_bot_user.id, email=system_bot_user.email)
            
            # Create system message in database
            message = await self.db.message.create(
                data={
                    "content": content,
                    "messageType": message_type,
                    "userId": system_bot_user.id,  # Use actual system bot user ID
                    "workspaceId": workspace_id,
                    "channelId": channel_id,
                    "isEdited": False,
                    "isDeleted": False
                }
            )
            
            # Send via WebSocket
            websocket_message = {
                "type": "message_created",
                "data": {
                    "message": {
                        "id": message.id,
                        "content": content,
                        "messageType": message_type,
                        "userId": system_bot_user.id,
                        "userName": "System Bot",
                        "userAvatar": None,
                        "channelId": channel_id,
                        "workspaceId": workspace_id,
                        "createdAt": message.createdAt.isoformat(),
                        "isEdited": False,
                        "isDeleted": False
                    }
                }
            }
            await self.websocket_manager.broadcast_to_channel(
                channel_id=int(channel_id),
                message=json.dumps(websocket_message)
            )
            
        except Exception as e:
            logger.error(f"Failed to post system message to channel {channel_id}: {str(e)}", exc_info=True)
    
    def _get_status_emoji(self, status: str) -> str:
        """Get emoji for ticket status."""
        status_emojis = {
            "pending": "⏳",
            "in_progress": "🔄",
            "submitted": "📤",
            "approved": "✅",
            "rejected": "❌",
            "cancelled": "🚫"
        }
        return status_emojis.get(status, "📋")
    
    def _get_priority_emoji(self, priority: str) -> str:
        """Get emoji for ticket priority."""
        priority_emojis = {
            "low": "🟢",
            "medium": "🟡",
            "high": "🟠",
            "urgent": "🔴"
        }
        return priority_emojis.get(priority, "⚪")

# Global instance
_system_bot_service: Optional[SystemBotService] = None

def get_system_bot_service(db: Prisma) -> SystemBotService:
    """Get or create system bot service instance."""
    global _system_bot_service
    if _system_bot_service is None:
        _system_bot_service = SystemBotService(db)
    return _system_bot_service
