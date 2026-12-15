# Site reader implementation plan

Execute inline with `superpowers:executing-plans` on `codex/chrome-site-extensions`. Follow the repository's single-contributor rule.

**Goal** — Prove [stage 1](../specs/2026-12-16-site-extensions-design.md#7-urutan-implementasi-dan-syarat-lulus) with two synthetic origins, one interactive task and two scheduled runs.

**Architecture** — An explicit Python helper in native `browser_exec` matches the current origin and reads a unique scoped target. Use profile-local JSON packages. Keep the checkpoint and loopback test harness in the test only.

**Stack** — Hermes 1.0.2, Browser Harness 0.1.13, original Chrome, Python standard library and existing Hermes test fixtures.

## Global constraints

Preserve the native dispatcher, session hook, authentication and cleanup. Use a temporary Hermes home for browser tests. No live accounts, outbound content, installer, job persistence in the default profile or changes to Hermes.

## 1. Read packages

- [x] In `tests/test_site_reader.py`, exercise `read_site(js, account, target)` with no matching origin, ambiguity, navigation and invalid data. Run `hermes --run-module unittest discover -s tests -p test_site_reader.py` before adding the helper. Expect missing import.
- [x] Add `site_reader.py`. Use the current Hermes home and plugin state directory. Pass only data to a fixed DOM query. Return the matched package, account and target or a reason for skipping. Repeat the unit tests.

## 2. Prove the route

- [x] Add `tests/live_site_reader.py` with two local pages, two JSON packages, an interactive run and two Gateway ticks. Use the same account and target labels across repeated sessions. Assert origin, target, checkpoint, actual tool receipts, no page writes and unchanged pre-existing windows.
- [x] Run `hermes --run-module unittest discover -s tests -p live_site_reader.py`. Compare against `6b9b106` on the same fixtures for native reading and cleanup. Record the installed versions, differences and test limits in the plan.
- [x] Update the existing Chrome skill with the proven invocation. Run the whole unit suite, plugin validation and `git diff --check`. Review and commit the stage locally.

## Hasil tahap 1 pada 16 Desember 2026

Kandidat `afe7639` memakai Hermes 1.0.2 (`750c82d8c6ea`), Browser Harness 0.1.13, Chrome asli 159.0.8154.59, Python 3.14.9 dan macOS 27.2.1 arm64. Kedua uji memakai alat native, dua origin loopback dengan port berbeda, satu sesi CLI dan dua sesi cron yang selesai pada Gateway asli. Respons model ditentukan di server uji lokal. Tidak ada pemanggilan model produksi.

| Pemeriksaan | Pembanding `6b9b106` | Kandidat `afe7639` |
|---|---|---|
| Suite unit | 392 lulus | 399 lulus |
| Validasi plugin | Lulus | Lulus |
| Urutan chat dan dua jadwal | Lulus dalam 137,147 detik | Lulus dalam 137,453 detik |
| Dua halaman per sesi | Enam pembacaan DOM native | Enam kecocokan paket, akun dan target. Kedua sesi cron menerima panduan pembaca dari skill. |
| Akun salah, target hilang, dua kontrol dalam satu item | Pembaca belum tersedia | Ketiga kasus ditolak pada setiap halaman di ketiga sesi. |
| Penghitung sintetis lintas sesi | Terbaca 0, 1, 2 | Terbaca 0, 1, 2 |
| Efek halaman | Nol klik, input, submit dan perubahan tanda belum dibaca | Sama |
| Kepemilikan | ID tab dan waktu awal dokumen tugas lain tetap. Jendela uji dibersihkan. | Sama |

Waktu di atas mencakup penantian jadwal dan tidak mengukur kecepatan selector. Tidak ada jendela manual terbuka pada awal uji, sehingga pengujian langsung menggunakan tab kontrol milik tugas terpisah. Suite unit mencakup kasus tab manual. Tidak ada pembacaan konten pribadi.

**Batas bukti.** Agent diberi urutan panggilan oleh model simulasi. Uji membuktikan eksekusi, penemuan paket dari profil aktif, serta ketersediaan status lokal antarproses. Belum mengukur keputusan model nyata dalam memilih paket, perilaku penanda pesan dibaca di Threads, atau kesiapan pengiriman. Penghitung berasal dari alat uji, bukan sistem pencatatan kejadian. Instalasi, penggantian versi dan pemulihan paket adalah lingkup tahap 2.

## Catatan implementasi

Pembaca tahap 1 membutuhkan ID akun dan ID objek dari tugas. [`site_reader.py`](../../../site_reader.py) mencari berkas `sites/<id>/<versi>/manifest.json` di direktori data plugin milik profil Hermes aktif. Pada tahap ini hanya ada satu versi cocok untuk setiap origin. Tidak ada pemasang paket atau pemilihan versi terbaru.

Contoh satu paket simulasi tersimpan di `sites/inbox/1/manifest.json`. Saat uji berjalan, server memberikan port sementara.

```json
{
  "format": 1,
  "id": "inbox",
  "version": "1",
  "origins": ["http://127.0.0.1:8000"],
  "catalog": {
    "account": {"selector": "header", "attribute": "data-account"},
    "item": {"selector": "article", "attribute": "data-request"},
    "control": "button"
  }
}
```

Hermes memanggil pembaca secara eksplisit dalam `browser_exec`. Pembaca mengecek origin lengkap sebelum pencarian dan sekali lagi saat membaca DOM. Ia membandingkan atribut akun dan objek secara persis, lalu mencari kontrol di dalam objek itu. Hasil `matched` berarti ada satu kontrol yang tampil menurut pemeriksaan tata letak dan visibilitas. Hasil ini tidak membuktikan tombol dapat diklik, tidak tertutup atau akan menghasilkan aksi tertentu. Kode tidak mengembalikan isi percakapan.

### Pengujian yang dapat diulang

Jalankan dari checkout di Mac dengan akses Chrome yang sudah disiapkan untuk plugin. [Uji langsung](../../../tests/live_site_reader.py) memakai fasilitas `FakeLLMServer` dari checkout Hermes, interpreter yang sudah terpasang dan profil sementara. CLI chat menyalakan Gateway untuk profil itu. Gunakan Gateway yang sama untuk membuat satu job lokal dengan dua eksekusi pada batas menit kalender. Tulis hanya penghitung sintetis di direktori data uji. Hapus profil beserta job ketika pengujian selesai.

```sh
hermes --run-module unittest discover -s tests -p 'test_*.py'
hermes plugins validate .
hermes --run-module unittest discover -s tests -p live_site_reader.py
```

Untuk pembanding, ekspor revisi `6b9b106` ke direktori sementara dengan `git archive`. Jalankan suite unit dari ekspor, lalu jalankan uji langsung dari checkout kandidat dengan `ORIGINAL_CHROME_TEST_SOURCE` menunjuk ke ekspor. Pembanding membaca dua halaman, menghitung kontrol dan memeriksa dokumen tugas lain. Kandidat juga memeriksa paket dan objek. Jangan menjalankan kedua uji Chrome bersamaan karena masing-masing membandingkan jendela native sebelum dan sesudah pengujian.

### Catatan reproduksi

- Sebelum helper dibuat, suite baru gagal pada impor `site_reader`. Setelah implementasi, tujuh tes pembaca lulus.
- CLI chat sudah memiliki Gateway. Mencoba memulai pemilik kedua pada profil yang sama ditolak oleh Hermes. Pengujian memakai satu pemilik melalui CLI resmi. Profil sementara memakai Python dari instalasi aktif agar tidak memasang ulang dependensi.
- Dalam percobaan `browser` saja, agent tidak mendapat akses ke `browser_exec`. Lihat [koreksi temuan audit](../../SITE-EXTENSIONS-AUDIT.md#hasil-pemeriksaan-lokal). Hanya profil sementara yang diberi toolset `browser,terminal`. Server model mengeluarkan panggilan browser yang telah ditentukan. Pengujian memeriksa nama tool sebenarnya pada riwayat tugas.
- Pada jadwal relatif `every 1m`, batas uji 215 detik terlampaui setelah satu eksekusi. Waktu jatuh tempo selanjutnya bergeser melewati pemeriksaan penjadwal. Gunakan jadwal kalender `* * * * *` dengan dua pengulangan dan toleransi waktu, lalu verifikasi sesi yang sudah berakhir.
