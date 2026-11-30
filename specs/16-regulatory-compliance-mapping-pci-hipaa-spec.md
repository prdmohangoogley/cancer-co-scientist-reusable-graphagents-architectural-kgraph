# Spec 16: Regulatory Compliance Mapping (PCI-DSS 4.0, HIPAA, FedRAMP High)

**Status**: Active & Enforced  
**Scope ID**: `scope-06`  
**Canonical Skill Name**: `skill-regulatory-compliance-mapping-pci-hipaa`  
**Governing MCP Tools**: `compliance_mapper_tool`, `cloud_logging_trigger`  
**OKF Concepts**: `OKF-PCI-DSS-4-0-Controls`, `OKF-FedRAMP-High-Traceability`, `OKF-PCA-04` (Security), `OKF-PCA-05` (Privacy & Compliance), `OKF-PCA-06` (Observability & Audit)  
**Referenced Guidelines**: `DOC-01` (AI Agent Quality & Observability), `DOC-02` (Zero Ambient Authority & Agentic SecOps), `DOC-03` (Open AI Agent Protocol Stack & A2UI), `DOC-09` (Platform-Native State Management)

---

## 1. Objective & Scope

Trace every technical architecture control in the **Cancer Co-Scientist & Reusable GraphAgents** platform directly to authoritative regulatory paragraphs across **HIPAA (45 CFR Part 164)**, **PCI-DSS v4.0**, and **FedRAMP High (NIST SP 800-53 Rev. 5)**, and produce deterministic, machine-verifiable **Compliance Attestation Artifacts** (`docs/compliance_attestation.json`) paired with real-time **Cloud Logging** compliance triggers (`cloud_logging_trigger`).

### Explicit User-Approved Access Override (Public Access within Google)
- **Control**: `cancer-co-scientist-a2ui` Cloud Run service (`https://cancer-co-scientist-a2ui-tuqfoo33eq-ue.a.run.app`) is intentionally configured with public ingress (`INGRESS_TRAFFIC_ALL`, `invoker_iam_disabled = true`) per **explicit product owner override** so that any Googler or authorized clinical demo user can access the interactive A2UI web client and query the live Vertex AI Agent Engine agents (`cancer-co-scientist-lead-orchestrator` and `cancer-co-scientist-graph-agent`) directly, in addition to querying them through **Gemini Enterprise**.
- **Compensating Controls**:
  1. **Zero Executable Injection (A2UI)**: Declarative JSON schema catalog (`apps/co-scientist/a2ui/catalog.json`) prevents XSS/script injection.
  2. **PII/PHI Scrubbing**: `PIIScrubber` (`packages/graphagent/observability/pii_scrubber.py`) enforces HIPAA Safe Harbor redaction on all logs, OTel traces, and Memory Bank writes.
  3. **Edge Protection**: Cloud Armor WAF policy (`cancer-co-scientist-armor-prod`) enforces OWASP CRS (SQLi, XSS, scanner detection) and per-IP rate limiting (60 req/min).
  4. **Zero Ambient Authority (ZAA)**: Backend Cloud Run runtime uses least-privilege SA (`co-scientist-ui-sa`) with read-only Spanner/BigQuery and Vertex AI Reasoning Engine query permissions; JWT signing secrets are fetched from Google Cloud Secret Manager (`jwt-secret-key`).
  5. **Human-in-the-Loop (HITL)**: High-stakes clinical recommendations require explicit clinician approval via `ClinicalActionApprovalManager` (`apps/co-scientist/agent/hitl.py`).

---

## 2. Regulatory Control Traceability Matrix

