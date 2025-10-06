"""
User Profile Cache with TTL for Performance
Reduces database queries and Clerk API calls for frequently accessed user data
"""

import asyncio
from typing import Dict, Any, Optional
from datetime import datetime, timedelta
from app.core.logging import logger

class UserProfileCache:
    """In-memory cache for user profiles with TTL."""
    
    def __init__(self, default_ttl: int = 300):  # 5 minutes default TTL
        self.cache: Dict[str, Dict[str, Any]] = {}
        self.default_ttl = default_ttl
        self._cleanup_task = None
        self._cleanup_started = False
    
    def _start_cleanup_task(self):
        """Start background task to clean up expired entries."""
        if not self._cleanup_started:
            try:
                loop = asyncio.get_running_loop()
                if self._cleanup_task is None or self._cleanup_task.done():
                    self._cleanup_task = loop.create_task(self._cleanup_expired_entries())
                    self._cleanup_started = True
            except RuntimeError as e:
                # Handle event loop issues gracefully
                if "Event loop is closed" in str(e):
                    logger.warning("Event loop closed - skipping cache cleanup task")
                else:
                    logger.warning(f"Failed to start cache cleanup task: {e}")
                # No event loop running, skip cleanup task for now
                pass
    
    async def _cleanup_expired_entries(self):
        """Remove expired entries from cache."""
        while True:
            try:
                current_time = datetime.utcnow()
                expired_keys = []
                
                for key, data in self.cache.items():
                    if 'expires_at' in data:
                        if current_time > data['expires_at']:
                            expired_keys.append(key)
                
                for key in expired_keys:
                    del self.cache[key]
                
                if expired_keys:
                    logger.debug(f"Cleaned up {len(expired_keys)} expired cache entries")
                
                # Run cleanup every 60 seconds
                await asyncio.sleep(60)
                
            except Exception as e:
                logger.error("Cache cleanup error", error=str(e))
                await asyncio.sleep(60)
    
    def _is_expired(self, data: Dict[str, Any]) -> bool:
        """Check if cache entry is expired."""
        if 'expires_at' not in data:
            return True
        
        return datetime.utcnow() > data['expires_at']
    
    def get(self, key: str) -> Optional[Dict[str, Any]]:
        """Get cached user profile."""
        self._start_cleanup_task()  # Start cleanup task if not already started
        
        if key not in self.cache:
            return None
        
        data = self.cache[key]
        
        if self._is_expired(data):
            del self.cache[key]
            return None
        
        return data.get('user_data')
    
    def set(self, key: str, user_data: Dict[str, Any], ttl: Optional[int] = None) -> None:
        """Cache user profile with TTL."""
        self._start_cleanup_task()  # Start cleanup task if not already started
        
        ttl = ttl or self.default_ttl
        expires_at = datetime.utcnow() + timedelta(seconds=ttl)
        
        self.cache[key] = {
            'user_data': user_data,
            'expires_at': expires_at,
            'cached_at': datetime.utcnow()
        }
        
        logger.debug(f"Cached user profile for key: {key}", 
                    ttl=ttl, 
                    expires_at=expires_at.isoformat())
    
    def invalidate(self, key: str) -> None:
        """Remove specific entry from cache."""
        if key in self.cache:
            del self.cache[key]
            logger.debug(f"Invalidated cache for key: {key}")
    
    def invalidate_pattern(self, pattern: str) -> None:
        """Remove entries matching pattern from cache."""
        keys_to_remove = [key for key in self.cache.keys() if pattern in key]
        
        for key in keys_to_remove:
            del self.cache[key]
        
        if keys_to_remove:
            logger.debug(f"Invalidated {len(keys_to_remove)} cache entries matching pattern: {pattern}")
    
    def clear(self) -> None:
        """Clear all cache entries."""
        self.cache.clear()
        logger.info("User profile cache cleared")
    
    def get_stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        current_time = datetime.utcnow()
        active_entries = 0
        expired_entries = 0
        
        for data in self.cache.values():
            if self._is_expired(data):
                expired_entries += 1
            else:
                active_entries += 1
        
        return {
            'total_entries': len(self.cache),
            'active_entries': active_entries,
            'expired_entries': expired_entries,
            'cache_hit_rate': getattr(self, '_hit_count', 0) / max(getattr(self, '_total_requests', 1), 1)
        }

# Global cache instance
user_cache = UserProfileCache()

# Cache key generators
def get_user_cache_key(clerk_id: str) -> str:
    """Generate cache key for user by Clerk ID."""
    return f"user:clerk:{clerk_id}"

def get_user_by_id_cache_key(user_id: str) -> str:
    """Generate cache key for user by database ID."""
    return f"user:id:{user_id}"

def get_user_by_email_cache_key(email: str) -> str:
    """Generate cache key for user by email."""
    return f"user:email:{email.lower()}"
