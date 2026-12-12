# Standar Operasional Prosedur Gudang — Penerimaan Barang dan Retur Barang Rusak

- **ID Dokumen**: SOP-WH-001 dan SOP-WH-002
- **Tipe Dokumen**: SOP
- **Departemen**: Gudang dan Logistik
- **Tanggal Berlaku**: SOP-WH-001 berlaku 15 Januari 2026; SOP-WH-002 berlaku 1 Februari 2026
- **Versi**: SOP-WH-001 v3.2; SOP-WH-002 v2.1
- **Pemilik Proses**: Kepala Gudang dan Logistik
- **Cakupan Lokasi**: WH-JKT-01 (Jakarta), WH-SBY-01 (Surabaya), WH-MDN-01 (Medan)
- **Sistem Terkait**: Modul Inventory, Procurement, dan Quality Management pada ERP
- **Dokumen Terkait**: REG-PJK-2026 (Regulasi Pajak dan Audit Internal ERP)

## SOP-WH-001 — Penerimaan Barang dari Supplier

Dokumen: SOP-WH-001 v3.2. Berlaku sejak 15 Januari 2026 untuk seluruh gudang WH-JKT-01, WH-SBY-01, dan WH-MDN-01.

### 1. Tujuan

SOP-WH-001 bertujuan memastikan bahwa setiap barang yang diterima dari supplier diverifikasi terhadap pesanan pembelian (PO), dicatat ke ERP dalam batas waktu yang ditetapkan, dan ditempatkan pada lokasi rak yang benar sehingga selisih pencatatan stok dapat ditekan di bawah toleransi yang diizinkan.

Sasaran operasional yang diukur setiap bulan:

- Akurasi kuantitas penerimaan minimal 99% dibandingkan Surat Jalan.
- Selisih posting GRN (Goods Receipt Note) maksimal 4 jam kerja setelah pemeriksaan fisik selesai.
- Ketepatan putaway minimal 95% dalam 1 hari kerja setelah GRN diposting.

### 2. Ruang Lingkup

SOP-WH-001 mencakup:

- Penerimaan PO reguler dari supplier terdaftar.
- Penerimaan PO darurat (emergency purchase) yang telah disetujui Kepala Procurement.
- Pengiriman bertahap (partial delivery) dan pengiriman susulan (backorder).
- Penerimaan barang konsinyasi yang tercatat sebagai stok titipan.

SOP-WH-001 tidak mencakup penerimaan barang retur dari pelanggan, penerimaan antargudang (transfer), dan penerimaan aset tetap. Ketiga hal tersebut diatur pada SOP-WH-002 atau prosedur terpisah.

### 3. Definisi

- **GRN (Goods Receipt Note)**: dokumen penerimaan pada ERP yang menandai bertambahnya stok dan menjadi dasar pencatatan utang usaha.
- **Surat Jalan**: dokumen pengiriman dari supplier yang mencantumkan nomor PO, jenis barang, dan kuantitas yang dikirim.
- **Packing List**: rincian isi kemasan per karton atau per palet.
- **AQL (Acceptable Quality Level)**: batas persentase cacat yang masih dapat diterima pada pemeriksaan sampling.
- **Holding Area**: area penahanan sementara untuk barang yang belum boleh dibongkar atau belum boleh di-GRN.
- **FIT-01**: Formulir Inspeksi Terima, dipakai untuk mencatat hasil pemeriksaan fisik.
- **DR-01**: Discrepancy Report, dipakai untuk mencatat selisih kuantitas atau ketidaksesuaian dokumen.

### 4. Peran dan Tanggung Jawab

- **Staf Penerimaan** menyiapkan dokumen, melakukan pemeriksaan fisik, dan membuat FIT-01.
- **QA Incoming** menetapkan metode sampling dan memutuskan status kelayakan barang.
- **Kepala Gudang** menyetujui posting GRN untuk kasus selisih di atas toleransi dan menetapkan lokasi rak.
- **Finance (Accounts Payable)** memverifikasi kesesuaian nilai GRN dengan faktur supplier sebelum pembayaran.
- **Procurement** berkomunikasi dengan supplier mengenai selisih, kekurangan kirim, dan jadwal pengganti.

### 5. Pra-Penerimaan

1. Staf Penerimaan mencetak PO dan Surat Jalan dari modul Procurement paling lambat 1 jam sebelum truk tiba.
2. Verifikasi tiga dokumen wajib dilakukan: PO, Surat Jalan supplier, dan Packing List.
3. Jika salah satu dokumen tidak tersedia, barang diturunkan ke Holding Area dan tidak boleh dibongkar maupun di-GRN.
4. Barang di Holding Area wajib diselesaikan maksimal 2x24 jam. Jika melewati batas tersebut, Kepala Gudang mengeskalasi ke Procurement dan Finance untuk keputusan penerimaan bersyarat.
5. Jadwal kedatangan dikonfirmasi ke supplier pada H-1 melalui email resmi Procurement.

