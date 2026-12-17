# Pemantauan percakapan Threads tanpa model

17 Desember 2026 · macOS 27.2.1 arm64 · Chrome 159.0.8154.107 · Hermes 1.0.2 (`750c82d8c6ea`) · Python 3.14.9 · antarmuka desktop Indonesia · profil Hermes sementara dan Chrome lokal pilihan pengguna.

## Perilaku yang diuji

[Paket versi 5](../../examples/threads/automation.py) di `668fb87` menambahkan `pantau_percakapan`. Satu pekerjaan cron Hermes dengan `no_agent=True` memeriksa kotak masuk dan daftar utama Permintaan. Setelah patokan awal, hanya perubahan di kotak masuk yang memicu `baca_percakapan`. Pekerjaan lama `pantau_pesan` tetap membiarkan percakapan tertutup. Membuka DM bisa mengubah status baca.

Paket memakai kunci dan riwayat pekerjaan milik `site_runner._Context` di dalam panggilan browser yang sama. Uji ulang integrasi ini jika antarmuka internal tersebut berubah. ID percakapan dan waktu aktivitas menentukan baris yang perlu diperiksa. Pembaca mencocokkan akun, tujuan, lawan bicara dan waktu, lalu mencari dua pembacaan yang sama di bagian bawah percakapan. Untuk kandidat balasan, paket menyimpan hash berdasarkan percakapan dan ID pesan masuk terakhir. Perubahan waktu saja tidak menghasilkan kandidat kedua dengan ID yang sama.

## Perbandingan dan pengulangan

Jalankan dari akar repo dengan `hermes --run-module unittest discover -s tests -p` diikuti pola pada tabel. Uji Chrome memakai direktori profil lokal `Default` dan halaman sintetis. Jalankan pengujian browser bergantian.

| Pola dan skenario | Pembanding `e0043af` | Kandidat `668fb87` |
|---|---|---|
| `'test_*.py'` | 522 lulus | 522 lulus |
| `live_threads_context.py` | Pembaca percakapan terbuka lulus | Lulus |
| `live_threads_monitor.py -k test_monitor` | Pemantauan daftar lulus tanpa membuka DM | Lulus |
| `live_threads_monitor.py -k test_changed_conversations` | Skenario baru gagal saat pengikatan dengan `No active automation for this page` | Tujuh pemicu lulus tanpa panggilan model |

[Skenario baru](../../../tests/live_threads_monitor.py) menguji patokan tanpa membuka DM, pergantian akun saat membuka DM, dua pesan masuk beruntun, pengulangan tanpa perubahan, perubahan waktu dengan ID terakhir yang sama, serta dua percakapan dengan satu waktu yang belum cocok. Hanya percakapan yang tertunda diperiksa ulang. Pesan keluar terakhir membuat jumlah kandidat tetap nol. Baris permintaan yang baru tidak dibuka.

## Empat pemicu di situs asli

Pemasangan [pekerjaan](../../TUTORIAL.md#monitor-changed-threads-conversations) dan pemicu berlangsung di profil Hermes sementara dengan pengiriman lokal. Alat `browser_exec` bawaan tetap memakai handler dan skema asli.

1. Kotak masuk menghasilkan patokan lengkap. Daftar utama Permintaan menampilkan penanda kosong. Tidak ada DM yang dibuka.
2. Pembacaan kotak masuk menghasilkan `partial`. Penyebab pastinya tidak diketahui. Pekerjaan tidak memproses percakapan dari daftar tersebut.
3. Untuk mengulang satu aktivitas, penguji menghapus satu hash dari **basis data uji sementara** untuk baris dengan pratinjau pesan keluar milik akun sendiri. Dua aktivitas terdeteksi. Penyebab perubahan kedua tidak diketahui. Keduanya terverifikasi berakhir dengan pesan keluar. Tidak ada kandidat balasan.
4. Pemicu berikutnya menemukan nol perubahan dan nol kandidat.

Keempat pemicu mencatat nol panggilan model. Laporan hanya memuat status dan hitungan. Tabel kemajuan hanya berisi hash. Pemeriksaan jendela lulus. Profil Hermes dan jadwal sementara sudah dihapus. Tidak ada pesan dikirim atau permintaan diterima. Instalasi harian tetap sama dengan `6b9b106`.

Tes `live_native_auth.py -k SignInSkill` dan `hermes plugins validate .` lulus. Peringatan lama tentang akses variabel lingkungan di skill dan impor internal peluncur masih muncul.

Deteksi kandidat balasan untuk pesan masuk hanya teruji dengan percakapan sintetis. Pemantauan bergantung pada perubahan waktu di daftar dan pesan yang dimuat. Aktivitas dengan waktu yang sama bisa terlewat. Pesan masuk terakhir belum tentu baru, belum dibaca, atau membutuhkan balasan. Grup dan permintaan yang terisi di situs asli belum diverifikasi.
