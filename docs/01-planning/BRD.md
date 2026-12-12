# Business Requirements Document (BRD)

## Sistem RAG Hibrida untuk Katalog SKU, SOP Gudang, dan Audit ERP

| Atribut | Nilai |
|---|---|
| Document ID | BRD-ERP-RAG-001 |
| Versi | 2.0 |
| Tanggal | 12 Desember 2026 |
| Status | Baseline terkendali — disetujui untuk pilot internal |
| Pemilik dokumen | Head of Supply Chain & Finance |
| Penyusun | Principal AI Engineer dan QA Lead |
| Dokumen terkait | SRS-ERP-RAG-001, PLAN-ERP-RAG-001 |
| Klasifikasi | Internal — tidak memuat data pribadi atau kredensial |

---

## 1. Ringkasan Eksekutif

PT Nusantara Distribusi Teknik mengoperasikan tiga lokasi gudang (WH-JKT, WH-SBY,
WH-MDN) dengan pengetahuan operasional yang tersebar pada tiga jenis sumber:
katalog SKU pada modul inventaris, SOP penerimaan dan retur barang, serta
regulasi pajak dan audit internal. Pertanyaan operasional sehari-hari — "berapa
toleransi selisih kuantitas?", "kapan batas retur kerusakan tersembunyi?",
"berapa lama pajak masukan dapat dikreditkan?" — sebenarnya sudah terjawab di
dokumen tersebut, tetapi tidak dapat ditemukan cepat oleh staf lapangan.

Kegagalan utama bukan kekurangan dokumen, melainkan **kegagalan akses dan
kegagalan presisi**. Pencarian vektor murni memahami makna kalimat, tetapi tidak
menjamin kecocokan kode `SKU-ELC-8849-B` dengan `SKU-ELC-8849-C`; kedua kode
hampir identik secara semantik namun merujuk barang berbeda. Dampaknya adalah
salah ambil barang, selisih pencatatan stok, interpretasi SOP yang berbeda antar
shift, dan risiko temuan audit pajak karena ambang otorisasi tidak dipahami.

Proyek ini membangun sistem tanya-jawab **read-only** di atas korpus ERP dengan
tiga prinsip yang tidak boleh dikompromikan:

1. **Hybrid retrieval** — pencarian dense (embedding) digabung dengan BM25
   (leksikal) memakai weighted Reciprocal Rank Fusion, lalu diurutkan ulang
   dengan cross-encoder.
2. **Grounded generation** — setiap klaim wajib membawa sitasi kode SKU, bagian
   SOP, atau nomor pasal yang benar-benar ada pada konteks.
3. **Refusal by design** — bila bukti tidak ada, skor kepercayaan rendah, atau
   pertanyaan mengandung upaya prompt injection, sistem menolak menjawab dan
   menyatakan data tidak ditemukan.

Hasil pengukuran pada korpus pilot (40 SKU, 2 SOP, 1 regulasi, 81 chunk,
20 pertanyaan emas) menunjukkan perbaikan yang dapat direproduksi:

| Indikator | Dense-only (A) | Hybrid + RRF + reranker (B) |
|---|---:|---:|
| SKU exact recall@3 | 57,1% | **100%** |
| Context recall | 83,3% | **100%** |
| Context precision | 78,1% | **98,6%** |
| Pertanyaan berjawaban yang berhasil dijawab | 14/18 | **18/18** |
| Penolakan benar pada pertanyaan negatif | 2/2 | **2/2** |
| Latency p95 offline | 1,0 ms | **1,42 ms** |

Seluruh 145 tes otomatis lulus. Angka di atas dihasilkan oleh engine evaluasi
native yang deterministik; validasi dengan LLM judge RAGAS menjadi gerbang
sebelum pilot produksi (lihat §11).

---

## 2. Latar Belakang Operasional

### 2.1 Konteks korpus pilot

Dokumen ini memakai korpus pilot yang disiapkan khusus untuk membuktikan desain.
Korpus tersebut **bukan** salinan data produksi dan tidak memuat data pribadi,
harga aktual, atau rahasia dagang.

| Sumber | Isi | Volume pada pilot | Chunk terindeks |
|---|---|---:|---:|
| `data/raw/katalog_sku.csv` | 40 SKU, 7 kategori, 36 aktif dan 4 tidak aktif, lokasi WH-JKT/WH-SBY/WH-MDN | 40 baris | 40 |
| `data/raw/sop_gudang_penerimaan_retur.md` | SOP-WH-001 v3.2 (efektif 15 Januari 2026) dan SOP-WH-002 v2.1 (efektif 1 Februari 2026) | 2 dokumen | 27 |
| `data/raw/regulasi_pajak_audit_erp.md` | REG-PJK-2026 v1.4 (efektif 1 Maret 2026), Pasal 12, 18, 22, 25, dan 27 | 1 dokumen | 14 |
| **Total** | | **3 file** | **81** |

