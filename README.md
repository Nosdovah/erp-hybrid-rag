# ERP Hybrid RAG

Sistem tanya-jawab bersitasi untuk pengetahuan ERP yang tidak toleran terhadap
salah kutip: **katalog SKU**, **SOP gudang**, dan **regulasi pajak/audit**.
Setiap jawaban wajib membawa sumber; bila bukti tidak cukup, sistem menolak
menjawab.

Rilis internal **v1.0.0** — 12 Desember 2026 — 145 tes otomatis lulus, benchmark
komparatif tersedia, dan seluruh dokumentasi SDLC lengkap.

## Live Demo (Vercel)

- Landing / demo: <https://erp-hybrid-rag.vercel.app>
- **Workflow Simulator (live)**: <https://erp-hybrid-rag.vercel.app/simulation>
- **Code Flow Explorer (interactive)**: <https://erp-hybrid-rag.vercel.app/simulation#code-flow>
- API Docs: <https://erp-hybrid-rag.vercel.app/docs>

Simulator memanggil `POST /api/v1/query` secara langsung dan menampilkan alur
input → hybrid retrieval → rerank → grounding gate → output beserta metrik
aktual (kandidat dense/BM25, skor rerank, confidence, sitasi, dan penolakan).

Di bagian bawah halaman yang sama, **Code Flow Explorer** menampilkan peta
eksekusi interaktif: tujuh node (index build, request contract, route handler,
hybrid retrieval, grounding gate, audit, evaluation), source code aktual yang
dibaca dari repo via AST beserta nomor baris, kontrak input/output, tautan ke
GitHub, dan tombol tur otomatis untuk membaca alur end-to-end.

![Workflow Simulator — pertanyaan SKU](docs/assets/sim-workflow.png)

![Workflow Simulator — penolakan harga marketplace](docs/assets/sim-refusal.png)

![Code Flow Explorer — Hybrid Retrieval](docs/assets/sim-code-flow.png)

---

## 1. Masalah yang Diselesaikan

| Gejala operasional | Akar masalah | Pendekatan |
|---|---|---|
| Staf gudang salah menafsirkan SOP retur | Prosedur panjang dan tersebar | Retrieval hybrid + sitasi bagian |
| Pencarian ERP gagal membedakan SKU mirip | Pencarian vektor murni tidak presisi pada kode | BM25 + jalur identifier + reranker |
| Nomor pasal sulit ditemukan | Istilah regulasi tidak cocok dengan kata kunci harian | Hybrid retrieval + metadata pasal |
| Jawaban di luar korpus dikarang | LLM dipaksa menjawab tanpa bukti | Guardrail deterministik + penolakan eksplisit |

Klaim utama yang diukur: pada dataset 20 pertanyaan, **SKU exact recall@3 naik
dari 57,14% (dense-only) menjadi 100% (hybrid RRF, dengan atau tanpa reranker)**.

---

## 2. Arsitektur

```
data/raw/                         ┌──────────────────────────────┐
├── katalog_sku.csv  ───────────► │ Ingestion                    │
├── sop_*.md                     │ parser → chunker → metadata  │
└── regulasi_*.md                └──────────────┬───────────────┘
                                                 │
                        ┌────────────────────────┴────────────────────────┐
                        ▼                                                 ▼
              Dense index (Pinecone / numpy)                     BM25 (rank_bm25)
              cosine + filter metadata                           presisi kode/pasal
                        └────────────────────────┬────────────────────────┘
                                                 ▼
                                   Weighted RRF (dense, sparse, identifier)
                                                 ▼
                                   Reranker (cross-encoder / lexical / none)
                                                 ▼
                                   Guardrail: SKU, entitas, atribut, ambang
                                                 ▼
                                   LLM (OpenAI / ekstraktif offline)
                                                 ▼
                                   Sitasi + envelope respons + audit JSONL
                                                 ▼
                                   FastAPI  ──►  Streamlit (4 tab)
```

Alur satu permintaan:

1. **Validasi** payload dan sanitasi prompt injection.
2. **Retrieval** kandidat dari dense dan BM25; masing-masing menerapkan filter.
3. **Fusi RRF** dengan bobot dense, sparse, dan identifier.
4. **Rerank** kandidat teratas; ambang kepercayaan diterapkan.
5. **Guardrail** kode SKU, entitas asing, dan atribut yang tidak tersedia.
6. **Generasi** jawaban dengan konteks bernomor, atau penolakan deterministik.
7. **Sitasi** dibentuk dari metadata chunk; marker invalid dibuang.
8. **Audit** satu baris JSON dengan `request_id`, status, dan latensi.

