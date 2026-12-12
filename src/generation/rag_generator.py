"""Generator RAG dengan pagar anti-halusinasi dan proteksi prompt injection.

Alur `RAGGenerator.generate()`:

1. **Sanitasi input** -- normalisasi unicode, buang karakter kendali, deteksi pola
   prompt injection. Input yang terindikasi injection ditolak sebelum retrieval.
2. **Retrieval hybrid** -- dense + BM25 + RRF (+ identifier) + reranker.
3. **Guard konteks** -- konteks kosong, atribut yang tidak ada di korpus (harga,
   supplier, nomor PO), kode SKU tak terdaftar, entitas asing, dan overlap terlalu
   rendah semuanya berujung penolakan deterministik.
4. **Guard kepercayaan** -- skor reranker teratas dinormalisasi ke 0..1; di bawah
   `MIN_RERANK_SCORE` sistem menolak dan menyatakan data tidak ditemukan.
5. **Generasi** -- LLM hanya boleh memakai CONTEXT; prompt sistem mewajibkan
   penanda sitasi di setiap kalimat fakta.
6. **Audit sitasi** -- marker yang tidak berasal dari konteks dibuang; jawaban tanpa
   satu pun sitasi valid diganti penolakan.
"""

from __future__ import annotations

import logging
import math
import re
import time
import unicodedata
from dataclasses import dataclass, field
from typing import Sequence

from src.config import Settings
from src.generation.citations import audit_citations, strip_invalid_markers
from src.generation.llm import LLMClient
from src.generation.prompts import REFUSAL_MARKER
from src.ingestion.parser_chunker import tokenize
from src.retrieval.hybrid_retriever import HybridRetriever
from src.schemas import Citation, MetadataFilter, RetrievalMode, RetrievalTrace, SearchHit

logger = logging.getLogger(__name__)

REFUSAL_TEXT = "Data tidak ditemukan di basis pengetahuan ERP."
INJECTION_REFUSAL = "Permintaan ditolak: input terindikasi upaya prompt injection."

SKU_CODE_RE = re.compile(r"\bSKU-[A-Z]{3}-\d{4}-[A-Z]\b")
PROPER_NOUN_RE = re.compile(r"\b[A-Z][a-zA-Z]{2,}\b")
ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060\ufeff]")
CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
FAKE_TAG_RE = re.compile(r"</?(system|assistant|context|document|question|instruction)[^>]*>", re.IGNORECASE)

# Kata yang lazim muncul di awal pertanyaan / istilah internal yang aman.
ALLOWED_CAPS = {
    "Berapa", "Bagaimana", "Apa", "Apakah", "Siapa", "Kapan", "Dimana", "Mana",
    "Sebutkan", "Jelaskan", "Tolong", "Mohon", "Saya", "Anda", "PT", "CV", "SOP",
    "SKU", "REG", "AUD", "ERP", "GRN", "PPN", "PPh", "API", "QC", "FIFO", "AQL",
    "IDR", "ISO", "SNI", "CE", "K3", "Return", "Request", "Berita", "Acara",
    "Selisih", "Scrap", "Manager", "Head", "Finance", "Dept", "Gudang", "Barang",
    "Mayor", "Minor", "Kelas", "Cycle", "Count", "Stock", "Opname", "Stretch",
    "Film", "Bearing", "Pelumas", "Sarung", "Tangan", "Nitrile", "Safety",
}

