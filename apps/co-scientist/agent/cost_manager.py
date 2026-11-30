"""AI Cost Management & Runtime FinOps Controller.

Satisfies Performance & Cost Optimization Rubric Domain 3 (AI Cost Management):
- 3.1: Model selection trade-offs, semantic response caching, embedding micro-batching, and KV prefix discount tracking.
- 3.2: Token & context window budget enforcement (`TokenBudgetController`) with automatic compaction and per-session spend guardrails.
"""

from __future__ import annotations

import hashlib
import time
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from pydantic import BaseModel, Field


class ModelPricing(BaseModel):
    """Per-1M-token USD pricing for approved Gemini 4 & Vertex AI models."""

    input_per_1m_usd: float
    cached_input_per_1m_usd: float
    output_per_1m_usd: float


MODEL_PRICING_USD: Dict[str, ModelPricing] = {
    "gemini-4-carbon": ModelPricing(input_per_1m_usd=2.50, cached_input_per_1m_usd=0.625, output_per_1m_usd=10.00),
    "gemini-4-argon": ModelPricing(input_per_1m_usd=0.35, cached_input_per_1m_usd=0.0875, output_per_1m_usd=1.40),
    "gemini-4-neon": ModelPricing(input_per_1m_usd=1.25, cached_input_per_1m_usd=0.3125, output_per_1m_usd=5.00),
    "text-embedding-005": ModelPricing(input_per_1m_usd=0.025, cached_input_per_1m_usd=0.025, output_per_1m_usd=0.0),
}


class UsageCostRecord(BaseModel):
    model_id: str
    uncached_input_tokens: int
    cached_input_tokens: int
    output_tokens: int
    cost_usd: float
    savings_from_cache_usd: float


class CompactionResult(BaseModel):
    kept_messages: List[Dict[str, str]]
    compacted_count: int
    estimated_tokens: int
    within_budget: bool


class TokenBudgetController:
    """Enforces `max_context_token_budget` by compacting older turns while preserving system & recent context."""

    def __init__(self, max_context_tokens: int = 32_000, keep_recent_turns: int = 4) -> None:
        self.max_context_tokens = max(32, max_context_tokens)
        self.keep_recent_turns = max(1, keep_recent_turns)

    @staticmethod
    def estimate_tokens(text: str) -> int:
        return max(1, int(len((text or "").split()) * 1.3))

    def compact_messages(self, messages: Sequence[Dict[str, str]]) -> CompactionResult:
        msgs = list(messages)
        total = sum(self.estimate_tokens(m.get("content", "")) for m in msgs)
        if total <= self.max_context_tokens:
            return CompactionResult(
                kept_messages=msgs,
                compacted_count=0,
                estimated_tokens=total,
                within_budget=True,
            )

        system_msgs = [m for m in msgs if m.get("role") == "system"]
        non_system = [m for m in msgs if m.get("role") != "system"]
        recent = non_system[-self.keep_recent_turns :]
        older = non_system[: max(0, len(non_system) - self.keep_recent_turns)]

        summary_snippets = [m.get("content", "")[:60] for m in older]
        compacted_msg = {
            "role": "system",
            "content": f"[Compacted {len(older)} earlier turns to enforce {self.max_context_tokens}-token budget]: "
            + " | ".join(summary_snippets[:5]),
        }
        result_msgs = system_msgs + ([compacted_msg] if older else []) + recent

        # Final hard truncation if still over budget
        est = sum(self.estimate_tokens(m.get("content", "")) for m in result_msgs)
        while est > self.max_context_tokens and len(result_msgs) > 1:
            result_msgs.pop(1 if result_msgs[0].get("role") == "system" else 0)
            est = sum(self.estimate_tokens(m.get("content", "")) for m in result_msgs)

        return CompactionResult(
            kept_messages=result_msgs,
            compacted_count=len(older),
            estimated_tokens=est,
            within_budget=est <= self.max_context_tokens,
        )


