# Melanjutkan pekerjaan

Kontrak versi stabil ada di [PLAN.md](PLAN.md). Baca [aturan repo](AGENTS.md) dan [tutorial](docs/TUTORIAL.md). Bandingkan perubahan terhadap revisi yang sedang terpasang melalui alat bawaan Hermes.

[Eksperimen ekstensi per situs](PLAN.md#site-extensions-experiment) berada di `codex/chrome-site-extensions`. [F1–F7](docs/superpowers/plans/2026-12-16-site-extension-host.md#hasil-uji-f7) sudah diuji di halaman lokal. Baca [PRD](docs/superpowers/specs/2026-12-16-site-extensions-design.md) dan [contoh siklus paket](docs/TUTORIAL.md#try-a-complete-package-lifecycle). Tahap 0–6 dan cabang katalog lama adalah referensi historis.

[Paket Threads opsional](docs/TUTORIAL.md#use-the-optional-threads-controls) tetap menyediakan [enam kontrol](docs/superpowers/plans/2026-12-17-threads-controls.md) untuk Chrome desktop bahasa Indonesia. Versi 3 menambah [pemantauan pesan dan permintaan tanpa model](docs/TUTORIAL.md#monitor-the-threads-inbox-and-requests). Pemasangan tidak membuat jadwal. [Hasil uji](docs/superpowers/plans/2026-12-17-threads-monitor.md) membedakan perubahan aktivitas dari jumlah pesan masuk. Baris permintaan yang terisi baru diuji dengan data sintetis.

Versi 4 menambahkan [pembacaan percakapan yang sedang terbuka](docs/TUTORIAL.md#read-an-open-threads-conversation). Panggil `baca_percakapan` lewat `run_site_step` di sesi browser untuk memeriksa pengirim, arah dan urutan pesan yang dimuat. [Uji percakapan pribadi](docs/superpowers/plans/2026-12-17-threads-context.md) tidak mencakup grup atau pengiriman balasan. Pemantauan daftar tetap terpisah.

[Ekstensi sosial uji](tests/fixtures/sites/sosial/automation.py) dipasang terpisah bersama katalog pengamatan per rute. Simulasi hanya berjalan di `127.0.0.1` melalui `run_site_step` pada sesi cron `site-observe`. Tool umum `site_model` hanya menerima tiket sekali pakai. Jangan menghidupkan kembali `site_draft` atau menganggap waktu mulai skrip `no_agent` sebagai waktu jadwal dari Hermes. Penghapusan mencabut akses. Hermes tetap mengelola jadwal.

F1 memisahkan riwayat. F2 memantau daftar lokal tanpa model. F3 mengelola paket. [Ekstensi riset uji](tests/fixtures/sites/riset/automation.py) menyatukan kontrol langsung F4, penghitung tanpa model F5 dan [ringkasan opsional F6](docs/TUTORIAL.md#use-a-model-for-one-step). Jadwal dan kemajuan kedua pekerjaan terpisah. Periksa [hasil uji F6](docs/superpowers/plans/2026-12-16-site-extension-host.md#hasil-uji-f6) saat menggunakan model. Satu panggilan plugin dapat memicu beberapa permintaan HTTP dan meneruskan masukan ke model utama saat layanan pilihan gagal. Ulangi tes peluncur, konteks profil dan pembersihan setelah pembaruan Hermes.

[Perbaikan waktu tunggu dan panduan login](docs/superpowers/plans/2026-12-16-site-extension-host.md#perbaikan-dari-pemakaian-harian) lulus uji lokal. Keputusan model pada dialog nyata masih perlu diamati. Instalasi default tetap di `6b9b106`.
