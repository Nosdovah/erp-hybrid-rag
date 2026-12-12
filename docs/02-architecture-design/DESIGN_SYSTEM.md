# Design System

## ERP Hybrid RAG — Bahasa Visual, Token, dan Spesifikasi Komponen UI

| Atribut | Nilai |
|---|---|
| Document ID | DS-ERP-RAG-001 |
| Versi | 2.0 |
| Tanggal | 12 Desember 2026 |
| Status | Baseline desain UI untuk implementasi v1.0.0 |
| Platform | Streamlit 1.50.0, browser desktop-first, layout lebar |
| Berkas implementasi | `src/ui/app.py` |
| Dokumen terkait | ARCH-ERP-RAG-001 v2.0, SDD-ERP-RAG-001 v2.0, SRS-ERP-RAG-001 v2.0 |
| Prinsip inti | Bukti lebih penting daripada kesan; status tidak boleh disampaikan dengan warna saja |

---

## 1. Tujuan dan Konteks

UI ini adalah alat audit dan pencarian pengetahuan, bukan chatbot percakapan.
Pengguna datang dengan pertanyaan operasional dan harus dapat memeriksa:

1. apa jawabannya;
2. dari dokumen/bagian mana jawaban berasal;
3. seberapa tinggi kepercayaan sistem;
4. mengapa dokumen tertentu masuk sebagai sumber;
5. apakah sistem menolak, dan apa alasannya.

Design system ini mendefinisikan token dan komponen yang seharusnya dipakai
untuk menjaga kelima hal tersebut konsisten. Penting untuk membedakan dua
kondisi:

- **Target desain:** token dan aturan pada §3–§5.
- **Implementasi saat ini:** `src/ui/app.py` memakai komponen bawaan Streamlit,
  tanpa file `.streamlit/config.toml`, tanpa CSS kustom, dan tanpa font kustom.
  Tema aktual mengikuti pengaturan Streamlit di browser/lingkungan.

Dokumen ini tidak mengklaim bahwa seluruh token sudah diterapkan. Setiap tabel
token/komponen memiliki kolom status implementasi.

---

## 2. Prinsip Desain

### 2.1 Bukti terlihat, bukan tersembunyi

Jawaban, panel sitasi, dan tabel skor berada pada tab yang sama. Pengguna tidak
perlu membuka log atau halaman lain untuk memeriksa sumber.

### 2.2 Penolakan adalah hasil yang sah

Penolakan bukan kegagalan sistem. Penolakan harus menampilkan alasan spesifik
dan tidak boleh menyamarkan ketiadaan bukti sebagai jawaban.

### 2.3 Status tidak boleh bergantung pada warna

Setiap status memakai teks dan ikon. Warna hanya memperkuat; warna tidak menjadi
satu-satunya pembeda. Ini penting untuk pengguna dengan buta warna dan untuk
screenshot hitam-putih pada laporan audit.

### 2.4 Kode adalah warga kelas satu

Kode SKU, nomor SOP, nomor pasal, dan nama field harus mudah dibedakan dari
prosa. Target: semua identifier dirender monospace, termasuk di dalam tabel.
Saat ini hanya blok contoh pertanyaan dan JSON trace yang memakai monospace
bawaan Streamlit.

### 2.5 Padat, tenang, dan dapat dipindai

Tidak ada animasi dekoratif, gradien, atau ilustrasi. Prioritas visual:
jawaban → status → sitasi → skor → detail teknis. Pengguna dapat berhenti di
lapisan yang dibutuhkan.

### 2.6 Jujur tentang backend

UI menampilkan mode akses (REST API atau in-process), backend yang aktif, dan
nama reranker. Jika cross-encoder jatuh ke lexical, UI tidak boleh menyebut
"cross-encoder" tanpa penanda fallback.

---

## 3. Token Desain

### 3.1 Warna dasar

Nilai berikut adalah token target untuk tema terang. Rasio kontras dihitung
terhadap pasangan yang tercantum; implementasi Streamlit saat ini belum memakai
token ini secara eksplisit.

