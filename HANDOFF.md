# Melanjutkan pekerjaan

Kontrak versi stabil ada di [PLAN.md](PLAN.md). Baca [aturan repo](AGENTS.md) dan [tutorial](docs/TUTORIAL.md). Bandingkan perubahan terhadap revisi yang sedang terpasang melalui alat bawaan Hermes.

Lanjutkan [eksperimen ekstensi per situs](PLAN.md#site-extensions-experiment) di `codex/chrome-site-extensions`. Baca [PRD ekstensi](docs/superpowers/specs/2026-12-16-site-extensions-design.md) dan lanjutkan [F7, pelepasan dan regresi](docs/superpowers/plans/2026-12-16-site-extension-host.md#f7-pelepasan-dan-regresi). Mulai dengan menyimpan hasil pembanding empat simulasi sosial. Pertahankan batas loopback dan uji kesetaraan sebelum melepas logika sosial dari runtime bersama. Tahap 0–6 dan cabang katalog lama hanya untuk referensi.

F1 memisahkan riwayat. F2 memantau daftar lokal tanpa model. F3 mengelola paket. [Ekstensi riset uji](tests/fixtures/sites/riset/automation.py) menyatukan kontrol langsung F4, penghitung tanpa model F5 dan [ringkasan opsional F6](docs/TUTORIAL.md#use-a-model-for-one-step). Jadwal dan kemajuan kedua pekerjaan terpisah. Periksa [hasil uji F6](docs/superpowers/plans/2026-12-16-site-extension-host.md#hasil-uji-f6) sebelum memindahkan draf. Satu panggilan plugin dapat memicu beberapa permintaan HTTP dan meneruskan masukan ke model utama saat layanan pilihan gagal. Ulangi tes peluncur, konteks profil dan pembersihan setelah pembaruan Hermes.

[Perbaikan waktu tunggu dan panduan login](docs/superpowers/plans/2026-12-16-site-extension-host.md#perbaikan-dari-pemakaian-harian) lulus uji lokal. Keputusan model pada dialog nyata masih perlu diamati. Instalasi default tetap di `6b9b106`.
