# Software Architecture

## ERP Hybrid RAG — Arsitektur Sistem, Pipa Data, dan Keputusan Teknis

| Atribut | Nilai |
|---|---|
| Document ID | ARCH-ERP-RAG-001 |
| Versi | 2.0 |
| Tanggal | 12 Desember 2026 |
| Status | Baseline arsitektur untuk implementasi v1.0.0 |
| Pemilik teknis | Principal AI Engineer |
| Dokumen terkait | BRD-ERP-RAG-001 v2.0, SRS-ERP-RAG-001 v2.0, PLAN-ERP-RAG-001 v2.0, SDD-ERP-RAG-001 v2.0 |
| Cakupan | API, UI, ingesti, retrieval, generasi, evaluasi, dan penyimpanan artefak |
| Klasifikasi | Internal — tidak memuat kredensial atau data pribadi |

---

## 1. Tujuan dan Pendorong Arsitektur

Sistem ini menjawab pertanyaan operasional ERP dari tiga jenis pengetahuan:
katalog SKU, SOP gudang, dan regulasi pajak/audit. Arsitektur dipilih berdasarkan
kebutuhan yang tidak dapat dipenuhi oleh satu model bahasa atau satu jenis
pencarian saja:

1. **Kode SKU harus cocok persis.** `SKU-ELC-8849-B` dan `SKU-ELC-8849-C` adalah
   dua barang berbeda; kemiripan semantik tidak cukup.
2. **Setiap klaim harus dapat ditelusuri.** Jawaban wajib membawa kode SKU,
   nomor SOP/bagian, atau nomor pasal/ayat yang benar-benar ada di konteks.
3. **Sistem harus menolak bila bukti tidak ada.** Penolakan deterministik lebih
   dapat diaudit daripada jawaban yang terdengar meyakinkan.
4. **Sistem harus dapat dijalankan tanpa kredensial.** Pengembangan, CI, dan
   demo memakai embedding hashing, dense index numpy, reranker lexical, dan LLM
   ekstraktif.
5. **Jalur produksi harus dapat ditingkatkan tanpa mengubah kontrak.** Pinecone,
   embedding OpenAI, cross-encoder, dan LLM OpenAI dipilih melalui environment.

### 1.1 Kualitas arsitektur dan cara membuktikannya

| Atribut | Target | Mekanisme | Bukti |
|---|---|---|---|
| Ketepatan identifier | Exact recall@3 ≥95% | BM25 sadar-kode, RRF berbobot, sumber identifier | `sku_exact_match_recall_at_3` benchmark |
| Grounding | Faithfulness ≥98%, sitasi 100% | Prompt wajib sitasi, audit marker, penolakan tanpa sitasi | Benchmark dan tes guardrail |
| Penolakan | Negatif ditolak 100% | Guard konteks sebelum LLM, ambang kepercayaan | Benchmark 2/2 dan tes integrasi |
| Latensi offline | p95 ≤100 ms | Kandidat dibatasi, reranker hanya pada pool | Benchmark 1,42 ms p95 pada backend lokal |
| Portabilitas | Berjalan tanpa key | Empat adapter dengan fallback | 145 tes offline |
| Auditabilitas | 100% request punya jejak | `X-Request-ID`, `logs/audit.jsonl`, trace retrieval | Tes integrasi dan inspeksi log |
| Keamanan input | Injection ditolak sebelum LLM | Sanitasi NFKC, tujuh pola injection, pembungkus prompt | Tes unit dan integrasi |

Angka pada tabel ini berasal dari konfigurasi offline yang tercatat pada
`eval/benchmark_results.json`; jalur Pinecone, OpenAI, cross-encoder, dan RAGAS
judge belum dijalankan penuh di mesin pengembangan.

---

## 2. System Context (C4 Level 1)

```mermaid
flowchart LR
    U1["Staf gudang<br/>dan QA incoming"] --> S["ERP Hybrid RAG<br/>API FastAPI + UI Streamlit"]
    U2["Procurement"] --> S
    U3["Finance dan tax"] --> S
    U4["Auditor internal"] --> S
    OP["Operator ingest"] -->|"CLI atau POST /ingest"| S

    S -->|"membaca CSV dan Markdown"| RAW[("data/raw")]
    S -->|"menulis BM25, dense lokal, manifest"| ART[("data/*.pkl<br/>data/*.npz<br/>data/index_manifest.json")]
    S -->|"menulis audit JSON Lines"| LOG[("logs/audit.jsonl")]

    S -->|"embedding dan chat, opsional"| OAI["OpenAI API"]
    S -->|"dense index dan metadata filter, opsional"| PC["Pinecone Serverless"]
    S -->|"unduh model reranker, opsional"| HF["Hugging Face<br/>BAAI/bge-reranker-base"]

    S -.->|"tidak menulis transaksi"| ERP["ERP operasional"]
```

### 2.1 Aktor dan batas sistem

| Aktor/sistem | Masuk ke sistem | Keluar dari sistem | Catatan |
|---|---|---|---|
| Staf gudang/QA | Pertanyaan, filter `doc_type`/`sku_code` | Jawaban, sitasi, status kepercayaan | Pengguna utama UI |
| Procurement | Pertanyaan spesifikasi/status SKU | Jawaban dengan kode SKU | Tidak ada data harga |
| Finance/tax | Pertanyaan pasal, retensi, toleransi | Jawaban dengan nomor pasal | Wajib menyebut ayat bila ada |
| Auditor | Pertanyaan dan pemeriksaan sumber | Sitasi, skor, trace, audit log | Fokus ketertelusuran |
| Operator | Perintah ingest/rebuild | Manifest, jumlah chunk, durasi | Akses operasional |
| Integrator | `POST /api/v1/query` | JSON terstruktur | API belum memiliki autentikasi aplikasi |
| OpenAI | Teks query/chunk | Vektor atau jawaban | Opsional; fallback lokal |
| Pinecone | Vektor dan filter | ID chunk dan skor | Opsional; fallback numpy |
| ERP | Tidak ada jalur tulis | Tidak ada | Sistem bersifat read-only |

Batas kepercayaan: API dan UI harus berada di jaringan internal atau di
belakang gateway pada deployment pilot. Kredensial hanya berasal dari
environment; tidak ada kredensial di repositori, prompt, atau audit log.

---

## 3. Container Diagram (C4 Level 2)

