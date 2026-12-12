# Catatan Rilis
## ERP Hybrid RAG v1.0.0

| Field | Nilai |
|---|---|
| Document ID | RN-ERP-RAG-001 |
| Versi | 1.0.0 |
| Tanggal rilis | 12 Desember 2026 |
| Status | Rilis internal pertama |
| Jenis rilis | Major (baseline) |
| Runtime | Python 3.11 |
| Dokumen terkait | `USER_MANUAL.md`, `API_DOCUMENTATION.md`, `TEST_PLAN_STRATEGY.md` |

---

## 1. Ringkasan

v1.0.0 adalah rilis internal pertama ERP Hybrid RAG. Rilis ini menyediakan
pencarian dan penjawaban bersitasi atas tiga jenis pengetahuan ERP:

1. **SOP gudang** — penerimaan, retur, putaway, stock opname.
2. **Regulasi pajak dan audit** — pasal, kewajiban dokumentasi, retensi.
3. **Katalog SKU** — profil barang, spesifikasi, satuan, lokasi rak.

Kemampuan utama:

- Hybrid retrieval: BM25 + dense vector + fusi Reciprocal Rank Fusion.
- Reranking kandidat dengan cross-encoder atau fallback lexical.
- Guardrail berlapis: kode SKU, entitas asing, ambang kepercayaan, atribut
  tidak tersedia, dan prompt injection.
- Jawaban selalu menyertakan sitasi dokumen atau ditolak secara eksplisit.
- REST API dengan audit trail JSON Lines dan `request_id`.
- Benchmark RAGAS-style native yang deterministik dan dapat dijadikan gate.
- UI Streamlit empat tab untuk demo operasional.

---

## 2. Kompatibilitas

| Komponen | Didukung | Catatan |
|---|---|---|
| Python | 3.11 | `pyproject.toml` mensyaratkan `>=3.11` |
| OS | Linux x86_64 | Image Docker berbasis `python:3.11-slim` |
| Docker | 24+ | Compose v2 |
| Browser | Chrome, Edge, Firefox, Safari | Versi dua tahun terakhir |
| OpenAI API | Ya | Embedding dan LLM |
| Pinecone Serverless | Ya | Opsional; memerlukan OpenAI key |
| Mode offline | Ya | Embedding hashing + LLM ekstraktif |
| GPU | Tidak diperlukan | Cross-encoder berjalan di CPU |

Tidak ada database eksternal, message broker, atau layanan wajib selain
OpenAI/Pinecone bila mode eksternal dipilih.

---

## 3. Yang Baru pada v1.0.0

### 3.1 Ingestion

- Parser katalog CSV dengan validasi header, kolom wajib, dan duplikasi
  `sku_code`.
- Parser Markdown untuk SOP dan regulasi dengan pemisahan bagian, pasal, dan
  ayat.
- Chunking berbasis batas semantik dengan `CHUNK_MAX_CHARS=900` dan
  `CHUNK_OVERLAP_CHARS=80`.
- Metadata chunk: `chunk_id`, `doc_id`, `doc_type`, `source_doc`, `section`,
  `sku_code`, `effective_date`, `checksum`.
- Manifest indeks dengan checksum berkas sumber dan jumlah chunk per tipe.

### 3.2 Retrieval

- BM25Okapi dengan tokenisasi yang mempertahankan kode seperti
  `SKU-ELC-8849-B`.
- Dense index lokal (`numpy`) atau Pinecone Serverless.
- Fusi RRF dengan bobot terpisah untuk dense, sparse, dan identifier.
- Filter `doc_type` dan `sku_code` diterapkan pada kedua retriever.
- Jalur identifier eksplisit untuk kode SKU dan nomor pasal.
- Reranker `BAAI/bge-reranker-base`, `lexical`, atau `none`.

### 3.3 Generation

- Prompt dengan konteks bernomor dan instruksi menolak bila bukti tidak cukup.
- Sitasi `[DOC §section]` dan `[DOC Pasal X Ayat Y]`.
- Pembersihan marker sitasi yang tidak berasal dari konteks.
- Mode offline ekstraktif saat `OPENAI_API_KEY` tidak tersedia.
- Guardrail sebelum retrieval untuk injection dan setelah retrieval untuk
  atribut/kepercayaan.

