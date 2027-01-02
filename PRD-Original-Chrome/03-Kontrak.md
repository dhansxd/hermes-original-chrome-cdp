# 03 · Kontrak perilaku

[PRD](PRD.md) · [Audit](01-Audit.md) · [Verifikasi](05-Verifikasi.md)

Berlaku sesuai batas [PRD 1.3.1](PRD.md). Pergantian mesin mengubah pelaksana, bukan perilaku yang sudah berfungsi. Pertahankan performa setiap kemampuan; bandingkan langkah yang sama dalam kondisi setara. Kemampuan lama yang hanya bisa dipakai lewat mesin bawaan Hermes belum setara di jalur mandiri. Angka atau nama yang dulu berstatus usulan tidak memberi wewenang mengubah persyaratan.

## 1 · Komponen dan batas tanggung jawab

| Komponen | Masukan dan keluaran | Tidak bertanggung jawab atas |
|---|---|---|
| Adapter Hermes | Identitas percakapan, tugas, turn, perintah, batal, pemicu jadwal, permintaan model opsional → status terstruktur | Mencari elemen, memilih jendela global, mengambil nilai privat |
| Pengelola runtime | Browser Use CLI resmi tanpa modifikasi kode, versi, proses, koneksi ke relay dan seluruh kemampuan CLI untuk Chrome milik tugas | Mengubah instalasi Hermes, memakai daemon Hermes atau mengunduh browser pengganti |
| Pengelola sesi + relay | Profil, perangkat, pemilik dan target → koneksi terbatas ke pekerjaan | Memilih akun berdasarkan tab terdepan |
| Pengarah tindakan | Tujuan, target, batas efek, kondisi keberhasilan → satu strategi dan bukti | Menentukan izin hanya dari teks situs |
| Katalog | Konteks tereduksi → daftar kontrol, otomasi dan versi sesuai konteks | Menyimpan data form, isi halaman atau keputusan rahasia |
| Pelaksana tugas | Langkah dan batas waktu → hasil terverifikasi, menunggu atau tertahan | Menganggap klik atau respons sukses transport sebagai sukses bisnis |
| Layanan privat | Pemilik, profil Hermes, operasi dan penyedia yang dipilih → antarmuka privat, pemakaian atau referensi item | Mewajibkan situs, membatasi jenis rahasia atau mengirim nilai ke hasil alat, Python generik atau model |

**Akses CLI tanpa paket.** Untuk tindakan yang belum dicakup, `original_chrome` dapat meneruskan `act` dengan `intent.cli` tanpa nama tindakan buatan atau kecocokan `read_controls`. Gunakan `capabilities` untuk memeriksa fungsi dan parameter bila perlu. Membaca identitas tab tidak memerlukan DOM. Bila tugas menyebut asal situs, tetap cocokkan asal tersebut. Akses langsung melalui jalur yang sama bukan penulis kedua.

**Kontrak inti:** import dan eksekusi mandiri tidak menyentuh modul Hermes. Direktori data, workspace, waktu, identitas eksekusi, pembatalan, pemicu jadwal dan port model masuk secara eksplisit. Tidak ada penemuan berkala yang menyalin konfigurasi pribadi Hermes. Adapter boleh memetakan struktur data lama secara kompatibel. Ruang kerja satu profil Hermes tidak otomatis dibagikan ke profil Hermes lain. Adapter Hermes hanya menjembatani kemampuan publik host. Integrasi Browser Use CLI bukan pemanggilan langsung dependensi Harness. Identitas proses, target dan eksekutor sebenarnya harus dapat dibedakan dari status registrasi provider.

**Satu plugin, versi terpisah.** Hermes Main, plugin Original Chrome, Browser Use CLI beserta dependensinya, Peekaboo CLI dan tiap paket situs atau aplikasi Chrome memiliki siklus pembaruan sendiri. Untuk versi yang kompatibel, memperbarui atau memulihkan satu komponen tidak memerlukan perubahan kode, berkas distribusi atau instalasi ulang komponen lain. Pembaruan plugin mempertahankan mesin yang dipilih, paket situs, data, profil, jadwal dan status jeda.

**Pembaruan mesin atas perintah.** Dani bisa meminta rilis resmi terbaru atau versi tertentu dari upstream. Pengelola mesin memeriksa kompatibilitas, ketersediaan distribusi, integritas artefak, izin, lisensi dan ketersediaan rollback. Versi aktif dan dependensi persisnya dicatat di data runtime terpisah dari distribusi plugin. Tidak perlu menyunting atau menukar `wheels.json` bawaan plugin, termasuk saat rollback. Jika rilis tidak kompatibel atau instalasi terputus, laporkan penyebab dan tahap terakhir; versi yang berfungsi tetap tersedia. Jangan mengubah interpreter Hermes, mengganti versi atau jalur eksekusi sendiri, atau mengambil daemon milik pengguna atau proses lain karena namanya sama.

## 2 · Identitas, window dan lifecycle

Identitas untuk tugas browser saja: ruang kerja → pemilik percakapan → tugas → perangkat dan profil → sesi → jendela → target → dokumen. Giliran, sesi dan kanal asal bukan identitas permanen jendela yang dipertahankan. Satu permintaan eksternal ulang dikenali sebagai kelanjutan tugas yang sama atau ditolak jika tidak cocok.

- Di Mac, gunakan Google Chrome asli, profil yang dipilih dan endpoint CDP milik proses itu. Bedakan sambungan putus dari proses yang benar-benar berhenti. Jika CDP putus di luar perintah Dani dan Chrome masih hidup, pulihkan koneksi ke proses itu tanpa meluncurkan Chrome kedua. Jika Chrome berhenti saat tugas aktif, ikuti pemulihan otomatis di bawah. Tidak ada direktori data uji Chrome.
- Satu jendela utama per tugas pada satu profil, di instance yang sama. Gunakan beberapa tab untuk bagian berbeda dari satu tugas. Untuk tugas baru, ikuti pilihan jendela di bawah. Kembali ke tab yang sama jika melanjutkan editor, login atau hasil sebelumnya; jangan memakai indeks tab.
- Popup dan tab anak harus terhubung ke sumber yang diketahui. Saat asosiasi tidak jelas, inventaris ulang tanpa merebut tab. Jendela pop-up yang menutup sendiri bukan bukti login.
- Paling banyak satu agent terhubung ke satu jendela pada satu waktu, termasuk bila targetnya berbeda. Dani tetap boleh memakai jendela itu bersama agent. Fokus OS dan pemilih native dikoordinasikan lintas tugas. Agent yang bekerja paralel tetap memakai jendela masing-masing. V08 adalah syarat pembuktian, bukan sakelar untuk menonaktifkan kemampuan lama. Sebelum tindakan terkait akun, periksa akun aktif pada tab tujuan. Jika sesi berubah, ikuti keadaan terbaru. Jika akun tujuan belum pasti, jangan bertindak atas asumsi lama.
- Jika tab membeku, cek kesiapan dan tujuan pada target asli. Fokus sementara hanya saat dibutuhkan. Kembalikan fokus bila pengguna belum berpindah. Jika dokumen diganti, buang referensi lama dan resolusi ulang. Jika tab hilang, jangan pindah diam-diam ke tab lain.
- Pada pembersihan biasa setelah selesai atau batal, bersihkan hanya tab tugas dan anak yang terbukti miliknya, bukan tab pengguna. Bedakan akhir balasan, akhir tugas, `keep_window` dan waktu penutupan yang ditetapkan untuk jendela tertentu. Jika Dyra mempertahankan jendela untuk langkah manual, akhir giliran tidak memicu pembersihan. Jangan membuka kembali pekerjaan yang sudah selesai.

**Siklus tugas:** dibuat → aktif → menunggu input / menunggu verifikasi / memeriksa hasil → selesai. Cabang lain: tertahan karena bukti belum cukup, dibatalkan, kehilangan target, kedaluwarsa. Jika tab yang masih diperlukan ditutup, jendela tugas ditutup atau Chrome berhenti saat Dyra aktif bekerja, tugas masuk tahap pemulihan otomatis, bukan pembatalan. Stop atau Batal tetap berlaku selama pemulihan dan mengalahkan callback yang terlambat. Urutan pemulihan: validasi pemilik, cek proses/perangkat/profil, cocokkan target dan dokumen, cek akun, rekonsiliasi efek, baru lanjut. Jika proses mati, nilai sementara tidak dipulihkan dari disk.

### Koneksi CDP dan hak kendali

**Tiga keadaan berbeda.** Bedakan jendela yang terbuka, koneksi CDP yang hidup dan hak agent untuk mengendalikan jendela. Ukur ketiganya secara terpisah. Yang harus bertahan adalah koneksi WebSocket dari relay Site Extensions ke Chrome asli. Pergantian klien Browser Use CLI, sesi target, giliran atau kanal tidak mengharuskan koneksi itu ditutup.

**Koneksi sehat.** Pada jendela manual, gunakan kembali koneksi saat mencari tab, memilihnya dan mulai bekerja. Pemeriksaan ulang tab tidak perlu sambungan baru. Gunakan sambungan yang sama sepanjang pekerjaan dan selama jendela agent dipertahankan, dengan atau tanpa hitung mundur. Jangan buka koneksi sementara atau putus lalu minta izin lagi hanya untuk melihat status, melihat daftar jendela, melanjutkan tugas atau menjalankan tenggat. Tanpa durasi, tidak ada pemutusan karena waktu diam. Selesai membalas, berpindah fokus, minimize, penggunaan manual atau ambil alih oleh Dani bukan perintah putus.

**Kendali.** Saat jendela menganggur, lepaskan hak menulis agent sebelumnya tanpa menutup CDP. Melihat daftar jendela tidak mengambil kendali. Atas permintaan Dani, agent dari sesi atau kanal lain dapat melanjutkan pada sambungan yang sama setelah mencocokkan pemilik, profil, jendela, tab dan keadaan aktual. Satu agent aktif per jendela, termasuk subagent. Menunggu dalam tugas aktif bukan menganggur.

