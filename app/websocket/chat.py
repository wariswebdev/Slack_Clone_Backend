"""WebSocket chat implementation with Clerk authentication and Prisma."""

import json
import asyncio
from typing import Dict, List, Set, Optional
from datetime import datetime

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends, HTTPException, status, Query
from prisma import Prisma

from app.core.database import get_db
from app.core.redis import redis_client
from app.core.logging import logger
from app.core.clerk_auth import clerk_auth
from app.core.config import settings
from app.services.user_service import user_service

router = APIRouter()



class ConnectionManager:
    """Manages WebSocket connections."""
    
    def __init__(self):
        # Active connections: {channel_id: {user_id: websocket}}
        self.active_connections: Dict[str, Dict[str, WebSocket]] = {}
        # User typing status: {channel_id: {user_id: timestamp}}
        self.typing_users: Dict[str, Dict[str, datetime]] = {}
        # User presence: {user_id: status}
        self.user_presence: Dict[str, str] = {}
    
    async def connect(self, websocket: WebSocket, channel_id: str, user_id: str):
        """Accept WebSocket connection and add to channel."""
        await websocket.accept()
        
        if channel_id not in self.active_connections:
            self.active_connections[channel_id] = {}
        
        self.active_connections[channel_id][user_id] = websocket
        
        # Set user as online
        self.user_presence[user_id] = "online"
        
        # Notify other users in channel
        await self.broadcast_user_status_change(channel_id, user_id, "online")
        
        # logger.info("User connected to WebSocket", user_id=user_id, channel_id=channel_id)
    
    def disconnect(self, channel_id: str, user_id: str):
        """Remove WebSocket connection from channel."""
        if channel_id in self.active_connections:
            if user_id in self.active_connections[channel_id]:
                del self.active_connections[channel_id][user_id]
            
            # Remove empty channel
            if not self.active_connections[channel_id]:
                del self.active_connections[channel_id]
        
        # Remove from typing users
        if channel_id in self.typing_users and user_id in self.typing_users[channel_id]:
            del self.typing_users[channel_id][user_id]
        
        # Set user as offline
        if user_id in self.user_presence:
            del self.user_presence[user_id]
        
        # logger.info("User disconnected from WebSocket", user_id=user_id, channel_id=channel_id)
    
    async def send_personal_message(self, message: str, websocket: WebSocket):
        """Send message to specific WebSocket."""
        try:
            await websocket.send_text(message)
        except Exception as e:
            logger.error("Failed to send WebSocket message", error=str(e))
    
    async def broadcast_to_channel(self, channel_id: str, message: str, exclude_user: str = None):
        """Broadcast message to all users in channel."""
        if channel_id not in self.active_connections:
            return
        
        disconnected_users = []
        for user_id, websocket in self.active_connections[channel_id].items():
            if exclude_user and user_id == exclude_user:
                continue
            
            try:
                await websocket.send_text(message)
            except Exception:
                # Connection is dead, mark for removal
                disconnected_users.append(user_id)
        
        # Remove disconnected users
        for user_id in disconnected_users:
            self.disconnect(channel_id, user_id)
    
    async def broadcast_new_message(self, channel_id: str, message_data: dict, exclude_user: str = None):
        """Broadcast new message to channel."""
        websocket_message = {
            "type": "new_message",
            "data": message_data
        }
        await self.broadcast_to_channel(
            channel_id, 
            json.dumps(websocket_message), 
            exclude_user
        )
    
    async def broadcast_user_typing(self, channel_id: str, user_id: str, is_typing: bool):
        """Broadcast user typing status to channel."""
        typing_message = {
            "type": "user_typing",
            "data": {
                "user_id": user_id,
                "channel_id": channel_id,
                "is_typing": is_typing
            }
        }
        await self.broadcast_to_channel(
            channel_id, 
            json.dumps(typing_message), 
            exclude_user=user_id
        )
    
    async def broadcast_to_workspace(self, workspace_id: str, message: str):
        """Broadcast message to all users in a workspace."""
        # For now, we'll broadcast to all active connections
        # In a real implementation, you'd want to track workspace memberships
        for channel_id, connections in self.active_connections.items():
            for user_id, websocket in connections.items():
                try:
                    await websocket.send_text(message)
                except Exception as e:
                    logger.error("Error broadcasting to workspace", error=str(e), user_id=user_id, workspace_id=workspace_id)
    
    async def send_notification(self, user_id: str, notification_data: dict):
        """Send notification to a specific user."""
        # Find user's active connections
        for channel_id, connections in self.active_connections.items():
            if user_id in connections:
                websocket = connections[user_id]
                try:
                    notification_message = {
                        "type": "notification",
                        "data": notification_data
                    }
                    await websocket.send_text(json.dumps(notification_message))
                    logger.info("Notification sent via WebSocket", user_id=user_id, notification_id=notification_data.get("id"))
                except Exception as e:
                    logger.error("Failed to send notification via WebSocket", error=str(e), user_id=user_id)
    
    async def broadcast_thread_reply_added(self, channel_id: str, thread_id: str, reply_data: dict):
        """Broadcast thread reply added event to channel."""
        message = {
            "type": "thread_reply_added",
            "data": {
                "thread_id": thread_id,
                "reply": reply_data
            }
        }
        await self.broadcast_to_channel(channel_id, json.dumps(message))
    
    async def broadcast_mention_created(self, mentioned_user_id: str, message_id: str, author_id: str, channel_id: str, content: str):
        """Broadcast mention created event to mentioned user."""
        message = {
            "type": "mention_created",
            "data": {
                "mention_id": f"mention_{message_id}_{mentioned_user_id}",
                "message_id": message_id,
                "mentioned_user_id": mentioned_user_id,
                "author_id": author_id,
                "channel_id": channel_id,
                "content": content
            }
        }
        
        # Send to mentioned user if they're connected
        if channel_id in self.active_connections and mentioned_user_id in self.active_connections[channel_id]:
            try:
                await self.active_connections[channel_id][mentioned_user_id].send_text(json.dumps(message))
            except Exception as e:
                logger.error(f"Failed to send mention notification to user {mentioned_user_id}: {e}")
    
    async def broadcast_user_status_change(self, channel_id: str, user_id: str, status: str):
        """Broadcast user status change to channel."""
        status_message = {
            "type": "user_status_change",
            "data": {
                "user_id": user_id,
                "status": status
            }
        }
        await self.broadcast_to_channel(
            channel_id, 
            json.dumps(status_message)
        )
    
    def get_channel_users(self, channel_id: str) -> List[str]:
        """Get list of connected users in channel."""
        if channel_id not in self.active_connections:
            return []
        return list(self.active_connections[channel_id].keys())
    
    def is_user_typing(self, channel_id: str, user_id: str) -> bool:
        """Check if user is currently typing in channel."""
        if channel_id not in self.typing_users:
            return False
        return user_id in self.typing_users[channel_id]
    
    def set_user_typing(self, channel_id: str, user_id: str, is_typing: bool):
        """Set user typing status in channel."""
        if channel_id not in self.typing_users:
            self.typing_users[channel_id] = {}
        
        if is_typing:
            self.typing_users[channel_id][user_id] = datetime.utcnow()
        elif user_id in self.typing_users[channel_id]:
            del self.typing_users[channel_id][user_id]


