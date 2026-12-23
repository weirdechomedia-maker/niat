# Niat Language (.nt) v1.5.3

[![Niat CI](https://github.com/weirdechomedia-maker/niat/actions/workflows/ci.yml/badge.svg)](https://github.com/weirdechomedia-maker/niat/actions/workflows/ci.yml)

- **Live Playground:** [https://weirdechomedia-maker.github.io/niat/](https://weirdechomedia-maker.github.io/niat/)
- **Bandingkan Bahasa:** [https://weirdechomedia-maker.github.io/niat/compare.html](https://weirdechomedia-maker.github.io/niat/compare.html)
- **Demo Game WASM (NIAT ASTRO):** [https://weirdechomedia-maker.github.io/niat/astro.html](https://weirdechomedia-maker.github.io/niat/astro.html) *(0-import freestanding WASM, ~33 KB)*
- **Demo Visual Race (NIAT vs JS):** [https://weirdechomedia-maker.github.io/niat/race.html](https://weirdechomedia-maker.github.io/niat/race.html) *(N-Body WASM 5.3 KB, 0-import, Fair JIT Benchmark)*

**Niat** adalah bahasa pemrograman ringan **Bilingual (Bahasa Indonesia & English)** dengan *interpreter* Python, *transpiler/compiler* native via **C (`gcc -O3 -march=native -flto -s`)** (~**66 KB**), serta *compiler* **WebAssembly freestanding (`--wasm`)** tanpa `libc`/POSIX (0 import).

Sejak **v1.3.0**, engine **2-pass AST (`niat_ast`)** menjadi *default* untuk `--build`, sementara engine regex **v1.2.4** tetap tersedia sebagai fallback lewat `--legacy`. Pada **v1.3.1**, format cetak bilangan pecahan (*float*) di runtime C dan *codegen* AST disamakan dengan gaya Python (`%.15g` + `.0`).

---

## Yang Baru di v1.5.3
- **WASM Parameter Reassignment (`_wloc_{p}`):** Mendukung reassignment literal (`a = [7, 8]`) dan *deep copy* (`a = b`) pada parameter list (`list_double` / `list_long`) di mode `--wasm` (normal maupun `--safe`) tanpa error `a_len`/`a_cap` undeclared.
- **Panjang Logis Akurat di WASM:** `panjang(a)` pada parameter WASM yang di-rebind membaca `a_len` logis (bukan kapasitas blok alokator).
- **Stabilitas Memori:** Terverifikasi dengan 2.500× iterasi di mode normal & `--safe` (`memory.buffer.byteLength` stabil di `131072` bytes).

## Yang Baru di v1.5.2
- **Native C:** Reassignment parameter `list`/`dict` (backing lokal `_loc_{p}` + RAII, aman untuk variabel, literal, `pisah()`, dan alias `f(p, p)`/`f(m, m)`), `oper` pada parameter, aritmetika numerik `dict`, dan forwarding list.
- **WASM:** `panjang(a)` pada parameter list (normal & `--safe`), `oper` pada parameter list, dan propagasi inferensi forwarding list (termasuk 3-hop & helper `panjang`).
- **CI:** Suite regresi `tests/test_v152.py` (10/10 PASS, bersih ASan+UBSan).

## Yang Baru di v1.5.1

- **Keamanan Memori `list_str` & Literal:** Penulisan elemen string di `list_str` kini menyalin teks dan membebaskan elemen lama dengan aman (bebas *use-after-free*/*double-free*), serta literal `list`/`dict` dibangun di variabel sementara sebelum membebaskan buffer lama.
- **Deep Copy & Parameter `list`/`dict` Native C:** Penugasan `b = a` kini selalu *deep copy* termasuk untuk sumber parameter dan variabel yang di-`kembali`-kan. Parameter `dict` dikirim lewat `NiatDict*` dan parameter `list` membawa `(data, len, cap)` di native C (ABI ekspor `--wasm` tetap pointer mentah).
- **Perbaikan `--safe`, Interpreter & CI:** Argumen `hutang`/`borrow`/`oper` di `--safe` kini dibuka ke target aslinya, literal list langsung ditolak dengan `E0013`, nama variabel `release` kembali valid di `niat.py`, dan GitHub CI kini memverifikasi suite audit dengan **ASan+UBSan**.

## Yang Baru di v1.5.0
- **Mode Aman (`--safe`):** *Bounds checking* opt-in untuk akses dan penulisan list lokal/global pada target native C (`--build --safe`) dan freestanding WASM (`--wasm --safe`), plus dukungan `niat_list_push` / `niat_long_list_push` di `WASM_RUNTIME_C` dan auto-inferensi parameter array WASM.
- **Konstanta Numerik Top-Level & Literal Hex:** Assignment angka tunggal di luar `tugas` (termasuk hex `0x...` dan angka negatif) di-emit sebagai `static const` sehingga langsung terbaca oleh semua fungsi di mode `--wasm` maupun `--build` (aman terhadap *shadowing* parameter/lokal).
- **Builtin Math & Grafis/Game (Native & WASM 0-import):** Tambahan `acak()`, `acak_seed(s)`, `clamp(v, lo, hi)`, `lerp(a, b, t)`, `smoothstep(e0, e1, x)`, `floor(x)`, `ceil(x)`, dan `pow(x, y)`.
- **Dev Tooling WASM (`--html`, `--serve`, Inspeksi Export):** Output `--wasm` tanpa `-o` otomatis berekstensi `.wasm` dan mencetak daftar `Exports:` di terminal; `--html` membuat host HTML `<canvas>` siap pakai; `--serve [port]` / `--port` menyalakan dev server lokal dengan MIME `application/wasm` dan `Cache-Control: no-store`.
- **Diagnostik Compiler (`E0001`–`E0011`):** Pemeriksaan aritas fungsi (`E0003`), variabel belum diinisialisasi (`E0004`), aritas builtin (`E0008`), larangan *shadowing* nama builtin oleh `tugas` (`E0009`), serta saran perbaikan saat salah memakai sintaks *method call* (`obj.fn()`).
- **Hutang Lite (Opt-in):** Sintaks kepemilikan dan peminjaman (`oper`, `hutang`, `hutang ubah`, `lunas`) dengan pemeriksaan `E0005`–`E0007` di compiler AST (`--build`/`--wasm`) dan aliasing langsung di C/WASM; interpreter Python (`niat.py`) menjalankan sintaksnya tanpa pemeriksaan statis tersebut.
- **Stdlib Teks & Konversi (`cari`, `angka`, `pisah`, `gabung`):** Tersedia di interpreter Python dan native C (`--build`) dengan dukungan posisi/pemecahan UTF-8 dan penanganan error `angka()` lewat `coba`/`tangkap`; pemakaian di `--wasm` menghasilkan diagnostik `E0011`.
- **Regression Suite (`pytest`):** 48 test lolos otomatis di CI (parity, WASM runtime via Node.js, `--serve`, stdlib teks, diagnostik `E0001`–`E0011`, safety `--safe`, dan Hutang Lite).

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

- **Transpiler & Interpreter:** `niat.py`
- **Engine AST (Default):** `niat_ast/`
- **Skrip Instalasi:** `install.sh` (`./install.sh`)
- **CLI Global:** `/usr/local/bin/niat`
- **Test Suite (CI 7 suite / 112+ test):** `test_parity.py`, `test_wasm.py`, `test_diagnostics.py`, `test_runtime.py`, `test_safety.py`, `test_hutang.py`, `test_v152.py` (di `tests/`)
- **Contoh Program:** `examples/`
- **Ekstensi VS Code:** `vscode-niat/`

> Semua jalur di atas relatif terhadap folder repo. Skrip instalasi menyalinnya ke `/opt/niat` (di Termux: `$PREFIX/opt/niat`), sehingga perintah di bagian berikutnya bisa dijalankan dari folder repo, atau dengan awalan `/opt/niat/` setelah terinstal.

---

## Cara Pakai CLI

```bash
# 1. Jalankan langsung (mode interpreter)
python3 niat.py program.nt
python3 niat.py program.nt arg1 arg2

# 2. Build native binary (DEFAULT: 2-pass AST)
python3 niat.py --build examples/bench.nt
python3 niat.py --build examples/bench.nt -o /tmp/bench --keep-c
python3 niat.py --build program.nt -o /tmp/program --safe

# 3. Fallback ke engine regex v1.2.4
python3 niat.py --build examples/bench.nt --legacy
python3 niat.py --build examples/bench.nt --legacy --keep-c

# 4. Build WebAssembly freestanding (0 import)
python3 niat.py --wasm program.nt                         # output default: program.wasm + daftar Exports
python3 niat.py --wasm program.nt -o program.wasm --safe
python3 niat.py --wasm program.nt --html                  # generate program.wasm + host program.html
python3 niat.py --wasm program.nt --serve 8080            # compile + jalankan dev server WASM lokal

# 5. Jalankan seluruh suite pengujian (112+ test)
python3 tests/test_parity.py
python3 tests/test_wasm.py
python3 tests/test_diagnostics.py
python3 tests/test_runtime.py
python3 tests/test_safety.py
python3 tests/test_hutang.py
python3 tests/test_v152.py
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
| Pindah kepemilikan | `b = oper a` | `b = move a` |
| Pinjam baca | `r = hutang a` | `r = borrow a` |
| Pinjam tulis eksklusif | `w = hutang ubah a` | `w = borrow mut a` |
| Akhiri pinjaman | `lunas r` | `release r` |

---

## Struktur Data & CLI Built-in

- **List dinamis (angka & teks):** `keranjang = []`, `menu = ["Kopi", "Teh"]`, `tambah "Roti" ke menu`, `panjang(menu)`, `jumlah dari keranjang`
- **Dictionary:** `barang = {"nama": "Kopi Susu", "harga": 18000}`, akses dengan `barang["nama"]`
- **Argumen CLI:** `jumlah_arg` dan `argumen(0)`
- **Auto-free (RAII) & Auto-clean:** Alokasi memori `list` dan `dict` lokal (di `main` maupun di dalam `tugas`, termasuk sebelum `kembali`) otomatis dibersihkan (`free()`/`niat_dict_free()` di C, `niat_free()` di WASM), `oper`/`move` serta *reassignment* membebaskan buffer lama, dan penugasan biasa `salinan = data` melakukan *deep copy* otomatis agar bebas *dangling pointer* dan *double-free*. File `.c` sementara juga otomatis dihapus setelah compile (kecuali pakai `--keep-c`).

---

## Mode Aman (`--safe`), Diagnostik (`E0001`–`E0011`) & Hutang Lite

### Mode Aman (`--safe`)

Secara default, build C dan WASM tidak menyisipkan pengecekan batas indeks agar tetap tanpa overhead runtime tambahan. Tambahkan flag `--safe` untuk mengaktifkan *bounds checking* pada akses dan penulisan list lokal, global, maupun parameter list fungsi (termasuk parameter array yang diteruskan dari JavaScript lewat `alloc_f64` pada target WASM):

```bash
# Native C: berhenti dengan pesan error + nomor baris file .nt jika indeks di luar batas
python3 niat.py --build program.nt -o program --safe

# Freestanding WASM: memicu trap (__builtin_trap()) saat indeks di luar batas
python3 niat.py --wasm program.nt -o program.wasm --safe
```

### Kode Diagnostik Compiler (`E0001`–`E0011`)

Error kompilasi memakai format ala Rust (kode error, path file, baris:kolom, penanda `^`, dan petunjuk `= help:`):

| Kode | Kategori | Kondisi pemicu |
| :--- | :--- | :--- |
| `E0001` | Lexer | String tidak ditutup dengan tanda kutip ganda (`"`) atau karakter tidak dikenal. |
| `E0002` | Parser | Blok belum ditutup (`selesai`/`end`), target assignment tidak valid, atau sintaks tidak lengkap. |
| `E0003` | Aritas | Jumlah argumen saat memanggil `tugas` tidak sesuai jumlah parameter definisinya. |
| `E0004` | Inisialisasi | Variabel dibaca atau dipakai dengan `+=`/`-=`/`*=`/`/=` sebelum diisi di semua jalur kontrol (termasuk cabang `jika`/`lain`). |
| `E0005` | Kepemilikan (`oper`) | *Use-after-move*: variabel dipakai, dihutang, atau di-`oper` ulang setelah dipindahkan (termasuk lintas iterasi loop) sebelum diisi ulang. |
| `E0006` | Pinjaman (`hutang`) | Menulis lewat pinjaman baca, mengubah/memindahkan pemilik saat sedang dipinjam, membuka `hutang ubah` saat ada pinjaman lain, atau mengakses pemilik saat sedang di-`hutang ubah`. |
| `E0007` | Siklus hidup (`lunas`) | Memakai atau menghutang ulang setelah `lunas`, memanggil `lunas` pada variabel bukan pinjaman aktif, atau mengembalikan (`kembali`) pinjaman dari fungsi. |
| `E0008` | Aritas builtin | Jumlah argumen saat memanggil fungsi bawaan (seperti `clamp`, `lerp`, `smoothstep`, `pow`, `sin`, `acak`) tidak sesuai definisinya. |
| `E0009` | Nama builtin | Mendefinisikan fungsi `tugas` dengan nama yang sama dengan fungsi bawaan (builtin). |
| `E0011` | Batasan target WASM | Pemakaian stdlib teks/konversi (`cari`, `angka`, `pisah`, `gabung`) pada mode `--wasm`. |
| `E0013` | Argumen list/dict | Mengirim literal list/dict langsung sebagai argumen fungsi (simpan dulu ke variabel agar panjang & kapasitasnya dapat diteruskan). |

### Sintaks Hutang Lite (`oper`, `hutang`, `hutang ubah`, `lunas`)

Fitur ini bersifat opsional—kode `.nt` lama tetap berjalan tanpa perubahan. Pada target C dan WASM, pinjaman diterjemahkan lewat *zero-overhead aliasing* langsung ke variabel asal tanpa menyalin data atau menambah pointer ganda, sementara interpreter Python (`niat.py`) menjaga paritas perilaku saat dijalankan langsung.

- `hutang x` — pinjam baca (boleh beberapa pinjaman baca bersamaan).
- `hutang ubah x` — pinjam tulis eksklusif (mutasi langsung ke `x`, tanpa akses paralel ke `x`).
- `oper x` — memindahkan kepemilikan `x` (untuk list di C/WASM, pointer dipindah dan `x` direset ke `NULL`; `x` boleh dipakai lagi setelah diisi nilai baru lewat `x = ...`).
- `lunas r` — mengakhiri pinjaman `r` secara eksplisit (pinjaman yang tidak ditutup otomatis berakhir di akhir blok/fungsi).

```niat
# Pinjam baca (boleh beberapa bersamaan)
nilai = 10
r1 = hutang nilai
r2 = hutang nilai
tampil r1 + r2
lunas r1
lunas r2

# Pinjam tulis eksklusif pada skalar
w = hutang ubah nilai
w += 5
lunas w
tampil nilai

# Pinjam tulis eksklusif pada list + pindah kepemilikan (oper)
data = [10, 20, 30]
wd = hutang ubah data
wd[1] = 99
tambah 40 ke wd
tampil panjang(wd)
lunas wd
tampil data[1]
tampil data[3]

cadangan = oper data
tampil cadangan[0]
# Akses data[0] di sini memicu error[E0005] kecuali data diisi ulang terlebih dahulu
```

*(Output program di atas: `20`, `15`, `4`, `99`, `40`, `10`.)*

**Batasan saat ini:**

- Pemeriksaan `hutang` berlaku dalam cakupan satu fungsi atau top-level (*intra-procedural*), dan belum memiliki kontrak pinjaman di signature parameter `tugas`.
- Penugasan biasa pada `list`/`dict` (`salinan = data`) melakukan *deep copy* otomatis (*value semantics* dengan paritas Python/C/WASM), bukan alias; gunakan `oper`/`move` atau `hutang`/`borrow` bila menginginkan *zero-copy*.
- Belum mendukung pinjaman per elemen (`hutang a[0]`) maupun *re-borrow* berantai (`r2 = hutang r1` ditolak `E0006`).
- `lunas` yang hanya dipanggil di salah satu cabang `jika` dapat menyisakan status pinjaman aktif di luar cabang.
- *Auto-free* (RAII) aktif untuk `list`/`dict` lokal di fungsi dan `main` (termasuk pembebasan buffer lama pada `oper`/`move` dan *reassignment*). Pointer manual (`alloc_f64`/`alloc_long`), nilai yang di-`kembali`-kan, dan parameter fungsi dikelola pemanggil. Pada native C, parameter `list`/`dict` diteruskan lewat pointer (`len`/`cap` ikut terbawa), sedangkan ekspor WASM mempertahankan ABI pointer mentah untuk interop JS.
- Salinan string sementara yang diekstrak dari `list`/`dict` atau diteruskan sebagai argumen fungsi dialokasikan ulang untuk mencegah *use-after-free* dan belum dibebaskan otomatis di dalam loop panjang.
- Pada mode `--safe`, native C memeriksa panjang aktual list, sedangkan fungsi ekspor WASM yang dipanggil dari JS memeriksa kapasitas blok alokator Niat (`alloc_f64`/`alloc_long`).
- Pemeriksaan statis `E0003`–`E0007` hanya aktif pada compiler AST (`--build` / `--wasm`), bukan pada mode interpreter Python (`python3 niat.py file.nt`) atau `--legacy`.
- Karena itu, Hutang Lite bukan pengganti penuh *borrow checker* Rust: fitur ini menangkap kesalahan umum, bukan semua kesalahan.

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

1. Salin folder `vscode-niat/` (dari folder repo) ke direktori ekstensi VS Code (`~/.vscode/extensions/niat-lang` di Linux/macOS atau `%USERPROFILE%\.vscode\extensions\niat-lang` di Windows).
2. Jalankan perintah `Developer: Reload Window` di VS Code.


## Performa & Optimasi `NiatDict`

Seluruh optimasi di bawah tetap menjaga **paritas 18/18 PASS** dan ukuran binary native di sekitar **66.0 KB** (67,608 bytes).

### Benchmark: 100K Insert + 100K Lookup

Diukur menggunakan `python3 tests/bench_dict.py` (waktu terbaik dari 3 kali *run*, termasuk *startup* proses).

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
- **Math & Grafis builtins (tanpa libm):** `sin` / `cos` (Cody-Waite + Horner), `atan2` (konstanta `PI_2` presisi penuh `f64`: `1.57079632679489661923`), `sqrt`, `fabs`, `hypot`, `fmin`, `fmax`, `round`, `floor`, `ceil`, `pow` (mendukung pangkat negatif, pecahan, dan kasus khusus IEEE-754), `int_of`, `acak` / `acak_seed` (PRNG deterministik), `clamp`, `lerp`, dan `smoothstep`.
- **Konstanta Top-Level & Dev Tooling:** Konstanta numerik di luar `tugas` otomatis diekspos sebagai `static const` ke seluruh fungsi WASM; flag `--html` membuat host canvas otomatis dan `--serve [port]` menjalankan server preview lokal dengan MIME `application/wasm`.

### Hasil Validasi `--wasm` (Node.js v22.23.4)

| Pengujian | Ukuran `.wasm` | Hasil Utama |
| :--- | :---: | :--- |
| **Uji netral** (`wasm_neutral_test.nt`) | **1.349 B (1,3 KB)** | `Imports: []`, `dot_prod(4) = 14`, `clamp_half(9) = 4` |
| **Stress Test Alokator** (`5.000×` `alloc_f64`/`free_f64` + *coalescing*) | **1.190 B (1,2 KB)** | Memori stabil **131.072 B**, `Reuse mismatch: 0`, *coalescing* `true` (`66592`) |
| **Akurasi Math Builtins** (vs `Math.*` JS) | **3.171 B (3,1 KB)** | `sin`/`cos`: `1.11e-16`, `atan2`: `4.44e-16`, `hypot`: `1.78e-15`, `sqrt`/`fabs`: `0.00e+0` |
| **Benchmark Prima** (`N = 200.000`, median 5×) | **1.342 B (1,3 KB)** | `17.984` (cocok), **27,46 ms** vs JS V8 **30,94 ms** (**1,13× lebih cepat** pada beban uji bilangan prima ini) |

---

## Benchmark Reproduksibel (`tests/bench_all.py`)

Jalankan `python3 tests/bench_all.py` untuk mereproduksi perbandingan **Niat vs C vs Rust vs Node.js V8** (*prime counting*, `N = 200,000`, median 5× run):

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
