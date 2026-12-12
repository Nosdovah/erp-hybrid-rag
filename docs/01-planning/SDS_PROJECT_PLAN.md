# Software Development Specification dan Project Plan (SDS)

## ERP Hybrid RAG — Rencana Pelaksanaan, Tech Stack, dan Pengendalian

| Atribut | Nilai |
|---|---|
| Document ID | PLAN-ERP-RAG-001 |
| Versi | 2.0 |
| Tanggal | 12 Desember 2026 |
| Status | Baseline terkendali — fase 0–5 selesai, fase dokumentasi berjalan |
| Mengacu pada | BRD-ERP-RAG-001 v2.0, SRS-ERP-RAG-001 v2.0 |
| Pemilik proyek | Principal AI Engineer |
| Penjamin kualitas | QA Lead |
| Siklus rilis | v1.0.0 (baseline pilot) |

---

## 1. Tujuan dan Ruang Lingkup Rencana

Dokumen ini menetapkan cara pekerjaan dipecah, diurutkan, diestimasi, dan
diverifikasi agar setiap fase menghasilkan artefak yang dapat diperiksa.
Fokus dokumen:

1. Work Breakdown Structure (WBS) per fase beserta ketergantungannya.
2. Spesifikasi tech stack dan justifikasi teknis atas setiap pilihan.
3. Manajemen konfigurasi, alur percabangan Git, dan Definition of Done (DoD).
4. Milestone, quality gate, risiko proyek, serta rencana rilis dan rollback.

Rencana ini tidak mengulang isi BRD/SRS; requirement dan kriteria penerimaan
produk tetap merujuk pada SRS-ERP-RAG-001.

---

## 2. Prinsip Pelaksanaan

1. **Schema-first.** `src/schemas.py` dan `src/api/schemas.py` disepakati sebelum
   modul hilir; perubahan kontrak memicu seluruh tes dan benchmark.
2. **Vertical slice.** Setiap fase menghasilkan alur yang dapat dijalankan,
   bukan komponen yang belum terhubung.
3. **Offline-first untuk pengembangan dan CI.** Tanpa kredensial, sistem tetap
   dapat ingest, retrieve, menjawab secara ekstraktif, dan diuji.
4. **Evaluation-driven.** Perubahan retrieval/prompt harus dibuktikan dengan
   benchmark pada dataset emas, bukan penilaian subjektif.
5. **Honest degradation.** Jika cross-encoder, Pinecone, atau OpenAI tidak
   tersedia, sistem memakai fallback dan melaporkan backend yang sebenarnya.
6. **Read-only by design.** Tidak ada jalur penulisan ke ERP pada v1.0.0.
7. **No secret in repository.** Kredensial hanya melalui environment.

---

## 3. Work Breakdown Structure (WBS)

Estimasi dinyatakan dalam person-day (PD) untuk satu Principal AI Engineer
dengan dukungan QA paruh waktu. Angka estimasi adalah baseline perencanaan;
repositori tidak melacak timesheet per paket kerja, sehingga kolom aktual
diganti status artefak yang dapat diverifikasi.

### 3.1 Fase 0 — Inception dan Perencanaan

| WBS | Paket kerja | Keluaran | Prasyarat | Estimasi | Status |
|---|---|---|---|---:|---|
| 0.1 | Definisikan masalah, aktor, dan tujuan bisnis | Draf BRD | Wawancara pemangku kepentingan | 1,0 PD | Selesai |
| 0.2 | Tetapkan KPI dan baseline teknis | Tabel KPI + definisi metrik | Draf BRD | 0,5 PD | Selesai |
| 0.3 | Susun kebutuhan fungsional/non-fungsional | SRS dengan FR-01..FR-12, NFR-01..NFR-08 | BRD | 1,5 PD | Selesai |
| 0.4 | Susun rencana proyek, WBS, dan risiko | Dokumen ini | BRD, SRS | 1,0 PD | Selesai |
| 0.5 | Tinjauan traceability dan acceptance criteria | Matriks BRD → SRS → tes | SRS | 0,5 PD | Selesai |

### 3.2 Fase 1 — Fondasi Repositori dan Dataset

| WBS | Paket kerja | Keluaran | Prasyarat | Estimasi | Status |
|---|---|---|---|---:|---|
| 1.1 | Struktur repositori dan konvensi modul | `src/{api,ingestion,retrieval,generation,ui}`, `tests/`, `docs/` | 0.4 | 0,5 PD | Selesai |
| 1.2 | Konfigurasi runtime | `src/config.py`, `.env.example`, validasi backend | 1.1 | 0,5 PD | Selesai |
| 1.3 | Dependensi dan image | `requirements.txt`, `Dockerfile`, `docker-compose.yml` | 1.2 | 1,0 PD | Selesai |
| 1.4 | Dataset katalog SKU | 40 SKU, 7 kategori, 36 aktif/4 tidak aktif | 1.1 | 1,0 PD | Selesai |
| 1.5 | Dataset SOP dan regulasi | SOP-WH-001, SOP-WH-002, REG-PJK-2026 | 1.4 | 1,0 PD | Selesai |
| 1.6 | Golden dataset | 20 pertanyaan, 4 kategori, ground truth | 1.4, 1.5 | 1,0 PD | Selesai |

### 3.3 Fase 2 — Ingesti dan Index

| WBS | Paket kerja | Keluaran | Prasyarat | Estimasi | Status |
|---|---|---|---|---:|---|
| 2.1 | Parser CSV SKU | Satu chunk per SKU, metadata lengkap | 1.4 | 0,5 PD | Selesai |
| 2.2 | Parser Markdown per heading/pasal | Chunk SOP/regulasi dengan `section_ref` dan `effective_date` | 1.5 | 1,0 PD | Selesai |
| 2.3 | Tokenizer dan chunk splitter | Token hyphen dipertahankan; batas 900/80 karakter | 2.1, 2.2 | 0,5 PD | Selesai |
| 2.4 | Dense index lokal dan Pinecone | `LocalDenseIndex`, `PineconeDenseIndex`, filter metadata | 2.1–2.3 | 1,5 PD | Selesai |
| 2.5 | BM25 index dan persistensi | `bm25_index.pkl`, `BM25_FORMAT_VERSION=1` | 2.3 | 1,0 PD | Selesai |
| 2.6 | Manifest dan CLI ingest | `index_manifest.json`, `python -m src.ingestion.indexer` | 2.4, 2.5 | 1,0 PD | Selesai |
| 2.7 | Tes parser/index | Tes integritas SKU, filter, persistensi | 2.1–2.6 | 1,0 PD | Selesai |

