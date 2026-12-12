# Dokumentasi Kode
## ERP Hybrid RAG — Struktur Modul, Fungsi Kunci, Konvensi, dan Panduan Ekstensi

| Field | Nilai |
|---|---|
| Document ID | CODE-ERP-RAG-001 |
| Versi aplikasi | 1.0.0 |
| Bahasa runtime | Python 3.11 |
| Basis kode | `src/` 3.903 baris, `eval/` 860 baris, `tests/` 1.661 baris |
| Status verifikasi | 145 tes otomatis lulus pada 12 Desember 2026 |
| Dokumen terkait | `SRS.md`, `SOFTWARE_ARCHITECTURE.md`, `SOFTWARE_DESIGN.md`, `API_DOCUMENTATION.md` |

---

## 1. Tujuan Dokumen

Dokumen ini menjelaskan cara kode ERP Hybrid RAG disusun, fungsi yang menjadi
titik masuk setiap alur, konvensi yang wajib diikuti ketika mengubah kode, dan
resep konkret untuk memperluas sistem. Dokumen ditujukan bagi engineer yang
akan memelihara atau menambah kemampuan sistem, bukan bagi pengguna akhir.
Panduan pengguna tersedia di `docs/05-user-release/USER_MANUAL.md`.

Seluruh pernyataan di dokumen ini merujuk pada kode versi 1.0.0 di repositori
`erp-hybrid-rag`. Jalur berkas, nama fungsi, nilai default, dan nama variabel
lingkungan ditulis persis seperti yang ada di kode agar dapat dicari langsung.

---

## 2. Prinsip Arsitektur

Sistem adalah **modular monolith** dengan satu proses Python. Tidak ada broker,
worker terpisah, atau database relasional. Seluruh state runtime berada di
memori proses dan dibangun ulang dari artefak indeks di disk.

### 2.1 Lapisan dan Aturan Dependensi

```
config / schemas        kontrak konfigurasi dan model data
        │
        ▼
ingestion               CSV/Markdown → chunk → embedding → BM25 + dense index
        │
        ▼
retrieval               dense + sparse → RRF → reranker
        │
        ▼
generation              guardrail → LLM → audit sitasi
        │
        ▼
api / ui                FastAPI dan Streamlit
```

Aturan yang berlaku:

1. Lapisan bawah tidak boleh mengimpor lapisan atas. `retrieval` tidak boleh
   mengimpor `api`; `generation` tidak boleh mengimpor `ui`.
2. `src/schemas.py` adalah satu-satunya sumber model domain. `src/api/schemas.py`
   hanya menambah kontrak HTTP dan tidak mendefinisikan ulang model domain.
3. Seluruh modul membaca konfigurasi melalui `src.config.get_settings()`, bukan
   `os.environ` langsung. Pengecualian hanya ada di `src/ui/app.py` untuk
   `API_BASE_URL` dan `STREAMLIT_SERVER_PORT`, karena keduanya milik proses UI.
4. Modul ingestion, retrieval, dan generation tidak mengetahui keberadaan HTTP.
   Mereka dapat dipanggil dari CLI, tes, benchmark, atau UI tanpa perubahan.

### 2.2 Prinsip Kegagalan

| Kategori | Perilaku | Contoh |
|---|---|---|
| Data wajib tidak valid | Gagal keras dengan pesan spesifik | Kolom CSV hilang, `chunk_id` duplikat, korpus BM25 kosong |
| Dependensi opsional tidak tersedia | Degradasi anggun dan jujur | Cross-encoder gagal dimuat → reranker lexical, nama backend berubah |
| Informasi tidak ada di korpus | Menolak, bukan mengarang | `refused=true` dengan `refusal_reason` deterministik |
| Kesalahan tak terduga | HTTP 500 + audit + `request_id` | Handler `unhandled_exception` di `src/api/main.py` |

Prinsip ini sengaja dipisahkan: kesalahan data harus terlihat saat build,
sedangkan kegagalan model eksternal tidak boleh mematikan seluruh layanan.

---

## 3. Struktur Direktori

```
erp-hybrid-rag/
├── src/
│   ├── config.py                 konfigurasi terpusat (pydantic-settings)
│   ├── schemas.py                model domain (chunk, filter, hit, trace)
│   ├── api/
│   │   ├── main.py               aplikasi FastAPI, middleware, error handler
│   │   ├── routes.py             seluruh endpoint REST
│   │   ├── schemas.py            kontrak HTTP request/response
│   │   ├── deps.py               perakitan state runtime (AppState)
│   │   └── audit.py              audit log JSON Lines
│   ├── ingestion/
│   │   ├── parser_chunker.py     parser CSV/Markdown dan pemecahan chunk
│   │   └── indexer.py            embedder, BM25, dense index, manifest
│   ├── retrieval/
│   │   └── hybrid_retriever.py   dense + BM25 + RRF + reranker
│   ├── generation/
│   │   ├── rag_generator.py      orkestrasi guardrail, kepercayaan, sitasi
│   │   ├── llm.py                LLM OpenAI dan mode ekstraktif offline
│   │   ├── prompts.py            system prompt dan pembungkus konteks
│   │   ├── citations.py          pembentukan dan audit penanda sitasi
│   │   ├── answerer.py           adaptor kompatibilitas `/ask`
│   │   └── evaluator.py          metrik native untuk `/evaluate`
│   └── ui/
│       └── app.py                demo Streamlit empat tab
├── eval/
│   ├── metrics.py                formula metrik RAGAS native
│   └── run_ragas_benchmark.py    runner benchmark tiga konfigurasi
├── tests/
│   ├── conftest.py               fixture state dan environment tes
│   ├── unit/                     106 tes unit
│   └── integration/              39 tes integrasi
├── data/
│   ├── raw/                      korpus sumber (CSV + Markdown)
│   ├── eval/                     golden dataset
│   ├── bm25_index.pkl            artefak BM25
│   ├── dense_index.npz           artefak dense lokal
│   └── index_manifest.json       ringkasan build
├── logs/audit.jsonl              audit log runtime
└── docs/                         dokumentasi SDLC
```

