# Bilik Kucing — Gen AI

Repository Gen AI proyek capstone Asah 2026, **A26-CS044**, untuk platform [Bilik Kucing](https://bilikkucing.com/). Layanan AI membantu calon adopter menemukan kucing yang sesuai, menjawab pertanyaan pengunjung berdasarkan informasi usaha, dan membantu pengelola memahami tanggapan pengguna terhadap hasil rekomendasi.

Repository ini mencakup tiga layanan FastAPI yang terintegrasi dengan aplikasi Bilik Kucing, beserta dataset, notebook eksperimen, model terlatih atau referensi artefaknya, dokumentasi API, dan koleksi pengujian Postman.

## Daftar isi

- [Masalah dan solusi](#masalah-dan-solusi)
- [Luaran dan akses layanan](#luaran-dan-akses-layanan)
- [Model rekomendasi kucing](#model-rekomendasi-kucing)
- [Chatbot RAG dan klasifikasi intent](#chatbot-rag-dan-klasifikasi-intent)
- [Model klasifikasi sentimen rekomendasi](#model-klasifikasi-sentimen-rekomendasi)
- [Ringkasan evaluasi](#ringkasan-evaluasi)
- [Integrasi dan pengujian API](#integrasi-dan-pengujian-api)
- [Sumber data dan teknologi](#sumber-data-dan-teknologi)
- [Bukti Main Quest dan Side Quest](#bukti-main-quest-dan-side-quest)
- [Menjalankan dan mencoba layanan](#menjalankan-dan-mencoba-layanan)

## Masalah dan solusi

Bilik Kucing menyediakan layanan kafe kucing dan adopsi. Sebelumnya, pengunjung mencari informasi melalui media sosial dan WhatsApp, sedangkan pengelola meninjau pengajuan adopsi melalui Google Form dan mencocokkan preferensi calon adopter dengan kebutuhan masing-masing kucing secara manual. Ulasan terhadap hasil rekomendasi juga memerlukan peninjauan agar pengelola dapat mengetahui tanggapan pengguna.

Tim mengembangkan website yang mengintegrasikan informasi usaha, katalog kucing, screening adopsi, pengajuan, reservasi, dan panel admin. Kontribusi Gen AI mendukung tiga alur tersebut.

| Masalah | Solusi Gen AI | Manfaat bagi pengguna |
| --- | --- | --- |
| Calon adopter perlu membandingkan banyak profil kucing. | Model rekomendasi memprediksi skor kecocokan berdasarkan kondisi dan preferensi adopter, lalu menyusun peringkat beserta alasan. | Calon adopter dapat menyusun pilihan awal dan pengelola memperoleh acuan screening. |
| Pertanyaan umum mengenai kafe dan adopsi perlu dijawab dengan informasi yang terkini. | Chatbot berbasis RAG mencari informasi dari data usaha dengan bantuan model klasifikasi intent. | Pengunjung dapat memperoleh jawaban melalui website, termasuk mengenai aturan, event, dan proses adopsi. |
| Pengelola perlu meninjau tanggapan pengguna terhadap rekomendasi. | Model sentimen mengklasifikasikan komentar menjadi positif, netral, atau negatif dengan skor dan penanda tinjauan. | Pengelola dapat memantau tanggapan dan memprioritaskan ulasan yang memerlukan perhatian. |

## Luaran dan akses layanan

| Proyek | Model dan teknologi utama | Dokumentasi | API online |
| --- | --- | --- | --- |
| Rekomendasi Kucing | XGBoost + Optuna, cosine similarity dan penalti, Gemini, Supabase | [README](Rekomendasi%20AI/README.md) · [Notebook](Rekomendasi%20AI/notebooks/Notebook%20Rekomendasi%20Kucing%20Oversampling%20%28Utama%29%20-%20Gen%20AI.ipynb) | [Swagger Rekomendasi](https://krzpztrk-rekomendasi-kucing.hf.space/docs) |
| Chatbot Bilik Kucing | Logistic Regression, TF-IDF, RAG, OpenAI, Gemini, Supabase pgvector | [README](Chatbot%20AI/README.md) · [Notebook Intent](Chatbot%20AI/notebooks/Klasifikasi%20Intent.ipynb) | [Swagger Chatbot](https://rag.bilikkucing.com/docs) |
| Sentimen Customer Form | Indonesian RoBERTa, PyTorch, Transformers | [README](Sentimen%20Customer%20Form/README.md) · [Notebook Sentimen](Sentimen%20Customer%20Form/Bilik_Kucing_Sentimen_Form.ipynb) | [Swagger Sentimen Rekomendasi](https://artixz20-fundtest.hf.space/docs) |

### Akses fitur pada produk

- [Screening kecocokan kucing](https://bilikkucing.com/kuis) untuk calon adopter. Akses screening dan pengajuan mengikuti ketentuan akun aplikasi.
- [Website Bilik Kucing](https://bilikkucing.com/) untuk menggunakan chatbot melalui tombol **Tanya kafe**.
- [Panel Ulasan Rekomendasi](https://bilikkucing.com/admin/ulasan?asal=screening) untuk meninjau hasil sentimen. Bagian ini memerlukan akun pengelola.

## Model rekomendasi kucing

### Dataset dan pembentukan skor acuan

Data berasal dari tim Data Science Bilik Kucing berdasarkan respons Google Form pengajuan adopsi dan profil kucing dari pengelola, kemudian dilengkapi data sintetis. Sumber tercatat pada [Spreadsheet Dataset Bilik Kucing](https://docs.google.com/spreadsheets/d/1xTqSfPbIId4OpeS9uryZnambm2HaEd9rmxjVh7M-3Wg/edit?gid=1191664133#gid=1191664133) pada tab `dataset calon adopter` dan `kucingDUMMY`.

Dataset terdiri dari 100 profil calon adopter dan 100 profil kucing. Pada eksperimen, 72 kucing berstatus tersedia digunakan untuk membentuk 7.200 pasangan adopter–kucing. File data sumber disajikan melalui dokumentasi dan spreadsheet sesuai izin akses yang berlaku.

Pipeline menghasilkan 38 fitur yang terdiri dari dua vektor biner masing-masing 15 posisi dan delapan flag penalti. Lima pasangan atribut yang membentuk vektor cosine similarity mencakup keramahan, energi, lama ditinggal dan kebutuhan bermain, jenis kelamin, serta usia.

Delapan kondisi penalti meliputi hunian kost, ketidakcocokan dengan anak, ketidakcocokan dengan kucing lain, kebutuhan teman sesama kucing, pengalaman adopter, kesesuaian tipe hunian, lokasi pemeliharaan, dan hunian kontrakan. Target regresi dihitung dengan rumus `max(0, cosine_similarity - total_penalti)`.

### Pembagian data dan oversampling

Data dibagi berdasarkan ID adopter sebelum pasangan dibentuk. Pembagian ini menjaga setiap adopter hanya berada di salah satu bagian. Katalog kucing pada eksperimen digunakan bersama oleh kedua bagian.

| Bagian | Jumlah adopter | Pasangan asli | Pasangan setelah oversampling |
| --- | ---: | ---: | ---: |
| Latih (80%) | 80 | 5.760 | 7.303 |
| Uji (20%) | 20 | 1.440 | 1.440 |

Oversampling menduplikasi data dari rentang skor yang kurang terwakili. Jumlah pasangan pada rentang tersebut ditargetkan mencapai 50% dari rentang terbesar, dengan batas tiga kali jumlah awal per rentang. Strategi ini dijalankan hanya pada data latih setiap fold dan pelatihan final. Data validasi dan uji mempertahankan distribusi aslinya.

| Rentang target | Sebelum | Sesudah |
| --- | ---: | ---: |
| 0–<0,25 | 3.494 | 3.494 |
| 0,25–<0,50 | 1.355 | 1.747 |
| 0,50–<0,75 | 806 | 1.747 |
| 0,75–1,00 | 105 | 315 |

![Distribusi skor sebelum dan sesudah oversampling](Rekomendasi%20AI/docs/images/oversampling-sebelum-sesudah.png)

### Perbandingan model dan optimasi

Tiga model dibandingkan menggunakan tiga fold `GroupKFold` yang sama dengan pengelompokan berdasarkan ID adopter. XGBoost kemudian dioptimalkan melalui 25 trial Optuna untuk meminimalkan MAE validasi.

| Model | MAE | RMSE | R² |
| --- | ---: | ---: | ---: |
| Linear Regression | 0,0830 | 0,1103 | 0,7695 |
| Random Forest | 0,0655 | 0,0992 | 0,8118 |
| XGBoost | 0,0380 | 0,0590 | 0,9333 |
| **XGBoost + Optuna** | **0,0257** | **0,0397** | **0,9698** |

XGBoost hasil tuning dipilih karena memperoleh MAE validasi terendah. Setelah optimasi, MAE turun sekitar 32% dan RMSE turun sekitar 33% dibanding XGBoost baseline. Seluruh konfigurasi menggunakan strategi oversampling yang sama sehingga pengaruh oversampling terhadap metrik belum diukur secara terpisah.

![Perbandingan metrik validasi](Rekomendasi%20AI/docs/images/perbandingan-model.png)

### Evaluasi final

Pipeline dilatih ulang menggunakan 7.303 pasangan latih dan diuji pada 1.440 pasangan dari 20 adopter terpisah.

| Metrik pengujian | Hasil |
| --- | ---: |
| MAE | 0,0194 |
| RMSE | 0,0313 |
| R² | 0,9850 |
| Rata-rata kesamaan kandidat Top 3 dengan peringkat acuan | 83,33% |

![Hasil evaluasi data uji](Rekomendasi%20AI/docs/images/evaluasi-data-uji.png)

Kesamaan Top 3 dihitung dari irisan anggota dua daftar peringkat teratas per adopter. Metrik ini mengukur kedekatan prediksi terhadap skor acuan cosine similarity dan penalti. Hasilnya belum mengukur keberhasilan adopsi nyata atau kemampuan generalisasi terhadap katalog kucing baru.

### Inferensi dan penjelasan rekomendasi

1. Backend mengirim objek adopter yang berisi ID dan sepuluh fitur profil ke FastAPI.
2. FastAPI mengambil kandidat yang telah disimpan di Supabase, membentuk pasangan, dan menjalankan pipeline XGBoost terlatih.
3. Seluruh kandidat tersedia diberi skor 0–1 dan diurutkan berdasarkan skor prediksi. Penalti sudah dipelajari melalui target dan flag model sehingga tidak dikurangi kembali saat inferensi.
4. Tiga kandidat teratas dikirim dalam satu panggilan Gemini bersama fitur pasangan dan skor untuk menghasilkan alasan kecocokan. Kandidat lainnya menggunakan template. Saat Gemini gagal atau melampaui batas waktu lima detik, template digunakan sebagai fallback.
5. API mengembalikan `cat_id`, `match_score`, `match_reasons`, dan `rank_order` bagi setiap kandidat.

Express tetap menjadi sumber utama katalog. Webhook `cat.created`, `cat.updated`, `cat.status_changed`, dan `cat.deleted` menyelaraskan tabel `cat_candidates` Supabase dengan katalog yang tersedia.

**Bukti implementasi:** [README dan eksperimen](Rekomendasi%20AI/README.md#eksperimen), [notebook](Rekomendasi%20AI/notebooks/Notebook%20Rekomendasi%20Kucing%20Oversampling%20%28Utama%29%20-%20Gen%20AI.ipynb), [pipeline](Rekomendasi%20AI/best_model.joblib), [preprocessing](Rekomendasi%20AI/preprocessor.py), [reasoning](Rekomendasi%20AI/reasoning.py), dan [layanan FastAPI](Rekomendasi%20AI/app.py).

## Chatbot RAG dan klasifikasi intent

### Dataset dan model intent

[Dataset klasifikasi intent](Chatbot%20AI/data/README.md) terdiri dari 10.000 teks sintetis dengan empat kategori seimbang, masing-masing 2.500 pertanyaan. File [CSV](Chatbot%20AI/data/dataset%20intent%20bilik%20kucing.csv) memiliki kolom `text` dan `intent`.

| Intent | Jumlah data | Contoh konteks |
| --- | ---: | --- |
| Aturan Kafe | 2.500 | Aturan Catroom dan ketentuan kunjungan. |
| Event | 2.500 | Kegiatan dan informasi acara kafe. |
| FAQ & Umum | 2.500 | Informasi umum layanan Bilik Kucing. |
| Panduan Adopsi | 2.500 | Syarat dan prosedur adopsi. |

Preprocessing mencakup normalisasi teks, pemeriksaan duplikasi dan konflik label, serta TF-IDF berbasis kata dan karakter. Model Logistic Regression dikemas menjadi pipeline joblib. Pembagian stratifikasi 80:20 menghasilkan 8.000 teks latih dan 2.000 teks uji dengan 500 teks uji per kelas.

| Metrik data uji | Hasil |
| --- | ---: |
| Accuracy | 1,0000 |
| Macro precision | 1,0000 |
| Macro recall | 1,0000 |
| Macro F1-score | 1,0000 |

Hasil ini mengukur klasifikasi intent pada data sintetis. Variasi pola kalimat yang mirip dapat muncul pada data latih dan uji, sehingga kualitas jawaban RAG dan klasifikasi pertanyaan pengunjung nyata memerlukan evaluasi terpisah.

### Alur retrieval augmented generation

1. Pertanyaan masuk melalui endpoint `/chat` dan diperiksa cakupannya.
2. Pipeline intent menentukan kategori awal yang dipakai untuk pencarian.
3. OpenAI `text-embedding-3-small` menghasilkan embedding berdimensi 768. Supabase PostgreSQL dengan pgvector mencari dokumen yang relevan.
4. Jika dokumen pada kategori awal kurang memadai, pencarian dapat diperluas ke seluruh kategori.
5. OpenAI menyusun jawaban berdasarkan konteks yang ditemukan. Gemini menjadi provider cadangan untuk generasi jawaban ketika provider utama gagal.
6. API mengembalikan jawaban beserta status, kategori, hasil klasifikasi intent, dan sumber rujukan. Status `answered`, `no_context`, dan `out_of_scope` memungkinkan aplikasi menangani hasil yang berbeda.

Basis pengetahuan bersumber dari delapan jenis data Express, yaitu pengaturan situs, knowledge chatbot, menu, promo, shelter, artikel, FAQ, dan profil kucing. Perubahan data disinkronkan melalui webhook. Sinkronisasi awal dan berkala dapat dikonfigurasi agar indeks selaras dengan sumber data.

### Pengujian cakupan pertanyaan

Pada pengujian chatbot produksi tanggal 19 Desember 2026, 10 dari 10 pertanyaan di luar konteks berhasil ditolak dengan sopan. Seluruh respons menghasilkan HTTP 200 dan mengarahkan kembali pengguna ke informasi Bilik Kucing. Daftar pertanyaan dan hasil aktual tersedia pada [README bagian uji di luar konteks](Chatbot%20AI/README.md#uji-pertanyaan-di-luar-konteks).

**Bukti implementasi:** [README dan evaluasi](Chatbot%20AI/README.md#evaluasi), [notebook](Chatbot%20AI/notebooks/Klasifikasi%20Intent.ipynb), [notebook intent tambahan](Chatbot%20AI/intent_model/Klasifikasi_Intent_Bilik_Kucing.ipynb), [pipeline intent](Chatbot%20AI/intent_model/bilik_intent_pipeline.joblib), [klasifikasi intent](Chatbot%20AI/intent.py), [RAG dan prompt](Chatbot%20AI/rag.py), [sinkronisasi knowledge](Chatbot%20AI/knowledge_sync.py), serta [skema Supabase pgvector](Chatbot%20AI/supabase/schema.sql).

## Model klasifikasi sentimen rekomendasi

### Dataset dan pembagian data

[Dataset sentimen rekomendasi](Sentimen%20Customer%20Form/data/README.md) terdiri dari 10.000 komentar sintetis berlabel yang menggambarkan tanggapan terhadap hasil rekomendasi kucing. File [sentimen_rekomendasi.csv](Sentimen%20Customer%20Form/data/sentimen_rekomendasi.csv) memuat `sentiment_id`, `text`, `label`, dan `source`.

| Kategori sentimen | Jumlah |
| --- | ---: |
| Positif | 3.334 |
| Netral | 3.333 |
| Negatif | 3.333 |
| **Total** | **10.000** |

Preprocessing mencakup normalisasi Unicode, perapian spasi, validasi kategori, serta penanganan teks kosong, duplikat, dan konflik label. `StratifiedGroupKFold` dengan sepuluh fold mengelompokkan variasi pola komentar. Dataset yang digunakan memakai kelompok empat kata awal setelah frasa pembuka umum disisihkan. Pembagian ini mempertahankan kelompok yang teridentifikasi pada satu bagian.

| Pembagian | Jumlah komentar |
| --- | ---: |
| Latih | 8.058 |
| Validasi | 936 |
| Uji | 1.006 |

### Model dan evaluasi

Model dasar [Indonesian RoBERTa](https://huggingface.co/cahya/roberta-base-indonesian-522M) di-fine-tune untuk tiga kelas menggunakan Hugging Face Transformers. Pelatihan berjalan selama tiga epoch dengan learning rate `2e-5`, panjang masukan maksimal 128 token, dan seed 42. Checkpoint dipilih berdasarkan macro F1 tertinggi pada validation set.

| Metrik data uji | Hasil |
| --- | ---: |
| Accuracy | 1,0000 |
| Macro precision | 1,0000 |
| Macro recall | 1,0000 |
| Macro F1-score | 1,0000 |

Evaluasi dari notebook mencakup 1.006 komentar sintetis. Kelompok pola kalimat yang lebih berbeda masih dapat tersebar pada bagian data yang berlainan. Evaluasi eksternal menggunakan komentar pengguna yang dilabeli manusia belum dijalankan pada output notebook yang tersimpan.

### Inferensi sentimen dan hasil yang diterima aplikasi

Backend mengirim teks komentar ke `/predict`. Tokenizer menyiapkan input, RoBERTa menghitung probabilitas tiga kelas, dan layanan mengembalikan label berdasarkan probabilitas tertinggi.

| Output | Makna |
| --- | --- |
| `sentiment_label` | `positive`, `neutral`, atau `negative`. |
| `sentiment_score` | Selisih probabilitas positif dan negatif, berada pada rentang −1 sampai 1. |
| `sentiment_score_0_100` | Transformasi skor ke skala 0–100. |
| `confidence` | Probabilitas kelas tertinggi. |
| `needs_review` | Penanda tinjauan jika confidence < 0,70, selisih dua probabilitas tertinggi < 0,15, atau teks terpotong. |
| `truncated` | Penanda teks yang dipotong saat tokenisasi. |
| `prob_negative`, `prob_neutral`, `prob_positive` | Probabilitas semua kelas. |
| `model_version` | Revisi model yang digunakan. |

Hasil analisis diteruskan melalui Express dan dapat ditinjau pada panel Ulasan Rekomendasi. Artefak model tersedia melalui [repository model Hugging Face](https://huggingface.co/ArtixZ20/Bilik-Kucing).

**Bukti implementasi:** [README dan evaluasi](Sentimen%20Customer%20Form/README.md#evaluasi), [notebook](Sentimen%20Customer%20Form/Bilik_Kucing_Sentimen_Form.ipynb), [dataset](Sentimen%20Customer%20Form/data/README.md), [inferensi](Sentimen%20Customer%20Form/sentiment.py), dan [layanan FastAPI](Sentimen%20Customer%20Form/app.py).

## Ringkasan evaluasi

| Model final | Data uji | Metrik utama | Hasil |
| --- | --- | --- | --- |
| XGBoost + Optuna | 20 adopter, 1.440 pasangan | R², MAE, RMSE, kesamaan Top 3 | 0,9850 · 0,0194 · 0,0313 · 83,33% |
| Logistic Regression + TF-IDF | 2.000 pertanyaan | Accuracy dan macro F1 | 1,0000 dan 1,0000 |
| Indonesian RoBERTa | 1.006 komentar | Accuracy dan macro F1 | 1,0000 dan 1,0000 |
| Chatbot RAG | 10 pertanyaan di luar konteks | Penolakan dengan sopan | 10 dari 10 |

Metrik regresi mengukur kemampuan mengikuti skor acuan, sedangkan metrik klasifikasi mengukur ketepatan pada label data uji. Hasil pengujian cakupan chatbot mengukur perilaku penolakan pertanyaan di luar konteks. Detail pembagian data dan metrik tersedia pada notebook masing-masing proyek.

## Integrasi dan pengujian API

Ketiga layanan menerapkan FastAPI dan diakses oleh backend atau proxy aplikasi. Rekomendasi dan sentimen berjalan di Hugging Face Docker Spaces, sedangkan chatbot berjalan melalui VPS. API mendukung dokumentasi Swagger yang dapat dicoba secara interaktif.

### Endpoint utama

| Layanan | Endpoint | Autentikasi | Kegunaan |
| --- | --- | --- | --- |
| Rekomendasi | `GET /health` | Publik | Status layanan. |
| Rekomendasi | `POST /recommendations` | Sesuai kontrak rekomendasi | Prediksi dan pemeringkatan calon kucing. |
| Rekomendasi | `POST /events` | `x-ai-webhook-secret`, Bearer jika dikonfigurasi | Sinkronisasi perubahan katalog kandidat. |
| Chatbot | `GET /health` | Tanpa token pada aplikasi | Status layanan dan sinkronisasi. |
| Chatbot | `POST /chat` | Bearer | Jawaban RAG dan sumber rujukan. |
| Chatbot | `POST /events` | Bearer | Sinkronisasi basis pengetahuan. |
| Sentimen | `GET /healthz` | Publik | Kesiapan model dan versi. |
| Sentimen | `POST /predict` | `X-Sentiment-Key` | Klasifikasi komentar. |

### Kontrak API dan koleksi Postman

| Layanan | Kontrak API | Koleksi Postman | Swagger / OpenAPI |
| --- | --- | --- | --- |
| Rekomendasi | [Kontrak](Rekomendasi%20AI/KONTRAK-API.md) | [JSON](Rekomendasi%20AI/postman/Bilik_Kucing_AI_Recommendation.postman_collection.json) · [Panduan](Rekomendasi%20AI/postman/README.md) | [Swagger](https://krzpztrk-rekomendasi-kucing.hf.space/docs) · [OpenAPI](https://krzpztrk-rekomendasi-kucing.hf.space/openapi.json) |
| Chatbot | [Kontrak](Chatbot%20AI/kontrak-api-chatbot.md) | [JSON](Chatbot%20AI/postman/Bilik_Kucing_Chatbot.postman_collection.json) · [Panduan](Chatbot%20AI/postman/README.md) | [Swagger](https://rag.bilikkucing.com/docs) · [OpenAPI](https://rag.bilikkucing.com/openapi.json) |
| Sentimen | [Kontrak](Sentimen%20Customer%20Form/KONTRAK-API.md) | [JSON](Sentimen%20Customer%20Form/postman/Bilik_Kucing_Sentimen_Rekomendasi.postman_collection.json) · [Panduan](Sentimen%20Customer%20Form/postman/README.md) | [Swagger](https://artixz20-fundtest.hf.space/docs) · [OpenAPI](https://artixz20-fundtest.hf.space/openapi.json) |

Total tiga koleksi berisi **63 request** untuk memeriksa layanan, request dan response, autentikasi, validasi input, sinkronisasi, dan skenario kegagalan yang relevan.

### Penanganan kegagalan layanan

| Layanan | Kondisi | Penanganan |
| --- | --- | --- |
| Rekomendasi | Gemini timeout, kuota habis, atau gagal merespons. | Alasan kecocokan dibuat melalui template. |
| Rekomendasi | Input atau webhook tidak valid, katalog atau feed gagal. | API mengembalikan kode 422, 401, atau 503 sesuai kondisi yang tercatat di kontrak. |
| Chatbot | Provider utama generasi jawaban gagal. | Gemini digunakan sebagai cadangan. |
| Chatbot | Pertanyaan di luar cakupan atau konteks tidak ditemukan. | Respons yang sesuai melalui `out_of_scope` atau `no_context`. |
| Chatbot | Input salah, token salah, gangguan AI, atau timeout. | API mengembalikan 422, 401, 503, atau 504 sesuai kondisi. |
| Sentimen | Kunci layanan salah atau input tidak valid. | API mengembalikan 401 atau 422 dengan pesan validasi yang jelas. |
| Sentimen | Layanan gagal atau timeout saat pengiriman ulasan. | Backend aplikasi dapat menyimpan ulasan dan menggunakan fallback berdasarkan rating. |

### Bukti pemeriksaan koleksi

| Layanan | Cakupan pengujian terdokumentasi |
| --- | --- |
| Rekomendasi | 29 request dan 143 pemeriksaan menggunakan Newman serta server simulasi lokal. [Hasil pemeriksaan](Rekomendasi%20AI/postman/README.md#bukti-pengujian). |
| Chatbot | 20 request dan 47 pemeriksaan menggunakan Newman serta server simulasi lokal. [Hasil pemeriksaan](Chatbot%20AI/postman/README.md#hasil-pemeriksaan-koleksi). |
| Sentimen | 14 request diperiksa terhadap implementasi FastAPI menggunakan prediktor simulasi, termasuk validasi dan autentikasi. [Panduan pengujian](Sentimen%20Customer%20Form/postman/README.md). |

Pengujian koleksi simulasi memeriksa kesesuaian kontrak dan skema respons. Evaluasi model pada data uji tercatat terpisah pada notebook. Pengujian produksi chatbot di luar konteks didokumentasikan pada README chatbot.

## Sumber data dan teknologi

| Data atau sumber | Penggunaan | Dokumentasi |
| --- | --- | --- |
| Profil calon adopter dan kucing | Pengembangan model rekomendasi; data bersumber dari tim Data Science dan memuat profil sintetis. | [Spreadsheet](https://docs.google.com/spreadsheets/d/1xTqSfPbIId4OpeS9uryZnambm2HaEd9rmxjVh7M-3Wg/edit?gid=1191664133#gid=1191664133) · [README rekomendasi](Rekomendasi%20AI/README.md#arsitektur) |
| Dataset intent sintetis | Pelatihan dan evaluasi classifier empat intent. | [Dataset](Chatbot%20AI/data/README.md) |
| Feed knowledge Express | Sumber konteks RAG dan pembaruan informasi usaha. | [Kontrak chatbot](Chatbot%20AI/kontrak-api-chatbot.md) |
| Feed katalog Express | Kandidat kucing tersedia saat layanan rekomendasi beroperasi. | [Kontrak rekomendasi](Rekomendasi%20AI/KONTRAK-API.md) |
| Dataset sentimen sintetis | Pelatihan dan evaluasi tiga kelas sentimen ulasan rekomendasi. | [Dataset](Sentimen%20Customer%20Form/data/README.md) |

| Teknologi | Digunakan untuk |
| --- | --- |
| [Python](https://www.python.org/), [pandas](https://pandas.pydata.org/), [NumPy](https://numpy.org/) | Pengolahan fitur, data, dan evaluasi. |
| [scikit-learn](https://scikit-learn.org/), [XGBoost](https://xgboost.readthedocs.io/), [Optuna](https://optuna.org/), [joblib](https://joblib.readthedocs.io/) | Pemodelan, preprocessing, optimasi, dan penyimpanan pipeline. |
| [PyTorch](https://pytorch.org/), [Transformers](https://huggingface.co/docs/transformers/), [Datasets](https://huggingface.co/docs/datasets/), [Accelerate](https://huggingface.co/docs/accelerate/), [Safetensors](https://huggingface.co/docs/safetensors/) | Fine-tuning, tokenisasi, inferensi RoBERTa, dan artefak model. |
| [OpenAI](https://platform.openai.com/docs/) dan [Gemini](https://ai.google.dev/) | Embedding, pemeriksaan cakupan, generasi jawaban, dan alasan rekomendasi. |
| [Supabase](https://supabase.com/docs) dan [pgvector](https://github.com/pgvector/pgvector) | Penyimpanan katalog dan pencarian vektor dokumen. |
| [FastAPI](https://fastapi.tiangolo.com/), [Pydantic](https://docs.pydantic.dev/), [Uvicorn](https://www.uvicorn.org/), [HTTPX](https://www.python-httpx.org/) | Penyajian API, validasi data, dan komunikasi layanan. |
| [Google Colab](https://colab.research.google.com/), [Kaggle](https://www.kaggle.com/), [Docker](https://docs.docker.com/), [Hugging Face Spaces](https://huggingface.co/spaces) | Lingkungan eksperimen dan deployment layanan. |

Dependensi lengkap tersedia pada `requirements.txt` di folder [Rekomendasi](Rekomendasi%20AI/requirements.txt), [Chatbot](Chatbot%20AI/requirements.txt), dan [Sentimen](Sentimen%20Customer%20Form/requirements.txt).

## Bukti Main Quest dan Side Quest

Tabel berikut merangkum luaran yang dapat diperiksa berdasarkan checklist Gen AI. Penjelasan teknis dan hasil pengujian terperinci dirujuk melalui tautan langsung.

### Main Quest

| Indikator | Bukti implementasi |
| --- | --- |
| Menjelaskan permasalahan UMKM dan tujuan model di README. | [Masalah dan solusi](#masalah-dan-solusi) serta README [Rekomendasi](Rekomendasi%20AI/README.md), [Chatbot](Chatbot%20AI/README.md), dan [Sentimen](Sentimen%20Customer%20Form/README.md). |
| Membangun model sesuai data tim Data Science. | [Dataset DS](https://docs.google.com/spreadsheets/d/1xTqSfPbIId4OpeS9uryZnambm2HaEd9rmxjVh7M-3Wg/edit?gid=1191664133#gid=1191664133) dan [eksperimen rekomendasi](Rekomendasi%20AI/README.md#eksperimen). |
| Menerapkan preprocessing. | [PairPreprocessor](Rekomendasi%20AI/preprocessor.py), [notebook intent](Chatbot%20AI/notebooks/Klasifikasi%20Intent.ipynb), dan [notebook sentimen](Sentimen%20Customer%20Form/Bilik_Kucing_Sentimen_Form.ipynb). |
| Mendokumentasikan sumber dataset, API, dan library. | [Sumber data dan teknologi](#sumber-data-dan-teknologi) serta dokumentasi masing-masing proyek. |
| Mengembangkan fitur generatif dengan API proprietary. | [Reasoning Gemini](Rekomendasi%20AI/reasoning.py) dan [RAG OpenAI dengan fallback Gemini](Chatbot%20AI/rag.py). |
| Membandingkan minimal dua model atau konfigurasi dengan metrik yang sama. | [Perbandingan empat konfigurasi rekomendasi](Rekomendasi%20AI/README.md#44-hasil-perbandingan-model-dan-tuning). |
| Menyajikan model melalui REST API yang terintegrasi dengan tim Full-stack. | [Endpoint, kontrak, dan Swagger ketiga layanan](#integrasi-dan-pengujian-api). |

### Side Quest

| Indikator | Bukti implementasi |
| --- | --- |
| Memeriksa ketimpangan distribusi data dan menangani jika diperlukan. | [Oversampling target rekomendasi](Rekomendasi%20AI/README.md#43-hasil-oversampling), dari 5.760 menjadi 7.303 pasangan latih. |
| Meningkatkan kinerja model. | [Tuning XGBoost dengan Optuna](Rekomendasi%20AI/README.md#44-hasil-perbandingan-model-dan-tuning), MAE validasi turun dari 0,0380 menjadi 0,0257. |
| Menguji model pada data uji terpisah. | [Ringkasan evaluasi](#ringkasan-evaluasi) dan tiga notebook eksperimen. |
| Melatih model tambahan untuk membantu solusi. | [Model klasifikasi sentimen rekomendasi](#model-klasifikasi-sentimen-rekomendasi). |
| Membangun sistem RAG dengan generation, embedding, dan vector database. | [RAG dan sinkronisasi](#chatbot-rag-dan-klasifikasi-intent), [skema pgvector](Chatbot%20AI/supabase/schema.sql). |
| Melatih klasifikasi minimal empat intent dan menggunakannya untuk mengarahkan pertanyaan. | [Notebook intent](Chatbot%20AI/notebooks/Klasifikasi%20Intent.ipynb) dan [implementasi classifier](Chatbot%20AI/intent.py). |
| Menyusun prompt terstruktur. | [Prompt chatbot](Chatbot%20AI/rag.py) dan [prompt alasan rekomendasi](Rekomendasi%20AI/reasoning.py). |
| Menolak minimal sepuluh pertanyaan di luar konteks dan mencatat hasilnya. | [Pengujian chatbot](Chatbot%20AI/README.md#uji-pertanyaan-di-luar-konteks) dengan hasil 10 dari 10. |
| Mendokumentasikan kontrak API bersama tim Full-stack. | [Kontrak dan koleksi Postman ketiga layanan](#kontrak-api-dan-koleksi-postman). |
| Menangani input tidak valid dan kegagalan AI. | [Penanganan kegagalan layanan](#penanganan-kegagalan-layanan) dan skenario pengujian Postman. |
| Mengintegrasikan solusi dengan kanal komunikasi UMKM. | [Implementasi webhook backend](https://github.com/kelpstoness/cuking-be) dan [WhatsApp Service](https://github.com/kelpstoness/cuking-wa), untuk notifikasi pengajuan adopsi, reservasi, dan ulasan kafe negatif kepada pengelola. |
| Menyediakan dokumentasi API interaktif. | [Swagger Rekomendasi](https://krzpztrk-rekomendasi-kucing.hf.space/docs), [Swagger Chatbot](https://rag.bilikkucing.com/docs), dan [Swagger Sentimen](https://artixz20-fundtest.hf.space/docs). |

## Menjalankan dan mencoba layanan

Untuk mencoba API online, buka tautan Swagger pada tabel [luaran layanan](#luaran-dan-akses-layanan). Koleksi Postman dapat diimpor menggunakan JSON dari masing-masing folder proyek. Token dan secret yang diperlukan dapat diisi di environment pengujian privat.

Untuk menjalankan layanan secara lokal atau melalui Docker, gunakan petunjuk konfigurasi per proyek:

- [Menjalankan layanan rekomendasi](Rekomendasi%20AI/README.md#menjalankan).
- [Menjalankan chatbot](Chatbot%20AI/README.md#menjalankan).
- [Konfigurasi layanan sentimen](Sentimen%20Customer%20Form/README.md#menjalankan).

### Repository terkait

- [Frontend — cuking-fe](https://github.com/kelpstoness/cuking-fe)
- [Backend — cuking-be](https://github.com/kelpstoness/cuking-be)
- [Data Science — cuking-ds](https://github.com/kelpstoness/cuking-ds)
- [WhatsApp Service — cuking-wa](https://github.com/kelpstoness/cuking-wa)

Dasbor Data Science untuk analisis sentimen Google Maps tersedia pada [Dasbor Bilik Kucing](https://dashboard-cuking.vercel.app/). Luaran tersebut menggunakan analisis sentimen ulasan kafe dari tim Data Science; Sentimen Customer Form pada repository ini digunakan untuk ulasan sistem rekomendasi.
