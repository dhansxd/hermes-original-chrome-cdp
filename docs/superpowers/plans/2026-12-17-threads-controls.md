# Uji kontrol Threads pada Chrome asli

17 Desember 2026 · `codex/chrome-site-extensions` · macOS 27.2.1 arm64 · Chrome 159.0.8154.107 · Hermes 1.0.2 (`750c82d8c6ea`) · Python 3.14.9 · antarmuka desktop bahasa Indonesia.

Pembanding `9d6626a`. Kandidat `19b8e1c`. Hermes memakai profil uji sementara, profil Chrome lokal pilihan pengguna yang sudah masuk, dan `browser_exec` bawaan. Uji percakapan memakai model Flagship melalui 9Router yang sudah tersedia. Profil Hermes harian tetap di `6b9b106`.

## Paket yang diuji

[Katalog tautan format 1](../../examples/threads-navigation.json) mengenali tautan yang diperiksa dengan `read_site`. Daftar kontrol bernamanya kosong. Hermes menyusun [paket format 2](../../examples/threads/manifest.json) dari hasil pemeriksaan DOM dan memasangnya di profil uji. Paket berisi enam kontrol tanpa kode, kredensial, identitas akun, URL posting tertentu atau jadwal.

| Skenario | Hasil di Chrome |
|---|---|
| Profil dan posting | Dari beranda, `profil_saya` membuka rute akun. `buka_postingan` memakai `href` waktu posting milik akun tersebut. Rute tujuan sama dengan target. |
| Kolom komentar | Versi 1 dua kali menghasilkan `no_control`. Navigasi lewat profil membuka posting tanpa tag canonical yang diharapkan. Versi 2 memakai wadah posting dan awalan “Balas ke” di luar dialog. Klik memindahkan fokus ke kolom dan tidak mengisi teks. |
| Editor posting | `editor_postingan` membuka dialog berisi editor kosong. `kolom_komentar` menghasilkan `no_control` di beranda dan saat dialog terbuka. |
| Pesan dan permintaan | `kotak_masuk` membuka menu terpilih di `/messages`. Pemeriksaan awal yang hanya menerima `/messages/` gagal karena garis miring terakhir. `permintaan_pesan` membuka `/messages/requests`. |
| Sasaran salah | ID akun yang berbeda menghasilkan `account_mismatch`. Tautan posting yang tidak ada menghasilkan `missing_target`. Keduanya tanpa titik klik. |
| Kelola paket | Saat dinonaktifkan dan setelah dihapus, kontrol hilang dan situs tetap dapat dibaca. Pemulihan versi 2 mengembalikan enam nama. Setelah memasang ulang direktori dari repo, keenam kontrol berhasil dalam tugas baru. |

## Perintah biasa

Jalankan setiap permintaan dalam sesi Hermes baru dengan profil Chrome yang sama. Beri tujuan dan batas tindakan tanpa menyebut nama paket, skill, fungsi pembaca atau selector. Periksa pemanggilan alat, hasil klik dan halaman tujuan di sesi uji. Memanggil `list_controls` saja belum membuktikan penggunaan kontrol.

| Tujuan | Skill pembanding dengan paket v2 | [Skill kandidat](../../../skills/chrome-profiles/SKILL.md) dengan paket v2 |
|---|---|---|
| Buka permintaan pesan | Membuka rute langsung dan memeriksa penanda Permintaan. | Membuka rute langsung dan memverifikasi judul serta penanda halaman. Tab yang ada di kotak masuk menghasilkan `no_control` di halaman tujuan. Tidak ada klik katalog. |
| Buka profil sendiri lewat navigasi beranda | Menemukan daftar kontrol lalu mencari tautan lewat DOM, enam panggilan browser. | Memilih satu penanda akun terlihat, memakai `profil_saya` dan memeriksa rute serta penanda Edit profil, dua panggilan browser. |
| Dari beranda, buka Pesan lalu klik Permintaan | Dua penanda akun awalnya terbaca. Sesudah memilih yang terlihat, kedua kontrol dipakai dan kedua rute cocok. | `kotak_masuk` dan `permintaan_pesan` masing-masing menghasilkan `matched`. Hermes mengeklik keduanya dan memverifikasi halaman Permintaan. |

Pada percobaan awal dengan `9bc0886`, Hermes memakai kontrol untuk profil dan kedua langkah Pesan → Permintaan. Untuk permintaan singkat, Hermes sempat memperlakukan `site_manifests` sebagai kamus. Panggilan tersebut menghasilkan `TypeError`, lalu Hermes memperbaikinya dan mencapai tujuan lewat URL. Uji terpisah mengulang kesalahan itu dan berhasil membaca lingkup keenam kontrol dengan iterasi sesuai petunjuk `19b8e1c`. Model juga mengikuti cara iterasi itu pada pengulangan perintah singkat.

Hasil bergantung pada pilihan model. Gunakan tugas terpisah untuk mengulang pemeriksaan. Keenam kontrol diuji melalui [host native](../../../tests/native_host.py). Percakapan dengan agent hanya menguji tiga tujuan di tabel. Kriteria penggunaan kontrol terpenuhi jika `resolve_control` menghasilkan `matched` dan `click_at_xy` memakai titik yang diberikan.

## Batas uji

- Saat kunjungan pertama, tombol Lanjutkan menutup pengenalan fitur Pesan. Dialog bantuan di Permintaan dibiarkan. Tidak ada percakapan individual yang dibuka, permintaan yang diterima, atau isi yang dibuat, diketik atau dikirim. Dampak terhadap statistik kunjungan atau status dibaca belum diketahui.
- Dalam uji perintah singkat model memanggil `keep_window` tanpa instruksi khusus untuk mempertahankan jendela. Pada uji yang meminta penutupan lewat jalur Pesan dan Permintaan, model mencoba `close_window` untuk jendela biasa. Provider hanya menerima perintah itu untuk jendela yang dipertahankan. Setelah setiap uji, [daftar jendela asli](../../../tests/native_windows.py) kembali ke kondisi awal. Pengelolaan jendela tidak diubah.
- Paket ini tidak memetakan percakapan, permintaan individual atau komentar induk. Belum ada pekerjaan otomatis untuk situs asli. Uji hanya mencakup antarmuka desktop bahasa Indonesia.

## Pemeriksaan ulang

Ikuti [petunjuk pemasangan](../../TUTORIAL.md#use-the-optional-threads-controls) pada profil uji. Bandingkan skill `9d6626a` dan `19b8e1c` dengan paket v2 yang sama di profil tersebut. Jalankan perintah biasa di sesi baru lewat `hermes chat --cli --source cli -t browser,terminal,skills -q`, dengan tujuan di tabel, profil Chrome yang dipilih dan batas navigasi saja. Jangan menyertakan identitas pribadi atau isi halaman di laporan.

Berkas Python dan `plugin.yaml` sama pada kedua revisi. Profil uji memakai plugin `9d6626a` yang terpasang melalui pengelola Hermes, dengan skill dan paket yang dicocokkan terhadap berkas kandidat. Profil uji sementara dihapus setelah pemeriksaan.

- Pada kedua revisi, `hermes --run-module unittest discover -s tests -p 'test_*.py'` lulus 522 tes dan `hermes --run-module unittest discover -s tests -p live_native_auth.py -k SignInSkill` lulus satu tes.
- `hermes plugins validate .` lulus pada kandidat dengan peringatan akses variabel lingkungan di skill dan impor internal yang sudah ada pada skrip pemantauan.