Detail arsitektur: [`docs/02-architecture-design/SOFTWARE_ARCHITECTURE.md`](docs/02-architecture-design/SOFTWARE_ARCHITECTURE.md).

---

## 3. Hasil Benchmark

Dataset `data/eval/golden_dataset.json`: 20 pertanyaan (7 `sku_lookup`,
7 `sop_gudang`, 4 `audit_pajak`, 2 `negative_unanswerable`). Generator jawaban
sama untuk semua mode; yang berubah hanya lapisan retrieval.

Konfigurasi: `top_k=4`, embedder lokal 1536 dimensi, vector store `local-numpy`,
reranker `lexical`, LLM `offline-extractive`, engine `native`. Angka diukur
pada 12 Desember 2026 10.11 UTC dan tersimpan di `eval/benchmark_results.json`.

| Metrik | A. Dense-only | B0. Hybrid RRF | B. Hybrid + Reranker |
|---|---:|---:|---:|
| `faithfulness` | 0,7778 | 1,000 | **1,000** |
| `answer_relevancy` | 0,2587 | **0,2967** | 0,2855 |
| `context_precision` | 0,7809 | **0,9907** | 0,9861 |
| `context_recall` | 0,8333 | **1,000** | **1,000** |
| `sku_exact_match_recall_at_3` | 0,5714 | **1,000** | **1,000** |
| `answer_identifier_rate` | 0,7222 | **0,9444** | **0,9444** |
| `citation_coverage` | 0,7778 | **1,000** | **1,000** |
| `answer_rate_positive` | 0,7778 | **1,000** | **1,000** |
| `refusal_accuracy` | 1,000 | **1,000** | **1,000** |
| `latency_p95_ms` | 1,55 | **1,04** | 1,40 |

Baris latensi memakai `summary.latency_p95_ms` dari
`eval/benchmark_results.json`; `eval/benchmark_report.md` menampilkan p50.

Interpretasi yang sah:

- Hybrid retrieval memperbaiki semua metrik kualitas utama dibanding dense-only.
- Reranker tidak menaikkan metrik pada dataset kecil ini; ia menjaga presisi
  saat kandidat bertambah dan merupakan konfigurasi default untuk produksi.
- `answer_relevancy` memakai cosine embedding; dengan hashing lokal angkanya
  rendah secara absolut. Yang bermakna adalah perbandingan antar mode.
- Latensi diukur pada 81 chunk dan bukan pengukuran beban produksi.

Reproduksi:

```bash
python -m src.ingestion.indexer
python eval/run_ragas_benchmark.py
cat eval/benchmark_report.md
```

Engine asli RAGAS tersedia melalui `--engine ragas`, membutuhkan paket `ragas`
dan `OPENAI_API_KEY`; hasilnya tidak dicampur dengan engine native.

---

## 4. Instalasi Cepat (Offline, Tanpa API Key)

Salin repositori ke server pada `/opt/erp-hybrid-rag`, lalu jalankan:

```bash
cd /opt/erp-hybrid-rag
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

python -m src.ingestion.indexer
uvicorn src.api.main:app --host 0.0.0.0 --port 8000

# terminal kedua
streamlit run src/ui/app.py --server.port 8501

# verifikasi
curl -s http://127.0.0.1:8000/api/v1/health | jq '{status, indexed_chunks}'
pytest
```

Tanpa kredensial, sistem memakai backend deterministik:

| Lapisan | Backend |
|---|---|
| Embedding | `local-hashing-1536d` |
| Vector store | `local-numpy` |
| Sparse | `bm25` (`rank_bm25`) |
| Reranker | `lexical` |
| LLM | `offline-extractive` |

Mode ini ditujukan untuk pengembangan, tes, dan benchmark yang dapat
direproduksi tanpa biaya API.

---

## 5. Mode Produksi

```bash
cp .env.example .env
chmod 600 .env

# Wajib untuk embedding + LLM
# OPENAI_API_KEY=...

# Opsional: dense index pindah ke Pinecone Serverless
# PINECONE_API_KEY=...
# PINECONE_INDEX_NAME=erp-hybrid-rag
# PINECONE_ENVIRONMENT=us-east-1

python -m src.ingestion.indexer
uvicorn src.api.main:app --host 0.0.0.0 --port 8000
```

Docker Compose:

```bash
docker compose up --build -d
docker compose ps
```

API pada `:8000`, UI pada `:8501`. Untuk persistensi indeks dan detail konfigurasi
Compose, ikuti [`DEPLOYMENT_RUNBOOK.md`](docs/03-technical/DEPLOYMENT_RUNBOOK.md) §5.3.

Peringatan: `OPENAI_API_KEY` mengendalikan embedder **dan** LLM. Mengubah mode
embedding selalu memerlukan rebuild indeks; mengosongkan key pada indeks yang
dibangun dengan OpenAI akan merusak kesesuaian vektor.

