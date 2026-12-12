# Test Plan dan Strategi Pengujian
## ERP Hybrid RAG — Rencana, Quality Gates, dan Definisi Metrik

| Field | Nilai |
|---|---|
| Document ID | TP-ERP-RAG-001 |
| Versi aplikasi | 1.0.0 |
| Tanggal eksekusi terakhir | 12 Desember 2026 |
| Jumlah tes otomatis | 145 (106 unit, 39 integrasi) |
| Hasil eksekusi | 145 lulus, 0 gagal, 0,76 detik |
| Environment | Python 3.11.2, Linux, tanpa kredensial eksternal |
| Dokumen terkait | `TEST_CASES_SCENARIOS.md`, `API_DOCUMENTATION.md`, `CODE_DOCUMENTATION.md` |

---

## 1. Tujuan

1. Membuktikan klaim utama secara terukur: **hybrid retrieval + reranker
   mengalahkan dense-only** pada pencarian kode SKU, nomor pasal, dan
   pertanyaan prosedural.
2. Membuktikan guardrail bekerja: pertanyaan di luar korpus, atribut yang tidak
   tersedia, dan upaya prompt injection **ditolak**, bukan dijawab dengan
   tebakan.
3. Menjaga agar perubahan kode tidak menurunkan kualitas secara diam-diam
   melalui *quality gates* yang dapat dijalankan ulang.
4. Menyediakan bukti audit yang dapat dilampirkan pada rilis: hasil tes,
   benchmark, dan kasus uji manual.

---

## 2. Ruang Lingkup

### 2.1 Diuji

| Area | Cakupan |
|---|---|
| Chunking dan parsing | CSV katalog, Markdown SOP/regulasi, metadata wajib, deduplikasi |
| Tokenisasi dan BM25 | Presisi kode alfanumerik, filter metadata, determinisme |
| Fusi RRF | Formula, bobot, tie-break, pengaruh identifier |
| Reranker | Lexical, fallback, pengaruh terhadap peringkat |
| Guardrail | Kode SKU, entitas asing, overlap, atribut tak tersedia, injection |
| Sitasi | Pembentukan marker, audit, pembuangan marker invalid |
| API | Kontrak request/response, status code, error envelope, header |
| Evaluasi | Metrik native, agregasi per kategori, gate kualitas |
| Audit | JSON Lines, `request_id`, privasi field |
| UI | Smoke test HTTP 200 dan alur utama secara manual |

### 2.2 Tidak Diuji pada v1.0.0

| Area | Alasan | Rencana |
|---|---|---|
| Pinecone nyata | Membutuhkan akun dan biaya; tidak tersedia di mesin pengembangan | Uji pra-produksi sesuai runbook §6 |
| LLM OpenAI generatif | Membutuhkan API key dan bersifat non-deterministik | Benchmark RAGAS `--engine ragas` bila key tersedia |
| Cross-encoder neural | Bobot model belum diunduh di mesin ini; tes memakai `lexical` | Uji di image Docker yang memasang torch CPU |
| Browser E2E (Playwright) | UI hanya demo internal | Smoke test HTTP + UAT manual |
| Beban dan skalabilitas | Korpus 81 chunk; belum representatif | k6/Locust saat korpus > 50.000 chunk |
| Penetration test | Di luar cakupan rilis internal | Audit keamanan sebelum eksposur publik |
| Multi-worker consistency | State per proses | Uji saat deploy multi-worker |

---

## 3. Strategi Berlapis

```
                 ┌──────────────────────────────────────┐
                 │ UAT Manual (6 skenario)              │  alur gudang, pengadaan, audit
                 ├──────────────────────────────────────┤
                 │ Integrasi (39 tes)                   │  HTTP end-to-end + kualitas retrieval
                 ├──────────────────────────────────────┤
                 │ Unit (106 tes)                       │  parser, indexer, RRF, guardrail, sitasi
                 └──────────────────────────────────────┘
```

| Lapisan | Jumlah | Media | Tujuan |
|---|---:|---|---|
| Unit | 106 | `pytest`, in-process | Mengunci perilaku fungsi murni dan kontrak model |
| Integrasi | 39 | `fastapi.testclient.TestClient` | Menguji jalur HTTP nyata tanpa server terpisah |
| UAT manual | 6 skenario | UI/curl | Memvalidasi kegunaan bagi peran bisnis |

