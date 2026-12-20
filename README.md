# Niat Language (v1.3.0)

Bahasa pemrograman bilingual (**Indonesia & Inggris**) dengan *interpreter* Python, *compiler* native via **C (`gcc -O3 -march=native -flto -s`)**, dan *compiler* **WebAssembly freestanding (`--wasm`)** tanpa `libc`/POSIX.

## Cara Pakai CLI

```bash
# 1. Jalankan langsung (interpreter)
python3 /opt/niat/niat.py program.nt

# 2. Build native binary (default: 2-pass AST v1.3.0)
python3 /opt/niat/niat.py --build listcalc.nt
python3 /opt/niat/niat.py --build listcalc.nt -o /tmp/listcalc --keep-c

# 3. Fallback ke engine regex v1.2.4
python3 /opt/niat/niat.py --build listcalc.nt --legacy [--keep-c]

# 4. Build WebAssembly freestanding (0 import)
python3 /opt/niat/niat.py --wasm program.nt -o program.wasm [--keep-c]
```

## Benchmark Native C (`listcalc.nt`)
ARM64 Ubuntu *proot* (1x *warmup* + 10x *run*), 0 *warning* `gcc -Wall -Wextra`:

| Target | Binary | Min | Median | Rata-rata |
| :--- | :---: | :---: | :---: | :---: |
| C kosong *(startup proot)* | 66,0 KB | 13,80 ms | 19,39 ms | 18,89 ms |
| **Niat v1.3.0 (AST default)** | **66,0 KB** | 39,90 ms | **43,93 ms** | **42,87 ms** |
| Niat v1.2.4 (`--legacy` regex) | 66,0 KB | 39,92 ms | 44,67 ms | 45,28 ms |
| Rust (`rustc -O`) | 4.472,9 KB | 36,08 ms | 45,69 ms | 43,58 ms |
| Rust (`-Oz + lto + strip`) | 324,8 KB | 18,30 ms | 40,31 ms | 36,67 ms |

## Benchmark WebAssembly (`--wasm`, Node.js v22.23.4)
* **Uji netral (`wasm_neutral_test.nt`):** **1.349 B (1,3 KB)**, 0 import (`dot_prod(4) = 14`, `clamp_half(9) = 4`).
* **Porting `nirmana_core.nt`:** **23,1 KB** (vs Rust **83,3 KB**, **3,60x lebih kecil**), 9/9 simbol export, 0 import, memori **640 KB** (vs **1.600 KB**), akurasi **`0.00e+0`**.

| Fungsi | Beban Kerja | Rust `.wasm` | Niat `.wasm` | Speedup | Diff |
| :--- | :--- | :---: | :---: | :---: | :---: |
| `distort_points_batch` | 20.000 titik x 60 | 207,29 ms | **40,95 ms** | **5,06x** | `0.00e+0` |
| `optical_deform_batch` | 20.000 titik x 60 | 247,55 ms | **65,02 ms** | **3,81x** | `0.00e+0` |
| `nearest_structural_vertex_wasm` | 300 seg x 50 | 25,62 ms | **15,85 ms** | **1,62x** | `0.00e+0` |
| `cast_ray_nearest_wasm` | 2.000 seg x 2.000 ray | 53,59 ms | **35,12 ms** | **1,53x** | `0.00e+0` |
| `find_enclosed_region_wasm (6x6)` | 16 seg x 200 | 53,73 ms | **15,19 ms** | **3,54x** | `0.00e+0` |
| `find_enclosed_region_wasm (10x10)` | 24 seg x 80 | 35,62 ms | **4,94 ms** | **7,21x** | `0.00e+0` |

## Runtime `--wasm` & Fitur Utama
- **Freestanding runtime (`WASM_RUNTIME_C`):** tanpa `libc`/POSIX, 0 import.
- **Alokator memori:** `niat_malloc`/`niat_free` (*free-list* 8-byte aligned + *coalescing*), diekspos sebagai `alloc_f64`/`free_f64` dan internal `alloc_long`/`free_long`.
- **Math builtins:** `sin`/`cos` (Cody-Waite + Horner), `atan2`, `sqrt`, `fabs`, `hypot`, `round()`, dan `int_of()`.
- **Paritas & regresi:** `18/18 PASS` di `tests/test_parity.py` dan `7/7 BUILD_OK` di `examples/*.nt`.
