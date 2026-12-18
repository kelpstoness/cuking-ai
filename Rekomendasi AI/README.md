# Bilik Kucing — Cat Cafe & Eatery (API Rekomendasi Adopsi)

Layanan **FastAPI** untuk proyek Capstone Asah 2026 tim **A26-CS044** ini mengurutkan kucing yang tersedia berdasarkan preferensi dan kondisi calon adopter. **XGBoost** memberi skor, **Supabase** menyimpan katalog dari Express, dan **Gemini** menyusun alasan untuk tiga kandidat teratas.

[Swagger UI](https://krzpztrk-rekomendasi-kucing.hf.space/docs) · [OpenAPI](https://krzpztrk-rekomendasi-kucing.hf.space/openapi.json) · [Kontrak API untuk backend Express](KONTRAK-API.md) · [Postman Collection](postman/Bilik_Kucing_AI_Recommendation.postman_collection.json) · [Panduan Postman](postman/README.md) · [Notebook eksperimen](#eksperimen)

## Daftar isi

1. [Masalah dan fitur utama](#masalah)
2. [Arsitektur dan teknologi](#arsitektur)
3. [Aturan pencocokan dan katalog](#aturan)
4. [Eksperimen dan evaluasi model](#eksperimen)
5. [Struktur proyek](#struktur)
6. [Instalasi dan konfigurasi](#instalasi)
7. [Menjalankan layanan](#menjalankan)
8. [Referensi API dan keamanan](#api)
9. [Integrasi Express dan webhook](#integrasi)
10. [Pengujian dan bukti implementasi](#pengujian)

<a id="masalah"></a>

## 1. Masalah dan fitur utama

Calon adopter perlu membandingkan banyak profil kucing untuk menemukan kandidat yang sesuai dengan preferensi, kondisi rumah, dan pengalaman mereka merawat kucing. Di Bilik Kucing, pengelola juga harus mencocokkan jawaban setiap calon adopter di Google Form dengan kebutuhan masing-masing kucing secara manual.

Untuk memudahkan proses ini, tim mengembangkan sistem rekomendasi berbasis AI yang memberikan skor kecocokan dan mengurutkan kucing yang tersedia berdasarkan preferensi serta kondisi calon adopter. Setiap rekomendasi dilengkapi dengan alasan kecocokan agar calon adopter dapat memahami dan menentukan pilihan yang sesuai. Sistem ini juga membantu pengelola Bilik Kucing dalam melakukan penilaian awal sehingga proses pencocokan dapat dilakukan secara lebih efisien dan terstruktur.

- **Rekomendasi personal.** Satu permintaan berisi ID dan sepuluh jawaban calon adopter. Layanan membandingkannya dengan setiap kucing di katalog.
- **Alasan kecocokan.** Pengguna mendapat penjelasan singkat tentang aspek yang sesuai, misalnya tingkat energi dan kondisi tempat tinggal.
- **Katalog terkini.** Ketika admin mengubah data di Express, webhook memberi tahu layanan AI agar memperbarui kandidat di Supabase.

Peringkat membantu calon adopter menyusun pilihan awal. Pengelola tetap menilai kelayakan adopsi. Skor 0,8 tidak berarti peluang keberhasilan adopsi 80%.

<a id="arsitektur"></a>

## 2. Arsitektur dan teknologi

```mermaid
flowchart LR
    U["Calon adopter"] --> W["Website Bilik Kucing"]
    W <--> B["Backend Express"]
    B -->|POST /recommendations| A["FastAPI Rekomendasi"]
    A -->|Daftar rekomendasi| B

    subgraph AI["Pemeringkatan dan alasan"]
        P["PairPreprocessor"] --> X["XGBoost"]
        X --> R["Ranking skor"]
        R -->|Top 3| G["Gemini"]
        R -->|Kandidat berikutnya| T["Template alasan"]
        G -->|Timeout atau gagal| T
    end

    A <-->|Baca katalog kandidat| S[("Supabase cat_candidates")]
    A -->|Pasangan adopter dan kucing| P
    R -->|Skor dan peringkat| A
    G -->|Alasan rekomendasi| A
    T -->|Alasan rekomendasi| A

    B -->|POST /events| K["Sinkronisasi katalog"]
    K -->|GET feed profil kucing| B
    K -->|Perbarui atau hapus kandidat| S
    A -->|Sinkronisasi awal saat startup| K
```

**Saat aplikasi mulai**, FastAPI memuat pipeline dan mengambil katalog tersedia dari Express. Setelah validasi berhasil, layanan mengganti isi katalog melalui fungsi Supabase `replace_cat_candidates`. Jika pengambilan atau validasi gagal, aplikasi memakai katalog tersimpan selama masih ada kandidat. Jika katalog juga kosong, aplikasi gagal memulai layanan.

**Saat pengguna meminta rekomendasi**, FastAPI membaca Supabase, membentuk pasangan profil, menjalankan prediksi, lalu menyusun alasan. Permintaan ini tidak menarik ulang katalog Express.

**Saat admin mengubah satu kucing**, FastAPI menyinkronkan kucing tersebut melalui [webhook](#webhook).

### Sumber data dan teknologi

Dokumentasi dataset tersedia di [folder data](data/README.md).

Dataset disediakan oleh tim Data Science Bilik Kucing berdasarkan respons Google Form pengajuan adopsi dan informasi profil kucing dari pengelola UMKM. Tim memetakan data yang diperoleh ke dalam data dictionary dan melengkapinya dengan data sintetis untuk memperluas variasi profil yang digunakan dalam pemodelan. File sumber tidak disertakan dalam repository untuk menjaga privasi calon adopter.

| Sumber | Penggunaan |
| --- | --- |
| `Adopter.xlsx`, tab `dataset calon adopter` | 100 profil calon adopter dengan 16 kolom, berisi preferensi dan kondisi pemeliharaan. |
| `Kucing.xlsx`, tab `kucingDUMMY` pada berkas Excel | 100 profil kucing dengan 23 kolom, berisi karakteristik dan kebutuhan adopsi. Dataset merupakan gabungan data asli dan sintetis, dengan 72 profil berstatus `Tersedia` saat pemodelan. |
| Feed katalog Express | Saat layanan dijalankan, katalog kandidat bersumber dari feed internal backend Bilik Kucing dan disinkronkan ke Supabase. Format profil dan endpoint tercatat di [kontrak API](KONTRAK-API.md). |
| Gemini API | Menghasilkan alasan singkat dari fitur pasangan adopter–kucing dan skor yang sudah dihitung model. [Dokumentasi Gemini API](https://ai.google.dev/) |
| pandas, NumPy, openpyxl, dan gspread | Membaca dan mengolah data serta mengekspor hasil notebook. [pandas](https://pandas.pydata.org/) · [NumPy](https://numpy.org/) · [openpyxl](https://openpyxl.readthedocs.io/) · [gspread](https://docs.gspread.org/) |
| scikit-learn, XGBoost, Optuna, dan joblib | Preprocessing, pembagian data, pelatihan, evaluasi, tuning, dan penyimpanan pipeline. [scikit-learn](https://scikit-learn.org/) · [XGBoost](https://xgboost.readthedocs.io/) · [Optuna](https://optuna.org/) · [joblib](https://joblib.readthedocs.io/) |
| FastAPI, Pydantic, Uvicorn, HTTPX, dan python-dotenv | Penyajian REST API, validasi input, koneksi Gemini, dan konfigurasi lokal. [FastAPI](https://fastapi.tiangolo.com/) · [Pydantic](https://docs.pydantic.dev/) · [Uvicorn](https://www.uvicorn.org/) · [HTTPX](https://www.python-httpx.org/) · [python-dotenv](https://pypi.org/project/python-dotenv/) |
| Express, Supabase, dan Hugging Face Docker Spaces | Integrasi backend, penyimpanan katalog kandidat, dan hosting FastAPI. [Express](https://expressjs.com/) · [Supabase](https://supabase.com/docs) · [Docker Spaces](https://huggingface.co/docs/hub/en/spaces-sdks-docker) |
| Lingkungan notebook | [Google Colab](https://colab.research.google.com/), [Google Auth](https://google-auth.readthedocs.io/) dan [IPython](https://ipython.readthedocs.io/) untuk akses data dan tampilan hasil. |
| Lingkungan layanan | [Python 3.12](https://docs.python.org/3.12/), [SciPy](https://scipy.org/) dan [Starlette](https://www.starlette.io/). Versi dependensi tercantum di [requirements.txt](requirements.txt). |

<a id="aturan"></a>

## 3. Aturan pencocokan dan katalog

### Katalog Supabase

Express menyimpan data utama. Tabel `cat_candidates` di Supabase menyimpan salinan kandidat yang berstatus `Tersedia` dan tidak mempunyai tanggal kematian. [Backend client](backend_client.py) mengubah nama kolom Express ke nama yang dipakai model.

| Kelompok | Field katalog |
| --- | --- |
| Identitas, status, dan waktu pembaruan | `cat_id` (UUID untuk pembaruan), `cat_code`, `nama`, `status_adopsi`, `updated_at` |
| Karakteristik | `skor_ramah`, `energi`, `butuh_main`, `gender`, `kategori_usia` |
| Kebutuhan dan lingkungan | `cocok_anak`, `cocok_kucing`, `wajib_teman`, `req_pengalaman`, `req_hunian`, `req_pemeliharaan` |

Jumlah kandidat aktif dapat berbeda dari 72 kucing dalam eksperimen. Katalog mengikuti perubahan data operasional.

### Skor acuan dan prediksi

Notebook menghitung kemiripan kosinus dari lima pasangan fitur. Keduanya diwakili vektor 15 dimensi yang mencakup keramahan, energi, durasi ditinggal dan kebutuhan bermain, jenis kelamin, serta usia. Setiap pelanggaran mengaktifkan satu penanda biner.

| Kondisi | Pengurang skor acuan di notebook |
| --- | ---: |
| Adopter tinggal di kost | 0,50 |
| Ada anak di rumah dan kucing tidak cocok dengan anak | 0,50 |
| Adopter punya kucing dan kandidat tidak cocok dengan kucing lain | 0,35 |
| Kucing membutuhkan teman tetapi adopter belum punya kucing | 0,20 |
| Adopter pemula dan kucing memerlukan adopter berpengalaman | 0,35 |
| Rumah tapak atau apartemen tidak termasuk pilihan hunian kucing | 0,10 |
| Lokasi pemeliharaan tidak termasuk pilihan kucing | 0,20 |
| Adopter tinggal di kontrakan | 0,20 |

Contoh perhitungan untuk pasangan dengan skor kosinus 0,90 dan satu pelanggaran hunian sebesar 0,10 menghasilkan target 0,80. Prediksi model bisa berbeda dari angka acuan.

**Catatan reproduksi.** Beberapa nilai `PENALTY_WEIGHTS` di [preprocessor.py](preprocessor.py) berbeda dari notebook. Gunakan bobot notebook untuk mereproduksi target eksperimen. Saat inferensi, `PairPreprocessor` menghasilkan 30 nilai biner dan 8 penanda pelanggaran. XGBoost memprediksi skor akhir, lalu API membatasinya ke rentang 0–1 tanpa mengurangi penalti lagi. Semua kandidat di katalog tetap masuk pemeringkatan, termasuk yang skornya nol.

<a id="eksperimen"></a>

## 4. Eksperimen dan evaluasi model

[Buka notebook eksperimen utama](notebooks/Notebook%20Rekomendasi%20Kucing%20Oversampling%20%28Utama%29%20-%20Gen%20AI.ipynb)

Notebook menyertakan narasi untuk setiap tahap utama, interpretasi output, dan visualisasi hasil eksperimen. Empat grafik pada bagian berikut dihasilkan melalui cell visualisasi notebook dan disimpan ke folder `docs/images/` untuk dokumentasi.

### 4.1 Persiapan data, encoding, dan skor acuan

Notebook membaca profil adopter dan profil kucing dari Google Drive (bagian 1–3), membentuk pasangan setelah pembagian data (bagian 4), lalu melakukan encoding, menghitung skor acuan, mengaudit penalti, dan mengekspor data pasangan (bagian 5–8). Data ini dipakai untuk oversampling, perbandingan model, dan evaluasi akhir pada bagian 9–11.

Notebook memeriksa kolom wajib, nilai kosong, kategori, dan ID. Setelah menyeragamkan nilai kategori, notebook membagi data berdasarkan `adopter_id`. Setiap adopter lalu dipasangkan dengan seluruh kucing berstatus `Tersedia`.

Pipeline mengubah tiap pasangan menjadi **38 fitur**, terdiri dari **15 posisi biner adopter**, **15 posisi biner kucing**, dan **8 penanda penalti**. Vektor biner mencakup keramahan, energi, lama ditinggal, jenis kelamin, dan usia. Penanda penalti mencatat ketidaksesuaian seperti kondisi anak di rumah, keberadaan kucing lain, pengalaman, hunian, dan lokasi pemeliharaan. Target regresi berada pada skala **0–1** dan dihitung dengan `max(0, skor_cosine - total_penalti)`. Pipeline yang diekspor menggabungkan preprocessor dan regressor. [Implementasi preprocessing](preprocessor.py)

### 4.2 Pembagian data sebelum oversampling

Pada bagian 4, notebook menggunakan seed **42** untuk membagi 100 adopter dengan rasio **80:20**. Setiap ID adopter hanya muncul pada satu bagian. Setiap adopter kemudian dipasangkan dengan **72 kucing berstatus `Tersedia`** dari katalog yang sama.

| Bagian | Adopter | Pasangan sebelum oversampling |
| --- | ---: | ---: |
| Latih (80%) | 80 | 5.760 |
| Uji (20%) | 20 | 1.440 |
| **Total** | **100** | **7.200** |

### 4.3 Hasil oversampling

Target berupa skor kontinu. Untuk memeriksa ketimpangan distribusinya, notebook mengelompokkan skor ke empat rentang, lalu menduplikasi pasangan dari rentang yang kurang terwakili. Jumlah pasangan pada rentang tersebut ditargetkan mencapai 50% dari rentang terbesar, dengan batas tiga kali jumlah awal per rentang.

| Rentang skor | Sebelum | Sesudah |
| --- | ---: | ---: |
| 0–<0,25 | 3.494 | 3.494 |
| 0,25–<0,50 | 1.355 | 1.747 |
| 0,50–<0,75 | 806 | 1.747 |
| 0,75–1,00 | 105 | 315 |
| **Total data latih** | **5.760** | **7.303** |

Pada bagian 9, oversampling menambah **1.543 pasangan latih**. Rentang tertinggi bertambah dari **105 menjadi 315 pasangan**. Oversampling hanya diterapkan pada bagian latih tiap fold dan pada pelatihan final. Validasi serta pengujian memakai distribusi asli. Pengaruh oversampling terhadap metrik belum diukur secara terpisah karena semua konfigurasi memakai strategi yang sama.

![Distribusi skor sebelum dan sesudah oversampling](docs/images/oversampling-sebelum-sesudah.png)

### 4.4 Hasil perbandingan model dan tuning

Pada bagian 10, setiap model dilatih bergantian pada bagian latih dari tiga fold `GroupKFold` yang sama, dengan `adopter_id` sebagai grup. Tabel memuat rata-rata skor pada bagian validasi dari ketiga fold. MAE dan RMSE yang lebih rendah serta R² yang lebih tinggi menunjukkan prediksi yang lebih dekat dengan skor acuan.

![Jumlah pasangan latih sebelum dan sesudah oversampling serta pasangan validasi pada setiap fold](docs/images/pembagian-data-per-fold.png)

| Model | MAE ↓ | RMSE ↓ | R² ↑ |
| --- | ---: | ---: | ---: |
| Linear Regression | 0,0830 | 0,1103 | 0,7695 |
| Random Forest | 0,0655 | 0,0992 | 0,8118 |
| XGBoost baseline | 0,0380 | 0,0590 | 0,9333 |
| **XGBoost + Optuna** | **0,0257** | **0,0397** | **0,9698** |

XGBoost memperoleh MAE terendah pada perbandingan awal. Optuna kemudian menjalankan **25 trial** untuk meminimalkan MAE validasi. Konfigurasi terbaik menggunakan `n_estimators=400`, `max_depth=4`, `learning_rate=0.231913`, `subsample=0.921348`, dan `colsample_bytree=0.814737`. Setelah tuning, MAE turun sekitar **32%**, RMSE turun sekitar **33%**, dan R² naik dari **0,9333** ke **0,9698**. Tim memilih konfigurasi ini berdasarkan MAE validasi terendah.

![Perbandingan metrik validasi empat konfigurasi model](docs/images/perbandingan-model.png)

### 4.5 Training final dan evaluasi pada data uji

Pada bagian 11, pipeline XGBoost hasil tuning dilatih ulang pada seluruh **7.303 pasangan latih setelah oversampling**, lalu digunakan untuk memprediksi skor **1.440 pasangan** dari **20 adopter uji** yang disisihkan. Notebook mengukur selisih skor prediksi terhadap skor acuan dan membandingkan daftar tiga kandidat teratas untuk setiap adopter uji.

| Metrik | Hasil |
| --- | ---: |
| MAE | 0,0194 |
| RMSE | 0,0313 |
| R² | 0,9850 |
| Kesamaan kandidat Top 3 dengan peringkat acuan | **83,33%** |

Kesamaan Top 3 dihitung per adopter sebagai jumlah kucing yang muncul di kedua daftar Top 3 dibagi tiga, lalu dirata-ratakan. Ukuran ini mengevaluasi kesamaan anggota daftar dengan ranking acuan berbasis cosine dan penalti.

Evaluasi mengukur kemampuan model mengikuti skor acuan. Kecocokan berdasarkan hasil adopsi nyata belum divalidasi. Data latih dan uji juga memakai katalog yang sama, sehingga kemampuan model pada kucing baru belum diukur.

![Hasil evaluasi XGBoost Optuna pada data uji](docs/images/evaluasi-data-uji.png)

<a id="struktur"></a>

## 5. Struktur proyek

```text
Rekomendasi AI/
├── app.py              # Validasi, startup, endpoint dan pemeringkatan
├── backend_client.py   # Pengambilan dan normalisasi profil Express
├── catalog.py          # Akses Supabase Data API dan RPC
├── preprocessor.py     # Encoding profil dan penanda penalti
├── reasoning.py        # Gemini dan template alasan
├── best_model.joblib   # Pipeline preprocessor dan regressor
├── notebooks/          # Eksperimen utama
├── docs/images/        # Empat grafik hasil eksperimen
├── postman/            # Koleksi API, contoh respons dan panduan pengujian
├── requirements.txt
├── Dockerfile
├── .env.example
├── .gitignore
├── KONTRAK-API.md
└── README.md
```

<a id="instalasi"></a>

## 6. Instalasi dan konfigurasi

Siapkan Python 3.12, akses ke feed Express, dan proyek Supabase dengan Data API aktif. Layanan memerlukan tabel `cat_candidates` dengan `cat_id` unik serta fungsi `replace_cat_candidates(p_candidates)` untuk mengganti katalog dalam satu transaksi. Skrip SQL pembuatan keduanya belum tersedia di folder ini. Gunakan proyek yang sudah dikonfigurasi atau minta skema dari pengelola layanan.

> Saat startup, layanan dapat mengganti seluruh katalog. Gunakan Supabase khusus pengujian untuk percobaan lokal.

Jalankan di PowerShell dari root repo `cuking-ai`. Perintah terakhir membuat konfigurasi hanya jika file lokal belum ada.

```powershell
Set-Location -LiteralPath 'Rekomendasi AI'
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
if (-not (Test-Path -LiteralPath '.env')) {
    Copy-Item -LiteralPath '.env.example' -Destination '.env'
}
```

Isi [variabel contoh](.env.example) sesuai lingkungan tujuan. Tambahkan dua variabel Gemini secara manual jika diperlukan.

| Variabel | Kebutuhan | Fungsi |
| --- | --- | --- |
| `BACKEND_BASE_URL` | Wajib | URL dasar Express tanpa akhiran `/api/v1`. |
| `AI_WEBHOOK_SECRET` | Wajib, rahasia | Nilai bersama Express untuk webhook dan pembacaan feed. |
| `AI_MODEL_INBOUND_TOKEN` | Opsional, rahasia | Jika diisi, Express wajib mengirim Bearer token pada webhook. |
| `SUPABASE_URL` | Wajib | URL HTTPS proyek Supabase. |
| `SUPABASE_SECRET_KEY` | Wajib, rahasia | Kunci server untuk operasi katalog dan pemanggilan fungsi. |
| `GEMINI_API_KEY` | Opsional, rahasia | Mengaktifkan pembuatan alasan dengan Gemini. Tanpa kunci, semua alasan memakai template. |
| `GEMINI_MODEL` | Opsional | Nama model Gemini. Nilai bawaan ditetapkan di [app.py](app.py). |

Simpan rahasia di server. Jangan sertakan `.env` dalam commit, contoh permintaan publik, atau tangkapan layar.

<a id="menjalankan"></a>

## 7. Menjalankan layanan

### Swagger online (Hugging Face Spaces)

Buka [Swagger online Bilik Kucing](https://krzpztrk-rekomendasi-kucing.hf.space/docs) untuk melihat dokumentasi dan mencoba API tanpa instalasi lokal. Untuk menguji rekomendasi, pilih `POST /recommendations`, klik **Try it out**, lalu gunakan [contoh permintaan](KONTRAK-API.md#post-recommendations) dan klik **Execute**.

### Python lokal

Jalankan perintah berikut dari folder `Rekomendasi AI` setelah mengaktifkan virtual environment.

```powershell
python -m uvicorn app:app --env-file .env --host 127.0.0.1 --port 8000
```

Buka [Swagger lokal](http://127.0.0.1:8000/docs). Pertahankan `preprocessor.py` bersama `best_model.joblib` karena joblib memerlukan definisi kelas saat memuat pipeline.

### Docker

Jalankan kedua perintah berikut dari folder `Rekomendasi AI`.

```powershell
docker build -t bilik-rekomendasi .
docker run --rm --env-file .env -p 127.0.0.1:7860:7860 bilik-rekomendasi
```

Buka [Swagger Docker](http://127.0.0.1:7860/docs). Gunakan alamat Express yang dapat diakses dari dalam container. Untuk Docker Spaces, layanan memakai port 7860. Atur variabel dan rahasia di pengaturan Space.

<a id="api"></a>

## 8. Referensi API dan keamanan

Base URL layanan rekomendasi di Hugging Face Spaces adalah `https://krzpztrk-rekomendasi-kucing.hf.space`. Gunakan `Content-Type: application/json` untuk kedua endpoint POST.

| Endpoint | Pemanggil | Hasil |
| --- | --- | --- |
| `GET /health` | Pemantauan layanan | `{"status":"ok"}` saat aplikasi merespons. |
| `POST /recommendations` | Express | Seluruh kandidat beserta skor, alasan, dan peringkat. |
| `POST /events` | Express | Status sinkronisasi satu kucing. |

### 8.1 Permintaan rekomendasi

Express mengirim objek `adopter`. Daftar kucing berasal dari Supabase. Lihat [nilai yang diterima untuk setiap field](KONTRAK-API.md#post-recommendations).

```json
{
  "adopter": {
    "adopter_id": "U001",
    "pref_ramah": 4,
    "pref_energi": "Tenang",
    "jam_ditinggal": "5-8",
    "pref_gender": "Tidak Ada",
    "pref_umur": "Dewasa",
    "ada_anak": "Ya",
    "jml_kucing": "1-2",
    "pengalaman": "Berpengalaman",
    "tipe_hunian": "Rumah tapak",
    "lokasi_pemeliharaan": "Indoor"
  }
}
```

### 8.2 Contoh respons HTTP 200

Contoh ilustratif berikut memperlihatkan satu item dalam daftar.

```json
{
  "recommendations": [
    {
      "cat_id": "8ce599f6-50a4-4d60-83fc-7aab98cd20c3",
      "match_score": 0.7936,
      "match_reasons": [
        "Kucing ini cocok dipelihara di area indoor, sesuai dengan lokasi yang kamu pilih. Energinya rendah, pas untuk kamu yang mencari kucing tenang."
      ],
      "rank_order": 1
    }
  ]
}
```

API mengurutkan `match_score` dari tertinggi ke terendah. Jika skor sama, API mengurutkan berdasarkan `cat_code`. Peringkat dimulai dari 1. Katalog kosong menghasilkan `{"recommendations":[]}`.

### 8.3 Alasan rekomendasi dan penanganan kegagalan

FastAPI mengirim hingga **tiga kandidat teratas** dalam satu permintaan Gemini setelah model memberi skor dan mengurutkan kandidat. Prompt terstruktur menyertakan fitur pasangan, memberi contoh hubungan antarfitur, dan meminta satu paragraf singkat dengan sapaan **kamu**. Respons Gemini diminta dalam JSON dengan field `rank` dan `reason`. API memakai template untuk kandidat berikutnya serta saat Gemini timeout, terkena batas kuota, tidak tersedia, atau mengembalikan respons yang gagal validasi. [Implementasi alasan rekomendasi](reasoning.py)

Batas waktu panggilan Gemini adalah 5 detik. Kegagalan Gemini tidak mengubah skor atau urutan dan tetap menghasilkan HTTP 200 jika prediksi berhasil. Alasan menyoroti kecocokan yang ditemukan dan tidak merinci setiap penalti.

### 8.4 Kode respons

| HTTP | Kondisi | Tindakan integrator |
| --- | --- | --- |
| 200 | Layanan berhasil memproses permintaan | Baca hasil, termasuk kemungkinan daftar kosong. |
| 401 | Secret atau token webhook tidak sesuai | Cocokkan header dengan konfigurasi FastAPI. |
| 422 | Payload tidak sesuai skema | Periksa `detail`, kategori, tipe data, dan field wajib. |
| 503 | Pembacaan katalog atau sinkronisasi event gagal | Periksa koneksi Supabase dan feed Express sebelum mencoba lagi. |

FastAPI memeriksa kredensial webhook pada `/events`. Implementasi `/recommendations` saat ini tidak memvalidasi token tersebut, meskipun backend mengirimkannya. Gunakan data contoh saat menguji endpoint publik.

<a id="integrasi"></a>

## 9. Integrasi Express dan webhook

Atur dua URL berikut di backend Express.

| Variabel backend | URL tujuan |
| --- | --- |
| `AI_RECOMMENDATION_URL` | `https://krzpztrk-rekomendasi-kucing.hf.space/recommendations` |
| `AI_CAT_WEBHOOK_URL` | `https://krzpztrk-rekomendasi-kucing.hf.space/events` |

<a id="webhook"></a>

### 9.1 Sinkronisasi satu kucing

Kirim `x-ai-webhook-secret` dan tambahkan `Authorization: Bearer <token>` jika token diaktifkan. Gunakan UUID kucing yang terdaftar di backend. Contoh berikut hanya untuk menjelaskan format.

```json
{
  "event_id": "550e8400-e29b-41d4-a716-446655440000",
  "event": "cat.status_changed",
  "cat_id": "8ce599f6-50a4-4d60-83fc-7aab98cd20c3",
  "cat_code": "BK001",
  "status": "Diadopsi",
  "updated_at": "2026-12-08T12:00:00.000Z"
}
```

Untuk `cat.created`, `cat.updated`, dan `cat.status_changed`, layanan mengambil profil terbaru dari Express. Jika profil memenuhi syarat, layanan menyimpan atau memperbaruinya (`upserted`). Jika profil tidak ditemukan atau sudah tidak memenuhi syarat, layanan mengeluarkannya dari katalog (`removed`). Event `cat.deleted` langsung menghapus kandidat berdasarkan UUID.

### 9.2 Pengambilan data dari Express

Kedua permintaan GET memakai header `x-ai-webhook-secret`.

| Endpoint Express | Waktu pemanggilan |
| --- | --- |
| `GET /api/v1/cats/ai-feed?status=Tersedia` | Startup untuk sinkronisasi seluruh katalog. |
| `GET /api/v1/cats/ai-feed/:idOrCode` | Perubahan satu profil melalui webhook. |

[Kontrak API lengkap](KONTRAK-API.md#feed-express-yang-dipanggil-fastapi) memuat contoh respons kedua feed, termasuk bentuk objek dan pemetaan identitas kucing.

<a id="pengujian"></a>

## 10. Pengujian dan bukti implementasi

### Pengujian dengan Postman

[Unduh Postman Collection v2.1](postman/Bilik_Kucing_AI_Recommendation.postman_collection.json) dan pilih **Import** di Postman. Mulai dari **Health Check**, lalu coba **Recommendations** dan **Input Validation**. Koleksi menyediakan 29 request, contoh respons ilustratif, dan pemeriksaan otomatis.

Secara default, Runner melewati pengujian webhook, autentikasi, simulasi gangguan, dan akses feed Express. Ikuti [panduan konfigurasi dan pengujian Postman](postman/README.md) sebelum mengaktifkannya. Gunakan katalog khusus uji untuk webhook karena event dapat mengubah data Supabase.

### Pengujian dengan Swagger

Buka [Swagger UI](https://krzpztrk-rekomendasi-kucing.hf.space/docs), pilih endpoint, klik **Try it out**, isi permintaan, lalu klik **Execute**. Gunakan lingkungan uji untuk skenario yang mengubah katalog atau konfigurasi. Tabel berikut berisi hasil yang diharapkan saat pengujian.

| Skenario | Langkah | Hasil yang diharapkan |
| --- | --- | --- |
| Layanan aktif | Jalankan `GET /health`. | HTTP 200 dan status `ok`. Pemeriksaan ini tidak menguji Gemini atau isi katalog. |
| Rekomendasi valid | Kirim contoh pada bagian 8.1. | HTTP 200, jumlah hasil sama dengan kandidat di katalog, urutan skor menurun. |
| Input tidak valid | Ubah `pref_ramah` menjadi 6 atau tambahkan `top_k` di tingkat teratas. | HTTP 422 dengan rincian validasi. |
| Gemini tidak aktif | Jalankan layanan uji tanpa `GEMINI_API_KEY` dengan katalog terisi. | Setiap kandidat tetap memiliki alasan dari template. |
| Webhook tanpa secret | Kirim payload valid tanpa header secret di lingkungan uji. | HTTP 401 dan katalog tidak berubah. |
| Perubahan status | Ubah status kucing uji di Express dari `Tersedia` ke `Diadopsi`, lalu periksa webhook dan rekomendasi. | Status `removed` dan UUID tersebut tidak lagi muncul setelah sinkronisasi berhasil. |

### Bukti Main Quest dan Side Quest

| Aspek | Bukti yang dapat ditinjau |
| --- | --- |
| Masalah UMKM, data dan preprocessing | [Sumber data](#arsitektur), [aturan pencocokan](#aturan), [PairPreprocessor](preprocessor.py) |
| Pemeriksaan distribusi target | [Bagian 4.2–4.3](#eksperimen) memuat pembagian per adopter dan grafik perubahan jumlah pasangan per rentang skor regresi. |
| Pemilihan dan peningkatan model | [Bagian 4.4](#eksperimen) membandingkan empat konfigurasi dengan metrik yang sama dan menjelaskan pengaruh tuning. |
| Pengujian terpisah | [Bagian 4.5](#eksperimen) menyajikan metrik regresi, kesamaan Top 3, dan keterbatasan evaluasi. |
| AI generatif dan penanganan kegagalan | [Prompt, validasi respons, dan template](reasoning.py) serta [skenario uji](#pengujian). |
| Integrasi Full-Stack | [Kontrak API](KONTRAK-API.md), [webhook](#integrasi), dan [OpenAPI](https://krzpztrk-rekomendasi-kucing.hf.space/openapi.json). |

**Bukti yang masih perlu dilampirkan**

- Tangkapan layar Swagger saat `POST /recommendations` menghasilkan HTTP 200.
- Tautan diskusi atau dokumen bertanggal yang menunjukkan kapan tim AI dan Full-Stack menyepakati endpoint, payload, serta kode error. Kontrak saat ini mendokumentasikan implementasi yang berjalan.
