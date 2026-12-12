"""Skema HTTP API (Pydantic v2) untuk endpoint Task 3.

Skema domain (chunk, hit, trace) tetap di `src/schemas.py`; file ini hanya
mengatur kontrak HTTP: request/response `/ingest`, `/query`, `/evaluate`,
`/health`, serta bentuk error terstruktur.

`CitationItem` sengaja membawa keempat skor retrieval supaya UI bisa
menampilkan tabel perbandingan Vector vs BM25 vs RRF vs Reranker tanpa
memanggil endpoint lain.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.schemas import DocType, MetadataFilter, RetrievalMode, RetrievalTrace, SearchHit


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --------------------------------------------------------------------------- #
# Ingest
# --------------------------------------------------------------------------- #
class IngestRequest(_StrictModel):
    """Membangun ulang index dari `data/raw` (Pinecone + BM25)."""

    rebuild: bool = True
    reset_state: bool = True


class IngestResponse(BaseModel):
    chunks: int
    by_doc_type: dict[str, int]
    embedding_backend: str
    vector_backend: str
    bm25_path: str
    manifest_path: str
    duration_ms: float
    files: dict[str, str] = Field(default_factory=dict)


# --------------------------------------------------------------------------- #
# Query
# --------------------------------------------------------------------------- #
class AuditQueryRequest(_StrictModel):
    question: str = Field(min_length=3, max_length=500, examples=["Berapa toleransi selisih kuantitas saat penerimaan barang?"])
    top_k: int = Field(default=6, ge=1, le=12)
    doc_type: list[DocType] | None = Field(default=None, description="Filter tipe dokumen: sku, sop, regulasi")
    sku_code: str | None = Field(default=None, description="Filter satu kode SKU, mis. SKU-ELC-8849-B")
    mode: RetrievalMode = "hybrid"
    use_reranker: bool = True

    @field_validator("question")
    @classmethod
    def _question_clean(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if len(cleaned) < 3:
            raise ValueError("pertanyaan terlalu pendek")
        return cleaned

    @field_validator("sku_code")
    @classmethod
    def _sku_upper(cls, value: str | None) -> str | None:
        if value is None:
            return None
        code = value.strip().upper()
        return code or None

    def to_filters(self) -> MetadataFilter | None:
        if not self.doc_type and not self.sku_code:
            return None
        return MetadataFilter(doc_type=self.doc_type, sku_code=[self.sku_code] if self.sku_code else None)


class CitationItem(BaseModel):
    """Satu dokumen sumber beserta seluruh skor dan cuplikan teksnya."""

    chunk_id: str
    source_doc: str
    section_ref: str
    sku_code: str | None = None
    snippet: str
    vector_score: float | None = None
    bm25_score: float | None = None
    rrf_score: float | None = None
    rerank_score: float | None = None
    doc_type: DocType
    final_rank: int | None = None

    @classmethod
    def from_hit(cls, hit: SearchHit, snippet: str) -> "CitationItem":
        return cls(
            chunk_id=hit.chunk_id,
            source_doc=hit.source_doc,
            section_ref=hit.section_ref,
            sku_code=hit.sku_code,
            snippet=snippet,
            vector_score=hit.vector_score,
            bm25_score=hit.bm25_score,
            rrf_score=hit.rrf_score,
            rerank_score=hit.rerank_score,
            doc_type=hit.doc_type,
            final_rank=hit.final_rank,
        )


ConfidenceStatus = Literal["tinggi", "sedang", "rendah", "ditolak"]


class AuditQueryResponse(BaseModel):
    question: str
    answer: str
    refused: bool
    refusal_reason: str | None = None
    confidence: float
    confidence_threshold: float
    confidence_status: ConfidenceStatus
    injection_detected: bool = False
    citations: list[CitationItem] = Field(default_factory=list)
    sources: list[CitationItem] = Field(default_factory=list)
    trace: RetrievalTrace
    llm_provider: str
    latency_ms: float


# --------------------------------------------------------------------------- #
# Evaluate
# --------------------------------------------------------------------------- #
class EvaluateRequest(_StrictModel):
    dataset: str | None = Field(default=None, description="Path golden dataset; default data/eval/golden_dataset.json")
    top_k: int = Field(default=4, ge=1, le=12)
    limit: int | None = Field(default=None, ge=1, le=200)
    include_generation: bool = True


class EvaluateResponse(BaseModel):
    run_id: str
    generated_at: str
    engine: str
    dataset: str
    n_questions: int
    metrics: dict[str, float]
    per_category: dict[str, dict[str, float]] = Field(default_factory=dict)
    duration_ms: float


# --------------------------------------------------------------------------- #
# Health & error
# --------------------------------------------------------------------------- #
class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    version: str
    backends: dict[str, str]
    indexed_chunks: int
    uptime_seconds: float | None = None


class ErrorBody(BaseModel):
    type: str
    message: str
    details: Any | None = None
    request_id: str | None = None


class ErrorResponse(BaseModel):
    error: ErrorBody
