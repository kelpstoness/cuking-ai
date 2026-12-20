# Model klasifikasi intent chatbot

Model ini dikembangkan untuk mengidentifikasi maksud pertanyaan pengguna chatbot Bilik Kucing ke dalam empat kategori, yaitu Aturan Kafe, Event, FAQ & Umum, dan Panduan Adopsi. Hasil klasifikasi digunakan untuk mengarahkan pencarian dokumen pada sistem RAG ke kategori yang relevan dengan pertanyaan pengguna, sehingga konteks yang ditemukan dapat membantu chatbot menghasilkan jawaban yang sesuai.

## Pipeline model

Artefak [`bilik_intent_pipeline.joblib`](bilik_intent_pipeline.joblib) berisi preprocessing TF-IDF berbasis kata dan karakter serta classifier Logistic Regression yang telah dilatih menggunakan dataset intent. Pipeline menerima teks pertanyaan secara langsung dan menghasilkan label kategori. Proses pelatihan dan evaluasi tersedia di [notebook klasifikasi intent](../notebooks/Klasifikasi%20Intent.ipynb).

## Integrasi dengan chatbot

Fungsi `load_intent_classifier()` dalam [`intent.py`](../intent.py) memuat pipeline sekali saat API dimulai. Label prediksi diperiksa terhadap `INTENT_CATEGORIES` untuk menentukan kategori pencarian awal. Jika klasifikasi tidak tersedia atau pencarian terfilter belum menghasilkan konteks yang cukup, chatbot dapat mencari dokumen dari seluruh kategori.

## Pembaruan model

Saat pipeline diperbarui, pastikan nama file, label kategori, dan versi dependensinya sesuai dengan implementasi aplikasi. Dependensi dicatat dalam [`requirements.txt`](../requirements.txt). Jalankan ulang API atau build ulang image Docker agar chatbot menggunakan artefak terbaru.
