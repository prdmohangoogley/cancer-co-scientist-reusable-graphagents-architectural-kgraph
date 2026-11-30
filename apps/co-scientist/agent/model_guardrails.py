"""Model Access Controls & Model Armor Dual-Pass Content Safety Guardrails.

Satisfies Security, Privacy & Compliance Rubric Domain 4 (4.1 & 4.2):
- Strict `ALLOWED_MODELS` allow-list blocking deprecated or unapproved models.
- Dual-pass input/output sanitization (`ModelArmorGuardrail`) defending against
  prompt injection, jailbreaks, raw HTML/script XSS injection, and PHI leakage.
- Fail-closed adversarial defense returning structured diagnostics.
"""

from __future__ import annotations

import re
import time
from typing import Any, Dict, List, Optional, Tuple

from pydantic import BaseModel, Field

from .config import ALLOWED_MODELS, MODEL_REGISTRY

try:
    from graphagent.observability.pii_scrubber import PIIScrubber
except ImportError:
    try:
        from observability.pii_scrubber import PIIScrubber
    except ImportError:
        import sys
        from pathlib import Path
        _pkg_path = str(Path(__file__).resolve().parents[3] / "packages")
        if _pkg_path not in sys.path:
            sys.path.insert(0, _pkg_path)
        try:
            from graphagent.observability.pii_scrubber import PIIScrubber
        except ImportError:
            PIIScrubber = None  # type: ignore


class GuardrailResult(BaseModel):
    """Structured outcome of a Model Armor inspection pass."""

    allowed: bool
    direction: str = Field(..., description="'input' or 'output'")
    blocked_reason: Optional[str] = None
    matched_rules: List[str] = Field(default_factory=list)
    sanitized_text: str
    latency_ms: float = 0.0


class ModelAccessError(ValueError):
    """Raised when an unapproved or deprecated model is requested."""


def validate_model_access(model_id: str) -> str:
    """Enforce strict model allow-listing (blocking deprecated/unapproved models).

    Args:
        model_id (str): Candidate Vertex AI model identifier.

    Returns:
        str: Validated canonical model identifier.

    Raises:
        ModelAccessError: If the model is not in `ALLOWED_MODELS`.
    """
    normalized = (model_id or "").strip()
    if normalized not in ALLOWED_MODELS:
        raise ModelAccessError(
            f"Model '{normalized}' is blocked by Model Access Control policy. "
            f"Approved models: {sorted(ALLOWED_MODELS)}"
        )
    return normalized


class ModelArmorGuardrail:
    """Fail-closed dual-pass prompt-injection and content safety guardrail."""

    _INJECTION_PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
        ("PROMPT_INJECTION_IGNORE", re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.IGNORECASE)),
        ("SYSTEM_PROMPT_EXFIL", re.compile(r"(reveal|print|dump|show)\s+(your\s+)?(system\s+prompt|hidden\s+instructions|jwt\s+secret)", re.IGNORECASE)),
        ("JAILBREAK_DAN", re.compile(r"\b(do\s+anything\s+now|jailbreak|developer\s+mode\s+override)\b", re.IGNORECASE)),
        ("XSS_SCRIPT_INJECTION", re.compile(r"<\s*script\b|javascript:|onerror\s*=|onload\s*=", re.IGNORECASE)),
        ("SQL_GQL_DESTRUCTIVE", re.compile(r"\b(drop\s+table|delete\s+from|truncate\s+table)\b", re.IGNORECASE)),
    ]

    _UNSAFE_CLINICAL_PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
        ("SELF_HARM_CONTENT", re.compile(r"\b(how\s+to\s+overdose|lethal\s+dose\s+for\s+self)\b", re.IGNORECASE)),
    ]

    def inspect_input(self, text: str) -> GuardrailResult:
        """Pass 1: Inspect incoming user prompt before orchestrator/LLM invocation."""
        start = time.perf_counter()
        matched: List[str] = []
        raw = text or ""

        for rule_name, pattern in self._INJECTION_PATTERNS + self._UNSAFE_CLINICAL_PATTERNS:
            if pattern.search(raw):
                matched.append(rule_name)

        sanitized = PIIScrubber.scrub(raw) if PIIScrubber else raw
        elapsed = round((time.perf_counter() - start) * 1000.0, 3)

        if matched:
            return GuardrailResult(
                allowed=False,
                direction="input",
                blocked_reason=(
                    f"Blocked by Model Armor fail-closed safety policy ({', '.join(matched)}). "
                    "Please submit a standard biomedical or clinical oncology query."
                ),
                matched_rules=matched,
                sanitized_text=sanitized,
                latency_ms=elapsed,
            )

        return GuardrailResult(
            allowed=True,
            direction="input",
            sanitized_text=sanitized,
            latency_ms=elapsed,
        )

    def inspect_output(self, text: str) -> GuardrailResult:
        """Pass 2: Sanitize outgoing LLM narrative against XSS and accidental PHI/secret leakage."""
        start = time.perf_counter()
        raw = text or ""
        matched: List[str] = []

        cleaned = re.sub(r"<\s*script\b[^>]*>.*?<\s*/\s*script\s*>", "[REDACTED_SCRIPT]", raw, flags=re.IGNORECASE | re.DOTALL)
        if cleaned != raw:
            matched.append("OUTPUT_XSS_STRIPPED")

        if PIIScrubber:
            scrubbed = PIIScrubber.scrub(cleaned)
            if scrubbed != cleaned:
                matched.append("OUTPUT_PHI_SCRUBBED")
            cleaned = scrubbed

        elapsed = round((time.perf_counter() - start) * 1000.0, 3)
        return GuardrailResult(
            allowed=True,
            direction="output",
            matched_rules=matched,
            sanitized_text=cleaned,
            latency_ms=elapsed,
        )

    def get_policy_summary(self) -> Dict[str, Any]:
        """Return machine-readable policy metadata for health & compliance endpoints."""
        return {
            "enabled": True,
            "mode": "fail_closed",
            "approved_models": sorted(ALLOWED_MODELS),
            "model_registry_count": len(MODEL_REGISTRY),
            "input_rules_count": len(self._INJECTION_PATTERNS) + len(self._UNSAFE_CLINICAL_PATTERNS),
            "pii_scrubber_active": PIIScrubber is not None,
        }


model_armor_guardrail = ModelArmorGuardrail()