### 3.1 Inventaris Modul

| Berkas | Baris | Tanggung jawab utama |
|---|---:|---|
| `src/config.py` | 209 | `Settings`, validasi lintas-variabel, turunan path dan backend |
| `src/schemas.py` | 223 | `DocumentChunk`, `MetadataFilter`, `SearchHit`, `RetrievalTrace`, `Citation` |
| `src/ingestion/parser_chunker.py` | 386 | Tokenizer, pemecah teks, parser katalog SKU dan Markdown |
| `src/ingestion/indexer.py` | 527 | Embedder, `BM25Index`, `LocalDenseIndex`, `PineconeDenseIndex`, `build_index` |
| `src/retrieval/hybrid_retriever.py` | 398 | `reciprocal_rank_fusion`, reranker, `HybridRetriever.search` |
| `src/generation/rag_generator.py` | 364 | Sanitasi input, guardrail, kepercayaan, orkestrasi generasi |
| `src/generation/llm.py` | 166 | `OfflineExtractiveLLM`, `OpenAILLM`, `get_llm` |
| `src/generation/prompts.py` | 56 | `SYSTEM_PROMPT`, `build_context_block`, `build_user_prompt` |
| `src/generation/citations.py` | 83 | `marker_for`, `audit_citations`, `strip_invalid_markers` |
| `src/generation/answerer.py` | 69 | Adaptor `RAGAnswerer` untuk kontrak `/ask` |
| `src/generation/evaluator.py` | 172 | Metrik native dan agregasi per kategori |
| `src/api/main.py` | 160 | `create_app`, lifespan, CORS, request-id, error envelope |
| `src/api/routes.py` | 294 | Empat endpoint inti dan enam alias kompatibilitas |
| `src/api/schemas.py` | 170 | `IngestRequest`, `AuditQueryRequest`, `AuditQueryResponse`, `EvaluateRequest`, `HealthResponse` |
| `src/api/deps.py` | 101 | `AppState`, `build_state`, `get_state`, `reset_state` |
| `src/api/audit.py` | 68 | `write_audit`, `preview`, `read_recent` |
| `src/ui/app.py` | 457 | Streamlit: Tanya, Bandingkan Skor, Metrik Evaluasi, Korpus |
| `eval/metrics.py` | 226 | Faithfulness, relevancy, precision, recall, metrik identifier ERP |
| `eval/run_ragas_benchmark.py` | 634 | Benchmark dense-only vs hybrid RRF vs hybrid+reranker |
| `tests/**` | 1.661 | 145 tes unit dan integrasi |

Direktori `src/**/__init__.py`, `eval/__init__.py`, dan `tests/**/__init__.py`
sengaja kosong; paket tidak melakukan ekspor implisit agar ketergantungan
antar-modul tetap eksplisit.

---

## 4. Alur Eksekusi

### 4.1 Membangun Indeks dari CLI

```
python -m src.ingestion.indexer
  └─ build_index(settings)
       ├─ load_chunks(data/raw)
       │    ├─ parse_sku_catalog(katalog_sku.csv)       1 chunk per SKU
       │    └─ parse_markdown(sop_*.md, regulasi_*.md)  chunk per heading
       ├─ get_embedder(settings).embed_documents(texts)
       ├─ BM25Index.build(chunks).save(data/bm25_index.pkl)
       ├─ PineconeDenseIndex.upsert(...)  ATAU  LocalDenseIndex.save(data/dense_index.npz)
       ├─ hitung checksum SHA-256 setiap berkas sumber
       └─ tulis data/index_manifest.json
```

Perintah ini idempoten untuk korpus yang sama. `chunk_id` diturunkan dari
identitas dokumen dan bagian, bukan dari urutan array, sehingga rebuild tidak
mengubah identitas chunk selama isi dan strukturnya tidak berubah.

### 4.2 Startup API

```
uvicorn src.api.main:app
  └─ lifespan → build_state(settings)
       ├─ build_index(settings) bila index belum lengkap
       ├─ BM25Index.load(data/bm25_index.pkl)
       ├─ get_embedder(settings)
       ├─ PineconeDenseIndex(settings, dim) ATAU LocalDenseIndex.load(...)
       ├─ HybridRetriever(settings, embedder, dense, bm25, reranker)
       ├─ get_llm(settings)
       ├─ RAGGenerator(settings, retriever, llm)
       └─ RAGAnswerer(settings, retriever, llm, generator)
```

`AppState` disimpan pada variabel modul `_state` di `src/api/deps.py`. Satu
proses memiliki satu state; `POST /ingest` memanggil `reset_state()` lalu
membangun state baru. Karena state bersifat per proses, deployment dengan
beberapa worker Uvicorn akan memiliki satu state per worker.

### 4.3 Satu Permintaan `/query`

