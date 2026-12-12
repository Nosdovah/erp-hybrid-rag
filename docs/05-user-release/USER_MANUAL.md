# Panduan Pengguna
## ERP Hybrid RAG — Staf Gudang, Tim Pengadaan, dan Auditor Internal

| Field | Nilai |
|---|---|
| Document ID | UM-ERP-RAG-001 |
| Versi aplikasi | 1.0.0 |
| Target pembaca | Staf Gudang, Tim Pengadaan, Auditor Internal, Supervisor |
| Waktu baca | ± 20 menit |
| Prasyarat | Akses jaringan internal dan browser modern |
| Dokumen terkait | `RELEASE_NOTES.md`, `API_DOCUMENTATION.md`, `TEST_CASES_SCENARIOS.md` |

---

## 1. Apa Itu ERP Hybrid RAG

ERP Hybrid RAG adalah asisten pencarian pengetahuan internal. Sistem membaca
dokumen ERP yang sudah disetujui — SOP gudang, regulasi pajak dan audit, serta
katalog SKU — lalu menjawab pertanyaan dengan menyertakan sumber.

Sistem ini bukan chatbot umum dan bukan pengganti prosedur resmi. Ia membantu
menemukan bagian dokumen yang relevan dengan cepat, sehingga Anda tidak perlu
membuka dan mencari manual di puluhan berkas.

Prinsip yang perlu dipahami:

1. **Jawaban selalu bersumber.** Setiap jawaban yang tidak ditolak menyertakan
   sitasi seperti `[SOP-WH-001 §7]`. Sitasi adalah bagian terpenting.
2. **Sistem menolak bila tidak tahu.** Bila data tidak ada di korpus, sistem
   mengatakan “Data tidak ditemukan di basis pengetahuan ERP.” Penolakan adalah
   perilaku benar, bukan kerusakan.
3. **Sistem tidak mengarang angka atau identitas.** Harga, stok, nomor PO,
   data pelanggan, dan identitas supplier tidak tersedia; pertanyaan yang
   meminta nilai tersebut ditolak. SOP yang menyebut peran supplier tetap dapat
   dikutip sebagai prosedur, bukan sebagai data master supplier.
4. **Dokumen resmi tetap menjadi acuan.** Bila jawaban sistem berbeda dengan
   dokumen resmi, dokumen resmi yang berlaku. Laporkan perbedaan tersebut.

---

## 2. Mengakses Aplikasi

### 2.1 Alamat

| Lingkungan | URL | Keterangan |
|---|---|---|
| Lokal (pengembang) | `http://localhost:8501` | UI Streamlit di mesin aplikasi |
| Internal kantor | `http://<host-internal>:8501` | Tanyakan kepada IT Operations |
| API langsung | `http://<host-internal>:8000/api/v1` | Untuk integrasi, bukan pengguna umum |

Aplikasi tidak memiliki halaman login pada versi 1.0.0. Akses dibatasi oleh
jaringan internal. Jangan membagikan URL internal ke pihak luar.

### 2.2 Browser yang Didukung

Chrome, Edge, Firefox, atau Safari versi dua tahun terakhir. JavaScript harus
aktif. Tidak ada aplikasi tambahan yang perlu dipasang.

### 2.3 Panel Samping (Sidebar)

Sidebar berisi kontrol yang memengaruhi seluruh pertanyaan:

| Kontrol | Nilai | Fungsi |
|---|---|---|
| **Jumlah konteks (top_k)** | 1–10, default 4 | Banyaknya potongan dokumen yang dipakai |
| **Filter doc_type** | `sku`, `sop`, `regulasi` | Membatasi jenis dokumen |
| **Filter SKU (opsional)** | teks | Membatasi ke satu kode SKU |
| **Mode retrieval** | `hybrid`, `dense`, `sparse` | Strategi pencarian |
| **Aktifkan reranker** | hidup/mati | Mengurutkan ulang kandidat |

Di bawah kontrol terdapat keterangan **Mode akses**:

