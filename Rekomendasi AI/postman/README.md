# Postman Collection — Rekomendasi Adopsi Bilik Kucing

[Unduh koleksi v2.1](Bilik_Kucing_AI_Recommendation.postman_collection.json) · [Kontrak API](../KONTRAK-API.md) · [Swagger online](https://krzpztrk-rekomendasi-kucing.hf.space/docs) · [README utama](../README.md)

Koleksi ini berisi **29 request dalam 7 folder**. Setiap request memiliki contoh respons tersimpan dan pengujian otomatis. Semua contoh berlabel **ilustrasi**. Angka skor, UUID, dan alasan pada contoh tidak mewakili hasil prediksi langsung.

## Mencoba rekomendasi tanpa konfigurasi

1. Unduh file JSON melalui tombol **Download raw file** di GitHub. Di Postman, pilih **Import** dan buka file tersebut.
2. Pilih **No environment** agar variabel lain tidak menimpa alamat layanan. Pastikan `AI_BASE_URL` mengarah ke `https://krzpztrk-rekomendasi-kucing.hf.space`.
3. Buka **Health Check → Health Check** dan klik **Send**. Harapkan HTTP 200 dengan `{"status":"ok"}`. Langkah ini hanya memeriksa respons aplikasi.
4. Buka **Recommendations → Adopter pemula**. Periksa **Body → raw**, lalu klik **Send**. Gunakan data fiktif karena layanan dapat meneruskan fitur pasangan dan skor ke Gemini.
5. Baca **Test Results** dan respons. Untuk melihat contoh tanpa mengirim request, buka contoh tersimpan di bawah nama request.
6. Coba **Input Validation → Skor keramahan di luar batas**. Nilai `pref_ramah` sebesar 6 harus menghasilkan HTTP 422. Tes lulus jika lokasi kesalahan menunjuk ke field yang tepat.

Untuk pengujian berulang, pilih **Run collection** dengan satu iterasi. Pengaturan bawaan menjalankan folder **Health Check**, **Recommendations**, dan **Input Validation**. Lima permintaan rekomendasi dapat memakai kuota Gemini. Gunakan versi Postman yang mendukung `pm.execution.skipRequest()`. Jika ragu, pilih hanya tiga folder tersebut.

## Isi koleksi

| Folder | Jumlah | Yang diperiksa | Kondisi awal |
| --- | ---: | --- | --- |
| Health Check | 1 | Status layanan FastAPI | Aktif |
| Recommendations | 5 | Pemula, berpengalaman, punya anak, memiliki kucing lain, tanpa preferensi gender dan usia | Aktif |
| Catalog Synchronization | 4 | Pembuatan, perubahan, pergantian status, dan penghapusan kandidat | Dilewati |
| Input Validation | 8 | Field wajib, kategori, rentang, tipe, field tambahan, event, dan UUID | Aktif |
| Authentication & Security | 3 | Secret kosong, secret salah, dan Bearer token salah | Dilewati |
| Error Handling & Fallback | 6 | Timeout, kuota, gangguan layanan, katalog kosong | Dilewati |
| Backend Integration | 2 | Feed seluruh kandidat dan satu profil dari Express | Dilewati |

Beberapa request memerlukan kondisi server yang berbeda. Hindari menjalankan seluruh koleksi sekaligus ketika akses webhook diaktifkan.

## Variabel

Untuk pengujian privat, buat **Environment** terpisah. Isi nilai rahasia hanya secara lokal dan jangan membagikan ekspor environment berisi kredensial. Nama variabel harus sama persis.

| Variabel | Nilai bawaan | Fungsi |
| --- | --- | --- |
| `AI_BASE_URL` | URL Space di atas | Target folder **Health Check**, **Recommendations**, dan **Input Validation**. Gunakan URL tanpa garis miring di akhir. |
| `ADOPTER_ID` | `U001` | ID adopter fiktif untuk permintaan rekomendasi. |
| `EXPECTED_CAT_COUNT` | Kosong | Isi jumlah kandidat yang diketahui, misalnya `3`, untuk menguji kelengkapan hasil di folder **Recommendations**. |
| `TEST_AI_BASE_URL` | `http://127.0.0.1:8000` | Target folder **Catalog Synchronization**, **Authentication & Security**, dan **Error Handling & Fallback**. Hanya menerima HTTP pada localhost atau 127.0.0.1 dengan port. |
| `BACKEND_BASE_URL` | Kosong | Alamat Express tepercaya tanpa path, misalnya `http://localhost:5000`. Di luar loopback, gunakan HTTPS. |
| `CAT_ID` | Kosong | UUID asli kandidat khusus pengujian. Wajib untuk sinkronisasi. |
| `CAT_CODE` | `BK001` | Kode kandidat uji. GET satu kucing memakai kode jika UUID kosong. |
| `AI_WEBHOOK_SECRET` | Kosong | Secret bersama Express dan FastAPI. |
| `AI_MODEL_INBOUND_TOKEN` | Kosong | Token mentah jika diaktifkan pada server. Skrip menambahkan awalan `Bearer` pada webhook valid. |
| `ALLOW_TEST_EVENTS` | `false` | Izin untuk folder **Catalog Synchronization**, **Authentication & Security**, dan skenario `feed`. |
| `ALLOW_FEED_READ` | `false` | Izin mengirim secret ke alamat Express di folder **Backend Integration**. |
| `TEST_SCENARIO` | Kosong | Memilih satu request di folder **Error Handling & Fallback**. Tidak mengubah keadaan server. |

Jika **Send** tidak mengirim permintaan, periksa izin, alamat, dan variabel wajib pada tabel. Skrip melewati request yang belum memenuhi syarat. `SENT_EVENT_ID` dan `ID_OR_CODE` diisi otomatis.

## Membaca hasil rekomendasi

FastAPI mengembalikan seluruh kandidat di katalog. Tes memeriksa format JSON, UUID yang unik, skor numerik 0–1, urutan skor menurun, peringkat berurutan dari 1, dan satu teks alasan yang terisi per kandidat. Kandidat dengan skor sama diperbolehkan.

Katalog kosong menghasilkan HTTP 200 dengan `{"recommendations":[]}`. Jika katalog seharusnya berisi data, atur `EXPECTED_CAT_COUNT` agar hasil kosong tidak lolos tanpa diketahui. Tes struktur respons tidak mengukur kualitas rekomendasi. [Evaluasi model](../README.md#eksperimen) menggunakan data uji terpisah.

## Memeriksa feed dan webhook

> **Gunakan Express dan Supabase khusus uji.** FastAPI pada localhost tetap dapat terhubung ke Supabase produksi. Periksa konfigurasi sebelum menyalakan aplikasi karena startup dapat mengganti seluruh katalog. Webhook dapat menghapus kandidat.

**Membaca feed.** Pastikan `BACKEND_BASE_URL` benar sebelum memasukkan secret. Aktifkan `ALLOW_FEED_READ=true`, lalu kirim GET daftar kandidat di folder **Backend Integration**. Gunakan UUID dari respons untuk `CAT_ID` dan isi `CAT_CODE` yang sesuai. GET kedua menerima UUID atau kode. Kedua endpoint ini milik Express, terpisah dari Space.

**Menguji autentikasi.** Pilih FastAPI uji, aktifkan `ALLOW_TEST_EVENTS=true`, lalu jalankan hanya folder **Authentication & Security**. Untuk menguji Bearer token salah, aktifkan token di server dan isi secret yang benar serta variabel token. Request tersebut mengirim nilai token salah secara sengaja. Ketiga kasus mengharapkan HTTP 401.

**Menguji perubahan katalog.** Isi UUID dan kode kucing uji, secret, serta token jika dikonfigurasi. Jalankan request folder **Catalog Synchronization** satu per satu sesuai kondisi berikut.

| Event | Persiapan di Express uji | Status yang diharapkan |
| --- | --- | --- |
| `cat.created` | Buat kucing hidup dengan status Tersedia. | `upserted` |
| `cat.updated` | Perbarui profil kucing yang masih tersedia. | `upserted` |
| `cat.status_changed` | Ubah status menjadi Diadopsi. | `removed` |
| `cat.deleted` | Pakai UUID kandidat uji yang memang boleh dikeluarkan dari katalog. | `removed` |

Untuk tiga event pertama, FastAPI membaca ulang data dari Express. Mengubah `status` di Postman saja tidak mengubah status di Express. Event penghapusan langsung mengeluarkan UUID dari Supabase. Untuk memeriksa hasil, arahkan `AI_BASE_URL` ke layanan uji yang sama dan bandingkan UUID di hasil rekomendasi sebelum dan sesudah event.

## Menguji kegagalan dan fallback

Pilih satu nilai `TEST_SCENARIO`, siapkan kondisi tersebut di layanan uji, lalu jalankan hanya folder **Error Handling & Fallback**. Gunakan mock layanan terkait atau konfigurasi pengujian terisolasi. Koleksi tidak memutus koneksi layanan dan tidak menghabiskan kuota untuk memicu error.

| Nilai | Kondisi yang disimulasikan | Respons FastAPI yang diharapkan |
| --- | --- | --- |
| `timeout` | Gemini merespons melewati batas waktu 5 detik. | 200 dengan alasan template |
| `quota` | Gemini mengembalikan 429. | 200 dengan alasan template |
| `unavailable` | Gemini mengembalikan 503. | 200 dengan alasan template |
| `catalog` | Pembacaan Supabase gagal saat prediksi. | 503 dengan pesan kegagalan katalog |
| `feed` | GET profil Express gagal, misalnya HTTP 500. Aktifkan izin dan kredensial webhook. | 503 dengan pesan kegagalan sinkronisasi |
| `empty` | Katalog uji kosong dan tetap dapat dibaca. | 200 dengan daftar kosong |

Untuk tiga kasus Gemini, gunakan katalog terisi dan konfigurasi Gemini aktif. Cocokkan waktu permintaan dengan log FastAPI yang menyatakan penyebab kegagalan dan penggunaan template. Respons HTTP 200 saja tidak membuktikan jalur fallback karena kedua jalur memakai format JSON yang sama. Pada skenario `feed`, HTTP 404 untuk satu profil menyebabkan kandidat dikeluarkan, sehingga tidak cocok untuk menguji HTTP 503.

Setelah selesai, kosongkan `TEST_SCENARIO` dan kembalikan kedua variabel izin ke `false`.

## Bukti pengujian

Koleksi diperiksa dengan Newman 6 dan server simulasi lokal menggunakan respons ilustratif. Konfigurasi bawaan mengirim **14 request** dengan **67 pemeriksaan**. Simulasi terpisah yang mengaktifkan setiap skenario mengirim **29 request** dengan **143 pemeriksaan**. Semua pemeriksaan tersebut lulus. Hasil ini memverifikasi perilaku koleksi terhadap contoh, bukan ketersediaan layanan produksi.

Untuk mendokumentasikan uji integrasi aktual, catat tanggal, lingkungan, skenario, hasil yang diharapkan dan hasil aktual. Lampirkan tangkapan layar **Test Results** atau laporan Runner yang telah disamarkan. Untuk fallback, sertakan juga log terkait tanpa header rahasia atau data pribadi.
