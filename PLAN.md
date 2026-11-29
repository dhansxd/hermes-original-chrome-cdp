# Original Chrome untuk Hermes

## 1. Status dan langkah berikutnya

Aturan kerja dan perilaku browser ada di [AGENTS.md](AGENTS.md). Untuk pemasangan, pemilihan profil, izin Chrome, pemulihan browser sebelumnya, dan uninstall, ikuti [tutorial](docs/TUTORIAL.md).

### Arah perombakan katalog tombol

Ekstensi situs adalah data tombol siap pakai. Satu katalog mendaftarkan setiap
origin HTTP(S) pada kunjungan pertama. Hermes menyebut target lewat
`browser_exec`, lalu resolver yang sama memeriksa pemetaan terhadap UI aktif.
Pemakaian ulang berlaku lintas halaman, proyek, akun, dan profil Chrome pada origin
yang sama selama kontrolnya cocok. Saat pemetaan belum tersedia atau berubah,
klik yang sama berlanjut melalui DOM, lalu screenshot bila perlu. Simpan tombol yang diklik agar langsung bisa dipakai ulang, termasuk ketika situs tidak menampilkan notifikasi.

Semua situs memakai satu jalur klik. Tombol bawaan, hasil impor, dan hasil
belajar masuk ke katalog yang sama. Pertahankan pemetaan lama yang masih
cocok dengan UI. Plugin otomatis mencari, memakai, menambah, dan memperbaiki
pemetaan dalam permintaan klik yang sama. Hermes cukup menyebut tombol tujuan.

### Portabilitas dan distribusi katalog tombol

Katalog hasil belajar harus bisa dicadangkan, dipulihkan, dipindah ke
perangkat lain, dan dibagikan ke pengguna lain. Dukung ekspor seluruh katalog
atau situs pilihan. Repo menyediakan katalog publik yang bisa diunduh
terpisah dari plugin dan langsung diimpor dengan format yang sama.

Gunakan berkas JSON berversi yang membawa identitas situs, nama tombol,
dan data yang diperlukan untuk menemukan tombol. Berkas berisi data saja.
Jangan sertakan kode yang dapat dijalankan, cookie, kredensial, identitas
akun, isi form, URL privat di dalam situs, atau penyimpanan profil Chrome.
Publikasi katalog dilakukan dengan memilih datanya secara eksplisit.

Impor ke katalog yang sudah berisi tombol menambahkan entri baru dan
mempertahankan pemetaan lokal jika terjadi benturan. Di perangkat tujuan,
pemetaan impor ikut dipakai otomatis oleh resolver klik yang sama setelah
dicocokkan dengan UI aktif. Jika UI berubah, jalur DOM dan screenshot
tetap tersedia untuk menemukan ulang dan memperbaiki pemetaan.


## Akses browser harness bawaan

Hermes memakai satu alat, `browser_exec`. Navigasi, baca halaman, ketik, scroll,
unggah, unduh, tunggu, screenshot, inspeksi frame, dan klik bekerja di jendela
milik tugas. Tangani popup situs yang muncul selama bekerja. Verifikasi
efek di halaman dan file yang diminta sebelum menyatakan selesai. Hermes
menangani percakapan, pesan baru, interupsi dan Stop sesuai upstream.

Satu perangkat Chrome dipilih pada satu waktu. Tiap tugas mempunyai jendela
sendiri, termasuk saat beberapa agen memilih profil yang sama. Saat selesai,
bersihkan jendela tugas. Jendela yang diminta tetap terbuka bisa dilanjutkan
atau ditutup di percakapan pemiliknya. Chrome mengelola login dan cookie.

## Verifikasi

Bandingkan skenario yang sama pada revisi sebelumnya dan kandidat. Uji
lewat Hermes dengan situs asli. Periksa hasil klik di UI, bukti file untuk
unggahan dan unduhan, serta pemakaian ulang oleh sesi kedua di halaman dan
profil Chrome berbeda. Pastikan jendela lain tetap utuh.
Riwayat pengujian hingga 0.19.9 tersimpan di [revisi pembanding](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/17b122d4da32512096b52fa2bcd80d09bc9c2341/PLAN.md).

### Hasil uji di Mac, 29 November 2026

Pengujian menggunakan Hermes 0.23.5 dan Google Chrome 158.0.8127.38 pada macOS 27.2.1.
Pembanding produksi `17b122d4`, kandidat kode `84b1490`.

