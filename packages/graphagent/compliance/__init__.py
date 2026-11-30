"""Regulatory Compliance Mapping (PCI-DSS 4.0, HIPAA, FedRAMP High) package.

Implements scope-06 (`skill-regulatory-compliance-mapping-pci-hipaa`):
- `compliance_mapper_tool`: traces technical controls directly to regulatory paragraphs
- `cloud_logging_trigger`: emits PII-scrubbed structured compliance audit logs
"""

from __future__ import annotations

from .mapper import (
    ComplianceAttestation,
    ControlMapping,
    RegulatoryReference,
    cloud_logging_trigger,
    compliance_mapper_tool,
    write_attestation_artifact,
)

__all__ = [
    "ComplianceAttestation",
    "ControlMapping",
    "RegulatoryReference",
    "cloud_logging_trigger",
    "compliance_mapper_tool",
    "write_attestation_artifact",
]
