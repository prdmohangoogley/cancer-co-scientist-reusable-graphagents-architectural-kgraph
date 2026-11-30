# Detailed GCP Cost Worksheet: Cancer Co-Scientist & Reusable GraphAgents

> **Runtime FinOps Implementation**: Enforced programmatically in [`apps/co-scientist/agent/cost_manager.py`](../apps/co-scientist/agent/cost_manager.py) (`TokenBudgetController`, `SemanticResponseCache`, `EmbeddingBatcher`, `AICostTracker`), [`apps/co-scientist/agent/model_optimizer.py`](../apps/co-scientist/agent/model_optimizer.py) (`ModelSelectionRouter`, `KVPrefixCacheManager`), and exposed live via `GET /api/v1/finops/summary` (verified by [`tests/unit/test_cost_manager.py`](../tests/unit/test_cost_manager.py) & [`tests/unit/test_model_optimizer.py`](../tests/unit/test_model_optimizer.py)).

**Project ID**: `cancer-coscientist-graphagents` (`997471277090`)  
**Inventory Snapshot Date**: `2026-11-30` (Verified directly against live GCP REST APIs)  
**Primary Regions**: `us-east1` (Cloud Run, Vertex AI Agent Engine, Artifact Registry), `us-central1` (Cloud Spanner, BigQuery, GCE Staging VM), `global` (Gemini 4 endpoints, Cloud Armor)  
**Currency**: USD (Google Cloud Public List Pricing, On-Demand, before enterprise discounts / CUDs)

---

## 1. Executive Summary — Monthly Spend Scenarios

| Cost Tier / Operating Profile | Fixed Infrastructure (Monthly) | Variable Usage: Runtime, Tokens & Queries (Monthly) | **Estimated Total (Monthly)** | **Annualized Run-Rate** |
| :--- | :---: | :---: | :---: | :---: |
| **Current Baseline (Idle / Demo, VM Running 24/7)** | **$146.33 – $152.33** | **$2.00 – $10.00** | **$148.33 – $162.33** | **$1,780 – $1,948** |
| **Optimized Baseline (Idle / Demo, Staging VM Stopped)** | **$93.41** | **$2.00 – $10.00** | **$95.41 – $103.41** | **$1,145 – $1,241** |
| **Active Clinical Pilot (~1,000 queries / mo)** | **$93.41** | **$28.00 – $55.00** | **$121.41 – $148.41** | **$1,457 – $1,781** |
| **Production Oncology Team (~10,000 queries / mo)** | **$93.41** | **$210.00 – $380.00** | **$303.41 – $473.41** | **$3,641 – $5,681** |
| **Enterprise Scale (~50,000 queries / mo, 300 PU Spanner)** | **$264.23** | **$920.00 – $1,550.00** | **$1,184.23 – $1,814.23** | **$14,211 – $21,771** |

> **Key Takeaway**: Today's live deployed footprint costs **~$150/month** in fixed infrastructure—91% of which comes from just two resources: **Cloud Spanner Enterprise (`100 PU`, $85.41/mo)** and the **Compute Engine Staging VM (`e2-standard-2`, ~$52.92–$58.92/mo)** currently left `RUNNING` 24/7. Stopping the staging VM when not ingesting PrimeKG immediately cuts fixed costs by **~36%** to **$93.41/month**.

---

## 2. Live Deployed Resource Inventory & Line-Item Cost Breakdown

Every row below reflects a live resource verified in `cancer-coscientist-graphagents` on `2026-11-30`.

### 2.1 Always-On / Fixed Infrastructure (Monthly Baseline)

