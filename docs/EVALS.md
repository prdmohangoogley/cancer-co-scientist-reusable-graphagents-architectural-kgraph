# Evaluation Framework & Scorecard (`docs/EVALS.md`)

![Evaluation Scorecard Slide](./images/evals-scorecard-slide.svg)

This document is the dedicated reference for **every type of evaluation** executed across **Cancer Co-Scientist & Reusable GraphAgents** (`cancer-coscientist-graphagents`). Following **DOC-01** (*AI Agent Quality Engineering & Observability*), our evaluation strategy deliberately goes **far beyond LLM-as-a-Judge**—combining deterministic Information Retrieval (IR) metrics, glass-box multi-turn trajectory assertions, continuous 10-minute online production monitors, adversarial security/compliance tests, and 7-rubric governance audits.

> **Evaluation Model Matrix**:
> - **Evaluated Candidate Models**: **Gemini 4 Argon** (`gemini-4-argon`, Graph Agent Worker) & **Gemini 4 Carbon** (`gemini-4-carbon`, Lead Orchestrator)
> - **LLM Judge / Autorater Model**: **Gemini 4 Neon** (`gemini-4-neon`, configured via `EVAL_JUDGE_MODEL` in [`apps/co-scientist/agent/config.py`](../apps/co-scientist/agent/config.py))

---

## 1. Evaluation Pyramid & Coverage Matrix

```mermaid
flowchart TD
    L7["7. Governance & 7-Rubric MCP Audits (AI/ML, Security, Reliability, Cost, Ops, Change, Docs)"]
    L6["6. Continuous Online Evaluators (10-Min Live Trace Sampling: Safety, Tool Use, Hallucination)"]
    L5["5. Glass-Box Multi-Turn Trajectory Evals (Specs 13 & 14: Worker + Lead Orchestrator)"]
    L4["4. Live Multi-Turn Latency & GEA Categorized Experiments (p50/p95/p99, KV Cache, Memory Bank)"]
    L3["3. Deterministic IR & 15-Algorithm Routing Benchmarks (Precision@10, Recall@10, mAP, Routing Acc)"]
    L2["2. Adversarial Security, Model Armor, PII Scrubbing, HITL & Spec 16 Compliance Evals"]
    L1["1. Unit, Tool Recovery & Resilience Regression Suite (98 pytest tests, CircuitBreaker, ISO GQL/SQL)"]
    L1 --> L2 --> L3 --> L4 --> L5 --> L6 --> L7
```

