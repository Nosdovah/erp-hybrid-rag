"""Answerer kompatibilitas: pembungkus tipis di atas `RAGGenerator`.

Modul ini dipertahankan karena endpoint `/ask` lama, tes, dan konsumen awal
memakai `RAGAnswerer.answer()` dengan kontrak `AskResponse`. Seluruh logika
guardrail, kepercayaan, dan audit sitasi kini berada di
`src/generation/rag_generator.py` agar hanya ada satu implementasi.

`guard_reason` diimpor ulang di sini supaya `from src.generation.answerer
import guard_reason` (dipakai tes unit) tetap bekerja.
"""

from __future__ import annotations

import logging

from src.config import Settings
from src.generation.rag_generator import (  # noqa: F401 - re-export untuk kompatibilitas
    ALLOWED_CAPS,
    SKU_CODE_RE,
    RAGGenerator,
    guard_reason,
)
from src.generation.llm import LLMClient
from src.retrieval.hybrid_retriever import HybridRetriever
from src.schemas import AskResponse, MetadataFilter

logger = logging.getLogger(__name__)


class RAGAnswerer:
    """Kontrak lama -> `RAGGenerator` (tanpa duplikasi logika)."""

    def __init__(
        self,
        settings: Settings,
        retriever: HybridRetriever,
        llm: LLMClient,
        generator: RAGGenerator | None = None,
    ) -> None:
        self.settings = settings
        self.generator = generator or RAGGenerator(settings, retriever, llm)
        self._generator = self.generator

    def answer(
        self,
        question: str,
        top_k: int | None = None,
        filters: MetadataFilter | None = None,
        mode: str = "hybrid",
        use_reranker: bool = True,
    ) -> AskResponse:
        result = self._generator.generate(
            question,
            top_k=top_k,
            filters=filters,
            mode=mode,  # type: ignore[arg-type]
            use_reranker=use_reranker,
        )
        return AskResponse(
            question=result.question,
            answer=result.answer,
            refused=result.refused,
            refusal_reason=result.refusal_reason,
            citations=result.citations,
            context=result.sources,
            trace=result.trace,
            llm_provider=result.llm_provider,
            latency_ms=result.latency_ms,
        )