```mermaid
flowchart TB
    subgraph Klien["Klien internal"]
        BROWSER["Browser staf/auditor"]
        CURL["Klien API/curl"]
    end

    subgraph Aplikasi["Container aplikasi"]
        UI["Streamlit UI<br/>src/ui/app.py<br/>port 8501"]
        API["FastAPI API<br/>src/api/main.py<br/>port 8000"]
        STATE["AppState<br/>src/api/deps.py<br/>satu instance per proses"]
        RET["HybridRetriever<br/>src/retrieval/hybrid_retriever.py"]
        GEN["RAGGenerator<br/>src/generation/rag_generator.py"]
        EVAL["Evaluator native<br/>src/generation/evaluator.py"]
        AUD["Audit writer<br/>src/api/audit.py"]
    end

    subgraph Pekerjaan["Pekerjaan offline"]
        ING["Ingest CLI/endpoint<br/>src/ingestion/indexer.py"]
        PAR["Parser dan chunker<br/>src/ingestion/parser_chunker.py"]
        BENCH["Benchmark runner<br/>eval/run_ragas_benchmark.py"]
    end

    subgraph Penyimpanan["Penyimpanan dan provider"]
        RAW[("data/raw")]
        BM25[("data/bm25_index.pkl")]
        LOCAL[("data/dense_index.npz")]
        MAN[("data/index_manifest.json")]
        GOLD[("data/eval/golden_dataset.json")]
        LOG[("logs/audit.jsonl")]
        PC["Pinecone Serverless"]
        OAI["OpenAI API"]
        HF["sentence-transformers<br/>cross-encoder"]
    end

    BROWSER --> UI
    UI -->|"REST, API_BASE_URL"| API
    CURL --> API
    API --> STATE
    API --> GEN
    API --> EVAL
    API --> AUD
    STATE --> RET
    GEN --> RET
    GEN --> OAI
    RET --> PC
    RET --> HF
    RET --> BM25
    RET --> LOCAL
    ING --> PAR
    PAR --> RAW
    ING --> BM25
    ING --> LOCAL
    ING --> PC
    ING --> MAN
    API --> MAN
    EVAL --> GOLD
    BENCH --> GEN
    BENCH --> GOLD
    AUD --> LOG
```

### 3.1 Tanggung jawab container

| Container | Teknologi | Tanggung jawab | Status runtime |
|---|---|---|---|
| API | FastAPI 0.118.0 + Uvicorn 0.37.0 | Endpoint ingest/query/evaluate/health, validasi, middleware, error envelope | Berjalan lokal dan diuji dengan TestClient |
| UI | Streamlit 1.50.0 | Empat tab, filter, kartu jawaban, tabel skor, evaluasi, korpus | Berjalan lokal; screenshot dan HTTP 200 diverifikasi |
| State | `src/api/deps.py` | Memuat BM25, embedder, dense index, reranker, LLM, retriever, generator | Satu instance per proses API |
| Ingest | `src/ingestion/indexer.py` | Membangun ulang BM25, dense index, dan manifest | Dijalankan; 81 chunk; durasi build 50,1 ms pada manifest terakhir (bervariasi menurut backend) |
| Retrieval | `src/retrieval/hybrid_retriever.py` | Dense + BM25 + identifier + weighted RRF + reranker | Diuji offline dengan reranker lexical |
| Generation | `src/generation/rag_generator.py` | Sanitasi, guard, LLM, audit sitasi, status kepercayaan | Diuji offline dan melalui API |
| Audit | `src/api/audit.py` | JSON Lines dan logger `erp.audit` | File `logs/audit.jsonl` dibuat saat endpoint dipanggil |
| Benchmark | `eval/run_ragas_benchmark.py` | 3 mode × 20 pertanyaan, metrik RAGAS/native, laporan | Dijalankan dengan engine native |
| Pinecone | SDK 7.3.0 | Dense index serverless dan metadata filter | Belum diuji live tanpa kredensial |
| OpenAI | SDK 1.109.1 | Embedding dan chat completion | Belum diuji live tanpa kredensial |
| Cross-encoder | sentence-transformers 5.1.0 | Reranking pasangan query–dokumen | Belum dimuat nyata di VM; fallback lexical dipakai |

### 3.2 Topologi deployment

| Mode | Komposisi | Data/index | Catatan |
|---|---|---|---|
| Lokal | Uvicorn :8000 dan Streamlit :8501 | `data/` relatif root repo | Mode yang dipakai seluruh bukti eksekusi |
| Docker Compose | Service `api` :8000 dan `ui` :8501 | Volume `rag_index` dan mount `./eval/results` | Docker belum tersedia di VM, sehingga belum dieksekusi |
| Produksi | API di belakang gateway, UI internal, Pinecone + OpenAI | Pinecone namespace `erp-prod`, BM25 per proses | Cross-encoder dan RAGAS judge menjadi gate sebelum go-live |

Dua ketidaksesuaian konfigurasi harus diperbaiki sebelum deployment:

1. `docker-compose.yml` memasang volume `rag_index` pada `/app/index`, sedangkan
   aplikasi menulis ke `data/` relatif terhadap root kerja. Mount harus
   diselaraskan, misalnya `rag_index:/app/data`.
2. Compose memasang `./eval/results`, sedangkan runner benchmark menulis
   `eval/benchmark_results.json` dan `eval/benchmark_report.md`. Mount harus
   disesuaikan atau runner harus diarahkan ke direktori yang dipasang.

---

## 4. Component Architecture (C4 Level 3)

