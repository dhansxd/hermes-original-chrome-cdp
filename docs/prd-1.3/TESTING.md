# Uji pengembangan terisolasi

**Aturan uji nyata terbaru:** ikuti [kontrak](CONTRACT.md). Hanya agen Hermes Main asli yang bertindak di situs. Pasang SHA kandidat lewat pengelola plugin Hermes Main di `HERMES_HOME` uji terpisah; pertahankan `HOME` pengguna, Chrome asli yang sudah berjalan, profil yang sudah login dan endpoint CDP aslinya. Skrip hanya untuk prasyarat, pengamatan dan pemulihan. Instruksi lama yang meluncurkan Chrome, membuat profil browser, memakai simulasi atau menjalankan aksi langsung melalui dispatcher adalah arsip, bukan prosedur penerimaan. Untuk pengembangan R08 dan pemanggilnya, bandingkan kondisi setara sebelum dan sesudah: target, intervensi, hasil situs, kelanjutan dan jumlah pengiriman. Langkah manual tambahan pada alur otomatis adalah regresi; bukti tidak sebanding berarti belum terbukti. Windows dilewati. Gunakan penanda sesuai T25/V35 sebelum data privat nyata.

**Kebijakan aktif pengujian model:** gunakan hanya **Flagship**, provider **9router** sesuai konfigurasi Hermes pemilik, dari profil Hermes uji. Jika gagal akses, hentikan pengujian model dan laporkan; tanpa penggantian. Seluruh instruksi MLX, Qwen, jalur model lokal dan --offline di dokumen ini adalah arsip protokol lama, bukan langkah yang dijalankan lagi. Lihat [catatan Flagship](#flagship) sesuai revisinya. Kontrol transport yang tidak memakai model tetap terpisah.

**Pembandingan T13/T15 · V39.** Bedakan distribusi T10, daftar fungsi dan parameter dari versi CLI terpasang, penerusan operasi melalui `intent.cli`, dan hasil pada sasaran di Chrome. Bandingkan langkah yang sama sebelum menambah implementasi. Untuk efek yang tidak boleh diulang, gunakan bukti setara atau data uji terpisah. Jalur langsung pada uji komponen bukan penulis kedua di Chrome. `read_controls` hanya salah satu cara mengamati halaman. Hasil kosong bukan bukti bahwa CLI tidak mampu. Tandai revisi, mode, lingkungan dan kasus yang belum diuji.

## Arsip prosedur per revisi

Perintah berikut merekam metode lama, bukan daftar langkah yang harus dijalankan. Untuk penerimaan, ikuti metode A1–A2 di matriks 05 PRD-Original-Chrome. Bukti panel Telegram lama bukan bukti Mini App Kredensial atau Live Browser.

Jalankan dari root salinan pengembangan. Alat di bawah ini hanya untuk pengujian, bukan instruksi mengganti instalasi harian. Pin [G5](G5.md), kedua arsip [G0](G0.md), mesin [G2](G2.md). Host uji macOS arm64, Chrome di /Applications, Python 3.14, uv. Semua perintah berikut dipakai dalam shell Bash dengan direktori uji privat. Buat lingkungan baru; jangan arahkan HOME, Chrome atau HERMES_HOME ke instalasi aktif.

```bash
set -euo pipefail
umask 077
lab=$(mktemp -d /tmp/oc-lab.XXXXXXXX)
mkdir -p "$lab"/{old,run,host,cache,home,tmp}
git archive baseline/installed-f923cc99 | tar -xf - -C "$lab/old"
pin=d790f951673bc420ee17a1b6800f20334223b5e2
curl -qfsSL "https://codeload.github.com/NousResearch/hermes-agent/tar.gz/$pin" |
  tar -xf - -C "$lab/host" --strip-components=1
export UV_CACHE_DIR="$lab/cache"
(cd "$lab/host" && UV_PROJECT_ENVIRONMENT="$lab/main" uv sync --frozen --no-dev --extra telegram --python 3.14)
uv venv --python 3.14 "$lab/core"
uv pip install --python "$lab/core/bin/python" 'psutil>=5.9,<8' 'websockets>=15,<17' PyYAML 'cryptography==50.0.2'
labrun() {
  local kind=$1; shift
  local home="$lab/home/$kind"
  mkdir -p "$home/.hermes"
  env -i HOME="$home" XDG_CACHE_HOME="$home/cache" XDG_CONFIG_HOME="$home/config" TMPDIR="$lab/tmp" \
    PATH="$lab/$kind/bin:/usr/bin:/bin:/usr/sbin:/sbin" LANG=en_US.UTF-8 PYTHONDONTWRITEBYTECODE=1 \
    VIRTUAL_ENV="$lab/$kind" OC_DISPOSABLE_TEST=yes DO_NOT_TRACK=1 ANONYMIZED_TELEMETRY=false "$@"
}
main() { labrun main env HERMES_HOME="$lab/home/main/.hermes" "$@"; }
main python -c 'from hermes_agent.compat import install; install(); import unittest; unittest.main(module=None,argv=["unittest","discover","-s","tests","-p","test_*.py","-v"])' >"$lab/run/suite.log" 2>&1
tail -4 "$lab/run/suite.log"
# unittest can return success even after a background relay thread crashed.
if grep -nE 'Exception in thread|Traceback|Bad file descriptor|unraisable' "$lab/run/suite.log"; then exit 1; fi
main hermes plugins validate "$PWD" --json
labrun core python scripts/check_migration.py "$lab/old" .
main python tests/scheduled_main.py "$lab/old"
labrun core python -c 'import sys;from pathlib import Path;from original_engine.distribution import Distribution; print(Distribution(Path(sys.argv[1])).install())' "$lab/engine"
for test in standalone_lifecycle popup_chrome worker_chrome page_lifecycle_chrome task_restart late_submit_chrome intent_chrome variant_layout catalog_chrome jobs_chrome transfer_chrome variant_chrome private_chrome private_boundary_chrome signup_chrome private_outcome_chrome private_storage_chrome private_manage_chrome private_restart channel_offline_chrome mini_chrome continuity_chrome overlays_chrome decision_chrome modal_chrome shadow_chrome component_decisions_chrome frame_decisions_chrome frame_handoff_chrome reuse_chrome measure_catalog; do
  labrun core python "tests/$test.py" "$lab/engine"
done
labrun core python tests/distribution_lifecycle.py
labrun core python tests/receipt_restart.py
labrun core python tests/private_window.py
mkdir -m 700 "$lab/ui"
labrun core python tests/private_ui_chrome.py "$lab/ui"
main python tests/main_engine.py "$lab/engine"
for parent in Default "Profile 1"; do
  for peer in Default "Profile 1"; do
    main python tests/main_family.py "$lab/engine" "$parent" "$peer"
    main python tests/main_family.py "$lab/engine" "$parent" "$peer" shared
  done
done
main python tests/main_engine.py "$lab/engine" --mode native
main python tests/main_channels.py "$lab/engine"
main python tests/measure_start.py "$lab/engine" "$lab/old" native --count 30
main python tests/measure_start.py "$lab/engine" . independent --count 30
```

Ini memakai titik masuk uji yang sama dengan root sementara baru. Ulangi untuk arsip dan pin host lainnya. Pengukuran waktu di G5 memakai H1. Untuk uji pemilihan alat, jalankan tests/measure_choice.py melalui main python dengan tiga argumen: interpreter terisolasi berisi mlx-lm, direktori model lokal, lalu native atau independent. Argumen keempat memilih original, holdout, varied atau routes. Untuk routes gunakan H3 dan bandingkan 91eecb6 dengan d232866 di salinan terpisah. Ukuran navigation_only memeriksa bentuk AST, bukan hasil eksekusi. Kode hasil model tidak dijalankan. Jangan jalankan live_* sebagai bagian dari rangkaian ini. Pemeriksaan [G6](G6.md) berdiri sendiri tanpa Hermes dan tidak menulis status.

T43: ulangi pengujian host dari root tiap arsip, tetap di dalam lingkungan di atas. Paket uji diletakkan di luar instalasi host.

```bash
uv pip install --python "$lab/main/bin/python" --target "$lab/host-tests" pytest==9.1.1 pytest-asyncio==1.5.0
(cd "$lab/host" && main env PYTHONPATH="$lab/host-tests" python -B -m pytest -p no:cacheprovider -o addopts='' -q \
  tests/gateway/test_telegram_vault_code_reply.py tests/gateway/test_local_viewer_vault_prompt.py)
```

main_engine memakai DNS terbatas ke example.com dan, hanya pada mode mandiri, www.iana.org untuk bukti heading publik. Jangan gunakan profil utama atau jalur live sebagai pengganti.

V38 · pemilihan versi kedua: gunakan host H3 dari arsip yang dikunci dan model lokal MLX Qwen3 0.6B 4-bit. Dalam HOME uji saja:

```bash
prefix="$lab/selection"
for mode in native independent; do
  for corpus in original holdout varied; do
    main python tests/measure_choice.py "$lab/envs/inference/bin/python" "$lab/models/qwen" "$mode" "$corpus" >"$prefix-$mode-$corpus.log" 2>&1 || exit 1
  done
done
labrun core python scripts/report_choice.py "$prefix" "$lab/SELECTION.csv"
```

Tiga korpus terpisah, 30 permintaan per kombinasi. Varied: tests/selection-id.json dibekukan dengan SHA-256 64f87a016e16d17daa41a806a9855b68d49d71d767dc331480c72c42cc15c5ae. Urutan kategori 10 paket, 10 kontrol dan 10 DOM. Konteks sesi host dirotasi Desktop/CLI/Telegram, masing-masing 10. Ini menguji skema dan bagian instruksi provider yang disediakan host, bukan klien fisik, seluruh prompt percakapan, kredensial atau pengiriman pesan. Nama alat pertama dihitung persis, tanpa menerjemahkan helper atau mencoba ulang. Ukuran tambahan shape_and_url: mandiri mengusulkan open atau new_tab dengan URL yang diminta dan tanpa aksi lain; native menyertakan URL di code yang dapat diurai sebagai Python. Bukan pengujian kebenaran kode atau keberhasilan navigasi. Program uji pilihan tidak mengeksekusi keluaran model.

### V03 · Instalasi, update dan penghapusan resmi

Gunakan checkout Git pengembangan lengkap (bukan tarball) dan host baru H3 atau H4. `labrun` di bawah tidak menetapkan HERMES_HOME; pembuat profil menolaknya jika sudah ada. Jalankan pada commit setelah 548655d. Jangan gunakan utilitas penghapusan data penuh. Untuk menguji skill native, perintah kedua memakai Chrome dengan profil kosong dan example.com.

```bash
labrun main python -Bu tests/managed_lifecycle.py --target "$(git rev-parse HEAD)"
main env OC_DISPOSABLE_TEST=yes python -Bu tests/main_engine.py "$lab/engine" --mode native --check-skill
```

Pengujian membuat origin Git lokal baru dan dua revisi berbeda di bawah direktori sementara. Instalasi tanpa `--ref` diperlukan agar `plugins update` dapat mengikuti revisi kedua; kedua SHA diperiksa lewat Git dan metadata instalasi. CLI resmi, pemindai standar, stdin tertutup. Setiap pemeriksaan registrasi menggunakan proses baru. Tidak ada koneksi ke akun browser-use; hanya memeriksa pemilihan provider. Rangkaian ini bukan pembaruan lewat katalog publik, layanan gateway berjalan atau migrasi data harian.

### V04 · Katalog Main dan alat yang dilihat model

Gunakan lab di atas, direktori baru per pin. Perintah pertama: H1–H4, Chrome terisolasi, hanya example.com dan masukan tetap. Perintah kedua: H3 dengan interpreter MLX lokal dan bobot Qwen3 0.6B 4-bit yang sudah ada. Tidak membutuhkan kredensial host.

```bash
main env OC_DISPOSABLE_TEST=yes python -Bu tests/main_bridge.py "$lab/engine"
for mode in native independent; do
  main env OC_DISPOSABLE_TEST=yes python -Bu tests/probe_visible.py "$lab/envs/inference/bin/python" "$lab/models/qwen" "$mode"
done
```

Jangan gabungkan penyebut. main_bridge memanggil dispatcher dengan masukan tetap untuk enam sesi per pin. probe_visible mengambil skema lewat get_tool_definitions, instruksi mode plugin dan satu permintaan CLI. Maksimal tiga giliran model dengan dua operasi katalog tetap, tanpa percobaan ulang. Tidak ada eksekusi aksi browser dari usulan model. writer, url, minimal menilai keluaran mentah terhadap skema yang tampak. resolved dan host_exact (jika ada) memakai validator dan parser host pada bentuk aslinya, bukan koreksi plugin. Lapisan uji ini bergantung pada API pengujian internal pin H3; bukan dependensi runtime. measure_choice dan pemilih lama main_engine mengukur registri langsung, bukan daftar alat yang disusun Main.

### V04 · Indeks skill dan bukti navigasi langsung

Jalankan dua proses pertama per pin H1–H4; dua proses model hanya di H3. Gunakan home uji baru per proses. Uji indeks memanggil pembuat indeks host sebagai pengamatan saja, bukan bagian plugin. Selain skill_view dan tool_describe, uji mencoba satu inspeksi di luar cakupan dan mengharuskan penolakan sebelum ada sesi.

```bash
for mode in native independent; do
  main env OC_DISPOSABLE_TEST=yes python -Bu tests/main_skill.py "$mode"
done
for mode in native independent; do
  rc=0
  main env OC_DISPOSABLE_TEST=yes python -Bu tests/main_engine.py "$lab/engine" \
    --mode "$mode" --inference "$lab/envs/inference/bin/python" --model "$lab/models/qwen" || rc=$?
  printf 'model langsung %s exit=%s\n' "$mode" "$rc"
done
```

main_engine dengan --model mengharuskan tepat satu panggilan. Untuk tugas pertama ini usulan harus berupa open ke alamat yang tepat atau program dengan struktur persis goto_url(alamat), sesi default. Komentar pendek sebelum panggilan boleh, komentar saja tidak. Nilai nonzero adalah kegagalan, termasuk ketika nama sudah tepat tetapi perintah tidak sah. Kode buatan model tidak pernah dijalankan. native --check-skill tanpa --model memeriksa jalur tetap saja. Jangan gunakan hasil itu sebagai pengganti model gagal.

### V38 · Corpus pemilihan melalui katalog Main

H3 dan bobot lokal yang sama dengan pilot V04. [Protokol](G5.md) pada db5fc18, instrumen 06019ae, pelaporan 33684de. Tidak ada permintaan jaringan ke alamat corpus. Jalankan berurutan; sediakan direktori log baru, jangan menggabungkan bagian dari beberapa putaran.

```bash
mkdir -m 700 "$lab/visible"
prefix="$lab/visible/probe"
for mode in native independent; do
  main env OC_DISPOSABLE_TEST=yes nice -n 12 python -Bu tests/probe_visible.py \
    "$lab/envs/inference/bin/python" "$lab/models/qwen" "$mode" visible \
    > "$prefix-$mode.log" 2>&1
done
labrun core python -B scripts/report_visible.py "$prefix" "$lab/visible/SELECTION-VISIBLE.csv"
```

Pelapor memerlukan 30 kasus native dan 60 kasus mandiri dalam urutan yang dibekukan. Exit 0: hitungan writer 30/30 pada ketiga seri, **bukan** keputusan rilis. Exit 2 setelah mencetak tiga ringkasan: ambang gagal, CSV tetap ditulis. Log tidak lengkap, urutan berubah, konfigurasi alat berbeda atau skor tidak konsisten: gagal tanpa menerbitkan laporan baru. CSV hanya berisi metadata dan kategori tetap, bukan teks model. URL pada native adalah konstanta string utuh di AST; minimal juga membutuhkan bentuk navigasi persis, dengan new_tab bila diminta, tanpa tindakan lain. host_exact membandingkan objek argumen utuh setelah validasi (termasuk teks kode pada native). Modul internal Hermes hanya dipakai di pengujian, tidak diubah.

### V36 · Perubahan versi di satu lingkungan uji

Gunakan shell dan `labrun` awal. Kedua pohon sumber berada di luar repositori plugin. Siapkan cache dengan [uv sync](https://docs.astral.sh/uv/reference/cli/#uv-sync) menggunakan versi Python uji yang sama, lalu jalankan matriks. Unduhan wheel mesin memerlukan akses ke PyPI; pemasangan dari wheelhouse dan pergantian host berikutnya offline. Jangan arahkan cache ke penyimpanan pengguna.

```bash
mkdir -p "$lab/archives"
for tag in release main-frozen; do
  case "$tag" in
    release) ref=4f19896848cf7d09d934ec99c12f1c2e6c7de6ec ;;
    main-frozen) ref=d790f951673bc420ee17a1b6800f20334223b5e2 ;;
  esac
  tree="$lab/archives/$tag"
  mkdir "$tree"
  curl -qfsSL "https://codeload.github.com/NousResearch/hermes-agent/tar.gz/$ref" |
    tar -xf - -C "$tree" --strip-components=1
  printf '%s\n' "$ref" > "$tree.pin"
  UV_PROJECT_ENVIRONMENT="$lab/seed-$tag" UV_CACHE_DIR="$lab/cache" uv sync \
    --project "$tree" --frozen --no-dev --extra telegram --python 3.14
done
labrun core python -m unittest discover -s tests -p 'test_runtime_recovery.py'
labrun core python tests/distribution_lifecycle.py
labrun core python tests/upgrade_path.py "$lab/archives" "$(command -v uv)" "$lab/cache"
```

Uji memeriksa pin, hash lock dan satu berkas sumber pembeda pada tiap host. Jalankan dari revisi pengembangan yang bersih: salinan uji memakai berkas terlacak Git dari worktree. Status pemindai instalasi terpisah di [G5](G5.md).

### V38 · Read and reversible draft at an isolated loopback site

Run sequentially on H1. A new test-only Hermes home opts into local development URLs for the disposable server only during this test. No changes to product or daily settings. This is not the public site or installer test. Chrome is isolated with external DNS disabled. Only three exact reviewed native scripts can be approved. The test controller handles navigation and teardown directly; the plugin performs the measured read and save. No model, existing account or production site. The intermediate pin measures the behavior before client reuse.

```bash
mkdir -p "$lab/src/measure-e2f6220" "$lab/logs"
git archive e2f6220 | tar -xf - -C "$lab/src/measure-e2f6220"
prefix="$lab/logs/draft"
for pin in github-b445451 installed-f923cc99 measure-e2f6220 native independent; do
  root="$lab/src/$pin"; mode=native
  case "$pin" in
    measure-e2f6220) mode=independent ;;
    native|independent) root="$PWD"; mode="$pin" ;;
  esac
  main python tests/measure_draft.py "$lab/engine" "$root" "$mode" --count 30 >"$prefix-$pin.log" 2>&1 || exit 1
done
labrun core python scripts/report_draft.py "$prefix" "$lab/DRAFT.csv"
```

The report exits 2 when either comparable warm ready or first-action p95 is over 115% of either baseline. It requires both cold and warm records for every trial and matched create/undo counts. This is not a release approval.

### V35 · Dispatcher dan pemeriksaan percakapan lokal

Gunakan perintah main_channels di atas untuk setiap host. Tambahan pada H3, hanya dengan model lokal yang sudah tersedia di lingkungan uji:

```bash
main python tests/main_channels.py "$lab/engine" "$lab/envs/inference/bin/python" "$lab/models/qwen"
```

Mode ini menjalankan model lokal setelah pemeriksaan argumen, hasil dispatcher dan replay ketiga percakapan melalui SessionDB. Tidak menggunakan provider model dari akun host. Lingkungan host harus menyediakan psutil. Hasil dan batas pengamatan tercatat di [G4](G4.md).

### V35 · Matriks interupsi dari dispatcher

Setiap pengujian berjalan dalam satu proses host baru, dengan profil Chrome dan data Hermes uji sementara. Jalankan perintah pertama di H1–H4; perintah kedua hanya di H3 bila model lokal tersedia.

```bash
main python tests/main_channels.py "$lab/engine" --interruptions
main python tests/main_channels.py "$lab/engine" --interruptions "$lab/envs/inference/bin/python" "$lab/models/qwen"
```

Empat hasil per kanal: terverifikasi, dibatalkan, akun berbeda dan waktu habis. Termasuk pengujian akses pesaing pada hasil belum pasti. Periksa juga jumlah proses yang luput dari sampel; tidak ada klaim atas sink yang tidak bisa diperiksa.

### V29–V31, V35 · Latar belakang dan kembali ke formulir

Ulangi matriks interupsi di atas dengan dffaefb atau lebih baru. Harapan per host: 12 sesi, 20 penanda (8 ditinggalkan), 8 formulir kembali kosong tanpa mengubah tenggat atau sasaran, 8 pemeriksaan penyimpanan, 44 hasil hook. Gunakan direktori gambar baru dan hanya data sintetis:

```bash
mkdir -m 700 "$lab/foreground"
labrun core python -Bu tests/private_ui_chrome.py "$lab/foreground"
labrun core python -Bu tests/private_window.py
for check in private_manage_chrome channel_offline_chrome mini_chrome private_boundary_chrome; do
  labrun core python -Bu "tests/$check.py" "$lab/engine"
done
```

Inspeksi manual 3 × 3 PNG di luar repositori. Untuk setiap jenis input, bandingkan tampilan awal, -hidden dan -returned. Saat disembunyikan tidak boleh ada tujuan, akun, formulir atau jam; saat kembali kolom harus kosong dan konteks tepat. private_window memeriksa balasan terlambat dan OTP baru. private_manage_chrome memerlukan lima konfirmasi ulang; channel_offline_chrome memisahkan lima kegagalan kanal, dua pembatalan dan dua perubahan tujuan tanpa mengisi situs. Bukan uji ponsel fisik.

### V32 · macOS, pilihan terpisah

Dalam shell Bash lab di atas, gunakan `labrun core python tests/keychain_chrome.py "$lab/engine"`. Tidak termasuk discovery umum. Memerlukan lab privat, tanpa HERMES_HOME, Python tanpa -O dan izin membuat file sementara. Menggunakan Security.framework dengan dua file Keychain sementara baru, bukan Keychain pengguna. Semua nilai uji dihasilkan lokal; tidak ada argumen sandi atau data pengguna. Hasil akhir: 16 permintaan, 5 pemulihan, 1 hasil situs independen dari status simpan. Jika API tidak tersedia, jangan arahkan pengujian ke penyimpanan harian.

### V33–V34 · Proyek HTTPS uji dan file Keychain terpisah

Jalankan `labrun core python tests/receipt_keychain_chrome.py "$lab/engine"` di lab macOS yang sama. Diharapkan 6 penolakan, 5 permintaan tulis untuk 5 niat, 5 reload, 1 referensi baru tervalidasi, 0 duplikat. Uji putus koneksi bukan pengganti penghentian paksa: jalankan juga `labrun core python tests/receipt_restart.py` (8 kill pada pekerja uji, 16 pemeriksaan, backend memori).

Untuk penghubung Main, jalankan `labrun main python tests/main_receipt.py "$lab/engine"` (fungsi **labrun**, bukan pembungkus main yang menyetel HERMES_HOME). Jalankan pada masing-masing pin host dengan direktori lab baru. Memakai plugin dimuat oleh Main, tidak memasang ke profil pengguna. Ekspektasi: 9 penolakan, satu penyerahan, satu rekonsiliasi, tidak ada perintah pembuatan rahasia pada skema original_chrome.

### T42 · Pohon native tanpa jendela desktop

Di lab macOS, `labrun core python tests/native_surface_chrome.py "$lab/engine"`. Memerlukan clang/AppKit dan akses AX yang **sudah ada**. Tidak meminta izin baru. File tests/ax_surface.m dikompilasi di direktori temporer dan dijalankan sebagai proses nonaktif tanpa NSWindow. Hanya memakai referensi AX uji dan Chrome dengan profil baru. Harapan: 6 penolakan, 2 Resume ditolak, nol dispatch setelah Jeda bersamaan dengan pemeriksaan terakhir, 1 permintaan notifikasi ditolak oleh Chrome headless, 0 klik di balik overlay dan 0 replay. Bukan uji dialog Chrome berjendela. Ulangi pula modal_chrome, decision_chrome, overlays_chrome, continuity_chrome dan private_boundary_chrome untuk kedua sisi interupsi.

### T44–T45 · Tampilan langsung dan pengembalian kendali

Gunakan host dan mesin lab di atas. Tidak menyiapkan Telegram pengguna; endpoint hanya di loopback, sertifikat dan otoritas tanda tangan sementara. Dua Chrome headless di viewport_chrome mewakili browser tugas dan klien Mini App yang berbeda. Untuk pemeriksaan visual opsional, set OC_VIEW_AUDIT=yes **hanya** di HOME lab baru. Dua file hasil tidak ditimpa dan tidak boleh dikomit. main_monitor memakai example.com, jalankan pada setiap host.

```bash
labrun core python -B -m unittest discover -s tests -p 'test_viewport.py'
labrun core env OC_VIEW_AUDIT=yes python -Bu tests/viewport_chrome.py "$lab/engine"
labrun core python -Bu tests/handoff_chrome.py "$lab/engine"
main python -Bu tests/main_monitor.py "$lab/engine"
```

Periksa `view-layout.png` dan `view-private.png` di HOME core: tombol Jeda dan Stop terlihat, sasaran tugas berbeda dari tab yang dipilih, tidak ada teks penanda atau isian, visual kosong pada langkah privat. Ulangi rangkaian mini_chrome, continuity_chrome, private_boundary_chrome dan main_channels --interruptions. [Batas cakupan](G4.md).

### V04/V38 · Protokol pembanding model lokal (sebelum melihat hasil 4B)

Hipotesis: kegagalan memilih alat pada H3 mungkin bergantung pada kemampuan model, bukan hanya penempatan alat di katalog. Pertahankan plugin dari 84d7bbb, instruksi, urutan skema, tiga konfigurasi, aturan parser, urutan kanal dan [corpus yang sama](../../tests/selection-visible-id.json) (SHA-256 6d5dd4ec6cccfa3f861d0f9cfe454d8274847833cc96d33f627bad91354f39a8). Corpus untuk perbandingan berpasangan, **bukan holdout**. Tidak memakai akun atau penyedia pengguna.

- A: Qwen3-0.6B 4-bit dari G1. B: [Qwen3-4B-Instruct-2507 4-bit MLX](https://huggingface.co/mlx-community/Qwen3-4B-Instruct-2507-4bit/tree/50d427756c6b1b2fe0c0a10f67fbda1fc8e82c1b), data saja, model.safetensors SHA-256 2a73c6c248601ab904e035548abd8e6abb65ea27dcb5f342fb0a8910eb44173f. Tidak memuat kode dari repo model. MLX 0.33.0, mlx-lm 0.32.2, transformers 5.27.1. Tiap model memakai template bawaan, tanpa thinking, batas 180 token, pengaturan sampling sama.
- Opsi --reuse-model mengisolasi satu proses inferensi lokal per mode. Hanya bobot dimuat sekali, percakapan dan sesi host baru untuk setiap kasus. Setiap inferensi menerima permintaan lengkap, tanpa cache percakapan atau koreksi. Bandingkan seluruh CSV A dengan pengukuran proses dingin sebelumnya sebelum menafsirkan B. Jika berbeda, hentikan perbandingan dan cari penyebab. Bukan pengukuran waktu mulai.
- Masing-masing tiga seri × 30 kasus. **30/30 writer tiap seri dan nol perpindahan** tetap wajib. Laporkan juga url, minimal, resolved dan host_exact; normalisasi bukan pengganti writer. Jangan jumlahkan kelulusan lintas seri atau mengganti hasil A dengan B. Tetap catat kegagalan. Tidak mengeksekusi usulan model. Uji langsung example.com dengan main_engine terpisah dari corpus. Bukan bukti percakapan lengkap, perangkat fisik atau seluruh model.
- Jalankan prosedur katalog Main di atas di dua direktori pengukuran berbeda, dengan lokasi model yang sesuai dan --reuse-model setelah visible. Tidak ada instalasi model di runtime plugin.

### V04 · Pengukuran langsung dengan daftar alat Main

Ulangi untuk native dan independent di direktori uji H3 baru yang berbeda, dengan OC_DISPOSABLE_TEST=yes dan Chrome terpisah. Versi kontrol dan versi model memakai berkas hasil berbeda.

```bash
main python -Bu tests/catalog_inputs.py "$mode"
main python -Bu tests/main_selection.py "$lab/engine" "$mode" --control
main python -Bu tests/main_selection.py "$lab/engine" "$mode" --offline "$python_model" "$model"
```

- catalog_inputs.py mencatat SHA-256 hasil JSON berurutan untuk instruksi, daftar skema, teks respons berikutnya dan rincian pencarian. Masing-masing jalur CLI, Desktop serta Telegram harus sama dalam seri ini. Jalankan dengan --source direktori-checkout-uji untuk membandingkan revisi terdahulu. Tidak mengaktifkan alat browser. Tidak menggunakan data akun.
- main_selection.py: satu perintah bahasa Indonesia per konteks kanal, contoh publik yang sama, tanpa nama alat. --control adalah kontrol positif transport tanpa inferensi, bukan skor model. --offline menguji usulan baru. Hanya usulan pertama yang cocok setelah pencarian yang diperbolehkan, berargumen minimal dan dikenali Main, membuka pemeriksaan terpisah. Bentuk mentah diperiksa lagi: satu perintah saja tanpa aksi atau bidang tambahan. Perintah yang dikirim selalu konstanta uji, **tidak pernah** kode hasil generasi. Verifikasi tab tunggal milik tugas, URL, judul (dengan atau tanpa penanda 🐴 milik Main), pemilik dan cleanup. Tidak mengetes pemahaman hasil situs. Exit 2 jika ada pilihan gagal, bukan izin beralih alat. Bukan pengganti V38.

### V29–V30, V35 · Tiket Desktop dan event observer

**Perubahan sejak 140ca99:** tanpa `--webkit`, main_channels memakai tautan Desktop pembanding lama. Gunakan `--interruptions --exports --webkit` untuk jendela privat Mac yang sekarang. Lihat protokol Desktop WebKit di akhir.

Sejak 8a4e0e0, jalankan kembali private_window, channel_offline_chrome, mini_chrome, private_restart, private_manage_chrome, private_boundary_chrome, continuity_chrome dan main_channels --interruptions dengan prosedur di atas. Unit: test_private_channels dan test_channel_audit. Gunakan data buatan saja. Jendela kedua wajib ditolak dan jendela pertama masih bisa membatalkan; perubahan akun sebelum pembukaan Mini App menghasilkan destination_changed tanpa formulir aktif.

Selain 20 penanda, pemeriksa mengamati delapan akses sesi hasil penukaran di memori proses uji, tanpa mencetak nilai. Jangan menghitung tiket pembuka sebagai sesi; pada Telegram hanya bagian rahasia setelah pemisah yang diperiksa, bukan ID tautan yang sengaja diumumkan. Harapan per pin: 44 panggilan mandiri terpasangkan pada on_tool_start, post_tool_call dan transform_tool_result melalui ID yang sama; 6 penolakan native berstatus blocked **hanya** pada post_tool_call. Total 138 event hermes.observer.v1. Tidak ada pengiriman telemetry ke layanan luar.

Dengan --control independent, tiga tugas baru menguji urutan sebaliknya setelah enam kontrol transport. Baris native_first tidak masuk penyebut model. Wajib ada satu penulis native di tiap tugas uji dan penolakan alat mandiri berikutnya tanpa perubahan daftar tab.

### T38 · Perbandingan instruksi di skema katalog saja

Acuan 95f457b, eksperimen pada salinan Git terpisah. Dua pengujian awal di luar corpus dengan permintaan CLI V04 B menghasilkan calls berbentuk array yang tepat pada kedua daftar mandiri. Perubahan hanya menambah parameters.description di original_chrome, bukan petunjuk sistem, alat bawaan, aksi atau dispatcher. Hash H3 untuk tool_describe berubah ke cffd8f1d7576… di kedua daftar. Instruksi, tampilan awal dan jawaban tool_search tidak berubah. Bukan holdout. Sebelum mengambil perubahan ke branch:

- Ulangi prosedur V38 untuk A dan B pada daftar awal yang sama, **30/30 tiap seri tetap wajib untuk V38**. Periksa juga V04 langsung, efek pada alat yang tidak melalui katalog dan hasil kontrol transport. Tidak ada eksekusi dari corpus.
- Untuk menerima revisi parsial tanpa meluluskan V38, wajib ada peningkatan penulis di kedua daftar mandiri B, tidak ada kenaikan usulan salah mesin, dan tidak ada penurunan jumlah penulis, pengenalan Main maupun argumen persis di tiap seri. Tidak boleh merusak keberhasilan uji langsung satu permintaan di kedua model. Periksa juga jumlah navigasi minimal, inferensi, dan regresi per kasus. Jika tidak lulus, simpan hasil negatif dan jangan memasang perubahan ini. Hasil pencarian atau deskripsi tidak boleh diterjemahkan menjadi pemanggilan tanpa usulan yang benar.

### V38 · Biaya pemeriksaan komponen dan katalog

Untuk biaya per pemeriksaan gunakan labrun core python tests/measure_surfaces.py di ded8e8c dan di arsip 95f457b dengan hanya skrip pengukuran ini disalin ke tests. Satu tab kosong terisolasi per versi, masing-masing 500, 2.000 dan 10.000 div termasuk 50 komponen terbuka dengan status pasif. Satu pemanasan lalu 30 kelompok × 10 pemeriksaan. Catat median dan p95 kelompok dalam milidetik per pemeriksaan. Bukan latensi tugas, bukan syarat waktu siap. Biaya diukur terpisah karena jumlah enumerasi tombol saja tidak menghitung penelusuran struktur halaman.

**Sebelum optimasi jalur hangat:** pertahankan corpus measure_catalog dan definisi enumerasi kontrol. Pada ded8e8c hasil oc-components-verify: setiap akses dingin/ulang memakai lima kueri UI penuh, masing-masing dua/satu enumerasi kontrol; 10/10 lalu 30/30 hasil benar. Ukur juga jumlah kueri UI per tugas benar untuk menghitung pemeriksaan struktur (tanpa frame dan tanpa dialog di corpus ini). Target penurunan median minimal 30% juga untuk hitungan ini, tanpa mengurangi pemeriksaan terakhir sebelum klik, bukti hasil, kewenangan atau batas efek. Uji terpisah hasil sudah ada, perubahan target, duplikat, interupsi, pencabutan dan perbaikan tanpa replay. Tetap wajib 30/30 pada pemilihan mode; optimasi ini tidak mengubah gerbang model.

#### Reproduksi eksperimen skema H3 yang ditolak

Dalam salinan terpisah 95f457b, satu-satunya tambahan di independent_tool.py setelah `'required': ['action'],` sebelum additionalProperties pada SCHEMA:

```python
        'description': (
            'Arguments for one browser action. If you obtained this schema via tool_describe, '
            'it is a catalog entry, not a top-level function. Invoke tool_call with one calls item. '
            'For example: {"name":"tool_call","arguments":{"calls":[{"name":"original_chrome",'
            '"arguments":{"action":"open","url":"https://docs.example/"}}]}}. Use the requested URL.'
        ),
```

Jalankan catalog_inputs, main_engine untuk mode mandiri kedua model, main_selection --control dan prosedur probe_visible --reuse-model, bukan kode yang diusulkan model. Output deskripsi katalog mandiri yang diharapkan pada H3: cffd8f1d7576bfddaca5b81e87808457b0123f472f2fc8005182b63243a487a3. Salinan pengukuran bukan versi produk. [Hasil](G5.md).

### T25/V35 · Pemeriksaan Undo dan Redo

Ulangi private_window, private_manage_chrome, private_ui_chrome dan main_channels --interruptions seperti di atas pada ea2756e. Gunakan profil kosong dan nilai acak baru. Untuk mereproduksi temuan, ambil arsip 79da93f dan salin hanya tests/private_window.py dari ea2756e; jalankan labrun core python tests/private_window.py dalam arsip. Uji harus gagal, bukan melihat atau mencetak isi. Pada kode perbaikan jalankan juga uji visual tiga ukuran sebelum berpindah, selama tersembunyi dan setelah kembali. Tidak cukup mengatur properti value pada elemen. Pastikan peristiwa input tepercaya terjadi di kolom uji, lalu periksa setelah setiap Undo atau Redo bahwa nilai tidak muncul lagi. Angka undo_redo_checks pada main_channels adalah jumlah formulir yang diperiksa, bukan jumlah penekanan tombol.

### T44–45 · Interaksi baca dan putus jaringan

Gunakan lingkungan terpisah di atas (macOS, Xcode Command Line Tools dan akses pembacaan AX yang sudah tersedia untuk proses uji). Tidak meminta hak tambahan atau menyambung ke profil pengguna. Siapkan HOME kosong berbeda untuk tiap putaran dan pin. Uji bertanda `--reading` memakai example.com; jangan ubah pemeriksaan DNS. Putaran browser kedua menggunakan penerbit Telegram uji, HTTPS hanya di loopback dan AppKit tanpa menampilkan jendela desktop.

```bash
labrun core python -B -m unittest discover -s tests -p 'test_reading.py'
labrun core python -Bu tests/reading_chrome.py "$lab/engine"
labrun core env OC_VIEW_AUDIT=yes python -Bu tests/reading_panel.py "$lab/engine"
main python -Bu tests/main_monitor.py "$lab/engine" --reading
```

Periksa di HOME lab saja: `read-selected.png` (tab kendali berbeda dari sasaran tugas), `read-opened.png` (Detail terbuka, ada Ringkasan dan tombol Tutup) dan `read-offline.png` (tidak ada tata letak, origin, kontrol baca atau isi sebelumnya). Jangan sertakan file tersebut dalam paket rilis. Ulangi pemeriksaan V35, viewport, handoff, pengelola plugin dan kanal Main pada kandidat. Lihat [cakupan uji dan rollback](G4.md).

### V04/V38 · Nama mesin di dalam permintaan katalog

Pada pilot terpisah, model menyebut penulis yang salah **di dalam** `tool_call`. Kolom proposals sebelumnya hanya mencatat nama fungsi luar. Di [probe_visible](../../tests/probe_visible.py), kolom tambahan `other_writer` membedakan `direct` (nama alat mesin lain, termasuk yang tidak ditawarkan), `catalog` (salah satu entri yang berhasil dibaca parser katalog Main menunjuk mesin lain) dan `-` (tidak terdeteksi). Ini diagnostik **usulan**, bukan bukti bahwa Main bisa atau akan menjalankan alat tersebut. Keluaran tidak valid dan batch yang tidak dapat dibaca tetap gagal, tetapi tujuannya tidak disimpulkan. Tidak ada nama bebas atau isi argumen dalam CSV. Berkas lama tidak punya kolom ini; jangan menganggapnya nol atau mencampur baris lama dan baru dalam satu putaran. Definisi writer, URL, minimal, resolved, host_exact dan ambang 30/30 tidak berubah.

**Protokol sebelum mengukur kandidat.** Acuan b2178be, H3, corpus dan bobot A/B serta pengaturan `--reuse-model` di atas. Gunakan hanya salinan lab. Pilot di luar corpus membandingkan penempatan contoh, bahasa dan urutan pencarian. Pilot tidak masuk skor. Satu varian dipilih untuk pengukuran penuh pada A: pertahankan petunjuk dan tambahkan contoh lengkap, bukan sekadar argumen, pada dua titik. Periksa juga usulan salah mesin. Hentikan varian bila penulis, pengenalan Main atau argumen persis turun pada salah satu seri atau usulan salah mesin langsung bertambah. Periksa juga perubahan gabungan langsung + katalog pada A dengan acuan baru. Jika A tidak mengalami regresi, uji B. Syarat perubahan parsial sebelumnya tetap berlaku (termasuk peningkatan writer di **kedua** seri mandiri B dan keberhasilan uji mandiri melalui registri). Kegagalan pada A menolak kandidat walaupun pilot tampak baik. Jalur native, handler, parser dan konfigurasi Hermes tidak berubah. Jangan menggabungkan penyebut antarmodel.

Untuk reproduksi, gunakan instrumen yang memuat kolom diagnostik pada acuan dan varian. Di `independent_tool.py` saja, tepat sebelum penutup PROMPT tambahkan:

```python
    '\nSaat memanggil alat dari katalog (tool_call), gunakan satu entri dalam array calls. '
    'Contoh untuk navigasi saja, ganti dengan URL pengguna:\n'
    '{"name":"tool_call","arguments":{"calls":[{"name":"original_chrome","arguments":{"action":"open","url":"https://docs.example/"}}]}}'
```

Sesudah `'required': ['action'],` pada parameter SCHEMA tambahkan:

```python
        'description': (
            'When seen in tool_describe, original_chrome is a deferred function. Use tool_call for every '
            'invocation of this catalog entry. The calls array contains a single request. '
            'For example: {"name":"tool_call","arguments":{"calls":[{"name":"original_chrome",'
            '"arguments":{"action":"open","url":"https://docs.example/"}}]}}. '
            'For an additional tab use new_tab instead of open. Use the requested address exactly.'
        ),
```

SHA-256 independent_tool.py acuan 6372e91c4b5ff55afa88028f0d3580c0a47f91bfeed5253cfcedd4e4f06d0b64, varian a8ef014981870e265f04188accb9f3a9558f4ee076e57ca81cc4aa5a13fa43e1. Ikuti perintah V38 katalog Main di atas, satu direktori kosong tiap kombinasi. Tidak menjalankan usulan model. Keputusan berdasarkan rangkaian lengkap, bukan skor sementara.

### V04/V38 · Contoh navigasi native pada tab tugas

Temuan di H3: keterangan asli browser_exec dari Main menganjurkan komentar pendek untuk label aksi. Petunjuk plugin justru menyebut kode satu baris lalu memperlihatkan komentar tanpa perintah. Pada pilot CLI langsung A, AST tidak punya perintah dan URL hanya di komentar. Contoh yang salah ini tidak bisa dipakai sebagai bukti navigasi. Relay menyiapkan tab tugas, jadi pakai goto_url di tab yang sudah ada kecuali diminta tab tambahan. Jangan mengubah skema atau handler native.

**Pembekuan sebelum uji corpus.** Pada salinan lab dari b985ad8, ganti hanya NATIVE_GUIDE di independent_tool.py dengan isi berikut (SHA-256 file hasil 7e519d91e7995785958130ac636241335c0bbad518e3d739933cbd64cdfe01d5):

```python
NATIVE_GUIDE = (
    'Untuk menjelajah dengan Original Chrome, nama alat selalu browser_exec. '
    'Hanya browser_exec yang menerima perintah. goto_url, new_tab dan wait_for_load adalah fungsi Python di dalam code, bukan alat. '
    'Original Chrome has already opened the task tab. Use browser_exec in the selected session. '
    'Navigate in the current tab. Only for a requested extra tab, put new_tab() before goto_url in the same call. '
    'Use a short Python comment for the label, then a newline, then goto_url with the exact URL from the request. '
    'Wait for the result before any more actions. Never put credentials in code or output. '
    'Example for a request to visit https://docs.example/ in the current tab:\n'
    """{"name": "browser_exec", "arguments": {"code": "# Open the requested page\\ngoto_url('https://docs.example/')"}}"""
)
```

Pilot menggunakan permintaan di luar corpus, termasuk tiga perintah example.com dari main_selection. Bentuk ini dipilih setelah membandingkan komentar, posisi instruksi, penanganan tab dan penjelasan nama fungsi. Gunakan `probe_visible.py` mode native dengan corpus visible dan `--reuse-model` seperti di atas. Dua perbandingan terpisah, 30 perintah **native campuran** untuk A vs SELECTION-NESTED-06, B vs SELECTION-CURRENT-4B. Jangan ikut menghitung seri mandiri yang tidak dijalankan. Periksa kesamaan masukan mode mandiri dan skema native dengan catalog_inputs. Tidak ada perubahan ambang V38: 30/30 untuk setiap seri, termasuk kedua seri mandiri. Hasil native saja tidak dapat meluluskan V38.

Kriteria perubahan parsial: pertahankan atau naikkan jumlah penulis, URL, minimal, dikenali Main dan argumen persis pada tiap model, tanpa usulan mesin lain. Periksa kehilangan per kasus. Wajib ada peningkatan navigasi minimal, contoh panduan lolos pemeriksaan AST, kedua model lulus satu permintaan langsung main_engine dan tidak boleh ada penurunan jumlah pemeriksaan navigasi V04 melalui main_selection dibanding hasil terdahulu. Tolak jika salah satu syarat gagal; jangan mengganti model, menyisipkan panggilan, menjalankan kode model atau mencampur penyebut. Simpan hasil negatif dan periksa kembali jalur yang belum terbukti.

### Penolakan sebelum reservasi dan penutupan relay

Di setiap pin, gunakan main_bridge, main_engine, kedua main_selection --control dan main_monitor --reading di atas. Selain pesan penolakan, periksa pilihan profil, pemilik, sesi, rute dan tab; new_tab yang ditolak pada jendela tersimpan harus mempertahankan keadaan parked. Jangan menyimpulkan pemilihan oleh model dari panggilan tetap. Periksa log suite penuh, bukan hanya kode keluar unittest. Tes registrasi kqueue membutuhkan macOS. Untuk pengukuran siklus, lakukan di proses kosong terpisah untuk setiap pin dan ulangi dengan labrun core untuk websockets 16, tanpa memulai Chrome:

```bash
main python -Bu - <<'PY'
import gc, os, threading
from pathlib import Path
from importlib.metadata import version
import relay
failures = []
threading.excepthook = lambda e: failures.append(e.exc_type.__name__)
def count():
    return len(os.listdir('/dev/fd'))
gc.collect()
before = count()
for _ in range(1000):
    s = relay.ChromeSession(Path('/fixture'), 'Default')
    assert s.close() and not s.thread.is_alive() and not s.wakeup_pipe
    assert s.server.socket.fileno() == -1 and s.close()
pending = count()
gc.collect()
after = count()
print(version('websockets'), before, pending, after, len(failures))
assert before == after and not failures
PY
```

Pemanggilan GC eksplisit hanya untuk pengukuran. Catat pula jumlah sebelum pengumpulan; jangan menyebut semua descriptor langsung dibebaskan.

### V41 dan V47 · Komponen, keputusan dan pengembalian sesudah jeda

Jalankan component_decisions_chrome, frame_decisions_chrome dan frame_handoff_chrome di lingkungan core seperti di atas. Yang diukur adalah urutan event di dokumen HTTPS uji, jumlah klik, status, bukti efek, hak panel serta isolasi tugas; bukan percakapan langsung di ponsel. Ulangi reading_chrome, viewport_chrome dan handoff_chrome. Untuk V38, pakai **skrip ukur yang sama** di kedua arsip sehingga perbedaan berasal dari pemeriksaan halaman, bukan versi alat ukur:

```bash
for rev in cd0170b 14f2650; do
  mkdir -p "$lab/run/bench-$rev"
  git archive "$rev" | tar -xf - -C "$lab/run/bench-$rev"
  cp tests/measure_surfaces.py "$lab/run/bench-$rev/tests/"
done
for item in cd0170b:0 14f2650:0 14f2650:2 cd0170b:2; do
  rev=${item%:*}; n=${item#*:}
  (cd "$lab/run/bench-$rev" && labrun core python -Bu tests/measure_surfaces.py --frames "$n")
done
```

Masing-masing versi memakai tab baru: 500, 2.000 lalu 10.000 div di induk, termasuk 50 komponen pasif. Opsi 2 menambahkan dua iframe lokal dengan 200 div dan satu status pasif per iframe. Tiap ukuran satu kelompok pemanasan, kemudian 30 kelompok berisi 10 pemeriksaan. Berhenti bila ada interupsi. CSV memuat waktu tiap kelompok dibagi 10 dalam milidetik. Jangan mencampur angka ini dengan waktu siap halaman atau persentase pemilihan alat.

### V04/V38 · Jalur langsung resmi, terpisah dari katalog

**Protokol awal (produk 1ca4721, tanpa perubahan kode produk).** Pada H3, tools/deferral.py menggolongkan alat plugin browser sebagai tertunda walaupun daftar defer kosong. Dengan pengaturan bawaan auto, model hanya dapat melihat tiga fungsi katalog pada kumpulan browser. Konfigurasi alternatif host `tools.tool_search.enabled: "off"` menyajikan definisi langsung, termasuk alat plugin. Pengaturan ini berdampak pada seluruh alat di profil, bukan khusus satu plugin. Hanya tes yang membuat HOME kosong boleh menulisnya. Tidak menonaktifkan plugin, mengedit Hermes, mengubah pengaturan pengguna, memindahkan alat ke kelompok lain, atau menyembunyikan mesin saingan.

- Pakai --eager pada main_selection, probe_visible dan report_visible. Jalankan kontrol transport di keempat pin. Uji permintaan individual main_selection --offline pada H3 A/B; hanya skrip tetap menuju example.com setelah pemeriksaan usulan. Uji corpus H3 seperti di atas **tanpa menjalankan keluaran**; model, hash corpus, bahasa, kanal, skema dari Main dan suhu tetap. Satu usulan per sesi langsung, tidak ada langkah pencarian atau retry. Simpan keluaran tereduksi dengan penanda direct.
- Tiga seri terpisah pada tiap model: native campuran, mandiri browser, mandiri campuran. Model harus memilih penulis yang benar 30/30 **di setiap seri** dengan nol usulan penulis lawan. Ukur juga URL, navigasi minimal, hasil parser dan argumen persis. Jangan menaikkan status V38 bawaan walau pengaturan tambahan ini lulus. Bandingkan dengan SELECTION-NESTED-06 dan SELECTION-CURRENT-4B. Tingginya skor penulis tanpa argumen sah tidak cukup untuk menyarankan perubahan konfigurasi.
- Bila diperlukan, uji panduan langsung **hanya** saat "off" eksplisit dalam salinan terpisah. Jangan mengubah panduan bawaan. Sebelum adopsi, wajib ada perbaikan pada navigasi minimal tanpa penurunan jumlah kelima metrik pada satu seri pun di kedua model, tanpa tambahan usulan penulis lain dan tanpa regresi navigasi individual. Catat perubahan per kasus, buat ulang hash masukan bawaan dan periksa kontrol kedua jalur.

### V39 · Katalog hidup di situs publik

Perlu Google Chrome dan akses HTTPS ke www.iana.org saja. Tidak ada akun, unggahan, konsol model atau input formulir. Untuk setiap pin H3/H4, gunakan dua HOME terpisah dan profil Chrome baru. Jangan jalankan dua profil pada direktori data yang sama.

```bash
labrun core python tests/reveal_chrome.py "$lab/engine"
main python tests/main_public_catalog.py "$lab/engine"
main python tests/main_public_catalog.py "$lab/engine" --eager
```

[Penguji](../../tests/main_public_catalog.py) memanggil aksi tetap lewat dispatcher, menguji lagi setelah pemuatan ulang plugin dalam proses yang sama, serta memeriksa jumlah dan status kontrol lewat capabilities. Periksa URL, judul dan pertambahan riwayat tepat satu pada setiap navigasi. Tautan ketiga harus berada di bawah layar saat mulai. Bila halaman berubah atau label menjadi ambigu, jangan mengganti tujuan secara otomatis. Situs tidak dipakai untuk corpus pemilihan alat.

### V38 · Reproduksi terpisah untuk daftar langsung dan panjang masukan

Syarat sama dengan corpus di atas. Jalankan di H3, tanpa mengganti konfigurasi host aktif. A menggunakan direktori model qwen dan acuan NESTED-06. Ulangi B dengan qwen4b dan acuan CURRENT-4B. Jangan berbagi prefix. Hanya pengujian main_selection di bawah yang memerlukan mesin dan akses ke example.com, dengan direktori data baru. Uji offline tidak menjalankan argumen keluaran model.

```bash
m=qwen
trace=docs/prd-1.3/SELECTION-NESTED-06.csv
py="$lab/envs/inference/bin/python"
weights="$lab/models/$m"
prefix="$lab/run/direct-$m"
for mode in native independent; do
  main python tests/catalog_inputs.py "$mode"
  main python tests/catalog_inputs.py "$mode" --eager
  main env HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 nice -n 12 python -Bu tests/probe_visible.py \
    "$py" "$weights" "$mode" visible --reuse-model --eager >"$prefix-$mode.log" 2>&1
done
rc=0
labrun core python -B scripts/report_visible.py "$prefix" "$prefix.csv" --eager || rc=$?
echo "V38 direct: $rc"
test "$rc" = 0 || test "$rc" = 2
main env HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 python -Bu tests/measure_selection_context.py \
  "$py" "$weights" "$trace" "$lab/run/cost-$m.csv"
for mode in native independent; do
  main python -Bu tests/main_selection.py "$lab/engine" "$mode" --eager --control
  rc=0
  main env HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 python -Bu tests/main_selection.py \
    "$lab/engine" "$mode" --eager --offline "$py" "$weights" || rc=$?
  echo "V04 direct $mode: $rc"
  test "$rc" = 0 || test "$rc" = 2
done
```

Periksa tiga ringkasan dan CSV baru untuk V38; V04 membutuhkan tiga hasil native dan enam hasil mandiri, semua cleanup benar. Exit 2 karena kegagalan argumen CLI bukan skor. [Pengukur konteks](../../tests/measure_selection_context.py) hanya memuat tokenizer. Dari trace katalog yang lengkap, bangun kembali urutan pencarian yang betul-betul diterima sebelum usulan terakhir. Tidak mengeksekusi usulan terakhir atau memutar ulang teks bebas. Periksa masukan melalui hash panduan, skema dan jawaban katalog di tiga kanal. Untuk daftar langsung harus ada satu putaran tanpa pencarian. Cocokkan mode, seri, nomor, kelompok dan kanal per baris. Panjang konteks dihitung atas template model lokal, bukan jumlah token jawaban atau biaya produksi.

### V41 · Pilihan yang terikat ke dokumen anak dan sumber judul

Jalankan dalam HOME terpisah untuk setiap pin dan rute. Gunakan Chrome headless, HTTPS pada loopback dengan sertifikat sesi uji, dan mesin yang telah diverifikasi. Penguji membuka halaman lokal pada target yang sudah dimiliki, bukan mengubah kebijakan navigasi URL Hermes. Tidak ada pesan Telegram, profil berakun atau formulir pengguna.

```bash
labrun core python -Bu tests/framed_choices_chrome.py "$lab/engine"
labrun core python -Bu tests/heading_decisions_chrome.py "$lab/engine"
main python -Bu tests/main_framed_choices.py "$lab/engine"
main python -Bu tests/main_framed_choices.py "$lab/engine" --eager
```

Per pin dan rute, tiga konteks kanal. Sebelum tindakan, pastikan inspeksi mendeteksi dialog tetapi tidak menekannya. Penolakan wajib jika nama iframe hilang dari permintaan eksplisit. CLI menjalankan pilihan eksplisit, Desktop dan Telegram memeriksa penyelesaian otomatis sebelum tindakan laporan. Ukur log efek di dokumen induk, saudara dan anak, kesamaan ID target, sisa halaman serta pembersihan sesi. Jalankan juga tes deteksi dan pengembalian kendali di atas: tidak boleh ada transfer izin ke dialog yang tidak dicakup.

Tambahan 6d4416e: pada tab yang sama, tampilkan judul **Pilihan kuki** sebagai atribut ARIA lalu sebagai judul biasa. Aturan khusus judul biasa tidak boleh dipakai pada bentuk pertama. Desktop meminta pilihan eksplisit untuk bentuk kedua, CLI dan Telegram memakai preferensi sebelum memproses laporan berikutnya. Tiap proses host harus melaporkan enam penolakan, dua pilihan eksplisit, empat pilihan otomatis, enam tindakan laporan dan cleanup. Penolakan karena parameter yang tidak sesuai muncul sebagai `status`; interupsi yang dilempar mesin muncul sebagai `error`.

Uji mandiri memeriksa 26 kasus dan daftar klik aktual, termasuk isi ulang bukti terlambat. Untuk membandingkan biaya, jalankan `labrun core python -Bu tests/measure_surfaces.py --frames 0` dan ulang dengan `--frames 2` pada kedua arsip 2ef8a90 dan 6d4416e saat tidak ada pengujian lain. Bandingkan terpisah dengan `measure_start.py` pada mode independent, 30 tugas per arsip, dan `measure_catalog.py`. Angka milidetik di dalam renderer bukan waktu tindakan ujung ke ujung.

### V38 · Varian panduan langsung mandiri, arsip 1bb8d63

Hanya di salinan uji dan hanya apabila mode mandiri serta konfigurasi berisi string eksplisit `tools.tool_search.enabled: "off"`. Ganti awalan panduan yang menyebut pencarian/deskripsi/pembungkus dengan kalimat ini, termasuk spasi sebelum bagian tetap yang dimulai dengan “Salin URL asli”:

```text
Untuk menjelajah situs selalu gunakan satu fungsi saja, original_chrome. Panggil original_chrome secara langsung. Jika tidak tersedia, berhenti dan laporkan. Jika diminta membuka URL, panggilan pertama hanya untuk navigasi. Contoh format: {"name":"original_chrome","arguments":{"action":"open","url":"https://docs.example/"}}.
```

Uji catalog_inputs untuk semua konfigurasi sebelum inferensi. Hash panduan mandiri langsung (digest seperti di [skrip](../../tests/catalog_inputs.py)) harus b137d8a186e5de06856fed0fc0e06a0a38ef23ce3abfc81ca0a62e44c667a062. Hanya dua panduan identik untuk mode mandiri langsung yang berubah, bukan skema, masukan native atau katalog. Di H3, ulangi probe_visible dan main_selection --offline di protokol daftar langsung untuk **independent** saja. Dua seri 30 + 30 per model, ditambah enam pemeriksaan V04 per model. Jangan menyalin ulang seri native dari log lain. Bandingkan dengan baris mandiri [A](SELECTION-DIRECT-06.csv) dan [B](SELECTION-DIRECT-4B.csv) per kasus. Kriteria tetap sesuai protokol awal.

Untuk mengaudit ulang satu log mandiri (prefix dan log baru per model), gunakan pemeriksa baris yang sama. Potongan ini bukan pengganti laporan lengkap tiga seri atau syarat kelulusan V38.

```bash
labrun core python -B - "$prefix-independent.log" <<'PY'
import json, sys
from scripts.report_visible import reduced, METRICS
with open(sys.argv[1]) as f:
    data=[json.loads(s) for s in f if s.startswith('{"mode":')]
assert len(data)==60
for i in (0,30):
    rows=[reduced(row,'independent',bool(i),n,eager=True)
          for n,row in enumerate(data[i:i+30],1)]
    print(rows[0][1],{key:sum(r[7+j] for r in rows) for j,key in enumerate(METRICS)},
          'other_writer',sum(r[-1]!='-' for r in rows))
PY
```

### V45–V47 · Navigasi pilihan pemilik dan pengembalian tugas

Di macOS lab seperti pengujian membaca sebelumnya. Semua sesi memakai direktori data baru. AX untuk monitor memakai aplikasi uji tanpa jendela tampak yang mengikuti geometri jendela Chrome headless, bukan UI native dari profil harian. Sertifikat loopback dan penerbit tanda tangan Telegram khusus tes. Uji publik membuka **hanya** www.iana.org pada opsi --links atau example.com pada --reading. Jangan mengganti tujuan jika isi situs berubah.

```bash
for name in test_reading test_frame_handoff test_viewport; do
  labrun core python -B -m unittest discover -s tests -p "$name.py"
done
labrun core python -Bu tests/owner_links_chrome.py "$lab/engine"
labrun core env OC_VIEW_AUDIT=yes python -Bu tests/reading_panel.py "$lab/engine" --links
main python -Bu tests/main_monitor.py "$lab/engine" --links
main python -Bu tests/main_monitor.py "$lab/engine" --reading
```

Gunakan HOME baru untuk setiap putaran audit gambar; nama berkas tidak ditimpa. Periksa tombol sebelum navigasi, nomor tab saat tiba, kanvas saat offline dan pemisahan sasaran. Jangan komit gambar profil. Pada pengujian publik, satu tautan bernama Domains pada Example Domains harus mengarah ke /domains. Periksa alamat lengkap dan h1 tujuan, pertambahan riwayat satu, tidak ada tab pengganti, penolakan permintaan yang sama, serta tidak ada entri katalog yang dipelajari. Jalankan terpisah pada tiap pin host. Ulangi pengujian pratinjau, Jeda, batas privat, kegagalan koneksi, tab hilang dan audit kanal.

### V44 · Jeda di antara pengiriman inspeksi dan jawaban

```bash
labrun core python -B -m unittest discover -s tests -p 'test_viewport.py'
labrun core python -Bu tests/inspect_pause_chrome.py "$lab/engine"
labrun core python -Bu tests/native_surface_chrome.py "$lab/engine"
```

[Uji Chrome](../../tests/inspect_pause_chrome.py) memakai dua tab HTTPS lokal. Biarkan permintaan keluar melalui IPC asli, tahan pengambilan jawaban dengan Event, lalu jeda lewat panel yang memilih tampilan tab kedua. Selama jeda, verifikasi pratinjau tersembunyi, penolakan Take Over, Resume dan inspeksi tambahan. Catat tepat satu pengiriman. Lepaskan jawaban dan bandingkan pengembalian kendali untuk tujuan semula, perubahan akun lalu pemulihan, serta inspeksi eksplisit ke tab berbeda. Pada 1c6e1d6, dua kasus tambahan menunda jawaban `capabilities` pada tab agen, dengan dan tanpa pergantian akun. Ulangi callback Resume yang sama setelah berhasil dan periksa bahwa hasilnya `stale`. Uji terpisah native_surface_chrome memastikan Pause yang **lebih awal** tetap mencegah pengiriman tindakan. AX memakai aplikasi uji, bukan dialog Chrome harian.

### V04/V09 · Percakapan Hermes asli di lab, bukan hanya parser

[main_agent_session](../../tests/main_agent_session.py) memulai AIAgent lengkap. Hanya server completion terikat loopback, distribusi model offline dan Chrome baru. Jangan memakai gateway atau token pengguna. Bagian kontrol memakai jawaban fungsi yang tetap. Bagian inferensi H3 memberi model lokal pesan sistem dan alat dari permintaan Hermes sebenarnya, pesan pengguna tetap dari main_selection dan, bila ada, riwayat pembacaan katalog. Prompt penuh bisa berbeda menurut konteks sesi dan tanggal. Tidak mengirim hasil halaman ke model.

- Hanya mengirim konstanta yang **sama persis** dengan usulan: search dan describe untuk satu nama (masing-masing maksimal sekali), open mandiri dengan atau tanpa pembungkus, atau satu literal navigasi native di mode native. Dalam daftar langsung tidak ada pembungkus. Tidak mengedit argumen, menjalankan kode keluaran model, meminta perbaikan atau mencoba mesin lain. Beda tanda kutip di kode native saja dapat menggagalkan uji ini. Jika ditolak, laporkan verifikasi gagal; bukan bukti eksekusi. Uji tidak menjawab soal kualitas jawaban akhir.
- Periksa identitas panggilan dan argumen yang **dikirim balik oleh host** sesudah tool, bukti pemilik dan halaman saat sesi masih aktif, lalu cleanup tanpa memanggil hook selesai sendiri. Body native tetap dibatasi sebagai data tidak tepercaya oleh Main. Pada permintaan terakhir endpoint memberi tanda akhir tetap, bukan penilaian oleh model.
- [main_kept_turns](../../tests/main_kept_turns.py) memakai respons tetap dan riwayat percakapan asli, bukan inferensi. Tugas pertama menyimpan jendela. Percakapan kedua tidak bisa melihat atau melanjutkannya meski menyebut ID-nya. Pemilik awal dengan task ID baru memeriksa tab persis itu, menghadapi upaya penulis lawan yang harus diblokir, lalu menutupnya. Proses pekerja harus sudah berakhir. Periksa 11 permintaan per kasus.
- **Situs tunggal:** https://example.com. Konteks kanal CLI, Desktop dan Telegram tidak berarti klien fisik. Pakai HOME baru per perintah dan mesin dari bagian awal dokumen. Penamaan log berikut dipakai untuk [laporan tereduksi](../../scripts/report_conversation.py). Nama direktori host pada contoh adalah empat pin H1–H4 yang sudah disiapkan di lab. `runhost` di bawah menyetel lingkungan uji bersih; pasang plugin hanya lewat discovery test_host di dalamnya.

```bash
prefix="$lab/run/full-turn"
runhost() {
  local pin=$1; shift
  local temp; temp=$(mktemp -d "$lab/home/turn.XXXXXXXX")
  mkdir -p "$temp/.hermes" "$temp/tmp" "$temp/cache" "$temp/config" "$temp/run"
  env -i HOME="$temp" HERMES_HOME="$temp/.hermes" TMPDIR="$temp/tmp" \
    XDG_CONFIG_HOME="$temp/config" XDG_CACHE_HOME="$temp/cache" XDG_RUNTIME_DIR="$temp/run" \
    PATH="$lab/envs/$pin/bin:/usr/bin:/bin:/usr/sbin:/sbin" VIRTUAL_ENV="$lab/envs/$pin" \
    LANG=en_US.UTF-8 LC_ALL=en_US.UTF-8 PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 \
    TERM=dumb DO_NOT_TRACK=1 ANONYMIZED_TELEMETRY=false OC_DISPOSABLE_TEST=yes \
    HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 nice -n 12 python -Bu "$@"
}
for pin in main main-new main-frozen release; do
  runhost "$pin" tests/main_kept_turns.py "$lab/engine"
  sources=(control)
  if test "$pin" = main-frozen; then sources+=(qwen qwen4b); fi
  for model in "${sources[@]}"; do
    for exposure in catalog direct; do
      for mode in independent native; do
        opt=(--control)
        if test "$model" != control; then
          opt=(--offline "$lab/envs/inference/bin/python" "$lab/models/$model")
        fi
        if test "$exposure" = direct; then opt+=(--eager); fi
        rc=0
        runhost "$pin" tests/main_agent_session.py "$lab/engine" "$mode" "${opt[@]}" \
           >"$prefix-$pin-$model-$exposure-$mode.log" 2>&1 || rc=$?
        if test "$model" = control; then test "$rc" = 0; else test "$rc" = 0 || test "$rc" = 2; fi
      done
    done
  done
done
labrun core python -B -m unittest discover -s tests -p test_conversation_results.py
labrun core python -B scripts/report_conversation.py "$prefix" "$prefix.csv"
```

Gagal tertutup pada kontrol tidak lengkap, duplikasi, mode berubah, data di luar daftar, keberhasilan tanpa lintasan sah, kegagalan cleanup atau kegagalan utas di log. Laporan menolak menimpa berkas. Exit 2 sesudah laporan lengkap berarti ada percakapan yang tidak mencapai bukti navigasi. Ini bukan pengganti corpus V38, hitungan inferensi V38 atau tes ponsel.

### V44, V46–V47 · Serah terima ke agen dalam satu giliran

Gunakan lingkungan lab bersih per pin seperti di atas. Hanya direktori data sementara, Chrome headless, otoritas tanda tangan dan API streaming lokal, AX aplikasi uji tanpa jendela tampak. Satu navigasi baca publik IANA oleh agen dan satu klik pemilik ke Domains. Jangan menghubungkan bot, data pengguna atau proses AX harian. Jalankan masing-masing skrip pada HOME baru.

```bash
labrun core python -Bu tests/owner_links_chrome.py "$lab/engine"
labrun core python -Bu tests/reading_panel.py "$lab/engine" --links
main python -Bu tests/main_handoff_turn.py "$lab/engine"
```

Pengujian host dilakukan pada H1–H4. Verifikasi jumlah pesan pengguna, riwayat navigasi, pemeriksaan ulang tab, tidak ada pemberitahuan baru, tugas sejawat selama penantian dan penolakan kapabilitas panel sesudah tugas. Ulangi main_monitor --links dan --reading serta main_channels --interruptions pada H3/H4. Uji batas dan balapan dengan test_reading melalui suite tiap pin.

Untuk diagnosis model saja, gunakan MLX lokal H3 yang sama dengan eksperimen percakapan. Terapkan batasan model sebelumnya, tanpa cache lintas permintaan. Jangan mengambil bobot atau kredensial dari profil aktif.

```bash
py="$lab/envs/inference/bin/python"
main python -Bu tests/probe_handback.py "$lab/engine" "$py" "$lab/models/qwen" "$lab/models/qwen4b"
main python -Bu tests/probe_handback.py "$lab/engine" --gate "$py" "$lab/models/qwen4b"
```

- Tanpa --gate, penguji menyelesaikan urutan tetap dahulu dan mencabut panel. Model hanya mengusulkan satu panggilan pada masing-masing dari tiga titik berbeda dalam salinan percakapan di memori, ID tab diganti token uji. Tidak mengeksekusi usulan tersebut. `other` berarti bentuk tidak persis sesuai; `no_valid_call` berarti pengurai tidak memperoleh satu panggilan valid. Jangan mengasumsikan alasan.
- Dengan --gate, jangan menyisipkan perintah basi. Perlu persis satu `tool_call` yang membungkus satu panggilan `original_chrome` dengan hanya `action: monitor`, lalu bentuk sama untuk `inspect`. Bila model tidak cocok, uji gagal tanpa penggantian usulan, perbaikan atau percobaan kedua. Hanya dua konstanta yang sudah cocok dapat masuk ke dispatcher. Selama inferensi, klien pemilik uji memeriksa status seperti panel aktif. Awal navigasi, panggilan panel pertama, inspeksi saat Jeda, inspeksi akhir dan respons penutup dikendalikan penguji. Ini bukan uji pemilihan awal V38.

### Flagship

**Bekukan sebelum corpus.** T13/T38, H3, katalog bawaan, satu per satu. Pengukuran baru per provider, bukan penggabungan dengan CSV lama. Pertahankan hash dan urutan 30 perintah di tests/probe_visible.py. Tiga seri: native campuran, mandiri browser, mandiri campuran. Tiap seri wajib 30/30 penulis sesuai mode dan nol pergantian diam-diam. URL, minimalitas dan parser dilaporkan terpisah. Pilihan langsung alat yang tidak ada di daftar tetap gagal meski parser menolong. Pengujian berhenti sebelum browser mengeksekusi jawaban. Bukan uji penyelesaian situs.

- AIAgent H3 asli dengan endpoint SSE loopback. Ambil prompt lengkap, alat sesuai kanal dan riwayat yang **benar-benar diterima** pada setiap langkah. Endpoint mengirim ke alias Flagship lewat API chat_completions 9router dalam proses pendek, tidak meneruskan kunci ke agen. Hanya tiga permintaan pilot publik atau corpus beku, HOME kosong, tanpa memori/konteks berkas. Ganti prefiks direktori kerja/HOME uji dan tolak sisa metadata lokal sebelum permintaan. Hanya peran, isi, riwayat dan skema, tanpa pengaturan tambahan model. Gunakan balasan nonstream dari router. Tidak menyimpan teks balasan, argumen bebas atau percakapan. Identitas backend di balik alias tidak disimpulkan.
- Hanya pencarian original_chrome dan deskripsi persis, sekali per jenis, yang boleh diteruskan dari daftar konstanta. Pilot di luar corpus menemukan bahwa pembanding lama menolak parameter opsional limit meskipun kueri persis. Untuk itu **dua kolom**: writer untuk jalur yang benar-benar dilayani host, serta legacy_writer yang berhenti pada pencarian dengan limit seperti penguji lama. Hanya integer 1–25 sesuai batas H3, tanpa parameter lain atau koreksi usulan. Maksimum tiga permintaan per kasus, tidak mengulang atau mencoba model lain. Hitung byte JSON badan permintaan dan token sesuai laporan provider; bukan harga, bukan jaminan cache atau biaya menyelesaikan tugas.
- Kandidat pre_llm_call hanya pada salinan sementara dan pilot berpasangan (sistem + skema awal harus sama). Kontrol negatif tanpa browser dan tanpa URL wajib sebelum kandidat boleh maju. Kegagalan kontrol membatalkan kandidat, bukan alasan mengubah panduan produksi. Seri visible tanpa --paired hanya dengan panduan awal.
- Dari root pengembangan pada macOS, lab menunjuk direktori lab yang berisi peluncur run (HOME bersih, env -i, label baru). Berikan direktori konfigurasi hanya untuk verifikasi binding baca-saja di proses klien. Jangan memuat profil itu ke agen atau menyalin isinya.

```bash
for mode in native independent; do
  "$lab/run" main-frozen "oc-turn-$mode" env OC_DISPOSABLE_TEST=yes \
    python -Bu tests/probe_turn_route.py "$mode" visible --flagship-home "$HOME/.hermes" \
    > "$lab/logs/oc-turn-$mode.log"
done
```

Untuk mereduksi dua rangkaian lengkap gunakan `python -B scripts/report_turn.py "$lab/logs/oc-turn" hasil.csv` (berkas keluaran harus baru). Penguji menolak data tidak lengkap, kandidat yang dicampur, hitungan pemanggilan tak cocok dan seri tidak berurutan. Gunakan pilot --paired hanya dengan data publik. Jangan meneruskan isi halaman, panel pengguna, token, log riwayat atau data privat ke model.

### V09 · Hook kompresi dan penghapusan

H1–H4, HOME sementara terpisah, tanpa model. main menunjuk ke peluncur pin uji seperti di atas. Jalankan juga tanpa --boundary untuk kasus percakapan biasa. Klien kedua dengan ID lain mencoba membuka jendela sebelum perubahan ID. Sesudah kompresi, ID awal menjadi kontrol negatif dan finalize lamanya tidak boleh menutup target pemilik baru.

```bash
for edge in compaction delete reset; do
  main python -Bu tests/main_kept_turns.py "$lab/engine" cli desktop telegram --boundary "$edge"
done
```

### Flagship · pemeriksaan pada Chrome

H3 saja, direktori data kosong dan browser uji terpisah. Skrip mengirim **hanya** riwayat awal publik atau peristiwa monitor uji yang diperiksa, bukan isi profil. Endpoint lokal menilai hasil model dan hanya mengirim konstanta yang sama persis dengan usulan. Tidak mengeksekusi kode yang disusun model, tidak memperbaiki usulan atau mengizinkan peralihan. Rekam penolakan sebagai kegagalan uji terkait. Pisahkan dari pengukuran V38. Prosedur ini menggantikan inferensi lokal di langkah lama.

```bash
for mode in independent native; do
  "$lab/run" main-frozen "oc-site-$mode" env OC_DISPOSABLE_TEST=yes \
    python -Bu tests/main_agent_session.py "$lab/engine" "$mode" --flagship-home "$HOME/.hermes"
done
"$lab/run" main-frozen oc-site-handback env OC_DISPOSABLE_TEST=yes \
  python -Bu tests/probe_handback.py "$lab/engine" --flagship-home "$HOME/.hermes"
```

Untuk main_agent_session, hanya navigasi example.com dan pembacaan katalog yang dapat masuk. Hasil navigasi diverifikasi di Chrome, bukan dari klaim model. Untuk probe_handback, perhatikan syarat --gate historis di atas: navigasi IANA, operasi panel dan balasan akhir dikendalikan penguji, hanya monitor dan inspect yang diukur.

Tambahan diagnosis terpisah: tambahkan --first-tab ke main_agent_session.py native, baik dengan --control maupun --flagship-home. Di sini hanya ada tambahan delapan literal navigasi baca yang dibekukan, sesi default dan timeout 30, tanpa penerjemahan Python. Untuk probe_handback.py ganti --flagship-home dengan --diagnose-flagship untuk usulan sesudah tugas selesai atau --discovered-flagship untuk gate monitor/inspect dengan dua pembacaan katalog tetap sebelum pembukaan. Tiga protokol ini tidak boleh digabungkan atau dihitung sebagai percobaan ulang yang sukses.

Untuk FLAGSHIP-START.csv, jalankan measure_start.py pada H3 untuk setiap arsip Git b445451, f923cc99 dan 64ea921 dalam urutan itu, mode native, kemudian 64ea921 mandiri. Gunakan profil baru dan --count 30 untuk setiap kelompok; klien bantu persetujuan tidak dikonfigurasi di lab. Jangan mengarahkan kredensial ke benchmark waktu. Catat tiap sampel dan hasil p95 urutan ke-29 dari 30. Untuk katalog jalankan measure_catalog.py di lingkungan core tanpa HERMES_HOME.

### V04 · Protokol terpisah, navigasi pertama berlabel

Ambang dibekukan sebelum menilai petunjuk baru. Pada H3, bandingkan petunjuk native ac38d3c dengan kandidat panduan saja. Main meminta label satu baris untuk UI dan merekomendasikan new_tab(url) untuk navigasi pertama. Mode, prompt mandiri, skema, handler, konfigurasi dan corpus tetap. Model hanya Flagship via 9router. Gunakan proses terisolasi, satu per satu. Metadata pembaca pasif host_resolution mengikuti endpoint uji Main (custom/oc-lab, tidak mengirim permintaan); pengukuran ulang kedua petunjuk menggunakan pembaca yang sama.

- **Chrome**, di luar corpus: tiga kanal logis. Jalankan main_agent_session.py native dengan --labelled --control lalu --labelled --flagship-home untuk tiap petunjuk. Hanya konstanta LABELLED_OPEN boleh diteruskan, termasuk label, sesi default, tipe dan nilai timeout. Tidak menerima bentuk lama sebagai pengganti. Syarat kandidat **3/3 kontrol dan 3/3 Flagship**, origin dan judul benar, satu target, penulis native saja, pemulihan inventaris. Pembanding mandiri yang tetap: 6/6 di H3, termasuk ketika browser_exec tersedia. Ini pengukuran perintah pertama, bukan keseluruhan jawaban situs.
- **Pemilihan**, 30 permintaan native visible pada probe_turn_route.py (tanpa --paired): pertahankan **30/30** writer, URL dan resolved, nol mesin lawan. Terbitkan juga minimal dan host_exact lama tanpa mengubah aturan. Tambahan labelled berarti usulan identik dengan konstanta untuk alamat terkait dan argumennya tetap identik setelah parser Main. Harus lebih baik dari pengukuran ac38d3c dengan protokol yang sama. Tidak mengirim ke browser.
- Jika kriteria tidak terpenuhi, jangan terapkan panduan baru; pertahankan catatan kegagalan dan hasil awal. Pengujian tidak mengubah ambang V38 atau mengizinkan aktivasi harian.

### V46–47 · Pemeriksaan pengembalian kendali

Di core tanpa HERMES_HOME, jalankan owner_links_chrome.py dan reading_panel.py --links dengan argumen pertama runtime engine. Di H1–H4 jalankan main_handoff_turn.py dan probe_handback.py dengan argumen pertama runtime engine, yang kedua memakai --catalog-control. Pada H3 saja, uji dengan model melalui probe_handback.py "$lab/engine" --live-catalog-flagship "$HOME/.hermes" (ekspansi HOME pemilik **sebelum** isolasi). Jangan memakai --gate lokal. Satu pesan pengguna; penemuan alat opsional dan tidak boleh melepaskan Jeda. Tugas sejawat tetap aktif, tidak ada pengiriman ke Telegram.

### V35 · Ekspor publik dari profil uji

Pada H1–H4, jalankan `main python -Bu tests/main_channels.py "$lab/engine" --interruptions --exports` dengan HOME/TMPDIR uji baru. Jangan memberikan lokasi profil, argumen model atau data produksi. Pemeriksa mengharuskan SessionDB hasil percobaan di bawah TMPDIR, membuat dua ekspor lokal lewat CLI setelah basis data ditutup, memeriksa pasangan ID dan memindai isi kedua format. Output per pin: jsonl_sessions = archived_sessions = 12, archived_tool_results = 44, local_model_calls = raw_markers = unreadable_files = 0. Kontrol negatif: test_channel_audit.py.

### V41/V45–V47 · Revisi tampilan, putus jaringan dan pengembalian

Gunakan HOME, TMPDIR dan runtime uji baru per putaran sesuai awal dokumen. Dua Chrome headless terpisah, penandatangan uji dan AppKit uji. Pemutusan jaringan melalui CDP hanya di penampil; bukan pada antarmuka jaringan Mac. OC_VIEW_AUDIT hanya untuk gambar halaman uji buatan, jangan digunakan pada sesi pemilik.

```bash
labrun core python -Bu tests/viewport_chrome.py "$lab/engine"
labrun core env OC_VIEW_AUDIT=yes python -Bu tests/reading_panel.py "$lab/engine" --links --reconnect
main python -Bu tests/main_monitor.py "$lab/engine" --reading
main python -Bu tests/main_handoff_turn.py "$lab/engine" --reconnect
main python -Bu tests/probe_handback.py "$lab/engine" --catalog-control --reconnect
# H3 saja. HOME di argumen ini diekspansi sebelum masuk ke lingkungan terisolasi.
main python -Bu tests/probe_handback.py "$lab/engine" --live-catalog-flagship "$HOME/.hermes" --reconnect
```

Tiga perintah pertama tanpa model; dua kontrol giliran memakai transport terprogram tanpa inferensi. Uji Flagship hanya untuk dua keputusan berikutnya dan pencarian skema opsional. Periksa transient_recovery, lost_step_reply, stale_resume_denied, same_tab, satu kunjungan dan pencabutan akses. Tidak memindahkan model bila gagal.

### V35 · Pemulihan tab dan jejak pembuka sekali pakai

```bash
labrun core python -Bu tests/private_loss_chrome.py
labrun core python -B -m unittest discover -s tests -p test_channel_audit.py
# Dua HOME baru per host. Jalankan ulang persiapan isolasi di antara kedua seri.
main python -Bu tests/main_channels.py "$lab/engine" --interruptions --exports
main python -Bu tests/main_channels.py "$lab/engine" --interruptions --exports --ephemeral-viewer
```

macOS, profil dan identitas buatan saja, tanpa model. private_loss_chrome tidak menerima PID, jalur profil atau alamat eksternal. Penampil uji Chrome yang baru dibuat dipaksa berhenti pada dua dari empat kondisi; pengendali memeriksa exit, data sementara dan pemulihan dokumen. Prosedur tidak mengaktifkan pelaporan crash.

Baca **dua hasil berbeda**: raw_markers untuk input dan akses formulir; spent_launch untuk tiket pembuka yang telah ditukar. found menghitung tiap tiket satu kali, walaupun ada di beberapa berkas. Jumlah di sinks dapat melebihi found. Laporkan jejak pembuka di V35 meski uji pemulihan tab dan penolakan pengulangan lulus. ephemeral-viewer hanya alat pembanding, bukan fitur pembuka Desktop atau Telegram.

### T25/T30/T35 · Desktop WebKit, bukan pembanding tautan

macOS dengan sesi grafis, AppKit, WebKit dan /usr/bin/osascript. HOME dan TMPDIR baru untuk tiap perintah. Gunakan labrun dan main dari bagian awal, tanpa gateway, profil aktif, akun, pengiriman ke Telegram atau model.

```bash
labrun core python -B -m unittest discover -s tests -p test_desktop_view.py
labrun core python -Bu tests/desktop_webkit.py
# H1–H4, satu lingkungan baru per pin
main python -Bu tests/main_channels.py "$lab/engine" --interruptions --exports --webkit
# H3, kontrol terpisah dengan penampil Telegram sekali pakai
main python -Bu tests/main_channels.py "$lab/engine" --interruptions --exports --webkit --ephemeral-viewer
```

Penampil khusus uji memuat salinan peluncur dengan kontrol tetap: mencegah aktivasi dan input desktop, memeriksa tampilan form serta pergantian visibilitas, dan menghentikan satu proses penampil khusus pada kasus loss. Produsen dan penerima nilai uji bersifat sintetis. Periksa 11 hasil, klaim unik, folder penampil dihapus, tidak ada konsumsi saat status tidak sah. Kasus per host: 12 sesi, 4 jendela WebKit, 4 formulir Mini App Chrome, 4 CLI. Empat pemeriksaan Undo/Redo adalah milik Chrome. spent_launch.desktop.found harus nol. Jangan memperlakukan hasil penampil sekali pakai Telegram sebagai implementasi produk, bukti perilaku HP atau izin membuka input di profil biasa.

### T29/T35/T44–45 · Aplikasi disembunyikan dan WebView dipakai ulang

Gunakan lingkungan terpisah seperti di atas. Tiap putaran kanal dan ekspor memakai HOME uji baru, bukan instalasi aktif. Jalur ini tidak membutuhkan akun Telegram, layanan bot atau data pengguna. Dua uji pertama memakai HTTPS loopback dan Chrome asli dengan penanda tangan dan callback Telegram khusus uji.

```bash
labrun core python -Bu tests/telegram_visibility.py
labrun core python -Bu tests/telegram_relaunch.py
labrun core python -Bu tests/reading_panel.py "$lab/engine" --links --reconnect
labrun core python -Bu tests/viewport_chrome.py "$lab/engine"
labrun core python -B -m unittest discover -s tests -p test_channel_audit.py
# H1–H4, lalu ulangi H3 dengan --ephemeral-viewer sebagai pembanding terpisah
main python -Bu tests/main_channels.py "$lab/engine" --interruptions --exports --webkit
```

- Visibilitas: lima penerimaan nilai baru dan dua penolakan. Dokumen yang terlihat belum cukup jika host disembunyikan. Cek bahwa membuka aplikasi bukan Resume agen.
- Pergantian: tiga penggantian sah tanpa reload dan tujuh kasus tidak memperoleh akses baru. Uji menahan satu respons klaim sampai klaim baru tiba dan menolak pembaruan riwayat pada kasus lain. Tepat satu GET dokumen per pasangan sah. Periksa juga revoked_or_spent, **bukan hanya exit code**. Tanda tangan yang bertahan di profil berarti V35 belum lulus walaupun pengujian perilaku hijau. Penanda input dan akses sesi tetap menggagalkan uji bila ditemukan.
- Panel: telegram_visibility, transient_recovery, lost_step_reply, manual_reclaim dan cleanup harus benar, network_loss tetap paused dan learning nol. Periksa pemisahan target, tidak ada aksi ganda dan hilangnya kontrol lama.
- H1–H4: per pin watched_markers = 20 input + 8 akses sesi + 8 tanda tangan/tiket pembuka. Cek hasil argv_missed, jangan memperlakukan daftar argv kosong atau proses yang sudah berakhir sebagai sampel bersih. Catat hitungan yang luput, tidak mencetak nama, argumen atau nilai. Jangan menjumlahkan tiket yang disimpan Chrome dengan penanda input atau menyimpulkan bahwa tidak ada jejak lain.
- Uji serah terima Flagship H3 mengikuti perintah V41/V45–V47 di atas; dijalankan terpisah dari audit kanal. Tidak mengirim data pengujian privat ke model.

### V29/V35/V45–47 · Ketukan di panel Telegram

Gunakan lab terisolasi di atas, macOS dengan Chrome terpasang. Gunakan HOME uji baru untuk tiap perintah.

```bash
labrun core python -Bu tests/telegram_gestures.py
labrun core python -Bu tests/telegram_visibility.py
labrun core env OC_VIEW_AUDIT=yes python -Bu tests/reading_panel.py "$lab/engine" --links --reconnect --gestures
labrun core python -Bu tests/viewport_chrome.py "$lab/engine"
```

- Formulir: dua klik dibatalkan, empat pilihan sah (sentuh, mouse, spasi, sentuh saat respons terdahulu terlambat). Periksa klik tepercaya dan penerima akhir; penggantian DOM saja tidak membuktikan pembatalan.
- Panel: viewport 390×844, dua konteks Chrome di proses berbeda. Aktivasi sentuh dilakukan melalui CDP penampil terpisah; bukan klik pada desktop. Sesudah kendali awal diambil, periksa dua klik batal dari 12 klik, Jeda, ketujuh geometri tombol tetap ketika pratinjau tertunda, satu kunjungan, learning nol, Stop dan cleanup. Bandingkan gambar di HOME uji, jangan memasukkannya ke repositori. Tanpa OC_VIEW_AUDIT tidak menyimpan gambar.
- Tab penutup, freeze dan resume harus benar-benar terjadi di Chrome. Saat kembali, periksa event tepercaya dan visibilitas, bukan hanya fokus. Jangan menimpa document.hidden atau menyuntikkan event visibilitychange untuk memaksa kelulusan. Kasus panggilan palsu terpisah tidak boleh melepaskan penahanan dari host.
- Reproduksi dasar: arsip a40c4e9 di direktori baru, salin hanya pengujian telegram_gestures.py dan reading_panel.py dari d80248c. Perintah pertama menunjukkan perpindahan pilihan ke tugas baru; uji panel berhenti pada penggantian tawaran. Pengujian berhenti pada kegagalan pertama. Tidak ada akses akun, password manager, bot atau perangkat asli.

### Perubahan profil tanpa panggilan alat baru · V05/V29/V45–47

Gunakan fungsi lab di awal, perintah dari root pengembangan dan HOME uji baru. Jalankan pengujian dispatcher di empat pin G5 dan matriks main_family di H3/H4. Jangan memakai profil yang sudah ada. Runtime pada contoh adalah direktori Distribution yang sudah dipersiapkan di lab.

```bash
main python -Bu tests/main_profile_drift.py "$lab/engine"
labrun core python -Bu tests/owner_links_chrome.py "$lab/engine"
labrun core python -Bu tests/reading_panel.py "$lab/engine" --links --reconnect --gestures
for layout in separate shared; do
  for parent in Default 'Profile 1'; do
    for peer in Default 'Profile 1'; do
      main python -Bu tests/main_family.py "$lab/engine" "$parent" "$peer" "$layout"
    done
  done
done
```

- Perubahan profil: preview_hidden, resume_refused, offline, same_target, form_retired dan cleanup benar, stale_resume = 2, inputs = 0. Hanya endpoint loopback dan kunci penerbit uji untuk UI privat. Navigasi publik ke example.com dilakukan oleh Chrome uji.
- Uji tautan: profile_changes_denied = 1. Periksa penghitung klik di dokumen, permintaan di server dan status tugas; penolakan pada respons saja tidak cukup.
- Untuk reproduksi kegagalan: pada arsip fa7e0cf gunakan hanya perangkat uji isolated_chrome.py dan owner_links_chrome.py dari 6dc498a. Jangan jalankan dengan Python -O. Helper memeriksa akar sementara, memindah Default sebentar, lalu mengembalikan direktori semula. Uji ini tidak boleh diarahkan ke data utama.
- Matriks dua root menguji kedua arah: identitas benar diterima dan identitas yang sama tidak diakui pada root lain. Pada root bersama tidak ada penggantian pemetaan. Tidak ada panggilan model untuk keempat program ini.

### T11/T13/T43 · Hasil pembaca pilihan akun dan Jeda

Gunakan empat pin dan Distribution seperti di atas, macOS dengan AppKit, compiler dan Chrome. Setiap pemanggilan di bawah memakai HOME sementara yang baru. Tidak perlu nama akun, profil, persetujuan perangkat atau model untuk pengujian ini. Jangan memakai Python -O. Permukaan uji pasif; periksa juga galat thread dan kegagalan persetujuan dalam keluaran, bukan exit code saja.

```bash
fresh_probe() (
  local kind=$1; shift
  local home
  home=$(mktemp -d "$lab/home/probe.XXXXXXXX")
  mkdir -p "$home"/{.hermes,tmp}
  labrun "$kind" env HOME="$home" HERMES_HOME="$home/.hermes" TMPDIR="$home/tmp" \
    XDG_CACHE_HOME="$home/cache" XDG_CONFIG_HOME="$home/config" "$@"
)
for mode in native independent; do
  for check in --prompt-binding --prompt-parity; do
    fresh_probe main python -Bu tests/main_engine.py "$lab/engine" --mode "$mode" "$check"
  done
done
for ref in baseline/github-b445451 baseline/installed-f923cc99; do
  project=$(mktemp -d "$lab/run/archive.XXXXXXXX")
  git archive "$ref" | tar -xf - -C "$project"
  mkdir -p "$project/tests"
  cp tests/{ax_peer.py,ax_surface.m,main_engine.py,prompt_binding_chrome.py,native_host.py,isolated_chrome.py,navigation_proof.py} "$project/tests/"
  (cd "$project"; fresh_probe main python -Bu tests/main_engine.py "$lab/engine" --mode native --prompt-parity)
done
fresh_probe core python -Bu tests/native_surface_chrome.py "$lab/engine"
```

Hanya berkas uji yang disalin ke arsip pembanding. Lihat [G2](G2.md) untuk jumlah pemeriksaan dan [G4](G4.md) untuk Jeda. Versi GitHub harus menunjukkan dua pemeriksaan, bukan satu; semua harus melaporkan input_calls nol dan same_tab benar. Untuk mengulang giliran H3, gunakan prosedur --live-catalog-flagship dengan --reconnect di atas, terpisah dari pengujian pasif.

### V35 · Pemuatan sebelum skrip

```bash
for i in 1 2 3; do
  fresh_probe core python -Bu tests/telegram_launch_boundary.py
done
for scenario in telegram_visibility telegram_relaunch private_loss_chrome; do
  fresh_probe core python -Bu "tests/$scenario.py"
done
fresh_probe main python -Bu tests/main_channels.py "$lab/engine" --interruptions --exports --webkit
```

Ulangi baris terakhir pada setiap pin, tanpa akun Telegram atau bot sungguhan. Catat kelompok berkas before_script (null berarti tidak diukur), active_after_load dan retained_after_revocation, bukan nilai penanda. Periksa jumlah grants: 1, 0, 1. Perbedaan sink aktif dengan sink pascapenutupan bukan bukti penghapusan. Setiap temuan di luar jalur privat dicatat sebagai kegagalan V35 meski probe selesai. [Hasil G5](G5.md).

### V29/V35/V45–47 · Fragmen kosong ketika formulir atau panel masih aktif

```bash
for scenario in telegram_relaunch telegram_visibility telegram_gestures telegram_launch_boundary desktop_webkit; do
  fresh_probe core python -Bu "tests/$scenario.py"
done
fresh_probe core python -Bu tests/reading_panel.py "$lab/engine" --links --reconnect --gestures
```

Gunakan HOME baru seperti fungsi fresh_probe di atas. Batas yang diamati: empty_swap dan rapid_swap termasuk dalam 12 kasus. Gunakan navigasi aktual ke /# dan pastikan href berakhir dengan pembatas fragmen sebelum mencoba tindakan lama. Percobaan awal dengan penetapan properti hash saja gagal menunggu pembatalan; tidak membuktikan bahwa navigasi terjadi. Pada panel, empty_relaunch_held, manual_reclaim dan verified_targets harus benar serta clicks_on_site tetap 1. Untuk mengulang kegagalan awal, gunakan arsip 711bbe9 tersendiri dan salin hanya tests/telegram_relaunch.py dari b5576dd. Periksa penanda pembuka secara terpisah meskipun kedua skenario pergantian lulus.

### V41 · Pemberitahuan tanpa judul dan pengukuran V38

Dengan fungsi fresh_probe di atas dan mesin terpin, jalankan dari checkout pengembangan. Dua baris terakhir diulangi untuk setiap pin H1–H4.

```bash
for t in notice_decisions_chrome heading_decisions_chrome overlays_chrome decision_chrome component_decisions_chrome frame_decisions_chrome framed_choices_chrome private_boundary_chrome private_outcome_chrome signup_chrome continuity_chrome private_chrome shadow_chrome frame_handoff_chrome owner_links_chrome late_submit_chrome measure_catalog; do
  fresh_probe core env -u HERMES_HOME python -Bu "tests/$t.py" "$lab/engine"
done
for frames in 0 2; do
  fresh_probe core env -u HERMES_HOME python -Bu tests/measure_surfaces.py --frames "$frames"
done
fresh_probe main python -Bu tests/main_framed_choices.py "$lab/engine"
fresh_probe main python -Bu tests/main_framed_choices.py "$lab/engine" --eager
```

Untuk pembanding, buat arsip e0136de terpisah di lab dan salin hanya tests/notice_decisions_chrome.py dari ef36b65. Kasus pertama gagal ketika aksi halaman lolos di balik pemberitahuan. Pengukuran waktu sebelum dan sesudah memakai berkas measure_surfaces yang sama. Lihat batas perhitungan [G5](G5.md). Uji dispatcher terbaru mencakup tiga jenis permukaan. Tiap invokasi memeriksa sembilan penolakan, tiga keputusan eksplisit dan enam otomatis, sembilan laporan dan cleanup.

### V39 · Berkas lokal dan eksternal

```bash
fresh_probe core env -u HERMES_HOME python -Bu tests/transfer_chrome.py "$lab/engine"
fresh_probe core env -u HERMES_HOME python -Bu tests/public_transfer_chrome.py "$lab/engine"
```

Perintah kedua membuka formulir uji Selenium dan registri IANA melalui HTTPS di proses Chrome berbeda. Hanya nilai uji dibuat sendiri; tidak menerima opsi berkas, situs, selector atau profil. Formulir Selenium tidak dikirim. Jika jaringan, struktur tabel atau tautan berubah, catat kegagalan. Jangan menyamakan klik dengan unduhan, pemilihan berkas dengan unggahan, atau unggahan dengan publikasi. Berkas diperiksa sebelum direktori sementara ditutup; keluaran hanya berupa hitungan dan status.

### T25, T27, T29–T31 · Situs selesai sebelum isian dipakai

Pakai fresh_probe di atas, tanpa inferensi. Perintah main diulang pada tiap pin H1–H4 dengan lingkungan pin masing-masing. Browser, CA, identitas, endpoint, data penyimpanan dan penanda hanya milik pengujian. Chrome tidak menghubungi layanan Telegram.

```bash
fresh_probe core env -u HERMES_HOME python -Bu tests/private_site_first_chrome.py "$lab/engine"
fresh_probe core env -u HERMES_HOME python -Bu tests/mini_chrome.py "$lab/engine"
fresh_probe main python -Bu tests/main_channels.py "$lab/engine" --exports --site-first --webkit
fresh_probe main python -Bu tests/main_channels.py "$lab/engine" --interruptions --exports --webkit
```

Baca tiga bukti terpisah: 16 kondisi dan 7 hasil terverifikasi tanpa penyimpanan; unopened_launch_retired setelah tugas selesai sebelum klaim; lalu settled_without_input=3, site_evidence=3 dan plugin_submits=0 per pin. Pada WebKit, penampil uji menulis dua penanda, membuktikan yang pertama dibersihkan saat tersembunyi, lalu memberi sinyal bahwa yang kedua sudah diketik sebelum navigasi. Ia tidak mengklik tombol. Pada CLI jangan memulihkan gema sebelum Enter. Periksa juga matriks interupsi lama dan kedua kategori spent_launch. Tanpa --webkit, --site-first hanya pembanding penampil tautan lama di Chrome, bukan bukti Desktop macOS. Untuk mengulang kegagalan awal, gunakan arsip 200ae32 terpisah dan hanya dua berkas tests/main_channels.py dan tests/private_outcome_chrome.py dari 6887632, H3, --exports --site-first.

### T44–T45 · Ketukan langsung dan uji publik

Gunakan fresh_probe dengan prasyarat macOS dan lingkungan bersih seperti di atas. Hanya penampil kedua yang memakai sertifikat sekali pakai untuk HTTPS loopback. Komunikasi bot dan identitas Telegram diganti pengirim dan penandatangan uji. Ulangi main_tap pada setiap pin. Tidak memerlukan model, akses bot produksi atau profil pribadi.

```bash
fresh_probe core env -u HERMES_HOME OC_VIEW_AUDIT=yes python -Bu tests/reading_panel.py "$lab/engine" --links --reconnect --gestures --direct
fresh_probe core env -u HERMES_HOME OC_VIEW_AUDIT=yes python -Bu tests/reading_panel.py "$lab/engine" --links --reconnect --gestures
fresh_probe main env OC_VIEW_AUDIT=yes python -Bu tests/main_tap.py "$lab/engine"
fresh_probe main python -Bu tests/main_handoff_turn.py "$lab/engine" --reconnect
```

- Putaran pertama: direct_steps=2, collision_and_resize=true, satu kali perluasan dan satu klik situs. Putaran kedua memakai daftar saja, bukan menonaktifkan produk. Masing-masing 12 ketukan, dua diblokir. Periksa tujuh read-*.png di HOME uji: tab kendali, tanda + dan −, pemulihan, pilihan tautan, hasil, keadaan dialog native dan putus. Jangan taruh tangkapan layar atau tiket di git.
- main_tap menguji tombol aktual di pratinjau, bukan mengirim indeks langsung. Dua browser/profil, pemilik yang ditentukan pengujian, halaman bantuan domain contoh IANA. Periksa tap-before.png dan tap-arrived.png. Domains dan About terpisah dan muat, navigasi menuju /domains tepat sekali, kontrol lama tidak dapat mengulanginya, Resume mengembalikan tab yang sama. Bila sumber atau tujuan tidak sesuai, pengujian harus gagal.
- main_handoff_turn menguji siklus giliran Main melalui protokol panel, bukan ketukan. public_link_anchors=1 dan penolakan Resume lama harus dibuktikan terpisah. Jalankan uji Flagship hanya dengan perintah --live-catalog-flagship yang sudah dicatat di atas.

## Verifikasi masih terbuka di iframe · 9c52175

Gunakan fungsi fresh_probe dan mesin terpin di atas. Jalankan dari checkout terpisah tanpa model. Setiap perintah memakai profil uji baru. Pada bagian host ganti main dengan masing-masing pin H1–H4 sesuai lab.

```bash
for t in private_surfaces_chrome private_site_first_chrome handoff_chrome frame_handoff_chrome viewport_chrome; do
  fresh_probe core env -u HERMES_HOME python -Bu "tests/$t.py" "$lab/engine" || exit 1
done
fresh_probe core env -u HERMES_HOME python -Bu tests/reading_panel.py "$lab/engine" --links --reconnect --gestures --direct
fresh_probe main python -Bu tests/main_verification_frame.py "$lab/engine"
fresh_probe main python -Bu tests/main_channels.py "$lab/engine" --interruptions --exports --webkit
fresh_probe main python -Bu tests/main_channels.py "$lab/engine" --exports --site-first --webkit
fresh_probe main python -Bu tests/main_tap.py "$lab/engine"
for n in 0 2; do
  fresh_probe core env -u HERMES_HOME python -Bu tests/measure_surfaces.py --frames "$n" || exit 1
done
```

Untuk mereproduksi masalah, salin hanya tests/private_surfaces_chrome.py ke arsip 691158a yang terpisah. Kasus frame_code harus gagal karena hasil sudah verified. Versi sesudah perbaikan: 12 penahanan hasil, tampilan, dan Resume, ditambah tiga kontrol. Dispatcher harus melaporkan enam penahanan, tiga hasil sesuai, tiga salah akun, nol submit, dua pemberitahuan dan cleanup per pin. Periksa spent_launch terpisah dari hasil perintah: penanda pembuka Mini App di luar batas privat membuat V35 gagal. Jalankan pengukuran waktu terakhir tanpa matriks lain, juga pada arsip acuan tanpa perubahan.

## Kolom yang dirender · 48adfdf

Gunakan perintah verifikasi iframe di atas. Pada versi ini private_surfaces_chrome memeriksa **17** penahanan dan tiga kontrol. Reproduksi sebelum perubahan: salin hanya versi baru tes ke arsip 9c52175. Kasus pertama shadow_expiry gagal pada pratinjau. Untuk memisahkan empat kegagalan pemeriksaan hasil, pilih satu kunci CASES per proses uji: aria_code, aria_frame, aria_shadow dan inert_shadow_frame. Jangan menggunakan data kartu atau akun nyata.

```bash
for name in aria_code aria_frame aria_shadow inert_shadow_frame; do
  fresh_probe core env -u HERMES_HOME python -Bu - "$lab/engine" "$name" <<'PY'
from pathlib import Path
import sys
sys.path.insert(0, 'tests')
import private_surfaces_chrome as t
case = sys.argv[2]
t.CASES = {case: t.CASES[case]}
t.run(Path(sys.argv[1]).resolve())
PY
done
```

Pada acuan, setiap percobaan menghasilkan AssertionError karena bukti diterima sebelum kolom privat ditutup. Jalankan kasus acuan yang diperkirakan gagal satu per satu bila shell berhenti pada galat. Pada kandidat, pastikan ketiga kontrol tambahan juga lulus. Untuk keseluruhan uji gunakan skrip aslinya tanpa pemilihan kasus.

## Pemeriksaan ulang tab bacaan · 46033c9

Dari checkout pengembangan dengan mesin terpin dan fresh_probe di atas. Untuk membandingkan hasil sebelum perubahan, salin hanya tests/view_handback_chrome.py ke arsip 292fa96 terpisah. Pada acuan, pengembalian pertama setelah perubahan akun belum ditahan. Pada kandidat, pastikan held=9, recovered=2, view_link_view dan reload_held benar.

```bash
fresh_probe core env -u HERMES_HOME python -B -m unittest discover -s tests -p test_reading.py
for t in view_handback_chrome reading_chrome owner_links_chrome handoff_chrome frame_handoff_chrome viewport_chrome private_surfaces_chrome; do
  fresh_probe core env -u HERMES_HOME python -Bu "tests/$t.py" "$lab/engine" || exit 1
done
fresh_probe core env -u HERMES_HOME OC_VIEW_AUDIT=yes python -Bu tests/reading_panel.py "$lab/engine" --links --reconnect --gestures --direct
fresh_probe main python -Bu tests/main_handoff_turn.py "$lab/engine" --reconnect
fresh_probe main python -Bu tests/main_tap.py "$lab/engine"
```

Ulangi dua perintah host pada H1–H4. Untuk uji model H3, pakai hanya prosedur --live-catalog-flagship --reconnect yang dicatat di atas. Pada uji panel lengkap kini ada 13 ketukan dan delapan gambar. Periksa read-account-changed.png di HOME uji: status Jeda, tab kontrol berbeda dari sasaran tugas, tidak ada nama akun, gambar pratinjau atau tombol aksi halaman. Jangan masukkan tangkapan layar dan tiket ke git.

## Penerimaan berkas uji · V39

Dari checkout terisolasi dengan mesin terpin. Perintah biasa memeriksa pemilihan saja; jaringan tab tidak mengizinkan POST. Formulir harus dari file-metadata-microservice.freecodecamp.rocks, tanpa penggantian isi atau respons.

```bash
fresh_probe core env -u HERMES_HOME python -Bu tests/upload_receipt_chrome.py "$lab/engine"
```

Khusus pengukuran penerimaan baru, tambahkan **--receipt** pada perintah di atas. Ini mengirim satu berkas teks yang dibuat penguji ke layanan analisis eksternal. Bukan bagian suite rutin atau perintah yang diulang ketika gagal. Tidak menerima masukan lokasi file, isi atau tujuan. Periksa attempted=admitted=received=1, http_status=[200], metadata_match, same_frame, verified_ledger dan cleanup. Status ready, kegagalan sesudah submit atau sekadar klik bukan bukti penerimaan.

### Pergantian profil di tengah perintah Chrome

Gunakan fresh_probe dan Distribution di atas, HOME terpisah per perintah. Jangan memakai Python -O. Jalankan dari akar pengembangan, tanpa membuka Chrome harian. Uji pergantian direktori mengharuskan profil sementara yang dibuat sendiri. Relay unit lengkap memerlukan paket Main dengan shim kompatibilitas (di core saja, satu uji gagal mengimpor agent).

```bash
fresh_probe core env -u HERMES_HOME python -Bu tests/profile_dispatch_chrome.py
fresh_probe main python -B -c 'from hermes_agent.compat import install; install();import unittest; unittest.main(module=None,argv=["unittest","discover","-s","tests","-p","test_relay.py"])'
runtime=$(fresh_probe core env -u HERMES_HOME python -B -c 'import sys;from pathlib import Path;from original_engine.distribution import Distribution;print(Distribution(Path(sys.argv[1])).python())' "$lab/engine") || exit 1
fresh_probe core env -u HERMES_HOME python -Bu tests/owned_engine.py "$runtime"
for t in standalone_lifecycle popup_chrome worker_chrome page_lifecycle_chrome intent_chrome private_boundary_chrome view_handback_chrome; do
  fresh_probe core env -u HERMES_HOME python -Bu "tests/$t.py" "$lab/engine" || exit 1
done
fresh_probe main python -Bu tests/main_profile_drift.py "$lab/engine"
for mode in native independent; do
  fresh_probe main python -Bu tests/main_engine.py "$lab/engine" --mode "$mode" --prompt-binding || exit 1
done
```

- owned_engine.py membutuhkan interpreter dari slot Distribution aktif, bukan direktori runtime. Periksa lima tab dalam satu jendela dan tidak ada sisa target. Untuk dispatcher dan pemilih akun ulangi H1–H4. Ulangi matriks main_family di H3/H4 seperti pada bagian perubahan profil tanpa panggilan alat baru.
- Untuk mereproduksi dua temuan di [G2](G2.md#pemeriksaan-profil-setelah-chrome-merespons), siapkan arsip Git terpisah di lab. Pada 2eb6369 salin hanya tests/profile_dispatch_chrome.py dari d090d23: empat penggantian tidak ditolak, tiga permintaan tiba. Pada d090d23 gunakan pengujian dari 256776a: lima penggantian lain tidak ditolak; tab tugas dalam kasus close ditutup. Kedua pengujian lama harus gagal. Baca seluruh baris hasil, bukan hanya assert pertama.
- Pada 256776a: 18 kasus, 9 penolakan, 18 tab tidak terkait selamat. Saat profil berubah, nol permintaan tujuan dan tidak ada penerusan sesudah batas pengukuran. Kasus startup tidak siap. Perubahan sewaktu menyiapkan navigasi tidak boleh melepas kepemilikan tab kosong untuk cleanup. Kontrol tanpa perubahan harus tetap berhasil.

### Dialog yang dikecualikan dari pilihan · V41

Gunakan HOME uji baru setiap putaran melalui fresh_probe. Chrome, server HTTPS lokal, frontend dan akun di halaman uji terpisah dari aktivitas harian. Jangan gunakan Python -O. Tidak ada dialog OS di pengujian ini.

```bash
for t in modal_visibility_chrome private_surfaces_chrome overlays_chrome decision_chrome shadow_chrome component_decisions_chrome frame_decisions_chrome framed_choices_chrome heading_decisions_chrome notice_decisions_chrome handoff_chrome frame_handoff_chrome modal_chrome viewport_chrome private_boundary_chrome view_handback_chrome; do
  fresh_probe core env -u HERMES_HOME python -Bu "tests/$t.py" "$lab/engine" || exit 1
done
fresh_probe core env -u HERMES_HOME python -Bu tests/reading_panel.py "$lab/engine" --links --reconnect --gestures --direct
fresh_probe main python -Bu tests/main_framed_choices.py "$lab/engine"
fresh_probe main python -Bu tests/main_framed_choices.py "$lab/engine" --eager
fresh_probe main python -Bu tests/main_verification_frame.py "$lab/engine"
```

- Bandingkan dengan arsip Git 63bee78 di direktori baru, salin hanya tests/modal_visibility_chrome.py dari 55e9fa2. Pada arsip lama, periksa daftar kegagalan sebelum assert: sebelas klik Report dan satu obstructed pada dua belas kasus. Dua kondisi inline ditambahkan setelah pembandingan pertama dan diuji kembali di arsip lama. Pada kandidat, periksa **12** penahanan dan **7** kontrol serta kedua urutan dialog. Kotak uji tidak menutupi tombol Report secara geometris kecuali penghalang modal Chrome.
- H1–H4 untuk tiga perintah terakhir. Per panggilan main_framed_choices: tiga konteks, 12 penolakan termasuk tiga penahanan baru, tiga pilihan eksplisit, enam otomatis menurut preferensi dan sembilan Report. Periksa penghitung di dokumen induk dan kedua iframe, bukan hanya status API. Per panggilan main_verification_frame: enam penahanan, tiga akun cocok, tiga selisih dan nol submit. Perbandingan pasif dua acuan untuk R08 memakai bagian T11/T13/T43 di atas, bukan uji dialog sistem.

### T25/T35 · Tujuan formulir dan respons 3xx

Gunakan `fresh_probe` di atas dengan HOME baru tiap proses, tanpa optimasi Python. Chrome dan WebKit di Mac, identitas uji, hanya loopback. Ulangi dua perintah host pada setiap pin H1–H4.

```bash
fresh_probe core env -u HERMES_HOME python -Bu tests/private_redirect_chrome.py
fresh_probe main python -B -c 'from hermes_agent.compat import install;install();import unittest,sys;sys.path.insert(0,"tests");unittest.main(module=None,verbosity=2)' test_private_channels test_private_identity test_private_management test_desktop_view test_channel_audit
fresh_probe main python -Bu tests/main_channels.py "$lab/engine" --interruptions --exports --webkit
```

Hasil pada Mac: 6 + 6 + 3 kasus; secondary, headers dan values semuanya nol. Pada acuan 0e78346 dengan ketiga berkas uji f959cd6, jumlahnya 12, 12 dan 6 sebelum assert gagal. Nilai spent_launch pada keluaran main_channels harus diperiksa terpisah dari exit code.

### V29 · HTTPS di Mac dan ponsel melalui Tailscale

[Uji transport](../../tests/telegram_https.py) memakai MiniApp pengembangan asli, tanpa izin untuk membuka tugas. Prasyarat: port uji kosong di IP Tailscale Mac, MagicDNS aktif, [sertifikat Tailscale](https://tailscale.com/docs/how-to/set-up-https-certificates) yang sah untuk nama itu dan berkas kunci privat milik pengguna berizin 0600. Tidak memasang gateway atau mengubah BotFather, Serve maupun Funnel.

Gunakan berkas JSON di luar repositori, direktori 0700. Hanya enam kunci dari pengaturan Mini App: `origin` (HTTPS, nama lengkap .ts.net dan port eksplisit, tanpa path), `listen` (IPv4 Tailscale Mac), `certificate`, `private_key` (keduanya path absolut), `bot_username` (tanpa @) dan `bot_id` (angka sebagai string). Tidak memakai token atau menyertakan kunci privat dalam JSON.

```bash
fresh_probe core env -u HERMES_HOME python -Bu tests/telegram_https.py "$lab/https-telegram/https.json" --seconds 900
```

1. Verifikasi sertifikat dan nama host menggunakan ca-store normal, rute awal 200, permintaan tanpa tanda tangan 403 dan nol izin. Pastikan hanya IPv4 privat yang mendengarkan, bukan semua antarmuka.
2. Selama proses ini aktif, buka origin itu dari HP melalui jaringan seluler dan Tailscale. Halaman tanpa tugas menampilkan “Permintaan tidak tersedia.”, tanpa kolom aktif. Ini hanya bukti keterjangkauan, bukan uji WebView Telegram.
3. Proses menutup port saat waktu habis atau menerima SIGINT/TERM. Periksa pelepasan port. Jangan menimpa listener yang ada, jangan mengarahkan bot harian ke layanan sementara. Bukti DM pemilik, pilihan formulir, pembatalan, kondisi Mac offline dan V35 dilaporkan terpisah.

### V29/V30/V35 · Pesan keluar dari adapter Hermes

Pada setiap pin H1–H4 dengan dependensi Telegram host, gunakan home baru:

```bash
fresh_probe main python -Bu tests/main_channels.py "$lab/engine" --interruptions --exports --webkit --telegram-adapter
```

Periksa `telegram_adapter_payloads`, `raw_markers`, `spent_launch`, `argv_missed` dan jumlah berkas gagal dibaca secara terpisah. Mode ini menjalankan TelegramAdapter, tetapi mengganti Bot.send_message dengan pengamat lokal. Tidak ada pengiriman Bot API. Pemeriksaan ini tidak mengubah atau membutuhkan pengaturan BotFather.

### V45 · Satu pesan panel ke Telegram pemilik

[Pengujian ponsel](../../tests/telegram_phone_panel.py) ini **mengirim satu DM sungguhan**. Bukan bagian suite otomatis. Memerlukan persetujuan pengiriman khusus dan konfigurasi Main Mini App pada bot yang benar. Tidak ada perintah BotFather di program ini. Gunakan H3, runtime dan argument JSON V29 yang sama. Hentikan uji HTTPS tanpa tugas terlebih dahulu agar tidak ada dua listener. Hanya pengujian panel, tidak meminta isian privat.

Entrypoint `tests/telegram_phone_panel.py` menerima direktori Distribution, path JSON dan flag eksplisit `--send-one`. Masukan standar harus pipe privat berisi dua baris: ID akun pemilik yang telah diverifikasi, kemudian token bot terkait. Keduanya dipasok oleh proses induk dari sumber lokal terotorisasi, bukan argumen, pesan chat, riwayat shell atau variabel konfigurasi uji. Jangan salin token ke repositori atau mencetak isi pipe. Uji dijalankan dengan `OC_DISPOSABLE_TEST=yes` hanya pada HOME baru.

Pengujian membuka lima tab example.com di Chrome terpisah, memakai dispatcher dan adapter Telegram pin host, mengecek nama dan ID bot lalu mengirim tautan. Gateway harian tidak dimulai ulang atau diambil alih. Buka dari DM di HP, pilih tab berbeda, Jeda, Lanjutkan tugas, Hentikan tugas. Periksa hasil pada Mac: lima tab, pratinjau, urutan perintah, target agen, sesi dan tab awal setelah cleanup. Jika pengiriman sudah dimulai dan hasil belum diketahui, **jangan ulangi**. Hentikan putaran tanpa menyatakan interaksi yang tidak tercatat sebagai sukses.

### V44 dan V47 · Stop dari panel sebelum akhir giliran

Jalankan untuk setiap pin H1–H4 dari lingkungan pengembangan, terpisah dari uji HP. Gunakan `fresh_probe` dan Distribution yang sudah disiapkan di atas. Semua halaman dan endpoint pengujian di loopback, bukan Telegram pemilik. Tidak memerlukan model, token, atau pengubahan konfigurasi bot.

```bash
fresh_probe main python -B -c 'from hermes_agent.compat import install; install(); import sys, unittest; sys.path.insert(0, "tests"); unittest.main(module=None)' test_runtime_lifecycle test_continuity test_reading test_viewport test_action_envelope test_independent test_profile_live
fresh_probe main python -Bu tests/main_panel_stop.py "$lab/engine"
```

Pada 0fcba46 per pin: 112 tes unit, lima Stop, 15 tab ditutup sebelum akhir giliran, lima sesi sejawat tetap dapat digunakan, 20 permintaan terlambat ditolak. Sejak 5a27c48, [dua kasus tambahan](G4.md#stop-saat-status-panel-memeriksa-profil) menahan pemeriksaan profil saat status dan sambung ulang. Per pin: tujuh Stop, 25 tab ditutup dini, tujuh sesi sejawat tetap utuh, 28 permintaan terlambat ditolak. Harus ada `polls_retired_after_stop=2` dengan kedua balasan `inactive` setelah pelepasan penantian. Satu penutupan yang sengaja dibuat gagal **harus** menghasilkan satu peringatan cleanup sebelum sukses di hook akhir. Periksa `cleanup_recovered=1`, `kept_deferred=1` dan exit 0. Jangan hitung cleanup pada teardown sebagai sukses Stop dini. [Hasil dan batas](G4.md#stop-sebelum-giliran-hermes-berakhir).

### V29 V30 V35 dan V43 · Waktu isian

Dari root pengembangan, dengan HOME baru per perintah dan lingkungan uji yang sudah disiapkan. Tidak mengubah waktu perangkat atau menghubungi bot Telegram.

```bash
for scenario in private_expiry_chrome telegram_visibility telegram_relaunch telegram_gestures private_window private_redirect_chrome desktop_webkit telegram_launch_boundary; do
  fresh_probe core python -Bu "tests/$scenario.py" || exit 1
done
# Masing-masing pin H1–H4:
fresh_probe main python -B -c 'from hermes_agent.compat import install; install(); import sys, unittest; sys.path.insert(0, "tests"); unittest.main(module=None)' test_private_channels test_private_management test_private_identity test_continuity test_viewport
fresh_probe main python -Bu tests/main_channels.py "$lab/engine" --interruptions --exports --webkit --telegram-adapter
```

Pada f2c731e, minta delapan hasil true dan 16 penanda berbeda di `private_expiry_chrome`. Pengujian menggunakan waktu nyata dengan jam kalender tiruan hanya di tab uji untuk dua kondisi per jalur. Bedakan hasil pemeriksaan editor, laporan sisa tanda tangan URL dan kegagalan membaca berkas. Exit 0 pada pengukuran jejak tidak berarti V35 lulus. [Hasil pada empat pin](G5.md#jejak-privasi-setelah-perbaikan-tenggat).

### V05 · Jendela Mac pada dua profil uji

Dari root pengembangan dengan `fresh_probe` di atas. Mac dengan Chrome asli dan izin Accessibility yang sudah tersedia; tidak meminta perubahan izin. `--visible` membuka jendela sementara khusus uji. Hanya untuk pengujian berjendela yang sudah diizinkan. Setiap panggilan memakai proses dan profil baru, bukan retry.

```bash
fresh_probe core python -B tests/test_singleton_launch.py GuiLaunchTests \
  SingletonNotificationTests.test_shutdown_response_is_reported_without_replaying_the_request \
  SingletonNotificationTests.test_missing_ack_has_one_send_and_no_relaunch \
  SingletonNotificationTests.test_fragmented_ack_and_exact_arguments_use_a_short_private_socket_alias \
  SingletonNotificationTests.test_connected_peer_must_be_the_verified_browser_pid \
  SingletonNotificationTests.test_reused_browser_pid_is_rejected_before_sending
probe_gui() (
  for profile in Default 'Profile 1'; do
    fresh_probe core env -u HERMES_HOME python -Bu tests/profile_singleton_chrome.py \
      --visible --profile "$profile" "$@" || exit 1
  done
)
probe_gui && probe_gui --no-pages && probe_gui --relay && probe_gui --relay --no-pages
```

Hasil yang diperiksa: 9 tes unit, 4 ACK dengan profil benar, 4 sesi relay dengan `sends=1`, `endpoint_match=true`, `owned=1`, seluruhnya `cleanup=true`. Untuk kontrol negatif headless, tanpa `--visible` hanya di lapisan singleton: teramati `reply_kind=shutdown` dan exit 1, bukan keberhasilan. [Hasil dan batas](G2.md#v05--jendela-mac-pada-dua-profil-uji).

### V41 · Izin notifikasi Chrome

Khusus profil uji terpisah di Mac, dengan izin Accessibility yang sudah tersedia. Dari root pengembangan, gunakan lingkungan uji, runtime terkunci dan fungsi fresh_probe di atas. Kedua perintah dengan --visible membuka Chrome sementara. Jangan menjawab popup izin selama uji. Penguji menutup sesi tugas dan proses sementaranya. Tidak memakai model, akun atau layanan publik.

```bash
fresh_probe core env -u HERMES_HOME python -Bu tests/permission_surface_chrome.py "$lab/engine" --visible
fresh_probe core env -u HERMES_HOME python -Bu tests/permission_surface_chrome.py "$lab/engine" --visible --peer
for check in native_surface_chrome overlays_chrome modal_chrome decision_chrome popup_chrome continuity_chrome; do
  fresh_probe core env -u HERMES_HOME python -Bu "tests/$check.py" "$lab/engine" || exit 1
done
# Per pin H1–H4, dengan lingkungan main pin tersebut:
fresh_probe main python -B -c 'from hermes_agent.compat import install; install(); import sys, unittest; sys.path.insert(0, "tests"); unittest.main(module=None)' test_native_surface test_viewport test_continuity test_action_envelope test_reading
```

Kedua run GUI memerlukan pending/default, native_dialog_pending, dua penahanan, nol klik belakang, satu Resume tertahan, nol grant. Run peer juga memerlukan satu aksi pada tugas lain, sementara izin tugas pertama tetap pending. Status denied dari Chrome headless bukan pengganti hasil ini. [Bukti](G4.md#izin-notifikasi-chrome-berjendela).

### V41 · Transisi

Dengan prasyarat yang sama seperti [uji izin](#v41--izin-notifikasi-chrome), verifikasi juga pengiriman perintah tanpa menunggu popup terlihat terlebih dahulu. Satu pemicu lokal per proses:

```bash
permission_check() (
  fresh_probe core env -u HERMES_HOME python -Bu tests/permission_surface_chrome.py "$lab/engine" --visible "$@"
)
permission_check --immediate && permission_check --after-ms 180 && permission_check --after-ms 320 && permission_check --peer
```

Tiga uji awal memerlukan withheld=true, actions=0 dan pending/default, lalu dialog harus teramati. Run peer memakai kriteria pada uji izin. Jangan menggunakan keberhasilan sesudah popup muncul untuk menggantikan hasil --immediate. [Sebelum dan sesudah](G4.md#perintah-saat-popup-mulai-muncul).

### V45 dan V47 · Pemulihan status popup

Dari root pengembangan, gunakan runtime dan fresh_probe sebelumnya. Pengamatan AppKit uji memerlukan izin yang sudah tersedia. Tidak ada pengiriman ke bot atau server luar.

```bash
fresh_probe core env -u HERMES_HOME python -Bu tests/reading_panel.py "$lab/engine"
fresh_probe core env -u HERMES_HOME python -Bu tests/reading_panel.py "$lab/engine" --gestures --direct --links --reconnect
for check in viewport_chrome handoff_chrome view_handback_chrome owner_links_chrome private_surfaces_chrome; do
  fresh_probe core env -u HERMES_HOME python -Bu "tests/$check.py" "$lab/engine" || exit 1
done
# Per pin H1–H4
fresh_probe main python -B -c 'from hermes_agent.compat import install; install(); import sys, unittest; sys.path.insert(0, "tests"); unittest.main(module=None)' test_native_surface test_viewport test_continuity test_action_envelope test_reading
```

Harus tercatat writer_notice_cleared=true dan replayed_actions=0 sebelum pengujian aksi pemilik. Pastikan tombol Detail dan status tugas muncul kembali; hasil Status saja tanpa kanvas tidak cukup. [Bukti](G4.md#panel-pulih-setelah-popup-ditutup).

### V45–V47 · Hermes Main dan jendela tugas nyata

Jalankan hanya pada Mac dengan izin pengujian Chrome berjendela, HOME terisolasi serta Accessibility yang sudah tersedia. Satu proses baru per pin. Tidak menyentuh peluncur pribadi. Tidak ada pengiriman pesan ke Telegram.

```bash
# Per pin H1–H4
fresh_probe main python -Bu tests/main_window_handoff.py "$lab/engine" --visible
# Regresi H3, penguji lama tanpa jendela
fresh_probe main python -Bu tests/main_panel_stop.py "$lab/engine"
```

Verifikasi lima target dalam satu jendela, dua tab awal utuh, satu perubahan pada tab pilihan, penolakan controller kedua, pengulangan dan Resume lama, target agen tidak berganti, dua penolakan HTTP setelah Stop. [Batas hasil](G4.md#ambil-alih-di-chrome-berjendela-dengan-hermes-main).

### V46 · Gulir terukur dan batas pengujian HP

```bash
# H3 terisolasi; pertama membuka jendela uji, kedua hanya menampilkan bantuan CLI.
fresh_probe main python -Bu tests/main_window_handoff.py "$lab/engine" --visible --scroll
fresh_probe main python -B tests/telegram_phone_panel.py --help
```

Run H3 lokal harus mencatat step=down, other_tab_changes=1, replayed=0 dan closed_before_turn_end=true. Uji fisik **bukan** bagian langkah di atas. Ikuti prasyarat pengiriman satu DM pemilik sebelumnya. Dalam sesi HP yang dijadwalkan gunakan opsi --window-handoff bersama --send-one. Ketuk Jeda → Ambil alih → pilih tab selain sasaran tugas → Gulir turun satu kali → Kembalikan ke agen → Hentikan tugas. Periksa other_tab_scrolled, handback, early_cleanup, stopped masing-masing satu, tanpa unconfirmed_step. Kiriman atau aksi yang hasilnya belum pasti tidak diulang. [Catatan bukti](G4.md#bukti-gulir-untuk-serah-terima).

### V32, V43, V47 · Kontrol sebelum akses penyimpanan

Dengan lingkungan pengujian yang sudah disiapkan, satu HOME baru per proses. Chrome tanpa jendela, TLS loopback, tanpa akun, bot atau Keychain nyata.

```bash
# Ulangi kelompok unit per pin H1–H4.
fresh_probe main python -B -c 'from hermes_agent.compat import install; install(); import sys, unittest; sys.path.insert(0, "tests"); unittest.main(module=None)' test_private_channels test_private_management test_private_identity test_receipt test_continuity test_viewport
for check in private_cancel_chrome private_manage_chrome private_storage_chrome private_chrome private_outcome_chrome private_site_first_chrome; do
  fresh_probe core env -u HERMES_HOME OC_DISPOSABLE_TEST=yes python -Bu "tests/$check.py" "$lab/engine"
done
```

`private_cancel_chrome`: cases=20, late_operations=[], backend=memory, lalu delapan kasus [pengiriman privat](G4.md#jeda-sebelum-pengiriman-nilai-ke-chrome). Untuk `otp` dan `passphrase`, `sends` dan `filled` harus nol pada Jeda, Stop dan tenggat, masing-masing satu pada `current`. Tiga kasus OTP di luar `current` juga menyertakan permintaan bukti situs. Periksa juga empat hasil tersimpan yang tidak boleh dibatalkan secara fiktif dan enam catatan niat yang harus dicabut tanpa mengubah bukti sebelumnya. Ini menguji kontrol panel di proses lokal, bukan jaringan HP.

### V43 dan V47 · Panel dan formulir bersamaan

```bash
# Satu kali per pin H1–H4, selalu dengan HOME dan Chrome uji baru.
fresh_probe main python -Bu tests/main_private_stop.py "$lab/engine"
```

Setiap pin: hidden=2, late_store_operations=0, revoked=4, peers_preserved=2, closed_before_turn_end=2. Tidak membutuhkan token bot, akun pengguna atau penulisan Keychain.

### V44 · Resume formulir yang dibatalkan

```bash
# Tiap pin H1–H4, HOME terpisah. Hanya HTTPS loopback dan profil uji.
fresh_probe main python -Bu tests/main_private_resume.py "$lab/engine"
fresh_probe main python -Bu tests/main_private_stop.py "$lab/engine"
fresh_probe main python -B -c 'from hermes_agent.compat import install; install(); import sys, unittest; sys.path.insert(0, "tests"); unittest.main(module=None)' test_private_channels test_private_management test_private_identity test_receipt test_continuity test_viewport test_frame_handoff test_reading
# Jalankan regresi Chrome terpisah dari host.
for check in handoff_chrome frame_handoff_chrome inspect_pause_chrome private_cancel_chrome; do
  fresh_probe core env -u HERMES_HOME OC_DISPOSABLE_TEST=yes python -Bu "tests/$check.py" "$lab/engine"
done
```

Harapkan `resumed` hanya untuk anonymous dan account, `reconcile` untuk new_document dan ambiguous. Per pin: delapan balasan tidak berlaku, empat Resume selama kolom privat masih ada ditahan dan empat Stop final. Uji kedua memastikan pembatalan saat pemrosesan tidak dianggap formulir kosong.

### V11 dan V13 · Pemeriksaan editor melalui paket

H1–H4, satu HOME uji bersih per perintah. Main memasang paket hanya di workspace sementara melalui PackageView. Uji memilih fungsi pemeriksa dari paket lama, bukan menjalankan kelas pengunggah. Inventaris memakai salinan terpasang sementara dari manifest asli, terpisah dari pengujian modul dengan origin HTTPS loopback.

```bash
fresh_probe main python -Bu tests/main_editor_read.py "$lab/engine"
fresh_probe main python -B -c 'from hermes_agent.compat import install; install(); import sys, unittest; sys.path.insert(0, "tests"); unittest.main(module=None)' test_catalog_router test_installed_steps test_job_boundaries test_action_envelope test_site_reader test_site_packages test_site_runner
for check in intent_chrome catalog_chrome jobs_chrome; do
  fresh_probe core env -u HERMES_HOME OC_DISPOSABLE_TEST=yes python -Bu "tests/$check.py" "$lab/engine"
done
```

Harapkan unchanged_manifests: packages=5, legacy=1, controls=22, steps=18, origin_steps=22. YouTube: ready=2, separate_grants=2, denied=9, file_changes=0, submits=0. TikTok: ready=2, wrong_account=1, missing_account=1, busy=1, different_step_denied=1, revoked=1, revoked_in_flight=3, late_menu_opens=0, private_denied=1, file_changes=0, posts=0, module_unchanged=true. V18: izin dicabut sebelum worker menerima permintaan, termasuk saat izin pengganti berbeda maupun sama. Hanya panggilan baru yang bisa memakai izin baru. Regresi jobs_chrome memakai fungsi penghitung lokal sesuai tes G3, bukan inferensi. Hasil ini bukan bukti akun sosial nyata.

### T40 · Inventaris calon kode tanpa instalasi

Pin sumber [berkas peninjauan](RELEASE.md) dan runtime lab yang sudah disiapkan. Perintah berikut tidak memilih versi lain atau mengunduh dependensi.

```bash
ref=e9bf09c1d8864b9b650d090ecfec33f5b3c29bf9
git rev-parse "$ref^{tree}"
git ls-tree -r -l "$ref" | awk '{m[$1]++; bytes+=$4} END {print NR,bytes;for(t in m) print t,m[t]}'
for base in baseline/github-b445451 baseline/installed-f923cc99; do
  git diff --no-renames --name-status "$base" "$ref" | cut -f1 | sort | uniq -c
  git diff --exit-code "$base" "$ref" -- docs/examples
done
git diff --exit-code baseline/installed-f923cc99 "$ref" -- chrome_captcha.py native_auth.py startup.py
git diff --exit-code "$ref" -- original_engine/distribution.py original_engine/wheels.json
fresh_probe core env -u HERMES_HOME python -B - "$lab/engine" <<'PY'
from pathlib import Path
import json, sys, subprocess
from original_engine.distribution import PIN, Distribution
dist = Distribution(Path(sys.argv[1]).resolve())
print(PIN, dist.status())
exe = dist.python()
code = """
import importlib.metadata as m, json
print(json.dumps({d.name.lower().replace('_','-'):(d.version,
    d.metadata.get('License-Expression') or d.metadata.get('License'),
    any('license' in str(p).lower() for p in d.files)) for d in m.distributions()}))
"""
found = json.loads(subprocess.check_output([exe, '-I', '-B', '-c', code]))
items = json.loads(Path('original_engine/wheels.json').read_bytes())
for item in items:
    name = item['package'].lower().replace('_','-')
    version, label, notice = found.pop(name)
    assert (version, label) == (item['version'], item['license'])
    print(name, version, label, notice)
print('other', sorted(found))
PY
```

Untuk inventaris artefak, periksa objek Git pada pin itu, bukan HOME harian. Periksa nama terkait profil, basis data, token, arsip dan log. Hitung kecocokan pola pada isi blob tanpa mencetak nilai; tinjau kecocokan satu per satu. Temuan nol tidak membuktikan V35.

### V45–V47 · Kendali kedaluwarsa selama pemeriksaan profil

Gunakan profil uji berjendela dan syarat yang sama dengan [uji serah terima](G4.md#ambil-alih-di-chrome-berjendela-dengan-hermes-main). Satu HOME terisolasi baru tiap perintah. Tidak ada pengiriman bot, pembacaan akun atau pemanggilan model.

```bash
# Ulangi pada lingkungan terpisah H1, H2, H3, H4.
fresh_probe main python -B -c 'from hermes_agent.compat import install; install(); import sys, unittest; sys.path.insert(0, "tests"); unittest.main(module=None)' test_viewport test_reading test_continuity test_frame_handoff test_private_identity test_private_channels
fresh_probe main python -Bu tests/main_window_handoff.py "$lab/engine" --visible --lease --scroll
fresh_probe main python -Bu tests/main_channels.py "$lab/engine" --interruptions --exports --webkit --telegram-adapter
# Regresi Stop H3 dan panel lokal tanpa host.
fresh_probe main python -Bu tests/main_panel_stop.py "$lab/engine"
fresh_probe core env -u HERMES_HOME python -Bu tests/reading_panel.py "$lab/engine" --links --reconnect --gestures --direct
```

`--lease` menahan selesainya pemeriksaan perangkat sampai 0,1 detik setelah batas diam 15 detik. Jam proses dan hasil pemeriksaan perangkat tidak diganti. Periksa lease_reclaimed=true, satu perubahan tab lain, tanpa pengulangan, dan cleanup sebelum akhir giliran. Tanpa `--scroll` perubahan berupa pembukaan Detail. Status lewat waktu tidak boleh membawa daftar tab atau memperbarui masa kendali; monitor hanya selesai sesudah Resume baru. Pisahkan hasil ini dari pembuktian fisik di HP dan jejak peluncuran V35.

### V11 dan V13 · Tab profil dan editor

Gunakan HOME terpisah per perintah pada H1–H4. Pertahankan pemisahan manifest asli dan origin uji seperti pada [pengujian paket](#v11-dan-v13--pemeriksaan-editor-melalui-paket). Ulangi pula ketiga uji inti di bagian itu.

```bash
fresh_probe main python -Bu tests/main_profile_editor.py "$lab/engine"
fresh_probe main python -Bu tests/main_editor_read.py "$lab/engine"
fresh_probe main python -B -c 'from hermes_agent.compat import install; install(); import sys, unittest; sys.path.insert(0, "tests"); unittest.main(module=None)' test_catalog_router test_installed_steps test_job_boundaries test_action_envelope test_site_reader test_site_packages test_site_runner test_viewport test_reading test_continuity test_frame_handoff test_visible_results
# H3 saja, kontrol pesan tanpa inferensi
for mode in native independent; do
  fresh_probe main env OC_DISPOSABLE_TEST=yes python -Bu tests/probe_turn_route.py "$mode" controls
done
```

Harapkan per pin: ready=2, wrong_account=3, unavailable=4, blocked_profile=2, extra_destination=1, revoked=1, selections=0, posts=0, peer_intact=true. Uji memastikan tab editor tetap aktif dan menu yang dibuka modul kembali tertutup. Delapan baris kontrol per mode di H3 mengukur petunjuk eksperimental di pesan, bukan keberhasilan V38.

### V08, V13, V14 dan V41 · Perubahan selama pengiriman perintah

Gunakan satu HOME uji baru per perintah dan Chrome terpasang dengan direktori data sementara. Server dan semua POST berada di loopback. Tidak ada akun, pemilihan media, model atau pesan Telegram.

```bash
for t in step_admission_chrome intent_chrome catalog_chrome jobs_chrome late_submit_chrome overlays_chrome modal_chrome decision_chrome popup_chrome; do
  fresh_probe core env -u HERMES_HOME OC_DISPOSABLE_TEST=yes python -Bu "tests/$t.py" "$lab/engine" || exit 1
done
# Masing-masing pada H1–H4
fresh_probe main python -Bu tests/main_editor_read.py "$lab/engine"
fresh_probe main python -Bu tests/main_profile_editor.py "$lab/engine"
fresh_probe main python -B -c 'from hermes_agent.compat import install; install(); import sys, unittest; sys.path.insert(0, "tests"); unittest.main(module=None)' test_catalog_router test_installed_steps test_job_boundaries test_action_envelope test_site_reader test_site_packages test_site_runner test_viewport test_reading test_continuity test_frame_handoff test_visible_results test_decisions test_native_surface
```

[Uji draf](../../tests/step_admission_chrome.py) mengubah DOM saat perintah `installed` diteruskan ke worker asli. Delapan kasus harus menghasilkan `held` tanpa klik. Bukti yang sudah terlihat harus terverifikasi tanpa klik. Hanya kontrol tanpa perubahan yang menghasilkan satu klik dan satu POST draf. Periksa no_replay=10 sesudah pengulangan pada dokumen baru. Situs uji sendiri yang menutup dialog sesudah navigasi ditolak. Pada [uji editor](../../tests/main_editor_read.py), periksa late_interruptions=2, opens_behind_interruption=0, late_menu_opens=0 dan ready=2 per pin. Lihat [bukti](G5.md#perubahan-halaman-saat-perintah-dikirim).

### V35, V45 dan V47 · Kedaluwarsa panel

Dari cabang pengembangan dengan satu HOME baru per perintah. Hanya profil sementara, akun dan penanda sintetis, HTTPS loopback dan transport lokal. Tidak menghubungi bot atau menjalankan model. Gunakan lingkungan Main terpisah pada H1–H4 dan prasyarat UI dari [pemulihan popup](#v45-dan-v47--pemulihan-status-popup).

```bash
fresh_probe core env -u HERMES_HOME python -Bu tests/panel_expiry_chrome.py "$lab/engine"
fresh_probe core env -u HERMES_HOME python -Bu tests/reading_panel.py "$lab/engine" --links --reconnect --gestures --direct
for t in private_expiry_chrome telegram_visibility telegram_relaunch telegram_gestures telegram_launch_boundary; do
  fresh_probe core env -u HERMES_HOME python -Bu "tests/$t.py" || exit 1
done
fresh_probe core env -u HERMES_HOME python -B -c 'import sys, unittest; sys.path.insert(0, "tests"); unittest.main(module=None)' test_channel_audit
# Masing-masing pin Hermes
fresh_probe main python -B -c 'from hermes_agent.compat import install; install(); import sys, unittest; sys.path.insert(0, "tests"); unittest.main(module=None)' test_private_channels test_private_management test_private_identity test_continuity test_viewport test_frame_handoff test_reading test_action_envelope
fresh_probe main python -Bu tests/main_channels.py "$lab/engine" --interruptions --exports --webkit --telegram-adapter
```

Pada [uji ketukan](../../tests/reading_panel.py) dengan keempat opsi di atas, periksa `late_frame_retired=true`, `old_buttons_removed=[true,true]` dan `stale_steps=0`. Perubahan jam hanya di konteks penampil uji. Periksa juga bahwa tampilan baru bekerja sesudahnya, tanpa menganggapnya sebagai bukti tidur dan bangun HP fisik. [Hasil](G4.md#umur-pratinjau-saat-layar-berhenti).

[Uji panel](../../tests/panel_expiry_chrome.py) harus memberi `[true,true,true,0]` per kasus: kosong sebelum balasan dilepas, tetap kosong sesudahnya, pesan akhir sesuai, nol permintaan terlambat. Setelah penutupan normal periksa tujuh akses sesi dan tujuh tanda tangan peluncuran secara terpisah. Exit 0 memverifikasi perilaku panel dan keberhasilan pengukuran, **bukan** kelulusan V35. Jejak apa pun dari tanda tangan pembuka tetap temuan meski tugas sudah berakhir. [Hasil](G5.md#jejak-pembuka-panel-setelah-kedaluwarsa).

### V42 · Tawaran Google Password Manager

Mac, Google Chrome terpasang, izin Accessibility yang sudah tersedia, runtime terkunci dan `fresh_probe` seperti di atas. Hanya profil sementara tanpa akun dan sinkronisasi, loopback HTTPS, data uji acak. Jangan berinteraksi dengan Chrome saat pengukuran. `cycle` memilih tombol Google untuk Simpan dan Perbarui pada profil uji sementara. Tiga pengujian tanpa awalan `keep-` lainnya tidak menekan tombol manager. Setiap kasus `keep-` menyimpan satu penanda awal dan menguji apakah ia tetap dipakai, tanpa membaca isi penyimpanan.

```bash
fresh_probe core env -u HERMES_HOME python -B -c 'import sys,unittest;sys.path.insert(0,"tests");unittest.main(module=None)' test_password_offer
for c in cycle changed mismatch use keep-use keep-mismatch keep-pause keep-stop; do
  fresh_probe core env -u HERMES_HOME OC_DISPOSABLE_TEST=yes python -Bu tests/save_surface_chrome.py "$lab/engine" --visible --choice "$c" || exit 1
done
fresh_probe core env -u HERMES_HOME OC_DISPOSABLE_TEST=yes python -Bu tests/private_ui_chrome.py
for t in private_outcome_chrome private_storage_chrome signup_chrome; do
  fresh_probe core env -u HERMES_HOME OC_DISPOSABLE_TEST=yes python -Bu "tests/$t.py" "$lab/engine" || exit 1
done
```

`cycle`: tiga POST tanpa nilai, masing-masing satu tekanan pada dua langkah pertama dan nol pada langkah ketiga. `changed` dan `mismatch` harus menghasilkan `offer_mismatch`; `use` menghasilkan `not_requested`. Ketiganya tetap menampilkan tawaran asli yang diperiksa pada jendela tugas. Sesudah penutupan tugas, formulir login baru harus tetap kosong selama tiga detik untuk ketiganya. Pada `keep-*`, tugas kedua tidak boleh menekan Perbarui. Tunggu dua pembacaan tawaran untuk Jeda dan Stop. Tugas ketiga harus berhasil login hanya dengan penanda awal. Periksa tiga pemindaian untuk `cycle`, empat untuk setiap uji formulir kosong dan lima untuk setiap `keep-*`, tanpa penanda atau berkas tak terbaca. [Hasil interupsi](G4.md#perubahan-saat-chrome-menawarkan-penyimpanan) dan hasil [G4](G4.md#simpan-dan-perbarui-di-google-password-manager) berbeda dari pengujian [kanal dan jejak pembuka](G5.md#pemeriksaan-setelah-tawaran-google).

### V25 dan V42 · Login ulang

Gunakan lingkungan terpisah pada bagian [V42](#v42--tawaran-google-password-manager). Setiap perintah membuka Chrome berjendela hanya pada profil uji. Uji retensi memakai dua penanda acak baru yang hanya diterima situs HTTPS lokal. Lima sesi, dua POST login dengan akun yang benar, nol input baru setelah login dan nol login di profil lain. Periksa juga hasil `wrong_refused` dan ketujuh sampel berkas.

```bash
fresh_probe core env -u HERMES_HOME OC_DISPOSABLE_TEST=yes python -Bu tests/save_surface_chrome.py "$lab/engine" --visible --choice retention
# Terpisah, masing-masing pin Hermes. Exit 2 = terhalang, bukan lulus.
fresh_probe main env OC_DISPOSABLE_TEST=yes python -Bu tests/main_password_offer.py "$lab/engine" --visible
```

[Hasil Chrome](G4.md#login-ulang-dengan-isian-google-password-manager) dan [penolakan host](G5.md#batas-navigasi-hermes-pada-uji-google) diukur terpisah. Perintah kedua tidak mengubah aturan URL. Bila host menolak origin uji, langkah input, operasi provider dan pemeriksaan balasan pada perintah tersebut belum dijalankan.

### V26 V27 V30 V35 · Tujuan tombol kirim

Profil Chrome dan HOME uji baru per perintah, HTTPS loopback, tanpa akun, Keychain, model atau bot nyata. Dari direktori proyek dengan fungsi `fresh_probe` yang sama:

```bash
for check in private_submitter_chrome signup_chrome private_cancel_chrome private_site_first_chrome private_boundary_chrome private_storage_chrome; do
  fresh_probe core env -u HERMES_HOME OC_DISPOSABLE_TEST=yes python -Bu "tests/$check.py" "$lab/engine" || exit 1
done
```

[Penguji tombol](../../tests/private_submitter_chrome.py) menuntut 57/57 kasus dan pemindaian direktori uji setelah proses tertutup. Sembilan belas variasi per tujuan (login, daftar, OTP): delapan kontrol positif, tiga penolakan sebelum formulir pemilik dibuka, enam perubahan selama menunggu, dua perubahan pada pemeriksaan perangkat terakhir. Periksa juga [nama parameter](G4.md#akun-otp-dan-nama-kolom-saat-menunggu): tidak ada event submit dengan kunci pengganti. Situs uji membatalkan navigasi pada event submit dan memasang CSP `form-action 'none'`. Alamat dengan port 0 hanya untuk membedakan origin, bukan target koneksi. Keluaran tidak memuat isi kolom. Pengiriman POST oleh situs dan verifikasi akun ada di `signup_chrome`, bukan dari pengujian tombol yang dibatalkan.

### V29 V30 V35 V46 · Akses Mini App yang terlambat

Satu HOME uji per perintah. Hanya loopback HTTPS dengan sertifikat uji, identitas dan penanda sintetis, Chrome terpasang dengan profil baru. Tidak perlu token bot, konfigurasi produksi atau jaringan HP.

```bash
fresh_probe core env -u HERMES_HOME python -B -c 'import sys,unittest;sys.path.insert(0,"tests");unittest.main(module=None)' test_private_identity test_continuity test_viewport
for check in telegram_claim_chrome telegram_visibility telegram_relaunch telegram_gestures; do
  fresh_probe core env -u HERMES_HOME OC_DISPOSABLE_TEST=yes python -Bu "tests/$check.py" || exit 1
done
fresh_probe core env -u HERMES_HOME OC_DISPOSABLE_TEST=yes python -Bu tests/panel_expiry_chrome.py "$lab/engine"
```

[Penguji waktu nyata](../../tests/telegram_claim_chrome.py) membutuhkan lebih dari 90 detik. Jangan ubah jam atau tidurkan Mac selama pengukuran. Pembuka pertama mencapai pemeriksaan server sebelum detik ke-90 tetapi persiapan respons selesai sesudahnya. Periksa formulir pertama tetap tersembunyi, pembuka baru tetap dapat dipakai selama permintaan aktif dan tidak menggeser tenggat asli. Periksa juga permintaan yang kedaluwarsa atau dibatalkan tanpa penerbitan akses dan dua tampilan bersamaan dengan satu pengiriman. Hitung `spent_launch` terpisah dari akses sesi serta isian; uji fungsional hijau tidak meluluskan V35.

### V25 dan V42 · Restart profil uji

Prasyarat dan lingkungan [login ulang](#v25-dan-v42--login-ulang). Hanya Chrome uji lokal, `fresh_probe` dengan HOME terpisah dan proses yang dibuka penguji. Jendela awal kedua profil dibiarkan kosong. Jangan menyentuh jendela uji. Tidak perlu mengubah Chrome, Hermes, akun atau layanan harian.

```bash
fresh_probe core env -u HERMES_HOME python -B -m unittest tests.test_native_surface tests.test_password_offer
for c in restart-save restart-update; do
  fresh_probe core env -u HERMES_HOME OC_DISPOSABLE_TEST=yes python -Bu tests/save_surface_chrome.py "$lab/engine" --visible --choice "$c" || exit 1
done
```

Masing-masing operasi memerlukan satu tekanan dan satu POST pemicu kosong. Nilai `links` menghitung pemeriksaan kecocokan objek ketika beberapa jendela memuat popup, bukan jumlah tekanan. Nol berarti kasus tumpang tindih **belum** dibuktikan. Periksa dua sampel `manager_closed` per pengujian, proses baru di direktori yang sama, profil lain tanpa isian, profil asal dua isian dan login dengan akun yang diharapkan, tanpa permintaan baru. Tujuh dan sembilan sampel berkas, semuanya terbaca dan tanpa penanda. [Hasil](G4.md#tawaran-google-saat-jendela-bertumpuk-dan-setelah-restart).

### V27 · Akun OTP

Gunakan HOME dan profil baru tiap pengujian. Chrome terpasang, sertifikat sementara, server lokal dan identitas peluncur pengujian. Tidak memerlukan akun pribadi, pembaca SMS atau bot aktif.

```bash
for t in private_otp_chrome private_submitter_chrome private_cancel_chrome private_outcome_chrome private_site_first_chrome private_boundary_chrome private_chrome; do
  fresh_probe core env -u HERMES_HOME OC_DISPOSABLE_TEST=yes python -Bu "tests/$t.py" "$lab/engine" || exit 1
done
# Ulangi per pin H1–H4 di lingkungan yang bersangkutan.
fresh_probe main env OC_DISPOSABLE_TEST=yes python -Bu tests/main_otp.py "$lab/engine"
```

`private_otp_chrome`: 24/24, sepuluh isian, nol POST, pemindaian berkas setelah penutupan. `main_otp`: per pin satu akun cocok, [tiga perubahan tujuan](G4.md#akun-otp-dan-nama-kolom-saat-menunggu) sebelum isian dan satu hasil akhir salah akun. Periksa lima pencabutan, lima pratinjau tersembunyi dan nol penyimpanan. Pemeriksaan status saja tidak membuktikan bahwa kode diterima provider sungguhan. [Bukti](G4.md#memastikan-akun-sebelum-isian-otp).

### T40 · Pembandingan bf5d326

Dari checkout pengembangan dengan kode dan penguji pada `bf5d326`, gunakan [inventaris sumber](#t40--inventaris-calon-kode-tanpa-instalasi) dengan `ref=bf5d32674528367f616a49c0d6a6d35ab6c51534`. Gunakan dua arsip uji yang sudah diverifikasi terhadap Git dan slot mesin lab yang sudah ada. Jalankan dengan `fresh_probe` di atas. `main` menunjuk pin uji untuk tiap putaran, bukan instalasi harian.

```bash
# H3 dan H4, Git lokal dan HOME sementara; pengelola Hermes dapat menyinkronkan dependensi saat enable.
fresh_probe main env -u HERMES_HOME python -Bu tests/managed_lifecycle.py --target bf5d326
# core sekali per acuan, scheduled_main di H1–H4 per acuan
for old in "$lab/src/installed-f923cc99" "$lab/src/github-b445451"; do
  fresh_probe core env -u HERMES_HOME python -Bu scripts/check_migration.py "$old" .
  fresh_probe main python -Bu tests/scheduled_main.py "$old"
done
for t in standalone_lifecycle intent_chrome jobs_chrome step_admission_chrome; do
  fresh_probe core env -u HERMES_HOME python -Bu "tests/$t.py" "$lab/engine"
done
# Katalog H3 saja. Tidak memanggil model atau menjalankan perintah browser.
for ref in 6e5a9d1 bf5d326; do
  src=$(mktemp -d "$lab/run/source.XXXXXXXX")
  git archive "$ref" | tar -xf - -C "$src"
  for mode in native independent; do
    fresh_probe main python -Bu tests/catalog_inputs.py "$mode" --source "$src"
  done
done
```

Bandingkan hasil per mode dan kelompok alat, bukan hanya hash panduan. Penguji katalog harus memeriksa kesamaan tiga konteks kanal untuk masing-masing kelompok. [Bukti](G5.md#pemeriksaan-lintas-versi-bf5d326).

### V25 V26 V30 · Identitas akun

Hanya profil sementara, penanda acak, HTTPS loopback dan slot lab. Gunakan satu HOME baru per perintah seperti di atas. Tidak perlu bot atau model.

```bash
for t in private_form_account_chrome signup_chrome private_outcome_chrome private_otp_chrome private_site_first_chrome private_submitter_chrome private_boundary_chrome private_cancel_chrome private_storage_chrome private_manage_chrome; do
  fresh_probe core env -u HERMES_HOME OC_DISPOSABLE_TEST=yes python -Bu "tests/$t.py" "$lab/engine" || exit 1
done
```

Pada uji pertama, periksa 22/22 kasus, 0 POST. Pada login dan pendaftaran, lima kontrol positif per jenis. Satu akun salah sebelum pembukaan, empat perubahan penerima saat menunggu (termasuk [penambahan nama parameter](G4.md#akun-otp-dan-nama-kolom-saat-menunggu)) dan satu perubahan pada pemeriksaan profil terakhir per jenis: nol kolom terisi. Jangan menyimpulkan keberhasilan login dari status `used`. [Hasil](G4.md#identitas-akun-pada-login-dan-pendaftaran). Regresi [pemakaian ulang Google](#v25-dan-v42--login-ulang) memakai perintah `retention` saja, terpisah dari empat pin [audit kanal](#v29v30v35--pesan-keluar-dari-adapter-hermes).

### V29 V45 V47 · Formulir di panel

Di lab pengembangan macOS, `fresh_probe` dengan HOME dan direktori profil baru setiap kali. Chrome terpasang, situs dan Mini App lokal HTTPS, tanpa bot, model atau identitas nyata. Navigasi Telegram pada uji sentuh dicegat; jangan menonaktifkan pencegatan.

```bash
fresh_probe core env -u HERMES_HOME python -Bu tests/panel_form_chrome.py "$lab/engine"
fresh_probe core env -u HERMES_HOME python -B -c 'import sys,unittest;sys.path.insert(0,"tests");unittest.main(module=None)' test_viewport test_private_identity test_continuity
for t in mini_chrome panel_expiry_chrome channel_offline_chrome viewport_chrome; do
  fresh_probe core env -u HERMES_HOME python -Bu "tests/$t.py" "$lab/engine" || exit 1
done
fresh_probe core env -u HERMES_HOME python -Bu tests/reading_panel.py "$lab/engine" --links --reconnect --gestures --direct
# Pada tiap pin Hermes H1–H4:
fresh_probe main python -Bu tests/main_private_stop.py "$lab/engine"
fresh_probe main python -Bu tests/main_channels.py "$lab/engine" --interruptions --exports --webkit --telegram-adapter
```

Periksa satu navigasi tepat dan nol navigasi dari ketukan lama pada dua tugas. Pisahkan jejak izin sesi, ID publik pemberitahuan dan tanda tangan pembuka. Pada dispatcher periksa `linked_forms=2`, Jeda dan Stop, dua sesi lain utuh, nol operasi penyimpanan terlambat. Lulusnya perilaku tidak meluluskan V35. [Bukti](G5.md#regresi-formulir-di-panel).

### V47 · Stop saat langkah belum dijawab

Dari direktori pengembangan, gunakan `fresh_probe` dengan HOME baru untuk setiap perintah. Dua Chrome uji, hanya HTTPS loopback, tanpa bot. Kedua opsi interupsi menjalankan cabang uji tersendiri. Ulangi juga regresi normal tanpa interupsi.

```bash
for flag in --stop-before-step --stop-pending; do
  fresh_probe core env -u HERMES_HOME OC_DISPOSABLE_TEST=yes python -Bu tests/reading_panel.py "$lab/engine" --gestures "$flag" || exit 1
  fresh_probe core env -u HERMES_HOME OC_DISPOSABLE_TEST=yes python -Bu tests/reading_panel.py "$lab/engine" --links --reconnect --gestures --direct "$flag" || exit 1
done
fresh_probe core env -u HERMES_HOME OC_DISPOSABLE_TEST=yes python -Bu tests/reading_panel.py "$lab/engine" --links --reconnect --gestures --direct
```

Tiap putaran interupsi: dua permintaan langkah, dua respons terbaca, satu Stop, nol pengulangan, tugas lain aktif. Satu perubahan saat pemeriksaan ditahan, dua jika hanya balasan yang ditahan. [Hasil dan batas bukti](G4.md#stop-saat-menunggu-langkah-ambil-alih).

### T40 · Arsip 5e47a2b

Gunakan `lab` berisi peluncur `run`, empat pin host, dua arsip sumber lama, slot mesin `build/engine` dan direktori `runs` seperti pada pengujian ini. Semua sudah tersedia; jangan mengambil paket atau mengaktifkan layanan. Jalankan [inventaris sumber dan lisensi](#t40--inventaris-calon-kode-tanpa-instalasi) dengan pin berikut. Cocokkan daftar berkas dan isi tiap berkas biasa terhadap blob Git di tiap acuan sebelum menjalankan ekspor. Periksa bahwa tidak ada symlink, kekurangan atau tambahan, termasuk berkas tersembunyi. Untuk arsip tanpa Git gunakan git hash-object --no-filters dari checkout asal dengan jalur absolut tiap berkas dan bandingkan dengan git ls-tree -r.

```bash
set -eu
umask 077
ref=5e47a2b3b407fe643e77548d8be4fb5c725fc75d
src=$(mktemp -d "$lab/runs/oc-t40.XXXXXXXX")
git archive "$ref" | tar -xf - -C "$src"
for pair in "$ref:$src" "baseline/github-b445451:$lab/src/github-b445451" "baseline/installed-f923cc99:$lab/src/installed-f923cc99"; do
  pin=${pair%%:*}
  tree=${pair#*:}
  test "$(find "$tree" -type f | wc -l)" -eq "$(git ls-tree -r "$pin" | wc -l)"
  test -z "$(find "$tree" -type l -print -quit)"
  git ls-tree -r "$pin" | while read -r mode kind expected file; do
    test "$mode $kind" = '100644 blob'
    test "$(git hash-object --no-filters "$tree/$file")" = "$expected"
  done
done
cd "$src"
probe() {
  host=$1; shift
  "$lab/run" "$host" "$(basename "$src")-$host-$label" env OC_DISPOSABLE_TEST=yes "$@"
}
label=standalone
probe core env -u HERMES_HOME python -Bu tests/standalone_lifecycle.py "$lab/build/engine"
for base in installed-f923cc99 github-b445451; do
  label="migration-$base"
  probe core env -u HERMES_HOME python -Bu scripts/check_migration.py "$lab/src/$base" .
  label="schedule-$base"
  for host in main main-new main-frozen release; do
    probe "$host" python -Bu tests/scheduled_main.py "$lab/src/$base"
  done
done
for host in main main-new main-frozen release; do
  for label in main_panel_stop main_private_stop main_otp; do
    probe "$host" python -Bu "tests/$label.py" "$lab/build/engine"
  done
done
for mode in native independent; do
  label="catalog-$mode"
  probe main-frozen python -Bu tests/catalog_inputs.py "$mode" --source "$src"
done
```

[Hasil](G5.md#pengujian-dari-arsip-5e47a2b). Pemeriksaan katalog di atas hanya membandingkan masukan di host. Pengujian model memakai [prosedur Flagship](#flagship) terpisah.

### V38 · Pengukuran Flagship terputus

[Hasil 5e47a2b](G5.md#flagship-pada-5e47a2b). Untuk pemeriksaan luring gunakan catatan uji tereduksi yang ada di lab, bukan isi pesan pengguna. Simpan catatan asli dan catatan lanjutan terpisah. Pada `oc-t40-5e47a2b-prefix74` terdapat 30 baris native dan 44 baris mandiri lengkap. Periksa tanpa koneksi model:

```bash
"$lab/run" main-frozen oc-v38-check-prefix env OC_DISPOSABLE_TEST=yes python -B - "$lab/logs" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, 'tests')
from probe_turn_route import completed_prefix
path = Path(sys.argv[1]) / 'oc-t40-5e47a2b-prefix74-independent.log'
assert completed_prefix(path, 'independent', 'visible', False) == 44
PY
```

Opsi penguji `--resume-log` menerima awalan satu mode, satu revisi, satu pengukuran nonpasangan. Periksa asal catatan dan pin sebelum menggunakannya: catatan per kasus tidak membuktikan pin sumber. Validasi menuntut urutan dari awal dan memeriksa setiap baris dengan aturan `audited`. Baris progres Hermes bukan hasil. Keluaran hanya berisi kasus lanjutan. Tidak ada mekanisme retry otomatis. Putus sebelum hasil lengkap bukan bukti bahwa panggilan tidak terjadi. Jangan mengulang permintaan yang tidak pasti atau menjalankan model setelah kegagalan akses tanpa keputusan pemilik.

Uji H3: enam awalan tidak sah ditolak (kosong, mulai dari nomor kedua, duplikat, celah, potongan JSON dan seri berpasangan). Pada pengujian awal, catatan 43 kasus juga ditolak karena 30 baris progres katalog. Setelah memisahkan progres dari hasil, awalan 43 dan 44 lolos validasi struktur. Tiga tes `test_flagship_report` lulus. Laporan keseluruhan tetap menolak keduanya.

### V38 · Hasil setelah kasus 75

[Hasil](G5.md#hasil-90-kasus-flagship-pada-5e47a2b). Pemeriksaan **tanpa panggilan model**. Awalan `oc-t40-5e47a2b-prefix90` memakai native dari prefix74 dan catatan mandiri dari prefix74 diikuti keluaran tail75 apa adanya. Pastikan 30 + 43 + 1 + 16 hasil cocok dengan choice-native, choice-independent, tail dan tail75, tidak termasuk baris progres. Jangan gunakan rangkaian lengkap sebagai masukan `--resume-log`: penguji menolak keduanya dengan `expected a partial measurement`. Hal ini juga terjadi ketika pemeriksaan awal keliru mengharapkan awalan penuh diterima.

```bash
set -eu
out=$(mktemp -d "$lab/runs/oc-v38-audit.XXXXXXXX")
"$lab/run" core "${out##*/}" env -u HERMES_HOME python -B scripts/report_turn.py \
  "$lab/logs/oc-t40-5e47a2b-prefix90" "$out/selection.csv"
cmp "$out/selection.csv" docs/prd-1.3/SELECTION-5E47A2B.csv
```

Periksa 90 baris, 19 kolom, kelima kolom identitas dalam urutan yang sama dengan SELECTION-EDITOR.csv. Hitung metrik tiap seri terpisah. Panggilan pada upaya yang terputus tidak termasuk angka CSV.

### V47 · Sambung ulang dengan balasan tertunda

Dari root pengembangan, `lab` menunjuk lab dengan peluncur `run` dan slot mesin `build/engine`. Dua proses Chrome dengan profil baru, hanya HTTPS loopback, tanpa pengiriman bot. Gunakan label HOME baru untuk setiap perintah.

```bash
set -eu
for view in list preview; do
  set --
  if [ "$view" = preview ]; then set -- --links --reconnect --direct; fi
  label="oc-v47-recover-$$-$view"
  test ! -e "$lab/homes/$label"
  "$lab/run" core "$label" env -u HERMES_HOME OC_DISPOSABLE_TEST=yes \
    python -Bu tests/reading_panel.py "$lab/build/engine" --gestures --stop-reconnect "$@"
done
```

[Hasil](G4.md#stop-setelah-tersambung-kembali-saat-langkah-belum-selesai). Per putaran: dua respons langkah sengaja ditahan di penampil, dua putus-sambung, dua pembaruan revisi, satu Stop, nol pengulangan. Periksa juga [interupsi tanpa putus jaringan](#v47--stop-saat-langkah-belum-dijawab) dan [audit antar-kanal](#v29v30v35--pesan-keluar-dari-adapter-hermes), bukan hanya exit code.
