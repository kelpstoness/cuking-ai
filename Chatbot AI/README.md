---
title: Chatbot Rekom Bilik Kucing
sdk: docker
app_port: 8000
---

# Chatbot Rekom Bilik Kucing

FastAPI membaca dokumen dari Express dan menyimpan teks beserta embedding 768 dimensi di Supabase PostgreSQL dengan pgvector. OpenAI memakai `text-embedding-3-small` untuk embedding serta `gpt-5.4-mini` untuk mengecek cakupan dan menyusun jawaban. Gemini menjadi cadangan untuk penyusunan jawaban. `POST /events` menerapkan perubahan dokumen ke indeks yang dipakai `POST /chat`, dan penyelarasan penuh berjalan berkala tanpa menunggu restart.

## Setup Supabase

Gunakan langkah berikut untuk project Supabase baru.

1. Aktifkan Data API untuk project Supabase chatbot.
2. Jalankan [supabase/schema.sql](supabase/schema.sql) di SQL Editor. Skrip membuat tabel `chatbot_documents` dan fungsi pencarian `match_chatbot_documents`.
3. Siapkan Project URL dan secret API key dari project yang sama. Key dipakai di server FastAPI.

## Environment

Salin [`.env.example`](.env.example) ke `.env` untuk menjalankan chatbot di lokal atau VPS. Untuk Docker Space, buka **Settings**, lalu **Variables and secrets**. Simpan nilai secret di environment tempat chatbot berjalan.

| Jenis | Nama | Nilai |
|---|---|---|
| Variable | `SUPABASE_URL` | URL dasar project Supabase. |
| Secret | `SUPABASE_SECRET_KEY` | Secret API key milik project Supabase. |
| Variable | `CHATBOT_KNOWLEDGE_SOURCE` | `backend` untuk memakai dokumen Express. |
| Variable | `CHATBOT_BACKEND_URL` | URL dasar Express yang bisa dijangkau oleh FastAPI. |
| Variable | `CHATBOT_RECONCILE_ON_STARTUP` | `true` untuk penyelarasan penuh, `false` untuk menggunakan indeks Supabase yang sudah ada. Default `true`. |
| Variable opsional | `CHATBOT_SYNC_INTERVAL_SECONDS` | Jeda penyelarasan berkala dalam detik. Default `60`, nilai `0` mematikan. Sinkronisasi berkala hanya aktif saat `CHATBOT_KNOWLEDGE_SOURCE=backend`. |
| Secret | `OPENAI_API_KEY` | API key OpenAI untuk penyedia utama jawaban dan embedding. |
| Variable opsional | `OPENAI_BASE_URL`, `OPENAI_MODEL`, `OPENAI_EMBEDDING_MODEL` | Endpoint, model jawaban, dan model embedding OpenAI. Default `https://api.openai.com/v1`, `gpt-5.4-mini`, dan `text-embedding-3-small`. |
| Secret | `GEMINI_API_KEY` | API key Gemini untuk cadangan jawaban. |
| Variable opsional | `GEMINI_MODEL`, `GEMINI_FALLBACK_MODELS` | Model cadangan Gemini dan daftar model cadangan dipisah koma. |
| Secret | `CHATBOT_BACKEND_TOKEN` | Nilai `RAG_WEBHOOK_SECRET` milik Express. |
| Secret | `CHATBOT_INBOUND_TOKEN` | Token Bearer yang sama dengan `CHATBOT_INBOUND_TOKEN` di Express. |
| Variable opsional | `OPENAI_REQUEST_TIMEOUT` | Batas waktu satu panggilan API AI dalam detik. Default 12. |
| Variable opsional | `CHATBOT_CHAT_TIMEOUT` | Batas waktu total satu jawaban chat dalam detik. Default 30. |

Isi indeks pertama kali dengan `CHATBOT_RECONCILE_ON_STARTUP=true`. Setelah tabel terisi, `false` melewati GET feed lengkap ketika aplikasi restart, tetapi sinkronisasi berkala tetap jalan selama `CHATBOT_SYNC_INTERVAL_SECONDS` lebih dari nol. `/events` tetap aktif. Kalau ada perubahan yang terlewat saat webhook gagal, sinkronisasi berkala atau restart berikutnya menyelaraskan indeks.

Satu putaran penyelarasan membaca feed Express (termasuk `faqs` dan `cats`), membaca indeks Supabase sekali, lalu membuat ulang satu dokumen ringkasan kucing dari dokumen `cats` di feed. Embedding hanya dibuat untuk dokumen yang berubah. Feed kosong tidak menghapus indeks. Promo yang `end_date`-nya sudah lewat tidak dimasukkan. `/health` mengembalikan `status` dan `last_sync_at`. Detail ada di [kontrak API](kontrak-api-chatbot.md).

## Urutan penyedia AI

1. OpenAI dipakai untuk cek cakupan, jawaban, dan embedding `text-embedding-3-small` 768 dimensi.
2. Kalau OpenAI gagal saat menyusun jawaban, Gemini dipakai sebagai penyedia cadangan.
3. Embedding memakai satu profil OpenAI di tabel `chatbot_documents`. Jalankan `CHATBOT_RECONCILE_ON_STARTUP=true` saat pindah dari profil Gemini agar baris profil OpenAI terisi.
4. Panggilan Gemini yang gagal dengan `429`, `5xx`, atau timeout dicoba ulang sampai tiga kali dengan jeda singkat dan model cadangan `GEMINI_FALLBACK_MODELS`.

