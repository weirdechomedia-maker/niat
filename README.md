# Niat Language (.nt) v1.2

[![Live Playground](https://img.shields.io/badge/Live_Playground-Try_in_Browser-2ea043?style=flat-square)](https://weirdechomedia-maker.github.io/niat/) [![Release](https://img.shields.io/badge/Release-v1.2.0-58a6ff?style=flat-square)](https://github.com/weirdechomedia-maker/niat/releases/tag/v1.2.0)

> **Coba langsung di browser tanpa instal:** [https://weirdechomedia-maker.github.io/niat/](https://weirdechomedia-maker.github.io/niat/)

**Niat** adalah bahasa pemrograman ringan **Bilingual (Bahasa Indonesia + English)** yang dilengkapi mode **interpreter** dan **transpiler C** (`gcc -O3 -march=native -flto -s`) dengan ukuran *native binary* stabil di kisaran **~66 KB**.

## Benchmark (10 Juta Iterasi Floating-Point)

Pengujian *head-to-head* (`examples/bench.nt` vs Python 3) dengan logika dan hasil akhir yang identik (`125000012500000.00`):

| Bahasa / Runtime | Waktu Eksekusi (`real`) | Speedup | Ukuran Binary |
| :--- | :--- | :--- | :--- |
| **Niat v1.1 (Native Binary)** | **0.059 detik** (59 ms) | **~46x lebih cepat** | **66.0 KB** (`67,608 bytes`) |
| **Python 3 (Interpreter)** | **2.720 detik** | 1x (baseline) | Runtime eksternal |

*(Diukur langsung pada lingkungan Linux ARM64 menggunakan `gcc -O3 -march=native -flto -s`. Pada **v1.2**, ukuran native binary hasil compile seperti `tes_v12` tetap stabil di **66.0 KB / 67,608 bytes**.)*

## Yang Baru di v1.2
* **Standard Library Teks & Shell (Bilingual)**: `rapikan`/`trim`, `besar`/`upper`, `kecil`/`lower`, `ganti`/`replace`, dan `jalankan`/`exec`.
* **Utilitas CLI Nyata**: contoh `examples/niat_info.nt` untuk menampilkan info kernel, *uptime*, RAM, dan *disk* dalam bentuk *native binary*.
* **Ekstensi VS Code**: folder `vscode-niat/` untuk *syntax highlighting* file `.nt`.
* **Perbaikan Stabilitas**:
  * Perbaikan *infinite loop* (`idx += 1`) pada perintah `jalankan`/`exec` di mode interpreter maupun transpiler C.
  * Penambahan header `<stdlib.h>` dan `<string.h>` sebelum helper C v1.2.
  * Dukungan evaluasi fungsi teks v1.2 di mode interpreter (`niat run`) agar outputnya konsisten dengan *native binary*.

## Instalasi & Lokasi
* Transpiler & Interpreter: `/opt/niat/niat.py`
* Skrip Instalasi: `/opt/niat/install.sh` (`./install.sh`)
* CLI Global: `/usr/local/bin/niat`
* Contoh Program: `/opt/niat/examples/`
* Ekstensi VS Code: `/opt/niat/vscode-niat/`

## Perintah CLI
- `niat version` — Cek versi
- `niat run program.nt [args...]` — Jalankan langsung (interpreter)
- `niat build program.nt` — Compile ke native binary (~66 KB, auto-clean `.c`)
- `niat build program.nt --keep-c` — Compile dan simpan file `.c` hasil transpilasi

## Referensi Sintaks Bilingual (ID / EN)

| Fungsi | Indonesia (`.nt`) | English (Alias) |
| :--- | :--- | :--- |
| Cetak output | `tampil "Halo"` | `print "Halo"` |
| Input pengguna | `x = tanya "Nama: "` | `x = input "Name: "` |
| Baca file | `isi = baca "data.txt"` | `isi = read "data.txt"` |
| Simpan file | `simpan "out.txt" isi` | `save "out.txt" isi` |
| Percabangan | `jika` / `lain` / `selesai` | `if` / `else` / `end` |
| Perulangan kondisi | `selama` / `selesai` | `while` / `end` |
| Perulangan N kali | `ulangi 5 kali` / `selesai` | `repeat 5 kali` / `end` |
| Iterasi list | `untuk setiap x di list` | `for each x di list` |
| Kontrol loop | `berhenti` / `lanjut` | `break` / `continue` |
| Fungsi | `tugas` / `kembali` | `def` / `func` / `return` |
| Error handling | `coba` / `tangkap` / `selesai` | `try` / `except` / `catch` / `end` |
| Impor modul | `impor "modul.nt"` | `import "modul.nt"` |
| Tambah ke list | `tambah x ke list` | `append x ke list` / `push x ke list` |
| Rapikan spasi (v1.2) | `rapikan(teks)` | `trim(teks)` |
| Huruf kapital (v1.2) | `besar(teks)` | `upper(teks)` |
| Huruf kecil (v1.2) | `kecil(teks)` | `lower(teks)` |
| Ganti teks (v1.2) | `ganti(teks, "a", "b")` | `replace(teks, "a", "b")` |
| Perintah shell (v1.2) | `jalankan "uname -srm"` | `exec "uname -srm"` |

## Struktur Data & CLI Built-in
* **List dinamis (angka & teks)**: `keranjang = []`, `menu = ["Kopi", "Teh"]`, `tambah "Roti" ke menu`, `panjang(menu)`, `jumlah dari keranjang`
* **Dictionary**: `barang = {"nama": "Kopi Susu", "harga": 18000}`, akses dengan `barang["nama"]`
* **Argumen CLI**: `jumlah_arg` dan `argumen(0)`
* **Auto-free & Auto-clean**: alokasi memori list dinamis otomatis dibersihkan saat program selesai (`free()`), file `.c` sementara otomatis dihapus setelah compile.

## Contoh Program (`examples/`)
* `bench.nt` — *benchmark* 10 juta iterasi floating-point
* `kasir_dinamis.nt` — simulasi kasir berbasis list dinamis
* `rumus_kasir.nt` — contoh perhitungan rumus kasir
* `tes_v10.nt` — pengujian fitur v1.0
* `tes_v11_bilingual.nt` — pengujian sintaks bilingual v1.1
* `niat_info.nt` — utilitas CLI info sistem (`uname`, `uptime`, `free`, `df`)

## Ekstensi VS Code (`vscode-niat/`)
Untuk mengaktifkan *syntax highlighting* file `.nt` di VS Code (desktop):
1. Salin folder `/opt/niat/vscode-niat/` ke direktori ekstensi VS Code (`~/.vscode/extensions/niat-lang` di Linux/macOS atau `%USERPROFILE%\.vscode\extensions\niat-lang` di Windows).
2. Jalankan perintah **Developer: Reload Window** di VS Code.

## Lisensi
Didistribusikan di bawah lisensi **MIT** (lihat file `LICENSE`).