### 3.4 API

| Method | Path | Fungsi |
|---|---|---|
| GET | `/` | Identitas layanan |
| GET | `/api/v1/health` | Status dan backend |
| POST | `/api/v1/ingest` | Rebuild indeks |
| POST | `/api/v1/query` | Tanya jawab bersitasi |
| POST | `/api/v1/ask` | Alias `/query` |
| POST | `/api/v1/search` | Pencarian tanpa generasi |
| POST | `/api/v1/evaluate` | Evaluasi native |
| GET | `/api/v1/skus` | Daftar SKU |
| GET | `/api/v1/documents/{doc_id}` | Detail dokumen |
| GET | `/api/v1/stats` | Statistik indeks |
| GET | `/api/v1/eval/latest` | Hasil benchmark legacy |
| GET | `/docs`, `/redoc` | Dokumentasi OpenAPI |

Fitur API:

- Envelope error seragam dengan `type`, `message`, `request_id`, `details`.
- Header `X-Request-ID` dan `X-Process-Time-ms`.
- Audit JSON Lines untuk `query`, `ingest`, `evaluate`, `request_error`, dan
  `request_invalid`.
- Validasi dataset agar hanya membaca berkas di dalam `data/`.

### 3.5 UI

- Tab **Tanya (RAG)** dengan filter tipe dokumen, filter SKU, mode retrieval, dan
  toggle reranker.
- Tab **Bandingkan Skor** untuk tabel Vector/BM25/RRF/Reranker dan trace.
- Tab **Metrik Evaluasi** untuk evaluasi native dan panel benchmark.
- Tab **Korpus** untuk manifest indeks dan golden dataset.
- Sidebar menampilkan mode akses; pada mode in-process juga jumlah chunk dan
  backend aktif.

### 3.6 Evaluasi

- Dataset emas 20 pertanyaan: 7 SKU, 7 SOP, 4 pajak, 2 negatif.
- Metrik: faithfulness, answer relevancy, context precision, context recall,
  SKU exact recall@3, answer correctness, refusal accuracy, citation coverage.
- Runner komparatif tiga mode: dense-only, hybrid tanpa rerank, hybrid + rerank.
- Engine native deterministik dan opsi `--engine ragas`.
- Gate kualitas otomatis pada `TEST_PLAN_STRATEGY.md` §6.

---

## 4. Hasil Benchmark

Konfigurasi: 20 pertanyaan, `top_k=4`, embedder lokal 1536 dimensi, vector
store `local-numpy`, reranker `lexical`, tanpa LLM eksternal. Angka berlaku
untuk konfigurasi tersebut dan tidak boleh diklaim sebagai angka produksi
dengan OpenAI/Pinecone tanpa pengukuran ulang.

| Metrik | A: Dense-only | B0: Hybrid RRF | B: Hybrid + Rerank | Selisih B−A |
|---|---:|---:|---:|---:|
| `faithfulness` | 0,7778 | 1,000 | 1,000 | +0,2222 |
| `answer_relevancy` | 0,2587 | 0,2967 | 0,2855 | +0,0268 |
| `context_precision` | 0,7809 | 0,9907 | 0,9861 | +0,2052 |
| `context_recall` | 0,8333 | 1,000 | 1,000 | +0,1667 |
| `sku_exact_match_recall_at_3` | 0,5714 | 1,000 | 1,000 | **+0,4286** |
| `answer_identifier_rate` | 0,7222 | 0,9444 | 0,9444 | +0,2222 |
| `refusal_accuracy` | 1,000 | 1,000 | 1,000 | 0,000 |
| `citation_coverage` | 0,7778 | 1,000 | 1,000 | +0,2222 |
| `answer_rate_positive` | 0,7778 | 1,000 | 1,000 | +0,2222 |
| `latency_p95_ms` | 1,55 | 1,04 | 1,40 | −0,15 |

Kesimpulan yang didukung data:

- Peningkatan terbesar ada pada **ketepatan pencarian kode SKU**: 57,14% → 100%.
- Context precision naik dari 0,7809 ke 0,9861; context recall dari 0,8333 ke
  1,000.