Kategori SKU: Elektronika Industri (8), Mekanikal (7), Instrumentasi (6),
Otomasi (6), Kelistrikan (5), Perkakas (4), dan Bahan Habis Pakai (4).
Sebaran lokasi: WH-JKT 23 SKU, WH-SBY 10 SKU, WH-MDN 7 SKU.

Pada produksi, korpus dapat diperluas menjadi ribuan SKU dan ratusan dokumen.
Arsitektur index tidak berubah: Pinecone Serverless menangani dense index,
BM25 dibangun ulang dari korpus yang sama, dan `manifest` mencatat dimensi,
backend, jumlah chunk, serta checksum file sumber.

### 2.2 Masalah operasional yang diselesaikan

| ID | Gejala di lapangan | Akar masalah | Dampak bisnis |
|---|---|---|---|
| M-01 | Staf salah mengambil varian barang yang kodenya berbeda satu karakter | Pencarian `LIKE` dan pencarian vektor tidak memaksa kecocokan kode persis | Salah kirim, retur internal, selisih stok |
| M-02 | Waktu mencari jawaban SOP 4–15 menit; staf bertanya ke supervisor | SOP berupa dokumen panjang; tidak ada indeks per bagian | Aktivitas terhenti, keputusan tidak konsisten antar shift |
| M-03 | Interpretasi ambang otorisasi berbeda-beda | Regulasi dibaca sebagai satu dokumen; nomor pasal tidak dapat dicari | Risiko temuan audit dan sanksi |
| M-04 | Selisih stok ditemukan setelah opname, bukan saat penerimaan | Toleransi 2%, AQL, dan batas GRN tidak dipahami pada titik kerja | Koreksi manual, biaya rekonsiliasi |
| M-05 | Pengguna menerima jawaban yang terdengar meyakinkan tetapi tidak bersumber | Chatbot generatif cenderung menjawab walau konteks tidak mendukung | Keputusan salah, hilangnya kepercayaan |

### 2.3 Bukti bahwa dense-only tidak cukup

Benchmark membandingkan konfigurasi yang sama pada 20 pertanyaan emas. Pada
mode dense-only, empat dari 18 pertanyaan berjawaban tidak dapat dijawab karena
guardrail menolak konteks yang tidak memuat kode SKU target. Tiga kegagalan
terbesar berada pada pertanyaan yang menyebut kode persis:

- Q01 — `SKU-ELC-8849-B` tidak masuk tiga chunk teratas.
- Q02 — perbandingan `SKU-ELC-8849-B` dan `SKU-ELC-8849-C` kehilangan salah satu kode.
- Q04 — status aktif `SKU-ELC-7720-B` tidak menemukan chunk yang tepat.

Setelah BM25, RRF berbobot, dan sumber fusi identifier ditambahkan, seluruh
18 pertanyaan berjawaban berhasil dijawab dan seluruh kode SKU target muncul
di metadata tiga chunk teratas. Ini menunjukkan bahwa masalah bisnis M-01
tidak dapat diselesaikan hanya dengan mengganti model embedding yang lebih besar.

### 2.4 Mengapa diselesaikan sekarang

1. Korpus dan aturan operasional sudah tersedia dalam format teks, sehingga
   proyek dapat dimulai tanpa program digitalisasi besar.
2. Biaya model embedding dan serverless vector database sudah cukup rendah
   untuk pilot, sementara risiko temuan audit tetap tinggi.
3. Pola kegagalan dense-only telah diukur, sehingga investasi tambahan
   (BM25, RRF, reranker) dapat dipertanggungjawabkan secara kuantitatif.
4. Regulasi dan SOP memiliki siklus revisi; tanpa index berversi, pengetahuan
   yang dipakai staf akan cepat kedaluwarsa.

---

## 3. Tujuan Bisnis dan KPI

### 3.1 Tujuan bisnis

