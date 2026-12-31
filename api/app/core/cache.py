"""
In-memory caching service with TTL and invalidation support.
"""
from cachetools import TTLCache
from typing import Optional, Any
import logging

logger = logging.getLogger(__name__)


class CacheService:
    """
    In-memory cache service using TTLCache.
    Provides TTL-based expiration and manual invalidation.
    """
    
    def __init__(self, maxsize: int = 1000, ttl: int = 300):
        """
        Initialize cache service.
        
        Args:
            maxsize: Maximum number of items in cache (default: 1000)
            ttl: Time to live in seconds (default: 300 = 5 minutes)
        """
        self.cache = TTLCache(maxsize=maxsize, ttl=ttl)
        self.maxsize = maxsize
        self.ttl = ttl
        logger.info(f"📦 CacheService initialized (maxsize={maxsize}, ttl={ttl}s)")
    
    def get(self, key: str) -> Optional[Any]:
        """Get value from cache"""
        try:
            value = self.cache.get(key)
            if value is not None:
                logger.debug(f"✅ Cache HIT: {key}")
            else:
                logger.debug(f"❌ Cache MISS: {key}")
            return value
        except Exception as e:
            logger.error(f"Error getting from cache: {e}")
            return None
    
    def set(self, key: str, value: Any) -> bool:
        """Set value in cache"""
        try:
            self.cache[key] = value
            logger.debug(f"💾 Cached: {key}")
            return True
        except Exception as e:
            logger.error(f"Error setting cache: {e}")
            return False
    
    def delete(self, key: str) -> bool:
        """Delete key from cache"""
        try:
            if key in self.cache:
                del self.cache[key]
                logger.debug(f"🗑️  Cache invalidated: {key}")
                return True
            return False
        except Exception as e:
            logger.error(f"Error deleting from cache: {e}")
            return False
    
    def clear(self, pattern: Optional[str] = None) -> int:
        """
        Clear cache entries.
        
        Args:
            pattern: Optional pattern to match keys (if None, clears all)
        
        Returns:
            Number of keys cleared
        """
        if pattern is None:
            # Clear all
            count = len(self.cache)
            self.cache.clear()
            logger.info(f"🗑️  Cache cleared: {count} entries")
            return count
        
        # Clear matching keys
        keys_to_delete = [key for key in self.cache.keys() if pattern in str(key)]
        for key in keys_to_delete:
            del self.cache[key]
        logger.info(f"🗑️  Cache cleared (pattern='{pattern}'): {len(keys_to_delete)} entries")
        return len(keys_to_delete)
    
    def invalidate_pattern(self, pattern: str) -> int:
        """
        Invalidate all cache keys matching a pattern.
        
        Args:
            pattern: Pattern to match in cache keys
        
        Returns:
            Number of keys invalidated
        """
        return self.clear(pattern=pattern)


# Global cache instance
# Dashboard cache: 5 minutes TTL
dashboard_cache = CacheService(maxsize=100, ttl=300)

# List endpoints cache: 2 minutes TTL
list_cache = CacheService(maxsize=500, ttl=120)