# Global connection manager
manager = ConnectionManager()


async def get_current_user_from_token(token: str, db: Prisma) -> dict:
    """Get current user from Clerk JWT token."""
    try:
        # Verify token with Clerk
        payload = await clerk_auth.verify_token(token)
        
        # Extract user info from Clerk payload
        clerk_id = payload.get("sub")
        if not clerk_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token payload"
            )
        
        # Get or create user in database
        user = await get_or_create_user(db, payload)
        
        return {
            "clerk_id": clerk_id,
            "user_id": user.id,
            "email": user.email,
            "username": user.username,
            "full_name": user.fullName,
            "avatar_url": user.avatarUrl,
            "payload": payload
        }
    
    except Exception as e:
        logger.error("WebSocket authentication error", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token"
        )


async def get_or_create_user(db: Prisma, payload: dict) -> any:
    """Get or create user in database from Clerk payload."""
    clerk_id = payload.get("sub")
    
    if not clerk_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid user data in token"
        )
    
    try:
        # First try to get existing user from cache/database
        user = await user_service.get_user_by_clerk_id(db, clerk_id, use_cache=True)
        
        if user:
            logger.debug("User found in cache/database", clerk_id=clerk_id, user_id=user.id)
            return user
        
        # User doesn't exist, create new one
        logger.info("User not found, creating new user via WebSocket", clerk_id=clerk_id)
        user = await user_service.create_user(db, clerk_id)
        return user
        
    except ValueError as e:
        # Handle missing email case
        logger.error(f"WebSocket user validation error: {e}", clerk_id=clerk_id)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"User validation failed: {str(e)}"
        )
    except Exception as e:
        # Handle event loop closed error and other exceptions
        if "Event loop is closed" in str(e) or "RuntimeError" in str(type(e).__name__):
            logger.warning("Event loop error in WebSocket authentication, using fallback user creation", 
                          clerk_id=clerk_id, error=str(e))
            try:
                # Try to create fallback user
                user = await user_service.create_fallback_user(db, clerk_id)
                return user
            except Exception as fallback_error:
                logger.error("Fallback user creation failed in WebSocket", 
                           clerk_id=clerk_id, error=str(fallback_error))
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Service temporarily unavailable. Please try again."
                )
        else:
            logger.error("Unexpected error in WebSocket user creation", 
                        clerk_id=clerk_id, error=str(e))
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Internal server error"
            )


