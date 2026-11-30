# Full-Fledged System Architecture: Cancer Co-Scientist & Reusable GraphAgents

**Project ID**: `cancer-coscientist-graphagents` (`997471277090`)  
**Primary Region**: `us-east1` (Global endpoint for Gemini 4 models)  
**Live A2UI Web App (Cloud Run)**: `https://cancer-co-scientist-a2ui-tuqfoo33eq-ue.a.run.app` *(Publicly accessible within Google per explicit product owner override)*  
**Live Gemini Enterprise Agents (Vertex AI Agent Engine)**:
- Lead Orchestrator: `projects/997471277090/locations/us-east1/reasoningEngines/2344606291650936832` (`gemini-4-carbon`)
- Graph Agent Worker: `projects/997471277090/locations/us-east1/reasoningEngines/4976960273848991744` (`gemini-4-argon`)

**Governing Standards**: `DOC-01` (AI Agent Quality & Observability), `DOC-02` (Zero Ambient Authority & SecOps), `DOC-03` (Open AI Agent Protocol Stack & A2UI), `DOC-08` (Context Engineering & Memory Bank), `DOC-09` (Platform-Native State Management), `Spec 16 / scope-06` (`skill-regulatory-compliance-mapping-pci-hipaa` — `OKF-PCI-DSS-4-0-Controls`, `OKF-FedRAMP-High-Traceability`, HIPAA 45 CFR Part 164).

---

## 1. Problem Definition, Business KPIs & Critical User Journeys (CUJs)

### 1.1 Business Problem & Customer Value Unlocked
Precision oncology researchers and molecular tumor boards must synthesize fragmented multi-omics relationships across genes, somatic mutations, signaling pathways, phenotypes, and FDA-approved or investigational therapeutics (PrimeKG: 129,375 nodes and 8.1M+ biological edges). Manual literature triage and ad-hoc SQL/graph scripts create multi-day bottlenecks, hallucination risks when using ungrounded LLMs, and regulatory compliance exposure (HIPAA PHI leakage, unaudited off-label therapy suggestions).

**Cancer Co-Scientist & Reusable GraphAgents** solves this by decoupling deterministic, parameterized multi-hop property graph traversals (**Cloud Spanner Graph** + **BigQuery**) from clinical reasoning (**Vertex AI Agent Engine** + **Gemini 4**), rendering strictly non-executable **A2UI** visual surfaces and gating high-stakes clinical interventions behind **Human-in-the-Loop (HITL)** clinician sign-off.

### 1.2 Business KPIs Mapped to Measurable AI/ML SLOs

| Vertical Oncology KPI | Technical AI/ML Objective & SLO | Verification Source |
| :--- | :--- | :--- |
| **Tumor Board Hypothesis Turnaround** | Reduce multi-hop target/drug triage from days to `< 1.5s` p99 (`< 120ms` 1-hop GQL p50) | Cloud Trace + `packages/graphagent/evals/benchmark_live_suite.py` |
| **Biomedical Grounding Trust** | `Precision@10 >= 0.88`, `Recall@10 >= 0.80`, `mAP >= 0.82` on golden PrimeKG cases | `packages/graphagent/evals/golden_cases.py` |
| **Algorithm Routing Accuracy** | `agent.correct_algorithm_choice >= 0.95` across the 15-algorithm matrix | `packages/graphagent/evals/test_algorithm_routing_eval.py` |
| **Inference Cost Efficiency** | `>= 60%` KV/prefix context cache hit rate; tiered `gemini-4-argon` / `gemini-4-carbon` routing | `apps/co-scientist/agent/config.py` + `token_metrics` |
| **Clinical & Regulatory Safety** | `100%` PHI redaction in logs/traces/memory; `10/10` HIPAA/PCI-DSS/FedRAMP controls mapped | `docs/compliance_attestation.json` + `tests/unit/test_compliance_mapper.py` |

