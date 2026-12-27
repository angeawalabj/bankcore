"""
BankCore — Day 24: Circuit Breaker
=====================================
Prevents cascading failures by failing fast when a service is down.

State machine:
  CLOSED    → normal operation, requests pass through
  OPEN      → circuit tripped, requests fail immediately
  HALF_OPEN → one probe request allowed, decides next state

Design:
  - CircuitBreaker wraps any callable (not just ServiceClient)
  - CircuitBreakerClient wraps ServiceClient (Decorator pattern, J05)
  - Fallback: optional callable invoked when circuit is OPEN
  - Thread-safe: threading.Lock protects state transitions
  - Metrics: state changes and call outcomes recorded

Usage:
    # Basic usage
    breaker = CircuitBreaker("account-service", failure_threshold=3)

    try:
        result = breaker.call(lambda: service.get_account(id))
    except CircuitOpenError:
        result = fallback_value

    # With fallback
    breaker = CircuitBreaker("account-service", fallback=lambda: cached_response)
    result = breaker.call(lambda: service.get_account(id))
    # Returns fallback if circuit is OPEN instead of raising

    # As ServiceClient wrapper (Day 16 integration)
    cb_client = CircuitBreakerClient(base_client, failure_threshold=3)
    response  = cb_client.get("/accounts/ACC-001")
    # Same interface as ServiceClient
"""

from __future__ import annotations
import copy
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum, auto
from typing import Any, Callable, Optional

from bankcore.services.shared.service_client import (
    ServiceClient, ServiceResponse,
)


# ---------------------------------------------------------------------------
# Circuit Breaker State
# ---------------------------------------------------------------------------

class CircuitState(Enum):
    CLOSED    = auto()   # normal — requests pass through
    OPEN      = auto()   # tripped — requests fail fast
    HALF_OPEN = auto()   # recovery probe — one request allowed


class CircuitOpenError(Exception):
    """Raised when a call is attempted with an OPEN circuit."""

    def __init__(self, service_name: str, retry_after: float) -> None:
        self.service_name = service_name
        self.retry_after  = retry_after
        super().__init__(
            f"Circuit OPEN for '{service_name}'. "
            f"Retry after {retry_after:.1f}s."
        )


# ---------------------------------------------------------------------------
# Circuit stats
# ---------------------------------------------------------------------------

@dataclass
class CircuitStats:
    """Counters for circuit breaker monitoring."""
    total_calls:        int   = 0
    successful_calls:   int   = 0
    failed_calls:       int   = 0
    rejected_calls:     int   = 0   # rejected because circuit is OPEN
    fallback_calls:     int   = 0
    state_changes:      deque = field(default_factory=lambda: deque(maxlen=100))

    @property
    def error_rate(self) -> float:
        total = self.successful_calls + self.failed_calls
        if total == 0:
            return 0.0
        return self.failed_calls / total

    def record_state_change(self, from_state: CircuitState, to_state: CircuitState) -> None:
        self.state_changes.append({
            "from":      from_state.name,
            "to":        to_state.name,
            "timestamp": datetime.now().isoformat(),
        })

    def summary(self) -> str:
        return (
            f"CircuitStats: {self.total_calls} calls, "
            f"{self.successful_calls} ok, "
            f"{self.failed_calls} failed, "
            f"{self.rejected_calls} rejected, "
            f"error_rate={self.error_rate:.1%}"
        )


# ---------------------------------------------------------------------------
# CircuitBreaker — core
# ---------------------------------------------------------------------------

