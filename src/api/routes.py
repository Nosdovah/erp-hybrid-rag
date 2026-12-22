"""Endpoint REST Task 3 + alias kompatibilitas.

Endpoint utama (kontrak baru):

- `POST /api/v1/ingest`   -> bangun ulang index dense + BM25, kembalikan ringkasan.
- `POST /api/v1/query`    -> hybrid retrieval + jawaban bersitasi + status kepercayaan.
- `POST /api/v1/evaluate` -> metrik native atas golden dataset (bukan RAGAS; lihat Task 4).
- `GET  /api/v1/health`   -> status proses, backend, jumlah chunk, uptime.

Alias lama (`/search`, `/ask`, `/documents`, `/skus`, `/stats`, `/eval/latest`)
tetap tersedia agar UI/klien sebelumnya tidak pecah. Setiap keputusan penting
ditulis ke audit log JSON Lines melalui `src.api.audit.write_audit`.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Request

from src.api.audit import preview, write_audit
from src.api.code_flow import build_code_flow
from src.api.deps import benchmark_path, build_state, get_state, reset_state
from src.api.schemas import (
    AuditQueryRequest,
    AuditQueryResponse,
    CitationItem,
    EvaluateRequest,
    EvaluateResponse,
    HealthResponse,
    IngestRequest,
    IngestResponse,
)
from src.generation.evaluator import evaluate, load_dataset
from src.generation.rag_generator import snippet
from src.schemas import (
    AskRequest,
    AskResponse,
    SearchRequest,
    SearchResponse,
)

logger = logging.getLogger(__name__)
router = APIRouter()

ROOT = Path(__file__).resolve().parents[2]


def _request_id(request: Request | None) -> str | None:
    if request is None:
        return None
    return getattr(request.state, "request_id", None)


def _citation_items(result) -> tuple[list[CitationItem], list[CitationItem]]:
    """Ubah hasil generator menjadi item sitasi + daftar seluruh sumber."""
    by_chunk = {hit.chunk_id: hit for hit in result.sources}
    citations = [
        CitationItem.from_hit(by_chunk[citation.chunk_id], snippet(by_chunk[citation.chunk_id].text))
        for citation in result.citations
        if citation.chunk_id in by_chunk
    ]
    sources = [CitationItem.from_hit(hit, snippet(hit.text)) for hit in result.sources]
    return citations, sources


# --------------------------------------------------------------------------- #
# Ops
# --------------------------------------------------------------------------- #
@router.get("/code-flow", tags=["docs"])
def code_flow() -> dict:
    """Code Flow Explorer: source aktual dari repo untuk halaman simulasi."""
    return build_code_flow()


@router.get("/health", response_model=HealthResponse, tags=["ops"])
def health() -> HealthResponse:
    state = get_state()
    return HealthResponse(
        status="ok" if state.chunks > 0 else "degraded",
        version=state.settings.app_version,
        backends={**state.settings.describe(), **state.retriever.backends},
        indexed_chunks=state.chunks,
        uptime_seconds=state.uptime_seconds,
    )


@router.post("/ingest", response_model=IngestResponse, tags=["ops"])
def ingest(payload: IngestRequest, request: Request) -> IngestResponse:
    if not payload.rebuild:
        raise HTTPException(status_code=400, detail="hanya rebuild=true yang didukung pada versi ini")

    if payload.reset_state:
        reset_state()
    state = build_state(rebuild=True)
    meta = json.loads(state.settings.manifest_path.read_text(encoding="utf-8"))

    response = IngestResponse(
        chunks=meta["chunks"],
        by_doc_type=meta["by_doc_type"],
        embedding_backend=meta["embedding"],
        vector_backend=meta["vector_backend"],
        bm25_path=str(state.settings.bm25_path),
        manifest_path=str(state.settings.manifest_path),
        duration_ms=float(meta.get("duration_ms", 0.0)),
        files=meta.get("files") or meta.get("source_files", {}),
    )
    write_audit(
        "ingest",
        request_id=_request_id(request),
        chunks=response.chunks,
        by_doc_type=response.by_doc_type,
        embedding_backend=response.embedding_backend,
        vector_backend=response.vector_backend,
        duration_ms=response.duration_ms,
    )
    return response


# --------------------------------------------------------------------------- #
# Query (generasi bersitasi)
# --------------------------------------------------------------------------- #
@router.post("/query", response_model=AuditQueryResponse, tags=["generation"])
def query(payload: AuditQueryRequest, request: Request) -> AuditQueryResponse:
    state = get_state()
    filters = payload.to_filters()

    result = state.generator.generate(
        payload.question,
        top_k=payload.top_k,
        filters=filters,
        mode=payload.mode,
        use_reranker=payload.use_reranker,
    )
    citations, sources = _citation_items(result)

    response = AuditQueryResponse(
        question=result.question,
        answer=result.answer,
        refused=result.refused,
        refusal_reason=result.refusal_reason,
        confidence=result.confidence,
        confidence_threshold=result.confidence_threshold,
        confidence_status=result.confidence_status,
        injection_detected=result.injection_detected,
        citations=citations,
        sources=sources,
        trace=result.trace,
        llm_provider=result.llm_provider,
        latency_ms=result.latency_ms,
    )

    write_audit(
        "query",
        request_id=_request_id(request),
        question=preview(payload.question),
        filters={"doc_type": payload.doc_type, "sku_code": payload.sku_code},
        mode=payload.mode,
        refused=response.refused,
        refusal_reason=response.refusal_reason,
        confidence=response.confidence,
        confidence_status=response.confidence_status,
        injection_detected=response.injection_detected,
        citations=[c.source_doc for c in response.citations],
        n_sources=len(response.sources),
        latency_ms=response.latency_ms,
    )
    return response


# --------------------------------------------------------------------------- #
# Evaluate
# --------------------------------------------------------------------------- #
@router.post("/evaluate", response_model=EvaluateResponse, tags=["evaluation"])
def run_evaluate(payload: EvaluateRequest, request: Request) -> EvaluateResponse:
    state = get_state()
    dataset_path = Path(payload.dataset).resolve() if payload.dataset else state.settings.eval_dir / "golden_dataset.json"

    try:
        dataset_path.relative_to(ROOT / "data")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="dataset harus berada di dalam direktori data/") from exc

    if not dataset_path.exists():
        raise HTTPException(status_code=404, detail=f"dataset tidak ditemukan: {dataset_path}")

    items = load_dataset(dataset_path)
    if payload.limit:
        items = items[: payload.limit]

    report = evaluate(
        state.generator,
        items,
        top_k=payload.top_k,
        include_generation=payload.include_generation,
    )

    response = EvaluateResponse(
        run_id=report["run_id"],
        generated_at=report["generated_at"],
        engine=report["engine"],
        dataset=str(dataset_path),
        n_questions=report["n_questions"],
        metrics=report["metrics"],
        per_category=report["per_category"],
        duration_ms=report["duration_ms"],
    )
    write_audit(
        "evaluate",
        request_id=_request_id(request),
        run_id=response.run_id,
        dataset=str(dataset_path),
        n_questions=response.n_questions,
        metrics=response.metrics,
        duration_ms=response.duration_ms,
    )
    return response


# --------------------------------------------------------------------------- #
# Alias kompatibilitas (UI/klien lama)
# --------------------------------------------------------------------------- #
@router.get("/stats", tags=["ops"])
def stats() -> dict:
    state = get_state()
    manifest_file = state.settings.manifest_path
    manifest = json.loads(manifest_file.read_text(encoding="utf-8")) if manifest_file.exists() else {}
    return {
        "chunks": state.chunks,
        "backends": state.retriever.backends,
        "manifest": manifest,
        "started_at": state.started_at,
    }


@router.post("/search", response_model=SearchResponse, tags=["retrieval"])
def search(payload: SearchRequest) -> SearchResponse:
    state = get_state()
    result = state.retriever.search(
        payload.query,
        top_k=payload.top_k,
        filters=payload.filters,
        use_reranker=payload.use_reranker,
        mode=payload.mode,
    )
    return SearchResponse(query=payload.query, hits=result.hits, trace=result.trace)


@router.post("/ask", response_model=AskResponse, tags=["generation"], deprecated=True)
def ask(payload: AskRequest) -> AskResponse:
    """Alias lama; gunakan `/query` untuk respons dengan status kepercayaan."""
    state = get_state()
    return state.answerer.answer(payload.question, top_k=payload.top_k, filters=payload.filters)


@router.get("/eval/latest", tags=["evaluation"])
def eval_latest() -> dict:
    path = benchmark_path()
    if not path.exists():
        raise HTTPException(status_code=404, detail="benchmark belum dijalankan: eval/run_ragas_benchmark.py")
    return json.loads(path.read_text(encoding="utf-8"))


@router.get("/documents/{doc_id}", tags=["retrieval"])
def get_document(doc_id: str) -> dict:
    state = get_state()
    matches = [c for c in state.retriever._chunks.values() if c.source_doc.lower() == doc_id.lower()]  # noqa: SLF001
    if not matches:
        raise HTTPException(status_code=404, detail=f"dokumen {doc_id} tidak ditemukan")
    return {
        "doc_id": matches[0].source_doc,
        "title": matches[0].title,
        "doc_type": matches[0].doc_type,
        "chunks": [
            {"chunk_id": c.chunk_id, "section": c.section_ref, "text": c.text} for c in matches
        ],
    }


@router.get("/skus", tags=["retrieval"])
def list_skus(q: str | None = Query(default=None, description="filter substring kode/nama"), limit: int = 20) -> dict:
    state = get_state()
    items = []
    for chunk in state.retriever._chunks.values():  # noqa: SLF001
        if chunk.doc_type != "sku":
            continue
        if q and q.lower() not in chunk.source_doc.lower() and q.lower() not in chunk.title.lower():
            continue
        items.append(
            {
                "sku_code": chunk.sku_code or chunk.source_doc,
                "title": chunk.title,
                "lokasi_rak": chunk.metadata.get("lokasi_rak"),
                "status_aktif": chunk.metadata.get("status_aktif"),
            }
        )
        if len(items) >= limit:
            break
    return {"count": len(items), "items": items}
