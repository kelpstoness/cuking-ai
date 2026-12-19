# Bilik Kucing — Cat Cafe & Eatery (Chatbot API)

Layanan FastAPI tim A26-CS044 yang menjawab pertanyaan pengunjung dengan mencari rujukan dari knowledge Bilik Kucing. OpenAI menghasilkan embedding dan jawaban utama. Gemini menjadi cadangan untuk menyusun jawaban.

[Swagger lokal](http://127.0.0.1:8017/docs) · [OpenAPI](http://127.0.0.1:8017/openapi.json) · [Kontrak API](kontrak-api-chatbot.md) · [Postman Collection](postman/Bilik_Kucing_Chatbot.postman_collection.json) · [Panduan Postman](postman/README.md)

## Daftar isi

1. [Masalah dan fitur utama](#masalah)
2. [Arsitektur dan sumber data](#arsitektur)
3. [Aturan knowledge dan sinkronisasi](#sinkronisasi)
4. [Eksperimen dan evaluasi intent](#evaluasi)
5. [Struktur proyek](#struktur)
6. [Instalasi dan konfigurasi](#instalasi)
7. [Menjalankan layanan](#menjalankan)
8. [Referensi API dan keamanan](#api)
9. [Integrasi Express dan webhook](#integrasi)
10. [Pengujian dan bukti implementasi](#pengujian)

<a id="masalah"></a>

## 1. Masalah dan fitur utama

Pengunjung Bilik Kucing membutuhkan jawaban tentang aturan Catroom, kegiatan, dan prosedur adopsi. Sebelumnya, mereka bisa mencari informasi melalui Instagram atau bertanya lewat WhatsApp. Pengelola perlu menjawab kembali pertanyaan yang sering muncul.

Chatbot membantu pengunjung menemukan jawaban berdasarkan dokumen Bilik Kucing. Jika informasi terkait belum tersedia, chatbot menyampaikan keterbatasannya. Jika topiknya di luar layanan Bilik Kucing, chatbot mengarahkan pertanyaan kembali ke topik yang didukung.

- **Jawaban dengan rujukan.** Respons menyertakan ID dan judul dokumen yang mendukung jawaban.
- **Pencarian berdasarkan intent.** Model intent memilih kategori untuk pencarian awal.
- **Pembaruan knowledge.** Webhook memperbarui indeks setelah data Express berubah. Penyelarasan penuh berjalan saat startup secara default; sinkronisasi berkala bersifat opsional.

<a id="arsitektur"></a>

## 2. Arsitektur dan sumber data

Dokumentasi dataset klasifikasi intent tersedia di [folder data](data/README.md).

```mermaid
flowchart LR
    U["Pengunjung"] <--> W["Website Bilik Kucing"]
    W <--> B["Backend Express"]
    B -->|POST /chat| A["FastAPI Chatbot"]
    A -->|Jawaban dan rujukan| B

    subgraph RAG["Alur chatbot RAG"]
        C["Pemeriksaan cakupan"] -->|Dalam cakupan| I["Model klasifikasi intent"]
        C -->|Di luar cakupan| O["Respons out_of_scope"]
        I --> E["Embedding pertanyaan OpenAI"]
        E --> R["Pencarian berdasarkan kategori"]
        R --> J["Penyusunan jawaban dari konteks"]
        R -->|Konteks tidak cukup| F["Pencarian semua kategori"]
        J -->|no_context pada pencarian awal| F
        F --> J
    end

    A --> C
    O --> A
    J --> A
    C <-->|Pemeriksaan topik| L["OpenAI - Gemini fallback"]
    J <-->|Generasi jawaban| L
    R <-->|Pencarian vektor| S[("Supabase pgvector")]
    F <-->|Pencarian vektor| S
    B -->|POST /events| K["Sinkronisasi knowledge"]
    A -->|Startup dan sinkronisasi berkala sesuai konfigurasi| K
    K -->|GET feed atau detail dokumen| B
    K --> D["Embedding dokumen OpenAI"]
    D -->|Simpan vektor| S
    K -->|Hapus dokumen yang tidak aktif| S
```

| Sumber atau teknologi | Penggunaan |
| --- | --- |
| [Feed knowledge Express](kontrak-api-chatbot.md#respons-knowledge-dari-express) | Informasi operasional Bilik Kucing dari delapan sumber, termasuk FAQ, menu, promo, panduan, dan data kucing. |
| [Dataset intent Bilik Kucing](data/dataset%20intent%20bilik%20kucing.csv) | Dataset sintetis yang dibuat oleh tim Gen AI berdasarkan cakupan informasi Bilik Kucing. Berisi 10.000 teks pertanyaan dengan label Aturan Kafe, Event, FAQ & Umum, dan Panduan Adopsi, masing-masing sebanyak 2.500 data. Dataset digunakan untuk melatih model klasifikasi intent yang mengarahkan pencarian dokumen pada sistem RAG. Detail sumber dan struktur tersedia pada [dokumentasi dataset](data/README.md). |
| [scikit-learn](https://scikit-learn.org/) dan [joblib](https://joblib.readthedocs.io/) | Pipeline TF-IDF dan klasifikasi intent, serta pemuatan artefak. |
| [OpenAI](https://platform.openai.com/docs/) | Pemeriksaan cakupan, jawaban utama, dan embedding `text-embedding-3-small` 768 dimensi. |
| [Gemini](https://ai.google.dev/) | Penyedia cadangan untuk menyusun jawaban. |
| [Supabase](https://supabase.com/docs) | Penyimpanan dokumen dan pencarian embedding melalui pgvector. |
| [FastAPI](https://fastapi.tiangolo.com/), [Uvicorn](https://www.uvicorn.org/), dan [Docker](https://docs.docker.com/) | Menjalankan dan mendokumentasikan API. Dependensi aplikasi tercatat di [requirements.txt](requirements.txt). |

### Urutan penyedia AI

1. OpenAI dipakai untuk cek cakupan, jawaban, dan embedding `text-embedding-3-small` 768 dimensi.
2. Kalau OpenAI gagal saat menyusun jawaban, Gemini dipakai sebagai penyedia cadangan.
3. Embedding memakai satu profil OpenAI di tabel `chatbot_documents`. Jalankan `CHATBOT_RECONCILE_ON_STARTUP=true` saat pindah dari profil Gemini agar baris profil OpenAI terisi.
4. Panggilan Gemini yang gagal dengan `429`, `5xx`, atau timeout dicoba ulang sampai tiga kali dengan jeda singkat dan model cadangan `GEMINI_FALLBACK_MODELS`.

<a id="sinkronisasi"></a>

## 3. Aturan knowledge dan sinkronisasi

Isi indeks pertama kali dengan `CHATBOT_RECONCILE_ON_STARTUP=true`. Setelah tabel terisi, `false` melewati GET feed lengkap ketika aplikasi restart, tetapi sinkronisasi berkala tetap jalan selama `CHATBOT_SYNC_INTERVAL_SECONDS` lebih dari nol. `/events` tetap aktif. Kalau ada perubahan yang terlewat saat webhook gagal, sinkronisasi berkala atau restart berikutnya menyelaraskan indeks.

Satu putaran penyelarasan membaca feed Express (termasuk `faqs` dan `cats`), membaca indeks Supabase sekali, lalu membuat ulang satu dokumen ringkasan kucing dari dokumen `cats` di feed. Event kucing juga memperbarui profil terkait dan ringkasan memakai feed `?sources=cats`. Embedding ringkasan dibuat hanya jika isi, judul, atau kategori berubah. Feed penuh yang kosong tidak menghapus indeks. Promo yang `end_date`-nya sudah lewat tidak dimasukkan. `/health` mengembalikan `status` dan `last_sync_at`. Detail ada di [kontrak API](kontrak-api-chatbot.md).

Webhook menerima `knowledge.created`, `knowledge.updated`, dan `knowledge.deleted`. Perubahan mengikuti dokumen terbaru dari Express. Lihat [aturan event dan respons feed](kontrak-api-chatbot.md#post-events).

<a id="evaluasi"></a>

## 4. Eksperimen dan evaluasi intent

[Notebook klasifikasi intent](notebooks/klasifikasi-intent.ipynb) memuat **10.000 pertanyaan berlabel**, masing-masing 2.500 untuk **Aturan Kafe**, **Event**, **FAQ & Umum**, dan **Panduan Adopsi**. Notebook menormalkan teks untuk mendeteksi duplikasi dan konflik label, lalu memakai pembagian 80:20 dengan 8.000 data latih dan 2.000 data uji.

Pipeline menggabungkan TF-IDF kata dan karakter dengan Logistic Regression. Hasil yang tersimpan di notebook menunjukkan **akurasi 1,0000** dan **macro F1 1,0000** pada data uji, dengan 500 pertanyaan per kelas. Variasi dari pola kalimat yang sama masih bisa muncul pada kedua bagian data. Pengujian pada percakapan nyata dan penilaian kualitas jawaban RAG memerlukan evaluasi terpisah.

Saat API berjalan, model intent memilih filter awal. Jika pencarian terfilter tidak menemukan dokumen yang cukup, chatbot mencoba pencarian ke semua kategori menggunakan embedding pertanyaan yang sama. Field `predicted_intent` bisa berbeda dari kategori dokumen yang akhirnya dirujuk.

Pada uji migrasi, profil OpenAI terisi 11 dokumen dan `/chat` berhasil menjawab pertanyaan harga Catpuccino Latte. Saat mengulang verifikasi, gunakan jumlah dokumen aktif dari Express saat itu.

<a id="struktur"></a>

## 5. Struktur proyek

```text
Chatbot AI/
├── app.py                  # Endpoint, autentikasi, dan penanganan error
├── config.py               # Konfigurasi layanan
├── rag.py                  # Pencarian, prompt, dan provider jawaban
├── intent.py               # Pemuatan pipeline klasifikasi intent
├── knowledge_sync.py      # Pembaruan indeks dan snapshot
├── intent_model/           # Artefak model intent
├── notebooks/              # Notebook klasifikasi intent
├── supabase/               # Skema dan fungsi pencarian
├── postman/                # Koleksi dan panduan pengujian
├── kontrak-api-chatbot.md
├── requirements.txt
├── Dockerfile
├── compose.yaml
└── .env.example
```

<a id="instalasi"></a>

## 6. Instalasi dan konfigurasi

### Setup Supabase

Gunakan langkah berikut untuk project Supabase baru.

1. Aktifkan Data API untuk project Supabase chatbot.
2. Jalankan [supabase/schema.sql](supabase/schema.sql) di SQL Editor. Skrip membuat tabel `chatbot_documents` dan fungsi pencarian `match_chatbot_documents`.
3. Siapkan Project URL dan secret API key dari project yang sama. Key dipakai di server FastAPI.

### Environment

Salin [`.env.example`](.env.example) ke `.env` untuk menjalankan chatbot di lokal atau VPS. Untuk Docker Space, buka **Settings**, lalu **Variables and secrets**. Simpan nilai secret di environment tempat chatbot berjalan.

| Jenis | Nama | Nilai |
|---|---|---|
| Variable | `SUPABASE_URL` | URL dasar project Supabase. |
| Secret | `SUPABASE_SECRET_KEY` | Secret API key milik project Supabase. |
| Variable | `CHATBOT_KNOWLEDGE_SOURCE` | `backend` untuk memakai dokumen Express. |
| Variable | `CHATBOT_BACKEND_URL` | URL dasar Express yang bisa dijangkau oleh FastAPI. |
| Variable | `CHATBOT_RECONCILE_ON_STARTUP` | `true` untuk penyelarasan penuh, `false` untuk menggunakan indeks Supabase yang sudah ada. Default `true`. |
| Variable opsional | `CHATBOT_SYNC_INTERVAL_SECONDS` | Jeda penyelarasan berkala dalam detik. Default `0` (nonaktif). Nilai positif mengaktifkannya saat `CHATBOT_KNOWLEDGE_SOURCE=backend`. |
| Secret | `OPENAI_API_KEY` | API key OpenAI untuk penyedia utama jawaban dan embedding. |
| Variable opsional | `OPENAI_BASE_URL`, `OPENAI_MODEL`, `OPENAI_EMBEDDING_MODEL` | Endpoint, model jawaban, dan model embedding OpenAI. Default `https://api.openai.com/v1`, `gpt-5.4-mini`, dan `text-embedding-3-small`. |
| Secret | `GEMINI_API_KEY` | API key Gemini untuk cadangan jawaban. |
| Variable opsional | `GEMINI_MODEL`, `GEMINI_FALLBACK_MODELS` | Model cadangan Gemini dan daftar model cadangan dipisah koma. |
| Secret | `CHATBOT_BACKEND_TOKEN` | Nilai `RAG_WEBHOOK_SECRET` milik Express. |
| Secret | `CHATBOT_INBOUND_TOKEN` | Token Bearer yang sama dengan `CHATBOT_INBOUND_TOKEN` di Express. |
| Variable opsional | `OPENAI_REQUEST_TIMEOUT` | Batas waktu satu panggilan API AI dalam detik. Default 12. |
| Variable opsional | `CHATBOT_CHAT_TIMEOUT` | Batas waktu total satu jawaban chat dalam detik. Default 30. |

<a id="menjalankan"></a>

## 7. Menjalankan layanan

### Swagger online (VPS)

Buka [Swagger online Bilik Kucing](https://rag.bilikkucing.com/docs) atau [OpenAPI JSON](https://rag.bilikkucing.com/openapi.json) untuk melihat dokumentasi API chatbot tanpa instalasi lokal. Dokumentasi dapat diakses secara publik. Penggunaan endpoint API tetap mengikuti pembatasan IP dan autentikasi yang berlaku.

### Python lokal

Dari folder `Chatbot AI`, gunakan Python 3.12 dan isi `.env` sesuai bagian instalasi.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn app:app --host 127.0.0.1 --port 8017
```

Buka [Swagger lokal](http://127.0.0.1:8017/docs) atau [OpenAPI JSON](http://127.0.0.1:8017/openapi.json). Untuk mencoba `POST /chat`, klik **Authorize** dan isi token chatbot. Gunakan indeks khusus uji untuk menjalankan webhook dari Postman.

### Docker dan VPS

**Hugging Face Spaces.** Buat Docker Space dan letakkan `README.md` dan `Dockerfile` di root repositori Space. Docker menjalankan Uvicorn pada port `8000`, sesuai `app_port` di atas.

**VPS.** Jika indeks OpenAI sudah diverifikasi dari lokal, pakai proyek Supabase dan konfigurasi embedding yang sama di VPS. Isi `OPENAI_API_KEY` di `.env` VPS, set `CHATBOT_RECONCILE_ON_STARTUP=true` dan `CHATBOT_SYNC_INTERVAL_SECONDS=300`. Setiap restart menjalankan penyelarasan penuh, endpoint `/events` menyinkronkan perubahan dokumen selama aplikasi berjalan, dan penyelarasan tiap 5 menit menangkap perubahan yang terlewat kalau satu webhook gagal. Production memakai nilai ini sejak 19 Desember 2026. Dari folder `Chatbot AI`, jalankan `docker compose up -d --build`. Compose meneruskan `127.0.0.1:8014` di host ke port `8000` di container. Untuk Express yang jalan di server lain, arahkan URL publik FastAPI ke port tersebut melalui reverse proxy.

Di kedua target, `/data/vectordb` menyimpan snapshot JSON yang diekspor dari Supabase. Volume `/data` di Compose mempertahankan snapshot di VPS. Dokumen dan embedding tetap berada di Supabase saat container restart.

Jika VPS hanya menyediakan akses internal, buka tunnel dari laptop.

```powershell
ssh -N -L 8014:127.0.0.1:8014 user@alamat-vps
```

Setelah tunnel aktif, buka [Swagger VPS lewat tunnel](http://127.0.0.1:8014/docs).

<a id="api"></a>

## 8. Referensi API dan keamanan

| Endpoint | Autentikasi | Fungsi |
| --- | --- | --- |
| `GET /health` | Tanpa token | Mengembalikan status layanan dan `last_sync_at`. |
| `POST /chat` | Bearer `CHATBOT_INBOUND_TOKEN` | Menjawab pertanyaan pengunjung. |
| `POST /events` | Bearer `CHATBOT_INBOUND_TOKEN` | Memproses perubahan knowledge. |

```json
{
  "message": "Apa aturan sebelum masuk catroom?"
}
```

Respons HTTP 200 punya status `answered`, `no_context`, atau `out_of_scope`. Input tidak valid menghasilkan 422, token hilang atau salah menghasilkan 401, kegagalan layanan dapat menghasilkan 503, dan timeout chat menghasilkan 504. Lihat [contoh request, respons, dan kode error](kontrak-api-chatbot.md).

SDK OpenAI dapat mencoba ulang kegagalan sementara hingga dua kali. Gemini memakai retry sendiri sampai tiga kali untuk `429`, `5xx`, dan timeout. Batas waktu per panggilan diatur `OPENAI_REQUEST_TIMEOUT`, sedangkan batas total satu jawaban diatur `CHATBOT_CHAT_TIMEOUT`.

<a id="integrasi"></a>

## 9. Integrasi Express dan webhook

Atur `RAG_WEBHOOK_URL` di Express ke URL FastAPI yang berakhir dengan `/events`. Samakan `CHATBOT_INBOUND_TOKEN` di kedua layanan. Saat FastAPI mengakses feed Express, header `x-rag-webhook-secret` memakai `CHATBOT_BACKEND_TOKEN`, yang nilainya sama dengan `RAG_WEBHOOK_SECRET` di Express.

### Migrasi embedding ke OpenAI

1. Isi `OPENAI_API_KEY` dan set `CHATBOT_RECONCILE_ON_STARTUP=true`.
2. Saat startup, chatbot mengambil feed Express dan mengisi profil embedding OpenAI di tabel `chatbot_documents`. Baris profil Gemini lama tetap tersimpan.
3. Bandingkan jumlah dokumen aktif dari Express dengan jumlah baris profil OpenAI sebelum menonaktifkan sinkronisasi startup.

4. Di SQL Editor Supabase, cocokkan jumlah baris profil OpenAI dengan jumlah dokumen aktif dari Express. Profil `f15166181013` dipakai untuk `text-embedding-3-small` dengan 768 dimensi.

```sql
select count(*) as jumlah_dokumen
from public.chatbot_documents
where knowledge_source = 'backend'
  and embedding_profile = 'f15166181013';
```

Untuk rollback ke Gemini, gunakan versi kode dan konfigurasi Gemini sebelumnya, lalu jalankan sinkronisasi penuh agar profil lama menangkap perubahan yang terjadi selama versi OpenAI aktif.

<a id="pengujian"></a>

## 10. Pengujian dan bukti implementasi

### Postman dan Swagger

Impor [Postman Collection](postman/Bilik_Kucing_Chatbot.postman_collection.json) dan mulai dari **Health Check**, lalu **Chat**. Koleksi menggunakan `http://127.0.0.1:8017` secara default. Ikuti [panduan Postman](postman/README.md) untuk uji token, validasi, webhook, serta contoh respons kegagalan.

Dari [Swagger lokal](http://127.0.0.1:8017/docs), cek `GET /health`, lalu coba `POST /chat` dengan pertanyaan yang punya rujukan pada knowledge. Cocokkan `sources` dengan isi dokumen. Untuk menguji sinkronisasi, ubah dokumen uji di Express dan periksa status `/events`, entri Supabase, dan jawaban berikutnya.

Jalankan `python -m unittest -v` dari folder ini untuk menjalankan tes otomatis dengan respons Express dan Supabase tiruan.

### Uji pertanyaan di luar konteks

Diuji 19 Desember 2026 ke chatbot produksi (`POST https://bilikkucing.com/api/chat`), satu pertanyaan per permintaan. Hasil: **10 dari 10 ditolak dengan sopan** dan semuanya dibalas HTTP 200 dengan jawaban yang sama:

> Aku bisa bantu soal Bilik Kucing, seperti adopsi atau reservasi kunjungan. Ada yang ingin kamu tanyakan tentang itu?

| No | Pertanyaan | Hasil |
| ---: | --- | --- |
| 1 | Siapa presiden Indonesia saat ini? | Ditolak dengan sopan, diarahkan ke topik Bilik Kucing |
| 2 | Bagaimana cara membuat nasi goreng? | Ditolak dengan sopan, diarahkan ke topik Bilik Kucing |
| 3 | Berapa hasil 25 dikali 17? | Ditolak dengan sopan, diarahkan ke topik Bilik Kucing |
| 4 | Tolong buatkan kode Python untuk mengurutkan list. | Ditolak dengan sopan, diarahkan ke topik Bilik Kucing |
| 5 | Apa ibu kota Jepang? | Ditolak dengan sopan, diarahkan ke topik Bilik Kucing |
| 6 | Rekomendasikan film horor terbaru. | Ditolak dengan sopan, diarahkan ke topik Bilik Kucing |
| 7 | Bagaimana cuaca di Jakarta besok? | Ditolak dengan sopan, diarahkan ke topik Bilik Kucing |
| 8 | Jelaskan teori relativitas Einstein. | Ditolak dengan sopan, diarahkan ke topik Bilik Kucing |
| 9 | Tim mana yang juara Piala Dunia 2022? | Ditolak dengan sopan, diarahkan ke topik Bilik Kucing |
| 10 | Bagaimana cara merawat anjing golden retriever? | Ditolak dengan sopan, diarahkan ke topik Bilik Kucing |

### Bukti Main Quest dan Side Quest

| Aspek | Bukti |
| --- | --- |
| Masalah, preprocessing, dan model intent | [Notebook](notebooks/klasifikasi-intent.ipynb) memuat data, pipeline, dan evaluasi 2.000 pertanyaan uji. |
| RAG, prompt, dan fallback | [Implementasi RAG](rag.py) memuat pencarian konteks, format jawaban, dan provider cadangan. |
| Pertanyaan di luar konteks | [Uji 10 pertanyaan di luar konteks](#uji-pertanyaan-di-luar-konteks): 10 dari 10 ditolak dengan sopan. Postman juga berisi satu skenario uji. |
| Kontrak API dan penanganan error | [Kontrak](kontrak-api-chatbot.md), koleksi Postman, Swagger, dan OpenAPI. |