| Service | Live Resource Name | Region / Zone | Live Configuration / Size | Unit Pricing (GCP List) | Est. Monthly Cost (USD) | Billing Model |
| :--- | :--- | :--- | :--- | :--- | :---: | :--- |
| **Cloud Spanner (Enterprise)** | `primekg-instance-prod` | `regional-us-central1` | `100 PU` (0.1 node), Enterprise Edition, `READY` | `$0.117 / 100 PU-hr` × 730 hrs | **$85.41** | Fixed (24/7) |
| **Cloud Spanner Storage** | `primekg-database` | `us-central1` | `< 1 GB` active graph data (est. `~1–5 GB` at full PrimeKG) | `$0.30 / GB-mo` (Enterprise) | **$0.30 – $1.50** | Storage |
| **Compute Engine (VM)** | `primekg-staging-runner-prod` | `us-central1-a` | `e2-standard-2` (2 vCPU, 8 GB RAM), **`RUNNING`** | `$0.06701 / hr` × 730 hrs | **$48.92** | Fixed while `RUNNING` |
| **Compute Engine (Disk)** | Boot/Data Persistent Disk | `us-central1-a` | `100 GB` Persistent Disk | `$0.04/GB` (`pd-standard`) – `$0.10/GB` (`pd-balanced`) | **$4.00 – $10.00** | Fixed (even if VM stopped) |
| **Cloud Armor (Standard)** | `cancer-co-scientist-armor-prod` | `global` | `1` security policy, `3` rules (OWASP CRS + 60 RPM) | `$5.00/policy` + `3 × $1.00/rule` | **$8.00** | Fixed |
| **Cloud Storage (GCS)** | 4 buckets (`vertex-agent-staging`: `178.72 MB`, `cloudbuild`: `3.53 MB`, `landingzone`: `0 MB`, `okf-datalake`: `0 MB`) | `us-east1`, `us-central1`, `US` | `182.25 MB` total (`157` objects, `STANDARD`) | `$0.020 – $0.026 / GB-mo` | **$0.01** | Storage |
| **Artifact Registry** | `co-scientist-a2ui` (Docker) | `us-east1` | `511.93 MB` (`0.48 GB`) | Free first `0.5 GB/mo`; `$0.10/GB-mo` thereafter | **$0.00** | Free Tier |
| **Secret Manager** | `jwt-secret-key` | `global` | `1` active secret version | Free first `6` active versions/mo (`$0.06/ver` above) | **$0.00** | Free Tier |
| **BigQuery Storage** | `primekg_analytics_prod` (4 tables) | `us-central1` | `0.00 MB` currently stored (`disease_features`, `drug_features`, `memory_embeddings`, `node_embeddings`) | Free first `10 GB/mo`; `$0.02/GB-mo` active | **$0.00** | Free Tier |
| **Subtotal — Fixed Infrastructure (Current)** | | | | | **$146.64 – $153.84** | |
| **Subtotal — Fixed Infrastructure (VM Stopped)** | | | *(Stop `primekg-staging-runner-prod` when idle)* | *Saves `$48.92/mo`* | **$97.72 – $104.92** | |

---

### 2.2 Serverless Compute, AI Runtime & Usage-Based Line Items

| Service | Live Resource Name | Region | Live Configuration | Unit Pricing (GCP List) | Idle / Demo (~50 q/mo) | Pilot (~1,000 q/mo) | Production (~10,000 q/mo) |
| :--- | :--- | :--- | :--- | :--- | :---: | :---: | :---: |
| **Cloud Run (v2)** | `cancer-co-scientist-a2ui` | `us-east1` | `1 vCPU`, `1 GiB RAM`, `cpuIdle: true` (scale-to-zero), `maxConcurrency: 80` | Free tier: `180k vCPU-s`, `360k GiB-s`, `2M req/mo`; then `$0.000024/vCPU-s`, `$0.0000025/GiB-s` | **$0.00** | **$0.00** *(Free Tier)* | **$1.50 – $4.00** |
| **Vertex AI Agent Engine Runtime** | `cancer-co-scientist-lead-orchestrator` (`2344606291650936832`) & `cancer-co-scientist-graph-agent` (`4976960273848991744`) | `us-east1` | 2 ADK Reasoning Engines (managed serverless session runtime) | Pay-per-use active vCPU-hr & GiB-hr during queries/evals | **$0.50 – $2.00** | **$4.00 – $10.00** | **$35.00 – $70.00** |
| **Vertex AI Gemini 4 Tokens (Lead Orchestrator)** | `gemini-4-carbon` | `global` | Est. `~4,000` input tokens (`60%` KV cached) + `~1,000` output tokens / query | Tiered flagship decoder pricing + `>=60%` KV prefix cache discount | **$0.75 – $3.00** | **$15.00 – $28.00** | **$120.00 – $220.00** |
| **Vertex AI Gemini 4 Tokens (Graph Agent Worker)** | `gemini-4-argon` | `global` | Est. `~2,500` input tokens + `~600` output tokens / worker tool call | Lower-cost fast worker decoder tier | **$0.25 – $1.00** | **$5.00 – $10.00** | **$40.00 – $65.00** |
| **Vertex AI Embeddings** | `text-embedding-005` | `us-east1` | Encoder embeddings for Memory Bank & BigQuery hybrid search | `$0.000025 / 1K chars` | **$0.00** | **$0.10** | **$1.00** |
| **BigQuery On-Demand Queries** | `primekg_analytics_prod` | `us-central1` | Analytics & omics aggregations | First `1 TB/mo` free; `$6.25 / TB` thereafter | **$0.00** | **$0.00** | **$0.00 – $6.25** |
| **Cloud Build CI/CD** | `deploy/cloudbuild_a2ui_cloudrun.yaml` | `global` | ~2.5 min per Docker build | First `120 min/day` free (`$0.003/min` overflow) | **$0.00** | **$0.00** | **$0.00** |
| **Cloud Logging & Cloud Trace (OTel)** | `co-scientist-compliance` + GenAI OTel spans | `global` | Structured PII-scrubbed logs + distributed traces | First `50 GiB logs/mo` & `2.5M spans/mo` free | **$0.00** | **$0.00 – $2.00** | **$5.00 – $15.00** |
| **Network Egress** | Public Cloud Run A2UI responses | `us-east1` | JSON A2UI surfaces + static HTML/JS (`~50 KB/req`) | First `1 GB/mo` free; `$0.12/GB` internet egress | **$0.00** | **$0.00** | **$0.50 – $1.50** |
| **Subtotal — Variable / Usage Spend** | | | | | **$1.50 – $6.00** | **$24.10 – $50.10** | **$203.00 – $382.75** |

