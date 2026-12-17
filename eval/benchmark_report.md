# Benchmark RAG — Baseline Dense-Only vs Hybrid + Reranker

- **Dijalankan:** 2026-12-17T08:58:50+00:00
- **Dataset:** `data/eval/golden_dataset.json` (sha256 `d911c75591753317`)
- **Jumlah pertanyaan:** 20 (18 berjawaban, 2 negatif)
- **Top-k konteks:** 4
- **Engine metrik:** `native`
- **Catatan engine:** formula RAGAS deterministik (tanpa LLM judge); lihat bagian Metodologi.
- **Backend:** dense `local-numpy`, sparse `bm25 (81 chunk)`, reranker `cross-encoder:BAAI/bge-reranker-base (fallback lexical)`

## 1. Perbandingan Utama

| Metrik | A. Dense-Only | B0. Hybrid RRF | B. Hybrid + Reranker | Δ (B − A) |
|---|---:|---:|---:|---:|
| Faithfulness | 0.778 | 1.000 | 1.000 | ▲ +0.222 |
| Answer relevancy | 0.259 | 0.297 | 0.285 | ▲ +0.027 |
| Context precision | 0.781 | 0.991 | 0.986 | ▲ +0.205 |
| Context recall | 0.833 | 1.000 | 1.000 | ▲ +0.167 |
| ERP: SKU exact recall@3 | 0.571 | 1.000 | 1.000 | ▲ +0.429 |
| ERP: jawaban menyebut identifier | 0.722 | 0.944 | 0.944 | ▲ +0.222 |
| ERP: cakupan sitasi | 0.778 | 1.000 | 1.000 | ▲ +0.222 |
| ERP: berhasil dijawab | 0.778 | 1.000 | 1.000 | ▲ +0.222 |
| ERP: penolakan benar (negatif) | 1.000 | 1.000 | 1.000 | = +0.000 |
| Latency p50 (ms) | 0.840 | 1.050 | 1.410 | ▲ +0.570 |

B menyelesaikan 18/18 pertanyaan berjawaban; A menyelesaikan 14/18.

## 2. Metrik per Kategori (A vs B)

| Kategori | n | Context recall A | Context recall B | SKU recall@3 A | SKU recall@3 B |
|---|---:|---:|---:|---:|---:|
| audit_pajak | 4 | 1.000 | 1.000 | n/a | n/a |
| negative_unanswerable | 2 | n/a | n/a | n/a | n/a |
| sku_lookup | 7 | 0.571 | 1.000 | 0.571 | 1.000 |
| sop_gudang | 7 | 1.000 | 1.000 | n/a | n/a |

## 3. Kasus Gagal pada Mode B

| ID | Pertanyaan | Identifier diharapkan | Refused | Alasan |
|---|---|---|---|---|
| Q02 | Apa perbedaan antara SKU-ELC-8849-B dan SKU-ELC-8849-C? | SKU-ELC-8849-B, SKU-ELC-8849-C | tidak | - |

## 4. Contoh Perbedaan Peringkat

| ID | Target | Peringkat target di A | Peringkat target di B |
|---|---|---|---|
| Q01 | SKU-ELC-8849-B | tidak ada | 1 |
| Q02 | SKU-ELC-8849-B | tidak ada | 1 |
| Q04 | SKU-ELC-7720-B | tidak ada | 1 |
| Q05 | SKU-KLT-1275-A | 3 | 1 |
| Q13 | SOP-WH-001 | 3 | 2 |

## 5. Metodologi

Engine `native` mengikuti definisi RAGAS dengan penilai deterministik: **faithfulness** = proporsi klaim jawaban yang tumpang tindih tokennya ≥ 0,6 dengan konteks; **answer_relevancy** = cosine(embedding pertanyaan, embedding jawaban); **context_precision** = average precision biner atas chunk yang memuat identifier target; **context_recall** = proporsi identifier target yang tercakup konteks. Relevansi dinilai dari metadata (kode SKU, ID SOP, nomor pasal), bukan kemiripan teks, sehingga tidak bisa lulus karena parafrase.
Pertanyaan negatif (2 item) tidak dihitung pada metrik konteks karena tidak punya ground truth; perilakunya dinilai lewat `refusal_accuracy`.

## 6. Batasan

- Reranker pada run ini mengikuti `RERANKER_MODEL` di environment; bila `lexical`, kolom reranker adalah fallback leksikal, bukan cross-encoder neural.
- Bila `OPENAI_API_KEY`/Pinecone tidak diisi, dense memakai embedding hashing lokal; angka absolut dapat berbeda dengan produksi, tetapi perbandingan A vs B tetap sah karena keduanya memakai backend yang sama.
- Golden dataset berisi 20 pertanyaan; cukup untuk regresi komparatif, belum untuk klaim statistik.