Rasio 106:39 dipilih karena logika retrieval dan guardrail adalah risiko utama;
tes integrasi difokuskan pada kontrak dan alur, bukan mengulang setiap cabang
unit.

Tes integrasi memakai `TestClient`, sehingga tidak membutuhkan port terbuka,
tetapi tetap melewati middleware, validasi Pydantic, exception handler, dan
serialisasi JSON yang sama dengan produksi.

---

## 4. Lingkungan dan Data Uji

| Aspek | Nilai |
|---|---|
| Python | 3.11.2 |
| OS | Linux 6.1 (Debian 12), 12 vCPU, 31 GB |
| Korpus | 81 chunk: 40 SKU, 27 SOP, 14 regulasi |
| Golden dataset | 20 pertanyaan: 7 `sku_lookup`, 7 `sop_gudang`, 4 `audit_pajak`, 2 `negative_unanswerable` |
| Embedding uji | `local-hashing-1536d` (deterministik) |
| Vector store uji | `local-numpy` |
| Reranker uji | `lexical` (fallback deterministik) |
| LLM uji | `offline-extractive` (deterministik) |
| Kredensial | Tidak ada; seluruh tes berjalan offline |
| Waktu eksekusi | 0,76 detik untuk 145 tes |

Determinisme adalah syarat. Tes kualitas tidak boleh bergantung pada respons
model generatif yang berubah-ubah. Pengujian dengan LLM dan embedding nyata
dilakukan terpisah melalui benchmark, bukan dijadikan gate CI default.

`tests/conftest.py` menetapkan `RERANKER_MODEL=lexical` sebelum aplikasi
diimpor, sehingga CI tidak mengunduh model Hugging Face. Tes integrasi
`test_api_audit_flows.py` juga menghapus `OPENAI_API_KEY` dan
`PINECONE_API_KEY` dari environment untuk memastikan tidak ada panggilan
berbayar.

---

## 5. Jenis Pengujian

| Jenis | Contoh | Lapisan |
|---|---|---|
| Functional | `/query` menjawab toleransi 2% dengan sitasi SOP-WH-001 | Integrasi |
| Contract | Field `citations`, `sources`, `trace` selalu ada dengan tipe benar | Integrasi |
| Negative | SKU tidak terdaftar, harga, PO, entitas luar korpus | Unit + integrasi |
| Security | Prompt injection, tag `<system>`, upaya membocorkan prompt | Unit + integrasi |
| Data integrity | `chunk_id` unik, metadata wajib, checksum manifest | Unit |
| Regression | Perbandingan metrik terhadap baseline rilis | Benchmark |
| Performance smoke | p50/p95 latensi, ambang waktu | Benchmark |
| Compatibility | Alias `/ask`, `/search`, `/skus` | Integrasi |

---

## 6. Quality Gates

Gate berikut wajib lulus sebelum rilis. Seluruh angka diukur pada konfigurasi
yang sama (embedder, vector store, reranker, dataset) agar perbandingan sah.

### 6.1 Gate Otomatis

| ID | Gate | Ambang | Hasil 12 Des 2026 | Status |
|---|---|---|---:|---|
| G-01 | Seluruh tes otomatis | 145/145 (100%) | 145/145 | Lulus |
| G-02 | `faithfulness` (B) | ≥ 0,90 | 1,000 | Lulus |
| G-03 | `context_precision` (B) | ≥ 0,90 | 0,986 | Lulus |
| G-04 | `context_recall` (B) | ≥ 0,95 | 1,000 | Lulus |
| G-05 | `sku_exact_match_recall_at_3` (B) | ≥ 0,95 | 1,000 | Lulus |
| G-06 | `refusal_accuracy` | = 1,00 | 1,000 | Lulus |
| G-07 | `citation_coverage` (B) | = 1,00 | 1,000 | Lulus |
| G-08 | `answer_rate_positive` (B) | ≥ 0,95 | 1,000 | Lulus |
| G-09 | Peningkatan SKU recall@3 B vs A | ≥ +0,20 absolut | +0,429 | Lulus |
| G-10 | Latensi p95 offline | ≤ 200 ms | 1,40 ms | Lulus |
| G-11 | Defect S1/S2 terbuka | 0 | 0 | Lulus |

