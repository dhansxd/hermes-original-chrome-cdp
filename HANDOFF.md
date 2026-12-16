# Melanjutkan pekerjaan

Kontrak versi stabil ada di [PLAN.md](PLAN.md). Baca [aturan repo](AGENTS.md) dan [tutorial](docs/TUTORIAL.md). Bandingkan perubahan terhadap revisi yang sedang terpasang melalui alat bawaan Hermes.

Lanjutkan [eksperimen ekstensi per situs](PLAN.md#site-extensions-experiment) di `codex/chrome-site-extensions`. Baca [PRD ekstensi](docs/superpowers/specs/2026-12-16-site-extensions-design.md) dan lanjutkan [F6, model opsional](docs/superpowers/plans/2026-12-16-site-extension-host.md#f6-model-opsional). F1 memisahkan riwayat. F2 memantau daftar lokal tanpa model. F3 mengelola paket. F4 menyediakan [kontrol bernama](docs/TUTORIAL.md#use-named-controls). F5 menjalankan [pekerjaan kode](docs/TUTORIAL.md#run-an-extension-without-a-model) dalam proses `no_agent` Hermes. Mulai F6 dari pekerjaan terpisah `ringkas_baru` di [ekstensi riset uji](tests/fixtures/sites/riset/automation.py). Pertahankan nol panggilan model untuk `hitung_baru`. Simpan kemajuan ringkasan hanya setelah ada hasil. Ulangi tes peluncur dan pembersihan setelah pembaruan Hermes. Tahap 0–6 dan cabang katalog lama hanya untuk referensi.

[Perbaikan waktu tunggu dan panduan login](docs/superpowers/plans/2026-12-16-site-extension-host.md#perbaikan-dari-pemakaian-harian) lulus uji lokal. Keputusan model pada dialog nyata masih perlu diamati. Instalasi default tetap di `6b9b106`.