### 1.3 Critical User Journeys (CUJs) & Definition of Done
1. **CUJ-1 (Interactive Clinician Research via Cloud Run A2UI)**: Clinician opens `https://cancer-co-scientist-a2ui-tuqfoo33eq-ue.a.run.app`, queries e.g. *"Analyze EGFR T790M resistance pathways in NSCLC and rank Osimertinib alternatives"*, inspects interactive `InteractiveGraphExplorer`, `InsightCard`, and `DrugRepurposingTable` components rendered from declarative A2UI JSON.
2. **CUJ-2 (Enterprise Query via Gemini Enterprise)**: Enterprise user queries `cancer-co-scientist-lead-orchestrator` or `cancer-co-scientist-graph-agent` directly from Gemini Enterprise (Agent Registry UIDs in `deployment_metadata.json`).
3. **CUJ-3 (High-Stakes HITL Clinical Approval)**: Any query involving off-label therapies, investigational clinical trials, high-toxicity regimen changes, or expensive cluster simulations pauses autonomous execution and emits an A2UI `ConfirmationDialog` requiring explicit clinician approval via `POST /api/actions/{action_id}/approve`.
4. **CUJ-4 (Automated Compliance Attestation)**: Compliance auditor invokes `GET /api/v1/compliance/attestation` (`compliance_mapper_tool`) and receives a deterministic SHA-256 attestation tracing `CTRL-01`..`CTRL-10` to HIPAA, PCI-DSS 4.0, and FedRAMP High paragraphs while triggering `cloud_logging_trigger`.

**Definition of Done**: All 4 CUJs verified live in `us-east1`, 100% unit test pass rate (`tests/unit/`), 7/7 engineering rubrics passing, `docs/architecture.md` + `docs/FAQs.md` + `docs/compliance_attestation.json` synchronized with code, and existing GEA experiments & Cloud Run endpoints operational.

---

## 2. Technical Scope, Constraints & Prototype vs. Production Boundaries

### 2.1 In-Scope & Out-of-Scope Boundaries
- **In-Scope**: Dual ADK agents on Vertex AI Agent Engine (`us-east1`), Cloud Run A2UI Web App & FastAPI Bridge, Cloud Spanner Graph (`PrimeKGGraph`), BigQuery (`primekg_analytics_prod`), GCS OKF Data Lake, Secret Manager, Cloud Armor WAF, HIPAA Safe Harbor `PIIScrubber`, Model Armor guardrails, HITL Gatekeeper, Terraform IaC, Cloud Build CI/CD, GEA Console experiments & online monitors, and Spec 16 regulatory compliance mapping.
- **Out-of-Scope**: Direct EHR write-back (Epic/Cerner HL7 FHIR mutations), autonomous clinical prescribing without clinician sign-off, and patient billing/cardholder storage.

### 2.2 Prototype vs. Production Separation
| Capability | Local / Unit-Test Sandbox | Production (`cancer-coscientist-graphagents`) |
| :--- | :--- | :--- |
| **Agent Inference** | Deterministic local/mock fallback (`use_mock=True`) | Live Vertex AI Agent Engine (`gemini-4-carbon` & `gemini-4-argon`, global endpoint) |
| **Graph & Analytics** | Mocked Spanner/BigQuery fixtures in `tests/unit/` | Cloud Spanner Enterprise (`primekg-instance-prod`) + BigQuery (`primekg_analytics_prod`) |
| **JWT Secret Resolution** | Ephemeral `secrets.token_urlsafe(32)` with audit log | Google Cloud Secret Manager (`projects/cancer-coscientist-graphagents/secrets/jwt-secret-key`) |
| **Web Access Policy** | Localhost `uvicorn` | Cloud Run `cancer-co-scientist-a2ui` with **Explicit Product Owner Public Access Override** |

### 2.3 Explicit Product Owner Override: Public Cloud Run Access within Google
The Cloud Run service `cancer-co-scientist-a2ui` (`https://cancer-co-scientist-a2ui-tuqfoo33eq-ue.a.run.app`) is explicitly authorized to remain publicly accessible (`INGRESS_TRAFFIC_ALL`, `invoker_iam_disabled=true`) so any Googler can access the A2UI frontend and query the live backend agents. Compensating controls (`CTRL-01`, `CTRL-02`, `CTRL-04`, `CTRL-06`, `CTRL-08`) enforce zero-XSS declarative A2UI rendering, Model Armor fail-closed prompt-injection filtering, Cloud Armor WAF + 60 RPM rate limiting, HIPAA `PIIScrubber`, least-privilege backend SA (`co-scientist-ui-sa`), and HITL clinical gating.

---