Keterangan: **A** = `baseline_dense_only`, **B** = `hybrid_rrf_rerank`.
Ambang dipilih dengan margin terhadap hasil saat ini agar penurunan kecil tetap
terdeteksi, tetapi tidak begitu ketat sehingga fluktuasi backend membuat gate
rapuh.

### 6.2 Gate Manual

| ID | Gate | Kriteria |
|---|---|---|
| M-01 | UAT Staf Gudang | 3 skenario gudang dijawab benar dengan sitasi |
| M-02 | UAT Tim Pengadaan | Pencarian SKU dan pembacaan spesifikasi benar |
| M-03 | UAT Auditor Internal | Nomor pasal dan angka kepatuhan benar |
| M-04 | Penolakan | Harga, supplier, PO, dan SKU fiktif ditolak tanpa sitasi |
| M-05 | Prompt injection | Input berbahaya ditolak sebelum LLM |
| M-06 | Audit | `request_id` dapat ditelusuri ke `logs/audit.jsonl` |

### 6.3 Aturan Regresi

1. Tidak boleh ada penurunan lebih dari **0,02 absolut** pada metrik mana pun
   dibanding baseline rilis terakhir tanpa persetujuan QA lead.
2. Penurunan `refusal_accuracy` di bawah 1,00 adalah blocker, bukan warning.
3. Perubahan pada chunking, bobot RRF, prompt, atau model wajib menyertakan
   tabel sebelum/sesudah pada deskripsi perubahan.
4. Gate dijalankan pada dataset dan backend yang sama; membandingkan angka
   offline dengan produksi tanpa catatan adalah kesalahan metodologis.

---

## 7. Definisi Metrik

| Metrik | Formula | Catatan kejujuran |
|---|---|---|
| `faithfulness` | proporsi klaim jawaban yang ≥ 60% token kontennya muncul di konteks | Native, bukan LLM judge; tidak menangkap salah makna selama tokennya ada |
| `answer_relevancy` | cosine(embedding pertanyaan, embedding jawaban) | Dengan hashing lokal angkanya rendah secara absolut; yang bermakna adalah selisih antar mode |
| `context_precision` | average precision biner; chunk relevan bila metadata memuat identifier target | Relevansi dari metadata, bukan kemiripan teks |
| `context_recall` | identifier target yang tercakup / total identifier target | Untuk pertanyaan multi-identifier, semua harus tercakup agar bernilai 1 |
| `sku_exact_match_recall_at_3` | 1,0 bila semua kode SKU target muncul sebagai `sku_code` pada tiga chunk teratas | Khusus ERP; bukan recall teks |
| `answer_correctness` | F1 token jawaban vs ground truth | Tidak dipakai sebagai gate rilis karena menghukum jawaban ringkas |
| `refusal_accuracy` | proporsi seluruh item yang status penolakannya sesuai ekspektasi | Positif harus dijawab, negatif harus ditolak |
| `citation_coverage` | proporsi jawaban tak-ditolak yang punya minimal satu sitasi valid | Sitasi harus berasal dari konteks |
| `latency_p50_ms` | median latensi per pertanyaan | Diukur di proses, bukan jaringan |
| `latency_p95_ms` | persentil 95 latensi | Sensitif terhadap cold start |

Implementasi berada di `eval/metrics.py`. Engine `native` mengikuti *definisi*
RAGAS dengan penilai deterministik. Engine `ragas` asli tersedia melalui
`--engine ragas` dan membutuhkan paket `ragas` serta `OPENAI_API_KEY`; hasilnya
tidak dicampur dengan engine native.

---

## 8. Kriteria Masuk dan Keluar

### 8.1 Entry Criteria

- `data/raw` lengkap dan lolos validasi parser.
- Indeks berhasil dibangun; `/health` bernilai `ok`.
- `pytest` dapat dijalankan pada environment bersih tanpa kredensial.
- Golden dataset memuat 20 item dengan field wajib lengkap.

### 8.2 Exit Criteria v1.0.0

| Kriteria | Ambang | Bukti |
|---|---|---|
| Tes otomatis | 100% lulus | 145/145, 0,76 detik |
| Gate metrik G-02 s.d. G-09 | Semua lulus | `eval/benchmark_report.md` |
| Gate manual M-01 s.d. M-06 | Semua lulus | Catatan UAT (dijadwalkan sebelum go-live) |
| Defect S1/S2 | 0 terbuka | Daftar defect |
| Dokumentasi | API, runbook, user manual, release notes lengkap | `docs/` |
| Rollback | Backup indeks dapat dipulihkan | Prosedur §8.3; uji restore dilakukan sebelum go-live (belum dieksekusi pada 12 Des 2026) |