@router.get("/jwks-health")
async def check_jwks_health():
    """Check if JWKS endpoint is accessible from Render."""
    try:
        # Try to fetch JWKS keys
        import httpx
        jwks_url = settings.CLERK_JWKS_URL
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(jwks_url)
            if response.status_code == 200:
                return {
                    "status": "healthy",
                    "jwks_url": jwks_url,
                    "response_time_ms": response.elapsed.total_seconds() * 1000
                }
            else:
                return {
                    "status": "unhealthy",
                    "jwks_url": jwks_url,
                    "status_code": response.status_code
                }
    except Exception as e:
        return {
            "status": "unhealthy",
            "jwks_url": settings.CLERK_JWKS_URL,
            "error": str(e)
        }

@router.get("/token-status")
async def check_token_status(
    token: str = Query(..., description="Clerk JWT token")
):
    """Check if token is valid and not expired."""
    try:
        # Try to verify the token
        payload = await clerk_auth.verify_token(token)
        return {
            "valid": True,
            "expired": False,
            "user_id": payload.get("sub"),
            "expires_at": payload.get("exp")
        }
        
    except HTTPException as e:
        return {
            "valid": False,
            "expired": "expired" in str(e.detail).lower(),
            "message": str(e.detail)
        }
    except Exception as e:
        return {
            "valid": False,
            "expired": False,
            "message": "Token validation failed"
        }


