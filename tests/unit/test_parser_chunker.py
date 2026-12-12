"""Unit test parser & chunker: integritas SKU, batas section, metadata wajib."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.ingestion.parser_chunker import (
    count_tokens,
    load_chunks,
    parse_markdown,
    parse_sku_catalog,
    slugify,
    split_text,
    tokenize,
)

RAW = Path(__file__).resolve().parents[2] / "data" / "raw"


@pytest.fixture(scope="module")
def chunks():
    return load_chunks(RAW, max_chars=900, overlap_chars=80)


# ---------------- tokenizer ----------------
def test_tokenizer_mempertahankan_kode_sku() -> None:
    tokens = tokenize("Cek SKU-ELC-8849-B dan SOP-WH-001 sekarang")
    assert "sku-elc-8849-b" in tokens
    assert "sop-wh-001" in tokens
    # tidak dipecah menjadi "sku", "elc", "8849", "b"
    assert "sku" not in tokens


def test_tokenizer_menangani_pasal() -> None:
    assert tokenize("Pasal 12 Ayat 3") == ["pasal", "12", "ayat", "3"]


# ---------------- katalog SKU ----------------
def test_satu_baris_sku_satu_chunk(chunks) -> None:
    sku_chunks = [c for c in chunks if c.doc_type == "sku"]
    assert len(sku_chunks) == 40
    assert len({c.chunk_id for c in sku_chunks}) == 40


def test_sku_chunk_utuh_dan_bermetadata(chunks) -> None:
    chunk = next(c for c in chunks if c.chunk_id == "sku::sku-elc-8849-b")
    assert chunk.source_doc == "SKU-ELC-8849-B"
    assert chunk.sku_code == "SKU-ELC-8849-B"
    assert chunk.section_ref == "Profil SKU"
    assert chunk.metadata["lokasi_rak"] == "WH-JKT-01-A-02-01"
    assert chunk.metadata["status_aktif"] == "Aktif"
    # kode, spesifikasi, dan satuan tetap dalam satu teks
    for expected in ("Kode SKU: SKU-ELC-8849-B", "Spesifikasi Teknis:", "Satuan: PCS"):
        assert expected in chunk.text
    assert chunk.token_count == count_tokens(chunk.text)


def test_sku_tidak_pernah_dipotong(tmp_path: Path) -> None:
    csv_path = tmp_path / "katalog_sku.csv"
    csv_path.write_text(
        "sku_code,nama_barang,kategori,spesifikasi_teknis,satuan,lokasi_rak,status_aktif\n"
        "SKU-TST-0001-A,Barang Uji,Elektronika Industri,"
        + "Spesifikasi panjang sekali; " * 60
        + ",PCS,WH-JKT-01-Z-99-01,Aktif\n",
        encoding="utf-8",
    )
    chunks = parse_sku_catalog(csv_path, max_chars=200)
    assert len(chunks) == 1
    assert len(chunks[0].text) > 200
    assert "SKU-TST-0001-A" in chunks[0].text


def test_kolom_hilang_ditolak(tmp_path: Path) -> None:
    csv_path = tmp_path / "katalog_sku.csv"
    csv_path.write_text("sku_code,nama_barang\nSKU-TST-0001-A,Barang\n", encoding="utf-8")
    with pytest.raises(ValueError, match="kolom wajib hilang"):
        parse_sku_catalog(csv_path)


# ---------------- SOP / regulasi ----------------
def test_sop_memiliki_dua_nomor_dokumen(chunks) -> None:
    sop_docs = {c.source_doc for c in chunks if c.doc_type == "sop"}
    assert sop_docs == {"SOP-WH-001", "SOP-WH-002"}


def test_tanggal_efektif_berbeda_per_sop(chunks) -> None:
    wh1 = {c.effective_date for c in chunks if c.source_doc == "SOP-WH-001"}
    wh2 = {c.effective_date for c in chunks if c.source_doc == "SOP-WH-002"}
    assert wh1 == {"2026-01-15"}
    assert wh2 == {"2026-02-01"}


def test_section_ref_sop_berupa_bagian(chunks) -> None:
    refs = {c.section_ref for c in chunks if c.source_doc == "SOP-WH-001"}
    assert "Bagian 7" in refs
    assert "Pendahuluan" in refs
    assert all(len(ref) < 80 for ref in refs)


def test_regulasi_memakai_nomor_pasal(chunks) -> None:
    refs = {c.section_ref for c in chunks if c.doc_type == "regulasi"}
    assert {"Pasal 12 Ayat 3", "Pasal 18 Ayat 1", "Pasal 22 Ayat 1"} <= refs
    assert "Lampiran A" in refs


def test_regulasi_tanggal_efektif(chunks) -> None:
    dates = {c.effective_date for c in chunks if c.doc_type == "regulasi"}
    assert dates == {"2026-03-01"}


def test_setiap_chunk_punya_metadata_wajib(chunks) -> None:
    for chunk in chunks:
        assert chunk.chunk_id
        assert chunk.doc_type in {"sku", "sop", "regulasi"}
        assert chunk.source_doc
        assert chunk.section_ref
        assert chunk.text.strip()
        if chunk.doc_type == "sku":
            assert chunk.sku_code
        else:
            assert chunk.effective_date is not None


# ---------------- utilitas ----------------
def test_split_text_tidak_memotong_baris() -> None:
    lines = [f"- Butir {i} dengan isi panjang untuk menguji pemotongan baris." for i in range(40)]
    text = "\n".join(lines)
    parts = split_text(text, max_chars=400, overlap_chars=50)
    assert len(parts) > 1
    for part in parts:
        for line in part.split("\n"):
            if line.startswith("- Butir"):
                assert line.endswith("baris.")


def test_split_pendek_tidak_dipecah() -> None:
    assert split_text("satu baris pendek", max_chars=500) == ["satu baris pendek"]


def test_slugify() -> None:
    assert slugify("Pasal 12 Ayat 3") == "pasal-12-ayat-3"
    assert slugify("SOP-WH-001") == "sop-wh-001"
