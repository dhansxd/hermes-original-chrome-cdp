# Riset komunitas · Dialog macOS dan CAPTCHA di Original Chrome

> Arsip per revisi, bukan instruksi. [Ruang lingkup terbaru](../07-Apple-Passwords.md).

**26 Desember 2026 · Catatan riset untuk Dani · Pendamping PRD 1.2, bukan revisi PRD**

**Kesimpulan.** Pertahankan kasus yang sudah berhasil otomatis. Perbaikan terpenting adalah membedakan hasil di setiap lapisan: dialog selesai, pengelola sandi terbuka, isian diterapkan, verifikasi diterima situs, dan akun yang benar berhasil masuk. Satu lapisan tidak membuktikan lapisan berikutnya. Agent sebaiknya tidak mengganggu pengguna ketika situs sudah melanjutkan sendiri, tetapi juga tidak mengulang tindakan ketika hasil belum jelas.

**Batas bukti.** Dokumentasi dan kode menunjukkan perilaku yang dimaksud; issue dan media sosial menyediakan kasus yang perlu diuji, bukan bukti bahwa semua versi mengalami masalah tersebut. Tidak ada pengujian akun, pengoperasian Chrome, instalasi dependensi, atau perubahan kode dan PRD. Tidak ada proyek yang ditinjau yang terbukti memberikan kesetaraan penuh pada kombinasi Chrome asli macOS, Hermes Main, Site Extensions dan Telegram milik Dani.

## 1. Posisi plugin saat ini