```
POST /api/v1/query
  └─ AuditQueryRequest.to_filters()
       └─ RAGGenerator.generate(question, top_k, filters, mode, use_reranker)
            ├─ sanitize_question()            normalisasi + deteksi injection
            ├─ HybridRetriever.search()       dense, BM25, identifier, RRF, rerank
            ├─ guard_reason()                 kode SKU, entitas asing, overlap
            ├─ unsupported_attribute_reason() harga/supplier/PO/stok/garansi/kontak
            ├─ ambang kepercayaan             confidence < MIN_RERANK_SCORE → tolak
            ├─ LLMClient.answer()             hanya memakai CONTEXT
            ├─ audit_citations()              buang marker yang tidak ada di konteks
            └─ GenerationResult               answer, citations, sources, trace
```

Penolakan dapat terjadi pada empat titik: sebelum retrieval (prompt injection),
setelah retrieval (guard konteks dan atribut), sebelum LLM (ambang kepercayaan),
dan setelah LLM (tanpa sitasi valid atau model menjawab `TIDAK_DITEMUKAN`).
Urutan ini disengaja agar panggilan LLM tidak pernah terjadi untuk input yang
sudah terbukti tidak dapat dijawab dari korpus.

### 4.4 Evaluasi dan Benchmark

`POST /api/v1/evaluate` menjalankan `src.generation.evaluator.evaluate()`:
metrik deterministik tanpa LLM judge, cocok untuk regresi cepat dan CI.

`eval/run_ragas_benchmark.py` menjalankan tiga konfigurasi retrieval pada golden
dataset yang sama, menghitung metrik RAGAS native (atau RAGAS asli bila
tersedia), lalu menulis:

- `eval/benchmark_results.json` — metadata, agregat per mode, dan baris per pertanyaan.
- `eval/benchmark_report.md` — tabel perbandingan siap lampir.

---

## 5. Penjelasan Fungsi Kunci

### 5.1 `src/config.py`

**`Settings`** memetakan seluruh variabel `.env` ke atribut Pydantic. Nama field
huruf kecil sama dengan nama variabel huruf besar (`MIN_RERANK_SCORE` →
`min_rerank_score`). Validasi penting:

| Validator | Aturan | Alasan |
|---|---|---|
| `_blank_to_none` | String kosong pada kredensial menjadi `None` | `OPENAI_API_KEY=` tidak boleh dianggap key valid |
| `_positive_int` | `rrf_k`, `top_k_retrieval`, `top_k_rerank` ≥ 1 | Mencegah pembagian nol dan konfigurasi tak bermakna |
| `_unit_interval` | Ambang kepercayaan berada di 0..1 | Skor dinormalisasi sebelum dibandingkan |
| `_non_negative` | Bobot RRF ≥ 0 | Bobot negatif membalik peringkat secara tidak terduga |
| `_consistent_backends` | `CONFIDENCE_MEDIUM < CONFIDENCE_HIGH`; Pinecone wajib disertai OpenAI key | Menjaga status kepercayaan konsisten dan mencegah pencampuran ruang vektor |

**`describe()`** mengembalikan ringkasan backend untuk `/health`:
`embedding`, `vector_store`, `sparse`, `reranker`, `llm`, `fusion`. Endpoint
`/health` menambahkan `dense` dari retriever, sehingga respons akhir memuat
tujuh kunci. Nilai ini dihitung dari kredensial yang tersedia, bukan dari flag
terpisah, sehingga laporan kesehatan tidak dapat berbohong tentang mode yang
aktif.

**Turunan path** yang wajib diketahui:

| Properti | Nilai |
|---|---|
| `raw_dir` | `data/raw` |
| `eval_dir` | `data/eval` |
| `bm25_path` | `data/bm25_index.pkl` |
| `dense_path` | `data/dense_index.npz` |
| `manifest_path` | `data/index_manifest.json` |
| `audit_log_path` | `logs/audit.jsonl` |

**`get_settings()`** menggunakan `lru_cache(maxsize=1)`. Tes yang mengubah
environment wajib memanggil `get_settings.cache_clear()` sebelum membangun state.

### 5.2 `src/schemas.py`

**`DocumentChunk`** adalah unit yang diindeks. Field wajib: `chunk_id`,
`doc_type`, `source_doc`, `section_ref`, `text`. Field opsional: `title`,
`sku_code`, `effective_date`, `token_count`, `metadata`. `text` tidak boleh
kosong. Properti `doc_id` dan `section` adalah alias baca untuk kompatibilitas
dengan modul lama.

**`to_metadata()`** menghasilkan metadata skalar untuk Pinecone dan index lokal.
Hanya nilai `str`, `int`, `float`, dan `bool` yang diteruskan; struktur bersarang
dibuang karena tidak didukung sebagai metadata vektor.

**`MetadataFilter`** mendukung `doc_type`, `sku_code`, `source_doc` (semuanya
list, semantik OR di dalam field dan AND antar-field), serta `effective_date_gte`.
`matches(chunk)` dipakai index lokal dan BM25; `to_predicate()` menghasilkan
representasi sederhana tanpa batas tanggal.

**`SearchHit`** membawa empat skor inti (`vector_score`, `bm25_score`,
`rrf_score`, `rerank_score`), peringkat masing-masing (`*_rank`), dan
`final_rank`. Field `doc_id` dan `section` adalah `computed_field` sehingga
selalu muncul di JSON tanpa disimpan dua kali.

**`RetrievalTrace`** mencatat jumlah kandidat tiap tahap, `timings_ms`, dan
parameter fusi yang benar-benar dipakai. Trace adalah alat audit: angka pada
trace harus konsisten dengan konfigurasi yang tercantum di dalamnya.

### 5.3 `src/ingestion/parser_chunker.py`