### 3.4 Fase 3 — Hybrid Retrieval

| WBS | Paket kerja | Keluaran | Prasyarat | Estimasi | Status |
|---|---|---|---|---:|---|
| 3.1 | Dense dan sparse search | Kandidat dense/BM25 dengan filter | 2.4, 2.5 | 0,5 PD | Selesai |
| 3.2 | Weighted RRF | `reciprocal_rank_fusion`, k=60, bobot 1,0/1,0 | 3.1 | 0,5 PD | Selesai |
| 3.3 | Identifier ranking | Sumber fusi ketiga, bobot 1,5 | 3.2 | 1,0 PD | Selesai |
| 3.4 | Cross-encoder dan fallback lexical | `CrossEncoderReranker`, `LexicalReranker` | 3.2 | 1,5 PD | Selesai |
| 3.5 | Trace dan skor per tahap | `SearchHit` empat skor + peringkat + timing | 3.1–3.4 | 0,5 PD | Selesai |
| 3.6 | Evaluasi kualitas retrieval | Dense 15/18 → hybrid 18/18 | 3.5, 1.6 | 1,0 PD | Selesai |
| 3.7 | Tes unit retrieval | RRF, filter, mode, detail skor | 3.1–3.5 | 1,0 PD | Selesai |

### 3.5 Fase 4 — Generasi, API, dan UI

| WBS | Paket kerja | Keluaran | Prasyarat | Estimasi | Status |
|---|---|---|---|---:|---|
| 4.1 | Prompt anti-halusinasi | System prompt 8 aturan + pembungkus konteks | 3.5 | 1,0 PD | Selesai |
| 4.2 | Generator dan guardrail | `RAGGenerator`, sanitasi, refusal, ambang kepercayaan | 4.1, 3.5 | 2,0 PD | Selesai |
| 4.3 | Audit sitasi | `audit_citations`, marker valid/invalid | 4.2 | 1,0 PD | Selesai |
| 4.4 | LLM client dan fallback offline | OpenAI + `OfflineExtractiveLLM` | 4.1 | 1,0 PD | Selesai |
| 4.5 | Skema HTTP | `IngestRequest`, `AuditQueryRequest`, `CitationItem`, `EvaluateResponse` | 4.2 | 0,5 PD | Selesai |
| 4.6 | Route dan aplikasi FastAPI | `/ingest`, `/query`, `/evaluate`, `/health` + alias | 4.5 | 1,5 PD | Selesai |
| 4.7 | Middleware, error envelope, audit | Request ID, timing, JSON Lines | 4.6 | 1,0 PD | Selesai |
| 4.8 | UI Streamlit | Empat tab, filter, kartu jawaban, tabel skor | 4.6 | 2,0 PD | Selesai |
| 4.9 | Tes generator dan API | Unit guardrail, integrasi endpoint | 4.2–4.8 | 1,5 PD | Selesai |

### 3.6 Fase 5 — Evaluasi dan QA

| WBS | Paket kerja | Keluaran | Prasyarat | Estimasi | Status |
|---|---|---|---|---:|---|
| 5.1 | Metrik native | Faithfulness, relevancy, precision, recall, ERP | 4.2 | 1,0 PD | Selesai |
| 5.2 | Runner benchmark komparatif | A vs B0 vs B, JSON + Markdown | 5.1, 1.6 | 2,0 PD | Selesai |
| 5.3 | Integrasi RAGAS opsional | `--engine ragas`, dataset evaluasi, judge | 5.2 | 1,0 PD | Selesai (kode), belum dieksekusi tanpa key |
| 5.4 | Suite unit test | 106 tes unit | 3.7, 4.9 | 2,0 PD | Selesai |
| 5.5 | Suite integration test | 39 tes integrasi | 4.9 | 1,5 PD | Selesai |
| 5.6 | Benchmark dan analisis hasil | `benchmark_report.md` | 5.2 | 1,0 PD | Selesai |
| 5.7 | Regresi penuh dan perbaikan | 145 tes lulus, compile bersih | 5.4–5.6 | 1,0 PD | Selesai |

### 3.7 Fase 6 — Dokumentasi dan Rilis

| WBS | Paket kerja | Keluaran | Prasyarat | Estimasi | Status |
|---|---|---|---|---:|---|
| 6.1 | Dokumen perencanaan | BRD, SRS, SDS Project Plan | 0.1–0.5, 5.6 | 2,0 PD | Selesai |
| 6.2 | Dokumen arsitektur dan desain | `docs/02-architecture-design/*` | 6.1 | 2,0 PD | Belum |
| 6.3 | Dokumen teknis | `docs/03-technical/*` | 6.2 | 2,0 PD | Belum |
| 6.4 | Dokumen QA | `docs/04-qa/*` | 6.1, 5.7 | 1,5 PD | Belum |
| 6.5 | User manual dan release notes | `docs/05-user-release/*` | 6.2–6.4 | 1,5 PD | Belum |
| 6.6 | README dan quickstart | README, perintah offline | 6.1 | 0,5 PD | Selesai |
| 6.7 | Verifikasi rilis | Tag v1.0.0, checklist, health check | 6.2–6.6 | 1,0 PD | Belum |

### 3.8 Ketergantungan dan jalur kritis

