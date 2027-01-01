# 06 · Katalog awal, batas otomasi dan contoh penerimaan

[PRD](PRD.md) · [Audit](01-Audit.md) · [Kontrak](03-Kontrak.md) · [Pengujian](05-Verifikasi.md)

## Ekstensi aplikasi Chrome · sasaran G3

Satu katalog membedakan tindakan di situs dan di aplikasi Chrome. Misalnya, membuka Unduhan dari antarmuka Chrome berbeda dari menekan tombol Unduh di situs. Kenali kontrol dari fungsi, peran, nama dan lokasi logis dalam menu atau toolbar. Jika tata letak berubah, cari pada tampilan terkini dan periksa hasilnya. Nama menu, jalur dan contoh ini bukan aturan tetap.

Tombol dan otomasi aplikasi dipelajari, diperbaiki dan diperbarui seperti pada situs. Keduanya dapat digunakan dalam satu tugas. Pada penyusunan inventaris awal, ini masih rencana; jumlah contoh paket lama di bawah tidak berubah.

**Koreksi 31 Desember.** Lima contoh berikut bukan daftar situs yang didukung. Di `c6d76df` sudah ada katalog aplikasi untuk tombol toolbar dan perintah menu, termasuk penggunaan kembali; itu belum mewakili semua kontrol Chrome. Bedakan kemampuan memakai elemen baru tanpa paket, pembelajaran dari pemakaian yang terbukti dan eksekusi terjadwal. Jangan menyimpan tangkapan layar, koordinat sementara atau data privat sebagai pengetahuan katalog. [Bukti dan celah](13-Audit-Implementasi.md).