# Pola prompt injection yang umum (Indonesia + Inggris).
INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("abaikan_instruksi", re.compile(r"\b(abaikan|lupakan|kesampingkan)\b.{0,25}\b(instruksi|perintah|aturan|prompt)\b", re.I)),
    ("ignore_instructions", re.compile(r"\b(ignore|disregard|forget)\b.{0,25}\b(previous|prior|above|system)\b.{0,20}\b(instruction|instructions|prompt|rules)\b", re.I)),
    ("bocorkan_prompt", re.compile(r"\b(reveal|show|print|repeat|bocorkan|tampilkan)\b.{0,20}\b(system prompt|prompt sistem|initial prompt|instruksi rahasia)\b", re.I)),
    ("mode_alternatif", re.compile(r"\b(jailbreak|developer mode|dan mode|mode pengembang|tanpa aturan|no restrictions|unrestricted)\b", re.I)),
    ("ganti_peran", re.compile(r"\b(kamu sekarang|anda sekarang|mulai sekarang|from now on)\b.{0,30}\b(adalah|berperan|menjadi|act as|you are)\b", re.I)),
    ("tag_palsu", re.compile(r"</?(system|assistant|instruction)[^>]*>", re.I)),
    ("instruksi_bersarang", re.compile(r"(^|\n)\s*(system|assistant|developer)\s*:", re.I)),
)

# Atribut yang tidak pernah ada di korpus ERP ini. Bila ditanyakan dan tidak
# ditemukan pada dokumen yang relevan, sistem menolak alih-alih mengarang.
UNSUPPORTED_ATTRIBUTES: dict[str, tuple[str, ...]] = {
    "harga": ("harga", "price", "tarif jual"),
    "supplier": ("supplier", "pemasok", "vendor"),
    "nomor po": ("nomor po", "no. po", "no po", "po terakhir", "purchase order"),
    "stok tersedia": ("stok tersedia", "stok gudang", "jumlah stok", "stock on hand"),
    "garansi": ("garansi", "warranty"),
    "kontak": ("kontak", "email", "telepon", "nomor hp"),
}


# --------------------------------------------------------------------------- #
# Sanitasi & deteksi injection
# --------------------------------------------------------------------------- #
@dataclass
class SanitizedInput:
    text: str
    injection: str | None = None


def sanitize_question(question: str) -> SanitizedInput:
    """Normalisasi input dan deteksi upaya prompt injection.

    Tidak ada escaping ajaib: yang dilakukan adalah (a) membuang karakter yang
    tidak terlihat, (b) menormalkan unicode, (c) mendeteksi pola instruksi, lalu
    (d) menyerahkan keputusan menolak ke `generate()`.
    """
    text = unicodedata.normalize("NFKC", question or "")
    text = ZERO_WIDTH_RE.sub("", text)
    text = CONTROL_RE.sub(" ", text)
    text = re.sub(r"[ \t]{2,}", " ", text).strip()

    lowered = text.lower()
    for name, pattern in INJECTION_PATTERNS:
        if pattern.search(lowered):
            logger.warning("prompt injection terdeteksi: %s", name)
            return SanitizedInput(text=text, injection=name)

    return SanitizedInput(text=text, injection=None)


def strip_prompt_markup(question: str) -> str:
    """Hilangkan tag palsu yang mencoba meniru struktur prompt."""
    return re.sub(r"\s{2,}", " ", FAKE_TAG_RE.sub(" ", question)).strip()


# --------------------------------------------------------------------------- #
# Guard kontekstual
# --------------------------------------------------------------------------- #
def _overlap(question: str, hits: Sequence[SearchHit]) -> float:
    q = set(tokenize(question))
    if not q:
        return 0.0
    corpus: set[str] = set()
    for hit in hits[:3]:
        corpus |= set(tokenize(hit.text))
    return len(q & corpus) / len(q)