| Skenario | Hasil yang diamati |
| --- | --- |
| Tombol IANA diberi nama melalui screenshot, lalu diakses dari halaman, sesi dan profil lain | Pembanding meminta screenshot lagi. Kandidat memakai katalog dan membuka halaman Domains. |
| Tombol untuk memilih file diberi nama melalui screenshot | Sebelum perbaikan terakhir, nama itu tidak dikenali pada percobaan kedua. Kandidat memakainya lagi. |
| Backup JSON dipulihkan ke katalog terpisah | Sesi berikutnya memakai pemetaan hasil pemulihan pada situs IANA. |
| Unggah, unduh, ketik, scroll | Validator W3C menerima file. Arsip PyPI 34.031 byte cocok dengan SHA-256 yang diterbitkan. Teks terisi di dokumentasi Python dan halaman RFC bergeser 420 piksel. |
| Kepemilikan jendela | Enam agen mendapat jendela terpisah, termasuk saat memakai profil yang sama. Jendela yang sengaja dipertahankan bisa dilanjutkan dan ditutup oleh pemiliknya. |

Pemeriksaan Windows pada revisi ini mencakup kode dan pengujian transport.
Pengujian memakai perangkat Windows fisik masih ditunda.

### Pemakaian ulang klik dan penutupan koneksi pada 0.20.1

Pembanding `ffd7219b` (0.20.0) dan kandidat `7ff2176` (0.20.1) memakai
Hermes 0.23.5, Chrome 158.0.8127.38, dan macOS 27.2.1. Klik dijalankan
melalui `browser_exec` bawaan Hermes.

| Skenario | Pembanding | Kandidat |
| --- | --- | --- |
| Membuka editor dari kartu video di proyek yang sudah ada pada situs asli | Klik dari screenshot berhasil, lalu sesi kedua meminta screenshot lagi. | Sesi kedua membuka editor melalui katalog. Setelah JSON dipulihkan ke katalog kosong, tugas baru juga berhasil membuka editor. |
| Judul kartu atau jumlah kartu berubah di halaman lain | Klik yang terpelajari belum bisa dipakai kembali. | Ikon unik tetap bisa dipakai setelah judul berubah. Jika dua kartu memiliki ikon yang sama, keduanya tetap utuh sampai target jelas. |
| Editor mengonfirmasi kiriman setelah klik selesai | Tombol masih belum tercatat sesudah draf kosong dan tombol kirim nonaktif. | Di halaman uji Chrome, pembacaan berikutnya mengonfirmasi klik, termasuk ketika situs mengganti elemen editor dan tombol. Hanya mengosongkan draf belum cukup untuk mengaktifkan pemetaan. Uji ini tidak mengirim permintaan pembuatan media baru. |
| Menutup jendela milik tugas | Koneksi CDP mencoba tersambung lagi sesudah jendela ditutup. | Di proyek asli, jendela uji ditutup dan supervisor tugas dilepas. Uji pergantian koneksi memeriksa bahwa koneksi pengganti tetap hidup. |

Pada kandidat ini, 292 uji unit dan 27 skenario regresi di Chrome lulus.
Uji di IANA juga memakai dua profil Chrome untuk memeriksa pemakaian ulang
pada halaman berbeda serta pemulihan katalog JSON.

### Pemakaian ulang tombol dan masukan multibaris pada 0.20.2

Pembanding `8c63ff7` dan kode kandidat `9ec1fa9` diuji di Mac mini
dengan Hermes 0.23.5, Chrome 158.0.8127.38, dan macOS 27.2.1.

| Skenario | Pembanding | Hasil perbaikan |
| --- | --- | --- |
| Efek klik terverifikasi sebelumnya terlambat tampil | Entri aktif dihapus setelah satu hasil `unconfirmed`. | Entri dipertahankan. Klik dikirim sekali dan hasil saat itu masih dilaporkan belum terkonfirmasi. |
| Tombol simpan dan tampilan detail di dokumen terpisah | Pembacaan halaman detail belum mempelajari tombol. | Di pengujian Chrome, hasil edit yang tampil pada detail terkait mengonfirmasi tombol. Klik berikutnya memakai katalog. Membuka data lain, mengirim nilai lama, dan penolakan simpan tidak menghasilkan pemetaan. |
| Tautan footer di Python.org | Tombol yang berada di bawah layar dilaporkan tertutup dan meminta screenshot. | Chrome menggulir ke tombol. Dua tugas membuka Privacy Notice berturut-turut melalui DOM dan katalog. |
| Teks Arab dan Indonesia dengan satu baris kosong di formulir publik httpbin | Isi kolom tersambung menjadi satu baris. | Nilai textarea terbaca kembali persis. Di editor teks kaya, penggantian seleksi juga mempertahankan teks di kedua sisinya. |

