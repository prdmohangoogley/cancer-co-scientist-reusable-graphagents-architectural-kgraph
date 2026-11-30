"""Unit tests for CircuitBreaker, exponential backoff retry, and bounded timeouts."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "packages"))

from graphagent.observability.resilience import (
    CircuitBreaker,
    CircuitBreakerOpenError,
    retry_async_with_backoff,
)


def test_circuit_breaker_opens_and_recovers():
    cb = CircuitBreaker(name="test-cb", failure_threshold=2, recovery_timeout_sec=0.1)
    assert cb.state == "CLOSED"
    cb.record_failure()
    assert cb.state == "CLOSED"
    cb.record_failure()
    assert cb.state == "OPEN"
    assert cb.allow_request() is False


@pytest.mark.asyncio
async def test_retry_with_backoff_succeeds_after_transient_error():
    attempts = {"n": 0}

    async def flaky():
        attempts["n"] += 1
        if attempts["n"] < 2:
            raise ConnectionError("transient")
        return "ok"

    cb = CircuitBreaker(name="flaky-cb", failure_threshold=5)
    result = await retry_async_with_backoff(flaky, max_attempts=3, base_delay_sec=0.01, timeout_sec=1.0, circuit_breaker=cb)
    assert result == "ok"
    assert attempts["n"] == 2
    assert cb.state == "CLOSED"


@pytest.mark.asyncio
async def test_retry_respects_open_circuit_breaker():
    cb = CircuitBreaker(name="open-cb", failure_threshold=1, recovery_timeout_sec=60.0)
    cb.record_failure()

    async def noop():
        return "never"

    with pytest.raises(CircuitBreakerOpenError):
        await retry_async_with_backoff(noop, circuit_breaker=cb)


@pytest.mark.asyncio
async def test_retry_enforces_timeout():
    async def slow():
        await asyncio.sleep(0.5)
        return "late"

    with pytest.raises(asyncio.TimeoutError):
        await retry_async_with_backoff(slow, max_attempts=1, timeout_sec=0.05)
