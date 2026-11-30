"""Unit tests for Spec 16 (scope-06) Regulatory Compliance Mapper & Cloud Logging Trigger."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "packages"))

from graphagent.compliance.mapper import (
    cloud_logging_trigger,
    compliance_mapper_tool,
    write_attestation_artifact,
)


def test_compliance_mapper_full_coverage():
    att = compliance_mapper_tool(emit_cloud_log=False)
    assert att.scope_id == "scope-06"
    assert att.canonical_skill_name == "skill-regulatory-compliance-mapping-pci-hipaa"
    assert att.controls_total == 10
    assert att.controls_implemented == 10
    assert att.coverage_ratio == 1.0
    assert len(att.attestation_sha256) == 64
    assert "OKF-PCI-DSS-4-0-Controls" in att.okf_concepts
    assert "OKF-FedRAMP-High-Traceability" in att.okf_concepts
    assert att.public_access_override["enabled"] is True


def test_compliance_mapper_framework_filter():
    att = compliance_mapper_tool(frameworks=["HIPAA"], emit_cloud_log=False)
    assert att.controls_total == 10
    for ctrl in att.controls:
        assert all(ref.framework == "HIPAA" for ref in ctrl.regulatory_references)


def test_compliance_mapper_deterministic_sha256():
    a1 = compliance_mapper_tool(emit_cloud_log=False)
    a2 = compliance_mapper_tool(emit_cloud_log=False)
    assert a1.attestation_sha256 == a2.attestation_sha256


def test_cloud_logging_trigger_scrubs_phi():
    entry = cloud_logging_trigger(
        event_type="CONTROL_CHECK",
        control_id="CTRL-01",
        status="VERIFIED",
        details={"note": "Patient John Doe MRN-123456 SSN 123-45-6789 email john@example.com"},
    )
    serialized = json.dumps(entry)
    assert "123-45-6789" not in serialized
    assert "john@example.com" not in serialized
    assert "MRN-123456" not in serialized
    assert entry["log_channel"] == "co-scientist-compliance"


def test_write_attestation_artifact(tmp_path: Path):
    out = tmp_path / "attestation.json"
    att = write_attestation_artifact(out)
    assert out.exists()
    loaded = json.loads(out.read_text(encoding="utf-8"))
    assert loaded["attestation_sha256"] == att.attestation_sha256