- `REST API` — UI memanggil API melalui `API_BASE_URL`.
- `in-process (index lokal)` — UI memuat generator langsung tanpa API.

Pada mode in-process, sidebar menampilkan **Chunk terindeks** dan expander
**Backend**. Pada mode REST API, status backend tidak ditampilkan di sidebar;
bila API bermasalah, pesan error muncul saat Anda menekan tombol kirim.

---

## 3. Antarmuka Empat Tab

| Tab | Fungsi | Pengguna utama |
|---|---|---|
| **Tanya (RAG)** | Mengajukan pertanyaan dan membaca jawaban bersitasi | Semua peran |
| **Bandingkan Skor** | Membandingkan skor Vector, BM25, RRF, dan Reranker | QA, Tim Pengadaan |
| **Metrik Evaluasi** | Menjalankan evaluasi native dan melihat benchmark | QA, ML Engineer |
| **Korpus** | Melihat manifest indeks dan golden dataset | Supervisor, QA |

---

## 4. Tab “Tanya (RAG)”

### 4.1 Elemen

| Elemen | Fungsi |
|---|---|
| Kotak **Pertanyaan ERP** | Tempat menulis pertanyaan; sudah berisi contoh |
| Tombol **Tanya** | Mengirim pertanyaan |
| Kartu **Jawaban** | Jawaban bersitasi atau pesan penolakan |
| Lima metrik | Kepercayaan, Status, Sitasi, Sumber, Latency |
| **Panel sitasi** | Tabel sumber yang benar-benar dikutip |
| **Perbandingan skor per dokumen sumber** | Tabel Vector, BM25, RRF, Reranker |
| **Konteks lengkap** | Cuplikan setiap potongan yang dipertimbangkan |
| **Trace retrieval** | JSON statistik dan waktu tiap tahap |

Tidak ada tombol reset otomatis. Untuk memulai topik baru, ganti isi kotak
pertanyaan lalu tekan **Tanya** kembali; jawaban terakhir tetap terlihat sampai
ada jawaban baru.

### 4.2 Cara Bertanya

1. Tulis satu pertanyaan spesifik pada satu waktu.
2. Sertakan penanda unik bila ada: kode SKU, nomor pasal, nama prosedur.
3. Gunakan bahasa Indonesia yang wajar; tidak perlu format khusus.
4. Tekan **Tanya**.
5. Baca jawaban, lalu **selalu periksa Panel sitasi**.
6. Buka **Konteks lengkap** bila perlu memastikan konteks yang dipakai.
7. Buka **Trace retrieval** bila Anda perlu melaporkan masalah teknis.

### 4.3 Contoh Pertanyaan yang Baik

| Peran | Contoh | Mengapa baik |
|---|---|---|
| Staf Gudang | “Berapa toleransi selisih kuantitas saat penerimaan barang?” | Satu topik, istilah ada di SOP |
| Staf Gudang | “Apa langkah yang dilakukan jika barang retur tidak lengkap?” | Fokus pada prosedur |
| Tim Pengadaan | “Sebutkan spesifikasi teknis lengkap SKU-ELC-8849-B.” | Menyertakan kode persis |
| Tim Pengadaan | “Di rak mana SKU-ELC-8849-B disimpan?” | Atribut ada di katalog |
| Auditor | “Berapa lama batas waktu pengkreditan pajak masukan menurut Pasal 12 Ayat 3?” | Menyertakan pasal dan ayat |
| Auditor | “Dokumen apa yang wajib disimpan untuk audit internal?” | Fokus pada kewajiban dokumen |

### 4.4 Contoh Pertanyaan yang Kurang Efektif

| Pertanyaan | Masalah | Perbaikan |
|---|---|---|
| “Bagaimana cara kerja ERP?” | Terlalu luas, mencakup banyak dokumen | “Bagaimana prosedur penerimaan barang di gudang?” |
| “Harga dan stok SKU-ELC-8849-B?” | Data tidak ada di korpus | Tanyakan harga di sistem penjualan |
| “SOP penerimaan, retur, dan pajak sekaligus” | Tiga topik dalam satu pertanyaan | Ajukan tiga pertanyaan terpisah |
| “Apa itu SKU-ELC-8849-B?” | Terlalu umum | “Sebutkan spesifikasi teknis dan lokasi rak SKU-ELC-8849-B.” |

