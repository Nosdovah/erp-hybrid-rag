# Software Design Document

## ERP Hybrid RAG — Struktur Internal, Kontrak Skema, dan Alur Eksekusi

| Atribut | Nilai |
|---|---|
| Document ID | SDD-ERP-RAG-001 |
| Versi | 2.0 |
| Tanggal | 12 Desember 2026 |
| Status | Baseline desain untuk implementasi v1.0.0 |
| Pemilik teknis | Principal AI Engineer |
| Dokumen terkait | ARCH-ERP-RAG-001 v2.0, SRS-ERP-RAG-001 v2.0, DS-ERP-RAG-001 v2.0 |
| Basis kode | `src/` pada commit baseline v1.0.0 |
| Prinsip | Satu kontrak Pydantic di setiap batas; gagal keras untuk data, degradasi terukur untuk dependensi opsional |

---

## 1. Tujuan dan Ruang Lingkup

Dokumen ini menjelaskan desain internal yang cukup rinci untuk memelihara,
menguji, dan memperluas sistem tanpa menebak perilaku kode. Isi dokumen:

1. Peta modul dan tanggung jawab setiap kelas/fungsi utama.
2. Diagram kelas domain dan kontrak HTTP.
3. Dokumentasi lengkap seluruh model Pydantic di `src/api/schemas.py`.
4. Diagram urutan untuk endpoint `/ingest`, `/query`, dan `/evaluate`.
5. Strategi error handling, retry, dan graceful degradation.
6. Siklus hidup state, batasan implementasi, dan ketertelusuran ke tes.

Dokumen tidak mengulang justifikasi bisnis (lihat BRD) atau keputusan
arsitektur tingkat tinggi (lihat SOFTWARE_ARCHITECTURE). Fokusnya adalah
bagaimana kode bekerja dan bagaimana kegagalannya ditangani.

---

## 2. Peta Modul

```text
src/
├── config.py                    Settings, validasi, path turunan, backend description
├── schemas.py                   DocumentChunk, MetadataFilter, SearchHit, RetrievalTrace
├── ingestion/
│   ├── parser_chunker.py        tokenize, split_text, parse_sku_catalog,
│   │                            parse_markdown, load_chunks, summarize
│   └── indexer.py               Embedder, LocalHashingEmbedder, OpenAIEmbedder,
│                                BM25Index, LocalDenseIndex, PineconeDenseIndex,
│                                build_index, index_exists, read_manifest
├── retrieval/
│   └── hybrid_retriever.py      reciprocal_rank_fusion, identifier_ranking,
│                                LexicalReranker, CrossEncoderReranker, NoReranker,
│                                HybridRetriever, RetrievalResult
├── generation/
│   ├── prompts.py               SYSTEM_PROMPT, REFUSAL_MARKER, build_context_block
│   ├── llm.py                   LLMClient, OfflineExtractiveLLM, OpenAILLM, get_llm
│   ├── citations.py             marker_for, locator_for, audit_citations
│   ├── rag_generator.py         sanitize_question, guard_reason,
│   │                            unsupported_attribute_reason, normalize_confidence,
│   │                            RAGGenerator, GenerationResult
│   ├── answerer.py              RAGAnswerer (kompatibilitas /ask)
│   └── evaluator.py             load_dataset, expected_hit, evaluate
├── api/
│   ├── schemas.py               Seluruh kontrak HTTP dan error
│   ├── routes.py                4 endpoint utama + 6 alias
│   ├── deps.py                  AppState, build_state, get_state, reset_state
│   ├── audit.py                 write_audit, preview, read_recent
│   └── main.py                  create_app, lifespan, middleware, error handler
└── ui/
    └── app.py                   Streamlit: sidebar, 4 tab, kartu, tabel, chart
```

Tidak ada modul `pipeline.py`, `parsers.py`, `vector_store.py`, atau `service.py`
pada versi ini. Seluruh orkestrasi ingesti berada di `indexer.py`, orkestrasi
retrieval di `hybrid_retriever.py`, dan orkestrasi jawaban di `rag_generator.py`.

---

## 3. Class Diagram

```mermaid
classDiagram
    direction LR

    class Settings {
        +str app_name
        +str app_version
        +str environment
        +str llm_model
        +int embedding_dim
        +str reranker_model
        +int rrf_k
        +int top_k_retrieval
        +int top_k_rerank
        +float min_rerank_score
        +bool use_pinecone
        +describe() dict
    }

    class DocumentChunk {
        +str chunk_id
        +str doc_type
        +str source_doc
        +str section_ref
        +str text
        +str title
        +str sku_code
        +str effective_date
        +int token_count
        +dict metadata
        +to_metadata() dict
    }

    class MetadataFilter {
        +list doc_type
        +list sku_code
        +list source_doc
        +str effective_date_gte
        +matches(chunk) bool
        +is_empty() bool
    }

    class SearchHit {
        +str chunk_id
        +str source_doc
        +str doc_type
        +str section_ref
        +str text
        +float vector_score
        +int vector_rank
        +float bm25_score
        +int bm25_rank
        +float rrf_score
        +int rrf_rank
        +float rerank_score
        +int rerank_rank
        +int final_rank
    }

    class RetrievalTrace {
        +str mode
        +int dense_candidates
        +int sparse_candidates
        +int identifier_candidates
        +int fused_candidates
        +int reranked_candidates
        +dict timings_ms
        +int rrf_k
        +float dense_weight
        +float sparse_weight
        +float identifier_weight
    }

    class Embedder {
        <<interface>>
        +int dim
        +str backend_name
        +embed_documents(texts) ndarray
        +embed_query(text) ndarray
    }

    class LocalHashingEmbedder {
        +int dim
        +embed_documents(texts) ndarray
        +embed_query(text) ndarray
    }

    class OpenAIEmbedder {
        +int dim
        +embed_documents(texts) ndarray
        +embed_query(text) ndarray
    }

    class BM25Index {
        +list chunks
        +list corpus_tokens
        +BM25Okapi bm25
        +build(chunks) BM25Index
        +search(query, top_k, filters) list
        +save(path) void
        +load(path) BM25Index
    }

    class LocalDenseIndex {
        +list ids
        +ndarray vectors
        +dict chunks
        +search(vector, top_k, filters) list
        +save(path) void
        +load(path, chunks) LocalDenseIndex
    }

    class PineconeDenseIndex {
        +str backend
        +upsert(chunks, vectors, batch_size) int
        +reset() void
        +search(vector, top_k, filters) list
        +count() int
    }

    class Reranker {
        <<interface>>
        +str name
        +rerank(query, candidates, top_n) list
    }

    class LexicalReranker {
        +str name
        +rerank(query, candidates, top_n) list
    }

    class CrossEncoderReranker {
        +str name
        +rerank(query, candidates, top_n) list
    }

    class NoReranker {
        +str name
        +rerank(query, candidates, top_n) list
    }

    class HybridRetriever {
        +search(query, top_k, filters, use_reranker, mode) RetrievalResult
        +chunk(chunk_id) DocumentChunk
        +indexed_chunks int
        +backends dict
    }

    class LLMClient {
        <<interface>>
        +str name
        +answer(question, hits) str
    }

    class OfflineExtractiveLLM {
        +str name
        +answer(question, hits) str
    }

    class OpenAILLM {
        +str name
        +answer(question, hits) str
    }

    class RAGGenerator {
        +generate(question, top_k, filters, mode, use_reranker) GenerationResult
    }

    class RAGAnswerer {
        +answer(question, top_k, filters, mode, use_reranker) AskResponse
    }

    class Citation {
        +str marker
        +str chunk_id
        +str doc_id
        +str doc_type
        +str locator
        +bool supported
    }

    class GenerationResult {
        +str question
        +str answer
        +bool refused
        +str refusal_reason
        +list citations
        +list sources
        +RetrievalTrace trace
        +float confidence
        +float confidence_threshold
        +str confidence_status
        +bool injection_detected
        +str llm_provider
        +float latency_ms
    }

    class RetrievalResult {
        +list hits
        +RetrievalTrace trace
        +dict chunks
    }

    class AppState {
        +Settings settings
        +HybridRetriever retriever
        +RAGGenerator generator
        +RAGAnswerer answerer
        +str started_at
        +int chunks
        +uptime_seconds float
    }

    class AuditQueryRequest {
        +str question
        +int top_k
        +list doc_type
        +str sku_code
        +str mode
        +bool use_reranker
        +to_filters() MetadataFilter
    }

    class AuditQueryResponse {
        +str question
        +str answer
        +bool refused
        +str refusal_reason
        +float confidence
        +float confidence_threshold
        +str confidence_status
        +bool injection_detected
        +list citations
        +list sources
        +RetrievalTrace trace
        +str llm_provider
        +float latency_ms
    }

    class CitationItem {
        +str chunk_id
        +str source_doc
        +str section_ref
        +str sku_code
        +str snippet
        +float vector_score
        +float bm25_score
        +float rrf_score
        +float rerank_score
        +str doc_type
        +int final_rank
        +from_hit(hit, snippet) CitationItem
    }

    class IngestRequest {
        +bool rebuild
        +bool reset_state
    }

    class IngestResponse {
        +int chunks
        +dict by_doc_type
        +str embedding_backend
        +str vector_backend
        +str bm25_path
        +str manifest_path
        +float duration_ms
        +dict files
    }

    class EvaluateRequest {
        +str dataset
        +int top_k
        +int limit
        +bool include_generation
    }

    class EvaluateResponse {
        +str run_id
        +str generated_at
        +str engine
        +str dataset
        +int n_questions
        +dict metrics
        +dict per_category
        +float duration_ms
    }

    class HealthResponse {
        +str status
        +str version
        +dict backends
        +int indexed_chunks
        +float uptime_seconds
    }

    class ErrorBody {
        +str type
        +str message
        +Any details
        +str request_id
    }

    class ErrorResponse {
        +ErrorBody error
    }

    Settings --> AppState
    AppState --> HybridRetriever
    AppState --> RAGGenerator
    AppState --> RAGAnswerer
    HybridRetriever --> Embedder
    HybridRetriever --> BM25Index
    HybridRetriever --> LocalDenseIndex
    HybridRetriever --> PineconeDenseIndex
    HybridRetriever --> Reranker
    Embedder <|.. LocalHashingEmbedder
    Embedder <|.. OpenAIEmbedder
    Reranker <|.. LexicalReranker
    Reranker <|.. CrossEncoderReranker
    Reranker <|.. NoReranker
    RAGGenerator --> HybridRetriever
    RAGGenerator --> LLMClient
    LLMClient <|.. OfflineExtractiveLLM
    LLMClient <|.. OpenAILLM
    RAGGenerator ..> GenerationResult
    HybridRetriever ..> RetrievalResult
    GenerationResult o-- Citation
    RetrievalResult o-- SearchHit
    AuditQueryRequest ..> MetadataFilter
    AuditQueryResponse o-- CitationItem
    AuditQueryResponse o-- RetrievalTrace
    CitationItem ..> SearchHit
    ErrorResponse o-- ErrorBody
    IngestRequest ..> IngestResponse
    EvaluateRequest ..> EvaluateResponse
```