@router.websocket("/{channel_id}")
async def websocket_endpoint(
    websocket: WebSocket,
    channel_id: str,
    token: str = Query(..., description="Clerk JWT token"),
    db: Prisma = Depends(get_db)
):
    """WebSocket endpoint for real-time chat with Clerk authentication."""
    # logger.info("WebSocket connection attempt", channel_id=channel_id, token_length=len(token) if token else 0)
    
    # Verify authentication
    if not token:
        logger.error("WebSocket connection rejected: No token provided")
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    
    try:
        user = await get_current_user_from_token(token, db)
        # logger.info("WebSocket authentication successful", user_id=user["user_id"], clerk_id=user["clerk_id"])
        
        # Verify user has access to the channel
        channel = await db.channel.find_unique(
            where={"id": channel_id},
            include={"workspace": True}
        )
        
        if not channel:
            logger.error("WebSocket connection rejected: Channel not found", channel_id=channel_id)
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        
        # Check if user is in the workspace that contains this channel
        user_workspace = await db.userworkspace.find_first(
            where={
                "userId": user["user_id"],
                "workspaceId": channel.workspaceId
            }
        )
        
        if not user_workspace:
            logger.error("WebSocket connection rejected: User not in workspace", 
                        user_id=user["user_id"], workspace_id=channel.workspaceId, channel_id=channel_id)
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
            
        # logger.info("WebSocket channel access verified", 
        #            user_id=user["user_id"], channel_id=channel_id, workspace_id=channel.workspaceId)
        
    except HTTPException as e:
        if e.status_code == 401:
            # Check if it's a token expiration issue
            if "expired" in str(e.detail).lower():
                logger.warning("WebSocket connection rejected: Token expired", 
                             user_id=user.get("user_id", "unknown"), 
                             channel_id=channel_id)
                # Send specific error message for token expiration
                await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Token expired")
            else:
                logger.error("WebSocket authentication failed: Invalid token", 
                           error=str(e), status_code=e.status_code)
                await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Invalid token")
        else:
            logger.error("WebSocket authentication failed", error=str(e), status_code=e.status_code)
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    except Exception as e:
        logger.error("Unexpected WebSocket authentication error", error=str(e))
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    
    # Connect to channel
    await manager.connect(websocket, channel_id, user["user_id"])
    
    try:
        while True:
            # Receive message from client
            data = await websocket.receive_text()
            
            try:
                message_data = json.loads(data)
                message_type = message_data.get("type")
                
                if message_type == "join_channel":
                    # User joined channel (already handled in connect)
                    join_message = {
                        "type": "join_channel",
                        "data": {"channel_id": channel_id}
                    }
                    await manager.send_personal_message(json.dumps(join_message), websocket)
                
                elif message_type == "send_message":
                    # Handle message sending
                    await handle_send_message(
                        message_data, user, channel_id, db
                    )
                
                elif message_type == "user_typing":
                    # Handle typing indicator
                    await handle_user_typing(
                        message_data, user, channel_id
                    )
                
                elif message_type == "ping":
                    # Handle ping for connection keep-alive
                    pong_message = {"type": "pong", "timestamp": datetime.utcnow().isoformat()}
                    await manager.send_personal_message(json.dumps(pong_message), websocket)
                
                elif message_type == "ticket_created":
                    # Handle ticket creation notification
                    await handle_ticket_created(message_data, user, channel_id, db)
                
                elif message_type == "ticket_updated":
                    # Handle ticket update notification
                    await handle_ticket_updated(message_data, user, channel_id, db)
                
                else:
                    # Unknown message type
                    error_message = {
                        "type": "error",
                        "message": f"Unknown message type: {message_type}"
                    }
                    await manager.send_personal_message(json.dumps(error_message), websocket)
            
            except json.JSONDecodeError:
                error_message = {
                    "type": "error",
                    "message": "Invalid JSON format"
                }
                await manager.send_personal_message(json.dumps(error_message), websocket)
            
            except Exception as e:
                logger.error("WebSocket message handling error", error=str(e), user_id=user["user_id"], channel_id=channel_id)
                error_message = {
                    "type": "error",
                    "message": "Internal server error"
                }
                await manager.send_personal_message(json.dumps(error_message), websocket)
    
    except WebSocketDisconnect:
        # User disconnected
        manager.disconnect(channel_id, user["user_id"])
        await manager.broadcast_user_status_change(channel_id, user["user_id"], "offline")
    
    except Exception as e:
        # Handle other exceptions
        logger.error("WebSocket exception", error=str(e), user_id=user["user_id"], channel_id=channel_id)
        manager.disconnect(channel_id, user["user_id"])