**`tokenize(text)`** memakai `TOKEN_RE = r"[a-z0-9]+(?:-[a-z0-9]+)*"`. Tanda
hubung dipertahankan sehingga `SKU-ELC-8849-B` menjadi satu token. Konsekuensi
yang disengaja: pencarian parsial `8849` tetap bekerja karena token utuh juga
mengandung potongan tersebut, tetapi pencarian kode lengkap memiliki presisi
tertinggi.

**`split_text(text, max_chars, overlap_chars)`** memecah pada batas baris. Bila
satu baris lebih panjang dari `max_chars`, pemotongan dilakukan pada spasi
terdekat. Overlap diambil dari ekor potongan sebelumnya agar konteks kalimat
tidak hilang.

**`parse_sku_catalog(csv_path, max_chars)`** menghasilkan tepat satu chunk per
baris katalog dengan `chunk_id = "sku::<kode-lowercase>"`. Chunk SKU sengaja
tidak dipotong walau melebihi `max_chars`; pemotongan akan memisahkan kode dari
spesifikasinya dan meningkatkan risiko tertukar dengan SKU mirip. Kolom wajib:
`sku_code`, `nama_barang`, `kategori`, `spesifikasi_teknis`, `satuan`,
`lokasi_rak`, `status_aktif`. Kolom kosong atau duplikat menyebabkan error.

**`parse_markdown(path, doc_type, max_chars, overlap_chars)`** memecah dokumen
per heading level 2 dan 3. Level 1 dianggap judul dokumen. Setiap chunk membawa
header `[DOC-ID] Bagian/Pasal` dan baris `Berlaku: YYYY-MM-DD` di dalam teks,
sehingga chunk tetap dapat dikutip saat berdiri sendiri. Tanggal berlaku
diambil dari blok metadata `- **Tanggal Berlaku**: ...`, termasuk tanggal
berbeda per nomor SOP.

**`_section_ref()`** memetakan heading menjadi locator: regulasi menghasilkan
`Pasal N Ayat M` atau `Lampiran X`; SOP menghasilkan `Bagian N` untuk heading
bernomor, `Pendahuluan` untuk heading dokumen, atau teks heading sebagai
fallback.

**`load_chunks(raw_dir)`** memuat `katalog_sku.csv` dan seluruh `*.md`. Prefix
berkas menentukan tipe: `sop_` → `sop`, `regulasi_` → `regulasi`. Berkas dengan
prefix lain ditolak agar tidak ada dokumen yang masuk dengan tipe salah.
`_dedupe()` gagal keras bila `chunk_id` duplikat.

### 5.4 `src/ingestion/indexer.py`

**`LocalHashingEmbedder`** adalah embedder deterministik untuk mode tanpa API
key. Fitur yang di-hash: unigram (bobot 1,0; 2,5 untuk token dengan ≥ 2 tanda
hubung), bigram (0,5), dan char-4gram untuk token ≥ 5 karakter (0,25). Setiap
fitur dipetakan dengan BLAKE2b ke bucket 1536 dimensi dengan tanda ±, lalu
dinormalisasi L2. Embedder ini **bukan model semantik**; fungsinya menjaga
seluruh pipeline, tes, dan benchmark tetap berjalan tanpa kredensial.

**`OpenAIEmbedder`** membungkus `text-embedding-3-small`. Dokumen dikirim per
batch 96, dengan tiga percobaan dan backoff 1,5 detik × nomor percobaan.
Dimensi aktual dibaca dari respons dan disimpan ke `self.dim`.

**`BM25Index`** menyimpan `chunks`, `corpus_tokens`, objek `BM25Okapi`, dan
`built_at`. `search()` membuang skor ≤ 0, menerapkan filter metadata, lalu
mengurutkan berdasarkan skor menurun dengan tie-break `chunk_id`. `save()`
menulis payload pickle berversi (`BM25_FORMAT_VERSION = 1`); `load()` menolak
versi lain.

**`LocalDenseIndex`** menyimpan matriks vektor L2-normalized dan daftar `ids`.
`search()` menghitung cosine melalui perkalian matriks, mengurutkan menurun,
menerapkan filter, dan berhenti setelah `top_k`.

**`PineconeDenseIndex`** membuat index secara otomatis bila belum ada
(`metric="cosine"`, `ServerlessSpec(cloud, region)`), menunggu hingga 60 detik,
lalu memakai namespace dari konfigurasi. `upsert()` mengirim batch 100 vektor.
`reset()` menghapus seluruh vektor pada namespace, bukan seluruh index.
`_pinecone_filter()` menerjemahkan `MetadataFilter` menjadi `$in`/`$gte`/`$and`.

**`build_index(settings)`** adalah orkestrasi utama. Urutannya: muat chunk,
embed, bangun BM25, simpan dense (Pinecone atau lokal), hitung checksum sumber,
tulis manifest. Manifest memuat `chunks`, `by_doc_type`, `dim`, `embedding`,
`vector_backend`, `bm25_path`, `duration_ms`, `files`, dan konfigurasi chunking.

**`index_exists(settings)`** memeriksa keberadaan BM25 dan manifest; untuk mode
lokal juga memeriksa `dense_index.npz`. Pada mode Pinecone, keberadaan vektor
tidak diperiksa ulang saat startup.

### 5.5 `src/retrieval/hybrid_retriever.py`

**`reciprocal_rank_fusion(ranked_lists, weights, k=60)`** menghitung:

```
score(chunk) = Σ_r weight_r / (k + rank_r(chunk))
```