| Control ID | Technical Control & Codebase Evidence | HIPAA (45 CFR Part 164) | PCI-DSS v4.0 (`OKF-PCI-DSS-4-0-Controls`) | FedRAMP High / NIST 800-53 Rev. 5 (`OKF-FedRAMP-High-Traceability`) | Automated Verification & Evidence Artifact |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **CTRL-01** | **HIPAA Safe Harbor PII/PHI Scrubbing** (`packages/graphagent/observability/pii_scrubber.py`) — deterministic redaction of MRNs, SSNs, DOBs, phone numbers, emails, IPv4s, and patient names before Cloud Logging, Cloud Trace, and Memory Bank writes. | `§164.514(b)(2)` (Safe Harbor De-identification), `§164.312(b)` (Audit Controls) | `Req 3.4` (Render PAN unreadable), `Req 10.2` (Audit log protection) | `SI-12` (Information Management & Retention), `AU-3` (Content of Audit Records) | `tests/unit/test_pii_scrubber.py` + `compliance_mapper_tool` |
| **CTRL-02** | **Zero Ambient Authority & Least-Privilege IAM** (`apps/co-scientist/iac/cloud_run.tf`, `apps/co-scientist/iac/vertex_agent_engine.tf`) — dedicated SAs (`co-scientist-orchestrator-sa`, `co-scientist-ui-sa`) with scoped `spanner.databaseReader`, `bigquery.dataViewer`, `aiplatform.user`. | `§164.308(a)(4)` (Information Access Management), `§164.312(a)(1)` (Access Control) | `Req 7.2.1` (Least Privilege Access Control), `Req 8.2` (Unique IDs) | `AC-6` (Least Privilege), `IA-2` (Identification & Authentication) | Terraform IaC audit + `compliance_mapper_tool` |
| **CTRL-03** | **Secret Management & Cryptographic Key Hygiene** (`apps/co-scientist/agent/auth.py`, `apps/co-scientist/iac/secrets.tf`) — eliminates hardcoded secrets; resolves `jwt-secret-key` from GCP Secret Manager with ephemeral `secrets.token_urlsafe(32)` dev fallback. | `§164.312(a)(2)(iv)` (Encryption & Decryption), `§164.312(d)` (Person/Entity Authentication) | `Req 3.5.1` / `Req 3.6.1` (Cryptographic Key Management), `Req 8.3.2` (Strong Cryptography) | `SC-12` (Cryptographic Key Establishment), `IA-5` (Authenticator Management) | `tests/unit/test_auth.py` + Secret Manager Terraform state |
| **CTRL-04** | **Edge WAF, Rate Limiting & Transport Security** (`apps/co-scientist/iac/cloud_run.tf` — `cancer-co-scientist-armor-prod`, HTTPS/TLS 1.3 via GFE, OWASP CRS SQLi/XSS/Scanner rules, 60 RPM throttle). | `§164.312(e)(1)` (Transmission Security) | `Req 4.2.1` (Strong Cryptography in Transit), `Req 6.4.1` (Public-Facing Web App Protection / WAF) | `SC-8` (Transmission Confidentiality & Integrity), `SC-5` (Denial-of-Service Protection) | Cloud Armor policy check + TLS verification |
| **CTRL-05** | **Container Sandboxing & Non-Root Execution** (`apps/co-scientist/Dockerfile`, `apps/co-scientist/ui/Dockerfile`) — `USER 10001:10001` non-root execution, minimal slim base images, no shell privilege escalation. | `§164.312(a)(1)` (Technical Safeguards / Isolation) | `Req 2.2.1` (System Configuration Standards), `Req 6.2.4` (Prevent Common Attacks) | `CM-7` (Least Functionality), `SC-39` (Process Isolation) | Dockerfile static check + Cloud Build verification |
| **CTRL-06** | **Declarative A2UI Zero-XSS Rendering** (`apps/co-scientist/a2ui/catalog.json`, `apps/co-scientist/ui/src/a2ui-renderer.js`) — strict JSON schema catalog; zero `eval()` or raw HTML injection from LLM output. | `§164.312(c)(1)` (Integrity Controls) | `Req 6.2.4` (Injection & XSS Prevention) | `SI-10` (Information Input Validation), `SI-7` (Software & Information Integrity) | A2UI catalog validation + `tests/unit/test_orchestrator.py` |
| **CTRL-07** | **Parameterized ISO GQL & SQL Injection Defense** (`packages/graphagent/tools/gql_tools.py`, `packages/graphagent/tools/sql_tools.py`) — parameterized Spanner Graph GQL & BigQuery SQL queries with strict depth bounds `[1, 4]` and structured `RECOVERABLE_ERROR` contracts. | `§164.312(c)(1)` (Data Integrity) | `Req 6.2.4` (SQL/GQL Injection Prevention) | `SI-10` (Information Input Validation) | `tests/unit/test_gql_tools.py`, `tests/unit/test_sql_tools.py`, `tests/unit/test_tool_recovery.py` |
| **CTRL-08** | **Human-in-the-Loop (HITL) Clinical Gatekeeper** (`apps/co-scientist/agent/hitl.py`) — cryptographic approval tokens, 30-minute TTL, immutable decision timestamps for high-stakes clinical actions. | `§164.308(a)(1)(ii)(D)` (Information System Activity Review) | `Req 7.2.2` (Approval for Privileged/High-Risk Actions) | `AC-3` (Access Enforcement), `AU-6` (Audit Record Review) | `tests/unit/test_hitl.py` + `/api/actions/*` endpoints |
| **CTRL-09** | **Immutable Cloud Logging, OTel Tracing & Compliance Triggers** (`packages/graphagent/observability/telemetry.py`, `packages/graphagent/compliance/mapper.py`) — structured Cloud Logging (`cloud_logging_trigger`) with `X-Cloud-Trace-Context`, GenAI OTel semantic conventions, and BigQuery audit sinks. | `§164.312(b)` (Audit Controls), `§164.308(a)(1)(ii)(D)` (Activity Review) | `Req 10.2.1` (Audit Logs Enabled), `Req 10.4.1` (Automated Log Review & Alerting) | `AU-2` (Event Logging), `AU-9` (Protection of Audit Information), `SI-4` (System Monitoring) | `tests/unit/test_observability.py`, `tests/unit/test_compliance_mapper.py` |
| **CTRL-10** | **Data Residency, Encryption at Rest & Lifecycle Governance** (`packages/graphagent/iac/spanner.tf`, `packages/graphagent/iac/bigquery.tf`, `infra/datalake/main.tf`) — `us-east1` regional residency, Google-managed/CMEK encryption at rest, uniform bucket-level access, GCS lifecycle & versioning. | `§164.312(a)(2)(iv)` (Encryption at Rest), `§164.308(a)(7)` (Contingency Plan / Backup) | `Req 3.5` (Protect Stored Account Data), `Req 3.2.1` (Data Retention & Disposal) | `SC-28` (Protection of Information at Rest), `CP-9` (System Backup) | Terraform IaC validation across `packages/graphagent/iac/` and `infra/` |

