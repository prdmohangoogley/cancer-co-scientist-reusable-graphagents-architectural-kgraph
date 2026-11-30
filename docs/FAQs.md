# Engineering Rubric Implementation FAQs

This document provides direct, evidence-backed answers demonstrating how **Cancer Co-Scientist & Reusable GraphAgents** (`cancer-coscientist-graphagents`) implements every domain across all six engineering rubrics, including **Spec 16 (`scope-06` / `skill-regulatory-compliance-mapping-pci-hipaa`)** and the explicit product owner public access override for the Cloud Run A2UI web app.

---

## 1. AI/ML Engineering Rubric FAQs

### Q1.1: How is the multi-agent architecture structured around Critical User Journeys (CUJs)?
We implement a strict 4-layer Hierarchical Multi-Agent Mesh (`DOC-03`):
- **Presentation (A2UI)**: Non-executable JSON schemas in [catalog.json](../apps/co-scientist/a2ui/catalog.json) rendered by [a2ui-renderer.js](../apps/co-scientist/ui/src/a2ui-renderer.js).
- **Orchestration**: [orchestrator.py](../apps/co-scientist/agent/orchestrator.py), [router.py](../apps/co-scientist/agent/router.py), and live Vertex AI Agent Engine `cancer-co-scientist-lead-orchestrator` (`reasoningEngines/2344606291650936832`).
- **Reusable Worker Tier**: Headless ADK workers in [packages/graphagent/adk/agent.py](../packages/graphagent/adk/agent.py) + live `cancer-co-scientist-graph-agent` (`reasoningEngines/4976960273848991744`) with 15-algorithm routing ([algorithm_router.py](../packages/graphagent/adk/algorithm_router.py)).
- **Knowledge & Memory**: Cloud Spanner Graph (`PrimeKGGraph`), BigQuery (`primekg_analytics_prod`), and Vertex AI Memory Bank ([memory_bank.py](../apps/co-scientist/agent/memory_bank.py)).

### Q1.2: How do you ground responses and prevent hallucinations in biomedical queries?
Every clinical answer is grounded in parameterized ISO GQL traversals over **PrimeKG** in Cloud Spanner Graph ([gql_tools.py](../packages/graphagent/tools/gql_tools.py)) and BigQuery omics analytics ([sql_tools.py](../packages/graphagent/tools/sql_tools.py)). When an entity is missing or parameters are out of bounds, tools never fabricate mock biology—they return structured `RECOVERABLE_ERROR` payloads with actionable `recovery_instruction` guidance (verified by [test_tool_recovery.py](../tests/unit/test_tool_recovery.py)).

### Q1.3: How do you handle model selection, encoder vs. decoder roles, and structured JSON output?
Our centralized `MODEL_REGISTRY` in [config.py](../apps/co-scientist/agent/config.py) separates **decoder** LLMs (`gemini-4-carbon` for Lead Orchestrator clinical synthesis, `gemini-4-argon` for low-latency Graph Agent tool execution, `gemini-2.5-pro/flash` fallbacks) from **encoder** embedding models (`text-embedding-005` for BigQuery dense vector retrieval). All UI surfaces, HITL actions, and compliance attestations are validated against strict Pydantic v2 schemas and `catalog.json`.

### Q1.4: How do you evaluate agent quality beyond LLM-as-a-Judge?
We combine deterministic IR metrics (`Precision@10 >= 0.88`, `Recall@10 >= 0.80`, `mAP >= 0.82`) in [golden_cases.py](../packages/graphagent/evals/golden_cases.py) and [benchmark_live_suite.py](../packages/graphagent/evals/benchmark_live_suite.py), deterministic algorithm-choice accuracy (`>= 0.95`) in [test_algorithm_routing_eval.py](../packages/graphagent/evals/test_algorithm_routing_eval.py), worker/orchestrator trajectory suites ([trajectory_eval_suite.py](../packages/graphagent/evals/trajectory_eval_suite.py), [orchestrator_trajectory_eval_suite.py](../apps/co-scientist/evals/orchestrator_trajectory_eval_suite.py)), and live GEA Console experiments ([setup_gea_experiments.py](../setup_gea_experiments.py)).