```text
BRD/SRS
   │
   ▼
schemas.py ─► parser/chunker ─► indexer ─► hybrid retriever ─► generator
                                                             │
                                                             ├─► API ─► UI
                                                             └─► evaluator ─► benchmark
                                                                              │
                                                                              ▼
                                                                        docs/release
```

Jalur kritis: **skema → parser/chunker → indexer → hybrid retriever →
generator → API → benchmark → dokumentasi rilis**. Keterlambatan pada skema
atau chunker menunda seluruh hilir; karena itu keduanya diverifikasi lebih
dulu dengan tes unit sebelum modul generasi dikerjakan.

Aturan perubahan: perubahan `DocumentChunk` atau `SearchHit` wajib diikuti
rebuild index, pembaruan tes, dan benchmark ulang.

---

## 4. Tech Stack dan Justifikasi

### 4.1 Ringkasan stack

| Layer | Teknologi | Versi | Peran |
|---|---|---|---|
| Bahasa | Python | 3.11 | Runtime seluruh komponen |
| API | FastAPI | 0.118.0 | REST, validasi, OpenAPI |
| Server | Uvicorn | 0.37.0 | ASGI server |
| Validasi | Pydantic / pydantic-settings | 2.11.9 / 2.11.0 | Kontrak data dan konfigurasi |
| Dense index | Pinecone Serverless | SDK 7.3.0 | Vector store produksi dengan metadata filter |
| Dense lokal | NumPy | 2.3.3 | Cosine similarity in-memory untuk dev/offline |
| Sparse | rank_bm25 (`BM25Okapi`) | 0.2.2 | Pencarian leksikal presisi kode |
| Embedding | OpenAI `text-embedding-3-small` / hashing lokal 1536d | OpenAI 1.109.1 | Representasi vektor |
| Fusion | Weighted RRF (implementasi sendiri) | k=60 | Penggabungan peringkat |
| Reranker | `BAAI/bge-reranker-base` + lexical fallback | sentence-transformers 5.1.0 | Penyusunan ulang kandidat |
| LLM | OpenAI `gpt-4.1-mini` / offline extractive | OpenAI 1.109.1 | Generasi jawaban |
| Evaluasi | RAGAS + metrik native | RAGAS 0.2.14 | Empat metrik RAGAS + metrik ERP |
| UI | Streamlit | 1.50.0 | Demo interaktif |
| Tabel | pandas | 2.3.3 | Tabel skor di UI dan benchmark |
| Tes | pytest + httpx/TestClient | 8.4.2 / 0.28.1 | Unit dan integrasi |
| Deployment | Docker + Compose | Dockerfile/compose repo | API dan UI |

### 4.2 Justifikasi per komponen

#### Pinecone Serverless

**Keputusan.** Dense index produksi memakai Pinecone Serverless, namespace
`erp-prod`, dengan metadata `doc_type`, `sku_code`, `source_doc`, dan
`effective_date`.

**Alasan.** Metadata filtering dilakukan di sisi index, bukan setelah hasil
diambil; serverless menghindari pengelolaan node; namespace memisahkan korpus.
Konsistensi model embedding dijaga dengan validasi yang menolak Pinecone tanpa
OpenAI.

**Alternatif dan konsekuensi.** FAISS/pgvector lebih murah untuk korpus kecil,
tetapi menambah operasi infrastruktur. Pinecone menambah ketergantungan vendor
dan biaya; karena itu tersedia `LocalDenseIndex` berbasis numpy untuk
pengembangan, CI, dan fallback.

#### BM25 (`rank_bm25`)

**Keputusan.** BM25Okapi dengan tokenizer khusus yang mempertahankan tanda
hubung dan memecah kode menjadi satu token utuh, misalnya
`SKU-ELC-8849-B → sku-elc-8849-b`.

**Alasan.** Kode SKU, nomor SOP, dan nomor pasal adalah token diskret yang tidak
boleh "dihaluskan" embedding. BM25 memberi presisi leksikal tinggi dan bersifat
deterministik.

**Alternatif dan konsekuensi.** Elasticsearch/OpenSearch lebih kaya fitur tetapi
menambah cluster; BM25 in-memory cukup untuk puluhan ribu chunk dan mudah diuji.
Keterbatasan: tidak memahami sinonim, sehingga dense tetap diperlukan.

#### Weighted Reciprocal Rank Fusion

**Keputusan.** RRF dengan `k=60`, bobot dense 1,0, sparse 1,0, dan identifier
1,5. Skor setiap dokumen adalah jumlah `w_s/(k+rank_s)`.

**Alasan.** Skor dense (cosine) dan BM25 (unbounded) tidak sebanding; RRF
menggabungkan peringkat tanpa normalisasi yang rapuh. Sumber identifier
memastikan kode yang muncul literal tidak tergusur oleh chunk yang cocok
setengah di dua daftar.

**Alternatif dan konsekuensi.** Normalisasi skor linear membutuhkan kalibrasi
per model dan mudah berubah saat model berganti. RRF mengabaikan besaran skor,
tetapi itu trade-off yang disengaja; bobot dapat dikonfigurasi melalui
`RRF_*_WEIGHT`.

#### Cross-Encoder Reranker

**Keputusan.** `BAAI/bge-reranker-base` melalui `sentence-transformers`,
`max_length=512`, hanya untuk 20 kandidat teratas; fallback lexical bila model
tidak tersedia.

**Alasan.** Cross-encoder menilai pasangan query–dokumen secara bersama sehingga
lebih tepat daripada bi-encoder untuk membedakan varian SKU dan bagian SOP.
Membatasi kandidat menjaga biaya komputasi.

**Alternatif dan konsekuensi.** Cohere Rerank adalah opsi terkelola, tetapi
menambah biaya dan kunci API; implementasi saat ini memakai model lokal.
Reranker neural menambah latency; fallback lexical menjaga reliabilitas dan
dipakai pada seluruh benchmark mesin pengembangan.

#### RAGAS

**Keputusan.** RAGAS 0.2.14 untuk `faithfulness`, `answer_relevancy`,
`context_precision`, dan `context_recall`, ditambah metrik ERP
`sku_exact_match_recall_at_3`.

