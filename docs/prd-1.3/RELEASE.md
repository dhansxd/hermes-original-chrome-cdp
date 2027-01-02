# Original Chrome 1.3.1 · berkas peninjauan G5

## Pembacaan kandidat aktif

Jalankan `python3 -B scripts/release_gate.py` untuk membaca checklist tanpa menganggap bukti historis sebagai hasil tes. Untuk `--results`, gunakan CSV `ID,status,revision` dengan SHA Git penuh dari kandidat yang diuji pada setiap baris. Pembaca mencocokkannya dengan HEAD checkout. Catatan dan CSV dua kolom di bawah adalah arsip pada revisi masing-masing, bukan hasil untuk HEAD baru. Identitas host dan bukti pelaksanaan tetap diperiksa terpisah.

## Tindak lanjut audit `368a4d8` · P1–P3

- **A02–A04, A21–A23** — selaraskan mode eksekusi dengan provider pilihan pada panggilan baru, pemulihan, galeri dan pekerjaan terjadwal. Perintah yang terlanjur terkirim tidak diulang.
- **A05, A07–A11** — bedakan timer gagal dari penutupan, periksa identitas jendela tersimpan, pulihkan asal dan alamat tab, bersihkan penghubung jadwal yang kehilangan penulis.
- **A06, A12–A15, A29** — periksa tujuan navigasi terstruktur dan bukti akun/objek. Lepas reservasi baru hanya jika aksi belum dikirim. Minta persetujuan untuk perubahan yang dapat memutus jadwal; lewati impor saran identik.
- **A16–A20** — saring gambar, judul dan pemilik galeri. Hitung ukuran isian privat dalam byte sebelum mengirim dan sesuaikan waktu tunggu operasi simpan.
- **A24–A27** — pisahkan catatan bagian dari checklist, cocokkan revisi kandidat, pakai ulang hash berkas yang tidak berubah pada sistem yang mendukung, dan bedakan versi pengembangan dari arsip.
- **A01 dan A28 · batas kontrak** — saat provider lain dipilih, perilaku cadangan provider itu milik Hermes. CLI umum tetap utuh; efek kode bebas tidak dapat disimpulkan dari nama perintah. Gunakan aksi katalog yang cocok dan nyatakan efek sebenarnya. [Kontrak](CONTRACT.md) dan [panduan](../TUTORIAL.md).

Uji komponen terarah di lingkungan H3 dengan data sintetis, bukan hasil uji seluruh skenario atau izin pemasangan harian.

## Audit H3 7e5be2b

**T25, T34 dan T35 selesai untuk konfigurasi uji H3.** Provider mandiri, satu bot dengan `private_telegram.signed_start: true`, dua Mini App terpisah, data sintetis. Kode `7e5be2b` terpasang di H3; gateway uji memuat ulang plugin. Tidak ada perubahan pada Hermes harian.

**Perbaikan T46.** Saat jendela dipilih di antara dua potongan gambar pertama, galeri menghapus potongan awal sehingga layar besar tetap kosong. [Pemilihan jendela](../../original_engine/live_ui.py) sekarang mempertahankan potongan gambar yang masih berlaku. Perubahan halaman, status privat, jendela hilang atau koneksi putus tetap membuangnya. [Uji regresi](../../tests/test_launch_privacy.py) gagal sebelum perbaikan, lulus sesudahnya dan lulus dari instalasi H3.

