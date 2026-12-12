"""Pembentukan dan validasi sitasi.

Penanda sitasi diturunkan dari metadata chunk, bukan dari teks bebas model:
- SKU        -> [SKU-ELC-4127-B]
- SOP/audit  -> [SOP-RTR-02 §3.1]
- Regulasi   -> [REG-PJK-2026 Pasal 4A]

Model hanya boleh memakai penanda yang ada di CONTEXT. Markers yang tidak
cocok dengan konteks dianggap halusinasi dan dibuang sebelum jawaban dikirim.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Sequence

from src.schemas import Citation, SearchHit

MARKER_RE = re.compile(r"\[([A-Za-z0-9\-]+)(?:\s*(§|Pasal)\s*([^\]\[]+?))?\]")


def marker_for(hit: SearchHit) -> str:
    if hit.doc_type == "sku":
        return f"[{hit.doc_id}]"
    if hit.doc_type == "regulasi":
        section = (hit.section or "").replace("Pasal ", "")
        return f"[{hit.doc_id} Pasal {section}]" if section else f"[{hit.doc_id}]"
    section = (hit.section or "").replace("Bagian ", "").strip()
    return f"[{hit.doc_id} §{section}]" if section else f"[{hit.doc_id}]"


def locator_for(hit: SearchHit) -> str:
    if hit.doc_type == "sku":
        return hit.sku_code or hit.doc_id
    if hit.doc_type == "regulasi":
        return f"Pasal {(hit.section or '').replace('Pasal ', '')}".strip()
    return f"§{hit.section}" if hit.section else "dokumen"


@dataclass
class CitationAudit:
    citations: list[Citation]
    invalid_markers: list[str]

    @property
    def is_grounded(self) -> bool:
        return bool(self.citations) and not self.invalid_markers


def extract_markers(text: str) -> list[str]:
    return [m.group(0) for m in MARKER_RE.finditer(text)]


def audit_citations(answer: str, hits: Sequence[SearchHit]) -> CitationAudit:
    valid_map = {marker_for(h): h for h in hits}
    seen: dict[str, Citation] = {}
    invalid: list[str] = []

    for raw in extract_markers(answer):
        if raw in seen or raw in invalid:
            continue
        hit = valid_map.get(raw)
        if hit is None:
            invalid.append(raw)
            continue
        seen[raw] = Citation(
            marker=raw,
            chunk_id=hit.chunk_id,
            doc_id=hit.doc_id,
            doc_type=hit.doc_type,
            locator=locator_for(hit),
            supported=True,
        )

    return CitationAudit(citations=list(seen.values()), invalid_markers=invalid)


def strip_invalid_markers(answer: str, invalid: Sequence[str]) -> str:
    cleaned = answer
    for marker in invalid:
        cleaned = cleaned.replace(marker, "")
    return re.sub(r"\s{2,}", " ", cleaned).strip()
