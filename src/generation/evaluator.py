"""Evaluasi cepat (native) untuk endpoint `/evaluate`.

Ini bukan RAGAS. RAGAS membutuhkan LLM judge dan dijalankan oleh
`eval/run_ragas_benchmark.py` (Task 4). Modul ini menyediakan metrik deterministik
yang bisa dihitung tanpa API key supaya endpoint `/evaluate` tetap berguna:

- `retrieval_hit_rate`  : dokumen/pasal yang diharapkan muncul di sumber teratas.
- `citation_coverage`   : proporsi jawaban (yang tidak ditolak) yang punya sitasi valid.
- `refusal_accuracy`    : negatif ditolak, positif dijawab.
- `answer_term_hit_rate`: angka/kode kunci dari ground truth muncul di jawaban.
- `latency_p50_ms`      : median latensi per pertanyaan.

Metrik dihitung per pertanyaan lalu diagregasi, sehingga bisa dipecah per
kategori (`sku_lookup`, `sop_gudang`, `audit_pajak`, `negative_unanswerable`).
"""

from __future__ import annotations

import json
import re
import statistics
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Sequence

from src.generation.rag_generator import RAGGenerator, snippet  # noqa: F401 - snippet dipakai pemanggil
from src.schemas import SearchHit

NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)?\s?(?:%|jam|hari|bulan|tahun|pcs|rp)?", re.IGNORECASE)
CODE_RE = re.compile(r"\b(?:SKU|SOP|REG)-[A-Z0-9-]+\b")


def load_dataset(path: Path) -> list[dict[str, Any]]:
    items = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(items, list) or not items:
        raise ValueError(f"dataset {path} kosong atau bukan list")
    return items


def expected_values(item: dict[str, Any]) -> list[str]:
    exp = item.get("expected_sku_or_pasal")
    if exp is None:
        return []
    return exp if isinstance(exp, list) else [exp]


def expected_hit(item: dict[str, Any], hits: Sequence[SearchHit]) -> bool:
    for expected in expected_values(item):
        if expected.startswith("Pasal") and "Ayat" in expected:
            if any(h.doc_type == "regulasi" and expected.lower() in h.section_ref.lower() for h in hits):
                return True
        elif any(h.source_doc == expected for h in hits):
            return True
    return False


def salient_terms(ground_truth: str) -> list[str]:
    """Angka dan kode yang wajib muncul agar jawaban dianggap menjawab."""
    terms = {m.group(0).strip().lower() for m in NUMBER_RE.finditer(ground_truth)}
    terms |= {m.group(0).upper() for m in CODE_RE.finditer(ground_truth)}
    # Buang potongan yang terlalu umum ("1", "2") agar tidak memberi nilai gratis.
    return sorted(t for t in terms if len(t) > 1)


def answer_covers(answer: str, ground_truth: str) -> bool:
    lowered = answer.lower()
    terms = salient_terms(ground_truth)
    if not terms:
        return bool(answer.strip())
    return any(term.lower() in lowered for term in terms)


def _mean_opt(values: Iterable[float | None]) -> float | None:
    data = [v for v in values if v is not None]
    return round(sum(data) / len(data), 4) if data else None


def _mean(values: Iterable[float | None]) -> float:
    """Rata-rata yang mengabaikan None (pertanyaan negatif tidak dihitung)."""
    data = [v for v in values if v is not None]
    return round(sum(data) / len(data), 4) if data else 0.0


def evaluate(
    generator: RAGGenerator,
    items: Sequence[dict[str, Any]],
    top_k: int = 4,
    include_generation: bool = True,
) -> dict[str, Any]:
    started = time.perf_counter()
    rows: list[dict[str, Any]] = []

    for item in items:
        question = item["question"]
        category = item.get("category", "unknown")
        expected_negative = item.get("expected_sku_or_pasal") is None

        result = generator.generate(question, top_k=top_k)
        hit = expected_hit(item, result.sources)

        row: dict[str, Any] = {
            "id": item.get("id"),
            "category": category,
            "retrieval_hit": None if expected_negative else (1.0 if hit else 0.0),
            "expected_negative": expected_negative,
            "latency_ms": result.latency_ms,
        }

        if include_generation:
            answered = not result.refused
            row["answered"] = 1.0 if answered else 0.0
            row["refusal_correct"] = 1.0 if (expected_negative == result.refused) else 0.0
            if expected_negative:
                # Pertanyaan negatif dinilai lewat refusal_accuracy, bukan cakupan sitasi.
                row["citation_coverage"] = None
                row["answer_term_hit"] = None
            else:
                row["citation_coverage"] = 1.0 if (answered and result.citations) else 0.0
                row["answer_term_hit"] = (
                    1.0 if (answered and answer_covers(result.answer, item.get("ground_truth", ""))) else 0.0
                )
            row["confidence"] = result.confidence

        rows.append(row)

    metrics: dict[str, float] = {
        "retrieval_hit_rate": _mean(r["retrieval_hit"] for r in rows),
        "latency_p50_ms": round(statistics.median(r["latency_ms"] for r in rows), 2),
    }
    if include_generation:
        metrics.update(
            {
                "citation_coverage": _mean(r["citation_coverage"] for r in rows),
                "refusal_accuracy": _mean(r["refusal_correct"] for r in rows),
                "answer_term_hit_rate": _mean(r["answer_term_hit"] for r in rows),
                "avg_confidence": _mean(r["confidence"] for r in rows),
                "answer_rate_positive": _mean(
                    r["answered"] for r in rows if not r["expected_negative"]
                ),
            }
        )

    categories = sorted({r["category"] for r in rows})
    per_category: dict[str, dict[str, float]] = {}
    for category in categories:
        subset = [r for r in rows if r["category"] == category]
        entry: dict[str, float] = {"n": float(len(subset))}
        candidates = {
            "retrieval_hit_rate": _mean_opt(r["retrieval_hit"] for r in subset),
        }
        if include_generation:
            candidates.update(
                {
                    "citation_coverage": _mean_opt(r["citation_coverage"] for r in subset),
                    "refusal_accuracy": _mean_opt(r["refusal_correct"] for r in subset),
                    "answer_term_hit_rate": _mean_opt(r["answer_term_hit"] for r in subset),
                }
            )
        entry.update({key: value for key, value in candidates.items() if value is not None})
        per_category[category] = entry

    return {
        "run_id": uuid.uuid4().hex[:12],
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "engine": "native-retrieval-v1",
        "n_questions": len(rows),
        "metrics": metrics,
        "per_category": per_category,
        "duration_ms": round((time.perf_counter() - started) * 1000, 2),
    }
