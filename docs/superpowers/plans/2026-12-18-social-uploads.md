# Unggah konten ke lima platform dari Chrome asli

18 Desember 2026 · Rencana dan hasil uji · `codex/chrome-site-extensions` · [PRD ekstensi per situs](../specs/2026-12-16-site-extensions-design.md#adaptasi-dari-repositori-lain)

Pengguna meminta Facebook, Instagram, Threads, TikTok, YouTube, YouTube Studio dan TikTok Studio. **Tujuh tujuan tersebut dapat dilayani lima paket.** Paket harian memakai [Threads 7.5](2026-12-17-browser-first.md#pemasangan-b5-dan-threads-75), [TikTok 1.1 dan YouTube 1.1](#perbaikan-setelah-publikasi), [Instagram 1.0](#instagram-10-dan-facebook-10) dan [Facebook 1.1](#facebook-11-setelah-uji-unggah-nyata). Riwayat pengujian awal mencakup [TikTok 1.0](#hasil-tiktok-10), [YouTube 1.0](#hasil-youtube-10) dan [Threads 7.3](#hasil-threads-73). Persiapan video beserta keterangannya dan lampiran media sudah diuji secara lokal. [Uji unggah nyata di Threads](#uji-unggah-nyata-di-threads) mencapai pratinjau dan respons HTTP 200 tanpa publikasi. Pada [permintaan publikasi berikutnya](#publikasi-di-lima-platform), satu video terverifikasi publik di kelima platform melalui Chrome asli. Sebagian langkah masih memerlukan interaksi DOM oleh Hermes.

## Riset awal di Chrome

Hermes 1.0.6 dan plugin [`3012509`](https://github.com/dhansxd/hermes-original-chrome-cdp/commit/30125094c08305a6393779608c39add4e52caeb2) di macOS. Dua profil Chrome asli dipilih bergantian melalui `chrome_profiles`. Semua pemeriksaan memakai `browser_exec` pada jendela tugas sendiri. Profil A adalah bawaan Hermes dan profil B adalah pilihan pengguna untuk pengujian Threads. Hanya profil B membuka Threads.

| Paket usulan | Hasil pemeriksaan dan batasnya |
|---|---|
| `tiktok` | Pada B, [unggah dari TikTok](https://www.tiktok.com/upload) dan [TikTok Studio](https://www.tiktok.com/tiktokstudio/upload) sama-sama berakhir di `www.tiktok.com/tiktokstudio/upload`. Ditemukan satu input berkas yang menerima video. A diarahkan ke halaman login lewat kedua jalur. [TikTok menerangkan akses Studio di desktop](https://newsroom.tiktok.com/helping-creators-bring-creativity-to-life-with-tiktok-studio?lang=en). |
| `youtube` | Pada B, [unggah dari YouTube](https://www.youtube.com/upload) membuka halaman kanal di `studio.youtube.com` dengan satu input di dialog unggah. [Beranda Studio](https://studio.youtube.com/) membuka dasbor kanal tanpa dialog. Pada A, keduanya kembali ke beranda YouTube. Jalur lain melalui Buat lalu Upload video dijelaskan dalam [panduan YouTube](https://support.google.com/youtube/answer/57407?co=GENIE.Platform%3DDesktop&hl=en). |
| `threads` | Pada B, paket [7.2](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/30125094c08305a6393779608c39add4e52caeb2/docs/examples/threads/manifest.json) menampilkan enam kontrol. Terlihat satu tombol yang sesuai dengan pemilih `editor_postingan`. Halaman awal belum menampilkan input berkas. [Pemeriksaan lanjutan](#hasil-threads-73) menemukan pemilih di dalam dialog. |
| `instagram` | Kedua profil menampilkan kolom sandi di beranda. Kontrol unggah belum terverifikasi. Pemetaan berikutnya memerlukan halaman pembuatan konten dengan akun yang sesuai. |
| `facebook` | Kedua profil dialihkan dari `www.facebook.com` ke `web.facebook.com`. A menampilkan kolom sandi. B belum menunjukkan editor yang dapat dipastikan. Belum ada bukti mengenai profil pribadi atau Halaman yang akan dipakai. |

Seluruh 16 tugas menutup jendela uji dan mengembalikan inventaris jendela seperti sebelum tiap pemeriksaan. Tidak ada login baru, pemilihan berkas, pengisian teks, pembuatan draf atau publikasi. Hasil ini membuktikan jalur masuk yang diamati. Keberhasilan mengirim media belum diuji.

## Pemakaian kembali komponen plugin

- Simpan kontrol di `manifest.json` format 2 dan logika khusus situs di `automation.py` milik paket. Pasang sekali per profil Hermes. Pakai profil Chrome yang dipilih untuk tugas tersebut dan periksa akun, kanal atau Halaman sebelum mengirim berkas. Jaga ID akun dan kanal di luar katalog.
- [Manifest](../../../site_packages.py#L52-L71) mendukung beberapa origin. [Pembaca kontrol](../../../site_reader.py#L60-L76) mencocokkan rute secara persis. Untuk YouTube, nyatakan kedua origin yang relevan dan periksa host, kanal serta dialog saat tugas berjalan. Jangan menyimpan jalur kanal pribadi sebagai rute tetap. Untuk TikTok, periksa halaman akhir setelah pengalihan.
- [Uji unggah bawaan](../../../tests/live_file_transfer.py#L17-L39) telah memakai `DOM.setFileInputFiles` dari dalam `browser_exec` dengan satu berkas HTML. Uji media berikutnya perlu membuktikan bahwa input milik editor aktif, termasuk bila input tersembunyi. Biarkan klik tombol memakai `resolve_control` dan pemeriksaan ulang. Gunakan file yang tersedia di perangkat Chrome terpilih.
- Hermes dapat langsung memakai kontrol. Kode paket dapat mengunggah media dan mengisi teks yang sudah diberikan tanpa LLM. Pembuatan konten, penjadwalan dan publikasi lintas akun otomatis tidak diaktifkan oleh pemasangan. Pisahkan permintaan menyiapkan unggahan dari permintaan menerbitkan.

## Sumber komunitas dan keputusan per tugas

Urutan berikut adalah rekomendasi. Tautan kode menunjuk revisi yang diperiksa. Temuan dari kode dan laporan pengembang dipakai untuk memilih pola. Belum ada kode pihak ketiga yang disalin atau dijalankan. Pertahankan Chrome asli, tanpa menyalin cookie, memasang jembatan browser lain, atau mengganti alat Hermes.

### 1. TikTok dan TikTok Studio

- [multi-platform-auto-upload · `upload`](https://github.com/cjccd/multi-platform-auto-upload/blob/4c8b6465c2473aac3cfe064c8c6dfbadd87b2238/uploader/tk_uploader/main_chrome.py#L149-L190) dan [`choose_base_locator`](https://github.com/cjccd/multi-platform-auto-upload/blob/4c8b6465c2473aac3cfe064c8c6dfbadd87b2238/uploader/tk_uploader/main_chrome.py#L281-L305) ([MIT](https://github.com/cjccd/multi-platform-auto-upload/blob/4c8b6465c2473aac3cfe064c8c6dfbadd87b2238/LICENSE)) memisahkan pemilihan berkas dari pembacaan status dan membedakan iframe dari halaman utama. Adaptasi pengecekan konteks ke `tiktok/automation.py`. Di Chrome yang diuji, input sudah berada di dokumen utama. Periksa lagi sebelum memilih media.
- Tinggalkan tebakan bahwa tombol Post aktif atau baris video pertama berarti sukses. [Laporan pengembang di tiktok-uploader #238](https://github.com/wkaisertexas/tiktok-uploader/issues/238) menyebut unggahan selesai diproses tetapi publikasi gagal pada skrip Playwright miliknya. Jika hasil tidak jelas, periksa konten tujuan sebelum mengulang.
- Uji satu berkas video dan satu keterangan. Bandingkan kedua pintu masuk. Harus ada satu lampiran yang cocok dan keterangan terbaca kembali. Uji juga sesi keluar, pemilih ganda dan kegagalan pemrosesan. Tidak ada klik terbit pada uji persiapan.

### 2. YouTube dan YouTube Studio

- [youtube-uploader · `uploadVideo`](https://github.com/fawazahmed0/youtube-uploader/blob/eb1277b823963b58c4754c500697e04ee6fb5006/src/upload.ts#L145-L196), [progres](https://github.com/fawazahmed0/youtube-uploader/blob/eb1277b823963b58c4754c500697e04ee6fb5006/src/upload.ts#L225-L259) dan [visibilitas](https://github.com/fawazahmed0/youtube-uploader/blob/eb1277b823963b58c4754c500697e04ee6fb5006/src/upload.ts#L512-L570) ([MIT](https://github.com/fawazahmed0/youtube-uploader/blob/eb1277b823963b58c4754c500697e04ee6fb5006/LICENSE)) memisahkan pemilih berkas, pemrosesan, dan penyelesaian. Adaptasi tahapan ke `youtube/automation.py`. Kenali dialog unggah Studio dan input di dalamnya. Hindari ketergantungan pada label bahasa Inggris atau waktu tunggu tanpa batas.
- Cocokkan kanal, judul, deskripsi, audiens dan visibilitas dengan instruksi. Uji kanal salah, peralihan tab, video masih diproses dan batas unggahan. Verifikasi ID video beserta visibilitasnya. [YouTube menjelaskan](https://support.google.com/youtube/answer/57407?co=GENIE.Platform%3DDesktop&hl=en) bahwa menutup dialog sebelum memilih visibilitas bisa menyimpan video privat. Selama riset, jangan memilih berkas di situs asli.

### 3. Threads

- Pertahankan `threads` beserta enam kontrol dan empat otomasi versi 7.2. Gunakan `editor_postingan` yang ada. Tambahkan kontrol media dan langkah pemeriksaan pada versi berikutnya di [paket yang sama](../../examples/threads/).
- [threads-mcp · `uploadMedia`](https://github.com/bintangtimurlangit/threads-mcp/blob/2d22286ef94a31e699c0a7477f450f4fe48009c7/src/tools/write.ts#L204-L240) ([MIT](https://github.com/bintangtimurlangit/threads-mcp/blob/2d22286ef94a31e699c0a7477f450f4fe48009c7/LICENSE)) mengakomodasi input tersembunyi dan pemilih yang muncul setelah tombol lampiran diklik. Batasi pencarian ke editor tugas. Periksa perubahan pratinjau dan jumlah lampiran di dalam editor. Gambar lama di beranda bisa memberi sinyal keberhasilan palsu jika seluruh dokumen dihitung.
- Bandingkan dengan 7.2 pada profil uji. Pastikan lampiran tidak masuk ke editor balasan atau DM. Ulangi uji daftar pesan, draf sintetis dan pemulihan 7.2. Cakupan Threads asli tetap mengikuti [PRD](../specs/2026-12-16-site-extensions-design.md#kesiapan-pemakaian-harian).

### 4. Instagram

- Di OpenCLI ([Apache-2.0](https://github.com/jackwener/opencli/blob/f0a9f7d2a4d5f59d7b03d0571075e4d8eaf20fec/LICENSE)), [`resolveUploadSelectors` dan `waitForVideoPreview`](https://github.com/jackwener/opencli/blob/f0a9f7d2a4d5f59d7b03d0571075e4d8eaf20fec/clis/instagram/reel.js#L149-L223) menyaring input video pada dialog dan menunggu pratinjau. [`buildInspectReelStageJs`](https://github.com/jackwener/opencli/blob/f0a9f7d2a4d5f59d7b03d0571075e4d8eaf20fec/clis/instagram/reel.js#L235-L285) membedakan tahapan editor. [Uji proyek](https://github.com/jackwener/opencli/blob/f0a9f7d2a4d5f59d7b03d0571075e4d8eaf20fec/clis/instagram/reel.test.js#L63-L135) meliputi berkas tidak didukung dan Reel dengan atau tanpa keterangan.
- Adaptasi bagian DOM untuk `instagram`. Gunakan jalur terpisah bagi [postingan biasa](https://github.com/jackwener/opencli/blob/f0a9f7d2a4d5f59d7b03d0571075e4d8eaf20fec/clis/instagram/post.js#L13-L81) dan Reel di paket yang sama. Jangan mengambil [jalur API privat](https://github.com/jackwener/opencli/blob/f0a9f7d2a4d5f59d7b03d0571075e4d8eaf20fec/clis/instagram/post.js#L140-L159) atau memilih input acak di luar dialog. Uji satu foto dan satu video secara terpisah setelah akun tersedia. Pastikan keterangan, jenis unggahan dan tujuan berbagi terbaca benar.

### 5. Facebook

- Untuk profil pribadi, [fb-post](https://github.com/tonydzi/second-brain-starter-kit/blob/f52692fed6344cd718dbb60306b2fecf1dfa3255/skills/fb-post/SKILL.md#L37-L44) ([MIT](https://github.com/tonydzi/second-brain-starter-kit/blob/f52692fed6344cd718dbb60306b2fecf1dfa3255/LICENSE)) mencatat salah klik ke Stories ketika beranda bergeser. Verifikasi jenis editor dan pemiliknya setelah navigasi. [Ekstensi Chrome untuk grup](https://github.com/hamilton-k-dev/Facebook-automation-chrome-extension/blob/e1d1927497fe05b014ec8d2652ba269019d15f59/poster.js#L505-L571) ([MIT menurut README](https://github.com/hamilton-k-dev/Facebook-automation-chrome-extension/blob/e1d1927497fe05b014ec8d2652ba269019d15f59/README.md#L180-L182)) menunjukkan cara mencari input gambar dalam dialog. Ambil pola pembatasan lingkup saja. Alur grup dan perpindahan profil otomatis tidak termasuk.
- Untuk Halaman, [meta-scheduler · `uploadVideo` dan `ensurePostToChecked`](https://github.com/arillera/meta-scheduler/blob/56e40a29ec1355b475146464c07a97b4912c9909/schedule-post.js#L312-L357) ([MIT](https://github.com/arillera/meta-scheduler/blob/56e40a29ec1355b475146464c07a97b4912c9909/LICENSE)) mencontohkan Meta Business Suite. Kode itu bisa mencentang Facebook dan Instagram bersamaan. Di paket `facebook`, cocokkan hanya tujuan yang diminta. Periksa hasil pilihan sebelum mengirim media. Jangan menganggap akun pribadi memiliki akses Halaman.
- [Facebook MCP · `mapVideoStatus`](https://github.com/IvanBBaev/facebook-mcp/blob/82287445a427203b43304b943314c1dc8c0acc3a/src/api/media-video.ts#L1529-L1604) dan [uji hasil publikasi tidak pasti](https://github.com/IvanBBaev/facebook-mcp/blob/82287445a427203b43304b943314c1dc8c0acc3a/src/api/media-video.test.ts#L1508-L1526) ([MIT](https://github.com/IvanBBaev/facebook-mcp/blob/82287445a427203b43304b943314c1dc8c0acc3a/LICENSE)) membedakan pemrosesan video dan status publikasi. Ambil cara membedakan status, dengan bukti dari UI Chrome. Uji audiens atau Halaman keliru, tujuan tambahan dan hasil yang terlambat muncul.

## Hasil TikTok 1.0

[Paket terpisah](../../examples/tiktok/) berisi tiga kontrol dan dua langkah tanpa LLM. [Panduan](../../TUTORIAL.md#prepare-a-video-in-tiktok-studio) menjelaskan pemeriksaan editor dan persiapan berkas. Pemasangan memakai `install_site` dari `browser_exec` di profil Hermes harian. Provider tetap `3012509`. Tidak ada perubahan pada kode Hermes, Browser Harness, provider, skill atau Threads 7.2. Tidak ada jadwal atau ikatan otomasi TikTok.

**Adaptasi yang dipakai.** Dari [`choose_base_locator`](https://github.com/cjccd/multi-platform-auto-upload/blob/4c8b6465c2473aac3cfe064c8c6dfbadd87b2238/uploader/tk_uploader/main_chrome.py#L300-L305) dan [`upload`](https://github.com/cjccd/multi-platform-auto-upload/blob/4c8b6465c2473aac3cfe064c8c6dfbadd87b2238/uploader/tk_uploader/main_chrome.py#L149-L190), paket memisahkan identifikasi dokumen, pemilihan berkas dan pemeriksaan hasil. Pada iframe lama hasilnya `iframe_unsupported`. Di dokumen utama, Chrome mempertahankan referensi ke satu input tersembunyi selama pemeriksaan nama dan ukuran berkas. Pola [`add_title_tags`](https://github.com/cjccd/multi-platform-auto-upload/blob/4c8b6465c2473aac3cfe064c8c6dfbadd87b2238/uploader/tk_uploader/main_chrome.py#L199-L216) diadaptasi menjadi pemilihan isi editor dan `Input.insertText` dengan pembacaan ulang. Penanda editor tambahan mengacu pada [pemilih Studio](https://github.com/RolePlayingTech/TikTokBatcher/blob/65693f5bc952c259d09f7c52f7ef5eb53a6335c5/src/selectors.ts) dan [pemeriksaan wadah keterangan](https://github.com/RolePlayingTech/TikTokBatcher/blob/65693f5bc952c259d09f7c52f7ef5eb53a6335c5/src/studio.ts#L151-L152). Kode paket ditulis sendiri. Tidak ada ketergantungan pada Playwright.

**Lingkungan.** macOS 27.2.1, Chrome 159.0.8154.112, Hermes 1.0.6, Python 3.14.9 dan Browser Harness 0.1.13. Sumber lokal versi 1.0 memiliki awalan SHA-256 `2746d03eb803` untuk manifest dan `877690e96e99` untuk otomasi. Bandingkan JSON setelah penguraian karena pemasang memformat ulang manifest.

| Skenario | Bukti |
|---|---|
| [Uji lokal](../../../tests/live_tiktok_upload.py) di provider harian dengan data Hermes sementara | Sebelum pemasangan, pemanggilan langkah mengembalikan `inactive`. Jalur bawaan memilih satu MP4 hitam berdurasi satu detik, membaca kembali keterangan yang ditentukan dan menghitung nol pengiriman. Paket pada formulir yang sama memberi hasil identik lewat kedua jalur masuk di dua profil. |
| Kondisi gagal | Akun salah, akun ganda, pemilih ganda, dua editor, iframe lama, pratinjau lama dan login tidak memilih berkas. Setelah pemilihan, pergantian akun, berkas berbeda, kegagalan, pemrosesan, dua kolom keterangan dan teks yang dibatalkan tidak menghasilkan `prepared`. Penggantian elemen input setelah pemilihan tetap lulus. Percobaan ulang pada editor terisi tidak memilih berkas lagi. |
| Dua perbaikan selama pengujian | Di layar selebar 960 piksel, menu akun berada di x=1212. Uji gagal saat satu kontrol berada di luar layar. Setelah menggulir dan mencocokkan ulang tiap kontrol, keduanya ditemukan. Indikator progres lama sempat menyebabkan satu pemilihan. Setelah perbaikan, nol pemilihan dan nol pengiriman. |
| Isolasi | Nonaktifkan, pulihkan 1.0 dan hapus di profil Hermes sementara. Langkah kembali `inactive` setelah pencabutan. Pemuatan halaman dan pembacaan paket Threads 7.2 tetap bekerja. Pada pemasangan harian, isi Threads, konfigurasi Hermes dan daftar peluncur situs tetap sama. |
| Empat pemeriksaan hanya baca di TikTok asli | B mencapai editor dari kedua URL. Menu akun dan tombol video cocok, akun yang sesuai menghasilkan `ready`, akun pembanding menghasilkan `account_mismatch`. Menu ditutup kembali dan input tetap kosong. A menemukan paket yang sama tetapi diarahkan ke login lewat kedua URL. Daftar kontrol kosong dan langkah `inactive`. Semua jendela uji dibersihkan. |

Jalankan `hermes --run-module unittest discover -s tests -p live_tiktok_upload.py -v` pada Mac uji dengan FFmpeg untuk membuat berkas sementara. Atur `ORIGINAL_CHROME_TEST_SOURCE` ke direktori provider pembanding untuk memakai kode terpasang. Uji hanya mengubah origin salinan manifest di profil sementara. Sebanyak 522 uji unit lulus sebelum dan sesudah. Validasi plugin lulus dengan dua peringatan lama terkait pembacaan variabel lingkungan di skill dan impor internal di `site_monitor_host.py`.

**Batas verifikasi.** Dalam [uji publikasi](#publikasi-di-lima-platform), Studio menerima berkas meskipun paket mengembalikan `file_unconfirmed`. Periksa editor sebelum mencoba lagi. Hasil `prepared` hanya menyatakan kecocokan di editor. Paket tidak menekan tombol simpan, jadwal atau terbit.

## Hasil YouTube 1.0

[Satu paket](../../examples/youtube/) melayani YouTube dan Studio pada provider `3012509`. Pemasangan melalui `install_site` di profil Hermes harian menambahkan lima kontrol dan dua langkah tanpa LLM. [Panduan penggunaan](../../TUTORIAL.md#prepare-a-video-in-youtube-studio) menjelaskan `periksa_editor` dan `siapkan_video`. Jalur kanal berasal dari tugas. Paket memeriksa jalur itu terhadap alamat Studio dan tautan beranda kanal setiap kali berinteraksi. Hanya pemilih di dalam dialog unggah Studio yang menerima berkas.

**Adaptasi dari [youtube-uploader](https://github.com/fawazahmed0/youtube-uploader/tree/eb1277b823963b58c4754c500697e04ee6fb5006).** Kode paket ditulis sendiri. Tidak ada dependensi pada Puppeteer atau kode dari repositori sumber.

| Bagian sumber | Penerapan di paket |
|---|---|
| [Pemilih berkas](https://github.com/fawazahmed0/youtube-uploader/blob/eb1277b823963b58c4754c500697e04ee6fb5006/src/upload.ts#L149-L192) | Pencocokan tombol Studio dan satu input tersembunyi di `ytcp-uploads-file-picker`. Referensi CDP tetap terikat ke elemen yang diperiksa. Cocokkan nama dan ukuran satu berkas. |
| [Progres dan batas unggahan](https://github.com/fawazahmed0/youtube-uploader/blob/eb1277b823963b58c4754c500697e04ee6fb5006/src/upload.ts#L195-L259) | Baca penanda sibuk, progres dan kesalahan dalam dialog. Bedakan pemrosesan, batas harian dan kesalahan lain. Tunggu dengan tenggat. Jangan pilih berkas lagi saat status belum jelas. |
| [Kolom metadata](https://github.com/fawazahmed0/youtube-uploader/blob/eb1277b823963b58c4754c500697e04ee6fb5006/src/upload.ts#L273-L285) dan [audiens](https://github.com/fawazahmed0/youtube-uploader/blob/eb1277b823963b58c4754c500697e04ee6fb5006/src/upload.ts#L341-L351) | Pilih kolom menurut wadah judul dan deskripsi. Baca ulang teks persis seperti permintaan. Ubah audiens hanya bila diberikan. |
| [Privasi dan tautan video](https://github.com/fawazahmed0/youtube-uploader/blob/eb1277b823963b58c4754c500697e04ee6fb5006/src/upload.ts#L512-L538) | Cocokkan satu ID video sepanjang pengisian. Hanya maju bila diminta mengatur visibilitas. Periksa opsi terpilih dan biarkan tombol akhir tetap utuh. |

**Lingkungan dan pembanding.** macOS 27.2.1, Chrome 159.0.8154.112, Hermes 1.0.6, Python 3.14.9 dan Browser Harness 0.1.13. Awalan SHA-256 sumber versi 1.0 adalah `0a864321a11d` untuk manifest dan `96fd20741ee3` untuk otomasi. [Uji Chrome](../../../tests/live_youtube_upload.py) memakai dua origin lokal, MP4 hitam satu detik dan profil Hermes sementara. Jalankan `hermes --run-module unittest discover -s tests -p live_youtube_upload.py -v` dengan FFmpeg tersedia dan `ORIGINAL_CHROME_TEST_SOURCE` mengarah ke provider pembanding.

- **Sebelum pemasangan**, langkah menghasilkan `inactive`. Dalam formulir yang sama, jalur bawaan memilih satu berkas, membaca ulang judul dan deskripsi, serta mencatat nol pengiriman. **Setelah pemasangan**, dua profil Chrome memakai satu paket. Hasil pengisian cocok meski posisi kolom ditukar. Opsi yang tidak diminta tetap utuh. Simulasi kedua memverifikasi ID, audiens dan visibilitas Tidak Publik (`UNLISTED`), dengan nol pengiriman.
- Kanal keliru, dua dialog, dua pemilih, perpindahan tab dan tautan lama tidak menyebabkan pemilihan berkas. Perubahan kanal atau ID video, berkas berbeda, batas harian, pemrosesan dan kolom ganda tidak menghasilkan `prepared`. Pengulangan pada dialog terisi tidak mengunggah ulang.
- Di tab latar belakang, pengembalian judul oleh halaman terlambat sekitar 900 milidetik dan sempat menghasilkan `prepared` yang keliru. Setelah menunggu pembaruan dalam tab, uji menghasilkan `text_unconfirmed`. Pada layar yang tidak berpindah, jumlah klik Berikutnya turun dari empat menjadi satu.
- Penonaktifan, pemulihan dan penghapusan lulus di profil Hermes sementara. Setelah penghapusan, pembacaan Threads 7.2 dan TikTok 1.0 serta navigasi biasa tetap bekerja. Di Hermes harian, berkas kedua paket lama, konfigurasi dan daftar peluncur tetap sama. Tidak ada ikatan otomasi YouTube.
- **Empat pemeriksaan di situs asli** memakai dua profil dan dua jalur. Profil B mencapai pemilih kosong melalui YouTube dan tombol unggah dasbor Studio. Kanal sesuai menghasilkan `ready`, kanal pembanding menghasilkan `channel_mismatch`. Profil A kembali ke YouTube biasa lewat kedua jalur dan menghasilkan `studio_required`. Semua jendela uji dibersihkan. Berkas tidak dipilih di situs asli.

**Regresi.** Sebanyak 522 tes unit lulus sebelum dan sesudah pemasangan. Kedua uji Chrome lokal, YouTube dan TikTok, lulus pada provider terpasang. Validasi plugin lulus dengan dua peringatan lama yang sama tentang skill dan impor internal.

**Batas bukti.** Dalam [uji publikasi](#publikasi-di-lima-platform), hasil `processing` diikuti kemunculan ID Shorts. Hermes melanjutkan dari dialog yang sama. Status `prepared` mengacu pada nilai di editor. Paket tidak menekan Simpan, Jadwalkan atau Publikasikan.

## Hasil Threads 7.3

Pembaruan [paket Threads](../../examples/threads/) mempertahankan enam kontrol dan empat fungsi 7.2. Kontrol baru `pilih_media` mencari tombol lampiran di dalam dialog postingan. Langkah `periksa_media` hanya membaca editor. Langkah `lampirkan_media` menerima daftar jalur gambar atau video melalui `browser_exec` di tab yang sama. [Panduan](../../TUTORIAL.md#attach-images-and-videos-to-a-new-threads-post) memuat cara pemakaian dan pemulihan.

**Adaptasi yang dipakai.** [`uploadMedia` dari threads-mcp](https://github.com/bintangtimurlangit/threads-mcp/blob/2d22286ef94a31e699c0a7477f450f4fe48009c7/src/tools/write.ts#L204-L240) menangani input yang sudah tersedia maupun input yang muncul setelah tombol diklik, lalu menunggu pratinjau. Kode baru menggunakan fungsi CDP bawaan Hermes. Acuan DOM disimpan hanya selama satu pemanggilan. Paket memeriksa akun, rute, dialog asli, judul dan kolom postingan. Input harus berada di dekat tombol lampiran di dialog itu. Semua berkas diperiksa sebelum sekali dipilih. Setelah pemilihan, paket memeriksa nama dan ukuran serta jumlah pratinjau gambar dan video yang sudah dimuat. Tidak ada dependensi baru atau penyalinan kode pihak ketiga.

**Pembanding.** Provider `3012509`, Hermes 1.0.6, Python 3.14.9, Browser Harness 0.1.13, macOS 27.2.1 dan Chrome 159.0.8154.112. Awalan SHA-256 sumber 7.3 adalah `73d1472e72b8` untuk manifest dan `361315c2d5bb` untuk otomasi. Pemasang memformat ulang JSON. Bandingkan isi manifest setelah penguraian.

| Uji | Hasil |
|---|---|
| [Uji media lokal](../../../tests/live_threads_media.py) | Jalur bawaan memilih PNG dan MP4 dalam satu tindakan. Pada 7.2, langkah baru menghasilkan `inactive`. Pada 7.3, dua profil memakai satu pemasangan. Gambar, video dan gabungan keduanya lulus. Jumlah tindakan pada input lain dan jumlah pengiriman sama-sama nol. Teks yang ada tetap utuh. |
| Pemilih tersembunyi atau baru muncul | Pemilih yang sudah ada dipakai langsung. Simulasi pemilih yang dibuat saat diklik memerlukan satu klik. Berkas tetap dapat diperiksa ketika elemen input dilepas setelah pemilihan. |
| Isolasi editor | Akun salah, DM, balasan, dua editor, pemilih ganda, media lama, input nonaktif dan jenis yang tidak diterima tidak memilih media. Pada uji awal, pencarian manual juga menemukan tombol di editor balasan. Setelah memakai penanda kolom “Apa yang baru?”, uji yang sama menghasilkan `no_control`. |
| Perubahan setelah pemilihan | Pergantian akun, penggantian dialog, berkas berbeda, kesalahan, pratinjau berlebih, kurang atau di luar dialog tidak menghasilkan `attached`. Pengulangan pada editor yang sudah berisi media tidak menambahkan berkas. |
| Threads asli | Profil B membuka “Utas baru” melalui `editor_postingan`. Dialog kosong memuat dua gambar profil, satu tombol “Lampirkan media” dan satu input tersembunyi yang mendukung beberapa berkas. Pemeriksaan 7.3 menghasilkan `ready` untuk akun yang cocok dan `account_mismatch` untuk akun pembanding. Pemilih dan kolom tetap kosong. |

**Perbandingan 7.2 dan 7.3.** [Pembacaan percakapan](../../../tests/live_threads_context.py) dan [lima skenario pemantauan dan draf sintetis](../../../tests/live_threads_monitor.py) lulus 6/6 pada setiap versi. Skenario meliputi daftar pesan dan permintaan, perubahan percakapan, pemuatan bertahap, penanganan respons model dan pemulihan dua draf terpisah. Uji unit lulus 522/522 pada pembanding dan 524/524 setelah penambahan [dua uji masukan](../../../tests/test_threads_media.py). Validasi plugin lulus dengan dua peringatan lama mengenai variabel lingkungan di skill dan impor internal di peluncur pemantauan.

Untuk mengulang perbandingan, gunakan direktori provider `3012509` sebagai pembanding dan jalankan perintah berikut pada masing-masing salinan. Uji Chrome memakai halaman lokal dan profil Hermes sementara.

```sh
hermes --run-module unittest discover -s tests -p 'live_threads_*.py' -k ThreadsContext -k ThreadsMonitor -v
```

Untuk uji lampiran di salinan 7.3, arahkan `ORIGINAL_CHROME_TEST_SOURCE` ke direktori pembanding yang memuat paket 7.2. Jalankan `hermes --run-module unittest discover -s tests -p live_threads_media.py -v` dengan FFmpeg tersedia. Variabel ini hanya dipakai pengujian.

**Isolasi dan pemasangan harian.** Di profil Hermes sementara, nonaktifkan lalu pulihkan 7.3, kembalikan ke 7.2, aktifkan lagi 7.3 dan hapus paket. Uji memastikan TikTok tetap terbaca dan navigasi biasa berfungsi setelah penghapusan. Uji unggah TikTok serta YouTube juga lulus dengan paket Threads baru. Kedua uji kini membandingkan manifest Threads sebelum dan sesudah pelepasan paket lain agar tetap berlaku saat versi Threads berubah.

Pada 18 Desember 2026, `install_site` mengaktifkan 7.3 dan mempertahankan 7.2 di profil Hermes harian. Di profil Chrome B, sebelum dan sesudah pembaruan, kontrol kotak masuk dan permintaan cocok, akun pembanding ditolak dan perpindahan ke daftar permintaan mempertahankan akun. Tugas baru menemukan tujuh kontrol dan enam langkah atau otomasi. Editor kosong menghasilkan `ready`. Semua jendela uji dibersihkan. Berkas TikTok, YouTube, Threads 7.2, konfigurasi Hermes dan daftar peluncur tetap sama. Tidak ada ikatan otomasi Threads baru. Untuk kembali ke 7.2, jalankan `restore_site(js, "threads", "7.2")` dari `browser_exec` dan periksa versi di tugas baru.

### Uji unggah nyata di Threads

18 Desember 2026 · macOS 27.2.1 · Chrome 159.0.8154.112 · Hermes 1.0.6 · provider `3012509` · Threads 7.3 terpasang terpisah. Pengujian memakai `browser_exec` dengan profil Chrome yang dipilih pengguna untuk antrean ini. Identitas akun dan media tetap di luar paket.

1. Periksa episode siap paling awal, status tujuan, kecocokan SHA-256 dan hasil dekode penuh MP4. Cocokkan pemilik akun dan periksa kiriman sebelumnya. Pada tata letak ini `editor_postingan` menghasilkan `no_control`. Tombol navigasi yang terlihat memakai `aria-label="Utas baru"`. Klik melalui helper bawaan setelah memastikan titik klik mengenai tombol dan tab terlihat. Pastikan editor baru kosong.
2. `pilih_media` cocok dan `periksa_media` menghasilkan `ready`. Satu pemanggilan `lampirkan_media` menghasilkan `attached` dengan jumlah satu. Pratinjau video vertikal sesuai ukuran dan durasi sumber. Waktu pemutaran dan jumlah frame terus bertambah. Chrome mendekode audio serta video.
3. Setelah pratinjau muncul, data waktu permintaan di tab yang sama menunjukkan satu transfer video ke Threads dengan HTTP 200 setelah sekitar 16 detik. Status `attached` sendiri hanya membuktikan lampiran di editor. Respons HTTP mengonfirmasi transfer. Pemrosesan akhir dan penerbitan tidak diuji. Kolom teks tetap kosong dan tombol Kirim tidak ditekan.

**Temuan di profil yang sama.** Di TikTok Studio 1.0, pemeriksaan akun dan pemilih baru menghasilkan `ready` di samping draf lama yang dibiarkan utuh. Di YouTube 1.0, `buka_unggahan` menghasilkan `no_control` pada dasbor dengan `ytcp-quick-actions #upload-icon`. Jalur [unggah langsung](https://www.youtube.com/upload) mencapai kanal yang benar, kontrol `pilih_video` cocok dan editor menghasilkan `ready`. Kedua pemilih masih kosong pada tahap pemeriksaan. Pada halaman asli, uji pemilih tambahan di memori menghasilkan `matched` untuk akun yang sesuai dan `account_mismatch` untuk pembanding pada kedua situs. Katalog terpasang tetap sama.

### Publikasi di lima platform

18 Desember 2026, lingkungan dan profil uji yang sama. Pengguna kemudian meminta publikasi satu episode di kelima platform. Lampiran uji sebelumnya sudah dilepas dan editor kosong ditutup. Setelah pemeriksaan duplikasi, Hermes memakai teks yang disediakan dan mengaktifkan pengungkapan AI. Langkah berikutnya menggunakan `browser_exec` bawaan, termasuk pengiriman akhir. Tidak ada pekerjaan terjadwal baru.

| Situs | Hasil paket dan langkah Hermes | Verifikasi setelah kirim |
|---|---|---|
| Threads 7.3 | Tombol dengan `aria-label` membuka editor melalui DOM. Paket memasang satu lampiran. Hermes mencocokkan teks, label AI dan memastikan Teman Dekat tidak dipilih. | Tautan kiriman cocok dengan akun, teks dan label. Profil publik. Video vertikal dan audio terdekode. |
| TikTok 1.0 | `siapkan_video` menghasilkan `file_unconfirmed`. Nama, durasi dan status selesai muncul di editor yang sama. Hermes mengisi teks sekali, mencocokkan isi editor dengan pratinjau dan melihat waktu putar bergerak pada kanvas vertikal. Video DOM berdurasi pendek adalah aset antarmuka. | Setelah tinjauan, Studio menunjukkan Semua orang untuk ID yang sama. Teks, label AI serta video dan audio terverifikasi di tautan tersebut. |
| YouTube 1.0 | `siapkan_video` menghasilkan `processing`. Hermes membaca ID Shorts dari dialog yang sama, mengisi judul dan deskripsi, memilih audiens umum dan menandai konten AI. Pemeriksaan Studio selesai tanpa masalah. | Halaman edit berisi judul dan deskripsi yang sesuai serta status Publik. Shorts dapat diputar dengan audio. |
| Instagram | Belum ada paket. Hermes memilih salinan H.264/AAC melalui input dialog. Area pangkas awal berbentuk persegi. Pilihan Asli menghasilkan area 9:16. | Konfirmasi berbagi, tautan dari profil, teks lengkap, label AI, akun publik dan pemutaran 9:16 dengan audio. |
| Facebook | Belum ada paket. Hermes memakai editor Reel, memeriksa pratinjau dan deretan gambar, kembali ke Edit untuk keterangan dan memastikan label AI serta audiens Publik. | Konfirmasi berbagi publik, tautan Reel, identitas, teks, label AI, audiens serta pemutaran vertikal dengan audio cocok. |

Kelima tautan tersimpan di catatan antrean pengguna. Hanya proyek episode terkait yang dipindahkan ke Trash di masing-masing volume setelah kelima hasil publik terverifikasi. Pemeriksaan ulang mencocokkan hash kedua video di setiap volume. Jendela uji dibersihkan. Data akun, media dan tautan pribadi tetap di luar repo.

## Perbaikan setelah publikasi

18 Desember 2026 · `codex/chrome-site-extensions` · provider harian `3012509` · Hermes 1.0.6 · Browser Harness 0.1.13 · Python 3.14.9 · Chrome 159.0.8154.112 · macOS 27.2.1.

**Pembanding.** Paket yang dipakai saat publikasi tersimpan terpisah dari commit provider. Sebelum mengubahnya, bandingkan JSON manifest dan byte otomasi dengan paket yang terpasang. Awalan SHA-256 sumber pada salinan pembanding berturut-turut untuk manifest dan otomasi adalah `73d1472e72b8` dan `361315c2d5bb` untuk Threads 7.3, `2746d03eb803` dan `877690e96e99` untuk TikTok 1.0, serta `0a864321a11d` dan `96fd20741ee3` untuk YouTube 1.0.

| Skenario | Kegagalan yang direproduksi | Perubahan paket |
|---|---|---|
| [Threads](../../../tests/live_threads_media.py) | Di simulasi dan di profil uji asli, `editor_postingan` menghasilkan `no_control` ketika nama tombol ada di `aria-label`. | 7.4 mempertahankan pemilih judul SVG dan mengenali label tombol di navigasi. Pemeriksaan akun tetap berlaku. |
| [YouTube](../../../tests/live_youtube_upload.py) | Di kedua lingkungan, `buka_unggahan` menghasilkan `no_control` untuk ikon dasbor. Di simulasi, progres enkode membuat kolom siap edit tetap menghasilkan `processing`. | 1.1 mengenali ikon dalam `ytcp-quick-actions`. Selama menunggu kolom, pertahankan ID video pertama dan periksa kanal. Izinkan isian selama enkode bila editor siap. Jika ID berganti, hentikan pengisian. |
| [TikTok](../../../tests/live_tiktok_upload.py) | Di simulasi, input yang dikosongkan saat pemilihan menghasilkan `file_unconfirmed` sesudah satu pemilihan. Pada unggahan asli status yang sama muncul sebelum editor selesai dimuat. | 1.1 memeriksa nama dan ukuran saat pemilihan, lalu memeriksa nama di editor, status unggah, waktu putar dan keterangan pratinjau kanvas. Abaikan video tambahan di luar pemutar. |

**Cara mengulang.** Simpan salinan sumber lama, termasuk paket dan pengujian yang belum masuk commit. Gunakan `ORIGINAL_CHROME_TEST_SOURCE` untuk menunjuk direktori provider pembanding. Jalankan rangkaian awal di salinan lama. Untuk mereproduksi kegagalan, pasang berkas pengujian baru di salinan tersebut dan jalankan skenario variasi sebelum pemeriksaan versi. Ulangi pada kandidat dengan Chrome asli dan profil Hermes sementara. Uji lokal memakai halaman loopback dan berkas sintetis. Pengujian di situs asli berhenti di editor kosong.

**Hasil pembandingan.** Kedua salinan lulus 524 uji unit, tiga uji unggah lokal serta enam skenario percakapan, pemantauan dan draf sintetis Threads. Sebelum perbaikan, ketiga uji dengan variasi DOM baru gagal. Setelah perbaikan, ketiganya lulus. Validasi Hermes lulus pada kedua salinan dengan peringatan yang sama tentang variabel lingkungan di skill dan impor internal peluncur.

- **Threads 7.4** (`fcc661f80903`, `361315c2d5bb`) mempertahankan kedua tata letak, menolak tombol ganda dan tetap memeriksa pemilik akun. Modul otomasi sama persis dengan 7.3.
- **YouTube 1.1** (`2f7f3c1dce44`, `a92f6265b54f`) mengisi kolom yang baru aktif saat enkode Shorts masih berjalan. Pergantian ID sebelum pengisian menghentikan langkah. Saat editor tetap sibuk, hasil `processing` menyertakan ID yang sudah diketahui. Tidak ada klik Simpan atau Publikasikan.
- **TikTok 1.1** (`51899e8657bb`, `164130b6c852`) memilih satu berkas, mengirim satu perintah pengisian keterangan beberapa baris dan tidak mengirim formulir. Uji mencakup pemutar kanvas, video tambahan, menu akun yang menutup, nama salah, akun berubah, pemutar ganda dan pratinjau keterangan yang tertinggal. Pemanggilan ulang pada editor terisi tidak memilih berkas kedua.

**Pemasangan dan pemulihan.** Di profil Hermes terpisah, pasang ketiga versi lama lalu versi baru. Penonaktifan, pemulihan kedua versi dan penghapusan tiap paket lulus. Pada Hermes harian, pemasangan melalui `install_site` mempertahankan versi lama, identitas pemasangan dan ikatan pekerjaan. Konfigurasi Hermes dan daftar cron tetap sama. Untuk memulihkan satu paket, jalankan `restore_site(js, "threads", "7.3")`, `restore_site(js, "tiktok", "1.0")` atau `restore_site(js, "youtube", "1.0")` melalui `browser_exec`. Periksa hasil dalam tugas baru.

**Pemeriksaan sesudah pemasangan.** Pada profil Chrome yang sama seperti saat publikasi, kedua tombol yang sebelumnya gagal menghasilkan `matched`. Klik setiap tombol membuka editor yang menghasilkan `ready`. TikTok juga menghasilkan `ready`. Ketiga akun pembanding menghasilkan `account_mismatch`. Semua input tetap kosong dan jendela uji ditutup. Pengujian setelah pemilihan video pada versi baru masih terbatas pada simulasi. Verifikasi ulang pada unggahan nyata berikutnya.

## Instagram 1.0 dan Facebook 1.0

18 Desember 2026 · `codex/chrome-site-extensions` · provider `30125094c083` · Hermes 1.0.6 · Browser Harness 0.1.13 · Python 3.14.9 · Chrome 159.0.8154.112 · macOS 27.2.1.

**Pembanding.** Salinan sebelum perubahan memakai commit provider di atas beserta paket terpisah Threads 7.4, TikTok 1.1 dan YouTube 1.1 dari direktori kerja. Pada kedua editor simulasi, pemilihan langsung lewat CDP dalam `browser_exec` menghasilkan satu lampiran dan nol pengiriman. Tanpa pemasangan, langkah baru menghasilkan `inactive` dan nol lampiran. Pada kedua situs asli belum ada kontrol terdaftar untuk editor tersebut.

**[Instagram](../../examples/instagram/) · [panduan](../../TUTORIAL.md#prepare-an-instagram-photo-or-reel) · [uji](../../../tests/live_instagram_upload.py).** Adaptasi [pola OpenCLI](#4-instagram) menyaring input dalam dialog, menunggu dekode dan memeriksa setiap tahap. `siapkan_postingan` memakai satu foto dan `siapkan_reel` memakai satu video. Keduanya memeriksa rasio area yang memotong media. Uji video vertikal di kotak persegi baru lulus setelah pilihan Asli menghasilkan area vertikal. Jika kotak tetap persegi, hasilnya `crop_unconfirmed`. Uji lain mencakup keterangan kosong, akun berubah, pemilih atau dialog ganda, jenis media salah, pengungkapan AI dan tujuan tambahan.

**[Facebook](../../examples/facebook/) · [panduan](../../TUTORIAL.md#prepare-a-facebook-reel) · [uji](../../../tests/live_facebook_upload.py).** Adaptasi [rujukan Facebook](#5-facebook) memeriksa jenis editor dan aktor seperti pada fb-post, membatasi input ke formulir Reel dan memeriksa tujuan seperti pada meta-scheduler. Pemisahan proses unggah dan hasil publikasi mengikuti pola Facebook MCP dengan bukti dari DOM. Satu tab tugas mempertahankan hasil `/me`. Tab editor mencocokkan nama yang ditampilkan. Uji mencakup ID dan nama salah, editor Cerita, berkas keliru, pratinjau video atau kanvas dengan gambar, pemeriksaan konten terlambat, indikator pemuatan diikuti galat, audiens salah atau belum diperbarui, label AI dan tujuan tambahan. Tombol Berikutnya yang aktif lebih awal tidak cukup untuk berpindah ke Pengaturan. Tidak ada alur grup atau Meta Business Suite.

**Temuan selama pengembangan.** Simulasi tujuan tambahan yang sudah dicentang di Instagram menghasilkan satu lampiran pada kandidat awal. Setelah perbaikan, hasilnya `extra_destination` dengan nol lampiran. Pada kedua situs, simulasi editor yang mengembalikan teks lama setelah kehilangan fokus sempat menghasilkan `prepared`. Pembacaan ulang setelah perubahan kini menghasilkan `caption_unconfirmed`. Facebook tetap di tahap Edit.

**Cara mengulang.** Gunakan Chrome asli, FFmpeg, dua profil uji dan penyedia yang sama. Jalankan berurutan dari akar repo.

```sh
hermes --run-module unittest discover -s tests
for suite in threads_media tiktok_upload youtube_upload instagram_upload facebook_upload
do
    hermes --run-module unittest discover -s tests -p "live_${suite}.py" -v
done
hermes plugins validate .
```

[Perangkat uji bersama](../../../tests/reel_fixture.py) menyalin paket ke profil Hermes sementara, mengganti origin dengan loopback dan menjalankan `browser_exec` bawaan di dua profil Chrome. Setiap jalur normal memasang tepat satu berkas. Pemanggilan ulang tidak memasang berkas kedua. Jumlah publikasi nol. Penonaktifan, pemulihan dan penghapusan setiap paket diuji dengan Threads tetap terpasang.

**Hasil regresi.** Pembanding dan kandidat sama-sama lulus 524 tes unit dan uji unggah lokal Threads, TikTok serta YouTube. Kandidat juga lulus dua uji baru pada provider harian. Awalan SHA-256 sumber untuk manifest dan otomasi adalah `608c5b40b87f` dan `40fc9a8910f8` untuk Instagram, `4a0c24d699bf` dan `3916226cbaf2` untuk Facebook. Validasi plugin lulus dengan dua peringatan lama mengenai pembacaan lingkungan di skill dan impor privat di peluncur monitor.

**Pemasangan dan pemulihan.** Pemasangan Instagram lalu Facebook lewat `install_site` mempertahankan versi dan identitas pemasangan ketiga paket terdahulu. Konfigurasi dan daftar cron Hermes tidak berubah. Untuk kembali ke kondisi awal, gunakan `disable_site("instagram")` atau `disable_site("facebook")` sesuai kebutuhan. Gunakan `restore_site(js, package_id, "1.0")` untuk mengaktifkan kembali versi yang disimpan.

**Pemeriksaan nyata setelah pemasangan.** Dua tugas baru memakai profil yang sama dengan uji publikasi sebelumnya. Instagram mencocokkan tombol pembuka dan satu pemilih di dialog dari tiga input berkas di halaman. Facebook mencocokkan tab profil, nama aktor serta satu pemilih di editor Reel. Hasil keduanya `ready`. Akun pembanding menghasilkan `account_mismatch`, termasuk pengujian nama dan ID terpisah di Facebook. Semua input tetap kosong. Jendela uji ditutup. Tidak ada pengiriman atau pembuatan draf. Saat itu kedua paket baru diuji sampai editor kosong di situs asli. Publikasi terdahulu berlangsung sebelum kedua paket ini dibuat.

## Facebook 1.1 setelah uji unggah nyata

18 Desember 2026 · provider `30125094c083` · lingkungan yang sama dengan [uji sebelumnya](#instagram-10-dan-facebook-10). Pengguna meminta penggantian satu Reel Facebook. Identitas, media dan tautan disimpan di luar repo.

**Hasil di situs asli dengan 1.0.** Sesudah mencocokkan profil, ID lama, teks, durasi dan hash media, Hermes menghapus Reel yang diminta dan memeriksa daftar profil serta tautan lama. `periksa_editor` menghasilkan `ready`. Satu panggilan `siapkan_reel` memasang satu berkas. Facebook mengosongkan input dan tidak menampilkan nama berkas. Langkah mengembalikan `file_unconfirmed` sebelum mengisi keterangan.

Hermes melanjutkan lewat `browser_exec` pada lampiran yang sama. Saat kanvas besar tampak abu-abu, waktu putar bergerak dan gambar sampul serta deretan gambar pada linimasa sesuai video. Pemeriksaan konten selesai. Kontrol `keterangan` cocok. Setelah mencocokkan teks di Edit dan Pratinjau, akun, label AI, audiens Publik dan status berbagi ke grup, Hermes menekan Posting sekali. Facebook mengonfirmasi berbagi kepada semua orang. Tautan baru memperlihatkan teks dan pengungkapan yang sesuai, pemutaran vertikal serta pertambahan frame dan data audio terdekode. Daftar Reel berisi satu salinan baru. Keempat platform lain tetap utuh.

**Perbaikan dan bukti.** [Uji lokal](../../../tests/live_facebook_upload.py) mereproduksi `file_unconfirmed` di 1.0 saat panel Pratinjau terpisah. [Versi 1.1](../../examples/facebook/) menyimpan ukuran dan durasi hasil dekode dalam pemanggilan yang sama sesudah konfirmasi berkas di input. Paket memeriksa durasi pada linimasa, gambar sampul dan ukuran tampilan kanvas. Panel Pratinjau menampilkan nama dan keterangan bersamaan dengan label AI. Versi ini menunggu label terbaru dan menolak berbagi tambahan ke grup. Tombol publikasi tetap di tangan Hermes.

Awalan SHA-256 manifest dan otomasi 1.1 adalah `d28ca5916f62` dan `fea851f2d52a`. Pembanding dan kandidat lulus 524 tes unit serta skenario awal Facebook. Kandidat lulus uji panel terpisah, termasuk nama berkas salah, waktu tidak cocok, pemilik keliru, teks lama dan tujuan grup tambahan. Uji Instagram juga lulus sesudah penyesuaian pemulihan versi di perangkat uji bersama.

**Pemasangan.** Hermes harian memakai Facebook 1.1. Identitas pemasangan dan versi paket lainnya tetap sama. Untuk kembali ke 1.0 gunakan `restore_site(js, "facebook", "1.0")`. Di tugas baru, pemeriksaan editor asli 1.1 menghasilkan `ready` dan menolak ID serta nama yang tidak cocok. Input tetap kosong. Verifikasi `siapkan_reel` 1.1 dengan berkas di situs asli masih menunggu permintaan unggah berikutnya.

## Bukti per paket berikutnya

1. **Simulasi pertama.** Gunakan paket TikTok terpisah dengan media uji lokal. Bandingkan pemilihan berkas lewat `browser_exec` langsung dan lewat paket pada formulir yang sama. Uji input tersembunyi, file salah, perubahan akun, pratinjau lama dan dua editor aktif. Hitung pemilihan berkas serta pengiriman formulir. Target normal satu lampiran dan nol publikasi.
2. **Uji nyata per situs.** Pakai media dan tujuan sesuai permintaan pengguna. Catat tahap yang tercapai secara terpisah, mulai dari berkas terpilih, unggahan diterima, pemrosesan selesai hingga publikasi terverifikasi jika diminta. Setelah gangguan koneksi, cocokkan kembali bukti di situs sebelum mengulang. Gunakan [riwayat aksi](../../../site_runner.py#L347-L383) untuk pekerjaan yang memakainya. Laporkan hasil per tujuan agar keberhasilan di satu situs tidak diulang saat situs lain gagal.
3. **Isolasi.** Pada plugin yang sama, cek paket lewat dua profil Chrome, lalu nonaktifkan, pulihkan dan lepas paket uji. Pastikan browser dan paket lain tetap bekerja. Catat versi, fungsi sumber yang benar-benar diadaptasi, perubahan lokal dan hasil pengujian tanpa data akun. Jika ada kode yang disalin, sertakan atribusi sesuai lisensi sumber.
