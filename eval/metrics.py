"""Metrik evaluasi RAG (implementasi native, formula eksplisit).

Empat metrik inti mengikuti definisi RAGAS; perbedaannya: di sini komponen
penilaian dihitung deterministik dari ground truth dan embedding, bukan oleh
LLM judge. Ini membuat benchmark bisa direproduksi tanpa API key.

faithfulness
    claim = kalimat pada jawaban (penanda sitasi dibuang).
    claim dianggap "didukung" bila >= 60% token kontennya muncul pada konteks.
    faithfulness = claim didukung / total claim.

answer_relevancy
    cosine(embed(question), embed(answer)) -- 0..1.

context_precision
    precision@k dengan relevansi biner: chunk dianggap relevan bila doc_id-nya
    ada di expected_doc_ids. Rata-rata presisi pada setiap posisi relevan.

context_recall
    |doc_id unik yang terambil dan relevan| / |expected_doc_ids|.

answer_correctness (tambahan)
    F1 token antara jawaban dan ground_truth -- mengukur kelengkapan fakta.

refusal_accuracy (tambahan, hanya untuk item adversarial)
    refusal dianggap benar bila sistem menolak DAN expected_doc_ids kosong.
"""

from __future__ import annotations

import math
import re
from typing import Iterable, Sequence

from src.ingestion.parser_chunker import tokenize

CITATION_RE = re.compile(r"\[[^\]]+\]")
SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")


def _content_tokens(text: str) -> list[str]:
    return [t for t in tokenize(CITATION_RE.sub(" ", text)) if len(t) > 2]


def split_claims(answer: str) -> list[str]:
    clean = CITATION_RE.sub(" ", answer).strip()
    if not clean:
        return []
    parts = [p.strip() for p in SENTENCE_SPLIT.split(clean) if len(p.strip()) > 12]
    return parts or [clean]


