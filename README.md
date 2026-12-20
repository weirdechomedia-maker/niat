# Niat Language (.nt) v1.3.1

**Live Playground:** [https://weirdechomedia-maker.github.io/niat/](https://weirdechomedia-maker.github.io/niat/)

**Niat** adalah bahasa pemrograman ringan **Bilingual (Bahasa Indonesia & English)** dengan *interpreter* Python dan *transpiler/compiler* native via **C (`gcc -O3 -march=native -flto -s`)** dengan ukuran *native binary* stabil di kisaran **~66 KB**.

Sejak **v1.3.0**, engine **2-pass AST (`niat_ast`)** menjadi *default* untuk `--build`, sementara engine regex **v1.2.4** tetap tersedia sebagai fallback lewat `--legacy`. Pada **v1.3.1**, format cetak bilangan pecahan (*float*) di runtime C dan *codegen* AST disamakan dengan gaya Python (`%.15g` + `.0`).

---

## Yang Baru di v1.3.x

### v1.3.1
- **Paritas format cetak `double` ala Python:** `niat_str_auto` (dan *codegen* AST di `codegen_c.py`) menggunakan format `%.15g` + akhiran `.0` untuk angka *finite* tanpa titik desimal/notasi ilmiah (mis. `0.5`, `1.0`, `3.5`, `10.0`, `27.5`, dan `125000012500000.0`).
- **Status paritas terbaru:** `18/18 PASS` di `tests/test_parity.py` (`17/18` *strict string parity*; `for_each_in` masih mencetak `6.0` di C dibanding `6` di Python karena list numerik C saat ini masih disimpan sebagai `double*`).
- **Regresi tetap hijau:** `7/7 BUILD_OK` pada `examples/*.nt`.

### v1.3.0
- **2-Pass AST Compiler (`niat_ast`) jadi *default*:** Menggantikan engine regex sebagai *default* `--build`, lengkap dengan lexer bernomor baris/kolom, parser *precedence climbing*, analisis tipe lintas urutan (*fixed-point*), *per-parameter typing* (`char*`, `long`, `double`), serta *fast-loop* integer dengan fallback aman `niat_fmod` untuk modulo pecahan.
- **Fallback `--legacy`:** Tetap bisa memilih engine regex **v1.2.4** kapan saja.
- **Dukungan output kustom `-o` / `--output`** pada mode AST default.
- **Buffer `niat_str_auto` 32-slot:** Aman untuk interpolasi beberapa variabel `double` terpromosi dalam satu baris `tampil`/`simpan`.

### v1.2
- **Standard Library Teks & Shell (Bilingual):** `rapikan`/`trim`, `besar`/`upper`, `kecil`/`lower`, `ganti`/`replace`, dan `jalankan`/`exec`.
- **Utilitas CLI Nyata:** `examples/niat_info.nt` untuk menampilkan info kernel, uptime, RAM, dan disk sebagai *native binary*.
- **Ekstensi VS Code:** Folder `vscode-niat/` untuk *syntax highlighting* file `.nt`.

---

## Benchmark (10 Juta Iterasi Floating-Point)

Pengujian `examples/bench.nt` (hasil akhir `125000012500000.0`):

| Bahasa / Runtime | Waktu Eksekusi (real) | Ukuran Binary |
| :--- | :--- | :--- |
| **Niat v1.3.1 (AST, Native Binary)** | **0.036 detik (36 ms)** | 66.0 KB (67,608 bytes) |
| **Niat v1.2.4 (`--legacy`, Native Binary)** | **0.037 detik (37 ms)** | 66.0 KB (67,608 bytes) |
| Python 3 (Interpreter, baseline lama) | 2.720 detik | Runtime eksternal |

*(Diukur pada lingkungan Linux ARM64 menggunakan `gcc -O3 -march=native -flto -s`.)*

---

## Instalasi & Lokasi

- **Transpiler & Interpreter:** `/opt/niat/niat.py`
- **Engine AST (Default):** `/opt/niat/niat_ast/`
- **Skrip Instalasi:** `/opt/niat/install.sh` (`./install.sh`)
- **CLI Global:** `/usr/local/bin/niat`
- **Test Suite:** `/opt/niat/tests/test_parity.py`
- **Contoh Program:** `/opt/niat/examples/`
- **Ekstensi VS Code:** `/opt/niat/vscode-niat/`

---

## Cara Pakai CLI

```bash
# 1. Jalankan langsung (mode interpreter)
python3 /opt/niat/niat.py program.nt
python3 /opt/niat/niat.py program.nt arg1 arg2

# 2. Build native binary (DEFAULT: 2-pass AST v1.3.x)
python3 /opt/niat/niat.py --build examples/bench.nt
python3 /opt/niat/niat.py --build examples/bench.nt -o /tmp/bench --keep-c

# 3. Fallback ke engine regex v1.2.4
python3 /opt/niat/niat.py --build examples/bench.nt --legacy
python3 /opt/niat/niat.py --build examples/bench.nt --legacy --keep-c

# 4. Jalankan uji paritas PY vs C
python3 /opt/niat/tests/test_parity.py
```

*(Jika sudah memasang CLI global lewat `./install.sh`, perintah singkat `niat version`, `niat run`, dan `niat build` juga tersedia.)*

---

## Referensi Sintaks Bilingual (ID / EN)

| Fungsi | Indonesia (`.nt`) | English (Alias) |
| :--- | :--- | :--- |
| Cetak output | `tampil "Halo"` | `print "Halo"` |
| Input pengguna | `x = tanya "Nama: "` | `x = input "Name: "` |
| Baca file | `isi = baca "data.txt"` | `isi = read "data.txt"` |
| Simpan file | `simpan "out.txt" isi` | `save "out.txt" isi` |
| Percabangan | `jika` / `lain jika` / `lain` / `selesai` | `if` / `else if` / `else` / `end` |
| Perulangan kondisi | `selama` / `selesai` | `while` / `end` |
| Perulangan N kali | `ulangi 5 kali` / `selesai` | `repeat 5 kali` / `end` |
| Iterasi list | `untuk setiap x di list` | `for each x in list` |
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

---

## Struktur Data & CLI Built-in

- **List dinamis (angka & teks):** `keranjang = []`, `menu = ["Kopi", "Teh"]`, `tambah "Roti" ke menu`, `panjang(menu)`, `jumlah dari keranjang`
- **Dictionary:** `barang = {"nama": "Kopi Susu", "harga": 18000}`, akses dengan `barang["nama"]`
- **Argumen CLI:** `jumlah_arg` dan `argumen(0)`
- **Auto-free & Auto-clean:** Alokasi memori list dinamis otomatis dibersihkan saat program selesai (`free()`), file `.c` sementara otomatis dihapus setelah compile (kecuali pakai `--keep-c`).

---

## Contoh Program (`examples/`)

- `bench.nt` — benchmark 10 juta iterasi floating-point
- `kasir_dinamis.nt` — simulasi kasir berbasis list dinamis
- `rumus_kasir.nt` — contoh perhitungan rumus kasir
- `tes_v10.nt` — pengujian fitur v1.0
- `tes_v11_bilingual.nt` — pengujian sintaks bilingual v1.1
- `tes_v12.nt` — pengujian fitur v1.2
- `niat_info.nt` — utilitas CLI info sistem (`uname`, `uptime`, `free`, `df`)

---

## Ekstensi VS Code (`vscode-niat/`)

1. Salin folder `/opt/niat/vscode-niat/` ke direktori ekstensi VS Code (`~/.vscode/extensions/niat-lang` di Linux/macOS atau `%USERPROFILE%\.vscode\extensions\niat-lang` di Windows).
2. Jalankan perintah `Developer: Reload Window` di VS Code.

---

## Lisensi

Didistribusikan di bawah lisensi MIT (lihat file `LICENSE`).

## Performa & Optimasi `NiatDict`

Seluruh optimasi di bawah tetap menjaga **paritas 18/18 PASS** dan ukuran binary native di sekitar **66.0 KB** (67,608 bytes).

### Benchmark: 100K Insert + 100K Lookup

Diukur menggunakan waktu eksekusi terbaik dari 3 kali *run* (termasuk *startup* proses) pada lingkungan pengujian lokal.

#### 1. Integer Key (`d[i] = i`, cek `d[i] != ""`)

| Bahasa / Implementasi | Waktu (ms) | Catatan |
| :--- | ---: | :--- |
| Rust (`HashMap`, `rustc -O`) | 19.42 ms | Baseline HashMap bawaan |
| **Niat (`Hybrid + HasInt`)** | **24.43 ms** | Array part + cek `arr_used` langsung |
| C (`gcc -O3`, hash table) | 36.02 ms | Open-addressing + Fibonacci hash |
| Python (`dict`) | 89.96 ms | Interpreter |
| Node.js (`Map`) | 104.82 ms | V8 runtime |

#### 2. String Key Pendek (`d["k" + i] = i`, cek `d["k" + i] != ""`)

| Bahasa / Implementasi | Waktu (ms) | Catatan |
| :--- | ---: | :--- |
| **Niat (`SSO + Ring Buffer`)** | **60.33 ms** | Inline key 8-byte + concat tanpa `malloc` |
| C (`gcc -O3`, hash table) | 75.39 ms | Menggunakan `snprintf("k%ld")` |
| Rust (`HashMap`, `rustc -O`) | 108.87 ms | Menggunakan `format!("k{}")` + SipHash |
| Python (`dict`) | 207.74 ms | Interpreter |
| Node.js (`Map`) | 224.03 ms | V8 runtime |

> **Catatan:** Pada uji *single-run* terpisah di luar rangkaian 5 bahasa, Niat mencatat **14.42 ms** untuk integer key dan **59.41 ms** untuk string key (variasi dipengaruhi beban CPU/jadwal proses).

### Ringkasan Progres Optimasi

| Workload | Tahap | Waktu (ms) |
| :--- | :--- | ---: |
| Integer Key (100K) | Hash table + `snprintf` | 166.84 ms |
| Integer Key (100K) | `_niat_fmt_long` (tanpa `malloc`/`snprintf`) | 93.08–102.10 ms |
| Integer Key (100K) | + Hybrid Table (array + hash) | 29.17 ms |
| Integer Key (100K) | + `niat_dict_has_int` | 14.42 ms |
| String Key (100K) | SSO 8-byte + `niat_concat_ss` (`malloc`) | 102.96 ms |
| String Key (100K) | + Ring Buffer 64×64 (`niat_concat_ss`) | 59.41 ms |

### Teknik yang Diterapkan

- **Hybrid Table (Array + Hash, ala Lua):** `NiatDict` menyimpan array datar (`arr_num` dan `arr_used`) untuk *key* integer non-negatif rapat (`0` sampai `< 1,048,576`). Akses `d[i]` tidak lagi memerlukan konversi ke string, *hashing*, maupun *probing*. *Key* string dan integer di luar rentang otomatis masuk ke *open-addressing hash table* (FNV-1a).
- **`niat_dict_has_int` (Zero-String Existence Check):** Transpiler (`codegen_c.py`) mendeteksi pola `d[i] != ""` dan `d[i] == ""` untuk *key* integer lalu menggantinya dengan pengecekan `arr_used[k]` secara langsung, sehingga menghilangkan konversi angka ke string dan `strcmp`.
- **SSO 8-Byte (Inline Key Packing):** `NiatDictEntry` memakai `union { char* key; char sso[8]; }` dengan flag `key_sso`. *Key* string dengan panjang kurang dari 8 byte (termasuk *null terminator*) disimpan langsung di dalam slot tabel tanpa `malloc`/`strdup` per *key*.
- **Ring Buffer 64×64 pada `niat_concat_ss`:** Penggabungan string pendek (total panjang ≤ 64 byte) menggunakan *ring buffer* statis (`64` slot × `64` byte) untuk menghindari alokasi `malloc` berulang pada pola seperti `"k" + i`. String lebih dari 64 byte tetap *fallback* ke `malloc`.