### 3.1 Catatan diagram

1. `Embedder`, `Reranker`, dan `LLMClient` adalah `Protocol`, bukan kelas
   abstrak dengan inheritance. Implementasi konkret tidak mewarisi kelas dasar,
   tetapi memenuhi kontrak metode dan atribut.
2. `LocalDenseIndex` dan `PineconeDenseIndex` tidak berbagi antarmuka formal;
   `HybridRetriever` hanya memanggil `.search(vector, top_k, filters)` dan
   mengambil atribut `.backend` bila ada.
3. `SearchHit.doc_id` dan `SearchHit.section` adalah `computed_field` Pydantic
   yang menjadi alias baca untuk `source_doc` dan `section_ref`.
4. `AuditQueryResponse.sources` memuat seluruh `SearchHit` yang dikirim ke LLM;
   `citations` hanya memuat sumber yang benar-benar dikutip dan lolos audit.
5. `AppState` adalah dataclass runtime, bukan model Pydantic.

---

## 4. Dokumentasi Lengkap Skema `src/api/schemas.py`

### 4.1 Konvensi umum

- Semua model memakai Pydantic v2.
- `_StrictModel` menetapkan `extra="forbid"`; hanya request body yang mewarisinya.
  Field tambahan pada request menghasilkan HTTP 422.
- Response model tidak memakai `extra="forbid"`; field yang tidak dideklarasikan
  tidak dikirim oleh route karena route membangun model secara eksplisit.
- Tipe `DocType` dan `RetrievalMode` diimpor dari `src/schemas.py`:
  `DocType = Literal["sku","sop","regulasi"]`,
  `RetrievalMode = Literal["dense","sparse","hybrid"]`.
- `MetadataFilter`, `RetrievalTrace`, dan `SearchHit` juga berasal dari
  `src/schemas.py`; API memakainya langsung agar tidak ada duplikasi kontrak.

### 4.2 `_StrictModel`

| Aspek | Nilai |
|---|---|
| Basis | `pydantic.BaseModel` |
| Konfigurasi | `ConfigDict(extra="forbid")` |
| Dipakai oleh | `IngestRequest`, `AuditQueryRequest`, `EvaluateRequest` |
| Perilaku | Field yang tidak dikenal → `RequestValidationError` → HTTP 422 |

Kelas ini tidak memiliki field dan tidak dipakai sebagai response model.

### 4.3 `IngestRequest`

| Field | Tipe | Wajib | Default | Batasan | Deskripsi |
|---|---|---|---|---|---|
| `rebuild` | `bool` | Tidak | `True` | Hanya `True` yang didukung route | Meminta pembangunan ulang seluruh index |
| `reset_state` | `bool` | Tidak | `True` | Tidak ada | Mengosongkan `AppState` sebelum rebuild |

Perilaku:

1. `rebuild=false` → `HTTPException(400)` dengan pesan
   `hanya rebuild=true yang didukung pada versi ini`.
2. `reset_state=true` → `reset_state()` dipanggil sebelum `build_state(True)`.
3. `reset_state=false` → state lama tetap ada sampai `build_state` menggantinya.
4. Field tambahan → HTTP 422.

Contoh:

```json
{
  "rebuild": true,
  "reset_state": true
}
```

### 4.4 `IngestResponse`

| Field | Tipe | Wajib | Default | Sumber nilai | Deskripsi |
|---|---|---|---|---|---|
| `chunks` | `int` | Ya | — | `manifest["chunks"]` | Jumlah chunk setelah rebuild |
| `by_doc_type` | `dict[str, int]` | Ya | — | `manifest["by_doc_type"]` | Distribusi `sku`, `sop`, `regulasi` |
| `embedding_backend` | `str` | Ya | — | `manifest["embedding"]` | Misalnya `local-hashing-1536d` |
| `vector_backend` | `str` | Ya | — | `manifest["vector_backend"]` | `local-numpy` atau `pinecone:<index>/<namespace>` |
| `bm25_path` | `str` | Ya | — | `settings.bm25_path` | Path artefak BM25 |
| `manifest_path` | `str` | Ya | — | `settings.manifest_path` | Path manifest |
| `duration_ms` | `float` | Ya | — | `manifest["duration_ms"]` | Durasi build dalam milidetik |
| `files` | `dict[str, str]` | Tidak | `{}` | `manifest["files"]` atau `source_files` | Checksum 16 karakter per file sumber |

Response tidak memuat isi chunk, vektor, atau kredensial. Contoh bentuk:

```json
{
  "chunks": 81,
  "by_doc_type": {"sku": 40, "sop": 27, "regulasi": 14},
  "embedding_backend": "local-hashing-1536d",
  "vector_backend": "local-numpy",
  "bm25_path": "/home/octarine/erp-hybrid-rag/data/bm25_index.pkl",
  "manifest_path": "/home/octarine/erp-hybrid-rag/data/index_manifest.json",
  "duration_ms": 50.1,
  "files": {
    "katalog_sku.csv": "7064733f5a1ff125",
    "regulasi_pajak_audit_erp.md": "dd762f9e27b65ff4",
    "sop_gudang_penerimaan_retur.md": "9f505254d3e2d670"
  }
}
```

