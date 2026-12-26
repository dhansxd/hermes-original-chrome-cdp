# PRD 1.3 · 47 skenario

LULUS = bukti pada ruang lingkup skenario di bawah. PARSIAL = ada pengujian tetapi ada kriteria yang belum dibuktikan. TERHALANG = lingkungan atau otorisasi terpisah tidak tersedia. GAGAL = terdapat hasil negatif yang belum dipulihkan. Hanya LULUS yang dapat dihitung untuk rilis. Bukti tereduksi; tidak menyimpan log pengguna.

| ID | Status | Bukti dan batas |
|---|---|---|
| V01 | LULUS | [G0](G0.md) SHA, 18 path delta, 530 tes GitHub, 550 lokal; 550/550 nama tetap ada. |
| V02 | LULUS | standalone_lifecycle, catalog_chrome, jobs_chrome tanpa modul maupun environment Hermes, satu job kode tanpa model. |
| V03 | LULUS | [G5](G5.md) CLI resmi H3/H4 masing-masing 10/10 tahap, install, restart, update Git 548655d → aca4078, disable dan remove. Satu ID, 68 alat awal kembali, dua handler dan skema native utuh, data uji dan pilihan provider semula pulih. |
| V04 | PARSIAL | [G2](G2.md) 8/8 panduan sesuai mode. H1–H4: 168 aksi prematur dan 24 URL ditolak sebelum reservasi, kedua urutan pemilik diuji pada 12 sesi per arah. [G5](G5.md) H3: 9/9 kontrol tetap, hanya 1/9 usulan model 4B dan 0/9 usulan 0,6B memenuhi syarat navigasi minimal dengan katalog. Registri langsung 4B lulus dua mode, bukan bukti pemilihan konsisten. |
| V05 | PARSIAL | Google Chrome terpasang, direktori data sementara, startup dan pemeriksaan profil; launch/consent interaktif dan profil berakun tidak diuji. |
| V06 | LULUS | owned_engine 5 origin, 5 tab, 1 jendela, kembali tab kedua. standalone_lifecycle juga memeriksa aksi pertama new_tab tanpa sisa seed. |
| V07 | LULUS | [G2](G2.md) popup_chrome 3/3, dua origin HTTPS uji dan dua tugas. Per putaran: popup batal bukan sukses, satu login terverifikasi di induk, tab manual dalam jendela tugas selamat. Bukan penyedia akun eksternal. |
| V08 | LULUS | [G2](G2.md) H3/H4 × 4 pasang profil dalam satu proses Chrome headless per putaran. 24 tugas, 24 masukan serentak tepat, 32 inspeksi silang dan 16 konflik fokus ditolak. Perubahan akun sesudah bukti dan saat input masing-masing 8/8 ditolak. GUI dan akun nyata belum diuji. |
| V09 | LULUS | [G2](G2.md) H3/H4 keep dan Stop antarpercakapan. H1–H4: URL ditolak tidak membangunkan jendela tersimpan, penutupan relay saat registrasi kqueue teruji. Freeze nyata menahan, resume target sama setelah thaw; discard, restart worker dan relay putus tidak mengadopsi pengganti. |
| V10 | TERHALANG | Unit Windows tidak menggantikan SSH, reconnect dan cleanup perangkat nyata. |
| V11 | LULUS | [G3](G3.md) intent_chrome: 4 rute via act, 3 draf, 0 publikasi. Workflow submit yang terlalu luas tidak dijalankan. |
| V12 | LULUS | catalog_chrome kontrol berpindah → dom_repair, verifikasi hasil tanpa memulai ulang workflow. reuse_chrome mengubah DOM tepat sebelum pengiriman, 12 kasus, tanpa replay. |
| V13 | LULUS | catalog_chrome duplikat dan salah akun; variant_chrome menolak frame asing/ambigu; private_chrome konfirmasi dan label ganda, target hilang. |
| V14 | LULUS | [G3](G3.md) late_submit_chrome: client habis waktu setelah POST, pemeriksaan lintas tugas, bukti terlambat. Enam perubahan ditolak. Tepat satu POST di situs lokal. |
| V15 | LULUS | Kandidat pertama dan promosi dokumen berikutnya; 30/30 pemakaian ulang cocok, tanpa menyimpan nilai periode. |
| V16 | LULUS | [G3](G3.md) variant_layout dan variant_chrome: layout dan ikon, locale, SPA dalam dokumen yang sama, dua origin/rute, karantina duplikat, versi baik tetap aktif. |
| V17 | LULUS | test_catalog_router kebijakan pause/forget dan pencabutan saat perbaikan mendahului observasi lama, impor tidak aktif, data efek terpisah. Tidak merekam tab di luar tugas. |
| V18 | LULUS | Snapshot di test_catalog_router dan test_site_automation: update, revoke, hapus, instalasi ulang dan restore. |
| V19 | LULUS | Kedua format di jobs_chrome; digest, lookup tanpa import, restore dan paket baru di suite katalog. |
| V20 | LULUS | [G3](G3.md) intent_chrome tiga tugas, satu draf, nilai baru tanpa salinan atau jadwal. jobs_chrome jalur kode nol panggilan model. |
| V21 | LULUS | test_job_boundaries tiket tunggal dan pemilik; jobs_chrome satu pemanggilan model uji, nol pada jalur kode, outage ditahan. |
| V22 | LULUS | test_site_automation pilihan profil dan ganti akun; scheduled_main 8 kombinasi, pause dan ID penjadwalan tetap. |
| V23 | LULUS | test_site_automation menguji konkurensi binding dan akun; satu ledger lintas eksekutor. |
| V24 | LULUS | test_job_boundaries dan check_migration memutus proses di batas niat/aksi/hasil; tidak ada replay, revoke berlaku. |
| V25 | PARSIAL | private_outcome_chrome: sesi yang benar tidak membuka form, akun salah sebelum dan sesudah input ditolak. Google, Apple dan passkey belum diuji dengan akun nyata. |
| V26 | LULUS | [G4](G4.md) signup_chrome dua putaran × 14 kasus pada aplikasi uji HTTPS. Login/daftar bersebelahan, generator, dua langkah, konfirmasi dan auto-submit. Per putaran 5 hasil terverifikasi, 5 POST oleh situs, 0 submit plugin, 8 input ditolak, 1 error situs dan 2 pilihan simpan. |
| V27 | PARSIAL | Kolom OTP pada situs HTTPS uji. Terpisah: penerima uji formulir lokal hanya menerima OTP baru setelah berpindah tab; tenggat tidak diperpanjang. TOTP, SMS, email dan magic link akun nyata tidak diuji. |
| V28 | TERHALANG | Tidak ada perbandingan setara (a) macOS (b) CAPTCHA (c) verifikasi pengguna. Observasi hasil situs bukan pengganti pembuktian (a/b). |
| V29 | PARSIAL | [G4](G4.md) dispatcher Main, Chrome dan PTY di H1–H4. Tautan Desktop kedua ditolak, satu pemenang dari lima klaim serentak. Sepuluh hasil HTTPS lokal: lima kegagalan kanal, dua pembatalan, tiga tujuan berubah termasuk sebelum tampilan pertama. Belum ada perangkat Telegram di luar jaringan atau Desktop Hermes nyata. |
| V30 | LULUS | [G4](G4.md) salah pemilik, TTL, klaim ulang, akun berubah dan dokumen diganti pada URL sama ditolak. Konfirmasi lama dicabut saat formulir dibuka kembali, 5/5. Identitas uji sintetis. |
| V31 | LULUS | [G4](G4.md) 8 hasil di Chrome; batal, refresh, putus dan TTL. Tiga proses HTTPS dihentikan paksa; satu pengiriman saja, callback lama ditolak. Tidak meneruskan rahasia setelah restart. |
| V32 | LULUS | [G4](G4.md) keychain_chrome: Chrome HTTPS dan dua file Keychain macOS sementara, 5 jenis tanpa akun, 16 permintaan, 5 pemulihan, label lain utuh, 0 penanda terdeteksi. Pemisahan tujuan, workspace, perangkat dan file. Bukan Keychain pribadi. |
| V33 | LULUS | [G4](G4.md) Proyek uji HTTPS terpisah → file Keychain macOS → kolom yang terikat. Satu penyerahan terverifikasi, status/label/lokasi saja. Penghubung Main H1–H4: 9 penolakan per host. Bukan penyedia eksternal. |
| V34 | LULUS | [G4](G4.md) Lima niat proyek uji, lima penulisan, lima reload. Label bentrok, terkunci, tersamarkan dan koneksi hilang. 21 tes receipt; 8 kill terpisah dengan backend memori, 16 pemulihan dan nol penerbitan ulang. |
| V35 | PARSIAL | [G4](G4.md) 80 penanda input, 32 sesi formulir, 552 event observer, 48 percakapan dan 32 uji Undo/Redo serta penyimpanan di H1–H4. Sembilan tampilan lokal diperiksa visual. Terpisah: 12 inferensi lokal H3. Redo memulihkan input lama sebelum ea2756e. Nol temuan pada sampel sesudah perbaikan. Uji ulang b92bf2b: [G5](G5.md), 7 proses luput/tak tersedia pada matriks, 2 pada H3 terpisah. Crash, ekspor telemetry, data terkompresi, WebView, ekstensi dan native belum terukur penuh. |
| V36 | LULUS | [G2](G2.md) 13/13 tahap H4 ↔ H3 dan Harness .15 ↔ .16 di venv dan workspace yang sama. 12 pemakaian ulang, 0 replay atau anak tertinggal teramati. Dua interupsi publikasi, dependensi hilang, rebuild dan rollback. Instalasi plugin oleh pengelola dinilai di V03. |
| V37 | LULUS | 10 latihan interupsi menggunakan penyimpanan dan peluncur sementara serta uji scheduler terpisah. Ledger terbaru dipertahankan. |
| V38 | GAGAL | [G5](G5.md) p95 hangat dan reduksi enumerasi memenuhi ambang, 300/300 draf dibatalkan. H3: [0,6B](SELECTION-CURRENT-06.csv) 15/30, 0/30, 0/30; [4B](SELECTION-CURRENT-4B.csv) 29/30, 0/30, 0/30 (native campuran, mandiri browser, mandiri campuran). Parser 4B mengenali 27/30 pada masing-masing seri mandiri, bukan usulan sesuai daftar alat. [Eksperimen skema](SELECTION-WRAPPER-4B.csv) mencapai 27/30 dan 14/30 tetapi ditolak setelah dua regresi argumen. |
| V39 | PARSIAL | [G3](G3.md) Chrome asli terisolasi: example.com, 24 navigasi publik IANA termasuk 8 di bawah layar dan 12 pemakaian ulang, H3/H4. transfer_chrome unggah dan unduh lokal 1/1, isi cocok. Windows, paket harian, transfer eksternal, login ponsel dan proyek eksternal tidak diaktifkan. |
| V40 | TERHALANG | Keputusan G5 tahan. [G6](G6.md) membutuhkan izin aktivasi lain dan data observasi; keduanya tidak ada. |
| V41 | PARSIAL | [G4](G4.md): banner cookie, bukti dan lapisan di komponen web terbuka, iframe terkait dan bersarang, popup anak, dua modal HTML bertumpuk, dialog sejajar, notifikasi pasif dan dua konfirmasi JavaScript aktual saat tugas lain tetap berjalan. Notifikasi ditolak oleh Chrome headless. Pohon AppKit uji: 6 penolakan, 0 replay. Belum dialog izin Chrome berjendela. |
| V42 | TERHALANG | Tidak ada uji Save/Update Google, Apple atau ekstensi asli. Penyimpanan lokal bukan pengganti hasil provider. |
| V43 | LULUS | [G4](G4.md) H3/H4 dua tugas aktif dan Stop, batas 1–600 detik terpisah dari TTL, 26 tes OTP native/prompt per host termasuk tanpa kanal. Transport uji, bukan ponsel. |
| V44 | LULUS | test_continuity pause ketika penulis aktif, pending dibatalkan, callback ganda ditolak, stop final. continuity_chrome jeda melewati reload. |
| V45 | PARSIAL | [G4](G4.md) monitor H1–H4 dan example.com. Dua Chrome: UI 390×844, lima tab, dua tugas, popup, lima dokumen sensitif. Tab kendali dan sasaran tugas dibedakan. Tidak ada pratinjau iframe saat Jeda. Popover AppKit uji menghapus kanvas dan tombol. Bukan streaming piksel atau WebView ponsel. |
| V46 | PARSIAL | [G4](G4.md) Mini App pemilik tunggal: ekspansi Detail dan dua gulir di tab pilihan, tanpa klik HTML, pembelajaran atau perubahan sasaran. Satu gulir publik per H1–H4 melalui dispatcher; pengulangan ditolak. handoff_chrome: 10 penolakan Resume, 2 pengembalian sah. Belum ponsel atau interaksi umum. |
| V47 | PARSIAL | [G4](G4.md) putus jaringan saat kendali baca menghapus tampilan; sesudah 15,1 detik tetap Jeda dan perlu klaim baru. Tab hilang, sheet atau jendela ambigu menahan operasi. Stop final, token lama ditolak. Jeda biasa dengan iframe: dua Resume sah, 12 tertahan, tanpa izin Take Over. AX aplikasi uji terpisah, bukan dialog Chrome berjendela atau WebView ponsel. |