### 6. Pemeriksaan Fisik dan Sampling

1. Pemeriksaan dilakukan di area receiving dengan pencahayaan minimal 300 lux.
2. Untuk lot dengan kuantitas 150 pcs atau kurang, dilakukan inspeksi 100% (seluruh unit diperiksa).
3. Untuk lot dengan kuantitas lebih dari 150 pcs, digunakan metode sampling AQL 2.5 dengan general inspection level II sesuai ISO 2859-1.
4. Cacat kritis (critical defect) memiliki toleransi nol, termasuk kerusakan yang berpotensi menimbulkan bahaya keselamatan atau kebocoran elektrik.
5. Setiap temuan kerusakan kemasan, segel rusak, atau label batch tidak terbaca difoto minimal 3 sisi dan dicatat pada FIT-01.
6. Barang yang memerlukan rantai dingin (cold chain) wajib dicek suhunya menggunakan termometer terkalibrasi dan hasilnya dicatat pada FIT-01.

### 7. Toleransi Selisih Kuantitas

1. Toleransi selisih kuantitas penerimaan adalah 2% dari kuantitas yang tercantum pada Surat Jalan.
2. Selisih sebesar 2% atau kurang dicatat pada DR-01 dan GRN diposting sesuai kuantitas fisik yang diterima.
3. Selisih di atas 2% wajib dieskalasi ke QA Incoming dan Finance sebelum GRN diposting, dengan batas penyelesaian 1x24 jam.
4. Kelebihan kirim (over-shipment) di atas 2% tidak boleh di-GRN. Barang ditahan di Holding Area sampai supplier memberikan instruksi pengembalian atau PO tambahan disetujui.
5. Kekurangan kirim (under-shipment) dicatat sebagai backorder pada ERP dan dipantau oleh Procurement sampai barang susulan diterima.
6. Seluruh selisih kuantitas wajib disertai foto timbangan atau foto hitung fisik per karton.

### 8. Posting GRN dan Putaway

1. GRN diposting paling lambat 4 jam kerja setelah pemeriksaan fisik selesai.
2. GRN wajib mencantumkan nomor PO, nomor Surat Jalan, nomor batch, tanggal kedaluwarsa (jika ada), dan lokasi rak tujuan.
3. Putaway dilakukan paling lambat 1 hari kerja atau 24 jam setelah GRN diposting.
4. Lokasi rak mengikuti master data pada katalog SKU. Jika rak tujuan penuh, barang ditempatkan pada rak transit dan Kepala Gudang memperbarui lokasi pada ERP pada hari yang sama.
5. Barang dengan status QC-HOLD tidak boleh dipindahkan ke rak penyimpanan reguler sebelum disposisi disetujui (lihat SOP-WH-002 bagian karantina).

### 9. Penutupan dan Arsip

1. Berkas penerimaan terdiri dari PO, Surat Jalan, Packing List, FIT-01, DR-01, dan dokumentasi foto.
2. Berkas disimpan dalam arsip digital pada folder ERP per nomor GRN dengan masa retensi 5 tahun.
3. Rekonsiliasi penerimaan terhadap faktur supplier dilakukan oleh Finance setiap akhir bulan.

### 10. Larangan

- Dilarang memposting GRN sebelum pemeriksaan fisik selesai.
- Dilarang menerima barang tanpa PO, kecuali PO darurat yang telah disetujui tertulis oleh Kepala Procurement.
- Dilarang menempatkan barang ke rak penyimpanan sebelum GRN diposting, kecuali melalui mekanisme rak transit.

## SOP-WH-002 — Retur Barang Rusak, Retur Pelanggan, dan Karantina Stok

Dokumen: SOP-WH-002 v2.1. Berlaku sejak 1 Februari 2026. Mencakup retur ke supplier, retur dari pelanggan, serta pengelolaan stok karantina dan disposisinya.

### 1. Tujuan dan Ruang Lingkup

SOP-WH-002 mengatur tata cara pengajuan, persetujuan, pengembalian, dan pencatatan barang rusak atau tidak sesuai, baik yang dikembalikan ke supplier maupun yang diterima dari pelanggan. SOP ini juga mengatur prosedur karantina stok dan disposisi barang yang tidak layak jual.

