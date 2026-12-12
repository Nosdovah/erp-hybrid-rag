# Deployment Runbook
## ERP Hybrid RAG — Deployment, Operasi, Pemeliharaan, dan Pemulihan Insiden

| Field | Nilai |
|---|---|
| Document ID | RUN-ERP-RAG-001 |
| Versi aplikasi | 1.0.0 |
| Target pembaca | DevOps, ML Engineer, On-call Engineer |
| Waktu setup lokal | ± 5–10 menit |
| Waktu build image | ± 3–8 menit (tergantung unduhan torch) |
| Dokumen terkait | `API_DOCUMENTATION.md`, `CODE_DOCUMENTATION.md`, `TEST_PLAN_STRATEGY.md` |

---

## 1. Ringkasan Layanan

ERP Hybrid RAG adalah satu aplikasi Python dengan dua permukaan:

| Komponen | Proses | Port default | Fungsi |
|---|---|---|---|
| API | `uvicorn src.api.main:app` | 8000 | REST API, audit, health |
| UI | `streamlit run src/ui/app.py` | 8501 | Demo operasional empat tab |

Keduanya dapat dijalankan langsung dengan Python atau melalui Docker Compose.
Tidak ada database eksternal. State runtime dibangun dari artefak berikut:

| Artefak | Lokasi default | Dibuat oleh | Wajib ada saat startup |
|---|---|---|---|
| Korpus sumber | `data/raw/` | Tim konten / repository | Ya |
| Golden dataset | `data/eval/golden_dataset.json` | Repository | Hanya untuk `/evaluate` |
| BM25 index | `data/bm25_index.pkl` | `build_index()` | Ya |
| Dense index lokal | `data/dense_index.npz` | `build_index()` (tanpa Pinecone) | Ya bila mode lokal |
| Manifest | `data/index_manifest.json` | `build_index()` | Ya |
| Audit log | `logs/audit.jsonl` | `write_audit()` | Dibuat otomatis |
| Benchmark | `eval/benchmark_results.json`, `eval/benchmark_report.md` | Runner benchmark | Tidak |

Bila BM25 atau manifest tidak ada saat startup, `build_state()` otomatis
memanggil `build_index()` dari `data/raw`. Build otomatis ini tidak terjadi
bila manifest ada tetapi artefak lain rusak; kondisi tersebut menghasilkan
error startup yang harus ditangani manual (lihat §10).

---

## 2. Prasyarat

| Komponen | Minimum | Catatan |
|---|---|---|
| Python | 3.11 | `pyproject.toml` mensyaratkan `>=3.11` |
| pip | 23+ | Untuk wheel manylinux |
| Docker | 24+ | Jalur container |
| Docker Compose | v2 | `docker compose`, bukan `docker-compose` |
| RAM | 2 GB | 81 chunk saat ini; cross-encoder menambah ± 1 GB |
| Disk | 1 GB | Venv, image, artefak, dan log |
| CPU | 2 vCPU | Cross-encoder berjalan di CPU |
| Jaringan | Untuk instalasi dan API eksternal | Mode offline tidak butuh internet saat runtime |

Kredensial opsional:

| Variabel | Dibutuhkan untuk |
|---|---|
| `OPENAI_API_KEY` | Embedding OpenAI dan LLM generatif |
| `PINECONE_API_KEY` | Dense index Pinecone Serverless |
| `COHERE_API_KEY` | Diterima konfigurasi, **belum dipakai** implementasi v1.0.0 |

---

## 3. Konfigurasi `.env`

### 3.1 Membuat File

```bash
cp .env.example .env
chmod 600 .env
```

`.env` tidak boleh di-commit. `.gitignore` sudah mengecualikan file tersebut.
Untuk produksi, suntikkan nilai melalui secret manager atau `env_file` Compose,
bukan menyalin file berisi kredensial ke dalam image.

### 3.2 Variabel Lengkap

| Variabel | Default | Keterangan |
|---|---|---|
| `APP_NAME` | `erp-hybrid-rag` | Nama layanan pada log dan OpenAPI |
| `APP_VERSION` | `1.0.0` | Versi yang dilaporkan `/health` |
| `ENVIRONMENT` | `local` | `local`, `staging`, `production`; memengaruhi CORS |
| `LOG_LEVEL` | `INFO` | Level logging root |
| `API_HOST` | `0.0.0.0` | Dibaca Settings; Uvicorn CLI tetap menentukan bind |
| `API_PORT` | `8000` | Dipakai healthcheck Docker; bukan port Uvicorn |
| `OPENAI_API_KEY` | kosong | Mengaktifkan embedding OpenAI dan LLM |
| `OPENAI_BASE_URL` | kosong | Endpoint OpenAI-compatible alternatif |
| `LLM_MODEL` | `gpt-4.1-mini` | Model generasi |
| `LLM_TEMPERATURE` | `0.0` | Suhu generasi |
| `LLM_MAX_TOKENS` | `700` | Batas token jawaban |
| `EMBEDDING_MODEL` | `text-embedding-3-small` | Model embedding |
| `EMBEDDING_DIM` | `1536` | Dimensi untuk mode lokal dan fallback dimensi Pinecone |
| `PINECONE_API_KEY` | kosong | Mengaktifkan Pinecone |
| `PINECONE_INDEX_NAME` | `erp-hybrid-rag` | Nama index |
| `PINECONE_ENVIRONMENT` | `us-east-1` | Region serverless |
| `PINECONE_CLOUD` | `aws` | Cloud serverless |
| `PINECONE_NAMESPACE` | `erp-prod` | Namespace vektor |
| `RERANKER_MODEL` | `BAAI/bge-reranker-base` | Nama model, atau `lexical`/`none` |
| `COHERE_API_KEY` | kosong | Dicadangkan; belum digunakan |
| `RRF_K` | `60` | Konstanta RRF |
| `TOP_K_RETRIEVAL` | `20` | Kandidat per retriever |
| `TOP_K_RERANK` | `6` | Kandidat final/konteks |
| `RRF_DENSE_WEIGHT` | `1.0` | Bobot dense |
| `RRF_SPARSE_WEIGHT` | `1.0` | Bobot BM25 |
| `RRF_IDENTIFIER_WEIGHT` | `1.5` | Bobot kecocokan identifier |
| `CHUNK_MAX_CHARS` | `900` | Ukuran chunk maksimum |
| `CHUNK_OVERLAP_CHARS` | `80` | Overlap antar-potongan |
| `MIN_RERANK_SCORE` | `0.25` | Ambang tolak kepercayaan |
| `CONFIDENCE_MEDIUM` | `0.35` | Batas bawah status `sedang` |
| `CONFIDENCE_HIGH` | `0.60` | Batas bawah status `tinggi` |
| `RAGAS_JUDGE_MODEL` | `gpt-4.1-mini` | LLM judge untuk `--engine ragas` |
| `RAGAS_EMBEDDING_MODEL` | `text-embedding-3-small` | Embedding judge |
| `API_BASE_URL` | `http://localhost:8000/api/v1` | Dipakai UI Streamlit |
| `STREAMLIT_SERVER_PORT` | `8501` | Port UI |
| `DATA_DIR` | `data` | Lokasi korpus dan artefak relatif terhadap root proyek |