### Q1.5: How are vertical oncology KPIs translated into measurable AI/ML SLOs?
In [architecture.md §1.2](./architecture.md), clinical tumor-board turnaround maps to `< 1500ms` p99 retrieval latency, evidence trust maps to `Precision@10 >= 0.88`, inference economics map to `>= 60%` KV prefix cache hit rate, and clinical safety maps to `100%` HIPAA Safe Harbor PHI scrubbing and HITL gating for high-stakes interventions.

---

## 2. Security, Privacy & Compliance Rubric FAQs

### Q2.1: How do you enforce Zero Ambient Authority (ZAA) and Secret Management?
Dedicated least-privilege Service Accounts (`co-scientist-orchestrator-sa`, `co-scientist-ui-sa` in [cloud_run.tf](../apps/co-scientist/iac/cloud_run.tf)) grant only scoped `spanner.databaseReader`, `bigquery.dataViewer`, and `aiplatform.user` permissions. Hardcoded secrets were eliminated in [auth.py](../apps/co-scientist/agent/auth.py): JWT signing keys resolve from Google Cloud Secret Manager (`jwt-secret-key`, provisioned in [secrets.tf](../apps/co-scientist/iac/secrets.tf)) with ephemeral 256-bit `secrets.token_urlsafe(32)` entropy in isolated local tests.

### Q2.2: Why is the Cloud Run A2UI web app publicly accessible, and what compensating controls protect it?
By **explicit product owner override**, `cancer-co-scientist-a2ui` (`https://cancer-co-scientist-a2ui-tuqfoo33eq-ue.a.run.app`) remains publicly accessible within Google (`INGRESS_TRAFFIC_ALL`, `invoker_iam_disabled=true`) so Googlers can query the live agents via the interactive A2UI web app in addition to Gemini Enterprise. Five layered compensating controls protect this surface:
1. **A2UI Zero-XSS Rendering** ([catalog.json](../apps/co-scientist/a2ui/catalog.json)) — zero raw HTML/JS execution from LLM output.
2. **Model Armor Dual-Pass Guardrails** ([model_guardrails.py](../apps/co-scientist/agent/model_guardrails.py)) — fail-closed prompt-injection, jailbreak, and XSS blocking + strict `ALLOWED_MODELS` allow-list.
3. **Cloud Armor WAF** (`cancer-co-scientist-armor-prod` in [cloud_run.tf](../apps/co-scientist/iac/cloud_run.tf)) — OWASP CRS (SQLi, XSS, scanner detection) + 60 RPM per-IP rate limiting + TLS 1.3.
4. **HIPAA Safe Harbor `PIIScrubber`** ([pii_scrubber.py](../packages/graphagent/observability/pii_scrubber.py)) — redacts MRNs, SSNs, DOBs, phone numbers, emails, IPs, and patient names across logs, traces, and Memory Bank.
5. **HITL Clinical Gatekeeper** ([hitl.py](../apps/co-scientist/agent/hitl.py)) — pauses high-stakes clinical recommendations for explicit clinician approval.

### Q2.3: How is Regulatory Compliance Mapping (`scope-06` / PCI-DSS 4.0, HIPAA, FedRAMP High) implemented?
Specified in [Spec 16](../specs/16-regulatory-compliance-mapping-pci-hipaa-spec.md) and implemented in [packages/graphagent/compliance/mapper.py](../packages/graphagent/compliance/mapper.py):
- `compliance_mapper_tool` maps all 10 technical controls (`CTRL-01`..`CTRL-10`) directly to **HIPAA (45 CFR Part 164)**, **PCI-DSS v4.0** (`OKF-PCI-DSS-4-0-Controls`), and **FedRAMP High** (`OKF-FedRAMP-High-Traceability`), emitting a deterministic SHA-256 attestation artifact at [docs/compliance_attestation.json](./compliance_attestation.json) and live via `GET /api/v1/compliance/attestation`.
- `cloud_logging_trigger` emits PII-scrubbed structured compliance events to `co-scientist-compliance` in Cloud Logging.
- Verified by [tests/unit/test_compliance_mapper.py](../tests/unit/test_compliance_mapper.py).

