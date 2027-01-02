# Checklist mutu rancangan · Original Chrome

**Tujuan:** meninjau [PRD](../PRD.md), [kontrak](../03-Kontrak.md), [tugas](../04-Backlog.md) dan [usulan audit 17](../17-Audit-Integrasi.md) sebelum menulis kode. **Dibuat:** 1 Januari 2027.

Peninjau menandai `[x]` bila rumusan sudah jelas. Kotak kosong bukan kekurangan kode. Checklist ini bukan daftar tes, gerbang rilis atau izin pelaksanaan.

## Ruang lingkup dan batas

- [ ] CHK001 Apakah keputusan Dani, usulan riset, contoh dan bukti lama dibedakan sehingga contoh tidak menjadi kewajiban? [PRD · Batas kerja, `3–4]
- [ ] CHK002 Apakah pembagian tugas Hermes, plugin, Browser Use CLI dan Accessibility bawaan macOS jelas, termasuk akses tanpa katalog dan satu pengendali per sasaran? [R01–R04, R07 · Kontrak `1–3]
- [ ] CHK003 Apakah pemilik jendela, koneksi CDP dan pekerjaan aktif dibedakan saat berganti sesi, bekerja bersama, minimize atau pulih dari gangguan? [R03, R07 · T11–T12]
- [ ] CHK004 Apakah lingkup dua Mini App tetap berbeda dan opsional, termasuk jendela yang boleh dibagikan serta data yang tidak boleh terlihat? [R09–R11, R15 · Kontrak `7]

## Keputusan yang mengubah hasil

- [ ] CHK005 Apakah jelas kapan perubahan cukup diringkas, kapan acuan tidak lagi berlaku, dan kapan tujuan sudah tercapai tanpa tindakan baru? [US1 · T15–T16]
- [ ] CHK006 Apakah kegagalan menemukan kontrol sebelum aksi dibedakan dari hasil pengiriman yang belum pasti, termasuk akibatnya pada versi resep lama? [US2–US3 · T16–T21]
- [ ] CHK007 Apakah data kosong, tidak terbaca dan salah tipe dibedakan tanpa mewajibkan format khusus pada setiap bacaan? [US4 · T15/T23]
- [ ] CHK008 Apakah operasi tanpa browser, pilihan sumber per bidang, penerimaan oleh situs dan hasil penyimpanan dinyatakan terpisah? [US5–US6 · T26–T27, T31–T32]

## Keterlacakan

- [ ] CHK009 Apakah setiap usulan mempunyai dasar kebutuhan, lokasi perubahan, hasil yang membedakan dan rujukan bukti, tanpa menduplikasi kemampuan bawaan? [PRD `4 · Checklist 04 · Audit 17]
- [ ] CHK010 Apakah status implementasi, bukti per revisi, publikasi dan aktivasi harian dibedakan tanpa mewajibkan pengujian berulang? [R12 · T36–T41 · Verifikasi 05]

## Catatan

Hanya peninjau yang mengubah centang mutu. `$speckit-implement` membaca status checklist dalam direktori fitur Spec Kit dan tidak mengisi centangnya. Pekerjaan produk tetap dilacak di [04](../04-Backlog.md), bukan di sini.