**Alasan.** RAGAS adalah kerangka evaluasi RAG yang diakui dan menyediakan
metrik standar yang dapat dibandingkan. Metrik ERP ditambahkan karena RAGAS
tidak mengukur kecocokan kode SKU.

**Alternatif dan konsekuensi.** LLM judge membutuhkan kredensial dan biaya;
runner menyediakan engine native deterministik untuk CI dan pengembangan.
Engine native mengikuti definisi metrik, tetapi bukan pengganti judge pada
klaim produksi. Pin `langchain-community 0.3.31` diperlukan karena RAGAS 0.2.x
belum kompatibel dengan langchain-community 0.4.

#### FastAPI + Pydantic

**Keputusan.** FastAPI untuk endpoint, Pydantic v2 untuk seluruh kontrak.

**Alasan.** Validasi request/response otomatis, OpenAPI gratis, ekosistem
TestClient untuk integrasi, dan tipe yang jelas antara layer. Pydantic
mencegah dict bebas masuk ke retrieval.

**Alternatif dan konsekuensi.** Flask lebih ringan tetapi validasi harus
ditulis manual; Django terlalu besar untuk layanan read-only. FastAPI
menambah ketergantungan pada siklus rilis Pydantic.

#### Streamlit

**Keputusan.** Streamlit untuk demo, bukan frontend produksi.

**Alasan.** Waktu pengembangan singkat, tabel dan kartu mudah dibuat, cukup
untuk UAT dan portofolio. Dua mode (API/lokal) memudahkan debugging.

**Alternatif dan konsekuensi.** Next.js/React lebih fleksibel tetapi menambah
build pipeline dan autentikasi. Streamlit tidak dirancang untuk otorisasi
per peran; itu alasan RBAC berada di luar v1.0.0.

#### OpenAI dan mode offline

**Keputusan.** Produksi memakai `text-embedding-3-small` dan `gpt-4.1-mini`;
tanpa key, sistem memakai hashing 1536 dimensi dan LLM ekstraktif.

**Alasan.** Kualitas semantik produksi lebih baik, tetapi CI dan demo harus
berjalan tanpa biaya. Mode offline juga membuktikan bahwa faithfulness 100%
dapat dicapai saat model tidak menambah pengetahuan.

**Alternatif dan konsekuensi.** Model open-source lokal membutuhkan GPU dan
operasi model; belum menjadi kebutuhan pilot. Hashing lokal bukan model
semantik, sehingga angka answer relevancy absolut rendah.

### 4.3 Architecture Decision Records (ADR)

| ADR | Keputusan | Konteks | Konsekuensi |
|---|---|---|---|
| ADR-01 | Satu chunk per SKU | Spesifikasi dan kode tidak boleh terpotong | Chunk SKU lebih panjang; metadata wajib |
| ADR-02 | Chunk Markdown per heading/pasal | Sitasi harus menunjuk bagian yang tepat | Perlu parser struktur dan `section_ref` |
| ADR-03 | Tokenizer mempertahankan hyphen | Kode SKU adalah identifier diskret | Token tidak lazim, tetapi exact match meningkat |
| ADR-04 | Weighted RRF, bukan normalisasi skor | Skor dense/BM25 tidak sebanding | Bobot perlu tuning; hasil deterministik |
| ADR-05 | Sumber fusi identifier | RRF dua daftar menggeser exact code | Sedikit menambah kompleksitas, recall@3 naik |
| ADR-06 | Guardrail deterministik sebelum LLM | Halusinasi lebih mahal daripada penolakan | Perlu pemeliharaan pola dan ambang |
| ADR-07 | Dua backend (Pinecone/lokal, OpenAI/offline) | CI dan demo tidak boleh bergantung kredensial | Validasi konfigurasi dan manifest wajib |
| ADR-08 | Audit JSON Lines | Log harus mudah di-ingest | Tidak ada query relasional; analisis via alat log |

---

## 5. Manajemen Konfigurasi

### 5.1 Configuration items

| ID | Item | Lokasi | Pemilik | Kendali versi |
|---|---|---|---|---|
| CI-01 | Kode aplikasi | `src/` | AI Engineer | Git, tag rilis |
| CI-02 | Tes | `tests/` | QA Lead | Git |
| CI-03 | Konfigurasi contoh | `.env.example` | AI Engineer | Git |
| CI-04 | Konfigurasi runtime | `.env` (lokal), environment container | IT Ops | Tidak di-commit |
| CI-05 | Dataset mentah | `data/raw/` | AI Engineer | Git + checksum manifest |
| CI-06 | Golden dataset | `data/eval/golden_dataset.json` | QA Lead | Git + checksum laporan |
| CI-07 | Artefak index | `data/bm25_index.pkl`, `data/dense_index.npz`, `data/index_manifest.json` | AI Engineer | Dibangun ulang, tidak di-commit |
| CI-08 | Hasil benchmark | `eval/benchmark_results.json`, `eval/benchmark_report.md` | QA Lead | Git per rilis |
| CI-09 | Dokumentasi | `docs/` | AI Engineer/QA | Git |
| CI-10 | Image container | `erp-hybrid-rag:1.0.0` | IT Ops | Registry + digest |
| CI-11 | Audit log | `logs/audit.jsonl` | IT Ops | Rotasi, retensi sesuai kebijakan |

### 5.2 Sumber kebenaran konfigurasi

1. `src/config.py::Settings` memetakan seluruh variabel `.env.example`; modul
   lain tidak membaca `os.environ` secara langsung.
2. Nilai default aman untuk lokal: tanpa key berarti mode offline.
3. Validasi menolak kombinasi tidak konsisten: Pinecone tanpa OpenAI,
   `CONFIDENCE_MEDIUM >= CONFIDENCE_HIGH`, bobot negatif, dan `top_k < 1`.
4. `.env.example` hanya berisi nilai contoh yang tidak sensitif; nilai rahasia tidak pernah ditulis
   ke dokumen atau log.
