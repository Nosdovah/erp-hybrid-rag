"""Hybrid retrieval: dense + BM25 -> Reciprocal Rank Fusion -> cross-encoder.

Alur satu query:

1. **Dense**: embed query dengan model yang sama seperti saat ingest, lalu cari
   `TOP_K_RETRIEVAL` kandidat di Pinecone (atau index lokal) dengan filter metadata.
2. **Sparse**: BM25Okapi mencari kandidat leksikal; tokenizer mempertahankan tanda
   hubung sehingga `SKU-ELC-8849-B` dicocokkan sebagai satu token.
3. **Fusi**: weighted RRF, `w_d/(k+rank_d) + w_s/(k+rank_s)`. Skala skor dense dan
   BM25 tidak perlu disamakan karena yang dipakai hanya peringkat.
4. **Rerank**: kandidat teratas dinilai ulang oleh cross-encoder
   (`BAAI/bge-reranker-base`) dan dipotong ke `TOP_K_RERANK`.

Setiap hit membawa empat skor (`vector_score`, `bm25_score`, `rrf_score`,
`rerank_score`) beserta peringkatnya agar perbedaan kontribusi tiap tahap bisa
diaudit dari API maupun UI.
"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, field
from typing import Protocol, Sequence

from src.config import Settings, get_settings
from src.ingestion.indexer import BM25Index, Embedder
from src.ingestion.parser_chunker import tokenize
from src.schemas import DocumentChunk, MetadataFilter, RetrievalMode, RetrievalTrace, SearchHit

logger = logging.getLogger(__name__)


# --------------------------------------------------------------------------- #
# Reciprocal Rank Fusion
# --------------------------------------------------------------------------- #
def reciprocal_rank_fusion(
    ranked_lists: dict[str, Sequence[str]],
    weights: dict[str, float],
    k: int = 60,
) -> list[tuple[str, float]]:
    """Gabungkan beberapa daftar peringkat dengan weighted RRF.

    Skor dokumen = sum(weight_r / (k + rank_r)) untuk setiap retriever yang
    memuat dokumen tersebut. `rank` dimulai dari 1. Tie-break memakai chunk_id
    agar hasil deterministik.
    """
    if k < 1:
        raise ValueError("k pada RRF harus >= 1")

    scores: dict[str, float] = {}
    for source, ids in ranked_lists.items():
        weight = float(weights.get(source, 1.0))
        if weight == 0:
            continue
        for rank, chunk_id in enumerate(ids, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + weight / (k + rank)

    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))


# --------------------------------------------------------------------------- #
# Reranker
# --------------------------------------------------------------------------- #
class Reranker(Protocol):
    name: str

    def rerank(
        self,
        query: str,
        candidates: Sequence[tuple[str, str]],
        top_n: int,
    ) -> list[tuple[str, float]]: ...


class NoReranker:
    """Melewati tahap rerank (dipakai untuk baseline dense-only di evaluasi)."""

    name = "none"

    def rerank(
        self,
        query: str,
        candidates: Sequence[tuple[str, str]],
        top_n: int,
    ) -> list[tuple[str, float]]:
        return [(chunk_id, 0.0) for chunk_id, _ in candidates[:top_n]]


class LexicalReranker:
    """Fallback deterministik: irisan token + bonus kecocokan kode persis.

    Dipakai bila `RERANKER_MODEL=lexical` atau ketika model cross-encoder tidak
    bisa dimuat (mis. mesin tanpa akses Hugging Face). Bukan pengganti cross-encoder;
    ia hanya menjaga sistem tetap berfungsi dan hasilnya dilaporkan apa adanya.
    """

    name = "lexical"

    def rerank(
        self,
        query: str,
        candidates: Sequence[tuple[str, str]],
        top_n: int,
    ) -> list[tuple[str, float]]:
        query_tokens = set(tokenize(query))
        if not query_tokens:
            return [(chunk_id, 0.0) for chunk_id, _ in candidates[:top_n]]

        scored: list[tuple[str, float]] = []
        for chunk_id, text in candidates:
            tokens = set(tokenize(text))
            overlap = len(query_tokens & tokens) / len(query_tokens)
            bonus = 0.5 if chunk_id.lower().split("::")[-1] in query.lower() else 0.0
            scored.append((chunk_id, round(overlap + bonus, 6)))
        scored.sort(key=lambda item: (-item[1], item[0]))
        return scored[:top_n]


class CrossEncoderReranker:
    """Cross-encoder `BAAI/bge-reranker-base` via sentence-transformers.

    Model dimuat malas (saat query pertama) supaya proses ingest dan tes unit tidak
    menunggu unduhan. Jika model gagal dimuat, objek jatuh ke `LexicalReranker`
    dan menandai dirinya di `name` agar /health tidak berbohong.
    """

    def __init__(self, model_name: str) -> None:
        self._model_name = model_name
        self._model = None
        self._fallback: LexicalReranker | None = None
        self._load_error: str | None = None

    @property
    def name(self) -> str:
        if self._fallback is not None:
            return f"cross-encoder:{self._model_name} (fallback lexical)"
        return f"cross-encoder:{self._model_name}"

    def _ensure_model(self):
        if self._model is not None:
            return self._model
        from sentence_transformers import CrossEncoder

        self._model = CrossEncoder(self._model_name, max_length=512)
        return self._model

    def rerank(
        self,
        query: str,
        candidates: Sequence[tuple[str, str]],
        top_n: int,
    ) -> list[tuple[str, float]]:
        if not candidates:
            return []
        try:
            model = self._ensure_model()
            pairs = [(query, text[:2000]) for _chunk_id, text in candidates]
            scores = model.predict(pairs)
            scored = [
                (chunk_id, float(score))
                for (chunk_id, _text), score in zip(candidates, scores)
            ]
        except Exception as exc:  # noqa: BLE001 - model/unduhan bisa gagal di lingkungan offline
            if self._fallback is None:
                logger.warning(
                    "cross-encoder %s gagal dimuat (%s); memakai reranker lexical",
                    self._model_name,
                    exc,
                )
                self._load_error = str(exc)
                self._fallback = LexicalReranker()
            return self._fallback.rerank(query, candidates, top_n)

        scored.sort(key=lambda item: (-item[1], item[0]))
        return scored[:top_n]


def get_reranker(settings: Settings | None = None) -> Reranker:
    settings = settings or get_settings()
    name = settings.reranker_model.strip()
    lowered = name.lower()
    if lowered in {"none", "off"}:
        return NoReranker()
    if lowered in {"lexical", "lexical-v1"}:
        return LexicalReranker()
    return CrossEncoderReranker(name)


# --------------------------------------------------------------------------- #
# Pencocokan identifier (kode SKU / nomor dokumen)
# --------------------------------------------------------------------------- #
_IDENTIFIER_RE = re.compile(r"\b[A-Z]{2,4}(?:-[A-Z0-9]{1,8}){2,}\b", re.IGNORECASE)


def identifier_ranking(query: str, chunks: Sequence[DocumentChunk]) -> list[str]:
    """Peringkat presisi untuk kode SKU/nomor dokumen yang muncul literal di query.

    RRF murni bisa kalah oleh chunk yang "cocok setengah" di dua daftar, sehingga
    kode yang persis sama justru tergusur. Sumber ketiga ini memastikan kecocokan
    identifier selalu masuk fusi dengan peringkat teratas.
    """
    wanted = {match.group(0).upper() for match in _IDENTIFIER_RE.finditer(query)}
    if not wanted:
        return []

    matched: list[str] = []
    for chunk in chunks:
        identities = {chunk.source_doc.upper()}
        if chunk.sku_code:
            identities.add(chunk.sku_code.upper())
        if wanted & identities:
            matched.append(chunk.chunk_id)
    return matched


# --------------------------------------------------------------------------- #
# Orkestrasi
# --------------------------------------------------------------------------- #
@dataclass
class RetrievalResult:
    hits: list[SearchHit]
    trace: RetrievalTrace
    chunks: dict[str, DocumentChunk] = field(default_factory=dict)


class HybridRetriever:
    """Satu pintu untuk dense, sparse, fusi, dan rerank."""

    def __init__(
        self,
        settings: Settings,
        embedder: Embedder,
        dense,
        bm25: BM25Index,
        reranker: Reranker,
    ) -> None:
        self.settings = settings
        self._embedder = embedder
        self._dense = dense
        self._bm25 = bm25
        self._reranker = reranker
        self._chunks: dict[str, DocumentChunk] = {c.chunk_id: c for c in bm25.chunks}

    # ---- info ---------------------------------------------------------------
    @property
    def indexed_chunks(self) -> int:
        return len(self._chunks)

    @property
    def backends(self) -> dict[str, str]:
        return {
            "dense": getattr(self._dense, "backend", "dense"),
            "sparse": f"bm25 ({self._bm25.size} chunk)",
            "reranker": self._reranker.name,
        }

    def chunk(self, chunk_id: str) -> DocumentChunk | None:
        return self._chunks.get(chunk_id)

    # ---- retrieval ----------------------------------------------------------
    def search(
        self,
        query: str,
        top_k: int | None = None,
        filters: MetadataFilter | None = None,
        use_reranker: bool = True,
        mode: RetrievalMode = "hybrid",
    ) -> RetrievalResult:
        if mode not in {"dense", "sparse", "hybrid"}:
            raise ValueError(f"mode tidak dikenal: {mode}")

        top_k = top_k or self.settings.top_k_rerank
        trace = RetrievalTrace(
            mode=mode,
            rrf_k=self.settings.rrf_k,
            dense_weight=self.settings.rrf_dense_weight,
            sparse_weight=self.settings.rrf_sparse_weight,
            identifier_weight=self.settings.rrf_identifier_weight,
        )

        dense_hits: list[tuple[str, float]] = []
        if mode in {"dense", "hybrid"}:
            started = time.perf_counter()
            vector = self._embedder.embed_query(query)
            dense_hits = self._dense.search(vector, self.settings.top_k_retrieval, filters)
            trace.timings_ms["dense"] = round((time.perf_counter() - started) * 1000, 2)
            trace.dense_candidates = len(dense_hits)

        sparse_hits: list[tuple[str, float]] = []
        if mode in {"sparse", "hybrid"}:
            started = time.perf_counter()
            sparse_hits = self._bm25.search(query, self.settings.top_k_retrieval, filters)
            trace.timings_ms["sparse"] = round((time.perf_counter() - started) * 1000, 2)
            trace.sparse_candidates = len(sparse_hits)

        vector_scores = {chunk_id: score for chunk_id, score in dense_hits}
        vector_ranks = {chunk_id: rank for rank, (chunk_id, _) in enumerate(dense_hits, start=1)}
        bm25_scores = {chunk_id: score for chunk_id, score in sparse_hits}
        bm25_ranks = {chunk_id: rank for rank, (chunk_id, _) in enumerate(sparse_hits, start=1)}

        started = time.perf_counter()
        if mode == "hybrid":
            identifier_hits = identifier_ranking(query, self._bm25.chunks)
            if filters is not None:
                identifier_hits = [
                    chunk_id
                    for chunk_id in identifier_hits
                    if (chunk := self._chunks.get(chunk_id)) is not None and filters.matches(chunk)
                ]
            trace.identifier_candidates = len(identifier_hits)

            fused = reciprocal_rank_fusion(
                {
                    "dense": [chunk_id for chunk_id, _ in dense_hits],
                    "sparse": [chunk_id for chunk_id, _ in sparse_hits],
                    "identifier": identifier_hits,
                },
                weights={
                    "dense": self.settings.rrf_dense_weight,
                    "sparse": self.settings.rrf_sparse_weight,
                    "identifier": self.settings.rrf_identifier_weight,
                },
                k=self.settings.rrf_k,
            )
            trace.fused_candidates = len(fused)
            ordered = fused
        elif mode == "dense":
            ordered = dense_hits
        else:
            ordered = sparse_hits
        trace.timings_ms["fusion"] = round((time.perf_counter() - started) * 1000, 2)

        fused_scores = {chunk_id: score for chunk_id, score in ordered}
        fused_ranks = {chunk_id: rank for rank, (chunk_id, _) in enumerate(ordered, start=1)}

        # Kandidat rerank: ambil beberapa kali lipat kebutuhan akhir, bukan seluruh hasil.
        pool_size = min(len(ordered), max(top_k * 3, self.settings.top_k_rerank * 2))
        pool: list[tuple[str, str]] = []
        for chunk_id, _score in ordered:
            chunk = self._chunks.get(chunk_id)
            if chunk is not None:
                pool.append((chunk_id, chunk.text))
            if len(pool) >= pool_size:
                break

        fused_position = {chunk_id: pos for pos, (chunk_id, _) in enumerate(ordered)}
        rerank_scores: dict[str, float] = {}
        if use_reranker and pool:
            started = time.perf_counter()
            reranked = self._reranker.rerank(query, pool, top_n=max(top_k, self.settings.top_k_rerank))
            # Skor reranker sering seri (khususnya lexical); pecah seri dengan
            # urutan fusi agar hasil deterministik dan tidak menghukum chunk
            # yang peringkat BM25-nya lebih baik.
            reranked.sort(key=lambda item: (-item[1], fused_position.get(item[0], len(ordered))))
            trace.timings_ms["rerank"] = round((time.perf_counter() - started) * 1000, 2)
            trace.reranked_candidates = len(reranked)
            rerank_scores = {chunk_id: score for chunk_id, score in reranked}
            final_order = [chunk_id for chunk_id, _ in reranked]
        else:
            final_order = [chunk_id for chunk_id, _ in ordered]

        rerank_order = sorted(rerank_scores.items(), key=lambda item: (-item[1], fused_position.get(item[0], len(ordered))))
        rerank_ranks = {chunk_id: rank for rank, (chunk_id, _score) in enumerate(rerank_order, start=1)}

        hits: list[SearchHit] = []
        for final_rank, chunk_id in enumerate(final_order[:top_k], start=1):
            chunk = self._chunks.get(chunk_id)
            if chunk is None:
                logger.warning("chunk %s tidak ada di korpus lokal; dilewati", chunk_id)
                continue
            hits.append(
                SearchHit(
                    chunk_id=chunk.chunk_id,
                    source_doc=chunk.source_doc,
                    doc_type=chunk.doc_type,
                    title=chunk.title,
                    text=chunk.text,
                    section_ref=chunk.section_ref,
                    sku_code=chunk.sku_code,
                    effective_date=chunk.effective_date,
                    vector_score=round(vector_scores[chunk_id], 6) if chunk_id in vector_scores else None,
                    vector_rank=vector_ranks.get(chunk_id),
                    bm25_score=round(bm25_scores[chunk_id], 4) if chunk_id in bm25_scores else None,
                    bm25_rank=bm25_ranks.get(chunk_id),
                    rrf_score=round(fused_scores[chunk_id], 6) if mode == "hybrid" and chunk_id in fused_scores else None,
                    rrf_rank=fused_ranks.get(chunk_id),
                    rerank_score=round(rerank_scores[chunk_id], 6) if chunk_id in rerank_scores else None,
                    rerank_rank=rerank_ranks.get(chunk_id),
                    final_rank=final_rank,
                )
            )

        logger.debug(
            "query=%r mode=%s hits=%d timings=%s", query[:60], mode, len(hits), trace.timings_ms
        )
        return RetrievalResult(hits=hits, trace=trace, chunks=self._chunks)