| ID | Tujuan bisnis | Hasil yang diharapkan |
|---|---|---|
| BO-01 | Mempercepat akses pengetahuan operasional | Waktu menjawab pertanyaan SOP turun signifikan dibanding pencarian manual |
| BO-02 | Menjamin ketepatan identifikasi barang | Kode SKU yang diminta selalu ditemukan, bukan kode tetangga |
| BO-03 | Menekan halusinasi | Hampir seluruh klaim didukung konteks; sistem menolak bila tidak ada bukti |
| BO-04 | Menjaga ketertelusuran | Setiap jawaban memiliki sitasi yang dapat diperiksa dan jejak skor |
| BO-05 | Menjaga pengalaman pengguna | Respons cepat pada jalur retrieval; latency produksi terkendali |
| BO-06 | Mengurangi risiko audit | Jawaban menyebut pasal/SOP yang benar dan dapat diaudit ulang |
| BO-07 | Menyediakan dasar evaluasi berkelanjutan | Perubahan retrieval diuji pada dataset emas sebelum rilis |

### 3.2 Tabel KPI terukur

Baseline proses yang bertanda "asumsi pilot" belum diukur pada organisasi nyata;
angka tersebut ditetapkan sebagai hipotesis yang wajib divalidasi pada UAT.
Baseline teknis diambil dari benchmark yang dapat dijalankan ulang.

| ID | KPI | Definisi operasional | Baseline | Target | Capaian saat ini | Cara ukur |
|---|---|---|---:|---:|---:|---|
| KPI-01 | Waktu pencarian SOP | Median waktu dari pertanyaan sampai jawaban terbaca | 4 menit (asumsi pilot) | ≤ 1,2 menit (turun ≥70%) | Belum diukur di UAT; komponen mesin 1,16 ms p50 | Timer observasi tugas pada UAT 20 pengguna |
| KPI-02 | Akurasi exact-match SKU | Persentase pertanyaan SKU yang kode targetnya ada di metadata 3 chunk teratas | 57,1% (dense-only) | ≥ 95% | **100%** (7/7 pertanyaan SKU) | `sku_exact_match_recall_at_3` pada benchmark |
| KPI-03 | Tingkat halusinasi | Persentase klaim jawaban yang tidak didukung konteks | Tidak terukur pada dense-only | < 2% | **0%** pada 18 jawaban (faithfulness 1,000) | Audit klaim + faithfulness engine native; validasi RAGAS |
| KPI-04 | Kepatuhan sitasi | Persentase jawaban non-penolakan dengan ≥1 sitasi valid | Tidak terukur | 100% | **100%** | `citation_coverage` dan audit `citations.py` |
| KPI-05 | Latency p95 | Persentil ke-95 waktu retrieval + generasi | 1,0 ms offline (A) | ≤ 2.000 ms produksi; ≤ 100 ms offline | **1,42 ms** offline (B) | `latency_p95_ms` benchmark; APM produksi |
| KPI-06 | Akurasi penolakan | Persentase pertanyaan negatif yang ditolak | Tidak terukur | 100% | **100%** (2/2) | `refusal_accuracy` benchmark + tes integrasi |
| KPI-07 | Temuan audit Mayor | Jumlah temuan Mayor per semester yang berkaitan dengan salah tafsir SOP/pajak | Baseline organisasi belum tersedia | Turun ≥50% dalam 2 semester | Outcome pasca-deployment | Audit internal semesteran |

### 3.3 Definisi metrik yang dipakai

- **Exact-match SKU**: kecocokan `sku_code` pada metadata chunk, bukan kemiripan
  teks. Kode harus sama persis setelah normalisasi huruf besar.
- **Faithfulness**: proporsi klaim jawaban yang tumpang tindih tokennya minimal
  0,6 dengan konteks yang dikirim ke model.
- **Context recall**: proporsi identifier target (SKU, ID SOP, atau pasal) yang
  tercakup sedikitnya satu chunk hasil retrieval.
- **Context precision**: average precision biner atas chunk yang memuat
  identifier target.
- **Halusinasi**: klaim faktual yang tidak dapat dipetakan ke konteks atau
  sitasi yang tidak valid. Klaim yang tidak didukung tidak boleh lolos ke
  pengguna; jika tidak ada sitasi valid, jawaban diganti penolakan.

### 3.4 Tata kelola KPI

1. Benchmark dijalankan pada setiap perubahan retrieval, prompt, atau dataset.
2. Hasil disimpan sebagai `eval/benchmark_results.json` dan
   `eval/benchmark_report.md`, bukan hanya ditulis di beranda proyek.
3. Penurunan KPI-02 di bawah 95% atau KPI-03 di atas 2% memblokir rilis.
4. KPI-01 dan KPI-07 diukur pada pilot operasional, bukan pada unit test.
5. Angka pada dokumen ini hanya sah untuk konfigurasi yang tercatat pada
   `meta.engine`, `meta.backends`, dan checksum dataset di laporan benchmark.

---

## 4. Ruang Lingkup

### 4.1 In-Scope

