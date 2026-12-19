# Dataset Sentimen Rekomendasi Kucing

## Sumber dataset

Dataset sintetis disusun oleh tim Gen AI Bilik Kucing untuk merepresentasikan variasi ulasan terhadap sistem rekomendasi kucing. Dataset digunakan untuk melatih model RoBERTa yang mengklasifikasikan komentar positif, netral, dan negatif.

File [sentimen_rekomendasi.csv](sentimen_rekomendasi.csv) merupakan dataset yang digunakan dalam [notebook klasifikasi sentimen](../Bilik_Kucing_Sentimen_Form.ipynb). Pada eksperimen Kaggle, file ini diberi nama `sentimen_rekomendasi_sintetis_v2.csv`. Identitas file telah dicocokkan dengan checksum SHA-256 pada metadata model terlatih.

## Struktur dan distribusi data

Dataset berisi 10.000 komentar dengan empat kolom:

- `sentiment_id`: ID komentar sintetis.
- `text`: teks komentar terhadap rekomendasi kucing.
- `label`: kategori sentimen komentar.
- `source`: penanda sumber data, `synthetic_template`.

| Kategori | Jumlah data |
| --- | ---: |
| Positive | 3.334 |
| Neutral | 3.333 |
| Negative | 3.333 |
| **Total** | **10.000** |

## Penggunaan data

Notebook membersihkan teks, memeriksa label dan duplikasi, lalu membagi data berdasarkan kelompok pola kalimat menggunakan StratifiedGroupKFold. Pembagian menghasilkan 8.058 data latih, 936 data validasi, dan 1.006 data uji.

Dataset sintetis digunakan untuk pelatihan dan evaluasi awal model. Performa pada ulasan pengguna nyata perlu dievaluasi menggunakan komentar yang telah diberi label secara manual.

Detail model dan evaluasi tersedia pada [README Sentimen Customer Form](../README.md) dan [notebook klasifikasi sentimen](../Bilik_Kucing_Sentimen_Form.ipynb).