### 4.5 `AuditQueryRequest`

| Field | Tipe | Wajib | Default | Batasan | Deskripsi |
|---|---|---|---|---|---|
| `question` | `str` | Ya | — | `min_length=3`, `max_length=500`; validator merapatkan spasi dan memeriksa panjang ≥3 | Pertanyaan pengguna |
| `top_k` | `int` | Tidak | `6` | `1 ≤ top_k ≤ 12` | Jumlah sumber akhir yang dikirim ke LLM dan UI |
| `doc_type` | `list[DocType]` atau `None` | Tidak | `None` | Setiap elemen `sku`, `sop`, `regulasi` | Filter tipe dokumen; list berarti OR |
| `sku_code` | `str` atau `None` | Tidak | `None` | Di-strip dan diubah ke huruf besar; string kosong menjadi `None` | Filter satu kode SKU |
| `mode` | `RetrievalMode` | Tidak | `"hybrid"` | `dense`, `sparse`, `hybrid` | Memilih jalur retrieval |
| `use_reranker` | `bool` | Tidak | `True` | Tidak ada | Mematikan reranker untuk baseline/evaluasi |

Validator:

1. `question`: `" ".join(value.split())`; bila hasilnya <3 karakter →
   `ValueError("pertanyaan terlalu pendek")`.
2. `sku_code`: `value.strip().upper()`; bila kosong → `None`.
3. `to_filters()`:
   - bila `doc_type` kosong dan `sku_code` kosong → `None`;
   - selain itu → `MetadataFilter(doc_type=..., sku_code=[sku] atau None)`.

Contoh:

```json
{
  "question": "Berapa toleransi selisih kuantitas saat penerimaan barang?",
  "top_k": 4,
  "doc_type": ["sop"],
  "sku_code": null,
  "mode": "hybrid",
  "use_reranker": true
}
```

Contoh filter SKU tunggal:

```json
{
  "question": "Sebutkan spesifikasi teknis SKU-ELC-8849-B.",
  "top_k": 4,
  "sku_code": "sku-elc-8849-b"
}
```

Nilai `sku_code` akan menjadi `["SKU-ELC-8849-B"]` sebelum mencapai retriever.

### 4.6 `CitationItem`

| Field | Tipe | Wajib | Default | Deskripsi |
|---|---|---|---|---|
| `chunk_id` | `str` | Ya | — | ID unik chunk |
| `source_doc` | `str` | Ya | — | Kode SKU, `SOP-WH-001`, `SOP-WH-002`, atau `REG-PJK-2026` |
| `section_ref` | `str` | Ya | — | `Profil SKU`, `Bagian 7`, `Pasal 12 Ayat 3`, atau `Lampiran A` |
| `sku_code` | `str` atau `None` | Tidak | `None` | Hanya untuk chunk SKU |
| `snippet` | `str` | Ya | — | Cuplikan teks maksimum 280 karakter dari `snippet()` |
| `vector_score` | `float` atau `None` | Tidak | `None` | Skor cosine dense |
| `bm25_score` | `float` atau `None` | Tidak | `None` | Skor BM25 |
| `rrf_score` | `float` atau `None` | Tidak | `None` | Skor fusi |
| `rerank_score` | `float` atau `None` | Tidak | `None` | Skor reranker |
| `doc_type` | `DocType` | Ya | — | `sku`, `sop`, atau `regulasi` |
| `final_rank` | `int` atau `None` | Tidak | `None` | Peringkat akhir setelah reranker |

Metode `from_hit(hit, snippet)` menyalin seluruh field dari `SearchHit` dan
mengisi `snippet` yang diberikan route. Skor yang tidak relevan tetap `None`;
UI harus menampilkan nilai kosong, bukan nol palsu.

Contoh:

```json
{
  "chunk_id": "sop::sop-wh-001::bagian-7",
  "source_doc": "SOP-WH-001",
  "section_ref": "Bagian 7",
  "sku_code": null,
  "snippet": "Toleransi selisih kuantitas penerimaan adalah 2% dari kuantitas Surat Jalan.",
  "vector_score": 0.412,
  "bm25_score": 8.731,
  "rrf_score": 0.0325,
  "rerank_score": 0.87,
  "doc_type": "sop",
  "final_rank": 1
}
```

Nilai contoh di atas menggambarkan bentuk data; angka aktual bergantung pada
query dan backend.

### 4.7 `ConfidenceStatus`

`ConfidenceStatus = Literal["tinggi", "sedang", "rendah", "ditolak"]`.

| Nilai | Arti | Sumber keputusan |
|---|---|---|
| `tinggi` | Kepercayaan ≥`CONFIDENCE_HIGH` (0,60) | `confidence_status()` |
| `sedang` | 0,35 ≤ kepercayaan <0,60 | `confidence_status()` |
| `rendah` | Kepercayaan <0,35 tetapi tidak ditolak | `confidence_status()` |
| `ditolak` | Setiap refusal | `_refuse()` dan `confidence_status()` |

### 4.8 `AuditQueryResponse`

| Field | Tipe | Wajib | Default | Deskripsi |
|---|---|---|---|---|
| `question` | `str` | Ya | — | Pertanyaan yang dikembalikan generator; input bersih sudah disanitasi dan spasi dirapatkan, sedangkan input injection dapat mengembalikan teks asli yang memicu deteksi |
| `answer` | `str` | Ya | — | Jawaban bersitasi atau teks penolakan baku |
| `refused` | `bool` | Ya | — | `True` bila sistem menolak |
| `refusal_reason` | `str` atau `None` | Tidak | `None` | Alasan spesifik; `None` bila jawaban diterima |
| `confidence` | `float` | Ya | — | Kepercayaan ternormalisasi 0–1 |
| `confidence_threshold` | `float` | Ya | — | `MIN_RERANK_SCORE`, default 0,25 |
| `confidence_status` | `ConfidenceStatus` | Ya | — | Status kepercayaan |
| `injection_detected` | `bool` | Tidak | `False` | `True` bila sanitasi menemukan pola injection |
| `citations` | `list[CitationItem]` | Tidak | `[]` | Hanya sumber yang dikutip dan valid |
| `sources` | `list[CitationItem]` | Tidak | `[]` | Seluruh sumber hasil retrieval yang dikirim ke LLM |
| `trace` | `RetrievalTrace` | Ya | — | Kandidat, bobot, dan waktu per tahap |
| `llm_provider` | `str` | Ya | — | `openai:<model>` atau `offline-extractive` |
| `latency_ms` | `float` | Ya | — | Waktu total `generate()` dalam milidetik |

Invarian:

1. `refused=true` → `citations=[]` dan `confidence_status="ditolak"`.
2. `refused=false` → `citations` tidak kosong dan setiap `chunk_id` berasal dari
   `sources`.
3. `injection_detected=true` → `refused=true`, `sources=[]`, dan LLM tidak
   dipanggil.
4. `confidence` selalu berada pada rentang 0–1 untuk respons API;
   `normalize_confidence()` memotong skor lexical mentah dan menerapkan sigmoid
   pada cross-encoder.

### 4.9 `EvaluateRequest`

| Field | Tipe | Wajib | Default | Batasan | Deskripsi |
|---|---|---|---|---|---|
| `dataset` | `str` atau `None` | Tidak | `None` | Path harus berada di bawah `ROOT/data` | Path golden dataset; default `data/eval/golden_dataset.json` |
| `top_k` | `int` | Tidak | `4` | `1 ≤ top_k ≤ 12` | Jumlah sumber per pertanyaan |
| `limit` | `int` atau `None` | Tidak | `None` | `1 ≤ limit ≤ 200` | Membatasi jumlah item pertama |
| `include_generation` | `bool` | Tidak | `True` | Tidak ada | Bila `False`, hanya metrik retrieval dan latency |

