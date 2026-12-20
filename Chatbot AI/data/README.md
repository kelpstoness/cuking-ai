# Dataset Klasifikasi Intent Chatbot

## Sumber dataset

Dataset sintetis dibuat oleh tim Gen AI Bilik Kucing berdasarkan cakupan informasi dan layanan usaha, seperti aturan Catroom, kegiatan, informasi umum, serta prosedur adopsi. Pertanyaan disusun untuk merepresentasikan variasi maksud pengguna yang dapat muncul saat menggunakan chatbot.

## Struktur dan distribusi data

File [dataset intent Bilik Kucing](dataset%20intent%20bilik%20kucing.csv) berisi 10.000 teks dengan dua kolom.

- `text` memuat teks pertanyaan pengguna.
- `intent` memuat label kategori pertanyaan.

| Kategori | Jumlah data |
| --- | ---: |
| Aturan Kafe | 2.500 |
| Event | 2.500 |
| FAQ & Umum | 2.500 |
| Panduan Adopsi | 2.500 |
| **Total** | **10.000** |

## Penggunaan data

Dataset digunakan untuk melatih dan menguji model Logistic Regression dengan preprocessing TF-IDF berbasis kata dan karakter. Hasil klasifikasi intent menentukan kategori pencarian awal dokumen pada sistem RAG. Data dibagi menjadi 8.000 data latih dan 2.000 data uji.

Pembagian data, preprocessing, pelatihan, dan evaluasi tersedia pada [notebook klasifikasi intent](../notebooks/Klasifikasi%20Intent.ipynb).

Data pertanyaan merupakan hasil penyusunan sintetis, sehingga evaluasi pada dataset ini belum menggambarkan performa model pada seluruh variasi percakapan pengunjung nyata.