async def handle_send_message(message_data: dict, user: dict, channel_id: str, db: Prisma):
    """Handle send message WebSocket event."""
    try:
        data = message_data.get("data", {})
        content = data.get("content", "").strip()
        
        if not content:
            error_message = {
                "type": "error",
                "message": "Message content cannot be empty"
            }
            await manager.send_personal_message(
                json.dumps(error_message), 
                manager.active_connections[channel_id][user["user_id"]]
            )
            return
        
        # Get the workspace ID from the channel
        channel = await db.channel.find_unique(
            where={"id": channel_id},
            include={"workspace": True}
        )
        
        if not channel:
            logger.error("Channel not found for message", channel_id=channel_id)
            return
        
        # Create message in database using Prisma
        # logger.info("Creating message in database", 
        #            user_id=user["user_id"], 
        #            channel_id=channel_id, 
        #            workspace_id=channel.workspaceId,
        #            content_length=len(content))
        
        message = await db.message.create(
            data={
                "content": content,
                "messageType": data.get("message_type", "text"),
                "parentMessageId": data.get("parent_message_id"),
                "userId": user["user_id"],
                "workspaceId": channel.workspaceId,
                "channelId": channel_id
            }
        )
        
        # logger.info("Message created successfully", message_id=message.id)
        
        # Create attachments if provided
        attachments_data = data.get("attachments", [])
        attachments = []
        for attachment_data in attachments_data:
            attachment = await db.messageattachment.create(
                data={
                    "messageId": message.id,
                    "filename": attachment_data.get("filename"),
                    "originalFilename": attachment_data.get("original_filename"),
                    "fileSize": attachment_data.get("file_size"),
                    "mimeType": attachment_data.get("mime_type"),
                    "fileUrl": attachment_data.get("file_url"),
                    "width": attachment_data.get("width"),
                    "height": attachment_data.get("height"),
                    "duration": attachment_data.get("duration")
                }
            )
            attachments.append(attachment)
        
        # Prepare message data for broadcast
        message_response = {
            "id": message.id,
            "user": {
                "id": user["user_id"],
                "name": user["full_name"],
                "avatar": user["avatar_url"],
                "isOnline": True,
                "role": "USER"
            },
            "content": message.content,
            "timestamp": message.createdAt.isoformat(),
            "channel_id": channel_id,
            "parent_message_id": message.parentMessageId,
            "attachments": [
                {
                    "id": att.id,
                    "filename": att.filename,
                    "original_filename": att.originalFilename,
                    "file_size": att.fileSize,
                    "mime_type": att.mimeType,
                    "file_url": att.fileUrl,
                    "width": att.width,
                    "height": att.height,
                    "duration": att.duration,
                    "created_at": att.createdAt.isoformat()
                }
                for att in attachments
            ],
            "reactions": []
        }
        
        # Parse and notify mentions
        try:
            logger.info("🚀 CALLING MENTION PARSING FROM WEBSOCKET", 
                       content=content, 
                       message_id=message.id, 
                       author_id=user["user_id"])
            from app.services.notification_service import get_notification_service
            notification_service = get_notification_service(db)
            await notification_service.parse_and_notify_mentions(
                content=content,
                message_id=message.id,
                author_id=user["user_id"]
            )
        except Exception as e:
            # Enhanced error logging for debugging
            logger.error("Failed to parse mentions in WebSocket message", 
                        error=str(e), 
                        message_id=message.id,
                        author_id=user["user_id"],
                        error_type=type(e).__name__,
                        content=content)
        
        # Broadcast to all users in channel
        await manager.broadcast_new_message(channel_id, message_response)
        
        # If this is a thread reply, broadcast thread reply event
        if message.parentMessageId:
            await manager.broadcast_thread_reply_added(
                channel_id, 
                message.parentMessageId, 
                {
                    "id": message.id,
                    "content": message.content,
                    "user": {
                        "id": user["user_id"],
                        "name": user["full_name"],
                        "avatar": user["avatar_url"]
                    },
                    "timestamp": message.createdAt.isoformat()
                }
            )
        
        # logger.info("Message sent via WebSocket", message_id=message.id, user_id=user["user_id"], channel_id=channel_id)
    
    except Exception as e:
        logger.error("Failed to send message via WebSocket", error=str(e), user_id=user["user_id"], channel_id=channel_id)
        
        error_message = {
            "type": "error",
            "message": "Failed to send message"
        }
        await manager.send_personal_message(
            json.dumps(error_message), 
            manager.active_connections[channel_id][user["user_id"]]
        )