- `answer_relevancy` B (0,2855) lebih tinggi dari A (0,2587) tetapi sedikit
  lebih rendah dari B0 (0,2967); jawaban dengan reranker lebih ringkas,
  sehingga cosine terhadap pertanyaan sedikit turun. Metrik ini bukan gate
  rilis.
- Latensi p95 berada pada kisaran 1,0–1,6 ms pada korpus 81 chunk; perbedaan
  antar mode tidak material dan bukan pengukuran beban produksi.

Angka lengkap dan rincian per pertanyaan: `eval/benchmark_report.md` dan
`eval/benchmark_results.json`. Tabel tiga mode di atas konsisten dengan
`eval/benchmark_results.json` yang dihasilkan 12 Desember 2026 pukul 10.11 UTC.

---

## 5. Verifikasi Rilis

| Pemeriksaan | Hasil |
|---|---|
| Tes otomatis | **145 lulus**, 0 gagal, 0,76 detik |
| Unit | 106 |
| Integrasi | 39 |
| Dataset hash | `d911c75591753317` |
| Benchmark engine | `native`, top-k 4 |
| Gate G-01 s.d. G-11 | Lulus |
| Smoke API | `/health`, `/query`, `/evaluate`, `/ingest`, `/skus`, `/search` |
| Smoke UI | Tidak termasuk gate otomatis; panduan uji manual tersedia di runbook |
| Rollback indeks | Prosedur restore terdokumentasi; belum diuji pada produksi |

Perintah verifikasi:

```bash
python -m pytest -o addopts="" -q
python eval/run_ragas_benchmark.py
curl -s http://127.0.0.1:8000/api/v1/health | jq '{status, indexed_chunks}'
```

---

## 6. Perubahan Dokumentasi

Rilis ini menyertakan penulisan ulang dokumentasi agar sesuai kode aktual:

| Dokumen | Perubahan |
|---|---|
| `docs/03-technical/CODE_DOCUMENTATION.md` | Struktur modul, fungsi kunci, konvensi, panduan ekstensi |
| `docs/03-technical/API_DOCUMENTATION.md` | Seluruh endpoint, skema nyata, status code, contoh curl/httpx |
| `docs/03-technical/DEPLOYMENT_RUNBOOK.md` | Deployment, Pinecone, katalog, backup, monitoring, insiden |
| `docs/04-qa/TEST_PLAN_STRATEGY.md` | Strategi berlapis, gate, definisi metrik |
| `docs/04-qa/TEST_CASES_SCENARIOS.md` | 15 kasus uji rinci termasuk negatif dan injection |
| `docs/05-user-release/USER_MANUAL.md` | Panduan per peran dan FAQ |
| `README.md` | Ringkasan, diagram, benchmark, instalasi, indeks dokumen |

Koreksi angka yang beredar pada dokumentasi lama:

| Klaim lama | Nilai aktual |
|---|---|
| 1.233 chunk | **81 chunk** (40 SKU, 27 SOP, 14 regulasi) |
| 30 pertanyaan emas | **20 pertanyaan** |
| 44 tes | **145 tes** |
| `eval/results/benchmark.json` sebagai hasil utama | **`eval/benchmark_results.json`** |

Dokumentasi lama tidak dihapus tanpa alasan; isinya diganti karena tidak lagi
mencerminkan kode.

---

## 7. Masalah yang Diketahui

| ID | Severity | Deskripsi | Dampak | Mitigasi |
|---|---|---|---|---|
| OBS-01 | S3 | `/api/v1/eval/latest` membaca `eval/results/benchmark.json`, sedangkan runner menulis `eval/benchmark_results.json` | Endpoint legacy mengembalikan 404 pada instalasi baru | Gunakan `/evaluate`; perbaiki pada rilis berikutnya |
| OBS-02 | S3 | Tab “Metrik Evaluasi” mengharapkan skema benchmark lama | Panel dapat kosong | Gunakan `eval/benchmark_report.md` |
| OBS-03 | S3 | Volume Compose `rag_index` tidak dipakai kode (artefak di `/app/data`) | Indeks tidak persisten lewat volume tersebut | Ikuti runbook §5.3 |
| OBS-04 | S4 | `COHERE_API_KEY` diterima konfigurasi tetapi belum dipakai | Tidak ada efek | Jangan isi bila tidak diperlukan |