| Layer | Modul/kelas/fungsi | Tanggung jawab | Batas kontrak |
|---|---|---|---|
| Domain | `src/schemas.py::DocumentChunk` | Unit teks + metadata | `doc_type`, `source_doc`, `section_ref`, `text`, `effective_date` |
| Domain | `src/schemas.py::MetadataFilter` | Filter `doc_type`, `sku_code`, `source_doc`, `effective_date_gte` | `matches()` untuk index lokal/BM25 |
| Domain | `src/schemas.py::SearchHit` | Hasil retrieval + empat skor + peringkat | Dikonsumsi API, UI, generator |
| Domain | `src/schemas.py::RetrievalTrace` | Jumlah kandidat, waktu per tahap, bobot | Dikembalikan pada setiap query/search |
| Ingesti | `parser_chunker.load_chunks()` | Memuat CSV dan seluruh Markdown | Gagal keras bila sumber/tipe tidak dikenal |
| Ingesti | `parser_chunker.parse_sku_catalog()` | Satu baris = satu chunk | `chunk_id=sku::<kode>` |
| Ingesti | `parser_chunker.parse_markdown()` | Chunk per heading/pasal | `section_ref` + `effective_date` |
| Ingesti | `parser_chunker.tokenize()` | Tokenizer huruf kecil yang mempertahankan hyphen | Dipakai BM25 dan guard |
| Ingesti | `indexer.build_index()` | Orkestrasi embed, BM25, dense, manifest | Satu entry point rebuild |
| Ingesti | `indexer.BM25Index` | Simpan korpus, token, BM25Okapi | `BM25_FORMAT_VERSION=1` |
| Ingesti | `indexer.LocalDenseIndex` | Cosine similarity in-memory | Vektor L2-normalized |
| Ingesti | `indexer.PineconeDenseIndex` | Upsert/query + metadata filter | Namespace `erp-prod` |
| Retrieval | `hybrid_retriever.HybridRetriever.search()` | Dense, sparse, fusi, rerank, trace | `RetrievalResult` |
| Retrieval | `reciprocal_rank_fusion()` | Weighted RRF | `Σ w/(k+rank)` |
| Retrieval | `identifier_ranking()` | Kecocokan literal kode/nomor dokumen | Sumber fusi ketiga |
| Retrieval | `CrossEncoderReranker` | Rerank neural dengan fallback | `BAAI/bge-reranker-base` |
| Retrieval | `LexicalReranker` | Overlap token + bonus kode | Deterministik |
| Generation | `RAGGenerator.generate()` | Sanitasi, guard, LLM, audit sitasi | `GenerationResult` |
| Generation | `sanitize_question()` | NFKC, buang karakter tersembunyi, deteksi injection | Tujuh pola |
| Generation | `guard_reason()` | Tolak kode/entitas/overlap yang tidak didukung | Sebelum LLM |
| Generation | `unsupported_attribute_reason()` | Tolak harga/supplier/PO/stok/garansi/kontak | Sebelum LLM |
| Generation | `audit_citations()` | Validasi marker terhadap metadata | Setelah LLM |
| Generation | `OfflineExtractiveLLM` | Jawaban ekstraktif tanpa API | Fallback default |
| API | `api/routes.py` | Endpoint utama dan alias | 4 endpoint utama + 6 alias |
| API | `api/deps.py::AppState` | State proses dan lifecycle | Satu instance |
| API | `api/main.py` | Lifespan, CORS, middleware, error handler | Envelope seragam |
| API | `api/audit.py::write_audit()` | JSON Lines + logger | `logs/audit.jsonl` |
| UI | `ui/app.py` | Empat tab dan dua mode akses | API atau in-process |
| Evaluasi | `generation/evaluator.py::evaluate()` | Metrik native per pertanyaan | `engine=native-retrieval-v1` |
| Evaluasi | `eval/run_ragas_benchmark.py` | Benchmark komparatif | `benchmark_results.json` + `.md` |

---

## 5. End-to-End Data Flow

```mermaid
flowchart TD
    A["Sumber data/raw<br/>CSV + SOP + regulasi"] --> B["load_chunks()"]
    B --> C["DocumentChunk<br/>40 SKU + 27 SOP + 14 regulasi"]
    C --> D["get_embedder()<br/>OpenAI atau hashing lokal"]
    D --> E["embed_documents()<br/>matriks N × 1536"]
    C --> F["BM25Index.build()<br/>tokenizer hyphen"]
    E --> G["LocalDenseIndex<br/>atau Pinecone upsert"]
    F --> H["data/bm25_index.pkl"]
    G --> I["data/dense_index.npz<br/>atau namespace Pinecone"]
    H --> J["build_index()<br/>manifest terakhir"]
    I --> J
    J --> K["data/index_manifest.json"]

    K --> L["AppState.build_state()"]
    L --> M["HybridRetriever"]
    M --> N["Query pengguna"]
    N --> O["sanitize_question()"]
    O -->|"injection"| P["Refusal sebelum retrieval"]
    O -->|"bersih"| Q["Dense search"]
    O -->|"bersih"| R["BM25 search"]
    Q --> S["identifier_ranking()"]
    R --> S
    S --> T["reciprocal_rank_fusion()"]
    T --> U["Reranker<br/>cross-encoder atau lexical"]
    U --> V["guard_reason()<br/>unsupported_attribute_reason()"]
    V -->|"gagal"| W["Refusal deterministik"]
    V -->|"lolos"| X["LLM<br/>OpenAI atau ekstraktif"]
    X --> Y["audit_citations()"]
    Y -->|"tanpa sitasi valid"| W
    Y -->|"sitasi valid"| Z["AuditQueryResponse<br/>jawaban + sitasi + trace"]
    Z --> AA["logs/audit.jsonl"]
```

### 5.1 Fase alur dan kegagalan yang mungkin terjadi

| Fase | Input | Transformasi | Output | Kegagalan | Perilaku |
|---|---|---|---|---|---|
| Sumber | `data/raw` | Baca CSV/Markdown | Baris/heading | File hilang, kolom kurang, tanggal tidak terbaca | `FileNotFoundError`/`ValueError`; ingest gagal |
| Parsing | Baris/heading | Buat `DocumentChunk` | 81 chunk | `chunk_id` duplikat, teks kosong | Gagal keras saat ingest |
| Embedding | Teks chunk | OpenAI atau hashing | Matriks N×1536 | API error | Tiga percobaan, lalu `RuntimeError` |
| BM25 | Chunk | Tokenisasi + BM25Okapi | `bm25_index.pkl` | Korpus kosong/versi salah | `ValueError`; state tidak siap |
| Dense | Vektor | Simpan numpy atau upsert Pinecone | `dense_index.npz`/namespace | Pinecone tidak siap | Tunggu maksimum 60 detik, lalu gagal |
| Manifest | Ringkasan | Tulis JSON | `index_manifest.json` | Disk gagal | Ingest gagal; artefak parsial mungkin tertinggal |
| Query | Pertanyaan | Sanitasi + retrieval | `SearchHit` | Provider dense gagal | HTTP 500; tidak ada failover runtime |
| Fusion | Daftar peringkat | Weighted RRF | Daftar fusi | `k < 1` | `ValueError` |
| Rerank | Kandidat | Cross-encoder/lexical | Urutan akhir | Model gagal dimuat | Fallback lexical; `name` menandai fallback |
| Guard | Hits | Cek kode/entitas/atribut/overlap | Refusal atau lanjut | Tidak ada | Refusal deterministik |
| Generasi | Pertanyaan + konteks | LLM | Jawaban mentah | LLM error | HTTP 500; tidak ada retry |
| Sitasi | Jawaban | Audit marker | Sitasi valid | Tidak ada marker valid | Refusal |

---

## 6. Pipa Ingesti

### 6.1 Sumber dan volume

| Sumber | Dokumen | Bentuk | Baris/heading | Chunk | Tanggal efektif |
|---|---|---|---:|---:|---|
| `data/raw/katalog_sku.csv` | 40 SKU, 7 kategori | CSV, 7 kolom | 40 baris | 40 | Tidak berlaku untuk SKU |
| `data/raw/sop_gudang_penerimaan_retur.md` | SOP-WH-001 v3.2 | Markdown | 10 bagian + pendahuluan | 11 | 2026-01-15 |
| `data/raw/sop_gudang_penerimaan_retur.md` | SOP-WH-002 v2.1 | Markdown | 16 chunk | 16 | 2026-02-01 |
| `data/raw/regulasi_pajak_audit_erp.md` | REG-PJK-2026 v1.4 | Markdown | 14 chunk | 14 | 2026-03-01 |
| **Total** | | | | **81** | |