Perilaku route:

1. `dataset=None` → `settings.eval_dir / "golden_dataset.json"`.
2. Path di-resolve dan harus `relative_to(ROOT / "data")`; pelanggaran → 400.
3. File tidak ada → 404.
4. `limit` memotong daftar setelah dataset dimuat.

### 4.10 `EvaluateResponse`

| Field | Tipe | Wajib | Default | Deskripsi |
|---|---|---|---|---|
| `run_id` | `str` | Ya | — | 12 karakter hex dari `uuid4` |
| `generated_at` | `str` | Ya | — | ISO 8601 UTC |
| `engine` | `str` | Ya | — | `native-retrieval-v1` |
| `dataset` | `str` | Ya | — | Path absolut dataset yang dievaluasi |
| `n_questions` | `int` | Ya | — | Jumlah item setelah `limit` |
| `metrics` | `dict[str, float]` | Ya | — | Metrik agregat |
| `per_category` | `dict[str, dict[str, float]]` | Tidak | `{}` | Metrik per kategori |
| `duration_ms` | `float` | Ya | — | Durasi evaluasi |

Metrik yang mungkin ada:

| Metrik | Syarat | Definisi |
|---|---|---|
| `retrieval_hit_rate` | Selalu | Rata-rata item positif yang identifier targetnya muncul di sumber |
| `latency_p50_ms` | Selalu | Median latency per pertanyaan |
| `citation_coverage` | `include_generation=true` | Proporsi jawaban non-penolakan dengan sitasi |
| `refusal_accuracy` | `include_generation=true` | Proporsi keputusan refusal yang sesuai ekspektasi |
| `answer_term_hit_rate` | `include_generation=true` | Proporsi jawaban yang memuat angka/kode kunci ground truth |
| `avg_confidence` | `include_generation=true` | Rata-rata kepercayaan |
| `answer_rate_positive` | `include_generation=true` | Proporsi pertanyaan positif yang dijawab |

`per_category` memuat `n` dan metrik yang tidak `None`; kategori negatif tidak
memasukkan `citation_coverage` atau `answer_term_hit_rate`.

### 4.11 `HealthResponse`

| Field | Tipe | Wajib | Default | Deskripsi |
|---|---|---|---|---|
| `status` | `Literal["ok","degraded"]` | Ya | — | `ok` bila `state.chunks > 0`, selain itu `degraded` |
| `version` | `str` | Ya | — | `settings.app_version`, saat ini `1.0.0` |
| `backends` | `dict[str, str]` | Ya | — | Gabungan `settings.describe()` dan `retriever.backends` |
| `indexed_chunks` | `int` | Ya | — | Jumlah chunk di `HybridRetriever` |
| `uptime_seconds` | `float` atau `None` | Tidak | `None` | Selisih waktu sejak `started_at` |

`backends` biasanya memuat `embedding`, `vector_store`, `sparse`, `reranker`,
`llm`, `fusion`, `dense`, dan `sparse` (yang terakhir berasal dari retriever;
nilai `sparse` dari `settings.describe()` dapat tertimpa oleh nilai retriever).

### 4.12 `ErrorBody` dan `ErrorResponse`

`ErrorBody`:

| Field | Tipe | Wajib | Default | Deskripsi |
|---|---|---|---|---|
| `type` | `str` | Ya | — | `validation_error`, `http_error`, atau `internal_error` |
| `message` | `str` | Ya | — | Pesan yang aman ditampilkan |
| `details` | `Any` atau `None` | Tidak | `None` | Daftar error validasi atau nama kelas exception |
| `request_id` | `str` atau `None` | Tidak | `None` | ID dari middleware |

`ErrorResponse` memiliki satu field `error: ErrorBody`.

Contoh validasi:

```json
{
  "error": {
    "type": "validation_error",
    "message": "payload tidak valid",
    "details": [
      {
        "loc": ["body", "top_k"],
        "msg": "Input should be less than or equal to 12",
        "type": "less_than_equal"
      }
    ],
    "request_id": "a1b2c3d4"
  }
}
```

### 4.13 Model domain yang dipakai API

#### `MetadataFilter`

| Field | Tipe | Default | Perilaku |
|---|---|---|---|
| `doc_type` | `list[DocType]` atau `None` | `None` | OR antar nilai |
| `sku_code` | `list[str]` atau `None` | `None` | OR antar nilai; case-sensitive setelah normalisasi API |
| `source_doc` | `list[str]` atau `None` | `None` | OR antar nilai |
| `effective_date_gte` | `str` atau `None` | `None` | Perbandingan string ISO; chunk tanpa tanggal gagal |

`matches(chunk)` menerapkan keempat filter secara AND. Filter kosong selalu
cocok.

#### `RetrievalTrace`

| Field | Tipe | Default | Deskripsi |
|---|---|---|---|
| `mode` | `RetrievalMode` | `hybrid` | Mode yang diminta |
| `dense_candidates` | `int` | `0` | Jumlah hasil dense |
| `sparse_candidates` | `int` | `0` | Jumlah hasil BM25 |
| `identifier_candidates` | `int` | `0` | Jumlah kecocokan identifier |
| `fused_candidates` | `int` | `0` | Jumlah kandidat setelah RRF |
| `reranked_candidates` | `int` | `0` | Jumlah kandidat setelah rerank |
| `timings_ms` | `dict[str, float]` | `{}` | `dense`, `sparse`, `fusion`, `rerank` |
| `rrf_k` | `int` | `60` | Konstanta RRF |
| `dense_weight` | `float` | `1.0` | Bobot dense |
| `sparse_weight` | `float` | `0.0` | Bobot sparse pada default model |
| `identifier_weight` | `float` | `0.0` | Bobot identifier pada default model |

Pada runtime, `HybridRetriever.search()` membuat trace baru dengan bobot dari
`Settings`, sehingga nilai `sparse_weight` dan `identifier_weight` menjadi 1,0
dan 1,5 untuk mode hybrid.

#### `SearchHit`

Field inti: `chunk_id`, `source_doc`, `doc_type`, `title`, `text`, `section_ref`,
`sku_code`, `effective_date`, `vector_score`, `vector_rank`, `bm25_score`,
`bm25_rank`, `rrf_score`, `rrf_rank`, `rerank_score`, `rerank_rank`, dan
`final_rank`. Semua skor dan peringkat opsional. Properti `doc_id` dan `section`
adalah alias baca yang juga diserialisasi karena memakai `computed_field`.

#### `Citation`

Dipakai oleh `RAGGenerator` dan endpoint `/ask` lama: `marker`, `chunk_id`,
`doc_id`, `doc_type`, `locator`, `supported`. `supported` selalu `True` untuk
sitasi yang lolos audit; marker invalid tidak dimasukkan ke daftar.

---

## 5. Sequence Diagram

### 5.1 `POST /api/v1/ingest`

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant M as Middleware
    participant R as routes.ingest
    participant D as deps
    participant I as indexer
    participant P as parser_chunker
    participant E as Embedder
    participant V as Dense store
    participant B as BM25Index
    participant A as audit

    C->>M: POST /api/v1/ingest {"rebuild": true}
    M->>M: buat/ambil X-Request-ID
    M->>R: teruskan request
    R->>R: validasi IngestRequest
    alt rebuild=false
        R-->>C: 400 http_error
    end
    opt reset_state=true
        R->>D: reset_state()
        D->>D: _state = None
    end
    R->>D: build_state(rebuild=True)
    D->>I: build_index(settings)
    I->>P: load_chunks(raw_dir, 900, 80)
    P-->>I: 81 DocumentChunk
    I->>E: embed_documents(texts)
    E-->>I: matriks 81 x 1536
    I->>B: build(chunks).save()
    B-->>I: data/bm25_index.pkl
    alt PINECONE_API_KEY tersedia
        I->>V: PineconeDenseIndex(dim)
        I->>V: reset()
        I->>V: upsert(chunks, vectors, batch=100)
    else mode lokal
        I->>V: LocalDenseIndex.from_chunks(...).save()
    end
    I->>I: _write_manifest()
    I-->>D: IngestReport
    D->>D: muat BM25, embedder, dense, reranker, LLM
    D-->>R: AppState
    R->>R: baca manifest
    R->>A: write_audit("ingest")
    A-->>R: record
    R-->>C: 200 IngestResponse
    M->>M: set X-Request-ID, X-Process-Time-ms
    M-->>C: respons