Batasan yang disengaja pada rilis ini:

- Tidak ada autentikasi API; hanya untuk jaringan internal.
- Tidak ada rate limiting.
- Tidak ada dukungan multi-tenant.
- Tidak ada pemrosesan gambar/diagram.
- Tidak ada data transaksional (harga, stok, PO).
- UI adalah demo, bukan aplikasi produksi berfitur lengkap.
- Cross-encoder neural belum diuji pada mesin tanpa unduhan model.

Tidak ada defect S1 atau S2 terbuka pada saat rilis.

---

## 8. Instalasi dan Peningkatan

### 8.1 Instalasi Baru

Salin repositori ke server pada `/opt/erp-hybrid-rag`, lalu jalankan:

```bash
cd /opt/erp-hybrid-rag
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python -m src.ingestion.indexer
uvicorn src.api.main:app --host 0.0.0.0 --port 8000
```

### 8.2 Docker

```bash
docker compose up --build -d
docker compose ps
```

### 8.3 Peningkatan dari Pra-rilis

Tidak ada versi publik sebelumnya. Bila Anda memakai build pra-rilis:

1. Backup `data/bm25_index.pkl`, `data/index_manifest.json`, dan
   `data/dense_index.npz`.
2. Perbarui kode dan `requirements.txt`.
3. Bandingkan `.env.example` dengan `.env`; tambahkan variabel baru bila ada.
4. Rebuild indeks: `python -m src.ingestion.indexer`.
5. Jalankan `pytest` dan benchmark.
6. Verifikasi `/health` dan lima pertanyaan emas.

Tidak ada migrasi database. Tidak ada perubahan format API yang memutus klien
karena ini rilis pertama.

---

## 9. Rollback

| Skenario | Tindakan |
|---|---|
| Kode bermasalah | Jalankan image/tag sebelumnya |
| Indeks buruk | Restore `bm25_index.pkl`, `dense_index.npz`, dan manifest dari backup |
| Konfigurasi salah | Restore `.env` dari backup |
| Pinecone bermasalah | Gunakan index lokal hanya bila artefak lokal tersedia dan sesuai embedder |

Prosedur lengkap: `docs/03-technical/DEPLOYMENT_RUNBOOK.md` §11.3.

---

## 10. Keamanan

- API tidak memiliki autentikasi; jangan diekspos ke internet.
- Audit log memuat pertanyaan hingga 160 karakter; perlakukan sebagai data
  internal.
- `bm25_index.pkl` memuat teks dokumen; backup harus dilindungi.
- Jangan memuat pickle dari sumber tidak tepercaya.
- Rotasi kredensial setiap 90 hari.
- Prompt injection ditolak sebelum retrieval, tetapi tetap pantau lonjakan pada
  audit.

---

## 11. Rencana Berikutnya

Prioritas yang belum dijadwalkan tanggalnya:

1. Perbaiki OBS-01, OBS-02, dan OBS-03.
2. Tambahkan autentikasi dan rate limiting.
3. Pisahkan konfigurasi LLM dari embedder agar kegagalan LLM tidak memaksa
   perubahan ruang vektor.
4. Dukung `COHERE_API_KEY` atau hapus dari konfigurasi.
5. Tambahkan tes beban dan uji multi-worker.
6. Perluas dataset emas dan uji dengan dokumen produksi nyata.
7. Tambahkan umpan balik pengguna pada UI.

Rencana ini bukan komitmen tanggal.

---

## 12. Artefak Rilis

| Artefak | Lokasi |
|---|---|
| Image Docker | `erp-hybrid-rag:1.0.0` |
| Indeks BM25 | `data/bm25_index.pkl` |
| Dense index lokal | `data/dense_index.npz` |
| Manifest | `data/index_manifest.json` |
| Benchmark | `eval/benchmark_results.json`, `eval/benchmark_report.md` |
| Dokumentasi teknis | `docs/03-technical/` |
| Dokumentasi QA | `docs/04-qa/` |
| Dokumentasi pengguna | `docs/05-user-release/` |
| Audit log | `logs/audit.jsonl` (runtime) |

Simpan artefak kode, korpus, indeks, dan konfigurasi sebagai satu unit. Jangan
mencampur indeks dari build berbeda dengan kode baru.