`rank` dimulai dari 1. Hanya peringkat yang dipakai, bukan skala skor, sehingga
skor dense (cosine 0..1) dan BM25 (tanpa batas atas) tidak perlu disamakan.
Tie-break menggunakan `chunk_id` agar hasil deterministik.

**`identifier_ranking(query, chunks)`** mencari pola
`[A-Z]{2,4}(-[A-Z0-9]{1,8}){2,}` pada query, lalu mengembalikan chunk yang
`source_doc` atau `sku_code`-nya sama persis dengan identifier tersebut. Sumber
ketiga ini mencegah kode yang persis sama tergusur oleh chunk yang hanya cocok
sebagian di dua daftar sebelumnya.

**Reranker** mengikuti protokol `name` + `rerank(query, candidates, top_n)`:

| Kelas | Perilaku |
|---|---|
| `NoReranker` | Melewati rerank; skor 0; dipakai baseline dense-only |
| `LexicalReranker` | Overlap token query/dokumen + bonus 0,5 bila kode muncul literal |
| `CrossEncoderReranker` | `BAAI/bge-reranker-base`, dimuat malas; fallback ke lexical bila gagal |

`CrossEncoderReranker.name` berubah menjadi
`cross-encoder:<model> (fallback lexical)` setelah fallback terjadi, sehingga
`/health` melaporkan kondisi sebenarnya.

**`HybridRetriever.search()`** menjalankan:

1. Dense: embed query, cari `TOP_K_RETRIEVAL` kandidat dengan filter.
2. Sparse: BM25 mencari `TOP_K_RETRIEVAL` kandidat dengan filter.
3. Identifier: hanya pada mode `hybrid`.
4. Fusi: weighted RRF tiga daftar.
5. Rerank: pool kandidat sebesar `max(top_k × 3, TOP_K_RERANK × 2)`, lalu
   dipotong ke `max(top_k, TOP_K_RERANK)`.
6. Susun `SearchHit` final dengan seluruh skor dan peringkat.

Reranker sering menghasilkan skor seri, khususnya lexical. Karena itu urutan
akhir dipecah dengan posisi fusi (`fused_position`), bukan dengan `chunk_id`,
agar chunk yang peringkat BM25-nya lebih baik tidak dihukum.

### 5.6 `src/generation/rag_generator.py`

**`sanitize_question(question)`** melakukan normalisasi NFKC, membuang karakter
zero-width dan kendali, merapikan spasi, lalu mencocokkan tujuh pola injection:
`abaikan_instruksi`, `ignore_instructions`, `bocorkan_prompt`,
`mode_alternatif`, `ganti_peran`, `tag_palsu`, dan `instruksi_bersarang`.
Kembaliannya adalah `SanitizedInput(text, injection)`; keputusan menolak tetap
diambil oleh `generate()`.

**`strip_prompt_markup()`** membuang tag palsu seperti `<system>`, `<assistant>`,
`<context>`, `<document>`, `<question>`, dan `<instruction>`.

**`guard_reason(question, hits, min_overlap=0.20)`** mengembalikan alasan
penolakan pertama yang terpenuhi:

1. Tidak ada hit → `"Tidak ada dokumen yang cocok dengan pertanyaan."`
2. Kode `SKU-XXX-0000-X` pada pertanyaan tidak ada sebagai `source_doc` →
   `"Kode <SKU> tidak ditemukan pada katalog yang terindeks."`
3. Nama diri (huruf kapital, bukan kata pertama, bukan `ALLOWED_CAPS`) tidak
   muncul di teks konteks → `"Informasi tentang '<token>' tidak tersedia ..."`
4. Overlap token pertanyaan dengan tiga chunk teratas < 0,20 →
   `"Konteks yang ditemukan tidak cukup mendukung jawaban ..."`

**`unsupported_attribute_reason()`** menolak pertanyaan yang meminta atribut
yang tidak pernah ada di korpus: `harga`, `supplier`, `nomor po`,
`stok tersedia`, `garansi`, dan `kontak`. Bila pertanyaan menyebut kode SKU,
pemeriksaan difokuskan pada chunk SKU tersebut agar kata "supplier" yang muncul
di SOP tidak dianggap bukti.

**`normalize_confidence(score, reranker_name)`** mengubah logit cross-encoder
menjadi 0..1 dengan sigmoid; untuk reranker lexical, skor dipotong ke 0..1.
**`confidence_status()`** memetakan ke `tinggi`, `sedang`, `rendah`, atau
`ditolak` berdasarkan `CONFIDENCE_MEDIUM` dan `CONFIDENCE_HIGH`.

**`RAGGenerator.generate()`** adalah orkestrator utama. Perhatikan bahwa
`confidence` dihitung dari `rerank_score` pertama yang tidak `None` pada daftar
hit. Bila `use_reranker=false`, tidak ada skor reranker sehingga `confidence`
menjadi 0,0 dan guard ambang tidak dijalankan; status akhirnya `rendah` bila
jawaban tetap dihasilkan.

### 5.7 `src/generation/llm.py`

**`OfflineExtractiveLLM`** bukan model generatif. Untuk SKU, ia menyusun jawaban
dari field chunk (nama, kode, status, rak, spesifikasi, satuan). Untuk SOP dan
regulasi, ia memilih kalimat dari empat chunk teratas dengan skor IDF lokal
ditambah prior `0,15 / peringkat`. Ambang relatif `skor ≥ 0,55 × skor terbaik`
membatasi jawaban pada maksimal tiga kalimat. Setiap kalimat diberi penanda
sumber dari metadata.

