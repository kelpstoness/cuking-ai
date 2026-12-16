# Kontrak API Rekomendasi Adopsi Bilik Kucing

Dokumen ini mencatat kontrak yang diterapkan pada layanan rekomendasi FastAPI untuk integrasi dengan backend Express. Contoh berikut memakai data ilustratif.

- Base URL layanan AI `https://krzpztrk-rekomendasi-kucing.hf.space`
- [Swagger UI](https://krzpztrk-rekomendasi-kucing.hf.space/docs) dan [skema OpenAPI](https://krzpztrk-rekomendasi-kucing.hf.space/openapi.json)

## Endpoint FastAPI

| Metode dan path | Pemanggil | Fungsi |
| --- | --- | --- |
| `GET /health` | Backend atau pemantauan layanan | Mengembalikan HTTP 200 dengan `{"status":"ok"}` saat aplikasi merespons. |
| `POST /recommendations` | Backend Express | Memberi skor dan mengurutkan kandidat dari katalog Supabase untuk satu adopter. |
| `POST /events` | Backend Express | Menyinkronkan satu profil kucing setelah ada perubahan di backend. |

Konfigurasi backend `AI_RECOMMENDATION_URL` menunjuk ke Base URL dengan path `/recommendations`. `AI_CAT_WEBHOOK_URL` menunjuk ke Base URL dengan path `/events`.

## POST /recommendations

### Request

Gunakan header `Content-Type: application/json`. Body hanya menerima objek `adopter`. Kirim semua field pada contoh, termasuk `adopter_id` yang berupa teks terisi. Field tambahan di tingkat atas, seperti `cats` dan `top_k`, menghasilkan HTTP 422.

```json
{
  "adopter": {
    "adopter_id": "U001",
    "pref_ramah": 4,
    "pref_energi": "Tenang",
    "jam_ditinggal": "5-8",
    "pref_gender": "Tidak Ada",
    "pref_umur": "Dewasa",
    "ada_anak": "Ya",
    "jml_kucing": "1-2",
    "pengalaman": "Berpengalaman",
    "tipe_hunian": "Rumah tapak",
    "lokasi_pemeliharaan": "Indoor"
  }
}
```

| Field | Nilai yang diterima |
| --- | --- |
| `pref_ramah` | Bilangan bulat JSON dari 1 sampai 5 |
| `pref_energi` | `Tenang`, `Aktif`. API juga menerima angka `1`, `2` atau teks `Rendah`, `Tinggi`. |
| `jam_ditinggal` | `0-4`, `5-8`, `>8` |
| `pref_gender` | `Jantan`, `Betina`, `Tidak Ada` |
| `pref_umur` | `Kitten`, `Remaja`, `Dewasa`, `Tidak Ada` |
| `ada_anak` | `Ya`, `Tidak`. API juga menerima angka `1`, `0`. |
| `jml_kucing` | Teks `0`, `1-2`, `3-5`, `>5`. API juga menerima angka `0`. |
| `pengalaman` | `Pemula`, `Berpengalaman`. API juga menerima angka `0`, `1`. |
| `tipe_hunian` | `Rumah tapak`, `Apartemen`, `Kontrakan`, `Kost` |
| `lokasi_pemeliharaan` | `Indoor`, `Semi-Outdoor`, `Outdoor` |

### Respons 200

```json
{
  "recommendations": [
    {
      "cat_id": "8ce599f6-50a4-4d60-83fc-7aab98cd20c3",
      "match_score": 0.7936,
      "match_reasons": [
        "Kucing ini cocok dipelihara di area indoor, sesuai dengan lokasi yang kamu pilih. Energinya rendah, pas untuk kamu yang mencari kucing tenang."
      ],
      "rank_order": 1
    }
  ]
}
```

`cat_id` berisi UUID kucing dari backend. `match_score` berada pada rentang 0–1. API mengembalikan semua kandidat yang ada di katalog, diurutkan berdasarkan skor tertinggi lalu kode kucing jika skornya sama. `rank_order` dimulai dari 1. Kalau katalog kosong, responsnya `{"recommendations":[]}`.

`match_reasons` berisi satu teks alasan dalam array. Gemini menangani hingga tiga kandidat teratas dalam satu panggilan. Kandidat berikutnya memakai template. Jika Gemini gagal, template dipakai dan API tetap mengembalikan HTTP 200 selama prediksi berhasil.

## POST /events

### Request

Gunakan header `Content-Type: application/json` dan `x-ai-webhook-secret` dengan nilai secret yang disepakati kedua layanan. Kirim `Authorization: Bearer <token>` jika layanan AI mengaktifkan `AI_MODEL_INBOUND_TOKEN`.

```json
{
  "event_id": "550e8400-e29b-41d4-a716-446655440000",
  "event": "cat.status_changed",
  "cat_id": "8ce599f6-50a4-4d60-83fc-7aab98cd20c3",
  "cat_code": "BK001",
  "status": "Diadopsi",
  "updated_at": "2026-12-08T12:00:00.000Z"
}
```

Jenis event yang diterima adalah `cat.created`, `cat.updated`, `cat.status_changed`, dan `cat.deleted`. Field `status` boleh kosong atau berisi `Tersedia`, `Dalam proses`, `Diadopsi`, atau `Tidak Tersedia`. Kirim UUID asli kucing dari Express pada `cat_id`.

### Respons 200

```json
{
  "event_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "removed"
}
```

API mengembalikan `upserted` jika profil terbaru memenuhi syarat masuk katalog. Status `removed` berlaku untuk event penghapusan atau ketika feed terbaru menunjukkan profil sudah hilang, berstatus selain `Tersedia`, atau punya `deceased_date`. Untuk event selain penghapusan, keputusan memakai profil terkini dari feed Express.

## Feed Express yang dipanggil FastAPI

FastAPI mengirim header `x-ai-webhook-secret` saat membaca dua endpoint backend berikut.

| Endpoint Express | Kapan dipanggil | Format respons |
| --- | --- | --- |
| `GET /api/v1/cats/ai-feed?status=Tersedia` | Saat FastAPI mulai | Daftar profil, atau objek dengan array `cats` dan opsional `total_cats`. Payload boleh dibungkus dalam `data`. Jika ada, `total_cats` harus sama dengan panjang `cats`. |
| `GET /api/v1/cats/ai-feed/{idOrCode}` | Saat menerima event selain `cat.deleted` | Satu objek profil, langsung atau dibungkus dalam `data`. FastAPI mengirim UUID dari event. HTTP 404 membuat kandidat dikeluarkan dari katalog. |

### Contoh respons 200 untuk seluruh katalog tersedia

`GET /api/v1/cats/ai-feed?status=Tersedia`

```json
{
  "data": {
    "total_cats": 1,
    "cats": [
      {
        "id": "8ce599f6-50a4-4d60-83fc-7aab98cd20c3",
        "cat_code": "BK001",
        "name": "Milo",
        "status": "Tersedia",
        "updated_at": "2026-12-08T11:00:00.000Z",
        "friendliness_score": 4,
        "energy_level": "Rendah",
        "needs_regular_play": "Tidak",
        "gender": "Jantan",
        "age_category": "Dewasa",
        "compatible_with_kids": "Ya",
        "compatible_with_cats": "Ya",
        "requires_cat_companion": "Tidak",
        "req_experience": "Pemula",
        "req_housing": "Rumah tapak; Apartemen",
        "req_care_area": "Indoor",
        "deceased_date": null
      }
    ]
  }
}
```

### Contoh respons 200 untuk satu kucing berdasarkan UUID

`GET /api/v1/cats/ai-feed/8ce599f6-50a4-4d60-83fc-7aab98cd20c3`

```json
{
  "data": {
    "id": "8ce599f6-50a4-4d60-83fc-7aab98cd20c3",
    "cat_code": "BK001",
    "name": "Milo",
    "status": "Tersedia",
    "updated_at": "2026-12-08T11:00:00.000Z",
    "friendliness_score": 4,
    "energy_level": "Rendah",
    "needs_regular_play": "Tidak",
    "gender": "Jantan",
    "age_category": "Dewasa",
    "compatible_with_kids": "Ya",
    "compatible_with_cats": "Ya",
    "requires_cat_companion": "Tidak",
    "req_experience": "Pemula",
    "req_housing": "Rumah tapak; Apartemen",
    "req_care_area": "Indoor",
    "deceased_date": null
  }
}
```
Pada contoh daftar katalog, `data.cats` berisi array profil dan `data.total_cats` mencatat jumlah profil yang dikirim. Pada contoh pencarian berdasarkan UUID, `data` langsung berisi satu objek profil.

## Kode error API AI

| HTTP | Endpoint | Kondisi |
| --- | --- | --- |
| `401 Unauthorized` | `POST /events` | Webhook secret tidak valid, atau Bearer token yang dikonfigurasi tidak valid. |
| `422 Unprocessable Entity` | Kedua endpoint POST | JSON, tipe data, atau nilai kategori gagal validasi. |
| `503 Service Unavailable` | `POST /recommendations` | FastAPI gagal membaca katalog Supabase. |
| `503 Service Unavailable` | `POST /events` | FastAPI gagal membaca atau memvalidasi profil dari Express, atau gagal memperbarui Supabase. |

Contoh body error saat katalog tidak dapat dibaca.

```json
{
  "detail": "Katalog kucing sedang tidak bisa diakses."
}
```

Untuk HTTP 422, `detail` berisi array kesalahan validasi dengan informasi lokasi field dan pesan kesalahan.