| Token | Nilai | Pemakaian | Kontras target | Status |
|---|---|---|---|---|
| `--erp-bg` | `#FFFFFF` | Latar halaman | — | Target |
| `--erp-surface` | `#F8FAFC` | Panel, sidebar, kartu sekunder | `#0F172A` 17,06:1 | Target |
| `--erp-surface-raised` | `#FFFFFF` | Kartu jawaban, dialog | `#0F172A` 17,85:1 | Target |
| `--erp-border` | `#CBD5E1` | Garis 1 px, pemisah tabel | — | Target |
| `--erp-text` | `#0F172A` | Teks utama | 17,85:1 pada putih | Target |
| `--erp-text-muted` | `#475569` | Caption, metadata, satuan | 7,58:1 pada putih | Target |
| `--erp-accent` | `#1D4ED8` | Aksi primer, tautan, fokus | 6,70:1 pada putih | Target |
| `--erp-accent-soft` | `#DBEAFE` | Latar chip informasi | `#1D4ED8` 5,49:1 | Target |

### 3.2 Warna semantik skor kepercayaan

| Status | Ikon | Teks | Warna teks | Latar | Kontras | Pemakaian |
|---|---|---|---|---:|---:|---|
| `tinggi` | ✅ | "Jawaban bersitasi — status kepercayaan: tinggi" | `#15803D` | `#DCFCE7` | 4,57:1 | Jawaban lolos dengan kepercayaan ≥0,60 |
| `sedang` | 🟡 | "status kepercayaan: sedang" | `#B45309` | `#FEF3C7` | 4,51:1 | Kepercayaan 0,35–0,59 |
| `rendah` | 🟠 | "status kepercayaan: rendah" | `#C2410C` | `#FFEDD5` | 4,52:1 | Kepercayaan <0,35 tetapi tidak ditolak |
| `ditolak` | ⛔ | "Ditolak — <alasan>" | `#B91C1C` | `#FEE2E2` | 5,30:1 | Guard, injection, atau sitasi tidak valid |

Implementasi saat ini:

- `STATUS_ICON` di `src/ui/app.py` memetakan `tinggi → ✅`, `sedang → 🟡`,
  `rendah → 🟠`, `ditolak → ⛔`.
- Jawaban yang tidak ditolak selalu memakai `st.success`, termasuk status
  `rendah`. Ini berarti status `rendah` tampil hijau, bukan oranye seperti
  target. Perbaikan yang disarankan: pilih `st.success`, `st.warning`, atau
  `st.error` berdasarkan status, bukan berdasarkan `refused` saja.
- Penolakan memakai `st.error` (merah), bukan amber. Teks "Ditolak" tetap
  membuat status tidak bergantung pada warna, tetapi target visual belum
  diterapkan.

### 3.3 Warna status audit

Status audit dipakai pada laporan QA/audit dan belum dirender oleh UI v1.0.0.
Token ini disediakan agar laporan dan UI mendatang memakai kosakata yang sama.

| Status audit | Kode | Warna | Latar | Arti |
|---|---|---|---|---|
| Terverifikasi | `terverifikasi` | `#15803D` | `#DCFCE7` | Sumber dan angka cocok |
| Perlu tinjauan | `perlu_tinjauan` | `#B45309` | `#FEF3C7` | Ada ambiguitas atau konteks kurang |
| Tidak lolos | `tidak_lolos` | `#B91C1C` | `#FEE2E2` | Klaim tidak didukung atau sitasi salah |
| Tidak berlaku | `tidak_berlaku` | `#475569` | `#F1F5F9` | Pertanyaan negatif atau di luar cakupan |

Status audit tidak sama dengan status kepercayaan: `rendah` masih dapat
memperoleh jawaban, sedangkan `tidak_lolos` berarti temuan audit.

### 3.4 Tipografi

Target keluarga font:

```text
Sans : "Source Sans 3", "Source Sans Pro", system-ui, -apple-system, sans-serif
Mono : "JetBrains Mono", "SFMono-Regular", Consolas, "Liberation Mono", monospace
```

| Peran | Ukuran target | Berat | Line-height | Pemakaian |
|---|---:|---:|---:|---|
| Judul aplikasi | 28 px | 600 | 1,2 | `st.title` |
| Judul bagian | 20 px | 600 | 1,3 | `st.subheader("Jawaban")` |
| Body jawaban | 16 px | 400 | 1,55 | `st.markdown(answer)` |
| Body tabel | 13 px | 400 | 1,4 | `st.dataframe` |
| Metadata/caption | 12 px | 400 | 1,4 | `st.caption` |
| Identifier | 13 px | 500 | 1,4 | SKU, SOP, pasal, `chunk_id` |
| Angka metrik | 20 px | 600 | 1,2 | `st.metric` |