**`OpenAILLM`** mengirim `SYSTEM_PROMPT` dan prompt pengguna yang membungkus
konteks dalam `<DOCUMENT>` serta pertanyaan dalam `<QUESTION>`. Parameter
diambil dari `LLM_MODEL`, `LLM_TEMPERATURE`, dan `LLM_MAX_TOKENS`.

**`get_llm(settings)`** memilih OpenAI bila key tersedia; bila konstruksi gagal,
ia mencatat peringatan dan kembali ke mode ekstraktif.

### 5.8 `src/generation/citations.py`

**`marker_for(hit)`** menghasilkan penanda dari metadata, bukan dari teks bebas:

| Tipe | Format | Contoh |
|---|---|---|
| SKU | `[<doc_id>]` | `[SKU-ELC-8849-B]` |
| SOP | `[<doc_id> §<section tanpa "Bagian ">]` | `[SOP-WH-001 §7]` |
| Regulasi | `[<doc_id> Pasal <section tanpa "Pasal ">]` | `[REG-PJK-2026 Pasal 12 Ayat 3]` |

**`audit_citations(answer, hits)`** memetakan setiap marker yang ditemukan ke
hit yang valid. Marker yang tidak ada di konteks dimasukkan ke
`invalid_markers`. **`strip_invalid_markers()`** membuang marker tersebut sebelum
jawaban dikirim.

### 5.9 `src/api/main.py`, `routes.py`, `deps.py`, `audit.py`

**`create_app()`** mendaftarkan CORS, middleware `add_request_context`, tiga
exception handler, router dengan prefix `/api/v1`, dan endpoint root `/`.

Middleware menetapkan `request.state.request_id` dari header `X-Request-ID`
atau UUID 8 karakter, mengukur durasi, menulis header `X-Request-ID` dan
`X-Process-Time-ms`, serta mencatat log satu baris per request.

**Error envelope** selalu sama untuk 4xx dan 5xx:

```json
{"error": {"type": "...", "message": "...", "details": null, "request_id": "..."}}
```

`RequestValidationError` → 422 `validation_error`; `StarletteHTTPException` →
status aslinya dengan `type="http_error"`; exception tak tertangani → 500
`internal_error`.

**`build_state()`** merakit seluruh pipeline. Urutan penting: BM25 dimuat lebih
dulu karena korpus chunk berasal dari situ; dimensi Pinecone dibaca dari
manifest; embedder harus sama dengan saat ingest.

**`write_audit(event, **fields)`** menulis satu baris JSON ke
`logs/audit.jsonl` dan logger `erp.audit`. Fungsi ini tidak pernah menulis API
key, isi dokumen penuh, atau jawaban lengkap. `preview()` memotong pertanyaan
menjadi 160 karakter.

### 5.10 `eval/metrics.py` dan `eval/run_ragas_benchmark.py`

**`faithfulness(answer, contexts, threshold=0.6)`** memecah jawaban menjadi
klaim (kalimat > 12 karakter setelah marker sitasi dibuang), lalu menghitung
proporsi klaim yang ≥ 60% token kontennya muncul di konteks.

**`answer_relevancy(question_vec, answer_vec)`** adalah cosine antar embedding.

**`context_precision`** dan **`context_recall`** menggunakan identifier ERP:
`SKU-...` dicocokkan ke `sku_code`, `Pasal N Ayat M` ke `section_ref`,
`SOP-...`/`REG-...` ke `source_doc`. Relevansi dinilai dari metadata, bukan
kemiripan teks, sehingga tidak bisa lulus karena parafrase.

**`sku_exact_recall_at_k(hits, skus, k=3)`** mengembalikan 1,0 hanya bila semua
kode SKU target muncul sebagai `sku_code` pada tiga chunk teratas.

**`run_ragas_benchmark.py`** mendefinisikan tiga mode:

| Key | Mode | Reranker | Peran |
|---|---|---|---|
| `baseline_dense_only` | `dense` | tidak | Baseline A |
| `hybrid_rrf` | `hybrid` | tidak | Ablasi B0 |
| `hybrid_rrf_rerank` | `hybrid` | ya | Perlakuan B |

Runner menulis `eval/benchmark_results.json` dan `eval/benchmark_report.md`.
Engine `ragas` asli hanya aktif bila paket `ragas` terpasang dan
`OPENAI_API_KEY` tersedia; jika tidak, engine `native` yang deterministik dipakai.

---

## 6. Konvensi Gaya Kode

Konvensi berikut berlaku untuk seluruh kode baru. Kode lama yang belum sepenuhnya
mengikuti tetap dipertahankan agar perubahan dapat ditinjau secara terpisah.

1. **Python 3.11, `from __future__ import annotations`** di setiap modul.
2. **Type hint pada seluruh signature publik.** Gunakan `Sequence`, `Mapping`,
   dan `Protocol` dari `typing`/`collections.abc` alih-alih list/dict konkret
   bila kontrak tidak membutuhkan mutasi.
3. **Pydantic v2 di batas modul.** Tidak ada `dict` mentah yang menyeberang
   antar-lapisan tanpa model. `ConfigDict(extra="forbid")` dipakai pada model
   request HTTP agar field salah ketik tidak diabaikan diam-diam.
4. **Docstring menjelaskan alasan, bukan mengulang nama fungsi.** Contoh yang
   benar: menjelaskan mengapa chunk SKU tidak dipotong, bukan "fungsi ini
   memotong teks".
5. **Bahasa pesan error adalah Indonesia dan spesifik.** Sertakan nilai yang
   bermasalah (nama berkas, nomor baris, kode SKU) agar dapat ditindaklanjuti
   tanpa debugger.
