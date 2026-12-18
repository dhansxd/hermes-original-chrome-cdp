# PRD · Satu plugin browser dengan ekstensi per situs

**Keputusan produk** — Pengguna bisa meminta Hermes menambahkan kemampuan untuk satu situs, menggunakannya, lalu mencabutnya tanpa mengganti plugin browser. Plugin tetap berfungsi saat tidak ada ekstensi terpasang.

**18 Desember 2026 · [Kesiapan pemakaian harian](#kesiapan-pemakaian-harian).** Kandidat `5009bd5` lulus [verifikasi akhir dengan Codex langsung](../plans/2026-12-17-browser-first.md#verifikasi-akhir-dengan-codex-langsung) pada Hermes 1.0.6 di macOS. Dalam empat sesi dengan paket aktif, Hermes memakai kontrol katalog. Dalam empat sesi dengan paket nonaktif, Hermes memakai DOM. Setiap sesi menghasilkan satu klik tepat. [Profil harian](../plans/2026-12-17-browser-first.md#pemasangan-harian-dan-pemulihan) beralih dari `5009bd5` ke `3012509`, lalu ke [`0e6c576` dengan B5 dan Threads 7.5](../plans/2026-12-17-browser-first.md#pemasangan-b5-dan-threads-75).

**Pengukuran sebelumnya pada `5009bd5`.** [Perbandingan dua deskripsi skill melalui Gateway](../plans/2026-12-17-browser-first.md#penggunaan-ulang-dan-biaya-per-permintaan) mencatat pemakaian ulang pada delapan sesi dengan paket aktif. Deskripsi asli dipertahankan. Sampel kedua pengujian belum cukup untuk menyimpulkan penghematan waktu atau token yang konsisten.

**Hasil sebelumnya 18 Desember 2026 · `81223f5`.** [A1 lulus](../plans/2026-12-17-browser-first.md#hasil-a1) dengan satu perbedaan yang disengaja pada daftar tool. [A2 lulus di macOS](../plans/2026-12-17-browser-first.md#isolasi-dua-profil-chrome-asli) dengan dua profil Chrome asli pada kedua revisi. Penyebab tiga jeda lama sebelum pemanggilan tool belum diketahui. [A3 lulus untuk cakupan aktif di macOS](../plans/2026-12-17-browser-first.md#hasil-a3). Login lokal dengan TOTP dan isolasi dialog passkey lulus. [Login bertahap setelah timeout](../plans/2026-12-17-browser-first.md#login-bertahap-setelah-timeout-navigasi) lulus di portal lokal dengan skill `e91371d`. Kandidat berhasil masuk ke [Firecrawl di profil utama](../plans/2026-12-17-browser-first.md#akun-nyata-dan-pilihan-akun) dan [Exa di profil tambahan](../plans/2026-12-17-browser-first.md#login-google-di-profil-chrome-tambahan). [Autentikasi ulang dengan passkey dan verifikasi macOS](../plans/2026-12-17-browser-first.md#passkey-dalam-satu-giliran-hermes) lulus dalam satu giliran model. [Login setelah timeout di situs nyata](../plans/2026-12-17-browser-first.md#login-di-situs-nyata-setelah-timeout-navigasi) lulus pada Exa dan Firecrawl dengan tenggat awal yang dipersingkat. [A4](../plans/2026-12-17-browser-first.md#hasil-a4) membuktikan pembaruan dan pemulihan Hermes setelah pelepasan. Fase A lulus untuk cakupan aktif di macOS. [B1 lulus](../plans/2026-12-17-browser-first.md#hasil-b1) pada versi plugin yang sama. [B2–B4](../plans/2026-12-17-browser-first.md#hasil-b2) lulus untuk skenario yang diperiksa. Pilihan agent untuk memuat katalog masih bervariasi. [C1–C2 dan T1–T3](../plans/2026-12-17-browser-first.md#hasil-c2) lulus untuk cakupan pengujian. Tiga [pembacaan asli 7.2](../plans/2026-12-17-browser-first.md#pembacaan-asli) lengkap. Permintaan berisi dan draf 7.2 diuji dengan data sintetis. [Pengujian Threads 7.1](../plans/2026-12-17-threads-live-drafts.md#peluncur-bawaan-dan-akses-model-langsung) membuktikan dua draf lokal serta mencatat pembacaan parsial dan ketidakcocokan akun. Bukti itu hanya berlaku untuk skenario yang dijalankan.

**Riwayat 16 Desember 2026.** Format 1 sudah bisa dipakai untuk pencocokan kontrol. F2 membuktikan pemantauan daftar format 1 dengan riwayat per pekerjaan tanpa model pada halaman lokal. F3 mengelola versi format 2, termasuk modul Python opsional. F4 membuktikan pemakaian kontrol bernama di dua situs lokal. F5 menjalankan fungsi dari paket tepercaya lewat Hermes tanpa panggilan model. F6 menambahkan ringkasan untuk entri baru memakai model pilihan Hermes. F7 memisahkan empat aksi sosial ke ekstensi uji yang bisa dilepas. Instalasi default belum memakai eksperimen ini.

**Mulai di sini** — [Checklist aktif](#7-urutan-implementasi-dan-syarat-lulus) · [Audit dan pelaksanaan per tugas](../plans/2026-12-17-browser-first.md) · [Bukti F1–F7](../plans/2026-12-16-site-extension-host.md) · [Riwayat 0–6](#riwayat-eksperimen-0-6)

**Cabang** — `codex/chrome-site-extensions`, dimulai dari `codex/chrome-login-verification` versi 0.22.0 di `6b9b106`.

**Bukti** — [Audit ulang setelah tahap 6](../../SITE-PACKAGES-REVIEW.md) · [Audit awal](../../SITE-EXTENSIONS-AUDIT.md) · [Kontrak provider](../../../PLAN.md)

**Panduan baca** — [Keputusan](#1-keputusan-produk) · [Arsitektur](#2-pembagian-tanggung-jawab) · [Paket](#3-bagaimana-situs-baru-masuk) · [Eksekusi](#4-jalur-eksekusi-yang-perlu-dibuktikan) · [Pencegahan duplikasi](#5-mencegah-salah-tujuan-dan-pengiriman-ganda) · [Kendali](#6-batas-kepercayaan-dan-kendali-pengguna) · [Tahapan](#7-urutan-implementasi-dan-syarat-lulus)

## 1. Keputusan produk

**Tujuan akhir** — Hermes dapat menambahkan, mengubah, memakai dan menghapus katalog serta otomasi setiap situs secara bertahap. Selama operasi yang dibutuhkan sudah tersedia, perubahan itu cukup dilakukan pada paket situs tanpa mengubah versi plugin. Threads mengikuti aturan yang sama meskipun contoh katalognya disertakan di repo.

**Cakupan ekstensi.** Dalam satu profil Hermes, satu pemasangan berlaku global untuk semua profil Chrome pada alamat situs dan rute yang cocok. Katalog dan kode otomasi tersedia bersama. Setiap tugas atau pekerjaan terjadwal memilih profil Chrome dan memeriksa akun yang dituju. Jangan mengunci paket ke profil pengujian atau memasukkan identitas akun ke dalamnya. Profil Hermes yang berbeda tetap memiliki penyimpanan terpisah.

**Aktivasi otomasi per profil Chrome.** Pengguna memilih satu, beberapa atau semua profil untuk setiap pekerjaan mandiri. Pilihan kosong menjeda pekerjaan itu di seluruh profil pada perangkat tersebut. “Semua” memakai daftar profil saat perintah diberikan. Profil baru ikut ketika pengguna memperluas pilihan. Pemasangan dan pembaruan paket tidak memperluasnya. Kontrol dan langkah manual tetap tersedia di profil lain.

- Hermes membaca ID direktori dari `chrome_profiles` pada perangkat terpilih. Identitas akun situs ditentukan per profil dari UI situs. Jangan menyalin akun pertama ke profil lain. Situs publik boleh berjalan tanpa akun.
- Simpan pilihan di luar versi paket. Untuk paket, fungsi, URL awal, perangkat dan parameter yang sama, pertahankan peluncur dan riwayat tiap pasangan profil dan akun. Saat akun diganti, hentikan peluncur lama. Jeda berlaku juga bila jadwal lama masih memanggil peluncur. Pemulihan versi tidak membatalkan jeda.
- Hermes mengelola jadwal tiap peluncur. Menambahkan profil ke pemantauan tidak mengaktifkan draf, penerimaan atau pengiriman. Menghentikan otomasi di satu profil tidak menonaktifkan paket. Periksa akun kembali saat berjalan. Pertahankan bukti efek bersama untuk akun yang sama di dua profil.

**Batas plugin.** Nama situs, pilihan alur, kondisi halaman dan bukti hasil khusus situs harus ikut bisa dilepas bersama paket. Plugin dapat memeriksa kondisi umum seperti kecocokan sasaran dan riwayat kejadian. Jangan menetapkan daftar jenis pekerjaan sosial di kode bersama atau mendaftarkan tool permanen untuk alur tertentu.

**Hermes menyusun dan menyimpan katalog situs.** Pengguna cukup menyebutkan situs dan tujuannya. Hermes memeriksa paket yang tersedia, menilai sumber komunitas yang relevan dan mencocokkan hasil dengan DOM asli. Bila situs berubah, perbaiki paket itu dan uji pada versi plugin yang sama. Buka kembali pekerjaan plugin hanya jika kegagalan terbukti ada pada perilaku browser atau antarmuka bersama.

### Tiga cara memakai satu ekstensi

Satu plugin browser memuat ekstensi per situs. Setiap ekstensi dapat ditambahkan, diaktifkan, dinonaktifkan, diperbarui dan dihapus secara terpisah. Cara menjalankan pekerjaan ditentukan per tindakan. Satu ekstensi boleh menyediakan satu, dua atau ketiga cara berikut sekaligus.

| Cara | Yang terjadi | Contoh pada ekstensi riset yang sama |
|---|---|---|
| Langsung oleh Hermes | Agent memilih kontrol siap pakai lewat namanya. Pengguna cukup menyampaikan tujuan. | “Buka daftar hasil terbaru.” Hermes memakai kontrol `terbaru`. |
| Otomasi kode | Kode ekstensi menjalankan tugas dari pemicu sampai verifikasi dengan nol panggilan model. | Saat jadwal tiba, buka `terbaru` dan hitung entri baru berdasarkan ID. |
| Otomasi dengan LLM | Kode mengatur pekerjaan dan hanya memanggil model pada langkah yang memerlukannya. | Buka `terbaru`, ambil entri yang belum ditangani dan minta ringkasan jika ada. |

Kontrol yang sama bisa dipakai oleh agent dan kedua jenis otomasi. Mengaktifkan chatbot tidak membuat pekerjaan lain memerlukan LLM. Menonaktifkan balasan otomatis tetap menyisakan akses langsung ke kotak masuk. Otomasi yang sudah aktif berjalan tanpa menunggu perintah chat baru atau giliran agent utama.

Sumber model mengikuti kebutuhan pekerjaan dan konfigurasi pengguna. Contohnya model Hermes, model lokal di Mac Mini atau layanan API. Kredensial dan pengaturan koneksi tetap di luar katalog. F6 menguji jalur Hermes dengan server tiruan lokal. Ketersediaan tiap model dan layanan produksi perlu diuji tersendiri.

Contoh kebutuhan pengguna mencakup riset, publikasi lintas media sosial, pembuatan video di Google Flow, penggunaan Mini Web dan ChatGPT Web serta pengelolaan akun dan kunci API di dasbor 9Router. Setiap situs memiliki kontrol dan bukti hasil sendiri. Contoh ini belum menyatakan dukungan atau memberikan instruksi untuk menjalankan pekerjaan tersebut. Nilai kunci API tidak masuk katalog.

**Uji penentu.** Pasang ekstensi riset pada profil kosong, lalu tambahkan ekstensi formulir di situs lain. Gunakan kontrol yang sama untuk tiga cara di atas. Matikan ringkasan, perbarui pemetaan dan hapus ekstensi riset. Ekstensi formulir dan penjelajahan biasa harus tetap berfungsi pada versi plugin yang sama. [Threads](#contoh-media-sosial) mengikuti kontrak ini seperti situs lain.

### Penyusunan dan pemakaian katalog

Hanya agent yang menyusun atau memperbaiki pemetaan. Plugin tidak merekam klik untuk belajar, meninjau riwayat interaksi di latar belakang, atau membuat usulan dan perubahan katalog sendiri. Kunjungan biasa tidak mengubah isi katalog.

Penyusunan katalog dan eksekusi adalah dua kegiatan terpisah. Hermes menulis pemetaan saat diminta. Setelah suatu otomasi diaktifkan, kode ekstensi menggunakan pemetaan itu tanpa menunggu percakapan baru. Kunjungan ke situs dan pemasangan paket tidak memulai job.

Tidak ada daftar semua website di kode. Website tanpa paket tetap dilayani oleh kemampuan umum Hermes. Setelah fondasi tersedia, situs yang memakai operasi umum cukup menambahkan paket. Operasi yang benar-benar baru mungkin tetap membutuhkan pembaruan plugin. Dukungan untuk semua alamat tidak menjamin keberhasilan setiap otomasi.

## 2. Pembagian tanggung jawab

```mermaid
flowchart TD
    U[Permintaan pengguna] --> H[Hermes memilih kontrol]
    J[Jadwal Hermes] --> R[Pelaksana kode tanpa agent utama]
    R --> B[Periksa pekerjaan dan versi ekstensi aktif]
    B --> E[Kode ekstensi per situs]
    E -->|Hanya langkah yang membutuhkan model| M[Model pilihan]
    M -->|Data hasil| E
    H --> K[Katalog dan operasi browser bersama]
    E --> K
    K --> D[Dispatcher Hermes dan sesi milik tugas]
    D --> N[browser_exec native]
    N --> C[Chrome asli]
    C --> V[Periksa hasil dan catat status bila perlu]
```

| Bagian | Tanggung jawab |
|---|---|
| Hermes | Menyusun, menyimpan dan menguji katalog sesuai permintaan. Mengelola job, model, interupsi, tool dan percakapan. Gunakan [cron bawaan](https://hermesagent.com/docs/user-guide/features/cron) untuk jadwal sekali atau berulang. |
| Provider 0.22.0 | Tetap mengelola satu perangkat terpilih, profil, sesi asli, izin koneksi, prompt native, kepemilikan dan pembersihan. Pertahankan semua jalur login dan formulir yang sudah ada. |
| Dukungan ekstensi di plugin eksperimen | Mengelola ekstensi aktif, menemukan kontrol dan pekerjaan yang tersedia serta menyediakan cara pemanggilan yang sama untuk semua situs. |
| Ekstensi situs | Menyediakan kontrol bernama dan, bila diperlukan, kode yang mengatur pekerjaan, pemanggilan model dan pemeriksaan hasil khusus situs. |
| `browser_exec` native | Menjalankan seluruh navigasi, pembacaan DOM, input, klik, unggahan dan pemeriksaan hasil pada tab milik tugas. |

Tidak perlu menambahkan Chrome kedua, menyalin cookie, mengganti Browser Harness, mengubah core Hermes atau menjalankan service worker baru. [Tiga cabang lama](../../SITE-PACKAGES-REVIEW.md#perbandingan-dengan-tiga-cabang-lama) hanya menjadi referensi. [Audit awal](../../SITE-EXTENSIONS-AUDIT.md) menjelaskan alasan menghindari pemanggilan tool bersarang dan penggunaan folder domain Browser Harness sebagai kunci situs.

**Pilihan arsitektur.** Katalog data paling sederhana untuk kontrol langsung. Katalog saja tidak dapat memutuskan urutan kerja yang berubah mengikuti keadaan situs. Memasukkan program setiap situs ke provider akan mengulangi ketergantungan cabang lama. Karena itu, pilih paket lokal berisi data dengan kode opsional. Provider dapat membaca daftar kemampuan tanpa mengimpor kode situs. Hanya pekerjaan yang dipilih yang memuat kode tersebut.

**Arah ketergantungan.** Plugin browser boleh memanggil fungsi Hermes. Ekstensi situs boleh memanggil fungsi plugin browser, fungsi Hermes secara langsung atau keduanya. Pemakaian fungsi internal diperbolehkan tanpa mengubah kode induk atau mengganti tool native. Utamakan [antarmuka resmi Hermes](https://hermesagent.com/docs/developer-guide/plugins) bila sesuai. Periksa kembali fungsi internal saat versi induk berubah karena jaminan kompatibilitas Hermes hanya mencakup antarmuka yang didokumentasikan.

**Sesudah pelepasan.** Hermes harus tetap berfungsi tanpa plugin browser ini. Plugin browser harus tetap berfungsi tanpa satu pun paket situs. Setelah prosedur pelepasan selesai, tidak ada kontrol, pemanggilan ulang atau jadwal aktif yang masih mengandalkan komponen yang dilepas. Periksa juga jalur langsung dari paket ke Hermes. Pertahankan data pengguna dan pekerjaan lain sesuai cakupan penghapusan.

Selector, keputusan alur dan bukti hasil khusus situs tetap berada di paket yang bisa dilepas. Contoh paket boleh berada di repo plugin. Salinan aktif dan versinya berada di profil Hermes.

**Ukuran keberhasilan.** Pasang, perbaiki, perbarui, nonaktifkan, aktifkan kembali, pulihkan versi dan hapus satu paket pada versi plugin yang sama. Tidak perlu mengubah skill per situs atau mengedit paket lain. Selama dan setelah tiap operasi, browser biasa dan paket lain harus tetap berfungsi. Bila satu paket gagal, kesalahan harus terbatas pada pekerjaan yang terkait dengannya.

**Contoh saat ini.** [Paket Threads](../../examples/threads/automation.py#L173-L203) memakai fungsi internal untuk pertukaran data dan penyimpanan. Penggunaan itu diperbolehkan. [F7](../plans/2026-12-16-site-extension-host.md#hasil-uji-f7) sudah menunjukkan pelepasan paket sosial uji. [B2](../plans/2026-12-17-browser-first.md#b2-kegagalan-satu-paket) memeriksa apakah gangguan satu paket berdampak pada browser atau paket lain. Perubahan fungsi yang dipakai ekstensi saat plugin diperbarui merupakan risiko kompatibilitas tersendiri.

## 3. Bagaimana situs baru masuk

### Kondisi saat ini dan tujuan pengembangan

[Format 1](../../../site_packages.py) mendukung satu pola pencarian akun, item dan kontrol di dalam item. Pola itu dapat cocok dengan banyak item. Format 2 mendukung beberapa nama kontrol pada satu halaman, baik tombol mandiri maupun tombol di baris tertentu. Pekerjaan kode ditentukan oleh ekstensi dan dipicu lewat job Hermes tersendiri. [Ekstensi sosial uji](../../../tests/fixtures/sites/sosial/automation.py) menyediakan empat tindakan untuk simulasi lokal. [Contoh siklus paket](../../TUTORIAL.md#try-a-complete-package-lifecycle) menunjukkan pemasangan sampai penghapusan.

`disable_site` menonaktifkan pemilihan paket sambil menyimpan versinya. `remove_site` mencabut akses tugas dan peluncur lama sebelum menghapus satu paket. Jeda atau hapus jadwal masing-masing di Hermes.

[Uji sesudah tahap 6](../../SITE-PACKAGES-REVIEW.md) menemukan riwayat tindakan bisa tertukar ketika satu ID paket berpindah situs dan tindakan bisa terulang ketika ID paket diganti. F1 memperbaiki kedua kasus itu pada simulasi lokal. F7 memindahkan aturan UI, pemilihan tindakan, instruksi draf dan bukti hasil ke paket uji. Registrasi `site_draft` sudah dilepas. Katalog format 1 tetap dapat dibaca terpisah dari paket kode.

**Uji awal sebelum F2.** Pada `1d97dbe` dengan Hermes 1.0.2 dan Chrome 159 di macOS 27.2.1, skrip `no_agent` berhasil membaca kontrol lokal lewat `browser_exec` tanpa panggilan model. Percobaan ini memakai interpreter Python Hermes yang dipilih eksplisit dan pembantu tugas dari tes repo. Pencocokan menghasilkan `matched`, tetapi proses skrip tidak menerima identitas eksekusi cron sehingga pengamatan menghasilkan `missing_state`. Jalur agent simulasi pada halaman yang sama menghasilkan `matched` dan `baseline`. Pembersihan jendela lulus pada keduanya. [Audit dispatch](../../SITE-EXTENSIONS-AUDIT.md) mencatat perbedaan pemanggilan hook.

Untuk katalog lama, agent mengikuti [format 1 di tutorial](../../TUTORIAL.md#manage-experimental-site-catalogs). Lihat [contoh navigasi Threads](../../examples/threads-navigation.json). Simpan selector dan nama atribut untuk mengenali akun serta sasaran. Nilai formulir, isi pesan dan identitas pribadi tidak masuk ke katalog.

### Rancangan paket situs

**Format 2 di F3.** [Pasang direktori](../../TUTORIAL.md#manage-format-2-extensions) berisi manifest dan modul Python lokal opsional. Plugin menyimpan versi di profil Hermes. `list_sites()` menampilkan versi dan status aktif. `site_manifests(origin)` membaca manifest sesuai origin dan versi tugas setelah memeriksa integritas. Pembaca format 1 tetap terpisah. Pemasangan, pemulihan dan pembacaan tidak menjalankan kode ekstensi.

```text
sites/
  riset/
    1/
      manifest.json
      automation.py
  formulir/
    1/
      manifest.json
      automation.py
```

[Kontrol bernama di F4](../../TUTORIAL.md#use-named-controls) mendukung `account` dan `target` opsional pada tiap kontrol. Masing-masing menyimpan `selector` dan `attribute`. ID berasal dari tugas. Daftar nama mengikuti origin dan rute. Resolusi memeriksa DOM saat itu. Beberapa selector yang menunjuk elemen sama dihitung sekali. Hermes memakai titik klik sementara atau selector unik dalam panggilan native yang sama, lalu memeriksa hasil. Tidak ada perekaman klik.

Contoh manifest untuk halaman riset sintetis tanpa akun. Nama tindakan berasal dari ekstensi.

```json
{
  "format": 2,
  "id": "riset",
  "version": "2",
  "origins": ["https://riset.example"],
  "controls": {
    "terbaru": {
      "selectors": ["[data-view='latest']", "a[aria-label='Terbaru']"]
    },
    "cari": {
      "selectors": ["input[type='search']"]
    }
  },
  "automations": ["hitung_baru", "ringkas_baru"]
}
```

- Gunakan `paths` bila halaman perlu dibatasi. Konteks akun atau objek hanya diperlukan bila target membutuhkannya. Untuk formulir dengan beberapa baris, cari dalam baris yang ID-nya sesuai. Situs publik tidak perlu akun fiktif.
- Katalog menyimpan cara menemukan kontrol. Pemanggil memilih operasi native yang sesuai, misalnya membaca, mengeklik atau mengisi. Beberapa selector bisa menunjuk ke satu elemen. Jika hasilnya dua elemen berbeda, kembalikan status ambigu.
- `automations` boleh dihilangkan. Bila ada, setiap nama merujuk pada fungsi di `automation.py`. Modul boleh memiliki fungsi pembantu sendiri. Pemanggil hanya dapat memilih nama yang ditawarkan. Satu pekerjaan bisa bersifat kondisional dan memakai model hanya pada cabang tertentu.
- Pengaturan akun, status aktif per pekerjaan, sumber model, jadwal dan hasil eksekusi berada di luar direktori versi. Memperbarui paket tidak mengaktifkan kembali pekerjaan yang dimatikan. Jika satu fungsi hilang, hentikan pemanggilannya dan pertahankan pekerjaan lain.

**Contoh eksekusi.** Misalkan ada satu entri baru dengan ID `A17`. Kedua pekerjaan membuka daftar lewat kontrol `terbaru`. Kode dalam ekstensi riset memahami cara membaca ID dan judul dari setiap baris. Pekerjaan `hitung_baru` mencatat satu entri. Pekerjaan `ringkas_baru` masih bisa melihat `A17` dan baru menandainya selesai setelah menerima hasil model. Pada siklus berikutnya, keduanya melewati `A17`. Jika dua pekerjaan bisa menghasilkan efek eksternal yang sama, keduanya berbagi bukti efek untuk mencegah duplikasi.

### Cara Hermes membuat dan merawat ekstensi

1. Identifikasi kebutuhan situs. Cari paket aktif yang sudah memuat kontrol atau pekerjaan tersebut. Gunakan kembali bila sesuai.
2. Bila diminta membuat atau memperbarui, [putuskan cara adaptasi per tugas](#adaptasi-dari-repositori-lain). Periksa DOM dan uji kontrol pada tab milik tugas. Tulis manifest dan hanya kode otomasi yang diperlukan. Uji sasaran, keadaan akhir dan kasus ambigu.
3. Pasang versi tersebut di profil aktif. Mulai tugas baru dengan permintaan biasa. Periksa bahwa Hermes menemukan dan menggunakan kontrol tanpa disebutkan nama file atau fungsi pembaca.
4. Jika pengguna meminta penjadwalan, ikat job Hermes hanya ke pekerjaan yang dipilih. Pengguna tetap dapat menggunakan kontrol secara langsung.

| Operasi | Hasil yang diharapkan |
|---|---|
| Pasang atau perbarui | Terbitkan satu versi lengkap secara atomik setelah pemeriksaan. Jika gagal, pertahankan versi sebelumnya. Tugas berjalan tidak mencampur berkas dua versi. |
| Jeda satu otomasi | Jeda job Hermes untuk pekerjaan itu. Pekerjaan lain dan kontrol yang dipakai bersama tetap tersedia. |
| Nonaktifkan atau aktifkan | Simpan versi di disk. Selama nonaktif, sembunyikan kemampuan dan hentikan pekerjaan terkait sebelum efek berikutnya. Mengaktifkan kembali ekstensi menghormati pilihan per pekerjaan. |
| Pulihkan | Pilih versi yang tersimpan. Pertahankan riwayat dan status pekerjaan yang masih cocok. |
| Hapus satu pekerjaan | Hapus definisinya lewat pembaruan paket dan hentikan job terkait. Kontrol bersama tetap bisa digunakan. |
| Hapus ekstensi | Cabut instalasi, versi dan ikatan paket melalui `remove_site`. Hermes mengelola penghentian dan penghapusan jadwal terkait secara terpisah. Peluncur lama harus tetap tidak aktif meski ID paket dipakai lagi. Pertahankan bukti pemrosesan yang masih diperlukan. |

**Penemuan.** Buat indeks lokal berdasarkan origin lengkap hasil parsing URL, yaitu skema, host dan port efektif. Cari hanya paket terpasang yang relevan, lalu cocokkan rute dan keadaan halaman. Deklarasikan alias domain secara eksplisit. Periksa ulang setelah redirect, pergantian tab, perubahan rute aplikasi satu halaman, dan sebelum efek eksternal. Jika dua paket mengklaim tindakan yang sama, gunakan pilihan yang sudah terikat pada tugas. Tanpa pilihan yang jelas, kembalikan konflik dan jangan menebak.

### Adaptasi dari repositori lain

**Keputusan per tugas.** Saat ada kebutuhan situs, nilai sumber komunitas pada saat merancang tugas itu. Jika sesuai, jadwalkan adaptasi bagian yang berguna dan buktikan hasilnya di paket lokal. Bila solusi yang ada sudah memenuhi tujuan, pertahankan dan uji ulang. Bila tidak ada sumber yang cocok, jelaskan perbedaan DOM, perilaku, lisensi atau ketergantungan yang membuat Hermes perlu menyusun bagian itu dari pengamatan langsung.

Catat di rencana tugas yang sama dan perbarui setelah pengerjaan.

1. Tujuan pengguna, situs, kontrol atau tindakan dan hasil yang dapat diperiksa.
2. Sumber, revisi, berkas, fungsi, lisensi serta perilaku yang sudah diukur oleh pengembang. Bedakan dari pengamatan di Chrome kita.
3. Keputusan untuk tiap bagian. Pilih adaptasi kode, adaptasi pola, pertahankan implementasi yang ada, tulis dari DOM atau tinggalkan dengan alasan. Sebutkan bagian yang dipertahankan, yang diubah dan lokasi tujuan.
4. Skenario pembanding, target keberhasilan dan kasus yang harus ditolak. Jalankan pada versi plugin tetap, lalu buktikan paket lain tetap berfungsi setelah paket ini dilepas.
5. Tautkan perubahan paket, versi sebelum dan sesudah serta bukti uji. Gunakan istilah *adaptasi kode* hanya jika bagian sumber dapat ditelusuri sampai perubahan nyata beserta atribusi yang diperlukan. Catatan riset atau kesamaan perilaku saja belum membuktikannya.

Hermes menyesuaikan bagian yang dipilih ke format lokal dan `browser_exec` native. Tidak ada pemasangan otomatis repo asing, konverter universal atau pemuatan runtime pihak ketiga saat membuka situs.

Misalnya, Hermes dapat mengambil beberapa selector alternatif untuk tombol yang sama, menyimpannya dalam satu kontrol bernama dan menguji apakah semuanya menunjuk ke sasaran yang tepat. Saat situs berubah, Hermes memperbarui ekstensi itu saja.

| Sumber | Keputusan untuk fondasi |
|---|---|
| Hermes dan Browser Harness yang sudah terpasang | Gunakan dispatcher, `browser_exec`, Chrome terpilih, [cron Hermes](https://hermesagent.com/docs/user-guide/features/cron) dan [akses model Hermes](https://hermesagent.com/docs/developer-guide/plugin-llm-access) bila diminta. Buktikan integrasi pada versi lokal. |
| [OpenCLI](https://github.com/jackwener/OpenCLI/blob/main/docs/guide/plugins.md) | Referensi pengelolaan paket independen. Jangan tambahkan runtime OpenCLI atau pemasang paket GitHub universal. |
| [Browser Harness](https://github.com/browser-use/browser-harness/blob/main/CONTRIBUTING.md) dan [Playwright](https://playwright.dev/docs/locators) | Pelajari pemetaan alur per situs dan pencarian ulang elemen sebelum tindakan. Pertahankan satu jalur browser native. |
| [FluidExtension untuk Threads](../plans/2026-12-17-browser-first.md#t-threads) | Versi 7.2 mengadaptasi pembacaan ID dan penanganan tautan permintaan di modul Threads. [Keputusan T1–T3](../plans/2026-12-17-browser-first.md#hasil-c1) memisahkan kode yang diadaptasi dari pola dan fungsi lama yang dipertahankan. |

## 4. Jalur eksekusi yang perlu dibuktikan

### Interaksi biasa

1. Hermes memilih profil melalui mekanisme yang ada. Setelah membuka situs, baca origin dan konteks dari tab yang benar. Cari paket **sebelum** meminta model memetakan seluruh halaman lagi. Periksa otomasi di manifest yang sesuai dengan rute meski daftar tombol kosong. Dahulukan otomasi yang memenuhi permintaan, lalu kontrol bernama, lalu DOM langsung. Ulangi pencarian di tujuan setelah pengalihan. Jika ada hasil sebagian, periksa keadaan di tab yang sama dan lanjutkan hanya bagian yang belum selesai.
2. Uji satu pembaca paket generik yang dipanggil secara eksplisit dari Python native `browser_exec` menggunakan helper Browser Harness yang disediakan saat itu. Panduan pemakaian masuk ke [skill Chrome yang sudah ada](../../../skills/chrome-profiles/SKILL.md). Jangan mengubah argumen kode lewat hook. Jangan memasang helper otomatis di workspace global.
3. Sebutkan katalog pada deskripsi skill Chrome yang ada. Buktikan agent menemukan pembaca dan paket yang sesuai dari permintaan biasa di sesi baru tanpa nama helper atau petunjuk lokasi. Catat penggunaan sebelum pencarian DOM umum. Bedakan ini dari uji yang memanggil pembaca lewat kode yang telah disiapkan.
4. Cari ulang elemen di DOM terkini, di dalam percakapan, komentar atau formulir yang tepat. Gunakan peran, label lokal dan atribut stabil. Periksa apakah elemen terlihat, aktif, tidak tertutup dan unik dalam konteksnya. Jangan menyimpan ID node sementara, koordinat layar atau urutan baris sebagai identitas permanen.
5. Jika diminta memperbaiki pemetaan, Hermes memeriksa DOM terkini, menyimpan versi baru dengan ID paket yang sama dan menguji hasilnya di tugas baru. Dalam otomasi, lanjutkan pembacaan yang aman. Jangan berpindah ke klik tebakan untuk mengirim, menerima atau memublikasikan. Setelah tindakan, cocokkan keadaan aktual dengan hasil yang diharapkan.

### Otomasi saat pengguna tidak sedang mengobrol

Jadwalkan lewat Hermes hanya bila diminta. Untuk alur seperti riset, periksa hasil pencarian dan halaman sumber yang dipilih. Untuk alur yang mengubah situs, tentukan sasaran dan bukti perubahan yang sesuai dengan pekerjaan itu.

**Hasil F2.** [Pelaksana pemantauan](../../../site_runner.py) memakai riwayat tersendiri untuk setiap ikatan. Uji setelah restart menemukan satu entri baru dan nol pengulangan tanpa panggilan model. [Skrip terpisah](../../../scripts/site_monitor_host.py) bergantung pada API internal Hermes 1.0.2. Ulangi [uji F2](../plans/2026-12-16-site-extension-host.md#f2-pembacaan-terjadwal-tanpa-agent) setelah perubahan Hermes. Pembatalan paksa dapat menunda pembersihan tab sampai pemantauan berikutnya. Waktu jadwal asli belum tersedia bagi skrip.

**Jalur kode F5.** [Pelaksana](../../../site_runner.py) membuat satu peluncur lewat `bind_automation` untuk fungsi yang tercantum di manifest. Saat Hermes memicunya dengan `no_agent`, pelaksana memeriksa ikatan dan versi, membuka tugas lewat dispatcher native, lalu menjalankan modul yang sudah diperiksa di proses pekerjaan. Hanya paket lokal tepercaya yang sesuai untuk jalur ini. [Contoh riset](../../../tests/fixtures/sites/riset/automation.py) memakai kontrol F4 dan mencatat ID entri per ikatan. [Contoh formulir](../../../tests/fixtures/sites/formulir/automation.py) memeriksa akun, baris dan kejadian sebelum klik. Proses lain dalam profil Hermes yang sama berbagi bukti efek di `automations.sqlite3`.

Pembaruan menghentikan pemanggilan berikutnya dari proses yang masih memakai versi lama. Pemicu baru memilih versi aktif. Nama fungsi yang dihapus kehilangan ikatan lamanya, termasuk jika pengguna memulihkan versi yang memuat fungsi itu. Pengelolaan paket tidak menghapus jadwal di Hermes. [Hasil F5](../plans/2026-12-16-site-extension-host.md#hasil-uji-f5) mencatat batas interupsi dan pengujian.

**Pemicu dan identitas.** Pisahkan identitas pekerjaan yang tersimpan, satu percobaan eksekusi dan kejadian yang ingin ditangani. Untuk pemantauan, ID entri dari situs dapat mengenali kejadian yang sama pada beberapa pemeriksaan. Untuk satu publikasi per jadwal, sumber waktu yang dimaksud harus terbukti. Jangan menebaknya dari waktu mulai skrip, jadwal berikutnya atau baris eksekusi terbaru. Jika tidak tersedia, biarkan tindakan yang bergantung padanya tertahan. Katalog dan pemeriksaan baca tetap dapat dikembangkan.

**Model opsional F6.** [Ekstensi riset](../../../tests/fixtures/sites/riset/automation.py) memakai `terbaru` untuk menghitung dan meringkas. Dua pekerjaan memakai peluncur dan jadwal Hermes terpisah. `context.process_new(ids, process)` memilih ID baru per ikatan, menjalankan fungsi untuk kelompok itu dan baru mencatat kemajuan setelah ada hasil. Daftar kosong dan pengulangan tidak memanggil model. Kegagalan, respons kosong atau interupsi membiarkan entri yang belum diproses tetap tersedia.

Fungsi ringkasan memanggil `context.complete(instructions, data)` dari proses pekerjaan. [Host](../../../scripts/site_monitor_host.py) memakai konteks profil peluncur selama panggilan. [Provider](../../../plugin.py) menggunakan `ctx.llm.complete` dan satu tugas tambahan Hermes, `original_chrome_automation`, untuk semua situs. Model hanya menerima instruksi ekstensi dan judul baru sebagai data JSON. Teks hasil menjadi keluaran pekerjaan. Jadwal, pemilihan tab, akun dan tindakan tetap di luar kendali model.

**Batas biaya dan privasi.** Satu panggilan plugin dapat menghasilkan beberapa permintaan HTTP. Saat terjadi gangguan, Hermes dapat meneruskan masukan yang sama ke model utama. [Uji F6](../plans/2026-12-16-site-extension-host.md#hasil-uji-f6) membedakan panggilan plugin, percobaan ke layanan pilihan dan pemakaian model cadangan. Memilih endpoint lokal saja belum menjamin data tetap lokal.

## 5. Mencegah salah tujuan dan pengiriman ganda

### Identitas dan status

Simpan satu catatan per efek di penyimpanan lokal yang mendukung transaksi, misalnya SQLite bawaan Python. Penjadwal Hermes mengelola jadwal. Identitas efek mengikuti situs, akun, jenis efek, sasaran dan kejadian. Gunakan origin lengkap secara bawaan. Gabungkan alias hanya bila mewakili layanan dan akun yang sama. Pindah ke situs berbeda tidak membawa bukti tindakan situs lama. Mengganti ID atau versi paket tidak menghapus perlindungan untuk kejadian yang sama. [Audit riwayat](../../SITE-PACKAGES-REVIEW.md#riwayat-tindakan-dapat-tertukar) mencatat kegagalan awal dan hasil pengujian ulang F1.

Simpan profil dan perangkat sebagai konteks eksekusi. Jangan jadikan ID eksekusi, versi paket, teks balasan atau nama tampilan sebagai satu-satunya pembeda. Dua profil Chrome yang membuka akun situs yang sama dalam satu profil Hermes harus berbagi perlindungan terhadap duplikasi. Gunakan satu pemilik aktif untuk akun yang sama bila ada beberapa instalasi dengan penyimpanan terpisah. Tidak ada jaminan koordinasi lintas mesin tanpa status bersama.

| Identitas | Kegunaan |
|---|---|
| Paket, versi dan nama pekerjaan | Menentukan kode yang dipilih pada awal tugas. |
| Job Hermes, perangkat, profil dan cakupan pengguna | Memeriksa apakah pekerjaan boleh berjalan pada konteks tersebut. |
| Situs, akun bila diperlukan, jenis efek, sasaran dan kejadian | Mengenali pekerjaan yang sama lintas percobaan. Nama efek stabil meskipun nama paket berubah. |
| Percobaan eksekusi | Menelusuri hasil dan pembersihan tugas. Percobaan ulang tidak menciptakan kejadian baru. |

Untuk pencarian biasa, periksa hasil sesuai permintaan. Gunakan protokol berikut saat pengulangan bisa mengubah situs atau menggandakan tindakan.

| Status | Aturan transisi |
|---|---|
| Ditemukan | Periksa cakupan, identitas dan apakah sudah ditangani. Bila ID meragukan, lewati dan catat alasan. |
| Diklaim | Satu pekerja mengambil kejadian secara atomik dan mengunci sasaran yang relevan. Setelah putus sebelum tindakan, klaim kedaluwarsa boleh diambil kembali jika pekerja lama tidak bisa melanjutkan dengan klaim itu. |
| Akan dijalankan | Baca ulang akun bila diperlukan, sasaran, keadaan terbaru, status aktif dan kepemilikan klaim. Simpan niat secara permanen sebelum satu tindakan eksternal. Bila penyimpanan gagal, jangan klik. |
| Terverifikasi | Situs menunjukkan bukti yang ditentukan pekerjaan tersebut. Tandai selesai. Pemindaian ulang tidak mengulangi efek. |
| Hasil belum pasti | Koneksi putus, proses mati sesudah niat tersimpan atau konfirmasi hilang. Baca ulang situs untuk mencari bukti. Bila belum bisa dipastikan, simpan status ini tanpa mengirim ulang. |
| Dilewati atau dibatalkan | Contohnya pengguna sudah membalas, paket dicabut atau akun berubah. Catat alasan. Kejadian yang berbeda tetap dapat diproses bila tidak bertentangan dengan hasil yang belum pasti. |

Jangan menjanjikan pengiriman tepat satu kali melalui DOM. Masih ada sela antara pemeriksaan terakhir dan klik, termasuk kemungkinan manusia mengetik bersamaan. Perkecil sela itu dalam satu panggilan native, periksa perubahan draf dan status tujuan sedekat mungkin dengan klik, lalu periksa hasil. Jika hasil lama belum pasti, tahan tindakan lanjutan yang berpotensi menggandakan efek pada tujuan yang sama.

## 6. Batas kepercayaan dan kendali pengguna

**Kode ekstensi.** Jalankan hanya modul yang sengaja disiapkan untuk standar ini. Membaca manifest atau membuka situs tidak mengeksekusi modul. Paket berisi kode lokal perlu diperlakukan sebagai kode tepercaya. Menjalankan Python di proses terpisah saja tidak menjamin isolasi. Jangan mengeksekusi isi halaman sebagai kode atau memuat proyek luar saat pekerjaan berjalan.

**Data lokal.** Pisahkan paket yang bisa dibagikan dari identitas akun, status, draf dan konten terjadwal. Simpan hanya referensi privat yang diperlukan untuk membedakan target dan merekonsiliasi hasil. Ringkasan memuat waktu, ID teknis, versi paket, jumlah ditemukan, selesai, dilewati, belum pasti, serta alasan. Tidak ada isi pesan, tangkapan layar, cookie, sandi atau token dalam paket, laporan dan Git. Riwayat Hermes dan pemrosesan model adalah jalur berbeda. Periksa apa yang terekam saat uji.

**Kendali.** Perintah untuk menjeda, melanjutkan atau menghentikan pekerjaan menggunakan pengelolaan job Hermes. Jeda menahan jadwal selanjutnya. Untuk berhenti sekarang, batalkan juga eksekusi aktif dan periksa tindakan yang sudah terlanjur dimulai. Saat melepas paket, hentikan hanya job yang terikat padanya. Jika plugin mati atau paket hilang di luar prosedur normal, job yang tertinggal tidak boleh mencoba pengiriman bebas. Uji khusus ini wajib lulus untuk otomasi aktif karena [job dapat bertahan setelah plugin dilepas](https://github.com/NousResearch/hermes-agent/blob/750c82d8c6ea29fe0d431cd71d4baef86692eb64/apps/docs/content/en/developer-guide/plugins/index.md#L2634).

**Isi pesan adalah data pelanggan.** Pisahkan penyusunan teks dari pemilihan aksi. Untuk balasan yang memakai LLM, kirim konteks minimum ke model pilihan tanpa tool atau riwayat pribadi. Untuk model Hermes, uji jalur [`ctx.llm`](https://hermesagent.com/docs/developer-guide/plugin-llm-access). Keluaran hanya boleh berupa draf teks atau keputusan melewati pesan. Model penyusun draf tidak memilih akun, tujuan, URL, tool atau jadwal. Aturan produk dan fakta jualan berasal dari pengguna. Jangan mengarang harga atau janji.

**Pemisahan saat menyusun draf.** Untuk simulasi yang membutuhkan identitas kejadian cron, `run_site_step` menjalankan fungsi terpilih dalam sesi native. Paket mengatur isi permintaan model. Tool pasif `site_model` memeriksa tiket sekali pakai, identitas kejadian dan status instalasi. Hanya teks yang valid dapat diteruskan melalui tiket hasil. Pembaca di `browser_exec` mengeluarkan ID sementara untuk kejadian. Sisi host membaca data minimum melalui ID yang terikat tugas, menyusun draf dan mengembalikan ID draf. Periksa ulang ikatan sebelum mengisi. Hapus data sementara saat selesai, kedaluwarsa atau interupsi. Jangan mengirim isi mentah ke agent pengendali, argumen job atau log. Uji pengiriman data antarproses dengan data sintetis. Jika isolasi belum terbukti, pertahankan mode simulasi untuk balasan AI.

## 7. Urutan implementasi dan syarat lulus

**Checklist aktif.** Selesaikan A sebelum B dan B sebelum pekerjaan situs C. T adalah penerapan C pada Threads yang sudah ada. Tidak ada pekerjaan situs yang dimulai selama A atau B masih terbuka. Tanda centang memerlukan hasil pada revisi yang dinilai. Lampirkan revisi, lingkungan, skenario, hasil nyata dan batasnya di baris tugas atau catatan uji tertaut. Jika rancangan perlu berubah, perbarui keputusan dan alasannya di sini sebelum mengerjakan perubahan.

### A Browser tanpa ekstensi

Ikuti [pilihan profil uji](../plans/2026-12-17-browser-first.md#a-browser-tanpa-ekstensi). Profil Chrome pilihan pengguna berlaku untuk pengujian Threads asli. Buktikan bahwa dua profil Chrome dapat memakai paket yang sama tanpa pemasangan ulang dan bahwa setiap tugas tetap memeriksa akun tujuannya.

- [x] [A1 — Pembanding dan kode](../plans/2026-12-17-browser-first.md#a1-pembanding-dan-kode). [Hasil pada `6b9b106` dan `81223f5`](../plans/2026-12-17-browser-first.md#hasil-a1) mencakup asal cabang, SHA yang dimuat, registrasi native, validasi dan uji silang tanpa paket situs.
- [x] [A2 — Chrome asli](../plans/2026-12-17-browser-first.md#a2-chrome-asli). [Uji satu profil](../plans/2026-12-17-browser-first.md#hasil-a2) dan [uji dua profil](../plans/2026-12-17-browser-first.md#isolasi-dua-profil-chrome-asli) lulus pada kedua revisi di macOS, termasuk perpindahan profil, isolasi enam tugas, interupsi dan pembersihan. Kegagalan perangkat Windows diuji lewat simulasi.
- [x] [A3 — Formulir dan autentikasi](../plans/2026-12-17-browser-first.md#a3-formulir-dan-autentikasi). Uji perilaku yang diwarisi dan perbaikan sesudah percabangan. Bedakan simulasi, bukti akun nyata dan kasus yang ditunda pengguna. [Hasil A3](../plans/2026-12-17-browser-first.md#hasil-a3) memisahkan [uji dua akun Vault](../plans/2026-12-17-browser-first.md#dua-akun-vault-pada-satu-situs), [akun nyata](../plans/2026-12-17-browser-first.md#akun-nyata-dan-pilihan-akun), [passkey dan verifikasi macOS dalam satu giliran](../plans/2026-12-17-browser-first.md#passkey-dalam-satu-giliran-hermes), [login di situs nyata setelah timeout](../plans/2026-12-17-browser-first.md#login-di-situs-nyata-setelah-timeout-navigasi) dan simulasi.
- [x] [A4 — Keputusan kelulusan](../plans/2026-12-17-browser-first.md#a4-keputusan-kelulusan). [Pembaruan dan pelepasan lulus](../plans/2026-12-17-browser-first.md#hasil-a4). Setelah pelepasan, Hermes kembali ke 84 tool dan CDP awal tanpa memuat plugin. Lihat [keputusan untuk cakupan macOS](../plans/2026-12-17-browser-first.md#hasil-a4).

### B Dukungan paket pada plugin yang sama

- [x] [B1 — Pengelolaan paket](../plans/2026-12-17-browser-first.md#b1-siklus-hidup-independen). [Hasil B1](../plans/2026-12-17-browser-first.md#hasil-b1) membuktikan pengelolaan dua paket pada versi plugin tetap, isolasi profil dan pencabutan peluncur lama. Jadwal terkait dihentikan melalui Hermes.
- [x] [B2 — Kegagalan satu paket](../plans/2026-12-17-browser-first.md#b2-kegagalan-satu-paket). [Hasil B2](../plans/2026-12-17-browser-first.md#hasil-b2) mencatat penolakan pembaruan, kegagalan pekerjaan, pemulihan dan pengujian tab pembanding.
- [x] [B3 — Tiga cara eksekusi](../plans/2026-12-17-browser-first.md#b3-tiga-cara-eksekusi). [Hasil B3](../plans/2026-12-17-browser-first.md#hasil-b3) mencatat pemakaian pada tab aktif, pekerjaan mandiri, jeda dan rute cadangan model.
- [x] [B4 — Panduan Hermes](../plans/2026-12-17-browser-first.md#b4-panduan-hermes). [Hasil B4](../plans/2026-12-17-browser-first.md#hasil-b4) membedakan pemakaian ulang oleh agent, keberhasilan lewat DOM saja dan regresi login.

- [x] [B5 — Aktivasi per profil Chrome](../plans/2026-12-17-browser-first.md#b5-aktivasi-per-profil-chrome). [Hasil B5](../plans/2026-12-17-browser-first.md#hasil-b5) mencakup pilihan satu, beberapa, semua dan kosong, pergantian akun, jeda, kelanjutan riwayat, pembaruan, pemulihan, pelepasan dan isolasi fungsi. Cron Hermes sementara menjalankan peluncur di dua profil Chrome pada situs simulasi. Pemilihan profil tersedia di Hermes harian dengan [skill bawaan](../../../skills/chrome-profiles/SKILL.md).

### C Setiap situs sesuai permintaan

- [x] [C1 — Pilih sumber](../plans/2026-12-17-browser-first.md#c1-pilih-sumber). [Keputusan per tugas](../plans/2026-12-17-browser-first.md#hasil-c1) merinci sumber, revisi, penyesuaian, atribusi, perbedaan DOM dan pembanding.
- [x] [C2 — Adaptasi dan pembuktian](../plans/2026-12-17-browser-first.md#c2-adaptasi-dan-pembuktian). [Hasil C2](../plans/2026-12-17-browser-first.md#hasil-c2) mencatat pemasangan dua versi, pemulihan, pelepasan dan penggunaan paket lain pada plugin tetap.
Untuk contoh Threads, T1–T3 mencakup pembacaan dan draf lokal. T4–T6 menambah pekerjaan mandiri yang dapat dipilih per profil. Penerimaan dan pengiriman diuji di halaman simulasi.

- [x] [T1 — Daftar pesan dan permintaan](../plans/2026-12-17-browser-first.md#t1-daftar-pesan-dan-permintaan). [Uji 7.1 dan 7.2](../plans/2026-12-17-browser-first.md#hasil-c2) membuktikan perbaikan tautan Permintaan di simulasi. Penyebab sebagian hasil `partial` di situs asli masih belum diketahui.
- [x] [T2 — Akun dan lawan bicara](../plans/2026-12-17-browser-first.md#t2-akun-dan-lawan-bicara). [Pembaca dan pemindai](../plans/2026-12-17-browser-first.md#hasil-c2) membedakan penanda belum siap, ganda dan berbeda pada simulasi. Hasil nyata dicatat terpisah.
- [x] [T3 — Perubahan aktivitas dan draf](../plans/2026-12-17-browser-first.md#t3-perubahan-aktivitas-dan-draf). [Uji draf privat](../plans/2026-12-17-browser-first.md#hasil-c2) memeriksa pemisahan hasil per percakapan, pemulihan paket, perubahan konteks, kegagalan model dan pengulangan.

**[Threads 7.5 · terpasang di profil harian](../plans/2026-12-17-browser-first.md#threads-75).** Versi 7.4 hanya memakai tautan Tersembunyi untuk memeriksa kesiapan daftar Permintaan. Versi 7.5 menyediakan [tiga pekerjaan terpisah](../../TUTORIAL.md#manage-threads-requests-and-replies-separately). Versi baru tetap membiarkan pemantau lama dan draf privat berjalan sesuai fungsi asal. Pemasangan tidak membuat jadwal atau memberi izin mengirim.

- [x] T4 · `pantau_permintaan` memantau daftar biasa atau tersembunyi menurut URL awal. Patokan dan riwayat setiap daftar terpisah. Dua daftar kosong terkonfirmasi pada situs asli. Baris terisi dan perubahan akun diuji secara lokal.
- [x] T5 · `terima_permintaan` memakai kode tanpa model. Abaikan permintaan lama pada pemeriksaan pertama. Periksa akun, ID percakapan, lawan bicara dan tombol sebelum menerima. Simpan bukti penerimaan terpisah dari balasan. Hasil klik yang belum pasti menahan pengulangan.
- [x] T6 · `balas_pesan` memakai aturan dan data layanan pelanggan dari pengguna untuk langkah model. Baca ulang sasaran dan pesan sebelum mengisi. Pertahankan draf manual. Cocokkan pesan keluar baru sebelum mencatat keberhasilan. Uji lokal memakai model simulasi.
- [ ] Bukti pemakaian nyata yang tersisa mencakup daftar terisi, tombol Terima, editor dan konfirmasi Kirim. Gunakan kesempatan ketika ada permintaan masuk dan instruksi pengguna untuk tindakan nyata. Pertahankan batas uji baca saja selama belum ada instruksi tersebut.

### Bukti historis F1–F7

[F1–F7](../plans/2026-12-16-site-extension-host.md#hasil-uji-f7) menguji bagian fondasi di lingkungan lokal. Nomor 0–6 pada akhir dokumen merujuk ke eksperimen lama.

| Tahap | Hasil yang harus bisa ditunjukkan |
|---|---|
| F1 · Riwayat | Dua situs dengan ID sama terpisah. Penggantian paket di situs yang sama tidak menggandakan tindakan. |
| F2 · Tugas mandiri | Pembacaan lewat penjadwal tercatat, tanpa agent utama atau panggilan model. Jalur yang butuh waktu jadwal persis diuji tersendiri. |
| F3 · Siklus hidup | Instal, aktifkan, nonaktifkan, perbarui, pulihkan dan hapus satu paket dalam profil sementara. Paket lain dan katalog lama tetap tersedia. |
| F4 · Kontrol | Hermes memakai kontrol bernama di dua situs dari permintaan biasa pada sesi baru. |
| F5 · Kode | Satu pekerjaan ekstensi berjalan mandiri tanpa model. Penghentian, perubahan versi dan pemulihan diuji. |
| F6 · Model opsional | Kode memanggil model hanya saat dibutuhkan. Menghentikan ringkasan tidak memutus akses langsung atau pekerjaan tanpa LLM. |
| F7 · Pelepasan | Pindahkan perilaku simulasi sosial dari kode bersama ke ekstensi uji. Buktikan provider tetap utuh tanpa satu pun ekstensi. |

Empat tindakan sosial dalam simulasi menggunakan identitas kejadian cron. Batas F2 pada skrip `no_agent` masih berlaku. Aksi yang bergantung pada waktu jadwal asli tetap di simulasi selama bukti itu belum tersedia.

### Uji paket lintas situs

- Uji perubahan origin, penggantian ID paket dan pembaruan versi pada kejadian sama. Pengamatan situs A tidak boleh memicu tindakan di B. Penggantian paket di A tidak boleh menggandakan efek. Pertahankan riwayat yang masih perlu direkonsiliasi.
- Pasang katalog riset dan katalog formulir secara terpisah. Buktikan pencarian kontrol bernama pada halaman publik tanpa akun dan pada halaman dengan beberapa tombol berbeda. Ulangi di tugas baru dengan permintaan biasa, lalu periksa jejak pemakaian katalog.
- Uji ketiga cara pada satu ekstensi dengan kontrol bersama. Minta Hermes memakai kontrol itu secara langsung. Kemudian jalankan kedua otomasi dari pemicu masing-masing tanpa giliran agent utama.
- Jalankan otomasi kode tanpa layanan model. Verifikasi hasil di halaman dan nol panggilan LLM, termasuk saat penjadwal memulai tugas. Untuk chatbot, uji kotak masuk kosong dan satu pesan yang perlu dijawab. Hanya penyusunan jawaban yang boleh memanggil model. Nonaktifkan chatbot dan ulangi akses langsung serta otomasi kode.
- Hapus satu otomasi dan pastikan kontrol bersama serta otomasi lain tetap tersedia. Hapus satu katalog dan pastikan alur yang bergantung padanya tidak memakai pemetaan lama. Katalog situs lain dan penjelajahan native tetap berfungsi.
- Ulangi pemasangan dan penghapusan di simulasi dengan contoh Threads. Muat ulang provider tanpa paket contoh. Pastikan tidak ada alur Threads atau tool khusus DM yang tersisa, job terkait tidak melanjutkan aksi dan katalog riset tetap berfungsi. Seluruh skenario memakai versi plugin yang sama.

Saat mengadaptasi repo komunitas, uji paket tanpa repo sumber di lingkungan eksekusi. Kontrol dan alur harus tetap berfungsi melalui antarmuka yang sama.

### Pengujian lintas tahap

- **Regresi provider.** Bandingkan `6b9b106` dan kandidat pada lingkungan yang sama. Jalankan suite unit dan verifier plugin. Gunakan [host uji native](../../../tests/native_host.py) untuk membandingkan handler dan schema, klik koordinat, input, sesi paralel, berhenti, sambung ulang, retensi eksplisit, pembersihan popup, profil dan alur autentikasi yang relevan. Gunakan perangkat Windows fisik hanya bila tersedia. Catat bagian yang belum diuji.
- **Perubahan UI.** Ubah bahasa, sisipkan pembungkus, urutkan ulang daftar, hadirkan dua tombol identik, muat elemen terlambat dan ganti akun antara pembacaan dan klik. Hasil benar berupa target yang masih terverifikasi atau tidak ada efek. Catat cakupan iframe, shadow DOM dan daftar virtual per situs. Jangan menganggap dukungan otomatis.
- **Pembuktian kinerja.** Pada dua situs simulasi, ulangi tugas identik dengan paket mati dan aktif. Catat median dan persentil ke-95 waktu, panggilan browser, token, proporsi pemakaian ulang sebelum pencarian umum, serta jumlah koreksi. Catat jumlah sampel. Angka dari uji kecil hanya petunjuk. Untuk satu akun, durasi pemeriksaan normal harus muat dalam interval yang diminta. Bila tidak, ukur penyebab dan laporkan kapasitas nyata.
- **Kegagalan kritis.** Satu kesalahan sasaran, aksi ganda, konten privat masuk paket, pengiriman sesudah penghentian yang efektif atau gangguan pada tab pihak lain menggagalkan tahap. Reproduksi pada revisi bermasalah, buktikan perbaikan dan ulangi pembanding. Simpan SHA, skenario, lingkungan dan hasil yang sudah disamarkan.

### Kesiapan pemakaian harian

Daftar ini membedakan verifikasi di profil sementara dari pemasangan pada profil harian. Urutan A–C di atas tetap berlaku untuk pengembangan ekstensi.

1. **Verifikasi selesai di macOS.** [Perbandingan browser](../plans/2026-12-17-browser-first.md#regresi-dua-revisi) mencakup login, jendela, profil dan pemulihan sesi. Kandidat juga lulus [uji dua situs dan isolasi paket](../plans/2026-12-17-browser-first.md#dua-situs-dan-isolasi-paket). [Siklus sembilan sesi](../plans/2026-12-17-browser-first.md#siklus-ekstensi-sembilan-sesi) membuktikan bahwa penjelajahan tetap berfungsi setelah paket dihapus.
2. **Hasil tercatat.** [Catatan verifikasi](../plans/2026-12-17-browser-first.md#verifikasi-akhir-dengan-codex-langsung) dan [HANDOFF](../../../HANDOFF.md#status-18-desember-2026) memuat revisi, hasil, peringatan dan batas bukti. Pilihan Codex langsung berlaku untuk pengujian ini. Hermes tetap mengatur model dan kredensial bagi ekstensi yang memerlukan model.
3. **[Pemasangan harian selesai](../plans/2026-12-17-browser-first.md#pemasangan-harian-dan-pemulihan).** SHA dan 108 berkas cocok dengan `5009bd5`. Sesi harian memverifikasi pemilihan Chrome, klik tanpa paket dan penutupan jendela tugas. Kedua revisi lulus 6/6 uji formulir dan login dengan Vault sementara. Pemasangan `6b9b106` dari cadangan berhasil di profil terpisah. Ikuti [prosedur pemulihan](#pemulihan-dan-batas-rilis) bila provider terganggu. Cabang eksperimen tetap terpisah dari `main`.
4. **[Threads 7.2 terpasang dan terverifikasi](../plans/2026-12-17-browser-first.md#threads-lintas-profil-chrome).** Dua profil Chrome menemukan satu paket harian. Klik lintas akun dan draf lokal diuji di simulasi. Uji Threads asli pada profil yang ditunjuk mencakup kotak masuk dan daftar Permintaan. Pemasangan tidak mengaktifkan jadwal, penerimaan permintaan atau pengiriman.

5. **[B5 dan Threads 7.5 terpasang](../plans/2026-12-17-browser-first.md#pemasangan-b5-dan-threads-75).** Hermes mengenali kelima paket aktif. Pengujian pemilihan profil memakai pekerjaan lokal di profil Hermes sementara. Jadwal harian tetap sama.

### Riset unggah konten lintas situs

Pengguna meminta Facebook, Instagram, Threads, TikTok, YouTube, YouTube Studio dan TikTok Studio. [Rencana unggah konten](../plans/2026-12-18-social-uploads.md) mencatat sumber komunitas dan urutan uji empat paket baru serta pembaruan Threads.

- [x] [TikTok 1.0](../plans/2026-12-18-social-uploads.md#hasil-tiktok-10) awalnya dipasang terpisah pada provider harian `3012509`. Uji lokal membuktikan persiapan satu video dan keterangan di dua profil. Pemeriksaan situs asli mencakup pengalihan, akun dan pemilih kosong.
- [x] [Publikasi TikTok](../plans/2026-12-18-social-uploads.md#publikasi-di-lima-platform) terverifikasi setelah tinjauan. Hermes melanjutkan pada editor yang sama setelah `file_unconfirmed`.
- [x] [TikTok 1.1](../plans/2026-12-18-social-uploads.md#perbaikan-setelah-publikasi) lulus uji kanvas ketika input dikosongkan. Pemanggilan ulang tidak memilih berkas kedua.
- [x] [YouTube 1.0](../plans/2026-12-18-social-uploads.md#hasil-youtube-10) terpasang sekali untuk YouTube dan Studio. Dua profil Chrome memakai paket yang sama. Pemeriksaan kanal dan pemilih kosong lulus di situs asli. Persiapan video, metadata, audiens dan visibilitas lulus di simulasi.
- [x] [Publikasi YouTube](../plans/2026-12-18-social-uploads.md#publikasi-di-lima-platform) terverifikasi. Setelah `processing`, Hermes memeriksa ID, metadata tersimpan, visibilitas dan pemutaran Shorts.
- [x] [Threads 7.3](../plans/2026-12-18-social-uploads.md#hasil-threads-73) menambah kontrol media, pemeriksaan editor dan lampiran gambar atau video di paket yang sama. Pengujian mencakup pemilih kosong di situs asli, lampiran di simulasi dua profil dan pemulihan 7.2.
- [x] [Uji unggah nyata di Threads](../plans/2026-12-18-social-uploads.md#uji-unggah-nyata-di-threads) membuktikan satu lampiran, pratinjau berjalan dan respons HTTP 200 untuk transfer video. Tidak ada publikasi.
- [x] [Threads 7.4 dan YouTube 1.1](../plans/2026-12-18-social-uploads.md#perbaikan-setelah-publikasi) membuka editor asli pada variasi tombol yang sebelumnya gagal. Tata letak lama tetap lulus pada Chrome lokal.
- [ ] Pada permintaan unggah berikutnya, konfirmasi pengisian keterangan kanvas TikTok 1.1 dan pengisian metadata saat proses enkode di YouTube 1.1 pada situs asli.
- [x] [Publikasi melalui DOM](../plans/2026-12-18-social-uploads.md#publikasi-di-lima-platform) terverifikasi di kelima platform dengan bantuan Hermes. Saat itu Instagram dan Facebook memakai kontrol bawaan.
- [x] [Instagram 1.0 dan Facebook 1.0](../plans/2026-12-18-social-uploads.md#instagram-10-dan-facebook-10) terpasang sebagai paket independen. Editor kosong dan penolakan akun keliru lulus di situs asli. Simulasi dua profil mencakup foto dan Reel Instagram serta Reel Facebook sampai pemeriksaan keterangan, audiens dan pengungkapan AI.
- [x] [Penggantian Reel Facebook](../plans/2026-12-18-social-uploads.md#facebook-11-setelah-uji-unggah-nyata) terverifikasi publik. Versi 1.0 memasang berkas sekali. Hermes menyelesaikan editor yang sama setelah `file_unconfirmed`. Versi 1.1 terpasang dan lulus simulasi panel terpisah serta pemeriksaan editor kosong di situs asli.
- [ ] Pada unggahan yang diminta berikutnya, verifikasi `siapkan_reel` Facebook 1.1 pada media nyata serta foto dan Reel Instagram secara terpisah. Verifikasi hasil publik secara terpisah bila pengguna meminta publikasi.

### Pemulihan dan batas rilis

Jeda job yang terdampak dan hentikan pekerjaan aktif. Rekonsiliasi tindakan yang mungkin sudah terjadi. Lepaskan versi paket bermasalah atau kembalikan versi terakhir yang lulus. Jika provider terpengaruh, gunakan [prosedur resmi Hermes](../../../README.md#update-and-lifecycle) untuk kembali ke versi dasar. Jangan menghapus riwayat pencegahan duplikasi ketika mengganti versi. Posting dan pesan yang telanjur terkirim tidak dapat dibatalkan oleh rollback kode.

Jika Hermes tidak dapat memilih sesi yang tepat, membaca paket dari tugas baru atau mengenali target secara konsisten, selesaikan masalah itu di simulasi sebelum membangun pengiriman. Jangan menambahkan perekam otomatis ke plugin. Hindari daemon tambahan atau penulisan adapter untuk banyak situs sekaligus.

## Lampiran · Contoh otomasi media sosial

Bagian ini berisi contoh kebutuhan dan skenario simulasi. Untuk Threads nyata, pengujian mencakup pembacaan, pembuatan draf lokal dan pemeriksaan editor postingan kosong. Uji pemilihan berkas berlangsung di simulasi. Contoh penerimaan permintaan, pengiriman, publikasi dan jadwal tidak mengaktifkan tindakan itu.

### Contoh media sosial

Dua permintaan ini bisa digabungkan.

> Pelajari cara membuka permintaan pesan dan membalas DM di Threads untuk akun tokoku. Simpan supaya bisa dipakai lagi.

> Terima permintaan pesan baru dan balas DM yang masuk setiap lima menit pakai model Hermes yang kupilih. Kalau aku sudah membalas, lewati.

Permintaan pertama menghasilkan pengetahuan yang dapat dipakai ulang. Permintaan kedua menentukan akun, tindakan dan jadwal yang aktif. Pengguna tidak perlu menulis selector, memasang kode per situs ke provider, atau mengonfirmasi setiap pesan. Lima menit hanya contoh jadwal. Balasan komentar dan publikasi tetap mengikuti instruksi masing-masing.

| Pekerjaan | Pemicu dan target | Bukti selesai |
|---|---|---|
| Terima permintaan pesan | Permintaan baru untuk akun yang dipilih | Permintaan yang sama berubah menjadi percakapan aktif. Tidak mengirim balasan kecuali balasan juga diminta. |
| Balas DM | Pesan pelanggan yang belum ditangani di percakapan yang tepat | Ada pesan keluar baru dari akun yang benar, setelah pesan sasaran, dengan identitas atau bukti isi dan urutan yang cocok. |
| Balas komentar | Komentar baru pada posting yang termasuk cakupan pengguna | Ada balasan dari akun yang dipilih di bawah ID komentar induk yang sama. Komentar tingkat atas tidak dihitung. |
| Publikasikan posting | Konten yang dipilih pengguna untuk satu waktu atau jadwal berulang | Ada ID atau tautan publikasi baru milik akun itu dengan konten yang sesuai. Satu kejadian jadwal menghasilkan paling banyak satu upaya publikasi yang belum terselesaikan. |

**Contoh paket yang berkembang.** Paket Threads dapat bermula dari kontrol untuk membuka daftar permintaan. Tindakan berikutnya membaca baris dan mengembalikan ID permintaan, ID akun dan statusnya. Aturan penerimaan memakai hasil itu sebagai masukan, memeriksa ulang status, lalu harus menghasilkan ID percakapan. Aturan balasan hanya memakai ID percakapan yang sudah terverifikasi. Bila versi baru Threads memindahkan tombol Terima, cukup ganti pemetaan kontrol dan uji ulang hasilnya. Jika urutan halaman berubah, perbarui juga langkah dan bukti dalam paket itu.

Contoh berikut berlaku untuk pemantauan kotak masuk. Gunakan satu job Hermes sesuai permintaan untuk sebuah akun dan cakupan pekerjaan. Satu pemeriksaan dapat menangani permintaan pesan dan DM bila keduanya aktif. Jangan membuat job per tombol atau per pelanggan.

1. Saat diaktifkan, ikat job dengan profil Hermes, perangkat yang dipilih, profil Chrome, ID akun yang dibuktikan dari UI, paket, tindakan, cakupan dan zona waktu. Buat titik awal sebelum mengirim apa pun agar pesan lama tidak dibalas massal. Jika pengguna meminta memproses backlog, ikuti rentang yang disebutkan.
2. Saat jadwal tiba, periksa identitas job dan kejadian jadwal. Simulasi saat ini menggunakan `ctx.current_cron_execution()` dari sisi host. Pastikan plugin, ekstensi, tindakan dan profil masih aktif. Bila ekstensi tidak tersedia, jangan mengirim. Simpan ringkasan teknis secara lokal tanpa meneruskan isi pesan ke kanal lain.
3. Kode ekstensi menjalankan pemeriksaan melalui jalur native Hermes. Buka jendela milik tugas, buktikan akun yang sedang aktif, lalu periksa perubahan sejak titik terakhir. Jangan menganggap profil yang benar pasti berisi akun yang benar. Perubahan perangkat atau akun tidak boleh menyebabkan perpindahan diam-diam.
4. Telusuri daftar sampai mencapai batas yang pernah diperiksa. Deduplikasi hasil lintas halaman dan siklus. Tandai kemajuan hanya setelah kejadian ditemukan dan tercatat. Jika daftar terpotong, urutan berubah atau batas lama hilang, simpan status pemeriksaan parsial dan lanjutkan pembacaan. Jangan menyatakan inbox kosong.
5. Jalankan tindakan yang diminta melalui protokol di bagian 5. Setelah selesai, bersihkan jendela sesuai aturan normal. `keep_window` berlaku bila pengguna memintanya dalam percakapan yang sama. Job berikutnya tidak mengambil alih jendela pribadi atau jendela lama.

**Batas waktu dan biaya.** Ukur durasi, jumlah panggilan model dan token saat inbox kosong maupun berisi. Pemeriksaan oleh kode tidak memakai token LLM. Panggil model hanya saat ada pekerjaan yang memerlukannya. Jika satu siklus belum selesai, jangan jalankan pengiriman paralel untuk sasaran yang sama.

**Koneksi terputus.** Saat Gateway atau Chrome berhenti, status di disk menjadi dasar pemulihan. Saat kembali, periksa ulang DM masuk yang tertinggal. Untuk posting yang sudah lewat waktu, ikuti aturan keterlambatan dari pengguna. Jika belum ada aturan, tandai terlewat. Jangan menerbitkan seluruh antrean sekaligus. Ikuti mekanisme autentikasi yang sudah ada jika sesi kedaluwarsa. Verifikasi yang membutuhkan tindakan pribadi dicatat sebagai kendala akun tersebut. Pertahankan perilaku giliran interaktif.

| Tindakan | Kunci di dalam satu situs dan akun |
|---|---|
| Terima | Jenis tindakan dan ID permintaan. |
| Balas DM | Jenis tindakan, ID percakapan dan ID pesan masuk terakhir yang dicakup. |
| Balas komentar | Jenis tindakan, ID posting dan ID komentar induk. |
| Posting | Jenis tindakan, ID rencana publikasi yang stabil dan waktu kejadian yang dimaksud dalam UTC. |

### Contoh Threads dari awal sampai akhir

- Permintaan dari pelanggan baru terlihat. Pastikan akun dan ID permintaan cocok. Jika fitur penerimaan aktif, lakukan satu kali dan tunggu sampai percakapan yang benar aktif. Catat penerimaan secara terpisah. Gagal membalas tidak boleh mengulang penerimaan.
- Baca pesan yang masuk berurutan. Gabungkan pesan berdekatan yang belum dijawab dalam satu percakapan dan tandai semua ID yang tercakup setelah balasan terbukti. Jangan membalas pesan sendiri, placeholder atau konten yang tidak terbaca. Jika pelanggan menambah pesan selagi draf dibuat, susun ulang dari konteks terbaru. Bila pengguna sudah membalas, buang draf.
- Temukan kolom dalam percakapan itu, lalu cari ulang tombol Kirim sesudah kolom berisi teks. Pastikan tidak ada draf manual yang akan tertimpa. Pengiriman hanya sukses setelah terlihat balasan keluar baru yang sesuai. Uji ini terinspirasi oleh [pengalaman pengembang FluidExtension](https://raw.githubusercontent.com/Trebuuu/fluidextension/main/src/content/threads.js). Keadaan akun sesungguhnya masih harus diamati.

**Kelayakan per situs.** Dukungan browser dan izin otomasi situs dinilai terpisah. Pengembang [FluidExtension](https://github.com/Trebuuu/fluidextension) memperingatkan tentang pembatasan akun. [Contoh Meta](https://github.com/fbsamples/threads_api) menunjukkan publikasi dan balasan melalui API, tanpa menetapkan ketersediaan seluruh alur DM. Periksa aturan, fitur dan akun yang berlaku sebelum peluncuran nyata. Jika platform menolak tindakan, catat kendala. Jangan beralih akun, menyalin sesi, atau mencoba menghindari pembatasan.

## Riwayat eksperimen 0-6

**Cakupan eksperimen** — Per 16 Desember 2026, cabang eksperimen mendukung [katalog per situs](../../TUTORIAL.md#manage-experimental-site-catalogs), [pengamatan berkala](../../TUTORIAL.md#observe-simulated-lists-on-a-schedule) serta simulasi [penerimaan permintaan dan balasan DM](../../TUTORIAL.md#simulate-request-acceptance-and-dm-replies), [balasan komentar dan posting terjadwal](../../TUTORIAL.md#simulate-comment-replies-and-scheduled-posts) sampai tahap 5. Pada [tahap 6](../plans/2026-12-16-site-compatibility.md), pembaca berhasil mengenali tautan navigasi dan posting di Threads. Penerimaan, balasan dan penerbitan tetap terbatas pada simulasi. Profil default tetap memakai versi sebelumnya.

Angka di kolom syarat lulus adalah target uji. Lihat catatan pelaksanaan [tahap 1](../plans/2026-12-16-site-reader.md), [tahap 2](../plans/2026-12-16-site-packages.md), [tahap 3](../plans/2026-12-16-site-observations.md), [tahap 4](../plans/2026-12-16-site-actions.md) dan [tahap 5](../plans/2026-12-16-site-publishing.md) untuk hasil simulasi. [Uji situs nyata tahap 6](../plans/2026-12-16-site-compatibility.md) memisahkan hasil pencocokan tautan dari bukti tindakan. Usulan tahap 7 untuk pencatatan otomatis oleh plugin dibatalkan. Penyusunan katalog oleh Hermes memakai jalur tahap 1 dan 2. Pertahankan instalasi default selama pengembangan.

| Tahap | Yang dibuat atau diuji | Syarat lulus sebelum maju |
|---|---|---|
| **0 · Audit** | Bandingkan kode terpasang, cabang baru, hasil historis dan kemampuan Hermes. | [392 tes unit lulus pada masing-masing sumber](../../SITE-EXTENSIONS-AUDIT.md). Jalur panggilan dengan hook sesi teridentifikasi. |
| **1 · Bukti dari ujung ke ujung, hanya baca** | Buat dua situs simulasi berbeda. Satu menyerupai inbox Threads dengan permintaan pesan, satu berisi komentar dengan banyak tombol berlabel sama. Jalankan satu tugas interaktif dan dua pemanggilan terjadwal dalam profil Hermes sementara menggunakan dispatcher dan Gateway asli. | Buktikan tool benar-benar tersedia, paket terbaca dari sesi baru, ID akun dan target tepat, status bertahan, tab manual aman, dan nol tindakan tulis. Ukur apakah pembacaan sendiri menandai pesan sudah dibaca. Uji dulu di simulasi. |
| **2 · Pemasangan paket per situs** | Tambah, perbarui, nonaktifkan dan pulihkan kedua paket melalui jalur yang sama. Uji konflik origin, rute dan versi, redirect, situs tanpa paket serta paket rusak. | Situs kedua masuk tanpa perubahan kode atau versi plugin. Pembaruan berlaku pada tugas baru. Situs pertama dan browsing umum identik. Paket salah origin tidak terpilih. |
| **3 · Pengamatan berkala** | Aktifkan job simulasi untuk mencatat kejadian calon tindakan. Uji titik awal, event ganda, pesan sendiri, pagination, perpindahan akun, interupsi, restart, status hilang dan dua job bersamaan. | Semua kejadian uji yang memenuhi syarat terhitung tepat satu kali. Semua kasus ambigu dilaporkan. Jalankan 10 siklus kosong dan 10 berisi, catat waktu, token, jendela dan keterlambatan. Tanpa efek keluar. |
| **4 · Tindakan terkontrol di simulasi** | Tambah penerimaan, lalu balasan DM dengan teks uji, lalu balasan berbasis model. Uji koneksi putus sebelum dan sesudah klik, draf manusia, prompt injection, pesan baru saat menyusun draf dan akun yang sama di dua profil. | Untuk setiap tindakan, ulangi minimal 20 skenario normal dan tiap skenario gangguan. Semua kasus normal memiliki bukti akhir. Nol salah akun, salah sasaran, tindakan ganda atau kebocoran data uji. Semua hasil tidak pasti direkonsiliasi atau tetap tertahan. |
| **5 · Komentar dan posting di simulasi** | Tambah balasan komentar sebagai anak yang benar, kemudian publikasi sekali dan berulang. Uji komentar terhapus, zona waktu, kejadian jadwal ganda, jadwal terlewat dan konten yang sama pada dua waktu berbeda. | Kriteria tahap 4 berlaku juga di sini. Dua jadwal sah tetap berbeda. Satu jadwal yang diulang tidak memicu duplikasi. Matikan setiap jenis aksi dan buktikan aksi lain tidak ikut berubah. |
| **6 · Uji kompatibilitas situs nyata** | Observasi terbatas pada UI akun yang dituju lewat Chrome asli. Catat kemampuan setiap halaman dan efek samping pembacaan. Bandingkan hasil pengamatan dengan ekspektasi tanpa memicu keluaran publik. | Hanya kemampuan dengan identitas target dan bukti hasil memadai yang layak dipertimbangkan untuk penggunaan nyata. Interaksi keluar pada akun nyata adalah operasi pengguna yang terpisah dari pengujian repo. |