class CircuitBreaker:
    """
    Thread-safe Circuit Breaker for any callable.

    Args:
        name:               service identifier for logging
        failure_threshold:  consecutive failures to OPEN (default 5)
        recovery_timeout:   seconds to wait before HALF_OPEN (default 30)
        success_threshold:  consecutive successes in HALF_OPEN to CLOSE (default 2)
        fallback:           optional callable invoked when circuit is OPEN
        is_failure:         optional test on a returned value: some failures
                            are answers (a 503), not exceptions
        on_state_change:    optional callable(new_state), to make it visible

    The circuit breaker counts CONSECUTIVE failures.
    A single success in CLOSED state resets the failure counter.
    """

    def __init__(
        self,
        name: str,
        failure_threshold:  int            = 5,
        recovery_timeout:   float          = 30.0,
        success_threshold:  int            = 2,
        fallback:           Optional[Callable] = None,
        is_failure:         Optional[Callable[[Any], bool]] = None,
        on_state_change:    Optional[Callable[[CircuitState], None]] = None,
    ) -> None:
        if failure_threshold < 1 or success_threshold < 1:
            raise ValueError("Thresholds must be at least 1.")
        if recovery_timeout < 0:
            raise ValueError("recovery_timeout cannot be negative.")
        self._name              = name
        self._failure_threshold = failure_threshold
        self._recovery_timeout  = recovery_timeout
        self._success_threshold = success_threshold
        self._fallback          = fallback
        self._is_failure        = is_failure or (lambda result: False)
        self._on_state_change   = on_state_change

        self._state             = CircuitState.CLOSED
        self._failure_count     = 0
        self._success_count     = 0
        self._opened_at: Optional[float] = None
        self._probing           = False   # a call is testing the service (HALF_OPEN)
        self._period            = 0       # changes with each state
        self._lock              = threading.Lock()
        self.stats              = CircuitStats()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def call(self, func: Callable, *args, **kwargs) -> Any:
        """
        Execute func through the circuit breaker.

        CLOSED:    execute normally, track outcome
        HALF_OPEN: execute as a probe — one at a time, others are rejected
        OPEN:      raise CircuitOpenError (or return fallback)
        """
        with self._lock:
            self.stats.total_calls += 1
            admitted = self._admit()
            if not admitted:
                self.stats.rejected_calls += 1
                if self._fallback is not None:
                    self.stats.fallback_calls += 1
            period = self._period

        if not admitted:
            if self._fallback is not None:
                return self._fallback(*args, **kwargs)
            raise CircuitOpenError(self._name, self._time_until_retry())

        try:
            result = func(*args, **kwargs)
        except Exception:
            self._on_failure(period)
            raise
        except BaseException:   # interrupted: we learnt nothing, free the place
            with self._lock:
                if period == self._period:
                    self._probing = False
            raise
        if self._is_failure(result):
            self._on_failure(period)
        else:
            self._on_success(period)
        return result

    def call_safe(
        self,
        func: Callable,
        default: Any = None,
        *args,
        **kwargs,
    ) -> Any:
        """
        Like call() but returns `default` instead of raising on OPEN.
        Useful for non-critical reads.
        """
        try:
            return self.call(func, *args, **kwargs)
        except CircuitOpenError:
            return default

    # ------------------------------------------------------------------
    # State management
    # ------------------------------------------------------------------

    def _admit(self) -> bool:
        """May this call go through? (called with lock held)"""
        state = self._get_state()
        if state == CircuitState.OPEN:
            return False
        if state == CircuitState.HALF_OPEN:
            if self._probing:
                return False
            self._probing = True
        return True

    def _get_state(self) -> CircuitState:
        """Return current state, transitioning OPEN→HALF_OPEN if timeout elapsed."""
        if self._state == CircuitState.OPEN and self._time_until_retry() == 0.0:
            self._transition(CircuitState.HALF_OPEN)
        return self._state

    def _on_success(self, period: int) -> None:
        with self._lock:
            self.stats.successful_calls += 1
            if period != self._period:
                return   # started in another state: old news
            self._probing       = False
            self._failure_count = 0
            if self._state == CircuitState.HALF_OPEN:
                self._success_count += 1
                if self._success_count >= self._success_threshold:
                    self._transition(CircuitState.CLOSED)

    def _on_failure(self, period: int) -> None:
        with self._lock:
            self.stats.failed_calls += 1
            if period != self._period:
                return   # started in another state: old news
            self._failure_count += 1
            if (self._state == CircuitState.HALF_OPEN
                    or self._failure_count >= self._failure_threshold):
                self._transition(CircuitState.OPEN)

    def _transition(self, new_state: CircuitState) -> None:
        """Record state change (called with lock held)."""
        if new_state == self._state:
            return
        self.stats.record_state_change(self._state, new_state)
        self._state         = new_state
        self._period       += 1
        self._probing       = False
        self._success_count = 0
        if new_state == CircuitState.OPEN:
            self._opened_at = time.monotonic()
        if new_state == CircuitState.CLOSED:
            self._failure_count = 0
        if self._on_state_change is not None:
            self._on_state_change(new_state)

    def _time_until_retry(self) -> float:
        if self._state != CircuitState.OPEN:
            return 0.0
        return max(0.0, self._opened_at + self._recovery_timeout - time.monotonic())

    # ------------------------------------------------------------------
    # Inspection
    # ------------------------------------------------------------------

    @property
    def state(self) -> CircuitState:
        with self._lock:
            return self._get_state()

    @property
    def name(self) -> str:
        return self._name

    @property
    def is_open(self) -> bool:
        return self.state == CircuitState.OPEN

    @property
    def is_closed(self) -> bool:
        return self.state == CircuitState.CLOSED

    def reset(self) -> None:
        """Manually reset the circuit to CLOSED. For testing and ops."""
        with self._lock:
            self._transition(CircuitState.CLOSED)
            self._failure_count = 0

    def __repr__(self) -> str:
        return (
            f"CircuitBreaker({self._name!r}, "
            f"state={self._state.name}, "
            f"failures={self._failure_count}/{self._failure_threshold})"
        )