### 3.3 Aturan Validasi yang Menyebabkan Startup Gagal

| Aturan | Pesan |
|---|---|
| `CONFIDENCE_MEDIUM >= CONFIDENCE_HIGH` | `CONFIDENCE_MEDIUM harus lebih kecil dari CONFIDENCE_HIGH` |
| `PINECONE_API_KEY` terisi tanpa `OPENAI_API_KEY` | `PINECONE_API_KEY terisi tetapi OPENAI_API_KEY kosong. Pinecone memerlukan vektor dari embedding model yang sama saat ingest dan query.` |
| `RRF_K`, `TOP_K_*` < 1 | `nilai harus >= 1` |
| Ambang di luar 0..1 | `ambang kepercayaan harus di antara 0 dan 1` |
| Bobot RRF negatif | `bobot RRF tidak boleh negatif` |

### 3.4 Matriks Lingkungan

| Variabel | Local | Staging | Production |
|---|---|---|---|
| `ENVIRONMENT` | `local` | `staging` | `production` |
| `OPENAI_API_KEY` | kosong | diisi | diisi via secret manager |
| `PINECONE_API_KEY` | kosong | opsional | diisi via secret manager |
| `RERANKER_MODEL` | `lexical` | `BAAI/bge-reranker-base` | `BAAI/bge-reranker-base` |
| `MIN_RERANK_SCORE` | `0.25` | `0.25` | `0.25` (uji ulang dengan model produksi) |
| CORS | `*` | `*` | `https://erp.internal` |
| Worker Uvicorn | 1 | 2 | 2–4 |
| Audit log | `logs/audit.jsonl` | volume persisten | volume persisten + log shipper |

Catatan penting: `OPENAI_API_KEY` mengendalikan **dua** hal sekaligus, yaitu
embedder dan LLM. Mengosongkan key pada instalasi yang indeksnya dibangun
dengan embedding OpenAI tidak cukup untuk “fallback ke offline”; ruang vektor
berubah dan hasil retrieval menjadi tidak bermakna. Perubahan mode embedding
selalu memerlukan rebuild indeks.

---

## 4. Deployment Lokal (Tanpa Docker)

### 4.1 Instalasi

```bash
cd /opt/erp-hybrid-rag
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

Untuk mesin tanpa GPU, unduhan `torch` dari `requirements.txt` dapat memakan
waktu. Dockerfile sudah memasang varian CPU secara eksplisit; untuk venv lokal,
pasang torch CPU lebih dahulu bila perlu:

```bash
pip install torch==2.5.1 --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
```

### 4.2 Build Indeks

```bash
python -m src.ingestion.indexer
```

Keluaran yang diharapkan (korpus saat ini):

```json
{
  "chunks": 81,
  "by_doc_type": {"sku": 40, "sop": 27, "regulasi": 14},
  "dim": 1536,
  "embedding_backend": "local-hashing-1536d",
  "vector_backend": "local-numpy",
  "duration_ms": 51.4
}
```

Angka `duration_ms` bergantung pada mesin. Yang wajib sama adalah `chunks`,
`by_doc_type`, dan backend yang diharapkan.

### 4.3 Menjalankan Layanan

```bash
# Terminal 1 — API
uvicorn src.api.main:app --host 0.0.0.0 --port 8000

# Terminal 2 — UI
streamlit run src/ui/app.py --server.address 0.0.0.0 --server.port 8501
```

### 4.4 Verifikasi

```bash
curl -s http://127.0.0.1:8000/api/v1/health | jq '{status, indexed_chunks, backends}'
curl -s -X POST http://127.0.0.1:8000/api/v1/query \
  -H 'Content-Type: application/json' \
  -d '{"question":"Berapa toleransi selisih kuantitas saat penerimaan barang?"}' \
  | jq '{refused, confidence_status, answer}'
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8501
```

Kriteria lulus:

- `/health` → `status="ok"`, `indexed_chunks=81`.
- `/query` → `refused=false`, jawaban memuat `2%`.
- UI → HTTP 200.

---

## 5. Deployment Docker dan Compose

### 5.1 Build Image

```bash
docker build -t erp-hybrid-rag:1.0.0 .
```

Image memasang `torch` CPU, `curl` untuk healthcheck, dan seluruh dependensi
`requirements.txt`. Indeks **tidak** dibangun saat image dibuat; indeks dibangun
saat startup pertama dari `data/raw` yang ikut disalin ke `/app`.

### 5.2 Menjalankan Container Tunggal

```bash
docker run --rm -p 8000:8000 \
  --env-file .env \
  -v "$PWD/data:/app/data" \
  -v "$PWD/logs:/app/logs" \
  erp-hybrid-rag:1.0.0
