"""Konfigurasi terpusat berbasis pydantic-settings.

Seluruh variabel pada `.env.example` dipetakan ke atribut `Settings` (nama field =
nama variabel huruf kecil). Modul lain tidak membaca environment secara langsung.

Mode operasi diturunkan dari kredensial yang tersedia, bukan dari flag tambahan:

- `OPENAI_API_KEY` terisi   -> embedding OpenAI (`text-embedding-3-small`).
- `OPENAI_API_KEY` kosong   -> embedding hashing lokal deterministik (dev/offline).
- `PINECONE_API_KEY` terisi -> dense index di Pinecone Serverless.
- `PINECONE_API_KEY` kosong -> dense index lokal (numpy) di `data/dense_index.npz`.

Kombinasi Pinecone tanpa embedding OpenAI ditolak saat validasi supaya vektor
OpenAI tidak pernah tercampur dengan vektor hashing lokal di satu index.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    """Satu sumber kebenaran untuk seluruh konfigurasi runtime."""

    model_config = SettingsConfigDict(
        env_file=(ROOT / ".env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ---- aplikasi -----------------------------------------------------------
    app_name: str = "erp-hybrid-rag"
    app_version: str = "1.0.0"
    environment: Literal["local", "staging", "production"] = "local"
    log_level: str = "INFO"
    api_host: str = "0.0.0.0"
    api_port: int = 8000

    # ---- LLM ----------------------------------------------------------------
    openai_api_key: str | None = Field(default=None, repr=False)
    openai_base_url: str | None = None
    llm_model: str = "gpt-4.1-mini"
    llm_temperature: float = 0.0
    llm_max_tokens: int = 700

    # ---- embedding ----------------------------------------------------------
    embedding_model: str = "text-embedding-3-small"
    embedding_dim: int = 1536

    # ---- Pinecone -----------------------------------------------------------
    pinecone_api_key: str | None = Field(default=None, repr=False)
    pinecone_index_name: str = "erp-hybrid-rag"
    pinecone_environment: str = "us-east-1"
    pinecone_cloud: str = "aws"
    pinecone_namespace: str = "erp-prod"

    # ---- reranker -----------------------------------------------------------
    # Nilai khusus: "lexical" (fallback deterministik) atau "none".
    reranker_model: str = "BAAI/bge-reranker-base"
    cohere_api_key: str | None = Field(default=None, repr=False)

    # ---- tuning retrieval ---------------------------------------------------
    rrf_k: int = 60
    top_k_retrieval: int = 20
    top_k_rerank: int = 6
    rrf_dense_weight: float = 1.0
    rrf_sparse_weight: float = 1.0
    rrf_identifier_weight: float = 1.5

    # ---- tuning chunking ----------------------------------------------------
    chunk_max_chars: int = 900
    chunk_overlap_chars: int = 80

    # ---- guardrail generasi -------------------------------------------------
    # Ambang kepercayaan pada skor reranker (0..1 setelah normalisasi).
    min_rerank_score: float = 0.25
    confidence_medium: float = 0.35
    confidence_high: float = 0.60

    # ---- antarmuka demo -----------------------------------------------------
    api_base_url: str = "http://localhost:8000/api/v1"
    streamlit_server_port: int = 8501

    # ---- lokasi data (opsional di .env) -------------------------------------
    data_dir: Path = ROOT / "data"

    @field_validator(
        "openai_api_key", "pinecone_api_key", "cohere_api_key", "openai_base_url", mode="before"
    )
    @classmethod
    def _blank_to_none(cls, value: object) -> object:
        """`OPENAI_API_KEY=` pada .env dibaca sebagai None, bukan string kosong."""
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("rrf_k", "top_k_retrieval", "top_k_rerank")
    @classmethod
    def _positive_int(cls, value: int) -> int:
        if value < 1:
            raise ValueError("nilai harus >= 1")
        return value

    @field_validator("min_rerank_score", "confidence_medium", "confidence_high")
    @classmethod
    def _unit_interval(cls, value: float) -> float:
        if not 0.0 <= value <= 1.0:
            raise ValueError("ambang kepercayaan harus di antara 0 dan 1")
        return value

    @field_validator("rrf_dense_weight", "rrf_sparse_weight", "rrf_identifier_weight")
    @classmethod
    def _non_negative(cls, value: float) -> float:
        if value < 0:
            raise ValueError("bobot RRF tidak boleh negatif")
        return value

    @model_validator(mode="after")
    def _consistent_backends(self) -> "Settings":
        if self.confidence_medium >= self.confidence_high:
            raise ValueError("CONFIDENCE_MEDIUM harus lebih kecil dari CONFIDENCE_HIGH")
        if self.pinecone_api_key and not self.openai_api_key:
            raise ValueError(
                "PINECONE_API_KEY terisi tetapi OPENAI_API_KEY kosong. "
                "Pinecone memerlukan vektor dari embedding model yang sama saat ingest dan query."
            )
        return self

    # ---- turunan path -------------------------------------------------------
    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def eval_dir(self) -> Path:
        return self.data_dir / "eval"

    @property
    def audit_log_path(self) -> Path:
        return self.data_dir.parent / "logs" / "audit.jsonl"

    @property
    def bm25_path(self) -> Path:
        return self.data_dir / "bm25_index.pkl"

    @property
    def dense_path(self) -> Path:
        return self.data_dir / "dense_index.npz"

    @property
    def manifest_path(self) -> Path:
        return self.data_dir / "index_manifest.json"

    # ---- turunan mode -------------------------------------------------------
    @property
    def use_pinecone(self) -> bool:
        return bool(self.pinecone_api_key)

    @property
    def vector_backend(self) -> str:
        return f"pinecone:{self.pinecone_index_name}" if self.use_pinecone else "local-numpy"

    @property
    def embedding_backend(self) -> str:
        if self.openai_api_key:
            return f"openai:{self.embedding_model}"
        return f"local-hashing-{self.embedding_dim}d"

    @property
    def reranker_backend(self) -> str:
        name = self.reranker_model.strip().lower()
        if name in {"none", "off"}:
            return "none"
        if name in {"lexical", "lexical-v1"}:
            return "lexical"
        return f"cross-encoder:{self.reranker_model}"

    @property
    def llm_backend(self) -> str:
        return f"openai:{self.llm_model}" if self.openai_api_key else "offline-extractive"

    def describe(self) -> dict[str, str]:
        """Ringkasan backend aktif untuk endpoint /health dan dokumentasi."""
        return {
            "embedding": self.embedding_backend,
            "vector_store": self.vector_backend,
            "sparse": "bm25:rank_bm25.BM25Okapi",
            "reranker": self.reranker_backend,
            "llm": self.llm_backend,
            "fusion": (
                f"weighted_rrf(k={self.rrf_k}, "
                f"dense={self.rrf_dense_weight}, sparse={self.rrf_sparse_weight}, "
                f"identifier={self.rrf_identifier_weight})"
            ),
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Instance tunggal per proses; tes memanggil `get_settings.cache_clear()` bila perlu."""
    return Settings()
