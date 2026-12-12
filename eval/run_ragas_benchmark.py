"""Benchmark RAG: Baseline Dense-Only vs Hybrid RRF vs Hybrid + Reranker.

Skrip ini mengevaluasi dua mode utama secara komparatif pada
``data/eval/golden_dataset.json``:

    A. baseline_dense_only   -- dense retrieval saja, tanpa BM25, tanpa reranker
    B. hybrid_rrf_rerank     -- dense + BM25 + weighted RRF + cross-encoder

Mode ``hybrid_rrf`` (tanpa reranker) ikut dihitung sebagai ablasi untuk
memisahkan kontribusi fusi dan kontribusi reranker.

Metrik yang dihitung
--------------------
RAGAS (4 metrik inti):
    faithfulness, answer_relevancy, context_precision, context_recall

Metrik khusus ERP:
    sku_exact_match_recall_at_3 -- kode SKU target harus muncul sebagai
    metadata ``sku_code`` pada 3 chunk teratas (bukan sekadar mirip teks).

Dua engine
----------
``native`` (default, offline)
    Implementasi formula RAGAS yang deterministik: klaim didukung diukur dari
    tumpang tindih token jawaban-konteks, relevansi jawaban dari cosine
    embedding, presisi/recall konteks dari identifier ERP. Tidak butuh API key,
    bisa dijalankan di CI, hasilnya reproducible.

``ragas``
    Framework RAGAS asli dengan LLM judge. Aktif otomatis bila paket ``ragas``
    terpasang DAN ``OPENAI_API_KEY`` tersedia; bisa dipaksa dengan
    ``--engine ragas``. Butuh biaya token.

Output
------
    eval/benchmark_results.json  -- metadata, agregat per mode, baris per pertanyaan
    eval/benchmark_report.md     -- tabel perbandingan siap tempel ke dokumen SDLC

Contoh
------
    python eval/run_ragas_benchmark.py
    python eval/run_ragas_benchmark.py --engine ragas --top-k 4
    python eval/run_ragas_benchmark.py --out-dir /tmp/bench
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import platform
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from eval import metrics as M  # noqa: E402
from src.api.deps import build_state  # noqa: E402

DATASET_PATH = ROOT / "data" / "eval" / "golden_dataset.json"
DEFAULT_OUT_DIR = ROOT / "eval"

MODES: list[dict[str, Any]] = [
    {
        "key": "baseline_dense_only",
        "label": "A. Baseline Dense-Only",
        "short": "A. Dense-only",
        "mode": "dense",
        "use_reranker": False,
        "primary": True,
        "description": "Embedding + vector search saja; tanpa BM25, tanpa reranker.",
    },
    {
        "key": "hybrid_rrf",
        "label": "B0. Hybrid RRF (ablasi)",
        "short": "B0. Hybrid RRF",
        "mode": "hybrid",
        "use_reranker": False,
        "primary": False,
        "description": "Dense + BM25 + weighted RRF; tanpa reranker.",
    },
    {
        "key": "hybrid_rrf_rerank",
        "label": "B. Hybrid + RRF + Reranker",
        "short": "B. Hybrid+Rerank",
        "mode": "hybrid",
        "use_reranker": True,
        "primary": True,
        "description": "Dense + BM25 + weighted RRF + cross-encoder reranker.",
    },
]

RAGAS_METRICS = ("faithfulness", "answer_relevancy", "context_precision", "context_recall")


# --------------------------------------------------------------------------- #
# Dataset
# --------------------------------------------------------------------------- #
def load_dataset(path: Path = DATASET_PATH) -> list[dict[str, Any]]:
    """Baca dan validasi golden dataset (format list JSON)."""
    if not path.exists():
        raise SystemExit(f"dataset tidak ditemukan: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict) and "items" in data:
        data = data["items"]
    if not isinstance(data, list) or not data:
        raise SystemExit("golden dataset harus berupa list tidak kosong")

    required = {"id", "category", "question", "ground_truth", "expected_sku_or_pasal"}
    seen: set[str] = set()
    for idx, item in enumerate(data):
        missing = required - set(item)
        if missing:
            raise SystemExit(f"item #{idx} kehilangan field: {sorted(missing)}")
        if item["id"] in seen:
            raise SystemExit(f"id duplikat: {item['id']}")
        seen.add(item["id"])
    return data


def dataset_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


# --------------------------------------------------------------------------- #
# Eksekusi retrieval + generasi
# --------------------------------------------------------------------------- #
def _p50(values: Sequence[float]) -> float:
    return round(statistics.median(values), 2) if values else 0.0


def _p95(values: Sequence[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, int(round(0.95 * (len(ordered) - 1))))
    return round(ordered[idx], 2)


def _mean(values: Sequence[float | None]) -> float | None:
    data = [v for v in values if v is not None]
    return round(sum(data) / len(data), 4) if data else None


def run_mode(state: Any, dataset: list[dict[str, Any]], cfg: dict[str, Any], top_k: int) -> list[dict[str, Any]]:
    """Jalankan satu konfigurasi retrieval untuk seluruh pertanyaan."""
    embedder = state.retriever._embedder  # noqa: SLF001 - embedder yang sama dengan produksi
    rows: list[dict[str, Any]] = []

    for item in dataset:
        identifiers = M.identifier_list(item["expected_sku_or_pasal"])
        negative = not identifiers
        started = time.perf_counter()
        resp = state.generator.generate(
            item["question"],
            top_k=top_k,
            mode=cfg["mode"],
            use_reranker=cfg["use_reranker"],
        )
        latency_ms = round((time.perf_counter() - started) * 1000, 2)

        hits = list(resp.sources)
        contexts = [h.text for h in hits]
        skus = [ident for ident in identifiers if M.SKU_PATTERN.match(M._norm(ident))]

        faithfulness: float | None = None
        relevancy: float | None = None
        precision: float | None = None
        recall: float | None = None
        sku_recall: float | None = None
        answer_identifiers = [ident for ident in identifiers if M.answer_mentions_identifier(resp.answer, ident)]

        if not negative:
            faithfulness = round(M.faithfulness(resp.answer, contexts), 4)
            q_vec = embedder.embed_query(item["question"])
            a_vec = embedder.embed_query(resp.answer)
            relevancy = round(M.answer_relevancy(q_vec, a_vec), 4)
            precision = round(M.identifier_precision(hits, identifiers), 4)
            recall = round(M.identifier_recall(hits, identifiers), 4)
            sku_recall = M.sku_exact_recall_at_k(hits, skus, k=3)

        row: dict[str, Any] = {
            "mode": cfg["key"],
            "id": item["id"],
            "category": item["category"],
            "question": item["question"],
            "ground_truth": item["ground_truth"],
            "expected": identifiers,
            "answer": resp.answer,
            "refused": resp.refused,
            "refusal_reason": resp.refusal_reason,
            "confidence": resp.confidence,
            "confidence_status": resp.confidence_status,
            "citations": [c.marker for c in resp.citations],
            "latency_ms": latency_ms,
            "faithfulness": faithfulness,
            "answer_relevancy": relevancy,
            "context_precision": precision,
            "context_recall": recall,
            "sku_exact_match_recall_at_3": sku_recall,
            "answer_mentions_all_identifiers": (not negative and len(answer_identifiers) == len(identifiers)),
            "answer_mentions_any_identifier": (not negative and bool(answer_identifiers)),
            "has_citation": bool(resp.citations),
            "refusal_correct": (negative and resp.refused) if negative else None,
            "retrieved": [
                {
                    "chunk_id": h.chunk_id,
                    "source_doc": h.source_doc,
                    "section_ref": h.section_ref,
                    "sku_code": h.sku_code,
                    "text": h.text[:1200],
                    "vector_score": h.vector_score,
                    "bm25_score": h.bm25_score,
                    "rrf_score": h.rrf_score,
                    "rerank_score": h.rerank_score,
                }
                for h in hits
            ],
        }
        rows.append(row)
    return rows


# --------------------------------------------------------------------------- #
# RAGAS asli (opsional)
# --------------------------------------------------------------------------- #
def ragas_available() -> bool:
    return importlib.util.find_spec("ragas") is not None and bool(os.getenv("OPENAI_API_KEY"))


def _ragas_samples(rows: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    samples: list[dict[str, Any]] = []
    for row in rows:
        if not row["expected"]:
            continue  # pertanyaan negatif tidak punya ground truth untuk dinilai RAGAS
        samples.append(
            {
                "user_input": row["question"],
                "response": row["answer"],
                "retrieved_contexts": [chunk["text"] for chunk in row["retrieved"]],
                "reference": row["ground_truth"],
            }
        )
    return samples


def run_ragas(
    rows: Sequence[dict[str, Any]], judge_model: str, embedding_model: str
) -> dict[tuple[str, str], dict[str, float]]:
    """Hitung empat metrik RAGAS dengan LLM judge. Mengembalikan skor per (mode, id)."""
    try:
        from langchain_openai import ChatOpenAI, OpenAIEmbeddings
        from ragas import EvaluationDataset, evaluate
        from ragas.embeddings import LangchainEmbeddingsWrapper
        from ragas.llms import LangchainLLMWrapper
        from ragas.metrics import AnswerRelevancy, ContextPrecision, ContextRecall, Faithfulness
    except Exception as exc:  # noqa: BLE001 - instalasi opsional
        raise SystemExit(
            "engine ragas tidak siap. Pasang `pip install ragas==0.2.14 langchain-openai` "
            f"dan set OPENAI_API_KEY. Detail: {exc}"
        ) from exc

    judge = LangchainLLMWrapper(ChatOpenAI(model=judge_model, temperature=0))
    embeddings = LangchainEmbeddingsWrapper(OpenAIEmbeddings(model=embedding_model))

    samples = _ragas_samples(rows)
    if not samples:
        return {}

    result = evaluate(
        dataset=EvaluationDataset.from_list(samples),
        metrics=[Faithfulness(), AnswerRelevancy(), ContextPrecision(), ContextRecall()],
        llm=judge,
        embeddings=embeddings,
        raise_exceptions=False,
    )
    frame = result.to_pandas()

    positive_rows = [row for row in rows if row["expected"]]
    if len(frame) != len(positive_rows):
        raise SystemExit(f"jumlah baris RAGAS ({len(frame)}) tidak cocok dengan item positif ({len(positive_rows)})")

    scores: dict[tuple[str, str], dict[str, float]] = {}
    for row, (_, scored) in zip(positive_rows, frame.iterrows()):
        values: dict[str, float] = {}
        for metric in RAGAS_METRICS:
            raw = scored.get(metric)
            try:
                values[metric] = round(float(raw), 4)
            except (TypeError, ValueError):
                values[metric] = 0.0
        scores[(row["mode"], row["id"])] = values
    return scores


# --------------------------------------------------------------------------- #
# Agregasi
# --------------------------------------------------------------------------- #
def summarize(rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
    positive = [r for r in rows if r["expected"]]
    negative = [r for r in rows if not r["expected"]]
    answered = [r for r in positive if not r["refused"]]
    latencies = [r["latency_ms"] for r in rows]

    return {
        "n_questions": len(rows),
        "n_positive": len(positive),
        "n_negative": len(negative),
        "answered_positive": len(answered),
        "answer_rate_positive": round(len(answered) / len(positive), 4) if positive else 0.0,
        "refusal_accuracy": _mean([1.0 if r["refusal_correct"] else 0.0 for r in negative]),
        "faithfulness": _mean([r["faithfulness"] for r in positive]),
        "answer_relevancy": _mean([r["answer_relevancy"] for r in positive]),
        "context_precision": _mean([r["context_precision"] for r in positive]),
        "context_recall": _mean([r["context_recall"] for r in positive]),
        "sku_exact_match_recall_at_3": _mean([r["sku_exact_match_recall_at_3"] for r in rows]),
        "answer_identifier_rate": _mean([1.0 if r["answer_mentions_all_identifiers"] else 0.0 for r in positive]),
        "citation_coverage": _mean([1.0 if (not r["refused"] and r["has_citation"]) else 0.0 for r in positive]),
        "latency_p50_ms": _p50(latencies),
        "latency_p95_ms": _p95(latencies),
    }


def summarize_by_category(rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for category in sorted({r["category"] for r in rows}):
        subset = [r for r in rows if r["category"] == category]
        positive = [r for r in subset if r["expected"]]
        entry: dict[str, Any] = {"n": len(subset)}
        values = {
            "faithfulness": _mean([r["faithfulness"] for r in positive]),
            "answer_relevancy": _mean([r["answer_relevancy"] for r in positive]),
            "context_precision": _mean([r["context_precision"] for r in positive]),
            "context_recall": _mean([r["context_recall"] for r in positive]),
            "sku_exact_match_recall_at_3": _mean([r["sku_exact_match_recall_at_3"] for r in subset]),
            "refusal_accuracy": _mean([1.0 if r["refusal_correct"] else 0.0 for r in subset if not r["expected"]]),
        }
        entry.update({k: v for k, v in values.items() if v is not None})
        out[category] = entry
    return out


def build_totals(per_mode_rows: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    return {
        cfg["key"]: {
            "label": cfg["label"],
            "mode": cfg["mode"],
            "use_reranker": cfg["use_reranker"],
            "summary": summarize(per_mode_rows[cfg["key"]]),
            "per_category": summarize_by_category(per_mode_rows[cfg["key"]]),
        }
        for cfg in MODES
    }


# --------------------------------------------------------------------------- #
# Laporan Markdown
# --------------------------------------------------------------------------- #
def _fmt(value: Any, digits: int = 3) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def _delta(baseline: float | None, hybrid: float | None) -> str:
    if baseline is None or hybrid is None:
        return "n/a"
    diff = hybrid - baseline
    arrow = "▲" if diff > 0.0005 else ("▼" if diff < -0.0005 else "=")
    return f"{arrow} {diff:+.3f}"


def render_report(meta: dict[str, Any], totals: dict[str, Any], rows_by_mode: dict[str, list[dict[str, Any]]]) -> str:
    baseline = totals["baseline_dense_only"]["summary"]
    hybrid = totals["hybrid_rrf_rerank"]["summary"]
    ablation = totals["hybrid_rrf"]["summary"]

    lines: list[str] = []
    lines.append("# Benchmark RAG — Baseline Dense-Only vs Hybrid + Reranker")
    lines.append("")
    lines.append(f"- **Dijalankan:** {meta['generated_at']}")
    lines.append(f"- **Dataset:** `{meta['dataset']}` (sha256 `{meta['dataset_sha256']}`)")
    lines.append(
        f"- **Jumlah pertanyaan:** {meta['n_questions']} "
        f"({meta['n_positive']} berjawaban, {meta['n_negative']} negatif)"
    )
    lines.append(f"- **Top-k konteks:** {meta['top_k']}")
    lines.append(f"- **Engine metrik:** `{meta['engine']}`")
    if meta["engine"] == "ragas":
        lines.append(f"- **LLM judge:** `{meta['judge_model']}` · **Embedding judge:** `{meta['embedding_model']}`")
    else:
        lines.append("- **Catatan engine:** formula RAGAS deterministik (tanpa LLM judge); lihat bagian Metodologi.")
    lines.append(
        f"- **Backend:** dense `{meta['backends'].get('dense')}`, sparse `{meta['backends'].get('sparse')}`, "
        f"reranker `{meta['backends'].get('reranker')}`"
    )
    lines.append("")

    lines.append("## 1. Perbandingan Utama")
    lines.append("")
    lines.append("| Metrik | A. Dense-Only | B0. Hybrid RRF | B. Hybrid + Reranker | Δ (B − A) |")
    lines.append("|---|---:|---:|---:|---:|")
    metric_rows = [
        ("faithfulness", "Faithfulness"),
        ("answer_relevancy", "Answer relevancy"),
        ("context_precision", "Context precision"),
        ("context_recall", "Context recall"),
        ("sku_exact_match_recall_at_3", "ERP: SKU exact recall@3"),
        ("answer_identifier_rate", "ERP: jawaban menyebut identifier"),
        ("citation_coverage", "ERP: cakupan sitasi"),
        ("answer_rate_positive", "ERP: berhasil dijawab"),
        ("refusal_accuracy", "ERP: penolakan benar (negatif)"),
        ("latency_p50_ms", "Latency p50 (ms)"),
    ]
    for key, label in metric_rows:
        lines.append(
            f"| {label} | {_fmt(baseline.get(key))} | {_fmt(ablation.get(key))} | "
            f"{_fmt(hybrid.get(key))} | {_delta(baseline.get(key), hybrid.get(key))} |"
        )
    lines.append("")
    lines.append(
        f"B menyelesaikan {hybrid['answered_positive']}/{hybrid['n_positive']} pertanyaan berjawaban; "
        f"A menyelesaikan {baseline['answered_positive']}/{baseline['n_positive']}."
    )
    lines.append("")

    lines.append("## 2. Metrik per Kategori (A vs B)")
    lines.append("")
    lines.append("| Kategori | n | Context recall A | Context recall B | SKU recall@3 A | SKU recall@3 B |")
    lines.append("|---|---:|---:|---:|---:|---:|")
    for category in sorted(totals["baseline_dense_only"]["per_category"]):
        a = totals["baseline_dense_only"]["per_category"][category]
        b = totals["hybrid_rrf_rerank"]["per_category"].get(category, {})
        lines.append(
            f"| {category} | {a.get('n', 0)} | {_fmt(a.get('context_recall'))} | "
            f"{_fmt(b.get('context_recall'))} | {_fmt(a.get('sku_exact_match_recall_at_3'))} | "
            f"{_fmt(b.get('sku_exact_match_recall_at_3'))} |"
        )
    lines.append("")

    lines.append("## 3. Kasus Gagal pada Mode B")
    lines.append("")
    failures = [
        r for r in rows_by_mode["hybrid_rrf_rerank"] if r["expected"] and not r["answer_mentions_all_identifiers"]
    ]
    if not failures:
        lines.append("Tidak ada: seluruh pertanyaan berjawaban menyebut identifier yang diharapkan.")
    else:
        lines.append("| ID | Pertanyaan | Identifier diharapkan | Refused | Alasan |")
        lines.append("|---|---|---|---|---|")
        for row in failures:
            question = row["question"].replace("|", "/")
            reason = (row["refusal_reason"] or "-").replace("|", "/")
            lines.append(
                f"| {row['id']} | {question[:90]} | {', '.join(row['expected'])} | "
                f"{'ya' if row['refused'] else 'tidak'} | {reason[:70]} |"
            )
    lines.append("")

    lines.append("## 4. Contoh Perbedaan Peringkat")
    lines.append("")
    lines.append("| ID | Target | Peringkat target di A | Peringkat target di B |")
    lines.append("|---|---|---|---|")
    rows_a = {r["id"]: r for r in rows_by_mode["baseline_dense_only"]}
    rows_b = {r["id"]: r for r in rows_by_mode["hybrid_rrf_rerank"]}
    differences = 0
    for item_id in sorted(rows_a):
        expected = rows_a[item_id]["expected"]
        if not expected:
            continue
        rank_a = M.rank_of_identifier(rows_a[item_id]["retrieved"], expected[0])
        rank_b = M.rank_of_identifier(rows_b[item_id]["retrieved"], expected[0])
        if rank_a != rank_b:
            differences += 1
            lines.append(
                f"| {item_id} | {expected[0]} | {rank_a or 'tidak ada'} | {rank_b or 'tidak ada'} |"
            )
    if not differences:
        lines.append("| — | — | — | — |")
    lines.append("")

    lines.append("## 5. Metodologi")
    lines.append("")
    if meta["engine"] == "ragas":
        lines.append(
            "Metrik dihitung oleh framework RAGAS dengan LLM judge dan embedding judge "
            "seperti tercantum pada metadata di atas."
        )
    else:
        lines.append(
            "Engine `native` mengikuti definisi RAGAS dengan penilai deterministik: "
            "**faithfulness** = proporsi klaim jawaban yang tumpang tindih tokennya ≥ 0,6 dengan konteks; "
            "**answer_relevancy** = cosine(embedding pertanyaan, embedding jawaban); "
            "**context_precision** = average precision biner atas chunk yang memuat identifier target; "
            "**context_recall** = proporsi identifier target yang tercakup konteks. "
            "Relevansi dinilai dari metadata (kode SKU, ID SOP, nomor pasal), bukan kemiripan teks, "
            "sehingga tidak bisa lulus karena parafrase."
        )
    lines.append(
        "Pertanyaan negatif (2 item) tidak dihitung pada metrik konteks karena tidak punya ground truth; "
        "perilakunya dinilai lewat `refusal_accuracy`."
    )
    lines.append("")

    lines.append("## 6. Batasan")
    lines.append("")
    lines.append(
        "- Reranker pada run ini mengikuti `RERANKER_MODEL` di environment; bila `lexical`, "
        "kolom reranker adalah fallback leksikal, bukan cross-encoder neural."
    )
    lines.append(
        "- Bila `OPENAI_API_KEY`/Pinecone tidak diisi, dense memakai embedding hashing lokal; "
        "angka absolut dapat berbeda dengan produksi, tetapi perbandingan A vs B tetap sah "
        "karena keduanya memakai backend yang sama."
    )
    lines.append(
        "- Golden dataset berisi 20 pertanyaan; cukup untuk regresi komparatif, belum untuk klaim statistik."
    )
    lines.append("")
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Benchmark RAGAS: dense-only vs hybrid + reranker")
    parser.add_argument("--engine", choices=("auto", "native", "ragas"), default="auto")
    parser.add_argument("--top-k", type=int, default=4)
    parser.add_argument("--dataset", type=Path, default=DATASET_PATH)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--judge-model", default=os.getenv("RAGAS_JUDGE_MODEL", "gpt-4.1-mini"))
    parser.add_argument("--embedding-model", default=os.getenv("RAGAS_EMBEDDING_MODEL", "text-embedding-3-small"))
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    dataset = load_dataset(args.dataset)

    engine = args.engine
    if engine == "auto":
        engine = "ragas" if ragas_available() else "native"
    if engine == "ragas" and not ragas_available():
        raise SystemExit(
            "engine ragas diminta tetapi paket `ragas` atau OPENAI_API_KEY tidak tersedia. "
            "Gunakan --engine native untuk run offline."
        )

    started = time.perf_counter()
    state = build_state()
    rows_by_mode: dict[str, list[dict[str, Any]]] = {}
    for cfg in MODES:
        rows_by_mode[cfg["key"]] = run_mode(state, dataset, cfg, top_k=args.top_k)
        summary = summarize(rows_by_mode[cfg["key"]])
        print(
            f"[{cfg['key']}] recall={_fmt(summary['context_recall'])} "
            f"precision={_fmt(summary['context_precision'])} "
            f"sku@3={_fmt(summary['sku_exact_match_recall_at_3'])} "
            f"answered={summary['answered_positive']}/{summary['n_positive']}"
        )

    if engine == "ragas":
        scores = run_ragas(
            [row for rows in rows_by_mode.values() for row in rows],
            judge_model=args.judge_model,
            embedding_model=args.embedding_model,
        )
        for rows in rows_by_mode.values():
            for row in rows:
                row.update(scores.get((row["mode"], row["id"]), {}))

    totals = build_totals(rows_by_mode)
    n_positive = sum(1 for item in dataset if M.identifier_list(item["expected_sku_or_pasal"]))
    meta = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "dataset": (
            str(args.dataset.resolve().relative_to(ROOT))
            if args.dataset.resolve().is_relative_to(ROOT)
            else str(args.dataset)
        ),
        "dataset_sha256": dataset_digest(args.dataset),
        "n_questions": len(dataset),
        "n_positive": n_positive,
        "n_negative": len(dataset) - n_positive,
        "top_k": args.top_k,
        "engine": engine,
        "judge_model": args.judge_model if engine == "ragas" else None,
        "embedding_model": args.embedding_model if engine == "ragas" else None,
        "backends": dict(state.retriever.backends),
        "duration_ms": round((time.perf_counter() - started) * 1000, 2),
        "python": platform.python_version(),
        "modes": [{k: cfg[k] for k in ("key", "label", "mode", "use_reranker", "description")} for cfg in MODES],
        "metric_definitions": {
            "faithfulness": "proporsi klaim jawaban yang didukung konteks",
            "answer_relevancy": "cosine(embedding pertanyaan, embedding jawaban)",
            "context_precision": "average precision chunk relevan (identifier target)",
            "context_recall": "proporsi identifier target yang tercakup konteks",
            "sku_exact_match_recall_at_3": "semua kode SKU target muncul di metadata 3 chunk teratas",
        },
    }

    payload = {
        "meta": meta,
        "modes": totals,
        "rows": [row for cfg in MODES for row in rows_by_mode[cfg["key"]]],
    }

    out_dir = args.out_dir if args.out_dir.is_absolute() else ROOT / args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "benchmark_results.json"
    md_path = out_dir / "benchmark_report.md"
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    md_path.write_text(render_report(meta, totals, rows_by_mode), encoding="utf-8")

    elapsed = time.perf_counter() - started
    print(f"engine={engine} durasi={elapsed:.2f}s")
    print(f"hasil: {json_path}")
    print(f"laporan: {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
