# 07 · Apple Passwords dan konfirmasi sandi Mac

[PRD](PRD.md) · [Kontrak](03-Kontrak.md) · [Checklist](04-Backlog.md) · [Verifikasi](05-Verifikasi.md)

**R08 · Perilaku yang sudah ada.** Saat login di Chrome asli, pengguna dapat memilih Apple Passwords sebagai sumber passkey. Bila konfirmasi passkey meminta sandi Mac di tab yang sama, agent mengisi sandi, menekan OK, lalu melanjutkan proses di situs. Periksa akun dan hasil login pada tab asal. Penutupan lembar konfirmasi saja bukan bukti login.

Ini bukan permintaan mengoperasikan jendela sistem terpisah, menampilkan sandi tersimpan, atau menangani semua dialog macOS. Tidak ada pekerjaan baru atau uji ulang untuk alur yang sudah selesai. R08 tidak mengubah pilihan pengelola sandi lain, isian situs, OTP, atau popup biasa.

## Bukti dan batas

- **`1443d01`** — [riwayat G5](../docs/prd-1.3/G5.md): login Google melalui Apple Passwords berhasil dengan satu konfirmasi otomatis di tab asal, akun tujuan terverifikasi.
- **`e408f62`** — [pengamatan terpisah](05-Verifikasi.md#g2--r08--bukti-tambahan): pemilih akun dan lembar sandi terlihat. Pengamatan berhenti sebelum pengisian. Itu bukan kegagalan login dan tidak membatalkan bukti sebelumnya.
- **`0021130`** — [alur tab](../native_auth.py#L831) dan [konfirmasi](../native_auth.py#L715) masih ada. [Jalur sistem terpisah](../native_auth.py#L692) dan petunjuk lama di plugin masih lebih luas dari R08. Keberadaan kode itu bukan permintaan memperluas fitur. Tidak ada klaim pengujian ulang pada revisi ini.

[Catatan lama](arsip/07-Dialog-dan-CAPTCHA.md) disimpan untuk riwayat, bukan sebagai persyaratan.
