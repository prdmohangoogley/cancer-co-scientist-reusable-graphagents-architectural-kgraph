"""Unit tests for AI Cost Management: Token Budget Compaction, Semantic Cache, Batching & Spend Guardrails."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "apps" / "co-scientist"))

from agent.cost_manager import (
    AICostTracker,
    EmbeddingBatcher,
    SemanticResponseCache,
    TokenBudgetController,
)


def test_token_budget_controller_compacts_oversized_history():
    controller = TokenBudgetController(max_context_tokens=60, keep_recent_turns=2)
    messages = [{"role": "system", "content": "You are an oncology assistant."}]
    for i in range(10):
        messages.append({"role": "user", "content": f"Turn {i}: analyze EGFR T790M resistance pathway and Osimertinib efficacy in NSCLC patients."})

    res = controller.compact_messages(messages)
    assert res.compacted_count > 0
    assert res.within_budget is True
    assert res.estimated_tokens <= 60


def test_semantic_response_cache_and_embedding_batcher():
    cache = SemanticResponseCache(ttl_seconds=300)
    assert cache.get("EGFR T790M resistance", "gemini-4-argon") is None
    cache.set("EGFR   T790M   Resistance", "gemini-4-argon", {"answer": "Osimertinib"})
    hit = cache.get("egfr t790m resistance", "gemini-4-argon")
    assert hit == {"answer": "Osimertinib"}
    assert cache.hit_rate_pct() == 50.0

    batcher = EmbeddingBatcher(batch_size=3)
    vecs = batcher.embed_in_batches(
        ["a", "b", "c", "d", "e"],
        lambda batch: [[float(len(x))] for x in batch],
    )
    assert len(vecs) == 5
    assert batcher.batches_executed == 2


def test_ai_cost_tracker_kv_savings_and_downgrade_guardrail():
    tracker = AICostTracker(session_budget_usd=0.05)
    rec = tracker.record_usage(
        model_id="gemini-4-carbon",
        prompt_tokens=10_000,
        completion_tokens=1_000,
        cached_tokens=7_000,
    )
    assert rec.savings_from_cache_usd > 0
    assert tracker.summary()["kv_cache_hit_pct"] == 70.0
    assert tracker.should_downgrade_model() is False

    # Trigger >=80% session spend threshold -> recommend Argon downgrade
    tracker.record_usage(model_id="gemini-4-carbon", prompt_tokens=10_000, completion_tokens=3_000, cached_tokens=0)
    assert tracker.should_downgrade_model() is True