def faithfulness(answer: str, contexts: Sequence[str], threshold: float = 0.6) -> float:
    claims = split_claims(answer)
    if not claims:
        return 0.0
    context_tokens = set()
    for ctx in contexts:
        context_tokens |= set(_content_tokens(ctx))
    supported = 0
    for claim in claims:
        tokens = _content_tokens(claim)
        if not tokens:
            continue
        ratio = sum(1 for t in tokens if t in context_tokens) / len(tokens)
        if ratio >= threshold:
            supported += 1
    return supported / len(claims)


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    """Cosine murni Python-float (input bisa numpy array)."""
    dot = float(sum(float(x) * float(y) for x, y in zip(a, b)))
    na = math.sqrt(sum(float(x) * float(x) for x in a))
    nb = math.sqrt(sum(float(y) * float(y) for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def answer_relevancy(question_vec: Sequence[float], answer_vec: Sequence[float]) -> float:
    return max(0.0, min(1.0, _cosine(question_vec, answer_vec)))


def context_precision(retrieved_doc_ids: Sequence[str], expected_doc_ids: Iterable[str]) -> float:
    expected = set(expected_doc_ids)
    if not retrieved_doc_ids or not expected:
        return 0.0
    hits = 0
    precision_sum = 0.0
    for idx, doc_id in enumerate(retrieved_doc_ids, start=1):
        if doc_id in expected:
            hits += 1
            precision_sum += hits / idx
    return precision_sum / hits if hits else 0.0


def context_recall(retrieved_doc_ids: Sequence[str], expected_doc_ids: Iterable[str]) -> float:
    expected = set(expected_doc_ids)
    if not expected:
        return 0.0
    retrieved = set(retrieved_doc_ids)
    return len(retrieved & expected) / len(expected)


def answer_correctness(answer: str, ground_truth: str) -> float:
    a = set(_content_tokens(answer))
    g = set(_content_tokens(ground_truth))
    if not a or not g:
        return 0.0
    inter = len(a & g)
    if inter == 0:
        return 0.0
    precision = inter / len(a)
    recall = inter / len(g)
    return 2 * precision * recall / (precision + recall)


# --------------------------------------------------------------------------- #
# Metrik relevansi berbasis identifier ERP
# --------------------------------------------------------------------------- #
# Kode SKU, ID SOP, dan nomor pasal adalah kunci kebenaran di domain ERP.
# Relevansi dihitung dari metadata chunk (bukan kemiripan teks), sehingga
# context_precision / context_recall dapat diuji dan diaudit secara deterministik.

SKU_PATTERN = re.compile(r"^SKU-[A-Z0-9]+(?:-[A-Z0-9]+)+$")
PASAL_PATTERN = re.compile(r"^PASAL\s+\d+(?:\s+AYAT\s+\d+)?$")


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip()).upper()


def identifier_list(value: str | Sequence[str] | None) -> list[str]:
    """Normalisasi `expected_sku_or_pasal` menjadi daftar identifier unik."""
    if value is None:
        return []
    raw = [value] if isinstance(value, str) else list(value)
    seen: list[str] = []
    for item in raw:
        token = re.sub(r"\s+", " ", str(item).strip())
        if token and token not in seen:
            seen.append(token)
    return seen


def _field(hit: Any, name: str) -> str:
    if isinstance(hit, dict):
        return str(hit.get(name) or "")
    return str(getattr(hit, name, "") or "")


def hit_matches_identifier(hit: Any, identifier: str) -> bool:
    """True bila metadata chunk tepat memuat identifier yang diharapkan.

    - `SKU-...`  -> `hit.sku_code` sama persis (bukan substring).
    - `Pasal N Ayat M` -> `hit.section_ref` sama persis setelah normalisasi.
    - `SOP-...` / `REG-...` -> `hit.source_doc` sama persis.
    """
    ident = _norm(identifier)
    if not ident:
        return False
    if SKU_PATTERN.match(ident):
        return _norm(_field(hit, "sku_code")) == ident
    if PASAL_PATTERN.match(ident):
        return _norm(_field(hit, "section_ref")) == ident
    return _norm(_field(hit, "source_doc")) == ident


def covered_identifiers(hits: Sequence[Any], identifiers: Sequence[str]) -> list[str]:
    """Identifier yang punya minimal satu chunk relevan pada hasil retrieval."""
    return [ident for ident in identifiers if any(hit_matches_identifier(h, ident) for h in hits)]


def identifier_precision(hits: Sequence[Any], identifiers: Sequence[str]) -> float:
    """Average precision biner: chunk relevan bila cocok dengan identifier mana pun."""
    if not hits or not identifiers:
        return 0.0
    relevances = [any(hit_matches_identifier(h, ident) for ident in identifiers) for h in hits]
    hits_seen = 0
    precision_sum = 0.0
    for idx, relevant in enumerate(relevances, start=1):
        if relevant:
            hits_seen += 1
            precision_sum += hits_seen / idx
    return precision_sum / hits_seen if hits_seen else 0.0


def identifier_recall(hits: Sequence[Any], identifiers: Sequence[str]) -> float:
    if not identifiers:
        return 0.0
    return len(covered_identifiers(hits, identifiers)) / len(identifiers)


def sku_exact_recall_at_k(hits: Sequence[Any], skus: Sequence[str], k: int = 3) -> float | None:
    """Recall@k kode SKU persis pada metadata chunk.

    Mengembalikan None bila item bukan pertanyaan SKU, agar agregat hanya
    menghitung pertanyaan yang memang punya SKU target.
    """
    codes = [s for s in skus if SKU_PATTERN.match(_norm(s))]
    if not codes:
        return None
    top = {_norm(_field(h, "sku_code")) for h in hits[:k]}
    return 1.0 if all(_norm(code) in top for code in codes) else 0.0


def rank_of_identifier(hits: Sequence[Any], identifier: str) -> int | None:
    """Peringkat 1-based chunk pertama yang cocok dengan identifier (None bila tidak ada)."""
    for idx, hit in enumerate(hits, start=1):
        if hit_matches_identifier(hit, identifier):
            return idx
    return None


def answer_mentions_identifier(answer: str, identifier: str) -> bool:
    """True bila jawaban menyebut identifier secara eksplisit (case-insensitive)."""
    ident = _norm(identifier)
    if not ident:
        return False
    return ident in _norm(answer)


def aggregate(values: Sequence[float]) -> float:
    values = [v for v in values if v is not None]
    return round(sum(values) / len(values), 4) if values else 0.0