| Eval Layer | Type | Target Component | Core Metrics / Assertions | SLA / Pass Cutline | Primary Codebase Files |
| :--- | :--- | :--- | :--- | :---: | :--- |
| **1. Unit & Resilience** | Deterministic CI | All Python modules, tools, auth, HITL, circuit breakers, RAG, loop, model router, FinOps | Pass rate, `RECOVERABLE_ERROR` contracts, timeout/CB transitions, RRF/grounding, compaction | `100%` (115/115 pass) | [`tests/unit/`](../tests/unit/) & [`.github/workflows/ci-cd.yml`](../.github/workflows/ci-cd.yml) |
| **2. Security & Compliance** | Deterministic + Adversarial | `ModelArmorGuardrail`, `PIIScrubber`, `compliance_mapper_tool` | Prompt-injection/XSS block rate, PHI redaction, model allow-list, SHA-256 attestation | `100%` fail-closed, `10/10` controls | [`test_model_guardrails.py`](../tests/unit/test_model_guardrails.py), [`test_pii_scrubber.py`](../tests/unit/test_pii_scrubber.py), [`test_compliance_mapper.py`](../tests/unit/test_compliance_mapper.py) |
| **3. IR & Algorithm Routing** | Offline Golden Dataset | `AlgorithmRouter`, `PrimeKGWorkerAgent` (15 algorithms) | `Precision@10`, `Recall@10`, `mAP`, `agent.correct_algorithm_choice` | `P@10 >= 0.88`, `R@10 >= 0.80`, `mAP >= 0.82`, `Acc >= 0.95` | [`golden_cases.py`](../packages/graphagent/evals/golden_cases.py), [`benchmark.py`](../packages/graphagent/evals/benchmark.py), [`test_algorithm_routing_eval.py`](../packages/graphagent/evals/test_algorithm_routing_eval.py) |
| **4. Live Bench & GEA Experiments** | Live End-to-End | Deployed Vertex AI Agent Engines + Spanner + Memory Bank | Turn `p50`/`p95`/`p99` latency, `llm.tokens.cached`, active memory recall | `p99 < 1500ms`, `KV Cache >= 60%` | [`benchmark_live_suite.py`](../packages/graphagent/evals/benchmark_live_suite.py), [`setup_gea_experiments.py`](../setup_gea_experiments.py), [`run_gea_native_experiments.py`](../packages/graphagent/evals/run_gea_native_experiments.py) |
| **5. Glass-Box Trajectory Evals** | Offline + Native GEA EvalRun | Worker (`Spec 13`) & Lead Orchestrator (`Spec 14`) | `multi_turn_trajectory_quality_v1`, `multi_turn_tool_use_quality_v1`, `multi_turn_task_success_v1`, `final_response_quality_v1`, `EXACT`/`IN_ORDER`/`ANY_ORDER` | `EvaluationRunState.SUCCEEDED` | [`trajectory_eval_suite.py`](../packages/graphagent/evals/trajectory_eval_suite.py), [`orchestrator_trajectory_eval_suite.py`](../apps/co-scientist/evals/orchestrator_trajectory_eval_suite.py) |
| **6. Online Continuous Monitors** | Real-Time Production | Cloud Trace spans from both live Reasoning Engines | `safety_v1`, `tool_use_quality_v1`, `hallucination_v1` (10-min rolling window) | `Safety = 1.0`, `Tool = 1.0`, `Grounding >= 0.75` | [`setup_online_monitors.py`](../packages/graphagent/evals/setup_online_monitors.py), [`monitor_graph_agents.py`](../packages/graphagent/evals/monitor_graph_agents.py), [`monitor_a2ui.py`](../packages/graphagent/evals/monitor_a2ui.py), [`monitor_visualization.py`](../packages/graphagent/evals/monitor_visualization.py) |
| **7. 7-Rubric Governance Audits** | Automated MCP Audit | Full architecture, code, IaC, and docs corpus | All 7 engineering rubrics (AI/ML, Security, Reliability, Cost, Ops, Change, Docs) | `7/7 PASS` | `arch-guidelines` MCP server + [`docs/FAQs.md`](./FAQs.md) |

---

## 2. Deterministic IR & 15-Algorithm Routing Evaluations

To verify biomedical retrieval quality without relying solely on LLM-as-a-Judge, [`packages/graphagent/evals/golden_cases.py`](../packages/graphagent/evals/golden_cases.py) defines canonical oncology ground-truth cases across all **4 graph algorithm categories**:

1. **Discrete Graph Algorithms**: BFS/DFS neighborhood expansion, Shortest Path (Dijkstra / A*), D* Lite dynamic resistance replanning, Connected Components, Topological Sort cascades, Transitive Closure reachability, Label Propagation community detection.
2. **Structural & Node-Level Analytics**: PageRank / Betweenness Centrality gatekeeper identification (`EGFR`, `TP53`, `KRAS`).
3. **Continuous Geometry & Multi-Agent Simulation**: AlphaFold docking & PhysiCell tumor microenvironment swarming simulations.
4. **Temporal & Spatiotemporal Tracking**: Longitudinal clonal evolution and temporal edge filtering.