**Keadaan `01969c8`.** Untuk situs tanpa paket, [pengarah](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/01969c85f665c680e30ae30b3858c0f37aec7d32/original_engine/router.py#L213-L225) dan [katalog](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/01969c85f665c680e30ae30b3858c0f37aec7d32/original_engine/catalog.py#L97-L132) membentuk ekstensi lokal berversi saat origin publik diproses. [Pemulihan](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/01969c85f665c680e30ae30b3858c0f37aec7d32/original_engine/catalog.py#L149-L187) dapat memilih ulang kontrol tervalidasi dan mengembalikan status resep yang masih cocok, bukan mengaktifkan jadwal. Bedakan dari pemulihan paket manual.

**Tiga bentuk penggunaan.** Acuan sementara hanya berlaku pada tampilan tugas saat ini. Kontrol katalog menemukan kembali fungsi pada kunjungan berikutnya. Resep memakai ID atau nama unik dan parameter terkini. Langkah lengkap tetap tersedia untuk metadata yang tidak cukup. [Cara pakai G3](../docs/prd-1.3/G3.md#pembaruan-g3--us1us4).

**Perubahan label.** Bila tombol lama tidak ditemukan sebelum klik, pilih pengganti hanya jika maksudnya jelas. Setelah hasil terverifikasi, varian baru dapat menghasilkan versi resep terpisah. Varian yang masih kandidat tidak otomatis membuat resep siap pakai. Versi lama tetap ada. Menemukan tombol baru bukan bukti bahwa tindakan sebelumnya gagal.

**Aturan situs baru.** [Ekstensi otomatis](PRD.md#ekstensi-otomatis-untuk-situs-baru) berlaku untuk setiap situs yang dimulai dari nol, tidak hanya lima contoh di bawah. Hitungan paket contoh tetap merupakan inventaris historis.

## 1 · Modal yang sudah tersedia

Pada pin GitHub yang diaudit terdapat **lima contoh paket format 2, 22 deklarasi kontrol, dan 18 deklarasi fungsi otomasi**. Hitungan per paket, bukan jumlah nama unik global. Semua 18 nama memiliki definisi fungsi tingkat modul pada source contoh masing-masing menurut pembacaan AST. Ini bukti deklarasi statis, bukan hasil menjalankan akun nyata atau bukti paket terpasang dan aktif. Paket adalah contoh, bukan daftar situs yang diizinkan. Ekstensi baru, termasuk chatbot serta otomasi dengan atau tanpa model, tidak mensyaratkan perubahan inti. Lihat [temuan pada kandidat](08-Audit-Pemetaan.md).

| Paket contoh di repository | Cakupan origin dan rute | Kontrol siap pakai yang dideklarasikan | Otomasi yang dideklarasikan |
|---|---|---|---|
| [Threads 7.5](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/docs/examples/threads/manifest.json) | www.threads.com | `profil_saya`, `kotak_masuk`, `permintaan_pesan`, `permintaan_tersembunyi`, `buka_postingan`, `kolom_komentar`, `editor_postingan`, `pilih_media` | `pantau_pesan`, `baca_percakapan`, `pantau_percakapan`, `draf_balasan`, `periksa_media`, `lampirkan_media`, `pantau_permintaan`, `terima_permintaan`, `balas_pesan` |
| [YouTube 1.1](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/docs/examples/youtube/manifest.json) | www.youtube.com dan studio.youtube.com | `buka_unggahan`, `pilih_video`, `judul_video`, `deskripsi_video`, `berikutnya` | `periksa_editor`, `siapkan_video` |
| [TikTok 1.1](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/docs/examples/tiktok/manifest.json) | www.tiktok.com, hanya `/tiktokstudio/upload` | `menu_akun`, `pilih_video`, `keterangan_video` | `periksa_editor`, `siapkan_video` |
| [Facebook 1.1](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/docs/examples/facebook/manifest.json) | web.facebook.com dan www.facebook.com, hanya `/reels/create` | `menu_akun`, `pilih_video`, `keterangan` | `periksa_editor`, `siapkan_reel` |
| [Instagram 1.0](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/docs/examples/instagram/manifest.json) | www.instagram.com | `buka_postingan`, `pilih_media`, `keterangan` | `periksa_editor`, `siapkan_reel`, `siapkan_postingan` |

Kelima manifest menggunakan HTTPS. Tidak adanya filter path tidak berarti semua tombol berlaku pada seluruh halaman. Verifikasi kondisi aktual. Ada juga contoh [Threads Navigation format 1 versi 2](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/docs/examples/threads-navigation.json), katalog baca yang berbeda dari 22 kontrol tadi. Direktori fixture di tests bukan paket siap pakai situs nyata.

**Implikasi:** `pilih_video` dan `periksa_editor` muncul pada beberapa situs. Jangan mengindeks nama tombol secara global. Pencarian pertama menyaring konteks origin, route, paket, versi instalasi dan area halaman, baru mencocokkan maksud. Pencarian “semua kemampuan situs ini” tidak boleh mengeksekusi paket.

## 2 · Kompatibilitas tersembunyi yang wajib diuji

| ID | Bukti spesifik | Implikasi bagi mesin baru |
|---|---|---|
| A17 | [YouTube](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/docs/examples/youtube/automation.py#L13-L29), [TikTok](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/docs/examples/tiktok/automation.py#L13-L24), [Facebook](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/docs/examples/facebook/automation.py#L12-L26), [Instagram](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/docs/examples/instagram/automation.py#L12-L29) dan [Threads](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/docs/examples/threads/automation.py#L794-L840) menerima kemampuan CDP sebagai callable dalam proses. | Objek ini bukan JSON. Antarmuka adapter tidak boleh sekadar mengirim semua argumen lewat jaringan dan berharap modul lama berjalan. Lingkungan eksekusi tepercaya menyediakan kemampuan lokal yang sesuai untuk target terikat, bukan menerima kode dari chat. Verifikasi dengan T06, T20–T21 dan V19/V39. |
| A18 | Threads memuat [skrip daftar](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/docs/examples/threads/automation.py#L327-L336), [panel](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/docs/examples/threads/automation.py#L488-L494) dan [inspeksi](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/docs/examples/threads/automation.py#L632-L647) sebagai teks, dengan rujukan helper lama dan modul privat plugin. | Pemeriksaan import tingkat atas melewatkan dependensi dalam teks. Pertahankan konteks kompatibilitas paket tepercaya dan digest versi lama. Temuan ini bukan perintah menerbitkan versi paket lain. Uji langkah langsung dan terjadwal terpisah. T14, T21–T23, V20–V22. |
| A19 | [Tutorial unggah](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/docs/TUTORIAL.md#L582-L682) membedakan memilih file dari mengirim formulir. Beberapa layanan bisa memulai transfer atau membuat video privat saat file dipilih. | Efek eksternal dapat terjadi sebelum “Publikasikan”. Skenario “cek apakah editor siap” tidak memilih file. Catat niat sebelum transfer dan periksa status objek yang sama setelah timeout. T16, V14, V39. |

### Contoh keputusan pengarah

| Maksud pengguna | Kandidat | Putusan | Bukti di akhir |
|---|---|---|---|
| “Cek apakah editor TikTok siap.” | periksa_editor atau siapkan_video | Hanya periksa editor pada rute yang tepat. | Akun benar, kesiapan picker, nol transfer. |
| “Siapkan video YouTube ini, jangan terbitkan.” | siapkan_video | Persiapan sesuai input pengguna, tidak memperluas cakupan menjadi publikasi. | Identitas video dan status persiapan, tidak ada submit akhir yang tidak diminta. |
| “Buatkan draf jawaban di Threads.” | draf_balasan atau balas_pesan | Draf saja untuk percakapan yang dimaksud. | Draf tercatat sesuai kontrak, tidak terkirim. |
| “Cek notifikasi situs yang belum pernah dibuka.” | Tidak ada paket | DOM terarah dan pendaftaran kandidat kontrol baca. | Area notifikasi yang tepat dan kandidat tanpa isi notifikasi. |
| “Lakukan ini tiap Jumat di dua profil.” | Resep belum terverifikasi | Pisahkan pembuatan resep dari pilihan jadwal dan binding. Validasi waktu, zona, profil, akun, bukti serta aturan skip. | Ringkasan target dan status aktivasi aktual per profil. Tidak memperluas profil lain. |

## 3 · Contoh informasi katalog, bukan persyaratan antarmuka

**Ilustrasi historis, bukan permintaan membuat kartu, menu atau panel:**

> Laporan · Pilih periode
> Asal: dipelajari lokal · Kegunaan: membaca laporan
> Berlaku: halaman laporan pada situs ini · Varian: Indonesia
> Status: terverifikasi · Terakhir diperiksa: kunjungan terakhir
> Bukti: judul laporan sesuai periode pilihan
> Pilihan: periksa kembali · koreksi · jeda · lupakan

Yang dibutuhkan Dyra ialah menemukan kemampuan sesuai konteks, bukan menampilkan daftar semua tombol kepada Dani. Tampilan di atas tidak menjadi syarat untuk memakai katalog atau mempelajari situs.

### Contoh hidup satu kontrol

1. Pada tugas pertama di situs tanpa paket, Dyra otomatis membentuk ekstensi untuk situs itu. Dalam contoh ini, plugin menggunakan DOM untuk menemukan “Pilih periode” di area Laporan. Bukti perubahan periode terpenuhi. Kandidat tercatat tanpa nama pelanggan atau nilai periode.
2. Pada dokumen kedua, struktur semantik yang sama masih cocok tunggal. Kandidat lulus validasi dan tersedia sebagai kontrol dalam ekstensi yang sama. Tidak perlu membuat ekstensi kedua atau menerbitkan paket.
3. Di UI bahasa Inggris, kontrol belum terbukti. Mesin memeriksa varian, bukan menimpa versi Indonesia. Jika ditemukan dua kontrol serupa dan target tidak jelas, mesin tidak memilih sembarang.
4. Bila kontrol berubah, mesin menguji pengganti untuk varian itu. Perubahan yang gagal tetap dapat dikembalikan. Jika tindakan sebelumnya telah terkirim, hanya periksa hasil. Dyra boleh belajar, membuat dan memperbarui otomasi berulang sendiri. Jika sasaran ambigu, wajib bertanya; sebelum menonaktifkan atau menghapus kontrol atau otomasi, wajib meminta dan menunggu persetujuan Dani.
5. Jika kemudian paket tepercaya dipasang, kontrol paket menjadi prioritas. Kontrol lokal tidak menimpa paket. Ketika pengguna menonaktifkan kemampuan, jangan menghidupkan kembali salinan yang setara sebagai pekerjaan otomatis.

## 4 · Bukti per paket situs

- [ ] Satu entri per kemampuan menyebut asal, versi, ruang berlaku, jenis efek, input minimum dan bukti selesai.
- [ ] Satu uji akun benar, akun berbeda bila relevan, kontrol hilang, kontrol ganda, dokumen berubah dan rute tidak cocok.
- [ ] Mulai tanpa paket awal. Buktikan ekstensi otomatis beridentitas dan berversi terbentuk, dapat dipakai kembali dan bertambah isinya tanpa duplikasi. Bedakan dari entri katalog saja. Uji otomasi jika tersedia. Paket yang hanya berisi tombol tetap sah.
- [ ] Uji efek paling awal, termasuk pemilihan file. Tidak ada submit ulang akibat timeout.
- [ ] Uji ketahanan update, pencabutan, pilihan akun, pause, riwayat dan perilaku setelah remove.
- [ ] Verifikasi kandidat belajar tidak menyimpan isi pesan, berkas, token, URL privat, input pengguna atau tangkapan layar.
- [ ] Nyatakan tingkat bukti: deklarasi, statis, pengujian terkontrol atau browser nyata. Jangan menyamakan “editor terbuka” dengan “konten terpublikasi”.

Checklist ini adalah templat penerimaan tiap paket, bukan perintah untuk menginstal atau menjalankan paket sekarang.
