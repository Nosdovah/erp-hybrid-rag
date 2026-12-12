"""Unit test orkestrasi hybrid: fusi, mode, filter, dan detail skor."""

from __future__ import annotations

import numpy as np
import pytest

from src.config import Settings
from src.ingestion.indexer import BM25Index
from src.retrieval.hybrid_retriever import (
    HybridRetriever,
    LexicalReranker,
    NoReranker,
    get_reranker,
)
from src.schemas import DocumentChunk, MetadataFilter


class FakeEmbedder:
    dim = 4
    backend_name = "fake-embedder"

    def embed_documents(self, texts):  # pragma: no cover - tidak dipakai
        return np.zeros((len(texts), self.dim), dtype=np.float32)

    def embed_query(self, text: str) -> np.ndarray:
        return np.array([1.0, 0.0, 0.0, 0.0], dtype=np.float32)


class FakeDense:
    backend = "fake-dense"

    def __init__(self, order: list[str], chunks: dict[str, DocumentChunk]) -> None:
        self._order = order
        self._chunks = chunks

    def search(self, vector, top_k: int = 20, filters: MetadataFilter | None = None):
        hits = []
        for rank, chunk_id in enumerate(self._order):
            chunk = self._chunks[chunk_id]
            if filters and not filters.matches(chunk):
                continue
            hits.append((chunk_id, 0.9 - rank * 0.1))
        return hits[:top_k]


def _chunk(chunk_id: str, text: str, doc_type: str, source_doc: str, section: str, sku=None) -> DocumentChunk:
    return DocumentChunk(
        chunk_id=chunk_id,
        doc_type=doc_type,  # type: ignore[arg-type]
        source_doc=source_doc,
        section_ref=section,
        text=text,
        title=source_doc,
        sku_code=sku,
        effective_date="2026-01-15" if doc_type == "sop" else None,
    )


@pytest.fixture()
def corpus():
    chunks = [
        _chunk("sku::a", "Kode SKU: SKU-AAA-0001-A\nSpesifikasi Teknis: 24 VDC", "sku", "SKU-AAA-0001-A", "Profil SKU", "SKU-AAA-0001-A"),
        _chunk("sku::b", "Kode SKU: SKU-AAA-0002-B\nSpesifikasi Teknis: 12 VDC", "sku", "SKU-AAA-0002-B", "Profil SKU", "SKU-AAA-0002-B"),
        _chunk("sop::7", "[SOP-WH-001] Bagian 7\ntoleransi selisih kuantitas 2% dari surat jalan", "sop", "SOP-WH-001", "Bagian 7"),
    ]
    return chunks, {c.chunk_id: c for c in chunks}


def _retriever(corpus, dense_order: list[str], reranker=None) -> HybridRetriever:
    chunks, mapping = corpus
    settings = Settings(reranker_model="lexical", top_k_rerank=3, top_k_retrieval=10)
    return HybridRetriever(
        settings,
        FakeEmbedder(),
        FakeDense(dense_order, mapping),
        BM25Index.build(chunks),
        reranker or NoReranker(),
    )


def test_hybrid_fusi_menempatkan_dokumen_dua_sumber_di_atas(corpus) -> None:
    retriever = _retriever(corpus, dense_order=["sku::b", "sku::a", "sop::7"])
    result = retriever.search("SKU-AAA-0001-A", top_k=3, use_reranker=False)

    assert result.hits[0].chunk_id == "sku::a"
    assert result.hits[0].vector_rank == 2
    assert result.hits[0].bm25_rank == 1
    assert result.hits[0].rrf_rank == 1
    assert result.trace.fused_candidates == 3


def test_detail_skor_lengkap(corpus) -> None:
    retriever = _retriever(corpus, dense_order=["sku::a", "sku::b", "sop::7"])
    hit = retriever.search("SKU-AAA-0001-A", top_k=1, use_reranker=False).hits[0]

    assert hit.vector_score is not None and hit.vector_rank == 1
    assert hit.bm25_score is not None and hit.bm25_rank == 1
    assert hit.rrf_score is not None and hit.rrf_rank == 1
    assert hit.rerank_score is None  # reranker dimatikan
    assert hit.final_rank == 1


def test_reranker_mengisi_skor_dan_bisa_mengubah_urutan(corpus) -> None:
    retriever = _retriever(corpus, dense_order=["sku::a", "sku::b", "sop::7"], reranker=LexicalReranker())
    result = retriever.search("toleransi selisih kuantitas", top_k=2, use_reranker=True)

    assert result.trace.reranked_candidates > 0
    assert all(hit.rerank_score is not None for hit in result.hits)
    assert result.hits[0].chunk_id == "sop::7"


def test_mode_dense_hanya_memakai_vektor(corpus) -> None:
    retriever = _retriever(corpus, dense_order=["sku::b", "sku::a", "sop::7"])
    result = retriever.search("toleransi", top_k=2, mode="dense", use_reranker=False)

    assert [hit.chunk_id for hit in result.hits] == ["sku::b", "sku::a"]
    assert result.hits[0].bm25_score is None
    assert result.hits[0].rrf_score is None
    assert result.trace.sparse_candidates == 0


def test_mode_sparse_hanya_memakai_bm25(corpus) -> None:
    retriever = _retriever(corpus, dense_order=["sku::a", "sku::b", "sop::7"])
    result = retriever.search("toleransi selisih kuantitas", top_k=1, mode="sparse", use_reranker=False)

    assert result.hits[0].chunk_id == "sop::7"
    assert result.hits[0].vector_score is None
    assert result.trace.dense_candidates == 0


def test_filter_doc_type_diterapkan_ke_kedua_retriever(corpus) -> None:
    retriever = _retriever(corpus, dense_order=["sku::a", "sku::b", "sop::7"])
    result = retriever.search(
        "SKU-AAA-0001-A", top_k=5, filters=MetadataFilter(doc_type=["sop"]), use_reranker=False
    )

    assert [hit.doc_type for hit in result.hits] == ["sop"]


def test_mode_tidak_dikenal_ditolak(corpus) -> None:
    retriever = _retriever(corpus, dense_order=["sku::a"])
    with pytest.raises(ValueError):
        retriever.search("apa saja", mode="bm25")  # type: ignore[arg-type]


def test_top_k_membatasi_hasil(corpus) -> None:
    retriever = _retriever(corpus, dense_order=["sku::a", "sku::b", "sop::7"])
    assert len(retriever.search("sku", top_k=2, use_reranker=False).hits) == 2


def test_get_reranker_jenis() -> None:
    assert isinstance(get_reranker(Settings(reranker_model="lexical")), LexicalReranker)
    assert isinstance(get_reranker(Settings(reranker_model="none")), NoReranker)
