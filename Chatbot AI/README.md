---
title: Chatbot Rekom Bilik Kucing
sdk: docker
app_port: 8000
---

# Chatbot Rekom Bilik Kucing

FastAPI membaca dokumen dari Express dan menyimpan teks beserta embedding 768 dimensi di Supabase PostgreSQL dengan pgvector. DeepSeek menjadi penyedia utama untuk cek cakupan dan jawaban, dengan Gemini sebagai cadangan. Embedding tetap memakai Gemini agar profil indeks yang sudah ada tidak berubah. `POST /events` menerapkan perubahan dokumen ke indeks yang dipakai `POST /chat`.

## Setup Supabase

1. Aktifkan Data API untuk project Supabase chatbot.
2. Jalankan [supabase/schema.sql](supabase/schema.sql) di SQL Editor. Skrip membuat tabel `chatbot_documents` dan fungsi pencarian `match_chatbot_documents`.
3. Siapkan Project URL dan secret API key dari project yang sama. Key dipakai di server FastAPI.

## Environment

Salin [`.env.example`](.env.example) ke `.env` untuk deploy di VPS. Untuk Docker Space, masukkan nilai berikut di **Settings → Variables and secrets**.

| Jenis | Nama | Nilai |
|---|---|---|
| Variable | `SUPABASE_URL` | URL dasar project Supabase. |
| Secret | `SUPABASE_SECRET_KEY` | Secret API key milik project Supabase. |
| Variable | `CHATBOT_KNOWLEDGE_SOURCE` | `backend` untuk memakai dokumen Express. |
| Variable | `CHATBOT_BACKEND_URL` | URL dasar Express yang bisa dijangkau oleh FastAPI. |
| Variable | `CHATBOT_RECONCILE_ON_STARTUP` | `true` untuk penyelarasan penuh, `false` untuk menggunakan indeks Supabase yang sudah ada. Default `true`. |
| Secret | `DEEPSEEK_API_KEY` | API key DeepSeek untuk penyedia utama jawaban. |
| Variable opsional | `DEEPSEEK_BASE_URL`, `DEEPSEEK_MODEL` | Endpoint dan model DeepSeek. Default `https://api.deepseek.com` dan `deepseek-flash`. |
| Secret | `OPENAI_API_KEY` | API key OpenAI. Dipakai kalau DeepSeek belum diisi atau gagal sebelum turun ke Gemini. |
| Variable opsional | `OPENAI_BASE_URL`, `OPENAI_MODEL` | Endpoint dan model OpenAI. Default `https://api.openai.com/v1` dan `gpt-5.4-mini`. |
| Secret | `GEMINI_API_KEY` | API key Gemini untuk embedding dan cadangan jawaban. |
| Secret | `CHATBOT_BACKEND_TOKEN` | Nilai `RAG_WEBHOOK_SECRET` milik Express. |
| Secret | `CHATBOT_INBOUND_TOKEN` | Token Bearer yang sama dengan `CHATBOT_INBOUND_TOKEN` di Express. |
| Variable opsional | `GEMINI_MODEL`, `GEMINI_EMBEDDING_MODEL` | Model generasi cadangan dan embedding. Pakai profil embedding yang sama untuk memakai kembali indeks yang sudah diisi. |
| Variable opsional | `GEMINI_FALLBACK_MODELS` | Daftar model cadangan Gemini dipisah koma. |
| Variable opsional | `GEMINI_REQUEST_TIMEOUT` | Batas waktu satu panggilan API AI dalam detik. Default 12. |
| Variable opsional | `CHATBOT_CHAT_TIMEOUT` | Batas waktu total satu jawaban chat dalam detik. Default 30. |

Isi indeks pertama kali dengan `CHATBOT_RECONCILE_ON_STARTUP=true`. Setelah tabel terisi, `false` melewati GET feed lengkap ketika aplikasi restart. `/events` tetap aktif. Kalau ada perubahan yang terlewat saat webhook gagal, aktifkan lagi sinkronisasi penuh untuk menyelaraskan indeks.

## Urutan penyedia AI

1. DeepSeek dipakai lebih dulu untuk cek cakupan dan jawaban lewat Responses API yang kompatibel dengan OpenAI.
2. Kalau `DEEPSEEK_API_KEY` belum diisi atau DeepSeek gagal, OpenAI dipakai sebagai penyedia kedua.
3. Kalau keduanya belum tersedia atau gagal, chatbot memakai Gemini.
4. Gemini juga dipakai untuk semua embedding. DeepSeek dan OpenAI tidak dipakai untuk embedding di konfigurasi ini, jadi profil `gemini-embedding-2` tetap dipakai dan indeks Supabase yang sudah terisi tidak perlu dimigrasi.
5. Panggilan Gemini yang gagal dengan `429`, `5xx`, atau timeout dicoba ulang sampai tiga kali dengan jeda singkat dan model cadangan `GEMINI_FALLBACK_MODELS`.

## Deploy

**Hugging Face Spaces.** Buat Docker Space dan letakkan `README.md` dan `Dockerfile` di root repositori Space. Docker menjalankan Uvicorn pada port `8000`, sesuai `app_port` di atas.

**VPS.** Setelah `.env` terisi, jalankan `docker compose up -d --build`. Compose meneruskan `127.0.0.1:8014` di host ke port `8000` di container. Untuk Express yang jalan di server lain, arahkan URL publik FastAPI ke port tersebut melalui reverse proxy.

Di kedua target, `/data/vectordb` menyimpan snapshot JSON yang diekspor dari Supabase. Volume `/data` di Compose mempertahankan snapshot di VPS. Dokumen dan embedding tetap berada di Supabase saat container restart.

## Model intent dan batas waktu

Build Docker menyertakan [`intent_model/bilik_intent_pipeline.joblib`](intent_model/bilik_intent_pipeline.joblib), yang dimuat oleh `intent.py`. Setelah cek cakupan, model intent memilih filter awal. Kalau filter tidak tersedia, pencarian mencakup semua kategori. Kalau pencarian terfilter kosong atau model menjawab `no_context`, chatbot mencoba satu kali lagi di semua kategori dengan embedding pertanyaan yang sama.

SDK OpenAI untuk DeepSeek dapat mencoba ulang kegagalan sementara hingga dua kali. Gemini memakai retry sendiri sampai tiga kali untuk `429`, `5xx`, dan timeout. Batas waktu per panggilan diatur `GEMINI_REQUEST_TIMEOUT`, sedangkan batas total satu jawaban diatur `CHATBOT_CHAT_TIMEOUT`.

## Verifikasi

Jalankan `python -m unittest -v` untuk tes lokal menggunakan respons Express dan Supabase tiruan.

Setelah deploy, cek `/health`, lalu uji `/chat` dengan pertanyaan yang punya dokumen di Supabase. Set `RAG_WEBHOOK_URL` di Express ke URL lengkap FastAPI yang berakhir dengan `/events`. Ubah satu dokumen uji melalui Express, lalu cocokkan hasil `/events`, baris Supabase, dan jawaban `/chat`. Detail payload dan status ada di [kontrak API](kontrak-api-chatbot.md).
