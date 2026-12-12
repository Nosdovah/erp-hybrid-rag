"""Kontrak data seluruh sistem (Pydantic v2).

Semua batas modul -- ingest, retrieval, generasi, API -- memakai model di file ini
supaya tidak ada dict bebas yang lolos antar-layer.

Metadata wajib setiap chunk mengikuti kontrak dataset Task 1:
`chunk_id`, `doc_type`, `sku_code`, `source_doc`, `section_ref`, `effective_date`.
Properti `doc_id` dan `section` disediakan sebagai alias baca untuk modul yang
lebih tua (sitasi dan UI) agar tidak perlu menyalin ulang nama field.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator

DocType = Literal["sku", "sop", "regulasi"]
RetrievalMode = Literal["dense", "sparse", "hybrid"]


class DocumentChunk(BaseModel):
    """Satu unit teks yang diindeks. `chunk_id` unik dan stabil lintas rebuild."""

    model_config = ConfigDict(extra="forbid")

    chunk_id: str
    doc_type: DocType
    source_doc: str
    section_ref: str
    text: str
    title: str = ""
    sku_code: str | None = None
    effective_date: str | None = None
    token_count: int = 0
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("text")
    @classmethod
    def _text_not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("text tidak boleh kosong")
        return v

    @property
    def doc_id(self) -> str:
        """Alias lama: identitas dokumen sumber (SOP-WH-001, REG-PJK-2026, kode SKU)."""
        return self.source_doc

    @property
    def section(self) -> str:
        """Alias lama untuk `section_ref`."""
        return self.section_ref

    def to_metadata(self) -> dict[str, Any]:
        """Metadata skalar untuk Pinecone / index lokal."""
        base: dict[str, Any] = {
            "chunk_id": self.chunk_id,
            "doc_type": self.doc_type,
            "source_doc": self.source_doc,
            "section_ref": self.section_ref,
            "title": self.title,
        }
        if self.sku_code:
            base["sku_code"] = self.sku_code
        if self.effective_date:
            base["effective_date"] = self.effective_date
        for key, value in self.metadata.items():
            if isinstance(value, (str, int, float, bool)):
                base[key] = value
        return base

    # Nama lama dipertahankan agar pemanggil lama tidak pecah.
    def flat_metadata(self) -> dict[str, Any]:
        return self.to_metadata()


class MetadataFilter(BaseModel):
    """Filter metadata: kesamaan nilai (list = OR) dan batas tanggal efektif."""

    model_config = ConfigDict(extra="forbid")

    doc_type: list[DocType] | None = None
    sku_code: list[str] | None = None
    source_doc: list[str] | None = None
    effective_date_gte: str | None = None

    def to_predicate(self) -> dict[str, Any]:
        """Predikat sederhana untuk index lokal (tanpa operator Pinecone)."""
        pred: dict[str, Any] = {}
        for field, value in self.model_dump(exclude_none=True).items():
            if field == "effective_date_gte":
                continue
            pred[field] = value
        return pred

    def is_empty(self) -> bool:
        return not self.model_dump(exclude_none=True)

    def matches(self, chunk: "DocumentChunk") -> bool:
        """Evaluasi filter terhadap satu chunk (dipakai index lokal dan BM25)."""
        if self.doc_type and chunk.doc_type not in self.doc_type:
            return False
        if self.sku_code and (chunk.sku_code or "") not in self.sku_code:
            return False
        if self.source_doc and chunk.source_doc not in self.source_doc:
            return False
        if self.effective_date_gte:
            if chunk.effective_date is None or chunk.effective_date < self.effective_date_gte:
                return False
        return True


class SearchHit(BaseModel):
    """Hasil retrieval + seluruh jejak skor untuk transparansi UI.

    Empat skor inti: `vector_score` (dense), `bm25_score` (sparse),
    `rrf_score` (fusi), `rerank_score` (cross-encoder).
    """

    chunk_id: str
    source_doc: str
    doc_type: DocType
    title: str
    text: str
    section_ref: str
    sku_code: str | None = None
    effective_date: str | None = None

    vector_score: float | None = None
    vector_rank: int | None = None
    bm25_score: float | None = None
    bm25_rank: int | None = None
    rrf_score: float | None = None
    rrf_rank: int | None = None
    rerank_score: float | None = None
    rerank_rank: int | None = None
    final_rank: int | None = None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def doc_id(self) -> str:
        return self.source_doc

    @computed_field  # type: ignore[prop-decorator]
    @property
    def section(self) -> str:
        return self.section_ref


class RetrievalTrace(BaseModel):
    mode: RetrievalMode = "hybrid"
    dense_candidates: int = 0
    sparse_candidates: int = 0
    identifier_candidates: int = 0
    fused_candidates: int = 0
    reranked_candidates: int = 0
    timings_ms: dict[str, float] = Field(default_factory=dict)
    rrf_k: int = 60
    dense_weight: float = 1.0
    sparse_weight: float = 0.0
    identifier_weight: float = 0.0


class SearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=500)
    top_k: int = Field(default=6, ge=1, le=50)
    filters: MetadataFilter | None = None
    use_reranker: bool = True
    mode: RetrievalMode = "hybrid"


class SearchResponse(BaseModel):
    query: str
    hits: list[SearchHit]
    trace: RetrievalTrace


class Citation(BaseModel):
    marker: str
    chunk_id: str
    doc_id: str
    doc_type: DocType
    locator: str
    supported: bool = True


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    top_k: int = Field(default=4, ge=1, le=12)
    filters: MetadataFilter | None = None


class AskResponse(BaseModel):
    question: str
    answer: str
    refused: bool
    refusal_reason: str | None = None
    citations: list[Citation] = Field(default_factory=list)
    context: list[SearchHit] = Field(default_factory=list)
    trace: RetrievalTrace
    llm_provider: str
    latency_ms: float


class IngestRequest(BaseModel):
    rebuild: bool = True


class IngestResponse(BaseModel):
    chunks: int
    by_doc_type: dict[str, int]
    embedding_backend: str
    vector_backend: str
    bm25_path: str
    manifest_path: str


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    version: str
    backends: dict[str, str]
    indexed_chunks: int