### Q2.4: How are network segmentation and container sandboxing handled?
All containers run non-root (`USER 10001:10001` in [apps/co-scientist/Dockerfile](../apps/co-scientist/Dockerfile) and [apps/co-scientist/ui/Dockerfile](../apps/co-scientist/ui/Dockerfile)). Segmented VPC networking, Private Google Access, VPC Flow Logs, and restricted Google APIs egress rules are codified in [apps/co-scientist/iac/network_security.tf](../apps/co-scientist/iac/network_security.tf) (parameterized via `var.enable_vpc_perimeter`).

---

## 3. Reliability & Resilience Rubric FAQs

### Q3.1: How do you ensure high availability and SLO alignment?
- **Managed Serverless Runtimes**: Dual agents run on Google-managed Vertex AI Agent Engine (`us-east1`); Cloud Run v2 enforces startup/liveness HTTP probes on `/health` and `/api/v1/health` with explicit SLO telemetry (`99.9%` availability, `1500ms` p99 latency).
- **Distributed Storage**: Cloud Spanner Enterprise (`primekg-instance-prod`) and BigQuery (`primekg_analytics_prod`) eliminate single-node database bottlenecks.

### Q3.2: What observability and AI-specific KPI monitoring is in place?
[packages/graphagent/observability/telemetry.py](../packages/graphagent/observability/telemetry.py) exports OpenTelemetry distributed traces (`X-Cloud-Trace-Context`) to Cloud Trace and structured logs to Cloud Logging (all scrubbed via `PIIScrubber`). Online monitors ([setup_online_monitors.py](../packages/graphagent/evals/setup_online_monitors.py), [monitor_graph_agents.py](../packages/graphagent/evals/monitor_graph_agents.py), [monitor_a2ui.py](../packages/graphagent/evals/monitor_a2ui.py), [monitor_visualization.py](../packages/graphagent/evals/monitor_visualization.py)) continuously track latency, token usage, and retrieval quality.

### Q3.3: How does the system degrade gracefully during downstream outages or timeouts?
[packages/graphagent/observability/resilience.py](../packages/graphagent/observability/resilience.py) provides a `CircuitBreaker` (`CLOSED -> OPEN -> HALF_OPEN`) and `retry_async_with_backoff` with strict `asyncio.wait_for` timeouts (verified by [test_resilience.py](../tests/unit/test_resilience.py)). If a remote Agent Engine call times out, the orchestrator degrades cleanly without crashing the UI, and graph tools return `RECOVERABLE_ERROR` contracts guiding LLM retries.

---

## 4. Performance & Cost Optimization Rubric FAQs

### Q4.1: How do you optimize compute scalability and eliminate idle resource waste?
Cloud Run scales to zero (`min_instance_count = 0`, `max_instance_count = 10` in [cloud_run.tf](../apps/co-scientist/iac/cloud_run.tf)) with right-sized limits (`2 vCPU / 4Gi` orchestrator, `1 vCPU / 512Mi` UI). Vertex AI Agent Engine scales serverless compute automatically, and GCS buckets in [infra/datalake/main.tf](../infra/datalake/main.tf) enforce storage lifecycle policies.

