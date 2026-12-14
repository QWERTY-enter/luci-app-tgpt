# luci-app-tgpt
Chat web ui for tgpt openwrt

## 1.1.0-1 (experimental)

Build: `sh build.sh`. Instal pada OpenWrt berbasis opkg dengan feed aktif:

```sh
opkg update && opkg install /tmp/luci-app-tgpt_1.1.0-1_all.ipk
```

Services → TGPT → Pengaturan menggunakan `/root/.tgpt/config` bersama CLI `tgpt` milik root. Konfigurasi JSON lama dibaca jika INI belum ada. Jangan membagikan file konfigurasi atau backup. Gunakan hanya pada router dengan akses shell tepercaya: argumen proses controller dapat memuat API key saat disimpan.

Chat menyertakan delapan pesan terakhir. Teks (`tx`) tanpa riwayat mendukung beberapa jawaban. Gambar (`gi`) dan Variasi (`gv`) menggunakan API lama TGPT 0.1.0 dan mengembalikan tautan HTTPS, bukan menyimpan gambar di router. Batas unggahan UI 60 KiB. Dukungan model lama tidak dijamin. Otomasi merupakan tambahan LuCI; permintaan terjadwal dapat dikenakan biaya.

Tes lokal: `python tests/controller.py` pada venv dengan `tgpt==0.1.0`. HTTP disimulasikan. Screenshot menggunakan Chromium dengan data lokal, bukan OpenWrt.
