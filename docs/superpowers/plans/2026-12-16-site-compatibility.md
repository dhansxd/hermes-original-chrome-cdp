# Tahap 6 · Kompatibilitas halaman Threads

Jalankan [tahap 6 PRD](../specs/2026-12-16-site-extensions-design.md#7-urutan-implementasi-dan-syarat-lulus) dengan `superpowers:executing-plans` di `codex/chrome-site-extensions` pada revisi `64e544f`. Kerjakan sendiri sesuai aturan repo.

**Tujuan** — Bandingkan kebutuhan penerimaan permintaan pesan, balasan DM, balasan komentar dan publikasi dengan bukti yang tersedia pada UI Threads di profil Chrome pilihan Hermes.

**Cara kerja** — Gunakan [host uji native](../../../tests/native_host.py) dalam direktori Hermes sementara. Pertahankan handler dan skema asli. Pilih profil yang sama melalui `chrome_profiles`, gunakan `browser_exec` di jendela tugas dan periksa [pembersihan jendela](../../../tests/native_windows.py). Gunakan hasil agregat tanpa identitas akun, tautan pribadi, isi halaman, media atau data sesi.

- [x] Periksa pilihan perangkat dan profil. Amati navigasi dan identitas akun di halaman yang dibuka oleh tugas. Bedakan sesi masuk dari bukti akun yang benar.
- [x] Periksa struktur daftar permintaan, percakapan, komentar dan kontrol publikasi yang bisa diamati tanpa membuat konten atau membuka pesan belum dibaca. Bandingkan penanda yang terlihat sebelum dan sesudah bila tersedia.
- [x] Uji pencocokan ulang dengan [pembaca paket](../../../site_reader.py) bila atribut yang diperlukan tersedia. Periksa juga penolakan sasaran yang salah. Pisahkan temuan langsung, hal yang belum dapat diamati dan bukti yang hanya bisa diperoleh setelah tindakan.
- [x] Catat hasil di sini dan tautkan dari PRD dan [rencana aktif](../../../PLAN.md#site-extensions-experiment). Periksa regresi, tautan, privasi dan instalasi default.

Tidak ada pengiriman, penerimaan permintaan, perubahan akun, penyusunan draf, publikasi, pekerjaan terjadwal atau pengaktifan otomasi situs nyata. Aksi keluar hanya diuji pada simulasi tahap 4 dan 5.

## Hasil pada 16 Desember 2026

**Yang bisa dipakai ulang** — [Katalog navigasi Threads](../../examples/threads-navigation.json) mengenali tautan profil, kotak masuk, tab Permintaan dan waktu posting. Hasilnya hanya kecocokan DOM. Keempat tindakan keluar dalam PRD masih belum memiliki bukti ujung ke ujung pada situs nyata. Katalog berupa data opsional tanpa kode, akun, jadwal, teks, kolom `simulation` atau `observation`.

### Lingkungan dan pilihan akun

Pengujian memakai macOS 27.2.1 arm64, Chrome asli 159.0.8154.107, Hermes 1.0.2 (`750c82d8c6ea`), Python 3.14.9 dan Browser Harness 0.1.13. Tampilan desktop berbahasa Indonesia. Kode provider tetap sama dengan `64e544f`. Semua pembacaan halaman memakai dispatcher native, tanpa pemanggilan model atau salinan cookie.

Profil default Chrome yang dikonfigurasi Hermes menampilkan halaman publik dengan pilihan login. Tidak ada login baru. Pemeriksaan akun memakai profil dan tujuan Threads yang sudah tercatat dalam panduan lokal pengguna untuk publikasi. Dalam uji ini nama dan ID profil sesuai dengan daftar `chrome_profiles`. Tautan profil tunggal di navigasi cocok dengan tujuan yang tercatat. Halaman profil sendiri menampilkan kontrol edit. Identitas yang teramati adalah tautan profil saat itu. Ketahanannya setelah perubahan nama pengguna belum diketahui.

### Perbandingan dengan PRD

| Halaman dan tujuan | Bukti yang tersedia | Batas dan keputusan |
|---|---|---|
| Beranda, identitas dan pembuatan posting | Tautan profil di navigasi memuat ikon profil. Ada satu tombol pembuatan utas di navigasi. | Sumber akun diperiksa ulang pada tiap rute. Editor publikasi, atribusi baru, penjadwalan langsung dan konfirmasi publikasi tidak diuji. |
| Profil dan tautan posting | Dua tautan waktu unik milik akun yang sama muncul lagi di dua tugas baru. Masing-masing cocok dengan katalog. Satu detail yang dikunjungi mempertahankan tautan dan penulis yang diharapkan. | Tautan dapat digunakan untuk menemukan kembali posting itu. Dua kunjungan ulang tidak membuktikan bahwa sebuah posting baru muncul setelah tindakan. |
| Detail posting dan tab Balasan | Ada satu tombol Balas pada posting yang diperiksa. Editor berbentuk `div[contenteditable]` dengan peran kotak teks. Atribut `data-interactive-id` pada wadah posting kosong. Detail dan tab Balasan tidak memberi sampel anak yang bisa dihubungkan dengan induk. | Tautan waktu dan tombol Balas berada di cabang DOM terpisah dalam satu wadah. Katalog tidak dapat memakai ID tautan untuk membuktikan tujuan tombol tersebut. Hubungan komentar induk, balasan anak dan penulis tetap perlu dibuktikan. |
| Kotak masuk | Dua kunjungan menunjukkan keadaan kosong secara eksplisit. Tidak ada percakapan yang dibuka otomatis. Kolom yang terlihat adalah pencarian. | Belum ada sampel untuk memeriksa ID percakapan dan pesan, arah, penulis, draf atau tanda dibaca. Ketiadaan baris saja tidak boleh dijadikan bukti kotak masuk kosong. |
| Permintaan pesan | Tab Permintaan dapat dijangkau setelah digulir. Dua kunjungan menampilkan keadaan kosong pada daftar utama. Bagian tersembunyi tidak dibuka. | Tautan tab terverifikasi. ID pengirim dan permintaan serta perubahan menjadi percakapan aktif belum teramati. Tidak ada permintaan yang diterima. |

### Efek pembacaan yang teramati

- Kunjungan pertama ke kotak masuk menampilkan pengenalan fitur pesan. Kunjungan pertama ke tab Permintaan menampilkan bantuan. Kontrol Lanjutkan dan Oke menutup masing-masing dialog. Dialog tidak muncul lagi pada tugas kedua. Tidak diketahui berapa lama keadaan ini disimpan. Pengaturan akun tidak dibuka atau diubah.
- Di kotak masuk, `read_site` menghasilkan `matched` untuk tab Permintaan ketika bagian tengahnya masih tertutup oleh batas gulir horizontal. Setelah `scrollIntoView`, hasil `elementFromPoint` di tengah tautan berada dalam tautan yang benar. Cocokkan lagi origin, rute, akun dan tujuan sebelum navigasi. Pencocokan struktur saja tidak menjamin kontrol bisa diklik.
- Tidak ada penanda pesan belum dibaca yang bisa dibandingkan sebelum dan sesudah. UI bantuan menerangkan perbedaan antara melihat dan menerima permintaan, tetapi perilaku pengirim belum dibuktikan. Tidak ada dasar untuk menyatakan efek baca nol. Tidak ada percakapan individual yang dibuka.
- Saat profil digulir, jumlah wadah posting yang terlihat berubah dari dua menjadi empat, lalu kembali ke dua setelah kembali ke atas. Footer umum berada di luar area daftar. Jangan menganggap tampilan awal sebagai seluruh riwayat. Video diputar otomatis saat menggulir dan pada detail posting. Pemutaran berhenti setelah kembali ke bagian atas profil. Dampak terhadap statistik tayangan tidak diketahui.

### Cara mengulang pemeriksaan

1. Gunakan profil Hermes sementara dan profil Chrome yang sudah diverifikasi. Buka Threads melalui sesi tugas sendiri. Periksa `href` tautan profil di navigasi terhadap tujuan yang ditentukan terpisah. Jika tidak sesuai, jangan membuka area pribadi.
2. Ikuti [panduan katalog](../../TUTORIAL.md#check-a-threads-link) untuk memasang contoh dalam profil sementara. Pakai `read_site(js, account_href, target_href)` dan laporkan hanya `status`. Untuk tautan posting gunakan nilai relatif persis pada penanda waktunya. Jangan menyimpan nilai akun atau tautan posting dalam katalog.
3. Ulangi dalam tugas baru. Bandingkan tautan posting secara privat. Periksa akun yang sengaja salah dan tautan yang tidak ada. Pada halaman pesan, amati keberadaan dialog dan kondisi kosong sebelum menilai hasil daftar. Hindari membuka percakapan yang belum dibaca.
4. Nonaktifkan dan pulihkan katalog dalam profil uji. Akhiri sesi dan periksa bahwa jendela pengguna tetap utuh. Hapus profil Hermes sementara.

Dalam uji pertama, tanpa katalog hasilnya `no_package`. Versi awal khusus navigasi tetap dipilih selama tugas pertama. Versi 2 menambah tautan permintaan dan penanda waktu. Dua tugas berikutnya mendapatkan versi 2 dan masing-masing menemukan dua tautan posting yang sama. Pembandingan memakai sidik hash sementara dengan nilai acak per uji. Akun salah memberikan `account_mismatch`. Tautan yang hilang, penulis berbeda dengan ID posting sama dan tujuan pesan baru di luar katalog memberikan `missing_target`. Berkas contoh dari repo identik dengan versi 2 yang diuji. Menonaktifkannya menghasilkan `no_package`, memulihkannya menghasilkan `matched`.

### Pemeriksaan akhir

| Pemeriksaan | Pembanding `64e544f` | Kandidat tahap 6 |
|---|---:|---:|
| `hermes plugins validate .` | Lulus | Lulus |
| `hermes --run-module unittest discover -s tests -p 'test_*.py'` | 461 lulus | 461 lulus |
| `hermes --run-module unittest discover -s tests -p live_site_packages.py` | 14,349 detik | 14,007 detik |

Uji katalog lokal menggunakan dua situs dan tiga tugas. Kedua versi menemukan kontrol pada sepuluh dari sepuluh pencarian dengan paket aktif. Keduanya tidak menemukan paket saat dinonaktifkan. Peringatan manifest plugin WhatsApp terpisah muncul pada kedua versi.

Pemeriksaan pembersihan jendela lulus. Nama pengguna tidak ditemukan di berkas katalog, log Hermes atau basis data sesi yang diperiksa di profil sementara. Tidak ada berkas draf, basis data observasi atau job yang dibuat untuk uji situs nyata. Pemeriksaan ini tidak mencakup riwayat internal Chrome atau catatan pada server Threads.

Langkah verifikasi yang belum tersedia memerlukan contoh alami berupa permintaan, percakapan yang sudah dibaca dan komentar dengan induk yang jelas di akun yang dituju. Nilai bukti tersebut saat tersedia. Pengiriman nyata tetap merupakan tindakan pengguna yang terpisah.
