#!/usr/bin/env python3
"""Reproducible prime-counting benchmark: Niat (Native/Wasm) vs C vs Rust vs JS."""
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NIAT = os.path.join(ROOT, "niat.py")
LIMIT = 200_000
EXPECTED = 17_984
RUNS = 5

NIAT_PRIME_SRC = """tugas count_primes(limit)
    count = 0
    n = 2
    selama n <= limit
        is_prime = 1
        d = 2
        selama d * d <= n
            jika n % d == 0
                is_prime = 0
                berhenti
            selesai
            d = d + 1
        selesai
        jika is_prime == 1
            count = count + 1
        selesai
        n = n + 1
    selesai
    kembali count
selesai
"""

C_SRC = f"""#include <stdio.h>
long count_primes(long limit) {{
    long count = 0;
    for (long n = 2; n <= limit; n++) {{
        int is_prime = 1;
        for (long d = 2; d * d <= n; d++) {{
            if (n % d == 0) {{ is_prime = 0; break; }}
        }}
        if (is_prime) count++;
    }}
    return count;
}}
int main(void) {{
    printf("%ld\\n", count_primes({LIMIT}));
    return 0;
}}
"""

RS_SRC = f"""fn count_primes(limit: i64) -> i64 {{
    let mut count = 0i64;
    let mut n = 2i64;
    while n <= limit {{
        let mut is_prime = true;
        let mut d = 2i64;
        while d * d <= n {{
            if n % d == 0 {{
                is_prime = false;
                break;
            }}
            d += 1;
        }}
        if is_prime {{
            count += 1;
        }}
        n += 1;
    }}
    count
}}
fn main() {{
    println!("{{}}", count_primes({LIMIT}));
}}
"""


def bench_cmd(cmd):
    times = []
    out = ""
    for _ in range(RUNS):
        t0 = time.perf_counter()
        res = subprocess.run(cmd, check=True, capture_output=True, text=True)
        times.append((time.perf_counter() - t0) * 1000.0)
        out = res.stdout.strip()
    return statistics.median(times), out


def main():
    print(f"=== Benchmark Prima (N = {LIMIT:,}, median {RUNS}x) ===")
    print(f"{'Target':<26} | {'Median (ms)':>11} | {'Size (KB)':>10} | Status")
    print("-" * 66)

    with tempfile.TemporaryDirectory() as tmp:
        # 1. Niat Native
        nt_nat = os.path.join(tmp, "prime_nat.nt")
        bin_nat = os.path.join(tmp, "prime_nat")
        with open(nt_nat, "w", encoding="utf-8") as f:
            f.write(NIAT_PRIME_SRC + f"\ntampil count_primes({LIMIT})\n")
        subprocess.run(
            [sys.executable, NIAT, "--build", nt_nat, "-o", bin_nat],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        t_nat, out_nat = bench_cmd([bin_nat])
        sz_nat = os.path.getsize(bin_nat) / 1024.0
        print(f"{'Niat Native (gcc -O3)':<26} | {t_nat:>11.2f} | {sz_nat:>10.1f} | {'OK' if out_nat == str(EXPECTED) else out_nat}")

        # 2. Niat Wasm (requires node)
        if shutil.which("node"):
            nt_wasm = os.path.join(tmp, "prime_wasm.nt")
            out_wasm = os.path.join(tmp, "prime_wasm.wasm")
            with open(nt_wasm, "w", encoding="utf-8") as f:
                f.write(NIAT_PRIME_SRC)
            subprocess.run(
                [sys.executable, NIAT, "--wasm", nt_wasm, "-o", out_wasm],
                check=True,
                stdout=subprocess.DEVNULL,
            )
            sz_wasm = os.path.getsize(out_wasm) / 1024.0
            js_wasm = (
                f"const fs=require('fs');"
                f"const m=new WebAssembly.Module(fs.readFileSync({out_wasm!r}));"
                f"const fn=new WebAssembly.Instance(m,{{}}).exports.count_primes;"
                f"const times=[]; let r=0;"
                f"for(let i=0;i<{RUNS};i++){{const t0=performance.now();r=fn({LIMIT});times.push(performance.now()-t0);}}"
                f"times.sort((a,b)=>a-b);"
                f"console.log(times[{RUNS//2}].toFixed(2)+' '+r);"
            )
            res = subprocess.run(["node", "-e", js_wasm], check=True, capture_output=True, text=True).stdout.strip()
            t_w, out_w = res.split()
            print(f"{'Niat Wasm (0-import)':<26} | {float(t_w):>11.2f} | {sz_wasm:>10.2f} | {'OK' if out_w == str(EXPECTED) else out_w}")

            # 3. Node.js V8
            js_v8 = (
                f"function cp(lim){{let c=0;for(let n=2;n<=lim;n++){{let p=1;for(let d=2;d*d<=n;d++)if(n%d===0){{p=0;break;}}if(p)c++;}}return c;}}"
                f"const times=[]; let r=0;"
                f"for(let i=0;i<{RUNS};i++){{const t0=performance.now();r=cp({LIMIT});times.push(performance.now()-t0);}}"
                f"times.sort((a,b)=>a-b);"
                f"console.log(times[{RUNS//2}].toFixed(2)+' '+r);"
            )
            res_j = subprocess.run(["node", "-e", js_v8], check=True, capture_output=True, text=True).stdout.strip()
            t_j, out_j = res_j.split()
            print(f"{'Node.js V8 (JIT)':<26} | {float(t_j):>11.2f} | {'runtime':>10} | {'OK' if out_j == str(EXPECTED) else out_j}")

        # 4. C (gcc -O3)
        if shutil.which("gcc"):
            c_file = os.path.join(tmp, "prime.c")
            c_bin = os.path.join(tmp, "prime_c")
            with open(c_file, "w", encoding="utf-8") as f:
                f.write(C_SRC)
            subprocess.run(["gcc", "-O3", "-march=native", "-s", c_file, "-o", c_bin], check=True)
            t_c, out_c = bench_cmd([c_bin])
            sz_c = os.path.getsize(c_bin) / 1024.0
            print(f"{'C (gcc -O3 -s)':<26} | {t_c:>11.2f} | {sz_c:>10.1f} | {'OK' if out_c == str(EXPECTED) else out_c}")

        # 5. Rust (rustc -O)
        if shutil.which("rustc"):
            rs_file = os.path.join(tmp, "prime.rs")
            rs_bin = os.path.join(tmp, "prime_rs")
            with open(rs_file, "w", encoding="utf-8") as f:
                f.write(RS_SRC)
            subprocess.run(["rustc", "-O", "-C", "strip=symbols", rs_file, "-o", rs_bin], check=True)
            t_rs, out_rs = bench_cmd([rs_bin])
            sz_rs = os.path.getsize(rs_bin) / 1024.0
            print(f"{'Rust (rustc -O)':<26} | {t_rs:>11.2f} | {sz_rs:>10.1f} | {'OK' if out_rs == str(EXPECTED) else out_rs}")
        else:
            print(f"{'Rust (rustc -O)':<26} | {'(skip)':>11} | {'-':>10} | rustc belum terpasang")


if __name__ == "__main__":
    main()
