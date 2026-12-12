"""Unit test indexer: BM25 (persistensi + filter), dense lokal, filter Pinecone."""

from __future__ import annotations

import numpy as np
import pytest

from src.ingestion.indexer import (
    BM25Index,
    LocalDenseIndex,
    _pinecone_filter,
    _l2_normalize,
)
from src.schemas import DocumentChunk, MetadataFilter


def _chunk(chunk_id: str, text: str, doc_type: str = "sku", **extra) -> DocumentChunk:
    return DocumentChunk(
        chunk_id=chunk_id,
        doc_type=doc_type,  # type: ignore[arg-type]
        source_doc=extra.pop("source_doc", chunk_id),
        section_ref=extra.pop("section_ref", "Profil SKU"),
        text=text,
        title=chunk_id,
        sku_code=extra.pop("sku_code", None),
        effective_date=extra.pop("effective_date", None),
        metadata=extra,
    )


@pytest.fixture()
def chunks() -> list[DocumentChunk]:
    return [
        _chunk("sku::sku-aaa-0001-a", "Kode SKU: SKU-AAA-0001-A\nSpesifikasi Teknis: tegangan 24 VDC", sku_code="SKU-AAA-0001-A"),
        _chunk("sku::sku-aaa-0002-b", "Kode SKU: SKU-AAA-0002-B\nSpesifikasi Teknis: tegangan 12 VDC", sku_code="SKU-AAA-0002-B"),
        _chunk(
            "sop::sop-wh-001::bagian-7",
            "[SOP-WH-001] Bagian 7\ntoleransi selisih kuantitas 2% dari surat jalan",
            doc_type="sop",
            source_doc="SOP-WH-001",
            section_ref="Bagian 7",
            effective_date="2026-01-15",
        ),
    ]


# ---------------- BM25 ----------------
def test_bm25_menemukan_kode_sku_persis(chunks) -> None:
    index = BM25Index.build(chunks)
    hits = index.search("SKU-AAA-0001-A", top_k=3)
    assert hits[0][0] == "sku::sku-aaa-0001-a"
    assert hits[0][1] > 0


def test_bm25_roundtrip_pickle(chunks, tmp_path) -> None:
    index = BM25Index.build(chunks)
    path = tmp_path / "bm25_index.pkl"
    index.save(path)

    loaded = BM25Index.load(path)
    assert loaded.size == 3
    assert loaded.chunks[0].chunk_id == "sku::sku-aaa-0001-a"
    assert loaded.search("SKU-AAA-0002-B", top_k=1)[0][0] == "sku::sku-aaa-0002-b"


def test_bm25_filter_doc_type(chunks) -> None:
    index = BM25Index.build(chunks)
    hits = index.search("toleransi selisih", top_k=5, filters=MetadataFilter(doc_type=["sop"]))
    assert [chunk_id for chunk_id, _ in hits] == ["sop::sop-wh-001::bagian-7"]


def test_bm25_filter_menyingkirkan_non_sop(chunks) -> None:
    index = BM25Index.build(chunks)
    hits = index.search("SKU-AAA-0001-A", top_k=5, filters=MetadataFilter(doc_type=["sop"]))
    assert hits == []


def test_bm25_query_tanpa_token(chunks) -> None:
    index = BM25Index.build(chunks)
    assert index.search("   ", top_k=3) == []


# ---------------- dense lokal ----------------
def test_local_dense_cosine_dan_filter(chunks) -> None:
    vectors = _l2_normalize(
        np.array(
            [
                [1.0, 0.0, 0.0],
                [0.0, 1.0, 0.0],
                [0.0, 0.0, 1.0],
            ],
            dtype=np.float32,
        )
    )
    index = LocalDenseIndex.from_chunks(chunks, vectors)
    hits = index.search(np.array([1.0, 0.0, 0.0], dtype=np.float32), top_k=2)
    assert hits[0][0] == "sku::sku-aaa-0001-a"
    assert hits[0][1] == pytest.approx(1.0, abs=1e-5)

    filtered = index.search(
        np.array([1.0, 0.0, 0.0], dtype=np.float32),
        top_k=2,
        filters=MetadataFilter(doc_type=["sop"]),
    )
    assert [chunk_id for chunk_id, _ in filtered] == ["sop::sop-wh-001::bagian-7"]


def test_local_dense_roundtrip(chunks, tmp_path) -> None:
    vectors = _l2_normalize(np.eye(3, dtype=np.float32))
    index = LocalDenseIndex.from_chunks(chunks, vectors)
    path = tmp_path / "dense_index.npz"
    index.save(path)

    loaded = LocalDenseIndex.load(path, {c.chunk_id: c for c in chunks})
    assert loaded.ids == index.ids
    assert np.allclose(loaded.vectors, index.vectors)


# ---------------- filter Pinecone ----------------
def test_filter_pinecone_tunggal() -> None:
    result = _pinecone_filter(MetadataFilter(doc_type=["sop"]))
    assert result == {"doc_type": {"$in": ["sop"]}}


def test_filter_pinecone_gabungan() -> None:
    result = _pinecone_filter(
        MetadataFilter(doc_type=["regulasi"], effective_date_gte="2026-01-01")
    )
    assert result == {
        "$and": [
            {"doc_type": {"$in": ["regulasi"]}},
            {"effective_date": {"$gte": "2026-01-01"}},
        ]
    }


def test_filter_pinecone_kosong() -> None:
    assert _pinecone_filter(None) is None
    assert _pinecone_filter(MetadataFilter()) is None