# ---------------------------------------------------------------------------
# CircuitBreakerClient — wraps ServiceClient (Day 16)
# ---------------------------------------------------------------------------

class CircuitBreakerClient:
    """
    Wraps ServiceClient with Circuit Breaker protection.

    Same interface as ServiceClient — drop-in replacement.
    TransactionMicroservice receives this instead of plain ServiceClient.

    Usage:
        base_client = registry.get("account-service")
        cb_client   = CircuitBreakerClient(base_client, failure_threshold=3)
        tx_service  = TransactionMicroservice(cb_client)
        # If AccountService fails 3 times, circuit opens — fast fail
    """

    def __init__(
        self,
        client: ServiceClient,
        failure_threshold:  int   = 5,
        recovery_timeout:   float = 30.0,
        success_threshold:  int   = 2,
        fallback_response:  Optional[ServiceResponse] = None,
        on_state_change:    Optional[Callable[[CircuitState], None]] = None,
    ) -> None:
        self._client  = client
        self._breaker = CircuitBreaker(
            name=client.service_name,
            failure_threshold=failure_threshold,
            recovery_timeout=recovery_timeout,
            success_threshold=success_threshold,
            # A refusal (4xx) proves the service works; a 5xx does not
            is_failure=lambda response: response.status_code >= 500,
            on_state_change=on_state_change,
        )
        self._fallback_response = fallback_response or ServiceResponse(
            503, {"error": "Service unavailable", "code": "CIRCUIT_OPEN"}
        )

    def get(self, path: str, params: dict = None) -> ServiceResponse:
        return self._call(lambda: self._client.get(path, params))

    def post(self, path: str, body: dict = None) -> ServiceResponse:
        return self._call(lambda: self._client.post(path, body))

    def patch(self, path: str, body: dict = None) -> ServiceResponse:
        return self._call(lambda: self._client.patch(path, body))

    def delete(self, path: str) -> ServiceResponse:
        return self._call(lambda: self._client.delete(path))

    def _call(self, func: Callable) -> ServiceResponse:
        """
        Execute through circuit breaker.
        Returns 503 fallback if circuit is OPEN or if the call raises any exception.
        This ensures TransactionService always gets a ServiceResponse, never an exception.
        """
        try:
            return self._breaker.call(func)
        except CircuitOpenError:
            return copy.deepcopy(self._fallback_response)   # each caller has its own
        except Exception as exc:
            # The call failed (circuit was CLOSED/HALF_OPEN but service errored)
            # Circuit breaker already counted this failure internally
            return ServiceResponse(
                503, {"error": str(exc), "code": "SERVICE_ERROR"}
            )

    @property
    def circuit(self) -> CircuitBreaker:
        return self._breaker

    @property
    def call_count(self) -> int:
        return self._client.call_count

    @property
    def service_name(self) -> str:
        return self._client.service_name

    def __repr__(self) -> str:
        return (
            f"CircuitBreakerClient({self._client.service_name!r}, "
            f"state={self._breaker.state.name})"
        )
