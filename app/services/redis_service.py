"""
Redis service for caching and real-time features.
"""
import json
import asyncio
from typing import Any, Optional, Dict, List
import redis.asyncio as redis
from redis.asyncio import Redis
import structlog
from ..core.config import settings

logger = structlog.get_logger(__name__)

class RedisService:
    """Service for Redis operations."""
    
    def __init__(self):
        self.redis_client: Optional[Redis] = None
        self.connected = False
    
    async def connect(self):
        """Connect to Redis."""
        try:
            self.redis_client = redis.from_url(
                settings.REDIS_URL,
                encoding="utf-8",
                decode_responses=True
            )
            
            # Test connection
            await self.redis_client.ping()
            self.connected = True
            logger.info("Connected to Redis successfully")
            
        except Exception as e:
            logger.error("Failed to connect to Redis", error=str(e))
            self.connected = False
            raise
    
    async def disconnect(self):
        """Disconnect from Redis."""
        if self.redis_client:
            await self.redis_client.close()
            self.connected = False
            logger.info("Disconnected from Redis")
    
    async def set(self, key: str, value: Any, expire: Optional[int] = None) -> bool:
        """Set a key-value pair in Redis."""
        if not self.connected or not self.redis_client:
            logger.warning("Redis not connected, skipping set operation")
            return False
        
        try:
            # Serialize value if it's not a string
            if not isinstance(value, str):
                value = json.dumps(value)
            
            await self.redis_client.set(key, value, ex=expire)
            logger.debug("Set Redis key", key=key, expire=expire)
            return True
            
        except Exception as e:
            logger.error("Failed to set Redis key", error=str(e), key=key)
            return False
    
    async def get(self, key: str) -> Optional[Any]:
        """Get a value from Redis."""
        if not self.connected or not self.redis_client:
            logger.warning("Redis not connected, skipping get operation")
            return None
        
        try:
            value = await self.redis_client.get(key)
            if value is None:
                return None
            
            # Try to deserialize JSON
            try:
                return json.loads(value)
            except (json.JSONDecodeError, TypeError):
                return value
                
        except Exception as e:
            logger.error("Failed to get Redis key", error=str(e), key=key)
            return None
    
    async def delete(self, key: str) -> bool:
        """Delete a key from Redis."""
        if not self.connected or not self.redis_client:
            logger.warning("Redis not connected, skipping delete operation")
            return False
        
        try:
            result = await self.redis_client.delete(key)
            logger.debug("Deleted Redis key", key=key, result=result)
            return bool(result)
            
        except Exception as e:
            logger.error("Failed to delete Redis key", error=str(e), key=key)
            return False
    
    async def exists(self, key: str) -> bool:
        """Check if a key exists in Redis."""
        if not self.connected or not self.redis_client:
            return False
        
        try:
            result = await self.redis_client.exists(key)
            return bool(result)
        except Exception as e:
            logger.error("Failed to check Redis key existence", error=str(e), key=key)
            return False
    
    async def expire(self, key: str, seconds: int) -> bool:
        """Set expiration for a key."""
        if not self.connected or not self.redis_client:
            return False
        
        try:
            result = await self.redis_client.expire(key, seconds)
            return bool(result)
        except Exception as e:
            logger.error("Failed to set Redis key expiration", error=str(e), key=key)
            return False
    
    async def hset(self, name: str, mapping: Dict[str, Any]) -> bool:
        """Set hash fields in Redis."""
        if not self.connected or not self.redis_client:
            return False
        
        try:
            # Serialize values
            serialized_mapping = {}
            for k, v in mapping.items():
                if not isinstance(v, str):
                    serialized_mapping[k] = json.dumps(v)
                else:
                    serialized_mapping[k] = v
            
            await self.redis_client.hset(name, mapping=serialized_mapping)
            logger.debug("Set Redis hash", name=name, fields=list(mapping.keys()))
            return True
            
        except Exception as e:
            logger.error("Failed to set Redis hash", error=str(e), name=name)
            return False
    
    async def hget(self, name: str, key: str) -> Optional[Any]:
        """Get a hash field from Redis."""
        if not self.connected or not self.redis_client:
            return None
        
        try:
            value = await self.redis_client.hget(name, key)
            if value is None:
                return None
            
            # Try to deserialize JSON
            try:
                return json.loads(value)
            except (json.JSONDecodeError, TypeError):
                return value
                
        except Exception as e:
            logger.error("Failed to get Redis hash field", error=str(e), name=name, key=key)
            return None
    
    async def hgetall(self, name: str) -> Dict[str, Any]:
        """Get all hash fields from Redis."""
        if not self.connected or not self.redis_client:
            return {}
        
        try:
            result = await self.redis_client.hgetall(name)
            
            # Deserialize values
            deserialized = {}
            for k, v in result.items():
                try:
                    deserialized[k] = json.loads(v)
                except (json.JSONDecodeError, TypeError):
                    deserialized[k] = v
            
            return deserialized
            
        except Exception as e:
            logger.error("Failed to get Redis hash", error=str(e), name=name)
            return {}
    
    async def lpush(self, name: str, *values: Any) -> bool:
        """Push values to the left of a list."""
        if not self.connected or not self.redis_client:
            return False
        
        try:
            # Serialize values
            serialized_values = []
            for value in values:
                if not isinstance(value, str):
                    serialized_values.append(json.dumps(value))
                else:
                    serialized_values.append(value)
            
            await self.redis_client.lpush(name, *serialized_values)
            logger.debug("Pushed to Redis list", name=name, count=len(values))
            return True
            
        except Exception as e:
            logger.error("Failed to push to Redis list", error=str(e), name=name)
            return False
    
    async def lrange(self, name: str, start: int = 0, end: int = -1) -> List[Any]:
        """Get a range of values from a list."""
        if not self.connected or not self.redis_client:
            return []
        
        try:
            values = await self.redis_client.lrange(name, start, end)
            
            # Deserialize values
            deserialized = []
            for value in values:
                try:
                    deserialized.append(json.loads(value))
                except (json.JSONDecodeError, TypeError):
                    deserialized.append(value)
            
            return deserialized
            
        except Exception as e:
            logger.error("Failed to get Redis list range", error=str(e), name=name)
            return []
    
    async def publish(self, channel: str, message: Any) -> bool:
        """Publish a message to a Redis channel."""
        if not self.connected or not self.redis_client:
            return False
        
        try:
            # Serialize message
            if not isinstance(message, str):
                message = json.dumps(message)
            
            await self.redis_client.publish(channel, message)
            logger.debug("Published to Redis channel", channel=channel)
            return True
            
        except Exception as e:
            logger.error("Failed to publish to Redis channel", error=str(e), channel=channel)
            return False

# Global Redis service instance
redis_service = RedisService()
