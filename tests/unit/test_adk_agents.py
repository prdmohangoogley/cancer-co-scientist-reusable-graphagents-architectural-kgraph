"""Unit tests verifying real Google ADK multi-agent wiring, tools, ContextCacheConfig & FinOps callbacks."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "apps" / "co-scientist"))
sys.path.insert(0, str(ROOT / "packages"))

os.environ.setdefault("USE_VERTEX_EMBEDDINGS", "false")

from google.adk.agents import LlmAgent, ParallelAgent, SequentialAgent
from google.adk.apps import App
from google.adk.runners import Runner

from agent.adk_agents import (
    ClinicalSynthesisSchema,
    build_adk_runtime,
    finops_after_model_callback,
    finops_before_model_callback,
    search_oncology_literature_rag_tool,
)
from agent.cost_manager import ai_cost_tracker


def test_adk_runtime_builds_real_google_adk_hierarchy():
    rt = build_adk_runtime()
    assert isinstance(rt.root_agent, SequentialAgent)
    assert isinstance(rt.parallel_evidence_gatherer, ParallelAgent)
    assert isinstance(rt.graph_worker_agent, LlmAgent)
    assert isinstance(rt.rag_grounding_agent, LlmAgent)
    assert isinstance(rt.clinical_synthesizer_agent, LlmAgent)
    assert isinstance(rt.app, App)
    assert isinstance(rt.runner, Runner)

    assert rt.graph_worker_agent.model == "gemini-4-argon"
    assert rt.clinical_synthesizer_agent.model == "gemini-4-carbon"
    assert rt.clinical_synthesizer_agent.output_schema is ClinicalSynthesisSchema
    assert rt.app.context_cache_config is not None
    assert rt.app.context_cache_config.ttl_seconds == 3600


def test_adk_rag_tool_executes_hybrid_retrieval_with_citations():
    out = search_oncology_literature_rag_tool("EGFR T790M Osimertinib resistance in NSCLC", top_k=3)
    assert out["embedding_model"] == "text-embedding-005"
    assert len(out["chunks"]) >= 1
    assert out["grounding_ratio"] > 0
    assert len(out["citations"]) >= 1


def test_adk_finops_callbacks_record_real_cached_tokens():
    before_calls = ai_cost_tracker.summary()["total_calls"]
    fake_req = SimpleNamespace(
        model="gemini-4-carbon",
        config=SimpleNamespace(system_instruction="Oncology PrimeKG system instruction."),
        contents=[],
    )
    assert finops_before_model_callback(None, fake_req) is None

    fake_resp = SimpleNamespace(
        model_version="gemini-4-carbon",
        usage_metadata=SimpleNamespace(
            prompt_token_count=4000,
            candidates_token_count=500,
            cached_content_token_count=2800,
        ),
    )
    assert finops_after_model_callback(None, fake_resp) is None
    after = ai_cost_tracker.summary()
    assert after["total_calls"] == before_calls + 1
    assert after["total_cache_savings_usd"] > 0