---

## 6. API

Base path: `/api/v1`. Tidak ada autentikasi pada v1.0.0; hanya untuk jaringan
internal. Dokumentasi interaktif: `/docs` dan `/redoc`.

| Method | Path | Fungsi |
|---|---|---|
| GET | `/` | Identitas layanan |
| GET | `/api/v1/health` | Status, backend, jumlah chunk, uptime |
| POST | `/api/v1/ingest` | Rebuild indeks dari `data/raw` |
| POST | `/api/v1/query` | Jawaban bersitasi + kepercayaan + skor sumber |
| POST | `/api/v1/ask` | Alias `/query` |
| POST | `/api/v1/search` | Pencarian tanpa generasi |
| POST | `/api/v1/evaluate` | Evaluasi native atas golden dataset |
| GET | `/api/v1/skus` | Daftar SKU dengan filter |
| GET | `/api/v1/documents/{doc_id}` | Detail dokumen |
| GET | `/api/v1/stats` | Statistik manifest dan indeks |
| GET | `/api/v1/eval/latest` | Hasil benchmark legacy |
| GET | `/docs`, `/redoc` | OpenAPI UI |

Contoh:

```bash
curl -s -X POST http://127.0.0.1:8000/api/v1/query \
  -H 'Content-Type: application/json' \
  -H 'X-Request-ID: demo-001' \
  -d '{"question":"Berapa toleransi selisih kuantitas saat penerimaan barang?","top_k":4}' \
  | jq '{refused, confidence_status, answer, citations: [.citations[].source_doc]}'
```

Respons `/query` memuat header `X-Request-ID`, `latency_ms`, `trace`, dan
`sources`. Nilai `request_id` juga muncul pada envelope error dan audit log.
Error selalu berbentuk:

```json
{
  "error": {
    "type": "validation_error",
    "message": "payload tidak valid",
    "request_id": "demo-001",
    "details": []
  }
}
```

Spesifikasi lengkap, skema request/response, dan contoh Python `httpx`:
[`docs/03-technical/API_DOCUMENTATION.md`](docs/03-technical/API_DOCUMENTATION.md).

### Bukti Visual UI

Screenshot berikut diambil dari UI Streamlit yang terhubung ke API pada
12 Desember 2026, menggunakan backend offline deterministik. Kueri pertama
menunjukkan pencarian SKU persis dengan sitasi; kueri kedua menunjukkan
penolakan anti-halusinasi ketika atribut harga tidak tersedia.

**Kueri SKU persis**

![UI menjawab spesifikasi SKU-ELC-8849-B dengan sitasi](docs/assets/query-sku.png)

**Kueri negatif: harga tidak tersedia**

![UI menolak pertanyaan harga dengan sitasi nol](docs/assets/query-refusal.png)

---

## 7. Struktur Repositori

```
erp-hybrid-rag/
├── src/
│   ├── api/            FastAPI: main, routes, schemas, deps, audit, middleware
│   ├── ingestion/      parser_chunker (CSV/Markdown), indexer (BM25 + dense)
│   ├── retrieval/      hybrid_retriever (dense, BM25, RRF, reranker)
│   ├── generation/     rag_generator, guardrail, prompt, LLM, sitasi, evaluator
│   ├── ui/             Streamlit empat tab
│   ├── config.py       Settings berbasis environment
│   └── schemas.py      Model domain Pydantic
├── eval/               metrics.py, run_ragas_benchmark.py, hasil benchmark
├── tests/              unit (106) + integrasi (39)
├── data/
│   ├── raw/            katalog_sku.csv, SOP, regulasi
│   ├── eval/           golden_dataset.json (20 pertanyaan)
│   └── *.pkl/*.npz     artefak indeks dan manifest
├── docs/               dokumentasi SDLC lengkap (13 dokumen)
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── pyproject.toml
```

---

## 8. Keputusan Desain

| Keputusan | Alasan |
|---|---|
| Dual index dense + BM25 | Kode SKU butuh presisi leksikal; pertanyaan bebas butuh semantik |
| Weighted RRF tiga sumber | Kecocokan literal kode/pasal tidak boleh kalah oleh chunk yang hanya mirip sebagian |
| Reranker terpisah | Cross-encoder mahal; hanya dijalankan pada kandidat teratas |
| Guardrail sebelum LLM | Penolakan deterministik lebih murah dan dapat diuji |
| Sitasi dari metadata | Model tidak dapat mengarang penanda yang tidak ada di konteks |
| Provider pluggable + mode offline | Tes dan benchmark reproducible tanpa biaya API |
| Audit JSON Lines | Ketertelusuran tanpa database tambahan |

