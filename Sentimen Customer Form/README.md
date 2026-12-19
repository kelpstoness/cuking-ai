---
title: Bilik Kucing Sentiment API
sdk: docker
app_port: 7860
---

# Bilik Kucing Sentiment API

Layanan FastAPI ini mengklasifikasikan komentar yang dikirim setelah pengguna menerima rekomendasi kucing. Backend Express mengirim teks komentar, lalu menerima label sentimen, skor 0–100, dan penanda untuk tinjauan manual.

[Kontrak API](KONTRAK-API.md) | [Postman Collection](postman/Bilik_Kucing_Sentimen_Rekomendasi.postman_collection.json) | [Panduan Postman](postman/README.md) | [Swagger online](https://artixz20-fundtest.hf.space/docs)

## Notebook dan model sentimen

Notebook `Bilik_Kucing_Form_Analisis_Terdokumentasi.ipynb` mencakup persiapan data, fine-tuning, evaluasi, ekspor model, dan simulasi inferensi untuk form feedback. Penjelasan tiap tahap ada tepat di bawah code cell yang menjalankannya.

| Komponen | Konfigurasi |
| --- | --- |
| Model dasar | Indonesian RoBERTa `cahya/roberta-base-indonesian-522M` |
| Tugas | Klasifikasi komentar setelah pengguna menerima rekomendasi kucing |
| Kelas | `negative`, `neutral`, dan `positive` |
| Data | `sentimen_rekomendasi_sintetis_v2.csv` dengan 10.000 komentar sintetis berlabel |
| Pelatihan | 3 epoch, learning rate `2e-5`, batas input 128 token, dan seed `42` |
| Pemilihan checkpoint | Macro F1 tertinggi pada validation set |

### Persiapan dan pembagian data

Notebook merapikan Unicode dan spasi, memvalidasi label, membuang komentar kosong, serta menangani duplikat dan teks dengan label yang bertentangan. Pembagian memakai `StratifiedGroupKFold` dengan 10 fold. Kelompok ditentukan dari `template_id` jika tersedia lengkap. Pada dataset yang digunakan, pengelompokan memakai empat kata awal setelah frasa pembuka umum disisihkan. Cara ini menjaga kelompok yang teridentifikasi tetap dalam satu split, meski variasi template yang lebih berbeda masih bisa tersebar.

### Hasil evaluasi notebook

| Split | Jumlah komentar |
| --- | ---: |
| Train | 8.058 |
| Validation | 936 |
| Test | 1.006 |

Output notebook mencatat **accuracy 1,0000** dan **macro F1 1,0000** pada test sintetis tersebut. Angka ini menggambarkan hasil pada data sintetis dengan pembagian yang tercatat. Evaluasi komentar pengguna yang dilabeli manusia masih dilewati pada run yang tersimpan. Untuk menjalankannya, isi `EVALUATION_CSV` dengan CSV berisi kolom `text` dan `label`. Notebook akan menampilkan accuracy, macro F1, confusion matrix, serta contoh salah klasifikasi.

## Endpoint

| Metode | Endpoint | Fungsi |
| --- | --- | --- |
| GET | [`/healthz`](https://artixz20-fundtest.hf.space/healthz) | Memeriksa apakah model siap dan melihat versi model. |
| GET | [`/docs`](https://artixz20-fundtest.hf.space/docs) | Membuka dokumentasi Swagger untuk mencoba request. |
| POST | [`/predict`](https://artixz20-fundtest.hf.space/predict) | Menganalisis satu komentar dengan header `X-Sentiment-Key`. |

Repo layanan ada di [Hugging Face Space ArtixZ20/FundTest](https://huggingface.co/spaces/ArtixZ20/FundTest).

## Coba prediksi

Kirim JSON dengan satu field `text` berupa string yang berisi 1–2.000 karakter. Isi header `X-Sentiment-Key` dengan nilai secret yang disepakati. Di Swagger, gunakan tombol **Authorize** untuk mengisi kunci. Di Postman, isi kunci pada tab **Headers** dan pilih **Body → raw → JSON**.

```bash
curl --request POST 'https://artixz20-fundtest.hf.space/predict' \
  --header 'Content-Type: application/json' \
  --header "X-Sentiment-Key: ${SENTIMENT_API_KEY}" \
  --data '{"text":"Rekomendasinya cocok dan membantu saya memilih kucing."}'
```

Contoh struktur respons **200 OK** dengan nilai ilustratif.

```json
{
  "status": "predicted",
  "sentiment_label": "positive",
  "sentiment_score": 0.84,
  "sentiment_score_0_100": 92,
  "confidence": 0.88,
  "needs_review": false,
  "truncated": false,
  "prob_negative": 0.04,
  "prob_neutral": 0.08,
  "prob_positive": 0.88,
  "model_version": "ArtixZ20/Bilik-Kucing@<sha-commit-model>"
}
```

- `sentiment_label` diambil dari kelas dengan probabilitas tertinggi. Nilainya `negative`, `neutral`, atau `positive`.
- `sentiment_score` dihitung dari `prob_positive - prob_negative`. API mengubah rentang −1 sampai 1 menjadi `sentiment_score_0_100` dengan rumus `50 × (sentiment_score + 1)`.
- `confidence` adalah probabilitas kelas tertinggi. `needs_review` bernilai `true` jika confidence di bawah 0,70, jarak dua probabilitas teratas kurang dari 0,15, atau komentar terpotong saat tokenisasi.
- `model_version` mengidentifikasi versi model yang menghasilkan prediksi.

| Hasil | Tindakan |
| --- | --- |
| `401 Unauthorized` | Periksa apakah header `X-Sentiment-Key` berisi kunci yang sama dengan secret di Space. |
| `422 Unprocessable Entity` | Pastikan body berupa JSON dengan satu field `text` yang valid dan berisi komentar. |
| Timeout atau Space belum siap | Cek `/healthz` dan simpan status analisis sebagai `pending` agar bisa dicoba lagi. |

## Integrasi Express

Atur environment backend dengan nilai berikut.

```dotenv
SENTIMENT_BASE_URL=https://artixz20-fundtest.hf.space
SENTIMENT_API_KEY=isi_dengan_secret_yang_sama_di_fundtest
SENTIMENT_TIMEOUT_MS=10000
```

Gunakan `sentiment-client.cjs` dari paket integrasi Express. Buat client sekali saat backend mulai.

```js
const { createSentimentClient } = require("./sentiment-client.cjs");

const requestSentiment = createSentimentClient({
  baseUrl: process.env.SENTIMENT_BASE_URL,
  apiKey: process.env.SENTIMENT_API_KEY,
  timeoutMs: Number(process.env.SENTIMENT_TIMEOUT_MS ?? 10000),
});
```

Di handler submit feedback, simpan komentar terlebih dahulu, lalu jalankan `await requestSentiment(text)`. Kaitkan hasilnya dengan `feedback_id` di backend. Simpan minimal label dan skor 0–100. Simpan juga `needs_review` dan `model_version` jika hasil akan ditinjau. Jika panggilan gagal sementara, feedback tetap tersimpan dan analisis bisa ditandai `pending`.

## Konfigurasi Space

Docker menjalankan FastAPI pada port 7860. Saat startup, aplikasi mengambil `roberta_bilik_kucing_model_revisi.zip` dari [repo model ArtixZ20/Bilik-Kucing](https://huggingface.co/ArtixZ20/Bilik-Kucing), mengekstraknya, lalu memuat RoBERTa untuk dipakai bersama oleh setiap request. Tunggu hingga `/healthz` mengembalikan `"status": "ready"` sebelum mencoba prediksi.

| Jenis | Nama | Nilai |
| --- | --- | --- |
| Variable | `MODEL_REPO_ID` | `ArtixZ20/Bilik-Kucing` |
| Variable | `MODEL_REVISION` | SHA lengkap 40 karakter dari commit yang memuat ZIP model. |
| Secret | `SENTIMENT_API_KEY` | Kunci acak minimal 32 karakter, sama dengan nilai di backend Express. |
| Secret | `HF_TOKEN` | Token baca Hugging Face jika repo model bersifat private. |

Gunakan **Settings → Variables and secrets** di Space. Kosongkan `MODEL_DIR` untuk mode unduh ZIP. Simpan nilai secret hanya di pengaturan Space dan environment backend yang membutuhkannya.
