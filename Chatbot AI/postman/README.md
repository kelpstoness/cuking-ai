# Postman Collection — Chatbot Bilik Kucing

[Koleksi Postman](Bilik_Kucing_Chatbot.postman_collection.json) · [Kontrak API](../kontrak-api-chatbot.md) · [README utama](../README.md) · [Swagger lokal](http://127.0.0.1:8017/docs)

Koleksi berisi **20 request** dengan contoh respons tersimpan dan pemeriksaan otomatis.

## Mulai dari lokal

- Jalankan FastAPI seperti di [README utama](../README.md#menjalankan). Koleksi memakai `http://127.0.0.1:8017`.
- Impor file JSON ke **Postman Desktop**. Buat environment lokal jika perlu mengubah alamat atau mengisi kredensial. Simpan token dan secret di environment privat.
- Coba **Health Check → Status layanan**. Setelah itu, isi `CHATBOT_INBOUND_TOKEN` dan coba **Chat → Tanya aturan Catroom**. Agar skenario ini lulus, indeks uji perlu berisi dokumen aturan Catroom.
- Buka **Test Results** untuk melihat pemeriksaan. Contoh respons tersimpan dapat dibuka tanpa menekan **Send**.

## Variabel Environment / Collection

| Variabel | Bawaan | Kegunaan |
| --- | --- | --- |
| `CHATBOT_BASE_URL` | `http://127.0.0.1:8017` | URL dasar FastAPI untuk health, chat, validasi, dan autentikasi. |
| `CHATBOT_INBOUND_TOKEN` | Kosong | Token mentah untuk header Bearer pada chat dan webhook. |
| `CHATBOT_TEST_URL` | `http://127.0.0.1:8017` | Alamat FastAPI lokal saat menguji perubahan indeks. |
| `ALLOW_KNOWLEDGE_EVENTS` | `false` | Mengizinkan request di folder **Knowledge Synchronization**. |
| `KNOWLEDGE_ID` | Kosong | UUID dokumen pada tabel `chatbot_knowledge` di Express uji. |
| `BACKEND_BASE_URL` | Kosong | URL utama Express, misalnya `http://localhost:5000` saat dijalankan di komputer sendiri. Gunakan HTTPS untuk backend online dan isi tanpa tambahan seperti `/api/v1`. |
| `RAG_WEBHOOK_SECRET` | Kosong | Nilai header `x-rag-webhook-secret` untuk membaca feed Express. |
| `ALLOW_FEED_READ` | `false` | Mengizinkan request feed ke Express. |
| `RAG_SOURCE` | `menus` | Sumber dokumen untuk filter feed. |

## Isi koleksi

| Folder | Yang diperiksa |
| --- | --- |
| Health Check | HTTP 200 dan format waktu sinkronisasi terakhir. |
| Chat | Jawaban, sumber, kategori, status saat knowledge belum cukup, dan penolakan pertanyaan di luar topik. |
| Input Validation | Pesan kosong atau melebihi batas, field wajib atau tambahan, dan payload webhook yang salah. Memerlukan token agar request mencapai validasi. |
| Authentication | Chat tanpa token, chat dengan token salah, dan webhook tanpa token. Ketiganya mengharapkan 401. |
| Knowledge Synchronization | Event pembuatan, perubahan, dan penghapusan dokumen knowledge. |
| Feed Express | Feed gabungan, feed per sumber, dan detail dokumen berdasarkan UUID. |

Gunakan Postman yang mendukung `pm.execution.skipRequest()`. Chat dan validasi dilewati saat token kosong. Secara default, webhook yang mengubah indeks dan akses feed juga dilewati.

## Webhook dan feed Express

Gunakan Express dan Supabase khusus uji karena webhook dapat memasukkan, memperbarui, atau menghapus dokumen dari indeks. Isi `KNOWLEDGE_ID`, token, dan `CHATBOT_TEST_URL`, lalu aktifkan `ALLOW_KNOWLEDGE_EVENTS`. Jalankan event satu per satu setelah membuat atau memperbarui dokumen di Express. `unchanged` bisa muncul jika webhook otomatis atau sinkronisasi berkala sudah memproses revisi tersebut. Untuk menguji feed, periksa tujuan Express sebelum mengisi secret dan mengaktifkan `ALLOW_FEED_READ`.

## Respons kegagalan

| HTTP | Kode | Kondisi |
| --- | --- | --- |
| 401 | `UNAUTHORIZED` | Token hilang atau salah. |
| 422 | `VALIDATION_ERROR` | Payload chat atau event gagal validasi. |
| 503 | `AI_UNAVAILABLE` | Chat tidak dapat diproses. |
| 504 | `AI_TIMEOUT` | Alur chat melebihi batas waktu. |
| 503 | `KNOWLEDGE_SYNC_FAILED` / `KNOWLEDGE_SYNC_UNAVAILABLE` | Pemrosesan event gagal atau sinkronisasi belum tersedia. |
| 500 | `INTERNAL_ERROR` | Kesalahan internal. |

Contoh 503, 504, dan 500 tersimpan di request terkait. Request biasa tidak memicu gangguan secara sengaja. Untuk menguji fallback, siapkan kegagalan provider pada lingkungan uji dan cocokkan respons dengan log chatbot. HTTP 200 bisa muncul baik saat provider utama berhasil maupun saat jawaban dibuat oleh cadangan.

## Hasil pemeriksaan koleksi

Newman menjalankan 4 request dan 11 pemeriksaan dengan variabel bawaan. Setelah variabel uji diisi, 20 request dan 47 pemeriksaan lulus. Kedua pengujian memakai respons simulasi lokal untuk memeriksa request, contoh respons, dan skrip Postman. Uji integrasi VPS perlu dijalankan terpisah.