```

Mount `/app/data` wajib untuk persistensi indeks. Tanpa mount, setiap container
baru membangun ulang indeks dan kehilangan artefak hasil rebuild.

### 5.3 Docker Compose

```bash
cp .env.example .env
docker compose up --build -d
docker compose ps
```

| Layanan | Port host | Healthcheck |
|---|---|---|
| `api` | 8000 | `curl -fsS http://localhost:8000/api/v1/health` setiap 30 detik |
| `ui` | 8501 | Bergantung pada `api` berstatus healthy |

Compose saat ini mendefinisikan volume bernama `rag_index` yang dipasang ke
`/app/index`. Kode versi 1.0.0 menulis artefak ke `/app/data`, bukan
`/app/index`. Karena itu volume tersebut tidak menyimpan indeks. Untuk
persistensi yang benar, ubah bagian `volumes` layanan `api` menjadi:

```yaml
    volumes:
      - rag_data:/app/data
      - ./logs:/app/logs
      - ./eval:/app/eval
```

dan deklarasikan `rag_data` pada bagian `volumes:` di akhir berkas. Perubahan
ini juga harus disertai penghapusan referensi `rag_index`. Sampai perubahan
dilakukan, jangan mengandalkan `rag_index` untuk rollback.

Compose juga hanya meneruskan sebagian variabel melalui `environment`.
Variabel seperti `MIN_RERANK_SCORE`, `CONFIDENCE_*`, `CHUNK_*`, dan
`RRF_IDENTIFIER_WEIGHT` tidak ikut diteruskan. Untuk memakai seluruh isi
`.env`, tambahkan:

```yaml
    env_file:
      - .env
```

### 5.4 Log dan Penghentian

```bash
docker compose logs -f api
docker compose logs -f ui
docker compose stop
docker compose down          # tanpa -v agar volume tidak terhapus
```

Jangan menjalankan `docker compose down -v` pada produksi; perintah tersebut
menghapus volume indeks.

---

## 6. Inisialisasi Pinecone

### 6.1 Prasyarat

Pinecone hanya aktif bila **kedua** kredensial tersedia:

```bash
OPENAI_API_KEY=sk-...
PINECONE_API_KEY=...
PINECONE_INDEX_NAME=erp-hybrid-rag
PINECONE_ENVIRONMENT=us-east-1
PINECONE_CLOUD=aws
PINECONE_NAMESPACE=erp-prod
```

`Settings` menolak kombinasi Pinecone tanpa OpenAI karena vektor yang di-upsert
harus berasal dari model yang sama dengan vektor query.

### 6.2 Membuat Index

**Opsi A — otomatis (disarankan).** Jalankan build; `PineconeDenseIndex`
membuat index bila belum ada, dengan:

- dimensi = `dim` pada manifest (1536 untuk `text-embedding-3-small`),
- metrik `cosine`,
- `ServerlessSpec(cloud=PINECONE_CLOUD, region=PINECONE_ENVIRONMENT)`.

```bash
export OPENAI_API_KEY=sk-...
export PINECONE_API_KEY=...
python -m src.ingestion.indexer
```

Proses menunggu index siap hingga 60 detik (30 percobaan × 2 detik). Bila
belum siap, build gagal dengan `Pinecone index <nama> tidak siap setelah 60 detik`.

**Opsi B — manual.** Buat index di konsol Pinecone dengan nama yang sama,
dimensi 1536, metrik cosine, dan region yang sesuai. Jangan membuat index
dengan dimensi berbeda; vektor tidak dapat di-upsert.

### 6.3 Urutan Build yang Benar

1. Set kredensial dan parameter index.
2. Pastikan `data/raw` berisi korpus final.
3. Jalankan `python -m src.ingestion.indexer` **atau** `POST /api/v1/ingest`.
4. Build akan memanggil `reset()` yang menghapus seluruh vektor pada namespace
   `PINECONE_NAMESPACE`, lalu meng-upsert batch 100 vektor.
5. Verifikasi `/health`:

```bash
curl -s http://127.0.0.1:8000/api/v1/health \
  | jq '{indexed_chunks, vector_store:.backends.vector_store, dense:.backends.dense, embedding:.backends.embedding}'
```

Contoh yang diharapkan:

```json
{
  "indexed_chunks": 81,
  "vector_store": "pinecone:erp-hybrid-rag",
  "dense": "pinecone:erp-hybrid-rag/erp-prod",
  "embedding": "openai:text-embedding-3-small"
}
```

6. Verifikasi jumlah vektor di Pinecone:

```python
from pinecone import Pinecone

pc = Pinecone(api_key="...")
stats = pc.Index("erp-hybrid-rag").describe_index_stats()
print(stats.namespaces)
```

Jumlah vektor pada namespace harus sama dengan `chunks` (81 untuk korpus ini).

### 6.4 Peringatan Operasional

- `reset()` menghapus **seluruh** vektor di namespace, bukan hanya vektor yang
  akan diperbarui. Jangan berbagi namespace dengan aplikasi lain.
- Perubahan `EMBEDDING_MODEL` atau dimensi memerlukan index baru atau
  penghapusan index lama. Gunakan nama index berbeda untuk migrasi
  (mis. `erp-hybrid-rag-v2`) agar rollback mungkin.
- Metadata yang difilter (`doc_type`, `sku_code`, `source_doc`,
  `effective_date`) sudah ditulis oleh `DocumentChunk.to_metadata()`. Jangan
  mengubah nama field tanpa memperbarui `_pinecone_filter()`.
- Bila Pinecone tidak dapat diakses, API tetap hidup tetapi `/query` gagal pada
  tahap dense. Fallback ke index lokal hanya sah bila `data/dense_index.npz`
  ada dan dibangun dengan embedder yang sama.

---

## 7. Pembaruan Katalog SKU Berkala

Katalog SKU adalah sumber kebenaran untuk profil barang. Perubahan harga atau
stok **tidak** termasuk; katalog hanya memuat atribut yang diindeks.

### 7.1 Struktur Berkas

`data/raw/katalog_sku.csv`, UTF-8, pemisah koma, header persis:

```csv
sku_code,nama_barang,kategori,spesifikasi_teknis,satuan,lokasi_rak,status_aktif
```

Aturan yang ditegakkan parser:

- Semua kolom wajib ada.
- Setiap baris dengan `sku_code` tidak boleh memiliki kolom kosong.
- `sku_code` unik; duplikat menghasilkan `chunk_id duplikat` saat build.
- Baris tanpa `sku_code` dilewati.

Aturan yang disarankan (tidak ditegakkan kode):

- Kode mengikuti pola `SKU-<KATEGORI>-<4 digit>-<huruf>`, huruf besar.
- `status_aktif` hanya `Aktif` atau `Nonaktif`.
- `lokasi_rak` mengikuti format `WH-<KOTA>-<ZONA>-<BARIS>-<RAK>`.
- Tidak ada baris kosong di tengah file.

### 7.2 Jadwal

| Aktivitas | Frekuensi | Pemilik |
|---|---|---|
| Penambahan SKU baru | Mingguan atau saat ada SKU baru | Tim Pengadaan |
| Perubahan spesifikasi/lokasi rak | Bulanan | Kepala Gudang |
| Penonaktifan SKU | Bulanan | Tim Pengadaan |
| Rebuild indeks | Setelah setiap perubahan | DevOps |
| Verifikasi kualitas | Setelah rebuild | QA |

### 7.3 Prosedur

```bash
cd /opt/erp-hybrid-rag

# 1. Backup artefak saat ini
STAMP=$(date +%Y%m%d-%H%M)
mkdir -p data/backups
cp -a data/bm25_index.pkl "data/backups/bm25_index-$STAMP.pkl"
cp -a data/dense_index.npz "data/backups/dense_index-$STAMP.npz" 2>/dev/null || true
cp -a data/index_manifest.json "data/backups/index_manifest-$STAMP.json"
sha256sum data/backups/*"$STAMP"* > "data/backups/SHA256-$STAMP.txt"

# 2. Validasi CSV sebelum menyentuh indeks
python - <<'PY'
import csv
from collections import Counter

path = "data/raw/katalog_sku.csv"
required = ["sku_code","nama_barang","kategori","spesifikasi_teknis","satuan","lokasi_rak","status_aktif"]
with open(path, newline="", encoding="utf-8") as fh:
    reader = csv.DictReader(fh)
    missing = [c for c in required if c not in (reader.fieldnames or [])]
    assert not missing, f"kolom hilang: {missing}"
    rows = list(reader)
codes = [r["sku_code"].strip() for r in rows if r["sku_code"].strip()]
dupes = [code for code, n in Counter(codes).items() if n > 1]
assert not dupes, f"SKU duplikat: {dupes}"
for i, row in enumerate(rows, start=2):
    empty = [c for c in required if not (row.get(c) or "").strip()]
    assert not empty, f"baris {i} ({row.get('sku_code')}) kosong: {empty}"
print(f"OK: {len(codes)} SKU unik")
PY

# 3. Rebuild (pilih salah satu)
python -m src.ingestion.indexer
# atau, saat API berjalan:
# curl -s -X POST http://127.0.0.1:8000/api/v1/ingest \
#   -H 'Content-Type: application/json' -d '{"rebuild":true,"reset_state":true}'

# 4. Verifikasi jumlah dan checksum
python - <<'PY'
import json
m = json.load(open("data/index_manifest.json"))
print(json.dumps({k: m[k] for k in ("chunks","by_doc_type","built_at","files")}, indent=2))
PY
```

### 7.4 Verifikasi Setelah Rebuild

1. `chunks` bertambah/berkurang sesuai jumlah SKU yang berubah.
2. `by_doc_type.sku` sama dengan jumlah baris CSV valid.
3. Checksum berkas sumber pada manifest berubah bila CSV berubah.
4. Uji lima SKU: satu SKU baru, satu SKU yang diubah, satu SKU nonaktif, satu
   SKU dengan kode mirip, satu kode yang tidak ada (harus ditolak).
5. Jalankan `POST /api/v1/evaluate`; `retrieval_hit_rate` tidak boleh turun.
6. Jalankan benchmark; gate pada `TEST_PLAN_STRATEGY.md` harus tetap lulus.

### 7.5 Rollback

```bash
# Hentikan API terlebih dahulu agar tidak membaca artefak setengah jadi
cp -a data/backups/bm25_index-$STAMP.pkl data/bm25_index.pkl
cp -a data/backups/dense_index-$STAMP.npz data/dense_index.npz
cp -a data/backups/index_manifest-$STAMP.json data/index_manifest.json
# Jalankan ulang API
```

Rollback artefak tanpa rollback CSV akan membuat manifest tidak cocok dengan
sumber. Catat pasangan (CSV, artefak, manifest) sebagai satu unit rilis.

---

## 8. Pencadangan dan Pemulihan `bm25_index.pkl`

### 8.1 Isi Artefak

`data/bm25_index.pkl` adalah pickle Python berisi:

| Kunci | Isi |
|---|---|
| `version` | `BM25_FORMAT_VERSION` = 1 |
| `built_at` | ISO-8601 UTC |
| `chunks` | Daftar `DocumentChunk.model_dump()` |
| `corpus_tokens` | Token per chunk |
| `bm25` | Objek `rank_bm25.BM25Okapi` |

Artefak ini memuat seluruh teks chunk, sehingga diperlakukan sebagai data
internal, bukan file publik. Jangan memuat pickle dari sumber yang tidak
tepercaya.

### 8.2 Kebijakan Backup

| Aspek | Kebijakan |
|---|---|
| Frekuensi | Setiap rebuild, sebelum dan sesudah |
| Retensi lokal | 3 versi terakhir |
| Retensi off-host | 1 salinan mingguan, 90 hari |
| Integritas | `sha256sum` disimpan bersama artefak |
| Lokasi | `data/backups/` dan object storage internal |
| Enkripsi | Wajib bila backup keluar dari host |

Perintah backup:

```bash
STAMP=$(date +%Y%m%d-%H%M)
mkdir -p data/backups
cp -a data/bm25_index.pkl "data/backups/bm25_index-$STAMP.pkl"
cp -a data/index_manifest.json "data/backups/index_manifest-$STAMP.json"
sha256sum "data/backups/bm25_index-$STAMP.pkl" \
          "data/backups/index_manifest-$STAMP.json" \
  | tee "data/backups/SHA256-$STAMP.txt"
```

