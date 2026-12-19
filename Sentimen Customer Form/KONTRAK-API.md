# Kontrak API Sentimen Rekomendasi Bilik Kucing

Layanan FastAPI menerima ulasan pengguna setelah proses rekomendasi kucing dan mengembalikan hasil klasifikasi sentimen RoBERTa kepada backend Express.

[Swagger online](https://artixz20-fundtest.hf.space/docs) · [Postman Collection](postman/Bilik_Kucing_Sentimen_Rekomendasi.postman_collection.json) · [README utama](README.md)

## Endpoint

URL dasar layanan adalah `https://artixz20-fundtest.hf.space`.

| Metode | Endpoint | Autentikasi | Fungsi |
| --- | --- | --- | --- |
| GET | `/` | Publik | Informasi layanan. |
| GET | `/healthz` | Publik | Kesiapan dan versi model. |
| POST | `/predict` | `X-Sentiment-Key` | Klasifikasi satu komentar. |
| GET | `/docs` | Publik | Dokumentasi Swagger. |
| GET | `/openapi.json` | Publik | Skema OpenAPI. |

## GET /

Respons HTTP 200.

```json
{
  "service": "bilik-kucing-sentiment",
  "health": "/healthz",
  "docs": "/docs"
}
```

## GET /healthz

Respons HTTP 200 ketika model sudah dimuat.

```json
{
  "status": "ready",
  "model_version": "ArtixZ20/Bilik-Kucing@358c7e49cb4e6989d30ba16aa9c6cb2fd3f8b998"
}
```

Nilai `model_version` mengikuti revisi model yang dimuat di server.

## POST /predict

### Header

| Header | Nilai |
| --- | --- |
| `Content-Type` | `application/json` |
| `X-Sentiment-Key` | Secret yang disepakati tim backend dan AI. |

### Request body

```json
{
  "text": "Rekomendasinya cocok dan membantu saya memilih kucing."
}
```

| Field | Tipe | Ketentuan |
| --- | --- | --- |
| `text` | string | Wajib, 1–2.000 karakter, tidak boleh kosong atau hanya spasi. |

Field tambahan ditolak. Teks dinormalisasi ke Unicode NFC, spasi dirapikan, dan input yang melebihi kapasitas token model dipotong saat tokenisasi.

### Respons 200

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
  "model_version": "ArtixZ20/Bilik-Kucing@358c7e49cb4e6989d30ba16aa9c6cb2fd3f8b998"
}
```

| Field | Tipe dan makna |
| --- | --- |
| `status` | string, `predicted`. |
| `sentiment_label` | string, `negative`, `neutral`, atau `positive`, sesuai probabilitas terbesar. |
| `sentiment_score` | number, −1 sampai 1. Dihitung dari `prob_positive - prob_negative`. |
| `sentiment_score_0_100` | number, 0 sampai 100. Dihitung dengan `50 × (sentiment_score + 1)`. |
| `confidence` | number, 0 sampai 1. Probabilitas kelas tertinggi. |
| `needs_review` | boolean, `true` jika confidence kurang dari 0,70, selisih dua probabilitas tertinggi kurang dari 0,15, atau teks terpotong. |
| `truncated` | boolean, menunjukkan apakah input terpotong saat tokenisasi. |
| `prob_negative`, `prob_neutral`, `prob_positive` | number, probabilitas masing-masing kelas dalam rentang 0–1 dengan total mendekati 1. |
| `model_version` | string, versi model yang digunakan. |

Contoh respons menunjukkan format dan hubungan antarnilai. Nilai prediksi aktual mengikuti komentar dan model yang digunakan.

## Penanganan kegagalan

### HTTP 401 – Unauthorized

Header `X-Sentiment-Key` hilang atau salah.

```json
{
  "detail": "Kunci layanan sentimen tidak valid."
}
```

### HTTP 422 – Unprocessable Entity

Body tidak valid, field `text` hilang, bukan string, kosong, melebihi batas karakter, atau memiliki field tambahan.

```json
{
  "detail": "Kirim JSON dengan kolom text berupa komentar 1 sampai 2000 karakter."
}
```

### Gangguan layanan dan timeout

Kegagalan startup model dapat menyebabkan layanan tidak tersedia. Kesalahan inferensi yang tidak tertangani dapat menghasilkan HTTP 500 tanpa format JSON khusus. Backend membatasi waktu panggilan API melalui timeout dan menangani kegagalan agar ulasan tetap dapat disimpan.

## Integrasi backend Express

Backend mengirim `POST /predict` dengan body JSON berisi `text` dan header `X-Sentiment-Key`. Kunci pada header harus sama dengan nilai `SENTIMENT_API_KEY` yang dikonfigurasi di layanan AI.

Layanan mengembalikan label, probabilitas, confidence, skor sentimen, flag tinjauan manual, dan versi model sesuai skema respons. Saat layanan tidak tersedia atau melampaui batas waktu panggilan, penanganan lanjutan dilakukan oleh backend aplikasi.
