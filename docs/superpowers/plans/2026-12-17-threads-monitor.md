# Uji pemantauan Threads tanpa model

17 Desember 2026 · macOS 27.2.1 arm64 · Chrome 159.0.8154.107 · Hermes 1.0.2 (`750c82d8c6ea`) · profil Hermes sementara · Chrome lokal pilihan pengguna · antarmuka desktop bahasa Indonesia.

## Hasil

Pembanding `504bbfd` memuat [enam kontrol](2026-12-17-threads-controls.md). Pengikatan `pantau_pesan` ditolak pada versi 2. Kandidat `34679af` mempertahankan keenam kontrol dan menambahkan satu pekerjaan dalam [paket Threads versi 3](../../examples/threads/manifest.json). Pemasangan tidak membuat jadwal.

[Peluncur plugin](../../../site_runner.py) menunggu hingga 15 detik setelah navigasi. URL dan status selesai dimuat diperiksa bersamaan. Sebelumnya, dalam satu pemicu nyata, pemeriksaan awal gagal sebelum kode paket berjalan. Pesan kesalahan itu tidak menunjukkan apakah alamat atau status yang belum sesuai. Halaman sintetis dengan gambar yang tertunda delapan detik mereproduksi kegagalan pada peluncur lama. Perubahan waktu tunggu juga berlaku pada pekerjaan situs lain yang memakai fungsi yang sama.

| Skenario | Hasil |
|---|---|
| Situs asli | Dua pemicu terakhir dengan patokan yang sama lulus dalam 14,16 dan 20,21 detik tanpa panggilan model. Daftar percakapan terisi dan tidak berubah. Daftar utama Permintaan memiliki penanda kosong. |
| Uji lokal dengan cron Hermes | Tujuh pemicu menguji pembacaan awal, perubahan aktivitas dan permintaan baru, pengulangan, pergantian akun pada halaman kedua, pemuatan yang belum selesai, akun awal berbeda dan penonaktifan. Tidak ada permintaan ke model, klik percakapan atau kunjungan ke daftar tersembunyi. |
| Daftar bertahap | Tanpa pemuatan ulang, daftar sintetis yang kehilangan waktu aktivitas menghasilkan `partial`. Satu kali muat ulang dan pengguliran dengan baris bertumpang tindih menghasilkan tiga baris unik. Di situs asli, pengisian bertahap juga kadang terhenti. Hasil lengkap tidak dijamin setiap kali. |
| Perlindungan tujuan | Kunjungan ke URL yang dialihkan gagal dan jendela tugas tertutup pada pembanding dan kandidat. |
| Kontrol lama | Pencocokan kotak masuk serta tab Permintaan berhasil di kedua versi. Akun berbeda menghasilkan `account_mismatch`. |
| Regresi | 522 tes unit lulus pada pembanding dan kandidat. Validasi kandidat dan pemeriksaan skill lulus. Peringatan lama mengenai akses lingkungan dalam skill dan impor internal peluncur tetap ada. |

## Interpretasi dan batas

- Masing-masing daftar menyimpan patokan setelah pembacaan lengkap. Penanda aktivitas berasal dari ID percakapan dan waktu yang tampil di daftar. Basis data kemajuan menyimpan hash. Hasil yang terpotong atau belum dikenali tidak memperbarui patokan daftar itu. Jika identitas akun berbeda, hasil kedua daftar dibatalkan.
- `changed` menghitung pasangan ID dan waktu yang baru diamati sejak patokan. Satu baris bisa mewakili beberapa pesan atau aktivitas keluar. Tanpa membuka percakapan, jumlah pesan masuk dan status dibaca tidak terbukti. Baris permintaan yang terisi hanya diuji dengan data sintetis. Struktur baris permintaan pada situs asli masih menunggu contoh alami.
- Saat audit awal, penguji menutup petunjuk awal Permintaan lewat tombol Oke. Pekerjaan sendiri membiarkan dialog bantuan terbuka. Percakapan individual dan bagian tersembunyi tidak dibuka. Tidak ada permintaan diterima atau konten dikirim. Efek situs terhadap status dibaca belum diketahui.
- Selama pengembangan, ada percobaan parsial dan kegagalan `browser_exec`. Sekali daftar jendela sistem berubah saat pemeriksaan meski penanda kepemilikan tugas sudah dibersihkan. Penyebabnya tidak dapat ditentukan. Pemeriksaan jendela pada pengulangan akhir lulus. Profil dan jadwal uji sementara dihapus.

## Cara mengulang

1. Jalankan `hermes --run-module unittest discover -s tests -p 'test_*.py'` dan `hermes plugins validate .`.
2. Jalankan [uji lokal](../../../tests/live_threads_monitor.py) dengan `hermes --run-module unittest discover -s tests -p live_threads_monitor.py` serta uji pengalihan dengan `hermes --run-module unittest discover -s tests -p live_site_no_agent.py -k test_script_failure_closes_the_window`. Uji ini memakai Chrome lokal dengan ID direktori `Default`.
3. Untuk situs asli, ikuti [tutorial](../../TUTORIAL.md#monitor-the-threads-inbox-and-requests) di profil Hermes sementara. Verifikasi akun di Chrome pilihan pengguna, pasang direktori dan picu pekerjaan yang sama dua kali melalui Hermes dengan pengiriman lokal. Bandingkan keluaran agregat, jumlah panggilan model dan daftar jendela sebelum serta sesudah tugas. Hindari menyalin identitas atau isi pesan ke repo.
