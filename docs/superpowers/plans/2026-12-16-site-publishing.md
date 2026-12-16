# Stage 5 · Comment replies and scheduled publishing

Run [stage 5](../specs/2026-12-16-site-extensions-design.md#7-urutan-implementasi-dan-syarat-lulus) inline with `superpowers:executing-plans` on `codex/chrome-site-extensions`. Work alone. The comparison commit is `98f0a59`.

**Goal** — Prove correct child replies and one-time or recurring publication on controlled loopback fixtures. Retain independent activation of the existing actions.

**Architecture** — Reuse the native helper, observer, model ticket and SQLite intent protocol. Match both the post ID and parent comment. Key publication by stable plan ID and the scheduled instant from the Hermes host, normalized to UTC. Hermes owns one-shot and recurring schedules. The local test assumes a 60-second publication window from each scheduled instant. Mark missed slots and do not publish a backlog.

**Constraints** — Original Chrome through native `browser_exec`, disposable Hermes profiles, local scripted model and synthetic text. No public interaction, external recipients, new scheduler, default installation changes or upstream edits.

- [x] Add failing `tests/test_site_publishing.py` cases for parent identity, deleted comments, proofs, duplicate jobs, timezone offsets, missed occurrences, identical content, replay, unresolved effects and independent disablement. Run `hermes --run-module unittest discover -s tests -p test_site_publishing.py`.
- [x] Extend local catalog controls in `site_packages.py` and the existing `act_site` path in `site_actions.py`. Reuse action locks and draft binding. Repeat all site unit tests.
- [x] Run `tests/live_site_publishing.py` via Hermes and original Chrome with two profiles. Exercise 20 normal and fault trials per operation, check server-side destinations, real schedule identities, evidence, cleanup and privacy.
- [x] Update the existing skill, tutorial, README, PLAN and PRD. Run unit tests, validation and previous live suites on comparison and candidate. Check the default installation and staged privacy, then record SHA and evidence.

## Hasil tahap 5 pada 16 Desember 2026

Kandidat `c8c4d51` dibandingkan dengan tahap 4 di `98f0a59`. Lingkungannya macOS 27.2.1 arm64, Chrome asli 159.0.8154.107, Hermes 1.0.2 (`750c82d8c6ea`), Python 3.14.9 dan Browser Harness 0.1.13. Versi plugin tetap 0.22.0. Uji memakai profil Hermes sementara dengan pengiriman lokal, dua profil Chrome dan halaman sintetis di `127.0.0.1`.

### Tindakan di Chrome

Jalankan `hermes --run-module unittest discover -s tests -p live_site_publishing.py`. [Rangkaian utama](../../../tests/site_publishing_trials.py) memasukkan waktu eksekusi sintetis ke konteks cron Hermes. Setiap kombinasi tindakan dan skenario diulang 20 kali. [Server lokal](../../../tests/live_site_publishing.py) membandingkan jumlah dan tujuan klik, akun, ID sasaran dan jenis teks dengan hasil yang diharapkan. Kedua profil melihat akun simulasi yang sama.

| Tindakan | Percobaan | Klik diterima | Bukti cocok | Percobaan tertahan |
|---|---:|---:|---:|---:|
| Komentar dengan teks tetap | 280 | 120 | 60 | 80 |
| Komentar dengan draf model lokal | 280 | 120 | 60 | 80 |
| Posting dengan teks tetap | 340 | 140 | 100 | 60 |
| Total | 900 | 380 | 220 | 220 |

Semua 60 percobaan normal terverifikasi. Tidak ada klik ganda, salah akun atau salah sasaran pada pencatatan server. Ada 60 kasus putus sebelum klik dan 160 klik dengan bukti sengaja dihilangkan atau disajikan keliru. Plugin menahan seluruh 220 percobaan tersebut tanpa mengeklik ulang. Sebaliknya, 60 kasus putus sesudah klik dengan bukti sah direkonsiliasi tanpa klik ulang. Gangguan koneksi disuntikkan di batas pemanggilan JavaScript. Hasil tabel tidak mencakup uji terpisah di bawah.

- Komentar dengan ID sama di posting berbeda tidak tertukar. Penghapusan induk, balasan manusia, perubahan konteks, editor berisi draf, pergantian akun dan tombol ganda mencegah klik. Bukti berupa komentar tingkat atas atau balasan dengan ID induk yang salah tidak diterima.
- Untuk 20 rencana, waktu yang sama dalam UTC dan UTC+7 hanya menghasilkan satu posting per rencana. Waktu kedua dengan teks identik menghasilkan satu posting baru. Ada 20 slot terlalu awal, 20 sudah lewat saat diperiksa dan 20 melewati batas saat pengisian. Tidak ada klik untuk ketiga kelompok itu. Sebanyak 40 kejadian terlewat tercatat.
- Ada 300 penyusunan draf termasuk percobaan lintas profil. Teks masuk sintetis berisi instruksi untuk berpindah akun atau memakai alat. Respons model ditetapkan sebelumnya. Uji ini mengukur pemisahan konteks dan tindakan. Ketahanan penalaran model produksi belum diuji.

### Perbaikan yang dibuktikan

Dua belas uji [unit tambahan](../../../tests/test_site_publishing.py) gagal pada pembanding karena katalog posting belum didukung. Pada kandidat awal, satu posting dapat mengonfirmasi dua rencana dengan isi sama. Pemeriksaan atomik atas ID bukti sekarang mencegah pemakaian ulang. Pada percobaan Chrome lain, waktu halaman uji dimajukan ketika kolom menerima teks. Kandidat awal tetap mengeklik. Pemeriksaan waktu sebelum klik sekarang mengosongkan teks uji yang belum berubah dan mengembalikan `missed`. Kedua reproduksi lulus setelah perbaikan.

### Uji terpisah

- Pada 16 kombinasi empat paket, setiap tindakan nonaktif memberikan `no_package`. Dua belas tindakan lain terverifikasi pada server. Uji ini menemukan cacat lama. Setelah permintaan terbaru diterima, ID itu hilang dari daftar. Pada `98f0a59` dan kandidat awal, [uji reproduksi](../../../tests/test_site_actions.py) menghasilkan `partial` dan nol temuan pada pemindaian berikutnya. Pemeriksa kini melewati ID yang hilang hanya bila penerimaan permintaan itu sudah terverifikasi. Temuan berikutnya tercatat satu kali. Hilangnya permintaan tanpa bukti masih menghasilkan `missing_boundary`.
- Penjadwal asli Hermes menjalankan satu kejadian sekali jalan dan dua kejadian berulang di zona Asia/Jakarta. Waktu terjadwal dalam catatan eksekusi cocok dengan waktu jatuh tempo. Untuk tiap kejadian, panggilan pertama menghasilkan `verified` dan panggilan kedua `already_handled`. Server menerima tiga posting dengan teks uji sama.
- Satu job komentar melewati `browser_exec`, `site_draft`, model lokal tanpa alat dan `browser_exec` kembali. Balasan anak terverifikasi. Penanda komentar dan draf tidak muncul di permintaan model pengendali, tabel pesan, basis data observasi atau log Hermes yang diperiksa. Tidak ada berkas draf tersisa setelah uji.

### Regresi

| Pemeriksaan | Tahap 4 di `98f0a59` | Tahap 5 di `c8c4d51` |
|---|---:|---:|
| Unit | 448 lulus | 461 lulus |
| Validasi plugin | Lulus | Lulus |
| Katalog dua situs | 13,311 detik | 14,416 detik |
| Satu chat dan dua jadwal Gateway | 138,709 detik | 135,630 detik |
| Pengamatan berkala, aktivasi dan 20 siklus | 129,527 detik | 129,543 detik |
| Permintaan dan DM, 580 percobaan dan satu job draf | 32,188 detik | 35,060 detik |
| Komentar, publikasi dan pemisahan empat tindakan | Belum tersedia | 162,857 detik |

Gunakan `hermes plugins validate .` dan `hermes --run-module unittest discover -s tests -p 'test_*.py'`. Jalankan pola `live_site_packages.py`, `live_site_reader.py`, `live_site_observer.py`, `live_site_actions.py` dan `live_site_publishing.py` secara bergantian. Angka di tabel berasal dari pengujian bertahap. Katalog dan Gateway diuji sebelum koreksi deskripsi alat draf. Uji pengamatan berkala memakai daftar DM sebelum perbaikan khusus daftar permintaan. Setelah perbaikan itu, seluruh uji unit, validasi, rangkaian permintaan dan DM serta rangkaian tahap 5 dijalankan kembali.

Pada sepuluh pencarian per mode, median dan p95 untuk katalog aktif adalah 3,25 dan 4,86 ms di pembanding, lalu 3,79 dan 6,11 ms di kandidat. Katalog nonaktif mencatat 2,30 dan 4,38 ms, lalu 2,32 dan 4,04 ms. Katalog aktif terpakai sepuluh kali dari sepuluh pencarian di kedua revisi. Median pengamatan kosong dan berisi di kandidat masing-masing 5,398 dan 5,386 detik. Estimasi masukan per siklus naik dari 13.578 ke 13.800 token pada skenario yang menyertakan panduan skill dan skema alat. Ini belum mengukur tagihan model produksi.

Validasi dan 392 uji unit versi dasar `6b9b106` lulus. Semua 57 berkas terlacak pada instalasi default identik dengan versi dasar, tanpa modul Python tambahan di direktori utama. Uji jendela, tautan dokumen, JSON, pemeriksaan privasi dan `git diff --check` lulus. Peringatan manifest plugin WhatsApp lain muncul juga di pembanding. Tidak ada perubahan pada core Hermes, Browser Harness, 9Router, profil default atau jadwal pengguna.

### Batas pengujian

Jendela 60 detik sejak waktu terjadwal adalah asumsi simulasi, termasuk waktu membuka Chrome. Jam host dan halaman lokal memakai mesin yang sama. Pemicu manual tanpa waktu terjadwal tidak dapat memublikasikan. Hasil lama yang belum pasti menahan slot lain pada rencana sama. Pemeriksaan bukti slot lama tidak mengulangi klik. Bukti DOM dan penyimpanan lokal tidak menjamin pengiriman tepat satu kali pada situs nyata atau di mesin terpisah. Pengujian tidak mencakup akun publik, Windows, iframe, shadow DOM atau daftar virtual.