5. `manifest` mencatat model embedding, dimensi, backend, parameter chunking,
   jumlah chunk, dan checksum file sumber. Rebuild wajib bila salah satu
   berubah.

### 5.3 Matriks environment

| Aspek | Local | Staging | Production |
|---|---|---|---|
| LLM | Offline atau OpenAI | OpenAI model uji | `gpt-4.1-mini` |
| Embedding | Hashing lokal | OpenAI | `text-embedding-3-small` |
| Dense | numpy lokal | Pinecone namespace staging | Pinecone namespace `erp-prod` |
| Reranker | lexical | Cross-encoder | Cross-encoder + fallback |
| CORS | `*` | Origin staging | `https://erp.internal` |
| Audit | File lokal | File/volume | Volume + pengiriman ke log platform |
| Akses | Developer | QA/internal | Jaringan internal/gateway |

### 5.4 Versioning dan kompatibilitas

| Artefak | Skema versi | Aturan perubahan |
|---|---|---|
| API | `/api/v1` | Perubahan breaking → `/api/v2`; alias lama dipertahankan selama masa transisi |
| Chunk | `DocumentChunk` | Perubahan field → rebuild index + tes + benchmark |
| BM25 | `BM25_FORMAT_VERSION=1` | Format berubah → naikkan versi dan tolak file lama |
| Manifest | Struktur saat ini | Field baru additive; field wajib tidak dihapus tanpa migrasi |
| Image | Tag SemVer `v1.0.0` | Tag immutable; rollback memakai tag sebelumnya |
| Dataset | Checksum 16 karakter di manifest | Checksum berubah → rebuild dan benchmark ulang |

### 5.5 Prosedur perubahan konfigurasi

1. Ubah `.env.example` dan `Settings` dalam satu commit.
2. Tambahkan validasi bila nilai memiliki batas aman.
3. Perbarui dokumentasi konfigurasi dan tes yang relevan.
4. Jalankan `pytest`, ingest, dan benchmark.
5. Untuk produksi, promosikan nilai melalui secret manager, bukan file Git.

### 5.6 Item konfigurasi terbuka

1. **Volume Docker.** `docker-compose.yml` memasang volume `rag_index` pada
   `/app/index`, sedangkan aplikasi menulis index ke `data/` relatif terhadap
   root aplikasi. Sebelum deployment, mount harus diselaraskan (misalnya
   `rag_index:/app/data`) dan diuji dengan `docker compose up`.
2. **Mount hasil benchmark.** Compose memasang `./eval/results`, sedangkan
   runner saat ini menulis `eval/benchmark_results.json` dan
   `eval/benchmark_report.md`. Mount harus diperbarui agar hasil persist.
3. **Verifikasi Docker.** Docker belum terpasang pada VM pengembangan, sehingga
   `docker compose config`/`up` belum dieksekusi. Ini menjadi gate deployment,
   bukan klaim status lulus.

---

## 6. Alur Percabangan Git dan Kolaborasi

### 6.1 Model percabangan

Repositori memakai **trunk-based development** dengan branch `main` sebagai
satu-satunya sumber rilis. Branch fitur berumur pendek (maksimum 3 hari kerja)
dan digabung melalui pull request.

| Branch | Pola | Tujuan | Umur |
|---|---|---|---|
| `main` | `main` | Source of truth, selalu dapat dirilis | Permanen |
| Feature | `feat/<issue>-<slug>` | Fitur baru | ≤3 hari |
| Fix | `fix/<issue>-<slug>` | Perbaikan bug | ≤2 hari |
| Docs | `docs/<issue>-<slug>` | Dokumentasi | ≤2 hari |
| Chore | `chore/<slug>` | Dependensi, CI, refactor | ≤2 hari |
| Hotfix | `hotfix/<versi>-<slug>` | Perbaikan produksi mendesak | ≤1 hari |
| Release | `release/v<versi>` | Stabilisasi rilis (opsional) | Sampai tag |

### 6.2 Konvensi commit

Format: `<tipe>(<scope>): <ringkasan imperatif>`.

| Tipe | Contoh |
|---|---|
| `feat` | `feat(retrieval): tambah sumber fusi identifier` |
| `fix` | `fix(api): kembalikan 422 untuk top_k di luar batas` |
| `test` | `test(guardrail): tambah kasus injection tag palsu` |
| `docs` | `docs(planning): selaraskan SRS dengan FR-01..FR-12` |
| `refactor` | `refactor(indexer): satukan penulisan manifest` |
| `chore` | `chore(deps): pin langchain-community 0.3.31` |

Aturan: satu commit satu tujuan; pesan menjelaskan "mengapa", bukan hanya
"apa"; tidak ada kredensial, file `.env`, atau artefak index biner.

### 6.3 Pull request

Setiap PR wajib memenuhi:

1. Deskripsi perubahan, risiko, dan cara verifikasi.
2. Tautan ke requirement (FR/NFR) atau issue.
3. Tes baru/updated bila perilaku berubah.
4. Benchmark bila retrieval, prompt, atau guardrail berubah.
5. Tidak ada konflik dengan `main`; branch di-rebase sebelum merge.
6. Minimal satu reviewer (QA Lead untuk perubahan perilaku/guardrail).
7. CI hijau: compile, pytest, benchmark gate (bila relevan).

Strategi merge: squash merge untuk branch fitur agar riwayat `main` linier;
merge commit hanya untuk release branch. Branch dihapus setelah merge.

### 6.4 Tag dan rilis

1. Rilis ditandai tag annotated `v1.0.0` pada commit `main`.
2. Tag tidak boleh dipindahkan; perbaikan menghasilkan `v1.0.1`.
3. Setiap tag menyertakan `RELEASE_NOTES.md`, checksum dataset, dan hasil
   benchmark.
4. Hotfix dibuat dari tag produksi, digabung ke `main`, lalu tag baru.

### 6.5 Pipeline CI yang ditargetkan