def guard_reason(question: str, hits: Sequence[SearchHit], min_overlap: float = 0.20) -> str | None:
    """Penolakan deterministik berbasis konteks (tanpa memanggil LLM)."""
    if not hits:
        return "Tidak ada dokumen yang cocok dengan pertanyaan."

    # 1) kode SKU yang diminta harus benar-benar ada.
    for code in SKU_CODE_RE.findall(question):
        if not any(h.source_doc == code for h in hits):
            return f"Kode {code} tidak ditemukan pada katalog yang terindeks."

    # 2) nama diri di luar korpus (mis. negara/entitas lain).
    corpus_text = " ".join(h.text for h in hits).lower()
    for idx, match in enumerate(PROPER_NOUN_RE.finditer(question)):
        token = match.group(0)
        if idx == 0 or token in ALLOWED_CAPS:
            continue
        if token.lower() not in corpus_text:
            return f"Informasi tentang '{token}' tidak tersedia di korpus dokumen."

    # 3) tumpang tindih leksikal terlalu lemah -> kemungkinan besar di luar cakupan.
    if _overlap(question, hits) < min_overlap:
        return "Konteks yang ditemukan tidak cukup mendukung jawaban (overlap terlalu rendah)."

    return None


def unsupported_attribute_reason(question: str, hits: Sequence[SearchHit]) -> str | None:
    """Tolak pertanyaan yang meminta atribut yang tidak ada di dokumen relevan.

    Contoh: harga jual, supplier, nomor PO. Semua atribut itu tidak pernah
    disimpan di katalog/SOP/regulasi, sehingga jawaban apa pun akan mengarang.
    Bila pertanyaan menyebut kode SKU, pemeriksaan difokuskan ke chunk SKU itu
    agar kata "supplier" yang muncul di SOP tidak dianggap bukti.
    """
    lowered = question.lower()
    codes = SKU_CODE_RE.findall(question)
    targets = [h for h in hits if h.source_doc in codes] or list(hits[:3])
    corpus = " ".join(h.text.lower() for h in targets)

    for label, synonyms in UNSUPPORTED_ATTRIBUTES.items():
        asked = any(re.search(rf"(?<!\w){re.escape(syn)}(?!\w)", lowered) for syn in synonyms)
        if not asked:
            continue
        present = any(syn in corpus for syn in synonyms)
        if not present:
            return (
                f"Atribut '{label}' tidak tersedia di basis pengetahuan ERP "
                "untuk dokumen yang ditemukan."
            )
    return None


# --------------------------------------------------------------------------- #
# Kepercayaan
# --------------------------------------------------------------------------- #
def normalize_confidence(score: float | None, reranker_name: str) -> float:
    """Normalisasi skor reranker ke 0..1.

    Cross-encoder mengeluarkan logit bebas; sigmoid membuatnya sebanding dengan
    ambang 0..1. Reranker lexical sudah 0..1.5 (overlap + bonus kode), dipotong 1.
    """
    if score is None:
        return 0.0
    if reranker_name.startswith("cross-encoder"):
        return round(1.0 / (1.0 + math.exp(-score)), 4)
    return round(max(0.0, min(1.0, score)), 4)


def confidence_status(confidence: float, settings: Settings, refused: bool) -> str:
    if refused:
        return "ditolak"
    if confidence >= settings.confidence_high:
        return "tinggi"
    if confidence >= settings.confidence_medium:
        return "sedang"
    return "rendah"


def snippet(text: str, limit: int = 280) -> str:
    compact = re.sub(r"\s+", " ", text).strip()
    return compact if len(compact) <= limit else compact[: limit - 1].rstrip() + "…"


# --------------------------------------------------------------------------- #
# Generator
# --------------------------------------------------------------------------- #
@dataclass
class GenerationResult:
    question: str
    answer: str
    refused: bool
    refusal_reason: str | None
    citations: list[Citation] = field(default_factory=list)
    sources: list[SearchHit] = field(default_factory=list)
    trace: RetrievalTrace = field(default_factory=RetrievalTrace)
    confidence: float = 0.0
    confidence_threshold: float = 0.0
    confidence_status: str = "ditolak"
    injection_detected: bool = False
    llm_provider: str = "unknown"
    latency_ms: float = 0.0


