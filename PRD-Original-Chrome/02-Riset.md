# 02 · Arsip riset komunitas

> Arsip audit atau riset per revisi. Lihat [PRD](PRD.md) dan [status implementasi](04-Backlog.md#status-kode-0021130) untuk keadaan terbaru.

[PRD](PRD.md) · [Audit](01-Audit.md) · [Kontrak](03-Kontrak.md)

**Arsip riset, bukan perintah kerja.** Perbandingan dan rekomendasi mesin di bawah mendahului keputusan terbaru Dani. Browser Use CLI resmi adalah target; Browser Harness langsung hanya riwayat G1. Lihat [peta terkini](08-Audit-Pemetaan.md). Tidak ada izin pemasangan atau percobaan dari lampiran ini.

## Keputusan setelah riset · 31 Desember 2026

| Rujukan | Yang dipakai dalam proyek | Bukti dan batas |
|---|---|---|
| [Browser Use CLI](https://github.com/browser-use/browser-use) | Mesin resmi tanpa modifikasi kode. Plugin mengelola versi; Site Extensions menghubungkannya ke Chrome asli. Browser Harness merupakan dependensi, bukan pengganti CLI. | [G2 · tangkapan halaman](../docs/prd-1.3/G2.md#L435) mencatat PNG dari CLI. [G2 · perubahan versi](../docs/prd-1.3/G2.md#L559) mencatat pembaruan dan rollback di H3. Uji itu tidak menilai apakah Dyra membaca isi gambar. |
| [OpenCLI](https://github.com/jackwener/OpenCLI) | Rujukan untuk memisahkan adapter tiap situs dari inti. | Lihat pembandingan adapter di bawah. Rujukan desain, bukan mesin browser kedua atau paket yang wajib dipasang. |
| [Peekaboo](https://github.com/openclaw/Peekaboo) | Pelengkap untuk aksesibilitas antarmuka Chrome di macOS, misalnya toolbar dan menu. Satu pengarah tindakan, bukan agent tambahan. | [G2 · pemulihan versi](../docs/prd-1.3/G2.md#L572) mencatat uji mandiri di H3. Akses toolbar tidak membuktikan seluruh antarmuka didukung. |

Keputusan aktif ada di [PRD, R02 dan R04](PRD.md) serta [kontrak pengamatan](03-Kontrak.md#pengamatan-dan-tindakan). DOM atau aksesibilitas didahulukan; screenshot untuk pengamatan Dyra adalah opsi terakhir. Rekomendasi di bagian berikut tetap disajikan sesuai tanggal riset awal.

**Potret 25 Desember 2026.** Sumber berupa manifes, kode, dokumentasi produk dan diskusi publik. Gunakan pin untuk reproduksi versi saat audit. Tautan main/produk lain menunjukkan pola pada saat peninjauan, bukan janji kompatibilitas di masa depan. Tidak mengunduh atau memasang paket komunitas ke Chrome. Tidak ada benchmark sendiri dalam riset ini.

## 1 · Mesin: pilihan mana yang paling cocok?

**Rekomendasi awal, sudah digantikan R02:** mulai uji dengan paket Browser Harness resmi secara langsung; buat perbandingan dengan CLI Browser Use. Keduanya bukan dua mesin independen. Satu pengendali per target. Pilih distribusi yang memenuhi kontrak tanpa menyentuh runtime Hermes dan tanpa melewati relay plugin.

| Alternatif | Bukti | Keputusan |
|---|---|---|
| Browser Harness upstream | [Manifest](https://github.com/browser-use/browser-harness/blob/4657d4709ebbbdd13ea387cf0fdfc72f74e8796c/pyproject.toml#L5-L41) menyebut 0.1.16, Python ≥3.11, CLI dan MCP. [README](https://github.com/browser-use/browser-harness/blob/4657d4709ebbbdd13ea387cf0fdfc72f74e8796c/README.md) menjelaskan relasi dengan Browser Use. | Kandidat dasar paling dekat ke mesin yang dipakai Hermes. Pin sendiri, gunakan permukaan CLI terdokumentasi, bukan modul internal daemon. |
| Browser Use CLI | [Manifest](https://github.com/browser-use/browser-use/blob/9eee74e3a830a59669f2e5a0cb1212a02389196d/pyproject.toml#L1-L55) menyebut 1.0.12 dan dependensi Harness 0.1.16. [Panduan](https://github.com/browser-use/browser-use/blob/9eee74e3a830a59669f2e5a0cb1212a02389196d/README.md) membedakan CLI, agen Python dan layanan cloud. | Pilih bila distribusi ini lebih stabil untuk relay/versi target. Tidak perlu cloud, CLI login cloud atau agent AI kedua untuk kendali Chrome lokal. |
| Browser Use Python Agent | [Library](https://github.com/browser-use/browser-use/blob/9eee74e3a830a59669f2e5a0cb1212a02389196d/README.md) menyediakan loop model sendiri dan beberapa jenis browser. | Tidak menjadi pilihan utama: tambahan perencana, biaya, kepemilikan proses dan risiko memakai browser berbeda. |
| Hermes browser bawaan | [Manifest](https://github.com/NousResearch/hermes-agent/blob/08a4f6f0e953b87625e6eac635aec308ae85237b/pyproject.toml#L142-L155) memberi kondisi Python ≥3.14 pada pin Harness. [Executor](https://github.com/NousResearch/hermes-agent/blob/08a4f6f0e953b87625e6eac635aec308ae85237b/tools/browser_use_cli.py) mengurus sesi, daemon dan direktori sendiri. | Pertahankan kompatibilitas provider, jangan mengandalkan mesin yang kebetulan tersedia di host. Uji komputer tanpa dependensi itu. |
| Playwright atau agent-browser sebagai pengganti | [Playwright](https://playwright.dev/docs/pages) dan [agent-browser](https://github.com/vercel-labs/agent-browser) menawarkan primitif kuat. | Ambil pola desain dan pengujian; mengganti semua helper paket lama menambah biaya migrasi tanpa bukti manfaat. |

**Gerbang seleksi, bukan penilaian popularitas.** Jalankan dua kandidat terpisah terhadap rangkaian yang sama: startup tanpa cloud, koneksi hanya ke relay yang dipilih, kontrol bentuk lama, beberapa tugas, nama daemon sendiri, unduhan/unggahan, popup, penghentian, recovery, tidak ada perubahan pada proses Hermes. Semua syarat keras harus lulus. Sesudah itu bandingkan waktu siap, ukuran dependensi, stabilitas CLI dan usaha pemeliharaan. Bila keduanya lulus pilih antarmuka resmi yang lebih stabil; jangan memilih API Python privat hanya karena lebih cepat. Jika keduanya gagal, G1 tetap terbuka.

### Pelajaran dari masalah nyata

- [Skill Harness](https://github.com/browser-use/browser-harness/blob/4657d4709ebbbdd13ea387cf0fdfc72f74e8796c/SKILL.md) dan [changelog](https://github.com/browser-use/browser-harness/blob/4657d4709ebbbdd13ea387cf0fdfc72f74e8796c/CHANGELOG.md) membedakan identitas pemilik dari nama daemon. Pada Chrome lokal, nama baru tidak selalu berarti daemon baru. Desain mengikat sesi pada identitas proses dan endpoint aktual, bukan sekadar nama. Pembagian daemon tidak menyamakan otorisasi tab.
- [Laporan Hermes #135435](https://github.com/NousResearch/hermes-agent/issues/135435) membahas tab tersembunyi yang dibekukan dan konflik pada sesi paralel. Ini laporan komunitas, bukan bukti bug masih terjadi di pin sekarang. [Chrome Page Lifecycle](https://developer.chrome.com/docs/web-platform/page-lifecycle-api) menjelaskan mengapa tab dapat membeku atau dibuang. Jadikan kasus uji; jangan menganggap tab kosong sebagai target pengganti.
- [CDP Target](https://chromedevtools.github.io/devtools-protocol/tot/Target/) dan [Playwright Pages](https://playwright.dev/docs/pages) mendukung pelacakan target dan popup. Pemetaan tugas harus bertahan ketika urutan tab berubah. Pisahkan tab dari identitas dokumen dan dari sesi akun.
- [Perubahan Chrome pada remote debugging](https://developer.chrome.com/blog/remote-debugging-port) menunjukkan switch lama tidak menjamin akses profil default. Pertahankan jalur consent dan koneksi Chrome asli yang ada; jangan mengganti profil saat gagal.

## 2 · Katalog yang benar-benar siap pakai

Pola terkuat bukan “simpan seluruh DOM”. Pisahkan **pencarian kemampuan**, **penemuan kontrol saat ini**, dan **orkestrasi aksi dengan bukti hasil**. Tidak ditemukan satu paket yang sekaligus menjamin seluruh kebutuhan ini, kesetaraan plugin terpasang dan integrasi privat Hermes.

| Referensi komunitas | Pola yang berguna | Penyesuaian untuk Original Chrome |
|---|---|---|
| [Browserbase Browse / Browse.sh](https://github.com/browserbase/browse-plugin/blob/main/skills/browse/SKILL.md#L396-L425) | Pencarian skill dengan unit situs/tugas, bukan seluruh katalog dimuat ke model. | Indeks lokal per origin, rute, tujuan dan versi. Tampilkan hanya kandidat relevan. Pencarian publik tidak boleh mengirim URL privat. |
| [OpenCLI](https://github.com/jackwener/OpenCLI) | Adapter banyak situs dan primitif umum dalam satu antarmuka. | Pertahankan paket yang bisa dilepas. Tidak memindahkan nama situs ke inti, tidak mengganti Chrome dengan transport OpenCLI. |
| [Actionbook](https://github.com/actionbook/actionbook/blob/main/skills/extract/SKILL.md) | Mencari panduan berdasarkan situs dan maksud sebelum bereksplorasi. | Gunakan pencarian sebagai saran, bukan izin menjalankan instruksi pihak ketiga. Tidak memerlukan API eksternal untuk membuka situs baru. |
| [Workflow Use](https://github.com/browser-use/workflow-use) | Alur deterministik dengan variabel dan fallback ketika langkah gagal. | Adaptasi batas langkah dan parameter. Jangan merekam semua aktivitas Dani atau mengulang aksi berisiko karena fallback. |
| [Stagehand · deterministic agent](https://github.com/browserbase/stagehand/blob/main/packages/docs/v3/best-practices/deterministic-agent.mdx) | Cache alur dan invalidasi ketika situs berubah. | Invalidasi kontrol atau varian yang gagal, bukan menghapus pengetahuan semua situs. Usia saja bukan bukti kontrol aman. |
| [Playwright Locators](https://playwright.dev/docs/locators) dan [Actionability](https://playwright.dev/docs/actionability) | Prioritaskan peran, label, kontrak stabil, kecocokan tunggal, elemen terlihat dan siap. | Tujuan kontrol lebih penting dari urutan anak DOM. Ikat ke form, area, akun dan target. |
| [Vercel agent-browser](https://github.com/vercel-labs/agent-browser) | Referensi elemen berlaku untuk snapshot saat ini. | ID elemen sementara, URL sensitif, selector hasil satu tangkapan dan koordinat klik bukan katalog permanen. |
| [Browser Use Discussion #3856](https://github.com/browser-use/browser-use/discussions/3856) | Permintaan komunitas untuk mengubah hasil eksplorasi menjadi locator reusable. | Bukti kebutuhan, bukan jaminan ada API stabil. Plugin menyimpan kontrak semantik sendiri. |
| [WebMCP · Chrome](https://developer.chrome.com/docs/modern-web-guidance/guides/webmcp/webmcp) | Situs dapat mendeskripsikan kemampuan terstruktur. | P2: sumber kandidat tambahan bila tersedia. Tidak menyerahkan pemilihan akun, izin atau penilaian hasil kepada deskripsi situs. |

**Sumber katalog awal:** (1) paket lokal aktif yang sudah valid, (2) pengetahuan lokal yang terverifikasi, (3) DOM dari tugas saat ini, (4) impor komunitas secara eksplisit. Impor dipetakan ke format internal; metadata sumber, izin penggunaan, versi dan bukti validasi harus tercatat. Jangan langsung menjalankan kode dari hasil pencarian. Paket pihak ketiga tidak wajib tersedia dan tidak boleh menjadi prasyarat akses situs.

**Batas klaim:** contoh komunitas tidak membuktikan salah satu repositori punya paket siap pakai yang cocok dengan format, bahasa UI, akun atau situs Dani hari ini. “Katalog tersedia” berarti diuji pada konteks yang dinyatakan, bukan janji semua halaman di internet siap.

## 3 · Kredensial dan pengalaman jarak jauh

| Referensi | Yang layak dipakai | Yang tidak boleh diasumsikan |
|---|---|---|
| [ChatGPT Cloud Browser](https://help.openai.com/en/articles/20001280-using-cloud-browser-in-chatgpt) | Situs tujuan terlihat, input dipisah dari percakapan/model, lanjut setelah login. | Ini acuan pengalaman produk, bukan API untuk mengendalikan Chrome lokal. |
| [Hermes Browser Credentials](https://github.com/junhoolee/hermes-browser-credentials) | Halaman sekali pakai melalui jaringan privat, macOS dan Slack. | Bukan dukungan langsung untuk Telegram, sesi Site Extensions atau target browser yang tepat. |
| [Agentic Secrets](https://github.com/arik-web/agentic-secrets) | Permintaan input ke jendela lokal lalu Keychain; agent tidak perlu menerima nilai. | UI lokal saja tidak membantu ketika Dani jauh dari Mac. |
| [Telegram Hermes Mini App](https://github.com/ruimgoncalves/telegram-hermes-miniapp) | Kartu dan formulir mini sebagai pola antarmuka. | README menyebut localStorage; [kode layanan](https://github.com/ruimgoncalves/telegram-hermes-miniapp/blob/main/services/secrets-api/server.py) membahas .env. Tidak adopsi penyimpanannya. |
| [Telegram Mini Apps](https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app) | Validasi initData pada layanan, kesegaran auth_date dan identitas pengirim. | `sendData` menghasilkan pesan layanan. Jangan menggunakannya untuk nilai privat. TLS, jaringan, WebView dan pengikatan tugas tetap harus diuji. |
| [Hermes Passwords & Logins](https://hermesagent.com/docs/user-guide/features/credential-vault) dan [Vault Plugin](https://hermesagent.com/docs/developer-guide/browser-vault-plugin) | Saved login dan TOTP opsional, gunakan jika manager yang diminta tersedia. | Pendaftaran login backend dibatasi sumber terpercaya. Plugin lokal tidak otomatis bisa mendaftarkan backend ke Vault. |
| [Keychain generic password](https://developer.apple.com/documentation/security/ksecclassgenericpassword) dan [sinkronisasi](https://developer.apple.com/documentation/security/ksecattrsynchronizable) | Penyimpanan generik terkelola OS, ruang nama plugin, kebijakan lokal non-sinkron. | Generic item bukan entri login Chrome. Akses item dan prompt OS perlu diuji di konteks proses sebenarnya. |
| [Apple Passwords](https://support.apple.com/en-gb/guide/passwords/mchlf7ac261e/mac) dan [Google Password Manager](https://support.google.com/chrome/answer/95606?hl=en) | Manfaatkan pemilih/autofill yang ditawarkan oleh Chrome pada profil aktif. | Jangan mengasumsikan ekstensi tersedia di semua profil, passkey mengekspor sandi, atau login selalu tanpa verifikasi. |
| [1Password SDK](https://developer.1password.com/docs/sdks/load-secrets/) | Referensi item dan field sebagai konsep terpisah dari nilai. | Tidak berarti 1Password harus dibeli atau nilainya boleh masuk ke model. |
| [OWASP Secrets Management](https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html) dan [Logging](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html) | Minimalisasi paparan data dan pembatasan isi log. | Masking akhir saja tidak cukup jika data sudah masuk prompt atau file sementara. |

## 4 · Batas integrasi Hermes Main

- [Browser Provider](https://hermesagent.com/docs/developer-guide/browser-provider-plugin): provider mengelola sesi dan mengembalikan endpoint, bukan mengganti executor. Karena itu memerlukan pengarah milik plugin; jangan mendaftarkan ulang nama tool native.
- [Python SDK](https://hermesagent.com/docs/developer-guide/plugins/sdk-guide) dan [ekspor provider di pin Main](https://github.com/NousResearch/hermes-agent/blob/08a4f6f0e953b87625e6eac635aec308ae85237b/hermes_sdk/providers.py#L60-L86): utamakan `plugin.provider` dan API publik. Inventaris hook lawas, pekerjaan terjadwal, pembatalan dan wait/resume **per kemampuan**. Bila belum tercakup SDK, gunakan API resmi yang didokumentasikan untuk versi yang didukung hanya di adapter, atau catat gap. Jangan menambal host.
- [Public API](https://hermesagent.com/docs/developer-guide/plugins/public-api) dan [Desktop SDK](https://hermesagent.com/docs/developer-guide/desktop-plugin-sdk): verifikasi alat, kemampuan dialog terlindungi, pengiriman tombol dan callback di setiap platform. Jika sebuah antarmuka tidak mendukung input privat, berikan tautan ke permintaan yang sama melalui UI privat terautentikasi. Jangan menurunkan keamanan ke input chat biasa.

**Pertanyaan yang hanya bisa dijawab eksperimen:** apakah CLI upstream mematuhi endpoint relay tanpa membuat daemon salah, bagaimana Hermes Main memilih jalur mandiri ketika alat native juga terdaftar, apakah sesi interaktif dapat dipulihkan tanpa menggandakan tugas, apakah Mini App berfungsi di jaringan privat Dani, dan apakah setiap paket historis berjalan tanpa lingkungan Hermes. Semuanya menjadi gerbang pengujian, bukan asumsi rilis.

## CDP dan jendela Chrome

**Riset tambahan untuk R03.** Membedakan tab latar belakang, jendela yang diminimalkan, dan halaman tanpa jendela. Rujukan berikut bukan bukti uji pada Chrome Dani, bukan dependensi baru dan bukan perubahan pilihan mesin.

| Pertanyaan | Hasil riset dan relevansi |
|---|---|
| Bisa terhubung tanpa membuka jendela baru? | **Bisa pada tingkat koneksi**, jika Chrome sudah berjalan dan endpoint CDP tersedia. [Puppeteer](https://pptr.dev/guides/browser-management#connecting-to-a-running-browser) membedakan menyambung dari meluncurkan browser. Koneksi browser berbeda dari target halaman yang diperlukan untuk mengoperasikan situs. |
| Perlukah Chrome di depan? | [Browser Use CLI](https://github.com/browser-use/browser-use/blob/main/skills/browser-use/SKILL.md) dan [Browser Harness](https://github.com/browser-use/browser-harness/blob/main/interaction-skills/connection.md) membedakan bekerja pada tab sendiri di latar belakang dari menampilkan tab. Ini mendukung prinsip tidak mengganggu layar; tidak membuktikan semua situs bekerja saat jendela diminimalkan. |
| Bagaimana meminimalkan dan memulihkan? | [CDP Browser](https://github.com/ChromeDevTools/devtools-protocol/blob/master/pdl/domains/Browser.pdl) dan [implementasi Chromium](https://github.com/chromium/chromium/blob/main/chrome/browser/devtools/protocol/browser_handler.cc) menyediakan `Browser.getWindowForTarget`, `Browser.getWindowBounds` serta `Browser.setWindowBounds` dengan keadaan `minimized` dan `normal`. [ChromeDriver](https://github.com/chromium/chromium/blob/main/chrome/test/chromedriver/chrome/chrome_impl.cc) membaca ulang keadaan; [Puppeteer](https://pptr.dev/guides/window-management) juga membedakan pemulihan dari perubahan ukuran. Gunakan keadaan aktual, bukan ukuran jendela atau keberhasilan pengiriman perintah saja. |
| Mengapa chatbot perlu bukti per langkah? | [Page Visibility](https://developer.mozilla.org/en-US/docs/Web/API/Page_Visibility_API), [siklus halaman Chrome](https://developer.chrome.com/docs/web-platform/page-lifecycle-api) dan [pembatasan timer](https://developer.chrome.com/blog/timer-throttling-in-chrome-88) menjelaskan bahwa situs bisa menunda pembaruan, Chrome dapat memperlambat timer atau membekukan halaman. Koneksi belum membuktikan pesan baru tampil, terbaca atau terkirim. |
| Bisa membuka halaman yang tidak tampil sebagai tab? | [Target.createTarget](https://github.com/ChromeDevTools/devtools-protocol/blob/master/pdl/domains/Target.pdl) punya opsi eksperimental `hidden`. Target tidak ada di bilah tab, terikat sesi dan tidak dapat digabung dengan `newWindow: true`. [Chromium](https://github.com/chromium/chromium/blob/main/content/browser/devtools/protocol/hidden_target_manager.cc) membuat konten itu tanpa komposisi grafis biasa. Ini bukan jendela yang dapat dipulihkan dengan mengubah `windowState`. Tidak disamakan dengan minimize dan tidak dipilih sebagai jalur baru. |

**Bukti proyek.** `docs/prd-1.3/G5.md:8` mencatat dua tugas pada proses Chrome yang sama dengan urutan jumlah jendela **0 → 1 → 2 → 1 → 0**. Jadi tidak membuka instance Chrome baru bukan berarti tidak ada jendela selama tugas. Pada `843c8f6`, `relay.py:291–351` memeriksa profil melalui halaman awal milik tugas. Itu berbeda dari koneksi CDP tingkat browser. Belum terbukti bahwa sesi situs pada profil asli bisa dijalankan sepenuhnya tanpa jendela melalui jalur plugin saat ini.

**Keputusan produk:** [jendela tugas dinamis](03-Kontrak.md#jendela-tugas-dinamis), bukan pergantian ke browser lain. [Pembuktian](05-Verifikasi.md#bukti-jendela-dinamis) harus membedakan kemajuan saat minimize dari kemajuan yang baru terlihat setelah jendela dipulihkan.

## Pemakaian bersama dan durasi

**Milik agent tidak berarti hanya agent yang boleh memakai.** [Panduan Browser Use CLI](https://github.com/browser-use/browser-use/blob/main/skills/browser-use/SKILL.md#L40-L44) membedakan pemilik tab dan tab yang dipertahankan saat tugas selesai. Ini mendukung pemisahan agent, tetapi tidak mengenali orang yang sedang membaca tab itu. [CDP Target](https://github.com/ChromeDevTools/devtools-protocol/blob/master/pdl/domains/Target.pdl) menghubungkan tab dengan pembukanya, bukan dengan orang yang mengeklik tautan.

**Bisakah Dyra tahu Dani sedang memakai tab?** Fokus, perubahan editor, gulir dan langkah yang tidak sesuai dengan aksi Dyra adalah petunjuk, bukan kepastian. Situs dapat memperbarui diri; Dani juga bisa membaca tanpa mengeklik. [UserActivation](https://developer.mozilla.org/en-US/docs/Web/API/UserActivation) membedakan aktivasi terkini dan sebelumnya, bukan identitas. Bahkan klik otomatis dalam [uji Playwright](https://github.com/microsoft/playwright/blob/main/tests/page/page-click.spec.ts#L325-L340) menghasilkan [`isTrusted`](https://developer.mozilla.org/en-US/docs/Web/API/Event/isTrusted) bernilai benar. Bedakan bukti bahwa keadaan berubah dari dugaan tentang pelakunya. [Locators](https://playwright.dev/docs/locators) memberi contoh mencari ulang elemen setelah halaman berubah, bukan jaminan aman menimpa isinya.

**Beda kanal.** [Hermes Main](https://github.com/NousResearch/hermes-agent/blob/main/gateway/session.py#L689-L738) membentuk kunci sesi dari konteks yang mencakup profil dan platform. Telegram dan WhatsApp tidak otomatis berbagi satu sesi. Keberhasilan melanjutkan tugas dalam satu percakapan tidak membuktikan pengenalan pemilik lintas kanal.

**Durasi.** [Chrome](https://developer.chrome.com/blog/timer-throttling-in-chrome-88) dapat memperlambat timer halaman tersembunyi; [halaman beku](https://developer.chrome.com/docs/web-platform/page-lifecycle-api) dapat menunda callback. Karena itu hitung mundur tidak bisa dibuktikan hanya dengan timer di tab. [Hermes](https://hermesagent.com/docs/user-guide/features/cron) mendukung tugas sekali jalan, tetapi itu tidak membuktikan penutupan jendela yang tepat. Tidak ada mekanisme penjadwalan baru yang dipilih atau diaktifkan dalam audit ini.
