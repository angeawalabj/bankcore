"""
BankCore — Day 25: Bulkhead + Retry
=====================================
Two complementary resilience patterns.

Bulkhead:
  - Limits concurrent calls to a service via semaphore
  - Prevents thread pool exhaustion from one slow service
  - Rejects immediately when semaphore is full (BulkheadFullError)

Retry with exponential backoff:
  - Retries transient failures with increasing wait times
  - Jitter prevents thundering herd
  - Never repeats what must not be repeated (see is_repeatable)
  - Configurable: max_retries, base_delay, max_delay, retryable exceptions

Usage:
    # Standalone Retry
    policy = RetryPolicy(max_retries=3, base_delay=0.1)
    result = policy.execute(lambda: service.call())

    # Standalone Bulkhead
    bulkhead = Bulkhead("account-service", max_concurrent=4)
    with bulkhead:
        result = service.call()

    # Combined as ServiceClient wrapper
    cb_client = BulkheadRetryClient(
        base_client,
        max_concurrent=4,
        max_retries=3,
        base_delay=0.05,
    )
    response = cb_client.get("/accounts/ACC-001")
"""

from __future__ import annotations
import random
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Optional, Type

from bankcore.infrastructure.resilience.circuit_breaker import CircuitOpenError
from bankcore.services.shared.service_client import (
    ATTEMPTS_HEADER, NEVER_SENT, ServiceClient, ServiceResponse,
)


# ---------------------------------------------------------------------------
# Bulkhead
# ---------------------------------------------------------------------------

class BulkheadFullError(Exception):
    """Raised when the bulkhead is at maximum concurrency."""

    def __init__(self, name: str, max_concurrent: int) -> None:
        self.name           = name
        self.max_concurrent = max_concurrent
        super().__init__(
            f"Bulkhead '{name}' is full ({max_concurrent} concurrent calls). "
            "Request rejected."
        )


@dataclass
class BulkheadStats:
    """Counters for bulkhead monitoring."""
    total_calls:    int = 0
    accepted_calls: int = 0
    rejected_calls: int = 0
    current:        int = 0
    peak_concurrent: int = 0

    def summary(self) -> str:
        return (
            f"BulkheadStats: {self.total_calls} total, "
            f"{self.accepted_calls} accepted, "
            f"{self.rejected_calls} rejected, "
            f"peak={self.peak_concurrent}"
        )


class Bulkhead:
    """
    Limits concurrent calls via a semaphore.

    Can be used as a context manager:
        with bulkhead:
            result = service.call()

    Or as a wrapper:
        result = bulkhead.call(lambda: service.call())
    """

    def __init__(self, name: str, max_concurrent: int = 10) -> None:
        if max_concurrent < 1:
            raise ValueError("A bulkhead needs at least one place.")
        self._name          = name
        self._max           = max_concurrent
        self._semaphore     = threading.Semaphore(max_concurrent)
        self._current       = 0
        self._lock          = threading.Lock()
        self.stats          = BulkheadStats()

    def call(self, func: Callable, *args, **kwargs) -> Any:
        """Execute func with bulkhead protection."""
        with self:
            return func(*args, **kwargs)

    def __enter__(self) -> "Bulkhead":
        admitted = self._semaphore.acquire(blocking=False)
        with self._lock:
            self.stats.total_calls += 1
            if admitted:
                self._current += 1
                self.stats.accepted_calls += 1
                self.stats.current = self._current
                self.stats.peak_concurrent = max(
                    self.stats.peak_concurrent, self._current
                )
            else:
                self.stats.rejected_calls += 1
        if not admitted:
            raise BulkheadFullError(self._name, self._max)
        return self

    def __exit__(self, *args) -> bool:
        with self._lock:
            self._current -= 1
            self.stats.current = self._current
        self._semaphore.release()   # last: the next one must find a correct count
        return False

    @property
    def available(self) -> int:
        """Number of available slots."""
        return self._max - self._current

    @property
    def is_full(self) -> bool:
        return self._current >= self._max

    @property
    def name(self) -> str:
        return self._name

    def __repr__(self) -> str:
        return (
            f"Bulkhead({self._name!r}, "
            f"{self._current}/{self._max})"
        )


# ---------------------------------------------------------------------------
# RetryPolicy
# ---------------------------------------------------------------------------

@dataclass
class RetryAttempt:
    """Record of one retry attempt."""
    attempt:    int
    success:    bool
    error:      str   = ""
    wait_ms:    float = 0.0
    elapsed_ms: float = 0.0


