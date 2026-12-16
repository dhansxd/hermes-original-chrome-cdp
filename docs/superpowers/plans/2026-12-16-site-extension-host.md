# Rencana implementasi fondasi ekstensi situs

> Kerjakan sendiri dengan `superpowers:executing-plans` sesuai aturan repo. Tanda `[ ]` berarti pekerjaan belum selesai.

**Tujuan** — Membuktikan satu versi plugin dapat menerima, memakai dan melepas ekstensi situs yang menyediakan kontrol langsung, otomasi kode atau otomasi dengan LLM.

**Arsitektur** — Pertahankan provider Chrome dan operasi native. Perluas pengelola katalog lokal agar mengenali kontrol bernama dan kode pekerjaan opsional. Jalankan pekerjaan yang dipilih lewat Hermes, dengan riwayat di luar paket.

**Teknologi** — Python, JSON, SQLite, Hermes, Browser Harness dan Chrome asli melalui CDP. Gunakan pustaka dan perangkat uji yang tersedia di repo.

**Spesifikasi** — [PRD](../specs/2026-12-16-site-extensions-design.md) · [Audit riwayat](../../SITE-PACKAGES-REVIEW.md#riwayat-tindakan-dapat-tertukar) · [Kontrak provider](../../../PLAN.md#site-extensions-experiment)

## Batas pekerjaan

- Gunakan `codex/chrome-site-extensions`. Pembanding provider ialah `6b9b106`, pembanding kode eksperimen ialah `1d97dbe`. Pertahankan registrasi, handler dan schema native. Jangan mengubah core Hermes, Browser Harness, 9Router, profil default atau cabang lama.
- Gunakan profil Hermes sementara, halaman loopback dan data sintetis. Lindungi tab manual, tab tugas lain dan retensi yang diminta. Tidak ada pembuatan konten nyata, pengiriman eksternal atau penyalinan cookie.
- Hermes menyusun katalog saat diminta. Jangan merekam klik, menjalankan kode saat mendeteksi domain atau memasang repo luar. Pemilihan sumber dan adaptasi untuk situs tertentu menunggu permintaan terpisah.
- Nama fungsi baru di bawah adalah usulan antarmuka, belum tersedia. Pertahankan pemanggilan format 1 yang sudah dipakai untuk membaca katalog. Setiap tahap memuat pengujian gagal, perubahan terkecil, uji ulang dan pemeriksaan regresi.

## Urutan dan lokasi kerja

| Tahap | Hasil mandiri | Lokasi utama |
|---|---|---|
| [F1](#f1-riwayat-terpisah) | Identitas situs dan efek stabil | `site_observer.py`, `site_actions.py` |
| [F2](#f2-pembacaan-terjadwal-tanpa-agent) | Pemeriksaan terjadwal tanpa model yang bisa melanjutkan riwayat | `plugin.py`, `site_observer.py`, pelaksana lokal `site_runner.py` |
| [F3](#f3-siklus-hidup-paket) | Pengelolaan paket per profil | `site_packages.py` |
| [F4](#f4-kontrol-siap-pakai) | Akses langsung dari permintaan biasa | `site_reader.py`, `skills/chrome-profiles/SKILL.md`, `plugin.py` |
| [F5](#f5-otomasi-kode) | Kode berjalan dengan nol panggilan model | `site_runner.py`, ekstensi uji |
| [F6](#f6-model-opsional) | Model dipakai hanya pada langkah yang relevan | `site_runner.py`, akses model Hermes |
| [F7](#f7-pelepasan-dan-regresi) | Provider bebas logika sosial permanen | `site_actions.py`, `site_observer.py`, `site_packages.py`, `plugin.py`, `plugin.yaml` |

Mulai implementasi dari F1. F2 menguji batas integrasi paling awal. F3 dan F4 cukup menggunakan jalur interaktif. Bila F2 menemukan batas penjadwal, lanjutkan keduanya dan catat fungsi otomatis mana yang masih tertahan. Uji F5 dan F6 hanya untuk pemicu yang sudah terbukti. Tahap 0–6 dalam catatan lama adalah pembanding historis.

## F1 Riwayat terpisah

**Mengapa pertama** — Pemasangan ulang sekarang bisa mengulang tindakan yang sudah berhasil. Memindahkan paket bisa membawa status situs A ke situs B. Perbaikan ini dapat diuji tanpa menambahkan ekstensi baru.

**Saat ini** — `observe_site` dan `act_site` menghitung `_key(package, account, spec['kind'])`. Dua fungsi itu harus memakai satu definisi. Pertahankan `package` untuk pemilihan versi dan ikatan job.

- [ ] Tambahkan kasus berikut di `PublishingTests` dalam `tests/test_site_publishing.py`. Gunakan dua origin loopback berbeda dan perangkat uji bawaan.

```python
def test_new_origin_does_not_inherit_comment(self):
    self.parent()
    self.origin = 'http://127.0.0.1:8282'
    self.install('comment', '2')
    self.assertEqual(self.comment(text=self.content)['status'], 'unbound')
    self.assertEqual(self.clicks, 0)

def test_copy_keeps_publication_history(self):
    self.assertEqual(self.publish(), 'verified')
    self.install('post', '2')
    disable_site('post')
    path = self.home / 'source.json'
    package = json.loads(path.read_text())
    package['id'] = 'copy'
    path.write_text(json.dumps(package))
    install_site(lambda expr: True, path)
    self.rows = []
    observe_site(self.js, None, 'copy', 'shop', start=True)
    result = act_site(self.js, 'copy', 'shop', 'daily',
                      action='publish', text=self.content)
    self.assertEqual(result['status'], 'already_handled')
    self.assertEqual(self.clicks, 1)
```

- [ ] Lakukan uji berikut sebelum memperbaiki kode. Simpan hasil kedua kasus. Jalankan juga uji pembaruan versi pada origin yang sama dan tambahkan pemindahan publikasi ke origin berbeda. Ulangi saat dua job berjalan bersamaan.

```sh
hermes --run-module unittest discover -s tests -p 'test_site_publishing.py'
```

**Bukti awal.** Pada 16 Desember 2026 dua contoh di atas dijalankan dalam salinan sementara `1d97dbe` dengan Hermes 1.0.2, Python 3.14.9 dan macOS 27.2.1. Dari 14 tes, 12 tes lama lulus dan kedua tes baru gagal. Keduanya menghasilkan `verified` saat yang diharapkan masing-masing `unbound` dan `already_handled`. Berkas tes di repo belum diubah.

- [ ] Di `site_observer.py`, gunakan origin yang sudah dicocokkan oleh `resolve_site`. Sediakan satu fungsi identitas untuk pengamatan dan eksekusi. Di `site_actions.py`, gunakan fungsi yang sama pada penulisan niat, pembacaan bukti dan rekonsiliasi. Bentuk minimal untuk simulasi saat ini adalah sebagai berikut.

```python
def effect_stream(origin: str, account: str, effect: str) -> str:
    return _key('site-v2', origin, account, effect)
```

- [ ] Untuk format 1, gunakan jenis operasi sebagai `effect`. Untuk pekerjaan baru, identitas efek logis harus tetap sama bila paket berganti nama. Pertahankan kunci sasaran dan kejadian. Bedakan daftar atau cakupan pengamatan yang berbeda di situs yang sama dari bukti efek yang sama. Jangan tambahkan nama file, ID job, versi atau rute tampilan sebagai pembeda efek.
- [ ] Tambahkan uji migrasi di `tests/test_site_observer.py`. Buat riwayat lama berisi satu hasil pasti dan satu hasil belum pasti. Pertahankan data lama. Pindahkan catatan yang terkait dalam satu transaksi hanya jika asalnya bisa dibuktikan. Jangan menyimpulkan asal dari manifest aktif saja. Jika ambigu, tahan tindakan yang berpotensi berulang sambil merekonsiliasi. Jangan mengosongkan riwayat atau memutar ulang seluruh daftar.
- [ ] Ulangi empat skenario [audit](../../SITE-PACKAGES-REVIEW.md#riwayat-tindakan-dapat-tertukar) di `tests/live_site_publishing.py`. Tutup sesi antara A, salinan A dan B. Periksa jumlah efek pada server lokal, termasuk ketika B sudah dibaca ulang.

**Lulus** — A menghasilkan satu efek untuk kejadian yang sama. B tidak memakai bukti A dan tidak bertindak sebelum memiliki konteks sendiri. Dua kejadian berbeda tetap dapat diproses. Catatan lama yang meragukan tidak berubah menjadi izin untuk mengulang.

## F2 Pembacaan terjadwal tanpa agent

**Risiko teknis** — Pada Hermes `750c82d8c6ea`, [identitas cron](https://github.com/NousResearch/hermes-agent/blob/750c82d8c6ea29fe0d431cd71d4baef86692eb64/cron/execution_identity.py#L1) terikat pada proses host. [Skrip](https://github.com/NousResearch/hermes-agent/blob/750c82d8c6ea29fe0d431cd71d4baef86692eb64/cron/scheduler_script.py#L511) berjalan di proses terpisah. [Hook plugin](../../../plugin.py#L860) hanya memanggil `record_run` ketika identitas host tersedia.

- [ ] Simpan percobaan audit sebagai `tests/live_site_no_agent.py`. Gunakan profil sementara dari `ActionFixture` di `tests/live_site_actions.py`, dispatcher dari `tests/native_host.py` dan dua job lokal dengan halaman yang sama. Pilih interpreter Python Hermes secara eksplisit bila instalasi sementara tidak memiliki interpreter bawaan. Panggil `trigger_job` lalu `tick` seperti di `tests/live_site_observer.py`.
- [ ] Catat kedua hasil pembanding. Pemeriksaan melalui agent simulasi menghasilkan `matched` dan `baseline`. Jalur `no_agent` menghasilkan `matched` dan `missing_state`, tanpa panggilan model. Pemeriksaan kedua setelah satu entri baru harus menemukan tepat satu kejadian.
- [ ] Ikat pekerjaan lokal ke profil, perangkat, situs, akun bila ada, ID ekstensi dan nama pekerjaan saat dibuat. Gunakan peluncur di direktori skrip profil Hermes yang merujuk ke ikatan tersimpan itu. Saat berjalan, baca ikatan aktif dan buat identitas percobaan lokal terpisah. Jangan membuat identitas cron palsu atau menulis langsung ke basis data penjadwal Hermes.
- [ ] Buktikan pembacaan ulang melalui catatan pemantauan yang hanya menyimpan kemajuan pekerjaan tersebut. Pertahankan pemeriksaan `ctx.current_cron_execution()` pada jalur lamanya. Ikatan lokal tidak dapat digunakan sebagai bukti waktu penjadwalan ataupun sebagai tiket pengiriman. Uji peluncur lama setelah penghapusan dan pemasangan ulang paket.
- [ ] Di `site_runner.py`, uji satu tugas milik pelaksana dengan jalur `handle_function_call` yang memicu hook sesuai [audit](../../SITE-EXTENSIONS-AUDIT.md). Tutup sesi dalam pembersihan akhir. Buktikan dukungan pada versi Hermes yang terpasang. Jangan mengganti handler, memakai `ctx.dispatch_tool` yang melewati hook pada pembanding, atau mengimpor pembantu tes dalam produksi.
- [ ] Untuk pemantauan, ikat hasil dengan identitas entri yang diamati di situs. Untuk tindakan per jadwal, buktikan sumber waktu kejadian yang dimaksud, uji keterlambatan dan pengulangan. Jika Hermes tidak menyediakannya secara andal ke skrip, catat batas itu dan jangan aktifkan tindakan tersebut. Jangan memakai waktu saat proses dimulai sebagai pengganti.
- [ ] Uji job dinonaktifkan, perubahan akun, dua tugas pada profil yang sama, penghentian saat browser terbuka, kegagalan skrip, restart dan jendela milik pengguna. Periksa penghitung model utama dan tambahan dari server uji.

**Lulus untuk pemantauan** — Tugas baru membaca status sebelumnya tanpa giliran agent utama, memilih target tepat, memanggil model nol kali dan menutup hanya jendelanya sendiri. Nyatakan hasil uji waktu jadwal secara terpisah.

## F3 Siklus hidup paket

**Lokasi** — Kembangkan `site_packages.py` dan `tests/test_site_packages.py`. Gunakan direktori versi, indeks profil dan mekanisme pemulihan yang ada. `package_lifecycle.py` tetap mengelola uninstall plugin secara keseluruhan.

- [ ] Gunakan [contoh format 2](../specs/2026-12-16-site-extensions-design.md#rancangan-paket-situs) untuk ekstensi riset dan manifest formulir tanpa `automations`. Uji bahwa format 1 masih terbaca dan versi sekarang menolak format 2.
- [ ] Pertahankan `install_site(js, path)` untuk JSON lama. Tambahkan dukungan direktori dengan `manifest.json` dan `automation.py` opsional. Simpan isi lengkap versi, termasuk hash modul bila ada. Baca manifest sebagai data. Uji bahwa mendaftar, memasang dan melihat paket tidak menjalankan modul.
- [ ] Gunakan kembali `disable_site(name)` dan `restore_site(js, name, version)` untuk mematikan, mengaktifkan kembali dan memulihkan. Sediakan `remove_site(name)` untuk mencabut akses dan menghapus versi paket itu saja. Lepas ikatan job terkait. Bila proses putus, indeks tidak boleh menghidupkan kembali paket dari sisa berkas.
- [ ] Uji pembaruan gagal, ID sama dengan isi berbeda, pemuatan ulang, profil berbeda dan pembaruan saat sesi aktif. Tugas memakai satu versi selama berjalan, tetapi pencabutan harus berlaku sebelum efek berikutnya. Jangan biarkan pemasangan ulang ID sama menghidupkan tugas lama.

**Lulus** — Pasang dua paket, perbarui dan pulihkan satu, nonaktifkan, aktifkan, hapus lalu muat ulang. Paket kedua, riwayat dan instalasi plugin tetap utuh. Belum ada job baru.

## F4 Kontrol siap pakai

**Lokasi** — `site_reader.py`, `site_packages.py`, `plugin.py` untuk deskripsi skill, `skills/chrome-profiles/SKILL.md`, `tests/test_site_reader.py` dan `tests/live_site_packages.py`.

- [ ] Uji kontrol mandiri tanpa akun, beberapa kontrol pada halaman yang sama, dan dua tombol serupa di baris formulir berbeda. Pada pembanding, `read_site(js, account, target)` memerlukan akun dan objek serta hanya memberi status.
- [ ] Pertahankan `read_site` untuk format 1. Untuk format 2, usulkan `list_controls(js)` yang mengembalikan nama paket dan kontrol relevan, serta `resolve_control(js, package, name, *, account=None, target=None)` yang mengembalikan status dan acuan untuk operasi native pada halaman saat itu. Tolak kecocokan ganda yang belum terpilih. Jangan menyimpan koordinat atau ID node dalam paket.
- [ ] Hubungkan hasil resolusi ke operasi native di `browser_exec`. Gunakan tombol dan periksa perubahan halaman setelah `matched`. Uji penggantian node, label berubah, target tertutup, dua selector untuk satu node, tab berbeda, pergantian akun dan redirect. Cari ulang saat keadaan berubah.
- [ ] Sebutkan katalog di deskripsi dan isi skill yang sudah ada. Jalankan permintaan biasa “Buka hasil paling baru” lalu “Buka rincian pesanan contoh A17” dalam tugas terpisah pada dua situs uji. Periksa jejak kontrol sebelum penelusuran DOM umum. Catat terpisah hasil agent asli dan respons model terprogram.

**Lulus** — Tanpa instruksi nama file atau helper, Hermes menemukan dan memakai kontrol, lalu memverifikasi hasil. Situs tanpa ekstensi tetap dapat dijelajahi secara native.

## F5 Otomasi kode

**Lokasi** — `site_runner.py`, `site_reader.py`, `site_packages.py`, `tests/live_site_no_agent.py`, ekstensi sintetis di `tests/fixtures/sites/riset/` dan `tests/fixtures/sites/formulir/`. Gunakan direktori sementara untuk salinan terpasang.

- [ ] Mulai dari satu pekerjaan `hitung_baru`. Verifikasi pemasangan saja tidak memicunya. Aktifkan job di profil sementara dan uji satu pemanggilan saat model tidak tersedia.
- [ ] Pelaksana memeriksa ikatan aktif, memilih satu versi, lalu memanggil fungsi bernama dari manifest di proses pekerjaan. Untuk contoh riset, gunakan `hitung_baru(context, inputs)`. Konteks menyediakan pemanggilan browser milik tugas dan akses kemajuan pekerjaan. `inputs` berisi masukan pengguna untuk pekerjaan tersebut. Uji hasil `{"status": "ok", "new": 1}` saat hanya entri `A17` yang baru. Nama fungsi dan cara membaca entri hanya ada dalam ekstensi uji. Hindari proses latar baru dan registrasi tool per situs.
- [ ] Uji daftar kosong, satu entri, entri duplikat, restart, pekerjaan bersamaan, kegagalan sesudah aksi dan penghentian saat menunggu. Gunakan satu perubahan lokal yang dapat diamati untuk memastikan hasil yang belum pasti tidak diulang secara buta.
- [ ] Tambahkan pekerjaan dengan nama lain melalui pembaruan paket saja. Hapus pekerjaan itu dan pastikan kontrol bersama serta `hitung_baru` tetap berjalan. Periksa hasil penghentian setelah paket dicabut saat proses masih berjalan.

**Lulus** — Kode memakai kontrol `terbaru` dari F4. Entri baru diproses sesuai kejadian, model utama dan tambahan tidak menerima permintaan, dan penjadwal tidak membuka giliran agent.

## F6 Model opsional

**Lokasi** — `site_runner.py`, `plugin.py` jika perlu akses konteks host, `tests/fixtures/sites/riset/automation.py` dan `tests/live_site_no_agent.py`.

- [ ] Tambahkan `ringkas_baru` pada ekstensi riset. Uji dengan server model tiruan yang mencatat jumlah permintaan. Buktikan di mana kode pekerjaan dapat meminta model pilihan melalui konteks Hermes. [Akses model](https://hermesagent.com/docs/developer-guide/plugin-llm-access) pada host dan ketersediaannya di proses job perlu dibedakan.
- [ ] Jalankan perbandingan berikut dengan keadaan awal yang sama. Hitungan ini adalah target untuk contoh ringkasan satu langkah.

| Keadaan | Panggilan model | Hasil |
|---|---:|---|
| Daftar kosong | 0 | Tidak ada ringkasan |
| Satu entri baru | 1 | Hasil sesuai respons sintetis |
| Entri sama pada siklus berikutnya | 0 | Tidak diulang |
| Layanan model gagal | 1 percobaan | Pekerjaan model melaporkan kegagalan, entri tidak ditandai selesai |
| Ringkasan nonaktif, penghitungan aktif | 0 | Penghitungan berjalan dan kontrol tersedia |

- [ ] Uji bahwa dua pekerjaan yang membaca entri yang sama punya kemajuan masing-masing. Menghitung entri tidak boleh membuatnya hilang dari antrean ringkasan. Pisahkan isi halaman dari kendali tujuan, profil, tindakan dan jadwal.
- [ ] Gunakan model yang dikonfigurasi pengguna. Uji dukungan model Hermes, endpoint lokal dan layanan API melalui konfigurasi yang tersedia. Catat masing-masing sebagai teruji atau belum teruji. Simpan kredensial di luar paket. Bila suatu jalur belum tersedia, pertahankan pekerjaan kode tanpa model.

**Lulus** — Satu paket menyediakan tiga cara penggunaan. Menonaktifkan fitur LLM atau mengganti sumbernya tidak mengubah pekerjaan kode dan akses kontrol langsung.

## F7 Pelepasan dan regresi

**Lokasi** — Periksa `site_actions.py`, `site_observer.py`, `site_packages.py`, `plugin.py`, `plugin.yaml`, `tests/test_provider.py`, `tests/test_site_actions.py`, `tests/test_site_publishing.py`, `tests/live_site_actions.py`, `tests/live_site_publishing.py` dan `tests/fixtures/sites/`.

- [ ] Simpan keluaran pembanding untuk penerimaan permintaan, balasan DM, komentar dan posting pada simulasi. Gunakan skenario gangguan dan kriteria pengulangan dalam [catatan 4](2026-12-16-site-actions.md) dan [catatan 5](2026-12-16-site-publishing.md).
- [ ] Pindahkan aturan UI, jenis pekerjaan, bukti khusus situs dan penyusunan draf sosial ke ekstensi uji. Pertahankan fungsi umum untuk pemeriksaan versi, kepemilikan, status dan pemanggilan model. Uji kesetaraan di simulasi sebelum melepas cabang khusus dari runtime. Jangan mengangkat batas loopback pada kode simulasi lama.
- [ ] Lepas registrasi permanen `site_draft` dari kode dan manifest bila penggantinya lulus. Periksa helper, deskripsi skill, daftar tool, dan perilaku profil kosong. Pastikan skill menjelaskan standar umum, tanpa mewajibkan pengetahuan situs tertentu.
- [ ] Hapus paket sosial, mulai ulang host, jalankan katalog riset dan formulir. Ulangi dengan semua paket dilepas. Pastikan penonaktifan dan penghapusan tidak meninggalkan job yang menjalankan efek.
- [ ] Perbarui `README.md`, `docs/TUTORIAL.md`, `skills/chrome-profiles/SKILL.md`, `PLAN.md` dan `HANDOFF.md` berdasarkan fitur yang benar-benar lulus. Sertakan satu contoh minimal pembuatan paket, pemasangan, pembaruan, dan pelepasan.

**Lulus** — Provider dapat dimuat saat direktori ekstensi kosong. Uji browser biasa, login, formulir, privasi sesi dan pembersihan tetap setara dengan pembanding. Tidak ada modul atau tool sosial yang wajib ada untuk situs lain.

## Verifikasi setiap tahap

Dari akar checkout, jalankan kelompok unit relevan sebelum dan sesudah perubahan. Catat hasil pembanding dan kandidat secara terpisah.

```sh
hermes --run-module unittest discover -s tests -p 'test_site_*.py'
hermes plugins validate .
hermes --run-module unittest discover -s tests -p 'test_*.py'
git diff --check
```

| Tahap | Perintah tambahan pada profil sementara |
|---|---|
| F1 dan F7 | `hermes --run-module unittest discover -s tests -p live_site_publishing.py` |
| F2, F5 dan F6 | `hermes --run-module unittest discover -s tests -p live_site_no_agent.py` setelah berkas uji dibuat di F2 |
| F3 dan F4 | `hermes --run-module unittest discover -s tests -p live_site_packages.py` |
| F7 | `hermes --run-module unittest discover -s tests -p live_site_actions.py` dan uji native lintas tahap dalam [PRD](../specs/2026-12-16-site-extensions-design.md#pengujian-lintas-tahap) |

Untuk setiap hasil, tulis commit, lingkungan, kasus, hasil aktual, jumlah panggilan model, efek lokal dan sisa jendela. Jangan menghitung nol tes sebagai kelulusan. Ulangi pemeriksaan privasi pada perubahan yang akan di-commit. Buat commit lokal per hasil yang telah diverifikasi. Tidak ada tahap yang otomatis melakukan deploy, push atau merge.