```

**Prasyarat.** `data/raw` berisi `katalog_sku.csv` dan setidaknya satu Markdown
dengan nama berawalan `sop_` atau `regulasi_`.

**Efek samping.** BM25 ditulis, dense index ditulis/di-upsert, manifest ditulis,
state proses diganti, audit ditulis.

**Kegagalan.** Kolom CSV hilang, tanggal tidak terbaca, korpus kosong, embedding
gagal, atau Pinecone tidak siap. Tidak ada rollback transaksional; operator
mengulang rebuild dan memeriksa manifest.

### 5.2 `POST /api/v1/query`

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant M as Middleware
    participant R as routes.query
    participant G as RAGGenerator
    participant H as HybridRetriever
    participant E as Embedder
    participant D as Dense store
    participant B as BM25Index
    participant K as Reranker
    participant L as LLM
    participant A as audit

    C->>M: POST /api/v1/query
    M->>R: request + request_id
    R->>R: AuditQueryRequest.to_filters()
    R->>G: generate(question, top_k, filters, mode, use_reranker)
    G->>G: sanitize_question(question)
    alt pola injection terdeteksi
        G-->>R: GenerationResult(refused=true, injection=true)
    else input bersih
        G->>G: strip_prompt_markup()
        G->>H: search(clean_question, ...)
        H->>E: embed_query(query)
        E-->>H: vektor query
        H->>D: search(vector, 20, filters)
        D-->>H: kandidat dense
        H->>B: search(query, 20, filters)
        B-->>H: kandidat BM25
        H->>H: identifier_ranking()
        H->>H: reciprocal_rank_fusion(k=60)
        H->>K: rerank(query, pool, top_n)
        K-->>H: kandidat berurut
        H-->>G: RetrievalResult
        G->>G: guard_reason()
        alt guard gagal
            G-->>R: GenerationResult(refused=true)
        else guard lolos
            G->>G: unsupported_attribute_reason()
            alt atribut tidak didukung
                G-->>R: GenerationResult(refused=true)
            else atribut didukung
                G->>G: cek confidence >= 0.25 (bila reranker aktif)
                alt confidence rendah
                    G-->>R: GenerationResult(refused=true)
                else confidence cukup
                    G->>L: answer(question, hits)
                    L-->>G: jawaban mentah
                    G->>G: audit_citations()
                    alt tidak ada sitasi valid
                        G-->>R: GenerationResult(refused=true)
                    else sitasi valid
                        G-->>R: GenerationResult(refused=false)
                    end
                end
            end
        end
    end
    R->>R: _citation_items(result)
    R->>A: write_audit("query")
    A-->>R: record
    R-->>C: 200 AuditQueryResponse
    M->>M: set header request ID dan waktu proses
```

**Prasyarat.** `AppState` tersedia; bila belum, `get_state()` membangun state.

**Efek samping.** Audit query ditulis. Tidak ada penulisan ke index atau ERP.

**Kegagalan.** Dense/Pinecone/OpenAI gagal → exception ke handler 500. Cross-
encoder gagal dimuat → fallback lexical, bukan error. Guard gagal → refusal 200.

### 5.3 `POST /api/v1/evaluate`

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant M as Middleware
    participant R as routes.run_evaluate
    participant F as filesystem
    participant V as evaluator
    participant G as RAGGenerator
    participant A as audit

    C->>M: POST /api/v1/evaluate
    M->>R: request + request_id
    R->>R: tentukan dataset_path
    alt dataset_path di luar ROOT/data
        R-->>C: 400 http_error
    end
    R->>F: cek exists()
    alt file tidak ada
        R-->>C: 404 http_error
    end
    R->>V: load_dataset(path)
    V-->>R: list item
    opt limit diisi
        R->>R: items = items[:limit]
    end
    R->>V: evaluate(generator, items, top_k, include_generation)
    loop setiap item
        V->>G: generate(question, top_k)
        G-->>V: GenerationResult
        V->>V: expected_hit(), answer_covers(), agregasi
    end
    V-->>R: report
    R->>A: write_audit("evaluate")
    A-->>R: record
    R-->>C: 200 EvaluateResponse
    M->>M: set header request ID dan waktu proses
```

**Prasyarat.** Dataset berupa list JSON tidak kosong. Setiap item memiliki
`question`; `category`, `ground_truth`, dan `expected_sku_or_pasal` opsional
tetapi diperlukan untuk metrik yang bermakna.

**Efek samping.** Audit evaluate ditulis. Tidak ada file benchmark baru; endpoint
ini mengembalikan hasil di respons, bukan menulis `eval/benchmark_results.json`.

**Kegagalan.** Path di luar `data/` → 400; file tidak ada → 404; JSON bukan list
atau kosong → `ValueError` dari `load_dataset` (berujung 500 karena bukan
`HTTPException`); generator gagal → 500.

---

## 6. Kontrak Algoritma dan Modul

### 6.1 Parser dan chunker

| Fungsi | Kontrak | Perilaku gagal |
|---|---|---|
| `tokenize(text)` | Huruf kecil; pola `[a-z0-9]+(?:-[a-z0-9]+)*` | Tidak gagal; teks tanpa token → `[]` |
| `slugify(value)` | Huruf kecil, non-alfanumerik menjadi `-` | String kosong → string kosong |
| `split_text(text, max_chars, overlap_chars)` | Potong di batas baris; overlap dari ekor | `max_chars` kecil dapat menghasilkan potongan pendek; tidak memotong di tengah kata bila ada spasi |
| `parse_sku_catalog(path, max_chars)` | Satu baris = satu chunk; seluruh kolom wajib | File/kolom hilang → exception; baris tanpa kode dilewati |
| `parse_markdown(path, doc_type, max_chars, overlap_chars)` | Chunk per H2/H3; metadata tanggal | Tanggal tidak terbaca → `ValueError` |
| `load_chunks(raw_dir, ...)` | CSV + seluruh `*.md`; tipe dari prefix nama | MD tanpa prefix dikenal → `ValueError` |
| `summarize(chunks)` | `Counter` per `doc_type` | Tidak gagal |

Aturan `chunk_id`:

- SKU: `sku::<kode-lowercase>`;
- SOP/regulasi: `<doc_type>::<slug(doc_id)>::<slug(section_ref)>`;
- bagian yang dipecah: tambah `::p1`, `::p2`, dan seterusnya;
- `_dedupe()` melempar `ValueError` bila ada ID duplikat.

### 6.2 Indexer

| Operasi | Urutan | Catatan |
|---|---|---|
| `build_index()` | load chunks → embed → BM25 save → dense save/upsert → manifest | Manifest paling akhir |
| `BM25Index.build()` | tokenisasi seluruh chunk → `BM25Okapi` | Korpus kosong → `ValueError` |
| `BM25Index.search()` | skor → buang ≤0 → filter → sort → potong `top_k` | Filter sebelum potong |
| `LocalDenseIndex.search()` | dot product → argsort → filter → potong | Vektor L2-normalized |
| `PineconeDenseIndex.upsert()` | batch 100 → upsert namespace | Tidak ada retry internal |
| `PineconeDenseIndex.search()` | query top_k + filter + `include_metadata=false` | Metadata dihidrasi dari BM25 lokal |
| `_write_manifest()` | JSON indent 2, UTF-8 | Tidak atomik |

`get_embedder()` memilih OpenAI bila `openai_api_key` ada, selain itu hashing.
`OpenAIEmbedder` mengubah `self.dim` dari respons aktual; manifest memakai
dimensi matriks, bukan asumsi konfigurasi.

### 6.3 RRF dan reranker

`reciprocal_rank_fusion(ranked_lists, weights, k)`:

```text
scores = {}
for source, ids in ranked_lists:
    w = weights.get(source, 1.0)
    if w == 0: continue
    for rank, chunk_id in enumerate(ids, start=1):
        scores[chunk_id] += w / (k + rank)
