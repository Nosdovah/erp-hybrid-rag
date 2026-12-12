"""Pembangun index dense (Pinecone/lokal) dan sparse (BM25).

Artefak yang dihasilkan:

- `data/bm25_index.pkl`     : korpus ter-tokenisasi + objek `BM25Okapi` + metadata chunk.
- `data/dense_index.npz`    : vektor + id chunk (hanya mode lokal tanpa Pinecone).
- `data/index_manifest.json`: ringkasan build (jumlah chunk, dimensi, backend, checksum sumber).

Pinecone Serverless dipakai bila `PINECONE_API_KEY` tersedia. Index dibuat otomatis
dengan metrik cosine dan metadata per chunk, sehingga filter `doc_type`, `sku_code`,
`source_doc`, dan `effective_date` bisa dieksekusi di sisi server.
"""

from __future__ import annotations

import hashlib
import json
import logging
import pickle
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol, Sequence

import numpy as np
from rank_bm25 import BM25Okapi

from src.config import Settings, get_settings
from src.ingestion.parser_chunker import load_chunks, summarize, tokenize
from src.schemas import DocumentChunk, MetadataFilter

logger = logging.getLogger(__name__)

BM25_FORMAT_VERSION = 1


# --------------------------------------------------------------------------- #
# Embedder
# --------------------------------------------------------------------------- #
class Embedder(Protocol):
    dim: int
    backend_name: str

    def embed_documents(self, texts: Sequence[str]) -> np.ndarray: ...
    def embed_query(self, text: str) -> np.ndarray: ...


