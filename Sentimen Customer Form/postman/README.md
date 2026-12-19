# Postman Collection — Sentimen Rekomendasi Bilik Kucing

[Koleksi Postman](Bilik_Kucing_Sentimen_Rekomendasi.postman_collection.json) · [Kontrak API](../KONTRAK-API.md) · [Swagger online](https://artixz20-fundtest.hf.space/docs) · [README utama](../README.md)

Koleksi berisi 14 request dalam empat folder dengan pemeriksaan otomatis untuk kesehatan layanan, klasifikasi sentimen, validasi input, dan autentikasi.

## Mencoba layanan

- Unduh file koleksi JSON dan impor ke Postman.
- Jalankan **Health Check → Health Check**. Respons HTTP 200 dengan `status: ready` menunjukkan model sudah siap.
- Buat environment privat dan isi `SENTIMENT_API_KEY` dengan secret layanan. Jalankan **Prediction → Komentar positif**, lalu periksa respons dan **Test Results**.
- Jalankan skenario lain melalui Postman Runner atau pilih request satu per satu. Gunakan komentar contoh untuk pengujian.

## Variabel Environment / Collection

| Variabel | Bawaan | Kegunaan |
| --- | --- | --- |
| `SENTIMENT_BASE_URL` | `https://artixz20-fundtest.hf.space` | URL dasar layanan tanpa tanda garis miring di akhir. |
| `SENTIMENT_API_KEY` | Kosong | Secret header `X-Sentiment-Key` untuk prediksi dan validasi input. |

Request yang memerlukan API key valid dilewati apabila variabel key kosong. Gunakan Postman yang mendukung `pm.execution.skipRequest()`. Request health dan dua skenario autentikasi dapat dijalankan tanpa key asli.

## Isi koleksi

| Folder | Jumlah | Yang diperiksa |
| --- | ---: | --- |
| Health Check | 3 | Informasi layanan, kesiapan model, dan OpenAPI. |
| Prediction | 3 | Komentar positif, netral, dan negatif serta format hasil prediksi. |
| Input Validation | 6 | Field wajib, teks kosong, spasi, tipe salah, field tambahan, dan batas panjang teks. |
| Authentication & Security | 2 | Header API key hilang dan salah. |

## Membaca hasil prediksi

Pemeriksaan otomatis memvalidasi label, rentang skor, probabilitas, confidence, flag tinjauan manual, dan versi model. Komentar di folder Prediction mewakili tiga kategori sentimen. Hasil klasifikasi aktual dapat diperiksa pada `sentiment_label`. Evaluasi akurasi model tersedia di notebook proyek.

## Penanganan kegagalan

| Kondisi | Hasil yang diharapkan |
| --- | --- |
| API key tidak tersedia atau salah | HTTP 401 dengan pesan autentikasi. |
| Payload tidak valid | HTTP 422 dengan pesan validasi. |
| Gangguan layanan atau timeout | Backend memakai fallback dari rating dan menyimpan sumber analisis `rating_fallback`. |

Skenario 401 dan 422 dapat diuji langsung melalui koleksi. Fallback rating terjadi pada backend Express sehingga pemeriksaannya dilakukan melalui integrasi ulasan rekomendasi. Lihat [Kontrak API](../KONTRAK-API.md#integrasi-backend-express) untuk format integrasi layanan AI.
