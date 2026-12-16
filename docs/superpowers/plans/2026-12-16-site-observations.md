# Stage 3 · Scheduled observation implementation plan

Use `superpowers:executing-plans` inline on `codex/chrome-site-extensions`. Work alone.

**Goal** — Prove [stage 3](../specs/2026-12-16-site-extensions-design.md#7-urutan-implementasi-dan-syarat-lulus) on synthetic pages, including concurrent and interrupted observations.

**Architecture** — Load an optional observation mapping from a stage 2 catalog. A requested observation session links Hermes's active cron occurrence to its selected Chrome device and profile. Native `browser_exec` reads ID attributes and pagination. SQLite stores hashes and aggregate results in profile-local plugin data. Activate with a complete baseline. Each later complete scan commits new identities and its checkpoint together.

**Stack** — Existing Hermes scheduler, fake model, original Chrome via CDP, Python standard library.

## Constraints

Keep native handlers, tool schemas and session routing. No sending, clicking, generated content, live accounts or persistent job in the default profile. Run scheduled tests only in disposable Hermes homes on loopback. Compare to `b96ccd7`.

- [x] Add failing `tests/test_site_observer.py` scenarios. Run `hermes --run-module unittest discover -s tests -p test_site_observer.py`. Cover history, own items, ambiguous rows, overlap across pages and jobs, changed account, partial or reordered results, interruptions, restart and loss of state.
- [x] Add `site_observer.py`, reuse the reader and installer in `site_reader.py` and `site_packages.py`, and record the host identity for explicit scheduled observations in `plugin.py`. Verify with the site unit suite.
- [x] Use `tests/live_site_observer.py` to run the native Hermes scheduler with two simulated sites. Measure 10 empty and 10 populated cycles, timing, dispatch delay, token usage, calls and window ownership. Check receipts, privacy, recovery and absence of effects.
- [x] Update the existing skill, tutorial, PLAN, README and PRD. Run the unit suite, plugin validation and both earlier live tests on the comparison commit and candidate. Check installed files and staged privacy before committing. Record environment, results and limits.

## Hasil pengamatan pada 16 Desember 2026

Kandidat `968ad0a` memakai Hermes 1.0.2 (`750c82d8c6ea`), Browser Harness 0.1.13, Chrome 159.0.8154.107, macOS 27.2.1 arm64 dan Python 3.14.9. Versi plugin tetap 0.22.0. Seluruh uji browser di bawah memakai halaman loopback dan profil Hermes sementara.

### Penjadwal dan pembacaan

Jalankan `hermes --run-module unittest discover -s tests -p live_site_observer.py`. Penguji membuat satu job Hermes dengan zona waktu Asia/Jakarta dan tujuan lokal. Pemicu langsung `trigger_job` diikuti `tick(sync=True)` menjalankan penjadwal, model simulasi, dispatcher, provider dan Chrome asli. Uji membandingkan ID job, ID eksekusi dan kolom jadwal di sisi plugin dengan catatan eksekusi Hermes. Tidak ada perubahan jam sistem. Uji Gateway pada tabel regresi terpisah memakai jadwal per menit.

Satu siklus pembuka membuat titik awal. Proses penjadwal kemudian dimulai ulang untuk 10 siklus, lalu dimulai ulang lagi untuk 10 siklus terakhir. Setiap siklus membaca dua halaman inbox dan dua halaman komentar dengan satu panggilan `browser_exec`. Kedua situs memakai ID yang sama untuk menguji pemisahan. Satu baris bertumpang tindih di setiap pasangan halaman. Daftar kosong berarti tidak ada kejadian baru.

| Hasil | 10 siklus kosong | 10 siklus berisi |
|---|---:|---:|
| Kejadian masuk baru | 0 | 20 |
| Durasi median / p95 (detik) | 5,398 / 5,483 | 5,417 / 5,505 |
| Pemicu sampai permintaan halaman pertama, median / p95 (detik) | 3,049 / 3,133 | 3,065 / 3,229 |
| Estimasi token masukan per siklus, median / p95 | 13.176 / 13.176 | 13.176 / 13.176 |
| Token keluaran yang dilaporkan model simulasi per siklus | 30 | 30 |
| Jendela Chrome tambahan per siklus | 1 | 1 |

P95 memakai peringkat terdekat, sehingga pada 10 sampel nilainya maksimum. Estimasi masukan memakai `estimate_request_tokens_rough` milik Hermes untuk pesan dan skema kedua panggilan model per siklus. Nilai keluaran ditentukan server uji. Angka ini tidak menunjukkan tagihan, kecepatan model produksi atau jeda jadwal Gateway yang berjalan bebas.

Sebanyak 21 eksekusi menghasilkan 42 ringkasan. Empat identitas awal masuk riwayat. Dua puluh kejadian masuk berbeda tercatat sekali, masing-masing 10 dari dua situs. Tidak ada klik, input, submit atau perubahan tanda belum dibaca yang teramati. Penanda isi dan penulis sintetis tidak muncul dalam permintaan utama ke model maupun pesan sesi. Jendela uji bersih pada akhir tiap kelompok. Tidak ada jendela manual terbuka saat pengujian. Uji regresi juga menjaga tab kontrol milik tugas lain.

### Gangguan dan pemulihan

- Dua proses pembaca independen, dua ID job dan dua profil Chrome simulasi memakai satu akun dan catatan yang sama. Untuk satu kejadian, jumlah baru masing-masing 0 dan 1. Kasus interupsi memutus pembacaan sebelum halaman kedua lalu mengulang dari batas terakhir.
- Simulasi menguji pesan sendiri, permintaan yang berpindah wadah, ID atau penulis tidak jelas, daftar terputus, perubahan akun atau profil, arah yang bertentangan, tautan di luar cakupan, putaran halaman, serta hilangnya status. Uji perubahan akun di antara dua halaman memakai respons pembaca simulasi.
- Modul belum tersedia pada pembanding tahap 2. Pada kandidat awal, riwayat terlambat sempat dihitung baru, baris ambigu menahan baris valid, hilangnya baris riwayat membuat item lama terhitung lagi, paket yang dinonaktifkan saat pembacaan terakhir masih bisa dicatat, dan SQLite yang gagal dibuka mengganggu pemilihan sesi. Setiap kasus memiliki uji yang gagal sebelum perbaikan lalu lulus setelahnya.
- Pengamat memerlukan daftar berurutan dari terbaru ke terlama, ID stabil, penulis yang bisa dibandingkan dengan akun aktif, serta penanda halaman akhir. Tautan berikutnya harus tetap pada origin dan pathname yang sama. Daftar virtual, iframe, shadow DOM, akun sungguhan, proses Windows dan efek membaca inbox nyata belum diuji di tahap ini. Tidak ada aksi kirim atau pembuatan draf.

### Regresi dan perbandingan

| Pemeriksaan | Dasar `6b9b106` | Tahap 2 `b96ccd7` | Tahap 3 `968ad0a` |
|---|---:|---:|---:|
| Uji unit | 392 lulus | 413 lulus | 429 lulus |
| Validasi plugin | Lulus | Lulus | Lulus |
| Satu chat dan dua jadwal Gateway, `live_site_reader.py` | 136,094 dtk, DOM native | 139,257 dtk, paket | 136,314 dtk, paket |
| Dua paket, tiga tugas, pembaruan, redirect dan pemulihan, `live_site_packages.py` | Belum ada | Lulus | Lulus |
| Pembacaan 21 siklus termasuk aktivasi, `live_site_observer.py` | Belum ada | Belum ada | Lulus, 132,204 dtk |

Pada `live_site_packages.py` penguji juga mengukur pencarian kontrol di dua halaman yang sudah dimuat. Tiap mode memakai lima pembacaan per situs, 10 total, dalam satu panggilan native yang menjalankan kedua mode. Saat katalog nonaktif, pembaca mengembalikan `no_package` dan penguji memakai selector langsung yang sudah diketahui. Tanpa model, token atau koreksi. Durasi di bawah tidak mencakup navigasi.

| Mode | Pembanding tahap 2, median / p95 | Kandidat, median / p95 | Pemakaian katalog sebelum pencarian langsung |
|---|---:|---:|---:|
| Aktif | 2,59 / 4,04 ms | 2,14 / 3,11 ms | 10/10 |
| Nonaktif | 2,51 / 3,90 ms | 2,52 / 2,91 ms | 0/10 |

Sampel kecil ini menguji pemilihan jalur, tanpa kesimpulan mengenai percepatan pada situs nyata. Validasi plugin, tautan lokal, contoh JSON, pemindaian privasi dan `git diff --check` lulus. Seluruh 57 berkas terlacak pada instalasi default identik dengan `6b9b106`. Tidak ada modul Python tambahan pada direktori utama plugin default. Tidak ada job simulasi yang dibuat di profil default.