---

## 3. MCP Tools & Automation Architecture

### 3.1 `compliance_mapper_tool`
Implemented in `packages/graphagent/compliance/mapper.py` and exposed via the Co-Scientist API (`GET /api/compliance/attestation`):
- Evaluates live codebase and configuration posture against all 10 controls (`CTRL-01` through `CTRL-10`).
- Maps each control to exact regulatory paragraphs for **HIPAA**, **PCI-DSS v4.0** (`OKF-PCI-DSS-4-0-Controls`), and **FedRAMP High** (`OKF-FedRAMP-High-Traceability`).
- Emits a deterministic, SHA-256 fingerprinted JSON attestation artifact (`docs/compliance_attestation.json`) including explicit override documentation for the public Cloud Run A2UI endpoint.

### 3.2 `cloud_logging_trigger`
Implemented in `packages/graphagent/compliance/mapper.py` (delegating to `packages/graphagent/observability/telemetry.py`):
- Emits structured `COMPLIANCE_ATTESTATION` and `COMPLIANCE_CONTROL_EVENT` JSON log entries to Google Cloud Logging (`logName: projects/cancer-coscientist-graphagents/logs/co-scientist-compliance`).
- Automatically scrubs all payload fields through `PIIScrubber` before log emission.
- Supports Cloud Monitoring log-based alerts for any control drift, HITL rejection, or PII redaction spike.

---

## 4. Acceptance Criteria & Verification
1. `packages/graphagent/compliance/mapper.py` implements `compliance_mapper_tool` and `cloud_logging_trigger` with full Google-style docstrings and typed Pydantic v2 schemas.
2. `GET /api/compliance/attestation` is exposed on the Cloud Run A2UI backend (`apps/co-scientist/agent/orchestrator.py`) returning live regulatory traceability and SHA-256 attestation digest.
3. `docs/compliance_attestation.json` is generated and kept in sync with codebase controls.
4. Unit tests in `tests/unit/test_compliance_mapper.py` verify 100% control mapping coverage across HIPAA, PCI-DSS 4.0, and FedRAMP High, SHA-256 determinism, and `cloud_logging_trigger` PII-scrubbed structured emission.