Manifest terakhir pada `data/index_manifest.json` mencatat `chunks=81`,
`by_doc_type={"sku":40,"sop":27,"regulasi":14}`, `dim=1536`,
`embedding=local-hashing-1536d`, `vector_backend=local-numpy`, dan
`chunking={max_chars:900, overlap_chars:80}`.

### 6.2 Strategi chunking tabel SKU

`parse_sku_catalog()` memakai aturan **satu baris CSV = satu chunk**. Chunk
memuat delapan baris teks: kode SKU, nama barang, kategori, spesifikasi teknis,
satuan, lokasi rak, status aktif, dan sumber file/baris. `max_chars` tidak
memotong SKU; bila melebihi batas, sistem hanya mencatat peringatan dan tetap
menyimpan satu chunk utuh. Keputusan ini mencegah:

- kode SKU terpisah dari spesifikasi yang membedakannya dari varian lain;
- `SKU-ELC-8849-B` dan `SKU-ELC-8849-C` tercampur dalam satu potongan;
- metadata rak/status hilang pada potongan kedua.

`chunk_id` berbentuk `sku::<kode-lowercase>`, `source_doc` adalah kode SKU asli,
`section_ref="Profil SKU"`, dan `sku_code` diisi kode yang sama. Seluruh kolom
wajib berisi nilai; baris tanpa `sku_code` dilewati, sedangkan kolom kosong
pada baris lain menghasilkan `ValueError` yang menyebut nomor baris.

### 6.3 Strategi chunking SOP dan regulasi

`parse_markdown()` memecah dokumen pada heading level 2 dan 3. Level 1 hanya
judul dokumen dan tidak menjadi chunk. Setiap chunk membawa:

1. `[<doc_id>] <section_ref>` di awal teks;
2. isi bagian;
3. `Berlaku: <YYYY-MM-DD>` bila tanggal efektif tersedia.

Untuk SOP, heading bernomor seperti `## 7. Toleransi Selisih` menghasilkan
`section_ref="Bagian 7"`. Untuk regulasi, heading `Pasal 12 Ayat 3` menghasilkan
`section_ref="Pasal 12 Ayat 3"` dan lampiran menghasilkan `"Lampiran A"`.
Tanggal dibaca dari blok metadata `- **Tanggal Berlaku**: ...` dengan nama bulan
Indonesia; SOP-WH-001 dan SOP-WH-002 dapat memiliki tanggal berbeda.

Teks yang lebih panjang dari 900 karakter dipotong dengan `split_text()` pada
batas baris, bukan di tengah kalimat, lalu diberi overlap 80 karakter dari ekor
potongan sebelumnya. Bila satu bagian terpecah, `chunk_id` menjadi
`<base>::p1`, `<base>::p2`, dan seterusnya, tetapi `section_ref` tetap sama.
Dengan demikian sitasi tetap menunjuk bagian yang benar.

### 6.4 Sinkronisasi dense index, BM25, dan manifest

`build_index()` menjalankan urutan berikut:

```text
load_chunks(raw_dir, max_chars=900, overlap_chars=80)
        ↓
embedder = get_embedder(settings)
vectors = embedder.embed_documents([chunk.text ...])
        ↓
BM25Index.build(chunks).save(settings.bm25_path)
        ↓
jika PINECONE_API_KEY:
    PineconeDenseIndex(dim).reset().upsert(chunks, vectors)
lainnya:
    LocalDenseIndex.from_chunks(chunks, vectors).save(settings.dense_path)
        ↓
checksum file sumber + _write_manifest()
```

**Dense.** `OpenAIEmbedder` memakai `text-embedding-3-small` dan mengirim
batch 96 teks. `LocalHashingEmbedder` memetakan unigram, bigram, dan char-4gram
ke 1536 dimensi dengan tanda hash; keduanya menormalisasi L2. Pinecone dibuat
dengan metrik cosine bila belum ada, lalu namespace `erp-prod` di-reset dan
di-upsert per 100 vektor. Metadata yang dikirim berasal dari
`DocumentChunk.to_metadata()`, yaitu `chunk_id`, `doc_type`, `source_doc`,
`section_ref`, `title`, `sku_code`, `effective_date`, dan metadata skalar.

**BM25.** `BM25Index.build()` menyimpan `chunks`, `corpus_tokens`, objek
`BM25Okapi`, dan `built_at` ke `data/bm25_index.pkl` dengan versi format 1.
Tokenizer `TOKEN_RE = [a-z0-9]+(?:-[a-z0-9]+)*` mempertahankan hyphen, sehingga
`SKU-ELC-8849-B` menjadi satu token. Pencarian membuang skor ≤0, menerapkan
filter metadata sebelum memotong `top_k`, lalu mengurutkan berdasarkan skor
turun dan `chunk_id` sebagai tie-break.

**Manifest.** `_write_manifest()` menulis `built_at`, `chunks`, `by_doc_type`,
`dim`, `embedding`, `vector_backend`, `bm25_path`, `duration_ms`, `files`,
`source_files`, dan `chunking`. Checksum SHA-256 dipotong 16 karakter untuk
setiap file di `data/raw`. Manifest adalah sumber kebenaran untuk memeriksa
apakah index cocok dengan model embedding dan korpus.

**Sinkronisasi Pinecone dan `bm25_index.pkl`.** BM25 selalu dibangun dan disimpan
lebih dahulu, termasuk ketika mode Pinecone aktif. `bm25_index.pkl` menyimpan
seluruh `DocumentChunk` (teks, `section_ref`, `sku_code`, metadata), sehingga
berfungsi sebagai sumber kanonik untuk hidrasi hasil di sisi proses. Pinecone
hanya menyimpan `chunk_id`, vektor, dan metadata skalar; `search()` memakai
`include_metadata=False` dan mengembalikan pasangan `(chunk_id, score)`.
`HybridRetriever` kemudian mengambil teks dan metadata setiap ID dari
`self._chunks`, yang diisi dari `bm25.chunks` saat state dibangun. Karena itu
kedua index harus berasal dari keluaran `load_chunks()` yang sama dalam satu
siklus `build_index()`; bila Pinecone mengembalikan ID yang tidak ada di BM25
(misalnya sisa build lama), hit tersebut dilewati dan dicatat sebagai peringatan
`chunk ... tidak ada di korpus lokal`. Tidak ada rekonsiliasi otomatis di luar
rebuild penuh.

### 6.5 Titik konsistensi dan batas transaksi

Urutan di atas **bukan transaksi atomik**. BM25 disimpan sebelum dense index,
dan manifest ditulis paling akhir. Bila proses gagal setelah BM25 tersimpan
tetapi sebelum manifest diperbarui, artefak lama dan baru dapat hidup
berdampingan. Operator harus mengulang `python -m src.ingestion.indexer` dan
memeriksa manifest. `POST /api/v1/ingest` memanggil `reset_state()` lebih dahulu,
kemudian `build_state(rebuild=True)`; kegagalan di tengah proses membuat state
proses kosong sampai request berikutnya membangun ulang.