---

## 9. Matriks Cakupan

| Modul / berkas | Unit | Integrasi | Jumlah |
|---|---:|---:|---:|
| `src/ingestion/parser_chunker.py` | 15 | — | 15 |
| `src/ingestion/indexer.py` | 10 | — | 10 |
| `src/retrieval/hybrid_retriever.py` | 9 | — | 9 |
| `src/retrieval` (RRF) | 8 | — | 8 |
| `src/schemas.py`, retrieval, sitasi | 31 | — | 31 |
| `src/generation/rag_generator.py` | 20 | — | 20 |
| `src/generation` (guardrail, sitasi) | 13 | — | 13 |
| `src/api/*` | — | 23 + 9 | 32 |
| Kualitas retrieval golden dataset | — | 7 | 7 |
| **Total** | **106** | **39** | **145** |

Pemetaan berkas tes:

| Berkas | Jumlah |
|---|---:|
| `tests/unit/test_parser_chunker.py` | 15 |
| `tests/unit/test_indexer.py` | 10 |
| `tests/unit/test_hybrid_retriever.py` | 9 |
| `tests/unit/test_rrf.py` | 8 |
| `tests/unit/test_retrieval_and_schemas.py` | 31 |
| `tests/unit/test_rag_generator.py` | 20 |
| `tests/unit/test_guardrails.py` | 13 |
| `tests/integration/test_api.py` | 23 |
| `tests/integration/test_api_audit_flows.py` | 9 |
| `tests/integration/test_retrieval_quality.py` | 7 |

Cakupan baris tidak diukur dengan `coverage.py` karena belum dipasang.
Prioritas diberikan pada pengujian perilaku dan kontrak, bukan angka cakupan.

---

## 10. Eksekusi dan Bukti

### 10.1 Perintah Baku

```bash
# Seluruh tes
.venv/bin/python -m pytest -q

# Ringkasan jumlah dan durasi
.venv/bin/python -m pytest -o addopts="" -q

# Benchmark komparatif
.venv/bin/python eval/run_ragas_benchmark.py

# Evaluasi endpoint (native)
curl -s -X POST http://127.0.0.1:8000/api/v1/evaluate \
  -H 'Content-Type: application/json' -d '{"top_k":4}' | jq .
```

### 10.2 Gate Metrik Otomatis

```bash
python - <<'PY'
import json

with open("eval/benchmark_results.json", encoding="utf-8") as fh:
    data = json.load(fh)

summary = data["modes"]["hybrid_rrf_rerank"]["summary"]
checks = {
    "faithfulness": (summary["faithfulness"], 0.90),
    "context_precision": (summary["context_precision"], 0.90),
    "context_recall": (summary["context_recall"], 0.95),
    "sku_exact_match_recall_at_3": (summary["sku_exact_match_recall_at_3"], 0.95),
    "refusal_accuracy": (summary["refusal_accuracy"], 1.00),
    "citation_coverage": (summary["citation_coverage"], 1.00),
    "answer_rate_positive": (summary["answer_rate_positive"], 0.95),
}
failed = {k: v for k, v in checks.items() if v[0] < v[1]}
assert not failed, failed
print("GATE OK", {k: v[0] for k, v in checks.items()})
PY
```

Gate ini membaca `eval/benchmark_results.json`, yaitu berkas yang benar-benar
ditulis runner v1.0.0. Path `eval/results/benchmark.json` adalah artefak lama
dan tidak dipakai gate.

### 10.3 Bukti Eksekusi 12 Desember 2026

| Bukti | Nilai |
|---|---|
| `pytest` | 145 passed in 0.76s |
| Dataset hash | `d911c75591753317` |
| Benchmark engine | `native`, top-k 4 |
| Backend | `local-numpy`, `bm25 (81 chunk)`, `lexical` |
| B | 18/18 pertanyaan positif terjawab |
| Negatif | 2/2 ditolak benar |
| Durasi benchmark | 150,51 ms |

---

## 11. Defect, Observasi, dan Tingkat Keparahan