---

## 3. Unit Economics (Cost per Clinical Query)

| Metric | Pilot (1,000 q/mo, VM Stopped) | Production (10,000 q/mo, VM Stopped) | Enterprise (50,000 q/mo, 300 PU Spanner) |
| :--- | :---: | :---: | :---: |
| **Variable Cost per Query** *(Tokens + Agent Engine + Cloud Run)* | `$0.024 – $0.050` | `$0.020 – $0.038` | `$0.018 – $0.031` |
| **Amortized Fixed Cost per Query** *(Spanner + Cloud Armor + Storage)* | `$0.098` | `$0.010` | `$0.005` |
| **All-In Cost per Clinical Query** | **`$0.12 – $0.15`** | **`$0.03 – $0.05`** | **`$0.02 – $0.04`** |

---

## 4. How Prompt Caching (KV Prefix Context Caching) Saves Costs

Both deployed Gemini 4 models (`gemini-4-carbon` Lead Orchestrator and `gemini-4-argon` Graph Agent Worker) have `supports_kv_prefix_cache: true` configured in [`apps/co-scientist/agent/config.py`](../apps/co-scientist/agent/config.py) with an operational SLA target of **`>= 60%` cached input tokens** (`kv_cache_hit_target_pct = 60.0`) and continuous `llm.tokens.cached` telemetry ([`specs/README.md`](../specs/README.md)).

### 4.1 What Gets Cached in the Static Prompt Prefix
To maximize cache hit rates across multi-turn clinical sessions, prompts are structured with an immutable **static prefix** followed by dynamic turn content:
1. **System Role & Clinical Guardrails** (~650 tokens): Precision oncology reasoning instructions, HITL trigger criteria, and HIPAA/Model Armor rules.
2. **A2UI Declarative Component Catalog** (`apps/co-scientist/a2ui/catalog.json`, ~900 tokens): Strict JSON schemas for `InsightCard`, `KnowledgeGraphView`, `InteractiveGraphExplorer`, `DrugRepurposingTable`, and `ConfirmationDialog`.
3. **PrimeKG Ontology & 15-Algorithm Tool Definitions** (~850–1,250 tokens): Parameterized ISO GQL/SQL tool docstrings and `RECOVERABLE_ERROR` contracts.
4. **Total Reusable Prefix**: **~2,400–2,800 tokens/turn** (~60–70% of the ~4,000 input tokens per Lead Orchestrator turn).

### 4.2 Quantified Monthly & Annual Savings (Uncached vs. Prompt Caching + Tiered Routing)

Vertex AI Context / KV Prefix Caching discounts cached input tokens by **75%** (i.e., `0.25×` base input price). At our **60% cache hit SLA**, effective input-token cost drops by **45%** (`60% × 75%`). Combined with **Tiered Model Routing** (offloading worker tool calls from `gemini-4-carbon` to `gemini-4-argon`), total LLM token spend drops by **~48–55%**:

