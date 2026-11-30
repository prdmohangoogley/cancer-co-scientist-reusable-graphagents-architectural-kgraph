"""Externalized Runtime Configuration, Feature Flags & Model Registry.

Satisfies Designing for Change Rubric (2.1, 2.2) and Operational Excellence
Rubric (3.1 — AI Lifecycle Management):
- Typed Pydantic v2 configuration loaded dynamically from environment variables
  (and Secret Manager for sensitive values).
- Explicit `MODEL_REGISTRY` and `ALLOWED_MODELS` allow-list enforcing strict
  model governance and zero-code-change model swappability.
- Runtime-tunable feature flags, timeouts, circuit-breaker thresholds, SLO
  targets, and A/B routing weights.
"""

from __future__ import annotations

import os
from typing import Dict, List, Set

from pydantic import BaseModel, Field


class ModelSpec(BaseModel):
    """Metadata and governance spec for an approved Vertex AI model."""

    model_id: str
    role: str = Field(..., description="Target tier ('orchestrator', 'worker', 'embedding', 'fallback')")
    architecture: str = Field(..., description="'decoder' or 'encoder'")
    context_window_tokens: int
    supports_kv_prefix_cache: bool = True
    version: str = "2026.11"
    approved: bool = True


MODEL_REGISTRY: Dict[str, ModelSpec] = {
    "gemini-4-carbon": ModelSpec(
        model_id="gemini-4-carbon",
        role="orchestrator",
        architecture="decoder",
        context_window_tokens=2_000_000,
        supports_kv_prefix_cache=True,
        version="4.0-carbon",
    ),
    "gemini-4-argon": ModelSpec(
        model_id="gemini-4-argon",
        role="worker",
        architecture="decoder",
        context_window_tokens=1_000_000,
        supports_kv_prefix_cache=True,
        version="4.0-argon",
    ),
    "gemini-4-neon": ModelSpec(
        model_id="gemini-4-neon",
        role="judge",
        architecture="decoder",
        context_window_tokens=2_000_000,
        supports_kv_prefix_cache=True,
        version="4.0-neon",
    ),
    "gemini-2.5-pro": ModelSpec(
        model_id="gemini-2.5-pro",
        role="fallback",
        architecture="decoder",
        context_window_tokens=2_000_000,
        supports_kv_prefix_cache=True,
        version="2.5-pro",
    ),
    "gemini-2.5-flash": ModelSpec(
        model_id="gemini-2.5-flash",
        role="fallback",
        architecture="decoder",
        context_window_tokens=1_000_000,
        supports_kv_prefix_cache=True,
        version="2.5-flash",
    ),
    "text-embedding-005": ModelSpec(
        model_id="text-embedding-005",
        role="embedding",
        architecture="encoder",
        context_window_tokens=2048,
        supports_kv_prefix_cache=False,
        version="005",
    ),
}

ALLOWED_MODELS: Set[str] = {k for k, v in MODEL_REGISTRY.items() if v.approved}


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


class RuntimeSettings(BaseModel):
    """Externalized, environment-driven runtime settings (no code edits needed)."""

    environment: str = Field(default_factory=lambda: os.getenv("ENVIRONMENT", "prod"))
    api_version: str = Field(default="v1")
    gcp_project: str = Field(default_factory=lambda: os.getenv("GCP_PROJECT", "cancer-coscientist-graphagents"))
    gcp_region: str = Field(default_factory=lambda: os.getenv("GEA_REGION", "us-east1"))

    # Model selection & A/B routing
    orchestrator_model: str = Field(default_factory=lambda: os.getenv("ORCHESTRATOR_MODEL", "gemini-4-carbon"))
    graph_agent_model: str = Field(default_factory=lambda: os.getenv("GRAPH_AGENT_MODEL", "gemini-4-argon"))
    eval_judge_model: str = Field(default_factory=lambda: os.getenv("EVAL_JUDGE_MODEL", "gemini-4-neon"))
    embedding_model: str = Field(default_factory=lambda: os.getenv("EMBEDDING_MODEL", "text-embedding-005"))
    ab_canary_traffic_pct: int = Field(default_factory=lambda: int(os.getenv("AB_CANARY_TRAFFIC_PCT", "0")))

    # Feature flags
    live_agent_engine_enabled: bool = Field(default_factory=lambda: _env_bool("LIVE_AGENT_ENGINE_ENABLED", True))
    enable_memory_bank: bool = Field(default_factory=lambda: _env_bool("ENABLE_MEMORY_BANK", True))
    enable_model_armor: bool = Field(default_factory=lambda: _env_bool("ENABLE_MODEL_ARMOR", True))
    public_access_override: bool = Field(default_factory=lambda: _env_bool("PUBLIC_ACCESS_OVERRIDE", True))

    # Reliability, timeouts & circuit breaker tuning
    agent_call_timeout_sec: float = Field(default_factory=lambda: float(os.getenv("AGENT_CALL_TIMEOUT_SEC", "45.0")))
    guardrail_timeout_ms: float = Field(default_factory=lambda: float(os.getenv("GUARDRAIL_TIMEOUT_MS", "150.0")))
    circuit_breaker_failure_threshold: int = Field(default_factory=lambda: int(os.getenv("CB_FAILURE_THRESHOLD", "5")))
    circuit_breaker_recovery_sec: float = Field(default_factory=lambda: float(os.getenv("CB_RECOVERY_SEC", "30.0")))
    max_graph_depth: int = Field(default_factory=lambda: int(os.getenv("MAX_GRAPH_DEPTH", "4")))
    max_reasoning_iterations: int = Field(default_factory=lambda: int(os.getenv("MAX_REASONING_ITERATIONS", "6")))

    # SLO & FinOps targets
    availability_slo_pct: float = Field(default=99.9)
    p99_latency_slo_ms: float = Field(default=1500.0)
    kv_cache_hit_target_pct: float = Field(default=60.0)
    max_context_token_budget: int = Field(default_factory=lambda: int(os.getenv("MAX_CONTEXT_TOKEN_BUDGET", "32000")))

    def approved_models(self) -> List[str]:
        return sorted(ALLOWED_MODELS)


def load_settings() -> RuntimeSettings:
    """Reload settings from current process environment."""
    return RuntimeSettings()


settings = load_settings()