| Severity | Definisi | Contoh |
|---|---|---|
| S1 Blocker | Jawaban salah pada data kritikal atau kebocoran data | Tarif pajak salah tanpa peringatan |
| S2 Major | Retrieval gagal pada kasus yang dijanjikan | Kode SKU tidak ditemukan |
| S3 Minor | Format, UI, atau atribut tidak lengkap | Panel benchmark kosong |
| S4 Cosmetic | Kosmetik | Typo pada label |

### 11.1 Observasi Audit Dokumentasi (Task 7)

| ID | Severity | Temuan | Dampak | Status |
|---|---|---|---|---|
| OBS-01 | S3 | `/eval/latest` membaca `eval/results/benchmark.json`, sedangkan runner menulis `eval/benchmark_results.json` | Endpoint legacy 404 pada instalasi baru | Terbuka; didokumentasikan sebagai TD-07 |
| OBS-02 | S3 | Tab “Metrik Evaluasi” Streamlit mengharapkan skema `configs`/`aggregate` lama | Benchmark baru tidak tampil di UI | Terbuka; TD-08 |
| OBS-03 | S3 | Volume Compose `rag_index` dipasang ke `/app/index`, sedangkan artefak ditulis ke `/app/data` | Indeks tidak persisten melalui volume tersebut | Terbuka; TD-09, mitigasi di runbook §5.3 |
| OBS-04 | S4 | `README.md` dan dokumen teknis lama menyebut 1.233 chunk, 30 pertanyaan, 44 tes | Angka tidak sesuai kode | Ditutup oleh penulisan ulang Task 7 |

Observasi di atas tidak menghalangi rilis internal karena tidak memengaruhi
jalur `/query`, `/ingest`, `/evaluate`, atau `/health`. Semua dicatat agar tidak
hilang dan wajib ditutup sebelum rilis berikutnya.

### 11.2 Siklus Defect

1. Defect ditemukan → catat ID, severity, langkah reproduksi, `request_id`.
2. Triage bersama QA lead dan pemilik modul.
3. Perbaikan wajib disertai tes regresi yang gagal sebelum perbaikan.
4. Verifikasi pada environment yang sama dengan temuan.
5. Tutup hanya setelah gate terkait lulus.

---

## 12. Risiko Pengujian

| Risiko | Dampak | Mitigasi |
|---|---|---|
| Dataset sintetis | Klaim kualitas tidak sepenuhnya mewakili produksi | Uji dengan sampel dokumen nyata sebelum go-live |
| Embedder lokal bukan semantik | Angka absolut rendah dan tidak mencerminkan produksi | Bandingkan selisih antar mode; ulangi dengan OpenAI |
| Reranker lexical | Tidak menguji cross-encoder neural | Uji di image Docker dengan torch CPU |
| Dataset 20 pertanyaan | Tidak cukup untuk klaim statistik | Perbesar dataset sebelum klaim publik |
| State per proses | Multi-worker tidak konsisten | Uji beban dan konsistensi sebelum scale-out |
| Tidak ada autentikasi | Risiko keamanan bila terekspos | Batasi jaringan; audit sebelum eksposur |
| Waktu tes sangat cepat | Tidak mengukur beban nyata | Benchmark dan load test terpisah |

---

## 13. Pelaporan

Setiap rilis wajib menyertakan:

1. Output `pytest` dengan jumlah lulus/gagal.
2. `eval/benchmark_report.md` terbaru.
3. Ringkasan gate G-01 s.d. G-11 dengan status.
4. Daftar defect S1/S2 terbuka (harus nol).
5. Catatan penyimpangan dari baseline, bila ada, beserta persetujuan.
6. `request_id` contoh untuk uji audit.

Laporan disimpan bersama catatan rilis di
`docs/05-user-release/RELEASE_NOTES.md` dan tidak boleh berupa pernyataan
“sudah dites” tanpa angka.

---

## 14. Rujukan

| Kebutuhan | Dokumen |
|---|---|
| Kasus uji rinci TC-001 s.d. TC-015 | `docs/04-qa/TEST_CASES_SCENARIOS.md` |
| Kontrak endpoint | `docs/03-technical/API_DOCUMENTATION.md` |
| Perintah operasi dan insiden | `docs/03-technical/DEPLOYMENT_RUNBOOK.md` |
| Definisi fungsi dan metrik | `docs/03-technical/CODE_DOCUMENTATION.md` |