### 4.5 Menggunakan Filter

**Filter doc_type.** Pilih satu atau lebih jenis dokumen. Gunakan filter bila
Anda yakin jawaban hanya boleh berasal dari jenis tertentu. Contoh: pertanyaan
pajak sebaiknya dibatasi ke `regulasi` agar tidak tercampur prosedur gudang.

**Filter SKU.** Isi kode SKU untuk membatasi pencarian pada satu barang. Sistem
menormalisasi huruf kecil menjadi huruf besar, sehingga `sku-elc-8849-b` dan
`SKU-ELC-8849-B` diperlakukan sama.

**Jumlah konteks.** Nilai lebih kecil menghasilkan jawaban lebih fokus; nilai
lebih besar memberi konteks lebih luas tetapi dapat menambah waktu.

**Mode retrieval.**

| Mode | Arti | Kapan dipakai |
|---|---|---|
| `hybrid` | Dense + BM25 + RRF | Default; paling seimbang |
| `dense` | Vektor saja | Eksperimen perbandingan |
| `sparse` | BM25 saja | Pencarian kode/pasal persis |

**Reranker.** Bila dimatikan, urutan hanya dari RRF. Untuk penggunaan normal,
biarkan aktif.

### 4.6 Membaca Status Kepercayaan

| Status | Arti | Yang sebaiknya Anda lakukan |
|---|---|---|
| **tinggi** | Bukti kuat dan konsisten | Gunakan jawaban; tetap cek sitasi |
| **sedang** | Bukti cukup, mungkin ada bagian kurang lengkap | Baca sumber untuk memastikan konteks |
| **rendah** | Bukti lemah | Jangan jadikan dasar keputusan; buka dokumen asli |
| **ditolak** | Sistem menolak menjawab | Baca alasan penolakan; jangan memaksa |

Status bukan jaminan kebenaran. Status menunjukkan seberapa kuat bukti yang
ditemukan sistem, bukan seberapa benar isi dokumen sumber.

### 4.7 Membaca Sitasi dan Sumber

Sitasi memiliki bentuk:

```
[SOP-WH-001 §7]
[REG-PJK-2026 Pasal 12 Ayat 3]
[SKU-ELC-8849-B]
```

| Bagian | Arti |
|---|---|
| `SOP-WH-001` | Kode dokumen sumber |
| `§7` atau `Bagian 7` | Bagian di dalam dokumen |
| `Pasal 12 Ayat 3` | Pasal dan ayat pada regulasi |
| `Profil SKU` | Bagian katalog untuk barang tersebut |

**Panel sitasi** menampilkan Sumber, Tipe, Bagian/Pasal, dan Cuplikan.
**Perbandingan skor** menampilkan Vector, BM25, RRF, dan Reranker untuk setiap
sumber, serta kolom “Disitasi” yang menandai apakah potongan itu benar-benar
dikutip.

Skor lebih tinggi berarti potongan lebih relevan, tetapi skor tinggi tidak
menggantikan pembacaan dokumen. Nilai kosong berarti tahap tersebut tidak
menyumbang kandidat; contohnya chunk SKU dapat memiliki `Vector` kosong bila
hanya ditemukan melalui BM25.

### 4.8 Arti Penolakan