| Tahap | Perintah | Gate |
|---|---|---|
| Static check | `python -m compileall -q src tests eval` | Wajib lulus |
| Unit test | `RERANKER_MODEL=lexical pytest tests/unit` | Wajib lulus |
| Integration test | `RERANKER_MODEL=lexical pytest tests/integration` | Wajib lulus |
| Benchmark | `python eval/run_ragas_benchmark.py` | Exact recall ≥95%, refusal 100% |
| Secret scan | `gitleaks`/setara | Belum diimplementasikan; target sebelum produksi |
| Container build | `docker build -t erp-hybrid-rag:$GIT_SHA .` | Belum dijalankan di VM |
| Image scan | Trivy/setara | Target sebelum produksi |

Pipeline saat ini dijalankan manual pada mesin pengembangan; tabel di atas
menjadi target otomasi. Status setiap tahap harus dicatat pada PR, bukan
diasumsikan hijau.

---

## 7. Definition of Done (DoD)

### 7.1 DoD untuk satu paket kerja

Sebuah paket kerja dinyatakan selesai hanya bila seluruh kondisi berikut benar:

1. Perilaku yang diminta terimplementasi dan dapat dijalankan.
2. Tes otomatis baru/updated gagal bila perilaku dirusak.
3. `python -m compileall -q src tests eval` lulus.
4. `pytest` lulus tanpa regresi; jumlah tes tidak berkurang tanpa alasan.
5. Tidak ada penanda pekerjaan yang belum selesai, blok kode kosong, atau angka hardcoded tanpa
   penjelasan pada kode yang dikirim.
6. Docstring modul/fungsi menjelaskan tanggung jawab dan batasan.
7. Dokumentasi terkait diperbarui (README/SRS/runbook sesuai dampak).
8. Tidak ada kredensial, token, atau data pribadi pada diff.
9. Perubahan retrieval/prompt disertai benchmark dan analisis dampak.
10. Perubahan index disertai rebuild dan verifikasi jumlah chunk.

### 7.2 DoD per fase

| Fase | Kriteria keluar | Bukti |
|---|---|---|
| 0 — Perencanaan | BRD/SRS/SDS konsisten, traceability lengkap | Dokumen versi 2.0 |
| 1 — Fondasi | Repo, config, dataset, golden set tersedia | 40 SKU, 2 SOP, 1 regulasi, 20 pertanyaan |
| 2 — Ingesti | 81 chunk, manifest, BM25/dense artefak | `index_manifest.json` |
| 3 — Retrieval | Hybrid 18/18, exact recall 100% | Benchmark awal |
| 4 — Generasi/API/UI | API health, query bersitasi, UI berjalan | Tes integrasi, smoke UI |
| 5 — Evaluasi/QA | 145 tes, benchmark lengkap | `pytest`, `benchmark_report.md` |
| 6 — Dokumentasi/Rilis | Semua dokumen, tag, checklist | Docs 01–05, tag v1.0.0 |

### 7.3 Release DoD

1. Seluruh gate SRS §9.1 lulus, kecuali item yang secara eksplisit dinyatakan
   belum dapat dijalankan (Docker/RAGAS judge) dan disetujui sebagai risiko.
2. `README`, `USER_MANUAL`, `API_DOCUMENTATION`, `DEPLOYMENT_RUNBOOK`, dan
   `RELEASE_NOTES` tersedia.
3. Image container memiliki tag dan digest; health check lulus.
4. Rollback diuji minimal sekali pada staging.
5. Audit log terbukti menerima event query/ingest/evaluate.
6. Tidak ada defect kritis atau tinggi terbuka.

---

## 8. Quality Management

### 8.1 Tingkat pengujian

| Level | Cakupan | Jumlah | Perintah |
|---|---|---:|---|
| Unit — parser/chunker | Integritas SKU, metadata, section | 15 | `pytest tests/unit/test_parser_chunker.py` |
| Unit — RRF | Formula, bobot, tie-break | 8 | `pytest tests/unit/test_rrf.py` |
| Unit — indexer | BM25, dense lokal, filter Pinecone | 10 | `pytest tests/unit/test_indexer.py` |
| Unit — retriever | Fusi, mode, filter, skor | 9 | `pytest tests/unit/test_hybrid_retriever.py` |
| Unit — guardrail | Skema, sitasi, refusal | 13 | `pytest tests/unit/test_guardrails.py` |
| Unit — generator | Sanitasi, injection, ambang | 20 | `pytest tests/unit/test_rag_generator.py` |
| Unit — skema/retrieval | RRF, tokenizer, parser, Pydantic | 31 | `pytest tests/unit/test_retrieval_and_schemas.py` |
| Integrasi — API | Endpoint, envelope, trace | 23 | `pytest tests/integration/test_api.py` |
| Integrasi — alur audit | SKU, SOP, refusal, injection | 9 | `pytest tests/integration/test_api_audit_flows.py` |
| Integrasi — kualitas | Dense vs hybrid pada golden set | 7 | `pytest tests/integration/test_retrieval_quality.py` |
| **Total** | | **145** | `pytest` |

### 8.2 Ambang kualitas

| Metrik | Ambang | Tindakan bila gagal |
|---|---:|---|
| Tes lulus | 100% | Blokir merge |
| Exact recall@3 | ≥95% | Blokir rilis; audit retrieval |
| Context recall | ≥95% | Blokir rilis; audit chunk/filter |
| Faithfulness | ≥98% | Blokir rilis; audit prompt/sitasi |
| Citation coverage | 100% | Blokir rilis |
| Refusal accuracy | 100% | Blokir rilis |
| Latency p95 offline | ≤100 ms | Profil ulang; kurangi kandidat |
| False refusal | ≤5% | Tinjau ambang/overlap |

### 8.3 Review checklist

- Apakah perubahan menjaga `chunk_id` stabil?
- Apakah filter diterapkan pada dense dan sparse?
- Apakah jawaban tanpa sitasi dapat lolos? (harus tidak)
- Apakah input injection dapat mencapai LLM? (harus tidak)
- Apakah log memuat pertanyaan lengkap atau kredensial? (harus tidak)
- Apakah index perlu dibangun ulang?
- Apakah benchmark berubah? Mengapa?
- Apakah dokumentasi dan tes diperbarui?