- [Skill branch Site Extensions, pin b445451](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/skills/chrome-profiles/SKILL.md#L95-L113) sudah membedakan interaksi awal CAPTCHA, pemeriksaan hasil, prompt tab dan prompt yang cakupannya seluruh Chrome.
- Instalasi 0.22.0 di pin f923cc9 memiliki pemeriksaan dialog native (`native_auth.py#L588` pada f923cc99) termasuk opsi menunggu kemunculan prompt hingga lima detik per inspeksi. Penanganan dialog Chrome (`native_auth.py#L690` pada f923cc99) membedakan kondisi tampilan, verifikasi dan kebutuhan interaksi. Ini bukan bukti semua dialog berhasil di semua mesin.
- Pengamatan CAPTCHA lokal (`chrome_captcha.py#L49` pada f923cc99) memeriksa tab asli, dapat menunggu perubahan hingga sepuluh detik per pemeriksaan dan melaporkan satu status untuk halaman. Status dicentang, tampilan hilang, atau dokumen berubah **bukan** hasil login. Batas lima dan sepuluh detik tersebut bukan durasi maksimum seluruh tugas.
- Rangkuman satu halaman (`chrome_captcha.py#L18` pada f923cc99) tidak membedakan hasil per formulir dalam nilai keluarannya. Ini alasan untuk menguji dua formulir pada satu halaman, bukan klaim telah terjadi kegagalan nyata.

## 2. Dialog macOS: empat hal yang sering tertukar

| Lapisan | Bukti | Implikasi |
|---|---|---|
| Alert halaman | [Playwright Dialogs](https://playwright.dev/docs/dialogs) menjelaskan alert, confirm dan prompt JavaScript. | Kemampuan merespons dialog halaman bukan bukti bahwa UI Chrome atau dialog sistem dapat diakses. |
| Chrome dan manager | [Google Chrome](https://support.google.com/chrome/answer/95606?hl=en) mendokumentasikan verifikasi kunci layar untuk pengisian di Mac. [Bitwarden](https://bitwarden.com/help/biometrics/) mendokumentasikan peran aplikasi desktop untuk biometrik ekstensi. | Bedakan pilihan akun, permintaan autofill, buka vault, dan tawaran simpan/update. Jangan diam-diam beralih manager ketika provider pilihan sedang tidak tersedia. |
| Sistem operasi | [Apple WWDC20](https://developer.apple.com/videos/play/wwdc2020/10220/) membedakan dialog yang diharapkan dari interupsi tak terduga. [Hammerspoon](https://www.hammerspoon.org/docs/hs.axuielement.observer.html) dan [AXSwift](https://github.com/tmandry/AXSwift/blob/main/Sources/Observer.swift) mempunyai pola pengamatan perubahan antarmuka. | Perlakukan dialog yang diharapkan sebagai bagian tugas. Untuk interupsi lain, periksa kepemilikan dan status ulang. Notifikasi saja tidak membuktikan identitas peminta atau sukses. |
| Hasil situs | [Kode Chromium](https://chromium.googlesource.com/chromium/src/%2B/main/components/password_manager/core/browser/password_autofill_manager.cc) memiliki logika pembatalan verifikasi biometrik saat konteks data pengisian berubah. | Bila halaman berubah, jangan melanjutkan dari asumsi lama. Periksa kembali akun dan hasil sebenarnya, terutama bila situs mengirim form sendiri. |

### Bukti kasus nyata yang berharga untuk pengujian

1. **Dialog terlihat, tetapi fokus masih di aplikasi lain.** Laporan [Bitwarden #2645](https://github.com/bitwarden/clients/issues/2645) pada Chrome macOS dan [KeePassXC #7722](https://github.com/keepassxreboot/keepassxc/issues/7722) pada aplikasi desktop menunjukkan pola serupa. Uji dengan dua jendela aktif. Bila fokus tidak pasti, tidak boleh ada input ke halaman di belakang dialog.
2. **Pengguna membuka vault, autofill belum selesai.** [Laporan Reddit r/Bitwarden](https://www.reddit.com/r/Bitwarden/comments/1pb8bay/) menggambarkan gejala ini. [PR Bitwarden #17528](https://github.com/bitwarden/clients/pull/17528) membahas perbaikan lebih spesifik ketika PIN aktif. Jangan menganggap perbaikan itu menjelaskan setiap kasus. Uji hasil per tahap tanpa merekam sandi.
3. **Manager yang tampil berbeda dari yang diminta.** [Bitwarden #20743](https://github.com/bitwarden/clients/issues/20743) melaporkan Chrome menawarkan dialog passkey bawaan alih-alih ekstensi. Jangan menyamakan munculnya passkey dengan keberhasilan memakai provider pilihan.
4. **Popup bisa berada di luar halaman web.** [Forum Bitwarden](https://community.bitwarden.com/t/open-the-popup-window-as-a-modal-dialog-on-macos/83350) melaporkan perilaku jendela tambahan di Safari fullscreen. Gunakan sebagai kasus pembanding untuk Chrome, bukan bukti bahwa Chrome identik. Tampilan tab di HP tidak otomatis memuat UI sistem.
5. **Rujukan non-browser.** [Nudge](https://github.com/macadmins/nudge/blob/main/README.md) memperlihatkan pola penundaan oleh pengguna di macOS. [swiftDialog](https://github.com/swiftDialog/swiftDialog) menyediakan antarmuka notifikasi sendiri. Relevansinya pada pemberitahuan status dan penundaan tugas, bukan menggantikan dialog autentikasi Apple.

## 3. CAPTCHA: otomatisasi yang tersedia dan batas buktinya

**Verifikasi tanpa tindakan pengguna memang ada.** [Apple Automatic Verification](https://support.apple.com/en-gb/102591) berlaku pada aplikasi atau situs yang mendukung. [Cloudflare Private Access Tokens](https://developers.cloudflare.com/cloudflare-challenges/reference/private-access-tokens/) menjelaskan bahwa sinyal ini dapat mengurangi langkah, bukan menjamin halaman tantangan hilang. Sumber tersebut tidak membuktikan dukungan universal pada Chrome macOS milik Dani. Verifikasi yang diselesaikan oleh situs atau perangkat tidak sama dengan agent menyelesaikan teka-teki interaktif.

| Temuan | Bukti | Implikasi untuk status tugas |
|---|---|---|
| Waktu tunggu sesi berbeda dari umur hasil verifikasi | [Google reCAPTCHA](https://developers.google.com/recaptcha/docs/verify) menyatakan hasil respons berlaku dua menit dan sekali pakai. [Cloudflare Turnstile](https://developers.cloudflare.com/turnstile/get-started/server-side-validation/) menyatakan lima menit dan sekali pakai. | Ini masa berlaku setelah hasil diterbitkan, bukan batas waktu Dani menjawab Telegram. Setelah jeda, baca keadaan halaman sekarang. |
| Penutupan, kedaluwarsa, kegagalan, dan keberhasilan berbeda | [Dokumentasi hCaptcha](https://docs.hcaptcha.com/configuration) dan [komponen resmi React](https://github.com/hCaptcha/react-hcaptcha/blob/master/README.md) membedakan peristiwa tersebut. | Sinyal internal integrasi situs tidak otomatis tersedia untuk plugin browser. Bila hanya tampak widget hilang, statusnya belum terbukti, bukan pasti gagal atau sukses. |
| Lebih dari satu widget pada halaman | [React Turnstile #119](https://github.com/marsidev/react-turnstile/issues/119) melaporkan beberapa widget tertahan pada status menunggu. | Uji halaman login dan pendaftaran berdampingan. Status di area lain tidak membuktikan form tujuan berhasil. |
| Verifikasi dapat kembali berulang | [Dokumentasi Cloudflare](https://developers.cloudflare.com/cloudflare-challenges/troubleshooting/challenge-solve-issues/) dan [laporan r/CloudFlare](https://www.reddit.com/r/CloudFlare/comments/1xvmen6/need_help_with_verification_loop/) menggambarkan perulangan meski pengguna merasa sudah selesai. | Bedakan menunggu, kembali ke tantangan, dan hasil situs. Hentikan pengulangan otomatis yang tidak menghasilkan kemajuan; jangan menggandakan submit. |

**Urutan bukti:** amati hasil tindakan bisnis pada situs terlebih dahulu. Jika halaman tujuan dan akun benar sudah dikonfirmasi, lanjut meski widget lama masih terlihat. Jika widget menghilang tanpa bukti hasil, periksa konteks. Jika situs meminta kehadiran pengguna, pertahankan tab dan beri tahu Dani satu kali. Setelah kendali dikembalikan, nilai ulang hasil tanpa mengulang langkah yang sudah terjadi.

## 4. Proyek paling dekat dengan Hermes dan Telegram

| Referensi | Bukti yang ditemukan | Adaptasi yang relevan |
|---|---|---|
| [Hermes Human Handoff](https://github.com/humanitylabs-org/hermes-human-handoff) · [kode pemulihan sesi](https://github.com/humanitylabs-org/hermes-human-handoff/blob/7ae46d31e1d50533d9d7c8c01b774340b62f7e09/src/hermes_human_handoff/cli.py#L637-L674) | Mempertahankan sesi dan menyediakan alih kendali berbatas waktu. Host sasaran Linux headless. | Ambil pola masa berlaku, pemulihan dan verifikasi selesai; jangan mengganti Chrome Mac dengan sesi Linux. |
| [browser-handoff](https://github.com/synacktraa/browser-handoff) · [status hasil](https://github.com/synacktraa/browser-handoff/blob/1010d8897c4543e40969a7228d4e0ab5b4cb3437/browser_handoff/handoff.py#L160-L177) | Memisahkan waktu menunggu pemilik membuka akses dan waktu melakukan interaksi. | Bedakan belum dibuka, sedang dikendalikan, ditutup, selesai dan habis waktu. Bukan bukti Telegram Mini App sudah tersedia. |
| [Pilot Browser](https://github.com/ajstars1/pilot-browser) | Dokumentasi proyek menyatakan pekerjaan agent dijeda dan pandangan agent ditutup selama pengambilalihan. | Acuan privasi dan kendali tunggal. Uji bahwa semua jalur observasi ikut berhenti, bukan hanya layar agent. |
| [Verge Browser](https://github.com/zzzgydi/verge-browser/blob/main/docs/guides/human-handoff.md#L194-L209) | Dokumentasi membedakan berakhirnya izin masuk dari penutupan koneksi aktif. | Stop harus mengakhiri kendali yang sudah tersambung. Jangan hanya menolak koneksi baru. Jangan mengakhiri browser saat hanya bermaksud menjeda agent. |
| [Hermes #102731](https://github.com/NousResearch/hermes-agent/issues/102731) dan [Browser Use #4798](https://github.com/browser-use/browser-use/issues/4798) | Permintaan fitur untuk pengambilalihan Chrome lokal dan masalah waktu tunggu langkah selama pause. | Ini laporan kebutuhan, bukan bukti API stabil sudah tersedia di versi sekarang. Uji perjalanan penuh tanpa menahan satu panggilan agent berjam-jam. |

## 5. Usulan uji pembeda untuk PRD 1.2

Semua di bawah ini belum dijalankan. Gunakan acuan GitHub dan instalasi aktif secara terpisah. Jangan mencatat isi field privat.

| Urutan | Kasus | Bukti lulus |
|---|---|---|
| 1 | Verifikasi yang sebelumnya otomatis, diulang pada kondisi setara | Selesai tanpa intervensi tambahan; catat jumlah tindakan manusia, hasil situs dan akun. |
| 2 | Dialog muncul terlambat, fokus berubah, dua tugas meminta verifikasi pada saat berdekatan | Tidak salah sasaran. Tidak ada tindakan pada halaman yang terhalang. |
| 3 | Manager terbuka tetapi form belum terisi, atau situs sudah auto-submit | Status terpisah; tidak ada submit kedua atau klaim login prematur. |
| 4 | Tantangan selesai sendiri, kedaluwarsa, berulang, atau dua form berada dalam satu halaman | Hasil form yang tepat menjadi bukti; tidak ada perulangan tak terbatas atau notifikasi ganda. |
| 5 | Dani membuka permintaan setelah jeda panjang | Status interaksi diperbarui. Pekerjaan lain tetap berjalan. Tidak menggunakan hasil lama sebagai izin baru. |
| 6 | Take Over, putus jaringan, Stop ketika koneksi masih terbuka, lalu kembali | Maksimal satu pengendali; tidak ada input terlambat. Stop final. Tanpa Stop, setelah handback sah lanjut dari posisi aktual. |
| 7 | UI sistem tidak terlihat di tampilan tab Telegram | Beri status jujur bahwa verifikasi pada Mac mungkin diperlukan. Tidak meneruskan input ke tab di belakang dialog. |

**Rekomendasi prioritas:** mulai dengan pengukuran keberhasilan per tahap dan pengujian perbedaan dua revisi. Gunakan hasilnya untuk memilih perbaikan. Jangan menambah ketergantungan proyek baru hanya berdasarkan kemiripan fitur di README.
