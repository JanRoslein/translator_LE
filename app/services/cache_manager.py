"""
Cache manager backed by Redis with an in-memory fallback.

Consolidated from the previous `app_services/cache_manager.py`, extended
with an async (redis.asyncio) interface so both sync and asyncio code
paths share one cache.
"""

import hashlib
import json
import logging
import os
import threading
import time
from collections import OrderedDict
from typing import Any, Optional

import redis
import redis.asyncio

from config import Config

logger = logging.getLogger(__name__)

DEFAULT_REDIS_URL = 'redis://localhost:6379/0'


class CacheManager:
    """Redis-backed cache with synchronous and asynchronous interfaces.

    Falls back to a bounded in-memory LRU cache if Redis is unavailable so
    the app degrades gracefully instead of failing.
    """

    def __init__(
        self,
        redis_url: str = None,
        default_ttl: int = 3600,
        memory_limit: int = 1000,
    ):
        self.default_ttl = default_ttl
        self.memory_limit = memory_limit
        self._lock = threading.Lock()
        self._memory_cache: "OrderedDict[str, tuple[float, str]]" = OrderedDict()

        # honor explicit arg, else REDIS_URL / Config.REDIS_URL, else localhost
        self.redis_url = (
            redis_url
            or os.environ.get('REDIS_URL')
            or getattr(Config, 'REDIS_URL', None)
            or DEFAULT_REDIS_URL
        )
        self._redis: Optional[redis.Redis] = None
        self._async_redis: Optional[redis.asyncio.Redis] = None

    # ------------------------------------------------------------------
    # Connection management
    # ------------------------------------------------------------------
    @property
    def redis(self) -> Optional[redis.Redis]:
        if self._redis is None:
            try:
                self._redis = redis.from_url(
                    self.redis_url, socket_connect_timeout=1, socket_timeout=2,
                    decode_responses=True,
                )
                self._redis.ping()
            except Exception as e:
                logger.warning("Redis unavailable (sync), using memory cache: %s", e)
                self._redis = None
        return self._redis

    @property
    def async_redis(self) -> Optional["redis.asyncio.Redis"]:
        if self._async_redis is None:
            try:
                self._async_redis = redis.asyncio.from_url(
                    self.redis_url, socket_connect_timeout=1, socket_timeout=2,
                    decode_responses=True,
                )
            except Exception as e:
                logger.warning("Redis unavailable (async), using memory cache: %s", e)
                self._async_redis = None
        return self._async_redis

    # ------------------------------------------------------------------
    # Key helpers
    # ------------------------------------------------------------------
    @staticmethod
    def make_key(namespace: str, *parts) -> str:
        joined = '|'.join(str(p) for p in parts)
        digest = hashlib.sha256(joined.encode('utf-8')).hexdigest()[:32]
        return f"translation:{namespace}:{digest}"

    # ------------------------------------------------------------------
    # Synchronous interface
    # ------------------------------------------------------------------
    def get(self, key: str) -> Optional[str]:
        try:
            if self.redis is not None:
                value = self.redis.get(key)
                if value is not None:
                    return value
            return self._memory_get(key)
        except Exception as e:
            logger.debug("Cache get failed: %s", e)
            return self._memory_get(key)

    def set(self, key: str, value: str, ttl: Optional[int] = None) -> None:
        ttl = ttl or self.default_ttl
        try:
            if self.redis is not None:
                self.redis.setex(key, ttl, value)
        except Exception as e:
            logger.debug("Cache set (redis) failed: %s", e)
        self._memory_set(key, value, ttl)

    def delete(self, key: str) -> None:
        try:
            if self.redis is not None:
                self.redis.delete(key)
        except Exception as e:
            logger.debug("Cache delete failed: %s", e)
        self._memory_delete(key)

    def clear(self) -> int:
        count = 0
        try:
            if self.redis is not None:
                count = self.redis.delete(
                    *[k for k in self.redis.scan_iter('translation:*', count=100)]
                )
        except Exception as e:
            logger.debug("Cache clear (redis) failed: %s", e)
        self._memory_clear()
        return count

    # ------------------------------------------------------------------
    # Asynchronous interface
    # ------------------------------------------------------------------
    async def aget(self, key: str) -> Optional[str]:
        try:
            if self.async_redis is not None:
                value = await self.async_redis.get(key)
                if value is not None:
                    return value
            return self._memory_get(key)
        except Exception as e:
            logger.debug("Cache aget failed: %s", e)
            return self._memory_get(key)

    async def aset(self, key: str, value: str, ttl: Optional[int] = None) -> None:
        ttl = ttl or self.default_ttl
        try:
            if self.async_redis is not None:
                await self.async_redis.setex(key, ttl, value)
        except Exception as e:
            logger.debug("Cache aset failed: %s", e)
        self._memory_set(key, value, ttl)

    async def adelete(self, key: str) -> None:
        try:
            if self.async_redis is not None:
                await self.async_redis.delete(key)
        except Exception as e:
            logger.debug("Cache adelete failed: %s", e)
        self._memory_delete(key)

    async def aclear(self) -> int:
        count = 0
        try:
            if self.async_redis is not None:
                keys = [k async for k in self.async_redis.scan_iter('translation:*', count=100)]
                if keys:
                    count = await self.async_redis.delete(*keys)
        except Exception as e:
            logger.debug("Cache aclear failed: %s", e)
        self._memory_clear()
        return count

    # ------------------------------------------------------------------
    # In-memory LRU fallback
    # ------------------------------------------------------------------
    def _memory_set(self, key: str, value: str, ttl: int) -> None:
        with self._lock:
            self._memory_cache[key] = (time.time() + ttl, value)
            self._memory_cache.move_to_end(key)
            while len(self._memory_cache) > self.memory_limit:
                self._memory_cache.popitem(last=False)

    def _memory_get(self, key: str) -> Optional[str]:
        with self._lock:
            item = self._memory_cache.get(key)
            if item is None:
                return None
            expires_at, value = item
            if time.time() > expires_at:
                del self._memory_cache[key]
                return None
            self._memory_cache.move_to_end(key)
            return value

    def _memory_delete(self, key: str) -> None:
        with self._lock:
            self._memory_cache.pop(key, None)

    def _memory_clear(self) -> None:
        with self._lock:
            self._memory_cache.clear()

    # ------------------------------------------------------------------
    # Statistics
    # ------------------------------------------------------------------
    def get_stats(self) -> dict:
        return {
            'redis_connected': self._redis is not None,
            'memory_entries': len(self._memory_cache),
            'default_ttl': self.default_ttl,
        }

    def to_json(self) -> str:
        return json.dumps(self.get_stats())


_cache_manager: Optional[CacheManager] = None


def get_cache_manager() -> CacheManager:
    global _cache_manager
    if _cache_manager is None:
        _cache_manager = CacheManager(redis_url=getattr(Config, 'REDIS_URL', None))
    return _cache_manager