`index_exists()` hanya memeriksa keberadaan BM25 dan manifest; untuk mode lokal
ia juga memeriksa `dense_index.npz`, sedangkan untuk Pinecone ia tidak
memverifikasi jumlah vektor di namespace. Pemeriksaan jumlah vektor merupakan
tindakan operasional, bukan jaminan otomatis.

### 6.6 Lifecycle startup

```text
lifespan FastAPI
  └─ build_state(settings)
       ├─ index_exists()? jika tidak → build_index()
       ├─ BM25Index.load(data/bm25_index.pkl)
       ├─ chunks = {chunk.chunk_id: chunk}
       ├─ embedder = get_embedder(settings)
       ├─ dense = PineconeDenseIndex(dim) atau LocalDenseIndex.load()
       ├─ reranker = get_reranker(settings)
       ├─ retriever = HybridRetriever(settings, embedder, dense, bm25, reranker)
       ├─ llm = get_llm(settings)
       └─ generator = RAGGenerator(settings, retriever, llm)
```

`AppState` menyimpan `settings`, `retriever`, `generator`, `answerer`,
`started_at`, dan `chunks`. `get_state()` membangun state secara lazy bila belum
ada; `reset_state()` mengosongkan referensi global. Tidak ada lock eksplisit
untuk rebuild bersamaan; endpoint ingest sebaiknya dipanggil oleh satu operator
pada satu waktu.

---

## 7. Pipa Kueri

### 7.1 Fan-out Dense + BM25: paralel logis, eksekusi berurutan

Dense dan BM25 adalah dua jalur **paralel secara arsitektur**: keduanya menerima
query yang sama, filter yang sama, dan `top_k_retrieval=20`, lalu hasilnya
digabung. Pada implementasi v1.0.0 keduanya dijalankan berurutan dalam satu
request (dense lebih dahulu, kemudian BM25), bukan pada dua thread terpisah.
Pemilihan ini menjaga kode sederhana, deterministik, dan mudah diuji; latency
offline masih di bawah 2 ms. Jika volume query menuntut, kedua panggilan dapat
diparalelkan tanpa mengubah kontrak `RetrievalResult` karena tidak ada state
bersama di antara keduanya.

```mermaid
flowchart LR
    Q["Query bersih + MetadataFilter"] --> D["Dense<br/>embed_query() + vector search<br/>TOP_K_RETRIEVAL=20"]
    Q --> B["Sparse<br/>BM25Okapi<br/>TOP_K_RETRIEVAL=20"]
    Q --> I["Identifier ranking<br/>regex kode literal"]
    D --> R["Weighted RRF<br/>k=60; bobot 1,0 / 1,0 / 1,5"]
    B --> R
    I --> R
    R --> K["Reranker<br/>cross-encoder atau lexical"]
    K --> H["SearchHit top_k<br/>vector, BM25, RRF, rerank"]
```

Gambar menunjukkan fan-out logis tiga sumber kandidat. Pada implementasi
v1.0.0, dense dan sparse dipanggil berurutan di dalam `HybridRetriever.search()`;
identifier dipindai dari korpus BM25 setelah kedua pencarian selesai.

| Tahap | Fungsi | Parameter | Output |
|---|---|---|---|
| Dense | `HybridRetriever._embedder.embed_query()` + `_dense.search()` | `top_k_retrieval=20`, filter | `(chunk_id, cosine)` |
| Sparse | `BM25Index.search()` | `top_k_retrieval=20`, filter | `(chunk_id, bm25)` |
| Identifier | `identifier_ranking()` | Regex identifier pada query | `chunk_id` yang cocok literal |
| Fusi | `reciprocal_rank_fusion()` | `k=60`, bobot dense 1,0, sparse 1,0, identifier 1,5 | `(chunk_id, rrf)` |
| Rerank | `Reranker.rerank()` | pool `min(len(ordered), max(top_k×3, TOP_K_RERANK×2))`; `top_n=max(top_k, TOP_K_RERANK)` | `(chunk_id, rerank)` |
| Final | Potong `top_k` | `top_k` dari request | `SearchHit[]` |

### 7.2 Identifier ranking

`identifier_ranking()` mencari pola `[A-Z]{2,4}(?:-[A-Z0-9]{1,8}){2,}` pada
query, lalu mencocokkan kode tersebut dengan `source_doc` atau `sku_code` setiap
chunk. Hanya kecocokan literal yang masuk daftar. Sumber ini diberi bobot 1,5
agar kode yang persis tidak tergusur oleh chunk yang muncul di dua daftar tetapi
hanya cocok sebagian. Bila query tidak memuat identifier, daftar kosong dan
fusi tetap berjalan dengan dense + sparse.

### 7.3 Weighted Reciprocal Rank Fusion

```text
rrf(d) = Σ_s  w_s / (k + rank_s(d))
```

- `k = RRF_K = 60`;
- `w_dense = 1.0`, `w_sparse = 1.0`, `w_identifier = 1.5`;
- `rank` dimulai dari 1;
- hasil diurutkan berdasarkan skor menurun, lalu `chunk_id` menaik.

Skor mentah dense dan BM25 tidak dibandingkan secara langsung; hanya peringkat
yang dipakai. Ini menghindari normalisasi yang berubah saat model embedding
atau distribusi BM25 berubah. Skor mentah tetap disimpan pada `SearchHit` untuk
audit.

### 7.4 Reranking

Pool rerank diambil dari hasil fusi dengan ukuran
`min(len(ordered), max(top_k×3, TOP_K_RERANK×2))`. Kandidat dikirim sebagai
pasangan `(query, chunk.text[:2000])`.

- **Cross-encoder:** `BAAI/bge-reranker-base`, `max_length=512`, dimuat malas
  pada query pertama. Skor logit diurutkan menurun; seri dipecah berdasarkan
  posisi fusi.
- **Lexical:** `overlap = |token(query) ∩ token(chunk)| / |token(query)|` dan
  bonus `0.5` bila segmen terakhir `chunk_id` muncul di query. Skor dibatasi
  0–1,5.
- **None:** `NoReranker` mengembalikan kandidat dengan skor 0,0; dipakai untuk
  baseline dense-only.

Jika cross-encoder gagal dimuat, `CrossEncoderReranker` menyimpan
`LexicalReranker` sebagai fallback dan mengubah `name` menjadi
`cross-encoder:<model> (fallback lexical)`. `/health` menampilkan nama tersebut,
sehingga sistem tidak mengklaim memakai model neural saat sebenarnya tidak.
Pemuatan model dicoba ulang pada setiap query selama `_model` belum berhasil
diisi; `_fallback` tidak pernah direset, sehingga `name` tetap menandai fallback
meskipun model kemudian berhasil dimuat. Perilaku ini didokumentasikan sebagai
keterbatasan pada SDD §9.2, bukan sebagai jaminan pemulihan status.