def _l2_normalize(matrix: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return (matrix / norms).astype(np.float32)


class LocalHashingEmbedder:
    """Hashing vectorizer deterministik untuk mode tanpa API key.

    Bukan model semantik: ia memetakan unigram, bigram, dan char-4gram ke ruang
    vektor bertanda. Cukup untuk menguji seluruh alur ingest-retrieval secara
    offline; kualitas semantik sebenarnya baru aktif dengan `OPENAI_API_KEY`.
    """

    def __init__(self, dim: int = 1536) -> None:
        self.dim = dim
        self.backend_name = f"local-hashing-{dim}d"

    @staticmethod
    def _hash(feature: str) -> tuple[int, float]:
        digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
        value = int.from_bytes(digest, "little")
        return value % 10_000, 1.0 if (value >> 63) & 1 else -1.0

    def _features(self, text: str) -> dict[str, float]:
        tokens = tokenize(text)
        feats: dict[str, float] = {}
        for tok in tokens:
            weight = 2.5 if tok.count("-") >= 2 else 1.0
            feats[f"t:{tok}"] = feats.get(f"t:{tok}", 0.0) + weight
        for left, right in zip(tokens, tokens[1:]):
            key = f"b:{left}_{right}"
            feats[key] = feats.get(key, 0.0) + 0.5
        for tok in tokens:
            if len(tok) >= 5 and tok.count("-") < 2:
                for i in range(len(tok) - 3):
                    key = f"c:{tok[i:i + 4]}"
                    feats[key] = feats.get(key, 0.0) + 0.25
        return feats

    def _vector(self, text: str) -> np.ndarray:
        vec = np.zeros(self.dim, dtype=np.float32)
        for feature, weight in self._features(text).items():
            bucket, sign = self._hash(feature)
            vec[bucket % self.dim] += sign * (1.0 + float(np.log1p(abs(weight))))
        return vec

    def embed_documents(self, texts: Sequence[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        return _l2_normalize(np.vstack([self._vector(t) for t in texts]))

    def embed_query(self, text: str) -> np.ndarray:
        return _l2_normalize(self._vector(text).reshape(1, -1))[0]


class OpenAIEmbedder:
    """Wrapper `text-embedding-3-small` (atau model lain via OPENAI_BASE_URL)."""

    def __init__(self, settings: Settings) -> None:
        from openai import OpenAI

        if not settings.openai_api_key:
            raise RuntimeError("Embedding OpenAI diminta tetapi OPENAI_API_KEY kosong")
        self._client = OpenAI(api_key=settings.openai_api_key, base_url=settings.openai_base_url)
        self._model = settings.embedding_model
        self.dim = settings.embedding_dim
        self.backend_name = f"openai:{self._model}"

    def _encode(self, texts: Sequence[str]) -> np.ndarray:
        last_error: Exception | None = None
        for attempt in range(3):
            try:
                response = self._client.embeddings.create(model=self._model, input=list(texts))
                matrix = np.array([item.embedding for item in response.data], dtype=np.float32)
                self.dim = int(matrix.shape[1])
                return _l2_normalize(matrix)
            except Exception as exc:  # noqa: BLE001 - retry jaringan/429
                last_error = exc
                time.sleep(1.5 * (attempt + 1))
        raise RuntimeError(f"embedding OpenAI gagal setelah 3 percobaan: {last_error}")

    def embed_documents(self, texts: Sequence[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        batches = [self._encode(texts[i:i + 96]) for i in range(0, len(texts), 96)]
        return np.vstack(batches)

    def embed_query(self, text: str) -> np.ndarray:
        return self._encode([text])[0]


def get_embedder(settings: Settings | None = None) -> Embedder:
    settings = settings or get_settings()
    if settings.openai_api_key:
        logger.info("embedder: OpenAI %s", settings.embedding_model)
        return OpenAIEmbedder(settings)
    logger.info("embedder: local hashing %dd (tanpa OPENAI_API_KEY)", settings.embedding_dim)
    return LocalHashingEmbedder(settings.embedding_dim)


# --------------------------------------------------------------------------- #
# BM25
# --------------------------------------------------------------------------- #
@dataclass
class BM25Index:
    """Indeks leksikal yang menyimpan chunk asli bersama objek BM25Okapi."""

    chunks: list[DocumentChunk]
    corpus_tokens: list[list[str]]
    bm25: BM25Okapi
    built_at: str = ""

    @classmethod
    def build(cls, chunks: Sequence[DocumentChunk]) -> "BM25Index":
        corpus = [tokenize(chunk.text) for chunk in chunks]
        if not corpus or not any(corpus):
            raise ValueError("korpus BM25 kosong")
        return cls(
            chunks=list(chunks),
            corpus_tokens=corpus,
            bm25=BM25Okapi(corpus),
            built_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        )

    @property
    def size(self) -> int:
        return len(self.chunks)

    def search(
        self,
        query: str,
        top_k: int = 20,
        filters: MetadataFilter | None = None,
    ) -> list[tuple[str, float]]:
        tokens = tokenize(query)
        if not tokens:
            return []
        scores = self.bm25.get_scores(tokens)

        ranked: list[tuple[str, float]] = []
        for index, score in enumerate(scores):
            if score <= 0:
                continue
            chunk = self.chunks[index]
            if filters and not filters.matches(chunk):
                continue
            ranked.append((chunk.chunk_id, float(score)))
        ranked.sort(key=lambda item: (-item[1], item[0]))
        return ranked[:top_k]

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": BM25_FORMAT_VERSION,
            "built_at": self.built_at,
            "chunks": [chunk.model_dump() for chunk in self.chunks],
            "corpus_tokens": self.corpus_tokens,
            "bm25": self.bm25,
        }
        with path.open("wb") as fh:
            pickle.dump(payload, fh)
        logger.info("BM25 tersimpan: %s (%d chunk)", path, len(self.chunks))

    @classmethod
    def load(cls, path: Path) -> "BM25Index":
        if not path.exists():
            raise FileNotFoundError(f"artefak BM25 tidak ditemukan: {path}")
        with path.open("rb") as fh:
            payload = pickle.load(fh)
        if payload.get("version") != BM25_FORMAT_VERSION:
            raise ValueError(f"versi artefak BM25 tidak didukung: {payload.get('version')}")
        return cls(
            chunks=[DocumentChunk(**item) for item in payload["chunks"]],
            corpus_tokens=payload["corpus_tokens"],
            bm25=payload["bm25"],
            built_at=payload.get("built_at", ""),
        )


# --------------------------------------------------------------------------- #
# Dense index lokal
# --------------------------------------------------------------------------- #
@dataclass
class LocalDenseIndex:
    """Cosine similarity in-memory; vektor sudah dinormalisasi L2."""

    ids: list[str]
    vectors: np.ndarray
    chunks: dict[str, DocumentChunk]
    backend: str = "local-numpy"

    @classmethod
    def from_chunks(cls, chunks: Sequence[DocumentChunk], vectors: np.ndarray) -> "LocalDenseIndex":
        if len(chunks) != len(vectors):
            raise ValueError("jumlah chunk dan vektor tidak sama")
        return cls(
            ids=[c.chunk_id for c in chunks],
            vectors=vectors.astype(np.float32),
            chunks={c.chunk_id: c for c in chunks},
            backend=f"local-numpy-{vectors.shape[1]}d",
        )

    def search(
        self,
        vector: np.ndarray,
        top_k: int = 20,
        filters: MetadataFilter | None = None,
    ) -> list[tuple[str, float]]:
        if self.vectors.size == 0:
            return []
        scores = self.vectors @ vector.astype(np.float32)
        order = np.argsort(-scores)
        hits: list[tuple[str, float]] = []
        for index in order:
            chunk_id = self.ids[int(index)]
            chunk = self.chunks[chunk_id]
            if filters and not filters.matches(chunk):
                continue
            hits.append((chunk_id, float(scores[int(index)])))
            if len(hits) >= top_k:
                break
        return hits

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(
            path,
            ids=np.array(self.ids, dtype=object),
            vectors=self.vectors,
            allow_pickle=True,
        )
        logger.info("dense index lokal tersimpan: %s (%s)", path, self.vectors.shape)

    @classmethod
    def load(cls, path: Path, chunks: dict[str, DocumentChunk]) -> "LocalDenseIndex":
        if not path.exists():
            raise FileNotFoundError(f"cache vektor tidak ditemukan: {path}")
        data = np.load(path, allow_pickle=True)
        ids = [str(item) for item in data["ids"]]
        return cls(ids=ids, vectors=data["vectors"].astype(np.float32), chunks=chunks)


# --------------------------------------------------------------------------- #
# Pinecone
# --------------------------------------------------------------------------- #
def _pinecone_filter(filters: MetadataFilter | None) -> dict[str, Any] | None:
    if filters is None or filters.is_empty():
        return None
    clauses: list[dict[str, Any]] = []
    if filters.doc_type:
        clauses.append({"doc_type": {"$in": list(filters.doc_type)}})
    if filters.sku_code:
        clauses.append({"sku_code": {"$in": list(filters.sku_code)}})
    if filters.source_doc:
        clauses.append({"source_doc": {"$in": list(filters.source_doc)}})
    if filters.effective_date_gte:
        clauses.append({"effective_date": {"$gte": filters.effective_date_gte}})
    if not clauses:
        return None
    return clauses[0] if len(clauses) == 1 else {"$and": clauses}


class PineconeDenseIndex:
    """Klien tipis Pinecone Serverless dengan metadata filtering."""

    def __init__(self, settings: Settings, dim: int) -> None:
        from pinecone import Pinecone, ServerlessSpec

        if not settings.pinecone_api_key:
            raise RuntimeError("Pinecone diminta tetapi PINECONE_API_KEY kosong")
        self._settings = settings
        self._dim = dim
        self._pc = Pinecone(api_key=settings.pinecone_api_key)
        self._namespace = settings.pinecone_namespace
        name = settings.pinecone_index_name

        existing = {item["name"] for item in self._pc.list_indexes()}
        if name not in existing:
            logger.info("membuat Pinecone index %s (%dd, cosine)", name, dim)
            self._pc.create_index(
                name=name,
                dimension=dim,
                metric="cosine",
                spec=ServerlessSpec(
                    cloud=settings.pinecone_cloud,
                    region=settings.pinecone_environment,
                ),
            )
        self._wait_ready(name)
        self._index = self._pc.Index(name)
        self.backend = f"pinecone:{name}/{self._namespace}"

    def _wait_ready(self, name: str, attempts: int = 30) -> None:
        for _ in range(attempts):
            try:
                status = self._pc.describe_index(name).status
                if getattr(status, "ready", False):
                    return
            except Exception:  # noqa: BLE001 - index baru kadang belum terdaftar
                pass
            time.sleep(2)
        raise RuntimeError(f"Pinecone index {name} tidak siap setelah 60 detik")

    def upsert(
        self,
        chunks: Sequence[DocumentChunk],
        vectors: np.ndarray,
        batch_size: int = 100,
    ) -> int:
        total = 0
        for start in range(0, len(chunks), batch_size):
            batch = []
            for chunk, vector in zip(chunks[start:start + batch_size], vectors[start:start + batch_size]):
                batch.append(
                    {
                        "id": chunk.chunk_id,
                        "values": vector.tolist(),
                        "metadata": chunk.to_metadata(),
                    }
                )
            self._index.upsert(vectors=batch, namespace=self._namespace)
            total += len(batch)
            logger.info("upsert Pinecone %d/%d", total, len(chunks))
        return total

    def reset(self) -> None:
        try:
            self._index.delete(delete_all=True, namespace=self._namespace)
            logger.info("namespace %s dibersihkan", self._namespace)
        except Exception as exc:  # noqa: BLE001 - namespace kosong bukan error fatal
            logger.info("reset namespace dilewati: %s", exc)

    def search(
        self,
        vector: np.ndarray,
        top_k: int = 20,
        filters: MetadataFilter | None = None,
    ) -> list[tuple[str, float]]:
        response = self._index.query(
            vector=vector.tolist(),
            top_k=top_k,
            namespace=self._namespace,
            filter=_pinecone_filter(filters),
            include_metadata=False,
        )
        return [(match["id"], float(match["score"])) for match in response.get("matches", [])]

    def count(self) -> int:
        try:
            stats = self._index.describe_index_stats()
            namespaces = getattr(stats, "namespaces", {}) or {}
            return int(getattr(namespaces.get(self._namespace), "vector_count", 0))
        except Exception:  # noqa: BLE001 - statistik tidak kritis
            return 0


# --------------------------------------------------------------------------- #
# Orkestrasi build
# --------------------------------------------------------------------------- #
@dataclass
class IngestReport:
    chunks: int
    by_doc_type: dict[str, int]
    dim: int
    embedding_backend: str
    vector_backend: str
    bm25_path: str
    manifest_path: str
    duration_ms: float
    files: dict[str, str] = field(default_factory=dict)


def _checksum(path: Path) -> str:
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return digest[:16]


def _write_manifest(settings: Settings, report: IngestReport) -> None:
    payload = {
        "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "chunks": report.chunks,
        "by_doc_type": report.by_doc_type,
        "dim": report.dim,
        "embedding": report.embedding_backend,
        "vector_backend": report.vector_backend,
        "bm25_path": report.bm25_path,
        "duration_ms": report.duration_ms,
        "files": report.files,
        "source_files": report.files,
        "chunking": {
            "max_chars": settings.chunk_max_chars,
            "overlap_chars": settings.chunk_overlap_chars,
        },
    }
    settings.manifest_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def build_index(settings: Settings | None = None) -> IngestReport:
    """Bangun ulang seluruh index dari `data/raw` (dense + BM25 + manifest)."""
    settings = settings or get_settings()
    started = time.perf_counter()

    chunks = load_chunks(
        settings.raw_dir,
        max_chars=settings.chunk_max_chars,
        overlap_chars=settings.chunk_overlap_chars,
    )
    if not chunks:
        raise ValueError("tidak ada chunk yang dihasilkan dari data/raw")

    embedder = get_embedder(settings)
    texts = [chunk.text for chunk in chunks]
    vectors = embedder.embed_documents(texts)
    dim = int(vectors.shape[1])

    bm25 = BM25Index.build(chunks)
    bm25.save(settings.bm25_path)

    if settings.use_pinecone:
        store = PineconeDenseIndex(settings, dim=dim)
        store.reset()
        store.upsert(chunks, vectors)
        vector_backend = store.backend
    else:
        LocalDenseIndex.from_chunks(chunks, vectors).save(settings.dense_path)
        vector_backend = settings.vector_backend

    files = {
        path.name: _checksum(path)
        for path in sorted(settings.raw_dir.iterdir())
        if path.is_file()
    }
    report = IngestReport(
        chunks=len(chunks),
        by_doc_type=summarize(chunks),
        dim=dim,
        embedding_backend=embedder.backend_name,
        vector_backend=vector_backend,
        bm25_path=str(settings.bm25_path),
        manifest_path=str(settings.manifest_path),
        duration_ms=round((time.perf_counter() - started) * 1000, 1),
        files=files,
    )
    _write_manifest(settings, report)
    logger.info("index selesai: %d chunk dalam %.0f ms", report.chunks, report.duration_ms)
    return report


def index_exists(settings: Settings | None = None) -> bool:
    settings = settings or get_settings()
    if not settings.bm25_path.exists() or not settings.manifest_path.exists():
        return False
    if settings.use_pinecone:
        return True
    return settings.dense_path.exists()


def read_manifest(settings: Settings | None = None) -> dict[str, Any]:
    settings = settings or get_settings()
    if not settings.manifest_path.exists():
        return {}
    return json.loads(settings.manifest_path.read_text(encoding="utf-8"))


def load_chunks_from_index(settings: Settings | None = None) -> list[DocumentChunk]:
    settings = settings or get_settings()
    return BM25Index.load(settings.bm25_path).chunks


def main() -> None:
    """CLI: `python -m src.ingestion.indexer` membangun ulang seluruh index."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    report = build_index(get_settings())
    print(json.dumps(asdict(report), indent=2, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