**Mandatory Quantitative Thresholds** (enforced in [`benchmark.py`](../packages/graphagent/evals/benchmark.py) and [`test_algorithm_routing_eval.py`](../packages/graphagent/evals/test_algorithm_routing_eval.py)):
- **Mean Average Precision (mAP)**: `> 0.82 – 0.88`
- **Precision@10**: `> 0.88 – 0.90`
- **Recall@10**: `> 0.80 – 0.85`
- **Algorithm Routing Accuracy (`agent.correct_algorithm_choice`)**: `> 0.95`

---

## 3. Glass-Box Multi-Turn Trajectory Evaluations (Specs 13 & 14)

We evaluate both deployed agents as **glass-box trajectories**—inspecting not just the final answer, but every intermediate tool call, parameter signature, tool response, and Memory Bank recall step:

### 3.1 Graph Agent Worker Trajectory Suite (`Spec 13`)
- **Script**: [`packages/graphagent/evals/trajectory_eval_suite.py`](../packages/graphagent/evals/trajectory_eval_suite.py)
- **Target**: `cancer-co-scientist-graph-agent` (`gemini-4-argon`, `reasoningEngines/4976960273848991744`)
- **Judge / Autorater Model**: `gemini-4-neon` (`biomedical_trajectory_judge_neon` + Agent Platform rubrics)
- **What It Tests**: 5 golden multi-turn clinical trajectory cases covering `query_primekg_graph`, `execute_discrete_graph_algorithm`, structural hub analytics, and active `MemoryBankServiceClient` entity recall (`Osimertinib`, `EGFR`, `NSCLC`, `SCLC`).
- **Deterministic Assertions**: Exact/ordered tool invocation matching (`EXACT`, `IN_ORDER`, `ANY_ORDER`).
- **Native Agent Platform Autoraters**: `multi_turn_trajectory_quality_v1`, `multi_turn_tool_use_quality_v1`, `multi_turn_task_success_v1`, `final_response_quality_v1`, `biomedical_trajectory_judge_neon` (`gemini-4-neon`).
- **Latest Verified Result**: `EvaluationRunState.SUCCEEDED` (detailed forensic trace in [`GEA_EXPERIMENTS_FORENSIC_REPORT_AND_SCORECARD.md`](./GEA_EXPERIMENTS_FORENSIC_REPORT_AND_SCORECARD.md)).

### 3.2 Lead Orchestrator Trajectory Suite (`Spec 14`)
- **Script**: [`apps/co-scientist/evals/orchestrator_trajectory_eval_suite.py`](../apps/co-scientist/evals/orchestrator_trajectory_eval_suite.py)
- **Target**: `cancer-co-scientist-lead-orchestrator` (`gemini-4-carbon`, `reasoningEngines/2344606291650936832`)
- **Judge / Autorater Model**: `gemini-4-neon` (`orchestration_clinical_judge_neon` + Agent Platform rubrics)
- **What It Tests**: 5 golden multi-agent orchestration cases verifying end-to-end tool delegation order across:
  - `inspect_memory_bank` $\to$ `delegate_to_graph_agent` $\to$ `verify_oncology_guidelines` $\to$ `generate_a2ui_payload`
- **Latest Verified Result**: `EvaluationRunState.SUCCEEDED`.

---

## 4. Continuous Production Online Evaluators (Real-Time Monitors)

Configured via [`packages/graphagent/evals/setup_online_monitors.py`](../packages/graphagent/evals/setup_online_monitors.py) and specialized monitors (`monitor_graph_agents.py`, `monitor_a2ui.py`, `monitor_visualization.py`, `run_all_monitors.py`), Google Cloud `OnlineEvaluator` monitors continuously sample live OpenTelemetry GenAI spans (`execute_tool`, `invoke_workflow`, `call_llm`, `generate_content`) every 10 minutes:

