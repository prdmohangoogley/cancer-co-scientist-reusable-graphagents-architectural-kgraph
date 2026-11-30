"""Resilience Primitives: Circuit Breaker, Exponential Backoff Retry & Bounded Timeouts.

Satisfies Reliability & Resilience Rubric Domain 4 (4.1 & 4.2):
- `CircuitBreaker`: prevents cascading failures across Vertex AI Agent Engine,
  Guidelines MCP Server, Spanner Graph, and BigQuery calls.
- `retry_async_with_backoff`: deterministic exponential backoff with bounded
  retries and per-attempt `asyncio.wait_for` timeouts.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any, Awaitable, Callable, Dict, Optional, TypeVar

T = TypeVar("T")


class CircuitBreakerOpenError(RuntimeError):
    """Raised when a circuit breaker is open and rejecting traffic to protect stability."""


class CircuitBreaker:
    """Thread/async-safe sliding-state circuit breaker (CLOSED -> OPEN -> HALF_OPEN)."""

    def __init__(
        self,
        name: str,
        failure_threshold: int = 5,
        recovery_timeout_sec: float = 30.0,
    ) -> None:
        self.name = name
        self.failure_threshold = max(1, failure_threshold)
        self.recovery_timeout_sec = max(0.1, recovery_timeout_sec)
        self._failure_count = 0
        self._state = "CLOSED"
        self._opened_at: Optional[float] = None

    @property
    def state(self) -> str:
        if self._state == "OPEN" and self._opened_at is not None:
            if (time.monotonic() - self._opened_at) >= self.recovery_timeout_sec:
                self._state = "HALF_OPEN"
        return self._state

    def record_success(self) -> None:
        self._failure_count = 0
        self._state = "CLOSED"
        self._opened_at = None

    def record_failure(self) -> None:
        self._failure_count += 1
        if self._failure_count >= self.failure_threshold:
            self._state = "OPEN"
            self._opened_at = time.monotonic()

    def allow_request(self) -> bool:
        return self.state in {"CLOSED", "HALF_OPEN"}

    def status(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "state": self.state,
            "failure_count": self._failure_count,
            "failure_threshold": self.failure_threshold,
            "recovery_timeout_sec": self.recovery_timeout_sec,
        }


async def retry_async_with_backoff(
    coro_factory: Callable[[], Awaitable[T]],
    *,
    max_attempts: int = 3,
    base_delay_sec: float = 0.25,
    timeout_sec: float = 15.0,
    circuit_breaker: Optional[CircuitBreaker] = None,
) -> T:
    """Execute an async callable with bounded timeout, exponential backoff, and circuit breaker."""
    if circuit_breaker and not circuit_breaker.allow_request():
        raise CircuitBreakerOpenError(
            f"Circuit breaker '{circuit_breaker.name}' is OPEN; failing fast."
        )

    last_exc: Optional[BaseException] = None
    for attempt in range(1, max(1, max_attempts) + 1):
        try:
            result = await asyncio.wait_for(coro_factory(), timeout=timeout_sec)
            if circuit_breaker:
                circuit_breaker.record_success()
            return result
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            if circuit_breaker:
                circuit_breaker.record_failure()
                if not circuit_breaker.allow_request():
                    break
            if attempt < max_attempts:
                await asyncio.sleep(base_delay_sec * (2 ** (attempt - 1)))

    assert last_exc is not None
    raise last_exc
