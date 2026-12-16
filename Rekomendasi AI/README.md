---
title: Rekomendasi Kucing
sdk: docker
app_port: 7860
---

# Sistem Rekomendasi Adopsi Bilik Kucing

## Masalah yang diselesaikan

Calon adopter perlu membandingkan banyak profil kucing untuk menemukan kandidat yang sesuai dengan preferensi mereka, kondisi rumah, dan pengalaman merawat kucing. Model ini membantu proses tersebut dengan memberi skor kecocokan dan mengurutkan kucing yang tersedia. Aplikasi dapat menampilkan alasan singkat untuk membantu calon adopter memahami hasilnya.

[Swagger UI](https://krzpztrk-rekomendasi-kucing.hf.space/docs) · [OpenAPI](https://krzpztrk-rekomendasi-kucing.hf.space/openapi.json) · [Kontrak API untuk backend Express](KONTRAK-API.md)

## Sumber data dan teknologi

Dataset eksperimen dibuat oleh tim Data Science Bilik Kucing. Notebook membaca salinan Excel dari dua tab yang digunakan, yaitu `dataset calon adopter` dan `kucingDummy`. [Dataset sumber di Google Sheets](https://docs.google.com/spreadsheets/d/1xTqSfPbIId4OpeS9uryZnambm2HaEd9rmxjVh7M-3Wg/edit?gid=2116123712#gid=2116123712)

| Sumber | Penggunaan |
| --- | --- |
| `Adopter.xlsx`, tab `dataset calon adopter` | Tim Data Science Bilik Kucing menyediakan 100 profil adopter untuk eksperimen. |
| `Kucing.xlsx`, tab `kucingDUMMY` pada berkas Excel | Tim Data Science Bilik Kucing menyediakan 100 profil kucing dummy. Sebanyak 72 berstatus `Tersedia` pada saat eksperimen. |
| Feed katalog Express | Saat layanan dijalankan, katalog kandidat bersumber dari feed internal backend Bilik Kucing dan disinkronkan ke Supabase. Format profil dan endpoint tercatat di [kontrak API](KONTRAK-API.md). |
| Gemini API | Menghasilkan alasan singkat dari fitur pasangan adopter–kucing dan skor yang sudah dihitung model. [Dokumentasi Gemini API](https://ai.google.dev/) |
| pandas, NumPy, openpyxl, dan gspread | Membaca dan mengolah data serta mengekspor hasil notebook. [pandas](https://pandas.pydata.org/) · [NumPy](https://numpy.org/) · [openpyxl](https://openpyxl.readthedocs.io/) · [gspread](https://docs.gspread.org/) |
| scikit-learn, XGBoost, Optuna, dan joblib | Preprocessing, pembagian data, pelatihan, evaluasi, tuning, dan penyimpanan pipeline. [scikit-learn](https://scikit-learn.org/) · [XGBoost](https://xgboost.readthedocs.io/) · [Optuna](https://optuna.org/) · [joblib](https://joblib.readthedocs.io/) |
| FastAPI, Pydantic, Uvicorn, HTTPX, dan python-dotenv | Penyajian REST API, validasi input, koneksi Gemini, dan konfigurasi lokal. [FastAPI](https://fastapi.tiangolo.com/) · [Pydantic](https://docs.pydantic.dev/) · [Uvicorn](https://www.uvicorn.org/) · [HTTPX](https://www.python-httpx.org/) · [python-dotenv](https://pypi.org/project/python-dotenv/) |
| Express, Supabase, dan Hugging Face Docker Spaces | Integrasi backend, penyimpanan katalog kandidat, dan hosting FastAPI. [Express](https://expressjs.com/) · [Supabase](https://supabase.com/docs) · [Docker Spaces](https://huggingface.co/docs/hub/en/spaces-sdks-docker) |

## Penjelasan Notebook

[Buka notebook eksperimen utama](notebooks/Notebook_Rekomendasi_Kucing_Oversampling_%28Utama%29_Gen_AI.ipynb)

### 1. Persiapan data, encoding, dan skor acuan

Notebook membaca profil adopter dan profil kucing dari Google Drive (bagian 1–3), membentuk pasangan setelah pembagian data (bagian 4), lalu melakukan encoding, menghitung skor acuan, mengaudit penalti, dan mengekspor data pasangan (bagian 5–8). Data ini dipakai untuk oversampling, perbandingan model, dan evaluasi akhir pada bagian 9–11.

Notebook memeriksa kolom wajib, nilai kosong, kategori, dan ID. Setelah menyeragamkan nilai kategori, notebook membagi data berdasarkan `adopter_id`. Setiap adopter lalu dipasangkan dengan seluruh kucing berstatus `Tersedia`.

Pipeline mengubah tiap pasangan menjadi **38 fitur**, terdiri dari **15 posisi biner adopter**, **15 posisi biner kucing**, dan **8 penanda penalti**. Vektor biner mencakup keramahan, energi, lama ditinggal, jenis kelamin, dan usia. Penanda penalti mencatat ketidaksesuaian seperti kondisi anak di rumah, keberadaan kucing lain, pengalaman, hunian, dan lokasi pemeliharaan. Target regresi berada pada skala **0–1** dan dihitung dengan `max(0, skor_cosine - total_penalti)`. Pipeline yang diekspor menggabungkan preprocessor dan regressor. [Implementasi preprocessing](preprocessor.py)

### 2. Pembagian data sebelum oversampling

Pada bagian 4, notebook menggunakan seed **42** untuk membagi 100 adopter dengan rasio **80:20**. Setiap ID adopter hanya muncul pada satu bagian. Setiap adopter kemudian dipasangkan dengan **72 kucing berstatus `Tersedia`** dari katalog yang sama.

| Bagian | Adopter | Pasangan sebelum oversampling |
| --- | ---: | ---: |
| Latih (80%) | 80 | 5.760 |
| Uji (20%) | 20 | 1.440 |
| **Total** | **100** | **7.200** |

### 3. Hasil oversampling

Target berupa skor kontinu. Untuk memeriksa ketimpangan distribusinya, notebook mengelompokkan skor ke empat rentang, lalu menduplikasi pasangan dari rentang yang kurang terwakili. Jumlah pasangan pada rentang tersebut ditargetkan mencapai 50% dari rentang terbesar, dengan batas tiga kali jumlah awal per rentang.

| Rentang skor | Sebelum | Sesudah |
| --- | ---: | ---: |
| 0–<0,25 | 3.494 | 3.494 |
| 0,25–<0,50 | 1.355 | 1.747 |
| 0,50–<0,75 | 806 | 1.747 |
| 0,75–1,00 | 105 | 315 |
| **Total data latih** | **5.760** | **7.303** |

Pada bagian 9, oversampling menambah **1.543 pasangan latih**. Rentang tertinggi bertambah dari **105 menjadi 315 pasangan**. Oversampling hanya diterapkan pada bagian latih tiap fold dan pada pelatihan final. Validasi serta pengujian memakai distribusi asli. Pengaruh oversampling terhadap metrik belum diukur secara terpisah karena semua konfigurasi memakai strategi yang sama.

> **Placeholder grafik 1** · Grafik batang berpasangan untuk jumlah pasangan per rentang skor sebelum dan sesudah oversampling. File `docs/images/oversampling-sebelum-sesudah.png`.

<!-- ![Distribusi skor sebelum dan sesudah oversampling](docs/images/oversampling-sebelum-sesudah.png) -->

### 4. Hasil perbandingan model dan tuning

Pada bagian 10, setiap model dilatih bergantian pada bagian latih dari tiga fold `GroupKFold` yang sama, dengan `adopter_id` sebagai grup. Tabel memuat rata-rata skor pada bagian validasi dari ketiga fold. MAE dan RMSE yang lebih rendah serta R² yang lebih tinggi menunjukkan prediksi yang lebih dekat dengan skor acuan.

| Model | MAE ↓ | RMSE ↓ | R² ↑ |
| --- | ---: | ---: | ---: |
| Linear Regression | 0,0830 | 0,1103 | 0,7695 |
| Random Forest | 0,0655 | 0,0992 | 0,8118 |
| XGBoost baseline | 0,0380 | 0,0590 | 0,9333 |
| **XGBoost + Optuna** | **0,0257** | **0,0397** | **0,9698** |

XGBoost memperoleh MAE terendah pada perbandingan awal. Optuna kemudian menjalankan **25 trial** untuk meminimalkan MAE validasi. Konfigurasi terbaik menggunakan `n_estimators=400`, `max_depth=4`, `learning_rate=0.231913`, `subsample=0.921348`, dan `colsample_bytree=0.814737`. Setelah tuning, MAE turun sekitar **32%**, RMSE turun sekitar **33%**, dan R² naik dari **0,9333** ke **0,9698**. Tim memilih konfigurasi ini berdasarkan MAE validasi terendah.

> **Placeholder grafik 2** · Perbandingan MAE, RMSE, dan R² validasi untuk keempat konfigurasi pada tabel. File `docs/images/perbandingan-model.png`.

<!-- ![Perbandingan metrik validasi empat konfigurasi model](docs/images/perbandingan-model.png) -->

### 5. Training final dan evaluasi pada data uji

Pada bagian 11, pipeline XGBoost hasil tuning dilatih ulang pada seluruh **7.303 pasangan latih setelah oversampling**, lalu digunakan untuk memprediksi skor **1.440 pasangan** dari **20 adopter uji** yang disisihkan. Notebook mengukur selisih skor prediksi terhadap skor acuan dan membandingkan daftar tiga kandidat teratas untuk setiap adopter uji.

| Metrik | Hasil |
| --- | ---: |
| MAE | 0,0194 |
| RMSE | 0,0313 |
| R² | 0,9850 |
| Kesamaan kandidat Top 3 dengan peringkat acuan | **83,33%** |

Kesamaan Top 3 dihitung per adopter sebagai jumlah kucing yang muncul di kedua daftar Top 3 dibagi tiga, lalu dirata-ratakan. Ukuran ini mengevaluasi kesamaan anggota daftar dengan ranking acuan berbasis cosine dan penalti.

Evaluasi mengukur kemampuan model mengikuti skor acuan. Kecocokan berdasarkan hasil adopsi nyata belum divalidasi. Data latih dan uji juga memakai katalog yang sama, sehingga kemampuan model pada kucing baru belum diukur.

> **Placeholder grafik 3** · Ringkasan MAE, RMSE, R², dan kesamaan Top 3 pada data uji, dengan panel atau label terpisah untuk tiap metrik. File `docs/images/evaluasi-data-uji.png`.

<!-- ![Hasil evaluasi XGBoost Optuna pada data uji](docs/images/evaluasi-data-uji.png) -->

## Fitur generatif dan penanganan kegagalan

FastAPI mengirim hingga **tiga kandidat teratas** dalam satu permintaan Gemini setelah model memberi skor dan mengurutkan kandidat. Prompt terstruktur menyertakan fitur pasangan, memberi contoh hubungan antarfitur, dan meminta satu paragraf singkat dengan sapaan **kamu**. Respons Gemini diminta dalam JSON dengan field `rank` dan `reason`. API memakai template untuk kandidat berikutnya serta saat Gemini timeout, terkena batas kuota, tidak tersedia, atau mengembalikan respons yang gagal validasi. [Implementasi alasan rekomendasi](reasoning.py)

## Integrasi dengan backend

Express mengirim profil adopter ke FastAPI. FastAPI membaca kandidat dari Supabase dan mengembalikan UUID, skor, alasan, dan peringkat. Express mengirim perubahan katalog melalui webhook, sedangkan FastAPI mengambil profil terbaru dari feed Express untuk sinkronisasi.

| Endpoint FastAPI | Fungsi |
| --- | --- |
| `POST /recommendations` | Menerima objek `adopter` dan mengembalikan daftar rekomendasi terurut. |
| `POST /events` | Menerima webhook perubahan data kucing dari Express. |
| `GET /health` | Memeriksa respons layanan. |

Payload yang gagal validasi menghasilkan HTTP **422**. Autentikasi webhook yang gagal menghasilkan **401**. Kegagalan membaca katalog atau sinkronisasi menghasilkan **503** dengan pesan pada `detail`. Contoh JSON request, response, error, dan feed katalog tersedia di [kontrak API](KONTRAK-API.md).

Untuk mencoba layanan, buka Swagger, cek `GET /health`, lalu jalankan `POST /recommendations` dengan contoh profil adopter dari kontrak. Respons rekomendasi yang berhasil berisi array `recommendations`. [Swagger UI](https://krzpztrk-rekomendasi-kucing.hf.space/docs)

> **Placeholder foto 4** · Screenshot Swagger saat `POST /recommendations` mengembalikan HTTP 200.

> **Placeholder bukti kesepakatan tim** · Tambahkan tautan diskusi atau dokumen yang mencatat kesepakatan endpoint, payload, dan kode error dengan tim Full-Stack, beserta tanggalnya. Kontrak API mendokumentasikan implementasi saat ini.