Salin ke lokasi off-host:

```bash
rsync -av --partial data/backups/ backup-host:/srv/backup/erp-hybrid-rag/
```

### 8.3 Prosedur Restore

```bash
# 1. Hentikan API (Docker atau systemd)
docker compose stop api
# atau: systemctl stop erp-hybrid-rag

# 2. Verifikasi checksum backup (ganti nilai STAMP dengan backup yang dipilih)
cd /opt/erp-hybrid-rag
STAMP=20261212-0800
sha256sum -c "data/backups/SHA256-$STAMP.txt"

# 3. Simpan artefak rusak untuk investigasi
mv data/bm25_index.pkl "data/bm25_index.pkl.corrupt.$(date +%s)"

# 4. Restore
cp -a "data/backups/bm25_index-$STAMP.pkl" data/bm25_index.pkl
cp -a "data/backups/index_manifest-$STAMP.json" data/index_manifest.json

# 5. Konsistensi dense index
ls -l data/dense_index.npz data/index_manifest.json

# 6. Jalankan API dan verifikasi
docker compose start api
curl -s http://127.0.0.1:8000/api/v1/health | jq '{status, indexed_chunks}'
curl -s -X POST http://127.0.0.1:8000/api/v1/query \
  -H 'Content-Type: application/json' \
  -d '{"question":"Berapa toleransi selisih kuantitas saat penerimaan barang?"}' \
  | jq '{refused, answer}'
```

### 8.4 Kompatibilitas

- Pickle bergantung pada versi Python dan `rank_bm25`. Restore hanya sah pada
  runtime Python 3.11 dengan `rank-bm25==0.2.2`.
- `BM25Index.load()` menolak `version` selain 1 dengan pesan
  `versi artefak BM25 tidak didukung: <versi>`.
- `bm25_index.pkl` harus dipulihkan bersama `index_manifest.json` dan
  `dense_index.npz` dari build yang sama. Mencampur artefak dari build berbeda
  dapat menghasilkan chunk yang tidak konsisten antara BM25 dan dense index.
- Pada mode Pinecone, tidak ada `dense_index.npz`; pemulihan dense dilakukan
  dengan rebuild/upsert ulang ke namespace.

---

## 9. Pemantauan

### 9.1 Pemeriksaan Rutin

| Pemeriksaan | Perintah | Frekuensi |
|---|---|---|
| Status API | `curl -s localhost:8000/api/v1/health` | 30 detik (healthcheck) |
| Jumlah chunk | `jq .indexed_chunks` pada `/health` | 5 menit |
| Backend aktif | `jq .backends` pada `/health` | Setiap deploy |
| Statistik manifest | `curl -s localhost:8000/api/v1/stats` | Harian |
| Error 5xx | `docker compose logs api | grep ' 500 '` | 5 menit |
| Refusal rate | Analisis `logs/audit.jsonl` | Jam-an |
| Latensi | `X-Process-Time-ms` dan `latency_ms` audit | Jam-an |
| Disk | `df -h /opt/erp-hybrid-rag` | Harian |
| Ukuran audit | `du -h logs/audit.jsonl` | Harian |
| Benchmark | `eval/benchmark_results.json` | Setiap rilis |

### 9.2 Event Audit

`logs/audit.jsonl` berisi satu objek JSON per baris dengan `ts` dan `event`.
Event yang ditulis kode:

| Event | Pemicu | Field penting |
|---|---|---|
| `request_error` | Exception lolos dari middleware | `request_id`, `method`, `path`, `latency_ms` |
| `request_invalid` | Validasi 422 | `request_id`, `path`, `errors` |
| `ingest` | `/ingest` sukses | `chunks`, `by_doc_type`, `duration_ms` |
| `query` | `/query` selesai | `question` (≤160 char), `refused`, `confidence`, `injection_detected`, `latency_ms` |
| `evaluate` | `/evaluate` selesai | `run_id`, `n_questions`, `metrics` |

Audit tidak memuat jawaban lengkap, isi dokumen, atau API key.

### 9.3 Ambang Alarm yang Disarankan

| Metrik | Ambang | Tingkat | Tindakan |
|---|---|---|---|
| `/health` gagal 3× berturut-turut | 90 detik | Kritis | §10.1 |
| `status != "ok"` | 1 kali | Kritis | §10.2 |
| `indexed_chunks == 0` | segera | Kritis | §10.2 |
| Error 5xx > 1% selama 5 menit | 5 menit | Tinggi | §10.4 |
| Refusal rate > 30% selama 1 jam | 1 jam | Tinggi | §10.6 |
| `injection_detected=true` > 10 dalam 5 menit | 5 menit | Tinggi | §10.7 |
| p95 `latency_ms` > 2.000 ms (dengan LLM) | 10 menit | Sedang | §10.8 |
| Disk > 85% | 15 menit | Tinggi | §10.9 |
| Audit log tidak bertambah 10 menit saat ada trafik | 10 menit | Sedang | §10.9 |

Angka di atas adalah titik awal. Sesuaikan dengan baseline produksi setelah
dua minggu pemantauan.

### 9.4 Rotasi Log

`logs/audit.jsonl` dibuka dengan mode append per penulisan, sehingga aman
di-rotasi dengan `copytruncate`:

```
/opt/erp-hybrid-rag/logs/audit.jsonl {
    daily
    rotate 90
    compress
    missingok
    notifempty
    copytruncate
}
```

Simpan minimal 90 hari untuk kebutuhan audit. Untuk retensi lebih panjang,
kirim ke sistem log terpusat (Loki/ELK) dan arsipkan.

---

## 10. Runbook Pemulihan Insiden

### 10.1 API Tidak Dapat Diakses

**Gejala:** koneksi ditolak, healthcheck gagal, UI menampilkan error backend.

**Diagnosis:**

