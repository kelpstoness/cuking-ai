# Model intent chatbot

Simpan artefak model terlatih di folder ini. Pemuatan model dan prediksi ditulis di `load_intent_classifier()` dalam [`intent.py`](../intent.py). Fungsi pemuatan mengembalikan fungsi prediksi yang menerima pertanyaan `str` dan mengembalikan label `str` atau `None` jika prediksinya ragu.

Pakai preprocessing yang sama seperti saat training. Jika sudah ada dalam pipeline, kirim pertanyaan langsung ke pipeline tersebut. Dari `intent.py`, gunakan `Path(__file__).parent / "intent_model"` untuk menemukan artefak. Tambahkan dependensi model ke `requirements.txt` jika diperlukan.

Saat label final sudah disepakati, cocokkan label dari model dengan nilai `category` dari backend di `INTENT_CATEGORIES`. Jalankan ulang API setelah menyambungkan model. Jika memakai Docker, build ulang image agar kode, artefak, dan dependensi ikut masuk.
