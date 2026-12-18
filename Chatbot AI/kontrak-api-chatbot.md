# Kontrak API Chatbot Rekom Bilik Kucing

Chatbot menyimpan dan mencari embedding di Supabase PostgreSQL dengan pgvector. Express menyimpan perubahan admin, lalu mengirim webhook ke FastAPI. Respons `200` diberikan setelah event diproses dan penyimpanan snapshot selesai. Field `status` menjelaskan hasil pemrosesan.

## Daftar endpoint

| Penyedia | Endpoint | Pemanggil | Kegunaan |
|---|---|---|---|
| FastAPI | `GET /health` | Backend atau pemeriksa layanan | Mengecek API chatbot bisa dihubungi. |
| FastAPI | `POST /chat` | Express | Mengirim pertanyaan pengunjung. |
| FastAPI | `POST /events` | Express | Menerapkan perubahan knowledge ke indeks chatbot. |
| Express | `GET /api/v1/rag/documents` | FastAPI | Mengambil isi dokumen dari feed gabungan untuk sinkronisasi penuh atau pencarian sumber bagi UUID yang belum terindeks. |
| Express | `GET /api/v1/rag/documents?sources=<source>` | FastAPI | Mengambil dokumen dari satu sumber yang sudah dikenali untuk sinkronisasi event. |
| Express | `GET /api/v1/rag/knowledge/{id}` | FastAPI | Mengambil isi dan revisi terbaru dari dokumen khusus di tabel `chatbot_knowledge`. |

## Autentikasi

- Express mengirim `Authorization: Bearer <CHATBOT_INBOUND_TOKEN>` ke `/chat` dan `/events`. Nilai token harus sama di kedua layanan.
- FastAPI mengirim `x-rag-webhook-secret` ke dua endpoint knowledge milik Express. Nilai `CHATBOT_BACKEND_TOKEN` di FastAPI sama dengan `RAG_WEBHOOK_SECRET` di Express.
- `/health` dapat dipanggil tanpa token dan mengembalikan `{"status":"ok","last_sync_at":"<waktu ISO atau null>"}`. `last_sync_at` adalah waktu sinkronisasi terakhir yang berhasil, baik dari startup, `/events`, maupun sinkronisasi berkala.

## POST /chat

Request JSON

```json
{
  "message": "Apa aturan sebelum masuk catroom?"
}
```

`message` harus berisi 1 sampai 2.000 karakter setelah spasi awal dan akhir dibuang.

Contoh respons `200 OK`

```json
{
  "status": "answered",
  "answer": "Cuci tangan dulu sebelum masuk catroom, ya.",
  "category": "Aturan Kafe",
  "predicted_intent": "Aturan Kafe",
  "sources": [
    {
      "id": "8ce599f6-50a4-4d60-83fc-7aab98cd20c3",
      "title": "Aturan Catroom"
    }
  ]
}
```

| Status | Arti |
|---|---|
| `answered` | Jawaban tersedia. `category` berisi kategori dokumen pertama yang dirujuk, dan `sources` memuat ID serta judul rujukan. |
| `no_context` | Pertanyaan masih terkait Bilik Kucing, tetapi knowledge belum cukup. `category` bernilai `null` dan `sources` kosong. |
| `out_of_scope` | Pertanyaan di luar cakupan Bilik Kucing. `category` bernilai `null` dan `sources` kosong. |

Ketiga status tersebut dikembalikan dengan HTTP `200`.

`predicted_intent` berisi label hasil classifier yang dipakai untuk memilih filter awal. Nilainya bisa berbeda dari `category` jika jawaban ditemukan lewat fallback ke semua kategori. Nilainya `null` jika classifier tidak dijalankan atau tidak menghasilkan label, termasuk saat pertanyaan ditolak pada cek cakupan awal.

## POST /events

Kirim setelah perubahan berhasil disimpan di database Express. Set `RAG_WEBHOOK_URL` di Express ke URL lengkap FastAPI yang berakhir dengan `/events`.

Contoh request JSON

```json
{
  "event_id": "65f0eae8-3ca8-4d38-9d12-bcfc21f079c4",
  "event": "knowledge.updated",
  "source": "cats",
  "doc_id": "cats:8ce599f6-50a4-4d60-83fc-7aab98cd20c3",
  "knowledge_id": "8ce599f6-50a4-4d60-83fc-7aab98cd20c3",
  "updated_at": "2026-12-14T10:00:00Z"
}
```