| Pesan | Arti | Tindakan |
|---|---|---|
| “Data tidak ditemukan di basis pengetahuan ERP.” | Tidak ada bukti yang cukup | Periksa ejaan kode/istilah; coba kata kunci lain |
| “Atribut 'harga' tidak tersedia …” | Data harga tidak diindeks | Gunakan sistem penjualan/keuangan |
| “Atribut 'supplier' tidak tersedia …” | Data pemasok tidak diindeks | Gunakan master data pengadaan |
| “Kode SKU ... tidak ditemukan di katalog ERP.” | Kode salah atau belum terdaftar | Verifikasi kode; ajukan penambahan SKU |
| “Permintaan ditolak: input terindikasi upaya prompt injection.” | Input mengandung pola berbahaya | Tulis pertanyaan biasa tanpa instruksi ke sistem |

Penolakan **tidak** berarti sistem rusak. Penolakan berarti sistem memilih
tidak menebak. Jangan mengulang pertanyaan yang sama berulang kali dengan
harapan jawaban berubah.

---

## 5. Panduan per Peran

### 5.1 Staf Gudang

**Tugas harian yang didukung**

- Mencari toleransi penerimaan dan penanganan selisih.
- Mencari langkah penerimaan barang, penempatan (putaway), dan retur.
- Mencari ketentuan stock opname dan dokumen yang wajib diisi.
- Memastikan istilah prosedur yang dipakai sesuai SOP terbaru.

**Alur kerja yang disarankan**

1. Buka tab **Tanya (RAG)**.
2. Tanyakan prosedur dengan kalimat singkat.
3. Baca jawaban, lalu buka **Panel sitasi** dan cocokkan dengan langkah di SOP.
4. Bila jawaban menyebut angka (mis. toleransi 2%), pastikan angka itu muncul
   di kutipan sumber, bukan hanya di ringkasan.
5. Bila sistem menolak, jangan mengisi angka sendiri; hubungi supervisor.
6. Bila jawaban mencurigakan, catat waktu, pertanyaan, dan kutipan yang Anda
   anggap salah; sertakan tangkapan layar saat melapor.

**Contoh sesi**

> **Tanya:** “Berapa toleransi selisih kuantitas saat penerimaan barang?”
>
> **Jawaban:** “Toleransi selisih kuantitas penerimaan adalah 2% dari kuantitas
> yang tercantum pada Surat Jalan [SOP-WH-001 §7].”
>
> **Tindakan:** buka Panel sitasi → pastikan `SOP-WH-001` bagian 7 memang
> menyebut 2%. Bila cocok, gunakan. Bila tidak, laporkan.

**Hal yang harus dihindari**

- Memakai jawaban tanpa membuka sitasi.
- Menanyakan stok real-time; data itu tidak ada di korpus.
- Menyalin jawaban ke formulir resmi tanpa verifikasi.

### 5.2 Tim Pengadaan

**Tugas harian yang didukung**

- Mencari spesifikasi teknis barang berdasarkan kode SKU.
- Memastikan satuan, kategori, dan status aktif barang.
- Mengetahui lokasi rak untuk koordinasi penerimaan.
- Membandingkan pengaruh pencarian terhadap peringkat dokumen.

**Alur kerja yang disarankan**

1. Buka tab **Tanya (RAG)** dan sertakan kode SKU persis.
2. Aktifkan **Filter doc_type → `sku`** agar jawaban tidak tercampur SOP.
3. Bila perlu membandingkan skor, buka tab **Bandingkan Skor**.
4. Periksa `Status Aktif` pada jawaban sebelum mengajukan pembelian; sistem
   dapat menampilkan barang nonaktif bila Anda menanyakannya.
5. Untuk barang baru, ajukan penambahan baris katalog ke pemilik data; sistem
   tidak dapat menjawab SKU yang belum terindeks.

**Contoh sesi**

> **Tanya:** “Sebutkan spesifikasi teknis lengkap SKU-ELC-8849-B.”
>
> **Jawaban:** “Modul PLC Digital Input 16 Kanal (SKU-ELC-8849-B) berstatus
> Aktif dan disimpan di rak WH-JKT-01-A-02-01 … Spesifikasi teknis: Tegangan:
> 24 VDC; Input: 16 kanal sink/source …”
>
> **Tindakan:** cocokkan dengan kolom `spesifikasi_teknis` pada katalog;
> gunakan sebagai ringkasan, bukan pengganti lembar data pabrikan.

