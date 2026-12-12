"""Parser dan chunker sadar-struktur untuk korpus ERP.

Dua bentuk sumber, dua strategi:

1. `katalog_sku.csv` -> **satu chunk utuh per SKU**. Kode SKU, spesifikasi, satuan,
   lokasi rak, dan status tidak pernah dipisah karena chunk yang terpotong membuat
   kode alfanumerik kehilangan konteks dan mudah tertukar dengan SKU mirip.
2. `sop_gudang_penerimaan_retur.md` dan `regulasi_pajak_audit_erp.md` -> chunk per
   heading/pasal. Setiap chunk membawa identitas dokumen dan nomor bagian di dalam
   teksnya sehingga tetap bisa dikutip saat berdiri sendiri.

Metadata wajib pada setiap chunk:
`chunk_id`, `doc_type` (sku|sop|regulasi), `sku_code`, `source_doc`,
`section_ref`, `effective_date`.
"""

from __future__ import annotations

import csv
import logging
import re
from collections import Counter
from pathlib import Path
from typing import Iterable, Literal

from src.schemas import DocumentChunk, DocType

logger = logging.getLogger(__name__)

# Tokenizer dipakai BM25 dan guardrail. Tanda hubung dipertahankan supaya
# "SKU-ELC-8849-B" menjadi satu token, bukan empat token terpisah yang membuat
# BM25 kehilangan presisi pada kode alfanumerik.
TOKEN_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
HEADING_RE = re.compile(r"^(#{1,3})\s+(.+?)\s*$")
META_RE = re.compile(r"^-\s+\*\*(.+?)\*\*:\s*(.+?)\s*$")
PASAL_RE = re.compile(r"^(Pasal\s+\d+[A-Z]?(?:\s+Ayat\s+\d+)?)", re.IGNORECASE)
SOP_HEADING_RE = re.compile(r"^(SOP-[A-Z]{2}-\d{3})")
SOP_BAGIAN_RE = re.compile(r"^(\d+(?:\.\d+)*)\.?\s+(.+)$")

INDONESIAN_MONTHS = {
    "januari": 1, "februari": 2, "maret": 3, "april": 4, "mei": 5, "juni": 6,
    "juli": 7, "agustus": 8, "september": 9, "oktober": 10, "november": 11, "desember": 12,
}

DATE_RE = re.compile(r"(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})")

CSV_COLUMNS = (
    "sku_code", "nama_barang", "kategori", "spesifikasi_teknis",
    "satuan", "lokasi_rak", "status_aktif",
)


# --------------------------------------------------------------------------- #
# Utilitas teks
# --------------------------------------------------------------------------- #
def tokenize(text: str) -> list[str]:
    """Tokenisasi huruf kecil yang mempertahankan tanda hubung pada kode."""
    return TOKEN_RE.findall(text.lower())