### 7.5 Guard, generasi, dan sitasi

Sebelum LLM dipanggil, `RAGGenerator.generate()` menjalankan urutan:

1. `sanitize_question()`: NFKC, hapus zero-width/control, deteksi tujuh pola
   injection. Bila terdeteksi → refusal, `injection_detected=True`, tanpa
   retrieval dan tanpa LLM.
2. `strip_prompt_markup()`: hapus tag palsu `<system>`, `<assistant>`, dan
   sejenisnya sebagai lapisan kedua.
3. `HybridRetriever.search()`.
4. `guard_reason()`: konteks kosong, kode SKU yang diminta tidak ada, nama diri
   di luar korpus, atau overlap tiga chunk teratas <0,20.
5. `unsupported_attribute_reason()`: harga, supplier, nomor PO, stok tersedia,
   garansi, atau kontak yang tidak ada pada dokumen target.
6. Ambang kepercayaan: bila `use_reranker=True` dan skor ternormalisasi
   <`MIN_RERANK_SCORE=0.25` → refusal.
7. LLM: OpenAI atau `OfflineExtractiveLLM`.
8. `TIDAK_DITEMUKAN` dari LLM → refusal.
9. `audit_citations()`: marker yang tidak cocok dengan metadata konteks dibuang;
   bila tidak ada satu pun sitasi valid → refusal.

Kepercayaan dihitung dari skor rerank teratas: sigmoid untuk cross-encoder,
potongan 0–1 untuk lexical. Status: `tinggi` ≥0,60, `sedang` ≥0,35, `rendah`
di bawah 0,35, dan `ditolak` untuk setiap refusal.

### 7.6 Format sitasi

| Tipe | Marker | Contoh |
|---|---|---|
| SKU | `[<kode>]` | `[SKU-ELC-8849-B]` |
| SOP | `[<doc_id> §<bagian>]` | `[SOP-WH-001 §7]` |
| Regulasi | `[<doc_id> Pasal <pasal>]` | `[REG-PJK-2026 Pasal 12 Ayat 3]` |

Marker diturunkan dari `source_doc` dan `section_ref`, bukan dari teks bebas
model. `audit_citations()` memetakan marker ke `SearchHit`; hanya marker yang
ada di peta konteks yang dianggap valid.

### 7.7 Latency terukur

| Tahap | p50 offline | p95 offline | Catatan |
|---|---:|---:|---|
| Dense + BM25 + fusi + rerank lexical | 1,16 ms | 1,42 ms | Benchmark native, top-k 4, 20 pertanyaan |
| Ingesti 81 chunk | 50,1 ms | Tidak diukur terpisah | Manifest terakhir; durasi bervariasi menurut backend |
| Evaluasi 20 pertanyaan | 141,39 ms total | Tidak diukur terpisah | `benchmark_results.json` meta |

Angka ini **tidak** mencakup LLM eksternal. Target p95 produksi ≤2.000 ms
diukur melalui APM; belum ada pengukuran produksi.

---

## 8. Architecture Decision Records

Nomor ADR di bawah ini adalah register arsitektur. Hubungannya dengan register
proyek pada `SDS_PROJECT_PLAN.md` dicantumkan agar tidak ada dua keputusan yang
saling bertentangan.

| ADR arsitektur | Keputusan | ADR proyek terkait |
|---|---|---|
| ADR-01 | Chunking sadar-struktur: satu SKU satu chunk; Markdown per heading/pasal | SDS ADR-01, ADR-02 |
| ADR-02 | Dual index: dense + BM25 dengan tokenizer sadar-kode | SDS ADR-03 |
| ADR-03 | Weighted RRF dengan sumber identifier | SDS ADR-04, ADR-05 |
| ADR-04 | Guardrail deterministik + audit sitasi | SDS ADR-06 |

### ADR-01 — Chunking sadar-struktur, bukan jendela teks tetap

**Status.** Diterima dan diimplementasikan.

**Konteks.** Katalog SKU memiliki tujuh atribut yang saling menjelaskan; SOP dan
regulasi memiliki bagian/pasal dengan angka dan kewajiban yang harus dikutip
tepat. Jendela teks tetap (misalnya 512 token) memotong kode dari spesifikasi
dan memecah pasal di tengah ayat.

**Keputusan.**

1. Satu baris CSV = satu `DocumentChunk` utuh, tanpa pemotongan meskipun
   melebihi `max_chars`; hanya peringatan yang dicatat.
2. Markdown dipecah pada heading level 2/3; setiap chunk membawa
   `[doc_id] section_ref` dan `effective_date`.
3. Teks yang terlalu panjang dipotong pada batas baris dengan overlap 80
   karakter; `section_ref` tidak berubah.

**Alternatif.**

| Alternatif | Kelebihan | Kekurangan | Alasan tidak dipilih |
|---|---|---|---|
| Fixed-size window | Implementasi sederhana, ukuran seragam | Kode/ayat terpotong; metadata hilang | Gagal pada kebutuhan exact SKU dan sitasi pasal |
| Satu dokumen = satu chunk | Konteks maksimal | Terlalu panjang, retrieval tidak fokus, biaya token besar | Mengaburkan bagian yang relevan |
| Chunk per kalimat | Granularitas tinggi | Kehilangan prosedur dan konteks angka | Sitasi tidak stabil |

**Konsekuensi.** Chunk SKU lebih panjang dan dapat melebihi 900 karakter;
`top_k` harus dibatasi agar konteks tidak meledak. Kualitas chunk bergantung
pada konsistensi heading dan format metadata. Sebagai kompensasi, exact match
kode dan sitasi bagian menjadi mungkin; benchmark menunjukkan exact recall@3
100% pada 7 pertanyaan SKU.

### ADR-02 — Dual index dense + BM25, bukan satu retriever

**Status.** Diterima dan diimplementasikan.

**Konteks.** Dense retrieval memahami parafrase tetapi tidak menjamin
kecocokan kode; BM25 sangat presisi pada token diskret tetapi tidak memahami
sinonim. Kedua kegagalan telah diukur pada golden dataset.

**Keputusan.**

1. Dense index menyimpan vektor 1536 dimensi dengan metadata filter.
2. BM25 menyimpan korpus ter-tokenisasi dengan tokenizer yang mempertahankan
   hyphen; kode SKU menjadi satu token.
3. Kedua jalur mengembalikan maksimum 20 kandidat; filter diterapkan pada
   masing-masing jalur sebelum pemotongan.
4. Hasil digabung dengan RRF, bukan dengan penjumlahan skor mentah.

**Alternatif.**