@dataclass
class RetryResult:
    """Result of a RetryPolicy execution."""
    success:    bool
    value:      Any   = None
    attempts:   list  = field(default_factory=list)
    total_ms:   float = 0.0
    error:      str   = ""
    exception:  Optional[Exception] = None   # the last one, if the call raised

    @property
    def attempt_count(self) -> int:
        return len(self.attempts)


# Waiting a second will not repair our own code, change a refusal,
# or open a door that we are holding shut ourselves.
NOT_WORTH_RETRYING = (
    TypeError, AttributeError, NameError, LookupError, AssertionError,
    NotImplementedError, ValueError, CircuitOpenError, BulkheadFullError,
)


class RetryPolicy:
    """
    Retries a callable with exponential backoff + jitter.

    Backoff formula:
        wait = min(base_delay * (2 ** attempt), max_delay)
        then drawn at random in [wait * (1 - jitter_factor), wait]

    Args:
        max_retries:     max number of retries (not total attempts)
        base_delay:      initial wait in seconds (default 0.1s)
        max_delay:       cap on wait time (default 10s)
        jitter_factor:   share of the wait left to chance, from 0 (none) to
                         1 (default: clients spread over the whole wait)
        retryable:       exception types to retry
                         (default: all but NOT_WORTH_RETRYING)
        on_retry:        callback(attempt, failure) called before each retry;
                         failure is the exception, or the value refused by should_retry
        should_retry:    optional test on a returned value: some failures
                         are answers, not exceptions (an HTTP 503)
    """

    def __init__(
        self,
        max_retries:   int                                    = 3,
        base_delay:    float                                  = 0.1,
        max_delay:     float                                  = 10.0,
        jitter_factor: float                                  = 1.0,
        retryable:     Optional[tuple[Type[Exception], ...]]  = None,
        on_retry:      Optional[Callable]                     = None,
        should_retry:  Optional[Callable[[Any], bool]]        = None,
    ) -> None:
        if max_retries < 0:
            raise ValueError("max_retries cannot be negative.")
        if not (base_delay >= 0 and max_delay >= 0):
            raise ValueError("Delays cannot be negative.")
        if not 0 <= jitter_factor <= 1:
            raise ValueError("jitter_factor must be between 0 and 1.")
        self._max_retries   = max_retries
        self._base_delay    = base_delay
        self._max_delay     = max_delay
        self._jitter        = jitter_factor
        self._retryable     = retryable
        self._on_retry      = on_retry
        self._should_retry  = should_retry or (lambda value: False)

    def execute(self, func: Callable, *args, **kwargs) -> RetryResult:
        """
        Execute func with retry logic.
        Returns RetryResult — never raises (errors captured in result).
        """
        attempts: list[RetryAttempt] = []
        total_start = time.monotonic()

        while True:
            number, start    = len(attempts), time.monotonic()
            value, exception = None, None
            try:
                value     = func(*args, **kwargs)
                failed    = self._should_retry(value)
                try_again = failed
                error     = f"Unsatisfying answer: {value!r}" if failed else ""
            except Exception as exc:
                exception, failed = exc, True
                try_again = self._is_retryable(exc)
                error     = str(exc) or type(exc).__name__

            record = RetryAttempt(
                attempt=number, success=not failed, error=error,
                elapsed_ms=(time.monotonic() - start) * 1000,
            )
            attempts.append(record)

            if not try_again or number >= self._max_retries:
                if try_again:
                    error = f"All {len(attempts)} attempts failed. Last: {error}"
                return RetryResult(
                    success=not failed, value=value, attempts=attempts,
                    total_ms=(time.monotonic() - total_start) * 1000,
                    error=error, exception=exception,
                )

            if self._on_retry:
                self._on_retry(number + 1, value if exception is None else exception)
            wait           = self._draw_wait(number)
            record.wait_ms = wait * 1000
            time.sleep(wait)

    def _is_retryable(self, exc: Exception) -> bool:
        if self._retryable is not None:
            return isinstance(exc, self._retryable)
        return not isinstance(exc, NOT_WORTH_RETRYING)

    def _draw_wait(self, attempt: int) -> float:
        wait = self.compute_wait(attempt)
        return random.uniform(wait * (1 - self._jitter), wait)

    def compute_wait(self, attempt: int) -> float:
        """Return the wait time (without jitter) for a given attempt number."""
        return min(self._base_delay * (2 ** min(attempt, 64)), self._max_delay)


# ---------------------------------------------------------------------------
# BulkheadRetryClient — combines both patterns as a ServiceClient wrapper
# ---------------------------------------------------------------------------