Express membuat `event_id` untuk setiap perubahan. `knowledge_id` adalah UUID dokumen di Express. `source` dan `doc_id` harus dikirim bersama; `doc_id` harus berbentuk `<source>:<knowledge_id>`. Sumber yang didukung adalah `site_settings`, `chatbot_knowledge`, `menus`, `promos`, `shelters`, `articles`, `faqs`, dan `cats`. Payload lama tanpa `source` dan `doc_id` masih diterima. `updated_at` di payload wajib menyertakan zona waktu. FastAPI membandingkan revisi dari dokumen terbaru yang dibaca dari Express dengan revisi di indeks.

| Event | Tindakan FastAPI |
|---|---|
| `knowledge.created` | Cari dokumen terbaru berdasarkan UUID. FastAPI memakai endpoint detail untuk `chatbot_knowledge` dan feed gabungan untuk menemukan sumber lain jika UUID belum ada di indeks. Masukkan dokumen aktif ke indeks. |
| `knowledge.updated` | Baca dokumen terbaru dari endpoint detail atau feed sumber yang dikenali. Jika revisi atau kategori berubah, perbarui indeks. Keluarkan dokumen yang hilang atau nonaktif. |
| `knowledge.deleted` | Cari ID indeks yang cocok dengan `knowledge_id` dan hapus bila ada. |

Kalau dokumen yang sebelumnya terindeks tidak lagi muncul di feed sumbernya, atau GET detail mengembalikan `404` dengan pesan `Knowledge not found`, FastAPI mengeluarkannya dari indeks. FastAPI menolak memproses event jika menemukan UUID yang sama pada beberapa entri yang cocok.

Contoh respons `200 OK`

```json
{
  "event_id": "65f0eae8-3ca8-4d38-9d12-bcfc21f079c4",
  "status": "indexed"
}
```

`status` bisa berupa `indexed` jika dokumen masuk atau diperbarui, `deleted` jika dokumen dikeluarkan atau event hapus mendapati entri sudah tidak ada, atau `unchanged` jika revisi dan kategori sudah sesuai atau UUID yang belum terindeks tidak ditemukan di feed.

Jika Express melakukan retry untuk timeout, koneksi gagal, `429`, atau `5xx`, kirim ulang **payload dan `event_id` yang sama**. FastAPI memakai `event_id` untuk penelusuran di log. Pemeriksaan revisi dan kategori memungkinkan upaya ulang tanpa membuat embedding lagi untuk dokumen yang sama.

## Sinkronisasi berkala

Selain startup dan `/events`, FastAPI dapat menjalankan penyelarasan penuh berkala dengan `KnowledgeSync.reconcile`. Jeda diatur `CHATBOT_SYNC_INTERVAL_SECONDS` (detik). Default `0` (nonaktif). Nilai positif mengaktifkan fitur. Putaran berikutnya dimulai setelah putaran sebelumnya selesai, dan kegagalan satu putaran hanya dicatat sebagai warning berisi nama error. Penyelesaian yang berhasil memperbarui `last_sync_at` di `/health`.

Satu putaran penyelarasan:

1. Membaca feed gabungan Express, satu kali permintaan `GET /api/v1/rag/documents`, termasuk dokumen `cats` dan `faqs`.
2. Membaca seluruh baris indeks Supabase sekali (`document_id`, `title`, `category`, `content`, `revision`).
3. Membuat ulang dokumen ringkasan kucing dari dokumen `cats` di feed.
4. Hanya memanggil embedding untuk dokumen yang judul, kategori, isi, atau revisinya berubah.
5. Menghapus dokumen yang tidak ada lagi di feed, kecuali feed kosong.
6. Menulis snapshot hanya jika ada penambahan, perubahan, atau penghapusan, lalu mencatat satu baris log berisi jumlahnya.

Kalau feed berhasil dibaca tetapi berisi nol dokumen sementara indeks masih terisi, FastAPI tidak menghapus apa pun dan mencatat warning.

## Respons knowledge dari Express

### GET /api/v1/rag/documents

Feed gabungan mencakup `site_settings`, `chatbot_knowledge`, `menus`, `promos`, `shelters`, `articles`, `faqs`, dan `cats`. Untuk satu sumber, tambahkan `?sources=<source>`. FastAPI memeriksa `total_documents`, lalu memakai `title`, `content`, dan `metadata.updated_at` dari setiap dokumen. Kalau daftar kosong, `documents` berisi `[]`.