1. **Ingesti katalog SKU** dari CSV: satu baris SKU menjadi satu chunk utuh agar
   kode, spesifikasi, satuan, lokasi rak, dan status tidak terpotong.
2. **Ingesti dokumen Markdown** SOP dan regulasi dengan pemotongan berbasis
   heading/pasal, metadata `source_doc`, `section_ref`, dan `effective_date`.
3. **Pembangunan dua indeks**: dense (Pinecone Serverless atau numpy lokal) dan
   sparse BM25 (`rank_bm25.BM25Okapi`) dengan tokenizer yang mempertahankan
   tanda hubung kode SKU.
4. **Hybrid retrieval**: dense + BM25 + weighted RRF + sumber fusi identifier +
   cross-encoder reranker, dengan fallback lexical yang deterministik.
5. **Filter metadata**: `doc_type`, `sku_code`, `source_doc`, dan
   `effective_date_gte` pada lapisan retrieval; API v1.0 mengekspos `doc_type`
   dan `sku_code`.
6. **Jawaban bersitasi** dalam Bahasa Indonesia dengan penanda `[SKU-…]`,
   `[SOP-… §…]`, atau `[REG-PJK-2026 Pasal …]`.
7. **Guardrail penolakan** untuk konteks kosong, kode SKU tidak terdaftar,
   atribut yang tidak ada di korpus, skor reranker rendah, dan prompt injection.
8. **REST API** `/api/v1/ingest`, `/query`, `/evaluate`, `/health` beserta
   envelope error terstruktur, request ID, dan audit log JSON Lines.
9. **UI Streamlit** untuk pertanyaan, filter, kartu jawaban, status kepercayaan,
   panel sitasi, tabel empat skor, evaluasi cepat, dan penjelajahan korpus.
10. **Evaluasi komparatif** dense-only vs hybrid + reranker dengan metrik RAGAS
    dan metrik ERP `sku_exact_match_recall_at_3`.
11. **Pengujian otomatis** unit dan integrasi yang berjalan offline.
12. **Dokumentasi SDLC** dari BRD sampai release notes.

### 4.2 Out-of-Scope

| Area | Alasan dikeluarkan |
|---|---|
| Penulisan transaksi ERP (GRN, retur, adjustment, jurnal) | Sistem bersifat read-only; write path memerlukan kontrol otorisasi dan audit finansial terpisah |
| OCR PDF hasil scan | Kualitas OCR dan tata letak tabel memerlukan pipeline tersendiri; korpus pilot berupa teks/Markdown/CSV |
| Autentikasi dan otorisasi per peran | Pilot berjalan di jaringan internal; RBAC/SSO masuk roadmap v1.1 |
| Multi-tenant atau multi-perusahaan | Satu index dan satu namespace untuk satu organisasi |
| Pelaporan e-Faktur dan rekonsiliasi pajak otomatis | Di luar lingkup tanya-jawab pengetahuan |
| Aplikasi mobile native | UI web responsif sudah memadai untuk pilot |
| Terjemahan bahasa selain Indonesia | Korpus dan pengguna utama berbahasa Indonesia |
| Sinkronisasi real-time dengan ERP | Ingesti dijalankan manual/terjadwal melalui endpoint atau CLI |
| Fine-tuning model bahasa | Guardrail dan retrieval dinilai cukup; fine-tuning menambah biaya dan risiko regresi |

### 4.3 Batas sistem dengan ERP

Sistem tidak pernah menulis ke ERP. Semua data masuk melalui file di
`data/raw/` atau endpoint `/ingest`; semua data keluar berupa jawaban, sitasi,
skor, dan log audit. Keputusan transaksi tetap dilakukan pengguna pada ERP.

---

## 5. Stakeholder

| ID | Peran | Kepentingan utama | Tanggung jawab pada proyek | Tingkat keterlibatan |
|---|---|---|---|---|
| ST-01 | Head of Supply Chain & Finance | Akurasi informasi, kepatuhan audit, efisiensi | Sponsor, menyetujui KPI dan go-live | Akuntabel |
| ST-02 | Kepala Gudang | Kepatuhan SOP penerimaan/retur | Validasi aturan bisnis, UAT skenario gudang | Konsultasi |
| ST-03 | QA Incoming | Toleransi selisih, AQL, karantina | Validasi jawaban SOP dan ambang | Konsultasi |
| ST-04 | Finance/ Tax | Pengkreditan pajak, retensi dokumen, otorisasi write-off | Validasi pasal dan angka | Konsultasi |
| ST-05 | Internal Audit | Ketertelusuran dan bukti | Menguji sampel jawaban dan audit log | Konsultasi |
| ST-06 | Staf gudang dan procurement | Jawaban cepat dan benar | Pengguna akhir, memberi umpan balik UAT | Diberi informasi |
| ST-07 | Principal AI Engineer | Arsitektur, implementasi, evaluasi | Membangun dan memelihara sistem | Bertanggung jawab |
| ST-08 | QA Lead | Kualitas rilis, skenario uji | Menyusun tes, menjalankan regresi, menyetujui rilis | Bertanggung jawab |
| ST-09 | IT Operations | Deployment, jaringan, observability | Menyediakan runtime, memantau health | Diberi informasi |

