"""Integration test kualitas retrieval terhadap golden dataset.

Ambang di bawah ini diukur pada korpus `data/raw` dengan embedder lokal
(hashing deterministik) dan reranker `lexical`, yaitu konfigurasi yang berjalan
tanpa kredensial. Dengan `text-embedding-3-small` + `bge-reranker-base` angka
dense-only dapat berbeda; karena itu tes mengunci *selisih* dense vs hybrid,
bukan angka absolut dense.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
GOLDEN = ROOT / "data" / "eval" / "golden_dataset.json"


def _load() -> list[dict]:
    return json.loads(GOLDEN.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def dataset() -> list[dict]:
    return _load()


def _expected(item: dict) -> list[str]:
    exp = item["expected_sku_or_pasal"]
    if exp is None:
        return []
    return exp if isinstance(exp, list) else [exp]


def _hit(item: dict, hits) -> bool:
    """True bila dokumen/pasal yang diharapkan ada di hasil."""
    for expected in _expected(item):
        if expected.startswith("Pasal") and "Ayat" in expected:
            if any(h.doc_type == "regulasi" and expected.lower() in h.section_ref.lower() for h in hits):
                return True
        elif any(h.source_doc == expected for h in hits):
            return True
    return False


def _recall(state, dataset, mode: str, use_reranker: bool, top_k: int = 6) -> tuple[int, int, list[str]]:
    items = [d for d in dataset if _expected(d)]
    hits_ok = 0
    misses: list[str] = []
    for item in items:
        result = state.retriever.search(item["question"], top_k=top_k, mode=mode, use_reranker=use_reranker)
        if _hit(item, result.hits):
            hits_ok += 1
        else:
            misses.append(item["id"])
    return hits_ok, len(items), misses


def test_golden_dataset_lengkap(dataset) -> None:
    assert len(dataset) >= 20
    assert {d["category"] for d in dataset} == {
        "sku_lookup",
        "sop_gudang",
        "audit_pajak",
        "negative_unanswerable",
    }
    for item in dataset:
        assert item["question"].strip()
        assert item["ground_truth"].strip()


def test_hybrid_dan_reranker_menemukan_seluruh_jawaban(state, dataset) -> None:
    ok, total, misses = _recall(state, dataset, "hybrid", True, top_k=6)
    assert ok == total, f"hybrid+reranker gagal pada {misses}"


def test_sparse_bm25_kuat_pada_kode_dan_pasal(state, dataset) -> None:
    ok, total, misses = _recall(state, dataset, "sparse", False, top_k=6)
    assert ok == total, f"BM25 gagal pada {misses}"


def test_dense_only_melewatkan_kode_sku_alfanumerik(state, dataset) -> None:
    ok, total, misses = _recall(state, dataset, "dense", False, top_k=6)
    assert misses, "dense-only diharapkan melewatkan setidaknya satu kode SKU"
    assert ok < total


def test_hybrid_mengalahkan_dense_only(state, dataset) -> None:
    dense_ok, total, _ = _recall(state, dataset, "dense", False, top_k=6)
    hybrid_ok, _, _ = _recall(state, dataset, "hybrid", True, top_k=6)
    assert hybrid_ok > dense_ok
    assert hybrid_ok / total >= 0.95


def test_metadata_filter_membatasi_hasil(state) -> None:
    from src.schemas import MetadataFilter

    result = state.retriever.search(
        "toleransi selisih kuantitas",
        top_k=5,
        filters=MetadataFilter(doc_type=["regulasi"]),
        use_reranker=False,
    )
    assert result.hits
    assert {h.doc_type for h in result.hits} == {"regulasi"}


def test_sitasi_berasal_dari_konteks(state, dataset) -> None:
    items = [d for d in dataset if d["category"] != "negative_unanswerable"][:6]
    for item in items:
        response = state.answerer.answer(item["question"])
        assert response.refused is False, item["question"]
        context_chunks = {h.chunk_id for h in response.context}
        for citation in response.citations:
            assert citation.chunk_id in context_chunks