6. **Angka ambang diberi nama dan alasan.** Hindari literal seperti `0.6` di
   tengah logika; letakkan di `Settings` bila dapat dikonfigurasi, atau di
   konstanta modul dengan komentar.
7. **Determinisme diutamakan.** Temperature 0, tie-break eksplisit, urutan
   stabil, dan tidak ada `set` yang diiterasi tanpa `sorted()` ketika urutan
   memengaruhi output.
8. **`noqa` hanya dengan alasan.** `SLF001` dipakai di route diagnostik dan
   benchmark yang memang perlu membaca atribut privat retriever; `BLE001`
   dipakai pada penangkapan exception di batas dependensi eksternal.
9. **Gaya baris mengikuti `pyproject.toml`:** panjang baris 120, target Python
   3.11.
10. **Penamaan:** `snake_case` untuk fungsi/variabel, `PascalCase` untuk kelas
    dan model, `UPPER_SNAKE_CASE` untuk konstanta modul. Nama domain tetap
    Indonesia (`doc_type`, `bagian`, `pasal`) agar konsisten dengan data.
11. **Impor:** standard library, pihak ketiga, lalu `src.*`, dipisahkan baris
    kosong. Impor opsional berat (`sentence_transformers`, `pinecone`, `openai`)
    dilakukan di dalam fungsi/kelas agar startup dan tes offline tidak memuat
    dependensi yang tidak diperlukan.
12. **Tes:** satu perilaku per tes, nama tes menjelaskan perilaku yang
    diharapkan dalam Bahasa Indonesia, dan tidak ada ketergantungan pada urutan
    eksekusi.

---

## 7. Panduan Ekstensi Modul

### 7.1 Menambah Tipe Dokumen Baru

Contoh: kontrak supplier (`kontrak`).

1. Tambahkan `"kontrak"` pada `DocType` di `src/schemas.py`.
2. Tambahkan prefix berkas pada `DOC_TYPE_BY_PREFIX` di
   `src/ingestion/parser_chunker.py`, misalnya `"kontrak_": "kontrak"`.
3. Sesuaikan `_section_ref()` bila locator kontrak memakai `Klausul N`, bukan
   `Bagian N`/`Pasal N`.
4. Tambahkan cabang format marker di `src/generation/citations.py`.
5. Tambahkan nilai pada `UNSUPPORTED_ATTRIBUTES` bila tipe baru memiliki
   atribut yang tidak boleh dikarang.
6. Tambahkan berkas `data/raw/kontrak_*.md`, lalu jalankan
   `POST /api/v1/ingest` atau `python -m src.ingestion.indexer`.
7. Tambahkan tes parser, marker, dan minimal satu pertanyaan golden dataset.
8. Perbarui `API_DOCUMENTATION.md` (enum `doc_type`) dan `USER_MANUAL.md`.

### 7.2 Mengganti Vector Store

Kelas dense harus menyediakan:

```python
def search(self, vector, top_k=20, filters=None) -> list[tuple[str, float]]: ...
def count(self) -> int: ...
```

Untuk mode yang dapat menulis, tambahkan `upsert(chunks, vectors)` dan `reset()`.
Lalu:

1. Buat kelas baru di `src/ingestion/indexer.py` atau modul terpisah.
2. Tambahkan cabang pemilihan di `build_state()` (`src/api/deps.py`) dan
   `build_index()` (`src/ingestion/indexer.py`).
3. Pastikan metadata yang difilter tersedia (`doc_type`, `sku_code`,
   `source_doc`, `effective_date`).
4. Tambahkan tes integrasi yang membuktikan filter bekerja di sisi store.
5. Pastikan properti `Settings.vector_backend` dan `describe()` melaporkan
   backend baru agar `/health` jujur.

### 7.3 Menambah Reranker

Implementasikan protokol:

```python
class Reranker(Protocol):
    name: str
    def rerank(self, query: str, candidates: Sequence[tuple[str, str]], top_n: int) -> list[tuple[str, float]]: ...
```

Tambahkan cabang di `get_reranker()` dan nilai yang dikenali pada
`Settings.reranker_backend`. Reranker wajib deterministik untuk skor yang sama
dan harus mengembalikan `chunk_id` yang berasal dari kandidat, bukan id baru.

### 7.4 Menambah Provider LLM

Implementasikan `LLMClient` (`name`, `answer(question, hits) -> str`) dan
tambahkan pemilihan di `get_llm()`. Kontrak yang tidak boleh dilanggar:

- Hanya memakai isi `CONTEXT`.
- Menyertakan marker sitasi persis seperti yang diberikan.
- Mengembalikan `TIDAK_DITEMUKAN` bila informasi tidak ada.

`RAGGenerator` tetap melakukan audit sitasi dan penolakan, sehingga provider
baru tidak perlu (dan tidak boleh) mengirim jawaban langsung ke pengguna.

### 7.5 Menambah Endpoint REST

1. Definisikan request/response di `src/api/schemas.py` dengan
   `extra="forbid"` untuk request.
2. Tambahkan handler di `src/api/routes.py` dengan `response_model`, `tags`,
   dan `summary` yang jelas.
3. Panggil `write_audit()` untuk keputusan yang berdampak.
4. Tambahkan tes integrasi di `tests/integration/test_api.py` yang mencakup
   happy path, validasi 422, dan minimal satu error domain.
5. Perbarui `docs/03-technical/API_DOCUMENTATION.md` dan tabel endpoint di
   `README.md`.

### 7.6 Menambah Metrik Evaluasi

