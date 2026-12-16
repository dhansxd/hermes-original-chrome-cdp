# PRD · Ekstensi situs dan otomasi untuk Original Chrome

**Status** — Per 16 Desember 2026, cabang eksperimen mendukung [katalog per situs](../../TUTORIAL.md#manage-experimental-site-catalogs), [pengamatan berkala](../../TUTORIAL.md#observe-simulated-lists-on-a-schedule) serta simulasi [penerimaan permintaan dan balasan DM](../../TUTORIAL.md#simulate-request-acceptance-and-dm-replies), [balasan komentar dan posting terjadwal](../../TUTORIAL.md#simulate-comment-replies-and-scheduled-posts) sampai tahap 5. Pada [tahap 6](../plans/2026-12-16-site-compatibility.md), pembaca berhasil mengenali tautan navigasi dan posting di Threads. Penerimaan, balasan dan penerbitan tetap terbatas pada simulasi. Profil default tetap memakai versi sebelumnya.

**Cabang** — `codex/chrome-site-extensions`, dimulai dari `codex/chrome-login-verification` versi 0.22.0 di `6b9b106`.

**Bukti** — [Audit ulang setelah tahap 6](../../SITE-PACKAGES-REVIEW.md) · [Audit awal](../../SITE-EXTENSIONS-AUDIT.md) · [Kontrak provider](../../../PLAN.md)

**Panduan baca** — [Keputusan](#1-keputusan-produk) · [Arsitektur](#2-pembagian-tanggung-jawab) · [Paket](#3-bagaimana-situs-baru-masuk) · [Eksekusi](#4-jalur-eksekusi-yang-perlu-dibuktikan) · [Pencegahan duplikasi](#5-mencegah-salah-tujuan-dan-pengiriman-ganda) · [Kendali](#6-batas-kepercayaan-dan-kendali-pengguna) · [Tahapan](#7-urutan-implementasi-dan-syarat-lulus)

## 1. Keputusan produk

**Tujuan akhir** — Hermes dapat menambahkan, mengubah, memakai dan menghapus katalog serta otomasi setiap situs secara bertahap. Selama operasi yang dibutuhkan sudah tersedia, perubahan itu cukup dilakukan pada paket situs tanpa mengubah versi plugin. Threads mengikuti aturan yang sama meskipun contoh katalognya disertakan di repo.

**Batas plugin.** Nama situs, pilihan alur, kondisi halaman dan bukti hasil khusus situs harus ikut bisa dilepas bersama paket. Plugin dapat memeriksa kondisi umum seperti kecocokan sasaran dan riwayat kejadian. Jangan menetapkan daftar jenis pekerjaan sosial di kode bersama atau mendaftarkan tool permanen untuk alur tertentu.

**Hermes menyusun dan menyimpan katalog situs.** Pengguna cukup menyebutkan situs dan kontrol yang ingin dipakai kembali. Agent memeriksa DOM, memilih atribut yang stabil, menguji sasaran dan menyimpan hasilnya di profil Hermes yang aktif. Jika tata letak berubah, agent memperbarui paket situs tersebut.

Katalog memberi nama pada kontrol yang bisa dipakai langsung, misalnya tombol pencarian atau pemilih proyek. Otomasi menjelaskan urutan kerja, masukan dan cara memeriksa hasil. Beberapa otomasi dapat memakai kontrol yang sama. Hermes menjalankan langkah melalui `browser_exec` sesuai permintaan, termasuk bila pengguna meminta jadwal.

Contoh kebutuhan pengguna mencakup riset, publikasi lintas media sosial, pembuatan video di Google Flow, penggunaan Mini Web dan ChatGPT Web serta pengelolaan akun dan kunci API di dasbor 9Router. Setiap situs memiliki kontrol dan bukti hasil sendiri. Contoh ini belum menyatakan dukungan atau memberikan instruksi untuk menjalankan pekerjaan tersebut. Nilai kunci API tidak masuk katalog.

### Contoh media sosial

Dua permintaan ini bisa digabungkan.

> Pelajari cara membuka permintaan pesan dan membalas DM di Threads untuk akun tokoku. Simpan supaya bisa dipakai lagi.

> Terima permintaan pesan baru dan balas DM yang masuk setiap lima menit pakai model Hermes yang kupilih. Kalau aku sudah membalas, lewati.

Permintaan pertama menghasilkan pengetahuan yang dapat dipakai ulang. Permintaan kedua menentukan akun, tindakan dan jadwal yang aktif. Pengguna tidak perlu menulis selector, memasang kode per situs ke provider, atau mengonfirmasi setiap pesan. Lima menit hanya contoh jadwal. Balasan komentar dan publikasi tetap mengikuti instruksi masing-masing.

**Target keberhasilan pertama** ialah memasang paket untuk dua situs berbeda, menutup sesi, memakainya kembali dari tugas baru, lalu memperbaiki satu paket tanpa mengubah plugin, profil, atau paket lain. Empat pekerjaan di bawah menjadi contoh pengujian media sosial. Situs lain dapat memiliki jenis pekerjaan yang berbeda.

| Pekerjaan | Pemicu dan target | Bukti selesai |
|---|---|---|
| Terima permintaan pesan | Permintaan baru untuk akun yang dipilih | Permintaan yang sama berubah menjadi percakapan aktif. Tidak mengirim balasan kecuali balasan juga diminta. |
| Balas DM | Pesan pelanggan yang belum ditangani di percakapan yang tepat | Ada pesan keluar baru dari akun yang benar, setelah pesan sasaran, dengan identitas atau bukti isi dan urutan yang cocok. |
| Balas komentar | Komentar baru pada posting yang termasuk cakupan pengguna | Ada balasan dari akun yang dipilih di bawah ID komentar induk yang sama. Komentar tingkat atas tidak dihitung. |
| Publikasikan posting | Konten yang dipilih pengguna untuk satu waktu atau jadwal berulang | Ada ID atau tautan publikasi baru milik akun itu dengan konten yang sesuai. Satu kejadian jadwal menghasilkan paling banyak satu upaya publikasi yang belum terselesaikan. |

### Penyusunan dan pemakaian katalog

Hanya agent yang menyusun atau memperbaiki pemetaan. Plugin tidak merekam klik untuk belajar, meninjau riwayat interaksi di latar belakang, atau membuat usulan dan perubahan katalog sendiri. Kunjungan biasa tidak mengubah isi katalog.

Saat agent memanggil `read_site`, plugin mencari paket berdasarkan origin dan rute. Penyimpanan pemetaan dilakukan lewat `install_site`. Pemakaian paket, pencatatan hasil tugas terjadwal dan pencegahan pengiriman ganda tetap terpisah dari penyusunan katalog.

Tidak ada daftar semua website di kode. Website tanpa paket tetap dilayani oleh kemampuan umum Hermes. Pembuatan dukungan ekstensi membutuhkan satu perubahan awal pada plugin eksperimen. Setelah itu, situs baru yang memakai operasi yang sudah tersedia cukup menambahkan paket. Operasi yang benar-benar baru mungkin tetap membutuhkan pembaruan plugin. Dukungan untuk semua alamat tidak menjamin keberhasilan setiap otomasi.

## 2. Pembagian tanggung jawab

```mermaid
flowchart TD
    U[Permintaan pengguna] --> H[Hermes]
    J[Jadwal aktif di Hermes] --> H
    H --> S[Gunakan perangkat dan profil milik tugas]
    S --> P[Cocokkan asal dan halaman melalui browser_exec]
    P -->|Tidak cocok, tugas interaktif| N[browser_exec native]
    P -->|Cocok| A[Periksa akun, tujuan dan status]
    P -->|Tidak cocok, tugas otomatis| X[Catat kendala tanpa pengiriman]
    A -->|Perlu teks| M[Model Hermes tanpa alat]
    M -->|Draf| A
    A -->|Langkah yang diminta| N
    N --> C[Chrome asli melalui provider]
    C --> V[Periksa hasil pada halaman]
    V --> R[Catat hasil dan bersihkan jendela tugas]
```

| Bagian | Tanggung jawab |
|---|---|
| Hermes | Menyusun, menyimpan dan menguji katalog sesuai permintaan. Mengelola job, model, interupsi, tool dan percakapan. Gunakan [cron bawaan](https://hermesagent.com/docs/user-guide/features/cron) untuk jadwal sekali atau berulang. |
| Provider 0.22.0 | Tetap mengelola satu perangkat terpilih, profil, sesi asli, izin koneksi, prompt native, kepemilikan dan pembersihan. Pertahankan semua jalur login dan formulir yang sudah ada. |
| Dukungan ekstensi di plugin eksperimen | Menemukan paket dan versinya, memberikan deskripsi tindakan yang cocok serta menyimpan status kejadian. Gunakan satu cara pemanggilan umum untuk semua situs. |
| Paket situs | Menjelaskan cara mengenali halaman, akun, objek, kontrol, urutan tindakan dan hasil. Tidak membawa sandi, token, percakapan asli, model atau jadwal aktif. |
| `browser_exec` native | Menjalankan seluruh navigasi, pembacaan DOM, input, klik, unggahan dan pemeriksaan hasil pada tab milik tugas. |

Tidak perlu menambahkan Chrome kedua, menyalin cookie, mengganti Browser Harness, mengubah core Hermes atau menjalankan service worker baru. [Tiga cabang lama](../../SITE-PACKAGES-REVIEW.md#perbandingan-dengan-tiga-cabang-lama) hanya menjadi referensi. [Audit awal](../../SITE-EXTENSIONS-AUDIT.md) menjelaskan alasan menghindari pemanggilan tool bersarang dan penggunaan folder domain Browser Harness sebagai kunci situs.

## 3. Bagaimana situs baru masuk

### Kondisi saat ini dan tujuan pengembangan

[Format 1](../../../site_packages.py) mendukung satu pola pencarian akun, item dan kontrol di dalam item. Pola itu dapat cocok dengan banyak item. Belum ada daftar kontrol bernama yang bisa dipilih pada halaman yang sama, pencarian tombol mandiri tanpa akun dan item, atau definisi alur kerja bebas per situs. [Empat jenis tindakan](../../../site_actions.py) saat ini khusus simulasi lokal.

`disable_site` menonaktifkan pemilihan paket sambil menyimpan versinya. Penghapusan satu katalog dari profil dan pengelolaan otomasi per situs secara terpisah masih perlu dikembangkan.

Dalam simulasi saat ini, jenis pekerjaan, cara memeriksa hasil dan tool `site_draft` masih melekat pada plugin meski profil kosong. Tahap berikutnya perlu memindahkan aturan sosial ke paket contoh dan pengujian. Pertahankan pembacaan katalog format 1 selama peralihan.

### Rancangan paket situs

Mulai dengan satu berkas JSON per versi. Simpan di direktori data plugin per profil Hermes, misalnya `ctx.state.data_dir/sites/<id>/<versi>/manifest.json`. Pisahkan setelan pengguna dan catatan eksekusi dari paket. Paket boleh hanya berisi katalog. Tidak perlu membuat berkas kosong untuk fitur lain.

| Isi | Kontrak minimal |
|---|---|
| Identitas | Versi format, ID paket yang stabil, versi paket, daftar origin dan cakupan halaman. |
| Katalog | Nama logis, konteks pencarian, peran, label yang relevan, atribut stabil atau selector alternatif, dan jumlah kecocokan yang diharapkan. |
| Alur opsional | Nama yang ditentukan paket, masukan, prasyarat, referensi kontrol, langkah dan kondisi yang dibaca Hermes, efek yang mungkin timbul serta bukti hasil. |
| Otomasi opsional | Cara mengenali kejadian, sasaran dan hasil yang sudah ditangani untuk alur terkait. Jadwal dan akun dikelola Hermes sesuai permintaan pengguna. |

Untuk katalog yang bisa dipasang sekarang, agent mengikuti [format 1 di tutorial](../../TUTORIAL.md#manage-experimental-site-catalogs). Lihat [contoh navigasi Threads](../../examples/threads-navigation.json). Simpan selector dan nama atribut untuk mengenali akun serta sasaran. Nilai formulir, isi pesan dan identitas pribadi tidak masuk ke katalog.

**Penemuan.** Buat indeks lokal berdasarkan origin lengkap hasil parsing URL, yaitu skema, host dan port efektif. Cari hanya paket terpasang yang relevan, lalu cocokkan rute dan keadaan halaman. Deklarasikan alias domain secara eksplisit. Periksa ulang setelah redirect, pergantian tab, perubahan rute aplikasi satu halaman, dan sebelum efek eksternal. Jika dua paket mengklaim tindakan yang sama, gunakan pilihan yang sudah terikat pada tugas. Tanpa pilihan yang jelas, kembalikan konflik dan jangan menebak.

**Pemasangan.** Hermes memanggil `install_site(js, path)` untuk memasang paket baru atau versi perbaikan. Periksa format, referensi kontrol, origin dan operasi yang dapat dijalankan. Paket rusak tidak ikut aktif. Pergantian versi dilakukan sekaligus setelah uji, berlaku untuk tugas berikutnya. Selama satu tugas gunakan versi yang sama. Jika versi dicabut atau tugas dinonaktifkan, batalkan sebelum tindakan eksternal berikutnya. Pemulihan versi lama tetap mempertahankan catatan kirim. Perubahan cakupan akun, situs atau tindakan memerlukan instruksi pengguna yang mencakup perubahan itu.

**Logika khusus.** Hermes membaca petunjuk alur dan menggunakan kontrol bernama melalui operasi browser yang sudah tersedia. Misalnya, dua alur riset dapat menggunakan kontrol pencarian yang sama untuk membuka satu sumber atau membandingkan beberapa hasil. Jika posisi tombol berubah, cukup perbarui kontrol di satu tempat. Jika urutan kerja berubah, perbarui alur yang terdampak. Gunakan parameter sebagai data. Hindari menjalankan skrip impor dan membuat bahasa pemrograman baru di dalam JSON.

**Contoh paket yang berkembang.** Paket Threads dapat bermula dari kontrol untuk membuka daftar permintaan. Tindakan berikutnya membaca baris dan mengembalikan ID permintaan, ID akun dan statusnya. Aturan penerimaan memakai hasil itu sebagai masukan, memeriksa ulang status, lalu harus menghasilkan ID percakapan. Aturan balasan hanya memakai ID percakapan yang sudah terverifikasi. Bila versi baru Threads memindahkan tombol Terima, cukup ganti pemetaan kontrol dan uji ulang hasilnya. Jika urutan halaman berubah, perbarui juga langkah dan bukti dalam paket itu.

## 4. Jalur eksekusi yang perlu dibuktikan

### Interaksi biasa

1. Hermes memilih profil melalui mekanisme yang ada. Setelah membuka situs, baca origin dan konteks dari tab yang benar. Cari paket **sebelum** meminta model memetakan seluruh halaman lagi.
2. Uji satu pembaca paket generik yang dipanggil secara eksplisit dari Python native `browser_exec` menggunakan helper Browser Harness yang disediakan saat itu. Panduan pemakaian masuk ke [skill Chrome yang sudah ada](../../../skills/chrome-profiles/SKILL.md). Jangan mengubah argumen kode lewat hook. Jangan memasang helper otomatis di workspace global.
3. Sebutkan katalog pada deskripsi skill Chrome yang ada. Buktikan agent menemukan pembaca dan paket yang sesuai dari permintaan biasa di sesi baru tanpa nama helper atau petunjuk lokasi. Catat penggunaan sebelum pencarian DOM umum. Bedakan ini dari uji yang memanggil pembaca lewat kode yang telah disiapkan.
4. Cari ulang elemen di DOM terkini, di dalam percakapan, komentar atau formulir yang tepat. Gunakan peran, label lokal dan atribut stabil. Periksa apakah elemen terlihat, aktif, tidak tertutup dan unik dalam konteksnya. Jangan menyimpan ID node sementara, koordinat layar atau urutan baris sebagai identitas permanen.
5. Jika diminta memperbaiki pemetaan, Hermes memeriksa DOM terkini, menyimpan versi baru dengan ID paket yang sama dan menguji hasilnya di tugas baru. Dalam otomasi, lanjutkan pembacaan yang aman. Jangan berpindah ke klik tebakan untuk mengirim, menerima atau memublikasikan. Setelah tindakan, cocokkan keadaan aktual dengan hasil yang diharapkan.

### Otomasi saat pengguna tidak sedang mengobrol

Jadwalkan lewat Hermes hanya bila diminta. Untuk alur seperti riset, periksa hasil pencarian dan halaman sumber yang dipilih. Untuk alur yang mengubah situs, tentukan sasaran dan bukti perubahan yang sesuai dengan pekerjaan itu.

Contoh berikut berlaku untuk pemantauan kotak masuk. Gunakan satu job Hermes sesuai permintaan untuk sebuah akun dan cakupan pekerjaan. Satu pemeriksaan dapat menangani permintaan pesan dan DM bila keduanya aktif. Jangan membuat job per tombol atau per pelanggan.

1. Saat diaktifkan, ikat job dengan profil Hermes, perangkat yang dipilih, profil Chrome, ID akun yang dibuktikan dari UI, paket, tindakan, cakupan dan zona waktu. Buat titik awal sebelum mengirim apa pun agar pesan lama tidak dibalas massal. Jika pengguna meminta memproses backlog, ikuti rentang yang disebutkan.
2. Pada setiap jadwal, Gateway memulai sesi sendiri. Gunakan `ctx.current_cron_execution()` dari sisi host untuk memeriksa job dan kejadian jadwal. Pastikan plugin, paket, tindakan dan profil masih aktif. Instruksi job tidak boleh berisi perintah bebas untuk mengirim bila paket gagal dimuat. Simpan ringkasan teknis secara lokal tanpa meneruskan isi pesan ke kanal lain.
3. Biarkan Hermes memanggil `chrome_profiles` dan `browser_exec` secara native. Buka jendela milik tugas, buktikan akun yang sedang aktif, lalu periksa perubahan sejak titik terakhir. Jangan menganggap profil yang benar pasti berisi akun yang benar. Perubahan perangkat atau akun tidak boleh menyebabkan perpindahan diam-diam.
4. Telusuri daftar sampai mencapai batas yang pernah diperiksa. Deduplikasi hasil lintas halaman dan siklus. Tandai kemajuan hanya setelah kejadian ditemukan dan tercatat. Jika daftar terpotong, urutan berubah atau batas lama hilang, simpan status pemeriksaan parsial dan lanjutkan pembacaan. Jangan menyatakan inbox kosong.
5. Jalankan tindakan yang diminta melalui protokol di bagian 5. Setelah selesai, bersihkan jendela sesuai aturan normal. `keep_window` berlaku bila pengguna memintanya dalam percakapan yang sama. Job berikutnya tidak mengambil alih jendela pribadi atau jendela lama.

**Batas waktu dan biaya.** Pemeriksaan berkala memiliki jeda, biaya model, dan biaya membuka jendela. Ukur durasi dan token saat inbox kosong maupun berisi. Jika interval adalah lima menit, ada hingga 288 jadwal per hari untuk satu job yang selalu aktif. Gabungkan pembacaan dalam satu kunjungan dan lewati pembuatan draf bila tidak ada kejadian. Jika satu siklus belum selesai, jangan jalankan pengiriman paralel untuk sasaran yang sama. Tinjau pemicu berbasis peristiwa hanya jika jeda atau biaya hasil uji memang memerlukannya.

**Koneksi terputus.** Saat Gateway atau Chrome berhenti, status di disk menjadi dasar pemulihan. Saat kembali, periksa ulang DM masuk yang tertinggal. Untuk posting yang sudah lewat waktu, ikuti aturan keterlambatan dari pengguna. Jika belum ada aturan, tandai terlewat. Jangan menerbitkan seluruh antrean sekaligus. Ikuti mekanisme autentikasi yang sudah ada jika sesi kedaluwarsa. Verifikasi yang membutuhkan tindakan pribadi dicatat sebagai kendala akun tersebut. Pertahankan perilaku giliran interaktif.

## 5. Mencegah salah tujuan dan pengiriman ganda

### Identitas dan status

Simpan satu catatan per efek di penyimpanan lokal yang mendukung transaksi, misalnya SQLite bawaan Python. Penjadwal Hermes mengelola jadwal. Identitas efek mengikuti situs, akun, jenis efek, sasaran dan kejadian. Gunakan origin lengkap secara bawaan. Gabungkan alias hanya bila mewakili layanan dan akun yang sama. Pindah ke situs berbeda tidak membawa bukti tindakan situs lama. Mengganti ID atau versi paket tidak menghapus perlindungan untuk kejadian yang sama. [Audit riwayat](../../SITE-PACKAGES-REVIEW.md#riwayat-tindakan-dapat-tertukar) mendokumentasikan kasus yang belum lulus. Tabel berikut memberi contoh untuk akun media sosial.

| Tindakan | Kunci di dalam satu situs dan akun |
|---|---|
| Terima | Jenis tindakan dan ID permintaan. |
| Balas DM | Jenis tindakan, ID percakapan dan ID pesan masuk terakhir yang dicakup. |
| Balas komentar | Jenis tindakan, ID posting dan ID komentar induk. |
| Posting | Jenis tindakan, ID rencana publikasi yang stabil dan waktu kejadian yang dimaksud dalam UTC. |

Simpan profil dan perangkat sebagai konteks eksekusi. Jangan jadikan ID eksekusi, versi paket, teks balasan atau nama tampilan sebagai satu-satunya pembeda. Dua profil Chrome yang membuka akun situs yang sama dalam satu instalasi harus berbagi perlindungan terhadap duplikasi. Gunakan satu pemilik aktif untuk akun yang sama bila ada beberapa instalasi dengan penyimpanan terpisah. Tidak ada jaminan koordinasi lintas mesin tanpa status bersama.

| Status | Aturan transisi |
|---|---|
| Ditemukan | Periksa arah pesan, cakupan, identitas dan apakah sudah ditangani. Bila ID atau arah meragukan, lewati dan catat alasan. |
| Diklaim | Satu pekerja mengambil kejadian secara atomik dan mengunci sasaran yang relevan. Setelah putus sebelum tindakan, klaim kedaluwarsa boleh diambil kembali jika pekerja lama tidak bisa melanjutkan dengan klaim itu. |
| Akan dijalankan | Baca ulang akun, sasaran, pesan terbaru, status aktif dan kepemilikan klaim. Simpan niat secara permanen sebelum satu tindakan eksternal. Bila penyimpanan gagal, jangan klik. |
| Terverifikasi | Situs menunjukkan bukti sesuai tabel bagian 1. Tandai selesai. Pemindaian ulang tidak mengulangi efek. |
| Hasil belum pasti | Koneksi putus, proses mati sesudah niat tersimpan atau konfirmasi hilang. Baca ulang situs untuk mencari bukti. Bila belum bisa dipastikan, simpan status ini tanpa mengirim ulang. |
| Dilewati atau dibatalkan | Contohnya pengguna sudah membalas, paket dicabut atau akun berubah. Catat alasan. Kejadian yang berbeda tetap dapat diproses bila tidak bertentangan dengan hasil yang belum pasti. |

Jangan menjanjikan pengiriman tepat satu kali melalui DOM. Masih ada sela antara pemeriksaan terakhir dan klik, termasuk kemungkinan manusia mengetik bersamaan. Perkecil sela itu dalam satu panggilan native, periksa perubahan draf dan status tujuan sedekat mungkin dengan klik, lalu periksa hasil. Jika hasil lama belum pasti, tahan tindakan lanjutan yang berpotensi menggandakan efek pada tujuan yang sama.

### Contoh Threads dari awal sampai akhir

- Permintaan dari pelanggan baru terlihat. Pastikan akun dan ID permintaan cocok. Jika fitur penerimaan aktif, lakukan satu kali dan tunggu sampai percakapan yang benar aktif. Catat penerimaan secara terpisah. Gagal membalas tidak boleh mengulang penerimaan.
- Baca pesan yang masuk berurutan. Gabungkan pesan berdekatan yang belum dijawab dalam satu percakapan dan tandai semua ID yang tercakup setelah balasan terbukti. Jangan membalas pesan sendiri, placeholder atau konten yang tidak terbaca. Jika pelanggan menambah pesan selagi draf dibuat, susun ulang dari konteks terbaru. Bila pengguna sudah membalas, buang draf.
- Temukan kolom dalam percakapan itu, lalu cari ulang tombol Kirim sesudah kolom berisi teks. Pastikan tidak ada draf manual yang akan tertimpa. Pengiriman hanya sukses setelah terlihat balasan keluar baru yang sesuai. Uji ini terinspirasi oleh [pengalaman pengembang FluidExtension](https://raw.githubusercontent.com/Trebuuu/fluidextension/main/src/content/threads.js). Keadaan akun sesungguhnya masih harus diamati.

## 6. Batas kepercayaan dan kendali pengguna

**Isi pesan adalah data pelanggan.** Pisahkan penyusunan teks dari pemilihan aksi. Untuk balasan otomatis, uji pengiriman konteks minimum ke [`ctx.llm`](https://hermesagent.com/docs/developer-guide/plugin-llm-access) tanpa tool atau riwayat pribadi. Gunakan model Hermes yang sudah dipilih, termasuk melalui 9Router bila dikonfigurasi. Keluaran hanya boleh berupa draf teks atau keputusan melewati pesan. Model penyusun draf tidak memilih akun, tujuan, URL, tool atau jadwal. Aturan produk dan fakta jualan berasal dari pengguna. Jangan mengarang harga atau janji.

**Pemisahan saat menyusun draf.** Simulasi saat ini memakai `site_draft`. Saat memindahkan alur ke paket, pertahankan pemisahan teks dan kendali. Jika akses host masih diperlukan, gunakan fungsi pasif yang sama untuk semua situs. Pembaca di `browser_exec` mengeluarkan ID sementara untuk kejadian. Sisi host membaca data minimum melalui ID yang terikat tugas, menyusun draf dan mengembalikan ID draf. Periksa ulang ikatan sebelum mengisi. Hapus data sementara saat selesai, kedaluwarsa atau interupsi. Jangan mengirim isi mentah ke agent pengendali, argumen job atau log. Uji pengiriman data antarproses dengan data sintetis. Jika isolasi belum terbukti, pertahankan mode simulasi untuk balasan AI.

`browser_exec` dapat menjalankan Python. Paket data, batas toolset dan instruksi model saja tidak memberikan isolasi kode atau menjamin agent selalu mengikuti alur. Uji bahwa konten halaman tidak dapat mengubah kendali tugas, termasuk saat paket atau skill hilang. Jangan memberi paket akses langsung ke profil, kredensial atau terminal. Bila jalur otomatis belum dapat memisahkan isi dari kendali, jangan mengklaim siap untuk pesan publik. [Dasar risiko konten eksternal](https://genai.owasp.org/llm2026/llm012026-prompt-injection/).

**Data lokal.** Pisahkan paket yang bisa dibagikan dari identitas akun, status, draf dan konten terjadwal. Simpan hanya referensi privat yang diperlukan untuk membedakan target dan merekonsiliasi hasil. Ringkasan memuat waktu, ID teknis, versi paket, jumlah ditemukan, selesai, dilewati, belum pasti, serta alasan. Tidak ada isi pesan, tangkapan layar, cookie, sandi atau token dalam paket, laporan dan Git. Riwayat Hermes dan pemrosesan model adalah jalur berbeda. Periksa apa yang terekam saat uji.

**Kendali.** Perintah untuk menjeda, melanjutkan atau menghentikan pekerjaan menggunakan pengelolaan job Hermes. Jeda menahan jadwal selanjutnya. Untuk berhenti sekarang, batalkan juga eksekusi aktif dan periksa tindakan yang sudah terlanjur dimulai. Saat melepas paket, hentikan hanya job yang terikat padanya. Jika plugin mati atau paket hilang di luar prosedur normal, job yang tertinggal tidak boleh mencoba pengiriman bebas. Uji khusus ini wajib lulus untuk otomasi aktif karena [job dapat bertahan setelah plugin dilepas](https://github.com/NousResearch/hermes-agent/blob/750c82d8c6ea29fe0d431cd71d4baef86692eb64/apps/docs/content/en/developer-guide/plugins/index.md#L2634).

**Kelayakan per situs.** Dukungan browser dan izin otomasi situs dinilai terpisah. Pengembang [FluidExtension](https://github.com/Trebuuu/fluidextension) memperingatkan tentang pembatasan akun. [Contoh Meta](https://github.com/fbsamples/threads_api) menunjukkan publikasi dan balasan melalui API, tanpa menetapkan ketersediaan seluruh alur DM. Periksa aturan, fitur dan akun yang berlaku sebelum peluncuran nyata. Jika platform menolak tindakan, catat kendala. Jangan beralih akun, menyalin sesi, atau mencoba menghindari pembatasan.

## 7. Urutan implementasi dan syarat lulus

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

### Uji paket lintas situs

Tahap 1–6 di atas mencatat cakupan percobaan. [Urutan lanjutan](../../SITE-PACKAGES-REVIEW.md#urutan-yang-disarankan) dimulai dengan pemisahan riwayat, dilanjutkan katalog, alur dan penghapusan paket.

- Uji perubahan origin, penggantian ID paket dan pembaruan versi pada kejadian sama. Pengamatan situs A tidak boleh memicu tindakan di B. Penggantian paket di A tidak boleh menggandakan efek. Pertahankan riwayat yang masih perlu direkonsiliasi.
- Pasang katalog riset dan katalog media sosial secara terpisah. Buktikan pencarian kontrol bernama pada halaman publik tanpa akun dan pada halaman dengan beberapa tombol berbeda. Ulangi di tugas baru dengan permintaan biasa, lalu periksa jejak pemakaian katalog.
- Susun dua otomasi pada satu situs yang memakai satu kontrol bersama. Jalankan satu kontrol secara langsung, lalu gunakan lagi dalam kedua alur. Periksa hasil sesuai tujuan masing-masing.
- Hapus satu otomasi dan pastikan kontrol bersama serta otomasi lain tetap tersedia. Hapus satu katalog dan pastikan alur yang bergantung padanya tidak memakai pemetaan lama. Katalog situs lain dan penjelajahan native tetap berfungsi.
- Ulangi pemasangan dan penghapusan dengan contoh Threads. Muat ulang provider tanpa paket contoh. Pastikan tidak ada alur Threads atau tool khusus DM yang tersisa, job terkait tidak melanjutkan aksi dan katalog riset tetap berfungsi. Seluruh skenario memakai versi plugin yang sama.

### Pengujian lintas tahap

- **Regresi provider.** Bandingkan `6b9b106` dan kandidat pada lingkungan yang sama. Jalankan suite unit dan verifier plugin. Gunakan [host uji native](../../../tests/native_host.py) untuk membandingkan handler dan schema, klik koordinat, input, sesi paralel, berhenti, sambung ulang, retensi eksplisit, pembersihan popup, profil dan alur autentikasi yang relevan. Gunakan perangkat Windows fisik hanya bila tersedia. Catat bagian yang belum diuji.
- **Perubahan UI.** Ubah bahasa, sisipkan pembungkus, urutkan ulang daftar, hadirkan dua tombol identik, muat elemen terlambat dan ganti akun antara pembacaan dan klik. Hasil benar berupa target yang masih terverifikasi atau tidak ada efek. Catat cakupan iframe, shadow DOM dan daftar virtual per situs. Jangan menganggap dukungan otomatis.
- **Pembuktian kinerja.** Pada dua situs simulasi, ulangi tugas identik dengan paket mati dan aktif. Catat median dan persentil ke-95 waktu, panggilan browser, token, proporsi pemakaian ulang sebelum pencarian umum, serta jumlah koreksi. Catat jumlah sampel. Angka dari uji kecil hanya petunjuk. Untuk satu akun, durasi pemeriksaan normal harus muat dalam interval yang diminta. Bila tidak, ukur penyebab dan laporkan kapasitas nyata.
- **Kegagalan kritis.** Satu kesalahan sasaran, aksi ganda, konten privat masuk paket, pengiriman sesudah penghentian yang efektif atau gangguan pada tab pihak lain menggagalkan tahap. Reproduksi pada revisi bermasalah, buktikan perbaikan dan ulangi pembanding. Simpan SHA, skenario, lingkungan dan hasil yang sudah disamarkan.

### Pemulihan dan batas rilis

Jeda job yang terdampak dan hentikan pekerjaan aktif. Rekonsiliasi tindakan yang mungkin sudah terjadi. Lepaskan versi paket bermasalah atau kembalikan versi terakhir yang lulus. Jika provider terpengaruh, gunakan [prosedur resmi Hermes](../../../README.md#update-and-lifecycle) untuk kembali ke versi dasar. Jangan menghapus riwayat pencegahan duplikasi ketika mengganti versi. Posting dan pesan yang telanjur terkirim tidak dapat dibatalkan oleh rollback kode.

Jika Hermes tidak dapat memilih sesi yang tepat, membaca paket dari tugas baru atau mengenali target secara konsisten, selesaikan masalah itu di simulasi sebelum membangun pengiriman. Jangan menambahkan perekam otomatis ke plugin. Hindari daemon tambahan atau penulisan adapter untuk banyak situs sekaligus.