Ruang lingkup mencakup seluruh gudang dan seluruh kategori SKU, termasuk bahan habis pakai yang telah mendekati tanggal kedaluwarsa.

### 2. Definisi

- **RMA (Return Material Authorization)**: nomor otorisasi retur yang diterbitkan supplier sebelum barang dikirim balik.
- **Nota Retur**: dokumen pengurang nilai faktur atau pengurang utang yang diterbitkan bagian Finance.
- **QC-HOLD**: status stok pada ERP yang menandai barang diblokir dan tidak tersedia untuk reservasi atau pengiriman.
- **Zona Karantina**: area fisik terpisah untuk menyimpan barang berstatus QC-HOLD.
- **Disposisi**: keputusan akhir atas barang karantina, berupa rework, retur ke supplier, scrap, atau donasi.
- **Kerusakan Terlihat**: kerusakan yang dapat diketahui pada saat pemeriksaan awal di area receiving.
- **Kerusakan Tersembunyi**: kerusakan yang baru diketahui setelah barang dibongkar, dirakit, atau diuji fungsi.

### 3. Klasifikasi Kerusakan

1. **Rusak fisik**: pecah, retak, penyok, korosi, atau kemasan tidak utuh.
2. **Rusak fungsi**: barang utuh secara fisik tetapi tidak berfungsi saat diuji.
3. **Salah kirim**: tipe, ukuran, atau spesifikasi berbeda dari PO.
4. **Kedaluwarsa**: tanggal kedaluwarsa terlampaui atau tersisa kurang dari 30 hari untuk bahan habis pakai.
5. **Kurang komponen**: aksesori atau kelengkapan tidak sesuai packing list.

### 4. Batas Waktu Pengajuan Retur

Batas waktu retur dihitung sejak barang diterima dan di-GRN, bukan sejak barang dipakai:

- **Kerusakan terlihat**: diajukan maksimal 2x24 jam sejak serah terima di area receiving.
- **Kerusakan tersembunyi**: diajukan maksimal 7 hari kalender sejak GRN diposting.
- **Salah kirim atau salah tipe**: diajukan maksimal 5 hari kerja sejak GRN diposting.
- **Kedaluwarsa**: diajukan segera pada saat receiving; jika ditemukan setelah penyimpanan, maksimal 3 hari kerja sejak temuan.
- Pengajuan setelah batas waktu di atas hanya dapat diproses sebagai permintaan komersial dan memerlukan persetujuan Direktur Operasional.

### 5. Alur Retur ke Supplier

1. Staf Gudang membuat pengajuan retur pada ERP dengan melampirkan FIT-01, DR-01, dan foto barang.
2. QA Incoming memverifikasi klasifikasi kerusakan dan menetapkan status QC-HOLD pada stok terkait.
3. Procurement mengirim permintaan RMA ke supplier maksimal 1 hari kerja setelah pengajuan diverifikasi.
4. Setelah RMA disetujui, barang dikirim balik ke supplier maksimal 5 hari kerja.
5. Finance menerbitkan Nota Retur dan menyesuaikan utang usaha maksimal 2 hari kerja setelah barang dikirim.
6. Credit note atau penggantian barang dari supplier diterima maksimal 14 hari kerja sejak RMA disetujui.
7. Jika supplier menolak retur, kasus dieskalasi ke Kepala Gudang dan Procurement untuk opsi rework, scrap, atau klaim asuransi.

Pengiriman barang retur wajib disertai berita acara serah terima dan nomor RMA pada dokumen pengiriman. Barang retur tidak boleh dicampur dengan barang siap jual dalam satu kendaraan tanpa pemisahan fisik yang jelas.

### 6. Retur dari Pelanggan

1. Retur pelanggan diterima di area receiving khusus dan diperiksa 100%, tanpa sampling.
2. Barang hanya dapat dikembalikan ke stok siap jual jika segel utuh, kemasan asli tidak rusak, dan hasil uji fungsi lulus.
3. Barang yang tidak memenuhi syarat restock wajib dipindahkan ke Zona Karantina dengan status QC-HOLD.
4. Alasan retur, kondisi barang, dan keputusan restock dicatat pada formulir RET-02.
5. Retur karena kesalahan pengiriman internal tidak dikenakan biaya restocking; retur karena perubahan kebutuhan pelanggan mengikuti kebijakan komersial yang berlaku.

### 7. Prosedur Karantina Stok

