# Melanjutkan pekerjaan

Kontrak versi stabil ada di [PLAN.md](PLAN.md). Baca [aturan repo](AGENTS.md) dan [tutorial](docs/TUTORIAL.md). Bandingkan perubahan terhadap revisi yang sedang terpasang melalui alat bawaan Hermes.

Lanjutkan [eksperimen ekstensi per situs](PLAN.md#site-extensions-experiment) di `codex/chrome-site-extensions`. Baca [PRD ekstensi](docs/superpowers/specs/2026-12-16-site-extensions-design.md) dan ikuti [rencana fondasi F1–F7](docs/superpowers/plans/2026-12-16-site-extension-host.md) mulai dari [F3, siklus hidup paket](docs/superpowers/plans/2026-12-16-site-extension-host.md#f3-siklus-hidup-paket). F1 memisahkan riwayat. F2 memantau daftar lokal tanpa model. Saat menghapus paket di F3, cabut ikatan di bawah direktori paket agar peluncur lama tetap tidak aktif. Periksa ulang peluncur dan pembersihan setelah pembaruan Hermes. Tahap 0–6 dan cabang katalog lama hanya untuk referensi.