Aturan identifier:

1. Setiap kode SKU dan nomor pasal ditulis monospace.
2. Jangan memecah kode di tengah tanda hubung; gunakan `white-space: nowrap`.
3. Jangan mengubah huruf besar/kecil kode; tampilkan seperti di metadata.
4. Nomor pasal ditulis `Pasal 12 Ayat 3`, bukan `12.3`.

Status implementasi: `st.code` memberi monospace pada contoh pertanyaan dan
trace JSON; tabel sitasi/skor masih memakai font tabel bawaan. Aturan
monospace untuk semua identifier belum diterapkan.

### 3.5 Spasi, grid, dan layout

Skala spasi 4 px: `4 · 8 · 12 · 16 · 24 · 32 · 48`.

| Token | Nilai | Pemakaian |
|---|---:|---|
| `space-1` | 4 px | Jarak ikon–teks |
| `space-2` | 8 px | Padding dalam chip |
| `space-3` | 12 px | Jarak antar-field |
| `space-4` | 16 px | Padding kartu |
| `space-6` | 24 px | Jarak antar-blok |
| `space-8` | 32 px | Jarak antar-seksi |
| `space-12` | 48 px | Jarak header–konten |

Grid target: 12 kolom, gutter 24 px, lebar maksimum konten 1.280 px. Layout
Streamlit saat ini memakai `layout="wide"` dan lebar penuh browser; tidak ada
pembatasan 1.280 px atau grid 12 kolom eksplisit.

Komposisi yang dipakai:

- sidebar kontrol di kiri;
- empat tab horizontal;
- lima `st.columns(5)` untuk metrik jawaban;
- tabel lebar penuh dengan `use_container_width=True`;
- expander untuk detail yang tidak perlu selalu terlihat.

### 3.6 Radius, border, dan elevasi

| Token | Nilai | Pemakaian | Status |
|---|---|---|---|
| `radius-sm` | 4 px | Chip, tombol kecil | Target |
| `radius-md` | 8 px | Kartu, panel | Target |
| `radius-lg` | 12 px | Dialog | Target |
| `border-width` | 1 px | Pemisah | Target |
| `shadow-none` | `none` | Default; hindari bayangan dekoratif | Prinsip |
| `focus-ring` | 2 px `#1D4ED8` | Fokus keyboard | Target |

Streamlit menggunakan radius dan bayangan bawaannya; token di atas belum
diterapkan lewat CSS.

### 3.7 Gerak dan animasi

- Tidak ada animasi dekoratif.
- `st.spinner` hanya untuk operasi yang benar-benar menunggu (query, evaluasi,
  pemuatan index).
- Tidak ada autoplay, parallax, atau transisi halaman.
- Target durasi transisi maksimum 150 ms bila kelak ada; saat ini tidak ada
  transisi kustom.

---

## 4. Spesifikasi Komponen `src/ui/app.py`

| Fungsi/komponen | Peran | Dipanggil oleh |
|---|---|---|
| `main()` | Merakit halaman, sidebar, dan empat tab | Entry point Streamlit |
| `sidebar()` | Kontrol `top_k`, filter, mode, reranker, status backend | `main()` |
| `run_query()` | Mengirim `/query` atau memanggil generator lokal | `tab_ask()` |
| `run_search()` | Mengirim `/search` atau memanggil retriever lokal | `tab_scores()` |
| `run_evaluate()` | Mengirim `/evaluate` atau mengevaluasi lokal | `tab_eval()` |
| `call_api()` | HTTP client `httpx`, timeout 120 detik, mengubah error HTTP menjadi `RuntimeError` | `run_query()`, `run_search()`, `run_evaluate()` |
| `local_state()` | Cache `build_state()` untuk mode in-process | `sidebar()`, `run_query()`, `run_search()`, `run_evaluate()` |
| `score_table()` | Membangun DataFrame skor empat tahap | `render_answer()` |
| `render_answer()` | Kartu jawaban, metrik, sitasi, skor, konteks, trace | `tab_ask()` |
| `tab_ask()` | Input pertanyaan, tombol Tanya, contoh uji | `main()` |
| `tab_scores()` | Query pembanding, tabel, chart, trace | `main()` |
| `tab_eval()` | Evaluasi native dan panel benchmark | `main()` |
| `tab_corpus()` | Manifest dan golden dataset | `main()` |
| `latest_benchmark()` | Membaca cache benchmark | `tab_eval()` |