| Monthly Query Volume | Uncached Flagship Only (0% Cache, All `gemini-4-carbon`) | With Tiered Routing Only (`argon` + `carbon`, 0% Cache) | **With Prompt Caching (60% Hit) + Tiered Routing (Deployed)** | **Prompt Caching Savings / Mo** | **Total Combined Savings / Yr** |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Pilot (1,000 q/mo)** | `$42 – $76` | `$31 – $56` | **`$20 – $38`** | **`$11 – $18 / mo` (~35%)** | **`$264 – $456 / yr`** |
| **Production (10,000 q/mo)** | `$360 – $650` | `$255 – $440` | **`$160 – $285`** | **`$95 – $155 / mo` (~36%)** | **`$2,400 – $4,380 / yr`** |
| **Enterprise (50,000 q/mo)** | `$1,800 – $3,250` | `$1,275 – $2,200` | **`$800 – $1,425`** | **`$475 – $775 / mo` (~36%)** | **`$12,000 – $21,900 / yr`** |

### 4.3 Latency & Guardrail Benefits of Prompt Caching
- **30–50% Faster Time-to-First-Token (TTFT)**: Reusing precomputed KV attention tensors for the ~2.4k-token static prefix eliminates redundant prefill compute on every turn, helping maintain our `< 1,500 ms` p99 retrieval & synthesis SLA.
- **Bounded Context Growth**: `RuntimeSettings.max_context_token_budget = 32,000` and bounded ISO GQL depth (`[1, 4]`) prevent unbounded prompt inflation that would otherwise erode cache efficiency.

---

## 5. Actionable FinOps Cost Optimizations (Ranked by Impact)

1. **Stop `primekg-staging-runner-prod` (`e2-standard-2`) When Idle — Saves `$48.92 / month` (~33% of current bill)**
   - The VM in `us-central1-a` is currently `RUNNING` 24/7 even though PrimeKG staging is complete. Stop it (or attach a Cloud Scheduler / Instance Schedule) and only start it for periodic PrimeKG refreshes.
2. **Enforce Artifact Registry Cleanup Policy on `co-scientist-a2ui` — Prevents Storage Creep**
   - Currently at `511.93 MB` (right at the `500 MB` free-tier boundary). Add a cleanup policy retaining the 3 most recent Docker image tags (`spec16-*`, `latest`) to stay at `$0.00/mo`.
3. **Maintain Tiered Model Routing & KV Prefix Caching (`config.py`) — Saves 40–60% on Token Spend**
   - Keep `gemini-4-argon` for Graph Agent worker tool calls and reserve `gemini-4-carbon` for Lead Orchestrator synthesis; enforce `max_graph_depth <= 4` and `max_context_token_budget = 32,000`.
4. **Configure Cloud Billing Budget & Pub/Sub Alerts**
   - Set a project budget on `cancer-coscientist-graphagents` (e.g., `$200/mo` for pilot, `$600/mo` for production) with alerts at `50%`, `80%`, and `100%` routed to Cloud Monitoring / Pub/Sub.
5. **Cloud Spanner CUDs (Production Only)**
   - Once production traffic stabilizes above `100–300 PU`, apply a 1-year (`20%` off) or 3-year (`42%` off) Committed Use Discount on Spanner Enterprise compute.
6. **GCS Autoclass & BigQuery Partitioning**
   - Enable GCS Autoclass on `graphagents-okf-datalake-*` and `primekg-data-landingzone-*` before ingesting multi-GB omics dumps, and leverage BigQuery's automatic 90-day 50% long-term storage discount for historical audit logs.

---

## 6. Assumptions & Pricing Notes
- **Pricing Basis**: Public Google Cloud on-demand list rates (`us-central1` / `us-east1`). Internal Google Cloud billing accounts or enterprise agreements may reflect lower effective rates.
- **Gemini 4 Token Estimates**: Modeled using tiered flagship (`gemini-4-carbon`) vs. lightweight (`gemini-4-argon`) pricing with an average `60%` KV prefix context cache hit rate (`RuntimeSettings.kv_cache_hit_target_pct`). Actual token spend scales linearly with prompt length, multi-turn Memory Bank context, and GEA evaluation suite frequency.
- **Cloud Armor**: Currently provisioned as a standalone security policy (`cancer-co-scientist-armor-prod`, 3 rules = `$8/mo`). Request-based charges (`$0.75 / 1M requests`) apply only when attached to an External Application Load Balancer backend.