### 5.1 RACI ringkas

| Aktivitas | Sponsor | Kepala Gudang | Finance | QA Lead | AI Engineer | IT Ops |
|---|---|---|---|---|---|---|
| Prioritas bisnis dan KPI | A | C | C | I | I | I |
| Aturan SOP dan toleransi | I | A/R | C | C | I | I |
| Aturan pajak dan audit | I | C | A/R | C | I | I |
| Arsitektur dan implementasi | I | I | I | C | A/R | I |
| Dataset emas dan pengujian | I | C | C | A/R | C | I |
| UAT operasional | A | R | C | R | C | I |
| Deployment dan monitoring | I | I | I | C | R | A/R |
| Persetujuan rilis | A | C | C | R | R | C |

Keterangan: R = Responsible, A = Accountable, C = Consulted, I = Informed.

---

## 6. Proses Bisnis As-Is dan To-Be

### 6.1 As-Is

| Langkah | Aktivitas saat ini | Pelaku | Waktu | Masalah |
|---|---|---|---|---|
| A-1 | Pertanyaan muncul di area penerimaan/retur | Staf gudang | 0 menit | Pertanyaan tidak tercatat |
| A-2 | Mencari file SOP di folder bersama atau grup chat | Staf gudang | 1–5 menit | Versi file tidak jelas |
| A-3 | Membaca dokumen 5–12 halaman untuk menemukan satu angka | Staf gudang | 2–8 menit | Bagian yang relevan sulit ditemukan |
| A-4 | Menanyakan interpretasi ke supervisor jika ragu | Staf dan supervisor | 1–10 menit | Bergantung kehadiran supervisor |
| A-5 | Menerapkan jawaban pada transaksi ERP | Staf gudang | 1–2 menit | Tidak ada catatan sumber |
| A-6 | Menemukan kesalahan saat opname/audit | Auditor | Mingguan/bulanan | Koreksi mahal, temuan berulang |

Total waktu yang dialami pengguna: **4–15 menit per pertanyaan**, dengan variasi
antar shift dan tanpa jejak sumber yang dapat diaudit.

### 6.2 To-Be

| Langkah | Aktivitas dengan sistem | Pelaku | Waktu target | Kontrol |
|---|---|---|---|---|
| T-1 | Mengajukan pertanyaan bahasa Indonesia melalui UI atau API | Staf gudang | < 10 detik | Input disanitasi; indikasi injection ditolak |
| T-2 | Memilih filter opsional (`doc_type`, `sku_code`) | Staf gudang | < 5 detik | Filter diterapkan pada dense dan BM25 |
| T-3 | Sistem menjalankan dense + BM25 + RRF + reranker | Sistem | < 100 ms offline | Trace skor disimpan |
| T-4 | Guardrail memeriksa konteks, kode, atribut, dan kepercayaan | Sistem | < 10 ms | Menolak bila bukti tidak cukup |
| T-5 | LLM menyusun jawaban hanya dari konteks | Sistem | Tergantung provider | Prompt anti-halusinasi; temperature 0 |
| T-6 | Audit sitasi memvalidasi setiap marker | Sistem | < 5 ms | Marker invalid dibuang; tanpa sitasi → tolak |
| T-7 | Pengguna membaca jawaban, sitasi, dan status kepercayaan | Staf gudang | < 60 detik | Panel sumber dan tabel skor tersedia |
| T-8 | Keputusan operasional dijalankan; log audit tersimpan | Staf/auditor | Sesuai proses | `logs/audit.jsonl` dengan request ID |

### 6.3 Perbandingan proses

| Aspek | As-Is | To-Be |
|---|---|---|
| Waktu pencarian | 4–15 menit | Target ≤1,2 menit; komponen mesin 1,16 ms p50 |
| Konsistensi jawaban | Bergantung shift/supervisor | Satu prompt, satu korpus, satu guardrail |
| Ketertelusuran | Tidak ada | Sitasi per klaim + trace skor + audit log |
| Penanganan kode SKU | Pencarian `LIKE`/vektor rawan tertukar | BM25 + identifier fusion + exact metadata |
| Pertanyaan di luar korpus | Dijawab dengan tebakan | Ditolak eksplisit |
| Perubahan SOP | File baru beredar tanpa kontrol | Rebuild index + `effective_date` + manifest |

