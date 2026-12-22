"""Code-flow documentation untuk halaman `/simulation`.

Endpoint ini membaca source code aktual dari repo (via AST) lalu mengembalikan
7 node eksekusi beserta potongan kode, posisi baris, input/output, dan
penjelasan. Dengan begitu Code Flow Explorer tidak pernah menampilkan snippet
palsu atau salinan yang basi.
"""

from __future__ import annotations

import ast
import textwrap
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
REPO_URL = "https://github.com/Nosdovah/erp-hybrid-rag/blob/main"


def _extract_symbol(relative_path: str, symbol: str) -> dict[str, Any]:
    path = ROOT / relative_path
    source = path.read_text(encoding="utf-8")
    lines = source.splitlines()
    tree = ast.parse(source)

    body: list[ast.stmt] = tree.body
    node: ast.AST | None = None
    for part in symbol.split("."):
        found = None
        for item in body:
            if isinstance(item, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and item.name == part:
                found = item
                break
        if found is None:
            raise KeyError(f"symbol {symbol} tidak ditemukan di {relative_path}")
        node = found
        body = getattr(found, "body", [])

    if not isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
        raise KeyError(f"symbol {symbol} bukan code node")

    decorators = getattr(node, "decorator_list", [])
    start = min([node.lineno, *(d.lineno for d in decorators)]) - 1
    end = node.end_lineno or node.lineno
    code = textwrap.dedent("\n".join(lines[start:end]))
    return {
        "file": relative_path,
        "symbol": symbol,
        "start_line": start + 1,
        "end_line": end,
        "line_count": end - start,
        "code": code.rstrip(),
        "total_lines": len(lines),
    }


NODES: list[dict[str, Any]] = [
    {
        "id": "index-build",
        "phase": "OFFLINE",
        "title": "Index Build",
        "subtitle": "Menyiapkan korpus & index sekali di awal",
        "file": "src/ingestion/indexer.py",
        "symbol": "build_index",
        "description": (
            "Sebelum ada query, build_index memuat dokumen mentah (katalog SKU, SOP gudang, "
            "regulasi), memecahnya menjadi chunk bermetadata, lalu membangun dua index: "
            "BM25 untuk presisi kode/pasal dan dense index untuk kemiripan semantik. "
            "Hasilnya ditulis sebagai artefak + manifest checksum."
        ),
        "input": "data/raw/*.csv & *.md, konfigurasi chunk/embedding",
        "output": "data/bm25_index.pkl, index dense, data/index_manifest.json",
        "points": [
            "Chunk membawa metadata doc_type, sku_code, section_ref, effective_date untuk filter dan sitasi.",
            "Jika OPENAI_API_KEY kosong, LocalHashingEmbedder dipakai agar pipeline tetap deterministik.",
            "Manifest menyimpan jumlah chunk, backend, dan checksum file sumber.",
        ],
        "related": [{"id": "retrieval", "label": "Dipanggil saat query oleh HybridRetriever"}],
    },
    {
        "id": "request-contract",
        "phase": "REQUEST",
        "title": "Request Contract",
        "subtitle": "Pydantic memvalidasi batas input",
        "file": "src/api/schemas.py",
        "symbol": "AuditQueryRequest",
        "description": (
            "FastAPI memvalidasi body JSON sebelum handler dijalankan. AuditQueryRequest "
            "membatasi panjang pertanyaan, top_k, mode retrieval, dan filter metadata; "
            "to_filters() mengubah filter scalar menjadi MetadataFilter yang dipakai retriever."
        ),
        "input": "JSON body: question, top_k, doc_type?, sku_code?, mode, use_reranker",
        "output": "objek AuditQueryRequest tervalidasi + MetadataFilter",
        "points": [
            "extra='forbid' (lewat _StrictModel) menolak field asing alih-alih mengabaikannya.",
            "question dinormalisasi: spasi ganda dirapatkan sebelum validasi panjang.",
            "sku_code dinormalisasi ke uppercase; filter diteruskan ke dense, BM25, dan identifier.",
        ],
        "related": [{"id": "route-query", "label": "Diteruskan ke route query()"}],
    },
    {
        "id": "route-query",
        "phase": "API",
        "title": "Route Handler",
        "subtitle": "Orkestrasi request → response",
        "file": "src/api/routes.py",
        "symbol": "query",
        "description": (
            "Route POST /api/v1/query hanya mengorkestrasi: mengambil state aplikasi, "
            "mengubah filter, memanggil state.generator.generate(), mengubah SearchHit "
            "menjadi CitationItem, membentuk AuditQueryResponse, lalu menulis audit log."
        ),
        "input": "AuditQueryRequest + Request (request-id middleware)",
        "output": "AuditQueryResponse (answer, refused, confidence, citations, trace, latency)",
        "points": [
            "Tidak ada retrieval/LLM langsung di route; semua keputusan ada di RAGGenerator.",
            "citations dibentuk hanya dari chunk yang benar-benar ada di sources.",
            "write_audit() dipanggil setelah response valid dibentuk, bukan di dalam generator.",
        ],
        "related": [
            {"id": "retrieval", "label": "generator → retriever.search()"},
            {"id": "generation", "label": "generator.generate()"},
            {"id": "response-audit", "label": "write_audit()"},
        ],
    },
    {
        "id": "retrieval",
        "phase": "RETRIEVAL",
        "title": "Hybrid Retrieval",
        "subtitle": "Dense + BM25 + identifier → RRF → rerank",
        "file": "src/retrieval/hybrid_retriever.py",
        "symbol": "HybridRetriever.search",
        "description": (
            "Tiga jalur kandidat dijalankan sesuai mode: dense vector search, BM25, dan "
            "identifier_ranking khusus kode SKU/pasal. Kandidat digabung dengan weighted RRF, "
            "lalu pool teratas direrank dengan cross-encoder/lexical. Setiap skor dan waktu "
            "disimpan di RetrievalTrace untuk audit dan halaman simulasi."
        ),
        "input": "query, top_k, MetadataFilter?, mode, use_reranker",
        "output": "RetrievalResult: SearchHit[] (skor vector/BM25/RRF/rerank) + RetrievalTrace",
        "points": [
            "identifier_ranking memberi jalur presisi untuk kode seperti SKU-ELC-8849-B.",
            "Rerank hanya dijalankan pada pool (min(top_k*3, top_k_rerank*2)), bukan seluruh korpus.",
            "Seri skor reranker dipecah dengan posisi fusi agar hasil deterministik.",
        ],
        "related": [
            {"id": "generation", "label": "Hasil hits → RAGGenerator.generate()"},
            {"id": "evaluation", "label": "Skor retrieval diukur oleh evaluate()"},
        ],
    },
    {
        "id": "generation",
        "phase": "GENERATION",
        "title": "Grounding Gate & Generation",
        "subtitle": "Refusal deterministik sebelum LLM menjawab",
        "file": "src/generation/rag_generator.py",
        "symbol": "RAGGenerator.generate",
        "description": (
            "Generator melakukan sanitasi prompt-injection, memanggil retriever, menghitung "
            "confidence dari skor reranker, lalu menjalankan guard berurutan: overlap bukti, "
            "atribut yang tidak didukung (mis. harga), dan ambang confidence. Hanya jika lolos "
            "LLM/extractive answer dipanggil; sitasi diverifikasi dan marker invalid dibuang."
        ),
        "input": "question bersih, top_k, filter, mode, use_reranker",
        "output": "GenerationResult (answer, refused, refusal_reason, confidence, citations)",
        "points": [
            "Injection terdeteksi → langsung _refuse() tanpa retrieval, citations kosong.",
            "Tanpa sitasi valid → jawaban ditolak; tidak ada klaim tanpa bukti.",
            "Kegagalan guard mengembalikan trace dan sources tetap terisi untuk diagnosa.",
        ],
        "related": [
            {"id": "retrieval", "label": "Memanggil retriever.search()"},
            {"id": "response-audit", "label": "GenerationResult → AuditQueryResponse + audit"},
        ],
    },
    {
        "id": "response-audit",
        "phase": "AUDIT",
        "title": "Response & Audit Trail",
        "subtitle": "Setiap query meninggalkan jejak JSONL",
        "file": "src/api/audit.py",
        "symbol": "write_audit",
        "description": (
            "write_audit menambahkan timestamp dan event ke dict, menulis satu baris JSON ke "
            "logger dan file audit JSONL. Event query menyimpan request_id, filter, mode, "
            "refused, refusal_reason, confidence, jumlah sitasi, dan latency — cukup untuk "
            "mereproduksi keputusan tanpa menyimpan isi jawaban penuh."
        ),
        "input": "event + field terstruktur (request_id, refused, confidence, citations, ...)",
        "output": "record dict + baris JSONL di logs/audit.jsonl",
        "points": [
            "Kegagalan menulis file tidak menjatuhkan request; error hanya di-log.",
            "request_id berasal dari middleware X-Request-ID dan ikut di response header.",
            "Audit membuat setiap refusal/answer dapat ditelusuri ulang.",
        ],
        "related": [
            {"id": "route-query", "label": "Dipanggil di akhir route query()"},
            {"id": "evaluation", "label": "Metrik agregat berasal dari hasil generator"},
        ],
    },
    {
        "id": "evaluation",
        "phase": "EVALUATION",
        "title": "Evaluation Harness",
        "subtitle": "Metrik native atas golden dataset",
        "file": "src/generation/evaluator.py",
        "symbol": "evaluate",
        "description": (
            "evaluate menjalankan generator pada setiap item golden dataset, lalu menghitung "
            "retrieval_hit_rate, citation_coverage, refusal_accuracy, answer_term_hit_rate, "
            "avg_confidence, answer_rate_positive, dan latency. Pertanyaan negatif dinilai "
            "lewat refusal_accuracy, bukan cakupan sitasi."
        ),
        "input": "RAGGenerator, golden dataset items, top_k, include_generation",
        "output": "report: run_id, metrics, per_category, n_questions, duration_ms",
        "points": [
            "Benchmark dijalankan terhadap pipeline yang sama dengan endpoint /query.",
            "Metrik tidak mengklaim RAGAS penuh; engine native menghitung retrieval + grounding.",
            "per_category memisahkan SKU, SOP, regulasi, dan pertanyaan negatif.",
        ],
        "related": [
            {"id": "generation", "label": "Menggunakan RAGGenerator.generate()"},
            {"id": "retrieval", "label": "Mengukur kualitas hasil retrieval"},
        ],
    },
]


def build_code_flow() -> dict[str, Any]:
    """Bangun payload Code Flow Explorer dari source code aktual."""
    nodes: list[dict[str, Any]] = []
    for index, node in enumerate(NODES):
        extracted = _extract_symbol(node["file"], node["symbol"])
        nodes.append(
            {
                **node,
                **extracted,
                "github_url": f"{REPO_URL}/{extracted['file']}#L{extracted['start_line']}-L{extracted['end_line']}",
                "index": index,
            }
        )
    return {
        "project": "erp-hybrid-rag",
        "generated_from": "live source files via AST",
        "flow": "POST /api/v1/query → query() → RAGGenerator.generate() → HybridRetriever.search() → write_audit()",
        "nodes": nodes,
    }
