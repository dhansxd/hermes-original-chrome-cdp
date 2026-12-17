# Draf balasan Threads tanpa pengiriman

17 Desember 2026 · macOS 27.2.1 arm64 · Chrome 159.0.8154.107 · Hermes 1.0.2 (`750c82d8c6ea`) · Python 3.14.9 · Chrome lokal pilihan pengguna · antarmuka desktop Indonesia.

## Perilaku

[Paket versi 6](../../examples/threads/automation.py) menambah satu pekerjaan [`draf_balasan`](../../TUTORIAL.md#prepare-threads-reply-drafts). Pekerjaan ini menggunakan pemantauan dan pembaca yang sudah ada. Tujuan pesan selalu berasal dari hasil pembacaan Chrome. Model hanya menyusun teks atau memilih untuk melewati pesan. Draf yang lolos pemeriksaan disimpan di luar paket. Tidak ada perubahan pada provider, Hermes, Browser Harness atau model yang dipilih pengguna.

## Perbandingan

Pembanding `0c474ea` dan kandidat `2271456` diperiksa dengan `hermes --run-module unittest discover -s tests -p` diikuti pola pada tabel. Uji browser dijalankan bergantian di profil Hermes sementara dengan Chrome lokal `Default`.

| Skenario | Pembanding | Kandidat |
|---|---|---|
| `'test_*.py'` | 522 lulus | 522 lulus |
| `live_threads_context.py` | Lulus | Lulus |
| `live_threads_monitor.py -k test_monitor` | Lulus tanpa model | Lulus tanpa model |
| `live_threads_monitor.py -k test_changed_conversations` | Lulus tanpa model | Lulus tanpa model |
| `live_threads_monitor.py -k test_reply_drafts` | Pengikatan gagal dengan `No active automation for this page` | 12 pemicu cron lokal lulus |

## Bukti dan batas pengujian

- [Uji Chrome sintetis](../../../tests/live_threads_monitor.py) memakai cron Hermes, `browser_exec` bawaan, halaman lokal dan layanan model tiruan. Dua pesan teks beruntun serta satu balasan sebelumnya menjadi satu masukan. Instruksi dari pesan tetap berada di data. Model tidak diberi alat. Respons dengan kolom tindakan tambahan ditolak. Percobaan berikutnya menyimpan satu draf privat dengan mode `0600`.
- Pemeriksaan ulang tanpa perubahan dan perubahan waktu dengan ID pesan terakhir yang sama tidak memicu model lagi. Balasan pemilik akun menghapus saran sebelumnya. Pesan media dilewati. Jika pemilik akun membalas selama pemrosesan model, hasil lama dibuang. Kegagalan HTTP 422 tidak memajukan penanda. Keputusan `skip` pada percobaan berikutnya dihormati. Ada lima permintaan model uji selama 12 putaran. Tidak ada pengetikan atau pengiriman.
- Tes awal mendeteksi direktori tiket kosong setelah respons tidak valid. Jalur `no_agent` tidak memiliki konteks kejadian cron yang biasanya membersihkan tiket. Ekstensi kini membersihkan direktori acak milik putarannya sendiri. Tes akhir memeriksa setiap putaran serta memastikan penanda teks uji tidak muncul pada laporan atau basis data kemajuan. Penghentian paksa proses masih bisa menghalangi pembersihan langsung.
- Uji model asli memakai masukan rekaan di proses terpisah tanpa browser. Pemanggilan dengan dua profil Hermes berbeda ditolak. Pengaturan alamat lokal saja di profil sementara tidak cukup untuk autentikasi. Saat paket uji dimuat di memori proses yang memakai akses model bawaan profil pengguna, tugas `original_chrome_automation` menghasilkan JSON berisi draf teks yang sesuai dengan konteks rekaan. Tidak ada kredensial disalin atau hasil teks disimpan dalam repo.
- Di Threads asli, enam kontrol tersedia dan akun yang keliru ditolak. Pemicu awal memeriksa kotak masuk dan daftar utama Permintaan tanpa membuka DM, membuat draf atau memanggil model. Tidak ada DM asli yang diteruskan ke model. Pengujian menyeluruh memakai DM asli dengan model asli masih belum dilakukan. Jendela, profil Hermes dan jadwal uji sementara sudah dibersihkan.
- `hermes plugins validate .` dan tes `live_native_auth.py -k SignInSkill` lulus. Peringatan lama tentang akses lingkungan di skill serta impor internal tetap ada. Instalasi harian tetap sesuai dengan `6b9b106`.

## Saat dipakai

Draf memakai percakapan pribadi yang bisa dikenali pembaca dan bergantung pada perubahan waktu di daftar. Membuka percakapan dapat mengubah status baca. Pesan yang masuk sesudah pemeriksaan terakhir bisa membuat saran kedaluwarsa. Penyedia dan jalur cadangan Hermes dapat memproses isi pesan. Menonaktifkan jadwal tidak menghapus draf yang sudah tersimpan.