async def handle_user_typing(message_data: dict, user: dict, channel_id: str):
    """Handle user typing WebSocket event."""
    try:
        data = message_data.get("data", {})
        is_typing = data.get("is_typing", False)
        
        # Update typing status
        manager.set_user_typing(channel_id, user["user_id"], is_typing)
        
        # Broadcast typing status to other users
        await manager.broadcast_user_typing(channel_id, user["user_id"], is_typing)
        
        # If user started typing, set a timer to stop typing after 3 seconds
        if is_typing:
            asyncio.create_task(stop_typing_after_delay(channel_id, user["user_id"], 3.0))
    
    except Exception as e:
        logger.error("WebSocket typing error", error=str(e), user_id=user["user_id"], channel_id=channel_id)


async def stop_typing_after_delay(channel_id: str, user_id: str, delay: float):
    """Stop typing indicator after delay."""
    await asyncio.sleep(delay)
    
    # Check if user is still typing
    if manager.is_user_typing(channel_id, user_id):
        manager.set_user_typing(channel_id, user_id, False)
        await manager.broadcast_user_typing(channel_id, user_id, False)


# Background task to clean up old typing indicators
async def cleanup_typing_indicators():
    """Clean up old typing indicators."""
    while True:
        try:
            current_time = datetime.utcnow()
            
            for channel_id, typing_users in manager.typing_users.items():
                users_to_remove = []
                
                for user_id, typing_time in typing_users.items():
                    # Remove typing indicator if older than 5 seconds
                    if (current_time - typing_time).total_seconds() > 5:
                        users_to_remove.append(user_id)
                
                for user_id in users_to_remove:
                    del typing_users[user_id]
                    await manager.broadcast_user_typing(channel_id, user_id, False)
            
            await asyncio.sleep(100)  # Run every 10 seconds (reduced from 1 second)
        
        except Exception as e:
            logger.error("Typing cleanup error", error=str(e))
            await asyncio.sleep(5)  # Wait longer on error


async def handle_ticket_created(message_data: dict, user: dict, channel_id: str, db: Prisma):
    """Handle ticket creation WebSocket event."""
    try:
        ticket_data = message_data.get("data", {})
        workspace_id = ticket_data.get("workspace_id")
        
        if not workspace_id:
            logger.error("No workspace_id in ticket creation data")
            return
        
        # Broadcast ticket creation to all users in the workspace
        ticket_message = {
            "type": "ticket_created",
            "data": {
                "ticket": ticket_data,
                "created_by": user["user_id"],
                "workspace_id": workspace_id,
                "timestamp": datetime.utcnow().isoformat()
            }
        }
        
        # Send to all users in the workspace (we'll need to get workspace users)
        await manager.broadcast_to_workspace(workspace_id, json.dumps(ticket_message))
        
        # logger.info("Ticket creation broadcasted", ticket_id=ticket_data.get("id"), workspace_id=workspace_id)
        
    except Exception as e:
        logger.error("Ticket creation broadcast error", error=str(e), user_id=user["user_id"])


async def handle_ticket_updated(message_data: dict, user: dict, channel_id: str, db: Prisma):
    """Handle ticket update WebSocket event."""
    try:
        ticket_data = message_data.get("data", {})
        workspace_id = ticket_data.get("workspace_id")
        
        if not workspace_id:
            logger.error("No workspace_id in ticket update data")
            return
        
        # Broadcast ticket update to all users in the workspace
        ticket_message = {
            "type": "ticket_updated",
            "data": {
                "ticket": ticket_data,
                "updated_by": user["user_id"],
                "workspace_id": workspace_id,
                "timestamp": datetime.utcnow().isoformat()
            }
        }
        
        # Send to all users in the workspace
        await manager.broadcast_to_workspace(workspace_id, json.dumps(ticket_message))
        
        # logger.info("Ticket update broadcasted", ticket_id=ticket_data.get("id"), workspace_id=workspace_id)
        
    except Exception as e:
        logger.error("Ticket update broadcast error", error=str(e), user_id=user["user_id"])