---

## 9. Milestone dan Jadwal

Jadwal dinyatakan dalam minggu relatif dari kickoff, bukan tanggal kalender,
agar tidak menimbulkan komitmen yang tidak dapat dipenuhi. Status mengacu pada
artefak yang ada di repositori.

| Milestone | Fokus | Durasi | Kriteria keluar | Status |
|---|---|---:|---|---|
| M0 — Requirements | BRD, SRS, SDS | 1 minggu | Dokumen disetujui, traceability lengkap | Selesai |
| M1 — Fondasi | Repo, config, dataset | 1 minggu | 40 SKU, SOP, regulasi, 20 pertanyaan | Selesai |
| M2 — Index | Parser, BM25, dense, manifest | 1 minggu | 81 chunk, manifest valid | Selesai |
| M3 — Retrieval | RRF, identifier, reranker | 1 minggu | Hybrid 18/18, exact recall 100% | Selesai |
| M4 — Generasi/API/UI | Guardrail, API, Streamlit | 1,5 minggu | Query bersitasi, health, UI | Selesai |
| M5 — Evaluasi/QA | Benchmark, unit, integration | 1 minggu | 145 tes, laporan benchmark | Selesai |
| M6 — Dokumentasi/Rilis | Docs 02–05, tag, deploy | 1,5 minggu | Semua dokumen, Docker verified, tag | Sedang berjalan |

Total baseline: **7 minggu** untuk satu engineer dan QA paruh waktu. Fase 0–5
telah menghasilkan artefak yang dapat dijalankan; M6 masih memerlukan dokumen
arsitektur/QA/release, verifikasi Docker, dan validasi RAGAS dengan key.

---

## 10. Tim, Peran, dan RACI

| Peran | Alokasi | Tanggung jawab |
|---|---|---|
| Principal AI Engineer | 1,0 FTE | Arsitektur, implementasi, evaluasi, dokumentasi teknis |
| QA Lead | 0,5 FTE | Strategi tes, dataset emas, regresi, acceptance |
| Kepala Gudang | 0,1 FTE | Validasi aturan SOP, UAT |
| Finance Manager | 0,1 FTE | Validasi aturan pajak/audit |
| IT Operations | 0,2 FTE | Runtime, secret, deployment, monitoring |

RACI lengkap ada pada BRD §5.1. Keputusan arsitektur diambil AI Engineer
dengan konsultasi QA; keputusan penerimaan bisnis diambil Sponsor.

---

## 11. Register Risiko Proyek

Skor = probabilitas (1–3) × dampak (1–3).

| ID | Risiko | Prob. | Dampak | Skor | Mitigasi | Pemilik | Status |
|---|---|---|---:|---:|---:|---|---|
| P-01 | Dataset pilot tidak mewakili produksi | 3 | 2 | 6 | UAT 200 pertanyaan nyata; ukur KPI ulang | Sponsor | Terbuka |
| P-02 | False refusal pada pertanyaan sah | 2 | 3 | 6 | Ambang 0,20/0,25 diuji; monitoring refusal | QA Lead | Terbuka |
| P-03 | Prompt injection baru lolos | 2 | 3 | 6 | Perluas pola; tes positif/negatif; batasi output | AI Engineer | Terpantau |
| P-04 | Index kedaluwarsa setelah revisi SOP | 2 | 3 | 6 | `effective_date`, checksum, rebuild wajib | AI Engineer | Termitigasi |
| P-05 | Cross-encoder gagal dimuat | 2 | 2 | 4 | Fallback lexical; health jujur | AI Engineer | Termitigasi |
| P-06 | Pinecone/OpenAI belum diuji live | 3 | 2 | 6 | Uji staging dengan kredensial sebelum go-live | IT Ops | Terbuka |
| P-07 | RAGAS judge belum dijalankan | 3 | 2 | 6 | Jalankan `--engine ragas` pada gerbang pilot | QA Lead | Terbuka |
| P-08 | Docker volume/path tidak selaras | 2 | 2 | 4 | Perbaiki mount, uji `docker compose up` | IT Ops | Terbuka |
| P-09 | Dependency drift (RAGAS/LangChain) | 2 | 2 | 4 | Pin versi, `pip check`, image build | AI Engineer | Termitigasi |
| P-10 | Biaya LLM/embedding melebihi anggaran | 2 | 2 | 4 | Batasi top-k, cache di roadmap, monitor token | Sponsor | Terbuka |
| P-11 | Kredensial bocor | 1 | 3 | 3 | `.env` ignored, secret manager, audit log tanpa key | IT Ops | Termitigasi |
| P-12 | Perubahan skema merusak index | 2 | 2 | 4 | Versioning manifest, rebuild, tes kontrak | AI Engineer | Termitigasi |

---

## 12. Rencana Rilis dan Rollback

### 12.1 Artefak rilis

1. Source code tag `v1.0.0`.
2. Image `erp-hybrid-rag:1.0.0` (API dan UI).
3. `data/index_manifest.json` dan artefak index yang dibangun dari dataset
   rilis.
4. `eval/benchmark_results.json` dan `eval/benchmark_report.md`.
5. Dokumen `docs/` dan README.
6. Checksum dataset pada manifest.

### 12.2 Langkah rilis

1. Bekukan dataset dan golden set; catat checksum.
2. Jalankan `pytest`, compile, ingest, dan benchmark pada commit rilis.
3. Bangun image dan jalankan health check di staging.
4. Uji skenario UAT: SKU persis, SOP retur, pajak, penolakan, injection.
5. Tag `v1.0.0`, publikasikan release notes.
6. Deploy ke produksi di belakang gateway; aktifkan monitoring.
7. Verifikasi `/health`, audit log, dan sampling jawaban.

### 12.3 Rollback

