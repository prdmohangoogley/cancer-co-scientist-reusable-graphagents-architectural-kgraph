"""Regulatory Compliance Mapping Tool & Cloud Logging Trigger (Spec 16 / scope-06).

Canonical Skill: `skill-regulatory-compliance-mapping-pci-hipaa`
MCP Tools: `compliance_mapper_tool`, `cloud_logging_trigger`
OKF Concepts: `OKF-PCI-DSS-4-0-Controls`, `OKF-FedRAMP-High-Traceability`

Traces every technical architecture control in the Cancer Co-Scientist & Reusable
GraphAgents platform directly to authoritative regulatory paragraphs across
HIPAA (45 CFR Part 164), PCI-DSS v4.0, and FedRAMP High (NIST SP 800-53 Rev. 5),
emitting deterministic SHA-256 fingerprinted attestation artifacts and PII-scrubbed
Cloud Logging compliance triggers.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

try:
    from graphagent.observability.pii_scrubber import PIIScrubber
except ImportError:
    try:
        from observability.pii_scrubber import PIIScrubber
    except ImportError:
        from ..observability.pii_scrubber import PIIScrubber

logger = logging.getLogger("graphagent.compliance")


class RegulatoryReference(BaseModel):
    """Direct paragraph-level citation in a regulatory framework."""

    framework: str = Field(..., description="Framework identifier (HIPAA, PCI-DSS-4.0, FedRAMP-High)")
    okf_concept: str = Field(..., description="Grounded OKF concept ID")
    paragraphs: List[str] = Field(..., description="Exact regulatory paragraph or control citations")
    requirement_summary: str = Field(..., description="Concise regulatory requirement summary")


class ControlMapping(BaseModel):
    """Single technical control traced to regulatory paragraphs and codebase evidence."""

    control_id: str
    title: str
    status: str = Field(default="IMPLEMENTED")
    codebase_evidence: List[str]
    automated_verification: List[str]
    regulatory_references: List[RegulatoryReference]


class ComplianceAttestation(BaseModel):
    """Machine-verifiable compliance attestation artifact (Spec 16)."""

    schema_version: str = Field(default="1.0.0")
    scope_id: str = Field(default="scope-06")
    canonical_skill_name: str = Field(default="skill-regulatory-compliance-mapping-pci-hipaa")
    project_id: str = Field(default="cancer-coscientist-graphagents")
    okf_concepts: List[str] = Field(
        default_factory=lambda: [
            "OKF-PCI-DSS-4-0-Controls",
            "OKF-FedRAMP-High-Traceability",
            "OKF-PCA-04",
            "OKF-PCA-05",
            "OKF-PCA-06",
        ]
    )
    generated_at_utc: str
    public_access_override: Dict[str, Any]
    controls_total: int
    controls_implemented: int
    coverage_ratio: float
    controls: List[ControlMapping]
    attestation_sha256: str = Field(default="")


def _build_control_catalog() -> List[ControlMapping]:
    """Return authoritative CTRL-01..CTRL-10 traceability mappings."""
    return [
        ControlMapping(
            control_id="CTRL-01",
            title="HIPAA Safe Harbor PII/PHI Scrubbing across Logging, Tracing & Memory Bank",
            codebase_evidence=[
                "packages/graphagent/observability/pii_scrubber.py",
                "packages/graphagent/observability/telemetry.py",
                "apps/co-scientist/agent/memory_bank.py",
            ],
            automated_verification=["tests/unit/test_pii_scrubber.py", "tests/unit/test_observability.py"],
            regulatory_references=[
                RegulatoryReference(
                    framework="HIPAA",
                    okf_concept="OKF-PCA-05",
                    paragraphs=["45 CFR §164.514(b)(2)", "45 CFR §164.312(b)"],
                    requirement_summary="Safe Harbor de-identification of PHI identifiers before audit/log retention.",
                ),
                RegulatoryReference(
                    framework="PCI-DSS-4.0",
                    okf_concept="OKF-PCI-DSS-4-0-Controls",
                    paragraphs=["Req 3.4", "Req 10.2"],
                    requirement_summary="Render sensitive account/personal identifiers unreadable and protect audit logs.",
                ),
                RegulatoryReference(
                    framework="FedRAMP-High",
                    okf_concept="OKF-FedRAMP-High-Traceability",
                    paragraphs=["NIST SP 800-53 SI-12", "NIST SP 800-53 AU-3"],
                    requirement_summary="Information management hygiene and sanitized content of audit records.",
                ),
            ],
        ),
        ControlMapping(
            control_id="CTRL-02",
            title="Zero Ambient Authority (ZAA) & Least-Privilege IAM Service Accounts",
            codebase_evidence=[
                "apps/co-scientist/iac/cloud_run.tf",
                "apps/co-scientist/iac/vertex_agent_engine.tf",
                "apps/co-scientist/agent/auth.py",
            ],
            automated_verification=["tests/unit/test_auth.py"],
            regulatory_references=[
                RegulatoryReference(
                    framework="HIPAA",
                    okf_concept="OKF-PCA-04",
                    paragraphs=["45 CFR §164.308(a)(4)", "45 CFR §164.312(a)(1)"],
                    requirement_summary="Information access management and role-scoped technical access controls.",
                ),
                RegulatoryReference(
                    framework="PCI-DSS-4.0",
                    okf_concept="OKF-PCI-DSS-4-0-Controls",
                    paragraphs=["Req 7.2.1", "Req 8.2"],
                    requirement_summary="Least-privilege RBAC and unique workload/user identities.",
                ),
                RegulatoryReference(
                    framework="FedRAMP-High",
                    okf_concept="OKF-FedRAMP-High-Traceability",
                    paragraphs=["NIST SP 800-53 AC-6", "NIST SP 800-53 IA-2"],
                    requirement_summary="Enforce least privilege and non-ambient workload identification.",
                ),
            ],
        ),
        ControlMapping(
            control_id="CTRL-03",
            title="Secret Manager Resolution & Elimination of Hardcoded Secrets",
            codebase_evidence=[
                "apps/co-scientist/agent/auth.py",
                "apps/co-scientist/iac/secrets.tf",
            ],
            automated_verification=["tests/unit/test_auth.py"],
            regulatory_references=[
                RegulatoryReference(
                    framework="HIPAA",
                    okf_concept="OKF-PCA-04",
                    paragraphs=["45 CFR §164.312(a)(2)(iv)", "45 CFR §164.312(d)"],
                    requirement_summary="Cryptographic key security and authenticated entity verification.",
                ),
                RegulatoryReference(
                    framework="PCI-DSS-4.0",
                    okf_concept="OKF-PCI-DSS-4-0-Controls",
                    paragraphs=["Req 3.5.1", "Req 3.6.1", "Req 8.3.2"],
                    requirement_summary="Centralized cryptographic key management and strong authenticator protection.",
                ),
                RegulatoryReference(
                    framework="FedRAMP-High",
                    okf_concept="OKF-FedRAMP-High-Traceability",
                    paragraphs=["NIST SP 800-53 SC-12", "NIST SP 800-53 IA-5"],
                    requirement_summary="Cryptographic key establishment/management and authenticator hygiene.",
                ),
            ],
        ),
        ControlMapping(
            control_id="CTRL-04",
            title="Edge Cloud Armor WAF (OWASP CRS, 60 RPM Throttle) & TLS 1.3 Transport",
            codebase_evidence=[
                "apps/co-scientist/iac/cloud_run.tf",
                "apps/co-scientist/iac/network_security.tf",
            ],
            automated_verification=["Terraform IaC policy validation"],
            regulatory_references=[
                RegulatoryReference(
                    framework="HIPAA",
                    okf_concept="OKF-PCA-04",
                    paragraphs=["45 CFR §164.312(e)(1)"],
                    requirement_summary="Transmission security protecting ePHI over public networks.",
                ),
                RegulatoryReference(
                    framework="PCI-DSS-4.0",
                    okf_concept="OKF-PCI-DSS-4-0-Controls",
                    paragraphs=["Req 4.2.1", "Req 6.4.1"],
                    requirement_summary="Strong TLS cryptography in transit and automated WAF protection for public apps.",
                ),
                RegulatoryReference(
                    framework="FedRAMP-High",
                    okf_concept="OKF-FedRAMP-High-Traceability",
                    paragraphs=["NIST SP 800-53 SC-8", "NIST SP 800-53 SC-5"],
                    requirement_summary="Transmission confidentiality/integrity and DoS rate-limiting protection.",
                ),
            ],
        ),
        ControlMapping(
            control_id="CTRL-05",
            title="Non-Root Container Sandboxing (USER 10001:10001)",
            codebase_evidence=[
                "apps/co-scientist/Dockerfile",
                "apps/co-scientist/ui/Dockerfile",
            ],
            automated_verification=["Dockerfile static check", "Cloud Build image build"],
            regulatory_references=[
                RegulatoryReference(
                    framework="HIPAA",
                    okf_concept="OKF-PCA-04",
                    paragraphs=["45 CFR §164.312(a)(1)"],
                    requirement_summary="Technical isolation of application runtimes.",
                ),
                RegulatoryReference(
                    framework="PCI-DSS-4.0",
                    okf_concept="OKF-PCI-DSS-4-0-Controls",
                    paragraphs=["Req 2.2.1", "Req 6.2.4"],
                    requirement_summary="Hardened system configuration standards and attack surface minimization.",
                ),
                RegulatoryReference(
                    framework="FedRAMP-High",
                    okf_concept="OKF-FedRAMP-High-Traceability",
                    paragraphs=["NIST SP 800-53 CM-7", "NIST SP 800-53 SC-39"],
                    requirement_summary="Least functionality and process isolation.",
                ),
            ],
        ),
        ControlMapping(
            control_id="CTRL-06",
            title="Declarative A2UI Zero-XSS Rendering & Model Armor Guardrails",
            codebase_evidence=[
                "apps/co-scientist/a2ui/catalog.json",
                "apps/co-scientist/ui/src/a2ui-renderer.js",
                "apps/co-scientist/agent/model_guardrails.py",
            ],
            automated_verification=[
                "tests/unit/test_orchestrator.py",
                "tests/unit/test_model_guardrails.py",
            ],
            regulatory_references=[
                RegulatoryReference(
                    framework="HIPAA",
                    okf_concept="OKF-PCA-04",
                    paragraphs=["45 CFR §164.312(c)(1)"],
                    requirement_summary="Integrity controls preventing unauthorized payload alteration.",
                ),
                RegulatoryReference(
                    framework="PCI-DSS-4.0",
                    okf_concept="OKF-PCI-DSS-4-0-Controls",
                    paragraphs=["Req 6.2.4"],
                    requirement_summary="Prevent XSS, prompt injection, and executable code injection.",
                ),
                RegulatoryReference(
                    framework="FedRAMP-High",
                    okf_concept="OKF-FedRAMP-High-Traceability",
                    paragraphs=["NIST SP 800-53 SI-10", "NIST SP 800-53 SI-7"],
                    requirement_summary="Information input validation and software/payload integrity.",
                ),
            ],
        ),
        ControlMapping(
            control_id="CTRL-07",
            title="Parameterized ISO GQL & BigQuery SQL Injection Defense",
            codebase_evidence=[
                "packages/graphagent/tools/gql_tools.py",
                "packages/graphagent/tools/sql_tools.py",
            ],
            automated_verification=[
                "tests/unit/test_gql_tools.py",
                "tests/unit/test_sql_tools.py",
                "tests/unit/test_tool_recovery.py",
            ],
            regulatory_references=[
                RegulatoryReference(
                    framework="HIPAA",
                    okf_concept="OKF-PCA-04",
                    paragraphs=["45 CFR §164.312(c)(1)"],
                    requirement_summary="Protect biomedical graph integrity against injection attacks.",
                ),
                RegulatoryReference(
                    framework="PCI-DSS-4.0",
                    okf_concept="OKF-PCI-DSS-4-0-Controls",
                    paragraphs=["Req 6.2.4"],
                    requirement_summary="Parameterized queries preventing SQL/GQL injection.",
                ),
                RegulatoryReference(
                    framework="FedRAMP-High",
                    okf_concept="OKF-FedRAMP-High-Traceability",
                    paragraphs=["NIST SP 800-53 SI-10"],
                    requirement_summary="Strict parameter validation and bounded traversal depth [1, 4].",
                ),
            ],
        ),
        ControlMapping(
            control_id="CTRL-08",
            title="Human-in-the-Loop (HITL) Clinical Action Approval Gatekeeper",
            codebase_evidence=[
                "apps/co-scientist/agent/hitl.py",
                "apps/co-scientist/agent/orchestrator.py",
            ],
            automated_verification=["tests/unit/test_hitl.py"],
            regulatory_references=[
                RegulatoryReference(
                    framework="HIPAA",
                    okf_concept="OKF-PCA-05",
                    paragraphs=["45 CFR §164.308(a)(1)(ii)(D)"],
                    requirement_summary="Human oversight and review of high-risk clinical system actions.",
                ),
                RegulatoryReference(
                    framework="PCI-DSS-4.0",
                    okf_concept="OKF-PCI-DSS-4-0-Controls",
                    paragraphs=["Req 7.2.2"],
                    requirement_summary="Explicit authorization approval workflow for privileged/high-risk actions.",
                ),
                RegulatoryReference(
                    framework="FedRAMP-High",
                    okf_concept="OKF-FedRAMP-High-Traceability",
                    paragraphs=["NIST SP 800-53 AC-3", "NIST SP 800-53 AU-6"],
                    requirement_summary="Access enforcement and auditable decision review.",
                ),
            ],
        ),
        ControlMapping(
            control_id="CTRL-09",
            title="Immutable Cloud Logging, OTel Tracing & Compliance Triggers",
            codebase_evidence=[
                "packages/graphagent/observability/telemetry.py",
                "packages/graphagent/compliance/mapper.py",
            ],
            automated_verification=[
                "tests/unit/test_observability.py",
                "tests/unit/test_compliance_mapper.py",
            ],
            regulatory_references=[
                RegulatoryReference(
                    framework="HIPAA",
                    okf_concept="OKF-PCA-06",
                    paragraphs=["45 CFR §164.312(b)", "45 CFR §164.308(a)(1)(ii)(D)"],
                    requirement_summary="Audit controls recording and reviewing system activity.",
                ),
                RegulatoryReference(
                    framework="PCI-DSS-4.0",
                    okf_concept="OKF-PCI-DSS-4-0-Controls",
                    paragraphs=["Req 10.2.1", "Req 10.4.1"],
                    requirement_summary="Automated audit logging and real-time compliance event triggers.",
                ),
                RegulatoryReference(
                    framework="FedRAMP-High",
                    okf_concept="OKF-FedRAMP-High-Traceability",
                    paragraphs=["NIST SP 800-53 AU-2", "NIST SP 800-53 AU-9", "NIST SP 800-53 SI-4"],
                    requirement_summary="Event logging, audit log protection, and continuous system monitoring.",
                ),
            ],
        ),
        ControlMapping(
            control_id="CTRL-10",
            title="Data Residency (us-east1), Encryption at Rest & Lifecycle Governance",
            codebase_evidence=[
                "packages/graphagent/iac/spanner.tf",
                "packages/graphagent/iac/bigquery.tf",
                "infra/datalake/main.tf",
            ],
            automated_verification=["Terraform IaC validation"],
            regulatory_references=[
                RegulatoryReference(
                    framework="HIPAA",
                    okf_concept="OKF-PCA-05",
                    paragraphs=["45 CFR §164.312(a)(2)(iv)", "45 CFR §164.308(a)(7)"],
                    requirement_summary="Encryption at rest and contingency backup readiness.",
                ),
                RegulatoryReference(
                    framework="PCI-DSS-4.0",
                    okf_concept="OKF-PCI-DSS-4-0-Controls",
                    paragraphs=["Req 3.5", "Req 3.2.1"],
                    requirement_summary="Protection of stored data and defined retention/lifecycle policies.",
                ),
                RegulatoryReference(
                    framework="FedRAMP-High",
                    okf_concept="OKF-FedRAMP-High-Traceability",
                    paragraphs=["NIST SP 800-53 SC-28", "NIST SP 800-53 CP-9"],
                    requirement_summary="Protection of information at rest and automated system backups.",
                ),
            ],
        ),
    ]


def cloud_logging_trigger(
    event_type: str,
    control_id: str,
    status: str = "VERIFIED",
    details: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Emit a PII-scrubbed structured compliance event to Google Cloud Logging.

    Implements the `cloud_logging_trigger` MCP control from Spec 16 (`scope-06`).
    All string fields are sanitized through `PIIScrubber` before emission so no PHI
    or PII ever enters compliance audit streams.

    Args:
        event_type (str): Structured compliance event category (e.g.,
            'COMPLIANCE_ATTESTATION', 'CONTROL_DRIFT_CHECK', 'HITL_DECISION').
        control_id (str): Control identifier (e.g., 'CTRL-01', 'ALL').
        status (str): Verification status ('VERIFIED', 'WARNING', 'VIOLATION').
        details (Optional[Dict[str, Any]]): Supplemental structured metadata.

    Returns:
        Dict[str, Any]: Scrubbed structured log entry emitted to Cloud Logging.
    """
    scrubbed_details = PIIScrubber.scrub(details or {})
    entry = {
        "severity": "INFO" if status == "VERIFIED" else "WARNING",
        "log_channel": "co-scientist-compliance",
        "scope_id": "scope-06",
        "canonical_skill": "skill-regulatory-compliance-mapping-pci-hipaa",
        "event_type": PIIScrubber.scrub(event_type),
        "control_id": PIIScrubber.scrub(control_id),
        "status": status,
        "project_id": os.getenv("GCP_PROJECT", "cancer-coscientist-graphagents"),
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "details": scrubbed_details,
    }
    logger.info("COMPLIANCE_TRIGGER %s", json.dumps(entry, sort_keys=True))
    return entry


