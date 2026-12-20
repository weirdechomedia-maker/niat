#!/usr/bin/env python3
"""Automated freestanding --wasm test suite for Niat."""
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NIAT = os.path.join(ROOT, "niat.py")


def build_wasm(code: str, out_wasm: str) -> None:
    src_path = out_wasm.replace(".wasm", ".nt")
    with open(src_path, "w", encoding="utf-8") as f:
        f.write(code)
    subprocess.run(
        [sys.executable, NIAT, "--wasm", src_path, "-o", out_wasm],
        check=True,
        stdout=subprocess.DEVNULL,
    )


def run_node(js_code: str) -> str:
    res = subprocess.run(
        ["node", "-e", js_code],
        check=True,
        capture_output=True,
        text=True,
    )
    return res.stdout.strip()


def test_allocator_stress(tmp: str) -> None:
    wasm = os.path.join(tmp, "alloc.wasm")
    build_wasm("tugas noop()\n    kembali 0\nselesai\n", wasm)
    out = run_node(f"""
const fs = require("fs");
const bytes = fs.readFileSync({wasm!r});
const mod = new WebAssembly.Module(bytes);
if (WebAssembly.Module.imports(mod).length !== 0) throw new Error("Expected 0 imports");
const inst = new WebAssembly.Instance(mod, {{}});
const {{ alloc_f64, free_f64, memory }} = inst.exports;
const initB = memory.buffer.byteLength;
const p0 = alloc_f64(256);
free_f64(p0, 256);
let mismatch = 0;
for (let i = 0; i < 5000; i++) {{
  const p = alloc_f64(256);
  if (p !== p0) mismatch++;
  free_f64(p, 256);
}}
const a = alloc_f64(100), b = alloc_f64(100), c = alloc_f64(100), d = alloc_f64(100);
free_f64(b, 100); free_f64(c, 100); free_f64(a, 100); free_f64(d, 100);
const merged = alloc_f64(400);
free_f64(merged, 400);
if (memory.buffer.byteLength !== initB) throw new Error("Memory grew");
if (mismatch !== 0) throw new Error("Reuse mismatch: " + mismatch);
if (merged !== a) throw new Error("Coalesce failed");
console.log("PASS allocator_stress | " + bytes.length + "B | mem=" + initB + "B | mismatch=0 | coalesce=ok");
""")
    print(out)


def test_math_accuracy(tmp: str) -> None:
    wasm = os.path.join(tmp, "math.wasm")
    build_wasm(
        """tugas test_sin(x)\n    kembali sin(x)\nselesai
tugas test_cos(x)\n    kembali cos(x)\nselesai
tugas test_atan2(y, x)\n    kembali atan2(y, x)\nselesai
tugas test_hypot(x, y)\n    kembali hypot(x, y)\nselesai
tugas test_sqrt(x)\n    kembali sqrt(x)\nselesai
tugas test_fabs(x)\n    kembali fabs(x)\nselesai
tugas test_round(x)\n    kembali round(x)\nselesai
""",
        wasm,
    )
    out = run_node(f"""
const fs = require("fs");
const bytes = fs.readFileSync({wasm!r});
const mod = new WebAssembly.Module(bytes);
if (WebAssembly.Module.imports(mod).length !== 0) throw new Error("Expected 0 imports");
const ex = new WebAssembly.Instance(mod, {{}}).exports;
let eSin = 0, eCos = 0, eAtan = 0, eHyp = 0;
for (let i = -200; i <= 200; i++) {{
  const x = i * 0.17;
  eSin = Math.max(eSin, Math.abs(ex.test_sin(x) - Math.sin(x)));
  eCos = Math.max(eCos, Math.abs(ex.test_cos(x) - Math.cos(x)));
}}
for (const a of [-10, -3.7, -0.5, 0, 0.5, 3.7, 10]) {{
  for (const b of [-10, -2.1, -0.3, 0, 0.3, 2.1, 10]) {{
    eAtan = Math.max(eAtan, Math.abs(ex.test_atan2(a, b) - Math.atan2(a, b)));
    eHyp = Math.max(eHyp, Math.abs(ex.test_hypot(a, b) - Math.hypot(a, b)));
  }}
}}
if (eSin > 1e-14 || eCos > 1e-14 || eAtan > 1e-14 || eHyp > 1e-14)
  throw new Error(`Math err too high: sin=${{eSin}} cos=${{eCos}} atan2=${{eAtan}} hypot=${{eHyp}}`);
if (ex.test_round(-2.5) !== -3 || ex.test_round(2.5) !== 3) throw new Error("Round mismatch");
console.log(`PASS math_accuracy    | ${{bytes.length}}B | sin=${{eSin.toExponential(2)}} cos=${{eCos.toExponential(2)}} atan2=${{eAtan.toExponential(2)}} hypot=${{eHyp.toExponential(2)}}`);
""")
    print(out)


def test_prime_parity(tmp: str) -> None:
    wasm = os.path.join(tmp, "prime.wasm")
    build_wasm(
        """tugas count_primes(limit)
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
""",
        wasm,
    )
    out = run_node(f"""
const fs = require("fs");
const bytes = fs.readFileSync({wasm!r});
const mod = new WebAssembly.Module(bytes);
if (WebAssembly.Module.imports(mod).length !== 0) throw new Error("Expected 0 imports");
const fn = new WebAssembly.Instance(mod, {{}}).exports.count_primes;
const got = fn(50000);
if (got !== 5133) throw new Error("Prime mismatch: " + got);
console.log("PASS prime_parity     | " + bytes.length + "B | count_primes(50000)=" + got);
""")
    print(out)


def test_arena_reset(tmp: str) -> None:
    wasm = os.path.join(tmp, "arena.wasm")
    build_wasm("tugas noop()\n    kembali 0\nselesai\n", wasm)
    out = run_node(f"""
const fs = require("fs");
const bytes = fs.readFileSync({wasm!r});
const mod = new WebAssembly.Module(bytes);
if (WebAssembly.Module.imports(mod).length !== 0) throw new Error("Expected 0 imports");
const {{ alloc_f64, arena_mark, arena_reset, memory }} = new WebAssembly.Instance(mod, {{}}).exports;
const initB = memory.buffer.byteLength;
const m0 = arena_mark();
const firstPtr = alloc_f64(256);
let loopPtr = 0, mismatch = 0;
for (let i = 0; i < 5000; i++) {{
  const m = arena_mark();
  const a = alloc_f64(128);
  alloc_f64(128);
  if (i === 0) loopPtr = a;
  else if (a !== loopPtr) mismatch++;
  arena_reset(m);
}}
arena_reset(m0);
const afterPtr = alloc_f64(64);
if (memory.buffer.byteLength !== initB) throw new Error("Memory grew");
if (firstPtr !== afterPtr) throw new Error(`Outer reset mismatch: ${{firstPtr}} != ${{afterPtr}}`);
if (mismatch !== 0) throw new Error("Inner loop mismatch: " + mismatch);
console.log(`PASS arena_reset      | ${{bytes.length}}B | mem=${{initB}}B | first=${{firstPtr}} | loop=${{loopPtr}} | mismatch=0`);
""")
    print(out)


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        test_allocator_stress(tmp)
        test_math_accuracy(tmp)
        test_prime_parity(tmp)
        test_arena_reset(tmp)
    print("ALL WASM TESTS PASSED (4/4)")


if __name__ == "__main__":
    main()
