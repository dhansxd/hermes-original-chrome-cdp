# Draf Threads dengan DM dan model asli

17 Desember 2026 · macOS 27.2.1 arm64 · Chrome 159.0.8154.107 · Hermes 1.0.2 (`750c82d8c6ea`) · Python 3.14.9 · tampilan desktop bahasa Indonesia · profil Chrome lokal pilihan pengguna.

## Hasil uji

Pada [ekstensi 7.1](../../examples/threads/automation.py) di `91ccb9b`, tiga percakapan pribadi yang berakhir dengan teks masuk diproses melalui model asli Hermes. Dua menghasilkan keputusan `skip`. Satu menghasilkan draf lokal setelah percakapan yang sama diperiksa ulang. Tidak ada teks yang dimasukkan ke editor, balasan dikirim, permintaan diterima atau jadwal permanen dibuat. Pembukaan percakapan dapat mengubah status baca.

Uji pertama menggunakan [pekerjaan draf](../../TUTORIAL.md#prepare-threads-reply-drafts) dan `run_automation` dengan pemicu manual. Chrome terhubung melalui `browser_exec` bawaan di profil Hermes sementara. Proses terpisah memuat plugin uji di memori dengan akses ke model profil pengguna melalui `provider.complete_site` dan tugas `original_chrome_automation`. Tidak ada kredensial yang disalin ke profil sementara.

## Uji cron dengan model asli

Pada `3e516ce`, kode ekstensi 7.1 masih sama dengan `91ccb9b`. Di lingkungan yang sama, `InProcessCronScheduler` Hermes menjalankan satu pekerjaan `no_agent` setiap menit dengan hasil lokal. Ketiga jadwal tercatat `completed` tanpa pemicu manual. Sebelum pengujian, pemberitahuan Threads sempat menutupi kotak masuk. Setelah ringkasannya dibuka, jendela baru bisa mengakses kotak masuk. Pekerjaan tidak menangani pemberitahuan itu secara otomatis.

| Putaran | Aktivitas | Panggilan model dari ekstensi | Hasil |
|---|---|---|---|
| 1 | Ambil patokan kotak masuk dan permintaan. | 0 | Tidak ada draf. |
| 2 | Putar ulang satu DM asli dengan menghapus satu penanda aktivitas di basis data sementara. | 1 | Percakapan diperiksa ulang. Satu draf tersimpan dengan izin `0600`. |
| 3 | Periksa lagi tanpa mengubah penanda. | 0 | Jumlah berkas, isi dan waktu modifikasi draf tetap sama. |

Peluncur uji memakai `open_task` dan `run_automation` dengan pengikatan yang sama sepanjang tiga putaran. Hanya langkah model yang diteruskan ke proses terpisah seperti pada uji manual. Masukan dicocokkan dengan hash konteks terpilih. Pemeriksaan meliputi identitas percakapan, lawan bicara, teks keluaran model dan kedua penanda pemrosesan. Setiap putaran menutup jendela tugas dan membersihkan tiket. Jadwal serta profil Hermes sementara sudah dihapus. Tidak ada pesan dikirim.

Uji ini belum mencakup DM baru yang tiba saat pemantauan berjalan atau peluncur bawaan yang mengakses model langsung dari profil harian. Instalasi harian tetap di `6b9b106`. Sebanyak 522 tes unit, uji `SignInSkill` dan validasi plugin lulus kembali.

## Kendala yang dapat diulang

| Versi | Pemeriksaan pada percakapan yang sama | Hasil |
|---|---|---|
| 6 di `2695aef` | Buka tujuan di luar kumpulan awal daftar samping. | Satu aktivitas terdeteksi. Baris tujuan belum dimuat sehingga pengirim belum terkonfirmasi. Sesudah pengguliran manual, pemberitahuan lama di atas balasan pemilik juga memicu `direction_unconfirmed`. Pekerjaan mengembalikan `partial` tanpa memanggil model. |
| 7, kandidat sementara | Gulir daftar samping dan periksa pesan masuk sampai balasan pemilik yang terakhir. | Uji lokal lulus. Pada situs asli, pengamatan terpisah menemukan baris tujuan setelah sekitar delapan detik. Batas tujuh detik habis saat daftar masih bertambah. |
| 7.1 | Perbarui batas tunggu hanya jika posisi gulir maju. Pertahankan tenggat keseluruhan. | Akun, tujuan, pengirim, waktu dan konteks terkonfirmasi. Model menerima masukan dan memilih `skip` untuk percakapan ini. |

Kedua pemantau yang membuka percakapan tetap memeriksa keunikan ID semua pesan yang dimuat. Arah dan pengirim diperiksa untuk rangkaian terakhir sampai pesan keluar sebelumnya. Baris ambigu di dalam rentang itu menahan draf. Pembaca manual tetap memeriksa seluruh bagian yang dimuat.

## Cara verifikasi

1. Pilih profil Chrome dan cocokkan identitas Threads. Pasang paket di profil Hermes sementara. Ikat satu pekerjaan `draf_balasan`. Pastikan pemeriksaan awal menyimpan patokan tanpa membuka DM atau memanggil model.
2. Untuk menguji aktivitas yang sudah ada, pilih satu percakapan per putaran. Hapus hanya hash aktivitas terpilih di basis data uji. Jangan ubah riwayat harian. Periksa kecocokan masukan menggunakan hash tanpa mencetak isi DM. Hanya teks masuk dan satu balasan sebelumnya yang diteruskan sebagai data ke model.
3. Bandingkan identitas lawan bicara dan percakapan, teks hasil model, izin berkas `0600` serta penanda pemrosesan. Pemicu ulang di situs asli tidak mengubah berkas, tidak membuat draf lain dan tidak memanggil model. Satu salinan privat berisi `peer` dan `text` disediakan di luar repo. Profil uji dan tiket sementara sudah dibersihkan.
4. Jalankan `hermes --run-module unittest discover -s tests -p live_threads_context.py` lalu `hermes --run-module unittest discover -s tests -p live_threads_monitor.py` bergantian. [Skenario baru](../../../tests/live_threads_monitor.py) memuat dua kelompok baris dengan jeda empat detik per kelompok. Pemantau harus menolak pemberitahuan di tengah konteks dan menerima pemberitahuan sebelum konteks. Pembanding sudah gagal membuat draf pada versi awal skenario tanpa jeda. Kandidat lulus pada pembaca manual, kedua pemantau, skenario baru dan alur draf yang sudah ada.
5. Sebanyak 522 tes unit lulus pada pembanding dan kandidat. `hermes plugins validate .` dan uji `SignInSkill` lulus. Peringatan lama tentang pembacaan variabel lingkungan di skill dan impor internal peluncur masih ada. Instalasi harian tetap sesuai dengan `6b9b106`.
