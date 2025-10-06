"""
Notification service for creating and managing notifications.
"""
import re
from typing import List, Optional
from datetime import datetime
from prisma import Prisma
from prisma.errors import PrismaError

from app.core.logging import logger


class NotificationService:
    """Service for managing notifications."""
    
    def __init__(self, db: Prisma):
        self.db = db
    
    async def create_notification(
        self,
        user_id: str,
        notification_type: str,
        title: str,
        message: str,
        entity_id: Optional[str] = None,
        entity_type: Optional[str] = None,
        channel_id: Optional[str] = None,
        workspace_id: Optional[str] = None
    ) -> str:
        """Create a new notification."""
        try:
            notification = await self.db.notification.create(
                data={
                    "userId": user_id,
                    "type": notification_type,
                    "title": title,
                    "message": message,
                    "entityId": entity_id,
                    "entityType": entity_type,
                    "channelId": channel_id,
                    "workspaceId": workspace_id,
                    "isRead": False
                }
            )
            
            logger.info(
                "Notification created",
                notification_id=notification.id,
                user_id=user_id,
                type=notification_type
            )
            
            # Send WebSocket notification
            try:
                from app.websocket.chat import manager
                await manager.send_notification(user_id, {
                    "id": notification.id,
                    "type": notification_type,
                    "title": title,
                    "message": message,
                    "entityId": entity_id,
                    "entityType": entity_type,
                    "channelId": channel_id,
                    "workspaceId": workspace_id,
                    "createdAt": notification.createdAt.isoformat()
                })
            except Exception as e:
                logger.error("Failed to send WebSocket notification", error=str(e), notification_id=notification.id)
            
            return notification.id
            
        except PrismaError as e:
            logger.error("Failed to create notification", error=str(e), user_id=user_id)
            raise
    
    async def notify_ticket_comment(
        self,
        ticket_id: str,
        comment_author_id: str,
        comment_content: str
    ) -> List[str]:
        """Notify both ticket creator and assignee when someone comments on the ticket."""
        notification_ids = []
        try:
            # Get ticket with creator and assignee info
            ticket = await self.db.ticket.find_unique(
                where={"id": ticket_id},
                include={"createdBy": True, "assignees": {"include": {"user": True}}}
            )
            
            if not ticket:
                logger.warning("Ticket not found for comment notification", ticket_id=ticket_id)
                return notification_ids
            
            # Get comment author info
            comment_author = await self.db.user.find_unique(where={"id": comment_author_id})
            if not comment_author:
                logger.warning("Comment author not found", user_id=comment_author_id)
                return notification_ids
            
            # Notify creator (if not the comment author)
            if ticket.createdById != comment_author_id:
                notification_id = await self.create_notification(
                    user_id=ticket.createdById,
                    notification_type="ticket_comment",
                    title="New comment on your ticket",
                    message=f"{comment_author.fullName or comment_author.email} commented on your ticket: {ticket.title}",
                    entity_id=ticket_id,
                    entity_type="ticket",
                    workspace_id=ticket.workspaceId
                )
                notification_ids.append(notification_id)
            
            # Notify assignee (if different from creator and comment author)
            # Check if comment author is not an assignee or creator
            assignee_ids = [assignee.userId for assignee in ticket.assignees] if ticket.assignees else []
            if (assignee_ids and 
                comment_author_id not in assignee_ids and 
                comment_author_id != ticket.createdById):
                notification_id = await self.create_notification(
                    user_id=assignee_ids[0],  # Notify first assignee
                    notification_type="ticket_comment",
                    title="New comment on assigned ticket",
                    message=f"{comment_author.fullName or comment_author.email} commented on '{ticket.title}'",
                    entity_id=ticket_id,
                    entity_type="ticket",
                    workspace_id=ticket.workspaceId
                )
                notification_ids.append(notification_id)
            
            return notification_ids
            
        except Exception as e:
            logger.error("Failed to notify ticket comment", error=str(e), ticket_id=ticket_id)
            return notification_ids
    
    async def notify_ticket_status_change(
        self,
        ticket_id: str,
        old_status: str,
        new_status: str,
        changed_by_id: str
    ) -> List[str]:
        """Notify both ticket creator and assignee when ticket status changes."""
        notification_ids = []
        try:
            # Get ticket with creator and assignee info
            ticket = await self.db.ticket.find_unique(
                where={"id": ticket_id},
                include={"createdBy": True, "assignees": {"include": {"user": True}}}
            )
            
            if not ticket:
                logger.warning("Ticket not found for status change notification", ticket_id=ticket_id)
                return notification_ids
            
            # Get user who made the change
            changed_by = await self.db.user.find_unique(where={"id": changed_by_id})
            if not changed_by:
                logger.warning("User who changed status not found", user_id=changed_by_id)
                return notification_ids
            
            # Notify creator (if not the one who changed status)
            if ticket.createdById != changed_by_id:
                notification_id = await self.create_notification(
                    user_id=ticket.createdById,
                    notification_type="ticket_status_change",
                    title="Ticket status updated",
                    message=f"{changed_by.fullName or changed_by.email} changed your ticket status from {old_status} to {new_status}: {ticket.title}",
                    entity_id=ticket_id,
                    entity_type="ticket",
                    workspace_id=ticket.workspaceId
                )
                notification_ids.append(notification_id)
            
            # Notify all assignees (if different from creator and the one who changed status)
            for assignee in ticket.assignees:
                if (assignee.userId != changed_by_id and 
                    assignee.userId != ticket.createdById):
                    notification_id = await self.create_notification(
                        user_id=assignee.userId,
                        notification_type="ticket_status_change",
                        title="Assigned ticket status updated",
                        message=f"{changed_by.fullName or changed_by.email} changed '{ticket.title}' status from {old_status} to {new_status}",
                        entity_id=ticket_id,
                        entity_type="ticket"
                    )
                    notification_ids.append(notification_id)
            
            return notification_ids
            
        except Exception as e:
            logger.error("Failed to notify ticket status change", error=str(e), ticket_id=ticket_id)
            return notification_ids
    
    async def parse_and_notify_mentions(
        self,
        content: str,
        message_id: str,
        author_id: str
    ) -> List[str]:
        """Parse @username mentions in content and create notifications."""
        logger.info("🔍 MENTION PARSING STARTED", 
                   content=content, 
                   message_id=message_id, 
                   author_id=author_id)
        try:
            # Find all @username patterns
            mention_pattern = r'@(\w+)'
            mentions = re.findall(mention_pattern, content)
            
            logger.info("Parsing mentions", 
                       content=content, 
                       mentions_found=mentions,
                       pattern=mention_pattern)
            
            if not mentions:
                logger.info("No mentions found in content")
                return []
            
            # Get message info
            message = await self.db.message.find_unique(
                where={"id": message_id},
                include={"user": True, "channel": True}
            )
            
            if not message:
                logger.warning("Message not found for mention parsing", message_id=message_id)
                return []
            
            # Get author info
            author = await self.db.user.find_unique(where={"id": author_id})
            if not author:
                logger.warning("Author not found for mention parsing", user_id=author_id)
                return []
            
            notification_ids = []
            
            for username in mentions:
                # Find user by username, fullName, or email
                mentioned_user = await self.db.user.find_first(
                    where={
                        "OR": [
                            {"username": username},
                            {"fullName": {"contains": username, "mode": "insensitive"}},
                            {"email": {"contains": username, "mode": "insensitive"}}
                        ]
                    }
                )
                
                if not mentioned_user:
                    logger.warning("Mentioned user not found", username=username)
                    continue
                
                logger.info("Found mentioned user", 
                           username=username, 
                           user_id=mentioned_user.id, 
                           user_fullName=mentioned_user.fullName)
                
                # Don't notify if user mentioned themselves
                if mentioned_user.id == author_id:
                    continue
                
                # Create mention record
                try:
                    await self.db.mention.create(
                        data={
                            "messageId": message_id,
                            "userId": mentioned_user.id
                        }
                    )
                    
                    # Broadcast mention created event via WebSocket
                    try:
                        from app.websocket.chat import manager
                        mention_data = {
                            "message_id": message_id,
                            "author_id": author_id,
                            "author_name": author.fullName or author.email,
                            "channel_id": message.channelId or "",
                            "channel_name": message.channel.name if message.channel else "Direct Message",
                            "content": content,
                            "excerpt": content[:100] + "..." if len(content) > 100 else content
                        }
                        logger.info("Broadcasting mention via WebSocket", 
                                   mentioned_user_id=mentioned_user.id,
                                   author_id=author_id,
                                   channel_id=message.channelId)
                        await manager.broadcast_mention_created(
                            mentioned_user_id=mentioned_user.id,
                            mention_data=mention_data
                        )
                    except Exception as ws_error:
                        logger.error("Failed to broadcast mention via WebSocket", 
                                   error=str(ws_error), 
                                   mention_id=f"{message_id}_{mentioned_user.id}",
                                   error_type=type(ws_error).__name__)
                        
                except PrismaError as db_error:
                    # Mention already exists or other DB constraint error
                    logger.warning("Failed to create mention record", 
                                 error=str(db_error),
                                 message_id=message_id,
                                 user_id=mentioned_user.id,
                                 error_type=type(db_error).__name__)
                    # Continue processing other mentions
                    continue
                except Exception as e:
                    # Unexpected error creating mention
                    logger.error("Unexpected error creating mention", 
                               error=str(e),
                               message_id=message_id,
                               user_id=mentioned_user.id,
                               error_type=type(e).__name__)
                    # Continue processing other mentions
                    continue
                
                # Create notification
                channel_name = message.channel.name if message.channel else "Direct Message"
                notification_id = await self.create_notification(
                    user_id=mentioned_user.id,
                    notification_type="mention",
                    title="You were mentioned",
                    message=f"{author.fullName or author.email} mentioned you in #{channel_name}: {content[:100]}{'...' if len(content) > 100 else ''}",
                    entity_id=message_id,
                    entity_type="message"
                )
                
                notification_ids.append(notification_id)
            
            return notification_ids
            
        except Exception as e:
            logger.error("Failed to parse and notify mentions", error=str(e), message_id=message_id)
            return []
    
    async def get_user_notification_count(self, user_id: str) -> int:
        """Get unread notification count for user."""
        try:
            count = await self.db.notification.count(
                where={
                    "userId": user_id,
                    "isRead": False
                }
            )
            return count
        except Exception as e:
            logger.error("Failed to get notification count", error=str(e), user_id=user_id)
            return 0


# Global notification service instance
notification_service = None

def get_notification_service(db: Prisma) -> NotificationService:
    """Get notification service instance."""
    global notification_service
    if notification_service is None:
        notification_service = NotificationService(db)
    return notification_service
