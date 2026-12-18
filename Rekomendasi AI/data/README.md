# Dataset Rekomendasi Adopsi Kucing

## Sumber dataset

Dataset disediakan oleh tim Data Science Bilik Kucing. Tim memperoleh data primer dari pengelola Bilik Kucing berupa respons Google Form pengajuan adopsi dan informasi profil kucing. Berdasarkan data tersebut, tim menyusun data dictionary, menyeragamkan fitur, dan menambahkan data sintetis agar variasi karakteristik calon adopter serta kucing lebih terwakili.

## Dataset calon adopter

Dataset berisi 100 profil dengan 16 kolom. Berdasarkan dokumentasi Project Brief tim Data Science, 10 profil berasal dari respons asli yang dipetakan ke data dictionary dengan beberapa atribut simulasi, sedangkan 90 profil dibuat secara sintetis. Isinya mencakup preferensi keramahan, energi, jenis kelamin, dan usia kucing, serta kondisi adopter seperti lama kucing ditinggal, keberadaan anak dan kucing lain, pengalaman, tipe hunian, dan lokasi pemeliharaan.

## Dataset kucing

Dataset berisi 100 profil dengan 23 kolom. Berdasarkan dokumentasi Project Brief, 16 profil berasal dari data asli Bilik Kucing dan 84 profil dibuat secara sintetis. Isinya mencakup karakteristik kucing seperti keramahan, energi, kebutuhan bermain, jenis kelamin, dan usia, serta kebutuhan adopsi yang berkaitan dengan anak, kucing lain, pengalaman adopter, hunian, dan lingkungan pemeliharaan.

## Penggunaan data

Notebook menggunakan profil dari tab `dataset calon adopter` dan `kucingDUMMY`. Sebanyak 72 kucing berstatus tersedia dipasangkan dengan 100 adopter untuk menghasilkan 7.200 pasangan. Pasangan tersebut digunakan untuk membentuk skor acuan berdasarkan cosine similarity dan aturan penalti, kemudian melatih serta mengevaluasi model regresi.

Dataset memuat data simulasi, sehingga hasil evaluasi belum menggambarkan keberhasilan adopsi nyata. File dataset sumber tidak disertakan dalam repository untuk menjaga privasi calon adopter.