def slugify(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def count_tokens(text: str) -> int:
    return len(tokenize(text))


def split_text(text: str, max_chars: int, overlap_chars: int = 80) -> list[str]:
    """Pecah teks panjang di batas baris, bukan di tengah kalimat.

    Overlap diambil dari ekor potongan sebelumnya agar konteks kalimat yang
    melewati batas tidak hilang.
    """
    text = text.strip()
    if len(text) <= max_chars:
        return [text] if text else []

    lines = [ln for ln in text.split("\n") if ln.strip()]
    parts: list[str] = []
    current: list[str] = []
    length = 0

    for line in lines:
        # Baris tunggal yang lebih panjang dari batas: potong di spasi terdekat.
        if len(line) > max_chars:
            if current:
                parts.append("\n".join(current).strip())
                current, length = [], 0
            start = 0
            while start < len(line):
                end = min(start + max_chars, len(line))
                if end < len(line):
                    space = line.rfind(" ", start, end)
                    if space > start:
                        end = space
                parts.append(line[start:end].strip())
                start = end if end > start else end + 1
            continue

        if length + len(line) + 1 > max_chars and current:
            chunk = "\n".join(current).strip()
            parts.append(chunk)
            tail = chunk[-overlap_chars:].lstrip() if overlap_chars else ""
            current = [tail] if tail else []
            length = len(tail)
        current.append(line)
        length += len(line) + 1

    if current:
        parts.append("\n".join(current).strip())
    return [p for p in parts if p]


def _iso_date(day: str, month_name: str, year: str) -> str | None:
    month = INDONESIAN_MONTHS.get(month_name.lower())
    if not month:
        return None
    return f"{int(year):04d}-{month:02d}-{int(day):02d}"


def _first_date(text: str) -> str | None:
    match = DATE_RE.search(text)
    if not match:
        return None
    return _iso_date(match.group(1), match.group(2), match.group(3))


def _read_meta_block(lines: Iterable[str]) -> dict[str, str]:
    """Baca baris `- **Key**: value` pada kepala dokumen."""
    meta: dict[str, str] = {}
    for line in lines:
        match = META_RE.match(line.strip())
        if match:
            meta[match.group(1).strip().lower()] = match.group(2).strip()
    return meta


def _dedupe(chunks: list[DocumentChunk]) -> list[DocumentChunk]:
    seen: dict[str, DocumentChunk] = {}
    for chunk in chunks:
        if chunk.chunk_id in seen:
            raise ValueError(f"chunk_id duplikat: {chunk.chunk_id}")
        seen[chunk.chunk_id] = chunk
    return list(seen.values())


# --------------------------------------------------------------------------- #
# Katalog SKU
# --------------------------------------------------------------------------- #
def _sku_text(row: dict[str, str], source_file: str, line_no: int) -> str:
    return "\n".join(
        [
            f"Kode SKU: {row['sku_code']}",
            f"Nama Barang: {row['nama_barang']}",
            f"Kategori: {row['kategori']}",
            f"Spesifikasi Teknis: {row['spesifikasi_teknis']}",
            f"Satuan: {row['satuan']}",
            f"Lokasi Rak: {row['lokasi_rak']}",
            f"Status Aktif: {row['status_aktif']}",
            f"Sumber: {source_file} baris {line_no}",
        ]
    )


def parse_sku_catalog(csv_path: Path, max_chars: int = 900) -> list[DocumentChunk]:
    """Satu baris SKU = satu chunk. `max_chars` sengaja tidak dipakai memotong."""
    if not csv_path.exists():
        raise FileNotFoundError(f"katalog SKU tidak ditemukan: {csv_path}")

    chunks: list[DocumentChunk] = []
    with csv_path.open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        missing = [c for c in CSV_COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"kolom wajib hilang pada {csv_path.name}: {missing}")

        for line_no, row in enumerate(reader, start=2):
            code = (row.get("sku_code") or "").strip()
            if not code:
                continue
            empty = [c for c in CSV_COLUMNS if not (row.get(c) or "").strip()]
            if empty:
                raise ValueError(f"baris {line_no} ({code}) punya kolom kosong: {empty}")

            text = _sku_text(row, csv_path.name, line_no)
            if len(text) > max_chars:
                logger.warning("SKU %s melebihi %d karakter; tetap disimpan utuh", code, max_chars)

            chunks.append(
                DocumentChunk(
                    chunk_id=f"sku::{code.lower()}",
                    doc_type="sku",
                    source_doc=code,
                    section_ref="Profil SKU",
                    text=text,
                    title=row["nama_barang"].strip(),
                    sku_code=code,
                    effective_date=None,
                    token_count=count_tokens(text),
                    metadata={
                        "kategori": row["kategori"].strip(),
                        "satuan": row["satuan"].strip(),
                        "lokasi_rak": row["lokasi_rak"].strip(),
                        "status_aktif": row["status_aktif"].strip(),
                        "source_file": csv_path.name,
                    },
                )
            )

    logger.info("katalog: %d chunk SKU dari %s", len(chunks), csv_path.name)
    return _dedupe(chunks)


# --------------------------------------------------------------------------- #
# SOP dan regulasi (markdown)
# --------------------------------------------------------------------------- #
def _section_ref(doc_type: DocType, heading: str, current_sop: str | None) -> str:
    if doc_type == "regulasi":
        pasal = PASAL_RE.match(heading)
        if pasal:
            return pasal.group(1).strip()
        lampiran = re.match(r"^(Lampiran\s+[A-Z])", heading)
        if lampiran:
            return lampiran.group(1)
        return heading.split("—", 1)[0].strip()

    # SOP: heading tingkat 3 bernomor -> "Bagian N".
    bagian = SOP_BAGIAN_RE.match(heading)
    if bagian and current_sop:
        return f"Bagian {bagian.group(1)}"
    if SOP_HEADING_RE.match(heading):
        return "Pendahuluan"
    return heading.split("—", 1)[0].strip()


def parse_markdown(
    path: Path,
    doc_type: Literal["sop", "regulasi"],
    max_chars: int = 900,
    overlap_chars: int = 80,
) -> list[DocumentChunk]:
    """Pecah dokumen markdown per heading; setiap chunk menyimpan identitas bagian."""
    if not path.exists():
        raise FileNotFoundError(f"dokumen tidak ditemukan: {path}")

    text = path.read_text(encoding="utf-8")
    lines = text.split("\n")
    meta = _read_meta_block(lines)

    title = next((ln.lstrip("# ").strip() for ln in lines if ln.startswith("# ")), path.stem)
    declared_ids = meta.get("id dokumen", "")
    default_doc_id = re.split(r"\s+dan\s+|;", declared_ids)[0].strip() or path.stem

    # Tanggal efektif: SOP punya tanggal berbeda per nomor dokumen.
    doc_dates: dict[str, str | None] = {}
    tanggal_meta = meta.get("tanggal berlaku", "")
    for match in re.finditer(
        r"(SOP-[A-Z]{2}-\d{3})[^;]*?(\d{1,2}\s+[A-Za-z]+\s+\d{4})", tanggal_meta
    ):
        parsed = _first_date(match.group(2))
        if parsed:
            doc_dates[match.group(1)] = parsed
    generic_date = _first_date(tanggal_meta)

    if not doc_dates and not generic_date:
        raise ValueError(f"tanggal berlaku tidak bisa dibaca dari {path.name}: {tanggal_meta!r}")

    chunks: list[DocumentChunk] = []
    current_sop: str | None = None
    current_doc_id = default_doc_id
    current_heading = ""
    current_ref = ""
    buffer: list[str] = []

    def flush() -> None:
        body = "\n".join(buffer).strip()
        if not body:
            return
        doc_id = current_sop or current_doc_id
        effective = doc_dates.get(doc_id) or generic_date
        header = f"[{doc_id}] {current_ref}"
        full = f"{header}\n{body}"
        if effective:
            full += f"\n\nBerlaku: {effective}"

        parts = split_text(full, max_chars=max_chars, overlap_chars=overlap_chars)
        base_id = f"{doc_type}::{slugify(doc_id)}::{slugify(current_ref)}"
        for index, part in enumerate(parts, start=1):
            chunk_id = base_id if len(parts) == 1 else f"{base_id}::p{index}"
            chunks.append(
                DocumentChunk(
                    chunk_id=chunk_id,
                    doc_type=doc_type,  # type: ignore[arg-type]
                    source_doc=doc_id,
                    section_ref=current_ref,
                    text=part,
                    title=title,
                    sku_code=None,
                    effective_date=effective,
                    token_count=count_tokens(part),
                    metadata={
                        "source_file": path.name,
                        "heading": current_heading,
                        "part": index,
                        "parts": len(parts),
                    },
                )
            )

    for line in lines:
        heading_match = HEADING_RE.match(line)
        if not heading_match:
            if current_ref:
                buffer.append(line)
            continue

        level = len(heading_match.group(1))
        heading = heading_match.group(2).strip()

        if level == 1:
            continue  # judul dokumen, bukan section

        if level == 2:
            flush()
            buffer = []
            sop_match = SOP_HEADING_RE.match(heading)
            if sop_match:
                current_sop = sop_match.group(1)
                current_doc_id = current_sop
            current_heading = heading
            current_ref = _section_ref(doc_type, heading, current_sop)
            continue

        # level 3: subbagian
        flush()
        buffer = []
        current_heading = heading
        current_ref = _section_ref(doc_type, heading, current_sop)

    flush()

    logger.info("%s: %d chunk (%s)", path.name, len(chunks), doc_type)
    return _dedupe(chunks)


# --------------------------------------------------------------------------- #
# Orkestrasi
# --------------------------------------------------------------------------- #
DOC_TYPE_BY_PREFIX = {"sop_": "sop", "regulasi_": "regulasi"}


def load_chunks(
    raw_dir: Path,
    max_chars: int = 900,
    overlap_chars: int = 80,
) -> list[DocumentChunk]:
    """Muat seluruh korpus dari `data/raw`. Gagal keras bila ada sumber hilang."""
    if not raw_dir.exists():
        raise FileNotFoundError(f"direktori data tidak ditemukan: {raw_dir}")

    chunks: list[DocumentChunk] = []
    chunks.extend(parse_sku_catalog(raw_dir / "katalog_sku.csv", max_chars=max_chars))

    md_files = sorted(raw_dir.glob("*.md"))
    if not md_files:
        raise FileNotFoundError("tidak ada dokumen markdown di data/raw")

    for path in md_files:
        doc_type = next((t for p, t in DOC_TYPE_BY_PREFIX.items() if path.name.startswith(p)), None)
        if doc_type is None:
            raise ValueError(f"tipe dokumen tidak dikenali untuk {path.name}")
        chunks.extend(
            parse_markdown(
                path,
                doc_type=doc_type,  # type: ignore[arg-type]
                max_chars=max_chars,
                overlap_chars=overlap_chars,
            )
        )

    return _dedupe(chunks)


def summarize(chunks: list[DocumentChunk]) -> dict[str, int]:
    return dict(Counter(c.doc_type for c in chunks))
