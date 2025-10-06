
"""Memurai (Redis-compatible) configuration and utilities."""

import json
import asyncio
from typing import Any, Dict, List, Optional, Union
from datetime import timedelta

import redis.asyncio as redis
from redis.asyncio import Redis

from app.core.config import settings
from app.core.logging import logger


class RedisClient:
    """Memurai (Redis-compatible) client wrapper with connection management."""
    
    def __init__(self):
        self._redis: Optional[Redis] = None
        self._pubsub = None
    
    async def connect(self):
        """Connect to Memurai (Redis-compatible)."""
        try:
            self._redis = redis.from_url(
                settings.REDIS_URL,
                encoding="utf-8",
                decode_responses=True,
                socket_connect_timeout=5,
                socket_timeout=5,
                retry_on_timeout=True,
                health_check_interval=30
            )
            
            # Test connection
            await self._redis.ping()
            # logger.info("Connected to Memurai successfully")
            
        except Exception as e:
            logger.error(f"Failed to connect to Memurai: {e}")
            # logger.info("Make sure Memurai is running on the configured URL")
            raise
    
    async def disconnect(self):
        """Disconnect from Memurai."""
        if self._redis:
            await self._redis.close()
            # logger.info("Disconnected from Memurai")
    
    async def get(self, key: str) -> Optional[str]:
        """Get value by key."""
        try:
            if not self._redis:
                await self.connect()
            return await self._redis.get(key)
        except RuntimeError as e:
            if "Event loop is closed" in str(e):
                logger.warning("Event loop closed - Redis operation skipped", key=key)
                return None
            raise
    
    async def set(
        self, 
        key: str, 
        value: Union[str, Dict, List], 
        expire: Optional[timedelta] = None
    ) -> bool:
        """Set key-value pair with optional expiration."""
        try:
            if not self._redis:
                await self.connect()
            
            if isinstance(value, (dict, list)):
                value = json.dumps(value)
            
            return await self._redis.set(key, value, ex=expire)
        except RuntimeError as e:
            if "Event loop is closed" in str(e):
                logger.warning("Event loop closed - Redis set operation skipped", key=key)
                return False
            raise
    
    async def delete(self, key: str) -> bool:
        """Delete key."""
        if not self._redis:
            await self.connect()
        return bool(await self._redis.delete(key))
    
    async def exists(self, key: str) -> bool:
        """Check if key exists."""
        if not self._redis:
            await self.connect()
        return bool(await self._redis.exists(key))
    
    async def expire(self, key: str, seconds: int) -> bool:
        """Set expiration for key."""
        if not self._redis:
            await self.connect()
        return await self._redis.expire(key, seconds)
    
    async def ttl(self, key: str) -> int:
        """Get time to live for key."""
        if not self._redis:
            await self.connect()
        return await self._redis.ttl(key)
    
    async def hget(self, name: str, key: str) -> Optional[str]:
        """Get hash field value."""
        if not self._redis:
            await self.connect()
        return await self._redis.hget(name, key)
    
    async def hset(self, name: str, key: str, value: Union[str, Dict, List]) -> int:
        """Set hash field value."""
        if not self._redis:
            await self.connect()
        
        if isinstance(value, (dict, list)):
            value = json.dumps(value)
        
        return await self._redis.hset(name, key, value)
    
    async def hgetall(self, name: str) -> Dict[str, str]:
        """Get all hash fields."""
        if not self._redis:
            await self.connect()
        return await self._redis.hgetall(name)
    
    async def hdel(self, name: str, *keys: str) -> int:
        """Delete hash fields."""
        if not self._redis:
            await self.connect()
        return await self._redis.hdel(name, *keys)
    
    async def sadd(self, name: str, *values: str) -> int:
        """Add members to set."""
        if not self._redis:
            await self.connect()
        return await self._redis.sadd(name, *values)
    
    async def srem(self, name: str, *values: str) -> int:
        """Remove members from set."""
        if not self._redis:
            await self.connect()
        return await self._redis.srem(name, *values)
    
    async def smembers(self, name: str) -> set:
        """Get all set members."""
        if not self._redis:
            await self.connect()
        return await self._redis.smembers(name)
    
    async def scard(self, name: str) -> int:
        """Get set cardinality."""
        if not self._redis:
            await self.connect()
        return await self._redis.scard(name)
    
    async def publish(self, channel: str, message: Union[str, Dict, List]) -> int:
        """Publish message to channel."""
        if not self._redis:
            await self.connect()
        
        if isinstance(message, (dict, list)):
            message = json.dumps(message)
        
        return await self._redis.publish(channel, message)
    
    async def subscribe(self, *channels: str):
        """Subscribe to channels."""
        if not self._redis:
            await self.connect()
        
        self._pubsub = self._redis.pubsub()
        await self._pubsub.subscribe(*channels)
        return self._pubsub
    
    async def unsubscribe(self, *channels: str):
        """Unsubscribe from channels."""
        if self._pubsub:
            await self._pubsub.unsubscribe(*channels)
    
    async def get_message(self, timeout: float = 0.0):
        """Get message from pubsub."""
        if not self._pubsub:
            return None
        
        try:
            message = await asyncio.wait_for(
                self._pubsub.get_message(ignore_subscribe_messages=True),
                timeout=timeout
            )
            return message
        except asyncio.TimeoutError:
            return None