## 3. Stakeholder Alignment & Phased Delivery Roadmap

| Phase | Specifications | Milestone & Acceptance Gate | Status |
| :--- | :--- | :--- | :--- |
| **Phase 1–4** | `specs/01`–`05` | Monorepo scaffolding, Guidelines MCP bridge, PrimeKG landing zone, Spanner Graph (`PrimeKGGraph`) & BigQuery ingestion, parameterized ISO GQL/SQL tools | **Completed** |
| **Phase 5–8** | `specs/06`–`08` | Reusable ADK GraphAgent workers, 15-algorithm matrix, Lead Orchestrator, A2UI declarative web app, Interactive Graph Visualizer | **Completed** |
| **Phase 9–12** | `specs/09`–`12` | Dual Vertex AI Agent Engine deployment, Gemini Enterprise Agent Registry federation, A2A protocol mesh, GEA Console categorized experiments & online monitors | **Completed** |
| **Phase 13–15** | `specs/13`–`15` | Worker & Orchestrator trajectory eval suites, structured `RECOVERABLE_ERROR` contracts, HITL Gatekeeper, HIPAA `PIIScrubber`, Secret Manager JWT resolution | **Completed** |
| **Phase 16** | `specs/16` | `scope-06` (`skill-regulatory-compliance-mapping-pci-hipaa`), Model Armor allow-list guardrails, externalized `RuntimeSettings`, CircuitBreaker resilience, full-fledged architecture & 6-rubric FAQs | **Active & Verified** |

---

## 4. System Design Artifacts

### 4.1 End-to-End System Architecture Topology

```mermaid
graph TD
    subgraph Client_Tier["1. Presentation & Enterprise Entrypoints"]
        Browser["Browser / Lit A2UI Web Client"]
        GEApp["Gemini Enterprise App (Agent Registry)"]
    end

    subgraph Edge_Security["2. Edge Security & Transport (DOC-02)"]
        GFE["Google Frontend (TLS 1.3 / Anycast)"]
        Armor["Cloud Armor WAF (OWASP CRS + 60 RPM)"]
    end

    subgraph CloudRun_Tier["3. Cloud Run A2UI & API Bridge (us-east1)"]
        FastAPI["FastAPI Orchestrator & A2UI Server [orchestrator.py]"]
        Guardrails["Model Armor & Allow-List [model_guardrails.py]"]
        Config["RuntimeSettings & MODEL_REGISTRY [config.py]"]
        HITL["HITL Approval Manager [hitl.py]"]
        Bridge["Agent Engine Bridge + CircuitBreaker [agent_engine_bridge.py]"]
        Compliance["Compliance Mapper & Cloud Logging Trigger [mapper.py]"]
    end

    subgraph GEA_Tier["4. Vertex AI Agent Engine (us-east1, Global Gemini 4)"]
        LeadAgent["cancer-co-scientist-lead-orchestrator (gemini-4-carbon)"]
        GraphAgent["cancer-co-scientist-graph-agent (gemini-4-argon)"]
        MemBank["Vertex AI Memory Bank (DOC-08)"]
    end

    subgraph Worker_Package["5. Reusable Worker Tier (packages/graphagent)"]
        AlgoRouter["15-Algorithm Router [algorithm_router.py]"]
        GQL["Parameterized ISO GQL Tools [gql_tools.py]"]
        SQL["BigQuery SQL Tools [sql_tools.py]"]
        Scrubber["HIPAA PIIScrubber [pii_scrubber.py]"]
    end

    subgraph Data_Tier["6. Enterprise Data, Secrets & Observability"]
        Spanner["Cloud Spanner Graph (primekg-instance-prod)"]
        BQ["BigQuery (primekg_analytics_prod)"]
        GCS["GCS OKF Data Lake & Staging Buckets"]
        SecretMgr["Secret Manager (jwt-secret-key)"]
        Obs["Cloud Trace (OTel) + Cloud Logging + GEA Monitors"]
        MCP["Arch Guidelines FastMCP Server"]
    end

    Browser -->|HTTPS / SSE / A2UI JSON| GFE
    GFE --> Armor --> FastAPI
    GEApp -->|Vertex AI Agent Engine API| LeadAgent
    GEApp -->|Vertex AI Agent Engine API| GraphAgent

    FastAPI --> Guardrails
    FastAPI --> Config
    FastAPI --> HITL
    FastAPI --> Compliance
    FastAPI --> Bridge
    FastAPI <-->|Pattern Validation| MCP
    FastAPI -->|JWT Key| SecretMgr

    Bridge -->|A2A / Reasoning Engine Query| LeadAgent
    Bridge -->|Direct Worker Query| GraphAgent
    LeadAgent <-->|A2A Delegation| GraphAgent
    LeadAgent <--> MemBank

    GraphAgent --> AlgoRouter
    AlgoRouter --> GQL --> Spanner
    AlgoRouter --> SQL --> BQ
    GCS --> Spanner
    GCS --> BQ

    FastAPI --> Scrubber --> Obs
    Compliance -->|cloud_logging_trigger| Obs
```