### 4.1 Page shell

| Aspek | Implementasi |
|---|---|
| Konfigurasi halaman | `st.set_page_config(page_title="ERP Hybrid RAG", page_icon="🔎", layout="wide")` |
| Judul | `st.title("🔎 ERP Hybrid RAG")` |
| Subjudul | `st.caption` berisi "Katalog SKU · SOP Gudang · Regulasi Pajak & Audit — dense + BM25 + RRF + reranker, jawaban wajib bersitasi atau ditolak." |
| Navigasi | `st.tabs(["Tanya (RAG)", "Bandingkan Skor", "Metrik Evaluasi", "Korpus"])` |
| Mode akses | `API_BASE_URL` diisi → REST API; kosong → `build_state()` in-process |

### 4.2 Sidebar kontrol

| Elemen | Komponen | Nilai/default | Perilaku |
|---|---|---|---|
| Header | `st.sidebar.header("Kontrol")` | — | — |
| Jumlah konteks | `st.sidebar.slider("Jumlah konteks (top_k)", 1, 10, 4)` | 4 | Dikirim sebagai `top_k` |
| Filter tipe | `st.sidebar.multiselect("Filter doc_type", ["sku","sop","regulasi"], default=[])` | kosong | Kosong → tidak mengirim filter |
| Filter SKU | `st.sidebar.text_input("Filter SKU (opsional)")` dengan petunjuk input `SKU-ELC-8849-B` | kosong | `strip().upper()`; kosong → tidak dikirim |
| Mode retrieval | `st.sidebar.selectbox("Mode retrieval", ["hybrid","dense","sparse"])` | `hybrid` | Dikirim ke `/query`/`/search` |
| Reranker | `st.sidebar.toggle("Aktifkan reranker", value=True)` | `True` | Dikirim sebagai `use_reranker` |
| Mode akses | `st.sidebar.caption` | — | "REST API" atau "in-process (index lokal)" |
| Jumlah chunk | `st.sidebar.metric("Chunk terindeks", state.chunks)` | — | Hanya mode lokal |
| Backend | `st.sidebar.expander("Backend")` + `st.json` | — | Hanya mode lokal |

Catatan: komponen input Streamlit memakai atribut teks petunjuk untuk menampilkan
`SKU-ELC-8849-B` saat field kosong; atribut tersebut bukan nilai data dan tidak
dikirim ke API.

### 4.3 Kartu jawaban

Anatomi:

```text
[Judul bagian] Jawaban
[Status banner]
  refused=false: "✅/🟡/🟠 Jawaban bersitasi — status kepercayaan: <status>"
  refused=true : "Ditolak — <alasan>"
Paragraf jawaban beserta marker sitasi
[Lima metrik: Kepercayaan | Status | Sitasi | Sumber | Latency]
[Panel sitasi]
[Perbandingan skor per dokumen sumber]
[Konteks lengkap]
[Trace retrieval]
```

Aturan:

1. `st.subheader("Jawaban")` selalu tampil.
2. Bila `refused=true`:
   - `st.error(f"**Ditolak** — {refusal_reason}")`;
   - jawaban ditampilkan sebagai blockquote `> ...`;
   - bila `injection_detected=true`, caption "Permintaan terindikasi prompt
     injection dan tidak diteruskan ke LLM."
3. Bila `refused=false`:
   - `st.success(f"{icon} Jawaban bersitasi — status kepercayaan: **{status}**")`;
   - jawaban dirender `st.markdown`.
4. Lima metrik:
   - `Kepercayaan`: `confidence` dengan dua desimal, help berisi ambang tolak;
   - `Status`: status teks;
   - `Sitasi`: jumlah `citations`;
   - `Sumber`: jumlah `sources`;
   - `Latency`: `latency_ms` dibulatkan ke milidetik.
5. Status `rendah` saat ini tetap memakai banner sukses; ini penyimpangan dari
   token semantik dan perlu diperbaiki.

### 4.4 Panel sitasi