| Alternatif | Kelebihan | Kekurangan | Alasan tidak dipilih |
|---|---|---|---|
| Dense-only | Satu pipeline, sederhana | Gagal pada kode mirip; exact recall 57,1% | Tidak memenuhi KPI exact match |
| BM25-only | Presisi kode tinggi, murah | Gagal pada parafrase dan sinonim | Tidak memenuhi pertanyaan deskriptif |
| Hybrid dengan normalisasi skor | Memanfaatkan magnitudo | Kalibrasi rapuh, berubah saat model berganti | RRF lebih stabil |
| Learned sparse (SPLADE) | Kualitas leksikal lebih baik | Model dan infrastruktur tambahan | Di luar lingkup v1.0.0 |

**Konsekuensi.** Ada dua artefak yang harus dibangun dan disinkronkan; ingest
menjadi lebih lama dan penyimpanan bertambah. Query menjalankan dua pencarian.
Sebagai kompensasi, sistem mendapatkan presisi kode dan recall semantik tanpa
melatih model baru. Benchmark: exact recall 57,1% (dense-only) → 100% (hybrid).

### ADR-03 — Weighted RRF dengan sumber identifier

**Status.** Diterima dan diimplementasikan.

**Konteks.** Skor cosine dan BM25 tidak sebanding. Pada percobaan awal, RRF
dua sumber masih dapat menggeser kode SKU yang persis sama karena chunk lain
muncul di kedua daftar. Kode yang diminta pengguna harus diprioritaskan secara
eksplisit.

**Keputusan.**

1. Gunakan `rrf(d) = Σ w_s/(k+rank_s(d))` dengan `k=60`.
2. Bobot dense 1,0, sparse 1,0, dan identifier 1,5.
3. Sumber identifier hanya aktif bila regex menemukan kode/nomor dokumen
   literal; ia tidak menambah kandidat acak.
4. Tie-break memakai `chunk_id` agar hasil deterministik.

**Alternatif.**

| Alternatif | Kelebihan | Kekurangan | Alasan tidak dipilih |
|---|---|---|---|
| Jumlahkan skor ternormalisasi | Memakai magnitudo | Normalisasi tidak stabil antar model | RRF hanya membutuhkan peringkat |
| RRF dua sumber | Lebih sederhana | Exact code dapat tergusur | Gagal pada kasus yang diuji |
| Boost manual setelah fusi | Mudah dipahami | Tidak terintegrasi dengan peringkat | Kurang dapat diaudit |
| Cross-encoder langsung pada semua kandidat | Kualitas potensial tinggi | Mahal, latency naik | Reranker hanya pada pool terbatas |

**Konsekuensi.** Bobot perlu disesuaikan bila korpus/domain berubah; query tanpa
identifier tidak terpengaruh. Pengguna dapat melihat kontribusi tiap sumber
melalui empat skor dan `RetrievalTrace`. Benchmark menunjukkan exact recall@3
100% dan context recall 100% pada konfigurasi hybrid.

### ADR-04 — Guardrail deterministik dan audit sitasi

**Status.** Diterima dan diimplementasikan.

**Konteks.** Meminta LLM menolak bila tidak tahu tidak dapat diandalkan; model
tetap dapat menghasilkan jawaban meyakinkan tanpa bukti. Sitasi yang dikarang
lebih berbahaya daripada penolakan karena sulit dideteksi pengguna.

**Keputusan.**

1. Sanitasi dan deteksi injection sebelum retrieval.
2. Guard konteks deterministik sebelum LLM: kode SKU, nama diri, overlap,
   atribut yang tidak ada di korpus, dan ambang kepercayaan.
3. Prompt mewajibkan sitasi dan melarang pengetahuan luar.
4. Setelah generasi, marker divalidasi terhadap metadata konteks; marker
   invalid dibuang; tanpa sitasi valid, jawaban diganti penolakan.
5. Penolakan selalu menyertakan alasan yang dapat dibaca pengguna.

**Alternatif.**

| Alternatif | Kelebihan | Kekurangan | Alasan tidak dipilih |
|---|---|---|---|
| Percaya pada prompt saja | Implementasi cepat | Tidak deterministik; LLM tetap dipanggil | Tidak dapat diuji sebagai jaminan |
| Validasi sitasi saja | Menangkap marker palsu | LLM sudah dipanggil; biaya dan risiko tetap | Guard awal lebih murah |
| Human review setiap jawaban | Akurasi tinggi | Tidak skalabel | Tidak cocok untuk pertanyaan berulang |
| Fine-tuning untuk menolak | Bisa lebih halus | Data dan biaya besar; regresi sulit diuji | Guard deterministik cukup untuk pilot |

**Konsekuensi.** Sebagian pertanyaan sah dapat ditolak bila overlap di bawah
0,20; ini risiko yang dipantau melalui `refusal_accuracy` dan sampling UAT.
Pola injection perlu diperbarui saat muncul variasi baru. Sebagai kompensasi,
setiap jawaban non-penolakan memiliki sitasi yang dapat diverifikasi dan LLM
tidak dipanggil pada kasus yang jelas di luar korpus.

---

## 9. Cross-Cutting Concerns

### 9.1 Konfigurasi dan pemilihan backend

`Settings` adalah satu sumber kebenaran. Mode diturunkan dari kredensial, bukan
flag terpisah:

| Kondisi | Embedding | Dense | Reranker | LLM |
|---|---|---|---|---|
| Tanpa key | `local-hashing-1536d` | `local-numpy` | `lexical` bila diatur; default cross-encoder | `offline-extractive` |
| `OPENAI_API_KEY` | `openai:text-embedding-3-small` | `local-numpy` | cross-encoder | `openai:gpt-4.1-mini` |
| OpenAI + Pinecone | OpenAI | `pinecone:<index>/<namespace>` | cross-encoder | OpenAI |
| Pinecone tanpa OpenAI | Ditolak saat validasi | Tidak berlaku | Tidak berlaku | Tidak berlaku |

Validasi juga menolak ambang kepercayaan yang tidak monoton, bobot RRF negatif,
dan `rrf_k`/`top_k` di bawah 1. Field rahasia memakai `repr=False`.

### 9.2 Keamanan

1. Tidak ada autentikasi aplikasi pada v1.0.0; API harus di jaringan internal
   atau di belakang gateway.
2. CORS `*` untuk environment non-produksi; `https://erp.internal` untuk
   produksi.
3. Input dibungkus `<QUESTION>` dan dokumen `<DOCUMENT>`; instruksi di dalam
   dokumen diperlakukan sebagai data.
4. Audit log memuat pertanyaan maksimum 160 karakter, bukan jawaban lengkap
   atau kredensial.
5. Tidak ada penulisan ke ERP.

### 9.3 Observability

| Sinyal | Lokasi | Isi |
|---|---|---|
| Request log | stdout logger `src.api.main` | method, path, status, durasi, request ID |
| Header | setiap respons | `X-Request-ID`, `X-Process-Time-ms` |
| Audit | `logs/audit.jsonl` + logger `erp.audit` | ingest/query/evaluate/request invalid/error |
| Trace retrieval | `AuditQueryResponse.trace` | jumlah kandidat, waktu per tahap, bobot |
| Health | `GET /api/v1/health` | status, versi, backend, jumlah chunk, uptime |
| Manifest | `data/index_manifest.json` | jumlah chunk, dimensi, backend, checksum, durasi |