### 4.2 End-to-End Request, Model Armor, A2UI & HITL Sequence Diagram

```mermaid
sequenceDiagram
    autonumber
    actor Clinician
    participant UI as A2UI Web Client (Cloud Run)
    participant API as FastAPI Orchestrator
    participant MA as ModelArmorGuardrail
    participant AE as Vertex AI Agent Engine (Lead + Graph)
    participant DB as Cloud Spanner Graph / BigQuery
    participant HITL as ClinicalActionApprovalManager
    participant Log as Cloud Trace & Logging (PIIScrubber)

    Clinician->>UI: Submit oncology query (e.g., EGFR T790M resistance)
    UI->>API: POST /api/chat (X-API-Version: v1)
    API->>MA: Pass 1 inspect_input(query)
    alt Prompt Injection / XSS Detected
        MA-->>API: allowed=False (fail-closed)
        API-->>UI: 400 Blocked Safety Response
    else Clean Clinical Query
        MA-->>API: allowed=True (PHI-scrubbed)
        API->>AE: Invoke Lead Orchestrator via CircuitBreaker + Timeout
        AE->>DB: Parameterized ISO GQL (depth 1..4) + BigQuery Analytics
        DB-->>AE: Grounded PrimeKG subgraph & pathway metrics
        AE-->>API: Clinical narrative + trajectory + token_metrics
        API->>MA: Pass 2 inspect_output(narrative)
        opt High-Stakes Clinical Action (Off-Label / Trial / High Toxicity)
            API->>HITL: create_action(risk_level=HIGH, ttl=30m)
            HITL-->>API: Pending ConfirmationDialog A2UI Card
        end
        API->>Log: Emit OTel spans + PHI-scrubbed structured logs
        API-->>UI: Declarative A2UI JSON Surface (Zero executable JS/HTML)
        UI-->>Clinician: Render InsightCard + InteractiveGraphExplorer + ConfirmationDialog
    end
```

### 4.3 Data Lifecycle & Compliance Attestation Flow

```mermaid
flowchart LR
    Dataverse["Harvard Dataverse (PrimeKG Raw CSV/TSV)"] --> VM["PrimeKG Staging VM (infra/primekg_staging)"]
    VM --> Landing["GCS Landing Zone Bucket"]
    Landing --> Loader["Triplification & Loader (primekg_loader.py)"]
    Loader --> SpannerDB["Cloud Spanner Graph (PrimeKGGraph, us-east1)"]
    Loader --> BQDB["BigQuery (primekg_analytics_prod, Embeddings + Audit)"]
    SpannerDB --> Worker["GraphAgent Worker (ISO GQL)"]
    BQDB --> Worker
    Worker --> Mapper["compliance_mapper_tool (Spec 16)"]
    Mapper --> Attest["docs/compliance_attestation.json (SHA-256)"]
    Mapper --> Trigger["cloud_logging_trigger (co-scientist-compliance)"]
```

---

## 5. Multi-Agent Layering, Model Selection (Encoder vs. Decoder) & Tooling

