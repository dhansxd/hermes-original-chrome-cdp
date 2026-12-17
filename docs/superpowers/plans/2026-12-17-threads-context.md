# Pembacaan percakapan Threads

17 Desember 2026 · macOS 27.2.1 arm64 · Chrome 159.0.8154.107 · Hermes 1.0.2 (`750c82d8c6ea`) · antarmuka desktop bahasa Indonesia · profil Hermes sementara dan Chrome lokal pilihan pengguna.

## Ruang lingkup

[Versi 4](../../examples/threads/automation.py) menambahkan `baca_percakapan` melalui `run_site_step` di `browser_exec` bawaan. Panggilan membaca satu percakapan yang sudah terbuka dan mengembalikan konteks ke pemanggil. [Pemantauan daftar](2026-12-17-threads-monitor.md) tetap terpisah. Tidak ada jadwal baru, penyimpanan isi percakapan, panggilan model atau pengiriman oleh pembaca.

## Bukti dari situs asli

- Pada `2b618ea`, operasi mengembalikan `inactive`. Pada percobaan awal versi 4, ikon navigasi dan baris kotak masuk sama-sama memiliki URL percakapan aktif. Pembaca menolak hasil ambigu dengan `peer_unconfirmed`. [Uji sintetis](../../../tests/live_threads_context.py) mereproduksi kegagalan. Kandidat `e034837` memakai baris bertanda waktu di luar navigasi dan kisi pesan. Nama akun pada baris harus sesuai dengan tautan profil di kepala percakapan.
- Satu percakapan pribadi dipilih dari aktivitas terakhir yang ditandai milik akun sendiri, tanpa indikator belum dibaca yang terlihat. Status baca sebelum dibuka dan efek pembukaan tidak dapat dipastikan. Permintaan pesan tidak dibuka maupun diterima.
- Pada sampel tersebut, urutan ID pesan yang dimuat cocok saat dibuka kembali. Dua pembacaan berturut-turut menghasilkan konteks yang sama. Pemeriksaan mencakup pesan dua arah, teks dan media. Tautan profil di akhir kelompok pesan masuk cocok dengan kepala percakapan. Arah diperiksa melalui dua penanda tata letak. Pesan keluar terakhir menghasilkan daftar akhir pesan masuk yang kosong. Akun dan tujuan yang salah ditolak.
- Hasil pengujian hanya memuat pemeriksaan struktur dan jumlah agregat. Tidak ada nama, tautan akun, ID percakapan atau isi DM di berkas uji. Jendela tugas kembali ke kondisi awal.

## Pengujian ulang

| Pemeriksaan | Hasil |
|---|---|
| `hermes --run-module unittest discover -s tests -p live_threads_context.py` | Lulus pada kandidat. Skenario mencakup teks, media, kutipan, dua pesan masuk berturut-turut, draf yang tetap utuh, tautan ganda, arah yang bertentangan, penanda pengirim yang hilang, ID berulang dan paket nonaktif. |
| `hermes --run-module unittest discover -s tests -p live_threads_monitor.py` | Lulus pada pembanding dan kandidat. Proses tanpa model tetap memeriksa daftar tanpa membuka percakapan. |
| `hermes --run-module unittest discover -s tests -p 'test_*.py'` | 522 lulus pada pembanding dan kandidat. |
| `hermes plugins validate .` dan tes `SignInSkill` | Lulus pada kandidat. Peringatan lama tentang variabel lingkungan dan impor internal tetap ada. |

Untuk [mengulang pemeriksaan langsung](../../TUTORIAL.md#read-an-open-threads-conversation), gunakan akun dan tautan tujuan yang diverifikasi pada tugas itu. Bandingkan data di dalam tugas tanpa mencetak isi pesan. Hasil hanya mencakup bagian yang dimuat. Urutan terakhir di layar tidak membuktikan pesan belum dibaca atau memerlukan balasan. Grup, seluruh riwayat dan jenis lampiran lain belum diverifikasi.