---

## 9. Pengujian

```bash
pytest                              # 145 tes
pytest -o addopts="" -q             # ringkasan jumlah dan durasi
pytest tests/unit -q
pytest tests/integration -q
```

| Lapisan | Jumlah | Cakupan utama |
|---|---:|---|
| Unit | 106 | Parser, chunker, indexer, RRF, guardrail, sitasi |
| Integrasi | 39 | Kontrak API, audit, kualitas retrieval |
| **Total** | **145** | 0 gagal, 0,76 detik pada mesin referensi |

Quality gates dan definisi metrik:
[`docs/04-qa/TEST_PLAN_STRATEGY.md`](docs/04-qa/TEST_PLAN_STRATEGY.md).
Kasus uji rinci TC-001 s.d. TC-015:
[`docs/04-qa/TEST_CASES_SCENARIOS.md`](docs/04-qa/TEST_CASES_SCENARIOS.md).

---

## 10. Batasan

- Dataset bersifat sintetis; angka bisnis adalah sampel, bukan data produksi.
- Embedding lokal adalah hashing vectorizer, bukan model semantik.
- Benchmark dijalankan dengan reranker `lexical`, bukan cross-encoder neural.
- Engine RAGAS asli belum dijalankan penuh tanpa `OPENAI_API_KEY`.
- Korpus 81 chunk; belum ada uji beban atau klaim skalabilitas.
- API tidak memiliki autentikasi, rate limiting, atau multi-tenancy.
- Tidak ada data transaksional: harga, stok, PO, supplier, dan pelanggan.
- UI adalah demo operasional, bukan aplikasi produksi berfitur lengkap.
- Tiga observasi S3 terbuka: `/eval/latest` legacy, panel metrik UI, dan volume
  Compose `rag_index`. Rincian pada `RELEASE_NOTES.md` §7.

---

## 11. Dokumentasi

| Fase | Dokumen | Isi |
|---|---|---|
| Planning | [BRD](docs/01-planning/BRD.md) | Kebutuhan bisnis dan metrik keberhasilan |
| Planning | [SRS](docs/01-planning/SRS.md) | Kebutuhan fungsional dan non-fungsional |
| Planning | [Project Plan](docs/01-planning/SDS_PROJECT_PLAN.md) | Rencana kerja dan milestone |
| Design | [Arsitektur](docs/02-architecture-design/SOFTWARE_ARCHITECTURE.md) | Komponen, aliran data, deployment |
| Design | [Software Design](docs/02-architecture-design/SOFTWARE_DESIGN.md) | Desain modul dan algoritme |
| Design | [Design System](docs/02-architecture-design/DESIGN_SYSTEM.md) | Prinsip UI dan komponen |
| Technical | [Code Documentation](docs/03-technical/CODE_DOCUMENTATION.md) | Struktur modul, fungsi kunci, konvensi, ekstensi |
| Technical | [API Documentation](docs/03-technical/API_DOCUMENTATION.md) | Seluruh endpoint, skema, status code, contoh |
| Technical | [Deployment Runbook](docs/03-technical/DEPLOYMENT_RUNBOOK.md) | Docker, Pinecone, katalog, backup, monitoring, insiden |
| QA | [Test Plan](docs/04-qa/TEST_PLAN_STRATEGY.md) | Strategi berlapis, gate, metrik |
| QA | [Test Cases](docs/04-qa/TEST_CASES_SCENARIOS.md) | TC-001 s.d. TC-015 |
| Release | [User Manual](docs/05-user-release/USER_MANUAL.md) | Panduan per peran, FAQ |
| Release | [Release Notes](docs/05-user-release/RELEASE_NOTES.md) | Fitur, benchmark, known issues, rollback |

---

## 12. Keamanan

- Jangan mengekspos API ke internet tanpa autentikasi dan rate limiting.
- Jangan menaruh kredensial di repository, image, atau Compose.
- `logs/audit.jsonl` memuat potongan pertanyaan; perlakukan sebagai data internal.
- `data/bm25_index.pkl` memuat teks dokumen dan merupakan pickle; lindungi dan
  jangan muat dari sumber tidak tepercaya.
- Prompt injection ditolak sebelum retrieval, tetapi pantau lonjakan pada audit.

---

## 13. Lisensi dan Kontak

Repositori ini adalah proyek internal. Tidak ada lisensi Open Source yang
dinyatakan pada rilis ini; penggunaan di luar organisasi memerlukan izin tertulis
dari pemilik produk.

Untuk pertanyaan teknis, gunakan dokumen di `docs/` terlebih dahulu. Untuk
insiden, ikuti eskalasi pada `DEPLOYMENT_RUNBOOK.md` §10.12.
