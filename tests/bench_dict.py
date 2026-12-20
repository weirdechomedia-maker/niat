#!/usr/bin/env python3
"""Benchmark otomatis NiatDict (integer key & string key) vs C, Rust, Node.js, Python."""

import argparse
import pathlib
import shutil
import subprocess
import tempfile
import time

NIAT_PY = pathlib.Path(__file__).resolve().parent.parent / "niat.py"


def timed_run(cmd, expected, runs=3):
    best = None
    last_out = ""
    for _ in range(runs):
        t0 = time.perf_counter()
        r = subprocess.run(cmd, capture_output=True, text=True, check=True)
        dt = (time.perf_counter() - t0) * 1000.0
        last_out = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ""
        if best is None or dt < best:
            best = dt
    ok = (last_out == str(expected))
    return best, last_out, ok


def run_suite(title, targets, expected, runs):
    print(f"\n=== {title} ({expected:,} insert + {expected:,} lookup) ===")
    print(f"{'Bahasa / Impl':<18} {'Terbaik (ms)':>12}  {'Status'}")
    print("-" * 42)
    results = []
    for name, cmd in targets:
        if cmd is None:
            print(f"{name:<18} {'SKIP':>12}  -")
            continue
        try:
            ms, out, ok = timed_run(cmd, expected, runs)
            status = "OK" if ok else f"FAIL ({out})"
            results.append((name, ms, status))
        except Exception as e:
            print(f"{name:<18} {'ERROR':>12}  {e}")
    for name, ms, status in sorted(results, key=lambda x: x[1]):
        print(f"{name:<18} {ms:>12.2f}  {status}")


