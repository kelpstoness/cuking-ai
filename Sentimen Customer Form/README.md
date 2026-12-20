---
title: Bilik Kucing Sentiment API
sdk: docker
app_port: 7860
---

# Bilik Kucing — Cat Cafe & Eatery (Sentiment API)

Layanan FastAPI tim A26-CS044 yang menganalisis komentar pengunjung setelah mereka menerima rekomendasi kucing. Backend Express mengirim satu komentar dan menerima **label sentimen**, **skor 0–100**, serta penanda jika hasilnya perlu ditinjau.

[Swagger online](https://artixz20-fundtest.hf.space/docs) · [OpenAPI](https://artixz20-fundtest.hf.space/openapi.json) · [Kontrak API](#api) · [Integrasi Express](#integrasi) · [Panduan Postman](#pengujian)

## Daftar isi

1. [Masalah dan fitur utama](#masalah)
2. [Arsitektur dan sumber data](#arsitektur)
3. [Aturan klasifikasi dan skor sentimen](#skor)
4. [Eksperimen dan evaluasi model](#evaluasi)
5. [Struktur proyek](#struktur)
6. [Instalasi dan konfigurasi](#instalasi)
7. [Menjalankan layanan](#menjalankan)
8. [Referensi API dan keamanan](#api)
9. [Integrasi Express dan penyimpanan hasil](#integrasi)
10. [Pengujian dan bukti implementasi](#pengujian)

<a id="masalah"></a>

## 1. Masalah dan fitur utama

Setelah melihat rekomendasi kucing, pengunjung bisa menjelaskan apa yang cocok atau kurang sesuai dengan kebutuhan mereka. Satu komentar bisa berisi pujian sekaligus keluhan. Misalnya, pengunjung merasa penjelasannya mudah dipahami, tetapi kucing yang disarankan kurang cocok untuk kondisi rumahnya.

Layanan sentimen membantu pengelola merangkum tanggapan pengunjung dan memilih komentar yang perlu dibaca kembali.

- **Klasifikasi komentar.** Model memilih satu label dari `negative`, `neutral`, dan `positive`.
- **Skor sentimen.** Skor 0–100 menunjukkan kecenderungan komentar dari negatif ke positif.
- **Tinjauan manual.** API menandai prediksi yang kurang meyakinkan atau komentar yang terpotong saat diproses.

<a id="arsitektur"></a>

## 2. Arsitektur dan sumber data

| Sumber atau teknologi | Penggunaan |
| --- | --- |
| `sentimen_rekomendasi_sintetis_v2.csv` | Sumber 10.000 komentar sintetis berlabel untuk pelatihan, validasi, dan pengujian. |
| [Indonesian RoBERTa](https://huggingface.co/cahya/roberta-base-indonesian-522M) | Model dasar `cahya/roberta-base-indonesian-522M` yang dilatih lebih lanjut untuk mengenali tiga kelas sentimen. |
| PyTorch dan Hugging Face Transformers | Tokenisasi, pelatihan, dan inferensi model. |
| [ArtixZ20/Bilik-Kucing](https://huggingface.co/ArtixZ20/Bilik-Kucing) | Repositori model yang menyimpan bobot, tokenizer, dan metadata dalam `roberta_bilik_kucing_model_revisi.zip`. |
| [ArtixZ20/FundTest](https://huggingface.co/spaces/ArtixZ20/FundTest) | Hugging Face Space yang menjalankan FastAPI dan Uvicorn dalam Docker pada port `7860`. |
| Express | Menerima komentar dari form, memanggil API, dan mengaitkan hasil analisis dengan komentar asal. |

### Alur analisis komentar

1. Pengunjung mengirim komentar melalui form setelah melihat rekomendasi kucing.
2. Express menyimpan komentar dan mengirim hanya kolom `text` ke `POST /predict`. Identitas pengunjung dan `feedback_id` tetap di backend.
3. FastAPI memvalidasi teks, menormalkan Unicode dan spasi, lalu meneruskan teks ke tokenizer.
4. RoBERTa menghasilkan probabilitas ketiga kelas. API menghitung skor dan menentukan apakah prediksi perlu ditinjau.
5. Express menyimpan hasil berdasarkan `feedback_id` agar pengelola dapat membaca komentar beserta prediksinya.

<a id="skor"></a>

## 3. Aturan klasifikasi dan skor sentimen

Model memilih kelas dengan probabilitas tertinggi sebagai `sentiment_label`. Nilai probabilitas tertinggi itu disimpan sebagai `confidence`. Skor sentimen dihitung terpisah dari selisih probabilitas positif dan negatif.

| Kolom | Perhitungan | Rentang |
| --- | --- | --- |
| `sentiment_score` | `prob_positive - prob_negative` | −1 sampai 1 |
| `sentiment_score_0_100` | `50 × (sentiment_score + 1)` | 0 sampai 100 |
| `confidence` | Nilai terbesar dari `prob_negative`, `prob_neutral`, dan `prob_positive` | 0 sampai 1 |

Pada [contoh respons API](#api), probabilitas positif 0,88 dan negatif 0,04 menghasilkan skor 0,84 atau **92 dari 100**. Nilai `confidence` untuk label `positive` adalah **0,88**. Backend sebaiknya membaca label langsung dari `sentiment_label` karena skor mendekati 50 juga bisa muncul saat probabilitas positif dan negatif hampir sama.

### Kapan komentar perlu ditinjau?

API mengembalikan `needs_review: true` jika setidaknya satu kondisi berikut terpenuhi.

- Nilai `confidence` di bawah 0,70.
- Selisih dua probabilitas tertinggi kurang dari 0,15.
- Jumlah token melebihi batas model sehingga teks terpotong dan `truncated` bernilai `true`.

Form menerima hingga **2.000 karakter**. Model menggunakan hingga **128 token**, termasuk token khusus. Komentar yang lolos validasi form masih bisa terpotong saat tokenisasi.

<a id="evaluasi"></a>

## 4. Eksperimen dan evaluasi model

[Notebook sentimen](Bilik_Kucing_Sentimen_Form.ipynb) memuat persiapan data, pelatihan, evaluasi, ekspor model, dan simulasi pengisian form. Setiap sel kode diikuti penjelasan tentang proses yang dijalankan.

### Persiapan dan pembagian data

Notebook menormalkan Unicode dan spasi, memeriksa label, menghapus komentar kosong dan duplikat, serta menyisihkan teks yang memiliki label bertentangan.

Untuk menjaga komentar dengan pola serupa tetap dalam satu bagian data, notebook memakai `template_id` jika semua baris memilikinya. Pada eksperimen ini, notebook menyisihkan frasa pembuka umum lalu memakai empat kata pertama untuk membentuk **597 kelompok**. `StratifiedGroupKFold` membagi kelompok ke dalam 10 bagian. Delapan bagian dipakai untuk pelatihan, satu untuk validasi, dan satu untuk pengujian.

| Label | Latih | Validasi | Uji | Total |
| --- | ---: | ---: | ---: | ---: |
| `negative` | 2.603 | 301 | 429 | 3.333 |
| `neutral` | 2.759 | 373 | 201 | 3.333 |
| `positive` | 2.696 | 262 | 376 | 3.334 |
| **Total** | **8.058** | **936** | **1.006** | **10.000** |

### Pelatihan dan hasil evaluasi

Notebook melatih RoBERTa selama 3 epoch dengan learning rate `2e-5`, panjang maksimum 128 token, dan seed `42`. Setelah setiap epoch, notebook mengevaluasi model pada data validasi dan memilih checkpoint dengan macro F1 tertinggi.

Hasil yang tersimpan menunjukkan **akurasi 1,0000** dan **macro F1 1,0000** pada **1.006 komentar uji sintetis**. Pengelompokan berdasarkan empat kata pertama masih memungkinkan variasi dari pola kalimat yang sama tersebar di beberapa bagian data.

Kinerja pada komentar pengunjung asli belum diukur pada eksperimen ini. Untuk mengevaluasinya, arahkan `EVALUATION_CSV` ke CSV terpisah dengan kolom `text` dan `label` yang telah dinilai manusia. Notebook akan menampilkan akurasi, macro F1, confusion matrix, dan contoh salah klasifikasi.

<a id="struktur"></a>

## 5. Struktur proyek

Berkas utama di folder `Sentimen Customer Form` pada GitHub memiliki fungsi berikut.

| Berkas | Fungsi |
| --- | --- |
| [Bilik_Kucing_Sentimen_Form.ipynb](Bilik_Kucing_Sentimen_Form.ipynb) | Pelatihan, evaluasi, ekspor model, dan simulasi inferensi di Kaggle. |
| [app.py](app.py) | Endpoint FastAPI, autentikasi, validasi input, dan respons kesalahan. |
| [sentiment.py](sentiment.py) | Pemuatan model, normalisasi teks, prediksi, dan perhitungan skor. |
| [requirements.txt](requirements.txt) | Dependensi Python untuk layanan API. |
| [Dockerfile](Dockerfile) | Lingkungan Python, instalasi PyTorch, dan perintah menjalankan Uvicorn. |
| `README.md` | Dokumentasi proyek dan konfigurasi Docker Space. |

Jika paket dokumentasi tambahan tersedia, buka [kontrak API](KONTRAK-API.md), [Postman Collection](postman/Bilik_Kucing_Sentimen_Rekomendasi.postman_collection.json), atau [panduan Postman](postman/README.md). Untuk menguji API langsung dari Swagger, ikuti [langkah pengujian](#pengujian).

<a id="instalasi"></a>

## 6. Instalasi dan konfigurasi

### Hugging Face Space

Di [Settings FundTest](https://huggingface.co/spaces/ArtixZ20/FundTest/settings), buka **Variables and secrets**. Gunakan konfigurasi berikut untuk memuat ZIP dari repositori model.

| Jenis | Nama | Nilai |
| --- | --- | --- |
| Variable | `MODEL_REPO_ID` | `ArtixZ20/Bilik-Kucing` |
| Variable | `MODEL_REVISION` | SHA lengkap 40 karakter dari commit yang memuat ZIP di repositori model. Ambil dari riwayat commit `ArtixZ20/Bilik-Kucing`. |
| Secret | `SENTIMENT_API_KEY` | Kunci acak minimal 32 karakter yang juga digunakan backend Express. |
| Secret opsional | `HF_TOKEN` | Token baca Hugging Face jika repositori model bersifat privat. |

Kosongkan `MODEL_DIR` saat menggunakan ZIP dari Hugging Face. Aplikasi mengambil arsip sesuai `MODEL_REVISION` saat proses dimulai, mengekstraknya, lalu memuat model sekali untuk melayani permintaan berikutnya.

### Instalasi Python lokal

Dari folder `Sentimen Customer Form`, buka PowerShell dan siapkan Python 3.11. Perintah ini memasang PyTorch CPU seperti pada Dockerfile dan `python-dotenv` untuk memuat `.env` melalui Uvicorn.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install torch==2.11.0 --index-url https://download.pytorch.org/whl/cpu
.\.venv\Scripts\python.exe -m pip install -r requirements.txt python-dotenv
if (-not (Test-Path -LiteralPath '.env')) {
    Copy-Item -LiteralPath '.env.example' -Destination '.env'
}
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
```

Masukkan kunci yang baru dibuat ke `SENTIMENT_API_KEY` di `.env`. Jika layanan dipanggil oleh backend Express, gunakan nilai yang sama pada konfigurasi backend.

Pilih salah satu cara memuat model.

- **Unduh otomatis dari Hugging Face.** Biarkan `MODEL_DIR` kosong. Gunakan `MODEL_REPO_ID=ArtixZ20/Bilik-Kucing` dan isi `MODEL_REVISION` dengan SHA lengkap 40 karakter dari commit yang memuat `roberta_bilik_kucing_model_revisi.zip`. Isi `HF_TOKEN` hanya jika repositori model privat. [Riwayat commit model](https://huggingface.co/ArtixZ20/Bilik-Kucing/commits/main)
- **Gunakan berkas lokal.** Unduh dan ekstrak ZIP model. Isi `MODEL_DIR` dengan path folder yang langsung berisi `config.json`, `metadata.json`, `model.safetensors`, dan berkas tokenizer. Contoh `MODEL_DIR=D:/model/roberta_bilik_kucing_model_revisi`. `MODEL_VERSION` adalah label opsional yang ditampilkan API untuk model lokal. [Unduh model sentimen di Google Drive](https://drive.google.com/drive/folders/1ufKFchhUsrMLlaqqPQIKUC4nyk-AYBoS?usp=sharing) | [Berkas model di Hugging Face](https://huggingface.co/ArtixZ20/Bilik-Kucing/tree/main)

Simpan nilai kunci dan token di `.env` lokal. Sertakan hanya [`.env.example`](.env.example) saat menyiapkan ZIP submission.

<a id="menjalankan"></a>

## 7. Menjalankan layanan

### Swagger online (Hugging Face Spaces)

Buka [Swagger online](https://artixz20-fundtest.hf.space/docs) untuk mencoba API tanpa instalasi lokal. Jalankan [GET /healthz](https://artixz20-fundtest.hf.space/healthz) dan tunggu sampai `status` bernilai `ready`. Periksa `model_version` untuk mengetahui versi model yang aktif.

### Python lokal

Jalankan Uvicorn dari folder `Sentimen Customer Form` agar `--env-file .env` membaca konfigurasi yang sudah diisi.

```powershell
.\.venv\Scripts\python.exe -m uvicorn app:app --env-file .env --host 127.0.0.1 --port 7860
```

Buka [status layanan](http://127.0.0.1:7860/healthz) dan pastikan `status` bernilai `ready`. Di [Swagger lokal](http://127.0.0.1:7860/docs), klik **Authorize** dan gunakan nilai `SENTIMENT_API_KEY` dari `.env` untuk menguji `POST /predict`. Skema API juga tersedia di [OpenAPI lokal](http://127.0.0.1:7860/openapi.json).

### Docker Space

Letakkan `README.md`, `Dockerfile`, `requirements.txt`, `app.py`, dan `sentiment.py` di direktori utama Space. Pertahankan `sdk: docker` dan `app_port: 7860` di bagian paling atas README agar port Space sesuai dengan port Uvicorn.

<a id="api"></a>

## 8. Referensi API dan keamanan

URL dasar layanan adalah `https://artixz20-fundtest.hf.space`.

| Endpoint | Autentikasi | Fungsi |
| --- | --- | --- |
| [`GET /healthz`](https://artixz20-fundtest.hf.space/healthz) | Tanpa kunci | Memeriksa kesiapan layanan dan versi model. |
| [`GET /docs`](https://artixz20-fundtest.hf.space/docs) | Tanpa kunci | Membuka Swagger untuk mencoba permintaan. |
| [`GET /openapi.json`](https://artixz20-fundtest.hf.space/openapi.json) | Tanpa kunci | Mengambil skema OpenAPI. |
| `POST /predict` | Header `X-Sentiment-Key` | Menganalisis satu komentar. |

### Permintaan prediksi

Kirim JSON dengan satu kolom `text` berupa string sepanjang 1–2.000 karakter. Komentar yang hanya berisi spasi atau permintaan dengan kolom tambahan akan ditolak.

```json
{
  "text": "Rekomendasinya cocok dan membantu saya memilih kucing."
}
```

Untuk mencoba dari Git Bash, masukkan nilai `SENTIMENT_API_KEY` saat diminta. Karakter kunci tidak akan ditampilkan di terminal.

```bash
read -rs -p "Kunci API sentimen: " SENTIMENT_API_KEY
echo
curl --request POST 'https://artixz20-fundtest.hf.space/predict' \
  --header 'Content-Type: application/json' \
  --header "X-Sentiment-Key: ${SENTIMENT_API_KEY}" \
  --data '{"text":"Rekomendasinya cocok dan membantu saya memilih kucing."}'
```

### Contoh respons HTTP 200

Nilai berikut merupakan ilustrasi untuk menunjukkan cara membaca hasil prediksi.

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

### Penanganan kesalahan

| Hasil | Tindakan |
| --- | --- |
| `401 Unauthorized` | Periksa header `X-Sentiment-Key` dan pastikan nilainya sama dengan `SENTIMENT_API_KEY` di Space. |
| `422 Unprocessable Entity` | Periksa tipe, isi, panjang, dan nama kolom `text`. Hapus kolom tambahan seperti `feedback_id`. |
| Timeout atau Space belum siap | Periksa `GET /healthz`. Simpan komentar dan tandai analisis sebagai `pending` di Express untuk dicoba lagi. |

Simpan kunci layanan di pengaturan Space dan environment backend. Hindari menyertakan kunci dalam kode frontend, commit Git, atau koleksi Postman yang dibagikan.

<a id="integrasi"></a>

## 9. Integrasi Express dan penyimpanan hasil

Atur environment Express dengan URL dasar tanpa akhiran `/predict`. Modul `sentiment-client.cjs` dari paket integrasi Express menambahkan path tersebut dan mengirim header `X-Sentiment-Key`.

```dotenv
SENTIMENT_BASE_URL=https://artixz20-fundtest.hf.space
SENTIMENT_API_KEY=isi_dengan_secret_yang_sama_di_fundtest
SENTIMENT_TIMEOUT_MS=10000
```

Buat client sekali saat backend mulai. Sesuaikan lokasi modul dengan struktur proyek Express.

```js
const { createSentimentClient } = require("./sentiment-client.cjs");

const requestSentiment = createSentimentClient({
  baseUrl: process.env.SENTIMENT_BASE_URL,
  apiKey: process.env.SENTIMENT_API_KEY,
  timeoutMs: Number(process.env.SENTIMENT_TIMEOUT_MS ?? 10000),
});
```

### Saat pengunjung mengirim form

1. Simpan komentar dan ambil `feedback_id` dari hasil penyimpanan.
2. Di dalam handler asinkron, panggil `const result = await requestSentiment(text)`.
3. Simpan `result.sentiment_label` dan `result.sentiment_score_0_100` pada data dengan `feedback_id` yang sama. Sertakan `needs_review` dan `model_version` untuk peninjauan.
4. Jika layanan gagal dihubungi atau melewati batas waktu 10 detik, pertahankan komentar dan tandai analisis sebagai `pending`. Coba kembali setelah layanan siap.

Status `pending` dikelola oleh Express. Respons `predicted` dengan `needs_review: true` berarti prediksi sudah tersedia dan perlu ditinjau oleh pengelola.

<a id="pengujian"></a>

## 10. Pengujian dan bukti implementasi

### Postman dan Swagger

Di [Swagger](https://artixz20-fundtest.hf.space/docs), jalankan `GET /healthz`, klik **Authorize**, lalu masukkan kunci layanan. Pilih **POST /predict → Try it out** dan gunakan [contoh permintaan](#api).

Di Postman, impor koleksi pengujian jika tersedia atau buat permintaan `POST` ke `https://artixz20-fundtest.hf.space/predict`. Isi `X-Sentiment-Key` pada tab **Headers**, lalu pilih **Body → raw → JSON**.

| Skenario uji API | Hasil yang diharapkan |
| --- | --- |
| Komentar valid dengan kunci yang benar | HTTP 200, status `predicted`, satu label, dan skor 0–100. |
| Komentar valid tanpa kunci atau dengan kunci yang salah | HTTP 401. |
| Kunci benar dengan `{"text":"   "}` atau teks lebih dari 2.000 karakter | HTTP 422. |
| Kunci benar dan komentar valid yang melebihi 128 token | HTTP 200 dengan `truncated: true` dan `needs_review: true`. |

### Hasil simulasi form di notebook

Tabel ini merangkum keluaran yang tersimpan di notebook. Skor ditampilkan dengan enam angka di belakang koma.

| Komentar | Prediksi | Skor 0–100 |
| --- | --- | ---: |
| Saran kucingnya pas banget dengan kondisi rumahku. | `positive` | 99,999982 |
| Rekomendasinya kurang membantu, semua profilnya beda dengan yang aku cari. | `negative` | 0,000015 |
| Saya suka karena alasannya jelas, tapi kucing yang muncul kurang cocok untuk rumah saya. | `negative` | 0,000015 |

Pada contoh ketiga, model memilih `negative` dengan `needs_review: false` meski komentar juga memuat pujian. Contoh ini menunjukkan mengapa komentar campuran perlu disertakan dalam evaluasi dengan penilaian manusia.

### Bukti implementasi

| Aspek | Bukti |
| --- | --- |
| Persiapan data, pelatihan, dan evaluasi | [Notebook sentimen](Bilik_Kucing_Sentimen_Form.ipynb) memuat pembagian data dan hasil evaluasi 1.006 komentar uji. |
| Inferensi dan skor | [sentiment.py](sentiment.py) memuat model, menghitung skor, dan menentukan `needs_review`. |
| Autentikasi dan validasi | [app.py](app.py) memeriksa kunci layanan dan memvalidasi komentar. |
| Deployment dan integrasi | [Dockerfile](Dockerfile), [Space FundTest](https://huggingface.co/spaces/ArtixZ20/FundTest), [Swagger](https://artixz20-fundtest.hf.space/docs), dan [contoh integrasi Express](#integrasi). |