### 6.4 Aturan bisnis yang harus dipatuhi sistem

| ID | Aturan | Nilai/ketentuan | Sumber | Perilaku sistem |
|---|---|---|---|---|
| BR-01 | Toleransi selisih kuantitas penerimaan | 2% dari kuantitas Surat Jalan | SOP-WH-001 Bagian 7 | Jawaban menyebut 2% dan konsekuensi di atas 2% |
| BR-02 | Inspeksi lot besar | AQL 2.5, general inspection level II untuk lot >150 pcs | SOP-WH-001 Bagian 6 | Jawaban menyebut AQL 2.5 dan ambang 150 pcs |
| BR-03 | Posting GRN | ≤4 jam kerja setelah pemeriksaan fisik | SOP-WH-001 Bagian 8 | Jawaban menyebut 4 jam kerja |
| BR-04 | Putaway | ≤24 jam setelah GRN diposting | SOP-WH-001 Bagian 8 | Jawaban menyebut 24 jam |
| BR-05 | Retur kerusakan tersembunyi | ≤7 hari kalender sejak GRN | SOP-WH-002 Bagian 4 | Jawaban menyebut 7 hari kalender |
| BR-06 | Karantina | 14 hari, perpanjangan 7 hari, maksimum 21 hari | SOP-WH-002 Bagian 7 | Jawaban menyebut 14/7/21 hari |
| BR-07 | Toleransi stock opname | 0,5% nilai persediaan per gudang per periode, maksimum Rp10.000.000 | REG-PJK-2026 Pasal 18 Ayat 1 | Jawaban menyebut kedua batas |
| BR-08 | Otorisasi write-off | Sesuai nilai buku dan matriks otorisasi | REG-PJK-2026 Pasal 22 | Jawaban menyebut pihak yang berwenang |
| BR-09 | Pengkreditan pajak masukan | ≤3 bulan setelah berakhirnya masa pajak | REG-PJK-2026 Pasal 12 Ayat 3 | Jawaban menyebut 3 bulan |
| BR-10 | Retensi dokumen | Minimal 10 tahun | REG-PJK-2026 Pasal 25 Ayat 1 | Jawaban menyebut 10 tahun |

---

## 7. Kebutuhan Bisnis (MoSCoW)

| ID | Kebutuhan bisnis | Prioritas | Kriteria sukses | Terkait |
|---|---|---|---|---|
| BRQ-01 | Menemukan SKU dari kode lengkap atau deskripsi | Must | Exact recall@3 ≥95%; kode target muncul di jawaban/sitasi | KPI-02 |
| BRQ-02 | Menjawab prosedur SOP berdasarkan bagian yang tepat | Must | Sitasi menunjuk SOP dan bagian yang memuat angka | KPI-04 |
| BRQ-03 | Menjawab aturan pajak/audit beserta pasal | Must | Angka dan nomor pasal konsisten dengan REG-PJK-2026 | KPI-06 |
| BRQ-04 | Menolak pertanyaan yang tidak ada di korpus | Must | Tidak ada jawaban spekulatif pada pertanyaan negatif | KPI-06 |
| BRQ-05 | Setiap klaim dapat ditelusuri | Must | 100% jawaban non-penolakan memiliki sitasi valid | KPI-04 |
| BRQ-06 | Menampilkan empat skor retrieval | Should | UI menampilkan Vector, BM25, RRF, dan Reranker | KPI-05 |
| BRQ-07 | Evaluasi kualitas dapat diulang | Should | Benchmark menghasilkan JSON + Markdown dengan checksum dataset | KPI-02, KPI-03 |
| BRQ-08 | Deployment mandiri | Could | `docker compose up` menjalankan API dan UI | Out-of-scope verifikasi runtime di VM |
| BRQ-09 | Umpan balik pengguna | Won't (v1.0) | Direncanakan v1.1 | — |
| BRQ-10 | Multi-bahasa | Won't (v1.0) | Direncanakan setelah pilot | — |

---

## 8. Manfaat dan Estimasi ROI

### 8.1 Asumsi yang dinyatakan terbuka

- Populasi pengguna pilot: 25 staf gudang, QA, procurement, dan finance.
- Frekuensi: rata-rata 3 pencarian pengetahuan per pengguna per hari.
- Waktu manual: 4 menit; waktu dengan sistem: 30 detik; penghematan 3,5 menit.
- Hari kerja efektif: 22 hari per bulan.
- Tidak ada biaya lisensi per pengguna; biaya marginal adalah panggilan LLM,
  embedding, dan Pinecone.

