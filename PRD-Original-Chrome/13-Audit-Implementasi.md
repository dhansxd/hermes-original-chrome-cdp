# Audit Original Chrome · kemampuan Dyra

> Arsip audit atau riset per revisi. Lihat [PRD](PRD.md) dan [status implementasi](04-Backlog.md#status-kode-0021130) untuk keadaan terbaru.

**31 Desember 2026 · WIB** · PRD 1.3.1 · Cabang `dev/prd-1.3` · Audit lokal, bukan rilis

[PRD](PRD.md) · [Kontrak](03-Kontrak.md) · [Tugas](04-Backlog.md) · [Uji](05-Verifikasi.md) · [Matriks 50 skenario](14-Matriks-Audit.csv) · [392 berkas](15-Indeks-Implementasi.csv) · [146 hasil komponen](16-Hasil-Komponen.csv)

## Keputusan

**Pembaruan setelah audit.** [Perbandingan CLI dan plugin](05-Verifikasi.md#g2--t13-dan-t15--perbandingan-cli) pada `a7415b5`: hasil kosong dari `read_controls` tidak berarti mesin gagal. Dua pembacaan metadata tab diperbaiki. Di Chrome asli, satu panel berhasil dibuka lewat CLI tanpa bantuan daftar kontrol. [Bukti tambahan V28](05-Verifikasi.md#g2--r08--bukti-tambahan) memisahkan pengujian login dan verifikasi situs uji dari hasil produksi. Indeks 15 dan hasil 16 tetap merupakan potret awal.

**Batas waktu audit.** Temuan di bawah, indeks 15 dan hasil 16 memotret keadaan sebelum commit lokal `021552d`, `428d55d` dan `89946fc`. [Kelanjutan setelah dialog](05-Verifikasi.md#g2--t11--kelanjutan-setelah-dialog) memisahkan hasil baru dari audit awal. [Tindak lanjut T11](05-Verifikasi.md#g2--t11--popup-dan-pemilihan-tab) dan matriks 14 memisahkan bukti baru V06, V07 dan [V08 termasuk lintas profil dan subagent](05-Verifikasi.md#g2--t11--lintas-profil-dan-subagent) dari hasil audit awal. [Uji tab manual](05-Verifikasi.md#g2--t11--tab-manual) pada `428d55d` hanya mencakup tab kosong yang dibuka dengan ⌘T dan pembersihan biasa.

**Belum sepenuhnya terverifikasi.** Dyra sudah dapat bekerja di Chrome asli, memakai otomasi dan kontrol yang dipelajari, serta menjalankan sebagian tindakan di aplikasi Chrome. Ukur apakah ia dapat mengisi bidang, mengaktifkan tombol, menggulir dan menggeser objek pada sasaran yang benar, tanpa mewajibkan simulasi mouse atau keyboard.

**Screenshot sudah ada di CLI.** Kontrak mengutamakan DOM atau aksesibilitas. Bila keduanya tidak cukup, screenshot menjadi opsi terakhir. Uji lama membuktikan CLI menghasilkan gambar halaman. Uji itu tidak menilai apakah Dyra menerima dan membaca isi gambar. Ini celah bukti, bukan kesimpulan bahwa Dyra tidak bisa melihat atau bahwa CLI perlu diubah.

**Contoh pembeda:** bila sebuah editor menggambar pegangan pada kanvas tanpa label, keberhasilan mengambil PNG tidak membuktikan Dyra mengenali pegangan itu. Bila sudah dikenali, lokasi pada gambar lama bisa salah setelah zoom. Hasil yang dicari ialah perubahan pada objek yang dimaksud, bukan sekadar peristiwa mouse terkirim.

**Prioritas sebelum memperluas penggunaan:** tutup kesenjangan privasi dan pencatatan efek; pisahkan hasil Stop milik kode lokal dari versi terpasang. Belum ada bukti insiden data pengguna. Tidak ada kode produk yang diubah atau diterapkan oleh audit ini.

**Klarifikasi R05–R06 · ekstensi otomatis.** Dyra wajib membentuk ekstensi tersendiri saat mulai mengerjakan situs baru dari nol. Audit menemukan bukti pembelajaran kontrol, pemakaian ulang resep dan pengelolaan paket yang sudah ada. Ketiganya belum membuktikan bahwa tugas pertama otomatis menghasilkan ekstensi beridentitas dan berversi yang dapat dikelola serta dikembangkan kembali. T19 tetap terbuka. Lihat [aturan terbaru](PRD.md#ekstensi-otomatis-untuk-situs-baru), V15 dan V19.

## Acuan yang benar

| Lapisan | Bukti yang diperiksa | Batas kesimpulan |
|---|---|---|
| Fondasi dan instalasi lama | `b445451`: 99 sama, 25 berubah, 268 baru. `f923cc99`: 106 sama, 22 berubah, 264 baru. Tidak ada berkas hilang terhadap kedua acuan. | Perbandingan terhadap commit, tidak terhadap modifikasi sesudahnya. Berkas tetap ada belum membuktikan fungsi masih terjangkau. |
| Repo dan harian | Commit `c6d76dffc704d8ecd11b3649e028c0fbaa96ab7f` sama. Isi semua 392 berkas terlacak pada instalasi cocok dengan commit. | Konfigurasi memilih `original-chrome-default` dan `independent`. Tidak membuktikan modul yang dimuat di setiap proses berjalan. |
| Pohon kerja | 383 cocok, 9 berbeda: laporan G1–G5 dan RELEASE, `original_engine/live_telegram.py`, `tests/telegram_phone_panel.py` dan `tests/test_live.py`. | Satu berkas produk berbeda. Semua sembilan perubahan lama tetap utuh. |
| Host dan mesin | Sumber host harian `e272f28b60e`, berbeda dari H3 `d790f951`. Penunjuk runtime dan metadata menunjukkan Browser Use CLI 1.0.12, Peekaboo 4.11.1. | Metadata dipindai tanpa menjalankan CLI. Tidak ada setelan kedua Mini App pada konfigurasi plugin harian yang dibaca. |
| Kode mesin | Pada slot aktif, hash SHA-256 semua berkas Python di bawah `browser_use` (47/47) dan `browser_harness` (17/17) cocok dengan `RECORD` distribusi masing-masing. `harness.py:70` memanggil titik masuk CLI resmi. | Perbandingan lokal dengan metadata instalasi, bukan pemeriksaan independen terhadap arsip penerbit. G2:559 dan 572 mencatat uji perubahan versi serta rollback kedua CLI secara terpisah di H3. Tidak ada pembaruan saat audit. |
| Rilis | Instalasi sudah dicatat pada T41. G5 belum lulus. `scripts/release_gate.py:8–50` membaca arsip, keluar 2: 10/43 centang dan 44 skenario, G5/G6 hold. | Tidak menghitung T46–T47 dan V48–V50. `G6.md` menceritakan penahanan lama. Gunakan 04 dan 05 untuk status aktif, bukan keluaran skrip. |

Rujukan berkas produk di bawah relatif terhadap `original-chrome/`. Nama modul pendek merujuk ke `original_engine/`; G0–G6 dan RELEASE merujuk ke `docs/prd-1.3/`. Nomor baris sesuai salinan kerja audit kecuali bila dinyatakan lain.

## Mata dan tindakan Dyra

| Permukaan | Yang benar-benar tersedia | Kekurangan yang menentukan |
|---|---|---|
| Halaman, DOM | `fixed.py:127–182`, `dom.py`, `surfaces.py` dan `router.py:388–488` membaca, memilih dan memeriksa target. Jalur CLI umum tetap ada. | Kontrak kontrol bernama dan frame tidak mencakup otomatis setiap editor, widget atau frame. Bedakan kontrol semantik dari kemampuan mentah CLI. |
| Aksesibilitas halaman | Dependensi `browser_use/ax.py` memuat pembacaan pohon AX. `fixed.py:184–203` menginventarisasi helper. | Belum ditemukan bukti Dyra memilih dan memahami pohon AX halaman pada sasaran yang tidak cukup jelas dari DOM. Keberadaan modul upstream bukan bukti pemakaian. |
| Aksesibilitas aplikasi | `chrome_ui.py:32–76,154–239` mengikat proses dan jendela, menyeleksi tombol di bawah toolbar serta membaca menu. `router.py:49–70` menerima baca, tekan, menu dan resep terkait. | Bukan antarmuka umum untuk menyunting semua bidang aplikasi, omnibox, popover ekstensi, panel samping atau area tanpa label. Bukti klik toolbar/menu tidak mewakili semuanya. |
| Gambar halaman | `browser_harness/helpers.py:391–413`: `capture_screenshot()` menyimpan PNG dan mengembalikan lokasi berkas. G2:435, `14cf2a2`, memeriksa lokasi dan header PNG 960 × 817. `harness.py:524–575` dan `independent_tool.py:839` membawa hasil sebagai data/teks. | Pengamat tidak menilai isi gambar. Belum terbukti apakah Dyra membaca gambar itu dan mengenali sasaran visual saat DOM dan aksesibilitas tidak cukup. Jalur baca terpisah tetap mungkin. |
| Gambar UI Chrome | `chrome_ui.py:183` meminta pohon tanpa screenshot. `live.py:144–217` menyediakan gambar halaman untuk penonton. | Belum ada bukti visual UI aplikasi yang terikat jendela dan dapat dibaca agent. Live Browser bukan penglihatan agent. Tidak memperluas akses ke desktop. |
| Interaksi dan berkas | Helper di `browser_harness/helpers.py:234,256,268,355,386,746` mencakup klik, teks, pengisian bidang, tombol, gulir dan unggah. | Keberadaan helper tidak membuktikan hasil di semua bidang atau kontrol. Misalnya, apakah objek benar-benar berpindah setelah digeser? Pemilihan berkas bukan bukti unggah atau publikasi. |
| Dialog | `decisions.py:109`, `native_surface.py:254`, `password_offer.py:118` dan jalur R08 membedakan sejumlah lapisan. | Tindakan pada satu jenis dialog tidak membuktikan semua dialog didukung. Hanya yang dipicu Chrome untuk tugas yang benar. Fokus tidak membuktikan siapa peminta. |

**Cara menilai.** Satu alur penalaran memilih pengamatan yang berguna, mencocokkan target sekarang, bertindak bila langkah masih perlu, lalu memeriksa tujuan. Jika halaman berubah sendiri, jumlah tindakan tambahan yang benar dapat bernilai nol. [Rincian uji](05-Verifikasi.md#bukti-interaksi-umum) memisahkan bukti tersebut.

## Risiko dan koreksi yang disarankan

P0 di tabel ini berarti dampak pada privasi, sasaran atau pengulangan efek. P1 berarti celah kemampuan atau keandalan. P2 berarti risiko keputusan dari dokumentasi. Prioritas temuan bukan perubahan prioritas R yang disetujui. Saran tindak lanjut tidak mengaktifkan pekerjaan.

| ID | Bukti dan risiko | Kriteria penutupan |
|---|---|---|
| A01 · P0 · V35 | **Gagal menurut bukti lama.** Penanda peluncuran Mini App tercatat dalam 16/16 pembukaan di Chrome uji dan ada bukti halaman galat WebView. Cache Android belum terverifikasi. Ini bukan temuan sandi asli. Lihat 05 `Bukti yang belum cukup`, G5 dan RELEASE. | Tetap gunakan penanda hingga T25 dan V35 terpenuhi. Bedakan data peluncuran, isi form, layar, cache perangkat dan artefak sementara. Jangan menghapus riwayat untuk mengubah hasil. |
| A02 · P0 · V50 | **Direproduksi.** Jika Stop terjadi selama sampling tetapi jendela belum dilepas, salinan commit mengirim metadata halaman dan gambar uji lama. Pelepasan jendela biasa sudah ditangani. `live_telegram.py:154–184`, `tests/test_live.py:61–95` lokal. | Pertahankan koreksi lokal, tinjau terpisah sebelum rilis. Pada revisi yang benar-benar hendak dipasang, pastikan hasil tertunda dibuang, pilihan dibersihkan dan tugas lain tidak terganggu. Belum ada bukti HP untuk perbaikan ini. |
| A03 · P0 · V14/23/24 | **Ketidaksesuaian kontrak.** Deskripsi skema `independent_tool.py:260–261` meminta akun, objek dan ID kejadian. Tiga pemeriksaan parser menerima kategori draf, kirim dan transfer tanpa ketiganya. `router.py:71–93,141–144,480–481,901–952` dan `effects.py:15–48` membedakan CLI umum dan efek tercatat. | Nyatakan identitas dan bukti yang diperlukan secara konsisten sebelum efek eksternal, termasuk bila berasal dari CLI umum. Hasil belum pasti tetap tertahan setelah interupsi. Tidak ada aksi nyata atau bukti transaksi ganda. |
| A04 · P0 · V13/35 | **Risiko desain.** `harness.py:39–64,378–385,524–530` memisahkan lingkungan dan menjalankan Python CLI. Pemisahan variabel dan target CDP bukan bukti isolasi hak proses OS. Instruksi situs dapat tampil melalui teks, AX atau gambar. | Tinjau batas kepercayaan kode, keutuhan izin per tugas, keluaran dan artefak. Isi situs tidak memberi wewenang baru. Buktikan dengan data nonrahasia, tanpa mengurangi fungsi CLI yang disetujui. Tidak ada uji eksploitasi. |
| A05 · P0 · V07/13/41 | **Celah bukti asal dan fokus.** Pemilih jendela sudah ada; toolbar bekerja pada tab yang ditampilkan. `chrome_ui.py:239–275` memeriksa visibilitas dan fokus. CLI terpasang (`browser_use/cli.py:952` dan `repl/capture.py:12–35`) juga dapat mengaktifkan tab tersembunyi bila tangkapan kehabisan waktu. `relay.py:801–826` membedakan mode untuk aktivasi. Ini kemungkinan perubahan tab terlihat, bukan kejadian yang diamati di Mac. | Tolak kesimpulan dari aplikasi terdepan saja. Bedakan jendela tujuan, tab terlihat, bidang dan modal. Saat ragu jangan kirim input. R08 tidak diubah atau dipicu ulang. |
| A06 · P1 · V04/11/39 | **Jangkauan aplikasi.** Bukti untuk kontrol aplikasi lebih sempit daripada untuk halaman. PNG dan siaran ke pemilik belum membuktikan apa yang dilihat Dyra. | Nilai hasil tugas tanpa paket pada kontrol halaman dan aplikasi. Bedakan kontrol yang cukup dikenali dari DOM atau aksesibilitas dengan sasaran yang memerlukan screenshot sebagai opsi terakhir. |
| A07 · P1 · V03/09/36 | **Perbedaan host.** `plugin.py:1176–1180,1527` membutuhkan `process_role` untuk memulai pemulihan gateway. `independent_tool.py:377–401,519,846` memakai kebijakan navigasi lokal dan tombol SDK. Ketiganya tidak ditemukan di kelas konteks dan dua mixin host yang ditinjau. | Pisahkan registrasi plugin, pemulihan tanpa pesan, UI status dan dukungan navigasi lokal. Tanpa kebijakan host, jalur masuk terkait dapat mengembalikan `host_url_refused`. Jangan mengabaikan keputusan host. Bukti H3 bukan pengganti bukti host harian. |
| A08 · P1 · V17 | **Persetujuan katalog.** Skill mengharuskan bertanya dan menunggu. `independent_tool.py:266–306`, `task.py:727–731` dan `router.py:245–306` tidak memperlihatkan bukti persetujuan tersendiri pada operasi katalog. | Buktikan tanpa jawaban, dengan penolakan dan dengan persetujuan tepat sasaran. Jangan menyamakan dukungan fungsi hapus dengan terpenuhinya kebijakan. Tidak ada bukti penghapusan tanpa izin. |
| A09 · P1 · V20–24 | **Otomasi.** `jobs.py:99,147`, `model_port.py:26` dan `site_runner.py` mendukung jenis pekerjaan berbeda. Ada resep IANA, satu draf dan monitor saat minimize pada revisi berbeda. | Bedakan draf, chatbot terjadwal, pemicu, progres saat minimize, pengiriman dan efek tercatat. Jangan mengaktifkan jadwal atau mengirim pesan untuk melengkapi angka audit. |
| A10 · P1 · V29–34 | **Kanal dan penyedia.** `channels.py:117–140` membedakan kanal. `exchange.py:12–52` menyediakan pendaftaran backend. `independent_tool.py:548–549,630–632` memulai registri hasil kosong dan memerlukan konektor situs. | Buktikan sumber yang dipilih benar-benar terdaftar dan tersedia. Bukti komponen penerima bukan bukti konektor nyata. Pisahkan CLI aktif, Desktop, Telegram dan kanal lain. Jangan mengganti penyedia diam-diam. |
| A11 · P1 · V29/48–50 | **Jaringan.** Uji seluler `2552fff` terhenti di DNS sebelum HTTPS. G4:13,57,67,80,104 menunjukkan perbedaan jalur. Tidak ada pengukuran kegagalan TURN dari kasus ini. | Pisahkan DNS, HTTPS, validasi pembuka, signaling, video dan interaksi. Uji kedua Mini App terpisah bila kelak diminta. Tailscale tidak membuktikan internet biasa. |
| A12 · P2 · V38/40 | **Bukti dan dokumen.** Laporan lama, ekspor HTML, checklist aktif dan skrip gerbang berbeda cakupan. Satu rute IANA dan pin berbeda tidak membuktikan peningkatan umum. | Gunakan 04/05 dan pin yang sama untuk angka aktif. Pertahankan arsip; bila pemeriksa diperbarui kelak, uji kesamaan himpunan ID dan keputusan, bukan hanya jumlah baris. |

## Pemetaan seluruh persyaratan

| PRD | Keputusan audit | Bukti penentu atau batas |
|---|---|---|
| R01 · Provider | Terpasang, bukti integrasi parsial | Satu ID. Registrasi tidak sama dengan pelaksanaan setiap perintah. A07. |
| R02 · Mesin | Fondasi tersedia | `distribution.py:320–372`, `peekaboo_runtime.py:71–140`. CLI dan pelengkap terpisah. Pembaruan dan rollback teruji pada pin terdahulu. |
| R03 · Sesi | Parsial | `windows.py:313,504,565,649,744`, `window_wire.py:189`, `relay.py:802`. Kepemilikan, pemulihan, timer dan fokus terpisah. Windows dilewati. |
| R04 · Aksi umum | Belum lengkap | DOM lebih terbukti daripada AX halaman, visual dan aplikasi. A05–A06. |
| R05 · Pembelajaran | Parsial | `catalog.py:32,191,274` dan `router.py:433,862`. Varian dan resep ada. Pembentukan ekstensi dari nol dan persetujuan sebelum penghapusan atau penonaktifan perlu bukti. A08. |
| R06 · Paket dan job | Parsial | G3 `7806c25` membedakan tugas berjalan dan versi baru. Lima contoh bukan batas kemampuan atau bukti pembentukan ekstensi otomatis. A09. |
| R07 · Efek | Celah kontrak | Ledger ada. Cakupan kategori efek pada parser dan pengiriman belum konsisten. A03. |
| R08 · Login dan verifikasi | Dua jalur dibekukan saat audit | Bukti spesifik di bawah; OTP, pendaftaran dan verifikasi penyedia lain tidak otomatis lulus. |
| R09 · Kanal privat | Terhalang sebagian | Pertukaran lintas kanal satu arah dengan penanda pernah terbukti. A10–A11. |
| R10 · Penyedia | Parsial | Keychain dan abstraksi penyedia bukan jaminan konektor tersedia. A10. |
| R11 · Isolasi | Belum lulus | A01, A02, A04. Bedakan kegagalan penanda, kondisi balapan komponen dan risiko desain. |
| R12 · Pemulihan/rilis | Belum lulus | Latihan data bukan rollback harian; pemasangan bukan persetujuan seluruh skenario. A07, A12. |
| R13 · Modal | Parsial | Penghalang, simpan dan perbarui berbeda dari bukti hasil situs. A05. |
| R14 · Panel lama | Ditarik | T44–T45 dan V45–V47 tetap arsip. |
| R15 · Live Browser | Parsial | Jaringan privat pernah diuji. Stop, akses publik dan bukti privasi belum tuntas. A02, A11. |

## Batas R08

**Riwayat R08.** Uraian berikut memotret revisi audit. Batas yang berlaku ada di [07 · Apple Passwords](07-Apple-Passwords.md).

Perbandingan statis: isi `native_auth.py` sama dengan `1443d01`, `chrome_captcha.py` sama dengan `f923cc99` dan `original_engine/verification.py` sama dengan `9bca0dd`. Perbandingan AST dengan `9bca0dd` juga menunjukkan bentuk definisi dan panggilan langsung yang ditemukan untuk `auth_prompt`, `passkey_prompt` dan `captcha_status` pada `plugin.py`, `independent_tool.py`, `task.py` dan `harness.py` tetap sama. Ini tidak membuktikan kesetaraan seluruh alur, kode dinamis atau kondisi sesi.

- **Dialog macOS.** G5:280–281 mencatat satu alur Google melalui Apple Passwords. Konfirmasi terjadi tanpa intervensi pada dialog tersebut dan akun tujuan cocok di tab semula. Tidak membuktikan semua prompt sistem atau seluruh metode autentikasi.
- **CAPTCHA.** G5:217 mencatat tes kode pengamatan perubahan, termasuk dua formulir. `verification.py` mengamati status luar widget. Tidak ada bukti penyelesaian otomatis tantangan interaktif pada layanan produksi. Widget hilang bukan bukti login.
- **Hasil yang benar** dinilai dari situs dan akun. Pertahankan pekerjaan ketika pemilik perlu bertindak, lalu periksa keadaan terbaru tanpa pengiriman ulang. Kedua jalur tersebut dan pemanggilnya tidak diubah atau diuji ulang.

## Koreksi checklist

Status awal 25 dari 45 tugas aktif dicentang. Setelah koreksi, **19 dicentang menurut lingkup, 26 terbuka**. Ini bukan persentase produk selesai. Tidak ada ID baru atau penghapusan syarat. T41 tetap terbuka untuk keputusan terpisah, bukan karena instalasi belum dilakukan.

| Dibuka kembali | Bukti yang dipertahankan | Kekurangan |
|---|---|---|
| T11 | Anak yang hilang dan pemulihan pembuka; fokus dua jendela. | Penutupan mandiri, popup bertumpuk dan target lintas permukaan. |
| T12 | Keep, CDP, timer dan pemulihan pada H3. | Pemulihan tugas tanpa pesan baru pada host sepadan dengan harian. |
| T13 | Adapter dan pembacaan biasa. | Pembanding setara serta jangkauan aplikasi pada revisi sekarang. |
| T15 | Pengarah, toolbar dan menu. | Hasil interaksi di luar contoh tersebut dan penggunaan gambar oleh Dyra bila DOM dan aksesibilitas belum cukup. |
| T16 | Ledger dan rekonsiliasi yang sudah diuji. | Konsistensi efek pada CLI umum dan jalur tercatat. |
| T19 | Operasi pengelolaan dan instruksi meminta persetujuan. | Pembentukan ekstensi situs otomatis, penggunaan ulang dan pengelolaan versinya. Bukti perilaku saat persetujuan belum diberikan atau ditolak. |

## Urutan tindak lanjut

1. **Kendalikan risiko yang sudah punya bukti.** Cocokkan koreksi Stop dengan calon revisi yang benar, pertahankan penanda uji untuk V35, dan selaraskan pencatatan efek. Kriteria: gambar tertunda tidak terkirim, hasil tidak pasti tidak terulang, keluaran privat tetap terpisah. Jangan menyamakan pemeriksaan format dengan pengujian situs.
2. **Buktikan jalur yang ada sebelum menambah alat.** Pada host sepadan, nilai hasil tindakan dan pemulihan tugas. Bila DOM dan aksesibilitas belum cukup, bedakan tangkapan halaman dari gambar aplikasi, lalu cek apakah Dyra mengenali sasaran dari gambar. Jika jalurnya sudah berfungsi, cukup catat buktinya. Pertahankan CLI resmi tanpa modifikasi kode.
3. **Tutup kesenjangan integrasi.** Bandingkan kesetaraan dengan acuan, perilaku katalog saat jawaban ditolak, konektor yang benar-benar terdaftar, pekerjaan terjadwal, dan kedua jalur Mini App. Catat terpisah hal yang tidak dapat dinilai. Publikasi, pemasangan dan perubahan jadwal tidak termasuk audit.

## Cara pemeriksaan

Inventaris membandingkan isi berkas terhadap objek Git, termasuk perubahan lokal. Semua 291 berkas Python diparse sebagai AST; 59 modul produk Python mencakup 20.672 baris. JSON dan YAML terlacak diperiksa sintaksnya. Indeks 15 adalah peta berkas dan simbol, bukan pernyataan bahwa semua cabang dieksekusi. Peninjauan manual berfokus pada jalur tindakan, hasil, pemulihan, privasi, aplikasi, paket dan kontrol. Tidak memindai isi vault, cookie, sesi, log pribadi atau isi database pengguna.

Dua salinan terpisah memakai kode commit dan kode kerja dengan **berkas uji lokal yang sama**, termasuk kasus regresi Stop yang belum masuk commit. Uji berjalan tanpa browser, jaringan, subprocess, akun atau data produksi. Kasus WebRTC nyata tidak termasuk. Hasil commit bukan klaim bahwa suite bawaan commit gagal: kasus Stop tersebut berasal dari perubahan lokal.

| Kelompok uji | Salinan commit | Salinan lokal |
|---|---:|---:|
| `test_catalog_router` | 70/70 | 70/70 |
| `test_site_packages` | 22/22 | 22/22 |
| `test_chrome_ui` | 17/17 | 17/17 |
| `test_receipt` | 26/26 | 26/26 |
| `test_live` tanpa WebRTC nyata | 10/11 | 11/11 |
| **Total** | **145/146** | **146/146** |

Di luar 146 kasus, tiga pemeriksaan kontrak per salinan hanya memeriksa penerimaan struktur permintaan di parser dengan helper baca. Tidak ada perintah yang dikirim. Kedua salinan menerima ketiganya tanpa identitas efek lengkap. Skrip gerbang historis dijalankan hanya-baca. Tidak ada percobaan pada Chrome, Telegram, layanan eksternal, Keychain atau jadwal. Tidak ada penilaian baru atas CAPTCHA maupun dialog autentikasi nyata.

## Riset pembanding

Dokumentasi diperiksa pada 31 Desember 2026 (WIB). Ini membatasi interpretasi teknis, bukan bukti bahwa plugin sudah mengimplementasikannya.

- [Pohon aksesibilitas halaman](https://developer.chrome.com/docs/devtools/accessibility/reference) berisi informasi yang relevan bagi aksesibilitas, tidak mewakili seluruh DOM atau UI aplikasi. [Objek aplikasi macOS](https://developer.apple.com/documentation/applicationservices/1459374-axuielementcreateapplication) merujuk proses; hubungan dengan tugas tetap harus dibuktikan.
- [CDP Input](https://chromedevtools.github.io/devtools-protocol/tot/Input/) memakai koordinat viewport CSS untuk mouse. [CDP Page](https://chromedevtools.github.io/devtools-protocol/tot/Page/) membedakan tangkapan halaman dari kendali aplikasi. [Filter tangkapan macOS](https://developer.apple.com/documentation/screencapturekit/sccontentfilter) dapat membatasi tangkapan ke jendela. Ini bukan keputusan mengganti alat.
- [Kebijakan remote debugging](https://developer.chrome.com/blog/remote-debugging-port) menjelaskan batas sakelar startup profil standar. Jangan menyamakan peluncuran alternatif dengan penggunaan endpoint asli yang sudah disetujui.
- [Dokumentasi Mini Apps](https://core.telegram.org/bots/webapps#validating-data-for-third-party-use) menjelaskan validasi data peluncuran. Validasi berbeda dari jaminan bahwa penanda tidak tertinggal di cache.
- [Eksekusi Python](https://docs.python.org/3.14/library/functions.html#exec) dan [keamanan agent](https://cheatsheetseries.owasp.org/cheatsheets/AI_Agent_Security_Cheat_Sheet.html) mendasari pemisahan instruksi tepercaya dari konten situs dan penilaian hak proses. Tidak ada klaim eksploitasi.
