"""
Caching system for frequently accessed data to reduce database queries.
"""

import asyncio
from typing import Any, Dict, Optional, Union
from datetime import datetime, timedelta
import json
import hashlib
import structlog

logger = structlog.get_logger(__name__)

class CacheItem:
    """Cache item with expiration."""
    def __init__(self, value: Any, expires_at: datetime):
        self.value = value
        self.expires_at = expires_at
    
    def is_expired(self) -> bool:
        """Check if cache item has expired."""
        return datetime.utcnow() > self.expires_at

class MemoryCache:
    """In-memory cache with TTL support."""
    
    def __init__(self, default_ttl: int = 300):  # 5 minutes default TTL
        self.cache: Dict[str, CacheItem] = {}
        self.default_ttl = default_ttl
        self.cleanup_task = None
        self._start_cleanup_task()
    
    def _start_cleanup_task(self):
        """Start background task to clean expired items."""
        try:
            if self.cleanup_task is None or self.cleanup_task.done():
                self.cleanup_task = asyncio.create_task(self._cleanup_expired())
        except RuntimeError as e:
            # Handle event loop issues gracefully
            if "Event loop is closed" in str(e):
                logger.warning("Event loop closed - skipping cache cleanup task")
            else:
                logger.warning(f"Failed to start cache cleanup task: {e}")
            # Skip cleanup task if event loop is not available
    
    async def _cleanup_expired(self):
        """Background task to clean up expired cache items."""
        while True:
            try:
                current_time = datetime.utcnow()
                expired_keys = []
                
                for key, item in self.cache.items():
                    if item.is_expired():
                        expired_keys.append(key)
                
                for key in expired_keys:
                    del self.cache[key]
                
                if expired_keys:
                    logger.debug(f"Cleaned up {len(expired_keys)} expired cache items")
                
                await asyncio.sleep(60)  # Clean up every minute
                
            except Exception as e:
                logger.error("Cache cleanup error", error=str(e))
                await asyncio.sleep(300)  # Wait 5 minutes on error
    
    def _generate_key(self, prefix: str, *args) -> str:
        """Generate cache key from prefix and arguments."""
        key_data = f"{prefix}:{':'.join(str(arg) for arg in args)}"
        return hashlib.md5(key_data.encode()).hexdigest()
    
    def get(self, key: str) -> Optional[Any]:
        """Get value from cache."""
        if key in self.cache:
            item = self.cache[key]
            if not item.is_expired():
                return item.value
            else:
                # Remove expired item
                del self.cache[key]
        return None
    
    def set(self, key: str, value: Any, ttl: Optional[int] = None) -> None:
        """Set value in cache with TTL."""
        ttl = ttl or self.default_ttl
        expires_at = datetime.utcnow() + timedelta(seconds=ttl)
        self.cache[key] = CacheItem(value, expires_at)
    
    def delete(self, key: str) -> bool:
        """Delete key from cache."""
        if key in self.cache:
            del self.cache[key]
            return True
        return False
    
    def clear(self) -> None:
        """Clear all cache."""
        self.cache.clear()
    
    def get_stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        total_items = len(self.cache)
        expired_items = sum(1 for item in self.cache.values() if item.is_expired())
        
        return {
            "total_items": total_items,
            "expired_items": expired_items,
            "active_items": total_items - expired_items,
            "memory_usage": f"{len(str(self.cache))} characters"
        }

# Global cache instance
cache = MemoryCache()

# Cache decorator for functions
def cached(ttl: int = 300, key_prefix: str = ""):
    """Decorator to cache function results."""
    def decorator(func):
        async def wrapper(*args, **kwargs):
            # Generate cache key
            cache_key = cache._generate_key(
                key_prefix or func.__name__,
                *args,
                *sorted(kwargs.items())
            )
            
            # Try to get from cache
            cached_result = cache.get(cache_key)
            if cached_result is not None:
                logger.debug(f"Cache hit for {func.__name__}")
                return cached_result
            
            # Execute function and cache result
            result = await func(*args, **kwargs)
            cache.set(cache_key, result, ttl)
            logger.debug(f"Cached result for {func.__name__}")
            
            return result
        
        return wrapper
    return decorator

# Specific cache functions for common data
async def cache_user_data(user_id: str, user_data: Dict[str, Any], ttl: int = 600):
    """Cache user data."""
    cache.set(f"user:{user_id}", user_data, ttl)

async def get_cached_user_data(user_id: str) -> Optional[Dict[str, Any]]:
    """Get cached user data."""
    return cache.get(f"user:{user_id}")

async def cache_channel_data(channel_id: str, channel_data: Dict[str, Any], ttl: int = 300):
    """Cache channel data."""
    cache.set(f"channel:{channel_id}", channel_data, ttl)

async def get_cached_channel_data(channel_id: str) -> Optional[Dict[str, Any]]:
    """Get cached channel data."""
    return cache.get(f"channel:{channel_id}")

async def cache_workspace_data(workspace_id: str, workspace_data: Dict[str, Any], ttl: int = 600):
    """Cache workspace data."""
    cache.set(f"workspace:{workspace_id}", workspace_data, ttl)

async def get_cached_workspace_data(workspace_id: str) -> Optional[Dict[str, Any]]:
    """Get cached workspace data."""
    return cache.get(f"workspace:{workspace_id}")

async def invalidate_user_cache(user_id: str):
    """Invalidate user cache."""
    cache.delete(f"user:{user_id}")

async def invalidate_channel_cache(channel_id: str):
    """Invalidate channel cache."""
    cache.delete(f"channel:{channel_id}")

async def invalidate_workspace_cache(workspace_id: str):
    """Invalidate workspace cache."""
    cache.delete(f"workspace:{workspace_id}")

def get_cache_stats() -> Dict[str, Any]:
    """Get cache statistics."""
    return cache.get_stats()