return sorted(scores.items(), key=(-score, chunk_id))
```

`k < 1` → `ValueError`. Sumber dengan bobot 0 dilewati sepenuhnya.

`HybridRetriever.search()` menghitung pool:

```text
pool_size = min(len(ordered), max(top_k * 3, top_k_rerank * 2))
```

Reranker menerima `top_n=max(top_k, top_k_rerank)`. Untuk setiap hit, empat skor
dan peringkat diisi bila tersedia; `rrf_score` hanya diisi pada mode hybrid.

`LexicalReranker`:

```text
overlap = |token(query) ∩ token(chunk)| / |token(query)|
bonus   = 0.5 jika segmen terakhir chunk_id muncul di query
score   = overlap + bonus
```

`CrossEncoderReranker` memakai `CrossEncoder(model, max_length=512)` dan
memotong teks kandidat menjadi 2000 karakter. Kegagalan apa pun saat memuat
atau memprediksi memicu fallback lexical dan menyimpan `_load_error`.

### 6.4 Generator dan guard

Urutan `RAGGenerator.generate()` harus dipertahankan karena setiap langkah
mengurangi biaya dan risiko:

1. sanitasi + deteksi injection;
2. retrieval;
3. `guard_reason`;
4. `unsupported_attribute_reason`;
5. ambang kepercayaan (hanya bila reranker aktif dan skor tersedia);
6. LLM;
7. `TIDAK_DITEMUKAN`;
8. audit sitasi;
9. refusal bila tidak ada sitasi valid.

`guard_reason` memeriksa:

- tidak ada hit → "Tidak ada dokumen yang cocok dengan pertanyaan.";
- setiap kode `SKU-...` pada pertanyaan harus sama dengan `source_doc` salah
  satu hit;
- nama diri (token kapital, kecuali token pertama dan `ALLOWED_CAPS`) harus
  muncul di teks konteks;
- overlap token pertanyaan dengan tiga chunk teratas ≥0,20.

`unsupported_attribute_reason` memeriksa enam kelompok atribut: harga, supplier,
nomor PO, stok tersedia, garansi, dan kontak. Bila pertanyaan menyebut SKU,
pemeriksaan difokuskan pada chunk SKU tersebut; jika tidak, tiga chunk teratas.
Atribut dianggap didukung hanya bila salah satu sinonimnya muncul di teks target.

`normalize_confidence(score, reranker_name)`:

- `score=None` → 0,0;
- nama dimulai `cross-encoder` → sigmoid `1/(1+exp(-score))`;
- selain itu → clamp 0–1.

### 6.5 Sitasi

`marker_for(hit)`:

```text
sku       -> [<doc_id>]
regulasi  -> [<doc_id> Pasal <section tanpa "Pasal ">]
sop       -> [<doc_id> §<section tanpa "Bagian ">]
```

`audit_citations(answer, hits)` membangun peta marker valid dari seluruh hit,
mengekstrak marker dari jawaban dengan `MARKER_RE`, lalu mengklasifikasikan
setiap marker sebagai valid atau invalid. Marker duplikat dihitung sekali.
`invalid_markers` dihapus dari jawaban oleh `strip_invalid_markers`. Bila daftar
sitasi valid kosong, generator menolak.

### 6.6 Evaluator native

| Fungsi | Definisi | Catatan |
|---|---|---|
| `expected_values(item)` | `expected_sku_or_pasal` sebagai list | `None` → `[]` |
| `expected_hit(item, hits)` | Identifier target muncul di `source_doc` atau `section_ref` regulasi | Pasal+Ayat dicocokkan ke `section_ref` |
| `salient_terms(ground_truth)` | Angka dan kode >1 karakter | Istilah umum dibuang |
| `answer_covers(answer, gt)` | Salah satu istilah salient muncul | Bukan pengukuran semantik |
| `evaluate()` | Loop generator, agregasi metrik, per kategori | `engine=native-retrieval-v1` |

`evaluate()` tidak memanggil RAGAS dan tidak menulis file benchmark. RAGAS
komparatif dijalankan oleh `eval/run_ragas_benchmark.py` dengan engine native
atau `ragas`.

---

## 7. Strategi Error Handling

### 7.1 Prinsip

1. **Gagal keras untuk data.** Korpus tidak konsisten, kolom hilang, tanggal
   tidak terbaca, atau `chunk_id` duplikat harus terdeteksi saat ingest.
2. **Degradasi terukur untuk dependensi opsional.** Cross-encoder → lexical;
   tanpa OpenAI → offline; tanpa Pinecone → numpy.
3. **Jangan menebak saat provider produksi gagal.** Pinecone/OpenAI yang gagal
   saat request menghasilkan error, bukan jawaban dari index yang tidak
   sinkron.
4. **Satu envelope untuk semua error HTTP.** Klien tidak perlu membaca dua
   format.
5. **Jangan bocorkan detail internal.** Pesan 500 generik; nama kelas exception
   masuk `details`, stack trace hanya ke log.

### 7.2 Envelope dan header

```json
{
  "error": {
    "type": "validation_error",
    "message": "payload tidak valid",
    "details": [],
    "request_id": "a1b2c3d4"
  }
}
```

- `X-Request-ID`: dari header klien bila ada; jika tidak, `uuid4()` dipotong 8
  karakter.
- `X-Process-Time-ms`: durasi middleware dengan satu desimal.
- `request.state.request_id` dipakai audit dan envelope.

### 7.3 Matriks kondisi dan respons

| Kondisi | Status | `type` | Lokasi | Efek audit |
|---|---:|---|---|---|
| Field request tidak dikenal | 422 | `validation_error` | `main.validation_error` | `request_invalid` |
| `question` <3 karakter setelah normalisasi | 422 | `validation_error` | Pydantic | `request_invalid` |
| `top_k` di luar batas | 422 | `validation_error` | Pydantic | `request_invalid` |
| `rebuild=false` | 400 | `http_error` | `routes.ingest` | Tidak ada audit khusus |
| Dataset di luar `ROOT/data` | 400 | `http_error` | `routes.run_evaluate` | Tidak ada audit khusus |
| Dataset tidak ditemukan | 404 | `http_error` | `routes.run_evaluate` | Tidak ada audit khusus |
| Dokumen tidak ditemukan (`/documents/{doc_id}`) | 404 | `http_error` | `routes.get_document` | Tidak ada audit khusus |
| Benchmark legacy belum ada (`/eval/latest`) | 404 | `http_error` | `routes.eval_latest` | Tidak ada audit khusus |
| Exception tak terduga | 500 | `internal_error` | `main.unhandled_exception` | `request_error` dari middleware |
| Pinecone gagal saat startup | Tidak ada HTTP | — | Lifespan | Log startup; container gagal sehat |
| Pinecone gagal saat query | 500 | `internal_error` | Handler global | `request_error` |
| Cross-encoder gagal dimuat | 200 | — | Reranker fallback | Tidak ada audit khusus |
| Guard menolak | 200 | — | Generator | `query` dengan `refused=true` |

Catatan: `HTTPException` 400/404 tidak menulis audit event tersendiri; hanya
middleware request log. Ini adalah batasan implementasi, bukan klaim bahwa semua
4xx tercatat di `logs/audit.jsonl`.

### 7.4 Error startup

| Kondisi | Exception | Dampak |
|---|---|---|
| `data/raw` tidak ada | `FileNotFoundError` | `build_index` gagal; lifespan gagal |
| CSV tanpa kolom wajib | `ValueError` | Ingest gagal |
| Tidak ada Markdown | `FileNotFoundError` | Ingest gagal |
| Nama Markdown tanpa prefix dikenal | `ValueError` | Ingest gagal |
| BM25 tidak ada | `FileNotFoundError` | `build_state` gagal |
| Versi BM25 bukan 1 | `ValueError` | `build_state` gagal |
| Dimensi vektor tidak cocok | `ValueError` dari numpy/Pinecone | Query gagal |
| Pinecone tidak siap 60 detik | `RuntimeError` | Startup gagal |
| `PINECONE_API_KEY` tanpa OpenAI | `ValidationError` Settings | Proses tidak start |

Tidak ada mode "start dengan sebagian index" pada v1.0.0. Operator harus
memperbaiki penyebab dan menjalankan ulang.

### 7.5 Error pada UI

`src/ui/app.py` membungkus pemanggilan backend dengan `try/except RuntimeError`
dan menampilkan `st.error("Gagal memanggil backend: ...")`. `call_api()` hanya
mengubah respons HTTP ≥400 menjadi `RuntimeError`; exception jaringan dari
`httpx` (misalnya `ConnectError`) tidak ditangkap di `tab_ask`, `tab_scores`,
atau `tab_eval`. Akibatnya, API yang mati dapat menghasilkan traceback
Streamlit, bukan banner yang rapi. Ini adalah gap yang harus diperbaiki sebelum
pilot; strategi target ada pada §9.4.

---

## 8. Mekanisme Retry

### 8.1 Retry yang benar-benar diimplementasikan

| Operasi | Lokasi | Jumlah percobaan | Jeda | Cakupan | Catatan |
|---|---|---:|---|---|---|
| Embedding OpenAI | `OpenAIEmbedder._encode` | 3 | 1,5 s; 3,0 s; 4,5 s | Setiap exception pada satu batch | Tidak ada jitter; tidak membaca `Retry-After` |
| Kesiapan Pinecone | `PineconeDenseIndex._wait_ready` | 30 | 2 s | `describe_index` sampai `ready` | Maksimum 60 detik; exception sementara diabaikan |
| Cross-encoder | `CrossEncoderReranker.rerank` | 1 per request | — | Muat/prediksi | Gagal → fallback lexical; muat dicoba lagi pada request berikutnya |
| LLM OpenAI | `OpenAILLM.answer` | 1 | — | Chat completion | Tidak ada retry |
| Pinecone query/upsert | `PineconeDenseIndex` | 1 | — | Search/upsert | Tidak ada retry |
| UI HTTP | `call_api` | 1 | — | Semua request | Timeout 120 detik |

Pseudocode embedding:

```text
for attempt in range(3):
    try:
        response = client.embeddings.create(...)
        return normalized(response)
    except Exception as exc:
        last_error = exc
        sleep(1.5 * (attempt + 1))
