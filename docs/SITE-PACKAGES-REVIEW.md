# Audit ulang paket situs setelah tahap 6

16 Desember 2026 · `codex/chrome-site-extensions` · kode `cbf4808` · [PRD](superpowers/specs/2026-12-16-site-extensions-design.md) · [Audit awal](SITE-EXTENSIONS-AUDIT.md)

**Hasil audit awal.** Saat audit, Hermes sudah dapat memasang dan membaca data dari beberapa situs. [F7](superpowers/plans/2026-12-16-site-extension-host.md#hasil-uji-f7) kemudian memisahkan aturan pekerjaan sosial dalam simulasi lokal. Ukuran berhasilnya sederhana. Setelah paket Threads dilepas, semua pengetahuan tentang permintaan pesan, balasan dan posting Threads ikut hilang dari pilihan otomasi. Katalog riset tetap berfungsi. Hermes masih bisa menjelajahi kedua situs secara biasa.

## Apa yang harus bisa diganti

| Pemilik | Tanggung jawab | Contoh |
|---|---|---|
| Plugin | Menyimpan versi paket per profil, mencari paket sesuai origin dan halaman, mencocokkan kontrol bernama dan menyimpan status pekerjaan bila perlu. | Membedakan dua tombol bernama sama di dalam objek berbeda. |
| Ekstensi situs | Menyediakan kontrol bernama dan kode otomasi opsional. Kode mengelola urutan, percabangan dan bukti hasil tiap pekerjaan. | Kode mendeteksi permintaan baru. Jika balasan membutuhkan model, ekstensi memanggilnya saat menyusun teks. |
| Hermes | Menyusun dan menguji katalog, menggunakan kontrol langsung melalui `browser_exec` native dan mengelola jadwal yang diminta. | Hermes bisa membuka kotak masuk meski otomasi balasan sedang nonaktif. |

Dalam contoh jualan, pengguna bisa meminta Hermes menerima permintaan pesan dan membalas DM. Bila penerimaan berhasil tetapi balasan gagal, percobaan berikutnya melanjutkan dari percakapan yang sudah aktif. Menghapus alur balasan tetap menyisakan penerimaan dan navigasi. Jadwal, akun, isi pesan serta riwayat tindakan tersimpan terpisah dari pengetahuan situs.

Untuk situs riset, pengguna bisa meminta Hermes membuka sumber pertama atau membandingkan dua hasil. Keduanya dapat memakai satu kontrol pencarian tanpa akun atau kotak masuk. Menambahkan pekerjaan seperti memilih proyek di aplikasi video cukup dengan mengubah paket bila operasi browser yang tersedia sudah memadai. Ini contoh rancangan. Belum ada paket aktif untuk pekerjaan tersebut.

## Hasil pemeriksaan cabang saat audit

| Pertanyaan | Bukti pada `cbf4808` | Akibat |
|---|---|---|
| Apakah Threads terpasang otomatis? | Profil kosong tidak menemukan [contoh Threads](examples/threads-navigation.json). Uji sementara memasang contoh ini dan katalog riset, menonaktifkan Threads, lalu memulihkannya. Katalog riset tetap terbaca. | Pertahankan [penyimpanan per profil dan pemilihan versi](../site_packages.py#L333). Pada revisi audit, menonaktifkan masih menyisakan berkas dan belum ada perintah hapus satu paket. [F3](superpowers/plans/2026-12-16-site-extension-host.md#f3-siklus-hidup-paket) menambahkan penghapusan. |
| Apakah katalog bisa memuat banyak kontrol berbeda? | [Format 1](../site_packages.py#L52) menolak tombol mandiri, peta dua kontrol bernama dan properti `actions`. Dua paket di rute yang sama menghasilkan [`conflict`](../site_reader.py#L29). | Keterbatasan itu masih berlaku untuk format 1. [Format 2](TUTORIAL.md#use-named-controls) mendukung kontrol bernama sejak F4. |
| Apakah alurnya dapat dilepas? | Pada revisi audit, plugin menentukan empat jenis pekerjaan sosial dan menampilkan `site_draft` di profil kosong. | F7 memindahkan [pemilihan aksi](../tests/fixtures/sites/sosial/automation.py#L177) dan [pemeriksaan hasil](../tests/fixtures/sites/sosial/automation.py#L112) ke ekstensi uji yang bisa dilepas. Batas simulasi lokal tetap berlaku. |
| Apakah sesi baru selalu memakai katalog? | [Uji Chrome](../tests/live_site_packages.py#L92) memanggil pembaca secara eksplisit. [Tahap 1](superpowers/plans/2026-12-16-site-reader.md) memakai respons model terprogram. Saat audit, cara membuka katalog hanya ada di [isi skill](../skills/chrome-profiles/SKILL.md#L10). F4 menambah katalog pada [deskripsi registrasi](../plugin.py#L883). | [Pengujian F4](superpowers/plans/2026-12-16-site-extension-host.md#hasil-uji-f4) membedakan pemilihan spontan dalam sesi biasa dari mode sekali jalan. |
| Apakah kontrol yang ditemukan siap diklik? | [Pembaca](../site_reader.py#L46) hanya melaporkan kecocokan. Pada [uji Threads sebelumnya](superpowers/plans/2026-12-16-site-compatibility.md), bagian tengah tautan Permintaan masih terhalang sampai digulir. | Berikan acuan kontrol yang bisa dicari ulang dalam konteks terkini. Periksa kesiapan sebelum interaksi dan buktikan perubahan sesudahnya. |

### Riwayat tindakan dapat tertukar

**Hasil F1.** [Pengamatan](../site_observer.py#L245) dan [eksekusi](../tests/fixtures/sites/sosial/automation.py#L214) memakai [identitas yang sama](../site_observer.py#L16). Dalam [pengujian ulang di Chrome](../tests/live_site_publishing.py#L134), A menerima satu publikasi meski paket diperbarui lalu diganti. B menerima satu publikasi setelah pekerjaan baru membentuk titik awal sendiri. Kedua situs mencatat nol balasan komentar. [Catatan F1](superpowers/plans/2026-12-16-site-extension-host.md#f1-riwayat-terpisah) menjelaskan migrasi dan batas uji.

**Sebelum F1.** Pemeriksaan halaman memakai origin dan rute. Pengamatan dan eksekusi mengelompokkan riwayat berdasarkan ID paket, akun dan jenis pekerjaan. Ini mencampurkan identitas paket dengan identitas situs.

Uji memakai [PublishingTests](../tests/test_site_publishing.py) dalam direktori sementara, indeks dan SQLite asli, serta DOM dan tombol tiruan. Setiap baris dimulai dari keadaan bersih. Akun, ID sasaran dan waktu jadwal dibuat sama. A dan B memakai port lokal berbeda dan mewakili dua situs independen.

| Skenario | Hasil teramati | Hasil yang diinginkan |
|---|---|---|
| Publikasi di A, perbarui versi paket di A, ulangi jadwal sama. | `verified` lalu `already_handled`, satu klik. | Pertahankan. |
| Publikasi di A, pindahkan ID paket yang sama ke B pada versi berikutnya, kosongkan daftar, ulangi jadwal. | B menjawab `already_handled` meskipun B belum pernah memublikasikan apa pun. | B tidak mewarisi bukti A. Periksa cakupan dan titik awal B sendiri. |
| Amati komentar di A. Pindahkan paket ke B, sediakan ID komentar dan penulis yang sama, langsung panggil balasan tanpa pengamatan di B. | Satu klik tiruan dan `verified`. | Tidak ada klik berdasar pengamatan A. |
| Publikasi di A, nonaktifkan paket, pasang salinan dengan ID berbeda di A, buat titik awal dan ulangi rencana serta waktu yang sama. | Dua kali `verified`, dua klik tiruan. | Tetap satu untuk kejadian yang sama meski paket diganti. |

**Pemeriksaan ulang di Chrome asli.** Tiga percobaan terpisah menggunakan [halaman lokal tahap 5](../tests/live_site_publishing.py#L15), dua server loopback dan dispatcher Hermes native. Setiap percobaan memakai tiga tugas baru dengan waktu terjadwal yang sama. Konteks cron dibuat oleh pengujian. Semua masukan tetap dan sintetis. Server lokal menghitung kejadian saat tombol aktif.

1. Di A, pasang paket `post` dan `comment`, buat titik awal, ulangi satu rencana publikasi dan amati satu komentar baru. Hasilnya satu publikasi dan satu pengulangan yang dicegah. Di tugas kedua, ganti ID paket publikasi dengan `copy` pada A, buat titik awal dan ulangi rencana yang sama. Server A mencatat publikasi kedua dalam ketiga percobaan.
2. Di tugas ketiga, pasang versi baru dengan ID awal pada B. Samakan ID akun, posting, komentar dan penulis dengan A. Saat memakai **job berbeda tanpa pengamatan B**, kedua pemanggilan menghasilkan `unbound`, nol klik di B. Pertahankan pemeriksaan ini.
3. Saat memakai **job yang sama tanpa pengamatan B**, publikasi mendapat `already_handled`. Pemanggilan eksplisit untuk komentar mendapat `verified` dan server B menerima satu kejadian. Setelah mengulang percobaan dengan **job yang sama dan pengamatan ulang di B**, status pengamatan komentar adalah `ok` dengan nol komentar baru. Pemanggilan eksplisit masih menghasilkan satu kejadian di B. Ini menguji keputusan helper saat dipanggil. Belum ada bukti agent akan memilih tindakan itu sendiri.

Pisahkan dua hal. Untuk mencari halaman, pakai origin lengkap dan konteks halaman. Untuk mengenali efek yang sama, pakai identitas situs, akun, jenis efek, sasaran dan kejadian. Gunakan origin sebagai identitas situs bawaan. Satukan alias hanya jika diketahui mewakili layanan dan akun yang sama. ID atau versi paket saja tidak membuktikan hal itu. Lindungi riwayat lama yang belum pasti saat migrasi. Jangan menganggap semua kejadian lama sebagai pekerjaan baru.

## Perbandingan dengan tiga cabang lama

| Cabang | Yang terjadi | Yang masih berguna |
|---|---|---|
| [refactor/native-browser-site-controls](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/3f9d35093d942201bb0840ac3ab6f939705e05de/plugin.py#L618) | Bantuan Gemini dan Flow berada di provider. [Kode umum mengimpor modul Flow](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/3f9d35093d942201bb0840ac3ab6f939705e05de/browser_apps.py#L21). [Catatan uji](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/3f9d35093d942201bb0840ac3ab6f939705e05de/PLAN.md#L486) mencatat agent sempat melewati pencatatan eksplisit, kemudian beberapa temuan berhasil disimpan. | Simpan konteks dan bukti hasil per situs. Uji pelepasan paket sampai provider bisa dimuat tanpa semua contoh. |
| [restore-native-browser](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/28f037420f770089260d5bfcf2326a3a3eeda127/plugin.py#L787) | Pendaftaran pengganti mengubah handler dan skema. [Parser](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/28f037420f770089260d5bfcf2326a3a3eeda127/harness_access.py#L18) menolak bentuk klik koordinat. [Uji historis ElevenLabs](../PLAN.md#stable-0210-verification) mencatat klik yang sama berhasil di versi stabil. | Pertahankan pilihan sasaran bernama di paket. Biarkan seluruh operasi browser native tetap tersedia. |
| [experiment/mac-native-click-catalog](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/683e3d7b8fa03cc645599e213f6c5722561056b3/relay.py#L554) | Perekaman berjalan di relay. [Catatan uji](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/683e3d7b8fa03cc645599e213f6c5722561056b3/PLAN.md#L55) memuat kasus klik yang tidak terekam dan [perbaikan yang benar-benar memakai ulang hasil](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/683e3d7b8fa03cc645599e213f6c5722561056b3/PLAN.md#L71). [Kunci penyimpanan](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/683e3d7b8fa03cc645599e213f6c5722561056b3/button_catalog.py#L23) tidak membedakan rute. | Cari di dalam konteks yang tepat. Ukur apakah katalog dipakai sebelum pemindaian umum. Serahkan penulisan kepada Hermes. |

Uji ulang tanpa membuka situs lama menggunakan masukan `click(10, 20)`. Di `3f9d350`, `has_site_request` menghasilkan `False` sehingga kode biasa diteruskan. Di `28f0374`, `site_request` menghasilkan `ValueError`. Di `6b9b106` dan `cbf4808`, hook hanya mengubah sesi. Pada `683e3d7`, dua panggilan `ButtonCatalog.remember` untuk tombol `Open` dengan origin, peran dan lingkup sama menyisakan hanya selector kedua. Ini membuktikan benturan penyimpanan. Tidak ada pengamatan salah klik di situs nyata pada audit ini.

## Yang dipelajari dari komunitas

| Sumber | Implikasi untuk Hermes |
|---|---|
| [Browser Harness](https://github.com/browser-use/browser-harness/blob/main/CONTRIBUTING.md) mendokumentasikan pengetahuan per situs berupa selector, alur dan kondisi khusus. [Petunjuk induknya](https://github.com/browser-use/browser-harness/blob/main/SKILL.md) menyebut dukungan ini opsional. | Gunakan pola pengetahuan yang disusun agent. Pencocokan paket tetap memakai origin lengkap. [Uji lokal awal](SITE-EXTENSIONS-AUDIT.md) menemukan dua host berbeda dapat memilih folder domain yang sama. |
| Pengguna [Browser Harness #155](https://github.com/browser-use/browser-harness/issues/155) menjelaskan mengapa Hermes dapat menyusun ulang langkah meski panduan situs sudah tersedia. [Hermes #14405](https://github.com/NousResearch/hermes-agent/issues/14405) membahas persoalan pemuatan yang sama. | Sebutkan katalog pada deskripsi skill Chrome yang sudah ada. Uji dengan instruksi biasa di sesi baru tanpa menyebut nama helper, berkas atau paket. Ukur berapa kali agent benar-benar memakainya. |
| [OpenCLI](https://github.com/jackwener/opencli/blob/main/docs/guide/plugins.md) memisahkan pemasangan dan pelepasan paket. [Pengguna #1922](https://github.com/jackwener/OpenCLI/issues/1922) melaporkan sejumlah perintah gagal dimuat setelah perubahan kontrak saat pembaruan. | Pertahankan pembaca format 1 saat memperkenalkan paket baru. Baca manifest sebagai data. Jalankan kode ekstensi yang dipilih di luar proses provider. |
| [Playwright](https://playwright.dev/docs/pom) memusatkan selector dan menyediakan operasi yang dapat digunakan kembali. [Locator](https://playwright.dev/docs/locators) dicari ulang saat dipakai. [Usulan Stagehand #1555](https://github.com/browserbase/stagehand/issues/1555) menguraikan kerentanan XPath terhadap sisipan elemen. | Beri kontrol nama tetap yang terpisah dari letaknya saat ini. Uji perubahan susunan DOM dan dua label identik. |
| [Pengguna workflow-use #165](https://github.com/browser-use/workflow-use/issues/165) mendapat nol kejadian pada revisi tertentu walaupun browser terbuka. [Pengembang FluidExtension](https://raw.githubusercontent.com/Trebuuu/fluidextension/main/src/content/threads.js) mencatat permintaan pesan belum memiliki kolom balasan dan tombol kirim baru muncul setelah ada isi. | Keberhasilan merekam klik tidak membuktikan konteks dan hasil. Letakkan percabangan semacam ini dalam paket yang memahami halaman tersebut. Verifikasi ulang saat UI berubah. |

Laporan issue di atas menggambarkan pengalaman pada konfigurasi pelapor. Kesesuaiannya dengan instalasi ini perlu dibuktikan lewat pengujian lokal.

## Urutan yang disarankan

Urutan di bawah merangkum audit awal pada `cbf4808`. [Rencana fondasi F1–F7](superpowers/plans/2026-12-16-site-extension-host.md) memperbarui urutan kerja setelah pengujian `no_agent` di `1d97dbe`.

1. **Pisahkan riwayat.** Jadikan empat skenario di atas tes regresi. Pertahankan pembacaan versi lama dan perilaku native. Jangan membawa kekeliruan identitas ini ke otomasi baru.
2. **Buktikan katalog lintas situs.** Tambahkan pilihan kontrol bernama per halaman, konteks akun atau objek bila diperlukan, dan cara menggunakan kontrol itu kembali lewat `browser_exec`. Gunakan dua situs simulasi berbeda, satu publik dan satu dengan akun. Uji penemuan dari sesi baru sebelum mengembangkan aksi tambahan.
3. **Pindahkan logika pekerjaan ke ekstensi.** Uji [tiga cara memakai kontrol yang sama](superpowers/specs/2026-12-16-site-extensions-design.md#tiga-cara-memakai-satu-ekstensi). Pisahkan kode otomasi dari data katalog. Buktikan jalur kode dapat berjalan tanpa panggilan model dan jalur chatbot hanya membutuhkan model pada langkah yang relevan. Pertahankan pemeriksaan sasaran dan catatan efek.
4. **Buktikan paket bisa dilepas.** Uji penghapusan satu alur, lalu semua versi satu paket. Hentikan hanya pekerjaan terkait melalui Hermes. Muat ulang provider dengan profil kosong. Tidak boleh ada alat khusus DM atau cabang kode khusus situs yang tersisa. Pindahkan perilaku simulasi sosial ke data contoh dan pengujian setelah kesetaraan hasil terbukti.

Kriteria terperinci ada di [PRD lintas situs](superpowers/specs/2026-12-16-site-extensions-design.md#uji-paket-lintas-situs). Audit ini tidak mengaktifkan pekerjaan terjadwal atau mengubah kode.

## Lingkungan dan verifikasi

macOS 27.2.1 arm64, Python 3.14.9, Hermes 1.0.2 di `750c82d8c6ea`, Browser Harness 0.1.13, Chrome terpasang 159.0.8154.107. Arsip Git sementara untuk masing-masing revisi. Semua 57 berkas terlacak di `6b9b106` cocok dengan instalasi plugin profil default.

| Uji | `6b9b106` | `cbf4808` |
|---|---|---|
| `hermes plugins validate .` dan `hermes --run-module unittest discover -s tests -p 'test_*.py'` | Valid, 392 lulus | Valid, 461 lulus |
| [Host Hermes](../tests/native_host.py#L24) dengan profil kosong, handler dan skema native diperiksa | Utuh, tanpa `site_draft` | Utuh, ada `site_draft` |
| `hermes --run-module unittest discover -s tests -p live_site_packages.py` | Belum memiliki paket | Satu uji Chrome lulus, dua origin lokal, tiga tugas, pembersihan jendela lulus |

Uji benturan riwayat dan batas format merupakan percobaan tambahan di luar 461 tes bawaan. Tiga percobaan tambahan di Chrome masing-masing melaporkan `NATIVE_WINDOW_CLEANUP_PASS 0`. Semua klik pengujian terbatas pada halaman lokal. Tidak ada akun nyata yang diuji, pesan atau publikasi ke situs luar, maupun perubahan instalasi default.