**Batasan penting**

- Katalog tidak memuat harga, diskon, termin, atau pemasok.
- Katalog tidak memuat stok atau lead time.
- Spesifikasi adalah ringkasan internal, bukan spesifikasi pabrikan.

### 5.3 Auditor Internal

**Tugas harian yang didukung**

- Menemukan dasar aturan pajak dan audit berdasarkan pasal.
- Memeriksa kewajiban dokumentasi dan retensi.
- Memverifikasi bahwa jawaban memiliki sitasi.
- Menelusuri kembali jawaban melalui log server bila diperlukan.

**Alur kerja yang disarankan**

1. Ajukan pertanyaan dengan menyebut pasal/ayat atau istilah regulasi.
2. Batasi **Filter doc_type → `regulasi`**.
3. Baca kutipan sumber; pastikan nomor pasal dan angka sesuai.
4. Untuk keperluan bukti, catat waktu, pertanyaan, jawaban, dan sitasi.
5. Simpan tangkapan layar kartu jawaban dan Panel sitasi.
6. Bila jawaban tidak bersitasi, anggap tidak valid untuk audit.

**Contoh sesi**

> **Tanya:** “Berapa lama batas waktu pengkreditan pajak masukan menurut
> Pasal 12 Ayat 3?”
>
> **Jawaban:** “… paling lama 3 (tiga) bulan setelah berakhirnya masa pajak
> … [REG-PJK-2026 Pasal 12 Ayat 3]”
>
> **Tindakan:** buka dokumen regulasi, cocokkan Pasal 12 Ayat 3, dan simpan
> referensi. Jangan mengutip ringkasan sistem sebagai dasar hukum tunggal.

**Catatan kepatuhan**

- Sistem bukan penasihat pajak dan tidak menggantikan konsultasi profesional.
- Dokumen regulasi di korpus adalah salinan kerja; versi resmi tetap berlaku.
- Audit log server menyimpan pertanyaan (dipotong 160 karakter), bukan jawaban
  penuh.

### 5.4 Supervisor dan QA

- Gunakan tab **Korpus** untuk memastikan manifest dan golden dataset sesuai.
- Gunakan tab **Metrik Evaluasi** untuk menjalankan evaluasi native.
- Bila jumlah chunk berubah tanpa perubahan dokumen yang direncanakan,
  eskalasikan ke IT Operations.
- Bila pengguna melaporkan jawaban salah, kumpulkan waktu, pertanyaan, dan
  kutipan sebelum melakukan perubahan apa pun.

---

## 6. Tab “Bandingkan Skor”

### 6.1 Fungsi

Menjalankan pencarian (`/search` atau retriever lokal) tanpa generasi, lalu
menampilkan kontribusi setiap tahap retrieval. Tab ini tidak menjawab
pertanyaan; ia menunjukkan **mengapa** sebuah dokumen masuk peringkat.

### 6.2 Cara Menggunakan

1. Buka tab **Bandingkan Skor**.
2. Isi query; nilai awal adalah `SKU-ELC-8849-B spesifikasi modul PLC`.
3. Tekan **Bandingkan**.
4. Baca tabel hasil.
5. Buka **Trace** untuk melihat jumlah kandidat dan waktu tiap tahap.

### 6.3 Kolom

| Kolom | Arti |
|---|---|
| Rank | Peringkat akhir |
| Dokumen | `doc_id` dokumen |
| Tipe | `sku`, `sop`, atau `regulasi` |
| Bagian/Pasal | Lokasi di dalam dokumen |
| Vector | Skor cosine dense |
| BM25 | Skor leksikal |
| RRF | Skor fusi |
| Reranker | Skor cross-encoder/lexical |

Grafik batang menampilkan perbandingan, tetapi BM25 dan RRF diskalakan agar
terbaca. Nilai asli ada di tabel; jangan membandingkan tinggi batang sebagai
angka absolut.

### 6.4 Kapan Menggunakan

