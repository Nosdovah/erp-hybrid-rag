"""Unit test skema, sitasi, dan guardrail anti-halusinasi."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from src.generation.answerer import guard_reason
from src.generation.citations import audit_citations, extract_markers, marker_for, strip_invalid_markers
from src.schemas import DocumentChunk, MetadataFilter, SearchHit


def _hit(doc_type: str, doc_id: str, section: str | None, text: str, sku: str | None = None) -> SearchHit:
    return SearchHit(
        chunk_id=f"{doc_id}::{section or 'x'}",
        source_doc=doc_id,
        doc_type=doc_type,  # type: ignore[arg-type]
        title=f"{doc_id} title",
        text=text,
        section_ref=section or "",
        sku_code=sku,
    )


# ---------------- skema ----------------
def test_chunk_text_kosong_ditolak() -> None:
    with pytest.raises(ValidationError):
        DocumentChunk(
            chunk_id="x::1",
            doc_type="sop",
            source_doc="SOP-WH-001",
            section_ref="Bagian 1",
            text="   ",
        )


def test_metadata_wajib_chunk() -> None:
    chunk = DocumentChunk(
        chunk_id="sku::sku-elc-8849-b",
        doc_type="sku",
        source_doc="SKU-ELC-8849-B",
        section_ref="Profil SKU",
        text="Kode SKU: SKU-ELC-8849-B",
        sku_code="SKU-ELC-8849-B",
    )
    assert chunk.doc_id == "SKU-ELC-8849-B"
    assert chunk.section == "Profil SKU"
    meta = chunk.to_metadata()
    assert meta["doc_type"] == "sku"
    assert meta["sku_code"] == "SKU-ELC-8849-B"


def test_metadata_filter_predikat() -> None:
    flt = MetadataFilter(doc_type=["sop"], source_doc=["SOP-WH-001"], effective_date_gte="2026-01-01")
    pred = flt.to_predicate()
    assert pred["doc_type"] == ["sop"]
    assert "effective_date_gte" not in pred
    assert not flt.is_empty()


def test_metadata_filter_kosong() -> None:
    assert MetadataFilter().is_empty()


def test_filter_matches_chunk() -> None:
    chunk = DocumentChunk(
        chunk_id="sop::sop-wh-002::bagian-7",
        doc_type="sop",
        source_doc="SOP-WH-002",
        section_ref="Bagian 7",
        text="karantina maksimal 14 hari kalender",
        effective_date="2026-02-01",
    )
    assert MetadataFilter(doc_type=["sop"], source_doc=["SOP-WH-002"]).matches(chunk)
    assert not MetadataFilter(doc_type=["regulasi"]).matches(chunk)
    assert not MetadataFilter(effective_date_gte="2026-03-01").matches(chunk)


# ---------------- sitasi ----------------
def test_marker_per_tipe() -> None:
    assert marker_for(_hit("sku", "SKU-ELC-8849-B", "Profil SKU", "x")) == "[SKU-ELC-8849-B]"
    assert marker_for(_hit("sop", "SOP-WH-002", "Bagian 7", "x")) == "[SOP-WH-002 §7]"
    assert marker_for(_hit("regulasi", "REG-PJK-2026", "Pasal 12 Ayat 3", "x")) == "[REG-PJK-2026 Pasal 12 Ayat 3]"


def test_extract_markers_multi_kata() -> None:
    text = "Klaim 7 hari [SOP-WH-002 §Bagian 4]. Pajak 3 bulan [REG-PJK-2026 Pasal 12 Ayat 3]."
    assert extract_markers(text) == [
        "[SOP-WH-002 §Bagian 4]",
        "[REG-PJK-2026 Pasal 12 Ayat 3]",
    ]


def test_audit_memisahkan_sitasi_valid_dan_halusinasi() -> None:
    hits = [_hit("sop", "SOP-WH-002", "Bagian 7", "Karantina maksimal 14 hari kalender.")]
    answer = "Karantina 14 hari [SOP-WH-002 §7]. Bisa diperpanjang [SOP-XYZ-99 §9]."
    audit = audit_citations(answer, hits)

    assert [c.marker for c in audit.citations] == ["[SOP-WH-002 §7]"]
    assert audit.invalid_markers == ["[SOP-XYZ-99 §9]"]
    assert not audit.is_grounded


def test_strip_invalid_markers() -> None:
    cleaned = strip_invalid_markers("Fakta A [SOP-XYZ-99 §9].", ["[SOP-XYZ-99 §9]"])
    assert "[SOP-XYZ-99" not in cleaned
    assert "Fakta A" in cleaned


# ---------------- guardrail ----------------
def test_guard_kode_sku_tidak_ada() -> None:
    hits = [_hit("sku", "SKU-ELC-8849-B", "Profil SKU", "Kode SKU: SKU-ELC-8849-B", sku="SKU-ELC-8849-B")]
    reason = guard_reason("Berapa stok SKU-ELC-9999-Z?", hits)
    assert reason is not None and "SKU-ELC-9999-Z" in reason


def test_guard_entitas_di_luar_korpus() -> None:
    hits = [_hit("regulasi", "REG-PJK-2026", "Pasal 12 Ayat 3", "Pajak masukan dikreditkan 3 bulan.")]
    reason = guard_reason("Berapa tarif PPN di Singapura?", hits)
    assert reason is not None and "Singapura" in reason


def test_guard_lolos_untuk_pertanyaan_dalam_cakupan() -> None:
    hits = [_hit("regulasi", "REG-PJK-2026", "Pasal 18 Ayat 1", "Toleransi selisih 0.5% dari nilai persediaan.")]
    assert guard_reason("Berapa toleransi selisih stock opname?", hits) is None


def test_guard_tanpa_konteks() -> None:
    reason = guard_reason("Apa tarif PPN?", [])
    assert reason is not None