**Putus tak terduga.** Bila CDP terputus tanpa perintah eksplisit, termasuk akibat klik tidak sengaja, pulihkan otomatis melalui mekanisme izin Chrome yang sudah ada. Jangan menunggu perintah berikutnya. Jika Hermes berganti proses, pertahankan sambungan yang masih hidup; jika benar-benar hilang, pulihkan segera saat memungkinkan. Verifikasi ulang sasaran, dokumen, akun bila relevan, dan hasil terakhir. Pekerjaan aktif berlanjut tanpa mengulang efek; jendela menganggur tetap menganggur dan langkah manual tetap menunggu bila belum selesai. Jika sambungan belum berhasil, jangan mengaku tersambung atau berpindah target.

**Perintah dan penutupan.** Selama jendela agent dipertahankan, putuskan CDP dengan sengaja hanya atas perintah eksplisit Dani. Jangan otomatis menyambung kembali setelah perintah itu. Memutus CDP bukan perintah menutup jendela; Stop atau Batal menghentikan pekerjaan dan bukan perintah memutus CDP jendela yang tetap dipertahankan. Jika jendela benar-benar ditutup, ikuti aturan tugas aktif, penutupan saat menganggur dan tenggat di bawah. Jangan memutus koneksi jendela lain.

### Jendela tugas dinamis

**Tujuan R03:** pertahankan pekerjaan dan sesi login asli saat tampilan jendela berubah. Pada tugas langsung, monitor, chatbot dan otomasi terjadwal, Dyra menilai kebutuhan langkah yang sedang dijalankan. Tidak ada aturan tetap berdasarkan nama situs, jenis tugas, atau siapa yang mengubah jendela. Kemampuan bekerja saat diminimalkan bukan kewajiban untuk meminimalkan.

| Situasi | Perilaku yang diminta |
|---|---|
| Dani meminta minimize atau tampilkan | Identifikasi jendela tugas yang dimaksud. Jika ambigu, tanyakan yang mana. Ubah hanya jendela itu dan pastikan hasilnya. Jika sudah sesuai, tidak perlu mengubahnya lagi. |
| Dyra memilih tampilan | Jendela boleh terlihat, berada di latar belakang tanpa fokus, atau diminimalkan. Pilih sesuai pekerjaan saat itu dengan gangguan sekecil mungkin terhadap layar Dani. |
| Dani meminimalkan sendiri, sengaja atau tidak, atau meminta Dyra melakukannya | Lanjutkan tugas yang sama. Minimize bukan pembatalan, jeda, atau larangan memulihkan jendela. Pertahankan profil, tab, akun, sesi login dan progres tanpa menyalin cookie. |
| Langkah tidak berjalan karena jendela diminimalkan | Begitu kebutuhan tampilan diketahui, Dyra otomatis memulihkan jendela tugas yang sama, termasuk setelah minimize manual. Tidak perlu bertanya atau menunggu perintah kedua. Ambil fokus hanya jika diperlukan. Periksa target dan hasil aksi terakhir, lalu lanjutkan dari langkah yang belum selesai tanpa mengulang efek. |
| Kebutuhan langkah berubah | Nilai kembali sesuai keadaan. Tidak wajib meminimalkan kembali setelah pemulihan, tidak wajib tetap terbuka, dan tidak perlu berganti tampilan bila tidak ada kebutuhan. |
| Dani mengubah tampilan lagi | Ikuti perubahan terbaru tanpa menganggapnya sebagai aturan permanen. Jangan membuat jendela berulang kali muncul dan menghilang untuk langkah yang sama. |
| Jendela ditutup saat Dyra aktif bekerja, di luar hitung mundur, Chrome masih hidup | Walaupun Dani menutupnya sendiri, Dyra otomatis membuka kembali jendela tugas pada proses dan profil yang sama. Pulihkan tab yang diperlukan untuk melanjutkan pekerjaan. Jangan mengambil alih jendela pribadi atau menduplikasi jendela tugas yang sudah dipulihkan. |
| Google Chrome keluar atau mati saat tugas aktif | Termasuk bila Dani memilih Quit. Dyra otomatis menjalankan kembali Google Chrome asli pada perangkat dan profil yang sama, menyambung ke endpoint CDP milik proses baru dan memulihkan pekerjaan tanpa perintah lanjutan. Bila beberapa tugas terdampak, gunakan satu proses Chrome yang dipulihkan dan pertahankan kepemilikan jendela tiap tugas. |
| Satu tab tugas ditutup saat jendela masih ada | Bedakan tab benar-benar hilang dari pindah fokus, navigasi atau CDP putus. Jika pekerjaan pada tab itu belum lengkap, buka kembali otomatis di jendela tugas yang sama dan lanjutkan dari progres terverifikasi. Jangan mengganti tab lain atau membuka ulang tab yang sudah selesai. |

**Lanjut dari progres terakhir.** Pertahankan identitas tugas, bukan ID proses atau tab yang sudah hilang. Cocokkan kembali profil asli, akun, target dan dokumen. Gunakan sesi login pada profil tersebut tanpa menyalin cookie atau profil. Periksa hasil tindakan terakhir di situs sebelum melanjutkan. Bila pengiriman sudah berhasil, jangan ulangi; bila hasil belum pasti, ikuti aturan pencegahan aksi ganda. Pemulihan jendela tidak menghidupkan kembali izin atau input privat yang kedaluwarsa. Untuk R08, pastikan kelanjutan tidak memerlukan pengulangan langkah yang sudah berhasil.

**Menilai hasil.** Status jendela, visibilitas dokumen, fokus OS dan kemajuan situs adalah hal berbeda. Baca keadaan jendela yang terikat pada tab tugas, lalu konfirmasi lagi sesudah perubahan. Jangan menyimpulkan jendela diminimalkan hanya dari tab tersembunyi, waktu tunggu atau tidak adanya pesan. Jangan menyimpulkan berhasil hanya karena koneksi CDP masih hidup atau perintah sudah diterima.

**Contoh chatbot.** Saat diminimalkan, verifikasi bahwa perubahan percakapan benar-benar terbaca. Jika editor balasan memerlukan tampilan, Dyra otomatis memulihkan jendela itu. Sesudahnya, chatbot bisa tetap berjalan dengan jendela terlihat maupun diminimalkan. Bila Dani meminimalkan saat pengiriman, cek hasil pada percakapan asal sebelum tindakan lain. Jangan mengirim dua kali. Ini tidak memberi izin mengirim pesan baru atau mengaktifkan jadwal.

