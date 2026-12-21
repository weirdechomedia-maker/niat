# Niat Language (.nt) v1.4.1

[![Niat CI](https://github.com/weirdechomedia-maker/niat/actions/workflows/ci.yml/badge.svg)](https://github.com/weirdechomedia-maker/niat/actions/workflows/ci.yml)

- **Live Playground:** [https://weirdechomedia-maker.github.io/niat/](https://weirdechomedia-maker.github.io/niat/)
- **Bandingkan Bahasa:** [https://weirdechomedia-maker.github.io/niat/compare.html](https://weirdechomedia-maker.github.io/niat/compare.html)
- **Demo Game WASM (NIAT ASTRO):** [https://weirdechomedia-maker.github.io/niat/astro.html](https://weirdechomedia-maker.github.io/niat/astro.html) *(0-import freestanding WASM, ~33 KB)*
- **Demo Visual Race (NIAT vs JS):** [https://weirdechomedia-maker.github.io/niat/race.html](https://weirdechomedia-maker.github.io/niat/race.html) *(N-Body WASM 5.3 KB, 0-import, Fair JIT Benchmark)*

**Niat** adalah bahasa pemrograman ringan **Bilingual (Bahasa Indonesia & English)** dengan *interpreter* Python, *transpiler/compiler* native via **C (`gcc -O3 -march=native -flto -s`)** (~**66 KB**), serta *compiler* **WebAssembly freestanding (`--wasm`)** tanpa `libc`/POSIX (0 import).

Sejak **v1.3.0**, engine **2-pass AST (`niat_ast`)** menjadi *default* untuk `--build`, sementara engine regex **v1.2.4** tetap tersedia sebagai fallback lewat `--legacy`. Pada **v1.3.1**, format cetak bilangan pecahan (*float*) di runtime C dan *codegen* AST disamakan dengan gaya Python (`%.15g` + `.0`).

---

## Yang Baru di v1.4.1
- **Runtime & Memory Safety (`niat.py`):** Alokasi heap untuk `niat_concat_ss` & `niat_str_long` (anti-overwrite di loop), guard `NULL` pada `realloc`, serta sinkronisasi penyimpanan `NiatDict` dan nested call.
- **HTTP Server Hardening (`codegen_c.py`):** Loop `niat_http_send_all` untuk mencegah partial `send()` dan pembatasan panjang header `snprintf`.
- **WASM Freestanding Math:** Perbaikan `hypot()` (anti overflow/underflow, IEEE-754 `Inf`/`NaN`), `atan2()` (`±Inf`/`NaN`), bit-exact `fmod`, dan coalescing `arena_reset`.
- **Regression Suite:** 37/37 test lolos otomatis di CI (`22` parity, `9` wasm, `2` diagnostics, `4` runtime).

## Yang Baru di v1.4.0

- **Sistem Modul Bilingual (`impor` / `import`):** Mendukung pemuatan modul eksternal di CLI Python, compiler AST C, dan langsung di **Live Playground** browser (otomatis resolve dari daftar contoh `EXAMPLES` dengan proteksi *circular import*), termasuk modul `matematika.nt` (`tambah`, `kali`, `kuadrat`).
- **Live Playground JS Interpreter `v1.4`:**
  - Tambahan contoh instan tanpa popup: **`pola_bintang.nt`**, **`fizzbuzz_id_en.nt`**, **`demo_matematika.nt`**, dan modul **`matematika.nt`**.
  - **`bench.nt` aman di browser** (10.000 iterasi di mode browser; gunakan **Wasm Bench** atau `niat --build` untuk 10 juta iterasi).
  - Deteksi output kosong otomatis dengan pesan `[info]` saat menjalankan file modul murni seperti `rumus_kasir.nt` dan `matematika.nt`.
- **Halaman Bandingkan Bahasa (`docs/compare.html`):** Perbandingan interaktif responsif HP/Desktop antara **Niat (ID/EN)** vs **Python** vs **JavaScript** vs **C** pada 4 studi kasus: *FizzBuzz*, *Piramida Bintang*, *Fungsi & Modul*, dan *Error Handling*.
- **Demo Game WebAssembly (NIAT ASTRO v3):** [https://weirdechomedia-maker.github.io/niat/astro.html](https://weirdechomedia-maker.github.io/niat/astro.html) — *arcade shooter* (`game.nt` → `niat_astro.wasm`, ~32.7 KB, 0 `libc`/import) lengkap dengan panel telemetri FPS, RAM, *stress test*, dan *headless benchmark*.

## Riwayat Rilis Sebelumnya (v1.3.x & v1.2)

### v1.3.1
- **Paritas format cetak `double` ala Python:** `niat_str_auto` (dan *codegen* AST di `codegen_c.py`) menggunakan format `%.15g` + akhiran `.0` untuk angka *finite* tanpa titik desimal/notasi ilmiah (mis. `0.5`, `1.0`, `3.5`, `10.0`, `27.5`, dan `125000012500000.0`).
- **Status paritas terbaru:** `18/18 PASS` *strict string parity* di `tests/test_parity.py` (termasuk `for_each_in` dengan `PY='6' | C='6'`).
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

# 4. Build WebAssembly freestanding (0 import)
python3 /opt/niat/niat.py --wasm program.nt -o program.wasm --keep-c

# 5. Jalankan uji paritas PY vs C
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


## Performa & Optimasi `NiatDict`

Seluruh optimasi di bawah tetap menjaga **paritas 18/18 PASS** dan ukuran binary native di sekitar **66.0 KB** (67,608 bytes).

### Benchmark: 100K Insert + 100K Lookup

Diukur menggunakan `python3 /opt/niat/tests/bench_dict.py` (waktu terbaik dari 3 kali *run*, termasuk *startup* proses).

#### 1. Integer Key (`d[i] = i`, cek `d[i] != ""`)

| Bahasa / Implementasi | Waktu (ms) | Catatan |
| :--- | ---: | :--- |
| **Niat (`Hybrid + HasInt`)** | **5.62 ms** | Array part + cek `arr_used` langsung |
| C (`gcc -O3`, hash table) | 16.73 ms | Open-addressing + Fibonacci hash |
| Rust (`HashMap`, `rustc -O`) | 21.02 ms | Baseline HashMap bawaan |
| Python (`dict`) | 84.91 ms | Interpreter |
| Node.js (`Map`) | 108.11 ms | V8 runtime |

> *Catatan: Selisih kecepatan `NiatDict` (5,62 ms) dibanding tabel hash C standar (16,73 ms) berasal dari optimasi struktur data hybrid array untuk kunci integer rapat, bukan keunggulan kecepatan bahasa secara umum.*

#### 2. String Key Pendek (`d["k" + i] = i`, cek `d["k" + i] != ""`)

| Bahasa / Implementasi | Waktu (ms) | Catatan |
| :--- | ---: | :--- |
| C (`gcc -O3`, hash table) | 78.33 ms | Menggunakan `snprintf("k%ld")` |
| **Niat (`SSO + Ring Buffer`)** | **99.49 ms** | Inline key 8-byte + concat tanpa `malloc` |
| Rust (`HashMap`, `rustc -O`) | 116.06 ms | Menggunakan `format!("k{}")` + SipHash |
| Python (`dict`) | 213.02 ms | Interpreter |
| Node.js (`Map`) | 276.44 ms | V8 runtime |

> **Catatan:** Angka dapat bervariasi antar-run tergantung beban CPU/jadwal proses lokal (pada *run* terpisah sebelumnya, `SSO + Ring Buffer` sempat mencatat **59.41–60.33 ms**).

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

---

## Backend WebAssembly (`--wasm`, Freestanding)

Sejak pembaruan `v1.3.1`, Niat mendukung kompilasi ke **WebAssembly freestanding** lewat flag `--wasm` menggunakan runtime internal `WASM_RUNTIME_C` tanpa ketergantungan `libc`/POSIX dan **0 import**.

### Fitur Runtime `WASM_RUNTIME_C`
- **Alokator memori (`alloc_f64` / `free_f64`):** *free-list* 8-byte aligned dengan *coalescing* blok bebas bersebelahan (dan internal `alloc_long` / `free_long`).
- **Math builtins (tanpa libm):** `sin` / `cos` (Cody-Waite + Horner), `atan2` (konstanta `PI_2` presisi penuh `f64`: `1.57079632679489661923`), `sqrt`, `fabs`, `hypot`, `fmin`, `fmax`, `round`, dan `int_of`.

### Hasil Validasi `--wasm` (Node.js v22.23.4)

| Pengujian | Ukuran `.wasm` | Hasil Utama |
| :--- | :---: | :--- |
| **Uji netral** (`wasm_neutral_test.nt`) | **1.349 B (1,3 KB)** | `Imports: []`, `dot_prod(4) = 14`, `clamp_half(9) = 4` |
| **Stress Test Alokator** (`5.000×` `alloc_f64`/`free_f64` + *coalescing*) | **1.190 B (1,2 KB)** | Memori stabil **131.072 B**, `Reuse mismatch: 0`, *coalescing* `true` (`66592`) |
| **Akurasi Math Builtins** (vs `Math.*` JS) | **3.171 B (3,1 KB)** | `sin`/`cos`: `1.11e-16`, `atan2`: `4.44e-16`, `hypot`: `1.78e-15`, `sqrt`/`fabs`: `0.00e+0` |
| **Benchmark Prima** (`N = 200.000`, median 5×) | **1.342 B (1,3 KB)** | `17.984` (cocok), **27,46 ms** vs JS V8 **30,94 ms** (**1,13× lebih cepat** pada beban uji bilangan prima ini) |

---

## Benchmark Reproduksibel (`tests/bench_all.py`)

Jalankan `python3 /opt/niat/tests/bench_all.py` untuk mereproduksi perbandingan **Niat vs C vs Rust vs Node.js V8** (*prime counting*, `N = 200,000`, median 5× run):

| Target | Median (ms) | Size (KB) | Status |
| :--- | ---: | ---: | :---: |
| **Niat Wasm (0-import)** | **27.43** | **1.54** | OK |
| Node.js V8 (JIT) | 30.79 | runtime | OK |
| C (`gcc -O3 -s`) | 31.55 | 66.0 | OK |
| **Niat Native (`gcc -O3`)** | **32.37** | **66.0** | OK |
| Rust (`rustc -O`) | 33.24 | 325.0 | OK |

---

## Lisensi

Didistribusikan di bawah lisensi MIT (lihat file `LICENSE`).