def bench_int(td: pathlib.Path, n: int, runs: int):
    targets = []

    nt = td / "w_int.nt"
    nt.write_text(
        f"d={{}}\ni=1\nselama i<={n}\n    d[i]=i\n    i=i+1\nselesai\n"
        f"h=0\ni=1\nselama i<={n}\n    jika d[i]!=\"\"\n        h=h+1\n    selesai\n    i=i+1\nselesai\n"
        f"tampil h\n",
        encoding="utf-8",
    )
    bn = td / "bn_int"
    subprocess.run(["python3", str(NIAT_PY), "--build", str(nt), "-o", str(bn)],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    targets.append(("Niat (HasInt)", [str(bn)]))

    if shutil.which("gcc"):
        c = td / "w_int.c"
        cap = 1
        while cap < n * 2:
            cap *= 2
        c.write_text(
            "#include <stdio.h>\n#include <stdlib.h>\n"
            "typedef struct { long k, v; unsigned char u; } E;\n"
            "int main(void) {\n"
            f"  size_t m = {cap - 1}; E *a = calloc(m + 1, sizeof(E));\n"
            f"  for (long i = 1; i <= {n}; i++) {{\n"
            "    size_t x = ((unsigned long long)i * 11400714819323198485ULL) & m;\n"
            "    while (a[x].u && a[x].k != i) x = (x + 1) & m;\n"
            "    a[x] = (E){i, i, 1};\n  }\n"
            f"  long h = 0; for (long i = 1; i <= {n}; i++) {{\n"
            "    size_t x = ((unsigned long long)i * 11400714819323198485ULL) & m;\n"
            "    while (a[x].u) { if (a[x].k == i) { h++; break; } x = (x + 1) & m; }\n  }\n"
            '  printf("%ld\\n", h); free(a); return 0;\n}\n',
            encoding="utf-8",
        )
        bc = td / "bc_int"
        subprocess.run(["gcc", "-O3", str(c), "-o", str(bc)], check=True)
        targets.append(("C (gcc -O3)", [str(bc)]))
    else:
        targets.append(("C (gcc -O3)", None))

    if shutil.which("rustc"):
        rs = td / "w_int.rs"
        rs.write_text(
            "use std::collections::HashMap;\nfn main() {\n"
            f"  let mut d = HashMap::new(); for i in 1i64..={n} {{ d.insert(i, i); }}\n"
            f"  let mut h = 0i64; for i in 1i64..={n} {{ if d.contains_key(&i) {{ h += 1; }} }}\n"
            '  println!("{}", h);\n}\n',
            encoding="utf-8",
        )
        br = td / "br_int"
        subprocess.run(["rustc", "-O", str(rs), "-o", str(br)], check=True)
        targets.append(("Rust (HashMap)", [str(br)]))
    else:
        targets.append(("Rust (HashMap)", None))

    if shutil.which("node"):
        js = td / "w_int.js"
        js.write_text(
            f"const d = new Map(); for (let i = 1; i <= {n}; i++) d.set(i, i);\n"
            f"let h = 0; for (let i = 1; i <= {n}; i++) if (d.has(i)) h++;\nconsole.log(h);\n",
            encoding="utf-8",
        )
        targets.append(("Node.js (Map)", ["node", str(js)]))
    else:
        targets.append(("Node.js (Map)", None))

    py = td / "w_int.py"
    py.write_text(
        f"d = {{}}\nfor i in range(1, {n + 1}): d[i] = i\n"
        f"print(sum(1 for i in range(1, {n + 1}) if i in d))\n",
        encoding="utf-8",
    )
    targets.append(("Python (dict)", ["python3", str(py)]))

    run_suite("Integer Key", targets, n, runs)


def bench_str(td: pathlib.Path, n: int, runs: int):
    targets = []

    nt = td / "w_str.nt"
    nt.write_text(
        f'd={{}}\ni=1\nselama i<={n}\n    d["k"+i]=i\n    i=i+1\nselesai\n'
        f'h=0\ni=1\nselama i<={n}\n    jika d["k"+i]!=""\n        h=h+1\n    selesai\n    i=i+1\nselesai\n'
        f"tampil h\n",
        encoding="utf-8",
    )
    bn = td / "bn_str"
    subprocess.run(["python3", str(NIAT_PY), "--build", str(nt), "-o", str(bn)],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    targets.append(("Niat (SSO+RB)", [str(bn)]))

    if shutil.which("gcc"):
        c = td / "w_str.c"
        cap = 1
        while cap < n * 2:
            cap *= 2
        c.write_text(
            "#include <stdio.h>\n#include <stdlib.h>\n#include <string.h>\n"
            "typedef struct { char k[16]; long v; unsigned char u; } E;\n"
            "static unsigned long long hfn(const char *s) {\n"
            "  unsigned long long h = 1469598103934665603ULL;\n"
            "  while (*s) h = (h ^ (unsigned char)*s++) * 1099511628211ULL;\n"
            "  return h;\n}\n"
            "int main(void) {\n"
            f"  size_t m = {cap - 1}; E *a = calloc(m + 1, sizeof(E)); char k[16];\n"
            f'  for (long i = 1; i <= {n}; i++) {{\n    snprintf(k, 16, "k%ld", i);\n'
            "    size_t x = hfn(k) & m;\n"
            "    while (a[x].u && strcmp(a[x].k, k)) x = (x + 1) & m;\n"
            "    strcpy(a[x].k, k); a[x].v = i; a[x].u = 1;\n  }\n"
            f'  long h = 0; for (long i = 1; i <= {n}; i++) {{\n    snprintf(k, 16, "k%ld", i);\n'
            "    size_t x = hfn(k) & m;\n"
            "    while (a[x].u) { if (!strcmp(a[x].k, k)) { h++; break; } x = (x + 1) & m; }\n  }\n"
            '  printf("%ld\\n", h); free(a); return 0;\n}\n',
            encoding="utf-8",
        )
        bc = td / "bc_str"
        subprocess.run(["gcc", "-O3", str(c), "-o", str(bc)], check=True)
        targets.append(("C (gcc -O3)", [str(bc)]))
    else:
        targets.append(("C (gcc -O3)", None))

    if shutil.which("rustc"):
        rs = td / "w_str.rs"
        rs.write_text(
            "use std::collections::HashMap;\nfn main() {\n"
            f'  let mut d = HashMap::new(); for i in 1i64..={n} {{ d.insert(format!("k{{}}", i), i); }}\n'
            f'  let mut h = 0i64; for i in 1i64..={n} {{ if d.contains_key(&format!("k{{}}", i)) {{ h += 1; }} }}\n'
            '  println!("{}", h);\n}\n',
            encoding="utf-8",
        )
        br = td / "br_str"
        subprocess.run(["rustc", "-O", str(rs), "-o", str(br)], check=True)
        targets.append(("Rust (HashMap)", [str(br)]))
    else:
        targets.append(("Rust (HashMap)", None))

    if shutil.which("node"):
        js = td / "w_str.js"
        js.write_text(
            f'const d = new Map(); for (let i = 1; i <= {n}; i++) d.set("k" + i, i);\n'
            f'let h = 0; for (let i = 1; i <= {n}; i++) if (d.has("k" + i)) h++;\nconsole.log(h);\n',
            encoding="utf-8",
        )
        targets.append(("Node.js (Map)", ["node", str(js)]))
    else:
        targets.append(("Node.js (Map)", None))

    py = td / "w_str.py"
    py.write_text(
        f'd = {{}}\nfor i in range(1, {n + 1}): d[f"k{{i}}"] = i\n'
        f'print(sum(1 for i in range(1, {n + 1}) if f"k{{i}}" in d))\n',
        encoding="utf-8",
    )
    targets.append(("Python (dict)", ["python3", str(py)]))

    run_suite("String Key (\"k\" + i)", targets, n, runs)


def main():
    ap = argparse.ArgumentParser(description="Benchmark otomatis NiatDict.")
    ap.add_argument("--mode", choices=["all", "int", "str"], default="all")
    ap.add_argument("--n", type=int, default=100000, help="Jumlah operasi insert/lookup")
    ap.add_argument("--runs", type=int, default=3, help="Jumlah pengulangan (ambil terbaik)")
    args = ap.parse_args()

    with tempfile.TemporaryDirectory() as td:
        td = pathlib.Path(td)
        if args.mode in ("all", "int"):
            bench_int(td, args.n, args.runs)
        if args.mode in ("all", "str"):
            bench_str(td, args.n, args.runs)


if __name__ == "__main__":
    main()