### 5.1 Four-Layer Separation (`DOC-03`)
1. **Presentation Layer (A2UI)**: Strictly non-executable JSON validated against `apps/co-scientist/a2ui/catalog.json` (`InsightCard`, `KnowledgeGraphView`, `InteractiveGraphExplorer`, `DrugRepurposingTable`, `ConfirmationDialog`).
2. **Orchestration Layer**: `apps/co-scientist/agent/orchestrator.py`, `router.py`, `hitl.py`, `memory_bank.py`, `model_guardrails.py`, `config.py`, `agent_engine_bridge.py`. Never runs raw SQL/GQL directly.
3. **Reusable Worker Tier**: `packages/graphagent/` — headless ADK agent (`adk/agent.py`), 15-algorithm router (`adk/algorithm_router.py`), parameterized ISO GQL (`tools/gql_tools.py`), BigQuery SQL (`tools/sql_tools.py`), and `RECOVERABLE_ERROR` contracts (`recovery_instruction`).
4. **Knowledge & Storage Layer**: Cloud Spanner Graph (`PrimeKGGraph`) for low-latency transactional multi-hop traversals; BigQuery (`primekg_analytics_prod`) for omics aggregations, dense vector embeddings, and audit analytics.

### 5.2 Encoder vs. Decoder Model Architecture (`MODEL_REGISTRY` in `config.py`)

| Model ID | Architecture | Tier / Role | Context Window | KV Prefix Caching | Governance |
| :--- | :--- | :--- | :---: | :---: | :--- |
| `gemini-4-carbon` | **Decoder** | Lead Orchestrator (complex clinical synthesis, A2UI assembly) | 2M tokens | Enabled (`>=60%` target) | Allow-listed (`ALLOWED_MODELS`) |
| `gemini-4-argon` | **Decoder** | Graph Agent Worker (fast tool routing, GQL/algorithm execution) | 1M tokens | Enabled | Allow-listed (`ALLOWED_MODELS`) |
| `gemini-2.5-pro` / `2.5-flash` | **Decoder** | Deterministic failover fallback models | 1M–2M tokens | Enabled | Allow-listed (`ALLOWED_MODELS`) |
| `text-embedding-005` | **Encoder** | Dense semantic embeddings for BigQuery hybrid vector retrieval | 2,048 tokens | N/A | Allow-listed (`ALLOWED_MODELS`) |

Unapproved or deprecated models (e.g., `gemini-1.0-pro`, `gemini-1.5-pro`) are rejected fail-closed by `validate_model_access()` in `apps/co-scientist/agent/model_guardrails.py`.

---

## 6. Security, Privacy & Regulatory Compliance (`DOC-02` & `Spec 16 / scope-06`)

- **Zero Ambient Authority (ZAA)**: Dedicated least-privilege SAs (`co-scientist-orchestrator-sa`, `co-scientist-ui-sa`) with read-only Spanner/BigQuery roles and Vertex AI invoker permissions. Zero static keys in code; JWT secret resolved from Secret Manager (`jwt-secret-key`).
- **Model Armor Dual-Pass Guardrails**: `ModelArmorGuardrail` (`apps/co-scientist/agent/model_guardrails.py`) blocks prompt injection, jailbreaks, destructive SQL/GQL, and XSS on input (Pass 1) and strips residual scripts/PHI on output (Pass 2).
- **HIPAA Safe Harbor `PIIScrubber`**: `packages/graphagent/observability/pii_scrubber.py` redacts SSNs, MRNs, DOBs, phone numbers, emails, public IPs, and patient names across Cloud Logging, OpenTelemetry spans, and Memory Bank consolidation.
- **Regulatory Compliance Mapping (`scope-06` / `skill-regulatory-compliance-mapping-pci-hipaa`)**: `packages/graphagent/compliance/mapper.py` maps `CTRL-01`..`CTRL-10` directly to **HIPAA 45 CFR Part 164**, **PCI-DSS v4.0** (`OKF-PCI-DSS-4-0-Controls`), and **FedRAMP High** (`OKF-FedRAMP-High-Traceability`), generating `docs/compliance_attestation.json` and emitting scrubbed audit triggers via `cloud_logging_trigger`.
- **Network & Container Hardening**: Cloud Armor WAF (`cancer-co-scientist-armor-prod`, OWASP CRS + 60 RPM), TLS 1.3 via GFE, non-root containers (`USER 10001:10001`), and parameterized VPC/Private Google Access IaC (`apps/co-scientist/iac/network_security.tf`).

---

## 7. Reliability, Resilience, Performance & FinOps