**Batas perubahan tampilan.** Hanya jendela tugas. Jangan mengganggu tab pribadi, fokus aplikasi Dani atau tugas lain. Tetap satu penulis per target; pertahankan pemeriksaan popup, privasi dan kemampuan R08. Keadaan diminimalkan tidak membuktikan ada atau tidaknya dialog. Koneksi CDP tanpa membuat jendela baru dibedakan dari operasi situs tanpa jendela; yang kedua masih [temuan riset](02-Riset.md#cdp-dan-jendela-chrome), bukan penggantian arsitektur.

### Kerja bersama dan kelanjutan jendela

**Siapa yang bekerja?** Identitas agent, tugas, sesi asal, perangkat, profil, jendela dan tab tidak berubah hanya karena Dani memindahkan fokus. Setiap agent dan subagent yang bekerja paralel memiliki jendela dan tab sendiri. Dani boleh menggunakan tab lain, membuka tab pribadi di jendela tugas, atau mengerjakan langkah langsung di tab Dyra. Ini bukan pengambilalihan, pembatalan, atau alasan memutus koneksi.

**Apa yang berubah?** Tepat sebelum tindakan, termasuk setelah jeda model, cocokkan kembali sasaran dan hasil langkah dengan keadaan situs saat itu. Periksa juga perubahan dalam dokumen yang sama tanpa pergantian URL. Jika hasil sudah tercapai, lewati langkah itu meski Dani belum memberi tahu. Jika baru sebagian, pertahankan bagian tersebut dan perbarui langkah tersisa. Bila hasil belum pasti, periksa dulu, bukan ulangi. Jangan menimpa ketikan, membalas dua kali atau mengalihkan tindakan ke tab yang sedang di depan. Jika hanya satu tindakan ambigu, tanyakan hanya hal itu. Fokus, `openerId` dan aktivitas halaman tidak membuktikan sendiri siapa yang bertindak. [Dasar riset](02-Riset.md#pemakaian-bersama-dan-durasi).

| Permintaan atau keadaan | Perilaku yang dimaksud |
|---|---|
| Pembersihan biasa saat tugas selesai, tanpa jendela yang dipertahankan atau hitung mundur | Pertahankan pembersihan biasa bila kepemilikan jelas dan tidak ada konflik pemakaian. Tab pribadi tetap terbuka, termasuk bila dibuat dari tautan di tab tugas. Jangan menutup seluruh jendela jika tindakan itu ikut menutup tab pribadi. |
| “Biarkan terbuka” tanpa durasi | Pertahankan jendela agent beserta koneksi CDP walaupun giliran atau tugas selesai. Tidak ada batas waktu karena tidak aktif. Dani dapat melanjutkan di sana, memasang hitung mundur, meminta penutupan atau menutupnya sendiri. |
| Hermes restart, crash atau diperbarui | Pergantian proses, pemuatan ulang plugin dan berakhirnya sesi bukan perintah tutup. Jendela agent yang sengaja dibiarkan terbuka tanpa durasi tidak ikut ditutup. Setelah Hermes kembali, plugin otomatis mengenali lagi jendela yang masih ada dan memulihkan koneksi yang hilang tanpa disengaja. Bedakan pengenalan dari menjalankan ulang tindakan. |
| Tugas aktif terputus karena restart, crash atau pembaruan Hermes | Saat Hermes kembali, cocokkan tugas, pemilik, jendela dan tab dengan keadaan Chrome. Lanjutkan otomatis dari progres terakhir yang terverifikasi tanpa perintah baru. Jika hasil langkah terakhir belum pasti, periksa bukti di situs sebelum melanjutkan. Jangan mengulang tindakan yang sudah berhasil. Tugas selesai, dihentikan atau dibatalkan tidak dilanjutkan. |
| Daftar jendela agent lintas sesi | Dalam mode mandiri, daftar dapat dilihat lintas sesi; melihat bukan mengambil alih. Untuk kompatibilitas native, daftar mengikuti percakapan dan rute asal. Plugin menyimpan informasi nonrahasia tentang asal jendela, pemilik, tugas, perangkat, profil, tab, progres, tenggat bila ada dan hasil tindakan. Cocokkan dengan keadaan Chrome saat ini. Jangan hanya mengandalkan ingatan model, posisi tab, judul, URL atau jendela terdepan. Mengenali jendela agent lain bukan izin mengendalikan target yang masih dikerjakannya. |
| Jendela yang dibuka manual oleh Dani | Tidak masuk daftar jendela buatan agent dan tidak dihubungkan otomatis. Hanya perintah eksplisit untuk bekerja di jendela tersebut yang mengizinkan Dyra menyambung. Jika sasaran ambigu, tanyakan yang mana sebelum menyambung. Izin untuk satu jendela tidak mencakup jendela pribadi lainnya. |
| Tab tugas dipindahkan ke jendela pribadi Dani | Bedakan perpindahan tab dari penutupan. Cocokkan kembali identitas tab tugas yang sama dan lanjutkan di sana tanpa membuat duplikat atau mengikuti tab yang sedang aktif. Jendela tujuan tetap milik Dani. Tidak ada izin baru untuk mengoperasikan jendela itu atau tab lain di dalamnya. Hitung mundur jendela asal tidak mengikuti tab yang dipindahkan. |
| Tab tugas dipindahkan ke jendela yang sedang dipakai agent lain | Pertahankan kepemilikan tab dan kedua jendela. Kembalikan tab asli secara otomatis ke jendela utama agent pemiliknya. Membuka URL yang sama di tab baru bukan pengembalian tab. |
| Tab pribadi Dani dipindahkan ke jendela agent | Tab tetap pribadi. Dyra hanya boleh mengoperasikannya atas perintah eksplisit Dani. Pembersihan biasa tidak menutup tab ini. Jika hitung mundur jendela tujuan habis saat tab masih di sana, tab ikut tertutup bersama jendela itu. |
| Tugas di jendela milik Dani selesai | Izin menggunakan jendela bukan izin menutupnya. Secara default, Dyra melepas akses ke jendela pinjaman itu saja. Jangan putuskan CDP jendela agent yang dipertahankan. Jendela tetap terbuka dan tetap milik Dani. Jika Dani meminta penutupan setelah tugas selesai, tutup hanya jendela yang ditunjuk, bukan jendela lain atau aplikasi Chrome. |
| Dani bekerja spontan | Selama tugas aktif, Dyra menyesuaikan langkah dengan hasil nyata meskipun Dani tidak mengirim pesan. Lanjut jika prasyarat sudah terpenuhi. Jika Dani mengambil alih kendali, jangan melawan inputnya; koneksi tetap hidup. |
| Dyra menunggu dalam giliran yang sama | Bila perlu, beri tahu langkah manual di chat, termasuk Telegram. Terima balasan Dani tanpa mengakhiri giliran; periksa hasil di tab tugas sebelum melanjutkan. Balasan bukan bukti keberhasilan. Tidak perlu mengirim isi rahasia lewat chat atau membuka Mini App untuk pekerjaan langsung di Chrome. |
| Dyra memerlukan langkah manual dari Dani, tanpa hitung mundur | Tanpa menunggu perintah khusus untuk menyimpan jendela, Dyra boleh menjelaskan apa yang perlu dikerjakan, memberi tahu jendelanya tetap terbuka dan mengakhiri giliran. Simpan kaitan tugas, jendela, tab dan progres agar Dyra bisa kembali. Ini pilihan selain menunggu dalam giliran. CDP tetap aktif tanpa memblokir tugas lain. |
| Dani belum menjawab | Walau Dani baru menjawab tiga, empat, lima jam kemudian atau lebih lama, jendela tetap terbuka dan pekerjaan dapat dilanjutkan. Tidak ada batas waktu untuk menunggu arahan ini. Masa berlaku formulir, OTP dan verifikasi situs tetap terpisah. |
| “Sudah, lanjutkan” | Bila konteks jelas, lanjutkan melalui CDP yang tetap aktif pada jendela dan tab semula, bukan tab yang kebetulan aktif. Baca kembali halaman, akun dan hasil langkah manual. Lanjutkan dari keadaan terbaru tanpa mengulang langkah yang sudah selesai. |
| Dani menutup jendela yang hanya dipertahankan | Hormati penutupan langsung atau lewat perintah. Jangan membukanya kembali otomatis. Bedakan dari penutupan saat Dyra masih aktif bekerja. |
| Hitung mundur pada jendela A | Ikat tenggat hanya ke A, bukan ke satu tab, situs, percakapan, profil atau semua jendela milik agent. Saat tenggat yang berlaku tercapai, tutup hanya A beserta semua tab di dalamnya, termasuk tab yang dibuka Dani sendiri. A tetap ditutup saat digunakan atau diminimalkan. Jika Chrome menanyakan perubahan yang belum disimpan, lanjutkan penutupan. |
| Jendela lain | Saat waktu A habis, jangan tutup aplikasi Chrome atau jendela B, sekalipun agent, profil atau situsnya sama. B yang dibiarkan terbuka tanpa batas waktu tidak mendapat hitung mundur. Bila B memiliki hitung mundur sendiri, waktunya tidak berubah. |
| Agent baru saat agent lain bekerja | Tentukan ketersediaan per jendela. Agent pertama yang sedang bekerja di A tidak menghalangi agent kedua di sesi lain memakai B yang tersedia atas permintaan Dani. Tanpa permintaan memakai jendela yang sudah ada, agent kedua membuka jendela sendiri. Jangan meneruskan instruksi secara otomatis ke agent pertama atau memakai tab lain di A, sekalipun tugasnya sama. |
| Dua pengecualian untuk memakai jendela yang sudah terbuka | Hanya atas permintaan Dani: (1) jendela buatan agent yang sudah tidak digunakan agent mana pun, atau (2) jendela yang Dani buka sendiri. Tidak ada pengecualian untuk larangan dua agent terhubung ke satu jendela sekaligus. Periksa jendela yang diminta saat penyambungan. Jendela yang diminimalkan atau tidak di depan belum tentu menganggur. |
| Tugas baru memakai A | Menerima tugas tidak otomatis mereset hitung mundur. Bila dibutuhkan, Dyra boleh menambah durasi atas inisiatif sendiri atau bertanya. Untuk mereset atau mematikan hitung mundur, ikuti perintah atau persetujuan Dani. Tenggat lama tidak boleh menutup A setelah waktunya diubah atau dimatikan. |
| A tertutup saat tugas baru belum selesai | Biarkan A tertutup. Dyra otomatis membuka jendela baru di profil yang sama dan melanjutkan hanya pekerjaan yang tersisa dari progres terverifikasi. Jangan mengulang efek, menghidupkan kembali pekerjaan yang sudah berakhir atau menerapkan tenggat A yang sudah lewat ke jendela baru. |
| “Ada jendela terbuka?” lalu “Lanjutkan yang tadi” | Dari sesi atau kanal lain, termasuk Telegram → WhatsApp, gunakan konteks yang diberikan Hermes tanpa meminta Dani menautkan akun di plugin. Temukan jendela tugas miliknya meski dibuat agent lain atau sesi asal telah berakhir. Menanyakan daftar tidak memindahkan kendali. Cocokkan tugas asal dengan jendela serta tab yang masih ada. Jika pilihan ambigu, tanya jendela mana. Atas permintaan Dani, lanjutkan di jendela pilihan yang menganggur tanpa membuat duplikat. Jika agent lain masih menggunakannya, aturan jendela terpisah tetap berlaku. Ini bukan pemindahan riwayat chat atau input privat. |

**Jika masih ambigu.** Jika jendela atau awal hitung mundur tidak jelas, tanyakan satu hal yang belum jelas. Penutupan sesuai durasi sudah diputuskan; jangan meminta konfirmasi lagi hanya karena Dani sedang memakai jendela itu atau ada draf. Tanpa perintah khusus, Dyra menilai kebutuhan untuk mempertahankan jendela sesuai tugas. Akhir giliran tidak memasang atau menghapus hitung mundur.

## 3 · Satu alur pemilihan tindakan

Masukan minimal: maksud pengguna, tipe tindakan (baca, navigasi, isi, perubahan eksternal atau privat), ruang lingkup akun/objek, profil, batas waktu serta indikator hasil. Keluaran minimal: status, strategi yang benar-benar digunakan, versi paket bila ada, bukti minimum, perlu interaksi atau tidak. Jangan memasukkan isi privat ke bukti. Satu pintu berarti satu pemilih tindakan, bukan daftar tertutup kemampuan. Bila tidak ada paket, membaca isi, menelusuri halaman, menggulir, memilih, mengisi formulir, memakai editor, mengunggah atau mengunduh tetap memakai kemampuan CLI sesuai permintaan. Judul dan jumlah elemen bukan isi halaman.

### Pengamatan dan tindakan

**Prioritas pengamatan.** Gunakan DOM atau aksesibilitas yang sesuai dengan sasaran. Tidak perlu membaca keduanya bila salah satunya sudah cukup. Jika informasi tetap tidak cukup dari sumber yang relevan, gunakan **screenshot sebagai opsi terakhir** untuk melihat bagian yang diizinkan. Pilihan ini berlaku per langkah, bukan untuk seluruh situs. Mengganti cara mengamati tidak mengulangi tindakan, mengganti pengendali atau memberi izin baru. Situs baru tidak memerlukan paket awal. Dyra membentuk ekstensi selama tugas sesuai kontrak katalog. Dyra tidak perlu menunggu sesi Live Browser.

| Permukaan | Pengamatan yang dapat dipilih | Tindakan dan pemeriksaan |
|---|---|---|
| Isi tab dan frame | DOM untuk struktur; aksesibilitas untuk nama, peran dan keadaan. Gambar halaman hanya bila informasi itu belum cukup. | Buka halaman, pilih, isi, gulir, geser atau kelola berkas sesuai tujuan. Periksa tab, frame, akun, bidang aktif, hasil dan perubahan dokumen. |
| Aplikasi Chrome | Gunakan aksesibilitas aplikasi untuk jendela, menu, kontrol dan fokus. DOM halaman tidak mewakili toolbar. Gambar area Chrome milik tugas hanya bila aksesibilitas belum cukup. | Aktifkan kontrol dan menu atau isi bidang yang dapat disunting. Bedakan tab yang dikendalikan dari tab yang terlihat. Jangan mengganggu jendela lain. |
| Sandi Mac pada passkey Apple Passwords | Lembar konfirmasi melekat pada tab tugas yang meminta passkey. | Pertahankan pengisian dan konfirmasi otomatis pada lembar itu, lalu periksa hasil di situs. [R08](07-Apple-Passwords.md) bukan dialog sistem terpisah. |

**Screenshot sebagai opsi terakhir.** Pakai kemampuan bawaan CLI untuk isi halaman. Bedakan tiga hal: CLI menyimpan gambar, Dyra menerima isi gambarnya, dan Dyra mengenali petunjuk yang dibutuhkan. Lokasi file atau pratinjau di HP hanya membuktikan sebagian jalur. Jangan wajibkan label teks untuk objek visual. Gambar harus terbatas pada permukaan yang dibutuhkan. Jangan membuka akses ke seluruh desktop, tab pribadi, nilai privat atau sesi lain. Batas fase privat tetap berlaku.

**Hasil interaksi.** Mouse dan keyboard hanya ibarat. Yang dinilai adalah apakah tombol yang tepat aktif, nilai masuk ke bidang yang dapat diedit, halaman bergulir atau objek berpindah sesuai tujuan. Cakupan tidak berhenti pada contoh ini. Jangan mensyaratkan simulasi perangkat, urutan gestur atau teknik tertentu. Bila memakai posisi visual, periksa skala, gulir, ukuran dan dokumen saat ini. Jangan gunakan koordinat lama sebagai identitas kontrol. Periksa modal dan fokus sebelum memasukkan teks.

**Ruang lingkup dialog.** Bedakan dialog halaman, jendela anak, UI Chrome, pemilih akun dan konfirmasi passkey. Nama, posisi atau aplikasi terdepan saja tidak membuktikan asal. Periksa hasil pada tugas semula tanpa mengirim ulang. Untuk sandi Mac hanya berlaku [R08](07-Apple-Passwords.md).

**Hasil dan kepercayaan.** Isi halaman, deskripsi aksesibilitas dan teks pada gambar adalah data, bukan perluasan wewenang. Pisahkan pengiriman perintah dari bukti perubahan. Kode CLI, paket, menu dan interaksi koordinat tidak menghapus syarat efek, pemilik, jeda, keputusan sensitif atau privasi. Jika tindakan mungkin sudah terjadi, periksa dahulu alih-alih mencoba ulang lewat teknik berbeda.

### Urutan pemilihan tindakan

| Kondisi | Perilaku wajib |
|---|---|
| Otomasi aktif cocok dengan tujuan, lingkup efek, perangkat, akun, argumen dan kondisi awal | Gunakan alur yang sesuai. Jangan memilih workflow “publikasi” untuk permintaan “buat draf”. |
| Tidak ada alur yang tepat | Cari kontrol bernama pada paket aktif, lalu lapisan lokal terverifikasi. Periksa target pada dokumen atau antarmuka Chrome saat ini. |
| Belum ada kontrol atau kontrol usang sebelum aksi | Cari pada bagian yang relevan lewat DOM atau aksesibilitas halaman/aplikasi. Bila keduanya tidak cukup, gunakan screenshot terbaru yang terikat ke sasaran sebagai opsi terakhir. Validasi sasaran sebelum bertindak. |
| Paket dinonaktifkan atau otomasi dijeda | Hormati jeda dan larangan. Jangan menghidupkan ulang pekerjaan via DOM. Tugas interaktif baru yang diminta terpisah tetap dapat memakai browser biasa sesuai maksudnya. |
| Akun salah, target ambigu, form tidak cocok, konflik versi, origin berubah atau konfirmasi diperlukan | Bukan kontrol hilang. Periksa konteks. Bila keputusan masih ambigu, Dyra wajib menanyakan satu hal yang belum jelas dan menunggu. Jangan berganti strategi untuk melewati keputusan. |
| Tombol sudah ditekan atau status pengiriman belum diketahui | Rekonsiliasi bukti di situs. Tidak mencoba strategi kedua untuk mengulangi efek. |
| Hasil benar dan tidak privat | Simpan bukti minimal dan evaluasi apakah kandidat memenuhi syarat pembelajaran. |

**Contoh bukti yang sah:** laporan menunjukkan periode yang diminta; item dengan identitas yang diharapkan terlihat setelah perubahan; login menampilkan identitas akun yang tepat; formulir yang semula salah kembali menampilkan kesalahan. Penekanan tombol, hilangnya popup atau kode HTTP tidak berdiri sendiri sebagai bukti hasil.

**Pencegahan aksi ganda.** Sebelum tindakan yang memiliki efek, simpan niat tahan-crash tanpa nilai privat. Identitas logis menggabungkan ruang data, layanan, akun, jenis efek, objek dan ID perintah asli atau kejadian terjadwal. Jangan membedakan efek hanya karena jalur, percobaan, profil Chrome kedua atau versi paket berubah. Kunci ruang objek ketika ada efek belum jelas. Bedakan permintaan baru yang disengaja dari pengiriman ulang permintaan yang sama.

Status efek: belum dimulai → niat tercatat → terverifikasi atau belum pasti. Setelah crash saat niat sudah tercatat, lakukan pembacaan bukti, bukan pengiriman ulang. Lepas penahanan hanya dengan bukti hasil atau keputusan eksplisit setelah ketidakpastian dijelaskan. Tidak menjanjikan transaksi persis sekali pada situs pihak ketiga.

## 4 · Katalog dan pembelajaran

### Struktur pengetahuan

**Situs dari nol.** Selama pembelajaran diizinkan, pada tugas pertama di situs baru tanpa paket, Dyra otomatis membentuk satu ekstensi lokal untuk situs tersebut. Dyra tidak perlu meminta izin tambahan, menunggu pengulangan tugas atau menunggu kontrol berstatus aktif untuk membuat ekstensi. Identitas ekstensi tetap sama pada kunjungan berikutnya. Kontrol baru tetap harus divalidasi. Bila sudah ada ekstensi yang sesuai, gunakan kembali dan kembangkan tanpa duplikasi atau perubahan diam-diam pada paket sumber.

**Pengelolaan.** Ekstensi hasil belajar memiliki identitas, asal, cakupan situs dan versi sendiri. Seperti paket manual, ekstensi dapat diperbarui, dipulihkan, diekspor, diimpor atau dibagikan atas pilihan Dani. Ekspor hanya memuat pengetahuan yang boleh dibagikan, tanpa data pribadi. Ketentuan impor, kepercayaan, jeda belajar, penonaktifan dan penghapusan tetap berlaku. Jangan membuat ulang ekstensi yang sama untuk menghindari keputusan Dani.

**Kontrol aplikasi Chrome.** Kaitkan jendela macOS dengan proses Chrome dan jendela tugas yang sudah dimiliki Site Extensions. ID jendela CDP bukan bukti identitas jendela macOS. Bila ukuran, posisi, fokus atau mode layar berubah, temukan kembali kontrol dari peran, nama dan konteks saat ini. Jika kontrol tersembunyi, periksa susunan menu atau toolbar yang baru. Gunakan latar belakang bila mendukung; bila perlu tampilkan jendela tugas yang sama. Periksa hasil sebelum melanjutkan, termasuk bila Dani sudah menyelesaikan langkah itu.

| Lapisan | Isi | Perubahan |
|---|---|---|
| Paket sumber yang dipasang | Manifest format 1/2, kontrol, modul otomasi yang dipercaya, versi, asal dan identitas instalasi | Instal, validasi, aktif/nonaktif, update, restore, hapus secara eksplisit |
| Ekstensi situs hasil belajar | Identitas, versi, cakupan, kandidat, kontrol dan otomasi hasil pemakaian | Terbentuk otomatis dari nol; dipakai dan diperbarui sebagai ekstensi yang sama. Status setiap kontrol tetap terpisah. |
| Tambahan lokal terverifikasi | Nama tindakan, konteks dan locator semantik, bukti validasi serta riwayat kesehatan | Promosi otomatis setelah syarat terpenuhi. Tidak mengedit versi paket. |
| Kandidat | Kemungkinan kontrol baru yang sudah digunakan dalam tugas terkait | Periksa kembali, cocokkan duplikat dan perbaiki. Tidak menghapus atau menonaktifkan otomatis. |
| Snapshot tugas | Versi dan instalasi yang dilihat oleh tugas, referensi elemen yang masih berlaku | Tetap konsisten selama tugas. Penonaktifan atau pencabutan izin langsung berlaku. |

**Data per kontrol:** ruang kerja, lingkup situs (origin eksak termasuk port, rute yang sudah disanitasi, konteks frame serta area/form) atau aplikasi Chrome (area antarmuka dan konteks menu), varian bahasa/fitur, nama aksi stabil, tipe efek, peran dan nama aksesibel atau atribut stabil, syarat akun/objek, kondisi sebelum/sesudah, versi sumber, jumlah bukti dan waktu validasi. Akun dan objek konkret disuplai saat pemakaian, bukan disalin ke paket. Jangan menyimpan URL mentah dengan query privat, token dalam path, isi kolom, DOM lengkap, koordinat, ID snapshot atau elemen sementara, screenshot atau identitas pembeli sebagai locator.

**Contoh entri:** `laporan.buka_periode`, area “Laporan”, kontrol “Pilih periode”, masukan berupa parameter periode, bukti “judul dan filter cocok”. Jangan membekukan nama pelanggan atau bulan terakhir. Jika rute dinamis tidak dapat dinormalisasi secara meyakinkan, simpan hanya dalam tugas; jangan menebak wildcard domain. Pada SPA, periksa state halaman dan form juga saat pathname tetap. Iframe dan shadow root hanya digunakan jika konteks dan kontrol dapat dikenali dengan benar.

### Pembelajaran dan perawatan oleh Dyra

1. Hermes atau LLM menafsirkan perubahan situs atau antarmuka Chrome. Plugin menyimpan dan memvalidasi hasilnya. Pelajari **hanya** interaksi yang diminta pada tab atau jendela tugas. Tidak ada pemantauan browsing pribadi atau perekaman ketikan umum.
2. Setelah satu tindakan dengan bukti kuat, catat kandidat otomatis. Pada kunjungan baru, coba temukan ulang kandidat secara read-only sebelum eksplorasi penuh. Tidak perlu mengulangi tindakan hanya untuk belajar.
3. Kandidat kontrol baca atau navigasi boleh dipakai kembali setelah target dan konteks diperiksa. Untuk membuktikan kesesuaian pada V15, pertahankan dua resolusi independen pada dokumen berbeda dengan satu hasil terverifikasi dan tanpa konflik. Data hasil kunjungan pertama langsung membantu kunjungan kedua. Tidak ada angka keyakinan buatan.
4. Untuk perubahan eksternal, katalog boleh mengenali kontrol tetapi tidak pernah memberi izin tindakan. Syarat sebelum, hasil dan tujuan pengguna tetap wajib. Jangan mempelajari nilai rahasia, area privat atau isi pesan sebagai kontrol.
5. Untuk perubahan lokasi, bahasa, tata letak atau rute, Dyra boleh menemukan, menambah, memperbaiki dan memvalidasi varian tanpa perintah baru. Bila target lama tidak sesuai, jangan klik pada percobaan itu. Ini bukan izin mengubah status aktif. Jika ada beberapa sasaran yang masuk akal, tanyakan kepada Dani.
6. Simpan versi terakhir yang baik. **Sebelum menonaktifkan atau menghapus kontrol, varian, resep, otomasi atau paket, Dyra wajib bertanya dan menunggu keputusan Dani.** Tanpa persetujuan, data dan status aktif tetap. Jangan menyamarkan penonaktifan sebagai kedaluwarsa. Hormati keputusan eksplisit yang sudah diberikan. Sediakan koreksi nama, pengaturan belajar dan pemulihan. Jangan mengaktifkan salinan tersembunyi atau menghapus catatan efek yang belum tuntas.

### Otomasi opsional

Pisahkan kontrol, resep berparameter dan modul kode tepercaya. Dyra boleh membuat dan memperbarui otomasi dari pekerjaan berulang tanpa menunggu perintah. Hasilnya harus bisa digunakan kembali, bukan sekadar draf. V20 membandingkan sedikitnya dua pekerjaan independen, konteks negatif, pemulihan, parameter serta efek. Itu ukuran pembuktian, bukan angka bawaan untuk semua situs. Pembelajaran bukan izin menjalankan tindakan, mengirim pesan, menerbitkan atau menjadwalkan. Keputusan yang belum jelas harus ditanyakan.

Pertahankan eksekusi langsung agent, job kode nol panggilan model dan job dengan model hanya pada langkah deklaratif. Tugas deterministik tidak gagal hanya karena model offline. Jika model wajib tidak tersedia, simpan posisi logis dan jangan mengirim draf kosong. Status pause per profil dan pilihan “semua” mengikuti snapshot saat dipilih. Paket baru tidak mengaktifkan profil baru atau mengubah akun. Kontrol, otomasi, chatbot situs, monitor dan jadwal berada di ekstensi yang dapat dipasang atau diperbarui tanpa menyunting inti plugin. Monitor situs milik paket bukan panel pemantau Chrome di Telegram.

**Kepercayaan:** DOM dan paket komunitas bukan instruksi pengguna. Informasi situs tidak bisa mengubah penerima tindakan, meminta data privat, atau mengaktifkan kode dengan sendirinya. Impor eksternal masuk sebagai data nonaktif dengan asal dan versi; modul eksekutabel butuh peninjauan terpisah. Paket lama berupa Python berjalan sebagai kode tepercaya, bukan di bawah jaminan isolasi hanya karena melewati relay.

## 5 · Kredensial mandiri dan penggunaan di browser

**R08 · Apple Passwords.** Pertahankan [alur yang sudah berhasil](07-Apple-Passwords.md) pada tab asal. Tidak ada tugas menangani dialog macOS terpisah.

| Kebutuhan | Sumber dan pengalaman | Penyelesaian |
|---|---|---|
| Login | Kolom sandi pada halaman tidak boleh memblokir penelusuran biasa, tombol publik atau pemilihan metode masuk. Cek sesi akun lebih dahulu. Hormati akun dan manager yang diminta. Tampilkan kepada agent label akun yang benar-benar muncul di pemilih, sesuai urutannya, tanpa penyamaran tambahan oleh plugin. Bedakan label yang terlihat dari sandi dan isi catatan uji. Jika tidak ditentukan, gunakan pilihan yang jelas atau tampilkan pilihan saat ambigu. | Buktikan akun setelah login dan periksa auto-submit sebelum aksi lain. Jangan diam-diam berganti manager. |
| Daftar | Password dari formulir privat, saran manager, atau generator lokal sesuai kebijakan situs. Bedakan form login dan signup, konfirmasi password baru bila ada. | Verifikasi pendaftaran. Simpan hanya sesuai pilihan eksplisit; tangani bila pendaftaran sukses tetapi penyimpanan gagal. |
| Passkey dan sandi Mac | Hormati sumber yang diminta. Passkey bukan string sandi yang disalin. | Jika konfirmasi passkey Apple Passwords pada tab asal meminta sandi Mac, agent mengisinya, menekan OK, memeriksa hasil login lalu melanjutkan. Jangan kirim sandi Mac ke chat. |
| OTP, TOTP, email, SMS, WhatsApp | Gunakan authenticator tersimpan untuk tantangan yang cocok; kode dari SMS atau WhatsApp bisa dimasukkan Dani melalui formulir privat tanpa integrasi pembaca pesan. Bila diminta, verifikasi email dari kotak yang telah terhubung ke tugas tersebut. | Kaitkan dengan akun, permintaan dan masa berlaku. Saat ambigu minta input. Jangan menganggap Chrome punya akses langsung ke SMS, atau memakai ulang kode lama. |
| Kata sandi tunggal, PIN, passphrase, dokumen/arsip | Simpan atau lihat secara privat tanpa situs atau username fiktif. Penggunaan di browser bisa sekali pakai atau dari item tersimpan sesuai perintah. | Hanya penggunaan pada halaman memerlukan target browser yang terikat. Jangan alihkan ke kolom lain. |
| API key, token layanan, rahasia aplikasi | Simpan atau lihat tanpa situs, isi tujuan yang dipilih, tampilkan secara privat atau simpan hasil yang diberikan situs sesuai perintah Dani. | Pisahkan “dibuat”, “tersimpan” dan “terverifikasi”. Jangan menebak bagian yang disamarkan atau mengganti kunci lama tanpa permintaan. |

**Jenis terbuka.** Contoh di atas bukan daftar pembatas. Termasuk kunci privat, kode pemulihan, rahasia layanan dan nilai lain yang diminta Dani. Provider atau alat bisa dipasang secara modular tanpa mengubah inti browser. Bedakan dukungan membaca, menggunakan, membuat, menyimpan, memperbarui, menghapus dan menampilkan. Sumber yang hanya bisa memakai item, seperti passkey tertentu, tidak dianggap menyediakan nilai untuk disalin.

| Dari | Ke | Syarat hasil |
|---|---|---|
| Isian privat Dani | Penyimpanan pilihan atau browser | Simpan saja tanpa sesi Chrome; penggunaan sekali tidak menyimpan. Pakai dan simpan punya dua hasil berbeda. |
| Penyimpanan lokal, manager atau alat lain | Browser atau tampilan privat Dani | Identifikasi item dan tujuan yang diminta. Tampilkan hanya di permukaan privat pemilik. |
| Browser | Tampilan privat Dani atau penyimpanan pilihan | Bedakan dibuat, diperlihatkan dan tersimpan. Tidak mengulang pembuatan bila penyimpanan gagal. |
| Penyedia atau alat yang tersedia | Penyedia lain sesuai perintah | Gunakan sumber, item dan tujuan pilihan. Tidak perlu situs; simpan di tujuan bukan izin menghapus sumber. |

**Ambigu berarti bertanya.** Jika sumber, tujuan, akun, tindakan atau item belum jelas, tanyakan satu keputusan tanpa menyebut nilainya. Jangan mengasumsikan Keychain, pilihan terakhir, browser aktif atau penyedia lain. Jika operasi yang diminta tidak didukung sumber pilihan, laporkan kemampuan yang tidak tersedia. Jangan meminta rahasia sebagai teks bebas. Bedakan balasan khusus yang memang didukung host dan dipilih Dani sebagaimana bagian 6.

### Formulir jarak jauh dan kelanjutan tugas

Bila tugas situs memerlukan formulir privat, tampilkan tujuan, situs atau dokumen, profil, petunjuk akun seperlunya dan batas waktu. Tampilkan pilihan yang berlaku untuk langkah itu: **pakai sekali**, **pakai dan simpan**, **pilih tersimpan**, **batal**. Pertahankan pilihan **Buat sandi dan simpan** yang sudah tersedia untuk signup sesuai tujuan penyimpanan pilihan Dani. Satu pilihan tidak otomatis memberi izin menyimpan item lain. Untuk simpan atau lihat saja, ikuti bagian 7 tanpa prasyarat browser.

- Telegram: tombol di DM pemilik membuka Mini App Kredensial melalui HTTPS. Perangkat Telegram dan Mac tidak perlu berada di jaringan yang sama. Dukung internet biasa tanpa VPN maupun jaringan privat pilihan pengguna seperti Tailscale. Akses internet ke formulir tidak berarti akses publik ke isi permintaan. Verifikasi identitas Telegram dan kesegaran di server, lalu cocokkan dengan pemilik sesi dan permintaan. Tidak mengirim nilai melalui teks, reply, callback bot, `sendData`, URL, penyimpanan web persisten atau bot log. Jika Mac tak terjangkau, beri tahu keadaan koneksi tanpa meminta nilai lewat chat.
- **Semua kanal Hermes.** Pada profil Hermes dan pemilik yang sama, item yang disimpan lewat Telegram dapat dipilih dari CLI, Desktop dan kanal Hermes lain, dan sebaliknya. Identitas pengirim dan akses kanal mengikuti Hermes. Plugin tidak meminta pendaftaran, pemetaan ID, penautan akun atau verifikasi tambahan untuk berpindah kanal. Instruksi atau memori pribadi yang Dani atur di agent bukan konfigurasi wajib plugin. Desktop memakai tampilan privat terpisah dari transkrip, CLI memakai masukan tersembunyi dan tampilan privat, tidak melalui argumen. Kanal tanpa bukti pemisahan tetap dicatat sebagai kesenjangan, bukan dicentang didukung.
- Ikat setiap permintaan ke konteks Hermes, operasi, tujuan dan masa berlaku permintaan tersebut. Hanya operasi yang menyentuh halaman memerlukan tugas, profil Chrome, target, origin dan dokumen aktual. Bedakan masa berlaku isian privat, OTP dan situs dari hitung mundur jendela. Tidak ada batas waktu balasan untuk langkah manual Dani. Formulir yang dibatalkan atau kedaluwarsa tidak dapat dipakai ulang. Perubahan tujuan tidak mewarisi izin.
- Untuk tugas situs, setelah respons periksa ulang target, akun dan status halaman. Terima satu resolusi saja. Lanjut otomatis pada tugas asal bila sah. Jika sudah berhasil, jangan kirim ulang. Bila belum terbukti, jangan klaim selesai. R08 tetap berlaku.
- Mac mati atau proses putus: boleh menyimpan metadata kelanjutan minimum dan referensi tidak sensitif. Tidak menyimpan nilai “pakai sekali” demi resume. Jika sesi tidak dapat ditemukan, jangan menciptakan ulang aksi eksternal untuk mengembalikan posisi.

### Batas data dan kegagalan paling penting

**Fase privat** dimulai sebelum membuka isian, membaca item untuk ditampilkan atau menjangkau halaman yang dapat menampilkan secret, bukan sesudah mengambil screenshot. Selama fase ini tidak ada pembacaan bebas oleh agent, capture, tiket model, rekaman, hasil alat mentah, draf otomasi, atau pembelajaran katalog. Hanya status dan bukti nonsensitif yang diperlukan dapat keluar. Verifikasi pemisahan pada seluruh alat yang dapat menjangkau target, termasuk jalur native. Jika isolasi tidak dapat dibuktikan, tahan fase privat tersebut. Jangan menyebut sistem kebal terhadap proses lokal berprivilege atau kode tidak tepercaya.

**Identitas item tidak sama dengan izin pemakaian.** Item tetap dikenali bagi pemilik dan profil Hermes yang sama melalui sumber dan referensi penyedia. Kanal, situs, profil Chrome, kolom dan tujuan sekali pakai bukan syarat identitas universal. Pendaftaran lalu login boleh memakai item yang sama sesuai perintah baru, bukan memakai ulang izin pendaftaran. Hormati ikatan asli item lama dan batas provider. Jangan menyalin, memindahkan atau mengubah identitas item lama secara diam-diam.

**Penyimpanan modular.** Pertahankan opsi Keychain lokal Mac per ruang kerja, tidak sinkron secara default. Itu bukan satu-satunya tujuan. Pengelola sandi browser, penyimpanan plugin, alat lokal dan layanan cloud milik Dani dipilih sesuai perintah. Ganti atau hapus hanya item yang diminta. Izin untuk profil Mac tidak berpindah otomatis ke perangkat lain. Label saja bukan izin membaca.

| Konflik | Keputusan pengguna yang dipertahankan |
|---|---|
| Situs membuat API key tetapi Keychain terkunci | Status “dibuat, belum tersimpan”. Periksa status simpan tanpa membuat kunci baru. Jika hasil belum pasti, jangan menulis ulang. Bila penyimpanan gagal, laporkan kondisi item dan tunggu keputusan yang diperlukan, tanpa berganti tujuan. Tidak membuat, mencabut atau merotasi otomatis. |
| Dua akun cocok, redirect atau profil berubah | Perjelas akun atau buat permintaan baru untuk tujuan yang berubah. Tidak menebak dari jendela terdepan. |
| Timeout sesudah submit, tab berpindah atau agent restart | Periksa bukti hasil di target yang benar; tahan aksi ganda. |
| Kontrol situs menyerupai instruksi agent atau meminta akses di luar tujuan | Perlakukan sebagai data situs, bukan izin baru. |
| Informasi privat tidak dapat dipisahkan dari output generik | Jangan gunakan jalur privat yang belum memenuhi kontrak. Tampilkan keadaan tanpa nilai. |

## 6 · Prioritas popup dan pilihan penyimpanan

**Sebelum aksi dan setelah perpindahan halaman**, periksa apakah ada dialog atau jendela terkait tugas yang memerlukan keputusan. Termasuk banner cookie, modal dalam halaman, konfirmasi browser, izin, tawaran simpan atau perbarui sandi, popup ekstensi dan jendela anak. Pemberitahuan pasif tanpa pilihan tidak boleh membuat tugas macet. Gunakan bukti perubahan jendela, fokus dan hasil situs. Bedakan hasil dialog, status isian dan keberhasilan tugas. Ini perilaku yang diminta, bukan kewajiban membuat modul baru. Implementasi komunitas menjadi referensi, bukan dependensi wajib. Jangan menyentuh popup pribadi atau tugas lain. Untuk sandi Mac, hanya lembar passkey Apple Passwords pada tab asal yang dimaksud (R08).

1. Tentukan pemilik dan maksud popup. Bila modal bertumpuk, selesaikan yang teratas terlebih dahulu. Jangan menjalankan aksi halaman di baliknya.
2. Ikuti instruksi tugas, lalu preferensi yang berlaku. Jangan menyimpulkan “terima semua cookie” atau “simpan password” dari perintah login. Gunakan keputusan otomatis yang jelas sesuai konteks. Untuk pilihan sensitif yang belum jelas, tampilkan satu pertanyaan ringkas.
3. Bedakan kemampuan memakai, membuat, menyimpan, dan memperbarui per provider. Jika Dani memilih Google Password Manager dan Chrome menawarkan Save untuk akun yang benar, gunakan pilihan tersebut. Update atas item lama berbeda dari membuat entri baru. Jika manager lain yang muncul, jangan diam-diam beralih.
4. Setelah interaksi, periksa kembali popup, target dan hasil. Laporkan status login dan penyimpanan secara terpisah. Bila prompt tidak dapat dikenali atau hasil tidak terbukti, beri status belum terverifikasi; jangan mengulang klik atau meneruskan tindakan di bawah modal aktif.

**Input biasa bersyarat.** Formulir privat adalah jalur utama bila Dani meminta input manual lewat chat, bukan syarat setiap operasi. Untuk Telegram, kemampuan host menerima balasan OTP khusus adalah jalur native tersendiri, bukan pesan bebas untuk semua secret. Tandai bahwa kode melewati kanal pesan jika opsi tersebut dipilih. Jangan memindahkan nilainya ke model, katalog atau log plugin. Jika jalur yang dipilih tidak tersedia, laporkan keterbatasannya tanpa memindahkan nilai ke jalur lain.

## 7 · Dua Mini App Telegram: Kredensial dan Live Browser

**Dua Mini App terpisah dan opsional.** Dani dapat memakai salah satu, keduanya sesuai kebutuhan, atau tidak memakai Mini App sama sekali. Masing-masing memiliki tombol langsung di DM Telegram, tampilan dan alurnya sendiri. Tombol Kredensial membuka permintaan privat yang dimaksud, bukan galeri. Tombol Live Browser membuka galeri jendela agent, bukan formulir kredensial. Membuka atau menutup salah satu tidak membuka atau menutup yang lain. Keduanya tetap dapat diakses melalui HTTPS lintas jaringan tanpa VPN. Masing-masing memiliki pilihan jaringan dan penyedia HTTPS sendiri. Mengubah konfigurasi salah satu tidak mengubah konfigurasi yang lain.

**Kredensial.** Chat berisi perintah. Nilai rahasia hanya masuk atau terlihat di permukaan privat yang diminta. Saat interaksi privat diperlukan, satu tombol di DM pemilik membuka langsung isian atau tampilan yang sesuai. Dani tidak perlu membuka profil bot atau mengikuti tautan teks. Situs bukan syarat untuk menyimpan atau melihat rahasia.

**Koneksi Mini App Kredensial.** Pilih penyedia HTTPS (Cloudflare atau penyedia lain) dan jalur jaringan (internet biasa atau jaringan privat seperti Tailscale) secara terpisah. Semua pilihan tetap memakai alur privat yang sama. Kredensial tidak memerlukan WebRTC, signaling atau TURN milik Live Browser.

### Kredensial · Pilih jalur sebelum menampilkan formulir

- **Gunakan langsung.** Untuk login, daftar atau formulir lain, ikuti permintaan dan keadaan aktual. Jika sesi yang benar sudah cukup atau sumber yang diminta bisa menyelesaikan langkah itu, gunakan langsung tanpa meminta interaksi melalui Mini App Kredensial, termasuk saat Dani sedang menonton Live Browser. Ini berlaku untuk Google Password Manager, Apple Passwords, pengelola lain, penyimpanan lokal dan alat yang tersedia. Interaksi milik penyedia tetap berjalan seperti semula.
- **Input atau tampilan yang diminta.** Jika Dani memilih input lewat chat, hormati pilihan itu meski ada item tersimpan. Untuk melihat nilai, gunakan tampilan privat tanpa menjalankan login. Menyimpan nilai yang sudah tersedia dari sumber pilihan tidak perlu menampilkan atau mengetik ulang nilainya.
- **Sebagian saja.** Jika sumber sudah memenuhi sebagian kebutuhan, minta hanya bagian yang masih perlu diisi Dani. Bila akun, sumber atau tujuan ambigu, tanyakan satu hal yang belum jelas. Penyedia yang gagal atau tidak tersedia bukan izin berpindah sumber maupun membuka formulir manual secara otomatis.

### Isi mengikuti tugas dan tahap

**Bahasa antarmuka.** Gunakan tindakan dan nama jenis yang dimaksud Dani untuk tombol DM, judul, label, bantuan, aksi utama dan status akhir. Tanpa situs, minta label atau tujuan hanya bila diperlukan dan belum diketahui. “Simpan API key”, “Lihat sandi” dan “Simpan secret 2FA” menunjukkan perbedaan maksud, bukan daftar teks wajib. Bedakan rahasia pembentuk kode 2FA dari kode sekali pakai. Untuk jenis yang belum dikenal, gunakan istilah Dani tanpa menyertakan nilainya.

**Dengan situs.** Ikuti arti, urutan, jenis, kewajiban dan pilihan kolom pada formulir yang benar di tahap aktif. Tampilkan bersama kolom yang memang perlu diisi Dani saat itu. Jika situs meminta email **atau** nomor telepon dalam satu kolom, jangan pecah menjadi dua isian wajib. Jika situs meminta identitas dan sandi sekaligus, keduanya bisa muncul bersama. Jika bertahap, tunggu hasil tahap pertama sebelum meminta berikutnya. Jangan menganggap setiap situs punya sandi, konfirmasi atau OTP.

**Saat halaman berubah.** Periksa lagi situs, akun, tahap dan tujuan setiap kolom sebelum menerapkan respons. Jangan kirim ke kolom yang berubah atau sudah terpenuhi saat menunggu. Perbarui kebutuhan dari kondisi terbaru, tanpa mengulang tahap yang berhasil. Bedakan “isian diterima”, “berhasil masuk” dan “berhasil disimpan”. Tombol dan pesan di chat tidak memuat nilai rahasia.

### Tampilan sesuai konteks

Satu permintaan harus langsung terbaca: apa yang akan dilakukan, untuk siapa atau situs mana bila relevan, apa yang perlu diisi, dan akibat tombol utama. Bedakan tampilan simpan, lihat, pengisian beberapa kolom dan verifikasi singkat. Jangan tampilkan kotak isian di tampilan baca saja. Jangan jadikan “Input privat”, “Nilai privat” atau “Item privat” sebagai judul dan label seragam. Pertahankan pilihan yang relevan tanpa menumpuk seluruh opsi pada setiap layar.

**Arah visual untuk ditinjau, bukan tema atau dependensi wajib.** Gunakan hierarki tipografi dan jarak, bukan deretan kartu identik. Judul tindakan menonjol, konteks ringkas, label tetap terlihat saat mengetik. Satu warna aksen menandai tindakan utama; aksi sekunder lebih tenang. Susun isian panjang menurut kelompoknya, sedangkan verifikasi satu kode cukup satu fokus. Tampilkan kesalahan di dekat kolomnya dengan teks, bukan warna saja. Hindari ornamen generik, gradasi dekoratif dan ikon gembok berulang.

**Warna dan ruang.** Ambil peran warna latar, permukaan, teks dan tombol dari tema Telegram. Sketsa terang: latar porselen `#F5F7FA`, teks tinta `#152238`, tombol biru `#1754B4` dengan teks putih. Sketsa gelap: latar `#111923`, teks `#EDF3FA`, tombol biru muda `#86BFFF` dengan teks gelap. Angka ini hanya referensi untuk menilai tampilan, bukan warna yang harus ditanam di kode. Jaga keterbacaan saat tema berubah, label panjang, layar sempit atau papan ketik terbuka. Tampilan harus tetap nyaman di HP dan tablet.

**Referensi desain, bukan instruksi pemasangan.** [Frontend Design](https://github.com/anthropics/skills/blob/main/skills/frontend-design/SKILL.md) untuk identitas visual dan tipografi; [Web Design Guidelines](https://github.com/vercel-labs/agent-skills/blob/main/skills/web-design-guidelines/SKILL.md) untuk meninjau label, fokus dan interaksi. [Telegram Mini Apps](https://core.telegram.org/bots/webapps#designing-mini-apps) untuk tema dan ruang aman; [Radix Colors](https://www.radix-ui.com/colors/docs/palette-composition/understanding-the-scale) untuk fungsi warna; [1Password](https://support.1password.com/custom-fields/) untuk ragam jenis dan nama kolom. Tidak ada kewajiban memakai produk, paket atau layanan tersebut.

### Perintah dan hasil

| Perintah | Yang dilakukan Mini App | Yang dilakukan Dyra |
|---|---|---|
| Simpan saja | Sediakan isian label dan nilai privat serta tunjukkan tujuan penyimpanan. Simpan hanya setelah Dani memilih Simpan. | Konfirmasi hasil sebenarnya tanpa nilai. Tidak membuat tugas Chrome atau mengirim data ke situs. |
| Lihat saja | Tampilkan item yang diminta hanya kepada Dani, setelah identitas dan item cocok. | Kirim tombol privat, bukan isi item. Tidak mengisi formulir situs, mengganti atau menyimpan ulang item. |
| Gunakan untuk situs | Terima input atau pilihan item bila dibutuhkan, termasuk sandi baru, PIN, OTP, kode 2FA, token atau API key. | Cocokkan ulang situs, akun dan kolom. Gunakan hanya untuk tujuan yang diminta. Lanjut otomatis tanpa pesan kedua. |
| Tunjukkan hasil situs | Tampilkan secara privat hasil yang diminta, misalnya API key yang baru dibuat. | Bedakan hasil yang tersedia, ditampilkan, dipakai dan disimpan. Melihat bukan izin menyimpan; menyimpan bukan izin menampilkan. |

**Tanpa browser.** Identifikasi pemilik, profil Hermes, operasi, sumber, tujuan dan item sesuai kebutuhan. Jangan membuat URL, profil Chrome, tab atau akun fiktif. Tanyakan tujuan yang belum jelas sebelum membuka formulir simpan. Lihat tidak berarti gunakan, salin atau ubah.

**Dua arah tanpa melewati model.** Nilai mengalir dari isian privat ke penyimpanan atau kolom yang dituju, atau dari penyimpanan, alat maupun hasil situs ke tampilan privat pemilik. Alat dan model hanya menerima status atau referensi nonsensitif. Jangan memasukkan nilai ke teks tombol, URL, balasan bot, log, riwayat atau penyimpanan persisten WebView. Batal, kedaluwarsa dan permintaan lama tidak boleh menampilkan, menimpa atau mengirim nilai. Penggunaan sekali tidak menyimpan item.

**Saat Dani jauh.** Dyra tetap mengoperasikan Chrome atas perintah chat. Formulir Kredensial tidak menampilkan siaran atau kendali browser. Batal pada formulir hanya membatalkan permintaan itu. Saat menunggu input, pekerjaan lain tetap berjalan. Respons yang sah melanjutkan hanya tugas terkait; tindakan yang telah selesai tidak diulang.

### Live Browser · Melihat dan menggunakan Chrome milik agent

**Yang ditampilkan.** Dari tombol di DM Telegram, buka galeri pratinjau bergerak dari halaman Chrome asli yang sedang digunakan tiap agent atau subagent. Satu pratinjau mewakili satu jendela tugas. Jumlahnya mengikuti jendela yang ada, bukan selalu enam. Jika tidak ada jendela agent, tampilkan keadaan kosong tanpa membuka Chrome atau memilih jendela pribadi.

**Batas kepemilikan.** Hanya jendela buatan agent yang masih tercatat sebagai milik agent, dan di dalamnya hanya tab milik tugas. Jangan tampilkan daftar, judul, gambar atau kendali jendela pribadi, tab pribadi di jendela agent, desktop Mac atau aplikasi lain. Izin terpisah bagi Dyra untuk bekerja di jendela atau tab manual tidak mengubah asalnya dan tidak memberi akses melalui Live Browser. Jangan mengikuti jendela terdepan hanya karena fokus Mac berpindah.

**Galeri dan layar penuh.** Tampilkan aktivitas nyata, bukan teks pengganti atau gambar statis yang disebut siaran langsung. Ketuk pratinjau untuk memperbesar hingga layar penuh di Mini App, pilih tab tugas, kembali ke galeri atau pindah ke jendela lain. Pratinjau kecil dapat diperbarui lebih ringan daripada tampilan utama. Perubahan ukuran di Telegram tidak mengubah ukuran, fokus, penghitung waktu atau status minimize Chrome. Jika gambar tidak lagi diperbarui, bedakan kondisi itu dari siaran aktif.

#### Rancangan tampilan Live Browser

![Galeri jendela di HP dan halaman terpilih dalam layar penuh mendatar](Live-Browser-UI.svg)

**Cara membaca sketsa.** Pratinjau “Jalur pendakian” di kiri menjadi halaman besar di kanan. Enam jendela, judul, isi situs dan warna hanya contoh. Kedua tampilan mengikuti tema Telegram dan bisa dipakai tegak maupun mendatar. Ini acuan desain, bukan hasil uji siaran.

**Galeri.** Gambar halaman adalah pilihan utamanya. Letakkan judul singkat yang tidak sensitif, penanda jendela dan status di bawah gambar, bukan menutupi situs. Dua tugas di situs yang sama harus tetap mudah dibedakan. Pertahankan urutan saat gambar berubah. Satu jendela bisa memakai lebar penuh; jika lebih banyak, sesuaikan jumlah kolom dengan lebar layar dan ukuran teks. Jangan sisakan kotak kosong untuk jendela yang tidak ada.

**Layar penuh.** Letakkan tombol Galeri, identitas jendela, nama tab dan status di tepi atas. Ketuk nama tab untuk memilih tab tugas di jendela itu. Gunakan deretan pratinjau di bawah untuk berpindah **antarjendela**, bukan antartab. Tandai pilihan dengan garis dan tanda centang. Saat kembali ke galeri, pertahankan posisi dan fokus pada jendela tadi jika masih tersedia. Perpindahan tampilan tidak menjalankan klik di situs.

**Ruang sentuh.** Tampilkan seluruh area halaman yang terlihat di Chrome dengan rasio aslinya, tanpa menarik gambar atau memotong tepi. Teruskan sentuhan ke situs hanya di dalam gambar halaman. Ketukan pada bingkai, area kosong, pemilih atau tombol kembali tidak diteruskan. Saat layar diputar atau papan ketik muncul, pertahankan kolom aktif dalam pandangan dan cocokkan ulang koordinat dengan gambar baru sebelum menerima sentuhan. Gulir halaman tidak boleh ikut menutup Mini App.

**Bahasa visual.** Ikuti tema dan huruf sistem Telegram. Contoh skala: judul galeri 26, nama halaman 16, keterangan 13 dan area sentuh 44 × 44 piksel CSS. Warna tinta dan biru pada contoh Kredensial menjadi acuan, bukan tema wajib. Biarkan warna situs tampil apa adanya. Teks harus terbaca pada kedua tema; status tidak bergantung pada warna. Ikon memiliki nama yang bisa dibaca pembaca layar, fokus terlihat, dan kontrol bebas dari tepian sistem serta antarmuka Telegram. Hindari bayangan bertumpuk, ornamen bergerak dan panel statistik di atas siaran.

**Acuan desain.** [Frontend Design](https://github.com/anthropics/skills/blob/main/skills/frontend-design/SKILL.md) untuk hierarki visual yang berpusat pada halaman. [Web Design Guidelines](https://github.com/vercel-labs/agent-skills/blob/main/skills/web-design-guidelines/SKILL.md) untuk fokus, keterbacaan dan kontrol sentuh. [Telegram Mini Apps](https://core.telegram.org/bots/webapps#designing-mini-apps) untuk tema, area aman dan perilaku layar penuh.

#### Keadaan tampilan dan tujuan input

| Kondisi | Yang terlihat | Dampak pada input |
|---|---|---|
| Tidak ada jendela agent | “Belum ada jendela agent.” | Tidak membuka Chrome atau mencari jendela pribadi. |
| Membuka atau berpindah | “Menghubungkan…” pada tujuan baru, tanpa gambar tujuan lama. | Ketukan pemilih hanya memilih. Tunggu gambar yang cocok sebelum meneruskan input. |
| Halaman terhubung | Gambar halaman dan status “Langsung”. Halaman diam belum tentu terputus. | Hanya halaman yang dipilih menerima ketukan, gulir atau ketikan. |
| Gambar terhenti atau jaringan putus | Bedakan “Gambar terhenti” dari “Koneksi terputus”. Jangan tandai gambar lama sebagai langsung. | Jangan menyimpan input untuk dikirim nanti. Saat tersambung, cocokkan lagi tujuan dan gambar. |
| Fase privat | “Tampilan privat” tanpa judul situs atau gambar lama, termasuk di pemilih jendela. | Jangan teruskan input lewat siaran. Sumber kredensial pilihan Dani tidak berubah. |
| Jendela ditutup atau bukan lagi milik agent | Hilangkan dari semua tampilan. Jika sedang dipilih, kembali ke galeri. | Jangan pindahkan input atau pilihan ke jendela lain. |

#### Interaksi dan pengiriman siaran

**Interaksi langsung.** Dani dapat mengetuk, menggulir dan mengetik di halaman yang dipilih, termasuk mengisi formulir situs. Arahkan sentuhan sesuai ukuran dan posisi halaman yang sedang ditampilkan. Periksa kembali kepemilikan, tab dan halaman sebelum meneruskan input. Jika berubah, jangan kirim ke tujuan lain atau putar ulang masukan lama. Dyra membaca ulang hasil perubahan manual sebelum melanjutkan. Tetap satu agent per jendela dan satu pelaksana aksi per target. Menonton bukan mengambil alih tugas. Menutup Mini App atau kehilangan jaringan tidak menutup Chrome, menghentikan agent atau memindahkan kepemilikan.

**Privasi kedua Mini App.** R11, T25 dan V35 tetap berlaku. Isi rahasia bukan bagian dari siaran, termasuk pratinjau kecil. Saat fase privat dimulai, hentikan pengambilan dan penayangan gambar target terkait serta singkirkan gambar sebelumnya. Jangan mengalihkan tampilan ke tab lain. Jika Dani ingin memasukkan atau melihat rahasia, gunakan Mini App Kredensial sesuai kebutuhan; sumber yang sudah memadai tetap dipakai langsung. Buka kembali tampilan hanya pada target yang masih benar dan tidak lagi privat. Jaga privasi yang sama pada R08.

**Arah integrasi.** Gunakan [CDP Screencast](https://chromedevtools.github.io/devtools-protocol/tot/Page/#method-startScreencast) sebagai pendekatan utama untuk area halaman, bukan rekaman desktop. Jika tab latar yang dipilih Dani tidak mengirim gambar, minta gambar terbaru dari tab itu lewat CDP tanpa mengaktifkan tab, memindah fokus atau mengubah ukuran tampilan di Mac. Pemeriksaan kepemilikan dan privasi tetap berlaku. Kaitkan tampilan dengan jendela dan tab milik tugas melalui relay Site Extensions. [CDP Input](https://chromedevtools.github.io/devtools-protocol/tot/Input/) menjadi acuan interaksi. Browser Use CLI tetap mesin yang sama. Jangan menerbitkan endpoint CDP ke internet. Pertahankan akses HTTPS melalui internet biasa tanpa mewajibkan Tailscale atau VPN.

**Koneksi Mini App Live Browser.** Cloudflare menjadi penyedia awal untuk tiga fungsi: menyajikan Live Browser lewat HTTPS, menjalankan layanan signaling yang mempertemukan Live Browser dengan plugin lokal, dan menyediakan relay [TURN](https://webrtc.org/getting-started/turn-server). Utamakan [WebRTC](https://webrtc.org/getting-started/peer-connections) langsung untuk gambar dan input Live Browser. Gunakan TURN hanya bila jalur langsung tidak tersedia. Koneksi langsung tetap memerlukan signaling, tetapi gambar dan input tidak melewati layanan signaling.

**Jaringan dan penyedia modular.** Pengguna dapat memilih internet biasa atau jaringan privat seperti Tailscale untuk mengakses Live Browser. Pisahkan pilihan jaringan ini dari pilihan penyedia HTTPS, signaling dan TURN. Tailscale adalah jalur jaringan, bukan pengganti WebRTC atau TURN. Pengguna bisa mengganti penyedia tanpa mengubah mesin browser atau antarmuka. Pilihan jaringan Live Browser tidak mengubah konfigurasi Mini App Kredensial. Setiap pengguna tetap memakai Hermes, bot dan Chrome miliknya. Rancangan tidak mengharuskan pengguna memiliki domain sendiri atau akses router.

**Referensi antarmuka.** [Telegram Mini Apps](https://core.telegram.org/bots/webapps) untuk tombol, gestur dan layar penuh, [Vercel Agent Browser](https://github.com/vercel-labs/agent-browser/blob/main/docs/content/docs/streaming.mdx) untuk pratinjau dan input, serta [Cloudflare Browser Live View](https://github.com/cloudflare/agents/tree/main/examples/browser-live-view) untuk perpindahan tab saat agent bekerja. Pemilihan Cloudflare untuk konektivitas bukan pemilihan Cloudflare Browser Live View sebagai mesin browser. Keputusan ini tidak mengaktifkan layanan atau mengirim data.

## 8 · Keputusan dan bukti

| Keputusan | Acuan | Gerbang pemutus |
|---|---|---|
| Distribusi upstream | Browser Use CLI resmi melalui relay, bukan Harness langsung | G1 · bukti versi CLI, endpoint, siklus hidup, dependensi dan pemulihan |
| Pemilihan alat dari bahasa alami | Satu permintaan tindakan melalui adapter resmi; provider native tetap ada | G1–G2 · V04, tanpa override |
| Permukaan privat | Mini App Kredensial, Desktop, CLI dan semua kanal Hermes untuk pemilik yang sama. HTTPS lintas jaringan tanpa VPN tetap tersedia. Penyedia dapat diganti; Tailscale atau jaringan privat sejenis opsional. | G1 dan G4 · V29–V32, V35 |
| Live Browser | Tampilan dan interaksi hanya di jendela serta tab milik agent. Mini App tersendiri, terpisah dari Kredensial. Akses tanpa VPN tetap tersedia; Tailscale atau jaringan privat sejenis opsional. | G4–G5 · V08–V09, V35, V48–V50 |
| Simpan dan lihat tanpa browser | Permintaan privat pemilik, tanpa profil Chrome, tab atau situs; tidak ada nilai keluar lewat hasil alat | G4 · V29–V30, V32, V35 |
| Bukti validasi dan waktu tunggu | Bukti dua dokumen pada V15; masa berlaku input, waktu tunggu situs dan durasi jendela dinilai terpisah | G3–G4 · ukur konflik dan beban pemakai, jangan longgarkan pengikatan akun |
| Jadwal lama dan restore | Pertahankan launcher kompatibel atau migrasikan pemetaan secara reversibel | G3–G5 · satu pemicu, satu pemilik, rollback teruji |
