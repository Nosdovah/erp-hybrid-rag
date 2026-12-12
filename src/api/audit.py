"""Audit log terstruktur (JSON Lines).

Setiap keputusan yang berdampak -- ingest, query, penolakan, evaluasi -- ditulis
sebagai satu baris JSON ke `logs/audit.jsonl` **dan** ke logger `erp.audit`.
Bentuk JSON dipilih agar bisa langsung di-ingest ke Loki/ELK tanpa parser khusus.

Yang tidak pernah ditulis: API key, isi dokumen penuh, atau jawaban lengkap.
Pertanyaan disimpan sebagai potongan 160 karakter untuk penelusuran.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.config import Settings, get_settings

audit_logger = logging.getLogger("erp.audit")


def _json_default(value: Any) -> str:
    return str(value)


def write_audit(event: str, settings: Settings | None = None, **fields: Any) -> dict[str, Any]:
    settings = settings or get_settings()
    record: dict[str, Any] = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "event": event,
        **fields,
    }

    line = json.dumps(record, ensure_ascii=False, default=_json_default)
    audit_logger.info(line)

    path: Path = settings.audit_log_path
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")
    except OSError as exc:  # pragma: no cover - disk penuh/readonly
        audit_logger.warning("gagal menulis audit log ke %s: %s", path, exc)

    return record


def preview(text: str, limit: int = 160) -> str:
    compact = " ".join(text.split())
    return compact if len(compact) <= limit else compact[: limit - 1] + "…"


def read_recent(settings: Settings | None = None, limit: int = 50) -> list[dict[str, Any]]:
    """Helper opsional untuk debugging/endpoint admin."""
    settings = settings or get_settings()
    path = settings.audit_log_path
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()[-limit:]
    records: list[dict[str, Any]] = []
    for line in lines:
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError:  # pragma: no cover - baris rusak
            continue
    return records
