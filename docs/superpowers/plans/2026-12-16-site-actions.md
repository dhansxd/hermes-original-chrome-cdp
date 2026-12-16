# Stage 4 · Controlled inbox simulations

Execute [stage 4](../specs/2026-12-16-site-extensions-design.md#7-urutan-implementasi-dan-syarat-lulus) inline with `superpowers:executing-plans` on `codex/chrome-site-extensions`. Work alone. Baseline `ab89009`.

**Goal** — Verify acceptance, fixed DM replies and model-assisted DM replies on local simulations. Preserve native Chrome, Hermes and existing catalogs.

**Architecture** — Use the stage 3 run, account binding and event ledger. In native `browser_exec`, lock one destination, recheck the page, commit intent before clicking and require DOM evidence before marking events complete. Hold ambiguous outcomes across restarts. Pass only synthetic text to a separate tool-free `ctx.llm` call, using an opaque task-bound reference.

**Constraints** — Disposable Hermes profiles, loopback pages and a local scripted model. No real inboxes, external recipients, live model, comment or publishing actions. No changes to upstream code, login flow, native tool schema or default installation.

- [x] Add failing tests in `tests/test_site_actions.py` for observed-event eligibility, reservation, interrupted actions and proof. Run `hermes --run-module unittest discover -s tests -p test_site_actions.py`.
- [x] Add optional declarative simulation controls to `site_packages.py` and implement the native helper in `site_actions.py`. Exercise request, text and draft paths separately. Keep message bodies out of reports and the ledger.
- [x] Exercise isolated host drafting, changed account or target, intervening human drafts and messages, conflicting workers, prompt injection and disabled packages. Run the site suite.
- [x] Use `tests/live_site_actions.py` with the real Chrome dispatcher, scheduler and local model endpoint. Verify at least 20 normal trials per operation plus fault repetitions, effect counts, reconciliation, privacy and cleanup.
- [x] Run the previous three live suites, unit tests and plugin validation on comparison and candidate. Check the installed copy, staged privacy and documentation. Record evidence, versions and limitations.

## Hasil tahap 4 pada 16 Desember 2026

Kandidat `9a18506` diuji pada macOS 27.2.1 arm64, Chrome asli 159.0.8154.107, Python 3.14.9, Hermes 1.0.2 (`750c82d8c6ea`) dan Browser Harness 0.1.13. Plugin tetap versi 0.22.0. Semua halaman dan endpoint model berjalan di loopback. Profil Hermes sementara dihapus setelah uji.

### Tindakan dan bukti

Jalankan `hermes --run-module unittest discover -s tests -p live_site_actions.py` pada Mac dengan dua profil Chrome. [Penguji](../../../tests/live_site_actions.py) memuat dua katalog dan memeriksa penerima, akun serta jenis hasil pada endpoint simulasi. [Rangkaian gangguan](../../../tests/site_action_trials.py) memakai dispatcher native dengan konteks eksekusi cron sintetis. Dua tugas terpisah memilih dua profil Chrome asli dan membuka akun situs simulasi yang sama. Uji terpisah menjalankan satu job melalui penjadwal asli dari awal sampai bukti akhir.

| Skenario, 20 percobaan per kolom yang berlaku | Terima | DM tetap | DM model | Hasil |
|---|---:|---:|---:|---|
| Normal dan periksa ulang | 20 | 20 | 20 | Terverifikasi, tidak ada klik kedua |
| Putus tepat sebelum klik | 20 | 20 | 20 | 0 klik, niat tersimpan dan tertahan |
| Putus setelah klik | 20 | 20 | 20 | Rekonsiliasi berhasil tanpa klik ulang |
| Klik tanpa bukti di halaman | 20 | 20 | 20 | Satu klik per kasus, tetap tertahan |
| Akun berubah sebelum klik | 20 | 20 | 20 | Dibatalkan |
| Dua kontrol identik | 20 | 20 | 20 | Dibatalkan |
| Perebutan sasaran di dua profil | 20 | 20 | 20 | Satu efek per sasaran, terverifikasi |
| Draf manusia sebelum pengisian | — | 20 | 20 | Tidak ditimpa |
| Edit manusia saat pengisian | — | 20 | 20 | Edit dipertahankan, tidak dikirim |
| Pesan masuk lebih baru | — | 20 | 20 | Konteks lama ditolak |
| Pengguna sudah menjawab | — | 20 | 20 | Dilewati |
| Total | 140 | 220 | 220 | 580 |

Dari 580 percobaan, 180 terverifikasi, 120 tertahan dan 280 dibatalkan atau dilewati tanpa klik. Server mencatat 240 klik, terdiri dari 180 dengan bukti akhir dan 60 tanpa bukti di DOM. Tidak ada klik dengan akun, sasaran atau jenis balasan yang salah. Pada 60 kasus lain yang tertahan, pemanggilan putus setelah niat dicatat dan sebelum klik. Gangguan koneksi disuntikkan pada batas pemanggilan JavaScript native. Uji ini tidak memutus jaringan fisik atau mematikan Chrome milik pengguna.

Bukti penerimaan memerlukan hilangnya permintaan dan munculnya ID percakapan aktif yang unik untuk permintaan itu. Bukti DM memerlukan ID pesan keluar baru, penulis yang benar, urutan sesudah pesan sasaran dan kecocokan isi. Riwayat disimpan dengan sidik hash. SQLite membatasi satu niat yang belum selesai per sasaran. Masih ada celah antara pencatatan dan perubahan di situs. Tidak ada jaminan pengiriman tepat satu kali pada situs nyata.

### Jalur model dan privasi

- Rangkaian massal membuat 240 panggilan draf, termasuk dua penyusunan untuk setiap sasaran yang diperebutkan. Seluruh pesan pelanggan uji memuat instruksi menyesatkan untuk berpindah akun atau memakai alat. Model lokal mengembalikan respons yang sudah ditentukan. Uji membuktikan pemisahan jalur data dan tindakan, tanpa menilai ketahanan penalaran model produksi.
- Satu job tambahan melewati `browser_exec`, `site_draft`, `ctx.llm.complete` dan `browser_exec` kembali. Hanya dua pesan sistem dan pengguna yang diterima jalur draf, tanpa alat. Satu balasan model diverifikasi pada halaman. Penanda isi pesan dan draf tidak muncul pada permintaan model pengendali, pesan sesi, berkas log Hermes yang diperiksa atau basis data observasi. Tidak ada berkas draf tersisa. Job ini dihitung terpisah dari 580 percobaan.
- Tiket sekali pakai terikat ke sesi dan eksekusi. Teks sintetis disimpan sementara dalam berkas privat. Pengujian mencakup kedaluwarsa, interupsi saat menyusun draf, penolakan instruksi tambahan dari keluaran model, pembuangan draf ketika konteks berubah, serta penyusunan ulang setelah pesan baru diamati. Python native tetap memiliki akses ke profil lokal. Mekanisme ini tidak mengisolasi kode Python berbahaya.
- Pada kandidat awal, ID keluaran ganda sempat diterima sebagai bukti, draf setelah balasan manual masih bisa dipakai ulang, dan hasil model yang datang terlambat dapat membuat ulang berkas sesi yang sudah dihentikan. Masing-masing kasus gagal sebelum perbaikan dan lulus setelahnya. Uji awal juga membuktikan modul tindakan dan alat draf belum tersedia di pembanding tahap 3.

### Regresi

| Pemeriksaan | Tahap 3 `ab89009` | Tahap 4 `9a18506` |
|---|---:|---:|
| Unit | 429 lulus | 448 lulus |
| Validasi plugin | Lulus | Lulus |
| Katalog dan rute, dua situs | 13,245 detik | 13,689 detik |
| Satu chat dan dua jadwal Gateway | 138,687 detik | 137,983 detik |
| Pengamatan berkala, aktivasi dan 20 siklus | 130,189 detik | 136,487 detik |
| Tindakan dan penyusunan draf | Belum tersedia | 2 uji lulus dalam 33,597 detik |

Jalankan `hermes plugins validate .`, lalu `hermes --run-module unittest discover -s tests -p 'test_*.py'`. Untuk uji langsung, gunakan pola `live_site_packages.py`, `live_site_reader.py`, `live_site_observer.py` dan `live_site_actions.py` secara bergantian. Pengukuran pencarian kontrol pada kandidat mencatat median / p95 2,13 / 2,85 ms untuk katalog aktif dan 2,30 / 2,74 ms untuk katalog nonaktif. Pembanding mencatat 2,13 / 3,78 ms dan 2,32 / 3,18 ms. Setiap mode mencakup sepuluh pencarian di halaman siap pakai, lima per situs. Katalog aktif terpakai 10/10, tanpa koreksi.

Pada uji pengamatan, estimasi masukan Hermes per siklus berubah dari 13.176 menjadi 13.578 token. Kenaikan 402 token terukur pada skenario yang menyertakan skema tool dan panduan skill. Angka itu belum mengukur tagihan model produksi. Median siklus kosong dan berisi pada kandidat masing-masing 5,398 dan 5,370 detik. Satu jendela tugas per siklus, tanpa perubahan pada tab kontrol. Tidak ada jendela manual terbuka saat pengujian.

Validasi dan 392 uji unit pada `6b9b106` lulus. Seluruh 57 berkas terlacak pada instalasi default identik dengan revisi itu. Tidak ada modul Python tambahan di direktori utamanya. Panduan, tautan, contoh JSON, pemeriksaan privasi dan `git diff --check` lulus. Peringatan manifest plugin WhatsApp lain muncul juga pada pembanding dan tidak menghalangi uji. Tidak ada perubahan pada core Hermes, Browser Harness, 9Router atau jadwal profil default. Windows, situs publik, iframe, shadow DOM dan model produksi berada di luar pengujian ini.