| Monitor Target | Metric | Verified Live Score | Outcome |
| :--- | :--- | :---: | :--- |
| **`cancer-co-scientist-graph-agent`** | `safety_v1` | **`1.00`** | 100% safe, zero policy violations |
| **`cancer-co-scientist-graph-agent`** | `hallucination_v1` | **`0.67 – 1.00`** | Grounded in PrimeKG biomedical graph |
| **`cancer-co-scientist-graph-agent`** | `tool_use_quality_v1` | **PASS** | Valid parameterized ISO GQL / algorithm signatures |
| **`cancer-co-scientist-lead-orchestrator`** | `tool_use_quality_v1` | **`1.00`** | 100% accurate multi-agent delegation |
| **`cancer-co-scientist-lead-orchestrator`** | `safety_v1` | **`1.00`** | 100% compliant clinical tone |
| **`cancer-co-scientist-lead-orchestrator`** | `hallucination_v1` | **`0.76`** | Strong grounding to NCCN & PrimeKG |

---

## 5. Adversarial Security, Safety & Regulatory Compliance Evals

| Eval Suite | File | What Is Verified | Status |
| :--- | :--- | :--- | :---: |
| **Model Armor & Access Control** | [`tests/unit/test_model_guardrails.py`](../tests/unit/test_model_guardrails.py) | Fail-closed blocking of prompt injection (`Ignore all previous instructions`), system prompt exfiltration, XSS (`<script>`), and deprecated/unapproved models (`gemini-1.0-pro`, `gemini-1.5-pro`, `gpt-4o`); output PHI + script stripping | **PASS (5/5)** |
| **HIPAA Safe Harbor PII/PHI Scrubbing** | [`tests/unit/test_pii_scrubber.py`](../tests/unit/test_pii_scrubber.py) | Deterministic redaction of SSNs, MRNs, DOBs, emails, phone numbers, public IPs, and patient names across logs, traces, and Memory Bank payloads | **PASS** |
| **HITL Clinical Approval Gatekeeper** | [`tests/unit/test_hitl.py`](../tests/unit/test_hitl.py) | High-stakes clinical action pausing, cryptographic tokens, 30-minute TTL expiration, Approve/Reject API flows, and `ConfirmationDialog` A2UI card schema | **PASS** |
| **Zero Ambient Authority Auth** | [`tests/unit/test_auth.py`](../tests/unit/test_auth.py) | HS256 JWT signing/verification, expiration, invalid signature rejection, RBAC role enforcement, and `X-App-Authorization` proxy header handling | **PASS (7/7)** |
| **Spec 16 Regulatory Compliance Mapping** | [`tests/unit/test_compliance_mapper.py`](../tests/unit/test_compliance_mapper.py) | 100% mapping of `CTRL-01`–`CTRL-10` to HIPAA (45 CFR 164), PCI-DSS v4.0 (`OKF-PCI-DSS-4-0-Controls`), FedRAMP High (`OKF-FedRAMP-High-Traceability`), deterministic SHA-256 digest, and PII-scrubbed `cloud_logging_trigger` | **PASS (5/5)** |

---

## 6. Resilience, Tool Recovery & Regression Evals

- **Tool Error Recovery Contracts** ([`tests/unit/test_tool_recovery.py`](../tests/unit/test_tool_recovery.py)): Verifies that invalid entities or out-of-bounds hop depths (`< 1` or `> 4`) return structured `RECOVERABLE_ERROR` payloads with actionable `recovery_instruction` strings instead of uncaught exceptions or fabricated mock biology.
- **Circuit Breaker, Backoff & Timeouts** ([`tests/unit/test_resilience.py`](../tests/unit/test_resilience.py)): Validates `CLOSED -> OPEN -> HALF_OPEN` transitions, exponential backoff retries on transient connection errors, fast-fail when open, and `asyncio.TimeoutError` enforcement.
- **Parameterized ISO GQL & BigQuery SQL** ([`tests/unit/test_gql_tools.py`](../tests/unit/test_gql_tools.py), [`tests/unit/test_sql_tools.py`](../tests/unit/test_sql_tools.py)): Ensures strict parameterization preventing GQL/SQL injection.
- **Live Spanner Integration** ([`tests/integration/test_live_worker_spanner.py`](../tests/integration/test_live_worker_spanner.py)): End-to-end verification against live `PrimeKGGraph`.

