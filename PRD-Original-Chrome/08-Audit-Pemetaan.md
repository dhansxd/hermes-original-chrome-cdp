# 08 · Audit dan peta perombakan Original Chrome

> Arsip audit atau riset per revisi. Lihat [PRD](PRD.md) dan [status implementasi](04-Backlog.md#status-kode-0021130) untuk keadaan terbaru.

**Arsip.** Pembekuan R08 yang disebut di bawah hanya berlaku saat audit. Untuk pekerjaan sekarang gunakan [kontrak aktif](03-Kontrak.md) dan [keputusan R08](07-Apple-Passwords.md).

[PRD](PRD.md) · [Fondasi](01-Audit.md) · [Kontrak](03-Kontrak.md) · [Tugas](04-Backlog.md) · [Verifikasi](05-Verifikasi.md) · [Katalog](06-Katalog.md) · [Pelestarian lokal](arsip/07-Dialog-dan-CAPTCHA.md)

**Riwayat.** Untuk selisih perilaku pada `edcb9ed`, gunakan [audit 11](11-Audit-Perilaku.md) dan [indeks 12](12-Indeks-Perilaku.csv). Status berikut hanya berlaku pada revisi yang disebut.

**Kesimpulan awal pada `843c8f6`.** Kandidat memang keturunan Site Extensions. Selisih utama ada pada mesin yang dipanggil, kemampuan yang benar-benar dapat dijangkau Dyra, serta rancangan rahasia yang masih bergantung pada sebuah halaman. Penghapusan yang direncanakan hanya mengenai tambahan panel Telegram, bukan kemampuan Chrome. Lihat [audit jalur kode](09-Audit-Kode.md) dan [indeks per berkas, baris dan simbol](10-Indeks-Kode.csv).

**Lingkup audit.** Keputusan terbaru Dani, PRD dan lampirannya, riwayat Git lokal, jalur kode pada `original-chrome` di `843c8f6` serta bukti yang sudah dicatat. Ini audit statis dan pemetaan, bukan perubahan kode, pengujian ulang, penilaian keamanan menyeluruh atau persetujuan rilis. Nomor baris mengacu pada pohon kerja revisi tersebut, termasuk perubahan lokal di satu berkas uji. Nama berkas mesin tanpa direktori merujuk ke `original_engine/`. Tidak menggunakan isi kredensial.

## 1 · Keputusan yang memperbaiki arahan lama

| Keputusan Dani | Di mana arah sebelumnya menyimpang | Kontrak yang berlaku |
|---|---|---|
| “Pondasi … site extension” | Menyamakan asal cabang dengan kesetaraan semua kemampuan | Kode mesin boleh berubah. Perilaku Site Extensions dan penyempurnaan lokal tetap menjadi batas minimum di semua tahap. Bandingkan cakupan, otomatisasi, data, hasil dan kesinambungan koneksi CDP, bukan hanya nama paket, versi atau ID tab. R01, R03, R08. |
| “Browser use cli … apa adanya” | G1 memilih Harness langsung; adapter menjadikan sejumlah aksi khusus sebagai pintu utama | Browser Use CLI upstream utuh sebagai mesin, Site Extensions mengelola koneksi dan jendela, Hermes Main sebagai host. R02, R04. |
| “Sesuai pemakaian” | Pembelajaran hanya pada sebagian navigasi. Resep berhenti pada draf | Kontrol baru dipelajari ketika digunakan dan terbukti. Dyra boleh memperbaiki serta membuat dan memperbarui otomasi berulang. R05, R06. |
| “Wajib tanya” | Versi lama kontrak membolehkan penonaktifan otomatis | Tanya dan tunggu persetujuan sebelum menonaktifkan atau menghapus kontrol atau otomasi. Sasaran tidak cocok boleh dilewati pada percobaan itu saja. |
| “Browser bukan penentu” | Permintaan dan referensi penyimpanan selalu dikaitkan dengan tab atau asal situs | Rahasia jenis apa pun, sumber dan tujuan modular, dengan atau tanpa Chrome. R09, R10. |
| “Hal ambigu harus tanya” | Menganggap tujuan penyimpanan atau identitas dapat diturunkan dari konteks teknis | Satu pertanyaan singkat mengenai keputusan yang ambigu. Jangan mengulang pertanyaan bila Dani sudah menentukan. |
| “Bukan untuk memonitoring browser” (panel lama) | Perintah jarak jauh diterjemahkan menjadi pratinjau, daftar tab dan pengambilalihan Telegram | Perintah chat tetap cukup. Dua Mini App terpisah dan opsional: Kredensial dan Live Browser. Hanya jendela milik agent boleh dipantau dan diakses melalui Live Browser. R14 tetap ditarik; R15 adalah keputusan baru. |
| “Pakai pondasi lokal itu” | Acuan lama berhenti sebelum perubahan CAPTCHA terakhir; mencampur rencana uji dan pelestarian | Bekukan kedua jalur lokal beserta pemanggil. Tidak ada perubahan atau uji ulang. Bukti R08 tidak diperluas. |

## 2 · Asal kode dan kekuatan bukti

| Acuan | Hasil audit | Makna |
|---|---|---|
| `b445451` → `f923cc9` | Commit Site Extensions merupakan leluhur dalam riwayat, berjarak 5 commit. Ada 18 path berbeda, termasuk `chrome_captcha.py` yang ditambahkan lokal. | Pertahankan dua lapis fondasi. [Audit 01](01-Audit.md) mengarsipkan delta awal; itu bukan pembacaan baru instalasi harian. |
| `f923cc9` → `843c8f6` | Garis keturunan tersambung, 343 commit tambahan. 270 berkas berbeda, +52.521 / −133 baris. Ada 168 berkas uji, 43 dokumentasi, 34 dalam mesin, 10 skrip, 2 panduan skill dan 13 berkas di akar. | Bukan alasan menghapus cabang, mengulang dari nol atau mempertahankan seluruh tambahan tanpa menilai fungsinya. Jumlah baris bukan ukuran keberhasilan. |
| `1f7937e` → `843c8f6` | Selisih hanya lima dokumen `docs/prd-1.3/`: G4, G5, RELEASE, STATUS dan VERIFICATION. G5 mencatat 378/378 berkas pemasangan H3 pada pin pertama. | Bukti lama berlaku sesuai lingkupnya. Bukan bukti pemasangan atau hasil mesin CLI yang dituju. Perubahan lokal di `tests/telegram_phone_panel.py` (+18/−1) termasuk audit pohon kerja, bukan selisih antarkomit ataupun keputusan penghapusan. |
| R08 lokal | `native_auth.py` sama dengan `1443d01`. `chrome_captcha.py` sama dengan `f923cc9`. `verification.py` dan `tests/test_independent_captcha.py` sama dengan `9bca0dd`, sesudah `0132a8a`. | Catatan Google via Apple Passwords berhasil pada dispatcher H3 di `1443d01`. CAPTCHA: bukti kode, bukan penyelesaian gambar produksi. Kesamaan berkas saja tidak membuktikan jalur pemanggilan setara pada mesin lain. |

**Pemeriksaan yang dapat diulang secara baca saja.** Dalam repo: `git merge-base b445451 f923cc9`, `git merge-base f923cc9 843c8f6`, `git diff --numstat f923cc9 843c8f6` dan `git diff --name-only 1f7937e 843c8f6`. Untuk perbandingan berkas, gunakan `git diff --name-only` pada pasangan revisi dan path di tabel. Bukti operasi terdahulu berasal dari `docs/prd-1.3/G0.md` sampai `G6.md`, `STATUS.md`, `VERIFICATION.md` dan `RELEASE.md`. Tidak ada pengukuran runtime baru.

## 3 · Alur nyata dan alur sasaran

**Sekarang.** Hermes memilih provider dan alat. Pada jalur native, eksekutor Hermes tetap terlibat. Pada jalur mandiri, alat `original_chrome` memanggil implementasi plugin berbasis Harness langsung. Kedua fakta bisa benar sekaligus: jalurnya terpisah dari browser bawaan Hermes, tetapi bukan integrasi Browser Use CLI yang diminta.

**Sasaran web.** Perintah biasa → Hermes Main → provider dan alat plugin → pemilihan otomasi, kontrol atau DOM → Browser Use CLI resmi melalui relay Site Extensions → profil dan tab tugas pada Chrome asli → bukti hasil. Satu penulis per target. Registrasi provider saja tidak mengubah pelaksana `browser_exec`. Tidak menghapus kompatibilitas lama atau menghitungnya sebagai eksekusi mandiri.

**Sasaran rahasia.** Perintah Dani → pemilik dan profil Hermes yang sama → sumber, operasi dan tujuan yang jelas → pemakaian, penyimpanan atau tampilan privat → status tanpa nilai. Cabang browser terlibat hanya bila sumber atau tujuan yang diminta memang pada browser. Satu penyimpanan mandiri bukan sesi web kosong.

## 4 · Peta kode: mesin, Chrome dan paket

| Bagian | Bukti statis atau bukti lama | Disposisi untuk tahap berikut, bukan instruksi sekarang |
|---|---|---|
| Provider dan sesi | `plugin.yaml:25` masih mengawali dengan native. `plugin.py:419–469,1070,1217–1244` dan `independent_tool.py:362` memisahkan registrasi, pemilihan alat, pemilik, penulis dan hook sesi. | **Pertahankan** ID, pilihan perangkat, siklus sesi dan pencegahan penulis ganda. **Rombak** sambungan eksekutor, bukan Hermes Main. Uji kelak dari perintah biasa, bukan hanya panggilan fungsi. |
| Runtime | `standalone.py:18–42` → `task.py:45` membuat `Harness(python, session)` → `harness.py:105–106` menjalankan `browser_harness.daemon`. Lihat juga `distribution.py`, `wheels.json` dan `fixed.py:122–167`. G1 lama membandingkan `browser-use 1.0.12` dan `browser-harness 0.1.16` yang juga menjadi dependensi CLI pada versi itu. | **Gunakan ulang** pengelolaan artefak, versi, proses milik tugas dan pemulihan yang sesuai. **Rombak** titik eksekusi menjadi CLI upstream. Versi perbandingan bukan pin baru, izin instalasi atau izin pembaruan otomatis. |
| Kemampuan browser umum | `independent_tool.py:80–92` memuat 11 nama aksi tingkat atas, termasuk panel. `surfaces.py:292` merangkum kesiapan dan jumlah elemen. `router.py:60` dan `dom.py:171–225` membatasi jenis target dan aksi. | **Pulihkan jangkauan** baca isi, navigasi, gulir, pilih, isi, editor, submit, unggah dan unduh sesuai tugas. Daftar 11 aksi bukan 11 kemampuan CLI. Katalog membantu menemukan tindakan, bukan syarat menggunakan web. |
| Chrome mati, profil, perangkat | `startup.py`, `consent.py` dan `profile_rules.py` tetap; `standalone.py`, `relay.py` dan `profiles.py` memiliki perubahan lokal. `cdp_peers.py`, `setup_windows.py` dan `windows_chrome.py` merupakan bagian fondasi. | **Pertahankan** penanganan Chrome mati dan tanpa jendela, consent, pemilihan profil, koneksi asli, Mac dan Windows. Larangan meluncurkan Chrome dalam pengujian tidak menghapus perilaku produk. Windows dilewati, bukan lulus. |
| Jendela, tab dan tugas | `plugin.py`, `relay.py`, `task.py` dan `continuity.py` memuat pengikatan pemilik, tab dan siklus tugas. G5 menunjukkan dua tugas berbeda profil, bukan seluruh kasus subagent. | **Pertahankan** satu jendela utama per agent, tugas dan profil, banyak tab, jendela anak terkait, isolasi agent dan subagent, keep/resume, batal, stop dan pembersihan biasa milik tugas saja. Bedakan pemisahan jendela dari kewajiban membuat jendela baru. Buktikan dua sesi dengan tugas sama tetap terpisah, pemakaian B yang tersedia atas permintaan Dani saat A aktif, dan tidak ada koneksi ganda ke B. Bedakan penutupan terjadwal per jendela di bawah. Jangan mengubah setelan harian. |
| Perpindahan tab antaragent · R03 | `relay.py:382–386` membuka tab baru lewat tab induk. `relay.py:639–651` memeriksa jendela berdasarkan lokasi target. Keduanya bukan bukti pemindahan tab yang sudah ada. | **Belum terbukti:** pengembalian otomatis tab asli ke jendela utama pemiliknya melalui Browser Use CLI dan relay tanpa menganggap jendela agent lain sebagai miliknya. V08. |
| Minimize dinamis · R03 | `relay.py:639–651` sudah meneruskan pembacaan dan perubahan keadaan jendela milik sesi. Di Mac lokal `original_engine/native_surface.py:22–28,191–216` menolak keadaan `minimized` dan dapat menghasilkan `native_surface_unverified`. `harness.py:298–306` memeriksanya sebelum berbagai operasi, termasuk jalur `jobs.py:71–76`. | **Celah kandidat.** Perintah Dani dan keputusan otomatis per langkah perlu dibuktikan pada jendela yang sama, termasuk chatbot. Meminimalkan bukan menutup atau memindahkan tab. Jangan meniadakan pemeriksaan popup atau menyentuh R08. [Riset dan bukti lama](02-Riset.md#cdp-dan-jendela-chrome). |
| Kerja bersama · R03, R07 | `relay.py:38–48,475–478` menganggap halaman dengan `openerId` milik tugas dalam konteks sama sebagai anak tugas. `tests/popup_chrome.py:124–127,162` tidak membuktikan kasus klik manual yang mewarisi pembuka. `docs/examples/threads/automation.py:546–564` memeriksa perubahan draf khusus Threads. | **Risiko saat pembersihan biasa:** tab yang dibuka Dani dari tab tugas bisa menahan pekerjaan sebagai `child_pending` (`task.py:98–111`) atau ikut ditutup oleh `relay.py:51–69`. Pemeriksaan draf satu situs bukan bukti kerja bersama umum. |
| Tab ditutup · R03 | `harness.py:141–160` membedakan target hilang dari koneksi putus. `relay.py:226–258` dapat mencari halaman terkait yang tersisa. | **Belum terbukti:** membuka kembali tab yang masih diperlukan dan meneruskan pekerjaan persis di sana, bukan sekadar menemukan tab lain yang masih hidup. |
| Jendela tetap terbuka · R03 | Pada `b445451`, `plugin.py:389–390,492,794` sudah mengikat keep ke percakapan. Pada kandidat, `plugin.py:462–464,583–589,937–957` dan `task.py:164–180` membatasi daftar dan kelanjutan ke percakapan pemilik. `plugin.py:896–934` menangani perubahan sesi tertentu, bukan pengenalan Dani lintas kanal. | **Ada:** giliran baru dalam percakapan yang sama, termasuk ID tugas baru, sesuai bukti lama V09. `plugin.py:351–358,921–935,1224–1225` masih membersihkan sesi saat plugin dilepas atau sesi direset dan mengarahkan keep hanya atas permintaan. **Belum terbukti:** jendela bertahan melewati restart Hermes dan akses ke jendela manual hanya atas perintah Dani. V09 juga perlu membuktikan bahwa tugas aktif berlanjut otomatis setelah restart, crash atau pembaruan Hermes, bukan sekadar membuktikan bahwa Dyra mengenali kembali jendela. Belum terbukti pula bahwa Dyra memilih sendiri untuk mempertahankan jendela saat perlu langkah manual, mengakhiri giliran dan melanjutkan di tab semula setelah berjam-jam. **Belum ada pada jalur ini:** menemukan dan melanjutkan jendela tersimpan dari kanal lain untuk pemilik yang sama. |
| Batas waktu jendela · R03 | `plugin.py:950` menyimpan status `parked` tanpa durasi. `task.py:92–95,116–130` membedakan masa tunggu dari penyimpanan jendela. | **Celah:** waktu tunggu input bukan perintah tutup jendela sesuai durasi Dani. Belum terbukti bahwa hanya jendela dengan waktu yang habis ditutup beserta semua tab di dalamnya, tanpa menutup jendela lain milik agent yang sama. [Keputusan dan batasnya](03-Kontrak.md#kerja-bersama-dan-kelanjutan-jendela). |
| Popup dan editor | `task.py:98–111` dapat berhenti di `child_pending`; `dom.py:171–175` dan pemeriksaan permukaan dapat menahan aksi. G5 mencatat YouTube Studio di `dialog_pending` sebelum pemeriksaan editor. | **Gunakan ulang** deteksi, `decisions.py` dan kepemilikan. **Lengkapi** pembedaan modal tugas, editor yang dituju, notifikasi pasif dan jendela anak; tangani keputusan teratas, jangan klik di belakangnya. Status pending bukan penyelesaian. R08 tetap beku. |
| Paket dan data | `site_packages.py:345,419,490–563`, `package_lifecycle.py`, `site_reader.py`, `site_observer.py`, `site_model.py` dan `docs/examples/`. Pembacaan format 1/2 dan snapshot sudah ada. | **Pertahankan** instalasi, penemuan, versi, binding, pencabutan, pemulihan, pause dan histori. **Buktikan** penambahan serta pembaruan paket lewat jalur mandiri tanpa perubahan inti. Membaca katalog saja belum membuktikan ini. |
| Pengarah | `router.py:258–283` memerlukan kontrak baca dan untuk draf atau submit memeriksa scope pada kontrol. Nama otomasi contoh tidak sama dengan nama kontrol. `jobs.py:34,79–118` memeriksa kontrak spesifik. | **Gunakan ulang** penilaian maksud dan efek. **Rombak** ketergantungan yang membuat alur sah tak terjangkau hanya karena tidak ada kontrol senama. Jangan menyamakan kegagalan kontrak dengan ketiadaan kontrol. |
| Belajar dan merawat | `router.py:273,473` membatasi pembelajaran pada navigasi tanpa akun, paket kontrol atau alur cocok. `catalog.py:78–190,241–262` memiliki status, kandidat, pemulihan serta resep draf. | **Gunakan ulang** pencatatan minimal dan validasi. **Lengkapi** kontrol lain yang benar-benar dipakai, perbaikan serta pembuatan dan pembaruan otomasi. Status usang atau karantina tidak boleh menjadi penonaktifan diam-diam. Tanya sebelum menonaktifkan atau menghapus. |
| Otomasi, monitor situs dan chatbot | `jobs.py:79–118` mengirim account/target dan, secara bersyarat, name/profile_target. `job_worker.py:221` membentuk konteks langkah interaktif lebih sempit daripada `BoundJob:44–101`. `installed_steps.py` dan `model_port.py` menangani kebutuhan paket. | **Rombak sambungan** parameter dan konteks agar fungsi paket yang sama tetap dapat dijalankan sesuai mode yang didukung. **Pertahankan** job tanpa model, langkah dengan model bila dibutuhkan, chatbot dan pemantauan situs. Tidak menambahkan penjadwal kedua. |
| Jadwal dan efek | `site_runner.py:494`, `scripts/site_monitor_host.py:67`, `effects.py`, konteks job dan binding. | **Pertahankan** pekerjaan dan launcher lama, jadwal per profil, jeda, otorisasi yang sudah dipilih, rekonsiliasi setelah putus, tanpa pengiriman ulang efek yang belum jelas. Ini bukan panel Telegram. |

**Batas lintas berkas.** Nama berkas bukan batas perubahan. `fixed.py`, `harness.py` dan `task.py` juga dipakai pada jalur yang dibekukan. `dialog_events.py` dan `continuity.py` terkait penantian bukti. Pemetaan mesin tidak memberi izin menyunting pemanggil R08. Jika perubahan mesin mensyaratkan perubahan jalur tersebut, bagian yang bertabrakan tetap terbuka dan memerlukan keputusan Dani.

### Data yang harus tetap utuh

| Lingkup menurut G0 dan kode | Batas pelestarian |
|---|---|
| Profil dan perangkat Chrome, pemilihan provider, penyimpanan OS | Milik pengguna. Jangan salin profil, cookie atau isi pengelola sandi. Jangan menggeser pilihan bawaan untuk uji. |
| `sites/index.json`, direktori versi, `.jobs`, monitor dan kontrak operasi | Jaga asal situs, versi, digest, identitas instalasi, binding, cakupan per profil, status aktif dan jeda. Jangan menimpa data baru dengan contoh paket. |
| `catalog.sqlite3` dan `automations.sqlite3` | Katalog, resep dan kebijakan terpisah dari catatan efek, posisi monitor dan bukti hasil. Penghapusan kontrol bukan penghapusan efek yang belum pasti. Pemulihan tidak boleh kehilangan hasil sesudah snapshot. |
| `cron/jobs.json`, launcher dan referensi item | Pertahankan pemilik, jadwal dan pemetaan yang sudah ada; jangan menggandakan pemicu atau menghidupkan job yang dijeda. Referensi penyedia lama tidak boleh putus. |

Inventaris ini memetakan jenis data dari kode dan catatan G0, bukan pembacaan baru data pribadi, jumlah item aktif atau bukti pemulihan kandidat.

### Lima paket yang benar-benar terinventarisasi

| Paket | Kontrol / otomasi | Cakupan yang tercatat di G5 dan pembeda hasil |
|---|---|---|
| YouTube Studio 1.1 | 5 / 2 | Katalog terbaca. Dasbor memberi `no_dialog`; kasus editor lain tertahan. `siapkan_video` membutuhkan masukan video, bukan sekadar akun atau target. |
| Instagram 1.0 | 3 / 3 | Katalog terbaca. Bukan bukti akses editor, pemilihan berkas, draf atau penerbitan. |
| Facebook Reels 1.1 | 3 / 2 | Katalog terbaca pada origin terdaftar setelah peralihan hostname. Bukti profil paralel tidak membuktikan seluruh otomasi. |
| TikTok Studio 1.1 | 3 / 2 | Katalog terbaca. Catatan `account_required` dari pemeriksaan terdahulu bukan bukti editor siap. |
| Threads 7.5 | 8 / 9 | Katalog terbaca. `docs/examples/threads/automation.py:119–152,196` memakai `context.browser` dan `context.complete` untuk fungsi tertentu. Tidak semua ada dalam konteks langkah interaktif. |

**22 kontrol dan 18 otomasi** adalah inventaris deklarasi, bukan 40 aksi berhasil. Paket navigasi Threads format 1 tercatat terpisah. [Lampiran 06](06-Katalog.md) memuat nama dan batas tiap tindakan. OpenCLI, Browse.sh, Actionbook, Workflow Use, Stagehand dan Playwright di [riset 02](02-Riset.md) adalah sumber pola untuk katalog, pembelajaran, pencocokan dan pengujian, bukan mesin pengganti atau daftar dependensi untuk dipasang.

## 5 · Peta kode: rahasia dan antarmuka privat

**Koreksi Mini App setelah audit awal.** R09–R11, T24–T27 dan T29–T32: pisahkan pemilihan sumber dari tampilan. Penggunaan langsung tidak melewati Mini App jika sumber pilihan mencukupi. Bila Dani meminta interaksi privat, susun layar menurut kebutuhan, bukan satu templat untuk semua jenis. Lihat kontrak 03 §7, verifikasi V25–V32 dan V35 serta audit 09 §5 pada `7c0b817`. Tabel lokasi lama di bawah tetap mengacu `843c8f6`.

| Temuan | Mengapa belum memenuhi permintaan | Yang dipertahankan atau perlu dirombak nanti |
|---|---|---|
| `plugin.py:469–473`, `independent_tool.py:125–144,474–476`, `private.py:17–42` | `open_site_first` serta `Destination` mensyaratkan tugas, profil Chrome, target, dokumen dan origin HTTPS. “Simpan password” tanpa situs tidak cocok dengan kontrak ini. | **Pisahkan** operasi mandiri dari penggunaan pada halaman. Simpan atau lihat tidak membuat tab, profil, URL atau akun palsu. Validasi target tetap untuk operasi yang benar-benar menyentuh halaman. |
| `vault.py:42–78`, `private_session.py:367–388` | Referensi Keychain diturunkan dari pemilik, perangkat, profil, origin, tujuan, jenis dan konteks kolom. Signup dan login atau dua label kolom dapat menghasilkan referensi berbeda untuk item yang sama. | **Pertahankan** data dan kecocokan referensi lama. **Pisahkan** identitas item dari izin satu kali untuk tujuan baru. Penggunaan kembali pada login bukan izin mengirim ke target lain. |
| `channels.py:90–106` | Telegram juga mewajibkan `owner_id` yang dikonfigurasi plugin dan mencocokkannya dengan aktor DM; CLI, TUI dan Desktop memakai UID lokal. Kanal lain menuju `unsupported_channel`. Profil Hermes yang sama belum otomatis menghasilkan pemilik yang sama. | **Ikuti Hermes apa adanya.** Buktikan penggunaan lintas kanal tanpa membangun sistem identitas, penautan akun atau daftar izin kanal tersendiri di plugin. |
| `private_session.py:16–22` dan `647–750`, `task.py:385–398` | Kombinasi tujuan dan jenis terbatas; pemilihan kolom serta pemberitahuan perubahan nilai bukan kontrak penyelesaian semua formulir. | **Gunakan ulang** target, dokumen, akun dan pemeriksaan respons. **Lengkapi** jenis terbuka, form bertahap, signup → login, kode sekali pakai dan pemeriksaan hasil. Bedakan terisi, terkirim, diterima situs, tersimpan dan batal. |
| `vault.py`, `password_offer.py:1–15`, `native_surface.py` | Ada Keychain dan tawaran Google Save/Update. Keberhasilan Apple Passwords untuk kasus tertentu bukan bukti membaca, menampilkan atau menulis semua manager. | **Pertahankan** kemampuan native dan tawaran manager. **Tambahkan** penghubung modular untuk pilihan lokal, alat luar atau cloud. Bitwarden, KeePassXC dan 1Password adalah contoh sumber pilihan, bukan klaim dukungan atau instruksi memasang semuanya. |
| `receipt.py:1–5,37`, `receipt_log.py`, `independent_tool.py:434–464` | Ada penerimaan hasil dari sumber terikat dan pencatatan efek. Fungsi internal pada provider bukan kemampuan umum Dyra untuk memenuhi perintah mengambil hasil situs. | **Gunakan ulang** bukti hasil sekali tampil. **Lengkapi** akses dari perintah ke sumber dan tujuan privat pilihan. Jika penyimpanan gagal, jangan membuat kunci kedua. |
| `telegram_private.py:253–266`, `cards.py`, `private_ui.py:97–110`, `desktop_view.js` | Penyaji Telegram sudah mengirim tombol langsung. Formulir menawarkan pakai, simpan, pilih, kelola dan batal; `cards.py` hanya menangani status dan pembatalan. Bukan bukti operasi lihat atau simpan mandiri. G5 membuktikan pembukaan dan pembatalan di HP, bukan penyerahan nilai atau login. | **Pertahankan** DM pemilik, tombol, pembatalan, kedaluwarsa dan kelanjutan tugas. **Lengkapi** input dan tampilan dua arah tanpa panel. CLI dan Desktop juga harus mendukung pertukaran privat. |
| `docs/prd-1.3/G4.md` dan `G5.md` | Penanda peluncuran tercatat pada 16/16 pembukaan Chrome uji lama. Di Android, halaman kesalahan WebView saat layanan mati menampilkan parameter peluncuran sebelum skrip plugin. Yang mati layanan uji, bukan Mac. Cache WebView dan seluruh log belum diperiksa. | **V35 gagal.** Ini bukan temuan sandi bocor. T25 tetap mengikat. Jangan menghapus jejak, mengubah definisi penanda atau menyatakan penghapusan panel menyelesaikannya. |

### Alur yang perlu dibuktikan tanpa mencampur hasil

| Perintah Dani | Sumber → tujuan | Perlu Chrome? | Bukti pembeda |
|---|---|---|---|
| “Simpan password.” | Isian privat → penyimpanan pilihan | Tidak untuk penyimpanan mandiri | Jika tujuan belum jelas, tanya “Simpan di mana?”. Tepat satu item, tanpa CDP. Batal tidak menyimpan. |
| “Tunjukkan item itu.” | Penyedia → tampilan privat pemilik | Tidak untuk item mandiri | Nilai hanya di permukaan privat. Tidak ada login, salinan baru atau isi chat. |
| “Gunakan item dari alat ini untuk login.” | Penyedia atau alat → kolom atau pemakaian native di situs | Ya | Akun, situs dan hasil benar. Tidak memaksa salin ke penyimpanan plugin atau membuka Mini App bila sumber mencukupi. |
| “Daftar, sandinya aku isi.” | Input privat → situs; opsional simpan bila diminta | Ya | Kolom baru berbeda dari login. Perintah simpan terpisah dari hasil signup. Tugas melanjutkan otomatis. |
| “Ini butuh OTP.” | Isian privat SMS atau WhatsApp, TOTP yang dipilih atau email bila diminta → tantangan terkait | Jika untuk situs | Tantangan, akun, masa berlaku dan hasil benar. Bukan izin menyisir pesan lain. |
| “Tunjukkan hasil situs ini” atau “Simpan ke tempat ini.” | Situs → tampilan privat atau penyimpanan yang diminta | Ya, sebagai sumber | Pembuatan, tampilan dan simpan dilaporkan terpisah; hasil sekali tampil tidak dibuat ulang. |
| “Simpan dari alat A ke penyimpanan B.” | Penyedia → penyedia pilihan | Tidak bila keduanya mandiri | Tidak mewajibkan situs dan tidak menghapus sumber. Operasi yang tidak didukung dilaporkan, bukan diam-diam dialihkan. |
| Simpan dari Telegram lalu gunakan dari CLI, atau sebaliknya | Pemilik yang sama pada profil Hermes yang sama | Hanya untuk operasi web | Item yang sama dikenali lintas kanal, termasuk Desktop dan kanal Hermes lain. Izin dan nilai permintaan sementara tidak ikut dipakai ulang. |

## 6 · Batas penghapusan: hanya tambahan panel Telegram

**Arsip rencana pada `843c8f6`, bukan pembatasan Live Browser baru.** Lihat [urutan pemisahan](04-Backlog.md#rencana-penghapusan-panel-telegram). Kesalahan sebelumnya adalah menyamakan “aku bisa menyuruh Dyra saat jauh” dengan “aku mengendalikan tab lewat ponsel”. Sesudah koreksi terbaru, Dani juga dapat memilih Live Browser secara terpisah. Jangan mengembalikan panel atau izin lama.

| Bagian | Keluar dari lingkup produk | Tetap utuh |
|---|---|---|
| `independent_tool.py`, `channels.py:120,149–170` | Aksi monitor panel Telegram, pengumuman panel ketika menunggu atau setelah isian, petunjuk ambil alih | `wait_for`, pemeriksaan bukti, kelanjutan otomatis, batal dan stop tugas; monitor situs paket |
| `telegram_private.py`, `private_ui.py` dan `cards.py` | Pesan Pantau tab tugas, daftar tab, pratinjau, kontrol panel dan penerimaan perintah lama | Tombol langsung DM, pengikatan pemilik, isian dan tampilan privat, penolakan kartu lama |
| `panel.py`, `reading.py`, `preview.py` | Bagian yang hanya melayani tampilan atau kendali jarak jauh setelah semua pemakainya dipetakan | `preview.py:54` juga menyediakan `display_origin` bagi `task.py:513–515` dan `private_session.py:204–206`. `private_session.py:491–493` merujuk `private_checkpoint`. Jangan menghapus berkas secara utuh berdasarkan nama. |
| `task.py`, `private_session.py`, `continuity.py` | Hanya ketergantungan eksklusif pada pengembalian kendali panel | Kepemilikan, kelanjutan, privasi, target dan asal untuk `task.py:325,426`, pemulihan dan R08. Tidak boleh memutus pemanggilan tidak langsung. |
| Dokumen, pengujian dan `scripts/release_gate.py:9–10` | Persyaratan panel sebagai syarat rilis. Script masih menghitung 45 tugas dan 47 skenario. | Arsip hasil lama, semua pemeriksaan nonpanel, V35 dan bukti belum lengkap. Tidak menghapus data, mengubah berkas kerja pengguna atau menandai kasus ditarik sebagai lulus. |

**Sekalipun panel dihapus nanti**, mesin mandiri, penghubung kredensial, simpan dan lihat tanpa browser, serta privasi masih harus dibuktikan sendiri. Tidak ada penghapusan monitor situs, pekerjaan terjadwal, bantuan login atau kendali browser oleh Dyra.

## 7 · Peta seluruh persyaratan, tugas dan bukti

Kolom terakhir mencatat batas hasil dan pekerjaan yang masih diperlukan setelah ada perintah baru. Satu tugas dapat mendukung beberapa persyaratan. Angka menunjukkan ID lama yang dipertahankan, bukan persentase kemajuan.

| Kontrak | Tugas terkait | Verifikasi | Status dan bukti yang masih dibutuhkan |
|---|---|---|---|
| R01 · Provider | T01–T05, T08, T13 | V01, V03–V04 | Asal dan ID terbukti. Bedakan pendaftaran, pemilihan alat dan mesin yang dipanggil. Selaraskan panduan kandidat, bukan mengubah host. |
| R02 · Mesin | T06–T08, T10, T13, T36 | V02–V04, V36, V39 | **Belum sesuai.** Perbandingan lama bukan runtime CLI. Bukti isolasi, upgrade dan kompatibilitas harus sesuai CLI yang benar-benar digunakan. |
| R03 · Chrome asli | T07, T11–T13, T21 | V05–V10, V20–V21, V39 | Beberapa operasi dan profil terbukti pada kandidat lama. Kesetaraan seluruh siklus hidup dan subagent belum terbukti pada CLI. Minimize dinamis, pemulihan tab, jendela dan Chrome, kerja bersama, durasi dan kelanjutan lintas kanal dan pemulihan otomatis tugas aktif setelah Hermes kembali belum terbukti. Ada risiko kepemilikan berpindah sebelum penyambungan berhasil. Kemampuan startup awal tidak membuktikan kelanjutan tugas. V10 dilewati. |
| R04 · Akses web | T14–T16, T21 | V11–V14, V39 | Pengarah ada. Kelengkapan baca, formulir, berkas, editor serta kontrol paket pada situs asli belum terbukti. |
| R05 · Belajar | T17–T20 | V15–V20 | Kandidat dan draf ada. Masih perlu penambahan sesuai pemakaian, otomasi yang dapat dipakai ulang dan bukti persetujuan sebelum menonaktifkan atau menghapus. |
| R06 · Ekstensi situs | T14, T20–T23 | V18–V24, V39 | Inventaris nyata dan bukti terisolasi tersedia. Belum setara untuk parameter, konteks aksi, pemasangan mandiri dan seluruh fungsi paket. |
| R07 · Efek | T12, T16, T21–T22, T31, T43 | V08–V09, V14, V23–V24, V31, V44 | Mekanisme ada. Pastikan tidak ada penulis kedua, replay atau tindakan ganda lintas strategi, kanal, job dan pemulihan. |
| R08 · Akses akun | T13, T27–T28, T42 | V25–V28 | **Kedua jalur lokal dibekukan.** Bukti login Google terdahulu dan hasil kode CAPTCHA tetap terpisah. Login, signup, OTP dan pilihan sumber lainnya tidak otomatis lulus. |
| R09 · Kanal privat | T05, T09, T24, T29–T31, T43 | V29–V32, V35, V43–V44 | Bukti input mandiri dengan penanda bersifat terbatas. Belum membuktikan tampilan dinamis, beberapa kolom berbeda, tahap berikutnya, akses lintas jaringan tanpa VPN maupun konfigurasi modular Kredensial yang terpisah dari Live Browser. |
| R10 · Rahasia modular | T24, T26–T28, T29–T34 | V25–V27, V29–V35, V42 | Pertahankan Keychain dan operasi mandiri. Buktikan juga pemakaian langsung tiap sumber yang diminta tanpa formulir perantara, serta hasil situs dua arah. |
| R11 · Privasi | T09, T23–T25, T35 | V30, V34–V35 | **V35 gagal.** Bedakan penanda peluncuran dari nilai rahasia. Jangan uji rahasia asli pada jalur privat sebelum syarat terpenuhi. |
| R12 · Kelayakan | T01–T04, T36–T41 | V01–V04, V36–V40 | G5 ditahan. V38 lama mengukur pemilihan alat, bukan seluruh kemampuan. Berhenti sebelum T41 dan aktivasi harian. |
| R13 · Popup | T11, T13, T27, T31, T42–T43 | V07, V41–V44 | Bukti sebagian. Bedakan deteksi, keputusan yang tepat, hasil situs dan hasil simpan pada tujuan yang dipilih. |
| R14 · Ditarik | T44–T45 | V45–V47 | Panel Telegram saja. Perencanaan penghapusan bukan perubahan kode dan bukan kelulusan. |
| R15 · Live Browser opsional | T07, T11–T12, T25, T35, T39, T46–T47 | V08–V09, V35, V48–V50 | Tampilkan dan gunakan halaman Chrome asli hanya pada jendela serta tab milik agent. Mini App terpisah dari Kredensial. Akses lintas jaringan tanpa VPN serta dukungan opsional untuk Tailscale atau jaringan privat sejenis. Belum diimplementasikan atau diuji. |

**Hubungan dengan temuan dasar.** [Audit 01](01-Audit.md): A01–A03 dan A07 → R01–R04; A04–A06, A08–A11 dan A16 → R04–R07 serta R12; A12–A13 → R03, R07 dan R13; A14–A15 → R08–R11. [Katalog 06](06-Katalog.md): A17–A19 → R02, R04 dan R06. Tidak ada perubahan status otomatis atas temuan dasar.

## 8 · Rekonsiliasi checklist dan gerbang

**32 centang lama:** T01–T10, T12, T14–T24, T26, T30–T34, T36–T38, T43. Riwayat di `docs/prd-1.3/STATUS.md` dipertahankan. Untuk kontrak terkoreksi, [checklist 04](04-Backlog.md) mempertahankan hasil yang dapat digunakan langsung: T01, T02, T04, T14, T16, T22, T23. Ini inventaris, acuan atau komponen lama, bukan sertifikasi CLI. Tidak perlu mengulang bagian yang tidak terdampak.

| Asal kotak terbuka saat audit, sebelum G0 | ID | Arti |
|---|---|---|
| 11 memang terbuka sejak catatan lama | T11, T13, T25, T27–T29, T35, T39–T42 | Masih ada bagian yang belum selesai, bukti parsial, pengujian yang dilewati atau tahap yang belum diizinkan. |
| 8 terkait fondasi, mesin dan kompatibilitas | T03, T05–T10, T12 | Perlu membedakan bukti lama dari kontrak CLI, kanal dan siklus tugas yang dituju. |
| 6 terkait situs | T15, T17–T21 | Cakupan kemampuan umum, aturan belajar, resep aktif dan sambungan ke paket belum setara. |
| 8 terkait rahasia dan kendali tugas | T24, T26, T30–T34, T43 | Kontrak diperluas ke operasi mandiri, lintas kanal dan penyedia; penantian tugas harus terpisah dari panel. |
| 3 terkait bukti kandidat | T36–T38 | Kompatibilitas, pemulihan dan metrik harus ditautkan ke mesin yang dituju. |
| 2 tugas baru, bukan pembukaan ulang panel | T46–T47 | Galeri langsung, layar penuh dan interaksi di halaman tugas yang dipilih. Bukti baru diperlukan. |

**25 kotak dibuka kembali untuk menilai selisih**, bukan 25 implementasi yang dibuang. Baris bukti lama di repo dipertahankan. Sesudah audit, tugas penyelarasan kontrak G0 selesai. Lihat checklist 04 untuk status terkini.

| Catatan lama pada `843c8f6` | ID | Interpretasi setelah koreksi |
|---|---|---|
| 35 lulus dalam cakupan lama | V01–V09, V11–V24, V26, V30–V34, V36–V38, V41, V43–V44 | Pertahankan sebagai bukti terbatas menurut pin, lingkungan dan jalur. Contohnya V32 lama tidak membuktikan simpan mandiri; V33 lama tidak membuktikan hasil dari perintah biasa. |
| 6 parsial yang tetap aktif | V25, V27–V29, V39, V42 | Jangan memindahkan hasil satu skenario ke skenario lain. R08 tidak diuji ulang. |
| 3 parsial yang ditarik | V45–V47 | Arsip panel; tidak dihitung lulus atau menjadi syarat baru. |
| 2 terhalang | V10, V40 | Windows dilewati atas instruksi Dani. Rilis dan aktivasi belum selesai. |
| 1 gagal | V35 | Kegagalan tetap terbuka. Tidak diubah menjadi parsial atau dikeluarkan dari perhitungan. |

**14 persyaratan, 45 tugas dan 47 skenario aktif.** Dari 47 skenario lama, tiga ditarik. Tiga skenario baru untuk Live Browser belum diuji. Hasil lama tetap pada revisi masing-masing. Matriks dan pemeriksaan rilis di repo belum mencakup T46–T47 atau V48–V50; sinkronisasi implementasi belum dilakukan.

| Tahap | Titik lanjut sesuai keputusan, hanya setelah diminta |
|---|---|
| G0 · Acuan | Gunakan dua baseline dan tambahan lokal. Di repo, `AGENTS.md`, `PLAN.md`, `HANDOFF.md`, `README.md`, `skills/chrome-profiles/SKILL.md`, `skills/independent/chrome-profiles.md` serta catatan `docs/prd-1.3/` perlu dibedakan antara arahan aktif dan arsip. Tidak diedit dalam audit ini. |
| G1 · Mesin | Bukti pertama yang membedakan arah benar: Hermes Main → plugin → Browser Use CLI resmi → relay Site Extensions, tanpa eksekutor browser Hermes. Pemilihan produk sudah diputuskan. |
| G2 · Kesetaraan | Pertahankan profil, jendela termasuk minimize dan pemulihan sesuai kebutuhan, tab, popup, sesi, kelanjutan, subagent dan fungsi umum Chrome. Jangan menyentuh kedua jalur R08. |
| G3 · Situs | Buktikan paket lama, pengarah, pembelajaran dinamis, chatbot, kerja tanpa model dan dengan model, jadwal, persetujuan dan tanpa efek ganda. |
| G4 · Rahasia | Pisahkan panel dari tugas. Buktikan alur tanpa Chrome dan penggunaan browser, dua arah lintas penyedia dan kanal. Penanda dahulu sesuai T25 dan V35. |
| G5 · Kelayakan | Ukur hanya pada jalur yang benar. Jangan memindahkan bukti Harness ke CLI atau mengubah ambang. Pulihkan profil Hermes uji setelah rangkaian. |
| G6 · Harian | **Belum diizinkan.** Berhenti sebelum memasang, mengubah atau mengaktifkan plugin harian. |

**Metode kelak, bukan kegiatan audit ini.** Plugin melalui pengelola resmi di profil terpisah Hermes Main asli. Hanya Hermes Agent asli menguji situs nyata, hanya 9router → Flagship untuk model, Chrome Dani yang sudah berjalan dan login melalui CDP asli. Tidak meluncurkan Chrome baru, menyalin profil, mengganti target atau menguji Windows. Uji sosial menggunakan profil yang sudah ditunjuk Dani. Simpan atau lihat mandiri harus terbukti tanpa sesi browser. Ikuti [syarat dan ambang 05](05-Verifikasi.md).

## 9 · Koreksi dokumen sebelum implementasi

Tidak ada BRD terpisah dalam paket. Kebutuhan produk ada di PRD. Matriks bagian 7 menghubungkan kebutuhan dengan tugas dan verifikasi. Tabel ini menjelaskan kesalahan tafsir yang perlu dihindari saat membaca keduanya. Nomor baris dokumen lama merujuk pada salinan sebelum audit.

| Bagian diperiksa | Selisih atau risiko salah tafsir | Keputusan yang dicatat |
|---|---|---|
| PRD, baris 8, 16 dan 91 · R01–R02 | “Semua tambahan lokal” ikut mempertahankan panel. Kemandirian mesin dapat dibaca sebagai produk standalone kedua. | Pertahankan Site Extensions dan perubahan lokal yang diminta. CLI menjadi mesin, Hermes Main menjadi host. V02 mengukur isolasi, bukan izin membuat produk lain. |
| Kontrak 03, baris 30 dan 175 · R03, R07 | Lulus uji dianggap syarat menyalakan paralelisme. Masa berlaku input disamakan dengan lama jendela menunggu Dani. | Satu agent per jendela aktif, bukan per browser. Jendela tanpa durasi tetap terbuka. Bedakan tugas aktif yang pulih otomatis, jendela menganggur yang diminta kembali dan langkah manual yang menunggu instruksi. |
| Kontrak 03, baris 131 dan 138, katalog 06 · R04–R06 | Contoh tampilan dan jumlah pengamatan berisiko dijadikan aturan kaku. Draf saja bukan otomasi siap pakai. | Katalog tumbuh sesuai pemakaian. Kasus V15 dan V20 tetap diukur, bukan batas tetap untuk semua situs. Penonaktifan atau penghapusan tetap memerlukan persetujuan Dani. |
| Kontrak 03, baris 167–204, T29 dan T35 · R08–R11 | Tujuan dan kanal ambigu diselesaikan sendiri; tombol diminta dibuat ulang. Uji umum berisiko mencakup jalur beku. | Ikuti sumber, operasi, kanal serta tujuan pilihan. Tanyakan yang ambigu. Pertahankan tombol privat dan dua jalur lokal R08. V35 tetap gagal, bukan bukti kebocoran isi sandi. |
| Kontrak 03, baris 197, T42–T43, V44 · R13, R14 | Nama modul hasil riset seolah wajib dibuat; jeda tugas terikat ke panel. | Yang dinilai adalah penanganan popup, hasil tindakan dan kelanjutan tugas. Pemantauan situs serta siklus tugas bukan panel Telegram. Tidak ada persyaratan membangun alat kendali kedua. |
| T36–T41, verifikasi 05, baris 148–184 · R12 | Perbandingan bukti terbaca sebagai izin menguji metode lain, memakai profil salinan atau mengaktifkan layanan harian. | Pertahankan ukuran yang disetujui, pisahkan bukti lama dari kandidat dan izin uji dari syarat lulus. V10 dilewati. G5 tertahan. T41 dan pengamatan G6 menunggu instruksi terpisah. |
| Audit 01, riset 02, lampiran 07 dan peta 08–10 | Bukti terdahulu, usulan dan kode yang masih ada disamakan dengan persyaratan baru. | Arsip dan acuan lokal tetap utuh. Peta baru memisahkan fitur dasar, kesalahan, kebutuhan yang hilang dan bagian yang hanya diusulkan untuk dikeluarkan. Pemetaan bukan pelaksanaan. |