Alur edit dan detail Instagram diperiksa dengan membaca UI akun. Pengujian
penyimpanan memakai editor uji terpisah. Katalog menyimpan identitas tombol
dan jenis efek UI. Teks formulir dan URL verifikasi tidak masuk ke ekspor.

Pembanding dan kandidat juga lulus uji unggah ke W3C, unduh dari PyPI,
pemakaian lintas profil di IANA, pemulihan katalog JSON, dan enam tugas
paralel dengan jendela masing-masing. Setelah pengujian, daftar jendela
Chrome kembali ke keadaan awal.

### Pemeriksaan selama satu giliran pada 30 November 2026

Di Mac mini dengan Hermes 0.23.5 dan plugin 0.20.2 pada revisi `07eb2b5`,
satu tugas membuka halaman Domains di situs IANA melalui `browser_exec`.
Dengan batas inaktivitas 120 detik, log Hermes mencatat pembersihan sesudah
146 detik tanpa panggilan browser. Sesi provider lama hilang dan jendela
Chrome milik tugas tertutup. Pembacaan berikutnya dalam giliran yang sama
menghasilkan `about:blank`. Uji memakai profil Hermes sementara. Setelah
tugas selesai, daftar jendela Chrome kembali ke keadaan awal.

Perbaikan ada di plugin 0.20.3, revisi `4d8ce0d`. Hermes tetap membersihkan
cache yang idle. Saat giliran pemilik masih aktif, plugin dapat memberikan
kembali koneksi ke jendela yang sama. Stop dan akhir giliran tetap melepaskan
jendela tugas. Retensi lintas giliran tetap memerlukan `keep_window`.

Uji `tests/live_idle_window.py` memakai Hermes 0.23.5, Chrome 158.0.8127.38
dan macOS 27.2.1. Tugas membuka dua tab IANA di satu jendela. Pada revisi
pembanding `4c4e9d9`, panggilan berikutnya mendapat `about:blank` setelah
150 detik. Pada kandidat, sesudah 147 detik, URL, waktu pemuatan dokumen,
sesi provider, dan jendela fisik tetap sama. Stop menutup jendela tugas,
tugas lain tetap bisa membaca halamannya, lalu akhir tugas kedua menutup
jendelanya. Uji retensi eksplisit lintas giliran lulus di kedua revisi.
294 uji unit lulus pada kandidat. Uji ini menggunakan Chrome lokal di Mac.

Panduan verifikasi Simpan kini meminta Hermes membaca nilai pada item yang
sama setelah refresh yang aman, atau membuka kembali editor dan membaca
isinya sebelum mengetik. Perubahan ini hanya menyentuh panduan.

Pada revisi panduan `4ad45c5`, Hermes CLI membaca skill lewat `skill_view`
dan menjelaskan urutan pemeriksaan tersebut. Pada Reel yang sebelumnya
menampilkan editor tertutup dan caption belum terlihat, membuka ulang item
yang sama di Chrome asli memperlihatkan judul, keterangan, dan hashtag yang
sesuai dengan isian terakhir. Pemeriksaan ini hanya membaca halaman.

### Pemakaian ulang tombol yang sudah diklik, 30 November 2026

Pembanding `348951d`, kandidat plugin 0.20.4. Pengujian memakai Hermes 0.23.5,
Chrome 158.0.8127.38 dan macOS 27.2.1. Di TikTok Studio, tugas pertama
mengklik ikon menu pada satu baris. Pada pembanding, tugas kedua meminta
screenshot lagi. Pada kandidat, tugas kedua membuka menu pada baris lain
langsung dari katalog. Hanya menu baris yang diminta yang terbuka.
Katalog menyimpan pemetaan menu dan menggunakan nama item dari permintaan berikutnya.
Uji Chrome juga mencakup tombol tanpa notifikasi, dua baris bernama sama,
dan tombol yang hilang segera setelah diklik. Di situs IANA, Hermes memakai
pemetaan yang sama di dua profil Chrome dan sesudah impor ulang JSON.
Kandidat lulus 296 uji unit dan 30 skenario interaksi di Chrome.
