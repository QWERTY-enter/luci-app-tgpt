# luci-app-tgpt 2.1.1-1

LuCI untuk [TGPT Go](https://github.com/aandrew-me/tgpt). Build `sh build.sh`. Di OpenWrt dengan opkg:

```sh
opkg update && opkg install /tmp/luci-app-tgpt_2.1.1-1_all.ipk
```

Installer mengambil binary Linux rilis stabil terbaru dari GitHub, memeriksa ukuran, SHA256 metadata rilis dan `--version`, lalu memasang `/usr/bin/tgpt`. Akses GitHub API dan host unduhan GitHub wajib. Tidak perlu pip. Python 3 tetap dipakai untuk pengontrol dan dipasang lewat opkg. CPU: x86_64, i386/i686, armv6l/armv7l, aarch64. MIPS tidak tersedia. Kegagalan postinst bukan rollback otomatis opkg.

**Services → TGPT → Pengaturan → Perbarui core** mengantrekan pembaruan pada worker procd. Siapkan ruang flash untuk dua binary selama update (sekitar 36 MB total pada amd64 v2.17.0), di luar dependensi. File lama baru diganti setelah verifikasi. Digest GitHub bukan tanda tangan independen.

Chat, teks dan otomasi memilih acak fx, isou atau opencode tanpa kunci pengguna. Prompt dan hingga delapan pesan konteks dikirim ke layanan publik yang bisa berbeda setiap permintaan. Jangan kirim rahasia. Limit dan ketersediaan mengikuti layanan. Gambar/variasi PyPI tidak disertakan. Konfigurasi lama dan API key tidak digunakan; periksa file lama `/root/.tgpt/config` dan `/etc/tgpt-ui.json` saat migrasi. Atur kembali jadwal di Otomasi.

Tes `python3 -B tests/controller.py` memakai simulasi GitHub dan executable lokal. Screenshot Chromium dengan data contoh. Belum diuji pada OpenWrt atau layanan langsung.

## Teks → Shell dan Auto

Kedua switch nonaktif saat membuka halaman. Shell (-s) menampilkan saran perintah. Auto (-y) hanya tersedia bersama Shell dan menjalankan satu diagnostik lokal yang cocok persis: `uptime`, `free`, `df -h`, atau `uname -a`. Ini emulasi terbatas memakai `--whole`, bukan penerusan flag CLI: `-s` asli meminta konfirmasi terminal dan `-y` asli menjalankan keluaran provider tanpa pemeriksaan. Chat dan Otomasi selalu berupa teks.

## Teks → Sistem

Izin tulis terpisah `luci-app-tgpt-system` hanya untuk admin tepercaya. Popup merupakan konfirmasi UI, bukan kontrol akses RPC. Mode lokal mematikan Shell/Auto dan kembali nonaktif setelah konfirmasi. Hostname runtime tidak mengubah UCI. Restart Cron/NTP berlaku langsung, enable/disable mengubah autostart. Tidak ada akses shell bebas dari AI atau jadwal.