Perhitungan:

- 25 pengguna × 3 pencarian × 3,5 menit = 262,5 menit/hari = **4,4 jam/hari**.
- 4,4 jam × 22 hari = **96,3 jam/bulan**, setara sekitar **0,55 FTE**.
- Penghematan finansial bergantung pada tarif tenaga kerja dan belum dimasukkan
  sebagai klaim nominal pada dokumen ini.

### 8.2 Manfaat kualitatif

1. Pengetahuan operasional menjadi aset yang dapat diuji, bukan bergantung pada
   ingatan supervisor.
2. Setiap jawaban memiliki jejak sumber dan skor, sehingga audit dapat
   mereproduksi keputusan.
3. Perubahan SOP/regulasi dapat dilacak melalui `effective_date`, checksum, dan
   manifest index.
4. Penolakan eksplisit lebih jujur daripada jawaban yang tampak meyakinkan
   tetapi salah.

---

## 9. Matriks Risiko Bisnis

Skor = probabilitas (1–3) × dampak (1–3). Pemilik risiko adalah peran, bukan
individu, agar tidak bergantung pada satu orang.

| ID | Risiko | Prob. | Dampak | Skor | Mitigasi | Pemilik | Indikator awal |
|---|---|---|---:|---:|---:|---|---|---|
| R-01 | Pengguna mempercayai jawaban tanpa memeriksa sitasi | 2 | 3 | 6 | Sitasi wajib, panel sumber, pelatihan, larangan menjawab tanpa sitasi | Kepala Gudang | Tingkat klik panel sitasi rendah |
| R-02 | SOP/regulasi berubah, index kedaluwarsa | 2 | 3 | 6 | `effective_date`, checksum manifest, rebuild wajib saat revisi | AI Engineer | Manifest lebih tua dari dokumen |
| R-03 | Guardrail terlalu agresif menolak pertanyaan sah | 2 | 3 | 6 | Ambang overlap 0,20 dan rerank 0,25 diuji pada dataset emas; monitoring refusal | QA Lead | Refusal rate >10% pada pertanyaan sah |
| R-04 | Kebocoran kredensial atau data sensitif | 1 | 3 | 3 | `.env` gitignored, `.env.example` nilai contoh, key tidak ditulis log, audit tanpa isi dokumen | IT Ops | Secret muncul di log/commit |
| R-05 | Ketergantungan pada OpenAI/Pinecone | 2 | 2 | 4 | Adapter pluggable, fallback embedding lokal, dense numpy, LLM ekstraktif | AI Engineer | Kuota/limit provider |
| R-06 | Korpus pilot tidak mewakili data produksi | 3 | 2 | 6 | Validasi 200 pertanyaan nyata sebelum go-live; ukur ulang KPI | Sponsor | Selisih hasil UAT vs benchmark |
| R-07 | Kualitas jawaban LLM menurun saat model/provider berubah | 2 | 3 | 6 | Pin model, temperature 0, evaluasi regresi, prompt berversi | QA Lead | Faithfulness turun >2% |
| R-08 | Pengguna menyalahgunakan sistem untuk data di luar wewenang | 1 | 3 | 3 | Pilot di jaringan internal, read-only, audit log, RBAC di roadmap | IT Ops | Akses dari jaringan asing |

---

## 10. Kriteria Penerimaan Bisnis

| ID | Kriteria | Ambang | Bukti | Status |
|---|---|---|---|---|
| BAC-01 | Exact-match SKU pada benchmark | ≥95% | `sku_exact_match_recall_at_3` = 1,000 | Terpenuhi |
| BAC-02 | Context recall | ≥95% | `context_recall` = 1,000 | Terpenuhi |
| BAC-03 | Tingkat halusinasi | <2% | faithfulness 1,000 pada 18 jawaban; tidak ada klaim tanpa sitasi | Terpenuhi pada engine native |
| BAC-04 | Kepatuhan sitasi | 100% | `citation_coverage` = 1,000 | Terpenuhi |
| BAC-05 | Penolakan pertanyaan negatif | 100% | 2/2 ditolak | Terpenuhi |
| BAC-06 | Latency offline p95 | ≤100 ms | 1,42 ms | Terpenuhi |
| BAC-07 | Seluruh tes otomatis | 145/145 lulus | `pytest` | Terpenuhi |
| BAC-08 | Benchmark dapat direproduksi | <5 menit | 0,15 detik pada mesin pengembangan | Terpenuhi |
| BAC-09 | Validasi RAGAS LLM judge | 4 metrik terisi | `--engine ragas` membutuhkan `OPENAI_API_KEY` | Belum dijalankan; gerbang pilot |