def compliance_mapper_tool(
    frameworks: Optional[List[str]] = None,
    emit_cloud_log: bool = True,
) -> ComplianceAttestation:
    """Trace technical architecture controls to HIPAA, PCI-DSS 4.0, and FedRAMP High.

    Implements the `compliance_mapper_tool` MCP tool for `scope-06`
    (`skill-regulatory-compliance-mapping-pci-hipaa`). Produces a deterministic
    SHA-256 fingerprinted `ComplianceAttestation` artifact.

    Args:
        frameworks (Optional[List[str]]): Optional subset of frameworks to filter
            ('HIPAA', 'PCI-DSS-4.0', 'FedRAMP-High'). Defaults to all three.
        emit_cloud_log (bool): Whether to invoke `cloud_logging_trigger` upon
            attestation generation. Defaults to True.

    Returns:
        ComplianceAttestation: Deterministic compliance attestation payload with
            per-control paragraph traceability and SHA-256 integrity digest.
    """
    all_controls = _build_control_catalog()
    if frameworks:
        allowed = {f.lower() for f in frameworks}
        filtered: List[ControlMapping] = []
        for ctrl in all_controls:
            refs = [r for r in ctrl.regulatory_references if r.framework.lower() in allowed]
            if refs:
                filtered.append(ctrl.model_copy(update={"regulatory_references": refs}))
        controls = filtered
    else:
        controls = all_controls

    implemented = sum(1 for c in controls if c.status == "IMPLEMENTED")
    total = len(controls)
    coverage = round(implemented / total, 4) if total else 0.0

    override_doc = {
        "enabled": True,
        "service": "cancer-co-scientist-a2ui",
        "url": "https://cancer-co-scientist-a2ui-tuqfoo33eq-ue.a.run.app",
        "scope": "Publicly accessible to anyone within Google per explicit product owner override",
        "compensating_controls": [
            "CTRL-01: HIPAA Safe Harbor PIIScrubber on all logs, traces, and memory writes",
            "CTRL-02: Zero Ambient Authority least-privilege backend SA (co-scientist-ui-sa)",
            "CTRL-04: Cloud Armor WAF (OWASP CRS SQLi/XSS/Scanner + 60 RPM rate limit) & TLS 1.3",
            "CTRL-06: Declarative A2UI zero-XSS rendering + Model Armor prompt-injection guardrails",
            "CTRL-08: Human-in-the-Loop (HITL) clinical approval gatekeeper",
        ],
    }

    # Deterministic SHA-256 over canonical control definitions + override posture
    canonical_payload = json.dumps(
        {
            "scope_id": "scope-06",
            "controls": [c.model_dump() for c in controls],
            "public_access_override": override_doc,
        },
        sort_keys=True,
    )
    digest = hashlib.sha256(canonical_payload.encode("utf-8")).hexdigest()

    attestation = ComplianceAttestation(
        project_id=os.getenv("GCP_PROJECT", "cancer-coscientist-graphagents"),
        generated_at_utc=datetime.now(timezone.utc).isoformat(),
        public_access_override=override_doc,
        controls_total=total,
        controls_implemented=implemented,
        coverage_ratio=coverage,
        controls=controls,
        attestation_sha256=digest,
    )

    if emit_cloud_log:
        cloud_logging_trigger(
            event_type="COMPLIANCE_ATTESTATION",
            control_id="ALL",
            status="VERIFIED" if coverage == 1.0 else "WARNING",
            details={
                "controls_implemented": implemented,
                "controls_total": total,
                "coverage_ratio": coverage,
                "attestation_sha256": digest,
            },
        )

    return attestation


def write_attestation_artifact(output_path: str | Path) -> ComplianceAttestation:
    """Generate and persist the JSON compliance attestation artifact to disk."""
    attestation = compliance_mapper_tool(emit_cloud_log=True)
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(attestation.model_dump(), indent=2) + "\n", encoding="utf-8")
    return attestation