```bash
docker compose ps
docker compose logs --tail=200 api
curl -v http://127.0.0.1:8000/api/v1/health
ss -ltnp | grep 8000
df -h
```

**Tindakan:**

1. Bila container berhenti, periksa log startup. Penyebab umum: `.env` tidak
   valid, `PINECONE_API_KEY` tanpa `OPENAI_API_KEY`, atau artefak indeks rusak.
2. Bila port bentrok, hentikan proses lain atau ubah port publish.
3. Bila disk penuh, lihat §10.9.
4. Bila konfigurasi valid tetapi startup gagal pada `BM25Index.load`, lihat §10.5.
5. Setelah perbaikan, jalankan `docker compose up -d` dan verifikasi `/health`.

### 10.2 Status `degraded` atau `indexed_chunks = 0`

**Gejala:** `/health` mengembalikan `status="degraded"`, atau jumlah chunk nol.

**Diagnosis:**

```bash
ls -l data/bm25_index.pkl data/index_manifest.json data/dense_index.npz
cat data/index_manifest.json
docker compose logs api | grep -i 'state siap\|membangun index'
```

**Tindakan:**

1. Bila artefak hilang, bangun ulang: `python -m src.ingestion.indexer`.
2. Bila `data/raw` kosong atau tidak lengkap, pulihkan dari repository/backup
   sebelum rebuild.
3. Bila rebuild gagal karena CSV tidak valid, perbaiki CSV (lihat §7.3).
4. Setelah rebuild, verifikasi `chunks` dan `by_doc_type` sesuai harapan.
5. Restart API agar state memuat indeks baru.

### 10.3 Ketidakcocokan Dimensi Setelah Perubahan Model

**Gejala:** `/query` mengembalikan 500; log memuat `ValueError` bentuk matriks
(`shapes ... not aligned`) atau Pinecone menolak vektor dengan dimensi salah.

**Penyebab:** `EMBEDDING_MODEL`, `EMBEDDING_DIM`, atau `OPENAI_API_KEY` berubah
tanpa rebuild, sehingga vektor query tidak sebanding dengan vektor index.

**Diagnosis:**

```bash
jq '{dim, embedding, vector_backend}' data/index_manifest.json
grep -E 'EMBEDDING_MODEL|EMBEDDING_DIM|OPENAI_API_KEY' .env | sed 's/=.*/=<diisi>/'
```

**Tindakan:**

1. Hentikan API.
2. Samakan konfigurasi embedder dengan manifest, **atau** rebuild indeks dengan
   konfigurasi baru.
3. Untuk Pinecone dengan dimensi berbeda, buat index baru (nama berbeda) atau
   hapus index lama; jangan mencampur dimensi.
4. Rebuild: `python -m src.ingestion.indexer`.
5. Jalankan ulang benchmark; gate kualitas harus lulus.
6. Nyalakan API dan uji lima pertanyaan emas.

**Rollback:** kembalikan kode, `.env`, dan artefak indeks dari build sebelumnya
sebagai satu unit.

### 10.4 Lonjakan Error 500

**Diagnosis:**

```bash
docker compose logs --tail=500 api | grep -E 'ERROR|Traceback|unhandled'
grep '"event": "request_error"' logs/audit.jsonl | tail -20
```

**Tindakan:**

1. Ambil `request_id` dari respons atau audit, lalu cari baris log yang sama.
2. Bila error berasal dari LLM eksternal (timeout/429), lihat §10.10.
3. Bila error berasal dari indeks, lihat §10.5.
4. Bila error berasal dari bug baru setelah deploy, rollback ke image sebelumnya
   (§11.3).
5. Jangan menonaktifkan exception handler; envelope error diperlukan klien.

### 10.5 Artefak BM25 Rusak

**Gejala:** startup gagal dengan `UnpicklingError`, `EOFError`, atau
`versi artefak BM25 tidak didukung`.

**Diagnosis:**

```bash
python - <<'PY'
import pickle
with open("data/bm25_index.pkl", "rb") as fh:
    payload = pickle.load(fh)
print(payload.get("version"), len(payload.get("chunks", [])))
PY
```

**Tindakan:**

1. Restore backup terakhir yang lolos checksum (§8.3).
2. Bila tidak ada backup, rebuild dari `data/raw`:
   `python -m src.ingestion.indexer`.
3. Setelah restore, pastikan `dense_index.npz` dan manifest berasal dari build
   yang sama.
4. Verifikasi `/health` dan lima pertanyaan emas.

### 10.6 Refusal Rate Meningkat Tiba-tiba

**Gejala:** lebih dari 30% `/query` menghasilkan `refused=true`.

**Diagnosis:**

```bash
python - <<'PY'
import json
from collections import Counter
rows = [json.loads(l) for l in open("logs/audit.jsonl") if '"event": "query"' in l]
recent = rows[-200:]
print("n", len(recent))
print(Counter(r.get("refusal_reason") for r in recent if r.get("refused")).most_common(10))
PY
```

**Tindakan:**

1. Bila alasan didominasi `Tidak ada dokumen...` atau overlap rendah, periksa
   apakah indeks baru kehilangan dokumen atau chunking berubah.
2. Bila didominasi atribut (`harga`, `supplier`), itu perilaku benar; tinjau
   apakah pengguna salah ranah, bukan sistem.
3. Bila didominasi ambang kepercayaan, bandingkan `RERANKER_MODEL` dan
   `MIN_RERANK_SCORE` dengan baseline; model cross-encoder yang gagal dimuat
   akan jatuh ke lexical dan mengubah skor.
4. Bila baru terjadi setelah rebuild, rollback indeks (§7.5).
5. Catat contoh pertanyaan dan `request_id` untuk analisis QA.

### 10.7 Lonjakan Prompt Injection

**Gejala:** banyak `injection_detected=true` atau `request_invalid` pada audit.

**Tindakan:**

1. Sistem sudah menolak sebelum retrieval dan LLM; tidak ada tindakan darurat
   pada aplikasi.
2. Identifikasi sumber trafik pada reverse proxy/WAF dan terapkan pembatasan.
3. Jangan menghapus pola deteksi untuk “mengurangi false positive” tanpa uji
   regresi; pola adalah kontrol keamanan.