- Memeriksa mengapa SKU yang benar tidak berada di peringkat pertama.
- Membandingkan mode `hybrid`, `dense`, dan `sparse`.
- Memastikan filter `doc_type`/SKU benar-benar diterapkan.
- Menyertakan bukti teknis saat melaporkan masalah retrieval.

---

## 7. Tab “Metrik Evaluasi”

### 7.1 Evaluasi Native

Tombol **Jalankan evaluasi (20 pertanyaan)** memanggil `/evaluate` (mode REST)
atau evaluator lokal (mode in-process). Hasil menampilkan:

- `run_id`, engine, jumlah pertanyaan, dan durasi.
- Tabel metrik: retrieval hit rate, latency, citation coverage, refusal
  accuracy, answer term hit rate, average confidence, answer rate positive.
- Tabel per kategori.

Evaluasi ini deterministik dan tidak memanggil LLM eksternal. Angka dapat
berbeda dari benchmark komparatif karena cakupan dan agregasinya berbeda.

### 7.2 Panel Benchmark

Di bawah evaluasi, UI mencoba membaca benchmark komparatif. Pada v1.0.0 panel
ini mengharapkan skema lama `configs`/`aggregate`, sedangkan runner menulis
skema `modes`/`summary`. Akibatnya panel dapat kosong atau menampilkan pesan
bahwa benchmark belum tersedia meskipun `eval/benchmark_results.json` ada.

Bila hal ini terjadi:

1. Gunakan `eval/benchmark_report.md` sebagai sumber angka resmi.
2. Jangan menganggap evaluasi gagal; evaluasi native tetap berjalan.
3. Laporkan sebagai OBS-02 bila panel perlu diperbaiki.

### 7.3 Siapa yang Menggunakan

Tab ini untuk QA dan ML Engineer. Pengguna operasional tidak perlu
menjalankannya untuk menjawab pertanyaan harian.

---

## 8. Tab “Korpus”

Menampilkan:

- Isi `data/index_manifest.json` sebagai JSON: waktu build, jumlah chunk,
  distribusi per tipe, dimensi, backend, checksum berkas, dan konfigurasi
  chunking.
- Jumlah pertanyaan pada golden dataset.
- Tabel golden dataset: ID, kategori, dan pertanyaan.

Tab ini tidak menampilkan daftar barang yang dapat dicari. Untuk mencari SKU,
gunakan tab **Tanya (RAG)** dengan **Filter SKU** atau sertakan kode pada
pertanyaan. Tab ini berguna untuk memastikan dokumen dan dataset yang
seharusnya ada benar-benar terindeks.

Bila manifest belum ada, UI menampilkan “Index belum dibangun.” Hubungi IT
Operations; jangan membangun indeks sendiri di server produksi.

---

## 9. Keterbatasan yang Wajib Diketahui

| Data / kemampuan | Tersedia? | Catatan |
|---|---|---|
| SOP gudang | Ya | Sesuai dokumen yang diindeks |
| Regulasi pajak dan audit | Ya | Sesuai salinan kerja |
| Profil SKU | Ya | Terbatas pada kolom katalog |
| Harga, diskon, margin | Tidak | Gunakan sistem penjualan/keuangan |
| Stok dan pergerakan barang | Tidak | Gunakan WMS/ERP transaksional |
| Nomor PO, invoice, pembayaran | Tidak | Gunakan sistem pengadaan |
| Data pelanggan | Tidak | Tidak diindeks |
| Supplier dan kontrak | Tidak | Gunakan master data pengadaan |
| Perhitungan pajak aktual | Tidak | Sistem hanya merujuk aturan |
| Akses real-time | Tidak | Data mengikuti indeks terakhir |
| Bahasa selain Indonesia | Terbatas | Korpus berbahasa Indonesia |
| Gambar dan diagram | Tidak | Hanya teks yang diekstrak |

Sistem juga tidak:

