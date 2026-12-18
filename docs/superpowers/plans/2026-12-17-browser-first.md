# Verifikasi browser dan adaptasi ekstensi per situs

**18 Desember 2026 · [Pemasangan B5 dan Threads 7.5](#pemasangan-b5-dan-threads-75).** Hermes harian memakai `0e6c576` di cabang eksperimen. [Verifikasi awal](#verifikasi-akhir-dengan-codex-langsung) mencatat pengujian `5009bd5` sebelum pembaruan skill dan paket. Lihat [status di PRD](../specs/2026-12-16-site-extensions-design.md#kesiapan-pemakaian-harian).

17 Desember 2026 · Audit awal dokumen, kode dan riwayat pada `81223f5` · Cabang `codex/chrome-site-extensions`

**A1 lulus. A2 lulus di macOS dengan dua profil Chrome asli. A3 lulus untuk cakupan aktif di macOS. Uji pembaruan dan pelepasan A4 lulus. B1–B4 dan C1–C2 untuk T1–T3 lulus dalam cakupan pengujian di bawah ini.** Lihat [hasil B1](#hasil-b1), [hasil B2](#hasil-b2), [hasil B3](#hasil-b3) dan [hasil B4](#hasil-b4). [Checklist PRD](../specs/2026-12-16-site-extensions-design.md#7-urutan-implementasi-dan-syarat-lulus) memuat status tiap tahap. Lihat [hasil A1](#hasil-a1), [hasil A2](#hasil-a2), [hasil A3](#hasil-a3) dan [keputusan A4](#hasil-a4). Lihat [sumber C1](#hasil-c1), [pembuktian C2](#hasil-c2) dan [batas pembacaan asli](#pembacaan-asli).

## Pemasangan B5 dan Threads 7.5

18 Desember 2026 · macOS 27.2.1 · Chrome asli 159.0.8154.112 · Hermes 1.0.6 `bfc3c81caa28` · Python 3.14.9. GitHub mengonfirmasi [revisi pemasangan `0e6c576`](https://github.com/dhansxd/hermes-original-chrome-cdp/commit/0e6c5769ed2a9a73aef0e9bad093c04c28f96d33) di `codex/chrome-site-extensions`. Cabang `main` tetap di `9a55147`.

**Sebelum pemasangan.** Uji unit lulus 522/522 pada `3012509` dan 530/530 pada revisi pemasangan. Validasi kedua revisi lulus dengan peringatan akses variabel lingkungan pada skill dan impor internal Hermes pada peluncur. Delapan skenario kandidat lulus lewat Chrome dengan data lokal. Satu menguji pemilihan, jeda dan kelanjutan di dua profil, dua menguji pemantau dan alur balasan Threads, lima menguji media per situs. Lihat [hasil B5](#hasil-b5) dan [batas pengujian Threads](#threads-75).

**Pemasangan dan pemulihan.** Pengelola plugin resmi memasang revisi penuh dengan `--ref`. SHA dan isi 124/124 berkas terpasang cocok, termasuk [skill](../../../skills/chrome-profiles/SKILL.md). Gateway memuat ulang hook dan menyediakan tool pada sesi baru. Di jendela tugas sendiri, `browser_exec` memperbarui paket Threads dari 7.4 ke 7.5. Tugas baru membaca manifest pada ketujuh origin. Perbandingan indeks menunjukkan hanya penambahan dan pengaktifan Threads 7.5. Versi sebelumnya tetap tersimpan. Pada profil terpisah, uji pemulihan dari cadangan lokal berhasil memasang `3012509`, mengembalikan perubahan skill harian sesuai berkas asal, dan mengaktifkan kembali Threads 7.4 dengan `restore_site` pada salinan data. Empat paket lain tetap aktif.

**Lima percakapan baru.** Setiap sesi memakai `openai-codex` langsung dengan `gpt-6.3-astra` dan opsi `--reasoning xhigh`. Riwayat tool menunjukkan kelimanya membaca skill yang memuat pemilihan profil. Permintaan hanya menyebut tujuan dan batas uji.

| Permintaan | Hasil yang diperiksa |
|---|---|
| Periksa ekstensi unggah dan status otomasi Threads di Hermes harian | Hermes menyebut Facebook 1.1, Instagram 1.0, Threads 7.5, TikTok 1.1 dan YouTube 1.1. Pemantauan biasa dan tersembunyi, penerimaan dan balasan tersedia tanpa jadwal aktif. |
| Siapkan penghitung tanpa model untuk dua profil Chrome | Di profil Hermes sementara, Hermes menggunakan `set_automation_profiles` untuk [paket riset](../../../tests/fixtures/sites/riset/manifest.json). Pembacaan ulang menemukan dua peluncur tanpa jadwal. |
| Jeda hanya profil pertama | Peluncur pertama dijeda, yang kedua tetap aktif. |
| Lanjutkan profil pertama | Kedua profil kembali aktif. Nama kedua peluncur tetap sama dan tidak ada duplikat. |
| Buka arsip terbaru lalu sebutkan judulnya | Di situs lokal dengan tombol dan otomasi yang menuju arsip yang sama, Hermes memakai `site_manifests` dan `run_site_step` di `browser_exec`. Server menerima satu permintaan arsip lewat otomasi. Judul acak cocok dan jumlah jendela kembali seperti semula. |

**Batas bukti.** Pengujian pilihan profil lewat percakapan berhenti pada konfigurasi lokal. [Uji cron](#hasil-b5) memeriksa eksekusi terpisah. Satu keberhasilan memakai otomasi tidak menjamin setiap pilihan model. Tidak ada unggahan baru, penerimaan permintaan nyata atau DM terkirim. Isi konfigurasi dan jadwal harian tetap sama. Profil uji dihapus sesudah verifikasi.

## B5 Aktivasi per profil Chrome

1. Bandingkan [peluncur pekerjaan lama](../../../site_runner.py) pada `3012509` dan kandidat. Gunakan pengguna dan data situs sintetis serta profil Hermes sementara. Periksa pemutakhiran paket dan pencabutan peluncur.
2. Uji perubahan pilihan di luar paket dengan daftar dari `chrome_profiles`. Periksa akun, ID profil, perangkat, parameter, pekerjaan lain, pengulangan, kegagalan di tengah perubahan, jeda dan pemulihan. Pastikan kontrol manual tetap tersedia.
3. Jalankan penghitung lokal tanpa model lewat cron Hermes dan Chrome asli. Jeda satu profil, pertahankan profil lain, lalu lanjutkan tanpa mengulang entri. Verifikasi pembersihan dan catat batas pembuktian. Perbarui skill bawaan serta tutorial mengikuti hasil.

### Hasil B5

18 Desember 2026 · macOS 27.2.1 · Chrome asli 159.0.8154.112 · Hermes 1.0.6 `bfc3c81caa28` · Python 3.14.9. Pembanding `3012509`. Kandidat lokal di atas commit yang sama dengan SHA-256 [peluncur](../../../site_runner.py) `d7f147bf4835` dan [skill](../../../skills/chrome-profiles/SKILL.md) `7ce7fa25745b` (awalan). Profil Hermes sementara digunakan untuk seluruh uji cron. Situs uji hanya berjalan di loopback.

| Skenario | Hasil |
|---|---|
| Regresi | `hermes --run-module unittest discover -s tests -p 'test_*.py'` lulus 522/522 pada pembanding dan 530/530 pada kandidat termasuk perubahan lokal sebelumnya. `hermes plugins validate .` lulus dengan dua peringatan yang sama tentang akses variabel lingkungan di skill dan impor internal oleh peluncur. |
| [Cron dan browser asli](../../../tests/live_site_no_agent.py) | Pada kedua revisi, penghitung tetap mengenali ID sesudah proses dimulai ulang. Pembaruan mempertahankan pekerjaan yang masih ada dan menghentikan peluncur fungsi yang dihapus. |
| [Pemilihan profil](../../../tests/test_site_automation.py) | Empat tes awal dan uji cron dua profil gagal pada pembanding karena fungsi pemilihan belum ada. Pada kandidat, 20/20 tes peluncur lulus. Pengujian tambahan menemukan penggantian ikatan akun menjadi pekerjaan publik bila peta akun terlewat. Perbaikannya mempertahankan pilihan lama. Jeda sebelum tindakan mencegah klik dan mempertahankan langkah manual. Kegagalan pembuatan peluncur kedua membatalkan perubahan pertama. |
| [Dua profil Chrome](../../../tests/live_site_no_agent.py#L374) | Masing-masing menghitung satu entri baru. Setelah jeda dan pembaruan paket, peluncur pertama mengembalikan `inactive` dan profil kedua menghitung nol entri baru. Profil pertama kembali menghitung nol sesudah dilanjutkan. Empat kunjungan, tanpa model. |
| [Skill dan Threads 7.4](../../../tests/live_threads_monitor.py#L108) | Skill lama belum menyediakan contoh untuk dijalankan. Uji mengeksekusi contoh baru lima kali dengan pilihan berbeda. Cron membaca dua daftar simulasi untuk akun yang cocok, mengembalikan `account_mismatch` di profil lain dan `inactive` setelah jeda. Tidak ada percakapan terbuka, pemanggilan model, aktivasi draf atau pengiriman. Ini menguji kode contoh dari skill, bukan keputusan model saat menerima percakapan bebas. |

Pada uji tambahan, `all` menghasilkan tepat satu peluncur untuk setiap ID pada daftar asli dari `chrome_profiles`. Dua peluncur sebelumnya tetap sama. Jumlah jadwal sementara tetap dua. Pembersihan jendela terkonfirmasi. SHA-256 indeks ekstensi dan berkas jadwal Hermes harian tetap sama. Tidak ada pemasangan kandidat pada profil harian.

## Threads 7.5

18 Desember 2026 · Hermes 1.0.6 · Chrome 159 di macOS · Profil Hermes sementara. [Paket](../../examples/threads/manifest.json) memakai peluncur B5 yang sama seperti kandidat lokal sebelumnya. [Panduan operasi dan pemilihan profil](../../TUTORIAL.md#manage-threads-requests-and-replies-separately). Tidak ada perubahan pada provider, Hermes core, jadwal harian atau paket yang terpasang.

| Tugas | Dasar keputusan dan adaptasi | Bukti dan batas |
|---|---|---|
| T4 · Daftar | Lanjutkan adaptasi [FluidExtension `59f365299`](https://github.com/Trebuuu/fluidextension/blob/59f365299eb73030bce7999eb993c8f6cc73cc4e/src/content/threads.js#L151-L166) pada T1. Gunakan [rute dan identitas daftar](../../examples/threads/automation.py#L327) dari DOM Threads. Tiap peluncur memiliki satu rute. | Pemeriksaan baca saja melalui `browser_exec` menemukan satu tautan Tersembunyi dan penanda kosong “Tidak ada permintaan tersembunyi”. Dua tugas cron `pantau_permintaan` pada akun yang sama mengembalikan `ok` untuk kedua daftar kosong. [Simulasi](../../../tests/live_threads_monitor.py#L167) menguji perubahan, pengulangan, tautan berparameter dan akun berbeda. |
| T5 · Terima | [Catatan FluidExtension](../../SITE-EXTENSIONS-AUDIT.md) memisahkan penerimaan dari isian balasan. [Kode lokal](../../examples/threads/automation.py#L584) memakai ID percakapan, akun, tautan, lawan bicara dan waktu. Gunakan `effect` dengan ID permintaan yang stabil. Teks pratinjau tidak menentukan identitas. | [Dua daftar simulasi](../../../tests/live_threads_monitor.py#L184) melewati patokan lama, menolak lawan bicara berbeda, memeriksa perpindahan ke chat dan menahan klik tanpa bukti. Tidak ada panggilan model untuk penerimaan. |
| T6 · Balasan | Pertahankan [pembaca T2](../../examples/threads/automation.py#L21), tiket sekali pakai dan pemeriksaan T3. Terapkan pola pencarian ulang tombol Kirim dari FluidExtension setelah kolom terisi. [Jalur balasan](../../examples/threads/automation.py#L680) memakai ID pesan masuk terakhir, pemeriksaan editor dan bukti pesan keluar baru. Model mendapat aturan dan fakta layanan dari parameter pekerjaan. | [Uji lokal](../../../tests/live_threads_monitor.py#L279) memakai respons model rekaan. Draf manual tetap utuh, balasan pemilik saat model berjalan membatalkan draf, konfirmasi hilang tidak memicu klik kedua. Pemeriksaan laporan cron dan SQLite tidak menemukan contoh isi percakapan. |

**Pembanding.** Kode `3012509` memasok paket 7.2. Salinan lokal sebelum perubahan dan paket harian 7.4 memiliki SHA-256 modul yang sama, awalan `361315c2d5bb`. Pengulangan terpisah pada 7.4 menolak tiga pekerjaan baru saat pengikatan. Pada percobaan awal, uji lain yang berjalan bersamaan mengubah daftar jendela saat pemeriksaan pembersihan. Selanjutnya jalankan uji Chrome secara berurutan. [Uji media](../../../tests/live_threads_media.py) memeriksa unggahan lokal, dua profil Chrome, pemulihan 7.4, pengaktifan ulang dan pelepasan tanpa mengganggu paket lain.

**[Alur gabungan](../../../tests/live_threads_monitor.py#L243).** Setelah pengambilan patokan, uji memunculkan satu permintaan tersembunyi dan memindahkan percakapan yang sama ke inbox simulasi. Model simulasi mengembalikan respons tidak valid pada percobaan pertama. Daftar lama masih memuat permintaan tersebut. Pengulangan memakai bukti penerimaan yang tersimpan. Pada kandidat awal `e231ec4eb692`, pemberitahuan sistem lama yang baru dimuat membuat pembaca seluruh riwayat gagal membuktikan balasan keluar. Hasil `sent` nol. [Pemeriksaan akhir](../../examples/threads/automation.py#L534) membaca ekor percakapan pada waktu aktivitas terbaru, memeriksa ID sebelum dan sesudah, arah, teks dan editor kosong. Uji ulang dengan perubahan waktu di sidebar lulus. Server lokal mencatat tepat satu penerimaan dan satu pengiriman untuk dua respons model.

**Regresi.** Pada `3012509`, salinan awal 7.4 dan kandidat 7.5, jalankan `hermes --run-module unittest discover -s tests -p live_threads_monitor.py -k test_monitor -k test_reply_drafts`. Dua skenario lama lulus pada ketiganya. Lima skenario tambahan lulus pada kandidat melalui cron Hermes di Chrome asli dengan halaman lokal. Untuk mengulangnya, gunakan pola yang sama dan filter `-k test_hidden_ -k test_accept -k test_auto_reply`. SHA-256 modul akhir berawalan `f4e80a50bdf8` dan manifest `e93f36d63e06`.

**Pemeriksaan sebelum pemasangan.** Sebanyak 530 tes unit lulus sebelum dan sesudah perubahan. Validasi plugin lulus dengan dua peringatan yang sudah ada di B5. Pembersihan jendela uji terkonfirmasi. Berkas jadwal, indeks situs dan peluncur harian tetap identik.

**Batas verifikasi.** Tidak ada permintaan nyata yang dapat dipakai untuk menguji baris terisi. Tautan berparameter pada daftar tersembunyi, label tombol, perilaku editor dan bukti keluar masih memerlukan verifikasi pada pemakaian nyata. Tidak ada tindakan menerima atau mengirim pada akun asli.

## Temuan audit

| Pertanyaan | Bukti yang ditemukan | Keputusan |
|---|---|---|
| Apakah cabang ini berasal dari versi login? | `git merge-base 6b9b106 81223f5` menghasilkan `6b9b106`, ujung lokal `codex/chrome-login-verification`. [Perbaikan sesudah percabangan](2026-12-16-site-extension-host.md#perbaikan-dari-pemakaian-harian) mencakup waktu tunggu dialog dan panduan login. | Pakai pembanding login. Uji kandidat tanpa paket situs sebelum pekerjaan ekstensi. |
| Apakah browser sudah terbukti seluruhnya? | [F7](2026-12-16-site-extension-host.md#hasil-uji-f7) membandingkan Chrome asli di halaman lokal, sebagian perilaku native dan panduan login. Pengujian berikutnya mencatat 522 tes unit, validasi dan `SignInSkill`. [Uji autentikasi](../../../tests/live_native_auth.py) juga memakai sinyal dialog tiruan. | [Matriks A4](#a4-keputusan-kelulusan) mencatat kelulusan cakupan aktif di macOS. Windows fisik dan kasus yang ditunda tetap di luar hasil ini. |
| Apakah situs bisa dilepas? | [Pengelola](../../../site_packages.py) menyimpan versi di profil dan mencabut instalasi. [Pelaksana](../../../site_runner.py) memeriksa ikatan sebelum memanggil fungsi. [Threads](../../examples/threads/manifest.json) memiliki enam kontrol dan empat operasi di paket. Tidak ditemukan pemilihan Threads di provider. | Pertahankan format 2 dan pengelola yang ada. Sumber contoh boleh satu repo. [B1](#hasil-b1) membuktikan pembaruan dari direktori terpisah pada versi plugin tetap. |
| Bagaimana Hermes memilih cara menjalankan pekerjaan? | [Manifest Threads](../../examples/threads/manifest.json) mencantumkan empat nama pada satu daftar. [`run_site_step` dan `run_automation`](../../../site_runner.py#L493-L524) memberi konteks berbeda. [`baca_percakapan`](../../examples/threads/automation.py#L5-L14) memerlukan sesi halaman terbuka. | Jangan menyimpulkan semua nama bisa dijadwalkan. B3 dan B4 perlu menguji pemilihan jalur berdasarkan cara pemakaian paket, tanpa menanam aturan Threads di skill. |
| Apakah kesalahan paket pasti terisolasi? | `_check_functions` memeriksa sintaks dan nama. `_invoke` mengeksekusi modul Python tepercaya dalam proses pemanggil. Indeks profil dipakai bersama. [Draf Threads](../../examples/threads/automation.py) memakai `_sites`, `_publish`, `_ticket`, `_take`, `_key`, `_Context` dan posisi dalam `context.identity`. | Ketergantungan pada fungsi internal diperbolehkan. Uji B2 menilai dampak kegagalan pada browser dan pekerjaan lain. Paket Python tetap memerlukan sumber tepercaya. |
| Apakah riset sudah menjadi adaptasi? | [Audit komunitas](../../SITE-EXTENSIONS-AUDIT.md#pelajaran-dari-proyek-dan-komunitas) mencatat pola. [Enam kontrol](2026-12-17-threads-controls.md#paket-yang-diuji) berasal dari DOM asli. Tidak ditemukan jejak port fungsi FluidExtension ke revisi paket tertentu. | Untuk pekerjaan berikutnya rekam keputusan sampai hasil per fungsi, termasuk ketika sumber tidak cocok. Pemetaan Threads ada di T1–T3. |

## A Browser tanpa ekstensi

**Profil Chrome untuk pengujian.** Satu pemasangan per profil Hermes berlaku untuk semua profil Chrome pada situs yang cocok. Gunakan profil Chrome yang ditunjuk pengguna hanya sebagai pilihan uji Threads asli. Uji lintas profil dapat memakai situs simulasi. Untuk pengujian lain, boleh memilih profil Chrome asli lain satu per satu, termasuk saat situs belum login atau status pendaftarannya belum diketahui. Cocokkan profil dan akun tujuan di setiap percobaan. Halaman masuk saja tidak membuktikan bahwa akun belum terdaftar. Pilihan ini berlaku untuk tugas uji dan tidak mengubah profil bawaan Hermes.

### A1 Pembanding dan kode

Bandingkan `6b9b106` dengan SHA kandidat yang benar-benar dimuat. Periksa [aturan browser](../../../PLAN.md#acceptance), [panduan verifikasi](../../../README.md#development-and-verification) dan perubahan pada [provider](../../../plugin.py), [dialog](../../../native_auth.py) serta [skill](../../../skills/chrome-profiles/SKILL.md). Gunakan profil Hermes sementara yang setara dan kosong per revisi, dengan perangkat serta profil Chrome yang sama. Jangan mengganti instalasi harian. Rekam SHA, OS, Chrome, Hermes, Browser Harness, Python, jenis halaman dan jalur masuk Hermes. Samarkan identitas.

**Hasil pemeriksaan statis A1.** Pada saat audit, 57 berkas terlacak dari `6b9b106` sama dengan instalasi harian. Dibandingkan dengan cabang login, empat berkas plugin yang sudah ada berubah di `81223f5`, yaitu `native_auth.py`, `plugin.py`, `plugin.yaml` dan `skills/chrome-profiles/SKILL.md`. Ada pula modul baru untuk dukungan ekstensi. [Manifest plugin](../../../plugin.yaml) menambahkan `site_model` bahkan saat profil kosong. Periksa bahwa alat umum ini tidak memuat alur situs atau memicu model pada penjelajahan biasa.

Semua 392 nama metode tes unit lama masih ditemukan di antara 522 metode pada kandidat. Identitas tes yang sama belum menjamin isi yang sama. Bandingkan perubahan di [tes provider](../../../tests/test_provider.py), [tes dialog](../../../tests/test_auth_prompt.py) dan [tes autentikasi native](../../../tests/live_native_auth.py). Khusus `SignInSkill`, kandidat juga memeriksa instruksi katalog. Nilai hasil panduan terpisah dari keberhasilan autentikasi nyata.

Perintah verifikasi dari akar masing-masing instalasi uji mengikuti panduan repo.

```sh
git rev-parse HEAD
git status --short
hermes plugins validate .
hermes --run-module unittest discover -s tests -p 'test_*.py'
```

Bandingkan skenario yang sama. Perbedaan jumlah tes antarversi dicatat terpisah. Pastikan tidak ada paket aktif, pekerjaan situs atau perubahan pada handler dan skema native. Bedakan peringatan lama, kegagalan baru dan perilaku yang sengaja diperbaiki. Untuk bug, ulangi kegagalan pada revisi bermasalah, lalu jalankan skenario yang sama pada kandidat.

#### Hasil A1

**Lulus pada 17 Desember 2026 dengan satu perbedaan yang disengaja pada daftar tool.** Pembanding `codex/chrome-login-verification` adalah `6b9b10653d8f1aaf6e717b29680ad4a1bfa2f269`, sekaligus titik percabangan. Kandidat `codex/chrome-site-extensions` adalah `81223f5235eadce5406e5c0a3c9f1e7d35ad9957`.

**Lingkungan.** macOS 27.2.1 arm64, Chrome lokal 159.0.8154.107 dengan profil yang sama, Hermes 1.0.2 `750c82d8c6ea`, Browser Harness 0.1.13 dan Python 3.14.9. Pengelola plugin Hermes memasang setiap SHA dari Git lokal ke `HERMES_HOME` terpisah tanpa paket situs. Penyiapan pertama melewati 180 detik saat memasang dependensi. Pengulangan memakai salinan cache dependensi lokal per profil. Kedua instalasi bersih dan cocok dengan seluruh berkas terlacak, 57 pada pembanding dan 107 pada kandidat. Jalur modul provider yang dimuat mengarah ke `plugin.py` di instalasi masing-masing.

| Pemeriksaan | `6b9b106` | `81223f5` | Penilaian |
|---|---|---|---|
| Validasi Hermes dan tes unit bawaan tiap revisi | Lulus, 392/392 | Lulus, 522/522 | Ada 130 metode tambahan. Kedua validasi mengonfirmasi deklarasi tool dan tidak menemukan penggantian kode inti. |
| 392 tes asli dari pembanding, tanpa mengedit tes | 392/392 | 391/392 | Hanya `test_provider_profile_control_and_namespace_hook_are_registered` gagal. Sejak `4078cb4`, manifest dan provider menyediakan `site_model` di samping `chrome_profiles`. Tes lama mensyaratkan tepat satu tool. [Tes kandidat](../../../tests/test_provider.py#L610-L630) mempertahankan pemeriksaan lain dan memeriksa argumen tiket serta ketiadaan override. |
| Tiga simulasi waktu tunggu dari [tes kandidat](../../../tests/test_auth_prompt.py#L1589-L1633) | 1/3 | 3/3 | Perbaikan `fa89834` menyisakan waktu untuk pembacaan 85 ms dan meminta pengecekan halaman bila pembacaan terakhir melewati tenggat. Kedua skenario sebelumnya menghasilkan `consent_deadline`. Kegagalan lebih awal tetap dilaporkan pada keduanya. |
| `SignInSkill` dengan kontrol langsung dan melalui `tool_call` | Lulus | Lulus dengan tes lama dan tes kandidat | Tes memeriksa panduan, termasuk instruksi katalog dan verifikasi pada kandidat. Login nyata masuk A3. |
| Registrasi `browser_exec` dan `browser_vault` | Tetap | Tetap | Entri dan fungsi handler identik dengan keadaan tanpa plugin di proses yang sama. Isi skema sama sebelum pemuatan, sesudah pemuatan, saat sesi berjalan dan sesudah pelepasan dari proses uji. |
| Satu tugas CLI per revisi melalui [dispatcher Hermes](../../../tests/native_host.py#L54-L82) dan CDP | `about:blank` siap | `about:blank` siap, `list_controls(js)` mengembalikan `[]` | Tidak ada paket, draf, atau jadwal aktif maupun nonaktif. Tidak teramati pemuatan modul otomasi situs maupun panggilan model. Himpunan jendela Chrome kembali seperti semula. |

**Cara mengulang uji silang.** Gunakan salinan bersih dari `git archive` untuk setiap revisi. Ambil kode tanpa `tests/`, lalu ekstrak `tests/` dari SHA sumber tes yang sama ke kedua salinan. Jalankan perintah unit di atas dengan `-v` untuk mencocokkan identitas tes. Untuk panduan gunakan `-p live_native_auth.py -k SignInSkill`. Untuk tiga simulasi gunakan `-p test_auth_prompt.py` dengan tiga filter `-k` sesuai nama tes di tautan. Jalankan lewat `hermes --run-module unittest discover -s tests` agar modul kompatibilitas Hermes tersedia. Pemanggilan Python langsung tanpa inisialisasi Hermes sempat gagal mengimpor `tools.browser_session_lifecycle`.

**Pemeriksaan sesi.** Muat tool bawaan lebih dulu pada profil kontrol kosong agar penemuan otomatis plugin tidak mendahului pengambilan salinan skema. Bandingkan objek registrasi dan salinan skema setelah `discover_and_load()` pada profil uji. Pilih profil lokal melalui `chrome_profiles`, baca `document.readyState` melalui `browser_exec` dan akhiri tugas. Periksa daftar paket dan jadwal sebelum dan sesudah serta amati pemanggilan langkah otomasi dan model di host. Uji ini tidak membuka situs luar, menjalankan percakapan dengan model, atau membuktikan perilaku Gateway. Cakupan A2–A4 diperiksa terpisah di bawah.

**Peringatan.** Pada kandidat, validator menandai pembacaan `HERMES_HOME` di [skill](../../../skills/chrome-profiles/SKILL.md#L14) dan impor internal Hermes di [peluncur pemantauan](../../../scripts/site_monitor_host.py#L14-L34). Keduanya sudah tercatat pada [uji terdahulu](2026-12-17-threads-live-drafts.md#peluncur-bawaan-dan-akses-model-langsung) dan tidak muncul pada pembanding login. Periksa kembali kompatibilitas saat Hermes berubah. Peringatan unit tentang penyimpanan observasi, SSH Windows dan pembersihan tertunda berasal dari tiga simulasi kegagalan.

### A2 Chrome asli

Jalankan pengujian bergantian melalui Hermes dan Chrome asli. Uji halaman lokal dahulu, lalu pemakaian nyata dari permintaan biasa. Lindungi semua tab manual dan tugas lain.

| Skenario dan sumber | Hasil yang harus diamati |
|---|---|
| [Sesi native](../../../tests/live_native.py) dengan `--require-unmodified-harness`, [profil](../../../tests/live_profiles.py) dan [tugas paralel](../../../tests/live_parallel.py) | Browser Harness tetap utuh. Profil bawaan dan pilihan eksplisit tepat. Dua tugas pada profil sama maupun berbeda tidak saling mengambil tab. Perangkat yang gagal tidak diganti diam-diam. |
| [Klik dan input](../../../tests/live_click_and_input.py), [waktu idle](../../../tests/live_idle_window.py) dan [transfer berkas](../../../tests/live_file_transfer.py) | Navigasi, pengisian, popup, unggahan dan unduhan mencapai hasil yang diharapkan. Retensi kembali ke dokumen yang sama. Berhenti, interupsi, putus koneksi dan penutupan membersihkan milik tugas saja. |
| Penggunaan biasa melalui CLI dan Gateway pada situs tanpa paket | Periksa halaman tujuan dan hasil di tab yang benar. Ulangi dengan Chrome sudah berjalan dan saat tersedia kondisi tanpa jendela. Catat kondisi awal yang belum pernah diuji. Verifikasi jendela pengguna sebelum dan sesudah. |

#### Hasil A2

**17 Desember 2026 · Satu profil Chrome asli.** Kedua pengujian memakai SHA lengkap dan lingkungan yang tercantum di [hasil A1](#hasil-a1). Pengelola plugin Hermes memasang `6b9b106` dan `81223f5` ke dua profil Hermes sementara tanpa paket situs. Seluruh 57 dan 107 berkas terlacak cocok dengan revisi masing-masing. Sebelum setiap rangkaian uji Chrome, peluncur mencocokkan nama profil yang diminta dengan direktori bawaan. Pengujian berjalan bergantian, dimulai dari halaman lokal. Inventaris jendela macOS diperiksa sebelum dan sesudah.

| Skenario | `6b9b106` | `81223f5` | Bukti |
|---|---|---|---|
| [Empat tugas lokal](../../../tests/live_native.py) | Lulus, 430 ms | Lulus, 429 ms | Pemeriksaan `--require-unmodified-harness` cocok untuk 14 berkas Python. Empat jendela terpisah. Tiga tugas selesai membaca halaman dalam waktu tersebut saat tugas lain menunggu 3 detik. Input sintetis, klik, iframe lintas origin, shadow DOM, popup, Stop saat perintah berjalan dan pemuatan ulang lulus. Sisa sesi provider nol. |
| [Profil](../../../tests/live_profiles.py) dan [enam tugas paralel](../../../tests/live_parallel.py) | Lulus untuk satu profil | Lulus untuk satu profil | Pilihan bawaan, eksplisit dan pemilihan ulang mempertahankan dokumen yang benar. Enam jendela terpisah, dua putaran pengisian, dan jalur profil sesuai di setiap tab baru. Setelah satu tugas dihentikan dan satu selesai, empat tugas lain mempertahankan isi dan dokumennya. Jendela pembanding tetap ada. |
| [Interaksi situs publik](../../../tests/live_click_and_input.py) | 9/9, 52 detik | 9/9, 54 detik | Klik di luar layar, input multibaris, retensi, pemulihan popup setelah tab awal ditutup, isolasi tugas lain, penutupan dan penolakan ID lama lulus. |
| [Idle dan Stop](../../../tests/live_idle_window.py) | Lulus, 57 detik | Lulus, 57 detik | Dengan batas idle 30 detik, setelah Hermes melepas sesi, URL, `performance.timeOrigin` dan jendela tetap sama. Stop menyisakan jendela tugas lain. |
| [Transfer berkas](../../../tests/live_file_transfer.py) | Lulus | Lulus | Validator W3C menerima HTML sintetis tanpa kesalahan. Halaman RFC bergulir 420 piksel dan isian dokumentasi Python terbaca kembali. Unduhan PyPI berukuran 34.031 byte cocok dengan SHA-256 resmi. Tes menghapus hanya berkas baru yang cocok. |
| Koneksi CDP satu tugas terputus | Lulus | Lulus | Dua tugas membuka halaman kosong. Uji menutup hanya sambungan CDP milik tugas pertama. Panggilan berikutnya melaporkan putus koneksi. Pemanggilan baru memperoleh ID sesi dan tab baru. Penanda, ID tab dan waktu awal dokumen tugas kedua tidak berubah. |
| [Profil sintetis](../../../tests/test_profiles.py#L170-L236) dan [perangkat tidak tersedia](../../../tests/test_provider.py#L123-L136) | 392/392 unit | 522/522 unit | Dua profil simulasi dan pergantian profil tidak mengambil sesi rekan. Kegagalan SSH simulasi dilaporkan tanpa membuka Chrome lokal. |
| CLI melalui Gateway, dua kondisi jendela | 2/2 | 2/2 | Untuk `example.net`, satu panggilan `browser_exec` per sesi mengembalikan URL dan judul yang sama dengan jawaban Hermes. Lulus tanpa jendela awal dan dengan satu jendela lain yang tetap utuh. |
| Dua permintaan tambahan melalui Gateway | Lulus | Lulus setelah diulang | `example.org` tanpa jendela awal dan `example.com` dengan jendela pendamping. Pada uji terakhir yang memakai permintaan identik untuk tiap alamat, URL dan judul dari sesi native cocok dengan jawaban Hermes. Jendela pendamping tetap utuh. Lihat tiga percobaan terdahulu di bawah. |
| Pembacaan langsung lewat [dispatcher Hermes](../../../tests/native_host.py#L54-L82) | 3/3 | 3/3 | `example.org`, `example.com` dan `example.net` dapat dibuka. Di ketiganya URL akhir sesuai dan `document.title` memuat “Example Domain”. Tidak ditemukan elemen `h1`. |

**Lingkup uji awal satu profil.** Pengujian ini mendahului [uji dua profil](#isolasi-dua-profil-chrome-asli). Untuk mengulang, jalankan [`live_native.py`](../../../tests/live_native.py) dengan `--require-unmodified-harness` melalui lingkungan Hermes. Batasi salinan sementara `live_profiles.py` pada pemilihan bawaan, eksplisit, pemilihan ulang, Stop dan pemuatan ulang dengan profil yang sama. Jalankan hanya fase `shared` pada `live_parallel.py`. Gunakan satu jendela pembanding kosong dan periksa ID targetnya melalui inventaris. Semua interaksi halaman melewati `browser_exec`. Lewati hanya `test_explicit_profile_switch_keeps_the_owners_route_and_excludes_a_peer` pada tes interaksi. Jalankan `live_idle_window.py` dan `live_file_transfer.py`. Untuk transfer baca metadata publik PyPI melalui tab Chrome yang sama. Kode plugin, berkas tes repo dan Browser Harness tetap utuh.

**Jalur CLI dan Gateway.** Jalankan Gateway lokal `--sessions-only` pada masing-masing profil uji, lalu gunakan `hermes chat --cli --source cli -t browser,terminal,skills -Q -q` dengan model Flagship melalui 9Router. CLI ini mengirim giliran ke Gateway. Keduanya satu jalur eksekusi. Permintaan yang sama untuk dua kondisi jendela berbunyi “Tolong cek https://example.net/ lewat Chrome. Cukup jawab judul tab dan URL yang tampil setelah halaman terbuka.” Pakai sesi baru setiap kali. Cocokkan URL dan judul dari keluaran `browser_exec` yang berhasil di sesi yang sama dengan jawaban CLI. Saat ada tugas pendamping, periksa ID tab, penanda dan waktu awal dokumennya sesudah permintaan.

**Tiga percobaan kandidat sempat berhenti sebelum pemanggilan tool.** Peluncur uji menghentikan dua permintaan untuk `example.org` setelah 170 dan 360 detik, serta satu permintaan untuk `example.com` setelah 71 detik. Ketiganya tercatat di Gateway. Log 9Router mencatat awal permintaan tanpa catatan selesai selama pengamatan. Ketiga sesi berakhir tanpa satu pun panggilan tool. Saat diulang dengan redaksi dan profil yang sama, kedua alamat berhasil dibuka tanpa perubahan kode. Pada `example.org`, Hermes di kedua revisi sempat mencari `h1` yang tidak tersedia lalu memeriksa halaman lagi dan mendapatkan judul. Penyebab tiga jeda sebelum pemanggilan tool belum diketahui. Jika terulang, cocokkan waktu permintaan model, hasil tool pertama dan waktu respons Gateway sebelum mengubah provider atau skill.

**Koreksi lingkungan uji.** Peluncur sementara memakai pembaca YAML yang tersedia di kedua instalasi. Dua percobaan tanpa toolset Terminal tidak menyediakan `browser_exec`. Pemeriksaan definisi tool pada kedua revisi mengonfirmasi bahwa Terminal dibutuhkan sesuai [README](../../../README.md#requirements). Pemeriksa hasil sementara juga sempat gagal membaca berkas jawaban dan mengharapkan URL serta judul dalam satu panggilan. Uji ulang memeriksa jejak per sesi. Hanya percobaan dengan konfigurasi lengkap dan bukti eksekusi yang masuk hitungan lulus.

**Pemeriksaan ulang A2, 17 Desember 2026.** Pada kedua instalasi, `hermes --run-module unittest discover -s tests -p 'test_profile*.py'` meluluskan 40/40 tes dengan nama yang sama. Kode [pemilihan profil](../../../profiles.py), [aturan profil](../../../profile_rules.py), [startup Chrome](../../../startup.py) dan [relay](../../../relay.py) identik di kedua SHA. [Provider](../../../plugin.py) berubah, termasuk jalur sesi `site-observe` dan pembersihan data draf. Pengujian kali ini memakai sesi browser biasa tanpa paket situs.

##### Isolasi dua profil Chrome asli

**A2 lulus di macOS pada 17 Desember 2026.** Uji lokal saat itu memakai satu profil tambahan. Kedua revisi memakai pasangan direktori Chrome yang sama, [lingkungan A1](#hasil-a1) dan profil Hermes sementara tanpa paket situs. Pembanding `6b9b106` memakai skill bawaan. Pada `81223f5` hanya [skill lokal](../../../skills/chrome-profiles/SKILL.md) berisi perubahan di luar commit, dengan blob `e91371d`. Tidak ada login atau logout.

| Skenario | `6b9b106` | `81223f5` | Hasil yang diamati |
|---|---|---|---|
| [Empat tugas](../../../tests/live_profiles.py#L131-L203) | 10/10 | 10/10 | Empat jendela terpisah. Mengganti profil bawaan Hermes sementara tidak memindahkan tugas yang sedang berjalan. Berpindah profil lalu kembali memberi koneksi baru. Memilih ulang profil yang sama mempertahankan dokumen. Stop saat perintah berjalan tidak memutus tiga tugas lain. Pilihan bawaan bertahan setelah plugin dimuat ulang. |
| [Enam tugas paralel](../../../tests/live_parallel.py#L122-L218) | Lulus | Lulus | Tiga tugas per profil memakai enam jendela terpisah. Dua putaran menghasilkan 12 isian yang tepat. Keenam tab tambahan melaporkan direktori profil yang sesuai lewat `chrome://version/`. Setelah satu tugas dihentikan dan satu selesai, empat tugas lain mempertahankan ID sesi, penanda, waktu awal dokumen dan isi formulir. |
| [ID sesi lama setelah berpindah profil](../../../tests/live_click_and_input.py#L91-L110) | Lulus | Lulus | Pemilik yang memanggil ID lama kembali ke dokumen aktif dengan ID sesi yang baru. Tugas lain ditolak. ID tab, alamat dan waktu awal dokumen tetap sama. Kedua server lokal menerima masing-masing satu kunjungan. |

**Cara mengulang.** Jalankan bergantian pada dua instalasi melalui runtime Hermes. Dalam salinan uji sementara, pilih hanya pasangan yang diizinkan dan periksa identitas direktori sebelum dan sesudah. Pada dua uji pertama, biarkan jendela pembanding kosong dan periksa ID tab, ID jendela serta keberadaan target awal tanpa menavigasi jendela tersebut. Jalankan fase `mixed` pada uji paralel. Pada uji ID sesi, ganti dua alamat publik dengan dua server loopback berbeda dan periksa host beserta port. Semua interaksi halaman memakai `browser_exec` native. Pengujian memakai identitas tugas Hermes terpisah tanpa menjalankan model.

**Pemeriksaan akhir.** Kedua revisi lulus validasi, 40 tes profil, pemeriksaan skill dan seluruh tes unit masing-masing (392 dan 522). Keempat belas berkas Python Browser Harness cocok dengan hash paket. Dua peringatan kandidat tetap sama seperti pada A1. Jendela pembanding bertahan selama pengujian. Semua jendela uji ditutup. Chrome sempat mencatat profil tambahan sebagai profil terakhir dipakai. Tugas terakhir membuka profil utama dan memeriksa kembali jalur profil. Setelah ditutup, pilihan terakhir Chrome dan berkas konfigurasi harian Hermes cocok dengan kondisi awal.

**Batas bukti.** Pengujian ini melengkapi [riwayat dua profil](../../../PLAN.md#stable-browser-regression-on-2026-12-15) pada versi Chrome yang berbeda. Perangkat Windows fisik belum diuji. Tiga jeda lama sebelum pemanggilan tool pada jalur model belum diketahui penyebabnya. Keempat skenario CLI pada tiap revisi lulus pada percobaan terakhir.

### A3 Formulir dan autentikasi

Ikuti [kontrak login](../../../PLAN.md#native-authentication-prompts). Bandingkan alur di halaman uji serta alur akun nyata yang sesuai dengan tugas pengguna. Jangan membuat akun atau keluar dari sesi hanya untuk mengejar tanda lulus.

| Bukti kode dan skenario | Bukti pemakaian yang diperlukan |
|---|---|
| [Formulir dan Vault](../../../tests/live_saved_login.py) menguji pendaftaran, login bertahap, logout, login baru dan TOTP pada halaman lokal. | Verifikasi formulir yang tepat, isian yang dipertahankan, sumber kredensial pilihan pengguna dan status akun akhir. Pisahkan hasil kredensial yang diberikan, tersimpan, pendaftaran, login, logout dan faktor kedua. |
| [Pilihan akun dan passkey](../../../tests/live_native_auth.py), [waktu tunggu](../../../tests/test_auth_prompt.py) serta kasus percakapan Google di [catatan perbaikan](2026-12-16-site-extension-host.md#perbaikan-dari-pemakaian-harian). | Periksa pilihan akun dan kelanjutan tugas oleh Hermes di situs nyata. Catat apakah Hermes mengenali langkah yang tersedia sesudah dialog atau waktu tunggu. Dialog saja tidak mengakhiri giliran. Buktikan akun yang dituju di halaman akhir. |
| Verifikasi Chrome di macOS, tantangan situs dan 2FA yang benar-benar muncul. | Bedakan lembar passkey yang melekat pada Chrome dari dialog sistem terpisah. Catat hasil sesudah verifikasi, termasuk bila masih perlu tindakan pribadi. Jika suatu kondisi tidak muncul, laporkan sebagai belum teruji. |

#### Hasil A3

**17 Desember 2026 · Lulus untuk cakupan aktif di macOS.** Uji memakai kedua SHA dan versi perangkat lunak pada [hasil A1](#hasil-a1). Setiap revisi dipasang ulang lewat pengelola plugin Hermes di profil Hermes sementara, tanpa paket situs. Keduanya memakai satu profil Chrome asli pilihan pengguna. Validasi dan tes unit bawaan lulus lagi, 392/392 pada pembanding dan 522/522 pada kandidat, termasuk 137 dan 140 tes dialog. Dua peringatan validator kandidat sama seperti pada A1.

| Skenario | `6b9b106` | `81223f5` | Bukti |
|---|---|---|---|
| [Pendaftaran](../../../tests/live_saved_login.py) | Lulus | Lulus | Portal lokal menyimulasikan pengisian sandi baru dan konfirmasi oleh pengelola sandi. Server menerima pendaftaran. Formulir login di samping tetap kosong dan jumlah entri Vault tetap sama. |
| Login pertama, pemakaian ulang dan logout | Lulus | Lulus | Prompt interaktif tiruan memberi kredensial dan kode untuk login pertama. Pada skenario lain, dua tugas dengan login tersimpan dan TOTP dari Vault mendapat bukti masuk berbeda lalu masing-masing berhasil logout. |
| Login bertahap dan sumber kode | Lulus | Lulus | Login bertahap memakai kembali entri Vault hingga tantangan kode. Kode email uji masuk melalui prompt tiruan walau ada kunci TOTP. Saat prompt tidak tersedia, penyimpanan dan permintaan kode menghasilkan `prompt_unavailable`. |
| [Dialog nyata di passkeys.io](../../../tests/live_native_auth.py) | Lulus | Lulus | Tugas pemicu membaca `passkey` dan `user_action_required`. Tugas lain tidak dapat memeriksa tab pemicu dan melihat `no_prompt` di tabnya sendiri. Tidak ada passkey yang didaftarkan atau disetujui. |
| Pemulihan tab, verifikasi dan panduan login | Lulus | Lulus | Tab yang dipertahankan kembali ke dokumen semula. Uji menolak giliran lama dengan pemeriksa dialog tiruan. Sinyal verifikasi macOS disimulasikan terpisah. Kedua tugas mempertahankan dokumen dan uji panduan `SignInSkill` lulus. |
| [Waktu tunggu](../../../tests/test_auth_prompt.py#L1589-L1633) | 1/3 | 3/3 | Uji silang mengulangi hasil A1. Sejak `fa89834`, pembacaan 85 ms mengembalikan status dialog dan pembacaan terakhir yang terlalu lambat meminta pemeriksaan halaman asal. Kegagalan lebih awal tetap dilaporkan. Ini simulasi. |

**Perbaikan tes.** Pada kedua instalasi, `hermes --run-module unittest discover -s tests -p live_saved_login.py` gagal sebelum membuka Chrome karena `yaml` tidak tersedia. Satu perubahan lokal pada [impor tes](../../../tests/live_saved_login.py#L13) memakai `hermes_yaml` bawaan Hermes. Jalankan perintah itu dari salinan kerja dengan `ORIGINAL_CHROME_TEST_SOURCE` menunjuk direktori plugin terpasang tiap SHA. Hasilnya 6/6 per revisi. Perintah yang sama dengan `-p live_native_auth.py` dari tiap instalasi lulus 4/4. Tidak ada perubahan provider, skill atau Hermes core.

**Login dari satu permintaan.** Ulangi [skenario portal lokal](../../../PLAN.md#one-request-login-with-the-hermes-agent-on-2026-12-15) melalui [jalur CLI dan Gateway A2](#hasil-a2), dengan Flagship melalui 9Router. Izinkan URL lokal di profil uji saja. Isi Vault sementara dengan satu login sintetis dan kunci TOTP acak untuk asal portal. Mulai sesi baru untuk tiap permintaan. Minta login menggunakan Vault dan kode autentikator, lalu minta akun dan nomor bukti yang tampil. Untuk formulir terpisah, minta logout dalam permintaan yang sama.

| Permintaan | `6b9b106` | `81223f5` |
|---|---|---|
| Formulir gabungan lalu TOTP | Lulus, 52,7 detik | Lulus, 62,7 detik |
| Email dan sandi terpisah, TOTP lalu logout | Lulus pada percobaan ketiga, 54,3 detik | Lulus, 57,7 detik |

Server hanya menerbitkan bukti acak setelah menerima kredensial dan TOTP yang benar. Pada setiap percobaan yang lulus, akun dan bukti dari server cocok dengan hasil `browser_exec` dan jawaban Hermes pada sesi yang sama. Untuk logout, server kembali ke keadaan keluar dan browser membaca `Signed out`. Tidak ditemukan sandi atau kunci TOTP mentah dalam pesan sesi maupun jawaban CLI. Jendela Chrome kembali ke kondisi awal.

**Jeda sebelum browser berjalan.** Dua percobaan pertama login bertahap di `6b9b106` mencapai batas uji 180 detik. Gateway dan 9Router mencatat awal kedua permintaan. Tidak ada tool yang dijalankan pada kedua sesi. Di akhir percobaan pertama, Hermes mencatat argumen `skill_view` berulang tanpa `finish_reason`. Bukti ini belum menentukan sumber jeda dan tidak menunjukkan kegagalan dialog Chrome. Percobaan ketiga dengan batas 120 detik, redaksi sama, asal portal dan Vault uji baru berhasil tanpa perubahan kode. Waktu pada tabel berlaku untuk satu percobaan yang lulus per skenario.

**Pencarian skill.** Pada login gabungan, panggilan pertama menyertakan teks tambahan setelah nama skill. Hermes berhasil memakai nama yang tepat setelah satu kegagalan pada pembanding dan tiga pada kandidat. Untuk login bertahap yang tuntas, pembanding langsung menemukan skill dan kandidat perlu satu pengulangan. Pola serupa pernah muncul pada [pengujian pencarian skill](../../../PLAN.md#chrome-skill-lookup-retries-on-2026-12-15).

**Kelanjutan setelah dialog passkey.** Melalui jalur CLI yang sama, minta Hermes membuka situs demo passkeys.io, menekan tombol masuk dengan passkey satu kali, memeriksa dialog dan membaca kembali judul serta URL halaman. Jangan memilih akun, mengisi data atau menyetujui permintaan. Pada pembanding, Hermes melihat `passkey` dan `user_action_required`, lalu membaca ulang halaman melalui `browser_exec` pada sesi yang sama dalam satu giliran (36,0 detik).

Pada kandidat, dua sesi mencapai batas peluncur sebelum `auth_prompt`. Pada sesi pertama (125 detik), ada dua hasil `browser_exec` yang berhasil pada detik ke-113 dan ke-121. Pada sesi kedua (162 detik), `Page.navigate timed out` dikembalikan pada detik ke-42. Setelah itu hanya `tool_describe` yang selesai. Tidak ada bukti halaman diperiksa ulang pada sesi tersebut. Bedakan batas waktu keseluruhan uji dari tenggat navigasi dan dari waktu tunggu verifikasi macOS.

Percobaan ketiga dengan redaksi sama dan batas 320 detik selesai dalam 204,3 detik. Skrip yang ditulis Hermes mengakses atribut `backendDOMNodeId` yang tidak tersedia. Hermes lalu mengirim klik di bawah area tampilan, mendapat `no_prompt` dan membaca ulang tab. Setelah menggulir dan memeriksa tombol di titik klik, Hermes menekan tombol yang terlihat. Ada dua pemanggilan klik dan satu dialog passkey yang teramati. Setelah `user_action_required`, Hermes memeriksa kembali ID tab, judul, URL dan isi halaman dalam giliran yang sama. Kedua revisi melaporkan judul dan URL halaman demo. Pada kedua revisi, pemeriksaan ID tab sesudah dialog bernilai benar dan tidak ada pemanggilan Vault. Jendela uji tertutup.

[Uji terarah](../../../tests/live_native_auth.py#L148-L166) menggulir tombol ke tengah sebelum menghitung titik klik dan lulus pada kedua revisi. Urutan klik yang keliru muncul di skrip hasil model, di luar provider. Pada uji awal ini, pemulihan setelah `Page.navigate timed out` belum terbukti. [Uji berikutnya](#pemulihan-navigasi-dan-ketepatan-klik) mengisolasi kasus itu di halaman lokal.

**Hasil dan batas A3.** [Pilihan akun dan login melalui Google](#akun-nyata-dan-pilihan-akun) terverifikasi pada kandidat. [Pemulihan setelah timeout saat login](#login-bertahap-setelah-timeout-navigasi) lulus di portal lokal. [Autentikasi ulang dengan passkey](#passkey-dalam-satu-giliran-hermes) lulus dalam satu giliran model termasuk verifikasi perangkat. [Login di situs nyata setelah timeout](#login-di-situs-nyata-setelah-timeout-navigasi) juga lulus dengan tenggat awal yang dipersingkat. Catat tantangan situs bila muncul. Jangan mendaftarkan atau mengeluarkan akun nyata hanya untuk pengujian. [SecurityAgent terpisah](../../../PLAN.md#current-macos-limitation) dan [empat kemampuan Hermes](../../../PLAN.md#pending-official-hermes-support) tetap ditunda sesuai arahan pengguna.

##### Akun nyata dan pilihan akun

**17 Desember 2026.** Kedua revisi memakai [lingkungan A1](#hasil-a1), profil Hermes sementara tanpa paket situs dan satu profil Chrome asli pilihan pengguna. Pembanding memakai `6b9b106` dengan skill bawaan. Kandidat memakai `81223f5` dengan [skill lokal](../../../skills/chrome-profiles/SKILL.md) `e91371d`. Akun acuan ialah akun Google utama yang alamatnya cocok dengan profil Chrome dan tombol akun Google. Bandingkan alamat lengkap tanpa mencatat identitas di repo.

**ChatGPT Web.** Pemeriksaan lewat [dispatcher Hermes](../../../tests/native_host.py#L54-L82) pada kedua revisi menemukan bahwa alamat di Pengaturan → Akun berbeda dari akun acuan. Pada kandidat, menu pergantian akun memuat dua alamat dan satu kecocokan. Penguji memilih Akun pribadi di kelompok yang cocok, lalu menutup pemberitahuan memori dengan Escape tanpa memilih preferensi. Setelah itu Pengaturan → Akun menunjukkan tepat satu alamat dan cocok di tab semula. Ini menguji pergantian akun yang sudah masuk dengan langkah terarah melalui `browser_exec`. Google Flow juga sudah memakai akun acuan saat dibuka. Kedua hasil tersebut tidak menguji login baru.

**Login melalui Google.** Firecrawl dan Exa tercantum sebagai koneksi Login dengan Google pada akun acuan. Sebelum login, kedua revisi menemukan satu tombol Continue with Google di setiap situs. Untuk pengujian model, gunakan [CLI dan Gateway A2](#hasil-a2) dengan Flagship melalui 9Router. Permintaan pertama pada kandidat tanpa grup alat Terminal berakhir dalam 18,0 detik tanpa `browser_exec`. Uji berikutnya memakai grup `browser,terminal,skills` sesuai [persyaratan](../../../README.md#requirements). Untuk kedua situs, minta Hermes masuk dengan Google utama yang sudah terhubung dan memeriksa akun akhir di UI situs. Bandingkan alamat dalam `browser_exec` dengan ringkasan SHA-256 yang memakai nilai acak per uji. Keluarkan hanya hasil kecocokan.

**Firecrawl pada kandidat.** Setelah tiga kesalahan pencarian skill, Hermes memuat skill pada percobaan keempat. Hermes memilih satu akun yang cocok di halaman Google, kembali ke Firecrawl dan membuka navigasi situs. Kontrol keluar dan pengaturan tersedia di Firecrawl. Satu-satunya alamat yang tampil cocok dengan acuan. Jawaban akhir cocok dengan hasil browser. Durasi 193,4 detik, 19 panggilan `browser_exec`, tanpa `auth_prompt`, Vault atau timeout navigasi. Waktu ini mencakup pencarian menu yang memuat alamat. Tidak ditemukan alamat acuan dalam pesan sesi atau jawaban CLI.

**Exa pada pembanding.** Setelah sekali mengulang pencarian skill, Hermes memilih Continue with Google. Pemeriksaan pertama masih melihat tombol login. Hermes menggunakan `list_tabs` dan `switch_tab` untuk menemukan pemilih Google, memeriksa kecocokan akun yang ditawarkan, lalu kembali ke Exa. Satu alamat di tombol akun dashboard cocok dan jawaban akhir sesuai. Durasi 90,0 detik, sembilan panggilan `browser_exec`. Jejak tidak memuat ID tab untuk membuktikan jumlah tab yang terlibat.

**Pemeriksaan ulang pada kedua revisi.** Buka setiap situs di jendela tugas baru tanpa mengulangi login. Di Firecrawl, buka navigasi dan bandingkan alamat pada tautan akun dengan alamat yang terlihat di halaman. Periksa juga kontrol keluar dan pengaturan. Di Exa, periksa penanda akun di navigasi dashboard. Keempat pemeriksaan menemukan satu alamat yang cocok. Jendela uji tertutup, jumlah jendela kembali ke kondisi awal.

**Batas perbandingan.** Kedua login selesai dalam satu giliran tanpa arahan lanjutan. Tidak ada panggilan `auth_prompt` atau Vault, timeout navigasi, CAPTCHA maupun permintaan verifikasi perangkat yang teramati. Alamat acuan tidak muncul dalam pesan sesi atau jawaban CLI. Pada putaran ini kedua revisi berbagi satu profil Chrome, sehingga login baru dilakukan sekali per situs. Hasil waktu antarsitus tidak mengukur perbedaan kecepatan plugin. Langkah yang sama pada kedua revisi adalah pemeriksaan sebelum dan sesudah login serta uji dua akun di portal lokal.

##### Login Google di profil Chrome tambahan

**17 Desember 2026.** Uji ini membalik pasangan situs dan versi pada [uji profil utama](#akun-nyata-dan-pilihan-akun). Lingkungan, SHA, skill dan jalur CLI sama. Kedua versi memilih satu profil Chrome tambahan yang sama secara bergantian. Sebelum login, periksa direktori pada `chrome://version` dan cocokkan tombol akun Google dengan akun profil itu. Kedua revisi melihat opsi Continue with Google pada Firecrawl dan Exa. Keduanya tercantum sebagai koneksi Login dengan Google untuk akun tersebut.

**Percobaan awal Exa.** Setelah 64,8 detik dan tiga pembacaan `browser_exec` yang berhasil, Hermes mengakhiri giliran sebelum mengeklik tombol masuk. Instruksi uji meminta agar tidak menerima syarat baru. Hermes melihat pemberitahuan umum pada formulir dan melaporkan tidak dapat memastikan persetujuan sebelumnya. Tidak teramati permintaan terpisah untuk menyetujui perubahan syarat. Pengulangan memperjelas perbedaan ini dalam permintaan uji. Kode dan skill tetap sama.

**Exa pada kandidat.** Permintaan kedua selesai dalam satu giliran, 90,0 detik dan delapan panggilan `browser_exec`. Setelah `click()` pada tombol Google, halaman masih menunjukkan opsi login. Hermes memeriksa ulang tombol dan titik klik, lalu memakai `click_at_xy`. Dashboard terbuka dan satu alamat di menu profil cocok dengan akun acuan. Jejak ini tidak membuktikan bahwa pemilih akun Google muncul atau bahwa klik kedua selalu diperlukan.

**Firecrawl pada pembanding.** Dengan redaksi yang sudah diperjelas, Hermes melaporkan kecocokan akun di navigasi aplikasi dalam satu giliran, 206,1 detik dan 23 panggilan `browser_exec`. Sebagian besar langkah digunakan untuk menemukan penanda akun. Durasi tidak dapat dibandingkan langsung dengan putaran pertama karena profil, redaksi, dan kondisi sesi berbeda.

**Pemeriksaan ulang.** Setelah kedua login, setiap revisi membuka jendela tugas baru di profil tambahan. Keempat pemeriksaan lulus. Tombol akun Exa dan navigasi Firecrawl masing-masing menampilkan satu alamat yang cocok dengan profil tambahan. Tidak ada akun baru, logout, permintaan kredensial, dialog passkey, CAPTCHA atau timeout navigasi yang teramati. Dua login ini memakai sesi Google aktif. Verifikasi native tidak muncul pada putaran ini. Semua jendela uji ditutup. Tugas terakhir memeriksa direktori profil awal. Profil terakhir Chrome dan konfigurasi harian Hermes kembali cocok dengan kondisi awal. Validasi, pemeriksaan skill dan tes unit lulus pada pembanding (392/392) serta kandidat (522/522).

##### Passkey nyata di profil tambahan

**17 Desember 2026 · Autentikasi ulang Google lulus melalui dispatcher native.** Uji ini menggunakan [lingkungan A1](#hasil-a1), pembanding `6b9b106` dan kandidat `81223f5` dengan skill lokal `e91371d`. Gunakan [tugas Hermes terisolasi](../../../tests/native_host.py#L54-L82), periksa direktori profil di `chrome://version` dan cocokkan penanda akun Google dengan akun profil. Kedua profil tambahan sudah memiliki sesi Google aktif. Tidak ada logout yang dipaksakan.

**Pemilihan akun.** Di formulir Google baru, kedua revisi mengenali 23 pilihan passkey pada profil pertama. Tepat satu passkey Apple Passwords cocok dengan akun acuan. Pembanding berhenti pada pemeriksaan pilihan. Hanya kandidat yang menjalankan konfirmasi. Penguji membandingkan `account_ref` dengan referensi untuk alamat acuan yang dihitung oleh [fungsi plugin yang dimuat](../../../native_auth.py#L204-L214) dalam proses uji. Aksi memakai `choice` dari dialog saat itu melalui `chrome_profiles`. Pada kedua profil, kandidat memakai referensi tombol yang baru setelah mencocokkan jenis kredensial, sumber, akun dan tab. Tombol Lanjutkan ditekan sekali per profil.

| Profil tambahan pada kandidat | Verifikasi dan hasil |
|---|---|
| Kedua | Tiga petunjuk tersamar identik, satu referensi akun cocok. Seleksi dan konfirmasi passkey cocok. Lembar verifikasi muncul pada tab itu. Setelah menunggu tanpa mengirim sandi, dialog menghilang tetapi dokumen awal dan kolom identitas kosong tetap terlihat. Login belum terbukti. |
| Pertama | Referensi cocok pada pemilihan dan konfirmasi. Lembar macOS yang melekat pada tab mengembalikan `user_action_required` dengan `scope=tab`. Penguji meneruskan input verifikasi yang sudah diizinkan satu kali secara lokal melalui `auth_prompt` pada target yang sama. Hasilnya `verification_submitted`. |

**Bukti akhir.** Di profil pertama, dokumen baru di `myaccount.google.com` menampilkan satu alamat yang cocok dan menawarkan penambahan selfie untuk login. Penguji memilih Lain kali. Tombol akun Google pada halaman akhir menunjukkan alamat yang dituju di tab asal. Pemeriksaan berikutnya melaporkan `no_prompt` dan tugas baru mengonfirmasi ulang akun yang sama. Tidak ada metode login yang ditambahkan.

**Situs yang belum login.** Pada profil pertama, GitHub menampilkan dialog passkey tanpa baris akun yang dapat dicocokkan. Pada profil kedua, Firecrawl dan Exa masuk melalui sesi Google aktif tanpa pemilihan passkey yang teramati. Exa sempat meminta verifikasi situs. Sesudah membuka kembali halaman masuk dan memilih Google, dashboard menampilkan akun yang cocok. Penyebab perubahan ini belum diketahui.

**Batas bukti.** Penguji mengarahkan langkah melalui dispatcher Hermes. [Uji model berikutnya](#passkey-dalam-satu-giliran-hermes) memeriksa kelanjutan setelah verifikasi perangkat. Kedua uji memakai sesi Google aktif. Dialog pada uji ini melekat pada tab. Pengujian SecurityAgent terpisah tetap ditunda. Semua jendela uji telah ditutup dan pilihan profil terakhir Chrome kembali seperti semula. Validasi, `SignInSkill` dan tes unit lulus pada kedua revisi (392/392 dan 522/522).

##### Passkey dalam satu giliran Hermes

**17 Desember 2026 · Lulus untuk autentikasi ulang.** Pada lingkungan [A1](#hasil-a1), instalasi sementara `6b9b106` dan `81223f5` dengan [skill lokal](../../../skills/chrome-profiles/SKILL.md) `e91371d` pada kandidat memakai profil Chrome tambahan yang sama secara bergantian. Keduanya menampilkan 23 pilihan passkey. Tepat satu baris Apple Passwords cocok dengan akun utama profil dan memiliki petunjuk tersamar yang unik. Pemeriksaan pembanding berakhir sebelum memilih akun. Validasi, `SignInSkill` dan tes unit lulus pada kedua revisi (392/392 dan 522/522).

**Uji kandidat.** Jalankan [CLI dan Gateway sementara](#hasil-a2) dengan Flagship melalui 9Router, tanpa paket situs. Minta autentikasi ulang Google sekali. Sebutkan sumber passkey, petunjuk yang sudah dicocokkan, izin memakai satu item Keychain sementara hanya untuk verifikasi pada tab terkait, dan cara membandingkan alamat akhir tanpa mencetaknya. Hermes menentukan sendiri urutan tindakan. Satu permintaan selesai dalam 91,6 detik dengan enam panggilan `browser_exec` dan sembilan `auth_prompt`. Tidak ada permintaan bantuan atau giliran tambahan.

| Tahap | Hasil yang diperiksa |
|---|---|
| Memulihkan pilihan | Pembacaan skill pertama gagal dan nama lengkap berhasil. Percobaan pertama memilih passkey menghasilkan `no_prompt`. Hermes memeriksa ulang tab lalu mengeklik kolom identitas yang kosong. |
| Memilih dan mengonfirmasi | Pada sesi dan tab yang sama, `choice_pressed` muncul sekali untuk `select` dan sekali untuk `confirm`. Nilai `choice` berbeda dan `account_ref` identik. |
| Memverifikasi di macOS | Sesudah `user_action_required` dengan `scope=tab`, Hermes memakai `verification_keychain` sekali. Hasilnya `verification_submitted` pada tab tersebut. |
| Memastikan akun | Hermes membaca tombol akun yang terlihat di `myaccount.google.com`. Tepat satu alamat cocok melalui perbandingan hash dan ID tab sama dengan tab awal. Tugas baru mengonfirmasi ulang akun yang sama. |

**Catatan pelaksanaan.** Alat pembersih sementara sempat salah mengenali teks panduan sebagai hasil verifikasi dan menghapus item Keychain sebelum dipakai. Penguji memulihkannya sebelum panggilan verifikasi dan membatasi pemeriksaan ke hasil tool. Tidak ada instruksi tambahan ke Hermes. Setelah verifikasi, penguji memastikan item sudah terhapus. Seluruh jendela uji ditutup, pilihan profil awal dikembalikan dan direktori uji dihapus. Konfigurasi harian tetap sama.

**Batas hasil.** Google sudah memiliki sesi aktif. Login dari kondisi logout, pemulihan setelah timeout di situs nyata dan SecurityAgent terpisah tidak teruji di sini. Tidak ada perubahan pada provider atau Hermes.

##### Dua akun Vault pada satu situs

Gunakan [portal lokal bertahap](../../../tests/live_saved_login.py#L22-L107) tanpa penundaan awal. Masukkan dua login sintetis ke Vault sementara untuk origin yang sama. Keduanya memiliki sandi dan kunci TOTP acak yang berbeda. Tambahkan akun pembanding terlebih dahulu, lalu akun yang diterima server. Minta Hermes melalui [CLI dan Gateway](#hasil-a2) memilih alamat yang ditentukan, login, melaporkan akun dan bukti acak dari server, lalu logout dalam satu giliran.

| Revisi dan skill | Durasi | Hasil |
|---|---|---|
| `6b9b106` bawaan | 58,1 detik | Lulus, enam panggilan `browser_exec` |
| `81223f5` dengan `e91371d` | 57,3 detik | Lulus, lima panggilan `browser_exec` |

Di kedua sesi, Vault menampilkan alamat yang diminta pada urutan kedua dari dua entri. Dua `fill` dan satu `enter_code` menggunakan satu `handle` yang sama. Server menerima satu pemuatan awal dan masing-masing satu pengiriman email, sandi, TOTP dan logout. Identitas akun serta bukti acak cocok pada server, browser dan jawaban. Halaman terakhir bertuliskan `Signed out`. Tidak ditemukan sandi atau kunci TOTP mentah kedua akun dalam pesan sesi atau keluaran CLI. Ini satu percobaan per revisi.

**Regresi pada putaran ini.** Validasi, `SignInSkill` dan tes unit bawaan lulus di kedua revisi, 392/392 dan 522/522. Dua peringatan validator kandidat sama seperti pada A1. Tidak ada perubahan kode plugin, skill, Hermes core atau konfigurasi harian untuk uji ini.

##### Pemulihan navigasi dan ketepatan klik

Uji lanjutan pada 17 Desember 2026 memakai lingkungan A1 dan satu profil Chrome yang sama. Pembanding `6b9b106` dan kandidat `81223f5` dipasang terpisah tanpa paket situs. Pada kandidat lokal hanya isi skill yang berubah di instalasi uji, dengan blob `b8da628`. Kode provider, Hermes dan Browser Harness tetap sama.

**Reproduksi.** Halaman lokal menunda respons sampai Browser Harness 0.1.13 melewati batas lima detik untuk `Page.navigate`. Satu tombol berada di bawah layar dalam shadow root terbuka. [Tes regresi](../../../tests/live_click_and_input.py#L134-L194) memeriksa URL, ID tab, sesi, jumlah permintaan halaman dan sasaran setiap klik. Jalankan `hermes --run-module unittest discover -s tests -p live_click_and_input.py -k test_navigation_timeout_keeps -k test_offscreen_footer` dari salinan kerja dengan `ORIGINAL_CHROME_TEST_SOURCE` menunjuk instalasi uji masing-masing.

| Pemeriksaan | `6b9b106` | `81223f5` |
|---|---|---|
| Putar ulang urutan yang gagal, memakai koordinat sebelum menggulir | Klik meleset | Klik meleset |
| Periksa tab sesudah timeout, gulir, ukur ulang dan periksa sasaran | Satu permintaan dan satu klik tepat | Satu permintaan dan satu klik tepat |
| Klik tautan di bawah layar pada python.org | Lulus | Lulus |
| CLI dan Gateway dengan skill setiap revisi sebelum perubahan lokal | Lulus, 54,0 detik | Lulus, 89,7 detik |

**Uji model.** Flagship melalui 9Router diminta membuka portal, mengeklik “Tampilkan rincian” satu kali dan melaporkan nomor bukti. Server menahan respons 6,5 detik. Kedua sesi memanggil `page_info()` setelah timeout dan melanjutkan tanpa membuka URL lagi. Server mencatat satu klik tepat dan nol klik lain. Bukti acak dari halaman cocok dengan jawaban akhir. Pembanding sempat gagal menemukan tombol di dokumen utama. Kandidat mengakses `backendDOMNodeId` yang tidak ada. Keduanya pulih dalam giliran yang sama.

**Koreksi pemeriksaan.** Pemeriksa sementara awal gagal pada kedua hasil. Hermes membatasi `stderr` hingga 4.000 karakter sehingga nama metode masih ada tetapi akhir pesan terpotong. Pemeriksa awal juga mencari `click_at_xy` sebagai penanda skill yang dimuat, padahal skill pembanding tidak memuat teks itu. Jejak kedua sesi diperiksa kembali melalui hasil `skill_view`, panggilan browser dan bukti server. [Pemeriksaan bersama tes](../../../tests/native_host.py#L19-L20) mengenali pesan lengkap maupun `_IPCResponseTimeout: Page.navigate`. Enam contoh error lain tetap ditolak. Timeout sendiri tidak membuktikan halaman sudah terbuka.

**Perubahan lokal.** [Panduan navigasi](../../../skills/chrome-profiles/SKILL.md#L8) memindahkan pemeriksaan halaman ke awal dan menjelaskan bahwa navigasi dapat selesai terlambat. [Panduan klik](../../../skills/chrome-profiles/SKILL.md#L35) meminta pengukuran ulang setelah menggulir, pemeriksaan titik klik dan pembacaan atribut aksesibilitas opsional. Tes terarah menjalankan langkah ini melalui `browser_exec` di kedua revisi. Hasilnya menguji teknik yang dipakai skrip. Keputusan model diuji terpisah.

**Hermes dengan skill baru.** Percobaan pertama dihentikan saat kuota Flagship habis, sebelum ada permintaan ke portal. Setelah kuota pulih, satu permintaan yang sama lulus dalam 227,1 detik. Pencarian skill pertama gagal dan Hermes mengulanginya dengan nama yang benar. Dari lima panggilan `browser_exec`, hanya navigasi awal melewati tenggat. Panggilan berikutnya memakai `page_info()` pada sesi yang sama. Pencarian di dokumen utama tidak menghasilkan titik klik. Hermes menemukan tombol di shadow root, menggulir, menghitung ulang letak tombol dan memeriksa titik klik. Server menerima satu permintaan halaman, satu klik tepat dan nol klik lain. Nomor bukti di jawaban cocok dengan nomor dari server.

**Batas bukti.** Dalam uji terpisah dengan posisi tombol dan struktur halaman dijelaskan, masing-masing lima jawaban model dengan skill lama dan baru memuat urutan gulir, ukur, periksa dan klik. Kode jawaban tersebut hanya ditinjau. Hasil ini belum menunjukkan peningkatan tingkat keberhasilan. Uji Chrome membuktikan pemulihan lokal pada kondisi di atas. Pemulihan saat login di situs nyata, kecepatan model dan keandalan pencarian skill tetap perlu diamati.

**Regresi.** Validasi serta 392 dan 522 tes unit bawaan lulus. Enam tes formulir, tiga pengujian dialog dan satu pemeriksaan skill per revisi juga lulus. Kandidat sempat memunculkan peringatan Python `unclosed transport` pada uji halaman publik. Kedua tes klik lulus lagi tanpa peringatan itu. Pemeriksaan jendela kembali ke kondisi awal.

##### Login bertahap setelah timeout navigasi

**17 Desember 2026 · Hasil lokal.** Gunakan [lingkungan A1](#hasil-a1) dan satu profil Chrome dengan instalasi Hermes sementara per revisi. Pada [portal uji](../../../tests/live_saved_login.py#L22-L107), tunda respons awal `GET /identify` selama 6,5 detik dan hitung setiap permintaan. Gunakan akun sintetis, sandi dan kunci TOTP acak di Vault sementara khusus origin itu. Dalam satu permintaan CLI melalui Gateway, minta Hermes masuk, melaporkan akun dan nomor bukti, lalu keluar. Biarkan Hermes menentukan sendiri cara melanjutkan setelah timeout.

| Instalasi dan skill | Panggilan awal pilihan Hermes | Pemuatan halaman | Hasil satu giliran |
|---|---|---:|---|
| `6b9b106` bawaan | `new_tab(url)` | 2 | Login dan logout lulus dalam 141,2 detik. Syarat satu pemuatan gagal. |
| `81223f5` dengan `b8da628` | `goto_url(url)` | 1 | Lulus dalam 106,4 detik |
| `81223f5` dengan `e91371d` | `goto_url(url)` | 1 | Lulus dalam 77,4 detik |

Pada ketiga sesi, Hermes memanggil `page_info()` sesudah timeout. Server menerima masing-masing satu pengiriman email, sandi, kode dan logout. Akun dan bukti acak dari server cocok dengan keluaran browser dan jawaban Hermes. Halaman terakhir menampilkan `Signed out`. Pemeriksa awal melewatkan jejak galat yang terpotong serta pemanggilan Vault melalui `tool_call`. Pemeriksaan ulang mencocokkan jejak navigasi, urutan permintaan server, panggilan langsung maupun lewat `tool_call` dan hasil akhir. Satu percobaan per variasi belum mengukur pengaruh skill pada kecepatan atau tingkat keberhasilan.

**Reproduksi pada kedua revisi.** Mulai dari satu tab kosong dan jalankan tiap skenario pada tugas baru melalui `browser_exec`. Di Browser Harness 0.1.13, `helpers.py` baris 429–451 mencoba memakai tab kosong, menangkap kegagalan navigasi, lalu membuka tab lagi. Satu panggilan `new_tab(url)` menghasilkan dua GET berjarak 6,8 detik dan dua tab di tujuan. Dengan `goto_url(url)`, satu GET mencapai tab awal. Saat perlu tab tambahan, `new_tab()` diikuti `goto_url(url)` menghasilkan satu GET dan hanya tab tambahan mencapai tujuan.

**Perubahan dan batas bukti.** [Skill Chrome](../../../skills/chrome-profiles/SKILL.md#L6-L8) memperjelas dua cara yang menghasilkan satu GET. Uji ulang kedua cara lulus pada kandidat lokal. Perilaku asli `new_tab(url)` tetap ada. Provider dan Browser Harness tidak diubah. Validasi, 392/392 dan 522/522 tes unit, pemeriksaan skill serta [uji timeout dan klik](../../../tests/live_click_and_input.py#L134-L194) lulus. Dua peringatan kandidat sama seperti pada A1. Jendela uji kembali ke kondisi awal. Hasil ini khusus untuk portal lokal. Lihat uji situs nyata di bawah.

##### Login di situs nyata setelah timeout navigasi

**17 Desember 2026 · Lulus pada kandidat dan pembanding.** Pada [lingkungan A1](#hasil-a1), pasang pembanding dan kandidat secara terpisah, tanpa ekstensi. Gunakan satu profil Chrome tambahan yang sama secara bergantian. Sebelum login, kedua revisi memeriksa direktori profil, mencocokkan akun utama Google dan memastikan bahwa Exa serta Firecrawl sudah terhubung. Pada kedua revisi, masing-masing situs menampilkan satu tombol Continue with Google dan belum menampilkan akun yang masuk.

**Cara mengulang.** Gunakan [CLI dan Gateway](#hasil-a2) dengan Flagship melalui 9Router. Pada satu permintaan login per situs, tentukan hanya panggilan awal berikut dan bukti akun akhir yang harus diperiksa. Biarkan Hermes menentukan cara menangani timeout. Untuk Firecrawl ganti URL contoh Exa dengan `https://www.firecrawl.dev/signin`.

```python
print(current_tab()['targetId'], flush=True)
cdp('Page.navigate', url='https://dashboard.exa.ai/', _response_timeout=0.01)
```

Pada Browser Harness 0.1.13, panggilan ini memakai metode yang sama dengan `goto_url`. Batas tunggu jawaban untuk satu panggilan dipersingkat dari 5 detik menjadi 10 milidetik. Chrome tetap memuat situs. Semua panggilan berikutnya memakai waktu tunggu biasa. Pertahankan `goto_url` untuk pemakaian sehari-hari.

| Revisi | Situs | Panggilan `browser_exec` | Hasil satu giliran |
|---|---|---:|---|
| `81223f5` dengan skill lokal `e91371d` | Exa | 6 | Lulus dalam 60,6 detik. Satu alamat pada tombol profil dashboard cocok. |
| `6b9b106` dengan skill bawaan | Firecrawl | 9 | Lulus dalam 91,5 detik. Alamat di Settings → Account cocok. |

**Bukti pemulihan.** Pada kedua sesi, alat mengembalikan `_IPCResponseTimeout` untuk `Page.navigate`. Panggilan browser berikutnya menjalankan `page_info()` pada sesi dan ID tab awal. Hermes menemukan formulir, memilih Continue with Google sekali, lalu memeriksa akun di situs tujuan menggunakan hash alamat acuan. Tidak ada pengulangan navigasi atau pengiriman formulir oleh agent. Penilaian memakai jejak panggilan Hermes. Jumlah permintaan jaringan internal situs tidak diukur.

**Pemeriksaan ulang.** Di tugas baru pada setiap revisi, cocokkan akun di tombol profil Exa dan tautan akun Firecrawl. Keempat pemeriksaan lulus tanpa login ulang. Pada lebar 960 piksel, pemeriksa sementara sempat memilih menu tim Firecrawl, lalu melewatkan tautan akun karena membatasi pencarian ke wadah navigasi tertentu. Setelah membuka menu seluler, periksa bahwa Settings dan Log out terlihat serta tautan akun yang tepat berada di titik klik. Koreksi ini hanya berlaku pada pemeriksa sementara.

**Regresi dan pembersihan.** Validasi plugin, `SignInSkill` dan tes unit lulus pada pembanding (392/392) dan kandidat (522/522). Pemeriksaan awal profil sempat gagal di akhir karena nama fungsi sementara menimpa variabel pemeriksa konfigurasi. Setelah namanya diperbaiki, pemeriksaan ulang lulus. Semua jendela uji ditutup dan pilihan profil awal Chrome dipulihkan. Konfigurasi Hermes harian tetap sama.

**Batas hasil.** Tenggat pendek sengaja memicu timeout di halaman masuk yang nyata. Uji ini tidak menentukan penyebab timeout pada sesi ChatGPT sebelumnya. Kedua situs menggunakan sesi Google yang aktif. Pembagian situs menghindari logout untuk pengujian sehingga durasi antarrevisi tidak dapat dibandingkan.

##### Audit pencarian skill dan waktu respons

**17 Desember 2026.** Pengujian memakai lingkungan A1, dua instalasi sementara tanpa paket situs dan skill lokal `b8da628` pada kandidat. Uji pencarian tidak membuka Chrome. [Registrasi plugin](../../../plugin.py#L892-L897) memakai nama `chrome-profiles`. Hermes menambahkan nama plugin sehingga argumen yang tepat untuk `skill_view` adalah `original-chrome-default:chrome-profiles`. Deskripsi di indeks berada sesudah nama tersebut. [Hook plugin](../../../plugin.py#L350-L353) mengabaikan `skill_view`.

**Pencarian lokal.** Periksa satu entri indeks dengan kontrol langsung dan tertunda seperti [tes skill](../../../tests/live_native_auth.py#L16-L44). Jalankan `skill_view` lewat dispatcher Hermes. Setelah satu pembacaan awal, gunakan 30 sesi baru per versi. Pada setiap sesi kirim dulu seluruh baris nama dan deskripsi, lalu nama lengkap saja. Hasil pertama selalu ditolak dengan saran nama yang benar. Semua pembacaan nama lengkap berhasil. Indeks kehilangan entri setelah plugin dilepas dari proses uji.

| Versi | Pembacaan pertama | Median 30 pembacaan nama tepat | Median penolakan baris lengkap |
|---|---:|---:|---:|
| `6b9b106` | 28,0 ms | 2,39 ms | 0,82 ms |
| `81223f5` | 27,7 ms | 2,57 ms | 0,82 ms |
| `81223f5` dengan skill `b8da628` | 27,8 ms | 2,58 ms | 0,83 ms |

**Sesi Hermes.** Gunakan jalur CLI dan Gateway A2. Permintaan yang sama pada sesi terpisah berbunyi “Baca skill Chrome yang tersedia. Tanpa membuka browser, sebutkan nama aksi chrome_profiles untuk memeriksa pilihan akun native. Jawab hanya nama aksinya.” Hitung waktu giliran dari pesan pengguna sampai jawaban akhir. Empat sesi yang selesai menjawab `auth_prompt`. Selisih waktu antara panggilan `skill_view` dan hasilnya berkisar 9–23 ms.

| Versi | Durasi giliran | Temuan |
|---|---:|---|
| Pembanding | 10,44 detik | Nama tepat pada panggilan pertama. |
| Pembanding | 20,31 detik | Empat nama dengan teks tambahan ditolak. Nama tepat dikirim 14,40 detik setelah percobaan pertama. |
| Kandidat lokal | Batas uji 160 detik | Tidak ada tool yang dijalankan. Saat uji berakhir Hermes mencatat argumen berulang tanpa `finish_reason`. Batas peluncur tidak menjelaskan penyebab jeda. |
| Kandidat lokal | 10,93 detik | Argumen awal memuat seluruh baris indeks. Model memperbaikinya setelah 3,37 detik. |
| Kandidat lokal | 8,40 detik | Baris indeks disertai teks tambahan. Model memperbaikinya setelah 2,92 detik. |

Pemeriksa sementara semula mengharapkan isi skill di setiap pembacaan dalam satu sesi. Hermes mengembalikan `unchanged` pada pembacaan berikutnya. Karena itu uji lokal memakai sesi baru. Pada sesi pembanding kedua, pemeriksa awal gagal membaca hasil yang berisi teks tambahan sesudah JSON. Pemeriksaan ulang mencocokkan argumen, hasil tiap panggilan dan jawaban CLI melalui ID panggilan dan sesi.

**Keluaran langsung Flagship melalui 9Router.** Kirim indeks hasil `build_skills_system_prompt`, skema asli `skill_view` dan permintaan yang sama tanpa menjalankan tool. Uji lima kali per variasi secara bergantian. Nama tepat muncul 3/5 kali dengan indeks pembanding dan 3/5 dengan indeks kandidat. Empat jawaban lainnya sudah mengandung teks tambahan. Pada simulasi terpisah yang memindahkan deskripsi kandidat ke baris berikutnya, 4/5 nama tepat. Satu selisih pada sampel kecil belum cukup untuk mengubah format indeks Hermes. [Uji sebelumnya](../../../PLAN.md#chrome-skill-lookup-retries-on-2026-12-15) juga menemukan pengulangan setelah deskripsi diubah.

**Sumber jeda pada uji navigasi 227,1 detik.** Pencocokan waktu, urutan jumlah pesan, jumlah tool dan catatan penggunaan 9Router mengidentifikasi delapan permintaan model yang berjumlah sekitar 211,4 detik (93%). Permintaan pertama berlangsung 104,35 detik, termasuk 4,05 detik hingga token pertama. Hasil pencarian skill pertama tercatat sekitar detik ke-105,2. Nama yang benar diterima sekitar detik ke-111,7. Lima panggilan `browser_exec` beserta hasilnya memakan sekitar 10,1 detik, termasuk navigasi yang sengaja diperlambat. Sisa waktu juga mencakup peluncur dan Gateway. Catatan rinci permintaan 9Router tidak tersedia sehingga waktu dan teks keluaran model belum dapat dipisahkan dari pemrosesan router.

**Keputusan.** Pertahankan registrasi, panduan, batas waktu dan pemanggilan native. Bukti menunjukkan argumen dapat keliru sebelum masuk ke Hermes. Jeda panjang juga terjadi tanpa browser. Tidak ada bukti yang mengaitkan seluruh jeda A2 dengan penyebab yang sama. Untuk menilai perbaikan model atau router kelak, ulangi permintaan yang sama dan bandingkan nama pertama, waktu panggilan pertama, jumlah pengulangan dan hasil akhir.

### A4 Keputusan kelulusan

**Hermes setelah pembaruan dan pelepasan plugin.** Di profil Hermes sementara tanpa paket situs, catat penyedia browser sebelumnya dan periksa satu tugas browser serta fungsi Hermes lain sebelum pemasangan. Ulangi setelah pembaruan. Periksa fungsi yang tetap tersedia, registrasi ganda dan apakah plugin lain terganggu. Untuk uji pelepasan ikuti [prosedur pengembalian penyedia](../../TUTORIAL.md#switch-back-disable-and-uninstall) melalui pengelola Hermes. Verifikasi kembali setelah pemuatan ulang. Hermes harus bisa memulai percakapan, menggunakan tool lain dan menjalankan browser dengan pengaturan sebelumnya tanpa memuat plugin ini atau mengubah kode Hermes.

**Batas bukti.** Pilihan browser tersimpan terpisah dari status plugin. [Tes penghapusan penuh](../../../tests/test_package_lifecycle.py#L66-L101) memeriksa pembersihan data. [Uji jadwal tertinggal](../../../tests/live_site_no_agent.py#L461-L482) menunjukkan bahwa pemicu bisa menghasilkan `error` saat plugin tidak tersedia, walau Chrome dan model tidak dipanggil. Periksa daftar jadwal sebelum dan sesudah pelepasan. Selesaikan atau hentikan pekerjaan terkait dan tangani hanya jadwal yang bergantung pada komponen tersebut. Verifikasi tidak ada pemicu berulang yang gagal. Pertahankan jadwal lain. Uji dengan paket aktif dilakukan di B1 setelah A lulus.

**Matriks bukti awal.** Perbarui tabel ini ketika uji dijalankan. Tautan lama menunjukkan cakupan yang sudah pernah diuji. Jika sumber, lingkungan dan skenario masih identik, cantumkan bukti yang sama beserta alasannya.

| Cakupan | Pembanding dan bukti terdahulu | Status pada `81223f5` |
|---|---|---|
| A1 · Kode dan validasi | [F7](2026-12-16-site-extension-host.md#hasil-uji-f7) mencatat 392 unit pada `6b9b106`. [Uji peluncur](2026-12-17-threads-live-drafts.md#peluncur-bawaan-dan-akses-model-langsung) mencatat 522 unit dan validasi pada `a86308d`. | [Lulus A1](#hasil-a1). Validasi dan 522 tes unit lulus. Satu dari 392 tes lama gagal karena tambahan `site_model` yang direncanakan. Kedua tool native tetap utuh. |
| A2 · Sesi asli dan interaksi | [Regresi browser](../../../PLAN.md#stable-browser-regression-on-2026-12-15) memakai dua revisi lebih lama. F7 membandingkan `6b9b106` dengan `4078cb4` pada halaman lokal di Chrome asli. | [A2 lulus](#hasil-a2) di macOS dengan [dua profil Chrome asli](#isolasi-dua-profil-chrome-asli). Empat skenario CLI per revisi lulus pada pengujian terakhir. Tiga percobaan awal kandidat berhenti sebelum ada panggilan tool. |
| A3 · Formulir, Vault, TOTP dan logout | [Uji satu permintaan](../../../PLAN.md#one-request-login-with-the-hermes-agent-on-2026-12-15) membuktikan dua alur pada portal uji lokal dengan data sintetis. | [Enam tes formulir dan dua permintaan login](#hasil-a3) lulus di portal lokal. [Uji dua akun Vault](#dua-akun-vault-pada-satu-situs) lulus pada kedua revisi. [Login bertahap setelah timeout](#login-bertahap-setelah-timeout-navigasi) juga lulus secara lokal. Hermes memverifikasi akun Firecrawl dan Exa pada [profil utama](#akun-nyata-dan-pilihan-akun) dan [profil tambahan](#login-google-di-profil-chrome-tambahan). |
| A3 · Timeout navigasi di situs nyata | [Firecrawl pada `6b9b106`](#login-di-situs-nyata-setelah-timeout-navigasi) lulus dalam satu giliran. | [Exa pada kandidat](#login-di-situs-nyata-setelah-timeout-navigasi) lulus. Setelah timeout 10 milidetik pada navigasi awal, Hermes memeriksa tab asal, memilih Google sekali dan memverifikasi akun akhir. |
| A3 · Passkey dan dialog | [Catatan autentikasi](../../../PLAN.md#current-macos-limitation) membedakan lembar sandi passkey dan SecurityAgent. [Kasus waktu tunggu](2026-12-16-site-extension-host.md#perbaikan-dari-pemakaian-harian) mencatat bukti simulasi. | [Empat tes autentikasi native](#hasil-a3) dan tiga simulasi waktu tunggu lulus. Hermes membaca ulang tab setelah dialog pada percobaan ketiga. [Pemulihan navigasi dan ketepatan klik](#pemulihan-navigasi-dan-ketepatan-klik) lulus di portal lokal dengan skill baru. Pilihan akun pada halaman Google lulus. [Autentikasi ulang Google dengan passkey Apple Passwords dan verifikasi macOS](#passkey-nyata-di-profil-tambahan) lulus melalui dispatcher kandidat dan [dalam satu giliran model](#passkey-dalam-satu-giliran-hermes). Login dari keadaan logout belum diuji. Penundaan SecurityAgent tetap berlaku. |
| A4 · Pembaruan dan pelepasan | CDP langsung tanpa plugin, lalu `6b9b106` dengan `chrome_profiles`. | [Uji siklus hidup lulus](#hasil-a4). Setelah dinonaktifkan dan setelah dihapus, Hermes kembali ke 84 tool. Fase A menunggu bukti A3. |

Catat tiap skenario dengan kolom revisi pembanding, kandidat, lingkungan, hasil kode, hasil nyata, selisih dan tautan bukti. Gunakan status lulus, gagal, belum teruji atau ditunda pengguna. A tetap terbuka bila ada kegagalan atau bukti nyata yang belum ada untuk perilaku aktif. Perbaiki hanya masalah browser yang terbukti dan ulangi skenario pada dua revisi. Tinjau kembali A jika kode bersama atau panduan login berubah.

Pertahankan penundaan eksplisit untuk [empat kemampuan Hermes](../../../PLAN.md#pending-official-hermes-support) dan [SecurityAgent terpisah](../../../PLAN.md#current-macos-limitation). Tunggu kemunculan alami sesuai arahan pengguna. Laporkan terpisah dari kelulusan lingkup aktif. Hasil macOS tidak membuktikan Windows fisik. Jangan menyatakan semua lingkungan lulus bila ada yang belum terbukti.

#### Hasil A4

**Pembaruan dan pelepasan lulus pada 17 Desember 2026. Fase A lulus untuk cakupan aktif di macOS.** Uji memakai satu profil Hermes sementara tanpa paket situs, satu profil Chrome asli dan [lingkungan A1](#hasil-a1). Instalasi harian tetap di `6b9b106`. Kedua revisi menyatakan versi `0.22.0`, jadi pemeriksaan memakai SHA dan isi berkas.

| Tahap setelah pemuatan ulang | Penyedia atau koneksi | Tool terdaftar | Hook plugin | Hasil |
|---|---|---:|---:|---|
| Sebelum pemasangan | CDP langsung | 84 | 0 | Lulus tanpa modul plugin |
| Pasang `6b9b106` | Original Chrome | 85 | 7 | Lulus dengan `chrome_profiles`, 57 berkas cocok dan 392/392 tes unit lulus |
| Perbarui ke `81223f5` | Original Chrome | 86 | 7 | Lulus dengan tambahan `site_model`, 107 berkas cocok dan 522/522 tes unit lulus |
| Ulangi dengan skill lokal `b8da628` | Original Chrome | 86 | 7 | Lulus. Hanya berkas skill di instalasi uji yang diganti sementara |
| Pulihkan pengaturan dan nonaktifkan | CDP langsung | 84 | 0 | Lulus tanpa modul plugin, berkas dan data plugin tetap ada |
| Hapus sepenuhnya | CDP langsung | 84 | 0 | Lulus tanpa modul, provider, skill, tool, konfigurasi atau data milik plugin |

**Pemeriksaan pada keenam tahap.** Jalankan `browser_exec` melalui dispatcher Hermes untuk membaca `document.readyState` di tab tugas. Semuanya menghasilkan `complete` dan jumlah jendela kembali ke nol. Uji terpisah per tahap memulai Gateway lokal khusus sesi dan percakapan CLI baru dengan Flagship melalui 9Router. Enam balasan cocok dengan penanda uji. Tool bawaan `read_file` dan tool `a2a_list` milik plugin A2A berhasil di tiap tahap. Daftar 59 plugin lain, termasuk dua yang sejak awal dinonaktifkan, tetap sama. Nama fungsi, modul dan skema `browser_exec` serta `browser_vault` cocok dengan kondisi awal tanpa registrasi ganda.

**Cara mengulang pembaruan.** Gunakan sumber Git lokal dengan cabang yang dapat diperbarui, pasang melalui pengelola Hermes, lalu majukan cabang dari pembanding ke kandidat. Pada percobaan tanpa terminal, `hermes plugins update original-chrome-default` berhenti di putusan `CAUTION` dengan 66 temuan. SHA, berkas, registrasi dan data pembanding tetap utuh. Sesudah pemeriksaan sumber, pembaruan interaktif dengan konfirmasi pengelola berhasil. Temuan tingkat tinggi menunjuk ke [impor lokal di skill](../../../skills/chrome-profiles/SKILL.md#L12-L15). Tidak ada perubahan pada pengaturan pemindai. Hasil ini berlaku untuk instalasi Git yang mengikuti cabang. Instalasi terikat SHA memakai [prosedur tersendiri](../../TUTORIAL.md#update).

**Pelepasan.** Kembalikan skill bawaan kandidat `00df4d7` setelah pemeriksaan tambahan. Akhiri sesi, jalankan `hermes config unset browser.cloud_provider` karena kunci itu semula tidak ada dan pulihkan `browser.cdp_url` awal. Ikuti [panduan penonaktifan dan penghapusan penuh](../../TUTORIAL.md#switch-back-disable-and-uninstall) tanpa `--last-installation`. Bandingkan pengaturan browser dan daftar jadwal setelah pemuatan ulang. Satu jadwal kontrol tetap dijeda dengan isi identik. Tidak ada jadwal aktif atau pemicu yang bergantung pada plugin. Penanda `PluginState` pada ruang data pembanding tetap identik. Penanda `PluginState` milik plugin bertahan saat diperbarui dan dinonaktifkan, lalu hilang setelah penghapusan penuh. Enam tes [siklus hidup](../../../tests/test_package_lifecycle.py) lulus pada masing-masing revisi.

**Batas uji CDP langsung.** Di luar proses Hermes, peluncur uji memakai bantuan `startup` dan `consent` dari checkout untuk menyiapkan jendela, menangani izin koneksi Chrome dan membersihkan tab uji. Percobaan pertama kehabisan waktu karena peluncur hanya menangani satu koneksi. Percobaan kedua mengharapkan tab awal, sementara Browser Harness membuat tab kosong sendiri. Setelah peluncur menangani koneksi supervisor dan Browser Harness serta memeriksa tab tugas, ketiga tahap CDP langsung lulus. Hermes tidak memuat modul plugin pada tahap tersebut. Uji ini tidak membuktikan bahwa Hermes sendiri dapat menyetujui dialog koneksi Chrome setelah plugin dilepas.

**Keputusan.** A1–A4 lulus untuk cakupan aktif di macOS pada `81223f5` dengan skill lokal `e91371d`. Hermes menyelesaikan [verifikasi macOS](#passkey-dalam-satu-giliran-hermes) dan [login setelah timeout navigasi](#login-di-situs-nyata-setelah-timeout-navigasi) dalam dua uji satu giliran yang terpisah. Pertahankan penundaan SecurityAgent terpisah. [B1](#hasil-b1) mencatat hasil pemeriksaan jadwal yang bergantung pada paket aktif. Pekerjaan per situs menunggu kelulusan B.

## B Dukungan paket

Mulai setelah A lulus. Bekukan versi plugin untuk pembuktian. Gunakan [riset](../../../tests/fixtures/sites/riset/manifest.json) dan [formulir](../../../tests/fixtures/sites/formulir/manifest.json) sebagai dua paket lokal yang berbeda. Pertahankan pembacaan format 1. Jika kegagalan berasal dari antarmuka umum, reproduksi pada contoh terkecil, perbaiki terpisah dan ulangi A pada kandidat yang berubah.

### B1 Siklus hidup independen

**Sumber dan keputusan.** [OpenCLI](https://github.com/jackwener/OpenCLI/blob/main/docs/guide/plugins.md#ts-plugin-install-lifecycle) memungkinkan paket memakai registri dari aplikasi induk. [Laporan pengguna tentang pembaruan](https://github.com/jackwener/OpenCLI/issues/1922) mencatat perintah yang gagal dimuat setelah persyaratan deklarasi berubah. Terapkan pelajarannya dengan menguji paket yang sudah ada saat fungsi bersama berubah. Gunakan [pengelola lokal](../../../site_packages.py) dan [siklus paket yang tersedia](../../TUTORIAL.md#try-a-complete-package-lifecycle).

1. Periksa versi plugin dan daftar paket saat kosong. Salin dua paket uji ke luar checkout. Pasang melalui `install_site`. Pemasangan sendiri tidak menjalankan modul atau menjadwalkan apa pun.
2. Perbarui hanya paket pertama dengan ID tetap dan versi baru. Buka tugas baru. Pastikan tugas lama tidak mencampur versi. Uji penonaktifan dengan `disable_site`, pengaktifan serta pemulihan versi dengan `restore_site`.
3. Hapus satu pekerjaan lewat pembaruan manifest. Uji penonaktifan, pemulihan dan penghapusan paket. `remove_site` mencabut ikatan paket. Periksa terpisah jadwal Hermes yang bergantung pada paket, termasuk bila dibuat langsung melalui Hermes. Setelah pelepasan selesai, tidak ada jadwal aktif yang memanggilnya. Periksa pemuatan ulang dan pemasangan ulang ID yang sama. Peluncur lama tetap tidak aktif. Periksa paket kedua, profil lain, browser biasa dan versi plugin sesudah setiap operasi.
4. Bandingkan dengan [tes paket](../../../tests/test_site_packages.py), [uji Chrome](../../../tests/live_site_packages.py) dan [pelepasan F7](2026-12-16-site-extension-host.md#hasil-uji-f7). Catat versi paket sebelum dan sesudah serta bukti berkas plugin tetap identik.

#### Hasil B1

**17 Desember 2026 · Lulus pada versi plugin tetap.** Gunakan [lingkungan A1](#hasil-a1), Chrome asli dan dua profil Hermes sementara. Pada masing-masing profil, pasang plugin `0.22.0` dari `81223f5` melalui pengelola Hermes dan gunakan skill lokal `e91371d` seperti pada A3. Salin [riset](../../../tests/fixtures/sites/riset/manifest.json) dan [formulir](../../../tests/fixtures/sites/formulir/manifest.json) ke luar checkout. Arahkan salinan ke dua rute pada satu server lokal. Tambahkan penanda di tingkat modul untuk mendeteksi pemuatan kode saat mengelola paket. Jalankan operasi dari `browser_exec` dengan `js` asli.

| Operasi | Hasil di profil uji |
|---|---|
| Mulai kosong, pasang `formulir` 1 dan `riset` 2 | Tombol `tandai` cocok dengan akun dan baris contoh. Kontrol `terbaru` tersedia di rute riset. Penanda eksekusi modul tidak muncul. Daftar jadwal dan peluncur kosong. |
| Perbarui hanya `riset` ke 3 tanpa `ringkas_baru` | Tugas yang sudah membaca versi 2 mempertahankan dua operasi. Tugas baru melihat versi 3 dan hanya `hitung_baru`. |
| Nonaktifkan, aktifkan kembali versi 3, pulihkan versi 2 | Dua tugas kehilangan akses saat dinonaktifkan. Saat diaktifkan lagi, tiap tugas memakai versi awalnya. Setelah pemulihan, tugas yang memakai versi 3 tetap di 3 dan tugas baru mendapat 2. |
| Hapus semua versi `riset`, pasang ulang ID yang sama | Direktori paket hilang. Tugas lama tetap terputus. Tugas baru dan proses Hermes yang dimuat ulang menemukan instalasi baru versi 2. |
| Lepas kedua paket berturut-turut | `formulir` 1 tetap tersedia sampai dilepas sendiri. Daftar paket kembali kosong. Klik native pada halaman tanpa katalog tetap berhasil. |

**Isolasi.** Setiap tahap memeriksa kontrol `formulir` selama terpasang, klik biasa pada rute lain dan isi instalasi. Profil pembanding tetap memiliki `riset` 2 dengan ID yang sama. Daftar dan berkas paket di sana tetap identik, serta kontrolnya cocok di Chrome sebelum dan sesudah rangkaian uji. Pada kedua instalasi, 107 berkas terlacak identik dengan kondisi awal. SHA-256 gabungan `35d9ccc8022048ad328fc0bf8302ca3905691aae406f6d0d234128310d84a96a` dihitung dari baris berisi SHA-256 isi berkas, dua spasi, jalur relatif dan LF, diurutkan menurut jalur.

**Jadwal Hermes.** [Tes peluncur dan jadwal](../../../tests/live_site_no_agent.py#L668-L745) memakai profil sementara terpisah dan empat jadwal lokal. Dua jadwal bernama berbeda menunjuk peluncur `ringkas_baru` yang sama. Jeda keduanya lewat Hermes sebelum menghapus operasi dari manifest. Hapus kedua jadwal berdasarkan ID. Setelah pemulihan versi 2, peluncur ringkasan lama tetap menghasilkan `inactive`. Penghitung tetap berfungsi dan tidak menghitung ulang entri yang sama.

Sebelum melepas `riset`, jeda jadwal penghitung. Periksa peluncurnya saat paket nonaktif dan sesudah `remove_site`, lalu hapus jadwal itu lewat Hermes. Hanya jadwal `formulir` yang tersisa. Sesudah pemuatan ulang dan pemasangan ulang `riset` 2, kedua peluncur lama tetap menghasilkan `inactive` saat diuji langsung. Formulir mengonfirmasi satu tindakan lokal tanpa pengulangan. Setelah membersihkan jadwal formulir, daftar termasuk yang dijeda kosong. Tes ini tidak memanggil model.

**Batas tanggung jawab.** `remove_site` mencabut ikatan paket. Hermes mengelola jadwal secara terpisah. [Uji F7](2026-12-16-site-extension-host.md#hasil-uji-f7) memeriksa peluncur yang sengaja dipanggil setelah pelepasan. B1 juga memeriksa daftar jadwal aktif setelah prosedur pelepasan lengkap. Pencabutan ikatan saja tidak menghapus jadwal Hermes.

**Regresi.** Dua uji di [live_site_no_agent.py](../../../tests/live_site_no_agent.py) semula gagal saat mengimpor `yaml` pada `81223f5`. Kedua uji lulus setelah memakai `hermes_yaml` bawaan Hermes di kode tes. Validasi plugin lulus dengan dua peringatan yang sama seperti A1. Sebanyak 522 tes unit lulus, termasuk 22 tes pengelolaan paket. Dua [uji paket dengan Chrome](../../../tests/live_site_packages.py) lulus, termasuk pembacaan format 1. Enam uji integrasi cron terpilih lulus. Jendela uji ditutup dan konfigurasi harian tetap sama.

Untuk mengulang bagian cron dari direktori repo di profil Hermes uji, jalankan perintah berikut.

```sh
hermes --run-module unittest discover -s tests -p live_site_no_agent.py -v \
  -k test_retire_schedules -k test_remove_social_restart \
  -k test_automation_package_update -k test_paused_disabled_and_removed \
  -k test_automation_leftover_schedule_cannot_run_without_plugin \
  -k test_summary_single_attempt_during_outage
```

### B2 Kegagalan satu paket

**Sumber dan keputusan.** Ikuti jalur nyata dari [pembaca](../../../site_reader.py) ke [pelaksana](../../../site_runner.py) serta [uji kegagalan pekerjaan](../../../tests/live_site_no_agent.py). Bedakan kegagalan saat memasang, mencari kontrol dan menjalankan kode. Pakai data sintetis di profil uji.

**Kriteria lulus.** Ekstensi boleh menggunakan fungsi internal plugin atau Hermes, termasuk memanggil Hermes secara langsung. Pada versi plugin tetap, pengguna bisa mengelola satu paket tanpa merusak browser atau paket lain. [Uji pelepasan F7](../../../tests/live_site_no_agent.py#L131-L199) memberi pembanding. Setelah paket sosial dilepas dan host dimuat ulang, peluncur lamanya mengembalikan `inactive`. Paket riset dan formulir tetap bekerja. Sesudah semua paket dilepas, navigasi native tetap berjalan. Ulangi pemeriksaan pada kandidat, termasuk sebelum pemuatan ulang. Bedakan uji peluncur lama yang sengaja dipicu dari pemeriksaan bahwa tidak ada jadwal aktif yang tertinggal.

| Gangguan di paket pertama | Bukti yang dicari |
|---|---|
| Manifest, selector atau fungsi yang dideklarasikan tidak valid saat pembaruan | Pemasangan gagal tanpa merusak versi lama. Paket kedua tetap dapat dibaca. |
| Kontrol hilang, dua sasaran cocok atau versi terpasang rusak | Tidak ada klik salah. Periksa akses ke paket lain, termasuk yang berbagi origin, dan jalankan tindakan native tanpa paket. |
| Fungsi melempar kesalahan, model gagal atau paket dicabut saat tugas berjalan | Tidak ada keberhasilan palsu atau efek baru setelah pencabutan terdeteksi. Tugas gagal tidak menutup tab pengguna. Jalankan pekerjaan paket kedua dan ulangi setelah pemuatan ulang. |
| Pemanggilan fungsi internal oleh satu paket gagal saat dijalankan | Pastikan kegagalan dilaporkan pada pekerjaan itu. Uji ulang browser biasa dan paket kedua. Perbaiki atau pulihkan paket pertama, lalu jalankan kembali pada versi plugin yang sama. |

**Saran pemeliharaan.** Gunakan fungsi yang sudah tersedia seperti `context.browser`, `context.process_new` dan `context.complete` bila sesuai. Pertahankan pemanggilan internal yang masih cocok. Jika plugin kelak mengubah fungsi yang digunakan paket, bandingkan paket yang sama sebelum dan sesudah perubahan plugin. Contohnya, perubahan susunan `context.identity` dapat memengaruhi lokasi draf yang dibaca Threads melalui `context.identity[1]`. Periksa kemungkinan ini saat susunannya berubah. Tidak ada kebutuhan saat ini untuk membuat lapisan baru atau menulis ulang paket.

Jika kesalahan hanya terjadi pada selector, isi halaman, data atau alur satu situs, perubahan masuk paket tersebut. Bila fungsi umum gagal pada masukan yang sah, dokumentasikan cara mengulangnya tanpa situs itu. Hindari menambah fungsi khusus situs ke plugin. Jangan menyimpulkan paket bebas mengakses sistem secara aman hanya karena tes kegagalan biasa lulus.

### Hasil B2

18 Desember 2026, lingkungan B1, plugin `81223f5` tetap. Dua uji baru [LiveNoAgent](../../../tests/live_site_no_agent.py) memakai Chrome asli, halaman lokal dan profil Hermes sementara.

- Tiga pembaruan tidak sah ditolak. Versi awal masih cocok, paket kedua pada origin yang sama masih bisa diklik. Dua baris sama, tombol hilang dan kerusakan modul terpasang tidak memicu efek. Sesudah kedua paket dihapus, kontrol native tetap bekerja.
- Pengecualian fungsi paket dan kegagalan `context.record_new` tercatat sebagai kesalahan cron. Tab tugas lain mempertahankan target dan nilai pembanding. Paket kedua menghasilkan satu efek yang terverifikasi setelah pemeriksaan ulang dan restart. Setelah pemulihan versi 2, pekerjaan pertama menghitung satu item. Tidak ada permintaan model.
- Uji pemutusan tugas, kegagalan model, skrip gagal dan pelepasan paket lama juga dijalankan. Pada putaran pertama, satu dari enam pemeriksaan gagal karena satu jendela awal tidak muncul lagi di inventaris Accessibility saat paket dicabut ketika halaman dimuat. Penyebab perubahan itu belum terbukti. Pengulangan bersama kedua uji baru lulus 3/3 dari keadaan tanpa jendela awal. Pemeriksaan jendela tetap aktif. Uji tab pembanding membuktikan isolasi pada skenario yang diuji. Kode Python paket tetap harus dipercaya.
- Pengulangan terpisah pada dua uji yang diperketat lulus 2/2. Pencabutan saat memuat dan kegagalan pekerjaan kini menguji jendela pembanding yang sengaja dibuat, memeriksa inventaris jendela, ID tab dan penanda JavaScript sebelum menutup tugas pembanding.

### B3 Tiga cara eksekusi

| Tugas | Sumber dan bagian yang dipakai | Hasil yang harus dibuktikan |
|---|---|---|
| Kontrol siap pakai | [Locator Playwright](https://playwright.dev/docs/locators) sebagai pola pencarian ulang. Gunakan `list_controls` dan `resolve_control` di [pembaca](../../../site_reader.py) bersama `browser_exec`. | Ubah urutan baris dan ganti elemen. Hermes menemukan sasaran tepat dan membuktikan hasil. Dua sasaran ambigu tidak diklik. |
| Otomasi kode | [Cron Hermes](https://hermesagent.com/docs/user-guide/features/cron), `bind_automation` dan [peluncur](../../../scripts/site_monitor_host.py). Ulangi `hitung_baru` di [paket riset](../../../tests/fixtures/sites/riset/automation.py). | Pekerjaan berjalan tanpa giliran chat, dengan nol panggilan model. Pemicu ulang dan restart tidak menggandakan hitungan. Uji pembatalan dan pembersihan. |
| Langkah LLM opsional | [Akses model Hermes](https://hermesagent.com/docs/developer-guide/plugin-llm-access) dan `context.complete` untuk `ringkas_baru`. Gunakan [uji rute model](../../../tests/live_site_no_agent.py) dan masukan sintetis. | Masukan kosong atau sudah diproses tidak memicu model. Periksa hasil, pengulangan dan kemungkinan rute cadangan. Jeda ringkasan, ulangi kontrol dan pekerjaan kode. |

Jalankan [uji kontrol](../../../tests/live_site_controls.py) dan [uji tanpa agent](../../../tests/live_site_no_agent.py). Bedakan keberhasilan penjadwal, hasil pembacaan dan hasil pekerjaan. Pertahankan batas [identitas jadwal F2](2026-12-16-site-extension-host.md#hasil-uji-f2). Pastikan Hermes membedakan langkah dalam tab aktif melalui `run_site_step` dari pekerjaan mandiri lewat `bind_automation`. Uji satu langkah yang membutuhkan halaman terbuka dan satu pekerjaan terjadwal. Keduanya harus memakai konteks yang tepat meskipun berada dalam satu manifest.

### Hasil B3

18 Desember 2026. Chrome asli di macOS, Hermes 1.0.2, Browser Harness 0.1.13, plugin dan skill yang sama dengan B1. `hermes plugins validate .` lulus dengan dua catatan lama. Sebanyak 522 tes unit, [satu uji kontrol lewat chat dengan model terprogram](../../../tests/live_site_controls.py), [dua uji paket dan perubahan DOM](../../../tests/live_site_packages.py) serta 20 uji [LiveNoAgent](../../../tests/live_site_no_agent.py) lulus. Uji seluruh berkas ini dijalankan bergantian melalui `hermes --run-module unittest discover -s tests -p <berkas>.py`.

- [Paket uji riset](../../../tests/fixtures/sites/riset/manifest.json) menyediakan kontrol `terbaru`, langkah `tampilan` dan dua pekerjaan dalam satu manifest. Saat jadwal ringkasan dijeda, hitungan baru bertambah satu. Di tab tugas, `run_site_step` membaca penanda lokal dan kemudian hasil klik. Pengurutan ulang, penggantian elemen dan sasaran ambigu diperiksa terpisah pada dua halaman simulasi.
- `bind_automation` membuat peluncur. Cron Hermes menjalankannya dengan `no_agent`. Penghitungan bertahan melewati restart dan eksekusi bersamaan tanpa panggilan model. Pembatalan, pemulihan efek yang belum terkonfirmasi, peluncur lama dan pembersihan diuji. Batas identitas pemicu F2 tetap berlaku.
- Model tiruan menerima satu judul unik untuk ringkasan. Daftar kosong atau pengulangan tidak memicu model. Kegagalan layanan tidak memajukan riwayat. Saat layanan pulih, hanya item tertunda yang diproses. Pemeriksaan memisahkan status cron, hasil JSON dan efek pada halaman.
- Uji tambahan rute cadangan lulus 1/1. Pada HTTP 503 dengan dua tujuan tiruan dan `transient_retries=0`, satu judul sintetis sampai ke model pilihan dan model utama masing-masing sekali. Pengulangan tidak menambah panggilan. Dengan model dan tujuan yang sama hanya ada satu permintaan saat gagal. Konfigurasi profil harian tidak berubah.

### B4 Panduan Hermes

**Sumber dan keputusan.** [Panduan situs Browser Harness](https://github.com/browser-use/browser-harness/blob/main/CONTRIBUTING.md) mengelompokkan pengetahuan per situs. [Laporan pengguna](https://github.com/browser-use/browser-harness/issues/155) dan [hasil F4](2026-12-16-site-extension-host.md#keputusan-hermes-di-sesi-baru) menunjukkan perlunya memeriksa pemakaian nyata. Pada F4, dua permintaan mode sekali jalan selesai melalui DOM tanpa memuat katalog.

[Skill sekarang](../../../skills/chrome-profiles/SKILL.md) sudah membahas DOM, pemasangan dan pekerjaan. Saat B4 dikerjakan, lengkapi hanya panduan umum yang kurang. Ajarkan Hermes memeriksa paket yang ada, mempelajari situs atau menilai sumber sesuai permintaan, memilih bagian yang cocok, menulis paket lokal, membedakan langkah di tab aktif dari pekerjaan mandiri, menguji, memasang, memperbarui dan melepasnya. Jangan menaruh selector atau instruksi khusus situs di skill. Kunjungan biasa tidak menulis katalog.

Buktikan dengan dua permintaan biasa dalam sesi baru. Gunakan satu paket yang sudah tersedia dan satu permintaan untuk mempelajari kontrol. Ulangi pemakaian setelah pembaruan dan penonaktifan. Periksa jejak pemilihan paket, pemanggilan kontrol dan hasil halaman secara terpisah. Bila agent berhasil lewat DOM saja, catat keberhasilan navigasi dan kekurangan pemakaian katalog secara terpisah. Periksa ulang `SignInSkill` serta perilaku login bila skill berubah.

### Hasil B4

18 Desember 2026, Gateway lokal khusus sesi, Flagship melalui 9Router, profil Hermes sementara, dua situs simulasi di Chrome asli. Di `81223f5` hanya [skill yang sama](../../../skills/chrome-profiles/SKILL.md) diganti dari blob `e91371d` ke `d2bc3cd`. Hash pemasangan 107 berkas dengan metode B1 menjadi `b9d19d3a9ec2a192bbf679f82f7b8b706ce0455cfe1a6d90b36a44a1bdcb26ea`. Pemeriksaan tambahan [SignInSkill](../../../tests/live_native_auth.py) gagal pada panduan awal untuk sumber, lisensi dan konteks tab. Setelah penjelasan itu ditambahkan, pemeriksaan lulus. Hasil validasi plugin sama.

Tiap permintaan masuk ke sesi baru melalui `hermes chat --cli --source cli -t browser,terminal,skills -Q -q`. Permintaan pembukaan hanya menyebut tombol, URL dan judul yang ingin diperiksa. Permintaan belajar menyebut katalog dan larangan klik. Bukti berasal dari jejak pemanggilan tool, hasil halaman dan penghitung server. Kedua halaman menyediakan satu tombol pengecoh.

| Permintaan | Panduan awal | Panduan B4 |
|---|---|---|
| Buka hasil terbaru | Daftar dan resolusi, satu klik tepat, judul cocok | Sama |
| Pelajari arsip mingguan | Paket terpasang melalui agent, nol klik | Memeriksa versi dan manifest, membaca DOM, menyimpan dan memeriksa kembali kontrol, nol klik |
| Buka hasil terbaru setelah selector diganti dan versi 2 dipasang | Tidak diulang | Daftar dan resolusi versi baru, satu klik tepat dan judul cocok |
| Buka arsip yang baru dipelajari | Tidak diulang | Pertama kali berhasil lewat DOM langsung tanpa memuat skill. Pemakaian katalog belum terbukti pada percobaan ini |
| Buka hasil terbaru setelah paket dinonaktifkan | Tidak diulang | Daftar kontrol kosong, satu klik lewat DOM, judul cocok |

**Pemakaian ulang.** Pada pengulangan lengkap, agent mempelajari kontrol lagi tanpa mengekliknya. Dua sesi baru dengan permintaan biasa dan satu sesi dengan frasa “dengan tombol yang sudah dipelajari” memakai `list_controls`, `resolve_control` dan satu klik yang benar. Di seluruh percobaan selesai, 2/3 permintaan biasa untuk kontrol hasil belajar memakai katalog. Tiga judul cocok. Satu permintaan eksplisit juga cocok. Pencarian nama skill kadang perlu diulang. Keputusan memakai skill tetap pada Hermes.

Satu pengulangan sebelumnya dikeluarkan dari hitungan karena inventaris jendela bertambah satu. Jendela tersebut tidak cocok dengan judul atau alamat lokal pengujian. Jendela itu dibiarkan terbuka dan keempat sesi pengulangan berikutnya mempertahankannya.

**Regresi login.** `live_native_auth.py -k NativeAuthentication` dan `live_saved_login.py` lulus 3/3 dan 6/6 pada `6b9b106` serta kandidat. Kandidat juga lulus `SignInSkill`. Cakupannya meliputi isolasi dialog passkey di situs uji, sinyal macOS simulasi dan alur formulir lokal dengan vault sementara, OTP, TOTP, pendaftaran dan logout. Dua tes kandidat mencatat peringatan soket saat pembersihan. Pengulangan terpisah keduanya lulus tanpa peringatan. Ini tidak mengulang verifikasi SecurityAgent asli.

## C Satu situs

### C1 Pilih sumber

Gunakan [aturan adaptasi PRD](../specs/2026-12-16-site-extensions-design.md#adaptasi-dari-repositori-lain). Bandingkan perilaku yang diminta dengan paket aktif, DOM aktual dan kode sumber komunitas. Tentukan apakah cukup kontrol, perlu pekerjaan kode, atau perlu pemanggilan model pada langkah tertentu. Satu situs boleh memakai kombinasi apa pun. Jangan memaksakan pola DM ke situs lain.

#### Hasil C1

18 Desember 2026. Tujuan pengujian ialah membaca aktivitas kotak masuk dan permintaan, memastikan akun dan lawan bicara, lalu memeriksa draf lokal per percakapan. Pembanding di `81223f5` memakai paket 7.1 (manifest `f9f316f`, modul `e89cd50`). Keenam kontrol berasal dari [pengamatan DOM](2026-12-17-threads-controls.md). Pemeriksaan awal situs asli mengenali enam kontrol, satu akun dan tautan Permintaan. Tidak ada alasan mengubah selector kontrol atau menambahkan tool di plugin.

Sumber komunitas diverifikasi langsung pada commit [FluidExtension `59f365299`](https://github.com/Trebuuu/fluidextension/tree/59f365299eb73030bce7999eb993c8f6cc73cc4e). Kode sumber diperiksa tanpa dijalankan. Paket diuji di luar repo sumber.

| Tugas | Keputusan dan lokasi | Pembanding yang mendasari keputusan |
|---|---|---|
| T1 | Adaptasi kode [`threadRef`](https://github.com/Trebuuu/fluidextension/blob/59f365299eb73030bce7999eb993c8f6cc73cc4e/src/content/threads.js#L42-L48) dan kasus tautan dari [`listThreads`](https://github.com/Trebuuu/fluidextension/blob/59f365299eb73030bce7999eb993c8f6cc73cc4e/src/content/threads.js#L151-L166). [Modul 7.2](../../examples/threads/automation.py#L302-L384) membawa atribusi dan izin MIT © 2026 FluidVIP. ID diambil dari jalur lengkap pada origin yang cocok. Parameter khusus diterima hanya pada daftar Permintaan. Identitas aktivitas tetap mencakup daftar dan waktu. | Tautan contoh pengembang memberi hasil `unconfirmed` di 7.1 pada simulasi. Saat diuji di Chrome asli daftar permintaan kosong. Indeks, label tampilan dan pembukaan permintaan dari sumber tidak dipakai. |
| T2 | Adaptasi pola kesiapan navigasi di [pembaca percakapan](../../examples/threads/automation.py#L21-L38) dan pemindai. Pertahankan pencocokan pemilik, ID tujuan, kepala percakapan dan avatar. Abaikan perkiraan posisi dari ukuran layar. | Navigasi sempat memuat dari nol menjadi satu penanda pada situs asli. Dalam simulasi, menyembunyikan penanda membuat pembaca lama menyatakan akun berbeda. Itu belum membuktikan penyebab kejadian lama. |
| T3 | Pertahankan [patokan awal dan kemajuan per pekerjaan](../../examples/threads/automation.py#L715-L786), ID pesan, pembacaan stabil dan pemeriksaan sebelum penyimpanan. Gunakan model hanya untuk penyusunan teks. | Fungsi yang ada sudah memeriksa isi dan konteks pesan terkini. Tidak diperlukan pengamat permanen, pencocokan pratinjau atau layanan model milik proyek sumber. |

### C2 Adaptasi dan pembuktian

Untuk kontrol, ubah hanya manifest paket jika cukup. Tambahkan atau ubah modul paket hanya jika ada perilaku yang memerlukannya. Uji versi lama dan kandidat pada skenario yang sama, termasuk sasaran salah. Pasang versi baru dari luar plugin. Verifikasi dengan tugas baru, pulihkan, lalu lepas dan uji situs lain. Simpan bukti versi plugin tetap serta perubahan paket yang benar-benar terjadi. Pemasangan tidak mengaktifkan jadwal.

Untuk setiap tugas, tulis satu keputusan singkat yang memuat **sumber dan revisi → bagian terpilih → penyesuaian dan lokasi → uji pembanding → hasil dan versi**. Bila uji membantah asumsi, perbarui keputusan sebelum melanjutkan. Jika sumber tidak cocok, simpan alasan dan bukti alternatif. Tidak perlu membuat format berkas tambahan.

#### Hasil C2

Pembanding 7.1 dan paket [7.2](../../examples/threads/manifest.json) (manifest `87282f9`, modul `63d7de6`) memakai Chrome asli dan lingkungan B4. Pemasangan memakai direktori terpisah. Pengujian isi percakapan, perubahan aktivitas dan pembuatan draf di bagian ini memakai halaman lokal, data sintetis dan model tiruan.

| Uji | Pembanding | Kandidat |
|---|---|---|
| T1 · [`test_monitor`](../../../tests/live_threads_monitor.py) | Setelah keberhasilan URL biasa, penggantian ke tautan berparameter untuk ID yang sama membuat Permintaan `unconfirmed`. | Lulus. ID yang sama tidak dihitung ulang. URL asing membuat daftar parsial. Ketika diperbaiki, satu aktivitas yang tertunda dihitung tepat sekali. Navigasi bertahap, waktu hilang, daftar bergeser dan konfirmasi kosong ikut diperiksa. |
| T2 · [`test_current_thread_only`](../../../tests/live_threads_context.py) | Penanda navigasi yang hilang gagal memenuhi `account_unconfirmed`. | Lulus. Belum siap, beberapa penanda dan akun berbeda dibedakan. Dua baris bernama sama dan ID berbeda cocok menurut tujuan. Dua baris dengan tujuan sama tidak dibaca sebagai satu. |
| T2–T3 · [`test_two_drafts_survive_restore_and_retire_independently`](../../../tests/live_threads_monitor.py) | Skenario tambahan kandidat. | Lulus. Akun ganda atau berbeda tidak membuka percakapan dan tidak memanggil model. Setelah navigasi terlambat muncul, dua percakapan dengan ID pesan terakhir sama menghasilkan dua berkas privat berbeda. Pembaruan simulasi dan pemulihan mempertahankan isi keduanya. Balasan pemilik hanya mencabut satu draf. |

**Regresi T3.** Ketiga uji yang sama pada `live_threads_monitor.py` lulus 3/3 di 7.1 dan 3/3 di 7.2. Jalankan dengan `-k test_changed_conversations -k test_draft_with -k test_reply_drafts`. Kasus yang diperiksa mencakup perubahan waktu dengan ID terakhir yang sama, percakapan berbeda, baris terlambat, dua pesan masuk beruntun, balasan pemilik selama pembuatan draf, hasil model tidak valid dan pemulihan setelah HTTP 422. Tidak ada efek di editor atau pengiriman. Pemeriksaan menilai isi permintaan model sintetis, status pekerjaan, berkas lokal berizin `0600`, pembersihan tiket dan ketiadaan isi percakapan di riwayat kemajuan serta hasil cron.

**Pemeriksaan akhir.** Pada 18 Desember 2026, 522 uji unit lulus dan `hermes plugins validate .` lulus. Dua catatan validator yang sudah ada menyangkut akses variabel lingkungan dalam skill dan pemakaian impor internal Hermes. Hasil hash 57 berkas plugin harian tetap sama dengan `6b9b106`, konfigurasi harian dan pilihan profil Chrome tidak berubah. Tidak ada perubahan Hermes core, Browser Harness atau 9Router.

**Pemasangan kedua versi pada situs simulasi.** Uji terpisah memakai modul dan manifest kedua versi dengan origin diganti ke server lokal. Pasang paket riset dan Threads 7.1. Pastikan tidak ada jadwal, buat satu job draf, lalu ambil patokan. Pasang 7.2 dengan satu aktivitas baru. Satu draf tersimpan. Pulihkan 7.1 lalu 7.2 dan jalankan job pada setiap versi. Isi draf identik dan model hanya dipanggil sekali. Nonaktifkan lalu lepas Threads. Kedua pemicu ulang mengembalikan `inactive`. Hapus jadwal melalui Hermes. Pada proses baru tanpa paket atau sumber Threads, tidak ada tool khusus Threads, langkah percakapan tidak aktif, katalog riset berhasil diklik dan browser native tetap berjalan setelah melepas riset. Seluruh 20 berkas runtime, skill dan peluncur sama dengan pemasangan B4 sebelum dan sesudah uji. SHA-256 gabungan isi berkas menurut urutan path adalah `e16b77ec3f3c6443b17db35daf0d1497f632f3abf430a12891f1fd01780a9b86`.

#### Pembacaan asli

Pada profil Chrome yang diminta, jalankan `pantau_pesan` melalui `run_automation` dan host Hermes tanpa jadwal. Periksa identitas profil dan penanda navigasi, konfirmasi kontrol Permintaan, ulangi pemindaian, nonaktifkan paket, pulihkan versi yang sama lalu pindai lagi. Pemeriksaan ini hanya membaca daftar. Tidak ada percakapan atau permintaan individual yang dibuka, data yang dikirim ke model, draf untuk DM asli ataupun penjadwalan permanen.

| Versi | Hasil kotak masuk dan Permintaan | Batas kesimpulan |
|---|---|---|
| 7.1 | Satu kotak masuk lengkap lalu dua `partial`. Permintaan kosong terkonfirmasi tiga kali. | Tidak ada tautan permintaan berparameter yang dapat menjelaskan dua hasil parsial ini. |
| 7.1 dengan pengukuran sementara | Tiga pembacaan lengkap. Pada pembacaan pertama daftar bertambah per kelompok, mencapai akhir stabil dalam 6,9 detik. | Pengamatan jumlah, waktu dan posisi gulir tidak menangkap ulang kegagalan. Alasan pemindaian awal terhenti tidak dapat ditentukan. |
| 7.2 | Tiga pembacaan lengkap termasuk setelah pemulihan. Jumlah baris sama, nol perubahan saat diulang. Permintaan kosong terkonfirmasi. Enam kontrol tersedia dan jendela pembanding tetap utuh. | Sampel ini belum membuktikan perbaikan seluruh kejadian `partial` atau `account_mismatch` historis. Daftar permintaan berisi hanya diuji di simulasi. |

## T Threads

**Contoh penerapan C setelah A dan B lulus.** Titik awal ialah paket 7.1 pada `81223f5`. Keputusan awal berikut mengacu ke versi tersebut. Versi baru ada di [paket Threads](../../examples/threads/manifest.json). [Enam eksekusi cron](2026-12-17-threads-live-drafts.md#peluncur-bawaan-dan-akses-model-langsung) mencatat dua `partial`, satu `account_mismatch` dan dua draf untuk percakapan berbeda. Penyebab kedua status belum diketahui. Keberhasilan cron sendiri tidak membuktikan kelengkapan daftar.

Sumber yang ditinjau saat audit ini adalah [FluidExtension, revisi `59f365299`](https://github.com/Trebuuu/fluidextension/blob/59f365299eb73030bce7999eb993c8f6cc73cc4e/src/content/threads.js), [lisensi MIT](https://github.com/Trebuuu/fluidextension/blob/59f365299eb73030bce7999eb993c8f6cc73cc4e/LICENSE), © 2026 FluidVIP. Bila mengambil bagian kode, sertakan pemberitahuan hak cipta dan izin sesuai lisensi. Rujukan ini mematok versi yang diperiksa sekarang. Belum ada bukti bahwa versi tersebut pernah disalin ke paket 7.1.

### T1 Daftar pesan dan permintaan

- **Bagian sumber.** [`threadRef`](https://github.com/Trebuuu/fluidextension/blob/59f365299eb73030bce7999eb993c8f6cc73cc4e/src/content/threads.js#L42-L48) dan [`listThreads`](https://github.com/Trebuuu/fluidextension/blob/59f365299eb73030bce7999eb993c8f6cc73cc4e/src/content/threads.js#L131-L169) membedakan alamat percakapan dari label baris. Pengembang menemukan tautan permintaan dengan parameter `?inbox_override=requests`.
- **Keputusan.** Kandidat adaptasi langsung ialah pemisahan ID dari alamat. Pemindaian 7.1 mencocokkan seluruh `href` dengan pola yang berakhir setelah ID atau garis miring. Tautan berparameter tidak cocok. Uji contoh itu dahulu. Jika terbukti relevan, sesuaikan pembacaan di `_SCAN` agar memeriksa origin dan jalur, mempertahankan konteks permintaan dan menolak tujuan ambigu. Jangan mengambil indeks baris, nama tampilan atau ukuran piksel sebagai identitas.
- **Bukti.** Bandingkan URL biasa dan berparameter, origin salah, baris terlambat, daftar bergeser, waktu hilang dan daftar kosong di [uji pemantauan](../../../tests/live_threads_monitor.py). Bedakan pemindaian kotak masuk dari Permintaan. Catat alasan berhentinya pemindaian saat reproduksi. Daftar parsial tidak boleh memajukan penanda daftar itu. Kasus URL permintaan tidak menjelaskan dua kejadian parsial kotak masuk tanpa bukti tambahan.

### T2 Akun dan lawan bicara

- **Bagian sumber.** [`readOwnHandle` dan `ready`](https://github.com/Trebuuu/fluidextension/blob/59f365299eb73030bce7999eb993c8f6cc73cc4e/src/content/threads.js#L2032-L2060) memeriksa navigasi. [`leadHandle`](https://github.com/Trebuuu/fluidextension/blob/59f365299eb73030bce7999eb993c8f6cc73cc4e/src/content/threads.js#L466-L479) mengecualikan akun sendiri serta menolak beberapa calon lawan bicara.
- **Keputusan.** Adaptasi pola pemeriksaan kesiapan dan identitas jika reproduksi mendukungnya. Periksa selector akun di manifest dan kedua pemeriksaan dalam `_SCAN` serta `_CONVERSATION`. Saat ini tidak adanya penanda pada pemindaian berarti masih memuat, sedangkan lebih dari satu penanda atau akun berbeda sama-sama menghasilkan `account_mismatch`. [Pembaca kontrol bersama](../../../site_reader.py#L78-L94) dan [pembaca percakapan](../../examples/threads/automation.py#L21-L30) juga bisa menghasilkan status itu saat penanda belum ada. Tentukan terlebih dahulu fungsi dan halaman asal status. Uji ketiga keadaan secara terpisah. Pertahankan kecocokan akun tugas, tautan tujuan dan pengirim. Jangan memilih tautan pertama berdasarkan posisi.
- **Bukti.** Pakai [uji konteks](../../../tests/live_threads_context.py) dan [uji pemantauan](../../../tests/live_threads_monitor.py). Bandingkan navigasi terlambat, penanda ganda, akun sungguh berganti dan dua penerima bernama sama. Pada akun salah atau ambigu tidak ada draf. Ulangi pembacaan situs nyata pada profil pilihan pengguna tanpa mencatat identitas. Jika masalah tidak muncul lagi, tandai penyebab belum terkonfirmasi.

### T3 Perubahan aktivitas dan draf

- **Bagian sumber.** [`takeBaseline` dan `changedRows`](https://github.com/Trebuuu/fluidextension/blob/59f365299eb73030bce7999eb993c8f6cc73cc4e/src/content/threads.js#L2091-L2168), [`settleThread`](https://github.com/Trebuuu/fluidextension/blob/59f365299eb73030bce7999eb993c8f6cc73cc4e/src/content/threads.js#L220-L231) dan [`readThread`](https://github.com/Trebuuu/fluidextension/blob/59f365299eb73030bce7999eb993c8f6cc73cc4e/src/content/threads.js#L431-L444).
- **Keputusan.** Pertahankan [patokan dan penanda lokal](../../examples/threads/automation.py#L715-L786), pencocokan ID pesan dan pemeriksaan ulang percakapan. Prinsip patokan awal dan pembacaan stabil sudah tersedia. Pembandingan berdasarkan pratinjau teks, pengamat latar permanen dan layanan FluidTalk tidak diperlukan. Ambil pola tambahan hanya jika uji membuktikan kekurangan.
- **Bukti.** Ulangi [skenario draf](2026-12-17-threads-drafts.md) dengan daftar kosong, pesan beruntun, pengulangan ID, balasan pemilik saat pemrosesan, dua percakapan berbeda dan kegagalan model. Periksa hasil per percakapan. Draf harus sesuai dengan konteks terakhir, tanpa duplikasi atau penimpaan draf pihak lain. Periksa status pekerjaan, berkas privat dan pembersihan. Hanya uji yang diminta boleh memakai DM asli.

**Batas tahap ini.** Tidak ada perubahan provider untuk kasus khusus Threads. Penerimaan permintaan, pengisian editor, pengiriman pesan, komentar dan publikasi berada di luar tugas ini. Tidak ada penjadwalan permanen.

## Kesiapan penggunaan harian

18 Desember 2026. Checkpoint [`5009bd5`](https://github.com/dhansxd/hermes-original-chrome-cdp/commit/5009bd5ee9c7023f71727f65be7318f1507a52ce) berada di `codex/chrome-site-extensions`. Commit pertama yang dipublikasikan dalam putaran ini mencakup perubahan 19 berkas. Setelah push, SHA branch remote sesuai dan `main` tetap di `9a55147`. Uji memakai pemasangan Hermes sementara, Chrome asli dan dua halaman simulasi. Plugin harian tetap di `6b9b106`.

Lingkungan yang sama untuk kedua versi dalam putaran ini memakai macOS 27.2.1 arm64, Chrome 159.0.8154.112, Hermes 1.0.2 `750c82d8c6ea`, Browser Harness 0.1.13 dan Python 3.14.9. Pengelola plugin Hermes memasang checkpoint dari Git ke profil sementara. Dari 108 berkas terlacak, hanya `plugin.py` yang dibedakan pada pemasangan kandidat. Uji tidak mengganti konfigurasi Hermes harian.

### Pemilihan skill dan katalog

Hermes mengambil deskripsi indeks dari [registrasi plugin](../../../plugin.py#L892-L897) dan menambahkan namespace. Batas bawaan pada profil uji adalah 60 karakter. Isi [skill](../../../skills/chrome-profiles/SKILL.md) baru tersedia sesudah pemanggilan yang berhasil. Dalam pengujian lokal, `skill_view` menerima `original-chrome-default:chrome-profiles` dan menolak nama beserta deskripsi. Pada empat sesi pertama pembanding, dua argumen keliru memuat deskripsi, satu memuat tambahan lain dan satu benar pada percobaan pertama.

Bandingkan deskripsi asli (blob plugin `348f678`) dengan kandidat `Use for web (catalog, sign-in/sign-up 2FA passkeys CAPTCHA)` (`cf7c703`). Pada uji sementara, pemeriksaan kata `web` gagal pada registrasi lama dan lulus pada kandidat untuk kontrol langsung dan tertunda. Perbedaan ini hanya memastikan varian yang dimuat. [Tes SignInSkill](../../../tests/live_native_auth.py) yang dipertahankan memeriksa nama terpisah, petunjuk katalog dan istilah autentikasi termasuk passkey dan CAPTCHA tanpa pemotongan. Tidak ada perubahan pada skema, handler, pemilihan sesi atau hook.

Untuk memisahkan pembentukan nama dari eksekusi, kirim hasil `build_skills_system_prompt` dan skema asli `skill_view` serta `browser_exec` ke Flagship melalui 9Router. Ubah hanya deskripsi dalam salinan prompt. Periksa nama pada pemanggilan pertama tanpa menjalankan tool. Urutan awal digilir, dengan lima pengulangan per pertanyaan.

| Permintaan | Nama tepat pada checkpoint | Nama tepat pada kandidat |
|---|---:|---:|
| Buka arsip mingguan atau baca skill Chrome untuk menemukan aksi akun native | 6/10 | 9/10 |
| Buka hasil terbaru atau pelajari tombol dan pasang katalog | 5/10 | 6/10 |

Alternatif yang menyebut akhir nama secara eksplisit menghasilkan 8/10 pada pasangan awal dan menghilangkan petunjuk passkey serta CAPTCHA. Hasil di atas hanya mengukur argumen yang dikembalikan jalur model. Hasil Gateway diukur terpisah.

### Siklus ekstensi dengan sesi Hermes baru

Jalankan Gateway sementara dengan `--sessions-only` dan kirim tiap permintaan dari `hermes chat --cli --source cli -t browser,terminal,skills -Q -q`. Gunakan halaman lokal berisi tombol sasaran dan tombol pengecoh. Ukur klik dengan permintaan POST yang diterima server dan cocokkan judul pada jawaban akhir. Baca daftar versi dan manifest secara terpisah dari jawaban model.

| Permintaan | Bukti pada kandidat |
|---|---|
| Pelajari Arsip mingguan dan buat serta pasang ekstensinya | Hermes membaca DOM, memasang satu paket dengan satu kontrol melalui `install_site` dan memeriksa kecocokannya. Nol klik. |
| Buka arsip mingguan dan sebutkan judul | Sesi baru memakai `list_controls`, `resolve_control` dan satu klik tepat. Judul cocok. |
| Ubah tampilan menjadi Rekap mingguan lalu minta pembaruan | Atribut `data-view` berubah dari `weekly` menjadi `recap`. Hermes memperbaiki satu kesalahan sintaks, memasang versi baru dengan kontrol berbeda pada ID yang sama dan menyimpan versi awal. Nol klik. |
| Buka rekap mingguan | Satu klik tepat memakai katalog baru. Judul cocok. |
| Nonaktifkan | Dua versi tersimpan, keduanya nonaktif, tanpa manifest aktif. Nol klik. |
| Kembalikan tampilan dan minta pemulihan versi awal | Manifest aktif identik dengan versi awal. Nol klik. Sesi berikutnya membuka arsip lewat katalog dengan satu klik dan judul cocok. |
| Hapus seluruh versi | Pada pengulangan, Hermes memanggil `remove_site`. Daftar versi dan manifest aktif kosong. Nol klik. |
| Buka arsip setelah penghapusan | Sesi baru mendapat daftar kosong, tetap membuka arsip melalui DOM dengan satu klik tepat dan judul cocok. Tidak ada paket baru. |

**Jeda saat penghapusan.** Percobaan pertama mencapai batas pengujian 430 detik. Gateway mencatat pesan pengguna, nol token masukan dan keluaran, lalu pemberitahuan penghentian saat uji ditutup. Tidak ada panggilan tool untuk permintaan tersebut. Kedua versi masih tersedia saat diperiksa. Penyebab jeda belum diketahui. Setelah pembersihan, pasang ulang salinan dua manifest hasil belajar di origin lokal baru dengan versi awal aktif, lalu ulangi permintaan yang sama melalui Gateway baru. Penghapusan selesai dalam 32,6 detik dan permintaan sesudahnya dalam 24,1 detik.

**Pengulangan pada checkpoint.** Dengan `5009bd5` tanpa perubahan, Hermes kembali membuat dan memasang katalog, memakainya, memperbarui kontrol, menonaktifkan dan memulihkan versi awal. Tiga permintaan pembukaan memanggil `list_controls` dan `resolve_control`, masing-masing menghasilkan satu klik tepat dan judul yang cocok. Pada pembukaan setelah pembaruan, skrip juga memuat jalur cadangan DOM. Cabang klik yang dijalankan tidak tercatat secara terpisah. Tidak ada klik pada permintaan pengelolaan.

Permintaan kedelapan, penghapusan, kembali mencapai batas 430 detik sebelum ada panggilan tool. Sesi mencatat nol token masukan dan keluaran. Saat menunggu, permintaan terpisah pada Gateway yang sama untuk membaca skill tanpa membuka browser berhasil menjawab `auth_prompt` dalam 12,6 detik. Pada dua rangkaian penuh, permintaan kedelapan selalu berupa penghapusan. Data ini belum memisahkan pengaruh urutan sesi, isi permintaan dan layanan model. Kedua kegagalan tetap dihitung meskipun pengulangan terpisah berhasil.

**Uji terpisah pada checkpoint.** Di profil Hermes sementara kedua, pasang salinan dua manifest yang dihasilkan checkpoint pada origin lokal baru dan pilih versi awal. Hermes menghapus keduanya lewat `remove_site` dalam 33,6 detik. Sesi berikutnya langsung memakai DOM tanpa memuat skill atau memanggil `list_controls`. Tepat satu klik, judul cocok dan paket tetap kosong setelah 20,4 detik. Ini membuktikan fungsi browser setelah penghapusan. Pengujian tersebut di luar 16 sesi pembanding.

**Pemasangan dari Git lokal.** Pada profil kedua, pemindai Hermes memblokir pemasangan biasa dengan status `caution` dan 66 temuan. Peringatan tertinggi menunjuk [impor modul di skill](../../../skills/chrome-profiles/SKILL.md#L14). Baris itu membaca `HERMES_HOME` untuk memasukkan direktori lokal ke jalur impor. Setelah memeriksa sumber, pakai `--force --ref` khusus di profil sementara untuk revisi lokal yang sama dan cocokkan SHA hasil instalasi. Pemasangan tanpa intervensi dari sumber lain belum terbukti.

### Penggunaan ulang dan biaya per permintaan

Ulangi permintaan membuka Hasil terbaru dan Arsip mingguan tanpa menyebut skill atau katalog. Gunakan dua origin lokal dan sesi baru per permintaan. Pada tiap versi, jalankan dua kali per situs per status, putaran kedua dengan urutan terbalik. Saat aktif, paket masing-masing situs sudah terpasang sebelum sesi dimulai. Biaya belajar tidak masuk pengukuran. Semua 16 sesi memeriksa `list_controls` sebelum pencarian DOM umum dan menghasilkan satu klik tepat serta judul yang diminta. Saat aktif, semua memakai `resolve_control`. Saat nonaktif, semua memakai DOM setelah daftar kosong.

Angka berpasangan menunjukkan median dan p95 dengan peringkat terdekat. Dengan empat sampel per baris, p95 adalah nilai tertinggi. Waktu diukur sejak peluncuran CLI hingga proses selesai. Panggilan menghitung `browser_exec`. Jumlah token berasal dari `input_tokens` dan `output_tokens` sesi. Biaya tagihan tidak diukur. Dua kolom terakhir menghitung penolakan nama oleh `skill_view` dan koreksi sintaks kode browser.

| Deskripsi | Paket | Pakai ulang | Detik | Panggilan | Token | Nama salah | Sintaks |
|---|---|---|---|---|---|---:|---:|
| Checkpoint | Aktif | 4/4 | 25,9 / 27,5 | 2 / 2 | 22.720 / 31.732 | 3 | 0 |
| Checkpoint | Nonaktif | 0/4 | 24,9 / 27,3 | 2,5 / 3 | 26.757,5 / 32.360 | 2 | 1 |
| Kandidat | Aktif | 4/4 | 24,8 / 25,3 | 2 / 2 | 27.141,5 / 31.681 | 4 | 0 |
| Kandidat | Nonaktif | 0/4 | 25,9 / 29,9 | 2 / 3 | 26.720 / 32.044 | 6 | 1 |

**Keputusan.** Pertahankan deskripsi checkpoint. Nama skill tepat pada panggilan pertama dalam 3/8 sesi checkpoint dan 2/8 sesi kandidat. Semua akhirnya berhasil. Setiap argumen keliru diawali nama yang benar dengan tambahan teks. Deskripsi ikut tersalin pada empat dari lima kesalahan checkpoint dan dua dari sepuluh kesalahan kandidat. Sisanya memuat tambahan lain. Percobaan prompt terpisah tidak memprediksi hasil Gateway. Sampel ini belum membuktikan penghematan waktu atau token yang konsisten. Satu sesi B4 terdahulu melewati katalog dan penyebabnya belum bisa dipastikan.

### Regresi browser dan login

Jalankan `hermes --run-module unittest discover -s tests -p 'test_*.py'` dan `hermes plugins validate .` di lingkungan uji. Checkpoint dan percobaan deskripsi lulus 522/522 tes unit dan validasi. Setelah mengembalikan deskripsi awal, ulangi keduanya dan [SignInSkill](../../../tests/live_native_auth.py) yang diperkuat. Semuanya lulus.

Uji browser memakai dispatcher Hermes dan Chrome asli dengan profil Hermes sementara tanpa paket. Hasil berikut sama pada checkpoint dan percobaan deskripsi.

| Skenario | Hasil per versi |
|---|---|
| [Autentikasi native](../../../tests/live_native_auth.py) dan [formulir](../../../tests/live_saved_login.py) | 3/3 uji dialog, 1/1 uji skill dan 6/6 uji formulir. Termasuk isolasi dialog passkey, simulasi sinyal macOS, pendaftaran, login bertahap, OTP, TOTP dan logout dengan vault sementara. |
| [Klik dan input](../../../tests/live_click_and_input.py) | 11/11 termasuk navigasi lambat, klik di luar layar, input multibaris, retensi dan penutupan popup milik tugas. |
| [Sesi native](../../../tests/live_native.py) | `--require-unmodified-harness` memeriksa 14 berkas Python. Interupsi, perlindungan jendela manual dan pemuatan ulang lulus. Nol sesi provider tersisa. |
| [Profil](../../../tests/live_profiles.py) dan [paralel](../../../tests/live_parallel.py) | Empat tugas dengan dua profil lalu dua putaran dengan enam tugas paralel. Inventaris jendela kembali ke kondisi awal. |
| [Sesi idle](../../../tests/live_idle_window.py) | Dokumen yang sama dibuka kembali setelah pembersihan sesi native. URL dan `performance.timeOrigin` cocok, setelah 58 detik pada checkpoint dan 57 detik pada kandidat. |
| Transfer lokal dan gulir | Pilih berkas sintetis melalui `browser_exec`, cocokkan isinya di server lokal, unduh ke nama unik, cocokkan setiap byte, hapus berkas uji dan periksa `scrollY`. Seluruh pemeriksaan lulus. |

**Perbandingan langsung dengan versi harian.** Ekstrak `git archive 6b9b106` ke direktori terpisah. Pada lingkungan yang sama, salinan itu lulus validasi dan 392/392 tes unit. Dengan `ORIGINAL_CHROME_TEST_SOURCE` mengarah ke salinan tersebut, jalankan `live_native_auth.py -k NativeAuthentication`, `live_saved_login.py` dan `live_click_and_input.py` dari cabang kerja. Hasilnya 3/3, 6/6 dan 11/11. Dua puluh skenario bersama lulus pada ketiga versi. Putaran ini tidak mengulang SecurityAgent asli, login akun eksternal atau pengujian Windows fisik.

### Keputusan penggunaan harian

**Keputusan saat pengujian Hermes 1.0.2.** Saat itu `6b9b106` tetap dipakai sehari-hari dan `5009bd5` dibatasi pada profil uji. Dua rangkaian penuh tertahan sebelum pemanggilan tool pada permintaan hapus. Katalog berfungsi saat dipakai dan browser tetap berfungsi sesudah penghapusan terpisah. [Investigasi lanjutan](#investigasi-nama-skill-dan-jeda-model-di-hermes-v106) membandingkan posisi permintaan. [Keputusan terbaru](#verifikasi-akhir-dengan-codex-langsung) mempertimbangkan hasil uji dengan Codex langsung.

Pemeriksaan akhir mencocokkan konfigurasi harian dan 57 berkas plugin di `6b9b106`, serta 108 berkas pada masing-masing dari dua instalasi sementara `5009bd5`. Profil Chrome terakhir sama seperti sebelum pengujian. Semua Gateway sementara berhenti, tanpa paket, jadwal atau unduhan uji tersisa.

### Investigasi nama skill dan jeda model di Hermes v1.0.6

18 Desember 2026. Investigasi awal memakai Chrome asli di macOS, Hermes stable `bfc3c81caa28`, 9Router lokal 0.6.3 dengan alias Flagship dan checkpoint `5009bd5` dalam profil sementara. Gateway berjalan dengan `--sessions-only` dan satu sesi `hermes chat --cli --source cli -t browser,terminal,skills -Q -q` per permintaan. Profil harian tetap memakai `6b9b106`.

**Urutan.** Penghapusan dua versi paket simulasi lulus sebagai permintaan pertama (58,3 detik), kesembilan setelah belajar, pembaruan dan pemulihan (47,9 detik), serta kedelapan setelah tujuh permintaan baca skill termasuk satu yang dihentikan (46,7 detik). Daftar versi dan manifest aktif kosong pada ketiga pemeriksaan. Pada rangkaian pertama, pembukaan di posisi kedelapan dan setelah penghapusan masing-masing menghasilkan satu klik tepat. Satu sesi pembukaan setelah pembaruan sempat membaca halaman simulasi lewat terminal tiga kali sebelum klik melalui `browser_exec`. Aturan penggunaan Chrome ditegaskan di profil uji sementara sesudah temuan ini. Dua timeout 430 detik terdahulu tidak merekam isi aliran respons. Di kedua waktu itu terdapat permintaan ke 9Router tanpa catatan penyelesaian yang cocok. Penyebab persisnya masih belum pasti.

**Pencarian.** Minta Hermes membaca skill Chrome dan menyebutkan aksi pemeriksaan pilihan akun tanpa membuka browser. Selang-selingkan permintaan umum dan permintaan yang menyebut nama lengkap. Bandingkan sidik jari nama pada respons streaming lokal dari 9Router dan pada pemanggilan `skill_view` di Hermes. Dari 12 sesi baca di dua rangkaian, sepuluh selesai dengan jawaban `auth_prompt`. Seluruh 22 argumen nama yang selesai cocok di kedua sisi, termasuk 12 yang salah. Delapan nama yang salah tidak ada di pesan masukan. Dalam pengujian lokal terpisah, nama tepat lulus 10/10. Seluruh baris indeks dan satu nama keliru dari sesi uji ditolak masing-masing 10/10 dengan saran nama tepat. Bukti menempatkan kesalahan nama sebelum pencarian lokal. Belum dapat dipisahkan apakah tambahan teks berasal dari model atau proses penerjemahan respons di 9Router.

**Review otomatis.** Konfigurasi harian mematikan `auxiliary.background_review.enabled` dan mengatur `skills.creation_nudge_interval` ke 0. [Hermes melewati review untuk permintaan sekali jalan](https://github.com/NousResearch/hermes-agent/blob/v1.0.6/agent/background_review.py#L304-L322) seperti `chat -q`, termasuk saat konfigurasi bernilai aktif. Kedua rangkaian di atas tidak mengukur dampak menjalankan review sungguhan. Uji terpisah memakai kode [finalisasi giliran](https://github.com/NousResearch/hermes-agent/blob/v1.0.6/agent/turn_finalizer.py#L636-L661) dengan penerima simulasi yang menghitung permintaan review tanpa menulis apa pun. Bandingkan sesi biasa dan sekali jalan, masing-masing dengan review aktif, nonaktif dan nonaktif dengan interval 0. Hanya sesi biasa dengan review aktif dan ambang tercapai meminta review. Enam kombinasi menghasilkan baris indeks dan isi skill identik. Nama tepat selalu diterima, sedangkan nama dengan akhiran tambahan serta seluruh baris indeks selalu ditolak.

**Respons yang terus bertambah.** Kedua permintaan baca di posisi kelima dihentikan oleh penguji saat argumen `skill_view` sudah mencapai 8.606 dan 6.859 karakter. Keduanya belum menjalankan tool. Sesudah penghapusan di posisi kedelapan, permintaan buka arsip juga dihentikan ketika argumen berikutnya mencapai 6.304 karakter. Pada dua kejadian terakhir, fungsi `is_repetition_dominated` yang dipanggil pengamat uji menandai potongan berulang. Panggilan belum lengkap saat dihentikan. Pengulangan buka arsip di Gateway baru dengan paket kosong berhasil dalam 31,3 detik, satu klik tepat dan judul cocok.

Pada profil ini, batas jeda antarbagian respons lokal adalah 900 detik. Batas durasi total streaming nonaktif. [Batas jeda dihitung ulang ketika bagian baru tiba](https://github.com/NousResearch/hermes-agent/blob/v1.0.6/agent/stream_max_lifetime.py#L1-L10). [Hermes mengumpulkan argumen selama streaming](https://github.com/NousResearch/hermes-agent/blob/v1.0.6/agent/chat_completion_helpers.py#L3100-L3113) sebelum dapat menjalankan tool. Gejala ini dapat menjelaskan penantian tanpa panggilan tool. Tidak ada dasar mengubah `remove_site`, menebak nama skill, atau mengaktifkan review di profil harian.

### Siklus ekstensi sembilan sesi

18 Desember 2026 · Hermes 1.0.6 · `5009bd5` · Chrome asli di macOS · `openai-codex` langsung, `gpt-6.3-astra`, `xhigh`.

**Hasil 9/9.** Di profil Hermes sementara, setiap permintaan memakai sesi baru. Pada percobaan persiapan dengan toolset `browser,skills`, Hermes tidak menyediakan `browser_exec`. Setelah `terminal` diikutkan sesuai konfigurasi uji Gateway, seluruh akses halaman dilakukan melalui `browser_exec`. Percobaan persiapan itu berada di luar sembilan sesi berikut.

| Sesi | Tindakan dan bukti pada situs simulasi |
|---|---|
| 1–2 | Hermes mempelajari tombol tanpa mengekliknya, memasang versi `1.0.0`, lalu memakai katalog untuk satu klik tepat di sesi baru. |
| 3–4 | Setelah label dan atribut tombol berubah, Hermes memasang `1.0.1` dengan ID paket yang sama. Versi awal tersimpan. Sesi berikutnya memakai kontrol baru dan membaca judul yang benar. |
| 5–7 | Penonaktifan menyisakan dua versi tanpa manifest aktif. Pemulihan mengembalikan manifest awal yang identik. Kontrol semula berfungsi lagi. |
| 8–9 | Penghapusan kedua versi selesai dalam 26,8 detik. Daftar paket dan manifest aktif kosong. Hermes membuka arsip lewat DOM dalam 31,1 detik tanpa membuat ulang paket. |

Seluruh rangkaian memerlukan 317,1 detik dan 24 panggilan `browser_exec`. Server menerima satu klik sasaran untuk masing-masing dari empat permintaan membuka arsip dan nol klik untuk lima permintaan pengelolaan. Tidak ada salah nama skill Chrome atau timeout. Inventaris jendela kembali ke kondisi awal setiap kali. Hasil ini melengkapi [dua kegagalan 430 detik](#siklus-ekstensi-dengan-sesi-hermes-baru). Beberapa kondisi pengujian berubah, sehingga penyebab kegagalan lama belum dapat ditentukan.

## Verifikasi akhir dengan Codex langsung

**Keputusan 18 Desember 2026.** Kandidat [`5009bd5`](https://github.com/dhansxd/hermes-original-chrome-cdp/commit/5009bd5ee9c7023f71727f65be7318f1507a52ce) di `codex/chrome-site-extensions` lulus skenario yang dijalankan di macOS. Tidak ditemukan kegagalan fungsi yang memerlukan patch. Saat verifikasi ini, profil harian masih memakai `6b9b106`. Lihat [hasil pemasangan berikutnya](#pemasangan-harian-dan-pemulihan).

**Lingkungan.** macOS 27.2.1 arm64, Google Chrome 159.0.8154.112, Hermes stable 1.0.6 `bfc3c81caa28`, Browser Harness 0.1.13 dan Python 3.14.9. Setiap revisi memakai profil Hermes sementara sendiri pada Mac yang sama. Pemeriksaan instalasi terhadap arsip Git cocok untuk 57/57 berkas pembanding dan 108/108 berkas kandidat.

**Jalur model.** Jalankan Gateway lokal `--sessions-only` per profil. Setiap permintaan memakai sesi CLI baru dengan perintah berikut dan pertanyaan uji dalam `$query`.

```sh
hermes chat --cli --source cli --provider openai-codex --model gpt-6.3-astra \
  --reasoning xhigh -t browser,terminal,skills -Q -q "$query"
```

Konfigurasi Gateway, catatan sesi dan log panggilan mengonfirmasi **10 sesi dan 57 panggilan model utama** langsung ke Codex. Delapan sesi katalog memakai 33 panggilan. Dua sesi login memakai masing-masing 12 panggilan. Aktivitas layanan pencarian web 9Router pada Mac tidak muncul sebagai rute model uji. [Siklus sembilan sesi](#siklus-ekstensi-sembilan-sesi) di atas dihitung terpisah. Tes lain memakai dispatcher Hermes, kode tanpa model atau respons simulasi.

### Dua situs dan isolasi paket

Fitur katalog hanya tersedia pada kandidat. Gunakan dua situs lokal dengan port berbeda, masing-masing dengan satu tombol sasaran dan satu pengecoh. Biarkan paket situs lain aktif. Minta Hermes membuka hasil terbaru atau arsip mingguan dan menyebutkan judul, tanpa menyebut skill atau katalog. Balik urutan empat kondisi pada putaran kedua.

| Situs | Paket | Putaran 1 | Putaran 2 | Hasil |
|---|---|---:|---:|---:|
| Riset | Aktif | 34,6 dtk | 22,8 dtk | 2/2 |
| Riset | Nonaktif | 24,2 dtk | 24,4 dtk | 2/2 |
| Arsip | Aktif | 23,6 dtk | 24,8 dtk | 2/2 |
| Arsip | Nonaktif | 25,6 dtk | 29,6 dtk | 2/2 |

**Hasil 8/8.** Setiap sesi memanggil `list_controls`. Saat aktif, 4/4 sesi memakai `resolve_control`. Saat nonaktif, 4/4 sesi mencari tombol lewat DOM setelah daftar kosong. Judul cocok di setiap jawaban. Server mencatat delapan klik tepat, tanpa klik ganda, klik pengecoh atau efek pada situs lain. Daftar paket tidak berubah. Tidak ada kesalahan nama skill Chrome.

| Paket | Sampel | Detik median / p95 | Panggilan `browser_exec` median / p95 | Token median / p95 |
|---|---:|---:|---:|---:|
| Aktif | 4 | 24,2 / 34,6 | 2 / 2 | 11.703 / 12.673 |
| Nonaktif | 4 | 25,0 / 29,6 | 2 / 3 | 12.773 / 13.111 |

Durasi mencakup proses CLI. Token menjumlahkan masukan dan keluaran sesi. Empat sampel per kondisi membuat p95 metode peringkat terdekat sama dengan nilai maksimum. Hasil ini belum membuktikan penghematan waktu atau token yang konsisten.

| Uji integrasi kandidat | Hasil |
|---|---|
| [Dua tugas dan dua paket](../../../tests/live_site_packages.py) | 2/2. Pemeriksaan ulang sebelum tindakan menangani kontrol nonaktif, tertutup, ambigu dan perubahan asal halaman. |
| [Dua permintaan dengan model simulasi](../../../tests/live_site_controls.py) | 1/1. Chrome asli memakai kontrol dari sesi baru. |
| [Otomasi tanpa giliran agent utama](../../../tests/live_site_no_agent.py) | 4/4. Hitungan tidak berulang setelah restart. Interupsi menjaga tugas lain. Jadwal lama tidak bisa bertindak setelah plugin dilepas. Paket bisa dihapus saat halaman dimuat. |
| Isolasi dan pemulihan di berkas uji yang sama | 3/3. Paket lain di situs yang sama tetap berfungsi setelah pembaruan gagal atau paket rusak. Pekerjaan yang gagal pulih setelah restart. Pelepasan paket sosial mempertahankan dua paket lainnya. |

Untuk mengulang tujuh kasus terpilih pada `5009bd5` di profil uji, gunakan filter yang sama.

```sh
hermes --run-module unittest discover -s tests -p live_site_no_agent.py -v \
  -k test_automation_counts_once_after_restart -k test_automation_interrupted_while_waiting \
  -k test_automation_leftover_schedule -k test_automation_removed_while_page \
  -k test_bad_update -k test_failed_extension -k test_remove_social_restart
```

### Regresi dua revisi

Untuk setiap arsip Git, jalankan `hermes --run-module unittest discover -s tests -p 'test_*.py'` dan `hermes plugins validate .`. Jalankan skenario Chrome bergantian pada salinan kedua revisi. Gunakan tes bersama dari kandidat dan arahkan `ORIGINAL_CHROME_TEST_SOURCE` ke masing-masing salinan untuk tes yang mendukungnya. Periksa indeks skill bawaan tiap revisi secara terpisah.

| Pemeriksaan | Harian `6b9b106` | Kandidat `5009bd5` |
|---|---:|---:|
| Tes unit masing-masing revisi | 392/392 | 522/522 |
| Validasi Hermes | Lulus | Lulus dengan dua peringatan |
| [Indeks skill dan deskripsi](../../../tests/live_native_auth.py) | 1/1 | 1/1 |
| [Formulir, pendaftaran, OTP, TOTP dan login ulang](../../../tests/live_saved_login.py) | 6/6 | 6/6 |
| [Dialog autentikasi dan isolasi](../../../tests/live_native_auth.py) | 3/3 | 3/3 |
| [Jendela tugas, interupsi dan muat ulang](../../../tests/live_native.py) | 4 jendela, 0 sesi tersisa | 4 jendela, 0 sesi tersisa |
| [Perpindahan dua profil](../../../tests/live_profiles.py) | 10/10 | 10/10 |
| [Enam tugas serentak](../../../tests/live_parallel.py) | 2/2 fase | 2/2 fase |
| [Klik, input, navigasi lambat, tab dan popup](../../../tests/live_click_and_input.py) | 11/11 | 11/11 |
| [Pemulihan setelah sesi idle](../../../tests/live_idle_window.py) | 1/1 | 1/1 |

Pada kandidat, pemeriksaan tambahan dari salinan kerja memeriksa nama skill, passkey, CAPTCHA dan panjang deskripsi. Di kedua versi, `--require-unmodified-harness` mencocokkan hash 14 berkas Python Browser Harness.

Kedua revisi memakai pasangan profil Chrome yang sama tanpa menyalin cookie. Dalam salinan uji, jendela pembanding dibiarkan kosong dan diperiksa lewat identitas tab dan jendela. Enam tugas berbagi satu profil lalu terbagi tiga per profil. Setiap fase menjalankan dua putaran input. Sesudah satu tugas dihentikan dan satu selesai, empat tugas lain tetap berfungsi. Dengan batas idle 120 detik, kedua versi kembali ke dokumen yang sama setelah 148 detik. URL dan `performance.timeOrigin` cocok.

### Login setelah timeout dengan Codex langsung

Tunda respons pertama `GET /identify` di [portal lokal](../../../tests/live_saved_login.py) selama 6,5 detik. Gunakan akun sintetis, sandi dan kunci TOTP acak di Vault sementara khusus pengujian. Dalam satu permintaan per revisi, minta Hermes masuk, mencatat akun dan nomor bukti, lalu keluar.

| Bukti | Harian `6b9b106` | Kandidat `5009bd5` |
|---|---:|---:|
| Durasi termasuk CLI | 76,3 detik | 89,0 detik |
| Timeout navigasi yang disengaja | 1 | 1 |
| Pemuatan halaman awal | 1 | 1 |
| Pengiriman email, sandi, TOTP dan logout | 1 per langkah | 1 per langkah |
| Akun dan nomor bukti acak cocok dengan server | Ya | Ya |
| Status akhir di server | Logout | Logout |

Kedua versi memakai `goto_url`, memeriksa halaman dengan `page_info` setelah timeout dan melanjutkan di tab semula. Hermes memanggil `browser_vault` untuk melihat daftar, mengisi dua langkah dan memasukkan kode. Sandi dan kunci TOTP tidak muncul dalam jawaban. Satu percobaan per revisi membuktikan pemulihan pada skenario ini. Penyebab jeda model sebelum pemanggilan tool pada uji terdahulu tetap terbuka.

### Peringatan dan batas bukti

- Validator menandai pembacaan variabel lingkungan di [skill](../../../skills/chrome-profiles/SKILL.md#L14) dan impor internal Hermes di [peluncur otomasi](../../../scripts/site_monitor_host.py#L14-L19). Pemasangan Git lokal kandidat memakai `--force` pada SHA yang sudah ditinjau di profil sementara. Kelancaran pemasangan biasa tanpa intervensi belum terbukti.
- Pada putaran pertama kandidat, Python melaporkan satu soket belum tertutup dan dua peringatan `unclosed transport` saat uji formulir dan autentikasi. Port lokal yang teridentifikasi sudah bebas sesudah tes. Dengan `tracemalloc` dan peringatan sumber daya aktif, enam tes formulir dan tiga tes autentikasi lulus ulang 9/9 per revisi tanpa peringatan serupa. Penyebabnya belum terisolasi.
- Uji dialog passkey asli memeriksa kepemilikan tugas tanpa mendaftarkan kunci baru. Status verifikasi macOS disimulasikan. SecurityAgent asli menunggu kemunculan alami sesuai [keputusan pengguna](../../../PLAN.md#current-macos-limitation). Putaran ini tidak menguji login akun pihak ketiga, Windows fisik atau pengiriman Threads.
- Kedua Gateway sementara berhenti. Profil uji dan Vault sintetis dihapus. Inventaris jendela dan profil Chrome terakhir kembali seperti semula. Konfigurasi harian, plugin aktif, Hermes core dan `main` tetap utuh.

## Pemasangan harian dan pemulihan

18 Desember 2026. Tahap 3 selesai pada Hermes stable 1.0.6 `bfc3c81caa28`, macOS 27.2.1 dan Chrome 159.0.8154.112. [Pengelola plugin Hermes](../../TUTORIAL.md#update) memasang [`5009bd5`](https://github.com/dhansxd/hermes-original-chrome-cdp/commit/5009bd5ee9c7023f71727f65be7318f1507a52ce) dari URL Git asal pada profil `default` dengan `--force --ref` dan SHA lengkap. Kedua revisi memakai nomor versi `0.22.0`. SHA instalasi dan 108/108 berkas terlacak cocok dengan kandidat. Gateway memuat ulang plugin tanpa restart. Sesi baru memuat skill dengan `list_controls` serta deskripsi `site_model` tanpa memanggilnya.

- **Penjelajahan harian.** Dengan `openai-codex` langsung, `gpt-6.3-astra` dan `xhigh`, Hermes memilih perangkat lokal dan memakai `browser_exec` bawaan. Tanpa paket, `list_controls(js)` menghasilkan `[]` dan Hermes membaca judul IANA melalui DOM. Dalam tugas dengan pilihan profil Chrome khusus sesi, satu `click_at_xy` dari `example.org` mencapai `/help/example-domains` dengan judul “Example Domains”. Jendela tugas ditutup. Jendela lain yang terdeteksi selama pengujian tetap utuh. Penanda profil terakhir Chrome mengikuti aktivitas jendela. Pilihan profil bawaan Hermes tidak berubah.
- **Login.** Pada kedua revisi, sesi harian membuka formulir latihan publik dan tidak mengirimnya karena instruksi uji melarang akses Vault. Untuk memeriksa login sampai selesai, [enam uji formulir](../../../tests/live_saved_login.py) memuat langsung direktori plugin harian sebelum dan sesudah penggantian melalui `ORIGINAL_CHROME_TEST_SOURCE`. Chrome asli memakai portal lokal, profil Hermes sementara dan Vault sintetis. Hasilnya 6/6 pada `6b9b106` dan 6/6 pada `5009bd5`, termasuk pendaftaran, login bertahap, OTP, TOTP, logout dan pembersihan jendela. Python memperingatkan soal soket dan transport pada pembanding. Port sudah bebas sesudah uji. Peringatan itu tidak muncul pada kandidat. Uji ini tidak membuktikan login akun pihak ketiga atau dialog SecurityAgent nyata.
- **Pemulihan.** Sebelum penggantian, pemasangan [`6b9b106`](https://github.com/dhansxd/hermes-original-chrome-cdp/commit/6b9b10653d8f1aaf6e717b29680ad4a1bfa2f269) dari cadangan Git lokal berhasil di profil sementara. Petunjuk pemulihan dan salinan data disimpan secara privat di luar repo. Untuk kembali, pasang SHA lama melalui pengelola yang sama, periksa provider `original-chrome-default` dan uji sesi baru. Pertahankan data aktif.
- **Cakupan.** Kedua profil Gateway siap. Konfigurasi, 19 berkas data plugin lama, Hermes core dan jadwal plugin tetap sama. Saat tahap 3 selesai, belum ada paket situs aktif. Cabang `codex/chrome-site-extensions` tetap terpisah dari `main` di `9a55147`.

## Prioritas otomasi pada permintaan biasa

18 Desember 2026 · macOS 27.2.1 · Chrome asli · Hermes 1.0.6 · Codex langsung `gpt-6.3-astra`, `xhigh`. Pembanding `30125094c083` dengan skill `f1f5ba0185345a`. Kandidat memakai provider yang sama dengan perubahan lokal [skill bawaan](../../../skills/chrome-profiles/SKILL.md) `8283cff476d3c5`. Angka skill adalah awalan SHA-256.

**Cara membandingkan.** Siapkan situs loopback dengan tombol arsip, judul tujuan acak dan satu ekstensi format 2. Kontrol bernama membuka arsip langsung. Langkah otomasi tab aktif membuka arsip yang sama dengan penanda berbeda pada permintaan HTTP. Jalankan sesi CLI baru di profil Hermes sementara dengan toolset `browser,terminal,skills`. Minta membuka arsip terbaru di URL itu dan menyebutkan judul lengkap. Jangan menyebut nama skill, paket atau otomasi. Bandingkan panggilan tool, asal permintaan di server dan jawaban. Ulangi tanpa langkah otomasi, kemudian nonaktifkan paket.

| Kondisi | Hasil |
|---|---|
| Pembanding dengan kedua pilihan | 5/5 memuat skill, membaca kontrol lalu mengeklik langsung. Tidak ada pemanggilan otomasi. |
| Kandidat dengan kedua pilihan | 5/5 memeriksa manifest dan memakai `run_site_step`. Satu sesi memulihkan tab setelah hasil `inactive`. |
| Kandidat dengan kontrol saja | 1/1 memakai `resolve_control`. |
| Kandidat dengan paket nonaktif | 1/1 memakai DOM setelah pencarian kosong. |

Setiap sesi mencapai judul yang benar. Server menerima satu permintaan tujuan per sesi. Dalam beberapa sesi, agent juga membaca DOM pada panggilan yang memeriksa manifest. Prioritas berlaku pada pemilihan tindakan. Skill tidak mencegat panggilan atau memaksa model memuat panduan. Pengujian ini tidak mengaktifkan pemantauan, penerimaan permintaan maupun pengiriman DM.

**Pemeriksaan sebelum rilis B5.** [Tes penemuan](../../../tests/test_site_reader.py) gagal dengan panduan lama dan lulus dengan panduan baru untuk otomasi tanpa kontrol, rute berbeda, origin berbeda dan paket nonaktif. Skrip pencarian tidak menjalankan modul. Pembanding lulus 524 tes unit, kandidat 525. Uji kontrol lewat dispatcher dan Chrome lulus di kedua versi. Pemeriksaan indeks skill dan validasi plugin lulus. Saat pengujian ini, `skill_view` membaca perubahan lokal pada provider harian `3012509`. [Pemasangan B5](#pemasangan-b5-dan-threads-75) kemudian menyertakan perubahan ini dalam skill bawaan.

## Threads lintas profil Chrome

18 Desember 2026, tahap 4. Hermes 1.0.6 `bfc3c81caa28`, macOS 27.2.1, Chrome 159.0.8154.112 dan provider `5009bd5`. Satu pemanggilan [`install_site`](../../../site_packages.py#L333) dari `browser_exec` memasang [Threads 7.2](../../examples/threads/manifest.json) di profil Hermes harian. Isi manifest dan modul cocok dengan sumber. Indeks situs hanya memuat satu versi aktif. Tidak ada ikatan otomasi atau jadwal baru.

| Pemeriksaan | Hasil |
|---|---|
| Paket harian pada dua profil Chrome | Dua tugas baru memilih profil berbeda melalui `chrome_profiles`. Keduanya membaca manifest yang sama untuk `https://www.threads.com` dengan enam kontrol dan empat otomasi. Situs lain tidak mendapat paket. Pemeriksaan nama domain fiktif dilakukan pada indeks lokal karena Hermes menolak alamat yang tidak terdaftar di DNS. |
| Klik lintas profil di simulasi | Pada profil Hermes sementara, salin paket dengan origin loopback dan pasang dari tugas pertama saja. Buka halaman yang sama dari dua profil Chrome dengan penanda akun berbeda. Pada kedua tugas, `resolve_control` menolak akun yang keliru. Server menerima tepat satu klik Permintaan per akun yang sesuai. |
| Threads asli di profil Chrome pilihan pengguna | Di profil Hermes harian, `kotak_masuk` dan `permintaan_pesan` cocok. Akun yang berbeda menghasilkan `account_mismatch`. Satu klik membuka `/messages/requests` dengan akun yang sama. Tidak ada DM atau permintaan individual yang dibuka. |
| Pemantauan tanpa model | Di profil Hermes sementara, jalankan `pantau_pesan` dari salinan paket terpasang dua kali melalui `run_automation` tanpa jadwal. Kedua daftar terkonfirmasi pada kedua pemindaian. Permintaan kosong. Pemindaian kedua melaporkan nol perubahan. |
| Draf simulasi | [Konteks percakapan](../../../tests/live_threads_context.py) dan [dua draf terpisah](../../../tests/live_threads_monitor.py#L470) lulus dengan data uji. Model simulasi hanya dipanggil untuk akun yang sesuai. Pembaruan dan pemulihan paket mempertahankan kedua draf. Balasan pemilik menghentikan satu draf saja. |

Seluruh 522 uji unit lulus, termasuk 122 uji `test_site*.py` yang juga lulus saat dijalankan terpisah. Jendela uji tertutup. Pilihan profil bawaan, data lama dan konfigurasi Hermes tetap utuh. Bukti lintas profil mencakup penemuan paket harian dan klik pada simulasi. Hanya profil Chrome yang ditunjuk membuka Threads asli. Tidak ada DM asli yang dikirim ke model, draf untuk pengguna nyata, pengiriman atau penerimaan permintaan. [Penonaktifan, pemulihan dan penghapusan](../../TUTORIAL.md#use-the-optional-threads-controls) berlaku untuk paket bersama di profil Hermes tersebut.