| Kolom | Sumber data | Format |
|---|---|---|
| Sumber | `CitationItem.source_doc` | Teks; target monospace |
| Tipe | `CitationItem.doc_type` | `sku`, `sop`, `regulasi` |
| Bagian/Pasal | `CitationItem.section_ref` | Teks |
| Cuplikan | `CitationItem.snippet` | Maksimum 280 karakter |

- `st.dataframe(..., hide_index=True, use_container_width=True)`.
- Bila tidak ada sitasi: caption "Tidak ada sitasi valid — jawaban tidak dikirim
  sebagai fakta."
- Urutan mengikuti `citations` dari generator, bukan urutan abjad.
- Hanya sumber yang benar-benar dikutip yang masuk panel ini; sumber lain tetap
  terlihat di tabel skor.

### 4.5 Tabel perbandingan skor

| Kolom | Field | Format | Catatan |
|---|---|---|---|
| Rank | `final_rank` | integer | Urutan akhir |
| Dokumen | `source_doc` | teks | Target monospace |
| Tipe | `doc_type` | teks | — |
| Bagian/Pasal | `section_ref` | teks atau `-` | — |
| Vector | `vector_score` | angka | Kosong bila tidak ikut dense |
| BM25 | `bm25_score` | angka | Kosong bila tidak ikut sparse |
| RRF | `rrf_score` | angka | Kosong pada mode non-hybrid |
| Reranker | `rerank_score` | angka | Kosong bila reranker mati |
| Disitasi | `chunk_id ∈ citations` | `ya` atau `—` | Menandai sumber yang benar-benar dipakai |

Caption tabel: "Vector = cosine embedding · BM25 = skor leksikal · RRF = fusi
peringkat · Rerank = cross-encoder/lexical. Nilai kosong berarti tahap itu tidak
menyumbang kandidat."

### 4.6 Konteks dan trace

- `st.expander("Konteks lengkap")` berisi satu expander per sumber dengan label
  `#<final_rank> · <source_doc> — <section_ref>`.
- Isi expander adalah `snippet`, bukan teks penuh; ini menjaga tinggi halaman.
- `st.expander("Trace retrieval")` menampilkan `trace` sebagai JSON:
  `mode`, jumlah kandidat, `timings_ms`, `rrf_k`, dan bobot.
- Trace adalah bukti teknis, bukan elemen utama; default tertutup.

### 4.7 Tab "Bandingkan Skor"

| Elemen | Implementasi |
|---|---|
| Input | `st.text_input("Query untuk perbandingan skor", value="SKU-ELC-8849-B spesifikasi modul PLC")` |
| Aksi | `st.button("Bandingkan", key="cmp")` |
| Data | `run_search(query, max(top_k, 6), filters)` |
| Tabel | Rank, Dokumen, Tipe, Bagian/Pasal, Vector, BM25, RRF, Reranker |
| Chart | `st.bar_chart` dengan BM25 diskalakan `min(1, bm25/10)` dan RRF `min(1, rrf*30)` |
| Catatan | Caption bahwa skala BM25/RRF hanya untuk visualisasi; nilai asli di tabel |
| Trace | Expander JSON |

Tab ini memakai `/search` bila mode API, atau `state.retriever.search()` bila
mode lokal. Reranker selalu aktif pada tab ini (`use_reranker=True`), berbeda
dari tab Tanya yang mengikuti toggle sidebar.

### 4.8 Tab "Metrik Evaluasi"

1. Penjelasan singkat: evaluasi native tanpa API key, mengukur retrieval hit
   rate, cakupan sitasi, akurasi penolakan, dan kecocokan istilah kunci.
2. Tombol "Jalankan evaluasi (20 pertanyaan)".
3. `st.spinner("Mengevaluasi...")`.
4. Caption `run <run_id> · engine <engine> · <n_questions> pertanyaan · <duration_ms> ms`.
5. Tabel metrik agregat: `Metrik`, `Nilai`.
6. Tabel per kategori bila `per_category` tidak kosong.
7. Divider dan panel benchmark komparatif.

Panel benchmark saat ini membaca `eval/results/benchmark.json` dan mengharapkan
struktur `generated_at`, `engine`, `dataset.n_questions`, serta `configs`.
Runner Task 4 menulis `eval/benchmark_results.json` dengan struktur `meta` dan
`modes`. Karena itu panel benchmark tidak menemukan hasil baru dan menampilkan
pesan "belum tersedia" meskipun benchmark sudah dijalankan. Ini adalah
kesenjangan implementasi, bukan keadaan data yang sebenarnya.