Sumber yang tidak dikenal FastAPI dicatat sebagai warning lalu dilewati, jadi Express boleh menambah sumber baru tanpa memutus sinkronisasi; FastAPI tetap perlu ditambah di `CATEGORY_BY_SOURCE` agar sumber itu ikut terindeks.

Untuk `promos`, FastAPI melewati promo yang `metadata.end_date`-nya sudah lewat. Promo masih dianggap berlaku sampai akhir hari tanggal tersebut di WIB (UTC+7).

Contoh respons untuk `GET /api/v1/rag/documents?sources=menus`

```json
{
  "success": true,
  "data": {
    "sources_included": ["menus"],
    "total_documents": 1,
    "documents": [
      {
        "doc_id": "menus:6869f683-0e22-40e2-a00b-c1ca8a412982",
        "source": "menus",
        "title": "Menu Kafe: Catpuccino Latte",
        "content": "Harga: Rp28.000.",
        "metadata": {
          "category": "Minuman",
          "updated_at": "2026-12-14T10:00:00Z"
        }
      }
    ]
  }
}
```

### GET /api/v1/rag/knowledge/{id}

`data.id` harus sama dengan UUID di URL. `is_active` menentukan apakah dokumen masuk indeks. `updated_at` dipakai untuk mengecek revisi.

```json
{
  "success": true,
  "data": {
    "id": "8ce599f6-50a4-4d60-83fc-7aab98cd20c3",
    "title": "Aturan Catroom",
    "category": "Aturan Kafe",
    "content": "Pengunjung wajib mencuci tangan sebelum masuk catroom.",
    "tags": ["catroom"],
    "is_active": true,
    "updated_at": "2026-12-14T10:00:00Z"
  }
}
```

Jika dokumen sudah dihapus, kembalikan HTTP `404`.

```json
{
  "success": false,
  "message": "Knowledge not found"
}
```

### Dokumen kucing dan ringkasannya

Dokumen `cats:<uuid>` berasal dari feed Express (sumber `cats`), satu dokumen per kucing, dengan kategori `Panduan Adopsi`. Saat sinkronisasi penuh maupun event kucing, FastAPI juga memperbarui satu dokumen ringkasan dari seluruh dokumen `cats` di feed. Event kucing memperbarui profil terkait dan ringkasan dari satu feed `?sources=cats`. Ringkasan dibuatkan embedding ulang hanya jika isi, judul, atau kategori berubah. Jika kucing terakhir dihapus, ringkasan ikut dihapus.

| ID indeks | Judul | Kategori | Isi |
|---|---|---|---|
| `cats_summary:<uuid5 tetap>` | `Daftar kucing dan status adopsi` | `Panduan Adopsi` | Jumlah kucing, lalu jumlah dan nama kucing per status: `Tersedia`, `Dalam proses`, `Diadopsi`, `Tidak Tersedia` (status lain ditampilkan apa adanya). |

Nama kucing diambil dari judul `Kucing ...: <nama> (<kode>)` dan status dari baris `Status Adopsi: <status>` di isi dokumen; kalau tidak ditemukan, judul dipakai apa adanya dan status ditulis `Tanpa status`. Ringkasan diperlukan karena pencarian hanya mengambil lima dokumen. Kalau feed tidak memuat dokumen `cats`, ringkasan lama ikut dihapus.

## Error dari FastAPI

Format respons error

```json
{
  "error": {
    "code": "KNOWLEDGE_SYNC_FAILED",
    "message": "Sinkronisasi knowledge gagal. Silakan coba lagi."
  }
}
```

| HTTP | Kode | Kondisi |
|---|---|---|
| `401` | `UNAUTHORIZED` | Token hilang atau salah. |
| `422` | `VALIDATION_ERROR` | Request chat atau event tidak valid. |
| `503` | `AI_UNAVAILABLE` | Chat tidak dapat diproses, misalnya karena kegagalan penyedia AI, permintaan ke Supabase, atau rujukan jawaban yang tidak valid. |
| `504` | `AI_TIMEOUT` | Proses menjawab melewati batas waktu. |
| `503` | `KNOWLEDGE_SYNC_FAILED` | Proses sinkronisasi webhook gagal. |
| `503` | `KNOWLEDGE_SYNC_UNAVAILABLE` | Sinkronisasi knowledge belum tersedia, misalnya saat mode dummy. |
| `500` | `INTERNAL_ERROR` | Ada kesalahan internal di FastAPI. |