## Migrasi embedding ke OpenAI

1. Isi `OPENAI_API_KEY` dan set `CHATBOT_RECONCILE_ON_STARTUP=true`.
2. Saat startup, chatbot mengambil feed Express dan mengisi profil embedding OpenAI di tabel `chatbot_documents`. Baris profil Gemini lama tetap tersimpan.
3. Bandingkan jumlah dokumen aktif dari Express dengan jumlah baris profil OpenAI sebelum menonaktifkan sinkronisasi startup.

## Pengisian embedding dari lokal

1. Isi `.env` di folder `Chatbot AI` dengan konfigurasi Express, Supabase, dan `OPENAI_API_KEY`. Set `CHATBOT_KNOWLEDGE_SOURCE=backend` dan `CHATBOT_RECONCILE_ON_STARTUP=true`.
2. Jalankan perintah ini dari folder `Chatbot AI` dengan Python 3.12. Kalau `.venv` sudah ada, mulai dari aktivasi.

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   python -m uvicorn app:app --host 127.0.0.1 --port 8017
   ```

3. Saat startup, chatbot mengambil feed Express dan mengisi embedding OpenAI di tabel `chatbot_documents`. Migrasi dari Gemini memakai tabel dan skema `vector(768)` yang sama. Profil Gemini tetap tersimpan untuk rollback.
4. Di SQL Editor Supabase, cocokkan jumlah baris profil OpenAI dengan jumlah dokumen aktif dari Express. Profil `f15166181013` dipakai untuk `text-embedding-3-small` dengan 768 dimensi.

```sql
select count(*) as jumlah_dokumen
from public.chatbot_documents
where knowledge_source = 'backend'
  and embedding_profile = 'f15166181013';
```

5. Buka [Swagger lokal](http://127.0.0.1:8017/docs). Klik **Authorize**, masukkan nilai `CHATBOT_INBOUND_TOKEN`, lalu coba `POST /chat`. Contoh uji adalah “Berapa harga Catpuccino Latte?”. Cek bahwa statusnya `answered` dan `sources` merujuk ke dokumen menu yang sesuai.

Pada uji migrasi, profil OpenAI terisi 11 dokumen dan `/chat` berhasil menjawab pertanyaan harga Catpuccino Latte. Saat mengulang verifikasi, gunakan jumlah dokumen aktif dari Express saat itu.

Untuk rollback ke Gemini, gunakan versi kode dan konfigurasi Gemini sebelumnya, lalu jalankan sinkronisasi penuh agar profil lama menangkap perubahan yang terjadi selama versi OpenAI aktif.

## Deploy

**Hugging Face Spaces.** Buat Docker Space dan letakkan `README.md` dan `Dockerfile` di root repositori Space. Docker menjalankan Uvicorn pada port `8000`, sesuai `app_port` di atas.

**VPS.** Jika indeks OpenAI sudah diverifikasi dari lokal, pakai proyek Supabase dan konfigurasi embedding yang sama di VPS. Isi `OPENAI_API_KEY` di `.env` VPS dan set `CHATBOT_RECONCILE_ON_STARTUP=false`. Endpoint `/events` tetap menyinkronkan perubahan dokumen. Dari folder `Chatbot AI`, jalankan `docker compose up -d --build`. Compose meneruskan `127.0.0.1:8014` di host ke port `8000` di container. Untuk Express yang jalan di server lain, arahkan URL publik FastAPI ke port tersebut melalui reverse proxy.

Di kedua target, `/data/vectordb` menyimpan snapshot JSON yang diekspor dari Supabase. Volume `/data` di Compose mempertahankan snapshot di VPS. Dokumen dan embedding tetap berada di Supabase saat container restart.

## Model intent dan batas waktu

Build Docker menyertakan [`intent_model/bilik_intent_pipeline.joblib`](intent_model/bilik_intent_pipeline.joblib), yang dimuat oleh `intent.py`. Setelah cek cakupan, model intent memilih filter awal. Kalau filter tidak tersedia, pencarian mencakup semua kategori. Kalau pencarian terfilter kosong atau model menjawab `no_context`, chatbot mencoba satu kali lagi di semua kategori dengan embedding pertanyaan yang sama.

SDK OpenAI dapat mencoba ulang kegagalan sementara hingga dua kali. Gemini memakai retry sendiri sampai tiga kali untuk `429`, `5xx`, dan timeout. Batas waktu per panggilan diatur `OPENAI_REQUEST_TIMEOUT`, sedangkan batas total satu jawaban diatur `CHATBOT_CHAT_TIMEOUT`.

## Verifikasi

Jalankan `python -m unittest -v` untuk tes lokal menggunakan respons Express dan Supabase tiruan.

Setelah deploy, cek `/health` (harus ada `last_sync_at` setelah sinkronisasi pertama), lalu uji `/chat` dengan pertanyaan yang punya dokumen di Supabase. Set `RAG_WEBHOOK_URL` di Express ke URL lengkap FastAPI yang berakhir dengan `/events`. Ubah satu dokumen uji melalui Express, lalu cocokkan hasil `/events`, baris Supabase, dan jawaban `/chat`. Detail payload dan status ada di [kontrak API](kontrak-api-chatbot.md).