### 4.9 Tab "Korpus"

1. `st.write("Statistik korpus dari manifest index:")`.
2. Bila `data/index_manifest.json` ada → `st.json(manifest)`.
3. Bila tidak ada → `st.info("Index belum dibangun.")`.
4. Bila `data/eval/golden_dataset.json` ada → jumlah pertanyaan dan tabel
   `ID`, `Kategori`, `Pertanyaan`.
5. Tidak ada aksi edit/hapus; UI bersifat baca.

### 4.10 State dan cache

| State | Mekanisme | Cakupan |
|---|---|---|
| Jawaban terakhir | `st.session_state["last_answer"]` | Sesi browser |
| State lokal | `@st.cache_resource local_state()` | Proses Streamlit |
| Benchmark | `@st.cache_data latest_benchmark()` | Proses Streamlit |
| Filter/top_k/mode | Nilai widget Streamlit | Sesi |

Tidak ada penyimpanan riwayat pertanyaan, umpan balik, atau profil pengguna.

---

## 5. State UI dan Perilaku

| State | Tampilan | Perilaku | Status |
|---|---|---|---|
| Awal | Judul, sidebar, tab Tanya, pertanyaan contoh | Tidak ada jawaban kosong | Terimplementasi |
| Loading query | `st.spinner("Retrieving + generating...")` | Tombol tidak otomatis nonaktif; pengguna dapat menekan lagi | Terimplementasi sebagian |
| Sukses tinggi | Banner sukses hijau + ✅ + teks status | Jawaban, sitasi, skor tampil | Terimplementasi |
| Sukses sedang | Banner sukses hijau + 🟡 | Sama; warna target amber belum diterapkan | Gap visual |
| Sukses rendah | Banner sukses hijau + 🟠 | Sama; warna target oranye belum diterapkan | Gap visual |
| Ditolak | `st.error` merah + alasan + blockquote | Sitasi kosong; sumber tetap dapat diperiksa | Terimplementasi |
| Injection | Ditolak + caption khusus | Tidak ada panggilan LLM | Terimplementasi |
| Gagal backend (HTTP) | `st.error("Gagal memanggil backend: ...")` | Ditangkap sebagai `RuntimeError` | Terimplementasi |
| Gagal jaringan | Traceback Streamlit | `httpx` error tidak ditangkap | Gap |
| Benchmark tidak ada | `st.info(...)` | Tidak mengarang angka | Terimplementasi |
| Index belum ada | `st.info("Index belum dibangun.")` | Hanya di tab Korpus | Terimplementasi |

### 5.1 Empty state

Tidak ada komponen empty-state khusus. Tab Tanya selalu menampilkan text area
dengan pertanyaan contoh, sehingga pengguna dapat langsung mencoba. Tab
Bandingkan menampilkan query contoh. Tab Evaluasi menampilkan penjelasan sebelum
tombol dijalankan.

### 5.2 Loading state

`st.spinner` dipakai untuk query, pencarian pembanding, dan evaluasi. Tidak ada
skeleton atau progress bar bertahap. Untuk query yang memanggil LLM eksternal,
waktu tunggu dapat mencapai timeout HTTP 120 detik.

### 5.3 Error state

- Error HTTP dari API diubah menjadi `RuntimeError` oleh `call_api()` dan
  ditampilkan dengan `st.error`.
- Error jaringan (`httpx.ConnectError`, `ReadTimeout`) tidak ditangkap.
- Error evaluasi ditampilkan sebagai "Evaluasi gagal: ...".
- Tidak ada tombol "coba lagi"; pengguna harus menekan tombol aksi kembali.

---

## 6. Aksesibilitas

| Aspek | Ketentuan | Implementasi |
|---|---|---|
| Status tidak hanya warna | Ikon + teks status + kata "Ditolak"/"bersitasi" | Terpenuhi secara teks |
| Kontras | Target ≥4,5:1 untuk teks normal | Token target dihitung; tema aktual belum diaudit |
| Fokus keyboard | Kontrol Streamlit dapat dijangkau Tab | Mengikuti default Streamlit |
| Target klik | Minimum 44×44 px | Tombol Streamlit default; belum diukur |
| Ukuran teks | Dapat diperbesar 200% tanpa kehilangan fungsi | Mengikuti browser; belum diuji formal |
| Animasi | Tidak ada animasi otomatis | Terpenuhi |
| Bahasa | Indonesia formal-netral | Teks UI berbahasa Indonesia |
| Monospace identifier | SKU/pasal mudah dibedakan | Belum menyeluruh |
| Emoji | Ikon status dapat berbeda antar platform | Teks status tetap ada sebagai fallback |