Tidak ada metrik Prometheus, tracing terdistribusi, atau dashboard pada
v1.0.0. Log JSON Lines dapat diarahkan ke Loki/ELK tanpa parser khusus.

### 9.4 Mode kegagalan

| Kegagalan | Perilaku aktual | Degradasi | Bukti |
|---|---|---|---|
| Pinecone gagal saat startup | `PineconeDenseIndex` melempar exception; lifespan gagal | Tidak ada failover runtime; operator harus memperbaiki kredensial atau menghapus key untuk mode lokal | Kode `PineconeDenseIndex.__init__` |
| Pinecone gagal saat query | Exception merambat ke FastAPI | HTTP 500 dengan envelope; tidak ada fallback otomatis | `search()` tidak menangkap exception |
| Cross-encoder gagal dimuat | Muat model gagal; panggilan itu memakai lexical; muat dicoba lagi pada query berikutnya | Hasil tetap keluar; `/health` menandai fallback selama `_fallback` tersimpan | Tes dan kode reranker |
| OpenAI embedding gagal | Tiga percobaan, lalu `RuntimeError` | Ingest/query gagal; tidak ada fallback diam-diam | `OpenAIEmbedder._encode` |
| OpenAI LLM gagal saat inisialisasi | `get_llm()` menangkap dan memakai ekstraktif | Jawaban ekstraktif, kualitas generatif turun | `get_llm` |
| OpenAI LLM gagal saat request | Exception merambat | HTTP 500; tidak ada retry | `OpenAILLM.answer` |
| BM25 hilang/versi salah | `FileNotFoundError`/`ValueError` | Startup gagal; rebuild diperlukan | `BM25Index.load` |
| Audit log tidak dapat ditulis | Warning, request tetap selesai | Tidak ada kegagalan layanan | `write_audit` |

### 9.5 Deployment dan rollback

Rilis harus membawa pasangan **kode + artefak index** yang cocok. Rollback
tidak boleh mencampur index baru dengan kode lama bila skema chunk atau model
embedding berubah. Langkah operasional:

1. Simpan checksum dataset dan `index_manifest.json` bersama image.
2. Deploy image dengan tag versi.
3. Jalankan health check dan sampling pertanyaan.
4. Bila gagal, kembalikan image dan index ke pasangan sebelumnya; rebuild index
   dengan model embedding yang sesuai bila diperlukan.

Docker Compose saat ini belum diverifikasi karena Docker tidak terpasang pada
VM pengembangan; volume index dan hasil benchmark juga belum selaras dengan
path aplikasi.

---

## 10. Batasan, Risiko, dan Gerbang Verifikasi

| ID | Batasan/risiko | Dampak | Mitigasi | Status |
|---|---|---|---|---|
| A-01 | Pinecone dan OpenAI belum diuji live | Kualitas/parameter produksi belum terbukti | Uji staging dengan kredensial; benchmark ulang | Gerbang pilot |
| A-02 | Cross-encoder belum dimuat nyata di VM | Rerank neural belum diukur | Jalankan di image dengan torch; bandingkan lexical vs neural | Gerbang pilot |
| A-03 | RAGAS LLM judge belum dijalankan | Validasi eksternal metrik tertunda | `--engine ragas` dengan key | Gerbang pilot |
| A-04 | Docker Compose belum dieksekusi | Deployment belum terbukti | Perbaiki volume, jalankan `docker compose up` di host ber-Docker | Gerbang rilis |
| A-05 | `/eval/latest` membaca `eval/results/benchmark.json` | Endpoint 404 pada layout benchmark saat ini | Samakan path atau tambahkan adapter | Perbaikan sebelum rilis |
| A-06 | UI membaca `eval/results/benchmark.json` dan skema `configs` lama | Panel benchmark tidak menampilkan hasil baru | Perbarui loader ke `eval/benchmark_results.json` dan `modes` | Perbaikan sebelum rilis |
| A-07 | Tidak ada autentikasi/RBAC | Akses internal belum dibatasi per peran | Gateway/jaringan internal; RBAC di roadmap | Diterima untuk pilot |
| A-08 | Rebuild tidak atomik | Artefak parsial bila proses gagal | Rebuild ulang dan verifikasi manifest; pertimbangkan staging directory | Diterima dengan prosedur operator |
| A-09 | Satu proses memegang BM25 di memori | Skala horizontal terbatas | Korpus pilot kecil; OpenSearch untuk korpus besar | Dipantau |

---

## 11. Ketertelusuran ke Kebutuhan

| Kebutuhan | Keputusan arsitektur | Komponen | Bukti |
|---|---|---|---|
| FR-01, FR-02 | ADR-01 | `parse_sku_catalog`, `parse_markdown` | 81 chunk, 40/27/14 |
| FR-03 | ADR-02 | `build_index`, `BM25Index`, `LocalDenseIndex`, `PineconeDenseIndex` | Manifest dan tes indexer |
| FR-04 | ADR-02, ADR-03 | `HybridRetriever`, `reciprocal_rank_fusion`, `identifier_ranking` | Benchmark exact recall 100% |
| FR-05 | ADR-02 | `MetadataFilter.matches`, `_pinecone_filter` | Tes filter |
| FR-06 | ADR-02 | `CrossEncoderReranker`, `LexicalReranker` | Tes reranker dan health |
| FR-07, FR-08 | ADR-04 | `RAGGenerator`, `guard_reason`, `audit_citations` | Tes guardrail, benchmark |
| FR-09 | ADR-04 | `sanitize_question`, `INJECTION_PATTERNS` | Tes injection |
| FR-10 | Desain API | `routes.py`, `main.py`, `audit.py` | Tes integrasi, audit log |
| FR-11 | Desain UI | `ui/app.py` | Smoke test dan inspeksi |
| FR-12 | ADR-02, ADR-03 | `eval/run_ragas_benchmark.py`, `evaluator.py` | `benchmark_results.json` |
| NFR-01 | Kandidat terbatas + reranker pool | `HybridRetriever.search` | p95 1,42 ms offline |
| NFR-03 | Env-only + `repr=False` | `Settings` | Review kode |
| NFR-04 | Audit JSON Lines + request ID | `audit.py`, middleware | Tes integrasi |
| NFR-05 | Guard + sanitasi | `rag_generator.py` | Tes injection/refusal |
| NFR-06 | Empat adapter + fallback | `get_embedder`, `get_reranker`, `get_llm` | Tes offline |
| NFR-08 | Dockerfile + health | `Dockerfile`, `main.py` | Runtime Docker belum diuji |
