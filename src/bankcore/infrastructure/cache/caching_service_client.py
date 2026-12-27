"""
BankCore — Day 17: CachingServiceClient
=========================================
Decorator (Day 04 pattern) that adds caching to any ServiceClient.

Design decision: CachingServiceClient wraps ServiceClient — same interface.
TransactionService doesn't know it's talking to a cached client.
This is the Decorator pattern (Day 04) applied at the microservices layer.

The rule: a memory may be displayed, but never used to decide.
  - Only the paths listed in CACHEABLE_PATHS are remembered
  - Everything else always reaches the service, so a forgotten path costs
    a little time — never a wrong balance
  - POST/PATCH/DELETE are never cached and invalidate related entries

What is cacheable:
  - /accounts/{id}/profile : name and type, no balance (TTL, 60s by default)
  - /transactions/{id}     : a past transaction never changes
What is not:
  - /accounts/{id} and /accounts : both contain balances

Usage:
    base_client    = registry.get("account-service")
    cached_client  = CachingServiceClient(base_client, InMemoryCache(), ttl=60)

    cached_client.get("/accounts/ACC-001/profile")  # may come from the cache
    cached_client.get("/accounts/ACC-001")          # always live
"""

from __future__ import annotations
import copy
import re
from typing import Optional

from bankcore.services.shared.service_client import (
    ServiceClient, ServiceResponse, ServiceRequest,
)
from bankcore.infrastructure.cache.cache_backend import InMemoryCache, CacheStats


class CachingServiceClient:
    """
    Decorator over ServiceClient that adds transparent caching.

    Implements the same interface as ServiceClient so it's a drop-in.
    """

    # Allow-list: a path is live unless it is explicitly declared safe
    CACHEABLE_PATHS = [
        re.compile(r"^/accounts/[^/]+/profile$"),
        re.compile(r"^/transactions/[^/]+$"),
    ]

    def __init__(
        self,
        client: ServiceClient,
        cache:  Optional[InMemoryCache] = None,
        ttl:    int = 60,
    ) -> None:
        self._client = client
        self._cache  = cache or InMemoryCache()
        self._ttl    = ttl

    # ------------------------------------------------------------------
    # Public interface (mirrors ServiceClient)
    # ------------------------------------------------------------------

    def get(self, path: str, params: dict = None) -> ServiceResponse:
        """
        GET with caching.
        Returns cached response on HIT; calls service and caches on MISS.
        """
        if self._is_cacheable(path):
            cache_key = self._make_key("GET", path, params or {})
            cached    = self._cache.get(cache_key)
            if cached is not None:
                return ServiceResponse(
                    status_code=cached["status_code"],
                    body=copy.deepcopy(cached["body"]),
                )

            # Cache MISS — call the service
            response = self._client.get(path, params)

            # Only cache successful responses
            if response.ok:
                self._cache.set(
                    cache_key,
                    {
                        "status_code": response.status_code,
                        "body": copy.deepcopy(response.body),
                    },
                    ttl_seconds=self._ttl,
                )
            return response

        # Non-cacheable path — pass through directly
        return self._client.get(path, params)

    def post(self, path: str, body: dict = None) -> ServiceResponse:
        """POST always bypasses cache and invalidates on success."""
        response = self._client.post(path, body)
        if response.ok:
            self._invalidate_for_path(path, body or {})
        return response

    def patch(self, path: str, body: dict = None) -> ServiceResponse:
        """PATCH always bypasses cache and invalidates related keys."""
        response = self._client.patch(path, body)
        if response.ok:
            self._invalidate_for_path(path, body or {})
        return response

    def delete(self, path: str) -> ServiceResponse:
        """DELETE always bypasses cache and invalidates the resource."""
        response = self._client.delete(path)
        if response.ok:
            self._invalidate_for_path(path, {})
        return response

    # ------------------------------------------------------------------
    # Cache management
    # ------------------------------------------------------------------

    def invalidate(self, account_id: str) -> int:
        """
        Explicitly invalidate all cache entries for an account.
        Called when AccountService signals a profile change.
        """
        prefix  = f"GET:/accounts/{account_id}/"
        deleted = self._cache.delete_pattern(prefix)
        return deleted

    def invalidate_all(self) -> None:
        """Clear the entire cache. For testing and emergency flush."""
        self._cache.clear()

    @property
    def stats(self) -> CacheStats:
        return self._cache.stats

    @property
    def cache(self) -> InMemoryCache:
        return self._cache

    @property
    def call_count(self) -> int:
        """Number of actual downstream calls (cache misses + non-cacheable)."""
        return self._client.call_count

    @property
    def service_name(self) -> str:
        return self._client.service_name

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _is_cacheable(self, path: str) -> bool:
        """Return True if this path can be cached."""
        path = path.rstrip("/")
        return any(pattern.match(path) for pattern in self.CACHEABLE_PATHS)

    def _make_key(self, method: str, path: str, params: dict) -> str:
        """Generate a deterministic cache key."""
        params_str = "&".join(f"{k}={v}" for k, v in sorted(params.items()))
        key = f"{method}:{path}"
        if params_str:
            key += f"?{params_str}"
        return key

    def _invalidate_for_path(self, path: str, body: dict) -> None:
        """
        Invalidate cache entries related to the modified path.

        Any change to /accounts/{id}... drops everything known about it.
        Lists are never cached, so there is nothing to do for them.
        """
        if "/accounts/" in path:
            account_id = path.split("/accounts/")[1].split("/")[0]
            if account_id:
                self.invalidate(account_id)