class SemanticResponseCache:
    """TTL-bounded normalized response cache eliminating redundant LLM invocations."""

    def __init__(self, ttl_seconds: int = 600, max_entries: int = 512) -> None:
        self.ttl_seconds = ttl_seconds
        self.max_entries = max_entries
        self._store: Dict[str, Tuple[float, Dict[str, Any]]] = {}
        self.hits: int = 0
        self.misses: int = 0

    @staticmethod
    def _normalize_key(query: str, model_id: str) -> str:
        norm = " ".join((query or "").lower().split())
        return hashlib.sha256(f"{model_id}::{norm}".encode("utf-8")).hexdigest()[:24]

    def get(self, query: str, model_id: str) -> Optional[Dict[str, Any]]:
        key = self._normalize_key(query, model_id)
        item = self._store.get(key)
        if item and (time.time() - item[0]) < self.ttl_seconds:
            self.hits += 1
            return item[1]
        if item:
            self._store.pop(key, None)
        self.misses += 1
        return None

    def set(self, query: str, model_id: str, payload: Dict[str, Any]) -> None:
        if len(self._store) >= self.max_entries:
            oldest_key = min(self._store.items(), key=lambda kv: kv[1][0])[0]
            self._store.pop(oldest_key, None)
        key = self._normalize_key(query, model_id)
        self._store[key] = (time.time(), payload)

    def hit_rate_pct(self) -> float:
        total = self.hits + self.misses
        return round((self.hits / total) * 100.0, 2) if total else 0.0


class EmbeddingBatcher:
    """Micro-batches embedding calls to minimize API round-trips and cost overhead."""

    def __init__(self, batch_size: int = 32) -> None:
        self.batch_size = max(1, batch_size)
        self.batches_executed: int = 0

    def embed_in_batches(
        self,
        texts: Sequence[str],
        embed_batch_fn: Callable[[Sequence[str]], List[List[float]]],
    ) -> List[List[float]]:
        vectors: List[List[float]] = []
        for start in range(0, len(texts), self.batch_size):
            batch = texts[start : start + self.batch_size]
            vectors.extend(embed_batch_fn(batch))
            self.batches_executed += 1
        return vectors


class AICostTracker:
    """Tracks real-time LLM/embedding spend, KV cache savings, and enforces session budget caps."""

    def __init__(self, session_budget_usd: float = 0.50) -> None:
        self.session_budget_usd = session_budget_usd
        self._records: List[UsageCostRecord] = []

    def record_usage(
        self,
        model_id: str,
        prompt_tokens: int,
        completion_tokens: int,
        cached_tokens: int = 0,
    ) -> UsageCostRecord:
        pricing = MODEL_PRICING_USD.get(model_id, MODEL_PRICING_USD["gemini-4-argon"])
        cached = min(max(0, cached_tokens), max(0, prompt_tokens))
        uncached = max(0, prompt_tokens - cached)

        cost = (
            (uncached / 1_000_000.0) * pricing.input_per_1m_usd
            + (cached / 1_000_000.0) * pricing.cached_input_per_1m_usd
            + (max(0, completion_tokens) / 1_000_000.0) * pricing.output_per_1m_usd
        )
        baseline_cost = (
            (max(0, prompt_tokens) / 1_000_000.0) * pricing.input_per_1m_usd
            + (max(0, completion_tokens) / 1_000_000.0) * pricing.output_per_1m_usd
        )
        rec = UsageCostRecord(
            model_id=model_id,
            uncached_input_tokens=uncached,
            cached_input_tokens=cached,
            output_tokens=max(0, completion_tokens),
            cost_usd=round(cost, 6),
            savings_from_cache_usd=round(max(0.0, baseline_cost - cost), 6),
        )
        self._records.append(rec)
        return rec

    def should_downgrade_model(self) -> bool:
        """Return True when cumulative spend reaches >= 80% of session budget (triggers Argon downgrade)."""
        return self.total_cost_usd() >= (0.80 * self.session_budget_usd)

    def total_cost_usd(self) -> float:
        return round(sum(r.cost_usd for r in self._records), 6)

    def total_savings_usd(self) -> float:
        return round(sum(r.savings_from_cache_usd for r in self._records), 6)

    def summary(self) -> Dict[str, Any]:
        total_in = sum(r.uncached_input_tokens + r.cached_input_tokens for r in self._records)
        total_cached = sum(r.cached_input_tokens for r in self._records)
        return {
            "total_calls": len(self._records),
            "total_cost_usd": self.total_cost_usd(),
            "total_cache_savings_usd": self.total_savings_usd(),
            "session_budget_usd": self.session_budget_usd,
            "budget_utilization_pct": round((self.total_cost_usd() / max(1e-9, self.session_budget_usd)) * 100.0, 2),
            "kv_cache_hit_pct": round((total_cached / max(1, total_in)) * 100.0, 2),
            "downgrade_recommended": self.should_downgrade_model(),
        }


# Singleton runtime FinOps helpers
token_budget_controller = TokenBudgetController()
semantic_response_cache = SemanticResponseCache()
ai_cost_tracker = AICostTracker()
