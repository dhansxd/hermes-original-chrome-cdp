# Rencana implementasi fondasi ekstensi situs

> **Riwayat F1–F7.** Tanda centang di sini berlaku untuk skenario dan revisi yang tercatat. Untuk pekerjaan berikutnya gunakan [checklist PRD](../specs/2026-12-16-site-extensions-design.md#7-urutan-implementasi-dan-syarat-lulus) dan [rencana verifikasi browser](2026-12-17-browser-first.md). Lihat [hasil A3 untuk dialog akun nyata](2026-12-17-browser-first.md#passkey-dalam-satu-giliran-hermes).

**Tujuan** — Membuktikan satu versi plugin dapat menerima, memakai dan melepas ekstensi situs yang menyediakan kontrol langsung, otomasi kode atau otomasi dengan LLM.

**Arsitektur** — Pertahankan provider Chrome dan operasi native. Perluas pengelola katalog lokal agar mengenali kontrol bernama dan kode pekerjaan opsional. Jalankan pekerjaan yang dipilih lewat Hermes, dengan riwayat di luar paket.

**Teknologi** — Python, JSON, SQLite, Hermes, Browser Harness dan Chrome asli melalui CDP. Gunakan pustaka dan perangkat uji yang tersedia di repo.

**Spesifikasi** — [PRD](../specs/2026-12-16-site-extensions-design.md) · [Audit riwayat](../../SITE-PACKAGES-REVIEW.md#riwayat-tindakan-dapat-tertukar) · [Kontrak provider](../../../PLAN.md#site-extensions-experiment)

## Batas pekerjaan

- Gunakan `codex/chrome-site-extensions`. Pembanding provider ialah `6b9b106`, pembanding kode eksperimen ialah `1d97dbe`. Pertahankan registrasi, handler dan schema native. Jangan mengubah core Hermes, Browser Harness, 9Router, profil default atau cabang lama.
- Gunakan profil Hermes sementara, halaman loopback dan data sintetis. Lindungi tab manual, tab tugas lain dan retensi yang diminta. Tidak ada pembuatan konten nyata, pengiriman eksternal atau penyalinan cookie.
- Pada F1–F7, Hermes menyusun katalog uji tanpa memasang proyek luar atau merekam klik. Untuk paket situs berikutnya, [nilai bagian yang dapat diadaptasi per tugas](../specs/2026-12-16-site-extensions-design.md#adaptasi-dari-repositori-lain).
- Nama fungsi pada tahap yang masih tertunda adalah usulan antarmuka. Pertahankan pemanggilan format 1 yang sudah dipakai untuk membaca katalog. Setiap tahap memuat pengujian gagal, perubahan terkecil, uji ulang dan pemeriksaan regresi.

## Perbaikan dari pemakaian harian

Temuan dari penggunaan Hermes sehari-hari dicatat di `codex/chrome-site-extensions` bersama pekerjaan F3–F7. Perbaikan login berlaku untuk semua situs dan tidak menjadi prasyarat F3.

### Login ChatGPT lewat Google pada 16 Desember 2026

**Status 16 Desember.** Waktu tunggu dan panduan diperbaiki di `fa89834`. Keputusan model pada dialog nyata masih perlu diamati. Pada sesi awal, login berhasil di tab semula. Pengguna perlu mengingatkan Hermes agar melanjutkan verifikasi otomatis. Hermes meminta bantuan **sebelum** terjadi timeout. Memperbaiki waktu tunggu saja belum menyelesaikan masalah itu.

**Bukti sesi.** Riwayat Hermes profil default pukul 16:53:31–17:03:56 WIB, plugin 0.22.0 (`6b9b106`). Durasi dari permintaan sampai laporan berhasil sekitar 4 menit 8 detik.

| Waktu WIB | Kejadian |
|---|---|
| 16:54:15–16:55:38 | Pengguna meminta login ChatGPT melalui Google. Hermes memilih passkey. |
| 16:55:49–16:55:54 | Plugin melaporkan `device_verification` dengan `scope=tab` dan `user_action_required`. Hermes langsung meminta pengguna melakukan verifikasi di Mac. |
| 16:56:04 | Panggilan `chrome_profiles` dengan `action=auth_prompt` dan `wait_for_verification=true` berakhir setelah 10 detik dengan `consent_deadline` pada fase `accessibility`. Panggilan ini tidak membawa kredensial. `agent.log`, `errors.log` dan `gateway.error.log` mencatat satu kejadian yang sama. |
| 16:56:08–16:56:57 | `browser_exec` masih bisa membaca halaman verifikasi. Hermes menunggu jawaban melalui `clarify` selama 44,38 detik. Pengguna meminta Hermes melanjutkan. |
| 16:57:22–16:57:59 | Referensi layanan Keychain baru muncul dalam hasil `session_search`. Hermes memeriksa kembali pilihan passkey, lalu menerima `verification_submitted` pada tab yang sama. |
| 16:58:17–16:58:23 | Hermes memeriksa akun di halaman ChatGPT, kemudian melaporkan login berhasil. |

**Simulasi terpisah.** Pada `6b9b106` dan `1fc2a87`, seluruh 12 tes tunggu lama lulus. Dengan jam tiruan dan dialog yang tetap terbuka, pemeriksaan 85 ms yang dimulai pada detik ke-9,945 melewati batas 10 detik dan menghasilkan error yang sama. Simulasi 80, 90 dan 100 ms mengembalikan status dialog. Log sesi tidak mencatat durasi setiap pemeriksaan sehingga penyebab persis timeout tersebut belum terbukti.

**Hasil perbaikan di cabang eksperimen**

- [x] **Panduan agent.** [Skill Chrome](../../../skills/chrome-profiles/SKILL.md#L77-L83) dan [deskripsi alat](../../../plugin.py#L965) meminta Hermes memeriksa konteks, halaman dan langkah yang tersedia sebelum meminta bantuan. Gunakan sumber yang sesuai dan sudah diizinkan dalam tugas sebelum menunggu. [Tes registrasi Hermes](../../../tests/live_native_auth.py#L16) gagal pada dua sumber panduan lama dan lulus pada kandidat. Tes membaca panduan yang dimuat melalui `skill_view` dan registrasi alat.
- [x] **Referensi Keychain.** Nama layanan baru terlihat setelah pencarian riwayat pada sesi tersebut. Skill menjelaskan parameter. [Plugin](../../../plugin.py#L534) meneruskan nilai dari panggilan itu dan [pembaca](../../../native_auth.py#L534) tidak memilih layanan bawaan. Riwayat saja tidak memberi izin. Pada `6b9b106` dan kandidat, tiga sesi provider simulasi yang terpisah diuji berurutan. Tanpa referensi, tidak ada pembacaan atau penekanan tombol. Dengan referensi tiruan, satu pembacaan dan satu konfirmasi menghasilkan `verification_submitted`. Sesi tanpa referensi berikutnya kembali menghasilkan nol pembacaan dan nol konfirmasi.
- [x] **Waktu tunggu.** [Tes 85 ms](../../../tests/test_auth_prompt.py#L1615) dan kasus pembacaan terakhir yang mendadak melambat gagal pada kode awal. [Perulangan](../../../native_auth.py#L572) sekarang memperhitungkan durasi pembacaan sebelumnya. Pada 85 ms, pemeriksaan ke-17 selesai pada detik ke-9,445. Hasilnya tetap `user_action_required` tanpa pemeriksaan ke-18 yang melewati batas 10 detik. Hasil 80, 90 dan 100 ms tetap sama. Bila waktu habis saat membaca, hasil tidak menyatakan dialog tertutup. Periksa halaman semula bila masih dimiliki tanpa mengulang tindakan. Kegagalan Accessibility lebih awal tetap dilaporkan.
- [x] **Pemakaian nyata.** Pada [uji A3 di Google](2026-12-17-browser-first.md#passkey-dalam-satu-giliran-hermes), Hermes menuntaskan autentikasi ulang dalam satu giliran dengan izin Keychain pada permintaan awal. Model melanjutkan setelah `user_action_required` di tab asal. Uji ini tidak mengulangi timeout sesi ChatGPT atau dialog SecurityAgent terpisah.

Pada lingkungan uji F3, validasi dan 392 tes provider `6b9b106` lulus. Kandidat `fa89834` lulus validasi dan 492 unit, termasuk 140 tes dialog dan 94 tes situs. Semua 57 berkas terlacak pada instalasi default tetap sama dengan `6b9b106`. Tidak ada tambahan modul Python di direktori utama instalasi.

## Urutan dan lokasi kerja

| Tahap | Hasil mandiri | Lokasi utama |
|---|---|---|
| [F1](#f1-riwayat-terpisah) | Identitas situs dan efek stabil | `site_observer.py`, `tests/fixtures/sites/sosial/automation.py` |
| [F2](#f2-pembacaan-terjadwal-tanpa-agent) | Pemeriksaan terjadwal tanpa model yang bisa melanjutkan riwayat | `site_runner.py`, `scripts/site_monitor_host.py`, `site_observer.py` |
| [F3](#f3-siklus-hidup-paket) | Pengelolaan paket per profil | `site_packages.py` |
| [F4](#f4-kontrol-siap-pakai) | Akses langsung dari permintaan biasa | `site_reader.py`, `skills/chrome-profiles/SKILL.md`, `plugin.py` |
| [F5](#f5-otomasi-kode) | Kode berjalan dengan nol panggilan model | `site_runner.py`, ekstensi uji |
| [F6](#f6-model-opsional) | Model dipakai hanya pada langkah yang relevan | `site_runner.py`, akses model Hermes |
| [F7](#f7-pelepasan-dan-regresi) | Provider bebas logika sosial permanen | `site_model.py`, `site_runner.py`, `tests/fixtures/sites/sosial/` |

F1–F7 sudah diuji pada simulasi lokal. Lihat [hasil pelepasan paket](#hasil-uji-f7). Pertahankan batas pemicu F2 dan catatan percobaan ulang model F6. Tahap 0–6 dalam catatan lama adalah pembanding historis.

## F1 Riwayat terpisah

**Tujuan** — Satu kejadian yang sudah ditangani di situs A tetap dikenali sesudah paket diperbarui atau diganti. Situs B membentuk riwayat sendiri, sekalipun ID paket, akun, sasaran dan jadwalnya sama.

- [x] Simpan [kasus publikasi dan komentar](../../../tests/test_site_publishing.py) serta [kasus sebagian grup DM](../../../tests/test_site_actions.py) sebagai regresi. Uji perubahan versi, paket, rute, origin, pekerjaan bersamaan dan koneksi putus setelah klik.
- [x] Jalankan kasus baru di salinan sementara `1d97dbe` sebelum perbaikan. Dua contoh awal menghasilkan `verified` ketika yang diharapkan `unbound` dan `already_handled`. Versi lengkap dari 13 tes regresi baru juga gagal pada pembanding.
- [x] Gunakan [satu definisi identitas](../../../site_observer.py#L16) untuk pengamatan, pemeriksaan sebelum klik, pencatatan niat dan rekonsiliasi di [pelaksana](../../../tests/fixtures/sites/sosial/automation.py#L177).
- [x] Pisahkan posisi baca tiap daftar dari bukti tindakan. Format 1 menggunakan origin lengkap dari halaman yang cocok, akun dan jenis operasi. Sasaran dan kejadian membedakan efek. Hanya posisi baca yang juga bergantung pada ID katalog dan rute. Versi, ID job dan nama berkas tidak memecah bukti tindakan.
- [x] Uji [migrasi riwayat lama](../../../tests/test_site_observer.py) dengan bukti lengkap, riwayat meragukan, laporan milik pekerjaan lain dan konflik transaksi.
- [x] Jalankan ulang [skenario audit](../../SITE-PACKAGES-REVIEW.md#riwayat-tindakan-dapat-tertukar) melalui [Chrome asli](../../../tests/live_site_publishing.py#L134) dengan sesi terpisah dan penghitung di dua server lokal.

**Migrasi.** Pengamatan pertama memeriksa kaitan laporan lama dengan pekerjaan dan lingkungan asal. Semua versi katalog yang tersimpan harus lolos pemeriksaan integritas dan menunjuk satu origin, rute dan jenis operasi yang sama. Satu transaksi SQLite memindahkan ikatan pekerjaan, batas daftar, entri dan bukti tindakan termasuk yang belum pasti. Konflik membatalkan seluruh pemindahan. Data yang asalnya ambigu tetap tersimpan. Ikatan lama menghasilkan `binding_changed`. Tindakan yang mungkin berulang dapat menghasilkan `held` meski paket sudah diganti. Hasil belum pasti menahan sasaran yang sama sampai ada bukti. Tidak ada pengulangan otomatis untuk mencari bukti.

**Batas.** Hasil ini berlaku untuk profil Hermes dengan penyimpanan bersama serta simulasi format 1. Pengujian lintas situs memasok identitas cron melalui perangkat uji. Pengujian penjadwal asli dilakukan terpisah. F1 belum membuktikan eksekusi `no_agent` atau pengiriman di situs publik.

### Hasil uji F1

16 Desember 2026 · macOS 27.2.1 arm64 · Chrome 159.0.8154.107 · Hermes 1.0.2 · Python 3.14.9 · profil uji sementara · kandidat `5d54880` di atas `dcbdb04`. Kode eksperimen sebelum F1 identik dengan `1d97dbe`. Tidak ada pengiriman ke situs publik.

| Pemeriksaan | Pembanding `1d97dbe` | Kandidat `5d54880` |
|---|---|---|
| Validasi plugin dan unit bawaan | Lulus, 461 unit termasuk 66 tes situs | Lulus, 474 unit termasuk 79 tes situs |
| 13 tes unit baru dijalankan di kedua versi | 13 gagal | 13 lulus |
| Dua pekerjaan memakai katalog berbeda untuk satu jadwal | Dua klik | Satu klik per percobaan, lulus 30 kali |
| Lima sesi Chrome, dua origin, satu waktu jadwal | Salinan A mengklik lagi. B memakai bukti A dan membalas komentar lama. | A dan B masing-masing satu klik publikasi. B baru mengklik sesudah pekerjaan baru membaca B. Nol komentar dan nol panggilan model. |
| `live_site_actions.py` | 2 lulus | 2 lulus |
| `live_site_publishing.py` | 4 lulus dengan tes bawaan. Uji lintas situs tambahan gagal. | 5 lulus termasuk uji lintas situs |

Pada kedua revisi, 580 percobaan permintaan dan DM mencatat 240 klik, 180 bukti, 120 hasil tertahan dan 240 panggilan draf ke model simulasi. Sebanyak 900 percobaan komentar dan publikasi mencatat 380 klik, 220 bukti, 220 hasil tertahan dan 300 panggilan draf simulasi. Kedua rangkaian percobaan tersebut tidak memanggil model utama. Pengujian penjadwal terpisah memakai model terprogram, dengan tiga publikasi, satu komentar dan satu balasan DM. Semua pemeriksaan pembersihan melaporkan nol jendela tugas tersisa.

Uji lintas versi memakai basis data sementara yang dibuat oleh `1d97dbe`. Kandidat mengenali satu publikasi selesai dan memulihkan bukti satu publikasi terputus tanpa mengirim ulang. Dua komentar lama tidak terhitung lagi. Satu komentar yang belum dibalas masih bisa ditangani.

Validasi dan 392 tes provider `6b9b106` lulus. Semua 57 berkas terlacak di instalasi default identik dengan pembanding dan tidak ada modul Python tambahan di direktori utama. Peringatan manifest plugin WhatsApp lain muncul di kedua versi.

## F2 Pembacaan terjadwal tanpa agent

**Risiko teknis** — Pada Hermes `750c82d8c6ea`, [identitas cron](https://github.com/NousResearch/hermes-agent/blob/750c82d8c6ea29fe0d431cd71d4baef86692eb64/cron/execution_identity.py#L1) terikat pada proses host. [Skrip](https://github.com/NousResearch/hermes-agent/blob/750c82d8c6ea29fe0d431cd71d4baef86692eb64/cron/scheduler_script.py#L511) berjalan di proses terpisah. [Hook plugin](../../../plugin.py#L860) hanya memanggil `record_run` ketika identitas host tersedia.

- [x] Simpan percobaan audit sebagai `tests/live_site_no_agent.py`. Gunakan profil sementara dari `ActionFixture` di `tests/live_site_actions.py`, dispatcher dari `tests/native_host.py` dan dua job lokal dengan halaman yang sama. Pilih interpreter Python Hermes secara eksplisit bila instalasi sementara tidak memiliki interpreter bawaan. Panggil `trigger_job` lalu `tick` seperti di `tests/live_site_observer.py`.
- [x] Catat kedua hasil pembanding. Pemeriksaan melalui agent simulasi menghasilkan `matched` dan `baseline`. Jalur `no_agent` menghasilkan `matched` dan `missing_state`, tanpa panggilan model. Pemeriksaan kedua setelah satu entri baru harus menemukan tepat satu kejadian.
- [x] Ikat pekerjaan lokal ke profil, perangkat, situs, akun bila ada, ID ekstensi dan nama pekerjaan saat dibuat. Gunakan peluncur di direktori skrip profil Hermes yang merujuk ke ikatan tersimpan itu. Saat berjalan, baca ikatan aktif dan buat identitas percobaan lokal terpisah. Jangan membuat identitas cron palsu atau menulis langsung ke basis data penjadwal Hermes.
- [x] Buktikan pembacaan ulang melalui catatan pemantauan yang hanya menyimpan kemajuan pekerjaan tersebut. Pertahankan pemeriksaan `ctx.current_cron_execution()` pada jalur lamanya. Ikatan lokal tidak dapat digunakan sebagai bukti waktu penjadwalan ataupun sebagai tiket pengiriman. Uji peluncur lama setelah penghapusan dan pemasangan ulang paket.
- [x] Di `site_runner.py`, uji satu tugas milik pelaksana dengan jalur `handle_function_call` yang memicu hook sesuai [audit](../../SITE-EXTENSIONS-AUDIT.md). Tutup sesi dalam pembersihan akhir. Buktikan dukungan pada versi Hermes yang terpasang. Jangan mengganti handler, memakai `ctx.dispatch_tool` yang melewati hook pada pembanding, atau mengimpor pembantu tes dalam produksi.
- [x] Untuk pemantauan, ikat hasil dengan identitas entri yang diamati di situs. Untuk tindakan per jadwal, buktikan sumber waktu kejadian yang dimaksud, uji keterlambatan dan pengulangan. Jika Hermes tidak menyediakannya secara andal ke skrip, catat batas itu dan jangan aktifkan tindakan tersebut. Jangan memakai waktu saat proses dimulai sebagai pengganti.
- [x] Uji job dinonaktifkan, perubahan akun, dua tugas pada profil yang sama, penghentian saat browser terbuka, kegagalan skrip, restart dan jendela milik pengguna. Periksa penghitung model utama dan tambahan dari server uji.

**Lulus untuk pemantauan** — Tugas baru membaca status sebelumnya tanpa giliran agent utama, memilih target tepat, memanggil model nol kali dan menutup hanya jendelanya sendiri. Nyatakan hasil uji waktu jadwal secara terpisah.


### Hasil uji F2

16 Desember 2026 · macOS 27.2.1 arm64 · Chrome 159.0.8154.107 · Hermes 1.0.2 (`750c82d8c6ea`) · Python 3.14.9 · profil Hermes sementara · halaman loopback · pembanding F1 `c86f4c2` · implementasi `1ff8f18`.

**Hasil utama.** [Pelaksana](../../../site_runner.py) menggunakan `chrome_profiles` dan `browser_exec` melalui [skrip host](../../../scripts/site_monitor_host.py). Pemeriksaan pertama menyimpan kondisi awal. Setelah proses dimulai ulang dan satu entri ditambahkan, pembacaan dengan akun lain menghasilkan `partial` dan nol tambahan. Akun semula menemukan tepat satu entri. Pemicu berikutnya menemukan nol tambahan. Jumlah panggilan model utama dan tambahan di jalur pemantauan masing-masing nol. Tidak ada klik atau pengiriman ke situs.

| Pemeriksaan | Pembanding | Hasil F2 |
|---|---|---|
| Validasi dan unit | 474 unit termasuk 79 tes situs lulus | 480 unit termasuk 85 tes situs lulus. Validasi lulus dengan peringatan impor internal di skrip host. |
| [Pembacaan lama](../../../tests/live_site_observer.py) | 21 siklus lulus dalam 131,459 detik | 21 siklus lulus dalam 131,927 detik. Identitas dari host tetap cocok dengan catatan Hermes. |
| [Dua jalur tanpa ikatan lokal](../../../tests/live_site_no_agent.py) | Agent simulasi menghasilkan `matched` dan `baseline`. Skrip langsung menghasilkan `matched` dan `missing_state`. Pelaksana baru belum tersedia. | Kedua perilaku lama tetap sama. Jalur baru menyimpan kemajuan di `monitors.sqlite3` dan tidak membuat `observations.sqlite3`. |
| Enam pengujian integrasi F2 | Fitur belum tersedia | Lulus dalam 85,194 detik. Seluruh pemeriksaan akhir melaporkan nol jendela uji tersisa. |
| Jeda, nonaktif, penghapusan dan pemasangan ulang ID yang sama | Belum ada peluncur | Nol kunjungan dari job yang dijeda, paket nonaktif atau peluncur lama. Pada F2 penghapusan disimulasikan di profil sementara. F3 mengulanginya dengan API paket. |

**Penghentian.** Perubahan tujuan halaman membuat skrip gagal dan membersihkan jendelanya. SIGTERM saat halaman masih dimuat tidak memajukan posisi baca. Uji pembatalan asli lewat `_run_job_script` awalnya menyisakan satu tab meski proses berikutnya sudah selesai. Hermes dapat memakai SIGKILL sehingga blok pembersihan Python tidak berjalan. F2 menandai tab yang sudah diketahui pemiliknya, memakai penguncian berkas selama pemantauan dan memulihkan tab yang ditinggalkan pada pemantauan aktif berikutnya dalam profil dan proses Chrome yang sama. Tab tugas lain tetap berfungsi. Penghentian paksa sebelum penandaan atau tanpa pemantauan lanjutan tidak memiliki jaminan pembersihan langsung. Riwayat yang sudah selesai disimpan tetap berlaku.

**Batas penjadwalan.** Uji satu pemicu terlambat dua detik, satu pemeriksaan jadwal ulang dan dua pemicu manual. Host mencatat waktu kejadian semula. Ketiga proses skrip menerima `None` dari `current_cron_execution()` tanpa argumen waktu atau variabel `SCHEDULED_INSTANT`. Identitas percobaan lokal hanya berlaku untuk pemantauan. Jangan mengaktifkan pengiriman per slot dari jalur ini.

**Kompatibilitas.** Uji impor publik awal gagal ketika bootstrapping Hermes berada di modul plugin. Kini hanya skrip mandiri yang memuat dispatcher dan hook internal Hermes. Provider dan tes manifest tetap utuh. Validator tetap memperingatkan dependensi skrip tersebut. Jalankan ulang [uji integrasi F2](../../../tests/live_site_no_agent.py) setiap kali Hermes berubah. [Panduan penggunaan](../../TUTORIAL.md#monitor-a-list-without-an-agent) menjelaskan ikatan dan peluncur. Validasi serta 392 tes provider `6b9b106` lulus. Seluruh 57 berkas instalasi default identik dan tidak ada modul Python tambahan di direktori utama.

## F3 Siklus hidup paket

**Lokasi** — Kembangkan `site_packages.py` dan `tests/test_site_packages.py`. Gunakan direktori versi, indeks profil dan mekanisme pemulihan yang ada. `package_lifecycle.py` tetap mengelola uninstall plugin secara keseluruhan.

- [x] Gunakan [contoh format 2](../specs/2026-12-16-site-extensions-design.md#rancangan-paket-situs) untuk ekstensi riset dan manifest formulir tanpa `automations`. Uji bahwa format 1 masih terbaca dan pembanding `4e16468` menolak format 2.
- [x] Pertahankan `install_site(js, path)` untuk JSON lama. Tambahkan dukungan direktori dengan `manifest.json` dan `automation.py` opsional. Simpan isi lengkap versi, termasuk hash modul bila ada. Baca manifest sebagai data. Uji bahwa mendaftar, memasang dan melihat paket tidak menjalankan modul.
- [x] Gunakan kembali `disable_site(name)` dan `restore_site(js, name, version)` untuk mematikan, mengaktifkan kembali dan memulihkan. Sediakan `remove_site(name)` untuk mencabut akses dan menghapus versi paket itu saja. Lepas ikatan job terkait. Bila proses putus, indeks tidak boleh menghidupkan kembali paket dari sisa berkas.
- [x] Uji pembaruan gagal, ID sama dengan isi berbeda, pemuatan ulang, profil berbeda dan pembaruan saat sesi aktif. Tugas memakai satu versi selama berjalan, tetapi pencabutan harus berlaku sebelum efek berikutnya. Jangan biarkan pemasangan ulang ID sama menghidupkan tugas lama.

**Lulus** — Pasang dua paket, perbarui dan pulihkan satu, nonaktifkan, aktifkan, hapus lalu muat ulang. Paket kedua, riwayat dan instalasi plugin tetap utuh. Belum ada job baru.

### Hasil uji F3

16 Desember 2026 · macOS 27.2.1 arm64 · Chrome 159.0.8154.107 · Hermes 1.0.2 (`750c82d8c6ea`) · Python 3.14.9 · profil sementara dan dua origin loopback · dispatcher Hermes dan `browser_exec` native.

| Pemeriksaan | Pembanding `4e16468` | Implementasi F3 `3712970` |
|---|---|---|
| Validasi dan unit | Lulus, 480 tes termasuk 85 tes situs | Lulus, 489 tes termasuk 94 tes situs |
| [Paket dalam Chrome](../../../tests/live_site_packages.py) | 1 tes, 3 tugas format 1 | 1 tes, 5 tugas dengan format 1 dan 2, CSS rusak ditolak, 2 paket format 2 dilepas |
| [Pemantau Hermes](../../../tests/live_site_no_agent.py) | 6 tes dengan penghapusan simulasi | 6 tes dengan `remove_site`, peluncur lama tetap tanpa kunjungan setelah pemasangan ulang |
| Tugas lama sesudah hapus dan pasang ulang ID serta versi sama | `matched` saat penghapusan disimulasikan | `no_package`. Tugas baru menerima versi terpasang. |

[Uji paket](../../../tests/test_site_packages.py) membuktikan pembaruan atomik, pemulihan, dua profil dan pendeteksian perubahan modul. Contoh riset memiliki dua fungsi dan perintah yang menggagalkan impor di tingkat modul. Tidak ada impor saat memasang, melihat atau memulihkan. Paket formulir cukup memakai manifest. Pada volume Mac yang mengabaikan besar kecil huruf, dua ID pernah berbagi direktori sehingga penghapusan merusak paket lain. Uji regresi kini menolak ID kedua yang memakai direktori sama.

[Penghapusan](../../../site_packages.py#L358) mencabut ikatan di indeks sebelum membersihkan direktori versi dan pemantau. Bila pembersihan terputus, pemanggilan ulang atau pemasangan ulang menyelesaikannya. [Uji gangguan](../../../tests/test_site_runner.py) membuktikan riwayat pemantau utuh. Jadwal tetap dikelola Hermes. Tidak ada jadwal baru dari pemasangan paket. Peluncur yang kehilangan ikatan mengembalikan `inactive`.

Uji lintas proses memakai profil sementara yang sudah berisi JSON dan pilihan tugas dari `4e16468`. Pada kandidat, tugas lama tetap memakai versi 1 sesudah pembaruan. Tugas baru membaca versi 2 dan contoh riset di PRD. Pemasangan ulang sesudah penghapusan hanya tersedia untuk tugas baru. Untuk uji ini, arahkan profil sementara di dalam proses Python Hermes yang sudah aktif. Mengatur `HERMES_HOME` sebelum menjalankan CLI sempat memicu penyiapan dependensi terpisah yang dihentikan dan direktori sementara dibersihkan.

Pada uji akhir dengan panduan paket baru, `skill_view` menampilkan keenam fungsi pengelolaan dan pembacaan paket. `live_site_packages.py` lulus dalam 21,032 detik dan enam tes `live_site_no_agent.py` lulus dalam 83,314 detik. Jalur paket dan pemantau `no_agent` memakai nol panggilan model. Pembanding terpisah dalam tes host memakai model terprogram. Tidak ada klik, pengiriman atau jendela uji tersisa. Validator tetap memperingatkan impor internal Hermes di skrip pemantau F2. Uji host juga menampilkan peringatan manifest plugin WhatsApp yang sama pada pembanding. F3 belum mencocokkan kontrol bernama atau mengeksekusi Python ekstensi.

## F4 Kontrol siap pakai

**Lokasi** — `site_reader.py`, `site_packages.py`, `plugin.py` untuk deskripsi skill, `skills/chrome-profiles/SKILL.md`, `tests/test_site_reader.py` dan `tests/live_site_packages.py`.

- [x] Uji kontrol mandiri tanpa akun, beberapa kontrol pada halaman yang sama, dan dua tombol serupa di baris formulir berbeda. Pada pembanding, `read_site(js, account, target)` memerlukan akun dan objek serta hanya memberi status.
- [x] Pertahankan `read_site` untuk format 1. Untuk format 2, gunakan `list_controls(js)` yang mengembalikan nama paket dan kontrol relevan, serta `resolve_control(js, package, name, *, account=None, target=None)` yang mengembalikan status dan acuan untuk operasi native pada halaman saat itu. Tolak kecocokan ganda yang belum terpilih. Jangan menyimpan koordinat atau ID node dalam paket.
- [x] Hubungkan hasil resolusi ke operasi native di `browser_exec`. Gunakan tombol dan periksa perubahan halaman setelah `matched`. Uji penggantian node, label berubah, target tertutup, dua selector untuk satu node, tab berbeda, pergantian akun dan redirect. Cari ulang saat keadaan berubah.
- [x] Sebutkan katalog di deskripsi dan isi skill yang sudah ada. Jalankan permintaan biasa “Buka hasil paling baru” lalu “Buka rincian pesanan contoh A17” dalam tugas terpisah pada dua situs uji. Periksa jejak kontrol sebelum penelusuran DOM umum. Catat terpisah hasil agent asli dan respons model terprogram.

**Lulus** — Tanpa instruksi nama file atau helper, Hermes menemukan dan memakai kontrol, lalu memverifikasi hasil. Situs tanpa ekstensi tetap dapat dijelajahi secara native.

### Hasil uji F4

16 Desember 2026 · macOS 27.2.1 arm64 · Chrome 159.0.8154.107 · Hermes 1.0.2 (`750c82d8c6ea`) · Browser Harness 0.1.13 · Python 3.14.9 · profil Hermes sementara dan dua origin loopback. Pembanding F3 `d202d5a`. Kandidat `e4f68e0`.

**Cara pakai.** [Daftar kontrol](../../../site_reader.py#L73) memuat nama, paket dan masukan yang diperlukan berdasarkan origin dan rute. [Resolusi](../../../site_reader.py#L128) mencocokkan ulang dokumen, lingkup akun dan baris serta elemen yang dapat digunakan saat itu. Selector alternatif untuk satu node dihitung sekali. Tanpa paket terpilih, nama sama dari beberapa paket menghasilkan `conflict`. Bila paket dinonaktifkan saat pemeriksaan DOM berlangsung, pembaca tidak mengembalikan acuan. Hermes menggunakan `click_at_xy` dengan titik sementara atau `fill_input` dengan selector yang unik pada dokumen, lalu memeriksa hasil. Lihat [contoh manifes dan pemanggilan](../../TUTORIAL.md#use-named-controls).

| Pengujian | Pembanding | Hasil |
|---|---|---|
| Validasi dan unit | 492 lulus termasuk 94 tes situs | 498 lulus termasuk 100 tes situs. Validator tetap memberi peringatan impor skrip F2. |
| [Pembaca](../../../tests/test_site_reader.py) | Lima kasus baru gagal karena belum ada resolusi dan format 2 belum menerima konteks. | Lulus. Kasus keenam gagal pada kandidat awal saat paket dicabut di tengah pembacaan, lalu lulus sesudah pemeriksaan ulang. |
| [Paket dan kontrol](../../../tests/live_site_packages.py) | Satu tes pengelolaan paket lulus | Dua tes lulus. Satu klik ke hasil terbaru dan satu ke A17, tanpa klik ke hasil lama atau B18. Kolom pencarian terisi melalui helper native. |
| [Chat dan cron format 1](../../../tests/live_site_reader.py) | Satu chat dan dua pemicu lulus | Satu chat dan dua pemicu lulus dalam 135,324 detik. Dokumen tugas lain tetap sama. |
| [Indeks skill](../../../tests/live_native_auth.py) | Deskripsi belum menyebut katalog. Versi panjang terpotong sebelum petunjuk login. | Uji `-k SignInSkill` lulus untuk pemanggilan langsung dan tertunda. Deskripsi sesuai batas 60 karakter. Nama skill tetap `chrome-profiles`. Petunjuk jendela tetap di isi skill dan alat `chrome_profiles`. |
| [Regresi native](../../../tests/live_native.py) | `6b9b106` lulus validasi, 392 unit dan uji native | Sama untuk integritas 14 berkas Browser Harness, empat jendela tugas terpisah, input dan klik, popup, penghentian, pemuatan ulang dan pembersihan. |

**Perubahan UI.** Uji mencakup akun berganti, dua baris dengan ID sama, dua tombol dalam satu baris, penyisipan pembungkus, perubahan label, elemen diganti atau terlambat dimuat, urutan baris berubah, elemen tertutup, transparan, nonaktif atau di luar layar, pergantian tab pada URL sama, rute dan redirect. Di tab tersembunyi, satu pemeriksaan awal menemukan tombol yang tepat namun Chrome tidak meneruskan klik. Pengulangan dengan emulasi fokus sementara pada tab tugas dan pemulihan di `finally` lulus tiga kali. Tidak ada perubahan fokus otomatis oleh plugin.

#### Keputusan Hermes di sesi baru

Dua tugas berbeda menerima “Buka hasil paling baru” dan “Buka rincian pesanan contoh A17” beserta URL lokalnya. Tidak ada nama paket, skill atau fungsi pada permintaan. Jejak pemakaian diambil dari sesi pengujian sementara. Uji terprogram dan keputusan model asli dihitung terpisah.

- [Model terprogram](../../../tests/live_site_controls.py) memuat skill, membuka situs, membaca daftar kontrol, memakai kontrol dan memeriksa judul hasil. Dua sesi lulus dengan total delapan pemanggilan model simulasi dan empat panggilan `browser_exec`. Langkah model ini ditentukan oleh tes.
- **Flagship melalui 9Router, Gateway lokal.** Gunakan profil sementara dengan paket yang sama dan `hermes chat --cli --source cli -t browser,terminal,skills -q "<permintaan dan URL lokal>"`. Putaran pertama memakai kandidat sebelum pemeriksaan ulang pencabutan paket. Putaran kedua memakai kode akhir. Dalam dua putaran, keempat sesi aktif membaca `list_controls` sebelum penelusuran umum, menggunakan `resolve_control`, mengeklik sekali dan memeriksa hasil. Tiga sesi mengoreksi satu pencarian skill yang tidak ditemukan. Pada dua sesi dengan paket dinonaktifkan, daftar kosong dan penelusuran biasa berhasil. Satu percobaan awal tidak masuk hitungan karena pembaca riwayat mencari sumber `cli` sedangkan Gateway menyimpan sesi sebagai `local`.
- **Flagship dalam mode sekali jalan.** Dengan `--oneshot` dan deskripsi akhir, kedua tugas berhasil melalui DOM tanpa memuat katalog. Dua variasi deskripsi sebelumnya juga tidak membuat sesi sekali jalan memilih katalog. [Panduan sesi sekali jalan Hermes](https://github.com/NousResearch/hermes-agent/blob/750c82d8c6ea29fe0d431cd71d4baef86692eb64/agent/oneshot_footprint.py#L55) menyarankan skill hanya saat model membutuhkan pengetahuan tambahan. Pemilihan oleh model tidak dijamin. Tidak ada perubahan prompt global, hook untuk menyisipkan kode, alat baru atau modifikasi handler dan schema native.

Pengukuran akhir per sesi mencakup proses CLI. Kolom token berasal dari penghitung input dan output Hermes. Masing-masing baris berisi satu sampel. Seluruh baris menghasilkan satu klik benar tanpa pengulangan.

| Mode dan situs | Durasi | Panggilan browser | Token masuk / keluar | Koreksi pencarian skill |
|---|---:|---:|---:|---:|
| Lokal aktif, riset | 37,95 dtk | 2 | 14.655 / 294 | 0 |
| Lokal aktif, pesanan | 31,32 dtk | 2 | 16.810 / 359 | 1 |
| Lokal nonaktif, riset | 41,51 dtk | 2 | 16.875 / 315 | 1 |
| Lokal nonaktif, pesanan | 27,01 dtk | 2 | 14.636 / 333 | 1 |
| Sekali jalan aktif, riset | 31,67 dtk | 2 | 8.596 / 211 | 0 |
| Sekali jalan aktif, pesanan | 19,87 dtk | 3 | 13.259 / 255 | 0 |

**Uji klik berulang.** Satu panggilan `browser_exec` menjalankan 20 percobaan per kondisi tanpa panggilan model, token model atau koreksi. Halaman sudah dimuat. Setiap percobaan membaca daftar kontrol, mencari tombol, mengeklik dan memeriksa judul. Dalam kondisi nonaktif, tes memakai selector CSS yang sudah diketahui. Kondisi nonaktif diuji lebih dulu. Median dan p95 dihitung dari 20 durasi masing-masing dengan urutan ke-19 untuk p95.

| Situs | Nonaktif, median / p95 | Aktif, median / p95 | Klik benar |
|---|---|---|---|
| Riset | 6,47 / 10,10 ms | 5,17 / 6,02 ms | 40 dari 40 |
| Pesanan | 5,54 / 14,91 ms | 4,84 / 5,51 ms | 40 dari 40 |

**Batas bukti.** Angka lokal ini belum membuktikan penghematan waktu atau token di situs pengguna. Acuan hanya berlaku segera pada dokumen yang diperiksa. Halaman masih bisa berubah antara pemeriksaan dan tindakan native. Baca ulang setelah perubahan dan periksa hasil sebelum memutuskan tindakan berikutnya. Pembaca format 2 menjangkau DOM utama. Iframe, shadow DOM dan baris virtual yang belum dirender memerlukan penanganan tersendiri. Tidak ada pengiriman ke situs publik atau jendela uji tersisa. Instalasi default tetap identik dengan 57 berkas `6b9b106`. Pemuatan fungsi Python ekstensi tetap di F5.

## F5 Otomasi kode

**Lokasi** — `site_runner.py`, `site_reader.py`, `site_packages.py`, `tests/live_site_no_agent.py`, ekstensi sintetis di `tests/fixtures/sites/riset/` dan `tests/fixtures/sites/formulir/`. Gunakan direktori sementara untuk salinan terpasang.

- [x] Mulai dari satu pekerjaan `hitung_baru`. Verifikasi pemasangan saja tidak memicunya. Aktifkan job di profil sementara dan uji satu pemanggilan saat model tidak tersedia.
- [x] Pelaksana memeriksa ikatan aktif, memilih satu versi, lalu memanggil fungsi bernama dari manifest di proses pekerjaan. Untuk contoh riset, gunakan `hitung_baru(context, inputs)`. Konteks menyediakan pemanggilan browser milik tugas dan akses kemajuan pekerjaan. `inputs` berisi masukan pengguna untuk pekerjaan tersebut. Uji hasil `{"status": "ok", "new": 1}` saat hanya entri `A17` yang baru. Nama fungsi dan cara membaca entri hanya ada dalam ekstensi uji. Hindari proses latar baru dan registrasi tool per situs.
- [x] Uji daftar kosong, satu entri, entri duplikat, restart, pekerjaan bersamaan, kegagalan sesudah aksi dan penghentian saat menunggu. Gunakan satu perubahan lokal yang dapat diamati untuk memastikan hasil yang belum pasti tidak diulang secara buta.
- [x] Tambahkan pekerjaan dengan nama lain melalui pembaruan paket saja. Hapus pekerjaan itu dan pastikan kontrol bersama serta `hitung_baru` tetap berjalan. Periksa hasil penghentian setelah paket dicabut saat proses masih berjalan.

**Lulus** — Kode memakai kontrol `terbaru` dari F4. Entri baru diproses sesuai kejadian, model utama dan tambahan tidak menerima permintaan, dan penjadwal tidak membuka giliran agent.

### Hasil uji F5

16 Desember 2026 · macOS 27.2.1 arm64 · Chrome 159.0.8154.107 · Hermes 1.0.2 (`750c82d8c6ea`) · Python 3.14.9 · Browser Harness 0.1.13 · profil Hermes sementara, halaman loopback dan data sintetis.

[Pelaksana](../../../site_runner.py) memakai peluncur F2, dispatcher dan pemeriksaan kepemilikan yang sama. `bind_automation` mengikat fungsi ke profil Hermes, perangkat, profil Chrome, URL, akun bila diperlukan dan masukan. Pemasangan dan pengikatan tidak memulai proses atau membuat jadwal. Pelaksana membaca byte modul yang sudah dicocokkan dengan indeks. Ia memeriksa ulang ikatan saat membuka halaman, sebelum memanggil browser dan sebelum mencatat kemajuan. [Cara pakai](../../TUTORIAL.md#run-an-extension-without-a-model).

| Pemeriksaan | Pembanding `1d711d3` | F5 `ce51c87` |
|---|---|---|
| Validasi dan unit | 498 lulus termasuk 100 tes situs | 508 lulus termasuk 110 tes situs |
| [Sepuluh tes F5](../../../tests/test_site_automation.py) | Gagal karena `bind_automation` belum ada | Lulus, termasuk penolakan ikatan atau modul yang berubah serta pemulihan bukti setelah instalasi ulang |
| [Skill yang dimuat Hermes](../../../tests/live_native_auth.py) | Dua petunjuk belum tersedia | Uji `SignInSkill` menemukan `bind_automation` dan `no_agent=True` lewat `skill_view` |
| [Cron dan Chrome](../../../tests/live_site_no_agent.py) | 6 tes F2 lulus. Uji hitungan F5 terpisah gagal saat impor | 13 tes lulus dalam 191,296 detik termasuk 7 skenario F5 |
| [Paket](../../../tests/live_site_packages.py) | 2 tes lulus | 2 tes lulus |

- [Riset](../../../tests/fixtures/sites/riset/automation.py) memakai `list_controls`, `resolve_control` dan klik native pada `terbaru`. Memasang paket dan mengikat job menghasilkan nol kunjungan. Tiga proses berurutan memberi hitungan 0 untuk daftar kosong, 1 untuk A17 dan 0 untuk A17 ganda ketika server model sudah dimatikan. Dua proses bersamaan pada satu ikatan menghasilkan 0 dan 1. Server uji mencatat nol permintaan model utama dan tambahan untuk F5. Catatan cron menunjukkan `no_agent (script)`.
- Versi 2 menambahkan `lain` lewat paket saja. Pekerjaan ini juga menghitung A17 satu kali. Versi 3 menghapusnya. Peluncur lama menghasilkan `inactive`. Kontrol yang sama dan `hitung_baru` tetap berjalan dengan riwayat semula. Pemulihan versi yang memuat nama terhapus tidak menghidupkan kembali ikatannya.
- [Formulir](../../../tests/fixtures/sites/formulir/automation.py) melewati akun berbeda. Server menerima satu perubahan lokal. Dua pemeriksaan tanpa bukti menghasilkan `held`, lalu bukti yang sesuai menghasilkan `verified`. Uji kejadian kedua pada baris yang sama sempat menghasilkan `verified` keliru. Setelah ekstensi memeriksa ID kejadian, hasilnya `event_changed` tanpa klik kedua. Uji unit juga menyimulasikan koneksi putus setelah perubahan dan memeriksa bahwa niat yang tersimpan menahan pengulangan lintas instalasi.
- Dua kasus lain gagal pada kandidat awal. Perubahan URL di berkas ikatan sempat lolos hingga pembukaan tugas. Sekarang indeks memeriksa hash seluruh ikatan. Teks yang memuat penanda keluaran sempat memotong JSON. Pembaca kini memakai awalan baris hasil terakhir. Keduanya lulus uji ulang.
- Pencabutan paket saat halaman menunggu memberi `inactive` tanpa kemajuan. SIGTERM dan pembatalan proses saat menunggu mempertahankan tab tugas lain. Pembatalan paksa dapat menyisakan jendela sampai pemicu berikutnya. Pembersihan akhir lulus pada semua skenario. Paket nonaktif mengembalikan `inactive`. Saat plugin dinonaktifkan atau dipindahkan dari profil uji, jadwal lama melaporkan kegagalan skrip tanpa kunjungan. Hermes tetap mengelola jadwal.

**Regresi.** Provider pembanding `6b9b106` lulus validasi dan 392 unit. [Uji native](../../../tests/live_native.py) pada `6b9b106` dan kandidat F5 mempertahankan 14 berkas Harness, empat jendela tugas terpisah, interupsi, pembersihan, tab manual dan pemuatan ulang. Nol sesi tersisa. [Dua permintaan kontrol F4](../../../tests/live_site_controls.py) lulus pada `1d711d3` dan F5 dengan model terprogram. Pembanding melalui agent di F2 dan uji F4 terpisah dari pengukuran tanpa model. Validator eksperimen tetap memperingatkan akses lingkungan di skill dan impor internal Hermes di skrip host. Peringatan manifest plugin WhatsApp juga muncul pada pembanding.

**Batas.** Hanya modul Python lokal tepercaya. Proses pekerjaan memiliki izin pengguna. Bukti bergantung pada pemeriksaan ekstensi dan status lokal yang sama. DOM dapat berubah sebelum klik. Waktu asli kejadian cron tetap belum tersedia untuk skrip. Tidak ada pengiriman ke situs publik, perubahan instalasi default atau uji Windows fisik. F6 menangani panggilan model opsional.

## F6 Model opsional

**Lokasi** — `site_runner.py`, `plugin.py`, `scripts/site_monitor_host.py`, `tests/fixtures/sites/riset/automation.py` dan `tests/live_site_no_agent.py`.

- [x] Tambahkan `ringkas_baru` pada ekstensi riset. Uji dengan server model tiruan yang mencatat jumlah permintaan. Buktikan di mana kode pekerjaan dapat meminta model pilihan melalui konteks Hermes. [Akses model](https://hermesagent.com/docs/developer-guide/plugin-llm-access) pada host dan ketersediaannya di proses job perlu dibedakan.
- [x] Jalankan perbandingan berikut dengan keadaan awal yang sama. Hitungan ini adalah target untuk contoh ringkasan satu langkah.

| Keadaan | Panggilan model | Hasil |
|---|---:|---|
| Daftar kosong | 0 | Tidak ada ringkasan |
| Satu entri baru | 1 | Hasil sesuai respons sintetis |
| Entri sama pada siklus berikutnya | 0 | Tidak diulang |
| Layanan model gagal | 1 percobaan | Pekerjaan model melaporkan kegagalan, entri tidak ditandai selesai |
| Ringkasan nonaktif, penghitungan aktif | 0 | Penghitungan berjalan dan kontrol tersedia |

- [x] Uji bahwa dua pekerjaan yang membaca entri yang sama punya kemajuan masing-masing. Menghitung entri tidak boleh membuatnya hilang dari antrean ringkasan. Pisahkan isi halaman dari kendali tujuan, profil, tindakan dan jadwal.
- [x] Gunakan model yang dikonfigurasi pengguna. Uji dukungan model Hermes, endpoint lokal dan layanan API melalui konfigurasi yang tersedia. Catat masing-masing sebagai teruji atau belum teruji. Simpan kredensial di luar paket. Bila suatu jalur belum tersedia, pertahankan pekerjaan kode tanpa model.

**Lulus** — Satu paket menyediakan tiga cara penggunaan. Menonaktifkan fitur LLM atau mengganti sumbernya tidak mengubah pekerjaan kode dan akses kontrol langsung.

### Hasil uji F6

16 Desember 2026 · macOS 27.2.1 arm64 · Chrome 159.0.8154.107 · Browser Harness 0.1.13 · Hermes 1.0.2 (`750c82d8c6ea`) · Python 3.14.9 · profil Hermes sementara, halaman dan server model loopback.

**Eksekusi.** Versi 2 [paket riset](../../../tests/fixtures/sites/riset/manifest.json) menyediakan kontrol langsung `terbaru` dan dua pekerjaan. [Kode paket](../../../tests/fixtures/sites/riset/automation.py) membaca ID untuk `hitung_baru`. Untuk `ringkas_baru`, kode membaca ID dan judul lalu meminta ringkasan atas judul baru. [Pelaksana](../../../site_runner.py) mengunci ikatan itu saja selama pemrosesan. Pekerjaan lain tetap dapat menulis kemajuannya. Respons kosong, kegagalan, interupsi atau pencabutan saat menunggu tidak menyelesaikan entri.

[Registrasi plugin](../../../plugin.py) menyediakan satu tugas model tambahan Hermes, `original_chrome_automation`. Proses `no_agent` memuat provider sendiri. [Host skrip](../../../scripts/site_monitor_host.py) mengikat profil yang sudah dipilih hanya selama pemanggilan `ctx.llm.complete`. Kode situs menerima teks. Tidak ada tool model atau riwayat percakapan dalam permintaan. Tidak ada registrasi tool per situs. [Tutorial](../../TUTORIAL.md#use-a-model-for-one-step).

**Pengukuran.** [Uji cron dengan Chrome](../../../tests/live_site_no_agent.py) menghitung permintaan yang sampai ke server tiruan. Semua keluaran model diatur oleh tes. Tidak ada giliran agent dalam ketiga skenario F6.

| Keadaan | Permintaan HTTP model | Hasil |
|---|---:|---|
| Daftar kosong | 0 | Tidak ada ringkasan |
| Penghitung melihat A17, lalu ringkasan melihat A17 dua kali | 0 lalu 1 | Masing-masing memproses satu entri. Hanya satu judul sampai ke model. |
| Pengulangan setelah proses baru | 0 | Tidak ada entri baru |
| Ringkasan dijeda, A18 muncul | 0 | Penghitung menemukan satu entri. Tugas interaktif memakai kontrol yang sama. |
| Endpoint diganti, lalu menolak A18 dengan HTTP 422 | 1 | Cron melaporkan `model_unavailable`. A17 tetap selesai. |
| Endpoint pulih | 1 lalu 0 | Hanya A18 diringkas, pemicu berikutnya melewati A18 |
| HTTP 503 dengan satu tujuan dan percobaan ulang dimatikan | 1 | Pekerjaan gagal. Penghitung tetap berjalan. Pemicu berikutnya dapat meringkas A17. |

**Rute model dan batas privasi.** Model profil bawaan, penggantian endpoint lokal dan pemanggilan API dengan autentikasi diuji melalui Hermes terhadap server tiruan yang kompatibel dengan Chat Completions. Nama model dan permintaan diperiksa di server. Uji API memakai kunci acak di profil sementara dan server tiruan. Penerusan variabel proses induk saja gagal. Tanpa konteks profil, kunci yang dirujuk `key_env` juga tidak ditemukan di proses skrip. Uji ulang lulus setelah host memakai `bind_profile_scope` dari Hermes untuk profil peluncur. Ringkasan tersimpan sebagai keluaran cron. Tes memeriksa bahwa kunci sintetis dan isi mentah kesalahan tidak muncul di skrip, data plugin dan laporan cron. Belum ada inferensi model produksi di Mac Mini, 9Router atau layanan API luar.

Pada pemeriksaan tambahan, satu pemanggilan `complete` dari skrip cron menghadapi HTTP 503 berulang. Ketika model utama berbeda dan tersedia, Hermes mengirim masukan sintetis yang sama ke tujuan cadangan dan memakai jawabannya. Tabel berikut mencatat jumlah permintaan untuk satu panggilan plugin pada tiap profil uji.

| Pengaturan Hermes | Tujuan pilihan | Model utama sebagai cadangan |
|---|---:|---:|
| Percobaan ulang bawaan, dua tujuan | 3 | 1 |
| `auxiliary.transient_retries=0`, dua tujuan | 1 | 1 |
| `auxiliary.transient_retries=0`, model dan endpoint sama | 1 | 0 |

Target satu percobaan HTTP saat gagal berlaku pada kondisi yang diuji di atas. Jalur native tidak menjamin satu permintaan jaringan atau pemrosesan lokal saja. Pengaturan percobaan ulang berlaku untuk profil. Plugin tidak mengubahnya.

**Pembanding dan verifikasi.** Pada `4a7a248`, empat uji kemajuan dan satu uji provider yang baru gagal karena antarmuka belum ada. Dua uji integrasi awal belum bisa mengikat `ringkas_baru`. Tiga petunjuk F6 belum tersedia di `skill_view`. Pada kandidat awal, fungsi yang tidak mengembalikan hasil masih menandai entri selesai. [Uji regresi](../../../tests/test_site_automation.py) lulus setelah pekerjaan mempertahankan entri tersebut.

| Pemeriksaan | F5 `4a7a248` | F6 `d4ed6dc` |
|---|---|---|
| Validasi dan unit | 508 lulus termasuk 110 tes situs | 513 lulus termasuk 114 tes situs |
| Cron dan Chrome | 13 tes lulus | 16 tes lulus dalam 265,238 detik |
| [Paket](../../../tests/live_site_packages.py) dan [kontrol interaktif](../../../tests/live_site_controls.py) | 2 tes paket dan 2 permintaan lulus | Hasil sama, skill yang dimuat juga menyertakan panduan F6 |

[Uji native](../../../tests/live_native.py) pada provider `6b9b106` dan kandidat F6 mempertahankan 14 berkas Harness, empat jendela tugas terpisah, penghentian, pemuatan ulang dan perlindungan tab manual. Nol sesi atau jendela uji tersisa. Provider pembanding lulus validasi dan 392 unit. Seluruh 57 berkas instalasi default tetap sama. Validator cabang eksperimen memperingatkan akses lingkungan di skill dan impor internal Hermes di host skrip, termasuk `bind_profile_scope`. Ulangi pemeriksaan ini saat Hermes diperbarui. Peringatan manifest plugin WhatsApp juga muncul pada pembanding. Tidak ada pengujian Windows fisik atau pengiriman ke situs publik.

## F7 Pelepasan dan regresi

**Lokasi** — [Paket sosial](../../../tests/fixtures/sites/sosial/manifest.json), `site_model.py`, `site_runner.py`, `site_observer.py`, `site_packages.py`, `plugin.py`, `plugin.yaml`, `tests/test_provider.py`, `tests/test_site_actions.py`, `tests/test_site_publishing.py`, `tests/live_site_actions.py`, `tests/live_site_publishing.py` dan `tests/fixtures/sites/`.

- [x] Simpan keluaran pembanding untuk penerimaan permintaan, balasan DM, komentar dan posting pada simulasi. Gunakan skenario gangguan dan kriteria pengulangan dalam [catatan 4](2026-12-16-site-actions.md) dan [catatan 5](2026-12-16-site-publishing.md).
- [x] Pindahkan aturan UI, jenis pekerjaan, bukti khusus situs dan penyusunan draf sosial ke ekstensi uji. Pertahankan fungsi umum untuk pemeriksaan versi, kepemilikan, status dan pemanggilan model. Uji kesetaraan di simulasi sebelum melepas cabang khusus dari runtime. Jangan mengangkat batas loopback pada kode simulasi lama.
- [x] Lepas registrasi permanen `site_draft` dari kode dan manifest bila penggantinya lulus. Periksa helper, deskripsi skill, daftar tool, dan perilaku profil kosong. Pastikan skill menjelaskan standar umum, tanpa mewajibkan pengetahuan situs tertentu.
- [x] Hapus paket sosial, mulai ulang host, jalankan katalog riset dan formulir. Ulangi dengan semua paket dilepas. Pastikan penonaktifan dan penghapusan tidak meninggalkan job yang menjalankan efek.
- [x] Perbarui `README.md`, `docs/TUTORIAL.md`, `skills/chrome-profiles/SKILL.md`, `PLAN.md` dan `HANDOFF.md` berdasarkan fitur yang benar-benar lulus. Sertakan satu contoh minimal pembuatan paket, pemasangan, pembaruan, dan pelepasan.

**Lulus** — Provider dapat dimuat saat direktori ekstensi kosong. Uji browser biasa, login, formulir, privasi sesi dan pembersihan tetap setara dengan pembanding. Tidak ada modul atau tool sosial yang wajib ada untuk situs lain.

### Hasil uji F7

16 Desember 2026 · macOS 27.2.1 arm64 · Chrome 159.0.8154.107 · Hermes 1.0.2 (`750c82d8c6ea`) · Python 3.14.9 · profil Hermes sementara, halaman loopback dan model terprogram. Pembanding F6 berasal dari arsip Git `9673370`. Kode F7 ada di `4078cb4`.

**Paket yang dilepas.** [Kode sosial](../../../tests/fixtures/sites/sosial/automation.py) memasok empat fungsi, aturan UI, instruksi model dan pemeriksaan hasil. Pengguna dapat menonaktifkan katalog format 1 per rute atau melepas seluruh paket kode `sosial` format 2. Provider tidak memasang contoh. Membaca katalog tidak mengeksekusi kode. [Contoh siklus paket](../../TUTORIAL.md#try-a-complete-package-lifecycle) memperlihatkan pembuatan, pemasangan, pembaruan, penonaktifan, pemulihan dan penghapusan.

**Batas jalur eksekusi.** [Pemanggilan native](../../../site_runner.py#L493) memeriksa operasi yang dideklarasikan, asal halaman, rute, versi dan instalasi. Sesi `site-observe` memperoleh identitas kejadian cron dari Hermes. [Tool pasif](../../../site_model.py) `site_model` menerima tiket sekali pakai dan mengembalikan referensi hasil. Tool ini terdaftar untuk semua situs, termasuk profil kosong. Ia tidak mengendalikan Chrome. Aturan model F6 tetap berlaku. Pada contoh sosial, skrip `no_agent` tanpa identitas kejadian menghasilkan `no_run`. Uji ini tidak membuktikan bot mandiri atau publikasi di situs nyata.

**Regresi yang diperbaiki.** Pada F6, tes awal menemukan `site_draft` di profil kosong dan pembaca menolak jenis daftar baru. Kandidat pertama menghapus atribut induk untuk ID mandiri. Chrome menghasilkan `uncertain` pada penerimaan normal karena atribut itu diperlukan untuk mengenali percakapan aktif. [Uji pembaca](../../../tests/test_site_observer.py) kini memisahkan `standalone` dari nama atribut. Format 1 lama tetap mengenali identitas `request`. Pada uji pencabutan saat pengecekan katalog terakhir, kandidat sempat menghasilkan `verified` setelah paket dihapus. [Pemeriksaan sesaat sebelum klik](../../../tests/test_site_actions.py) kini menghasilkan `inactive` dan nol klik. Ketika halaman berpindah di antara pemilihan operasi dan pembacaan katalog, kandidat awal juga sempat menjalankan satu klik sintetis. Pemeriksaan origin dan rute kini menghasilkan `site_changed` dan nol klik. Mencabut paket tidak membatalkan klik yang sudah dikirim.

**Perbandingan simulasi.** Angka di bawah hanya menghitung percobaan berulang, 20 untuk setiap kombinasi alur dan gangguan. Dua uji cron terpisah untuk DM dan komentar masing-masing memakai satu panggilan model tambahan tanpa tool dan tanpa riwayat percakapan. Teks sintetis tidak ditemukan di riwayat pengendali, log dan basis data tindakan yang diperiksa.

| Skenario | F6 `9673370` | F7 `4078cb4` |
|---|---|---|
| Validasi dan unit | Lulus, 513 termasuk 114 tes situs | Lulus, 522 termasuk 122 tes situs |
| [Permintaan dan DM](../../../tests/live_site_actions.py) | 580 percobaan, 240 klik, 180 bukti, 120 tertahan, 240 panggilan model | Hasil sama. Uji tambahan mencabut dan memasang ulang paket saat tugas berjalan. |
| [Komentar dan posting](../../../tests/live_site_publishing.py) | 900 percobaan, 380 klik, 220 bukti, 220 tertahan, 300 panggilan model | Hasil sama. Tiga kejadian jadwal menghasilkan tiga publikasi lokal. Pengulangan tiap kejadian dikenali. |

[Pengamatan terjadwal](../../../tests/live_site_observer.py) lulus pada kedua revisi. Satu job melewati 21 kejadian, 42 laporan, 20 entri baru dan nol efek. Median durasi siklus kosong dan berisi pada F6 masing-masing 5,341 dan 5,345 detik. Pada F7 masing-masing 5,370 dan 5,390 detik. Ini hasil sepuluh sampel per kondisi dengan model terprogram.

**Pelepasan dan restart.** [Tes lintas paket](../../../tests/live_site_no_agent.py) menonaktifkan dan menghapus paket sosial, menghapus salinan sumber uji, lalu memuat ulang host. Job sosial yang tertinggal menghasilkan `inactive`. Riset menemukan satu entri baru. Formulir menghasilkan satu perubahan lokal dan mengonfirmasinya saat diperiksa ulang. Setelah dua paket terakhir dilepas dan host dimulai ulang, ketiga peluncur menghasilkan `inactive`. Kedua halaman dapat dibuka tanpa kontrol katalog. Nol panggilan model dalam skenario pelepasan.

**Regresi paket.** Pengujian akhir mencakup 29 tes integrasi di enam kelompok situs. Tiga tes permintaan dan DM lulus dalam 42,723 detik. Lima tes komentar dan posting lulus dalam 190,369 detik. Sebanyak 17 uji cron lulus dalam 296,213 detik. [Dua uji paket](../../../tests/live_site_packages.py) dan [satu uji kontrol untuk dua permintaan](../../../tests/live_site_controls.py) lulus. Pemeriksaan dokumentasi meliputi tautan lokal pada 16 berkas, sintaks Python dan JSON serta contoh siklus paket dengan pemeriksa selector tiruan. Pemeriksaan selector di Chrome memakai halaman lokal.

**Provider dan batas pengujian.** Provider stabil `6b9b106` lulus validasi dan 392 unit. [Uji native](../../../tests/live_native.py) di kedua versi memeriksa 14 berkas Harness, handler, skema, empat jendela, input formulir, popup, penghentian, perlindungan tab manual, pemuatan ulang dan pembersihan. Nol sesi dan jendela uji tersisa. [Skill login](../../../tests/live_native_auth.py) lulus lewat registrasi langsung dan tertunda. Seluruh 57 berkas plugin profil default tetap sama dengan `6b9b106`. Validator eksperimen memperingatkan akses variabel lingkungan di skill dan impor internal Hermes pada host skrip. Peringatan manifest WhatsApp juga muncul pada pembanding F6. Uji login terbatas pada panduan dan regresi lokal. Tidak ada pengujian Windows fisik, dialog autentikasi nyata atau pengiriman ke situs publik.

#### Pergantian versi lewat pengelola plugin Hermes

17 Desember 2026 · macOS 27.2.1 arm64 · Chrome 159.0.8154.107 · Hermes 1.0.2 (`750c82d8c6ea`) · Python 3.14.9 · satu profil Hermes sementara, satu origin loopback dan data sintetis.

Uji manual memakai sumber Git lokal yang sama pada ketiga pemasangan. Jalankan `hermes plugins install` dengan URL Git lokal, `--force --ref` diikuti SHA lengkap revisi, serta `--enable --yes-deps` dalam profil uji terisolasi. Periksa HEAD hasil pemasangan dan muat provider dalam proses baru setiap kali. Pilih Chrome asli melalui CDP. Pertahankan direktori data profil selama penggantian versi.

| Revisi | Pemeriksaan | Hasil |
|---|---|---|
| F7 `dba80ca` | Pasang [katalog navigasi Threads](../../examples/threads-navigation.json) dan [paket riset](../../../tests/fixtures/sites/riset/manifest.json) dengan origin dan rute lokal. Baca tautan pesan, klik kontrol riset dan jalankan peluncur `hitung_baru`. | Tautan cocok, hasil terbaru terbuka dan satu entri baru terhitung. |
| Stabil `6b9b106` | Periksa bahwa modul pelaksana ekstensi dan tool model eksperimen tidak tersedia. Klik tombol halaman dengan `browser_exec` native. Bandingkan SHA-256 berkas katalog, indeks, ikatan pekerjaan, peluncur dan basis data kemajuan. | Hasil terbaru terbuka. Delapan berkas uji tetap identik. |
| F7 `dba80ca` | Bandingkan ulang delapan berkas sebelum pemakaian. Nonaktifkan, pulihkan, lalu hapus katalog Threads. Klik kontrol riset dan jalankan peluncur yang sama atas data yang sama. | Seluruh berkas cocok sebelum pemakaian. Pembaca melaporkan `no_package` setelah pelepasan Threads. Riset tetap berfungsi dengan nol entri baru. |

Kelima tugas mempertahankan pembersihan jendela. Handler dan skema native tetap utuh pada ketiga pemuatan provider. Peluncur dijalankan langsung tanpa model. Uji ini tidak mencakup pemicu cron selama versi stabil aktif, akses Threads publik, atau penghapusan penuh data plugin. Validasi dan 522 uji unit lulus lagi. Seluruh 57 berkas instalasi default tetap sama dengan `6b9b106`.

Percobaan awal dengan `HERMES_INSTALL_STATE_DIR` yang ditentukan peluncur ditolak saat Hermes hendak menyiapkan dependensi. Pada pemeriksaan pemasangan nonaktif, cache profil sementara masih ditulis ketika direktori hendak dibersihkan. Sisa direktori uji dibersihkan setelah prosesnya berakhir. Uji aktif di atas menggunakan lingkungan instalasi milik profil sementara dan menunggu proses uji selesai sebelum pembersihan.

## Verifikasi setiap tahap

Dari akar checkout, jalankan kelompok unit relevan sebelum dan sesudah perubahan. Catat hasil pembanding dan kandidat secara terpisah.

```sh
hermes --run-module unittest discover -s tests -p 'test_site_*.py'
hermes plugins validate .
hermes --run-module unittest discover -s tests -p 'test_*.py'
git diff --check
```

| Tahap | Perintah tambahan pada profil sementara |
|---|---|
| F1 dan F7 | `hermes --run-module unittest discover -s tests -p live_site_publishing.py` |
| F2, F5, F6 dan F7 | `hermes --run-module unittest discover -s tests -p live_site_no_agent.py` setelah berkas uji dibuat di F2 |
| F3, F4 dan F7 | `hermes --run-module unittest discover -s tests -p live_site_packages.py` |
| F4 | `hermes --run-module unittest discover -s tests -p live_site_controls.py`, `hermes --run-module unittest discover -s tests -p live_site_reader.py` dan `hermes --run-module unittest discover -s tests -p live_native_auth.py -k SignInSkill` |
| F7 | `hermes --run-module unittest discover -s tests -p live_site_actions.py`, `hermes --run-module unittest discover -s tests -p live_site_observer.py`, uji kontrol dan skill F4 serta uji native lintas tahap dalam [PRD](../specs/2026-12-16-site-extensions-design.md#pengujian-lintas-tahap) |

Untuk setiap hasil, tulis commit, lingkungan, kasus, hasil aktual, jumlah panggilan model, efek lokal dan sisa jendela. Jangan menghitung nol tes sebagai kelulusan. Ulangi pemeriksaan privasi pada perubahan yang akan di-commit. Buat commit lokal per hasil yang telah diverifikasi. Tidak ada tahap yang otomatis melakukan deploy, push atau merge.