4. Bila ada indikasi kebocoran prompt, rotasi instruksi sistem dan tinjau log
   akses. API v1.0.0 tidak menyimpan system prompt atau jawaban lengkap; audit
   hanya memuat pertanyaan hingga 160 karakter.

### 10.8 Latensi Tinggi

**Diagnosis:**

```bash
grep '"event": "query"' logs/audit.jsonl | tail -50 | jq -s 'map(.latency_ms) | {n:length, max:max, avg:(add/length)}'
```

**Penyebab umum dan tindakan:**

| Penyebab | Tanda | Tindakan |
|---|---|---|
| Cold start cross-encoder | Permintaan pertama setelah restart lambat | Warm-up dengan satu `/query` sebelum menerima trafik |
| CPU jenuh | Load average tinggi, semua request lambat | Tambah vCPU atau worker; pantau memori |
| Rebuild bersamaan | `/ingest` berjalan | Jadwalkan rebuild di luar jam sibuk |
| Pinecone jaringan | `timings_ms.dense` tinggi | Cek konektivitas/region; pertimbangkan index lokal |
| LLM eksternal lambat | `latency_ms` tinggi tetapi `timings_ms` retrieval rendah | Cek status provider; turunkan `LLM_MAX_TOKENS` |

### 10.9 Disk Penuh atau Audit Gagal Ditulis

**Gejala:** log memuat `gagal menulis audit log ke ...`; `df` menunjukkan 100%.

**Tindakan:**

1. Kosongkan ruang: rotasi audit, hapus image/tag lama, hapus backup melebihi
   retensi.
2. Jangan menghapus `data/bm25_index.pkl` atau `data/index_manifest.json` untuk
   menghemat ruang; keduanya diperlukan layanan.
3. Setelah ruang tersedia, verifikasi audit kembali bertambah dengan mengirim
   satu `/query`.
4. Bila disk penuh saat rebuild, hentikan API, bebaskan ruang, lalu ulangi
   rebuild dari awal; artefak setengah jadi harus dianggap tidak valid.

### 10.10 Gangguan Provider LLM/Embedding

**Gejala:** `/query` 500 dengan error OpenAI (timeout, 401, 429), atau
`embedding OpenAI gagal setelah 3 percobaan`.

**Tindakan:**

1. Verifikasi kredensial dan kuota di sisi provider.
2. Bila `OPENAI_BASE_URL` dipakai, pastikan endpoint kompatibel dan model
   tersedia.
3. **Jangan** mengosongkan `OPENAI_API_KEY` untuk “fallback” bila indeks
   dibangun dengan embedding OpenAI; ruang vektor berubah. Pilihan yang sah:
   - tunggu pemulihan provider,
   - arahkan `OPENAI_BASE_URL` ke provider cadangan yang kompatibel dengan
     model yang sama,
   - atau rebuild indeks dengan embedder lokal, yang mengubah kualitas dan
     memerlukan benchmark ulang.
4. Bila gangguan hanya pada LLM generasi, tidak ada flag terpisah untuk
   melewati LLM; jawaban tetap memerlukan LLM. Rencanakan provider cadangan
   pada rilis berikutnya.

### 10.11 UI Streamlit Tidak Dapat Menghubungi API

**Gejala:** UI menampilkan “Gagal memanggil backend”.

**Diagnosis:**

```bash
docker compose logs --tail=100 ui
docker compose exec ui curl -s http://api:8000/api/v1/health
```

**Tindakan:**

1. Pastikan `API_BASE_URL=http://api:8000/api/v1` pada container UI, bukan
   `localhost`.
2. Pastikan layanan `api` healthy; `depends_on` hanya menunda start, tidak
   menjamin API tetap hidup.
3. Bila API di host lain, gunakan URL internal yang dapat dijangkau container.
4. Periksa CORS hanya bila UI memanggil dari domain lain; Streamlit memanggil
   server-side, sehingga CORS umumnya tidak relevan.

### 10.12 Eskalasi

| Tingkat | Kondisi | Penerima |
|---|---|---|
| L1 | Gangguan dapat dipulihkan dengan restart/rebuild | On-call DevOps |
| L2 | Data korup, indeks tidak dapat dibangun, error menetap | ML Engineer |
| L3 | Kehilangan data, kebocoran kredensial, eksposur publik | Head of Engineering + Security |
| Bisnis | Penolakan berulang pada proses gudang/pajak | Kepala Gudang / Head of Finance |

Sertakan pada setiap eskalasi: waktu kejadian, `request_id`, endpoint, payload
tanpa data sensitif, gejala, tindakan yang sudah dicoba, dan hasil `/health`.

---

## 11. Prosedur Rilis dan Rollback

### 11.1 Definisi Unit Rilis

Satu rilis terdiri dari:

1. Kode (image tag / commit),
2. `data/raw` (korpus),
3. artefak indeks (`bm25_index.pkl`, `dense_index.npz`, `index_manifest.json`),
4. konfigurasi `.env` yang kompatibel.

Keempatnya harus naik/turun bersama. Mencampur kode lama dengan indeks baru
menghasilkan kegagalan dimensi atau sitasi yang menunjuk chunk salah.

### 11.2 Urutan Rilis

```bash
# 1. Pastikan working tree bersih dan tes lulus
python -m pytest -q

# 2. Benchmark dan gate
python eval/run_ragas_benchmark.py
python - <<'PY'
import json
s = json.load(open("eval/benchmark_results.json"))["modes"]["hybrid_rrf_rerank"]["summary"]
assert s["context_recall"] >= 0.95
assert s["context_precision"] >= 0.90
assert s["sku_exact_match_recall_at_3"] >= 0.95
assert s["refusal_accuracy"] == 1.0
print("GATE OK")
PY

# 3. Backup indeks dan konfigurasi
STAMP=$(date +%Y%m%d-%H%M)
cp -a data/bm25_index.pkl "data/backups/bm25_index-$STAMP.pkl"
cp -a data/index_manifest.json "data/backups/index_manifest-$STAMP.json"
cp -a data/dense_index.npz "data/backups/dense_index-$STAMP.npz" 2>/dev/null || true
cp -a .env "data/backups/env-$STAMP" && chmod 600 "data/backups/env-$STAMP"

# 4. Build image dengan tag versi
docker build -t erp-hybrid-rag:1.0.0 .

# 5. Deploy
docker compose up -d --no-deps api
docker compose up -d --no-deps ui

# 6. Verifikasi
curl -fsS http://127.0.0.1:8000/api/v1/health | jq .
curl -fsS -X POST http://127.0.0.1:8000/api/v1/query \
  -H 'Content-Type: application/json' \
  -d '{"question":"Berapa toleransi selisih kuantitas saat penerimaan barang?"}' \
  | jq '{refused, confidence_status}'
```