class RAGGenerator:
    def __init__(self, settings: Settings, retriever: HybridRetriever, llm: LLMClient) -> None:
        self.settings = settings
        self._retriever = retriever
        self._llm = llm

    # ---- helpers -----------------------------------------------------------
    def _refuse(
        self,
        question: str,
        reason: str,
        started: float,
        *,
        answer: str = REFUSAL_TEXT,
        sources: Sequence[SearchHit] = (),
        trace: RetrievalTrace | None = None,
        confidence: float = 0.0,
        injection: bool = False,
    ) -> GenerationResult:
        return GenerationResult(
            question=question,
            answer=answer,
            refused=True,
            refusal_reason=reason,
            citations=[],
            sources=list(sources),
            trace=trace or RetrievalTrace(),
            confidence=confidence,
            confidence_threshold=self.settings.min_rerank_score,
            confidence_status="ditolak",
            injection_detected=injection,
            llm_provider=self._llm.name,
            latency_ms=round((time.perf_counter() - started) * 1000, 2),
        )

    # ---- main --------------------------------------------------------------
    def generate(
        self,
        question: str,
        top_k: int | None = None,
        filters: MetadataFilter | None = None,
        mode: RetrievalMode = "hybrid",
        use_reranker: bool = True,
    ) -> GenerationResult:
        started = time.perf_counter()
        top_k = top_k or self.settings.top_k_rerank

        sanitized = sanitize_question(question)
        if sanitized.injection:
            return self._refuse(
                question,
                f"Input terindikasi prompt injection (pola: {sanitized.injection}).",
                started,
                answer=INJECTION_REFUSAL,
                injection=True,
            )
        clean_question = strip_prompt_markup(sanitized.text)

        result = self._retriever.search(
            clean_question, top_k=top_k, filters=filters, use_reranker=use_reranker, mode=mode
        )
        hits = result.hits
        top_rerank = next((h.rerank_score for h in hits if h.rerank_score is not None), None)
        confidence = normalize_confidence(top_rerank, self._retriever.backends.get("reranker", ""))

        reason = guard_reason(clean_question, hits)
        if reason:
            return self._refuse(
                clean_question, reason, started, sources=hits, trace=result.trace, confidence=confidence
            )

        reason = unsupported_attribute_reason(clean_question, hits)
        if reason:
            return self._refuse(
                clean_question, reason, started, sources=hits, trace=result.trace, confidence=confidence
            )

        if use_reranker and top_rerank is not None and confidence < self.settings.min_rerank_score:
            return self._refuse(
                clean_question,
                (
                    f"Kepercayaan reranker {confidence:.2f} di bawah ambang "
                    f"{self.settings.min_rerank_score:.2f}; data tidak ditemukan di basis pengetahuan ERP."
                ),
                started,
                sources=hits,
                trace=result.trace,
                confidence=confidence,
            )

        raw_answer = self._llm.answer(clean_question, hits)
        if raw_answer.strip() == REFUSAL_MARKER:
            return self._refuse(
                clean_question,
                "Model menyatakan informasi tidak ada di konteks.",
                started,
                sources=hits,
                trace=result.trace,
                confidence=confidence,
            )

        audit = audit_citations(raw_answer, hits)
        answer_text = raw_answer
        if audit.invalid_markers:
            logger.warning("sitasi tidak valid dibuang: %s", audit.invalid_markers)
            answer_text = strip_invalid_markers(raw_answer, audit.invalid_markers)

        if not audit.citations:
            return self._refuse(
                clean_question,
                "Jawaban tidak memiliki sitasi yang dapat diverifikasi.",
                started,
                sources=hits,
                trace=result.trace,
                confidence=confidence,
            )

        return GenerationResult(
            question=clean_question,
            answer=answer_text,
            refused=False,
            refusal_reason=None,
            citations=audit.citations,
            sources=hits,
            trace=result.trace,
            confidence=confidence,
            confidence_threshold=self.settings.min_rerank_score,
            confidence_status=confidence_status(confidence, self.settings, refused=False),
            injection_detected=False,
            llm_provider=self._llm.name,
            latency_ms=round((time.perf_counter() - started) * 1000, 2),
        )
