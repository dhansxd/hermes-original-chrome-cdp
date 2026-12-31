# 01 · Audit statis Site Extensions

> Arsip audit atau riset per revisi. Lihat [PRD](PRD.md) dan [status implementasi](04-Backlog.md#status-kode-0021130) untuk keadaan terbaru.

[PRD](PRD.md) · [Riset](02-Riset.md) · [Tugas](04-Backlog.md)

**Tanggal potret:** 25 Desember 2026. Audit perilaku dan ketergantungan untuk desain migrasi, bukan uji live. Tidak ada pembaruan Git, checkout, impor plugin, perubahan profil, pembacaan isi Vault atau pengujian akun. Semua referensi GitHub pada temuan di bawah dipatok ke revisi yang diteliti.

## A · Bukti baseline

| Objek | Identitas | Cara memaknai |
|---|---|---|
| GitHub [codex/chrome-site-extensions](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/plugin.yaml) | `b445451cc1a39193ed80f4ff2e770c1509bccda0` · 0.22.0 | Snapshot branch yang dipilih, bukan branch main plugin. |
| Plugin terpasang | `f923cc991db50f2e4d7890484430a7b9b88158b1` · 0.22.0 | HEAD detached di `~/.hermes/plugins/original-chrome-default`. Tidak ada beda file terlacak terhadap HEAD saat pemeriksaan. |
| Ref lokal remote tracking | `a10661792369c0a6bd8ea493bc184b87ab1f1364` | Berbeda dari API GitHub dan HEAD aktif. Jangan menganggap ref lokal sebagai keadaan remote saat ini. |
| Hermes yang ada di disk | `codex/hermes-custom` | Bukan bukti bekerja pada Main murni. Tidak mengubah checkout. |
| [Hermes Main](https://github.com/NousResearch/hermes-agent/blob/08a4f6f0e953b87625e6eac635aec308ae85237b/pyproject.toml) | `08a4f6f0e953b87625e6eac635aec308ae85237b` · manifest 1.0.6 | Target pembanding hanya dari source. Verifikasi runtime tetap diperlukan. |

**Metode.** Baca commit dan [tree rekursif GitHub](https://api.github.com/repos/dhansxd/hermes-original-chrome-cdp/git/trees/b7d18521fb4fc31cc16ebebb6dae03ae8dba8a6d?recursive=1) yang tidak terpotong, bandingkan ID blob per path terhadap daftar objek HEAD terpasang, tinjau kode, panduan, desain dan pengujian terkait. Untuk file identik, sumber lokal dipakai juga sebagai bukti isi branch. Bandingkan ulang bila pin berubah. Selisih isi bukan bukti urutan leluhur commit.

| Ukuran | Branch | Terpasang |
|---|---:|---:|
| File terlacak | 124 | 128 |
| Path dengan isi identik | 110 | 110 |
| Path bernama sama dengan isi berbeda | 14 | 14 |
| Hanya pada sisi tersebut | 0 | 4 |
| Berkas `tests/test_*` | 22 | 23 |
| Berkas `tests/live_*` | 22 | 24 |
| Definisi fungsi/metode Python bernama `test_*` di berkas tes unit | 530 | 550 |

Hitungan terakhir berasal dari pembacaan AST, bukan jumlah tes yang dikoleksi, unik, dieksekusi atau lulus. Bukti pengujian lama di [HANDOFF](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/HANDOFF.md) tidak otomatis berlaku untuk target baru.

### Seluruh 18 delta

| Kelompok | Path | Tindakan sebelum pengembangan |
|---|---|---|
| Perilaku · berbeda | `plugin.py`, `native_auth.py`, `relay.py` | Lindungi inspeksi prompt terlambat, identifikasi Touch ID dan tujuan dialog, dukungan fokus sementara serta pemulihan fokus. |
| Instruksi · berbeda | `skills/chrome-profiles/SKILL.md` | Bedakan dukungan handle sementara custom dari kemampuan Main. Pertahankan prioritas paket dan pemeriksaan pascaaksi. |
| Dokumen · berbeda | `HANDOFF.md`, `PLAN.md`, `README.md`, `docs/CREDENTIAL-ENTRY.md`, `docs/TUTORIAL.md`, `docs/superpowers/plans/2026-12-17-browser-first.md` | Arsipkan riwayat bukti, tulis kontrak baru terpisah dari bukti lama. |
| Tes · berbeda | `tests/live_native_auth.py`, `tests/test_auth_prompt.py`, `tests/test_provider.py`, `tests/test_relay.py` | Bandingkan ekspektasi pada kedua revisi sebelum menyesuaikan tes. |
| Hanya terpasang | `chrome_captcha.py`, `tests/live_focus.py`, `tests/live_verification.py`, `tests/test_chrome_captcha.py` | Catat pemeriksaan status di tab asli dan bukti pengujian yang hilang bila hanya memakai sumber GitHub. |

Jangan menyamakan modul pemantau tantangan dengan jaminan lulus. Jangan menjadikan kemampuan tambahan di disk sebagai alasan menimpa pemasangan aktif. **T01–T04** harus menyimpan acuan regresi dua sisi.

## B · Temuan dan dampak pada PRD

Prioritas menyatakan dampak jika langsung mengganti mesin, bukan bahwa sistem sekarang pasti gagal. **Fakta** di kolom kedua; **risiko dan respons desain** di kolom ketiga. Nomor baris untuk branch GitHub, bukan salinan terpasang.

| ID | Fakta dan bukti | Implikasi dan keputusan |
|---|---|---|
| A01 · P0 | [AGENTS](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/AGENTS.md#L5-L18) dan [PLAN](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/PLAN.md#L1-L16) menyerahkan aksi halaman ke alat native, membatasi penyimpanan kredensial dan menolak perubahan katalog dari penelusuran biasa. | Kemandirian dan pembelajaran otomatis mengubah kontrak lama. Tulis keputusan pengganti untuk jalur baru, pertahankan kontrak kompatibilitas dan bukan perekam pasif seluruh aktivitas. T03. |
| A02 · P0 | [Provider](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/plugin.py#L181-L210) membentuk sesi dan URL CDP, mengenali nama internal tugas. [Penutupan](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/plugin.py#L238-L271) menyentuh registry supervisor host. [Hook](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/plugin.py#L350-L420) menangani konfigurasi, turn dan rute. | Melepas import saja tidak cukup. Alihkan pemilik proses, identitas, cleanup dan korelasi tugas ke inti. Jangan mematikan supervisor peer. T06–T12. |
| A03 · P0 | [Registrasi](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/plugin.py#L859-L920) memakai context, penyimpanan host, model dan cron. [Daftar API resmi](https://github.com/NousResearch/hermes-agent/blob/08a4f6f0e953b87625e6eac635aec308ae85237b/hermes_cli/data/plugin_api.json) mencakup sejumlah import lama termasuk browser provider, supervisor, konfigurasi dan get_session_env. | Tidak semua import ini API privat. Masalahnya ketergantungan perilaku. Adapter publik menanggung host; inti menolak asumsi penamaan atau lokasi Hermes. T05, T08. |
| A04 · P0 | [Launcher](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/site_runner.py#L59-L81) membentuk skrip yang mengacu ke HERMES_HOME dan lokasi plugin. [Host cron](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/scripts/site_monitor_host.py#L11-L64) memuat dispatcher, registry, hooks dan konteks profil sendiri. | Pekerjaan lama bisa tetap memanggil runtime lama sesudah update. Inventaris launcher, penjagaan pemilik, pengalihan kompatibel dan rollback; jangan bikin dua jadwal. T02, T22. |
| A05 · P0 | [Pemantau](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/site_runner.py#L182-L206) dan [otomasi](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/site_runner.py#L419-L460) memanggil `browser_exec`. [Konteks](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/site_runner.py#L493-L521) membedakan step interaktif dari job. | Mengganti tool chat saja tetap meninggalkan eksekusi latar tergantung host. Satu executor dipakai kedua pintu masuk, dengan identitas dan bukti yang sesuai. T15, T21–T23. |
| A06 · P0 | [Penyimpanan](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/site_packages.py#L21-L23) memakai HERMES_HOME. [Snapshot](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/site_packages.py#L416-L451) bergantung pada pola `BU_NAME` dan `BH_AGENT_WORKSPACE`. Tanpa keduanya dipakai binding terkini. | Mengganti nama daemon berisiko menghilangkan konsistensi versi paket dalam satu pekerjaan. Simpan snapshot tugas eksplisit, tetap hormati revoke, disable, reinstall. T10, T14. |
| A07 · P1 | [Skill](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/skills/chrome-profiles/SKILL.md#L6-L27) memandu prioritas lewat instruksi ke agent. [Reader](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/site_reader.py#L73-L151) sudah memeriksa origin, rute, dokumen, sasaran dan konflik serta membaca ulang binding. | Prioritas belum sama dengan satu pengarah terjamin. Pertahankan pemeriksaan lama, berikan status terstruktur dan bedakan kontrol hilang dari akun salah. T15–T17. |
| A08 · P0 | [Format](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/site_packages.py#L52-L116) menerima versi format 1 dan 2, origin serta pathname eksak. [Instalasi](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/site_packages.py#L333-L361) menolak versi sama dengan isi berbeda. | Menulis kontrol baru ke paket aktif akan merusak kontrak versi. Pisahkan pengetahuan lokal deklaratif. Rute dinamis jangan digeneralisasi otomatis. T14, T17–T19. |
| A09 · P0 | [Pemanggilan](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/site_runner.py#L487-L507) menjalankan modul otomasi Python. [Pembacaan katalog](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/site_packages.py#L436-L451) dapat dilakukan tanpa memuat kodenya. | Data hasil DOM tidak boleh langsung menjadi modul yang dijalankan. Digest membuktikan kesamaan konten, bukan kepercayaan pembuat. Pisahkan paket kode tepercaya dari kontrol hasil belajar. T19–T20. |
| A10 · P0 | [Pencatatan efek](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/site_runner.py#L347-L382) menyimpan niat sebelum aksi dan menahan hasil tidak pasti. [Langkah langsung](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/site_runner.py#L493-L507) memakai konteks lebih sederhana. | Belum ada bukti semua jalur berbagi jaminan yang sama. Target: satu catatan efek lintas workflow, kontrol dan DOM; jangan menganggap timeout izin retry. T16, T21. |
| A11 · P0 | [Site model](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/site_model.py#L18-L64) memakai file draf dan tiket sekali pakai 120 detik yang terkait eksekusi cron. [Observer](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/site_observer.py#L223-L248) juga memeriksa sesi. | Mekanisme ini untuk pesan model, bukan tempat rahasia. Jangan gunakan file draf sebagai penyimpanan sandi. Bedakan ID job, eksekusi, tiket model dan permintaan privat. T23–T25. |
| A12 · P0 | [Relay](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/relay.py#L1-L8) menyebut batas isolasi kooperatif. [Pemilik target](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/relay.py#L38-L71), [tab anak](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/relay.py#L337-L371) dan [pemulihan](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/relay.py#L757-L815) sudah punya logika khusus. | Gunakan relay, bukan sambungan kedua ke seluruh Chrome. Jangan mengklaim isolasi rahasia terhadap kode arbitrer seproses. T07, T11–T13, T25. |
| A13 · P0 | [Lifecycle](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/plugin.py#L726-L825) mengenali wait dan resume per sesi; akhir tugas memiliki semantik cleanup. | Hook tunggu bukan jaminan resume setelah proses mati. Buat checkpoint minimal, timeout, pembatalan, kepemilikan dan bukti pasca-interaksi. T12, T31. |
| A14 · P0 | [Kredensial branch](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/docs/CREDENTIAL-ENTRY.md#L1-L29) mengandalkan host untuk prompt. [Schema Main](https://github.com/NousResearch/hermes-agent/blob/08a4f6f0e953b87625e6eac635aec308ae85237b/tools/browser_vault_tool.py#L1292-L1321) hanya memuat list, fill, save_login, enter_code, unlock. [Telegram Main](https://github.com/NousResearch/hermes-agent/blob/08a4f6f0e953b87625e6eac635aec308ae85237b/plugins/platforms/telegram/telegram_vault_code.py#L83-L103) memakai ForceReply. | Jangan mengasumsikan handle DM custom, registrasi atau input rahasia generik. ForceReply bukan formulir tertutup. Pisahkan login, signup, input privat dan penyimpanan keluaran. T26–T34. |
| A15 · P0 | [Auth native](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/native_auth.py#L557-L631) adalah jalur terpisah dari form web; salinan lokal memiliki perubahan prompt dan fokus. | Jangan mereduksi semua verifikasi menjadi input web, mengubah pilihan manager atau mengganti handler lama tanpa uji. T13, T27, T32. |
| A16 · P1 | [PRD lama](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/docs/superpowers/specs/2026-12-16-site-extensions-design.md) membedakan katalog lintas profil Chrome dari aktivasi per profil dan akun. [Pengikatan](https://github.com/dhansxd/hermes-original-chrome-cdp/blob/b445451cc1a39193ed80f4ff2e770c1509bccda0/site_runner.py#L252-L309) mengelola pilihan dan jeda. | Katalog dapat tersedia lintas profil dalam satu ruang kerja tanpa mengaktifkan pekerjaan baru. Pulihkan pilihan dan histori, termasuk jeda akun lama. T14, T22. |

**Temuan tambahan A17–A19** ada pada [inventaris paket](06-Katalog.md). Risiko yang harus ditangani sebelum mengganti mesin adalah kompatibilitas objek CDP lokal, dependensi skrip yang tersembunyi di dalam teks, dan transfer berkas yang dimulai sebelum submit akhir.

## C · Batas bukti

- Tidak menyatakan semua kombinasi Chrome/Hermes kompatibel. Belum ada pengujian ulang browser, akses Keychain, transaksi, deployment, simulasi atau live test dalam audit ini.
- Tidak mengasumsikan paket yang disebut dalam dokumentasi historis masih terpasang atau aktif hari ini. Daftar aktual diperiksa secara minim data pada G0 nanti.
- Kontrak SDK, pengiriman tombol privat, semantik ownership daemon dan kemampuan jeda lintas restart harus dibuktikan dulu. Tidak menyamakan tersedianya class SDK dengan dukungan seluruh lifecycle.
- Audit ini tidak menilai seluruh keamanan kode atau ketahanan kriptografi. Fokusnya kesetaraan perilaku, ketergantungan, pengelolaan data dan risiko migrasi. Tidak ada temuan di atas yang mengharuskan menonaktifkan fitur lama sekarang.
