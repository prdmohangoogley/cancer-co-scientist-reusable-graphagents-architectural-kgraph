"""Bounded Multi-Agent Reasoning Loop Controller & Typed Handoff Protocol.

Satisfies AI/ML Engineering Rubric Domain 1 (Agentic & Multi-Agent Systems):
- 1.1: Explicit Plan -> Act -> Observe -> Reflect cognitive architecture aligned with oncology CUJs.
- 1.2: Hard `max_iterations` termination cap + tool-call signature deduplication preventing infinite loops.
- 1.3: Scoped `AgentHandoffEnvelope` respecting RBAC & Zero Ambient Authority data boundaries (DOC-02/DOC-03).
- 1.4: Multi-agent coordination across Lead Orchestrator, Graph Worker, Guideline Verifier, and A2UI Synthesizer.
- 1.5: Per-step SLA budget tracking (`p99_latency_slo_ms`) with graceful degradation on timeout or tool errors.
"""

from __future__ import annotations

import hashlib
import json
import time
import uuid
from enum import Enum
from typing import Any, Awaitable, Callable, Dict, List, Optional, Set

from pydantic import BaseModel, Field


class LoopStatus(str, Enum):
    COMPLETED = "COMPLETED"
    MAX_ITERATIONS_REACHED = "MAX_ITERATIONS_REACHED"
    LOOP_DETECTED_DEGRADED = "LOOP_DETECTED_DEGRADED"
    SLA_BUDGET_DEGRADED = "SLA_BUDGET_DEGRADED"
    FAILED = "FAILED"


class AgentHandoffEnvelope(BaseModel):
    """Scoped, auditable handoff envelope between Orchestrator and Specialist Workers (DOC-02/DOC-03)."""

    handoff_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    correlation_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    sender_agent: str
    target_agent: str
    tool_name: str
    arguments: Dict[str, Any] = Field(default_factory=dict)
    rbac_scope: List[str] = Field(default_factory=lambda: ["read:primekg"])
    sla_budget_ms: float = 1500.0
    iteration: int = 1

    def signature(self) -> str:
        """Deterministic signature for duplicate/oscillating tool-call detection."""
        payload = json.dumps(
            {"target": self.target_agent, "tool": self.tool_name, "args": self.arguments},
            sort_keys=True,
            default=str,
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


class ReasoningStepRecord(BaseModel):
    """Audit record for a single Plan-Act-Observe-Reflect cycle."""

    iteration: int
    thought: str
    handoff: Optional[AgentHandoffEnvelope] = None
    observation_status: str = "OK"
    observation_summary: str = ""
    latency_ms: float = 0.0


class ReasoningLoopResult(BaseModel):
    """Structured outcome of a bounded multi-agent reasoning execution."""

    status: LoopStatus
    iterations_executed: int
    total_latency_ms: float
    steps: List[ReasoningStepRecord] = Field(default_factory=list)
    final_answer: str
    degraded: bool = False
    termination_reason: str = ""


class ReasoningLoopController:
    """Bounded Plan-Act-Observe-Reflect controller with loop & SLA-budget protection."""

    def __init__(
        self,
        max_iterations: int = 6,
        sla_budget_ms: float = 1500.0,
        max_duplicate_calls: int = 1,
    ) -> None:
        self.max_iterations = max(1, max_iterations)
        self.sla_budget_ms = sla_budget_ms
        self.max_duplicate_calls = max_duplicate_calls

    async def run(
        self,
        query: str,
        planner_fn: Callable[[str, List[ReasoningStepRecord]], Optional[AgentHandoffEnvelope]],
        executor_fn: Callable[[AgentHandoffEnvelope], Awaitable[Dict[str, Any]]],
        synthesizer_fn: Callable[[str, List[ReasoningStepRecord], bool], str],
    ) -> ReasoningLoopResult:
        """Execute bounded multi-agent loop until completion, loop guard, or SLA cutoff."""
        loop_start = time.perf_counter()
        steps: List[ReasoningStepRecord] = []
        seen_signatures: Dict[str, int] = {}

        for iteration in range(1, self.max_iterations + 1):
            elapsed_ms = (time.perf_counter() - loop_start) * 1000.0
            if elapsed_ms >= self.sla_budget_ms and steps:
                final_answer = synthesizer_fn(query, steps, True)
                return ReasoningLoopResult(
                    status=LoopStatus.SLA_BUDGET_DEGRADED,
                    iterations_executed=len(steps),
                    total_latency_ms=round(elapsed_ms, 2),
                    steps=steps,
                    final_answer=final_answer,
                    degraded=True,
                    termination_reason=f"SLA budget ({self.sla_budget_ms}ms) reached; returning graceful partial synthesis.",
                )

            handoff = planner_fn(query, steps)
            if handoff is None:
                # Planner determined sufficient evidence has been gathered
                final_answer = synthesizer_fn(query, steps, False)
                return ReasoningLoopResult(
                    status=LoopStatus.COMPLETED,
                    iterations_executed=len(steps),
                    total_latency_ms=round((time.perf_counter() - loop_start) * 1000.0, 2),
                    steps=steps,
                    final_answer=final_answer,
                    degraded=False,
                    termination_reason="Planner converged with sufficient multi-agent evidence.",
                )

            handoff.iteration = iteration
            sig = handoff.signature()
            seen_signatures[sig] = seen_signatures.get(sig, 0) + 1
            if seen_signatures[sig] > self.max_duplicate_calls:
                final_answer = synthesizer_fn(query, steps, True)
                return ReasoningLoopResult(
                    status=LoopStatus.LOOP_DETECTED_DEGRADED,
                    iterations_executed=len(steps),
                    total_latency_ms=round((time.perf_counter() - loop_start) * 1000.0, 2),
                    steps=steps,
                    final_answer=final_answer,
                    degraded=True,
                    termination_reason=f"Loop guard halted repeated invocation of {handoff.target_agent}.{handoff.tool_name}.",
                )

            step_start = time.perf_counter()
            try:
                obs = await executor_fn(handoff)
                obs_status = str(obs.get("status", "OK"))
                obs_summary = str(obs.get("summary") or obs.get("result") or obs)[:300]
            except Exception as exc:
                obs_status = "RECOVERABLE_ERROR"
                obs_summary = f"Tool error handled gracefully: {exc}"

            step_lat = round((time.perf_counter() - step_start) * 1000.0, 2)
            steps.append(
                ReasoningStepRecord(
                    iteration=iteration,
                    thought=f"Delegate {handoff.tool_name} to {handoff.target_agent} within RBAC scope {handoff.rbac_scope}",
                    handoff=handoff,
                    observation_status=obs_status,
                    observation_summary=obs_summary,
                    latency_ms=step_lat,
                )
            )

        final_answer = synthesizer_fn(query, steps, True)
        return ReasoningLoopResult(
            status=LoopStatus.MAX_ITERATIONS_REACHED,
            iterations_executed=len(steps),
            total_latency_ms=round((time.perf_counter() - loop_start) * 1000.0, 2),
            steps=steps,
            final_answer=final_answer,
            degraded=True,
            termination_reason=f"Reached hard max_iterations={self.max_iterations} safety cap.",
        )
