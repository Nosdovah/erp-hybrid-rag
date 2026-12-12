"""Fixture bersama: env test deterministik + state sekali per sesi."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Test tidak boleh mengunduh model HuggingFace saat dijalankan offline/CI.
os.environ.setdefault("RERANKER_MODEL", "lexical")

from src.api.deps import build_state  # noqa: E402


@pytest.fixture(scope="session")
def state():
    return build_state()