1. Barang yang diragukan kelayakannya wajib dipindahkan ke **Zona Karantina** dan diberi label **QC-HOLD** berwarna kuning.
2. Label QC-HOLD wajib memuat: nomor dokumen (GRN atau RET-02), kode SKU, kuantitas, tanggal masuk karantina, alasan karantina, dan nama petugas.
3. Pada ERP, status stok diubah menjadi **BLOCKED** sehingga barang tidak dapat direservasi, dijual, atau dipindahkan ke gudang lain.
4. Barang dalam karantina tidak boleh dicampur dengan stok aktif, termasuk dalam satu rak yang sama.
5. Lama maksimum penyimpanan di Zona Karantina adalah **14 hari kalender** sejak tanggal masuk.
6. Perpanjangan karantina dapat diberikan satu kali selama **7 hari kalender** dengan persetujuan Kepala Gudang dan QA Incoming, sehingga total maksimum 21 hari kalender.
7. Setelah 21 hari kalender, barang wajib masuk proses disposisi dan tidak boleh tetap berstatus QC-HOLD.
8. Stok karantina dihitung dalam laporan mingguan gudang dan direkonsiliasi dengan akun persediaan setiap akhir bulan.

### 8. Disposisi Barang Karantina

1. **Rework**: barang diperbaiki internal atau oleh pihak ketiga, lalu diuji ulang sebelum dikembalikan ke stok.
2. **Retur ke supplier**: mengikuti alur pada bagian 5 dengan nomor RMA.
3. **Scrap**: barang dimusnahkan dengan berita acara scrap, foto sebelum dan sesudah pemusnahan, serta persetujuan sesuai matriks otorisasi pada REG-PJK-2026 Pasal 22.
4. **Donasi**: hanya untuk barang yang masih layak pakai dan telah disetujui Direktur Operasional.
5. Keputusan disposisi dicatat pada ERP beserta nomor berita acara dan dampak nilai persediaan.

### 9. Pencatatan dan Rekonsiliasi

1. Setiap perpindahan ke karantina, retur, dan scrap wajib menghasilkan jurnal penyesuaian stok pada ERP.
2. Rekonsiliasi stok karantina dilakukan setiap Jumat oleh Staf Gudang dan diverifikasi Kepala Gudang.
3. Selisih antara catatan ERP dan hasil hitung fisik dilaporkan ke Finance maksimal 1x24 jam setelah ditemukan.
4. Selisih nilai persediaan yang timbul dari retur dan scrap mengikuti toleransi pada REG-PJK-2026 Pasal 18 Ayat 1.

### 10. Indikator Kinerja (KPI)

- Waktu verifikasi pengajuan retur maksimal 1 hari kerja.
- Pengajuan retur kerusakan tersembunyi maksimal 7 hari kalender sejak GRN.
- Umur stok karantina rata-rata di bawah 14 hari kalender.
- Akurasi pencatatan transaksi retur 100% terhadap berita acara.
- Scrap rate maksimal 0.3% dari total nilai penerimaan per bulan.

## Matriks Eskalasi dan SLA

| Kondisi | Batas Waktu | Pihak yang Menyetujui |
|---|---|---|
| Dokumen penerimaan tidak lengkap | 2x24 jam di Holding Area | Kepala Gudang |
| Selisih kuantitas di atas 2% | 1x24 jam sebelum GRN | QA Incoming dan Finance |
| Kerusakan tersembunyi | 7 hari kalender sejak GRN | QA Incoming |
| Perpanjangan karantina | 7 hari kalender (maksimal 1 kali) | Kepala Gudang dan QA Incoming |
| Scrap barang karantina | Maksimal 21 hari kalender | Sesuai REG-PJK-2026 Pasal 22 |
| Retur ditolak supplier | 3 hari kerja setelah penolakan | Kepala Gudang dan Procurement |

## Formulir Terkait

- **FIT-01** Formulir Inspeksi Terima.
- **DR-01** Discrepancy Report.
- **RET-02** Formulir Retur Pelanggan.
- **BA-SCRAP-01** Berita Acara Pemusnahan Barang.
- **BA-RET-01** Berita Acara Serah Terima Barang Retur.

## Riwayat Revisi

| Versi | Tanggal | Perubahan |
|---|---|---|
| 3.0 | 2025-08-01 | Penambahan pemeriksaan rantai dingin dan formulir FIT-01 versi digital |
| 3.1 | 2025-11-15 | Penyesuaian batas waktu GRN dari 8 jam menjadi 4 jam kerja |
| 3.2 | 2026-01-15 | Penegasan toleransi selisih kuantitas 2% dan larangan over-shipment di-GRN |
| 2.0 | 2025-09-01 | Pemisahan SOP retur pelanggan dari SOP penerimaan |
| 2.1 | 2026-02-01 | Penambahan prosedur karantina 14 hari dan disposisi scrap terotorisasi |