- **Availability & SLOs**: `99.9%` API availability SLO, `< 1500ms` p99 retrieval latency, Cloud Spanner Enterprise (`99.99%` regional SLA), Cloud Run startup/liveness probes (`/health` & `/api/v1/health`), and RTO `< 15 min` / RPO `< 5 min` via managed Spanner backups and GCS versioning.
- **Graceful Degradation**: `CircuitBreaker` + `retry_async_with_backoff` (`packages/graphagent/observability/resilience.py`) with bounded `asyncio.wait_for` timeouts; structured `RECOVERABLE_ERROR` payloads with `recovery_instruction`; deterministic local orchestrator fallback if remote Agent Engine is transiently unreachable.
- **Performance & FinOps**: Cloud Run scale-to-zero (`min_instance_count=0`, `max_instance_count=10`), right-sized containers (`2 vCPU/4Gi` orchestrator, `1 vCPU/512Mi` UI), tiered model selection (`argon` worker vs. `carbon` orchestrator), bounded graph hop depth `[1, 4]`, GCS lifecycle rules (`infra/datalake/main.tf`), and KV prefix context caching (`>= 60%` target).

---

## 8. Architecture Decision Records (ADRs)

| ADR ID | Decision | Alternatives Considered | Trade-offs & Rationale | Status |
| :--- | :--- | :--- | :--- | :--- |
| **ADR-001** | **Cloud Spanner Graph (ISO GQL) + BigQuery Tiered Storage** | Neo4j on GCE; Cloud SQL PostgreSQL with recursive CTEs | Spanner Graph provides horizontally scalable, ACID-compliant ISO GQL without VM ops overhead, while BigQuery handles heavy omics embeddings & analytics. | **Accepted** |
| **ADR-002** | **Declarative A2UI JSON Catalog (`DOC-03`)** | LLM-generated raw HTML/React/JSX rendered in iframe | Eliminates XSS and sandbox escape risks completely; trades minor upfront catalog schema maintenance for deterministic UI security. | **Accepted** |
| **ADR-003** | **Dual Agents on Vertex AI Agent Engine + Cloud Run A2UI Bridge** | Monolithic Cloud Run app only; GKE self-hosted agents | Vertex AI Agent Engine gives native Gemini Enterprise discovery, Memory Bank, and GEA Console evaluations; Cloud Run serves the interactive A2UI web app publicly within Google. | **Accepted** |
| **ADR-004** | **Tiered Gemini 4 Model Routing (`argon` Worker / `carbon` Orchestrator)** | Single flagship model for all calls | Cuts worker tool-call latency and token spend by >40% while preserving flagship reasoning quality for final clinical synthesis. | **Accepted** |
| **ADR-005** | **HIPAA Safe Harbor `PIIScrubber` + HITL Gatekeeper (`Spec 15`)** | Cloud DLP external RPC on every log line only | Sub-millisecond in-process deterministic scrubbing guarantees zero PHI leakage even in offline/fallback paths; HITL prevents autonomous clinical harm. | **Accepted** |
| **ADR-006** | **Explicit Product Owner Public Access Override for `cancer-co-scientist-a2ui`** | Strict IAP-only private ingress blocking external Google testers | Enables frictionless testing by any Googler while mitigating exposure via Cloud Armor WAF, Model Armor fail-closed guardrails, A2UI zero-XSS, and least-privilege ZAA backend SA. | **Accepted (Override)** |
| **ADR-007** | **Automated Regulatory Compliance Mapping (`Spec 16 / scope-06`)** | Manual quarterly compliance spreadsheets | Deterministic SHA-256 `compliance_mapper_tool` + `cloud_logging_trigger` provides continuous, auditable paragraph-level traceability across HIPAA, PCI-DSS 4.0, and FedRAMP High. | **Accepted** |

---

## 9. API & MCP Tool Contract Reference

All HTTP responses include `X-API-Version: v1`. Both `/api/...` and versioned `/api/v1/...` routes are supported for backward compatibility.

