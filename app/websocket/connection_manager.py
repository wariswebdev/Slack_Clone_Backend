# ─────────────────────────────────────────────────────────────
#  Inceptra™ / Abdullah007 — handcrafted component
#  Author: Abdullah (Abdullah007bajwa)
# ─────────────────────────────────────────────────────────────

"""WebSocket connection manager for handling multiple connections."""

import asyncio
import json
from typing import Dict, List, Set, Optional
from datetime import datetime, timedelta
from dataclasses import dataclass

from fastapi import WebSocket

from app.core.logging import audit_logger


@dataclass
class ConnectionInfo:
    """Information about a WebSocket connection."""
    websocket: WebSocket
    user_id: str
    channel_id: int
    connected_at: datetime
    last_activity: datetime
    is_typing: bool = False
    typing_since: Optional[datetime] = None


class ConnectionManager:
    """Manages WebSocket connections across multiple channels."""
    
    def __init__(self):
        # Active connections: {connection_id: ConnectionInfo}
        self.connections: Dict[str, ConnectionInfo] = {}
        # User connections: {user_id: Set[connection_id]}
        self.user_connections: Dict[str, Set[str]] = {}
        # Channel connections: {channel_id: Set[connection_id]}
        self.channel_connections: Dict[int, Set[str]] = {}
        # Connection ID counter
        self.connection_counter = 0
    
    def _generate_connection_id(self) -> str:
        """Generate unique connection ID."""
        self.connection_counter += 1
        return f"conn_{self.connection_counter}_{datetime.utcnow().timestamp()}"
    
    async def connect(self, websocket: WebSocket, user_id: str, channel_id: int) -> str:
        """Accept WebSocket connection and register it."""
        await websocket.accept()
        
        connection_id = self._generate_connection_id()
        connection_info = ConnectionInfo(
            websocket=websocket,
            user_id=user_id,
            channel_id=channel_id,
            connected_at=datetime.utcnow(),
            last_activity=datetime.utcnow()
        )
        
        # Register connection
        self.connections[connection_id] = connection_info
        
        # Add to user connections
        if user_id not in self.user_connections:
            self.user_connections[user_id] = set()
        self.user_connections[user_id].add(connection_id)
        
        # Add to channel connections
        if channel_id not in self.channel_connections:
            self.channel_connections[channel_id] = set()
        self.channel_connections[channel_id].add(connection_id)
        
        audit_logger.log_admin_action(
            admin_user_id=user_id,
            action="websocket_connect",
            target_user_id=user_id,
            details={
                "connection_id": connection_id,
                "channel_id": channel_id
            }
        )
        
        return connection_id
    
    def disconnect(self, connection_id: str):
        """Remove WebSocket connection."""
        if connection_id not in self.connections:
            return
        
        connection_info = self.connections[connection_id]
        user_id = connection_info.user_id
        channel_id = connection_info.channel_id
        
        # Remove from user connections
        if user_id in self.user_connections:
            self.user_connections[user_id].discard(connection_id)
            if not self.user_connections[user_id]:
                del self.user_connections[user_id]
        
        # Remove from channel connections
        if channel_id in self.channel_connections:
            self.channel_connections[channel_id].discard(connection_id)
            if not self.channel_connections[channel_id]:
                del self.channel_connections[channel_id]
        
        # Remove connection
        del self.connections[connection_id]
        
        audit_logger.log_admin_action(
            admin_user_id=user_id,
            action="websocket_disconnect",
            target_user_id=user_id,
            details={
                "connection_id": connection_id,
                "channel_id": channel_id
            }
        )
    
    async def send_to_connection(self, connection_id: str, message: str) -> bool:
        """Send message to specific connection."""
        if connection_id not in self.connections:
            return False
        
        connection_info = self.connections[connection_id]
        
        try:
            await connection_info.websocket.send_text(message)
            connection_info.last_activity = datetime.utcnow()
            return True
        except Exception as e:
            audit_logger.log_admin_action(
                admin_user_id=connection_info.user_id,
                action="websocket_send_error",
                target_user_id=connection_info.user_id,
                details={
                    "connection_id": connection_id,
                    "error": str(e)
                }
            )
            self.disconnect(connection_id)
            return False
    
    async def send_to_user(self, user_id: str, message: str) -> int:
        """Send message to all connections of a user."""
        if user_id not in self.user_connections:
            return 0
        
        sent_count = 0
        connections_to_remove = []
        
        for connection_id in self.user_connections[user_id]:
            if await self.send_to_connection(connection_id, message):
                sent_count += 1
            else:
                connections_to_remove.append(connection_id)
        
        # Remove failed connections
        for connection_id in connections_to_remove:
            self.disconnect(connection_id)
        
        return sent_count
    
    async def broadcast_to_channel(self, channel_id: int, message: str, exclude_user: str = None) -> int:
        """Broadcast message to all connections in a channel."""
        if channel_id not in self.channel_connections:
            return 0
        
        sent_count = 0
        connections_to_remove = []
        
        for connection_id in self.channel_connections[channel_id]:
            connection_info = self.connections[connection_id]
            
            # Skip excluded user
            if exclude_user and connection_info.user_id == exclude_user:
                continue
            
            if await self.send_to_connection(connection_id, message):
                sent_count += 1
            else:
                connections_to_remove.append(connection_id)
        
        # Remove failed connections
        for connection_id in connections_to_remove:
            self.disconnect(connection_id)
        
        return sent_count
    
    async def broadcast_to_all(self, message: str) -> int:
        """Broadcast message to all connections."""
        sent_count = 0
        connections_to_remove = []
        
        for connection_id in self.connections:
            if await self.send_to_connection(connection_id, message):
                sent_count += 1
            else:
                connections_to_remove.append(connection_id)
        
        # Remove failed connections
        for connection_id in connections_to_remove:
            self.disconnect(connection_id)
        
        return sent_count
    
    def get_total_connections(self) -> int:
        """Get total number of active connections."""
        return len(self.connections)
    
    def get_active_users_count(self) -> int:
        """Get number of unique active users."""
        return len(self.user_connections)
    
    async def broadcast_mention_created(self, mentioned_user_id: str, mention_data: dict) -> int:
        """Broadcast mention notification to a specific user."""
        audit_logger.info("Broadcasting mention notification", 
                         mentioned_user_id=mentioned_user_id, 
                         mention_data=mention_data)
        
        if mentioned_user_id not in self.user_connections:
            audit_logger.warning("User not connected for mention notification", 
                                mentioned_user_id=mentioned_user_id)
            return 0
        
        message = {
            "type": "mention_created",
            "data": mention_data
        }
        
        sent_count = 0
        connections_to_remove = []
        
        # Send to all connections of the mentioned user
        for connection_id in self.user_connections[mentioned_user_id]:
            if await self.send_to_connection(connection_id, json.dumps(message)):
                sent_count += 1
                audit_logger.info("Mention notification sent", 
                                connection_id=connection_id, 
                                mentioned_user_id=mentioned_user_id)
            else:
                connections_to_remove.append(connection_id)
        
        # Remove failed connections
        for connection_id in connections_to_remove:
            self.disconnect(connection_id)
        
        audit_logger.info("Mention broadcast completed", 
                         mentioned_user_id=mentioned_user_id, 
                         sent_count=sent_count)
        return sent_count
    
    def get_channel_users(self, channel_id: int) -> List[str]:
        """Get list of unique users in a channel."""
        if channel_id not in self.channel_connections:
            return []
        
        users = set()
        for connection_id in self.channel_connections[channel_id]:
            if connection_id in self.connections:
                users.add(self.connections[connection_id].user_id)
        
        return list(users)
    
    def get_user_channels(self, user_id: str) -> List[int]:
        """Get list of channels a user is connected to."""
        if user_id not in self.user_connections:
            return []
        
        channels = set()
        for connection_id in self.user_connections[user_id]:
            if connection_id in self.connections:
                channels.add(self.connections[connection_id].channel_id)
        
        return list(channels)
    
    def set_user_typing(self, user_id: str, channel_id: int, is_typing: bool):
        """Set user typing status in a channel."""
        if user_id not in self.user_connections:
            return
        
        for connection_id in self.user_connections[user_id]:
            if connection_id in self.connections:
                connection_info = self.connections[connection_id]
                if connection_info.channel_id == channel_id:
                    connection_info.is_typing = is_typing
                    connection_info.typing_since = datetime.utcnow() if is_typing else None
                    break
    
    def get_typing_users(self, channel_id: int) -> List[str]:
        """Get list of users currently typing in a channel."""
        typing_users = []
        
        if channel_id not in self.channel_connections:
            return typing_users
        
        for connection_id in self.channel_connections[channel_id]:
            if connection_id in self.connections:
                connection_info = self.connections[connection_id]
                if connection_info.is_typing:
                    typing_users.append(connection_info.user_id)
        
        return typing_users
    
    def get_connection_stats(self) -> dict:
        """Get connection statistics."""
        total_connections = len(self.connections)
        total_users = len(self.user_connections)
        total_channels = len(self.channel_connections)
        
        # Count typing users
        typing_count = 0
        for connection_info in self.connections.values():
            if connection_info.is_typing:
                typing_count += 1
        
        # Calculate average connection duration
        now = datetime.utcnow()
        total_duration = 0
        for connection_info in self.connections.values():
            duration = (now - connection_info.connected_at).total_seconds()
            total_duration += duration
        
        avg_duration = total_duration / total_connections if total_connections > 0 else 0
        
        return {
            "total_connections": total_connections,
            "total_users": total_users,
            "total_channels": total_channels,
            "typing_users": typing_count,
            "average_connection_duration_seconds": avg_duration
        }
    
    async def cleanup_inactive_connections(self, timeout_minutes: int = 30):
        """Remove connections that have been inactive for too long."""
        now = datetime.utcnow()
        timeout = timedelta(minutes=timeout_minutes)
        connections_to_remove = []
        
        for connection_id, connection_info in self.connections.items():
            if now - connection_info.last_activity > timeout:
                connections_to_remove.append(connection_id)
        
        for connection_id in connections_to_remove:
            self.disconnect(connection_id)
        
        if connections_to_remove:
            audit_logger.log_admin_action(
                admin_user_id="system",
                action="websocket_cleanup",
                target_user_id="system",
                details={
                    "removed_connections": len(connections_to_remove),
                    "timeout_minutes": timeout_minutes
                }
            )
    
    async def cleanup_old_typing_indicators(self, timeout_seconds: int = 10):
        """Remove old typing indicators."""
        now = datetime.utcnow()
        timeout = timedelta(seconds=timeout_seconds)
        
        for connection_id, connection_info in self.connections.items():
            if (connection_info.is_typing and 
                connection_info.typing_since and 
                now - connection_info.typing_since > timeout):
                connection_info.is_typing = False
                connection_info.typing_since = None


# Global connection manager instance
connection_manager = ConnectionManager()


# Background tasks
async def connection_cleanup_task():
    """Background task to clean up inactive connections."""
    while True:
        try:
            await connection_manager.cleanup_inactive_connections()
            await asyncio.sleep(600)  # Run every 10 minutes (reduced from 5 minutes)
        except Exception as e:
            audit_logger.log_admin_action(
                admin_user_id="system",
                action="connection_cleanup_error",
                target_user_id="system",
                details={"error": str(e)}
            )
            await asyncio.sleep(300)  # Wait 5 minutes on error (reduced frequency)


async def typing_cleanup_task():
    """Background task to clean up old typing indicators."""
    while True:
        try:
            await connection_manager.cleanup_old_typing_indicators()
            await asyncio.sleep(300)  # Run every 30 seconds (reduced from 5 seconds)
        except Exception as e:
            audit_logger.log_admin_action(
                admin_user_id="system",
                action="typing_cleanup_error",
                target_user_id="system",
                details={"error": str(e)}
            )
            await asyncio.sleep(60)  # Wait 1 minute on error (reduced frequency)


# Start background tasks
asyncio.create_task(connection_cleanup_task())
asyncio.create_task(typing_cleanup_task())