- Menyetujui atau menolak transaksi.
- Mengubah data di ERP.
- Mengirim email atau membuat dokumen.
- Menggantikan persetujuan atasan.
- Memberi nasihat hukum atau pajak final.

---

## 10. FAQ

**Apakah jawaban bisa salah?**
Ya. Sistem mengambil potongan dokumen dan menyusun jawaban; potongan yang
kurang tepat dapat menghasilkan jawaban kurang lengkap. Karena itu sitasi wajib
diperiksa.

**Mengapa sistem menolak padahal saya tahu jawabannya ada?**
Kemungkinan: istilah tidak ada di dokumen, ejaan kode berbeda, dokumen belum
diindeks, atau pertanyaan meminta atribut yang memang tidak ada. Coba kata
kunci lain dan periksa tab Korpus.

**Apakah sistem menyimpan pertanyaan saya?**
Audit log server menyimpan waktu, `request_id`, pertanyaan (maksimal 160
karakter), status penolakan, dan metrik latensi. Jawaban lengkap tidak
disimpan. Jangan mengetik data pribadi atau rahasia ke kotak pertanyaan.

**Apakah saya perlu login?**
Tidak pada versi 1.0.0. Akses dibatasi jaringan internal. Jangan membagikan
URL ke pihak luar.

**Bisakah saya bertanya dalam bahasa Inggris?**
Bisa, tetapi hasilnya kurang dapat diandalkan karena korpus berbahasa
Indonesia. Gunakan istilah Indonesia bila memungkinkan.

**Mengapa jawaban menyebut dua sumber berbeda?**
Sistem menggabungkan beberapa potongan. Bila sumber berbeda pendapat,
prioritaskan dokumen dengan tanggal efektif terbaru dan eskalasikan
perbedaannya.

**Apakah angka pada jawaban bisa dipakai langsung di laporan?**
Hanya setelah Anda memverifikasi angka tersebut muncul di dokumen sumber.
Untuk laporan audit, kutip dokumen, bukan ringkasan sistem.

**Apa arti “ditolak” pada status?**
Sistem memilih tidak menjawab karena bukti tidak cukup atau permintaan di luar
cakupan. Lihat alasan penolakan.

**Mengapa tombol Tanya tidak merespons?**
Pada mode REST API, API mungkin tidak dapat dijangkau. Muat ulang halaman dan
coba lagi; bila pesan “Gagal memanggil backend” muncul, hubungi IT. Pada mode
in-process, periksa apakah indeks sudah dibangun.

**Apakah bisa mencari beberapa SKU sekaligus?**
Tidak dalam satu pertanyaan. Ajukan satu per satu, atau gunakan tab
**Bandingkan Skor** untuk melihat peringkat beberapa dokumen.

**Apakah sistem bisa menghitung total harga pembelian?**
Tidak. Harga tidak ada di korpus dan sistem tidak melakukan perhitungan
transaksional.

**Bagaimana cara melaporkan jawaban yang salah?**
Catat waktu, pertanyaan, jawaban, dan sumber yang Anda anggap salah. Bila Anda
mengakses API, sertakan `X-Request-ID`. Kirim ke QA/IT Operations. Jangan
mengubah dokumen sendiri.

**Apakah sistem memperbarui jawaban saat SOP berubah?**
Hanya setelah dokumen diperbarui dan indeks dibangun ulang. Perubahan berkas
tanpa rebuild tidak terlihat.

**Apakah saya bisa mengunggah dokumen?**
Tidak melalui UI. Penambahan dokumen dilakukan oleh pemilik data melalui
prosedur rilis.

**Mengapa hasil katalog berbeda dengan sistem ERP transaksional?**
Katalog di sini adalah salinan untuk pencarian, bukan sumber transaksi.
Perbedaan harus diselesaikan di sistem sumber.

**Apakah sistem bisa dipakai di ponsel?**
Tampilan dapat dibuka di browser ponsel, tetapi tabel skor lebih nyaman di
layar lebar.

---

## 11. Pemecahan Masalah Pengguna