raise RuntimeError("embedding OpenAI gagal setelah 3 percobaan")
```

Konsekuensi: kegagalan setelah percobaan ketiga tetap menunggu 4,5 detik
sebelum melempar error. Retry ini hanya untuk embedding, bukan untuk chat.

### 8.2 Alasan tidak ada retry di jalur lain

1. **Query dense Pinecone** harus cepat; retry tersembunyi dapat menggandakan
   latency dan membuat timeout klien. Kegagalan provider lebih baik terlihat
   sebagai 500 dan dipantau.
2. **LLM chat** mahal dan tidak idempoten secara biaya; retry otomatis dapat
   menggandakan tagihan. Klien dapat memutuskan retry berdasarkan `request_id`.
3. **BM25 lokal** tidak memiliki kegagalan jaringan; error berarti data rusak
   dan harus diperbaiki, bukan diulang.
4. **Cross-encoder** sudah memiliki fallback yang lebih murah daripada retry
   unduhan model.

### 8.3 Strategi target sebelum produksi

| Perbaikan | Rancangan | Status |
|---|---|---|
| Backoff eksponensial + jitter untuk embedding | `min(8, 2^attempt) + random(0, 0.5)` detik; hormati `Retry-After` | Belum diimplementasikan |
| Retry LLM terbatas | Maksimum 1 retry untuk 429/5xx, tidak untuk 4xx; idempotency key pada `request_id` | Belum diimplementasikan |
| Circuit breaker Pinecone | Buka setelah 3 kegagalan dalam 30 detik; cooldown 30 detik; health `degraded` | Belum diimplementasikan |
| Retry UI | 2 percobaan untuk `ConnectError`/`ReadTimeout`, lalu banner dengan `request_id` | Belum diimplementasikan |
| Timeout per provider | Embedding 30 detik, LLM 60 detik, Pinecone 10 detik | Belum diimplementasikan |

Semua item di atas adalah rencana, bukan perilaku saat ini.

---

## 9. Graceful Degradation

### 9.1 Matriks degradasi

| Komponen tidak tersedia | Perilaku saat ini | Kualitas | Status |
|---|---|---|---|
| `OPENAI_API_KEY` kosong | Hashing 1536d + `OfflineExtractiveLLM` | Semantik terbatas; faithfulness struktural tinggi | Terverifikasi |
| `PINECONE_API_KEY` kosong | `LocalDenseIndex` numpy | Dense tetap berfungsi pada korpus kecil | Terverifikasi |
| `RERANKER_MODEL=lexical` | `LexicalReranker` | Deterministik; bukan neural | Terverifikasi |
| Cross-encoder gagal dimuat | Fallback lexical otomatis | Sama seperti lexical; health menandai fallback (dapat tertinggal bila model pulih) | Terimplementasi, belum diuji live |
| OpenAI LLM gagal saat inisialisasi | `get_llm` memakai ekstraktif | Jawaban kurang generatif | Terimplementasi |
| OpenAI LLM gagal saat request | HTTP 500 | Tidak ada jawaban | Gap |
| Pinecone gagal saat startup | Startup gagal | Tidak ada layanan | Gap operasional |
| Pinecone gagal saat query | HTTP 500 | Tidak ada failover lokal | Gap |
| BM25 hilang | Startup gagal | Tidak ada layanan | Disengaja |
| Audit log gagal ditulis | Warning, request selesai | Tidak ada kegagalan layanan | Terimplementasi |

### 9.2 Degradasi saat model reranker terganggu

`CrossEncoderReranker.rerank()` menangkap semua exception dari `_ensure_model()`
dan `model.predict()`. Pada kegagalan:

1. `_load_error` diisi;
2. `_fallback = LexicalReranker()` dibuat bila belum ada;
3. hasil lexical dikembalikan;
4. `name` menjadi `cross-encoder:<model> (fallback lexical)`;
5. `/health` menampilkan nama tersebut.

`_fallback` tidak pernah direset, tetapi `_ensure_model()` tetap dipanggil pada
setiap `rerank()` berikutnya selama `_model` masih `None`. Artinya percobaan
memuat model diulang pada setiap query yang memakai reranker. Bila percobaan
berikutnya berhasil, `_model` terisi dan jalur neural dipakai kembali, tetapi
`_fallback` lama tetap ada sehingga `name` tetap melaporkan
`(fallback lexical)`. Bila gagal lagi, fallback lexical dipakai kembali.

Konsekuensi operasional: tidak ada circuit breaker, sehingga setiap query dapat
membayar biaya percobaan muat model yang gagal. Sebaliknya, pemulihan model
tidak memerlukan restart proses. Status `/health` perlu diperbaiki agar
mencerminkan model yang benar-benar dipakai, bukan hanya pernah gagal sekali.

### 9.3 Degradasi saat Pinecone terganggu

Tidak ada failover runtime dari Pinecone ke numpy. Alasannya:

1. Index lokal tidak dijamin dibangun saat mode Pinecone aktif; `build_state`
   memilih salah satu backend, bukan keduanya.
2. Dimensi dan model embedding harus sama; fallback ke index lama berisiko
   menghasilkan hasil yang salah tanpa terlihat.
3. Menyembunyikan kegagalan provider akan melanggar prinsip auditabilitas.

Perilaku aktual:

- **Startup:** `PineconeDenseIndex.__init__` membuat/menunggu index; kegagalan
  melempar exception dan lifespan gagal. Container tidak sehat.
- **Query:** `search()` tidak menangkap exception; exception mencapai handler
  global dan menjadi HTTP 500 `internal_error`. Tidak ada `degraded` pada
  `/health` karena health hanya memeriksa `chunks > 0`.
- **Ingest:** `reset()` menelan error penghapusan namespace (namespace kosong
  bukan fatal), tetapi `upsert()` tidak menangani error; build gagal dan
  manifest tidak ditulis.

Rencana target (belum diimplementasikan):

1. Pertahankan salinan dense lokal sebagai shadow index saat mode Pinecone,
   dengan checksum dan model yang sama.
2. Tambahkan circuit breaker 3 kegagalan/30 detik; selama terbuka, query
   diarahkan ke shadow index dan respons menandai `backend="local-fallback"`.
3. Bila shadow tidak tersedia, kembalikan 503 `vector_store_unavailable`
   dengan `Retry-After`, bukan 500 generik.
4. `/health` melaporkan `degraded` dan backend aktual.

### 9.4 Degradasi saat LLM atau embedding terganggu

- **Embedding:** tidak ada fallback runtime dari OpenAI ke hashing. Dimensi
  vektor berbeda dan mencampur keduanya akan merusak retrieval. Kegagalan
  menghasilkan error; operator harus memilih mode dan membangun ulang index.
- **LLM saat inisialisasi:** `get_llm()` menangkap kegagalan konstruksi dan
  memakai `OfflineExtractiveLLM`; ini terjadi sebelum request pertama.
- **LLM saat request:** tidak ada fallback; error menjadi 500. Fallback otomatis
  ke ekstraktif saat request akan menyamarkan masalah kualitas dan membuat
  jawaban tidak konsisten dengan provider yang dilaporkan.
- **UI:** bila API mati, `httpx.ConnectError` tidak ditangkap; target perbaikan
  adalah menangkap `httpx.HTTPError` dan menampilkan banner, bukan traceback.

---

## 10. State, Siklus Hidup, dan Konkurensi

### 10.1 `AppState`

```text
AppState(
  settings: Settings,
  retriever: HybridRetriever,
  generator: RAGGenerator,
  answerer: RAGAnswerer,
  started_at: ISO-8601 UTC,
  chunks: int
)
```

`uptime_seconds` dihitung dari `started_at` setiap kali health dipanggil.

### 10.2 Siklus hidup

| Kejadian | Perilaku |
|---|---|
| Startup FastAPI | `lifespan` memanggil `build_state(settings)` |
| Index belum ada | `build_state` memanggil `build_index` |
| Request pertama tanpa startup | `get_state()` membangun state secara lazy |
| `POST /ingest` | `reset_state()` opsional, lalu `build_state(rebuild=True)` |
| Shutdown | Tidak ada cleanup eksplisit; proses berhenti |
| UI mode lokal | `@st.cache_resource` memanggil `build_state()` sekali per sesi proses |

### 10.3 Konkurensi

- Endpoint FastAPI didefinisikan sebagai fungsi sinkron; FastAPI menjalankannya
  di threadpool. `_state` adalah variabel global tanpa lock.
- Rebuild bersamaan dengan query dapat mengganti referensi state di tengah
  request. Request yang sudah memegang `state` lama tetap menyelesaikan
  pekerjaannya; request berikutnya memakai state baru.
- Dua `POST /ingest` bersamaan dapat menulis BM25/dense/manifest secara
  interleaving. Tidak ada mutex atau job queue.
- Rekomendasi operasional: jalankan ingest dari satu operator, atau tambahkan
  lock proses sebelum deployment multi-operator.

### 10.4 Cache

| Cache | Lokasi | Cakupan | Invalidasi |
|---|---|---|---|
| `get_settings` | `@lru_cache(maxsize=1)` | Satu proses | `cache_clear()` manual |
| `local_state` UI | `@st.cache_resource` | Sesi Streamlit | Restart proses/clear cache |
| `latest_benchmark` UI | `@st.cache_data` | Sesi Streamlit | Restart/clear cache |
| Tidak ada cache query | — | — | Setiap query menghitung ulang |

Tidak ada cache semantik atau cache hasil LLM pada v1.0.0.

---

## 11. Kesenjangan Implementasi yang Diketahui

| ID | Kesenjangan | Bukti | Dampak | Rencana |
|---|---|---|---|---|
| G-01 | `/eval/latest` membaca `eval/results/benchmark.json` | `deps.BENCHMARK_PATH` | 404 meski benchmark baru ada di `eval/benchmark_results.json` | Samakan path atau tambahkan adapter |
| G-02 | UI membaca path dan skema benchmark lama (`configs`, `dataset.n_questions`) | `ui/app.py::latest_benchmark` dan `tab_eval` | Panel benchmark tidak menampilkan hasil runner baru | Ubah ke `meta`/`modes` |
| G-03 | Compose volume index `/app/index` tidak sama dengan path aplikasi `data/` | `docker-compose.yml` vs `Settings` | Index tidak persisten di container | Perbaiki mount |
| G-04 | Compose mount `./eval/results` tidak sama dengan output runner `eval/` | `docker-compose.yml` vs runner | Hasil benchmark tidak muncul di host | Perbaiki mount/output |
| G-05 | Tidak ada retry LLM/Pinecone query | Kode | Kegagalan sementara menjadi 500 | Tambahkan retry terbatas/circuit breaker |
| G-06 | Tidak ada fallback runtime Pinecone ke lokal | Kode | Outage Pinecone menghentikan query | Shadow index + circuit breaker |
| G-07 | UI tidak menangkap `httpx` network error | `call_api` dan tab | Traceback Streamlit saat API mati | Tangkap `httpx.HTTPError` |
| G-08 | Rebuild tidak atomik | `build_index` | Artefak parsial | Staging directory + rename |
| G-09 | Tidak ada autentikasi/RBAC | `main.py` | Akses internal belum dibatasi per peran | Gateway/RBAC |

Kesenjangan ini tidak boleh ditutupi dengan klaim bahwa sistem sudah
memilikinya. Dokumen desain menandainya sebagai pekerjaan sebelum rilis
produksi.

---

## 12. Ketertelusuran ke Tes

| Area | Tes utama | Bukti |
|---|---|---|
| Parser/chunker | `tests/unit/test_parser_chunker.py`, `test_retrieval_and_schemas.py` | 40 SKU utuh, 81 chunk, metadata |
| Indexer | `tests/unit/test_indexer.py` | BM25, dense lokal, filter, manifest |
| RRF | `tests/unit/test_rrf.py`, `test_retrieval_and_schemas.py` | Formula, bobot, tie-break, `k` invalid |
| Retriever | `tests/unit/test_hybrid_retriever.py` | Mode, filter, skor, identifier |
| Guard/sitasi | `tests/unit/test_guardrails.py`, `test_rag_generator.py` | Injection, refusal, marker invalid |
| API | `tests/integration/test_api.py` | Endpoint, envelope, header, aliases |
| Alur audit | `tests/integration/test_api_audit_flows.py` | SKU persis, SOP retur, refusal, injection |
| Kualitas | `tests/integration/test_retrieval_quality.py` | Dense vs hybrid pada golden set |
| Benchmark | `eval/run_ragas_benchmark.py` | `benchmark_results.json`, `benchmark_report.md` |

Jumlah tes saat baseline: 145 (106 unit + 39 integrasi). Semua tes dijalankan
dengan `RERANKER_MODEL=lexical` agar tidak mengunduh model neural.

---

## 13. Batasan Desain

1. Ingesti sinkron; tidak ada job queue.
2. Satu proses memuat BM25 dan seluruh chunk di memori.
3. Tidak ada autentikasi aplikasi; deployment pilot harus internal.
4. Tidak ada cache query/LLM.
5. Tidak ada streaming jawaban.
6. Tidak ada OCR/PDF.
7. Tidak ada penulisan balik ke ERP.
8. Reranker neural, Pinecone, OpenAI, Docker, dan RAGAS judge belum diuji live
   pada mesin pengembangan; semua hasil yang dilaporkan adalah hasil backend
   lokal deterministik.