1. Hentikan rollout; arahkan traffic ke image tag sebelumnya.
2. Jangan mencampur index baru dengan kode lama bila skema chunk/embedding
   berubah. Kembalikan pasangan image + index yang tercatat pada manifest.
3. Jika embedding berubah (lokal ↔ OpenAI), rebuild index dengan model yang
   sesuai sebelum melayani traffic.
4. Setelah rollback, jalankan health check dan sampling 20 pertanyaan.
5. Catat insiden, penyebab, dan tindakan pencegahan pada release notes
   berikutnya.

### 12.4 Pasca-rilis

| Aktivitas | Frekuensi | Metrik |
|---|---|---|
| Health check | Setiap 30 detik | Status, chunk count, backend |
| Audit review | Harian | Refusal rate, error rate, latency |
| Benchmark regresi | Setiap perubahan retrieval | Exact recall, faithfulness |
| UAT sampling | Mingguan pada pilot | Jawaban benar, sitasi valid |
| Review biaya | Bulanan | Token, embedding, Pinecone |

---

## 13. Komunikasi dan Kendali Perubahan

| Forum | Peserta | Frekuensi | Keluaran |
|---|---|---|---|
| Sprint planning | AI Engineer, QA Lead | Mingguan | Prioritas dan estimasi |
| Demo/UAT | Pengguna, QA, AI Engineer | Dua mingguan | Umpan balik dan defect |
| Review risiko | Sponsor, QA, AI Engineer | Bulanan | Status risiko dan mitigasi |
| Release readiness | Sponsor, QA, IT Ops | Sebelum rilis | Checklist dan keputusan go/no-go |

Perubahan requirement diajukan melalui change request yang memuat ID, alasan,
dampak pada BRD/SRS, tes, dan benchmark. Perubahan disetujui Sponsor dan QA
Lead; versi dokumen dinaikkan dan riwayat perubahan dicatat.

---

## 14. Lampiran

### 14.1 Struktur repositori

```text
erp-hybrid-rag/
├── README.md
├── requirements.txt
├── .env.example
├── Dockerfile
├── docker-compose.yml
├── data/
│   ├── raw/
│   │   ├── katalog_sku.csv
│   │   ├── sop_gudang_penerimaan_retur.md
│   │   └── regulasi_pajak_audit_erp.md
│   └── eval/
│       └── golden_dataset.json
├── src/
│   ├── config.py
│   ├── schemas.py
│   ├── api/
│   │   ├── main.py
│   │   ├── routes.py
│   │   ├── schemas.py
│   │   ├── deps.py
│   │   └── audit.py
│   ├── ingestion/
│   │   ├── parser_chunker.py
│   │   └── indexer.py
│   ├── retrieval/
│   │   └── hybrid_retriever.py
│   ├── generation/
│   │   ├── prompts.py
│   │   ├── rag_generator.py
│   │   ├── answerer.py
│   │   ├── citations.py
│   │   ├── evaluator.py
│   │   └── llm.py
│   └── ui/
│       └── app.py
├── eval/
│   ├── metrics.py
│   ├── run_ragas_benchmark.py
│   ├── benchmark_results.json
│   └── benchmark_report.md
├── tests/
│   ├── unit/
│   └── integration/
└── docs/
    ├── 01-planning/
    ├── 02-architecture-design/
    ├── 03-technical/
    ├── 04-qa/
    └── 05-user-release/
```

### 14.2 Perintah operasional

```bash
# instalasi
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# ingest dan verifikasi
python -m src.ingestion.indexer
cat data/index_manifest.json

# kualitas
python -m compileall -q src tests eval
RERANKER_MODEL=lexical pytest
python eval/run_ragas_benchmark.py

# layanan
uvicorn src.api.main:app --host 0.0.0.0 --port 8000
streamlit run src/ui/app.py --server.port 8501

# container (setelah Docker tersedia)
docker compose config
docker compose up --build
```

### 14.3 Parameter konfigurasi utama

| Variabel | Default | Dampak |
|---|---|---|
| `LLM_MODEL` | `gpt-4.1-mini` | Model generasi |
| `LLM_TEMPERATURE` | `0.0` | Determinisme jawaban |
| `EMBEDDING_MODEL` | `text-embedding-3-small` | Kualitas semantik |
| `EMBEDDING_DIM` | `1536` | Dimensi vektor lokal/OpenAI |
| `RERANKER_MODEL` | `BAAI/bge-reranker-base` | Reranker atau fallback |
| `RRF_K` | `60` | Konstanta RRF |
| `RRF_DENSE_WEIGHT` | `1.0` | Bobot dense |
| `RRF_SPARSE_WEIGHT` | `1.0` | Bobot BM25 |
| `RRF_IDENTIFIER_WEIGHT` | `1.5` | Bobot kecocokan identifier |
| `TOP_K_RETRIEVAL` | `20` | Kandidat per jalur |
| `TOP_K_RERANK` | `6` | Konteks akhir |
| `CHUNK_MAX_CHARS` | `900` | Batas panjang chunk |
| `CHUNK_OVERLAP_CHARS` | `80` | Overlap saat split |
| `MIN_RERANK_SCORE` | `0.25` | Ambang penolakan kepercayaan |
| `CONFIDENCE_MEDIUM` | `0.35` | Batas status sedang |
| `CONFIDENCE_HIGH` | `0.60` | Batas status tinggi |
| `PINECONE_NAMESPACE` | `erp-prod` | Namespace dense index |

### 14.4 Referensi silang

| Dokumen | Fungsi |
|---|---|
| `docs/01-planning/BRD.md` | Tujuan bisnis, KPI, lingkup, risiko bisnis |
| `docs/01-planning/SRS.md` | FR/NFR, data, API, traceability, acceptance |
| `docs/01-planning/SDS_PROJECT_PLAN.md` | WBS, tech stack, konfigurasi, Git, DoD |
| `README.md` | Quickstart dan ringkasan hasil |
| `eval/benchmark_report.md` | Hasil benchmark terakhir |