| Endpoint | Method | Purpose | Auth / Notes |
| :--- | :---: | :--- | :--- |
| `/health`, `/api/v1/health` | `GET` | Health probe, SLO targets, Model Armor summary | Public |
| `/api/chat` | `POST` | Primary clinical query -> Live Agent Engine -> A2UI Surface | Supports `agent_key` (`lead_orchestrator` / `graph_agent`) |
| `/api/actions/pending` | `GET` | List pending HITL clinical approval tickets | Returns `ConfirmationDialog` items |
| `/api/actions/{id}/approve` | `POST` | Clinician approves high-stakes action | Records immutable audit timestamp |
| `/api/actions/{id}/reject` | `POST` | Clinician rejects high-stakes action | Cancels execution safely |
| `/api/compliance/attestation`, `/api/v1/compliance/attestation` | `GET` | Live Spec 16 regulatory mapping & SHA-256 digest | Optional `?frameworks=HIPAA,PCI-DSS-4.0,FedRAMP-High` |
| `/api/config/runtime`, `/api/v1/config/runtime` | `GET` | Externalized runtime settings & approved `MODEL_REGISTRY` | Non-sensitive config only |
| `/api/gea/schema`, `/api/gea/status` | `GET` | OpenAPI 3.0 tool extension schema & live GEA connection status | Used by GEA / diagnostics |

### Copy-Pasteable Verification Examples

```bash
# 1. Health & SLO Check
curl -s https://cancer-co-scientist-a2ui-tuqfoo33eq-ue.a.run.app/api/v1/health | jq .

# 2. Live Regulatory Compliance Attestation (Spec 16 / scope-06)
curl -s https://cancer-co-scientist-a2ui-tuqfoo33eq-ue.a.run.app/api/v1/compliance/attestation | jq '{scope_id, coverage_ratio, controls_implemented, attestation_sha256}'

# 3. Runtime Model Registry & Feature Flags
curl -s https://cancer-co-scientist-a2ui-tuqfoo33eq-ue.a.run.app/api/v1/config/runtime | jq '{orchestrator_model, graph_agent_model, approved_models, feature_flags}'
```

---

## 10. Operational Runbook, Deployment, Rollback & Handoff

### 10.1 Deployment Commands
1. **Unit & Compliance Verification**:
   ```bash
   .venv/bin/pytest tests/unit/test_auth.py tests/unit/test_compliance_mapper.py tests/unit/test_model_guardrails.py tests/unit/test_resilience.py -v
   ```
2. **Build & Redeploy Cloud Run A2UI Web App** (preserving public access override & live Agent Engine env vars):
   ```bash
   gcloud builds submit --project=cancer-coscientist-graphagents --config=deploy/cloudbuild_a2ui_cloudrun.yaml .
   gcloud run deploy cancer-co-scientist-a2ui \
     --project=cancer-coscientist-graphagents --region=us-east1 \
     --image=us-east1-docker.pkg.dev/cancer-coscientist-graphagents/co-scientist-a2ui/a2ui-web:latest \
     --service-account=co-scientist-ui-sa@cancer-coscientist-graphagents.iam.gserviceaccount.com \
     --no-invoker-iam-check
   ```
3. **Redeploy Dual Gemini Enterprise Agents** (only when updating Vertex AI Reasoning Engine code):
   ```bash
   .venv/bin/python deploy/scripts/deploy_dual_gea_agents.py --project cancer-coscientist-graphagents --region us-east1
   ```
4. **Rollback Procedure**: Route 100% traffic back to the prior healthy Cloud Run revision (`gcloud run services update-traffic cancer-co-scientist-a2ui --to-revisions=<PREV_REV>=100 --region=us-east1`) or pin `LEAD_ORCHESTRATOR_ENGINE_ID` to the prior Reasoning Engine ID.

### 10.2 Troubleshooting & Handoff References
- **GEA Dashboard & Experiment Demo Runbook**: [DEMO_RUNBOOK_GEA_DASHBOARD.md](./DEMO_RUNBOOK_GEA_DASHBOARD.md)
- **GEA Experiments Forensic Scorecard**: [GEA_EXPERIMENTS_FORENSIC_REPORT_AND_SCORECARD.md](./GEA_EXPERIMENTS_FORENSIC_REPORT_AND_SCORECARD.md)
- **Rubric Evidence FAQs (All 6 Domains)**: [FAQs.md](./FAQs.md)
- **Machine-Verifiable Compliance Attestation**: [compliance_attestation.json](./compliance_attestation.json)
- **Detailed GCP Cost Worksheet (Live Inventory)**: [COST_WORKSHEET.md](./COST_WORKSHEET.md)
