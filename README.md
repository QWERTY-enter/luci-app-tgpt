# luci-app-tgpt 2.10.0-1

LuCI untuk [TGPT Go](https://github.com/aandrew-me/tgpt). Build `sh build.sh`. Di OpenWrt dengan opkg:

```sh
opkg update && opkg install /tmp/luci-app-tgpt_2.10.0-1_all.ipk
```

Installer mengambil binary Linux rilis stabil terbaru dari GitHub, memeriksa ukuran, SHA256 metadata rilis dan `--version`, lalu memasang `/usr/bin/tgpt`. Akses GitHub API dan host unduhan GitHub wajib. Tidak perlu pip. Python 3 tetap dipakai untuk pengontrol dan dipasang lewat opkg. CPU: x86_64, i386/i686, armv6l/armv7l, aarch64. MIPS tidak tersedia. Kegagalan postinst bukan rollback otomatis opkg.

**Services → TGPT → Pengaturan → Update** memeriksa SHA256SUMS di branch main dan memasang IPK yang lebih baru lewat opkg setelah konfirmasi. Installer terpisah dari service TGPT. Core diperiksa melalui GitHub Releases, termasuk saat postinst. Jika IPK tidak tersedia, update core tetap dicoba. LuCI dapat terputus sementara; muat ulang setelah selesai. Siapkan ruang flash untuk dua binary selama update (sekitar 36 MB total pada amd64 v2.17.0), di luar dependensi. File lama baru diganti setelah verifikasi. Digest GitHub bukan tanda tangan independen.

Chat dan otomasi dalam mode AI memilih acak fx, isou atau opencode tanpa kunci pengguna. Prompt dan hingga delapan pesan konteks dikirim ke layanan publik yang bisa berbeda setiap permintaan. Jangan kirim rahasia. Limit dan ketersediaan mengikuti layanan. Gambar/variasi PyPI tidak disertakan. Konfigurasi lama dan API key tidak digunakan; periksa file lama `/root/.tgpt/config` dan `/etc/tgpt-ui.json` saat migrasi. Atur kembali jadwal di Otomasi.

Tes `python3 -B tests/controller.py` memakai simulasi GitHub dan executable lokal. Belum diuji pada OpenWrt atau layanan langsung.

## Chat dan Otomasi

Chat dan Otomasi memilih tindakan otomatis tanpa dropdown. Diagnostik lokal berjalan langsung. Perubahan sistem perlu konfirmasi, bukan eksekusi bebas `-s -y`. Pertanyaan umum dan permintaan Agen dapat dikirim ke provider publik. Riwayat hasil lokal tidak disertakan. Jadwal lama tetap berjalan sesuai konfigurasi sebelumnya hingga disimpan ulang.

- Shell: `uptime`, `free`, `df -h`, `uname -a`, `cek RAM`, `cek penyimpanan`.
- Sistem: `bersihkan cache system` atau `bersihkan cache sistem` menjalankan sync dan meminta kernel melepas page cache, dentries, dan inode yang dapat direklamasi. Ini bukan penghapusan file. Linux mengelola cache otomatis; pembersihan rutin bisa memperlambat router dan meningkatkan I/O.
- Sistem juga menerima `hostname router` (sementara), `restart cron`, `enable cron`, `disable cron`, dan operasi yang sama untuk `sysntpd`.

Tindakan Sistem di Chat perlu konfirmasi. Jadwal lokal yang diaktifkan dapat segera berjalan dan berulang tanpa konfirmasi. Hanya perintah yang dikenali yang bisa dieksekusi, bukan keluaran bebas AI.

## Streaming Chat dan Otomasi

Worker procd membaca stdout `tgpt --quiet` atau diagnostik lokal secara bertahap. LuCI membaca snapshot RAM tiap 650 ms selama tugas aktif, 4 detik saat Otomasi menunggu. Provider yang membuffer tetap menampilkan hasil sekaligus. Panel proses menampilkan tahapan nyata, bukan penalaran internal. Satu tugas per kanal; hasil chat terakhir dibersihkan setelah 5 menit, hasil otomasi terakhir disimpan sampai diganti atau reboot. Hentikan hanya berlaku untuk respons AI aktif, tidak mematikan jadwal atau membatalkan perubahan sistem.

Chat: ketik `saya mau install DNS adblock`. Agen menyarankan kata kunci; router menjalankan `opkg update`, mencari paket pada feed yang dikonfigurasi dan memeriksa paket terpasang. Pilih paket dan konfirmasi sebelum `opkg install`. Gunakan hanya feed tepercaya. Instalasi tidak mengatur DNS otomatis dan tidak tersedia untuk jadwal.

**Agen** (Chat dan Otomasi): pertanyaan bebas dikirim ke provider publik untuk memilih satu atau beberapa diagnostik. Hasil pemeriksaan tidak dikirim kembali. Hanya daftar JSON berisi nama diagnostik yang valid diterima. Untuk pemeriksaan lokal tanpa provider, ketik `Check system ini` atau `Cek sistem` (uptime, memori, disk, kernel).

Pemulihan AI/Agen: sebelum ada jawaban, kegagalan sementara dapat mengirim prompt yang sama ke maksimal tiga provider publik berbeda (jeda 1 dan 2 detik). Batas tunggu awal 18 detik, jeda output 22 detik dan anggaran streaming 65 detik. Jika terdeteksi pembatasan layanan atau respons parsial, tidak ada pengiriman ulang otomatis. Tindakan lokal tidak diulang. Gangguan polling Chat dicoba ulang tanpa mengirim ulang tugas.

## Tampilan jawaban

Chat dan Otomasi merender Markdown melalui `markdown-it` 15.0.3 (bundel UMD lokal, lisensi MIT di `tgptmarkdown.js`). HTML mentah dan pemuatan gambar dinonaktifkan. Shell dan Agen tetap monospace. UI menampilkan kata bertahap dari snapshot stdout, termasuk bila provider mengirim sekaligus. Scroll naik untuk menjeda auto-scroll Chat; kembali ke bawah untuk melanjutkan. Preferensi reduced motion menonaktifkan animasi. Tes rendering: `node tests/render.cjs` dengan `jsdom@26` di lingkungan pengembangan.

## Pilihan dan konfirmasi

Chat menampilkan tombol saran sesuai respons AI. Diagnostik baca-saja termasuk `-s cek RAM` berjalan langsung. Kartu Yes/No hanya muncul untuk tindakan sistem, aktivasi atau eksekusi jadwal sistem, dan pemasangan paket. Permintaan persetujuan memakai token sekali pakai yang mengikat tindakan dan parameter selama 90 detik. Permintaan persetujuan baru menggantikan yang sebelumnya. Ini mencegah perubahan parameter dan pengulangan, bukan pengganti ACL LuCI. `-s` adalah sintaks LuCI, bukan terminal interaktif.

## Direktori lokal di Chat

`List directory tmp`, `lihat isi folder /tmp` dan `ls -la /tmp` dijalankan dengan BusyBox di router. Chat mengingat direktori terakhir untuk `tampilkan file tersembunyi`, `ls -l` atau `sekarang /mnt`. Chat baru mereset konteks. Tanpa direktori, `ls` memakai `/tmp` jika belum ada konteks. Jalur yang didukung tercantum di `LIST_DIRS` pada core.py. `-s ls -la /tmp` berjalan langsung. Tidak ada shell bebas atau pengiriman hasil lokal sebagai riwayat AI.

## Diagnostik adaptif

Chat dan Otomasi mendeteksi metrik `/proc` dan sensor termal yang tersedia saat tugas dimulai. Agen dapat menggabungkan hingga enam pemeriksaan, menyaring teks, mengurutkan nilai numerik dan membatasi jumlah baris. Contoh: “Berapa suhu CPU?”, “Urutkan 5 nilai terbesar di meminfo”, “Kenapa router lambat?”. Jika AI tidak tersedia, pertanyaan umum tentang CPU, memori, suhu dan disk memakai pencocokan lokal. Nama sumber tersedia dikirim ke provider, bukan isi file. Parameter diproses secara lokal tanpa `sh -c`; izin sistem dan pembatasan jalur tetap berlaku.

## Konteks OpenWrt

Setiap panggilan AI memakai `--preprompt` TGPT, termasuk pesan lanjutan, Agen, dan Otomasi. Instruksi mengutamakan BusyBox ash, `ls -la`, `opkg`, UCI, dan `/etc/init.d/`. Versi firmware jika dikenali dan arsitektur CPU disertakan; isi mentah `/etc/openwrt_release` tidak dikirim. Ini awalan prompt, bukan jaminan kepatuhan provider. `ls directory /etc/config` diproses lokal. Untuk edit file, AI memberi panduan pencadangan, perubahan, verifikasi dan pemulihan, bukan akses tulis bebas.

## Eksekusi TTY

Ketik `tty` di Chat untuk memeriksa PTY. `/dev/pts/N` menunjukkan terminal virtual sementara, sedangkan `Pipe` berarti PTY tidak tersedia. Setiap perintah shell lokal yang didukung di Chat dan Otomasi memakai PTY terpisah untuk stdin, stdout dan stderr. Jika alokasi gagal, controller memakai pipe sebelum menjalankan perintah; perintah gagal tidak diulang. Tidak membuka `/dev/console`, port, atau sesi shell interaktif. TGPT, opkg dan operasi file langsung tetap memakai jalur khusus masing-masing. Tes PTY di `tests/controller.py` memerlukan Linux dengan devpts.