| Gejala | Kemungkinan penyebab | Tindakan |
|---|---|---|
| “Gagal memanggil backend” | API mati atau `API_BASE_URL` salah | Hubungi IT; cek mode akses |
| Semua pertanyaan ditolak | Indeks kosong | Periksa tab Korpus; hubungi IT |
| Jawaban sangat lambat | Permintaan pertama memuat model | Tunggu; bila tetap, laporkan waktu |
| Jawaban terpotong | Batas panjang jawaban | Persempit pertanyaan |
| Sitasi tidak muncul | Tidak ada bukti valid | Anggap jawaban tidak valid; coba ulang |
| Kode SKU tidak ditemukan | Kode salah/belum terdaftar | Verifikasi kode di katalog |
| Panel benchmark kosong | Skema benchmark berubah | Gunakan `eval/benchmark_report.md` |
| Halaman blank | Cache/browser | Muat ulang paksa; coba browser lain |

---

## 12. Keamanan dan Privasi

1. Jangan mengetik kata sandi, API key, data pelanggan, atau data pribadi ke
   kotak pertanyaan.
2. Jangan menempelkan seluruh isi dokumen rahasia; ajukan pertanyaan tentang
   bagian yang perlu.
3. Jangan membagikan tangkapan layar yang memuat URL internal ke pihak luar.
4. Laporkan segera bila sistem menampilkan data yang tidak seharusnya Anda
   lihat.
5. Ingat bahwa pertanyaan disimpan pada audit log server sesuai kebijakan
   retensi (target 90 hari).

---

## 13. Dukungan

Saat menghubungi dukungan, sertakan:

1. Waktu kejadian (tanggal, jam, zona waktu).
2. Peran Anda dan tab yang dipakai.
3. Pertanyaan yang dikirim.
4. `X-Request-ID` bila Anda memakai API; bila memakai UI, sertakan waktu dan
   pertanyaan karena UI tidak menampilkan ID tersebut.
5. Tangkapan layar jawaban dan Panel sitasi.
6. Perilaku yang diharapkan dan yang terjadi.

Kontak:

| Kebutuhan | Penerima |
|---|---|
| Gangguan akses/API | IT Operations |
| Kualitas jawaban | QA / ML Engineer |
| Perubahan isi SOP/katalog | Pemilik dokumen |
| Dugaan insiden keamanan | Head of Engineering + Security |

---

## 14. Glosarium

| Istilah | Arti |
|---|---|
| RAG | Retrieval-Augmented Generation: mengambil dokumen lalu menyusun jawaban |
| Chunk | Potongan kecil dokumen yang diindeks |
| Hybrid | Kombinasi pencarian kata kunci (BM25) dan vektor (dense) |
| Reranker | Model yang mengurutkan ulang kandidat agar lebih relevan |
| Sitasi | Penanda dokumen sumber pada jawaban |
| SKU | Stock Keeping Unit, kode unik barang |
| SOP | Standard Operating Procedure |
| GRN | Goods Receipt Note, bukti penerimaan barang |
| Putaway | Penempatan barang ke lokasi rak |
| Refusal | Penolakan menjawab karena bukti tidak cukup |
| Prompt injection | Upaya menyisipkan instruksi berbahaya ke dalam pertanyaan |
| Confidence | Tingkat keyakinan sistem terhadap bukti yang ditemukan |

---

## 15. Ringkasan Satu Halaman

1. Buka aplikasi; periksa **Mode akses** di sidebar.
2. Tulis satu pertanyaan spesifik; sertakan kode SKU atau nomor pasal.
3. Baca jawaban dan status kepercayaan.
4. **Selalu buka Panel sitasi dan cocokkan dengan dokumen resmi.**
5. Bila ditolak, jangan menebak; gunakan sistem lain atau tanyakan pemilik
   data.
6. Bila melapor, sertakan waktu, pertanyaan, dan tangkapan layar; sertakan
   `X-Request-ID` bila memakai API.
7. Jangan memasukkan data rahasia ke kotak pertanyaan.