### Q4.2: How do you manage AI token costs and inference latency?
1. **Tiered Model Routing**: Fast, lower-cost `gemini-4-argon` executes Graph Agent tool calls while `gemini-4-carbon` handles final Lead Orchestrator clinical synthesis.
2. **Bounded Traversals, Prompt Caching & Context Budgets**: ISO GQL depth is strictly capped at `[1, 4]` hops, and `RuntimeSettings` ([config.py](../apps/co-scientist/agent/config.py)) tracks `max_context_token_budget` (`32,000`) and a `>= 60%` KV prefix context cache hit target—cutting input token spend by ~45% (see quantified before/after savings in [COST_WORKSHEET.md §4](./COST_WORKSHEET.md#4-how-prompt-caching-kv-prefix-context-caching-saves-costs)).

---

## 5. Operational Excellence Rubric FAQs

### Q5.1: How are CI/CD, IaC, and repeatable rollbacks implemented?
- **Cloud Build Pipelines**: [deploy/cloudbuild_a2ui_cloudrun.yaml](../deploy/cloudbuild_a2ui_cloudrun.yaml) and [deploy/cloudbuild_deploy.yaml](../deploy/cloudbuild_deploy.yaml) build immutable Artifact Registry images.
- **Terraform IaC**: All GCP resources are codified across [apps/co-scientist/iac/](../apps/co-scientist/iac/), [packages/graphagent/iac/](../packages/graphagent/iac/), [infra/datalake/](../infra/datalake/), and [infra/primekg_staging/](../infra/primekg_staging/) with `var.environment` parity (`dev`/`staging`/`prod`) and pinned `uv.lock` dependencies.
- **Rollback**: Cloud Run revision traffic splitting (`--to-revisions`) and immutable Reasoning Engine IDs in [deployment_metadata.json](../deployment_metadata.json) allow instant rollback without data loss.

### Q5.2: How is AI lifecycle management and test automation handled?
- **Versioning & Experiments**: Deployed agent versions and Agent Registry UIDs are tracked in [deployment_metadata.json](../deployment_metadata.json), model versions live in `MODEL_REGISTRY` ([config.py](../apps/co-scientist/agent/config.py)), and categorized GEA experiments run via [setup_gea_experiments.py](../setup_gea_experiments.py) (documented in [GEA_EXPERIMENTS_FORENSIC_REPORT_AND_SCORECARD.md](./GEA_EXPERIMENTS_FORENSIC_REPORT_AND_SCORECARD.md)).
- **Automated Testing**: 98+ unit tests across `tests/unit/` cover auth, compliance mapping, Model Armor guardrails, circuit breakers, PII scrubbing, HITL, ISO GQL/SQL tools, 15 graph algorithms, router, memory bank, and observability.

---

## 6. Designing for Change Rubric FAQs

### Q6.1: How can models, feature flags, or timeouts be changed without modifying code?
All runtime knobs—`ORCHESTRATOR_MODEL`, `GRAPH_AGENT_MODEL`, `EMBEDDING_MODEL`, `AB_CANARY_TRAFFIC_PCT`, `LIVE_AGENT_ENGINE_ENABLED`, `ENABLE_MEMORY_BANK`, `ENABLE_MODEL_ARMOR`, `PUBLIC_ACCESS_OVERRIDE`, `AGENT_CALL_TIMEOUT_SEC`, and circuit-breaker thresholds—are externalized in `RuntimeSettings` ([apps/co-scientist/agent/config.py](../apps/co-scientist/agent/config.py)) and inspectable live at `GET /api/v1/config/runtime`.

### Q6.2: How do API versioning, modularity, and extensibility support future evolution?
- **Loose Coupling**: `packages/graphagent/` is a standalone, UI-agnostic Python package usable by any downstream ADK/A2A agent.
- **API Versioning**: Every FastAPI response emits `X-API-Version: v1`, and versioned `/api/v1/*` routes coexist with `/api/*` aliases for backward-compatible schema evolution.
- **Plugin Extensibility**: New graph algorithms plug into `algorithm_router.py`, new UI cards register declaratively in `catalog.json`, new compliance frameworks plug into `packages/graphagent/compliance/mapper.py`, and architectural guidelines evolve dynamically via `mcp_client.py` and `.agents/skills/`.