### 11.3 Rollback

| Skenario | Tindakan |
|---|---|
| Kode baru bermasalah | `docker compose down` lalu jalankan image tag sebelumnya |
| Indeks baru buruk | Hentikan API, restore `bm25_index.pkl`, `dense_index.npz`, dan manifest dari backup, start ulang |
| Perubahan model embedding | Rollback kode **dan** indeks; samakan `dim` pada manifest |
| Pinecone bermasalah | Aktifkan index lokal hanya bila `dense_index.npz` tersedia dan dibangun dengan embedder yang sama; jika tidak, rebuild lokal |
| Konfigurasi salah | Restore `.env` dari backup, restart |

Verifikasi pasca-rollback: `/health` ok, jumlah chunk sesuai, lima pertanyaan
emas terjawab dengan sitasi yang benar.

---

## 12. Checklist Go-Live

- [ ] `.env` produksi diisi melalui secret manager; izin file `600`.
- [ ] `ENVIRONMENT=production`; CORS hanya `https://erp.internal`.
- [ ] `OPENAI_API_KEY` dan `PINECONE_API_KEY` (bila dipakai) tervalidasi.
- [ ] `data/raw` berisi korpus final dan checksum manifest sesuai.
- [ ] `data/index_manifest.json` menunjukkan `dim` yang sesuai model.
- [ ] `/api/v1/health` → `status="ok"`, `indexed_chunks` sesuai harapan.
- [ ] `pytest` → 145 lulus pada commit yang dirilis.
- [ ] Benchmark terbaru lulus seluruh gate `TEST_PLAN_STRATEGY.md`.
- [ ] `eval/benchmark_report.md` dilampirkan pada catatan rilis.
- [ ] Backup indeks dibuat dan diuji restore di lingkungan non-produksi.
- [ ] Rotasi audit log dan retensi 90 hari dikonfigurasi.
- [ ] Healthcheck, alert, dan kanal eskalasi aktif.
- [ ] Tim gudang, pengadaan, dan audit dilatih membaca sitasi dan penolakan.
- [ ] API tidak diekspos ke internet publik tanpa autentikasi.

---

## 13. Troubleshooting Cepat

| Gejala | Penyebab umum | Solusi |
|---|---|---|
| `PINECONE_API_KEY terisi tetapi OPENAI_API_KEY kosong` | Konfigurasi tidak konsisten | Isi OpenAI key atau hapus Pinecone key |
| `CONFIDENCE_MEDIUM harus lebih kecil dari CONFIDENCE_HIGH` | Ambang tertukar | Perbaiki `.env` |
| `artefak BM25 tidak ditemukan` | Belum build | `python -m src.ingestion.indexer` |
| `versi artefak BM25 tidak didukung` | Artefak lama/baru tidak cocok | Restore backup atau rebuild |
| `tidak ada chunk yang dihasilkan dari data/raw` | Korpus kosong/salah path | Periksa `data/raw` dan `DATA_DIR` |
| `kolom wajib hilang pada katalog_sku.csv` | Header CSV berubah | Samakan dengan header baku |
| `baris N (SKU) punya kolom kosong` | Sel kosong | Lengkapi atau hapus baris |
| `chunk_id duplikat` | SKU ganda | Deduplikasi CSV |
| `dataset harus berada di dalam direktori data/` | Path di luar `data/` | Pindahkan dataset atau gunakan default |
| `dataset tidak ditemukan` | Path salah | Gunakan `data/eval/golden_dataset.json` |
| `benchmark belum dijalankan` | `/eval/latest` legacy | Jalankan runner atau gunakan `/evaluate` |
| `dokumen X tidak ditemukan` | `doc_id` salah | Cek `/skus` atau ejaan kode |
| `CrossEncoder` gagal dimuat | Model tidak dapat diunduh | Set `RERANKER_MODEL=lexical` atau siapkan cache HF |
| `ModuleNotFoundError: sentence_transformers` | Dependensi tidak terpasang | `pip install -r requirements.txt` |
| UI 502 | `API_BASE_URL` salah | Gunakan `http://api:8000/api/v1` |
| Streamlit tab Metrik kosong | Skema benchmark legacy | Lihat TD-08 pada `CODE_DOCUMENTATION.md` |

---

## 14. Keamanan Operasional

1. API v1.0.0 tidak memiliki autentikasi. Batasi akses melalui jaringan
   internal, firewall, atau reverse proxy dengan autentikasi.
2. Rotasi `OPENAI_API_KEY` dan `PINECONE_API_KEY` setiap 90 hari atau segera
   setelah dugaan kebocoran.
3. Jangan menaruh kredensial di `Dockerfile`, `docker-compose.yml`, atau
   repository.
4. Audit log tidak memuat jawaban penuh, tetapi tetap memuat potongan
   pertanyaan. Perlakukan sebagai data internal.
5. `bm25_index.pkl` memuat teks dokumen. Backup harus terenkripsi bila keluar
   dari host.
6. Jangan memuat pickle dari sumber tidak tepercaya.
7. Tinjau dataset untuk PII sebelum menambah dokumen nyata; kolom yang tidak
   diindeks sebaiknya tidak dimasukkan ke `data/raw`.
8. Batasi akses ke `/docs` dan `/redoc` pada produksi bila tidak diperlukan.