| Putusan | Dasar dan batas bukti |
|---|---|
| V30 · LULUS | [Identitas](../../tests/test_private_identity.py), [kanal](../../tests/test_private_channels.py) dan [pertukaran](../../tests/test_exchange.py): pemilik, profil, tujuan, masa berlaku, tautan diteruskan, pembatalan dan respons terlambat. Dari lima klaim serentak hanya satu mendapat akses. Klaim bersamaan diuji lewat klien terpisah, bukan dua tablet fisik. [Bukti perubahan akun, tab dan formulir](G4.md#akses-mini-app-saat-respons-terlambat) tetap berlaku untuk pemeriksaan tujuan yang sama. |
| V34 · LULUS | [Pada proyek uji](G4.md#t33t34--penghubung-provider-pada-main), label bentrok, penyimpanan gagal dan hasil tersamarkan tidak memicu penerbitan kedua. Pada `ecc764c`, [hentikan proses lalu periksa ulang](../../tests/receipt_restart.py): 8 interupsi, 16 pemeriksaan, 6 hasil parsial, 2 tanpa perubahan, nol pengulangan atau penanda di berkas. Kode rekonsiliasi tidak berubah pada `7e5be2b`. Bukan klaim untuk penyedia luar yang tidak dikonfigurasi. |
| V35 · LULUS di H3 | **Nilai:** nol temuan pada keluaran yang diperiksa. [Audit kanal](G4.md#v35--penanda-pada-jalur-sukses-batal-salah-akun-dan-kedaluwarsa) membedakan penanda CLI, Desktop dan Telegram pada sukses, batal, salah akun dan timeout. [Audit adapter](G5.md) mencakup 80 penanda isian dan 32 izin sesi, transkrip, hasil alat, telemetri, log, pesan keluar dan berkas. [Bukti Android satu bot](#evaluasi-v35-di-h3) mencakup tampilan dan perpindahan aplikasi. Uji tambahan mencakup input tersembunyi, perubahan tujuan, galat sumber, penutupan Desktop, penolakan penulis lain, gambar terlambat dan pembersihan draf. **Sesi:** nol akses silang atau penggunaan ulang tanpa hak, termasuk sesudah penghentian proses. |

[Uji pemulihan HTTPS](../../tests/private_restart.py) kini juga menjalankan `--signed-start` sesuai H3. Dengan penerbit sintetis dan alamat lokal yang sama, proses dihentikan sebelum klaim, setelah klaim dan setelah penyerahan. Tiap mode (bertanda tangan dan lama) menghasilkan tiga pemulihan, satu penyerahan sah, nol penyerahan dari sesi lama dan nol penanda nilai, pembuka lengkap atau izin sesi di berkas uji. Hasil mode lama **bukan** kelulusan dua tombol inline dalam satu bot.

**Cakupan T35.** Audit menggabungkan bukti per revisi, bukan pengulangan semua pengujian. Di lab H3, 37 kasus berbeda lulus: 20 untuk kanal, pertukaran, konektor dan pratinjau pada `ecc764c`, 12 untuk antarmuka termasuk regresi, serta 5 tambahan untuk identitas dan kanal pada `7e5be2b`. Uji proses di atas terpisah. Jejak sebelum skrip, cache internal Android yang tak terbaca dan sampel proses yang luput tetap dibatasi sesuai [evaluasi terdahulu](#evaluasi-v35-di-h3); tidak dinyatakan bersih. R08 memakai [bukti terpisah](../../PRD-Original-Chrome/07-Apple-Passwords.md), tanpa perubahan atau uji ulang.

**Bukti lain.** Pada `ecc764c` Hermes H3 (9Router → Flagship) membaca judul, kalimat pertama dan teks tautan di example.net lewat Chrome asli. Kunjungan pertama membentuk satu ekstensi versi 1 dari nol. Hook H3 untuk lima cakupan penonaktifan/penghapusan menolak lima permintaan tanpa jawaban dan lima penolakan. Lima persetujuan sintetis sesuai cakupan lolos pemeriksaan tanpa menjalankan penghapusan. Satu tugas 28,69 detik bukan perbandingan V38 atau cakupan penuh V39.

**Publikasi kandidat, bukan aktivasi harian.** [Hasil kandidat](G5-7e5be2b.csv) untuk `scripts/release_gate.py --prd PRD-Original-Chrome --results docs/prd-1.3/G5-7e5be2b.csv`: G5/G6 `hold`. V38/V39 parsial; `UNASSESSED` berarti tidak dinilai pada audit ini, bukan kegagalan atau fitur hilang. `failed_in_audit` merujuk ke matriks historis 14, bukan putusan V35 kandidat.

## Evaluasi V35 di H3

**Kandidat `0499e40` · [V35](../../PRD-Original-Chrome/05-Verifikasi.md#penilaian-v35) LULUS pada konfigurasi H3 yang diuji · produksi TAHAN.** Satu bot, dua Mini App, data sintetis. Bukan persetujuan untuk profil lain atau untuk dua tombol inline lama.

- **Konfigurasi.** Di BotFather, Main Mini App bot uji mengarah ke origin HTTPS Kredensial ditambah `/private`. Aktifkan `private_telegram.signed_start: true` untuk alamat tersebut. Sesuaikan URL di BotFather jika origin sementara berubah. Tombol DM Kredensial membuka [Main Mini App](https://core.telegram.org/bots/webapps#launching-the-main-mini-app) dengan `startapp` acak per permintaan, tanpa nilai, label atau izin sesi. [Server](../../original_engine/telegram_private.py) mencocokkan referensi itu dengan `start_param` **bertanda tangan**, bot, pemilik dan permintaan yang masih menunggu. Batas umur pembuka 90 detik. Live Browser tetap memakai tombol Web App di origin sendiri, dengan `query_id` dan tanpa `start_param`.
- **Perangkat.** Sebelum implementasi, Telegram Android mengirim parameter uji persis di data bertanda tangan; verifikasi untuk Live menolaknya. Setelah pemasangan, dua giliran Hermes Main H3 (9Router → Flagship): tombol **Simpan API key** membuka Label dan API key, isian tersamarkan, Batal membersihkan tampilan dan mencabut tombol. Hermes menerima status pembatalan. Tombol Live berikutnya membuka galeri kosong, tanpa formulir atau isian lama. Tidak ada penyimpanan item atau pembukaan Chrome dalam uji ini.
- **Nilai.** Nol kecocokan dua penanda pada 8 rekaman percakapan dan alat, argumen gateway saat diperiksa, serta [pemindaian](../../tests/channel_audit.py) 59.945 berkas profil, cache dan direktori sementara H3 (0 tak terbaca). Pemeriksaan terarah atas 16 berkas yang berubah tidak menemukan pola data peluncuran atau izin sesi. Pemeriksaan visual: isian tertutup, tampilan batal dan galeri bersih. Untuk jalur gambar, galat dan pemulihan yang tidak berubah, lihat bukti `387cce7` di bawah serta [G4](G4.md#live-browser-h3--826fbb0). Bukan pengulangan seluruh pengujian lama.
- **Sesi.** 160 tes terarah lulus. [Dua endpoint HTTPS dan penerbit sintetis](../../tests/test_private_identity.py) menolak pemakaian silang sebelum klaim pertama walaupun kedua tombol tujuan diketahui, penukaran dua permintaan aktif, perubahan parameter, identitas salah, kedaluwarsa dan pemakaian ulang. [Skrip halaman](../../tests/test_launch_privacy.py) membersihkan URL sebelum POST. Pada instalasi H3, referensi publik dan penanda tanda tangan saja, juga digabung, tidak memberi akses. Setelah batal, selesai, kedaluwarsa atau penutupan, pembuka lama tidak dapat mengambil permintaan baru.
- **Batas bukti.** [Jejak sebelum skrip di Chrome uji](G5.md#v35--kapan-jejak-pembuka-muncul-uji-9fc8fa2) dan parameter di halaman galat Android saat layanan lama mati tetap dicatat. Penanda itu bukan bukti salinan lengkap. Data Telegram bertanda tangan yang **lengkap** tetap sensitif sebelum dipakai: dapat membuka permintaan asal sekali selama valid. Tidak ditemukan salinan lengkap di keluaran H3 yang diperiksa. Cache internal Telegram Android tidak dapat diperiksa dan tidak dinyatakan bersih.
- **Gerbang rilis.** [Pemeriksa](../../scripts/release_gate.py) dengan putusan kandidat khusus V35: G5/G6 `hold` (kode 2). 46 skenario lain tidak dinilai ulang, bukan 46 kegagalan. T25 mencakup V34 juga; T35 mencakup audit semua kanal. Tidak menutup keduanya dari satu konfigurasi Telegram. V38/V39 masih parsial pada penilaian sebelumnya. Tidak ada aktivasi harian.

### Penilaian sebelumnya

**Kandidat `387cce7` · [V35](../../PRD-Original-Chrome/05-Verifikasi.md#penilaian-v35) PARSIAL · produksi TAHAN.** Terpasang di profil H3 saja. Gateway uji memuat ulang plugin. Data sintetis, tanpa akun atau sandi nyata.

- **Galat dan tampilan.** [Dua regresi](../../tests/test_live.py) [pada pratinjau](../../tests/test_launch_privacy.py) gagal sebelum koreksi. Kegagalan interaksi kini membatalkan gambar, pratinjau kecil, potongan gambar dan draf terkait tanpa meneruskan isi galat. [Kegagalan pengambilan gambar](../../tests/test_continuity.py) tidak menerbitkan gambar. Pemeriksaan visual WebKit nonpersisten di H3: formulir Desktop hanya menampilkan status belum terkonfirmasi setelah satu percobaan, dan tampilan Live kembali kosong saat menerima kejadian galat sintetis. Proses probe pertama gagal saat mengambil gambar; pemeriksaan berhasil setelah koreksi probe. Ini bukti komponen, bukan uji ulang WebView Android.
- **Sesi.** [Dua endpoint HTTPS lokal](../../tests/test_private_identity.py) memakai satu identitas bot uji, penerbit sintetis dan alamat berbeda. Penanda tombol DM bukan izin sesi. Keduanya menolak penanda yang hilang atau tertukar sebelum klaim, pemilik lain, data kedaluwarsa dan penggunaan ulang lintas aplikasi setelah klaim. Pembuka yang benar tetap berhasil. [Catatan pemakaian bersama](../../original_engine/channels.py) berlaku pada gateway aktif.
- **Batas sebelum klaim.** Pada tombol inline, [data yang divalidasi Telegram](https://core.telegram.org/bots/webapps#validating-data-for-third-party-use) tidak mengikat penanda tombol buatan plugin ke Mini App tujuan. Jika dua penanda tujuan yang sah tersedia, pemeriksaan lokal belum bisa membuktikan aplikasi asal data bertanda tangan yang belum pernah dipakai. Kegagalan historis tidak dihapus. Batas cache Android bukan alasan tersendiri untuk menahan rilis.
- **Hasil.** 158 tes berbeda lulus di lab H3, termasuk 5 regresi yang juga lulus dari instalasi kandidat. [Gerbang rilis](../../scripts/release_gate.py) dengan penilaian khusus V35: G5/G6 `hold` (kode 2), 46 skenario lain tidak dinilai ulang. T25/T35 tetap terbuka. Tidak ada aktivasi harian.

**Kandidat `276bd02` · [V35](../../PRD-Original-Chrome/05-Verifikasi.md#penilaian-v35) PARSIAL · produksi TAHAN.** Penilaian ulang atas kode terpasang dan bukti yang ada. Bukan uji baru di perangkat. Tidak ada perubahan kode atau aktivasi harian.

| Bagian | Bukti dan batas kesimpulan |
|---|---|
| Perlindungan nilai · sebagian | [139 tes komponen lulus](G4.md#audit-v35-di-h3--sesudah-03cf4fe). [Sampel H3 terdahulu](G4.md#live-browser-h3--826fbb0) tidak menemukan penanda isian di 70 rekaman pesan dan alat ataupun berkas dan argumen proses yang diperiksa. Belum ada bukti lengkap untuk semua keluaran wajib, termasuk gambar pada jalur galat. |
| Perlindungan sesi · sebagian | [Kredensial](../../original_engine/telegram_private.py#L94) dan [Live Browser](../../original_engine/live_telegram.py#L225) memakai bot H3 yang sama, alamat berbeda dan catatan penggunaan pembuka terpisah. Ada validasi tanda tangan, umur dan pemilik. [Tes pengikatan](../../tests/test_private_identity.py#L54) tidak membuktikan penolakan lintas kedua Mini App. Belum terbukti bahwa data pembuka yang terlihat sebelum klaim pertama tidak dapat memberikan akses di luar tujuan. Tidak ada klaim akses silang benar-benar terjadi. |
| Audit klien · batas dicatat | [Chrome uji: 3/3 jejak sebelum skrip](G5.md#v35--kapan-jejak-pembuka-muncul-uji-9fc8fa2), tanpa isian. Pada [bukti Android lama](G5.md), parameter pembuka muncul di halaman galat saat layanan tidak tersedia. Cache internal Telegram tidak dapat diperiksa. Itu bukan bukti kebocoran maupun jaminan bahwa cache bersih. |

**Gerbang rilis.** [Pemeriksa](../../scripts/release_gate.py) dengan PRD aktif dan penilaian khusus V35: G5/G6 `hold` (kode 2). Satu skenario parsial, 46 tidak dinilai ulang, bukan 46 kegagalan. [T25 dan T35](../../PRD-Original-Chrome/04-Backlog.md) tetap terbuka. Kegagalan V35 pada matriks historis tetap tercatat. Gunakan data sintetis saja di H3.

## Kandidat 63a649b · 1 Januari 2027

**Keputusan G5: laporan selesai, kelayakan penuh belum terbukti (HOLD).** H3 menjalankan satu tugas di Chrome asli dan kembali ke versi lab semula. T38 dan T39 parsial. Temuan penanda uji T25/V35 pada revisi terdahulu belum ditutup. Tidak ada aktivasi G6 atau perubahan pada Hermes harian.

**Artefak.** MIT, `original-chrome-default` 0.22.0, [commit 63a649bbc3b454944e9204664429096b030dd40d](https://github.com/dhansxd/hermes-original-chrome-cdp/tree/63a649bbc3b454944e9204664429096b030dd40d), pohon `71473e52ce69b80f7da58c1b9d12106896b3652e`. Sejak `663a13c`: 4 berkas baru, 21 berubah, tidak ada penghapusan. [G3](G3.md#pembaruan-g3--us1us4) memperbarui pembacaan halaman, acuan kontrol, perbaikan dan otomasi. [G4](G4.md#pembaruan-g4--us5us6) memperbarui pilihan sumber, pengisian campuran dan pemeriksaan hasil situs terpisah dari penyimpanan. Mesin tetap Browser Use CLI.

| Lingkup | Bukti dan batas |
|---|---|
| V01 · B-Git `b445451` dan B-Local `f923cc99` | Acuan cocok 124/124 dan 128/128 berkas. Terhadap B-Git: +297, 26 berubah, 0 dihapus. Terhadap B-Local: +295, 26 berubah, 2 penghapusan lama di `0021130`. [Tes acuan G0](G0.md#t04--baseline-runs-v01-not-live-ui) tidak diulang. |
| T36 · H1 `08a4f6f0`, H2 `5c38149c`, H3 `d790f951`, H4 `4f198968` | 194/194 tes komponen yang sama lulus pada setiap revisi Hermes dari kandidat terpasang di H3. H1–H2 memakai Python 3.14.9, H3–H4 3.14.10. Hanya H3 menjalani instalasi dan tugas di Chrome. Siklus pembaruan [G2](G2.md) tidak diulang (V36 parsial). |
| H3 · Hermes Main 1.0.6, macOS 27.3.1, Chrome 159.0.8154.113 | Pengelola resmi memasang SHA Git lokal. 421/421 berkas cocok (9.291.041 byte), `independent`, CLI 1.0.12 siap. Validasi lulus, Plugin Guard `safe`. Catatan: deklarasi alat dan hook berbeda dari registrasi, peluncur monitor mengimpor modul internal. Host melaporkan ffmpeg, node, npm, pnpm dan ripgrep tidak tersedia atau kedaluwarsa. |
| V11–V16, V19–V20, V25–V27, V31–V34 | Bukti komponen: katalog, perubahan target, kelanjutan otomasi tanpa mengulang aksi, sumber terpilih, pengisian manual, pembatalan dan kegagalan simpan. Data sintetis bukan bukti lintas situs atau kanal nyata. Pemindaian pola pada 416 berkas teks (5 ZIP dikecualikan) hanya menemukan pola kode dan data uji, bukan verifikasi V35. |
| T37 · V37 | [Migrasi](../../scripts/check_migration.py) pada dua acuan × lima tahap: 10/10 interupsi pulih, inventaris sesuai, dua peluncur, satu jeda, efek belum pasti dipertahankan tanpa aksi ganda. [Pemulihan paket](../../scripts/check_restore.py) 2/2: versi awal aktif kembali, kedua versi tetap tersedia. Data latihan, bukan jadwal produksi. |

### T38–T39 · perbandingan tugas baca yang sama

H3, 9Router → Flagship, profil Default. Dengan instruksi yang sama tanpa nama alat, Hermes membaca judul, kalimat pertama dan teks tautan utama di example.org dengan benar. Setelah memilih profil, `original_chrome` membuka halaman lalu menjalankan `read_page` lewat DOM (`verified`). Tanpa klik atau tangkapan layar. Proses Chrome dan satu jendela awal tetap sama setelah tugas. Pada pengamatan lama Chrome berjalan tanpa jendela awal.

| Revisi | Proses CLI (detik) | Buka / baca (detik) | Panggilan API | Token masuk / keluar / baca cache | Byte hasil empat alat |
|---|---:|---:|---:|---:|---:|
| `63a649b` | 31,948 | 5,8527 / 0,1700 | 5 | 39.137 / 214 / 2.863 | 19.574 |
| [`663a13c`](#kandidat-663a13c--1-januari-2027) | 34,30 | 7,2964 / 0,1364 | 5 | 37.842 / 227 / 2.827 | 18.318 |

Dari jarak pesan permintaan dan hasil H3, buka lebih cepat 1,444 detik, baca lebih lambat 33,6 ms. Input naik 1.295 token. Tambahan 1.256 byte keluaran berasal dari `tool_describe`; hasil `read_page` identik (2.719 byte). Satu sampel per revisi dengan kondisi awal berbeda tidak membuktikan tren, median, p95 atau kinerja dingin/hangat. Belum mencakup seluruh tugas V38–V39, akun, ponsel, paket contoh dan Live Browser lintas jaringan. Kendala DNS publik lama belum diverifikasi ulang. Windows dilewati.

### T40 · pemulihan H3 dan keputusan

Ikuti [panduan penggunaan](../../README.md) dan [prosedur pemulihan](#pemakaian-dan-pemulihan). Setelah tugas selesai, pengelola Hermes memasang kembali `2591725ac9798d4838f08c16c078ce8524e36726` dari Git yang sama. 392/392 berkas, hash konfigurasi dan metadata instalasi cocok dengan kondisi awal. Inventaris sebelum, selama dan sesudah sama: dua paket aktif, tiga versi, nol binding, peluncur dan referensi jadwal. Tidak ada ledger efek di profil uji.

`python3 -B scripts/release_gate.py --results docs/prd-1.3/G5-63a649b.csv` → kode 2. [Matriks kandidat](G5-63a649b.csv): 2 lulus, 22 parsial, 23 tidak dinilai. `UNASSESSED` tidak membatalkan bukti lama, termasuk kegagalan V35. V40 parsial karena observasi G6 terpisah. Laporan ini tidak menambah syarat publikasi.

## Kandidat 663a13c · 1 Januari 2027

**Keputusan G5: laporan selesai, kelayakan penuh belum terbukti.** Hermes Main memasang kandidat, menyelesaikan satu tugas nyata dan kembali ke versi lab sebelumnya. V38 dan V39 parsial. Tidak ada aktivasi atau observasi G6. Hasil ini bukan syarat tambahan untuk publikasi atau pemasangan yang diminta terpisah.

**Artefak.** MIT, ID `original-chrome-default`, manifest 0.22.0, [commit 663a13c17cdd8f331064268b5583c03ba8e26a0d](https://github.com/dhansxd/hermes-original-chrome-cdp/tree/663a13c17cdd8f331064268b5583c03ba8e26a0d), pohon `dd977080d91bddb5c834f18350c663af710337a7`. Kode produk sama dengan `412d628`. Pada pin itu Plugin Guard H3 memblokir pemasangan karena sembilan temuan kritis pada redaksi Indonesia dan rujukan dokumen HTML. Setelah memperjelas teks dan tautan: **safe**, nol kritis, 68 sedang, 52 rendah. Pemindai dan kebijakan host tidak diubah. Kelima arsip ZIP PRD tetap di repo. Pemeriksaan pola pada berkas terpasang hanya menemukan contoh, aturan domain dan data uji pada enam berkas teks; bukan bukti V35.

| Lingkup | Bukti dan batas |
|---|---|
| V01 · B-Git `b445451`, B-Local `f923cc99` | Berkas acuan cocok 124/124 dan 128/128. Delta Git berturut-turut: +293, 26 berubah, 0 dihapus; +291, 26 berubah, 2 dihapus sebelumnya di `0021130`. Tidak ada penghapusan pada G5. |
| T36 · H1 `08a4f6f0`, H2 `5c38149c`, H3 `d790f951`, H4 `4f198968` | 125/125 tes komponen per pin dari berkas kandidat yang dipasang di H3: manifest, UI Chrome, katalog, konektor, pemeriksa rilis dan inventaris. Bukan empat instalasi atau 500 skenario berbeda. Hanya H3 diuji di Chrome. Siklus pembaruan mesin dan host terdahulu tetap [per revisi](G2.md), bukan bukti baru V36. |
| R01–R04 · H3 | Pengelola resmi, Git lokal pada SHA di atas, 417/417 berkas cocok (9.195.959 byte). Validasi direktori lulus. Mode `independent`, Browser Use CLI 1.0.12 siap. Validator mencatat perbedaan deklarasi alat dan hook saat registrasi serta impor internal di peluncur monitor. Giliran nyata memakai `original_chrome`. Host melaporkan ffmpeg, node, npm, pnpm dan ripgrep tidak tersedia atau kedaluwarsa. |
| R05–R07, R09–R11, R13, R15 | Bukti komponen [G2–G4](../../PRD-Original-Chrome/04-Backlog.md#selisih-implementasi) bukan kesetaraan di seluruh situs. Konektor diuji dengan data sintetis. V35 masih punya temuan penanda per revisi lama; belum ada bukti baru penutupan. Akses seluler tanpa VPN sebelumnya terhalang DNS. Tidak menguji ulang data privat, perangkat, jalur yang dikecualikan atau Windows. |
| R12 · T37 | [Migrasi](../../scripts/check_migration.py) pada data latihan: 10/10 interupsi pulih (dua baseline × lima tahap), dua peluncur, satu jeda, efek belum pasti dipertahankan, tanpa aksi ganda. [Pemulihan paket](../../scripts/check_restore.py) 2/2: kedua versi tetap tersedia, versi awal aktif kembali. Bukan uji jadwal produksi. |

### T38–T39 · satu tugas publik di Chrome asli

H3 CLI, 9router → Flagship, profil Default. Chrome sudah berjalan tanpa jendela. Instruksi baca biasa tanpa nama alat: judul, kalimat pertama dan teks tautan utama di example.org. Hasil benar, dua panggilan `original_chrome` berhasil, pembacaan lewat DOM dengan status `verified`. Nol jendela sebelum dan sesudah. Tidak ada operasi klik, tangkapan layar atau aksesibilitas untuk membaca halaman.

| Revisi | Durasi buka / baca (detik) | Panggilan API | Token masuk / keluar / baca cache | Byte hasil empat alat |
|---|---:|---:|---:|---:|
| `663a13c` · satu giliran, 34,30 detik proses CLI | 7,296 / 0,136 | 5 | 37.842 / 227 / 2.827 | 18.318 |
| [`77a15b7`](#77a15b7--g5-belum-lulus) · pengamatan lama, tanpa permintaan teks tautan | 5,683 / 0,122 | 5 | 28.152 / 193 / 12.401 | 18.803 |

Durasi alat dihitung dari jarak pesan permintaan dan hasil H3. Kedua langkah pada sampel baru lebih lambat. Instruksi berbeda dan hanya satu putaran per revisi: tidak ada dasar menyimpulkan percepatan atau regresi umum, median, p95 atau perbandingan dingin/hangat. Tugas ini tidak membuktikan seluruh corpus V38, lima paket, lima tab, alur dari ponsel atau seluruh interaksi V39.

### T40 · pemakaian dan pemulihan

Ikuti [panduan penggunaan](../../README.md) serta [konfigurasi konektor](G4.md#konektor-privat-di-mode-independent). Untuk memeriksa profil uji: `hermes plugins validate <direktori-plugin>`, lalu `hermes original-chrome-engine status`. Gunakan satu penulis. Setelah tugas selesai, pasang kembali SHA awal dari sumber Git yang sama melalui pengelola Hermes tanpa mengembalikan ledger lama. [Prosedur pemulihan](#pemakaian-dan-pemulihan).

H3 kembali ke `2591725ac9798d4838f08c16c078ce8524e36726`. Hash konfigurasi dan metadata instalasi sama dengan sebelum uji. Inventaris tetap dua paket aktif, tiga versi, nol binding, peluncur dan referensi jadwal, tanpa ledger efek. Profil harian tidak diubah.

[Hasil kandidat](G5-663a13c.csv) untuk `python3 -B scripts/release_gate.py --results docs/prd-1.3/G5-663a13c.csv`. Kode keluar 2 menyatakan masih ada kesenjangan. `UNASSESSED` berarti tidak dinilai pada pin ini, bukan lulus atau pembatalan bukti lama. V40 parsial karena observasi G6 terpisah.

**Catatan versi.** [Status implementasi pada `0021130`](../../PRD-Original-Chrome/04-Backlog.md#status-kode-0021130) dan [kriteria aktif](../../PRD-Original-Chrome/05-Verifikasi.md) berada di repo ini. Laporan di bawah berlaku untuk revisi masing-masing. Publikasi cabang bukan pengujian ulang atau pemasangan ke Hermes harian.

## 6378203 · G5 belum lulus

Kandidat lokal MIT `6378203185f81508a67c940ff1a51a65897b4400`, pohon `0799a78cbf05a9bc27651978ddcdf311016b0283`. Perubahan sejak e950145 hanya di Live Browser dan uji terkait.

- **T40 · Artefak.** Terhadap B-Git b445451: 268 tambahan dan 25 perubahan. Terhadap B-Local f923cc99: 264 tambahan dan 22 perubahan. Tidak ada berkas dihapus. Dibanding fc719d0, 19 commit lokal mengubah 23 berkas. Pemeriksaan pola pada 392 berkas Git (5.608.583 byte) hanya menemukan jalur fiktif di tests/test_consent.py:341 dan contoh Bearer di tests/test_flagship_report.py:76, keduanya tidak berubah sejak fc719d0. Ini bukan bukti privasi runtime.
- **T35 · Android.** Pemeriksaan USB terkini: seluler tervalidasi tanpa VPN, Telegram 13.4.6 tidak bertanda debuggable, nol soket inspeksi WebView terlihat. Cache belum terverifikasi. Bukti [jejak sebelum skrip](G5.md#v35--kapan-jejak-pembuka-muncul-uji-9fc8fa2) berasal dari Chrome uji, bukan pengukuran cache Android. Tidak ada uji sandi nyata.
- **Batas G5.** Checklist aktif 04: 25 dari 44 pekerjaan hingga G5 dicentang. T21, T25–35, T38–40, T42–43 dan T46–47 masih terbuka. T41 hanya G6. Matriks 05 memuat 47 skenario aktif dan tiga yang ditarik. Hitungan arsip bukan hasil kandidat. Pengukuran lama lewat Chrome terisolasi tidak diulang karena metode tersebut bukan uji Hermes pada Chrome asli yang sudah hidup.

- **V50.** Pelepasan jendela saat gambar dikirim semula masih meneruskan asal dan gambar dengan status langsung. Kini galeri menghapus jendela dan pilihannya sebelum pengiriman. Regresi gagal sebelum perbaikan. Sesudahnya 48/48 tes Live Browser dan kontinuitas lulus, termasuk koneksi WebRTC lokal.
- **H3 Main d790f951.** Instalasi Git 392/392 (5.608.583 byte), validasi 15 pemeriksaan lulus dan tiga catatan. ChromeProvider mandiri dari instalasi, handler dan skema kedua alat native utuh. Empat tes terarah dari instalasi lulus. H3 kembali ke 2591725 (392/392), konfigurasi dan indeks paket sama, tanpa .env, gateway, job atau launcher uji. Tidak mengubah atau menguji R08, tidak mengaktifkan G6.
- **T30.** SDK H3, `hermes_sdk/commands.py:198–204,242–244,286–296`: masukan tersembunyi milik perintah CLI tanpa chat aktif. Terminal pemanggil bukan terminal proses plugin. Ini menjelaskan `interactive_terminal_required` pada #2023, bukan bukti tersedianya input privat saat sesi chat CLI aktif. V35 dan DNS kedua Mini App tetap belum terselesaikan. Tidak ada pengujian ulang tablet.

## e950145 · G5 belum lulus

Kandidat lokal MIT `e95014564b1c6f1673502e39c07ef2817974da6c`, pohon `80b36cda7360febc35650d02f837f36ea824d086`. Revisi sebelumnya `7882eb4eabce018a479246d42fb308a26c70dabf`, pohon `dd1d8030579fa6dc4e512a8ca62ef57f0230e292`.

- **T46–47 · 7882eb4.** WebRTC tidak lagi mengirim gambar lama bila sebuah aksi mendahului pengiriman. Kirim status menunggu tanpa asal atau isi gambar, lalu gambar terbaru. Regresi gagal sebelum perbaikan, 47/47 uji Live Browser dan kontinuitas lulus sesudahnya, termasuk dua peer WebRTC lokal.
- **T21 · e950145.** Resep bernama menerima `origin`, `recipe`, `steps` tanpa mewajibkan pengulangan atribut langkah di tingkat atas. Format lama tetap diterima. Bukti terkini, asal dan varian tiap langkah tetap diperiksa. Regresi gagal sebelum perbaikan, 70/70 uji lulus sesudahnya, termasuk penolakan lintas asal sebelum aksi.
- **Instalasi H3 Main d790f951.** Git lokal masing-masing 392/392 berkas (5.605.629 dan 5.606.534 byte); tiap revisi lolos 15 pemeriksaan dengan tiga catatan. Uji terarah dari instalasi masing-masing 6/6 dan 4/4. ChromeProvider mandiri; handler dan skema browser_exec dan browser_vault utuh. Seusai tiap rangkaian H3 kembali ke 2591725 (392/392), konfigurasi dan indeks semula, tanpa .env, gateway, job atau launcher uji. R08 tidak disentuh atau diuji ulang. Tidak ada aktivasi harian.

**V20/V38/V39.** Enam sesi Hermes H3, 9Router → Flagship, prompt yang sama (SHA-256 awal `637edbf02132`), Chrome asli Default, satu tab, jendela 0 → 1 → 0 tiap sesi. Alur IANA: Example Domains → Domains → Numbers. Angka berasal dari pesan di state.db H3.

| Revisi | Pesan | Detik | API | Token masuk/keluar/cache dibaca | Byte keluaran alat | Hasil |
|---|---|---:|---:|---:|---:|---|
| 7882eb4 | 2217–2230 | 39,00 | 7 | 33648/335/25036 | 18585 | Dua aksi DOM terverifikasi, dua kandidat |
| 7882eb4 | 2231–2244 | 27,91 | 7 | 26088/342/32855 | 18813 | Dua kontrol aktif, resep siap |
| 7882eb4 | 2245–2256 | 26,51 | 6 | 24353/338/26615 | 19880 | #2254 invalid_intent sebelum aksi resep |
| e950145 | 2257–2268 | 31,61 | 6 | 20580/350/30426 | 19909 | Resep 2/2, aksi 0,889 detik |
| e950145 | 2269–2280 | 25,56 | 6 | 20548/348/30426 | 19909 | Resep 2/2, aksi 0,776 detik |
| e950145 | 2281–2292 | 26,12 | 6 | 20568/353/30426 | 19909 | Resep 2/2, aksi 0,927 detik |

Pada e950145, ketiga sesi memakai satu panggilan resep per sesi (6/6 langkah, median sesi 26,12 detik). Hitungan penggunaan tiap kontrol naik dari 2 ke 5. Hanya satu tugas; awal dingin berbeda revisi. Tidak membuktikan percepatan atau kelulusan penuh V38.

Rincian 19.909 byte per sesi pada e950145: deskripsi alat 14.666, profil 1.221, buka 200, katalog 3.721, hasil resep 101. Dua hasil aksi DOM pada sesi pertama 7882eb4 berjumlah 214 byte. Satu hasil resep lebih kecil, tetapi total keluaran alat per sesi justru lebih besar.

**V29/V35/V48–50.** Tablet USB SM-X135G, Telegram 13.4.6, WebView 159.0.8154.107, data seluler tervalidasi tanpa VPN. Dua Quick Tunnel sementara terdaftar tetapi Mac gagal menerjemahkan kedua nama (getaddrinfo 8, termasuk setelah 65 detik); tablet: unknown host. Keduanya dihentikan sebelum pengujian HTTPS atau Mini App. Tidak ada data privat dikirim. Temuan penanda pembuka di Chrome sebelum skrip bukan sandi dan bukan bukti WebView Android. Penyimpanan privat WebView belum terverifikasi.

## 7ac12c5 · G5 belum lulus

Kandidat lokal `7ac12c54a510ee63cb8c2a5dde5dc4313d814a2d`, pohon `40bcf006ebae6a0eaec5e17276e3254661e8c327`, MIT. Sejak 923c8ea hanya kanal Desktop, status formulir dan dua berkas uji.

- **T30/T31/T43.** Saat pemeriksaan akhir tujuan belum kembali, menutup tampilan privat Desktop semula masih bisa menghasilkan `used`. Tenggat yang lewat juga masih melaporkan `processing`. Kedua regresi kini lulus: batal atau kedaluwarsa sebelum pengiriman; hasil aksi yang sudah dikirim tidak ditimpa. Dari sumber: 53/53 (`test_desktop_view`, `test_private_channels`, `test_exchange`). Bukan uji Desktop atau WebView nyata.
- **H3 Main d790f951.** Instalasi resmi dari Git lokal 392/392 (5.603.982 byte), validasi 15/15 dengan tiga catatan. ChromeProvider independent; handler dan skema browser_exec serta browser_vault utuh. Empat tes terarah dari instalasi lulus. H3 kembali ke 2591725 (392/392), konfigurasi dan indeks paket semula, tanpa .env, gateway, job atau launcher uji.
- **Batas.** V35 tetap gagal pada penanda pembuka sebelum skrip, bukan temuan sandi. Tidak ada perangkat pada `adb devices -l`. DNS publik kedua Mini App dan alur privat nyata belum terbukti. Bukti browser di bawah milik 923c8ea, bukan pin ini. Tanpa perubahan atau uji ulang R08 dan tanpa aktivasi harian.

## 923c8ea · G5 belum lulus

Kandidat lokal `923c8eace87a75511f5d9ad28720cb7f22c58883`, pohon `a23b672a3c0091f67da30090bf1bbae48c0a9229`, MIT. Sejak 068a5f5 hanya exchange dan uji terkait. Lihat/salin saat sumber lambat: pembatalan, tenggat server dan kedaluwarsa formulir semula membiarkan permintaan dalam status processing. Keenam kasus kini berakhir tepat waktu tanpa menampilkan atau menyalin nilai. Penulisan yang sudah dikirim tetap melaporkan hasil penyedia.

Uji komponen dari sumber 44/44. H3 Main d790f951: instalasi dari Git lokal 392/392 (5.602.076 byte), validasi 15/15 dengan tiga catatan, ChromeProvider independent, alat bawaan tetap utuh. Empat uji terarah dari instalasi lulus. H3 kembali ke 2591725 (392/392), konfigurasi dan indeks paket identik, tanpa .env atau job uji. Bukan bukti kanal atau penyedia nyata. V35 tetap gagal; tanpa aktivasi harian.

**V20/V38/V39 · IANA, H3 CLI dan 9Router → Flagship.** Chrome asli PID 461, Default, satu tab, 0 → 1 → 0 jendela per giliran. Kontrol Root Zone Management yang sudah ada terverifikasi 3/3 lewat katalog (8 → 11 keberhasilan). Waktu dari proses CLI sampai keluar, octet hasil alat dari pesan H3; bukan estimasi total konteks model.

| Pesan H3 | Detik | Panggilan API | Token masuk / keluar / baca cache | Byte hasil alat | Hasil |
|---|---:|---:|---:|---:|---|
| 2167–2182 | 40,23 | 8 | 38928 / 406 / 32415 | 19902 | Label kedua singkat: no_control, tidak diklik |
| 2183–2196 | 27,14 | 7 | 30861 / 362 / 25009 | 15605 | Baca terarah: Root Zone Database terdapat dalam deskripsi tautan Top-level Domains |
| 2197–2216 | 35,67 | 9 | 40952 / 571 / 39331 | 19565 | Label lengkap: outcome_unknown pada aksi kedua, engine_lost saat inspeksi |

Tidak mengulang aksi yang hasilnya belum pasti. Tidak ada resep IANA baru. Tiga instruksi berbeda, bukan seri dingin/hangat yang sebanding. Belum ada bukti penghematan V38 atau keberhasilan dua langkah. H3 dipulihkan tanpa menghapus pembelajaran.

## 068a5f5 · G5 belum lulus

Kandidat lokal `068a5f5ed8ecf135b12431fdd2b0ac877665f6cf`, pohon `597b05180be9f802f531b6423f06bd208208c89e`, MIT. Sejak 495b54f hanya dua modul dan regresinya.

- **fe9b709 · Live Browser.** Gambar antrean, gambar saat konfirmasi penerimaan dan tangkapan tab latar tidak boleh mewakili keadaan setelah aksi agent berikutnya. Ketiga kasus gagal sebelum perbaikan. Komponen Live dan kontinuitas dari sumber: 46/46.
- **068a5f5 · Formulir privat.** Pembatalan oleh pemilik saat pemeriksaan terakhir tujuan semula ditolak. Kini isian batal sebelum dikirim tanpa mengubah hasil tindakan yang sudah dikirim. Komponen kanal dan pengelolaan dari sumber: 38/38.
- **H3 Main d790f951.** Instalasi Git lokal 392/392 (5.599.629 byte), validasi 15/15 dengan tiga catatan. ChromeProvider independent dimuat dari instalasi; handler dan skema kedua alat native tetap. Pemeriksaan terarah dari instalasi 23/23, termasuk identitas dan regresi di atas, bukan 23 uji tambahan yang seluruhnya unik. H3 kembali ke 2591725 (392/392), konfigurasi dan indeks paket sama, tanpa .env, job, launcher atau gateway uji aktif.
- **V38.** Perbandingan `tests/catalog_inputs.py` dengan 5e47a2b, tiga kelompok alat × tiga konteks kanal: native sama. Di dua kelompok mandiri, skema awal sama tetapi panduan, hasil pencarian profil dan deskripsi alat berbeda. Tidak membawa skor 90/90 historis ke kandidat. Tanpa model, Chrome atau Telegram pada revisi ini. V35 tetap gagal pada penanda peluncuran WebView, bukan temuan sandi. G6 tidak dijalankan.

## 495b54f · G5 belum lulus

Kandidat lokal `495b54f1b799598153f34e3d966fbab575cf8423`, pohon `6d43e3b526a9dbb2e19a8369c34f8f6efd562cbc`. Perubahan sejak 77a15b7 hanya di job_worker dan uji: koneksi model terputus atau JSON tidak valid dilaporkan sebagai `model_unavailable`.

- **H3 Main d790f951.** Pemasangan Git lokal cocok 392/392 (5.596.035 byte), ChromeProvider independent, validasi 15/15 dengan tiga catatan, 30/30 uji job dan otomasi lulus. H1, H2 dan H4: hanya regresi port model luring (1/1 per host), bukan instalasi ulang.
- **Threads 7.5, Chrome asli, CLI 1.0.12.** H3 #2091–2110 memeriksa dua profil. Pembacaan awal tanpa draf. #2137–2166: satu DM uji dikirim dan diverifikasi. Pada penerima, `draf_balasan` membaca satu perubahan dan membuat satu draf lokal untuk pengirim yang benar, jawaban 12, tanpa balasan keluar. Rute 9Router → Flagship; jumlah panggilan model tidak terukur. Job dipanggil lewat scheduler tanpa jadwal aktif. Jendela diminimalkan sekitar detik 6,6 dan pulih otomatis sekitar detik 10,2. Hasil akhir setelah pemulihan bukan bukti bahwa draf selesai saat diminimalkan.
- **Pemulihan.** Kunci sementara dan artefak job uji dihapus. Sidik konfigurasi serta indeks paket kembali sama, nol job, launcher dan jadwal uji. H3 kembali ke 2591725 (392/392), tanpa jendela uji tersisa. V35 tetap gagal. Tidak ada aktivasi harian.

## 77a15b7 · G5 belum lulus

Kandidat lokal `77a15b79eb7614b78b8ae01b9256d925a7d83470`, pohon `b6ebc1695563d4ff355d9441e6b70056029a4651`, MIT. Sejak fc719d0: 6 berkas produk dan 8 pengujian. B-Git b445451: +268, 25 berubah; B-Local f923cc99: +264, 22 berubah. Tidak ada berkas dihapus. Pemeriksaan pola jalur, token, kunci dan NUL pada 392 berkas hanya menandai contoh lama di tests/test_consent.py. Bukan bukti V35.

- **H3 Main d790f951.** Pengelola resmi memasang SHA dari Git lokal. 392/392 berkas cocok (5.595.316 byte), 15/15 validasi, tiga catatan. Peringatan dependensi host tetap. ChromeProvider dimuat dari instalasi dalam mode independent, handler dan skema browser_exec serta browser_vault tetap. Uji komponen 137 + 41 = 178 lulus. Sintaks JS Mini App Kredensial lulus.
- **H1 08a4f6f0, H2 5c38149c, H4 4f198968.** Masing-masing 6/6 regresi dari berkas kandidat terpasang: tenggat pilihan privat, status job terputus, hasil parsial, pemulihan jendela, pemeriksaan ulang tautan dan penggantian sambungan CDP. Bukan pemasangan atau uji Chrome pada tiga host ini.
- **Perbaikan.** 695f053: Live Browser mengabaikan gambar dari koneksi lama saat tab sama tersambung kembali. 0094294: status paket `interrupted` tidak lagi menjadi `unconfirmed`. 77a15b7: pilihan privat di Telegram berakhir sesuai tenggat semula tanpa membatalkan permintaan lain. Pengujian komponen mencakup Stop, pemeriksaan terlambat dan tawaran Google, bukan TOTP atau penyimpanan nyata. Tidak menguji ulang R08.
- **V38–V39.** H3 CLI 9Router → Flagship #2081–2090, instruksi baca G1/T08. Chrome asli PID 461, Default, 0 → 1 → 0 jendela, satu tab. Judul dan kalimat pertama example.org benar. Durasi respons alat open 5,683 dtk dan read_page 0,122 dtk. H3 mencatat 5 panggilan API, 28.152 token masuk, 193 keluar, 12.401 baca cache dan 18.803 byte hasil empat alat. Satu pengamatan, bukan median atau p95.
- **Lima tab, bukti terdahulu.** H3 Telegram 86a8134 #206–219 dan CLI 2ac9fc1 #1999–2018: lima pembukaan 5,177/0,819/0,755/1,608/0,795 vs 7,198/1,051/0,843/0,950/0,963 detik; total 9,154 vs 11,005 detik, 834 vs 1.003 byte hasil lima alat. Inspeksi tab kedua 0,047 vs 0,077 detik. CLI: 10 panggilan API; sesi Telegram memuat 30 pesan pengguna sehingga total sesi tidak boleh diatribusikan ke satu tugas. Beda kanal, proses dan revisi, satu giliran tiap kondisi; bukan pembandingan hangat/dingin.
- **Pemulihan.** Gateway sesi uji dihentikan sesudah nol agent aktif. H3 dan sumber instalasi lokal kembali ke 2591725 (392/392), sidik konfigurasi identik, Threads 7.5 dan YouTube 1.1 tetap, nol binding, launcher dan referensi jadwal. Tidak ada pemasangan harian.

V35 tetap gagal pada penanda pembuka sebelum skrip; cache WebView Android belum terukur. T28: hanya metadata ekstensi Authenticator 8.0.1, tidak membaca OTP. DNS publik kedua Mini App, pemakaian lintas kanal dan penyedia, login/daftar, hasil situs, chatbot, tablet pada SHA ini dan perbandingan V38 belum terbukti lengkap. G6 tidak dijalankan.

## 8f7aba5 · T21, V06/V20/V39 parsial

H3 Main d790f951, kandidat lokal `8f7aba590b4f5bfdf9ef1628610f355b0228f079`, pohon `ef743ab9e9859c2af8ed1ccbf441577b3c6a3759`. Uji komponen job dan resolver 43/43. Instalasi resmi 392/392, provider mandiri dari instalasi, handler dan skema kedua alat bawaan tetap.

Threads 7.5, Profile 9, job kode `pantau_pesan` via scheduler Hermes tanpa agent model. 6f7f141 memperjelas `partial` menjadi penyebab per daftar. 4029b97 menampilkan tautan yang terpotong, tetapi navigasi belum terverifikasi. Pada jendela diminimalkan, titik DOM sudah tepat tetapi tidak ada frame baru dalam 800 ms. 8f7aba5 menunggu frame sebelum klik, memulihkan hanya jendela tugas yang diminimalkan bila perlu, lalu memeriksa ulang sasaran.

Chrome PID 461, jendela 1782433280 diminimalkan pada 6,62 detik, pulih pada 10,18. Selesai 11,95 detik: inbox `ok` (1 teramati, 0 berubah), requests `ok` (0 teramati, baseline baru), satu baseline per daftar. Tidak mengirim balasan atau mengaktifkan jadwal. Bukan bukti chatbot, pemicu jadwal atau V35. Jendela 0 → 1 → 0, indeks paket kembali identik, 0 binding/launcher/jadwal. H3 kembali ke 2591725 (392/392), konfigurasi tetap. G5 belum lulus.

## d9d9192 · matriks T36 dan bukti G5

Kandidat lokal `d9d919242c3b64da76f1e896ddf67551e5cf57e3`, pohon `71f86973f10fee01ee5ac70fda289a66da566ba1`. Sejak fc719d0: empat modul privat/Live dan lima berkas uji. Lisensi dan versi tetap.

| Pin / lingkup | Terverifikasi | Batas bukti |
|---|---|---|
| H3 Main d790f951 · Hermes 1.0.6 | Instalasi Git resmi 392/392 (5.585.223 byte), validasi 15/15 dengan tiga catatan. ChromeProvider independent dimuat dari instalasi, handler dan skema browser_exec serta browser_vault tetap. 96/96 uji komponen, termasuk sembilan uji Live Browser. | Peringatan host ffmpeg, node, npm, pnpm dan ripgrep masih ada. Bukan klaim Main setelah pin ini. |
| H1 Main 08a4f6f0, H2 Main 5c38149c, H4 target 4f198968 · Hermes 1.0.6 | Masing-masing 87/87 uji komponen private_identity, exchange, private_channels dan receipt dari berkas kandidat terpasang. Total H1–H4 357/357. | Bukan pemasangan atau uji Chrome baru pada ketiga pin tersebut. |
| B-Git b445451 / B-Local f923cc99 | +268 diubah 25 / +264 diubah 22, tanpa penghapusan. Pemindaian pola jalur lokal, token, kunci dan NUL hanya cocok dengan jalur fiktif di tests/test_consent.py. | Bukan bukti kesetaraan runtime atau V35. |
| V02 / T21 · 2ac9fc1 | Runtime Browser Use CLI 1.0.12 resmi, Harness 0.1.16, 47/47 uji paket, langkah dan job tanpa impor Hermes atau kunci model. | Bukan uji DOM, paket dan job nyata mandiri sekaligus. H3 tanpa monitor atau jadwal aktif; chatbot dan job saat minimize belum terbukti. |
| V03–V04 / V36 · bukti per revisi | [G1](G1.md) b04d68e mode native dan mandiri. [G2](G2.md) 05f960c H4 → H3 dan CLI 1.0.11 → 1.0.12, de10ace dependensi dan instalasi terputus, 9cf6714 H2 → H3 saat tugas aktif, 6c4bed1 CLI 1.0.12 → 1.0.11 → 1.0.12 melalui relay, 2628241 Peekaboo 4.11.1 → 4.11.0 → 4.11.1. | Bukan pengulangan seluruh siklus pada d9d9192. Windows dilewati. |

**T29–T35 / T46–T47.** 093a524 menjaga baris hasil tempel. 2ac9fc1 menyembunyikan pilihan saat WebView di latar. d9dd9b1 memeriksa kembali dokumen sebelum penerbitan: nol pemanggilan bila sudah dibatalkan. 72696fe membuang gambar lama saat A → B → A. d9d9192 menolak halaman formulir lama setelah proses berubah. Pada kandidat terpasang, private_restart: tiga proses diputus dan HTTPS tersambung kembali tiga kali, satu penerimaan sah, nol penerimaan usang. receipt_restart: delapan penghentian, 16 pemeriksaan proses baru, nol pengulangan efek. Tidak ada penanda di ruang uji yang diperiksa. Bukan uji hasil sekali tampil pada proyek nyata.

**T38–T39 · 2ac9fc1, H3 9router → Flagship.** Pesan 1999–2018. Chrome asli Default PID 461, satu jendela tugas (0 → 1 → 0), lima tab example.com, example.net, example.org, kernel.org dan IANA. Tujuh operasi mandiri sukses, kembali dan membaca kalimat pertama di tab kedua yang sama. Buka 7,198 / 1,051 / 0,843 / 0,950 / 0,963 detik, pindah 0,077, baca 0,138. Giliran 48,53 detik, 10 panggilan model, 51.326 token masuk, 513 keluar, sembilan pesan alat 19.806 byte. Tidak ada tarif aktual. Tugas satu situs fc719d0 tidak sebanding; median, p95 dan manfaat katalog lintas revisi belum terbukti.

**Batas T40.** V35 tetap gagal: penanda peluncuran WebView sebelum JavaScript. Pada 093a524 kedua tunnel uji terdaftar tetapi DNS gagal (getaddrinfo 8) sebelum HTTPS; tidak ada bukti seluler tanpa VPN atau TURN. T30 pada 2ac9fc1, pesan 2023: interactive_terminal_required dari gateway tanpa terminal, tidak ada nilai masuk. Belum ada bukti lengkap lintas kanal/penyedia, login, pendaftaran, OTP, hasil situs, popup dan kelanjutan tugas. R08 tetap beku. G5 belum lulus.

**Pemulihan.** H3 dan sumber Git uji kembali ke 2591725, 392/392 berkas sesuai, sidik konfigurasi sama. Threads 7.5 dan YouTube 1.1 aktif, nol job, monitor dan peluncur. Chrome PID 461 tetap hidup, nol jendela. Tidak ada perubahan Hermes harian.

## fc719d0 · TAHAN

Kandidat lokal `fc719d025da07950bae12f87a53fdd9ba192f227`, pohon `70b3a847dc43d9386ddc23e376a54a1e6ed1788b`. [Petunjuk penggunaan](../../README.md) · [Kontrak aktif](CONTRACT.md) · [Bukti G3](G3.md) · [Bukti G4](G4.md). Plugin 0.22.0, Hermes 1.0.6, Browser Use CLI 1.0.12 dan Browser Harness 0.1.16: MIT. aiortc 1.18.0: BSD-3-Clause.

| Lingkup | Hasil kandidat |
|---|---|
| T36 · H3 Main d790f951 | Pengelola plugin, Git lokal, SHA tepat. 392/392 berkas (5.579.706 byte), validasi 15/15 dengan 3 catatan. Provider terpasang, mode independent, handler dan skema browser_exec utuh. 190 tes komponen lulus, termasuk WebRTC lokal. Catatan host tentang ffmpeg, node, npm, pnpm dan ripgrep tetap ada. |
| H1 08a4f6f0, H2 5c38149c, H4 4f198968 | Pada setiap pin, dua regresi T31 dan T46–T47 lulus: balasan setelah penyelesaian manual dan pemindahan tab saat inspeksi. Bukan uji instalasi penuh di ketiga pin. |
| B-Git b445451 / B-Local f923cc99 | 268 tambahan dan 25 perubahan / 264 tambahan dan 22 perubahan, tanpa penghapusan berkas. Pemeriksaan nama, token, kunci privat dan NUL hanya menemukan jalur fiktif di tests/test_consent.py. Bukan bukti kesetaraan atau privasi runtime. |
| T37 · Latihan data | scripts/check_migration.py: untuk setiap baseline, switch, intent, performed, proof dan recorded pulih tanpa mengulang efek. Dua launcher, satu jeda, efek held tetap ada saat belum pasti. scripts/check_restore.py: 1 → 2 → 1 pada kedua baseline, dua versi tersimpan. Tidak menjalankan jadwal harian. |
| T39 · H3 CLI, 9router → Flagship | Pesan 1991–1998. Chrome asli Default PID 461, CDP 9222. Satu open example.org, satu read_page verified, judul Example Domain. Tidak ada submit. Agent tidak memanggil close_window: aksi itu milik chrome_profiles untuk jendela yang dipertahankan. Pemeriksaan di Mac membuktikan jendela biasa tertutup saat giliran selesai (0 → 1 → 0), CDP tugas terlepas, Chrome tetap hidup. |

**Pemulihan H3.** Pasang kembali SHA awal `2591725ac9798d4838f08c16c078ce8524e36726` lewat pengelola yang sama. Hasil 392/392; sidik konfigurasi sama, Threads 7.5 dan YouTube 1.1 aktif, nol job. Proses gateway khusus sesi uji sudah berhenti dan berkas PID hilang; status terakhir di gateway_state.json masih menyebut running.

**Batas keputusan T40.** V35 gagal pada bukti terdahulu: penanda peluncuran terlihat sebelum kode halaman berjalan, bukan temuan sandi pengguna. DNS publik kedua Mini App gagal pada uji seluler sebelumnya. Bukti perangkat melalui Tailscale tidak membuktikan jalur tanpa VPN. Belum ada bukti menyeluruh untuk T21 saat minimize, pertukaran privat semua kanal dan penyedia, konektor hasil situs nyata, TURN, serta perbandingan dingin/hangat dan biaya V38 pada kandidat ini. Tidak memakai data privat nyata, mengulang R08 atau menguji Windows. Belum memenuhi G5; tidak ada pemasangan harian.

## Riwayat kandidat

**TAHAN · cd99fe4 · pohon 3a9223b.** H3 Main d790f951 memuat handler terpasang mode independent. 383/383 berkas Git cocok (5.135.954 byte). Nol kecocokan pola token bot, ID bot uji, kunci privat PEM, direktori home lokal dan NUL. B-Git +259/modifikasi 23, B-Local +255/modifikasi 20, tanpa penghapusan. Lock 60/60 versi cocok, pip terpisah. Browser Use 1.0.12 dan Harness 0.1.16: MIT. Validasi resmi 15 pemeriksaan, 3 catatan. Host tetap melaporkan selisih ffmpeg, node, npm, pnpm dan ripgrep. Tidak ada instalasi tambahan.

Inventaris H3: enam paket aktif, tujuh origin, nol binding, peluncur dan referensi jadwal. Gateway uji berhenti. [Hasil per revisi](G5.md): V06 lulus di 86a8134, uji katalog lanjutan di 8dbf9b0 dan cd99fe4. Gerbang kandidat: 2 lulus, 39 parsial, 2 terhalang (Windows dilewati dan G6 di luar cakupan), 1 gagal (V35), kode keluar 2. Tidak memindahkan hasil antarrevisi atau menganggap pemindaian berkas sebagai bukti privasi penuh.

**TAHAN · da552fe · pohon e98ba80.** Pembaruan lokal H3 lewat pengelola resmi. 383/383 berkas Git cocok, 5.043.650 byte, semua blob biasa tanpa NUL. Lima kecocokan pola pada dokumentasi dan penguji: satu contoh host, tiga rujukan ke akhiran domain dan satu jalur pengguna fiktif. Tidak menemukan nilai akun pada kelimanya. Ini bukan audit V35. Dibanding B-Git: 259 tambahan dan 23 perubahan; B-Local: 255 tambahan dan 20 perubahan. Pohon contoh sama pada ketiganya.

H3 memuat satu handler mandiri dari instalasi kandidat dan memilih runtime yang benar. Validasi resmi OK, 15 pemeriksaan, 3 catatan. Pemeriksa instalasi host juga memperingatkan perbedaan ffmpeg, node, npm, pnpm dan ripgrep; tidak mengubah host. CPython 3.14.10, 60/60 versi paket cocok, pip terpisah. SHA-256 wheels.json: `e03ab7bd00910efec3551ae181c2af4d0121d25339940ed1c2a479f06757ef9a`. Metadata tiktoken memuat teks penuh, bukan hanya judul MIT License seperti di lock. fetch-use menyebut MIT tanpa nama berkas berisi “license”. Tidak mengubah artefak.

Uji komponen da552fe: 332/332 per pin H1–H4 dan 84/84 pemeriksaan tambahan pada H3 untuk inventaris, data paket, tindakan, pemantauan dan otomasi. Peringatan cleanup berasal dari kasus kegagalan di dalam suite, bukan bukti pembersihan Chrome nyata. [Latihan pemulihan, inventaris dan batas bukti](G5.md#v19v37--da552fe).

**TAHAN.** H3 Main `d790f951`, kandidat `cb68511`: 383/383 berkas cocok setelah pembaruan Git lokal melalui pengelola plugin. Validasi Hermes OK dengan catatan tentang mode kondisional, hook dan impor host lama. Runtime Browser Use CLI 1.0.12, Harness upstream 0.1.16. Pada H1 `08a4f6f0`, H2 `5c38149c`, H3 `d790f951` dan H4 `4f198968`, masing-masing 325 uji komponen terpilih lulus. Bukan seluruh suite atau pengujian browser empat host.

Bukti sebenarnya per revisi: [rute agen dan CLI](G1.md), [lima tab dan hambatan izin debugging](G2.md), [Keychain dari CLI](G5.md). V35 tetap gagal. Tidak ada pengujian ulang R08 atau Windows. Tidak ada izin aktivasi harian.

## Arsip kandidat sebelumnya

**TAHAN · H3 Main `d790f951`, kandidat `1f7937e`, pohon `e12293f4`.** 378/378 berkas cocok, 4.933.073 byte. Dibanding GitHub `b445451`: 254 tambahan, 23 berubah. Dibanding instalasi beku `f923cc99`: 250 tambahan, 20 berubah. Nol berkas dihapus. Validasi resmi 15/15, dua catatan lama (registrasi bersyarat dan impor peluncur). Di instalasi uji, 44/44 tes kode terarah:

```sh
python -B -m unittest tests/test_fixed_pipe.py tests/test_independent.py tests/test_action_envelope.py tests.test_private_channels.PrivateDispatch
```

[Bukti agen dan batasnya](G5.md#pengujian-agen--prd-131). Bukan pengulangan matriks penuh. V35 belum pulih; tidak ada aktivasi harian.

**Pemeriksaan 1f7937e.** Pohon contoh identik dengan kedua acuan. Seluruh 378 blob biasa sama dengan instalasi H3 dan tanpa byte NUL. Tiga kecocokan pola yang ditinjau: alamat contoh di docs/WINDOWS.md:38, jalur uji di tests/test_consent.py:341 serta URL yang sengaja ditolak di tests/test_independent.py:35. Tidak ditemukan artefak profil atau rahasia nyata dalam pola yang diperiksa. Runtime siap, 12/12 versi dan lisensi metadata cocok, catatan fetch-use tetap berlaku. Inventaris H3: enam versi aktif, tujuh origin, nol binding, peluncur dan referensi jadwal. Bukan inventaris harian.

**TAHAN · kandidat `34543c0`, pohon `a43d2ef1`.** 378/378 berkas, 4.920.657 byte, validasi H3 OK (15 pemeriksaan, 2 catatan). Dibanding `6759cec`, hanya pesan Mini App dan catatan pengujian berubah. Klon instalasi dangkal tidak memiliki `0132a8a`; pemeriksaan diff pada SHA yang sama di repo sumber tidak menunjukkan perubahan sejak pin itu pada plugin.py, native_auth.py atau startup.py. Ini tidak membuktikan seluruh V28. Gerbang tetap menahan G5 dan G6.

**TAHAN · PRD 1.3.1 · H3 Main `d790f951`, revisi `6759cec`, pohon `4bde5a39`.** Plugin terpasang di profil uji: 378/378 berkas cocok, 4.917.858 byte. Validasi Hermes: OK, 15 pemeriksaan dan 2 catatan. GitHub `b445451`: +254, 23 berubah; acuan terpasang `f923cc99`: +250, 20 berubah. Tidak ada berkas hilang. Empat pin host mendeklarasikan `register_telegram_handler` dan `post_message`; pengujian tombol langsung hanya di H3. [Bukti per kasus](G5.md#pengujian-agen--prd-131). Gerbang: 32/45 tugas, 35/47 lulus menurut cakupan masing-masing, 9 parsial, 2 terhalang, 1 gagal (V35). Bukan 35 uji nyata pada revisi ini.

## PRD 1.3.1 · pemeriksaan historis kandidat aaf201d di profil uji

Untuk revisi sesudah aaf201d, termasuk tombol Telegram, Jeda dan Stop, lihat [hasil per revisi](G5.md#pengujian-agen--prd-131). Pemeriksaan berkas di bawah tidak berlaku otomatis pada revisi berikutnya.

**TAHAN.** H3 Main `d790f951`, plugin `aaf201deb71d1b25f117cbe758ee674139533115`, pohon `e0f8f288c556ae0ff4502e449e952345da87ebd3`. Dibanding GitHub `b445451`: +254, 23 berubah, 0 dihapus. Dibanding instalasi beku `f923cc99`: +250, 20 berubah, 0 dihapus. Sejak `0132a8a`, satu-satunya perubahan Python adalah petunjuk pemakaian jendela, katalog dan bukti tunggu pada alat mandiri. Tidak mengubah atau menguji ulang dialog macOS.

Pengelola plugin resmi: 378/378 berkas cocok, 4.907.790 byte. Validasi CLI OK, 15 pemeriksaan, 2 catatan. Runtime `ready`, digest wheels.json tetap. Pemeriksaan terbatas berkas terpasang: tanpa symlink, byte NUL atau nama data runtime yang diperiksa; satu URL berkredensial adalah kasus penolakan di `tests/test_independent.py:35`. Ini bukan hasil V35. [Uji agen dan batas bukti per revisi](G5.md#pengujian-agen--prd-131). V35 gagal; V28, V39 dan panel Telegram belum lengkap. Belum ada keputusan aktivasi harian.

**TAHAN.** Ini bukti awal T40, bukan paket rilis, izin aktivasi atau bukti lulus V40. Identitas di bawah menunjuk pohon kode yang diperiksa, bukan HEAD yang terus bergerak. [Keputusan](G5.md) · [45 tugas](STATUS.md) · [47 skenario](VERIFICATION.md) · [batas harian](G6.md).

[Pemeriksaan 5e47a2b](#pemeriksaan-lanjutan-5e47a2b), [bf5d326](#pemeriksaan-lanjutan-bf5d326) dan [063c615](#pemeriksaan-lanjutan-063c615) mencatat pengujian ulang setelah perubahan produk. Bagian awal berikut tetap merujuk e9bf09c.

## Identitas dan selisih

| Komponen | Pin yang diperiksa |
|---|---|
| Plugin pengembangan | `e9bf09c1d8864b9b650d090ecfec33f5b3c29bf9`, pohon `ad5b17869817a92071896f193a8be9b9b97f31b4` |
| Site Extension GitHub | `b445451cc1a39193ed80f4ff2e770c1509bccda0` · 124 path; dibanding pin pengembangan +234, 23 berubah, 0 hilang |
| Instalasi saat pembekuan | `f923cc991db50f2e4d7890484430a7b9b88158b1` · 128 path; dibanding pin pengembangan +230, 19 berubah, 0 hilang |
| Kunci distribusi mesin | SHA-256 `12e371a521dea3757f5c35221fd1830eed00fdd636a62552bb3b5c6e22ca766d` · [wheels.json](../../original_engine/wheels.json) |

[Manifest](../../plugin.yaml): ID provider `original-chrome-default`, versi 0.22.0, manifest 2, API 1. Nama PRD bukan versi plugin. Nomor versi saja tidak membedakan dua acuan dan cabang ini. [G0](G0.md) merinci 18 perbedaan awal. Direktori contoh sama di ketiga pin. Tidak ada perubahan `native_auth.py` atau `startup.py` terhadap acuan terpasang; kesamaan berkas bukan bukti V28 atau kesetaraan semua jalur pemanggilan.

Perubahan produk: provider dan pengelolaan profil/sesi mengikat satu penulis; mesin lokal menggunakan Browser Harness; paket situs dan tugas terjadwal memakai versi serta identitas instalasi; katalog lokal terpisah dari paket sumber; input privat dan pemantauan dibatasi pada tugas. [Kontrak dua mode](CONTRACT.md) dan [matriks di bawah](#cakupan-bukti) membedakan implementasi dari dukungan yang sudah terbukti.

**Perbedaan bukti antar-revisi.** [Pemilihan alat V38](G5.md#v38-pada-revisi-pemeriksaan-editor) diukur pada `6e5a9d1`. Pemeriksaan awal editor lulus di sana, tetapi pengujian lanjutan menemukan tiga pembukaan menu setelah pencabutan izin. Pin produk di atas memperbaiki [pemeriksaan izin di worker](G3.md#pencabutan-izin-sebelum-langkah-langsung-dimulai). H1–H4: nol pembukaan terlambat dari 12 percobaan. Perbedaan kedua pin hanya pada dua modul eksekusi dan dua tes. Tidak ada pengukuran model baru untuk perbaikan worker.

## Lingkungan yang diperiksa

| Host terpisah | SHA sumber lab | Python | Uji editor di pin produk |
|---|---|---|---|
| H1 Main | `08a4f6f0e953b87625e6eac635aec308ae85237b` | 3.14.9 | Lulus |
| H2 Main | `5c38149c679e2622b1b9a791709168918ef584e9` | 3.14.9 | Lulus |
| H3 Main saat pembekuan | `d790f951673bc420ee17a1b6800f20334223b5e2` | 3.14.10 | Lulus |
| H4 rilis v1.1.1 | `4f19896848cf7d09d934ec99c12f1c2e6c7de6ec` | 3.14.10 | Lulus |

Pemeriksaan `oc-editor-verify-host-*`: pin dari catatan sumber masing-masing, modul Hermes berasal dari direktori yang sesuai. Tidak menyatakan keempatnya Main terbaru saat rilis. Pengujian editor di macOS menggunakan Google Chrome dengan data sementara, bukan akun nyata. S (tanpa Hermes): uji pengarah, katalog dan job pada [G3](G3.md). [Matriks lama G5](G5.md#t36--matriks-bukti) tidak dipindahkan sebagai hasil seluruh suite pada revisi ini.

**Lisensi dan runtime.** Plugin [MIT](../../LICENSE); masing-masing sumber host lab memuat MIT. `oc-editor-distribution` dan `oc-editor-deps`: status slot `ready`; 12/12 nama distribusi, versi dan lisensi dari metadata terpasang cocok dengan kunci, yang mencantumkan 15 alternatif wheel. Bukan uji semua platform. Pip 26.2.2 (MIT) adalah satu-satunya distribusi tambahan pada venv uji, tidak termasuk 12 pin. Tidak ada berkas wheel di pohon Git.

| Lisensi pada metadata | Komponen terkunci |
|---|---|
| MIT | anyio 4.16.0, browser-harness 0.1.16, cdp-use 1.4.5, fetch-use 0.4.0, h11 0.16.0 |
| BSD-3-Clause | httpcore 1.0.9, httpx 0.29.0, idna 3.22, websockets 15.0.1 |
| MPL-2.0 | certifi 2026.11.20 |
| MIT-CMU | pillow 13.0.0 |
| PSF-2.0 | typing-extensions 4.16.0 |

Pada 11/12 distribusi ada path berisi `license` dalam daftar berkas terpasang. Pada fetch-use 0.4.0 tidak ada nama berkas berisi license, notice atau copying. Label MIT berasal dari metadata, bukan verifikasi teks pemberitahuan untuk redistribusi.

## Cakupan bukti

Rujukan V di bawah menunjuk [bukti per skenario](VERIFICATION.md). Uji lama tetap terikat pada pin dan perangkat masing-masing. Kolom kanan bukan persetujuan rilis.

| Syarat | Skenario | Yang terbukti atau masih kurang |
|---|---|---|
| R01 · P0 | V01, V03, V04 | Dua acuan, registrasi dan pemilihan alat di Main; ulangi siklus plugin pada pin final. |
| R02 · P0 | V02, V03, V36 | Runtime terpisah, lifecycle mandiri, perpindahan versi dan rollback di lab. |
| R03 · P0 | V05–V10 | Kepemilikan, profil dan cleanup teruji; startup Chrome yang sebelumnya tertutup belum lengkap. Windows dilewati sesuai keputusan Dani. |
| R04 · P0 | V11–V14 | Alur otomasi, kontrol, DOM, konflik, rekonsiliasi; [baca editor](G3.md#memeriksa-kesiapan-editor-tanpa-memilih-berkas) tidak memilih berkas. |
| R05 · P1 | V15–V18 | Pembelajaran, varian, perbaikan dan pencabutan pada korpus uji. |
| R06 · P0 | V19–V22 | Format 1/2, job, binding, model terpisah dan pause di lab; bukan pengaktifan jadwal harian. |
| R07 · P0 | V08, V14, V23–V24 | Konflik penulis, ACK terlambat, efek tertahan dan pemulihan setelah interupsi diuji. |
| R08 · P0 | V25–V28 | Pengisian dan verifikasi pada situs uji; bukti akun, provider nyata serta kesetaraan V28 belum lengkap. |
| R09 · P1 | V29–V31 | Uji kanal terisolasi dan panel HP, belum semua pilihan formulir dan Mac offline dari HP. |
| R10 · P1 | V32–V34 | Tujuan nonlogin dan bukti penyimpanan pada data uji, bukan rahasia pengguna. |
| R11 · P0 | V30, V34–V35 | **V35 gagal:** tanda tangan peluncuran uji ada di profil Chrome bahkan sebelum skrip klien. Bukan bukti bahwa isian pengguna ditemukan atau WebView HP berperilaku sama. |
| R12 · P0 | V36–V40 | Uji pemulihan dan pengukuran di lab. [V38 pada 5e47a2b](G5.md#hasil-90-kasus-flagship-pada-5e47a2b): 90 pilihan sesuai mode. Bukan pengukuran tanpa interupsi atau bukti biaya total. Lima paket pada akun nyata, kanal dan masa observasi belum lengkap. |
| R13 · P0 | V41–V42 | Pada pin awal, popup situs dan permukaan tertentu teruji. Bukti [Google Save dan Update](G4.md#simpan-dan-perbarui-di-google-password-manager) baru ada setelahnya, pada 758eba7. |
| R14 · P1 | V43–V47 | Jeda, Resume, Stop dan serah terima di lab. [6ed21a0](G5.md#regresi-sambung-ulang-saat-menunggu): koreksi pemulihan Stop sesudah arsip 5e47a2b. [Panel HP](G4.md#panel-lima-tab-di-telegram-hp) bukan bukti seluruh interaksi fisik. |

## Pemakaian dan pemulihan

Pada instalasi **uji** yang sudah disiapkan, periksa slot dengan `hermes original-chrome-engine status`. Mode bawaan pengembangan adalah `native`; mode mandiri yang sudah dipilih pada profil uji memakai `original_chrome` dan runtime eksplisit. Mulai dari `open`, periksa `capabilities`, lalu gunakan `act` untuk maksud yang sama pada tab tugas. [Kontrak pemeriksaan editor](G3.md#memeriksa-kesiapan-editor-tanpa-memilih-berkas) terpisah dari persiapan, unggahan dan publikasi. Lihat [perintah uji](TESTING.md) untuk bukti tiap tahap. Tidak ada instruksi aktivasi harian dalam berkas ini.

Jika ada regresi: tahan pekerjaan dan input baru, cabut izin sementara, rekonsiliasi efek yang sudah dikirim, pastikan penulis lama sudah berhenti. Pasangkan kembali revisi plugin, slot dengan kunci yang cocok dan pemetaan sebelumnya. Pertahankan ledger terbaru, posisi monitor, ID, pause dan efek held. Jangan memulihkan snapshot yang menghapus perubahan sah atau mengulang pengiriman. Bandingkan [inventaris](G0.md) dan [latihan pemulihan](G5.md) sebelum melepas penahanan. [G6](G6.md) tetap memerlukan keputusan terpisah dan pengamatan nyata sejak aktivasi.

## Pemeriksaan artefak sumber

Pohon produk di atas: 358 blob biasa, 4.493.704 byte, tanpa symlink atau berkas dengan byte NUL. Tidak ada salinan profil, log, basis data, berkas sesi, kunci atau arsip yang teridentifikasi dari nama yang diperiksa. Pencocokan pola token bot, header Bearer, private key PEM, kredensial URL dan peluncuran Mini App panjang tidak menemukan nilai. Tiga kecocokan pola path/jaringan ditinjau: hostname contoh pada `docs/WINDOWS.md:38`, HOME lab di `docs/prd-1.3/TESTING.md:28`, dan path sintetis pada `tests/test_consent.py:341`. Pemeriksaan terbatas ini bukan bukti nol kebocoran pada seluruh artefak atau seluruh sink V35. Belum ada bundle rilis yang disahkan.

**Yang belum dapat diputuskan:** integrasi final di pin rilis, seluruh kasus parsial/terhalang, jejak V35 dan keputusan aktivasi. Jalankan pemeriksa hanya-baca `python3 -B scripts/release_gate.py` terhadap catatan terbaru; exit 2 berarti tahan. Pembuatan catatan ini tidak mencentang T40 atau T41.

## Pemeriksaan lanjutan 063c615

**TAHAN · T40.** Revisi `063c615f46421b89c34d821eccc7bf649645cf42`, pohon `aa16614edccdac168cc99b8e8fe69fefbc4485bf`. Dibanding e9bf09c, berubah tujuh berkas produk: integrasi alat, pengiriman job, pengarah, pengelolaan tugas, panel dan formulir privat. [Bukti H1–H4 dan mandiri](G5.md#regresi-dan-pemulihan-pada-063c615) menggunakan pin host di atas, bukan klaim atas Main terbaru.

| Acuan | Ditambah | Diubah | Dihapus |
|---|---:|---:|---:|
| GitHub b445451 | 239 | 23 | 0 |
| Instalasi beku f923cc99 | 235 | 19 | 0 |

Pohon contoh sama pada ketiga revisi. `plugin.yaml`, modul distribusi dan kunci mesin tidak berubah sejak e9bf09c. Slot uji siap; 12/12 versi dan lisensi metadata cocok, catatan fetch-use di atas tetap berlaku. Pemeriksaan 363 blob biasa (4.596.397 byte) memakai pola yang sama. Hanya tiga berkas contoh di atas yang cocok untuk path atau jaringan; tidak ditemukan pola rahasia, artefak terlarang atau byte NUL. Ini pemeriksaan kode sumber, bukan berkas sesi runtime.

**Keputusan:** 889/889 tes per host, pembaruan plugin H3/H4, 10/10 pemulihan setelah interupsi dan 8/8 pengujian jadwal berhasil. Jejak tanda tangan peluncuran uji di Chrome [tetap menjadi kegagalan V35](G5.md#jejak-pembuka-panel-setelah-kedaluwarsa). Tidak ada perubahan kriteria, bukti HP tambahan, persetujuan rilis atau aktivasi harian.

## Pemeriksaan lanjutan bf5d326

**TAHAN · T40.** Revisi `bf5d32674528367f616a49c0d6a6d35ab6c51534`, pohon `6c72308a18015bc4546f3d253b0eba2d93c261db`. Dibanding 063c615 ada sembilan berkas produk dengan perubahan: pilihan eksplisit [Simpan atau Perbarui Google](G4.md#simpan-dan-perbarui-di-google-password-manager), tujuan pengiriman dan akun OTP, hubungan tawaran Chrome dengan jendela, penerbitan akses, Stop dan umur pratinjau Mini App. Tidak ada perubahan pada manifest plugin, lisensi plugin, kunci mesin atau paket contoh. Pemeriksaan terhadap instalasi beku mengonfirmasi tiga berkas asli yang disebut di atas tetap identik.

| Acuan | Ditambah | Diubah | Dihapus |
|---|---:|---:|---:|
| GitHub b445451 | 247 | 23 | 0 |
| Instalasi beku f923cc99 | 243 | 19 | 0 |

`oc-bf5d326-artifact`: 371 berkas biasa, 4.757.311 byte. Pemeriksaan nama dan pola di atas hanya menemukan kembali tiga contoh yang sama. Tidak ada byte NUL, symlink, artefak profil atau kecocokan pola rahasia yang diperiksa. `oc-bf5d326-deps`: slot siap, 12/12 versi dan label lisensi sesuai, satu distribusi tambahan pip. Keterbatasan pemberitahuan fetch-use tetap ada. Ini bukan audit seluruh data runtime.

[Regresi, pemulihan dan selisih katalog](G5.md#pemeriksaan-lintas-versi-bf5d326) terikat pada empat host lab, bukan Main terbaru saat rilis. R08 dan R13 memiliki tambahan bukti untuk penanda Google dan OTP di profil uji, bukan akun nyata atau kesetaraan semua provider. R14 belum lengkap di HP. [R11 gagal](G5.md#regresi-umur-pratinjau) meski nilai isian tidak ditemukan dalam sampel. T40 dan T41 belum lulus. Tidak ada bundle rilis, aktivasi harian atau perubahan jadwal.

## Pemeriksaan lanjutan 5e47a2b

**TAHAN · T40.** Revisi `5e47a2b3b407fe643e77548d8be4fb5c725fc75d`, pohon `112c51a243f44ded191c53366fa212053bd6f887`. Dibanding bf5d326, tiga berkas produk berubah: [tujuan formulir](G4.md#akun-otp-dan-nama-kolom-saat-menunggu), [hubungan panel dengan formulir](G4.md#formulir-privat-di-panel) dan [Stop ketika langkah belum dijawab](G4.md#stop-saat-menunggu-langkah-ambil-alih). Manifest, lisensi plugin, kunci mesin dan kode distribusi tetap. Direktori contoh sama pada kandidat dan kedua acuan. Tiga berkas asli Chrome yang diperiksa di atas tetap identik dengan acuan terpasang.

| Sumber yang dibandingkan | Berkas ekspor cocok dengan Git | Ditambah pada 5e47a2b | Diubah | Dihapus |
|---|---:|---:|---:|---:|
| GitHub b445451 | 124/124 | 249 | 23 | 0 |
| Instalasi beku f923cc99 | 128/128 | 245 | 19 | 0 |
| Kandidat 5e47a2b | 373/373 | — | — | — |

Ekspor sumber lokal, bukan instalasi atau bundel untuk disebar. Total 4.815.907 byte, hasil [pemindaian](G5.md#regresi-stop-saat-ambil-alih) terbatas pada nama dan pola yang diperiksa. Slot mesin siap, 12/12 versi dan label lisensi sesuai kunci. Catatan fetch-use di atas tetap berlaku. Dependensi plugin pada keempat host lab: psutil 7.2.2 dan websockets 15.0.1. Tidak ada pemasangan atau unduhan pada pemeriksaan ini.

[Pemulihan dan integrasi](G5.md#pengujian-dari-arsip-5e47a2b) · [reproduksi](TESTING.md#t40--arsip-5e47a2b). Pada keempat pin lab pengujian ini memuat plugin dari salinan ekspor tanpa direktori Git. Ini berbeda dari siklus pembaruan pengelola plugin yang terakhir diukur pada bf5d326. V35 tetap gagal. Pengujian Windows dilewati sesuai arahan pemilik, V28 dan pengujian perangkat serta akun nyata belum lengkap. Belum ada persetujuan aktivasi harian atau bukti observasi G6.
