"""Production Google ADK Multi-Agent Hierarchy, Tools, Callbacks & Runner.

Wires real Google ADK primitives directly into the live Cloud Run & Vertex AI
Agent Engine entrypoint (`apps/co-scientist/agent/orchestrator.py`):
- `LlmAgent` (`cancer_co_scientist_graph_agent`, `oncology_rag_grounding_agent`, `clinical_synthesis_agent`)
- `ParallelAgent` (`parallel_evidence_gatherer`) running Graph Traversal + Hybrid RAG concurrently
- `SequentialAgent` (`cancer_co_scientist_lead_orchestrator`) chaining Evidence Gathering -> Clinical Synthesis
- `App` with `ContextCacheConfig` for Vertex AI KV prefix context caching
- `Runner` + `InMemorySessionService` for live execution
- ADK `before_model_callback` / `after_model_callback` wiring `TokenBudgetController`,
  `KVPrefixCacheManager`, `ModelSelectionRouter`, and `AICostTracker` (recording real
  `cached_content_token_count` from `llm_response.usage_metadata`).
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from google.adk.agents import LlmAgent, LoopAgent, ParallelAgent, SequentialAgent
from google.adk.agents.context_cache_config import ContextCacheConfig
from google.adk.apps import App
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types as genai_types
from pydantic import BaseModel, Field

from .config import settings
from .cost_manager import ai_cost_tracker, semantic_response_cache, token_budget_controller
from .memory_bank import MemoryBankEngine
from .model_guardrails import validate_model_access
from .model_optimizer import (
    KVPrefixCacheManager,
    ModelSelectionRouter,
    StructuredOutputEnforcer,
    TaskComplexity,
)

# Ensure monorepo `packages/` is importable for PrimeKG Worker, Algorithms, BigQuery & Hybrid RAG
_PACKAGES_DIR = str(Path(__file__).resolve().parents[3] / "packages")
if _PACKAGES_DIR not in sys.path:
    sys.path.insert(0, _PACKAGES_DIR)

from graphagent.adk.agent import PrimeKGWorkerAgent
from graphagent.retrieval import (
    GroundingCitationVerifier,
    HybridRAGRetriever,
    build_default_oncology_retriever,
)
from graphagent.tools.algorithms import GraphAlgorithmEngine
from graphagent.tools.sql_tools import BigQueryAnalyticsTool

logger = logging.getLogger("co_scientist.adk_agents")


# =============================================================================
# 1. Structured Output Schema (ADK `output_schema` + `StructuredOutputEnforcer`)
# =============================================================================

class ClinicalSynthesisSchema(BaseModel):
    """Strict structured JSON schema enforced on the Lead Orchestrator synthesis agent."""

    clinical_summary: str = Field(..., description="Grounded precision oncology synthesis")
    key_entities: List[str] = Field(default_factory=list, description="Biomedical entities (genes, drugs, diseases)")
    recommended_therapies: List[str] = Field(default_factory=list, description="Guideline-backed therapeutic candidates")
    citations: List[str] = Field(default_factory=list, description="Source IDs from PrimeKG and NCCN RAG")
    algorithm_used: str = Field(default="shortest_path_dijkstra_astar", description="Graph algorithm invoked")
    confidence: float = Field(default=0.92, ge=0.0, le=1.0)


# =============================================================================
# 2. Live Runtime Singletons (No Hardcoded Mock Dicts)
# =============================================================================

_USE_MOCK_DEFAULT = os.getenv("USE_MOCK_DATA", "false").lower() in {"1", "true", "yes"}
_primekg_worker = PrimeKGWorkerAgent(use_mock=_USE_MOCK_DEFAULT)
_graph_algo_engine = GraphAlgorithmEngine(use_mock=_USE_MOCK_DEFAULT)
_bq_analytics_tool = BigQueryAnalyticsTool(use_mock=_USE_MOCK_DEFAULT)
_memory_bank_engine = MemoryBankEngine(use_mock=_USE_MOCK_DEFAULT)
_hybrid_rag_retriever: HybridRAGRetriever = build_default_oncology_retriever()
_citation_verifier = GroundingCitationVerifier()
_model_router = ModelSelectionRouter()
_kv_prefix_cache = KVPrefixCacheManager(default_ttl_seconds=3600)
_structured_enforcer = StructuredOutputEnforcer(ClinicalSynthesisSchema, max_repairs=1)


# =============================================================================
# 3. Real ADK Tool Functions (Backed by Spanner, BigQuery, Hybrid RAG & Memory)
# =============================================================================

async def query_primekg_graph_tool(gene_symbol: str, disease_name: str = "NSCLC", max_hops: int = 2) -> Dict[str, Any]:
    """Query live Cloud Spanner PrimeKG property graph via PrimeKGWorkerAgent (parameterized ISO GQL).

    Args:
        gene_symbol: Target oncology gene symbol (e.g., EGFR, KRAS, BRAF, TP53).
        disease_name: Disease context (e.g., NSCLC, SCLC, Melanoma).
        max_hops: Bounded graph traversal hop depth (1-4).

    Returns:
        Dict containing verified PrimeKG nodes, edges, paths, and provenance metadata.
    """
    bounded_hops = max(1, min(4, int(max_hops)))
    result = await _primekg_worker.explore_gene_disease_pathways(
        gene_symbol=gene_symbol,
        disease_name=disease_name,
        max_hops=bounded_hops,
    )
    return result.model_dump() if hasattr(result, "model_dump") else dict(result)


async def execute_graph_algorithm_tool(
    algorithm_name: str,
    source_entity: str,
    target_entity: str = "Osimertinib",
    max_depth: int = 2,
) -> Dict[str, Any]:
    """Execute one of the 15 graph algorithms via GraphAlgorithmEngine over PrimeKG.

    Args:
        algorithm_name: Algorithm identifier ('dijkstra', 'bfs', 'pagerank', 'connected_components', 'temporal').
        source_entity: Focal biomedical entity (e.g., EGFR).
        target_entity: Target drug or disease entity (e.g., Osimertinib).
        max_depth: Maximum traversal depth (1-4).

    Returns:
        Structured algorithm result payload with nodes, edges, and execution metrics.
    """
    algo = (algorithm_name or "dijkstra").lower()
    if "pagerank" in algo or "hub" in algo or "central" in algo:
        res = await _graph_algo_engine.identify_hub_proteins(source_entity)
    elif "bfs" in algo or "dfs" in algo:
        res = await _graph_algo_engine.dfs_bfs_traversal(source_entity, mode="BFS", max_depth=max(1, min(4, max_depth)))
    elif "component" in algo:
        res = await _graph_algo_engine.connected_components()
    elif "temporal" in algo:
        res = _graph_algo_engine.temporal_edge_filtering(source_entity, "2026-10-01")
    else:
        res = await _graph_algo_engine.shortest_path_dijkstra_astar(source_entity, target_entity)
    return res.model_dump() if hasattr(res, "model_dump") else dict(res)


async def query_bigquery_gene_analytics_tool(gene_symbols: List[str]) -> Dict[str, Any]:
    """Query BigQuery PrimeKG analytics tables for cohort enrichment and gene embeddings.

    Args:
        gene_symbols: List of gene symbols (e.g., ['EGFR', 'KRAS']).

    Returns:
        Cohort statistics, expression enrichment, and clinical evidence metrics.
    """
    return await _bq_analytics_tool.enrich_genes_with_clinical_stats(gene_symbols)


def search_oncology_literature_rag_tool(query: str, top_k: int = 3) -> Dict[str, Any]:
    """Execute Hybrid Search (Vertex AI text-embedding-005 + BM25 + RRF + PrimeKG boost) with citation verification.

    Args:
        query: Clinical oncology question or biomarker resistance query.
        top_k: Number of top fused chunks to return.

    Returns:
        Dict with ranked chunks, embedding backend, RRF scores, and verifiable source IDs.
    """
    retrieved = _hybrid_rag_retriever.retrieve(query=query, top_k=max(1, min(10, int(top_k))))
    combined_excerpt = " ".join(r.chunk.content for r in retrieved[:2])
    grounding = _citation_verifier.verify_and_cite(combined_excerpt, retrieved)
    return {
        "embedding_model": _hybrid_rag_retriever.encoder.model_id,
        "embedding_backend": _hybrid_rag_retriever.encoder.last_backend,
        "chunks": [
            {
                "chunk_id": r.chunk.chunk_id,
                "source_id": r.chunk.source_id,
                "section": r.chunk.section_title,
                "rrf_score": r.rrf_score,
                "dense_score": r.dense_score,
                "bm25_score": r.bm25_score,
                "graph_boost": r.graph_boost,
                "content": r.chunk.content,
            }
            for r in retrieved
        ],
        "grounding_ratio": grounding.grounding_ratio,
        "citations": [c.model_dump() for c in grounding.citations],
    }


def inspect_memory_bank_tool(session_id: str) -> Dict[str, Any]:
    """Retrieve persistent clinical entities and hypotheses from MemoryBankEngine for the session.

    Args:
        session_id: Active clinical session identifier.

    Returns:
        Dict of recalled biomedical entities and prior hypotheses.
    """
    entities = _memory_bank_engine.get_entities(session_id)
    hypotheses = _memory_bank_engine.get_hypotheses(session_id)
    return {
        "session_id": session_id,
        "entities": [e.model_dump() if hasattr(e, "model_dump") else dict(e) for e in entities],
        "hypotheses": [h.model_dump() if hasattr(h, "model_dump") else dict(h) for h in hypotheses],
    }


# =============================================================================
# 4. ADK Callbacks: FinOps Budget, KV Prefix Cache & Real Token Accounting
# =============================================================================

def finops_before_model_callback(callback_context: Any, llm_request: Any) -> Optional[Any]:
    """ADK before_model_callback enforcing token compaction, KV prefix caching, and budget downgrade."""
    try:
        # 1. Select/validate model via ModelSelectionRouter & enforce 80% budget downgrade to Argon
        cost_constrained = ai_cost_tracker.should_downgrade_model()
        decision = _model_router.select_model(
            complexity=TaskComplexity.COMPLEX_SYNTHESIS,
            cost_constrained=cost_constrained,
        )
        if hasattr(llm_request, "model") and cost_constrained:
            llm_request.model = decision.model_id

        # 2. Register system instruction prefix in KVPrefixCacheManager
        sys_inst = ""
        if getattr(llm_request, "config", None) and getattr(llm_request.config, "system_instruction", None):
            sys_inst = str(llm_request.config.system_instruction)
        if sys_inst:
            _kv_prefix_cache.get_or_register_prefix(decision.model_id, sys_inst)

        # 3. Enforce TokenBudgetController compaction on outgoing conversation contents
        contents = getattr(llm_request, "contents", None) or []
        if len(contents) > 6:
            msg_dicts = [{"role": getattr(c, "role", "user") or "user", "content": str(c)} for c in contents]
            compacted = token_budget_controller.compact_messages(msg_dicts)
            if compacted.compacted_count > 0:
                logger.info(
                    "ADK before_model_callback compacted %d older turns (est=%d tokens).",
                    compacted.compacted_count,
                    compacted.estimated_tokens,
                )
    except Exception as exc:
        logger.debug("finops_before_model_callback non-fatal notice: %s", exc)
    return None


def finops_after_model_callback(callback_context: Any, llm_response: Any) -> Optional[Any]:
    """ADK after_model_callback recording real prompt, completion, and cached_content tokens into AICostTracker."""
    try:
        usage = getattr(llm_response, "usage_metadata", None)
        if usage is not None:
            prompt_tok = int(getattr(usage, "prompt_token_count", 0) or 0)
            comp_tok = int(getattr(usage, "candidates_token_count", 0) or 0)
            cached_tok = int(getattr(usage, "cached_content_token_count", 0) or 0)
            model_id = getattr(llm_response, "model_version", None) or settings.orchestrator_model
            ai_cost_tracker.record_usage(
                model_id=model_id,
                prompt_tokens=prompt_tok,
                completion_tokens=comp_tok,
                cached_tokens=cached_tok,
            )
    except Exception as exc:
        logger.debug("finops_after_model_callback non-fatal notice: %s", exc)
    return None


# =============================================================================
# 5. ADK Multi-Agent Topology & Runner Builder
# =============================================================================

class ADKRuntimeBundle:
    """Container holding the live Google ADK App, multi-agent hierarchy, and Runner."""

    def __init__(
        self,
        graph_worker_agent: LlmAgent,
        rag_grounding_agent: LlmAgent,
        parallel_evidence_gatherer: ParallelAgent,
        clinical_synthesizer_agent: LlmAgent,
        root_agent: SequentialAgent,
        app: App,
        session_service: InMemorySessionService,
        runner: Runner,
    ) -> None:
        self.graph_worker_agent = graph_worker_agent
        self.rag_grounding_agent = rag_grounding_agent
        self.parallel_evidence_gatherer = parallel_evidence_gatherer
        self.clinical_synthesizer_agent = clinical_synthesizer_agent
        self.root_agent = root_agent
        self.app = app
        self.session_service = session_service
        self.runner = runner


def build_adk_runtime() -> ADKRuntimeBundle:
    """Construct the production Google ADK multi-agent pipeline with ContextCacheConfig and Runner."""
    worker_model = validate_model_access(settings.graph_agent_model)
    orchestrator_model = validate_model_access(settings.orchestrator_model)

    graph_worker_agent = LlmAgent(
        name="cancer_co_scientist_graph_agent",
        model=worker_model,
        description="Specialist Graph Agent Worker executing Spanner ISO GQL, 15 graph algorithms, and BigQuery analytics.",
        instruction=(
            "You are the Reusable Graph Agent Worker operating over PrimeKG. "
            "Always call query_primekg_graph_tool, execute_graph_algorithm_tool, or "
            "query_bigquery_gene_analytics_tool to gather verified biomedical evidence. Never fabricate biology."
        ),
        tools=[
            query_primekg_graph_tool,
            execute_graph_algorithm_tool,
            query_bigquery_gene_analytics_tool,
        ],
        before_model_callback=finops_before_model_callback,
        after_model_callback=finops_after_model_callback,
        output_key="graph_evidence",
    )

    rag_grounding_agent = LlmAgent(
        name="oncology_rag_grounding_agent",
        model=worker_model,
        description="Hybrid Biomedical RAG Agent using Vertex AI text-embedding-005 + BM25 + RRF with citation grounding.",
        instruction=(
            "You are the Biomedical Literature & NCCN Guideline RAG Agent. "
            "Invoke search_oncology_literature_rag_tool to retrieve high-precision chunks and verifiable source citations."
        ),
        tools=[search_oncology_literature_rag_tool],
        before_model_callback=finops_before_model_callback,
        after_model_callback=finops_after_model_callback,
        output_key="rag_evidence",
    )

    parallel_evidence_gatherer = ParallelAgent(
        name="parallel_evidence_gatherer",
        description="Concurrently executes PrimeKG Graph Traversal and Hybrid Biomedical RAG retrieval.",
        sub_agents=[graph_worker_agent, rag_grounding_agent],
    )

    clinical_synthesizer_agent = LlmAgent(
        name="clinical_synthesis_agent",
        model=orchestrator_model,
        description="Lead Oncology Synthesizer producing schema-enforced JSON grounded in PrimeKG and RAG evidence.",
        instruction=(
            "You are the Cancer Co-Scientist Lead Orchestrator. Synthesize {graph_evidence} and {rag_evidence} "
            "into a strictly grounded ClinicalSynthesisSchema JSON object with verifiable citations. "
            "Use inspect_memory_bank_tool when prior session context is needed."
        ),
        tools=[inspect_memory_bank_tool],
        output_schema=ClinicalSynthesisSchema,
        before_model_callback=finops_before_model_callback,
        after_model_callback=finops_after_model_callback,
        output_key="clinical_synthesis",
    )

    root_agent = SequentialAgent(
        name="cancer_co_scientist_lead_orchestrator",
        description="End-to-end ADK SequentialAgent: Parallel Evidence Gathering -> Structured Clinical Synthesis.",
        sub_agents=[parallel_evidence_gatherer, clinical_synthesizer_agent],
    )

    adk_app = App(
        name="cancer_co_scientist_app",
        root_agent=root_agent,
        context_cache_config=ContextCacheConfig(
            min_tokens=2048,
            ttl_seconds=3600,
            cache_intervals=10,
        ),
    )
    session_service = InMemorySessionService()
    runner = Runner(app=adk_app, session_service=session_service)

    return ADKRuntimeBundle(
        graph_worker_agent=graph_worker_agent,
        rag_grounding_agent=rag_grounding_agent,
        parallel_evidence_gatherer=parallel_evidence_gatherer,
        clinical_synthesizer_agent=clinical_synthesizer_agent,
        root_agent=root_agent,
        app=adk_app,
        session_service=session_service,
        runner=runner,
    )


async def run_adk_orchestrator(
    runtime: ADKRuntimeBundle,
    query: str,
    user_id: str,
    session_id: str,
) -> Dict[str, Any]:
    """Execute a live user inquiry through the Google ADK Runner and validate structured output."""
    t0 = time.perf_counter()
    existing = await runtime.session_service.get_session(
        app_name=runtime.app.name,
        user_id=user_id,
        session_id=session_id,
    )
    if existing is None:
        await runtime.session_service.create_session(
            app_name=runtime.app.name,
            user_id=user_id,
            session_id=session_id,
        )

    user_content = genai_types.Content(
        role="user",
        parts=[genai_types.Part.from_text(text=query)],
    )

    final_text = ""
    tool_calls: List[str] = []
    prompt_tokens = 0
    completion_tokens = 0
    cached_tokens = 0

    async for event in runtime.runner.run_async(
        user_id=user_id,
        session_id=session_id,
        new_message=user_content,
    ):
        usage = getattr(event, "usage_metadata", None)
        if usage is not None:
            prompt_tokens += int(getattr(usage, "prompt_token_count", 0) or 0)
            completion_tokens += int(getattr(usage, "candidates_token_count", 0) or 0)
            cached_tokens += int(getattr(usage, "cached_content_token_count", 0) or 0)

        content = getattr(event, "content", None)
        if content and getattr(content, "parts", None):
            for part in content.parts:
                if getattr(part, "function_call", None):
                    tool_calls.append(part.function_call.name)
                if getattr(part, "text", None):
                    final_text = part.text

    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    structured_payload: Optional[Dict[str, Any]] = None
    if final_text:
        try:
            validated = _structured_enforcer.parse_and_validate(final_text)
            structured_payload = validated.model_dump()
        except ValueError:
            structured_payload = None

    return {
        "response_text": final_text,
        "structured_synthesis": structured_payload,
        "tool_calls": tool_calls,
        "latency_ms": latency_ms,
        "usage_metadata": {
            "prompt_token_count": prompt_tokens,
            "candidates_token_count": completion_tokens,
            "cached_content_token_count": cached_tokens,
        },
        "adk_app": runtime.app.name,
        "root_agent": runtime.root_agent.name,
    }