Rasio kontras token di §3 dihitung untuk pasangan warna target, bukan untuk
tema Streamlit yang sedang aktif. Audit kontras aktual harus dilakukan pada
browser dan tema yang dipakai pilot.

---

## 7. Microcopy

| Konteks | Teks yang dipakai |
|---|---|
| Judul | `🔎 ERP Hybrid RAG` |
| Subjudul | `Katalog SKU · SOP Gudang · Regulasi Pajak & Audit — dense + BM25 + RRF + reranker, jawaban wajib bersitasi atau ditolak.` |
| Tombol tanya | `Tanya` |
| Tombol bandingkan | `Bandingkan` |
| Tombol evaluasi | `Jalankan evaluasi (20 pertanyaan)` |
| Banner sukses | `Jawaban bersitasi — status kepercayaan: <status>` |
| Banner tolak | `Ditolak — <alasan>` |
| Tanpa sitasi | `Tidak ada sitasi valid — jawaban tidak dikirim sebagai fakta.` |
| Injection | `Permintaan terindikasi prompt injection dan tidak diteruskan ke LLM.` |
| Gagal backend | `Gagal memanggil backend: <pesan>` |
| Gagal evaluasi | `Evaluasi gagal: <pesan>` |
| Index kosong | `Index belum dibangun.` |
| Benchmark kosong | `Benchmark RAGAS (faithfulness, answer_relevancy, context_precision, context_recall) belum tersedia. Jalankan python eval/run_ragas_benchmark.py (Task 4).` |
| Contoh pertanyaan | `Apa spesifikasi teknis SKU-ELC-8849-B?` dan empat contoh lain di `st.code` |

Gaya bahasa:

- gunakan "Anda" atau kalimat impersonal, bukan "kamu";
- hindari "Error", "Gagal total", atau "Oops";
- alasan penolakan harus menyebut objek yang gagal (kode SKU, nama entitas,
  atribut), bukan hanya "skor rendah";
- jangan menampilkan angka metrik palsu saat data belum ada.

---

## 8. Peta Implementasi Token ke Streamlit

| Kebutuhan desain | Komponen Streamlit saat ini | Gap |
|---|---|---|
| Warna status | `st.success`, `st.error` | Tidak ada `st.warning` untuk `rendah`/`sedang`; warna mengikuti tema |
| Tipografi | Default Streamlit | Tidak ada font Sans/Mono kustom |
| Spasi/grid | `layout="wide"`, `st.columns(5)` | Tidak ada grid 12 kolom/lebar maksimum |
| Kartu | `st.subheader`, `st.success`, `st.markdown` | Tidak ada kartu dengan border/radius konsisten |
| Tabel | `st.dataframe` | Tidak ada styling monospace per kolom |
| Panel bukti | `st.dataframe`, `st.expander` | Tidak ada penyorotan marker sitasi |
| Grafik | `st.bar_chart` | Skala BM25/RRF manual dan tidak sebanding |
| State | `st.session_state` | Tidak ada riwayat/feedback |
| Tema | Tidak ada `.streamlit/config.toml` | Token belum diterapkan |

### 8.1 Tema target

Bila token akan diterapkan, konfigurasi minimum yang disarankan:

```toml
[theme]
primaryColor = "#1D4ED8"
backgroundColor = "#FFFFFF"
secondaryBackgroundColor = "#F8FAFC"
textColor = "#0F172A"
font = "sans serif"
```

File ini belum ada di repositori. Menambahkannya mengubah tampilan seluruh
aplikasi dan harus disertai audit kontras serta uji tangkapan layar.

### 8.2 Aturan CSS target

```css
.erp-identifier {
  font-family: "JetBrains Mono", "SFMono-Regular", Consolas, monospace;
  font-size: 13px;
  white-space: nowrap;
}

.erp-status-high   { color: #15803D; background: #DCFCE7; }
.erp-status-medium { color: #B45309; background: #FEF3C7; }
.erp-status-low    { color: #C2410C; background: #FFEDD5; }
.erp-status-refused{ color: #B91C1C; background: #FEE2E2; }
```

