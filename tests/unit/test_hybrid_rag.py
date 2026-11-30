"""Unit tests for Hybrid Biomedical RAG, Table-Aware Chunking, Citation Grounding & IR Validation."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "packages"))

from graphagent.retrieval import (
    BiomedicalEmbeddingEncoder,
    DocumentParserAndChunker,
    GroundingCitationVerifier,
    HybridRAGRetriever,
    RetrievalQualityValidator,
)


SAMPLE_NCCN_MD = """
# EGFR Resistance Management in NSCLC

Patients with EGFR T790M secondary resistance mutations in Non-Small Cell Lung Carcinoma (NSCLC)
respond strongly to third-generation EGFR-TKI therapy with Osimertinib.

| Biomarker | Mutation | Recommended Therapy | Evidence |
| --- | --- | --- | --- |
| EGFR | T790M | Osimertinib | Category 1 |
| EGFR | C797S | Amivantamab + Lazertinib | Category 2A |
| KRAS | G12C | Sotorasib or Adagrasib | Category 2A |

# KRAS Targeted Therapy

KRAS G12C-mutant NSCLC patients may receive Sotorasib or Adagrasib following progression on first-line therapy.
"""


def test_markdown_and_html_table_chunking_preserves_tables():
    chunker = DocumentParserAndChunker(chunk_size_tokens=40, chunk_overlap_tokens=10)
    chunks = chunker.parse_and_chunk(SAMPLE_NCCN_MD, source_id="NCCN-NSCLC-2026")
    assert len(chunks) >= 3
    table_chunks = [c for c in chunks if c.is_table]
    assert len(table_chunks) == 1
    assert "Osimertinib" in table_chunks[0].content
    assert "EGFR" in table_chunks[0].entities

    html_doc = "<table><tr><th>Gene</th><th>Drug</th></tr><tr><td>BRAF</td><td>Vemurafenib</td></tr></table>"
    html_chunks = chunker.parse_and_chunk(html_doc, source_id="HTML-GUIDELINE", doc_format="html")
    assert len(html_chunks) == 1
    assert html_chunks[0].is_table is True
    assert "BRAF" in html_chunks[0].entities


def test_hybrid_rrf_retrieval_and_citation_grounding():
    chunker = DocumentParserAndChunker(chunk_size_tokens=60, chunk_overlap_tokens=10)
    chunks = chunker.parse_and_chunk(SAMPLE_NCCN_MD, source_id="NCCN-NSCLC-2026")

    retriever = HybridRAGRetriever(encoder=BiomedicalEmbeddingEncoder(model_id="text-embedding-005"))
    assert retriever.index_chunks(chunks) == len(chunks)

    results = retriever.retrieve(
        query="What is the recommended therapy for EGFR T790M resistance in NSCLC?",
        top_k=3,
        graph_entities=["EGFR", "T790M", "Osimertinib"],
    )
    assert len(results) >= 2
    assert results[0].rrf_score > 0
    assert results[0].graph_boost > 0
    assert "Osimertinib" in results[0].chunk.content

    verifier = GroundingCitationVerifier(min_token_overlap=0.25, trust_threshold=0.75)
    report = verifier.verify_and_cite(
        "Osimertinib is recommended for EGFR T790M resistance mutations in NSCLC. "
        "Sotorasib targets KRAS G12C mutations.",
        results,
    )
    assert report.grounded_claims >= 1
    assert len(report.citations) >= 1
    assert "[1]" in report.grounded_response


def test_retrieval_quality_validator_metrics():
    report = RetrievalQualityValidator.evaluate(
        retrieved_ids=["doc-1", "doc-2", "doc-3", "doc-4", "doc-5"],
        relevant_ids={"doc-1", "doc-3", "doc-4"},
        k=5,
        min_precision=0.6,
        min_recall=0.9,
    )
    assert report.precision_at_k == 0.6
    assert report.recall_at_k == 1.0
    assert report.mrr == 1.0
    assert report.meets_sla is True