def is_repeatable(method: str, body: Optional[dict] = None) -> bool:
    """
    If the first request succeeded without our knowing, would a second one hurt?
    Reading and deleting: no. Anything else: only if it carries its own number.
    """
    return method in ("GET", "DELETE") or bool((body or {}).get("operation_id"))


class BulkheadRetryClient:
    """
    ServiceClient wrapper combining Bulkhead + Retry.

    Each attempt:
      1. Takes a place in the bulkhead (429 if there is none)
      2. Calls the service
      3. Gives the place back BEFORE waiting for the next attempt

    A request that is not safe to repeat is sent once. The response says how
    many attempts were made (ATTEMPTS_HEADER), so that nobody above insists again.

    Same interface as ServiceClient — drop-in replacement.
    Place it AROUND a CircuitBreakerClient (J24), not inside.
    """

    def __init__(
        self,
        client:         ServiceClient,
        max_concurrent: int   = 10,
        max_retries:    int   = 3,
        base_delay:     float = 0.1,
        max_delay:      float = 5.0,
        jitter_factor:  float = 1.0,
    ) -> None:
        self._client   = client
        self._bulkhead = Bulkhead(client.service_name, max_concurrent)

        def policy(retries: int) -> RetryPolicy:
            return RetryPolicy(
                max_retries=retries,
                base_delay=base_delay,
                max_delay=max_delay,
                jitter_factor=jitter_factor,
                should_retry=self._is_breakdown,
            )

        self._retry    = policy(max_retries)
        self._once     = policy(0)
        self._lock     = threading.Lock()
        self._calls    = 0
        self._retried  = 0
        self._attempts = 0

    def get(self, path: str, params: dict = None) -> ServiceResponse:
        return self._call("GET", lambda: self._client.get(path, params))

    def post(self, path: str, body: dict = None) -> ServiceResponse:
        return self._call("POST", lambda: self._client.post(path, body), body)

    def patch(self, path: str, body: dict = None) -> ServiceResponse:
        return self._call("PATCH", lambda: self._client.patch(path, body), body)

    def delete(self, path: str) -> ServiceResponse:
        return self._call("DELETE", lambda: self._client.delete(path))

    @staticmethod
    def _is_breakdown(response: ServiceResponse) -> bool:
        return response.status_code >= 500 and response.body.get("code") not in NEVER_SENT

    def _call(self, method: str, func: Callable, body: dict = None) -> ServiceResponse:
        sent  = 0      # attempts that really left
        doubt = None   # the last one whose outcome is unknown

        def attempt() -> ServiceResponse:
            nonlocal sent, doubt
            try:
                with self._bulkhead:
                    response = func()
            except BulkheadFullError as full:
                return ServiceResponse(429, {"error": str(full), "code": "BULKHEAD_FULL"})
            except NOT_WORTH_RETRYING:
                raise
            except Exception as error:
                response = ServiceResponse(503, {
                    "error": str(error) or type(error).__name__,
                    "code":  "SERVICE_UNAVAILABLE",
                })
            if response.body.get("code") not in NEVER_SENT:
                sent += 1
                if self._is_breakdown(response):
                    doubt = response
            return response

        policy = self._retry if is_repeatable(method, body) else self._once
        result = policy.execute(attempt)

        if sent:
            with self._lock:
                self._calls    += 1
                self._retried  += sent > 1
                self._attempts += sent

        if result.exception is not None:
            raise result.exception   # a defect of ours: hiding it would not repair it

        response = result.value
        if doubt is not None and response.body.get("code") in NEVER_SENT:
            response = doubt         # this one never left, but an earlier one may have
        if self._is_breakdown(response):
            response.body["attempts"] = sent
        response.headers[ATTEMPTS_HEADER] = str(sent)
        return response

    @property
    def bulkhead(self) -> Bulkhead:
        return self._bulkhead

    @property
    def retry_policy(self) -> RetryPolicy:
        return self._retry

    @property
    def call_count(self) -> int:
        return self._client.call_count

    @property
    def service_name(self) -> str:
        return self._client.service_name

    def retry_stats(self) -> dict:
        """Summary of retry behaviour across all calls that reached the service."""
        with self._lock:
            average = round(self._attempts / self._calls, 2) if self._calls else 0
            return {
                "total_calls":  self._calls,
                "retried":      self._retried,
                "avg_attempts": average,
            }

    def __repr__(self) -> str:
        return (
            f"BulkheadRetryClient({self.service_name!r}, "
            f"bulkhead={self._bulkhead}, "
            f"max_retries={self._retry._max_retries})"
        )