CSS ini belum dimuat oleh `src/ui/app.py`; jangan menganggap kelas di atas sudah
tersedia.

---

## 9. Checklist Uji Visual dan UX

### 9.1 Fungsional

- [ ] Tab Tanya menampilkan jawaban, status, lima metrik, sitasi, tabel skor.
- [ ] Filter `doc_type` dan `sku_code` membatasi sumber.
- [ ] Status `ditolak` menampilkan alasan dan tidak menampilkan sitasi.
- [ ] Injection menampilkan caption khusus dan tidak memanggil LLM.
- [ ] Tabel skor menampilkan `—` untuk skor yang tidak tersedia.
- [ ] Trace dapat dibuka dan berisi `timings_ms`.
- [ ] Tab Bandingkan menampilkan tabel dan chart.
- [ ] Tab Evaluasi menampilkan metrik native.
- [ ] Tab Korpus menampilkan manifest dan 20 pertanyaan emas.

### 9.2 Visual

- [ ] Status `tinggi`, `sedang`, `rendah`, dan `ditolak` dapat dibedakan tanpa
      warna.
- [ ] Kode SKU/pasal tidak terpotong di tengah.
- [ ] Tabel tidak meluap secara horizontal pada lebar 1280 px.
- [ ] Di lebar 768 px, metrik dan tabel tetap dapat dibaca.
- [ ] Tidak ada teks yang tumpang tindih dengan sidebar.
- [ ] Banner penolakan tidak menggunakan warna yang sama dengan error sistem.

### 9.3 Aksesibilitas

- [ ] Semua tombol dapat dijangkau keyboard.
- [ ] Fokus terlihat.
- [ ] Teks status dapat dibaca pembaca layar.
- [ ] Kontras teks normal ≥4,5:1 pada tema yang dipakai.
- [ ] Tidak ada informasi yang hanya disampaikan oleh emoji/warna.

---

## 10. Yang Sengaja Tidak Ada

1. **Chat multi-turn.** Sistem ini pencarian dokumen; riwayat percakapan dapat
   menyamarkan sitasi dan menyulitkan audit.
2. **Tombol umpan balik.** Belum ada pipeline umpan balik; tombol tanpa tindak
   lanjut memberi kesan data dikumpulkan.
3. **Grafik tren.** Tidak ada penyimpanan historis metrik per waktu.
4. **Toggle tema gelap/terang.** Belum ada tema kustom; menambah toggle tanpa
   audit kontras menambah permukaan uji.
5. **Editor dokumen.** UI read-only; perubahan korpus melalui file/ingest.
6. **Autentikasi tampilan.** Belum ada login/RBAC pada v1.0.0; akses dibatasi
   oleh jaringan/gateway.

---

## 11. Batasan dan Pekerjaan Lanjutan

| ID | Batasan | Dampak | Tindakan |
|---|---|---|---|
| D-01 | Tidak ada tema/CSS kustom | Token belum diterapkan | Tambah `.streamlit/config.toml` dan audit kontras |
| D-02 | `rendah`/`sedang` memakai banner sukses | Status visual menyesatkan | Pilih komponen berdasarkan status |
| D-03 | Penolakan memakai `st.error` merah | Berbeda dari target amber | Tangkap `refused` dan render banner amber |
| D-04 | Identifier tidak monospace di tabel | Kode sulit dibedakan | Styler pandas atau kolom terpisah |
| D-05 | Panel benchmark memakai path/skema lama | Hasil baru tidak tampil | Perbarui loader ke `benchmark_results.json` |
| D-06 | Error jaringan UI tidak ditangkap | Traceback saat API mati | Tangkap `httpx.HTTPError` |
| D-07 | Tidak ada empty state khusus | Pengguna baru hanya melihat contoh | Tambah panduan singkat dan status backend |
| D-08 | Tidak ada audit kontras aktual | Klaim aksesibilitas terbatas | Uji dengan tema pilot dan alat kontras |

Design system ini adalah baseline yang dapat diuji, bukan klaim bahwa seluruh
tampilan sudah selesai. Setiap pekerjaan lanjutan harus memperbarui tabel status
dan checklist di atas.
