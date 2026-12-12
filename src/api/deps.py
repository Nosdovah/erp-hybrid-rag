"""Dependency wiring FastAPI (satu instance per proses).

Urutan build: BM25 (korpus + metadata) -> dense index (Pinecone atau lokal) ->
embedder yang sama dengan saat ingest -> reranker -> retriever -> answerer.
`AppState` menyimpan retriever dan answerer yang sudah terhubung supaya endpoint
tidak merakit ulang pipeline per request.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from src.config import ROOT, Settings, get_settings
from src.generation.answerer import RAGAnswerer
from src.generation.llm import get_llm
from src.generation.rag_generator import RAGGenerator
from src.ingestion.indexer import (
    BM25Index,
    LocalDenseIndex,
    PineconeDenseIndex,
    build_index,
    get_embedder,
    index_exists,
    read_manifest,
)
from src.retrieval.hybrid_retriever import HybridRetriever, get_reranker

logger = logging.getLogger(__name__)

BENCHMARK_PATH = ROOT / "eval" / "results" / "benchmark.json"


@dataclass
class AppState:
    settings: Settings
    retriever: HybridRetriever
    generator: RAGGenerator
    answerer: RAGAnswerer
    started_at: str
    chunks: int

    @property
    def uptime_seconds(self) -> float:
        started = datetime.fromisoformat(self.started_at)
        return round((datetime.now(timezone.utc) - started).total_seconds(), 1)


_state: AppState | None = None


def build_state(settings: Settings | None = None, rebuild: bool = False) -> AppState:
    global _state
    settings = settings or get_settings()

    if rebuild or not index_exists(settings):
        logger.info("membangun index dari %s", settings.raw_dir)
        build_index(settings)

    bm25 = BM25Index.load(settings.bm25_path)
    chunks = {chunk.chunk_id: chunk for chunk in bm25.chunks}

    embedder = get_embedder(settings)
    if settings.use_pinecone:
        dim = int(read_manifest(settings).get("dim") or settings.embedding_dim)
        dense = PineconeDenseIndex(settings, dim=dim)
    else:
        dense = LocalDenseIndex.load(settings.dense_path, chunks)

    retriever = HybridRetriever(settings, embedder, dense, bm25, get_reranker(settings))
    llm = get_llm(settings)
    generator = RAGGenerator(settings, retriever, llm)
    answerer = RAGAnswerer(settings, retriever, llm, generator=generator)

    _state = AppState(
        settings=settings,
        retriever=retriever,
        generator=generator,
        answerer=answerer,
        started_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        chunks=retriever.indexed_chunks,
    )
    logger.info("state siap: %d chunk, backend=%s", _state.chunks, retriever.backends)
    return _state


def get_state() -> AppState:
    if _state is None:
        return build_state()
    return _state


def reset_state() -> None:
    global _state
    _state = None


def benchmark_path(settings: Settings | None = None) -> Path:
    return BENCHMARK_PATH
