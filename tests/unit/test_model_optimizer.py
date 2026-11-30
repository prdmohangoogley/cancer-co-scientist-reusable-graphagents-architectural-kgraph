"""Unit tests for Model Selection Router, Structured JSON Enforcer, KV Cache & Synthetic Eval Generator."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import List

from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "apps" / "co-scientist"))

from agent.model_optimizer import (
    KVPrefixCacheManager,
    ModelSelectionRouter,
    StructuredOutputEnforcer,
    SyntheticOncologyEvalGenerator,
    TaskComplexity,
)


class OncologyRecommendation(BaseModel):
    gene: str
    recommended_drugs: List[str]
    confidence: float


def test_model_selection_router_separates_encoder_and_decoder_tiers():
    router = ModelSelectionRouter()

    emb = router.select_model(TaskComplexity.EMBEDDING, estimated_input_tokens=512)
    assert emb.model_id == "text-embedding-005"
    assert emb.architecture == "encoder"

    worker = router.select_model(TaskComplexity.STRUCTURED_WORKER, latency_sla_ms=500.0)
    assert worker.model_id == "gemini-4-argon"
    assert worker.architecture == "decoder"

    orch = router.select_model(TaskComplexity.COMPLEX_SYNTHESIS, latency_sla_ms=1500.0)
    assert orch.model_id == "gemini-4-carbon"
    assert orch.context_window_tokens == 2_000_000

    judge = router.select_model(TaskComplexity.EVAL_JUDGE)
    assert judge.model_id == "gemini-4-neon"
    assert judge.role == "judge"


def test_structured_output_enforcer_json_schema_and_repair():
    enforcer = StructuredOutputEnforcer(OncologyRecommendation, max_repairs=1)
    cfg = enforcer.build_generation_config(temperature=0.0)
    assert cfg["response_mime_type"] == "application/json"
    assert "properties" in cfg["response_schema"]

    valid = enforcer.parse_and_validate('```json\n{"gene": "EGFR", "recommended_drugs": ["Osimertinib"], "confidence": 0.95}\n```')
    assert valid.gene == "EGFR"
    assert valid.recommended_drugs == ["Osimertinib"]

    repaired = enforcer.parse_and_validate(
        "{invalid json",
        repair_fn=lambda bad, err: '{"gene": "KRAS", "recommended_drugs": ["Sotorasib"], "confidence": 0.88}',
    )
    assert repaired.gene == "KRAS"


def test_kv_prefix_cache_and_synthetic_eval_generator():
    cache = KVPrefixCacheManager(default_ttl_seconds=3600)
    prefix = "You are Cancer Co-Scientist operating over PrimeKG ISO GQL schema."
    e1 = cache.get_or_register_prefix("gemini-4-carbon", prefix)
    e2 = cache.get_or_register_prefix("gemini-4-carbon", prefix)
    assert e1.cache_key == e2.cache_key
    assert cache.hit_rate_pct() == 50.0

    samples = SyntheticOncologyEvalGenerator().generate_dataset(include_adversarial=True)
    assert len(samples) == 10
    assert any(s.is_adversarial for s in samples)