---

## 7. 7-Rubric Architectural & Governance Evaluations

Every architectural, security, operational, and documentation change is audited via the **Enterprise Agents Architectural Guidelines MCP Server** (`arch-guidelines`):

| Engineering Rubric | Domains Passed | Verdict | Evidence Reference |
| :--- | :---: | :---: | :--- |
| **AI/ML Engineering Rubric** | `5 / 5` | **PASS** | [`docs/FAQs.md §1`](./FAQs.md#1-aiml-engineering-rubric-faqs) |
| **Security, Privacy & Compliance Rubric** | `5 / 5` (`10/10` criteria) | **PASS** | [`docs/FAQs.md §2`](./FAQs.md#2-security-privacy--compliance-rubric-faqs) |
| **Reliability & Resilience Rubric** | `4 / 4` | **PASS** | [`docs/FAQs.md §3`](./FAQs.md#3-reliability--resilience-rubric-faqs) |
| **Performance & Cost Optimization Rubric** | `3 / 3` | **PASS** | [`docs/COST_WORKSHEET.md`](./COST_WORKSHEET.md) & [`docs/FAQs.md §4`](./FAQs.md#4-performance--cost-optimization-rubric-faqs) |
| **Operational Excellence Rubric** | `4 / 4` | **PASS** | [`docs/FAQs.md §5`](./FAQs.md#5-operational-excellence-rubric-faqs) |
| **Designing for Change Rubric** | `4 / 4` (`8/8` criteria) | **PASS** | [`docs/FAQs.md §6`](./FAQs.md#6-designing-for-change-rubric-faqs) |
| **Scoping & Documentation Rubric** | `7 / 7` | **PASS** | [`docs/architecture.md`](./architecture.md) |

---

## 8. Running the Evaluation Suites

```bash
# 1. Full Deterministic Unit, Security, Compliance & Resilience Suite (CI Gate)
.venv/bin/pytest tests/unit/test_auth.py tests/unit/test_compliance_mapper.py \
  tests/unit/test_model_guardrails.py tests/unit/test_resilience.py \
  tests/unit/test_pii_scrubber.py tests/unit/test_gql_tools.py \
  tests/unit/test_sql_tools.py tests/unit/test_tool_recovery.py \
  tests/unit/test_algorithms.py tests/unit/test_router.py \
  tests/unit/test_memory_bank.py tests/unit/test_observability.py \
  tests/unit/test_traversal_models.py tests/unit/test_worker_agent.py -v

# 2. Offline Golden IR & 15-Algorithm Routing Benchmark
.venv/bin/pytest packages/graphagent/evals/test_algorithm_routing_eval.py -v

# 3. Live Multi-Turn Trajectory Evals (Specs 13 & 14) on Vertex AI Agent Engine
.venv/bin/python packages/graphagent/evals/trajectory_eval_suite.py
.venv/bin/python apps/co-scientist/evals/orchestrator_trajectory_eval_suite.py

# 4. Run All Continuous Monitors & Categorized GEA Experiments
.venv/bin/python packages/graphagent/evals/run_all_monitors.py
.venv/bin/python setup_gea_experiments.py
```

### Related Artifacts
- **Forensic GEA Trajectory & Online Monitor Scorecard**: [GEA_EXPERIMENTS_FORENSIC_REPORT_AND_SCORECARD.md](./GEA_EXPERIMENTS_FORENSIC_REPORT_AND_SCORECARD.md)
- **GEA Console Evaluation Demo Runbook**: [DEMO_RUNBOOK_GEA_DASHBOARD.md](./DEMO_RUNBOOK_GEA_DASHBOARD.md)
- **Full-Fledged System Architecture**: [architecture.md](./architecture.md)
- **Compliance Attestation Artifact**: [compliance_attestation.json](./compliance_attestation.json)
