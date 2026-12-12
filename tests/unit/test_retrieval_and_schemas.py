"""Unit test untuk retrieval inti dan kontrak skema HTTP.

Fokus:
- kalkulasi Reciprocal Rank Fusion (weighted, tie-break, validasi k),
- tokenizer BM25 yang mempertahankan tanda hubung kode SKU,
- parser + chunker (satu chunk per SKU, metadata wajib, section per pasal),
- validasi skema Pydantic request/response Task 3.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from src.api.schemas import (
    AuditQueryRequest,
    CitationItem,
    EvaluateRequest,
    IngestRequest,
)
from src.ingestion.parser_chunker import load_chunks, tokenize
from src.retrieval.hybrid_retriever import reciprocal_rank_fusion
from src.schemas import MetadataFilter, SearchHit

DATA_RAW = Path(__file__).resolve().parents[2] / "data" / "raw"


# --------------------------------------------------------------------------- #
# RRF
# --------------------------------------------------------------------------- #
class TestReciprocalRankFusion:
    def test_single_list_mengikuti_formula_1_per_k_plus_rank(self) -> None:
        fused = reciprocal_rank_fusion({"dense": ["a", "b", "c"]}, {"dense": 1.0}, k=60)
        assert [chunk for chunk, _ in fused] == ["a", "b", "c"]
        assert fused[0][1] == pytest.approx(1 / 61)
        assert fused[1][1] == pytest.approx(1 / 62)
        assert fused[2][1] == pytest.approx(1 / 63)

    def test_dokumen_di_dua_sumber_menjumlahkan_skor(self) -> None:
        fused = dict(
            reciprocal_rank_fusion(
                {"dense": ["a", "b"], "sparse": ["b", "a"]},
                {"dense": 1.0, "sparse": 1.0},
                k=60,
            )
        )
        expected_a = 1 / 61 + 1 / 62
        expected_b = 1 / 62 + 1 / 61
        assert fused["a"] == pytest.approx(expected_a)
        assert fused["b"] == pytest.approx(expected_b)

    def test_bobot_mengubah_urutan(self) -> None:
        fused = reciprocal_rank_fusion(
            {"dense": ["d1", "d2"], "sparse": ["s1", "s2"]},
            {"dense": 1.0, "sparse": 5.0},
            k=60,
        )
        assert fused[0][0] == "s1"
        assert fused[0][1] == pytest.approx(5 / 61)

    def test_bobot_nol_mengabaikan_sumber(self) -> None:
        fused = reciprocal_rank_fusion(
            {"dense": ["a"], "sparse": ["b"]},
            {"dense": 1.0, "sparse": 0.0},
            k=60,
        )
        assert [chunk for chunk, _ in fused] == ["a"]

    def test_tie_break_deterministik_berdasarkan_chunk_id(self) -> None:
        fused = reciprocal_rank_fusion({"dense": ["z", "a"], "sparse": ["a", "z"]}, {"dense": 1.0, "sparse": 1.0})
        assert [chunk for chunk, score in fused] == ["a", "z"]
        assert fused[0][1] == pytest.approx(fused[1][1])
        # urutan stabil meski input dibalik
        again = reciprocal_rank_fusion({"sparse": ["a", "z"], "dense": ["z", "a"]}, {"dense": 1.0, "sparse": 1.0})
        assert [chunk for chunk, _ in again] == ["a", "z"]

    def test_k_tidak_valid_ditolak(self) -> None:
        with pytest.raises(ValueError):
            reciprocal_rank_fusion({"dense": ["a"]}, {"dense": 1.0}, k=0)

    def test_bobot_negatif_diperlakukan_sebagai_penalti(self) -> None:
        # Bobot negatif tidak dilarang oleh fungsi murni; pastikan tidak crash dan
        # dokumen dari sumber berbobot negatif turun peringkat.
        fused = reciprocal_rank_fusion(
            {"dense": ["a"], "sparse": ["b"]},
            {"dense": 1.0, "sparse": -1.0},
            k=60,
        )
        assert [chunk for chunk, _ in fused] == ["a", "b"]


# --------------------------------------------------------------------------- #
# Tokenizer BM25
# --------------------------------------------------------------------------- #
class TestSkuTokenizer:
    def test_kode_sku_dengan_hyphen_tetap_satu_token(self) -> None:
        tokens = tokenize("SKU-ELC-8849-B")
        assert tokens == ["sku-elc-8849-b"]

    def test_beberapa_sku_dalam_satu_kalimat(self) -> None:
        tokens = tokenize("Bandingkan SKU-ELC-8849-B dengan SKU-ELC-8849-C.")
        assert "sku-elc-8849-b" in tokens
        assert "sku-elc-8849-c" in tokens
        assert len([t for t in tokens if t.startswith("sku-")]) == 2

    def test_huruf_kecil_dan_tanda_baca_dibuang(self) -> None:
        tokens = tokenize("Toleransi 2% (retur), GRN-2026/001!")
        assert "2" in tokens
        assert "grn-2026" in tokens
        assert all(t == t.lower() for t in tokens)

    def test_bm25_menemukan_sku_persis_di_peringkat_pertama(self, state) -> None:  # noqa: ANN001
        hits = state.retriever._bm25.search("SKU-ELC-8849-C", top_k=3)  # noqa: SLF001
        assert hits, "BM25 tidak mengembalikan hasil"
        top_chunk_id = hits[0][0]
        chunk = state.retriever.chunk(top_chunk_id)
        assert chunk is not None
        assert chunk.sku_code == "SKU-ELC-8849-C"

    def test_bm25_tidak_tertukar_sku_kembar(self, state) -> None:  # noqa: ANN001
        hits = state.retriever._bm25.search("SKU-MCH-1025-A", top_k=3)  # noqa: SLF001
        top = state.retriever.chunk(hits[0][0])
        assert top is not None and top.sku_code == "SKU-MCH-1025-A"


# --------------------------------------------------------------------------- #
# Parser & chunker
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="module")
def chunks():
    return load_chunks(DATA_RAW, max_chars=900, overlap_chars=80)


class TestParserChunker:
    def test_jumlah_chunk_per_doc_type(self, chunks) -> None:  # noqa: ANN001
        counts: dict[str, int] = {}
        for chunk in chunks:
            counts[chunk.doc_type] = counts.get(chunk.doc_type, 0) + 1
        assert counts["sku"] == 40
        assert counts["sop"] >= 10
        assert counts["regulasi"] >= 10
        assert len(chunks) == sum(counts.values())

    def test_setiap_sku_tepat_satu_chunk_utuh(self, chunks) -> None:  # noqa: ANN001
        sku_chunks = [c for c in chunks if c.doc_type == "sku"]
        codes = [c.sku_code for c in sku_chunks]
        assert len(codes) == len(set(codes)) == 40
        target = next(c for c in sku_chunks if c.sku_code == "SKU-ELC-8849-B")
        assert "Modul PLC Digital Input 16 Kanal" in target.text
        assert "24 VDC" in target.text
        assert "WH-JKT-01-A-02-01" in target.text

    def test_metadata_wajib_ada_dan_unik(self, chunks) -> None:  # noqa: ANN001
        ids = [c.chunk_id for c in chunks]
        assert len(ids) == len(set(ids))
        for chunk in chunks:
            assert chunk.chunk_id
            assert chunk.doc_type in {"sku", "sop", "regulasi"}
            assert chunk.source_doc
            assert chunk.section_ref
            # Katalog SKU adalah snapshot tanpa tanggal berlaku; dokumen SOP dan
            # regulasi wajib membawa effective_date untuk audit versi.
            if chunk.doc_type in {"sop", "regulasi"}:
                assert chunk.effective_date, f"{chunk.chunk_id} tanpa effective_date"

    def test_dokumen_markdown_dipecah_per_pasal(self, chunks) -> None:  # noqa: ANN001
        pasal = [c for c in chunks if c.doc_type == "regulasi"]
        refs = {c.section_ref for c in pasal}
        assert any(ref.startswith("Pasal 12") for ref in refs)
        target = next(c for c in pasal if c.section_ref == "Pasal 12 Ayat 3")
        assert target.source_doc == "REG-PJK-2026"
        assert "3 (tiga) bulan" in target.text

    def test_section_sop_dan_tanggal_efektif(self, chunks) -> None:  # noqa: ANN001
        sop = [c for c in chunks if c.doc_type == "sop"]
        assert {c.source_doc for c in sop} == {"SOP-WH-001", "SOP-WH-002"}
        for chunk in sop:
            assert chunk.effective_date in {"2026-01-15", "2026-02-01"}
        assert any("2%" in c.text for c in sop)

    def test_tidak_ada_chunk_kosong(self, chunks) -> None:  # noqa: ANN001
        for chunk in chunks:
            assert chunk.text.strip()
            assert len(tokenize(chunk.text)) >= 5


# --------------------------------------------------------------------------- #
# Skema Pydantic
# --------------------------------------------------------------------------- #
class TestHttpSchemas:
    def test_request_minimal_memakai_default(self) -> None:
        req = AuditQueryRequest(question="Berapa toleransi selisih kuantitas?")
        assert req.top_k == 6
        assert req.mode == "hybrid"
        assert req.use_reranker is True
        assert req.doc_type is None
        assert req.to_filters() is None

    def test_spasi_berlebih_dinormalisasi(self) -> None:
        req = AuditQueryRequest(question="  Berapa    toleransi   selisih?  ")
        assert req.question == "Berapa toleransi selisih?"

    def test_pertanyaan_terlalu_pendek_ditolak(self) -> None:
        with pytest.raises(ValidationError):
            AuditQueryRequest(question="  a ")

    @pytest.mark.parametrize("top_k", [0, 13, -1])
    def test_top_k_di_luar_batas_ditolak(self, top_k: int) -> None:
        with pytest.raises(ValidationError):
            AuditQueryRequest(question="Berapa toleransi selisih kuantitas?", top_k=top_k)

    def test_field_asing_ditolak(self) -> None:
        with pytest.raises(ValidationError):
            AuditQueryRequest(question="Berapa toleransi selisih?", api_key="x")  # type: ignore[call-arg]

    def test_sku_dinormalisasi_ke_huruf_besar(self) -> None:
        req = AuditQueryRequest(question="Cek SKU ini", sku_code=" sku-elc-8849-b ")
        assert req.sku_code == "SKU-ELC-8849-B"
        filters = req.to_filters()
        assert isinstance(filters, MetadataFilter)
        assert filters.sku_code == ["SKU-ELC-8849-B"]

    def test_doc_type_tidak_dikenal_ditolak(self) -> None:
        with pytest.raises(ValidationError):
            AuditQueryRequest(question="Cek dokumen", doc_type=["email"])  # type: ignore[list-item]

    def test_filter_doc_type_dan_sku_berlaku_bersama(self) -> None:
        req = AuditQueryRequest(question="Cek SKU", doc_type=["sku"], sku_code="sku-mch-1024-a")
        filters = req.to_filters()
        assert filters is not None
        assert filters.doc_type == ["sku"]
        assert filters.sku_code == ["SKU-MCH-1024-A"]

    def test_citation_item_menyimpan_empat_skor(self) -> None:
        hit = SearchHit(
            chunk_id="sku::sku-elc-8849-b",
            source_doc="SKU-ELC-8849-B",
            doc_type="sku",
            title="Profil SKU",
            text="isi",
            section_ref="Profil SKU",
            sku_code="SKU-ELC-8849-B",
            vector_score=0.81,
            bm25_score=12.5,
            rrf_score=0.032,
            rerank_score=0.77,
        )
        item = CitationItem.from_hit(hit, "cuplikan")
        assert item.vector_score == 0.81
        assert item.bm25_score == 12.5
        assert item.rrf_score == 0.032
        assert item.rerank_score == 0.77
        assert item.snippet == "cuplikan"

    def test_citation_item_tanpa_snippet_ditolak(self) -> None:
        with pytest.raises(ValidationError):
            CitationItem(
                chunk_id="c1",
                source_doc="SOP-WH-001",
                section_ref="Bagian 1",
                doc_type="sop",
            )  # type: ignore[call-arg]

    def test_ingest_dan_evaluate_default(self) -> None:
        assert IngestRequest().rebuild is True
        assert EvaluateRequest().top_k == 4
        assert EvaluateRequest().include_generation is True
        with pytest.raises(ValidationError):
            EvaluateRequest(top_k=0)
