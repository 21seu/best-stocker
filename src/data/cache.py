"""Cache manager wrapping diskcache with TTL support per data type."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import diskcache
from loguru import logger

from src.config import get_config


class CacheManager:
    """File-based cache with TTL per data type.

    Uses diskcache for thread-safe persistent caching.
    Supports per-data-type TTL from configuration.
    """

    def __init__(self, cache_dir: str | Path | None = None):
        cfg = get_config()
        if cache_dir is None:
            cache_dir = cfg.cache.directory
        self._cache_dir = Path(cache_dir)
        self._cache_dir.mkdir(parents=True, exist_ok=True)
        self._cache = diskcache.Cache(str(self._cache_dir))
        self._ttl_map = cfg.cache.ttl_seconds.model_dump()
        self._enabled = cfg.cache.enabled

    @property
    def enabled(self) -> bool:
        return self._enabled

    def _make_key(self, prefix: str, *args: Any) -> str:
        """Create a stable cache key from prefix and arguments."""
        raw = f"{prefix}:{':'.join(str(a) for a in args)}"
        return hashlib.md5(raw.encode()).hexdigest()

    def _get_ttl(self, data_type: str) -> int:
        """Get TTL in seconds for a data type. Default 3600 (1 hour)."""
        return self._ttl_map.get(data_type, 3600)

    def get(self, data_type: str, *key_parts: Any) -> Any | None:
        """Get a cached value. Returns None if not found or expired."""
        if not self._enabled:
            return None

        key = self._make_key(data_type, *key_parts)

        try:
            entry = self._cache.get(key)
            if entry is None:
                return None

            # entry is (value, expiry_timestamp)
            if isinstance(entry, tuple) and len(entry) == 2:
                value, expiry = entry
                if datetime.now().timestamp() > expiry:
                    self._cache.delete(key)
                    return None
                return value

            # Legacy entry without expiry
            return entry
        except Exception as e:
            logger.debug(f"Cache read error for {data_type}: {e}")
            return None

    def set(self, data_type: str, *key_parts: Any, value: Any, ttl: int | None = None) -> None:
        """Store a value in cache with TTL."""
        if not self._enabled:
            return

        key = self._make_key(data_type, *key_parts)
        ttl = ttl or self._get_ttl(data_type)
        expiry = datetime.now().timestamp() + ttl

        try:
            self._cache.set(key, (value, expiry), expire=ttl)
        except Exception as e:
            logger.debug(f"Cache write error for {data_type}: {e}")

    def delete(self, data_type: str, *key_parts: Any) -> None:
        """Remove a cached entry."""
        key = self._make_key(data_type, *key_parts)
        try:
            self._cache.delete(key)
        except Exception:
            pass

    def clear(self, data_type: str | None = None) -> int:
        """Clear cache entries. If data_type is specified, only clear those.

        Returns number of entries cleared.
        """
        count = 0
        if data_type:
            prefix = f"{data_type}:"
            for key in list(self._cache.iterkeys()):
                if key.startswith(prefix):
                    self._cache.delete(key)
                    count += 1
        else:
            count = len(self._cache)
            self._cache.clear()
        logger.info(f"Cleared {count} cache entries (type: {data_type or 'all'})")
        return count

    @property
    def size(self) -> int:
        """Number of cached entries."""
        return len(self._cache)

    def close(self) -> None:
        """Close the cache."""
        self._cache.close()


# ── Singleton ────────────────────────────────────────────────────────────────

_cache: CacheManager | None = None


def get_cache() -> CacheManager:
    """Return the singleton CacheManager."""
    global _cache
    if _cache is None:
        _cache = CacheManager()
    return _cache


def close_cache() -> None:
    """Close the singleton cache."""
    global _cache
    if _cache is not None:
        _cache.close()
        _cache = None