1. Tambahkan fungsi murni di `eval/metrics.py` dengan formula eksplisit di
   docstring.
2. Panggil di `run_mode()` dan agregasikan di `summarize()` /
   `summarize_by_category()`.
3. Tambahkan definisi dan ambang di `docs/04-qa/TEST_PLAN_STRATEGY.md`.
4. Tambahkan tes unit yang mengunci nilai untuk kasus kecil yang dapat dihitung
   manual.

### 7.7 Mengubah Format Artefak BM25

Naikkan `BM25_FORMAT_VERSION`, tambahkan migrasi atau jalur pembacaan versi
lama, dan tulis prosedur rollback di `DEPLOYMENT_RUNBOOK.md`. Artefak lama
tanpa versi yang sesuai akan ditolak oleh `BM25Index.load()`, sehingga rollback
kode harus disertai rollback artefak.

---

## 8. Invarian yang Wajib Dipertahankan

| Invarian | Konsekuensi bila dilanggar |
|---|---|
| `chunk_id` unik dan stabil | Sitasi menunjuk chunk salah; `_dedupe` gagal saat build |
| Setiap chunk memiliki `doc_type`, `source_doc`, `section_ref` | Filter dan sitasi tidak dapat dibentuk |
| Embedder saat ingest = embedder saat query | Kemiripan vektor tidak bermakna; hasil acak |
| Dimensi vektor = dimensi index | Query gagal atau skor salah |
| Marker sitasi diturunkan dari metadata | Model dapat mengarang sumber |
| Penolakan terjadi sebelum LLM bila memungkinkan | Biaya dan risiko halusinasi meningkat |
| Audit log tidak memuat jawaban penuh atau rahasia | Kebocoran data melalui log |
| `X-Request-ID` diteruskan ke audit | Insiden tidak dapat ditelusuri end-to-end |

---

## 9. Utang Teknis dan Batasan Kode

| ID | Utang teknis | Dampak | Rencana |
|---|---|---|---|
| TD-01 | Belum ada autentikasi dan otorisasi | API hanya aman di jaringan internal | v1.1: bearer token + pemetaan peran |
| TD-02 | BM25 dimuat penuh di memori per proses | Tidak cocok untuk korpus > 50.000 chunk | Adapter OpenSearch/Elasticsearch |
| TD-03 | `POST /ingest` sinkron | Request lain tertahan selama rebuild | Job queue + endpoint status |
| TD-04 | State per proses | Multi-worker memiliki state terpisah | State service atau reload terkoordinasi |
| TD-05 | Embedder lokal bukan semantik | Kualitas absolut benchmark offline rendah | Benchmark produksi dengan OpenAI |
| TD-06 | `bm25_index.pkl` memakai pickle | Hanya boleh dimuat dari sumber tepercaya | Format JSON/NumPy atau tanda tangan |
| TD-07 | `/eval/latest` membaca `eval/results/benchmark.json` | 404 pada instalasi baru karena runner menulis `eval/benchmark_results.json` | Samakan path pada rilis berikutnya |
| TD-08 | UI Streamlit mengharapkan skema benchmark lama (`configs`) | Tab Metrik Evaluasi tidak menampilkan benchmark baru | Adaptor skema di UI |
| TD-09 | Volume `rag_index` di Compose tidak dipakai kode | Index hilang saat container dibuat ulang | Mount volume ke `/app/data` |
| TD-10 | Guardrail nama diri berbasis huruf kapital | Merek huruf kecil dapat lolos | Kamus entitas saat data nyata tersedia |

Utang teknis di atas tidak menghalangi rilis internal v1.0.0, tetapi wajib
ditutup sebelum eksposur ke jaringan publik atau sebelum korpus tumbuh lebih
dari satu orde magnitudo.

---

## 10. Cara Memverifikasi Perubahan Kode

Urutan minimum sebelum mengajukan perubahan:

```bash
# 1. Seluruh tes otomatis
.venv/bin/python -m pytest -q

# 2. Rebuild indeks dari sumber
.venv/bin/python -m src.ingestion.indexer

# 3. Benchmark komparatif
.venv/bin/python eval/run_ragas_benchmark.py

# 4. Periksa gate metrik
.venv/bin/python - <<'PY'
import json
d = json.load(open("eval/benchmark_results.json"))
s = d["modes"]["hybrid_rrf_rerank"]["summary"]
assert s["context_recall"] >= 0.95, s
assert s["context_precision"] >= 0.90, s
assert s["sku_exact_match_recall_at_3"] >= 0.95, s
assert s["refusal_accuracy"] == 1.0, s
print("GATE OK", s)
PY
```

Perubahan pada retrieval, prompt, atau chunking wajib menyertakan diff metrik
pada deskripsi perubahan. Pernyataan "sudah dites" tanpa angka tidak cukup.

---

## 11. Rujukan Silang

| Kebutuhan | Dokumen |
|---|---|
| Kontrak HTTP lengkap | `docs/03-technical/API_DOCUMENTATION.md` |
| Deployment dan insiden | `docs/03-technical/DEPLOYMENT_RUNBOOK.md` |
| Strategi dan gate QA | `docs/04-qa/TEST_PLAN_STRATEGY.md` |
| Kasus uji rinci | `docs/04-qa/TEST_CASES_SCENARIOS.md` |
| Panduan pengguna | `docs/05-user-release/USER_MANUAL.md` |
| Keputusan arsitektur | `docs/02-architecture-design/SOFTWARE_ARCHITECTURE.md` |
| Kebutuhan sistem | `docs/01-planning/SRS.md` |