# Global Redis client instance
redis_client = RedisClient()


# Rate limiting utilities
class RateLimiter:
    """Redis-based rate limiter."""
    
    def __init__(self, redis_client: RedisClient):
        self.redis = redis_client
    
    async def is_allowed(
        self, 
        key: str, 
        limit: int, 
        window: int = 60
    ) -> tuple[bool, int, int]:
        """
        Check if request is allowed within rate limit.
        
        Returns:
            (is_allowed, current_count, remaining_requests)
        """
        current_time = int(asyncio.get_event_loop().time())
        window_start = current_time - window
        
        # Use sliding window counter
        pipe = self.redis._redis.pipeline()
        
        # Remove expired entries
        pipe.zremrangebyscore(key, 0, window_start)
        
        # Count current requests
        pipe.zcard(key)
        
        # Add current request
        pipe.zadd(key, {str(current_time): current_time})
        
        # Set expiration
        pipe.expire(key, window)
        
        results = await pipe.execute()
        current_count = results[1] + 1  # +1 for the request we just added
        
        is_allowed = current_count <= limit
        remaining = max(0, limit - current_count)
        
        return is_allowed, current_count, remaining


# User presence tracking
class PresenceManager:
    """Manage user presence using Redis."""
    
    def __init__(self, redis_client: RedisClient):
        self.redis = redis_client
        self.presence_key = "user_presence"
        self.heartbeat_interval = settings.WEBSOCKET_HEARTBEAT_INTERVAL
    
    async def set_online(self, user_id: str, channel_id: Optional[str] = None):
        """Set user as online."""
        presence_data = {
            "status": "online",
            "last_seen": asyncio.get_event_loop().time(),
            "channel_id": channel_id
        }
        
        await self.redis.hset(
            f"{self.presence_key}:{user_id}",
            mapping=presence_data
        )
        await self.redis.expire(
            f"{self.presence_key}:{user_id}",
            self.heartbeat_interval * 3
        )
    
    async def set_offline(self, user_id: str):
        """Set user as offline."""
        await self.redis.hset(
            f"{self.presence_key}:{user_id}",
            "status",
            "offline"
        )
    
    async def get_presence(self, user_id: str) -> Optional[Dict[str, Any]]:
        """Get user presence."""
        data = await self.redis.hgetall(f"{self.presence_key}:{user_id}")
        if not data:
            return None
        
        # Parse JSON fields
        if "last_seen" in data:
            data["last_seen"] = float(data["last_seen"])
        
        return data
    
    async def get_online_users(self, channel_id: str) -> List[str]:
        """Get list of online users in a channel."""
        online_users = []
        
        # Get all presence keys
        keys = await self.redis._redis.keys(f"{self.presence_key}:*")
        
        for key in keys:
            user_id = key.split(":")[-1]
            presence = await self.get_presence(user_id)
            
            if (presence and 
                presence.get("status") == "online" and 
                presence.get("channel_id") == channel_id):
                online_users.append(user_id)
        
        return online_users


# Global instances
rate_limiter = RateLimiter(redis_client)
presence_manager = PresenceManager(redis_client)