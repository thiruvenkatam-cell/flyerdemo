"""Fixed-window rate limiter.

Uses Redis when REDIS_URL is set (required for multi-process deployments so
limits are shared). Falls back to an in-process store for development/tests.
"""
from __future__ import annotations

import threading
import time

from fastapi import Request

from app.core.config import get_settings
from app.core.errors import RateLimited


class _MemoryStore:
    def __init__(self) -> None:
        self._data: dict[str, tuple[int, float]] = {}
        self._lock = threading.Lock()

    def hit(self, key: str, window: int) -> tuple[int, int]:
        now = time.time()
        with self._lock:
            count, reset = self._data.get(key, (0, now + window))
            if now >= reset:
                count, reset = 0, now + window
            count += 1
            self._data[key] = (count, reset)
            if len(self._data) > 50_000:  # crude memory bound
                self._data = {k: v for k, v in self._data.items() if v[1] > now}
            return count, int(reset - now) + 1

    def reset(self) -> None:
        with self._lock:
            self._data.clear()


class _RedisStore:
    def __init__(self, url: str) -> None:
        import redis  # type: ignore

        self._r = redis.Redis.from_url(url)

    def hit(self, key: str, window: int) -> tuple[int, int]:
        pipe = self._r.pipeline()
        pipe.incr(key)
        pipe.ttl(key)
        count, ttl = pipe.execute()
        if ttl == -1:
            self._r.expire(key, window)
            ttl = window
        return int(count), max(int(ttl), 1)

    def reset(self) -> None:  # pragma: no cover
        pass


_store = None


def _get_store():
    global _store
    if _store is None:
        url = get_settings().redis_url
        _store = _RedisStore(url) if url else _MemoryStore()
    return _store


def reset_rate_limits() -> None:
    _get_store().reset()


def client_ip(request: Request) -> str:
    # Nginx sets X-Real-IP; uvicorn/gunicorn run with --forwarded-allow-ips restricted to the proxy.
    return request.headers.get("x-real-ip") or (request.client.host if request.client else "unknown")


def enforce(request: Request, bucket: str, limit: int, window_seconds: int, extra_key: str = "") -> None:
    key = f"rl:{bucket}:{client_ip(request)}:{extra_key}"
    count, retry = _get_store().hit(key, window_seconds)
    if count > limit:
        raise RateLimited(retry)
