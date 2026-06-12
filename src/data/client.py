"""HTTP client with rate limiting, retry, and User-Agent rotation."""

from __future__ import annotations

import asyncio
import random
import time
from collections import defaultdict
from typing import Any

import httpx
from loguru import logger

from src.config import get_config

# User-Agent pool for rotation
USER_AGENTS = [
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.2 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101 Firefox/133.0",
]


class TokenBucket:
    """Token bucket rate limiter."""

    def __init__(self, rate: float, burst: int = 3):
        self.rate = rate          # Tokens per second
        self.burst = burst        # Max burst size
        self.tokens = float(burst)
        self.last_refill = time.monotonic()
        self._lock = asyncio.Lock()

    async def acquire(self) -> float:
        """Acquire one token. Returns wait time in seconds."""
        async with self._lock:
            now = time.monotonic()
            elapsed = now - self.last_refill
            self.tokens = min(self.burst, self.tokens + elapsed * self.rate)
            self.last_refill = now

            if self.tokens >= 1.0:
                self.tokens -= 1.0
                return 0.0
            else:
                wait = (1.0 - self.tokens) / self.rate
                self.tokens = 0.0
                return wait


class HTTPClient:
    """Async HTTP client with rate limiting, retry, and UA rotation."""

    def __init__(
        self,
        timeout: float = 30.0,
        max_retries: int = 3,
        default_rate: float = 1.0,
    ):
        self.timeout = timeout
        self.max_retries = max_retries
        self.default_rate = default_rate

        self._client: httpx.AsyncClient | None = None
        self._buckets: dict[str, TokenBucket] = {}
        self._bucket_lock = asyncio.Lock()

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(self.timeout),
                follow_redirects=True,
                headers={"Accept": "text/html,application/json,*/*"},
            )
        return self._client

    async def _get_bucket(self, domain: str) -> TokenBucket:
        async with self._bucket_lock:
            if domain not in self._buckets:
                # Get rate limit from config for this source, or use default
                cfg = get_config()
                rate = self.default_rate
                for src_name, src_cfg in cfg.sources.items():
                    if src_name in domain or domain in src_name:
                        rate = src_cfg.rate_limit_rps
                        break
                self._buckets[domain] = TokenBucket(rate=rate, burst=3)
            return self._buckets[domain]

    def _random_ua(self) -> str:
        return random.choice(USER_AGENTS)

    async def get(
        self,
        url: str,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        **kwargs,
    ) -> httpx.Response:
        """GET request with rate limiting and retry."""
        return await self._request("GET", url, params=params, headers=headers, **kwargs)

    async def post(
        self,
        url: str,
        json: dict[str, Any] | None = None,
        data: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        **kwargs,
    ) -> httpx.Response:
        """POST request with rate limiting and retry."""
        return await self._request("POST", url, json=json, data=data, headers=headers, **kwargs)

    async def _request(self, method: str, url: str, **kwargs) -> httpx.Response:
        """Execute HTTP request with rate limiting and retry logic."""
        from urllib.parse import urlparse

        domain = urlparse(url).netloc or "default"
        bucket = await self._get_bucket(domain)

        # Set default headers
        if "headers" not in kwargs or kwargs["headers"] is None:
            kwargs["headers"] = {}
        kwargs["headers"].setdefault("User-Agent", self._random_ua())

        last_error = None
        for attempt in range(self.max_retries + 1):
            # Rate limit check
            wait = await bucket.acquire()
            if wait > 0:
                logger.debug(f"Rate limited on {domain}, waiting {wait:.1f}s")
                await asyncio.sleep(wait)

            try:
                client = await self._get_client()
                response = await client.request(method, url, **kwargs)

                # Rate limit response from server
                if response.status_code == 429:
                    retry_after = float(response.headers.get("Retry-After", 5))
                    logger.warning(f"HTTP 429 from {domain}, retrying after {retry_after}s")
                    await asyncio.sleep(retry_after)
                    continue

                # Server errors - retry
                if response.status_code >= 500 and attempt < self.max_retries:
                    backoff = 2 ** attempt + random.uniform(0, 1)
                    logger.warning(
                        f"HTTP {response.status_code} from {url}, "
                        f"retry {attempt + 1}/{self.max_retries} after {backoff:.1f}s"
                    )
                    await asyncio.sleep(backoff)
                    continue

                response.raise_for_status()
                return response

            except (httpx.ConnectError, httpx.TimeoutException, httpx.RemoteProtocolError) as e:
                last_error = e
                if attempt < self.max_retries:
                    backoff = 2 ** attempt + random.uniform(0, 1)
                    logger.warning(
                        f"Request failed for {url}: {e}, "
                        f"retry {attempt + 1}/{self.max_retries} after {backoff:.1f}s"
                    )
                    await asyncio.sleep(backoff)
                else:
                    raise

            except httpx.HTTPStatusError as e:
                # Don't retry 4xx (except 429 handled above)
                if e.response.status_code < 500:
                    raise
                last_error = e
                if attempt < self.max_retries:
                    backoff = 2 ** attempt + random.uniform(0, 1)
                    await asyncio.sleep(backoff)
                else:
                    raise

        raise last_error  # type: ignore[misc]

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None


# ── Singleton ────────────────────────────────────────────────────────────────

_http_client: HTTPClient | None = None


def get_http_client() -> HTTPClient:
    """Return the singleton HTTPClient."""
    global _http_client
    if _http_client is None:
        _http_client = HTTPClient()
    return _http_client


async def close_http_client() -> None:
    """Close the singleton HTTPClient."""
    global _http_client
    if _http_client is not None:
        await _http_client.close()
        _http_client = None
