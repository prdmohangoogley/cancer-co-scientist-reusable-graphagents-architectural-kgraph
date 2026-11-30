"""Unit tests for Bounded Multi-Agent Reasoning Loop Controller & Handoff Protocol."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "apps" / "co-scientist"))

from agent.reasoning_loop import (
    AgentHandoffEnvelope,
    LoopStatus,
    ReasoningLoopController,
)


def test_reasoning_loop_converges_cleanly_across_multi_agent_handoffs():
    controller = ReasoningLoopController(max_iterations=5, sla_budget_ms=5000.0)

    def planner(query, steps):
        if len(steps) == 0:
            return AgentHandoffEnvelope(
                sender_agent="lead_orchestrator",
                target_agent="graph_agent_worker",
                tool_name="shortest_path_dijkstra_astar",
                arguments={"source": "EGFR", "target": "Osimertinib"},
                rbac_scope=["read:primekg"],
            )
        if len(steps) == 1:
            return AgentHandoffEnvelope(
                sender_agent="lead_orchestrator",
                target_agent="guideline_verifier",
                tool_name="verify_oncology_guidelines",
                arguments={"gene": "EGFR", "mutation": "T790M"},
                rbac_scope=["read:nccn"],
            )
        return None

    async def executor(handoff):
        return {"status": "OK", "summary": f"Executed {handoff.tool_name} on {handoff.target_agent}"}

    def synthesizer(query, steps, degraded):
        return f"Synthesized {len(steps)} steps (degraded={degraded})"

    res = asyncio.run(controller.run("EGFR T790M resistance", planner, executor, synthesizer))
    assert res.status == LoopStatus.COMPLETED
    assert res.iterations_executed == 2
    assert res.degraded is False
    assert "Synthesized 2 steps" in res.final_answer


def test_reasoning_loop_halts_duplicate_tool_oscillation():
    controller = ReasoningLoopController(max_iterations=6, max_duplicate_calls=1)

    def stuck_planner(query, steps):
        return AgentHandoffEnvelope(
            sender_agent="lead_orchestrator",
            target_agent="graph_agent_worker",
            tool_name="query_primekg_graph",
            arguments={"entity": "EGFR"},
        )

    async def executor(handoff):
        return {"status": "OK", "summary": "EGFR subgraph"}

    res = asyncio.run(
        controller.run("EGFR", stuck_planner, executor, lambda q, s, d: f"Fallback after {len(s)} steps")
    )
    assert res.status == LoopStatus.LOOP_DETECTED_DEGRADED
    assert res.degraded is True
    assert res.iterations_executed == 1


def test_reasoning_loop_handles_tool_exception_gracefully():
    controller = ReasoningLoopController(max_iterations=2)

    def planner(query, steps):
        if len(steps) == 0:
            return AgentHandoffEnvelope(
                sender_agent="lead_orchestrator",
                target_agent="graph_agent_worker",
                tool_name="flaky_tool",
                arguments={"id": 1},
            )
        return None

    async def failing_executor(handoff):
        raise RuntimeError("Transient Spanner RPC timeout")

    res = asyncio.run(
        controller.run("Test recovery", planner, failing_executor, lambda q, s, d: s[0].observation_status)
    )
    assert res.status == LoopStatus.COMPLETED
    assert res.steps[0].observation_status == "RECOVERABLE_ERROR"