Catatan: BAC-03 diukur dengan engine native deterministik. Untuk klaim
produksi, faithfulness harus diukur ulang dengan RAGAS/LLM judge pada korpus
yang sama. Status "terpenuhi" pada dokumen ini berarti terpenuhi pada konfigurasi
yang tercatat, bukan jaminan untuk seluruh distribusi pertanyaan.

---

## 11. Asumsi, Ketergantungan, dan Batasan

### 11.1 Asumsi

1. Dokumen sumber berbahasa Indonesia dan berbentuk teks/Markdown/CSV, bukan
   hasil scan.
2. Kode SKU mengikuti pola `SKU-<3 huruf>-<4 digit>-<1 huruf>` dan unik.
3. SOP menomori bagian secara konsisten; regulasi menomori pasal/ayat.
4. Pengguna memiliki browser modern dan akses ke jaringan internal.
5. Dataset pilot mewakili variasi pertanyaan yang akan diuji pada UAT.
6. Model LLM dan embedding produksi dapat diakses dari lingkungan deployment.

### 11.2 Ketergantungan

| Dependensi | Dampak bila tidak tersedia | Mitigasi |
|---|---|---|
| OpenAI API (embedding/chat) | Tidak ada jawaban generatif; embedding semantik mati | Mode offline: hashing embedding + LLM ekstraktif |
| Pinecone Serverless | Dense index tidak tersedia | Index lokal numpy; validasi menolak Pinecone tanpa OpenAI |
| Hugging Face (cross-encoder) | Reranker neural tidak dapat dimuat | Fallback `LexicalReranker` deterministik |
| Dataset dan SOP yang diperbarui | Jawaban kedaluwarsa | Rebuild index + checksum + `effective_date` |
| Docker/Compose untuk deployment | Deployment manual | Jalankan uvicorn/streamlit langsung; Dockerfile tersedia |

### 11.3 Batasan yang diakui

1. Korpus pilot 40 SKU; bukan replika seluruh katalog produksi.
2. Angka latency offline tidak mewakili latency LLM eksternal.
3. Cross-encoder `BAAI/bge-reranker-base` belum dieksekusi di mesin pengembangan;
   benchmark memakai reranker lexical.
4. Pinecone dan embedding OpenAI belum diuji live karena kredensial tidak
   tersedia; mode lokal dipakai pada semua bukti eksekusi.
5. RAGAS dengan LLM judge belum dijalankan; engine native mengikuti definisi
   metrik tetapi bukan pengganti judge.
6. UI adalah demo Streamlit, bukan aplikasi produksi dengan autentikasi.
7. `/ingest` bersifat sinkron dan cocok untuk korpus pilot; korpus besar
   memerlukan job queue.

---

## 12. Perubahan dan Persetujuan

### 12.1 Kendali perubahan

Perubahan pada KPI, ruang lingkup, aturan bisnis, atau ambang guardrail harus
melalui:

1. usulan tertulis dengan ID perubahan dan alasan bisnis;
2. analisis dampak terhadap SRS, tes, dan benchmark;
3. persetujuan Sponsor dan QA Lead;
4. pembaruan versi dokumen dan catatan perubahan.

### 12.2 Riwayat versi

| Versi | Tanggal | Perubahan | Penyusun |
|---|---|---|---|
| 1.0 | 1 Desember 2026 | Baseline awal dengan asumsi korpus 1.200 SKU | Principal AI Engineer |
| 2.0 | 12 Desember 2026 | Diselaraskan dengan implementasi aktual: 40 SKU, 81 chunk, 20 pertanyaan, benchmark hybrid, 145 tes; KPI dan risiko diukur ulang | Principal AI Engineer dan QA Lead |

### 12.3 Persetujuan

| Peran | Nama/perwakilan | Keputusan | Tanggal |
|---|---|---|---|
| Sponsor bisnis | Head of Supply Chain & Finance | Menyetujui baseline untuk pilot | 12 Desember 2026 |
| Pemilik proses gudang | Kepala Gudang | Menyetujui aturan SOP yang dirujuk | 12 Desember 2026 |
| Pemilik proses finance | Finance Manager | Menyetujui aturan pajak yang dirujuk | 12 Desember 2026 |
| Penjamin kualitas | QA Lead | Menyetujui kriteria penerimaan | 12 Desember 2026 |
| Teknis | Principal AI Engineer | Menyatakan implementasi sesuai dokumen | 12 Desember 2026 |
