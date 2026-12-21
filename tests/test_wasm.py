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


def test_fmod_regression(tmp: str) -> None:
    wasm = os.path.join(tmp, "fmod.wasm")
    build_wasm("tugas test_fmod(a, b)\n    kembali a % b\nselesai\n", wasm)
    out = run_node(f"""
const fs = require("fs");
const bytes = fs.readFileSync({wasm!r});
const mod = new WebAssembly.Module(bytes);
if (WebAssembly.Module.imports(mod).length !== 0) throw new Error("Expected 0 imports");
const ex = new WebAssembly.Instance(mod, {{}}).exports;
const refMod = (a, b) => {{
  if (b === 0) return NaN;
  let r = a % b;
  if (r !== 0 && ((r < 0) !== (b < 0))) r += b;
  return r;
}};
const cases = [
  [-1, 5], [1, -5], [-5, -2], [1e12, 3],
  [9007199254740994, 3], [1e200, 1e-200], [10, 0], [-1e-20, 1],
  [0, 5], [-5, 5], [Infinity, 3], [NaN, 3], [3, NaN],
  [3, Infinity], [-3, Infinity], [1e-323, 5e-324], [1e308, 1e-308]
];
for (const [a, b] of cases) {{
  const got = ex.test_fmod(a, b);
  const exp = refMod(a, b);
  const ok = (Number.isNaN(got) && Number.isNaN(exp)) || Object.is(got, exp);
  if (!ok) throw new Error(`fmod(${{a}}, ${{b}}) got=${{got}} exp=${{exp}}`);
}}
console.log(`PASS fmod_regression  | ${{bytes.length}}B | cases=${{cases.length}}/${{cases.length}}`);
""")
    print(out)


def test_trig_large_range(tmp: str) -> None:
    wasm = os.path.join(tmp, "trig_large.wasm")
    build_wasm(
        "tugas test_sin(x)\n    kembali sin(x)\nselesai\n"
        "tugas test_cos(x)\n    kembali cos(x)\nselesai\n",
        wasm,
    )
    out = run_node(f"""
const fs = require("fs");
const bytes = fs.readFileSync({wasm!r});
const mod = new WebAssembly.Module(bytes);
if (WebAssembly.Module.imports(mod).length !== 0) throw new Error("Expected 0 imports");
const ex = new WebAssembly.Instance(mod, {{}}).exports;
let maxErr = 0;
for (const x of [0, Math.PI / 2, 1e6, 1e10, -1e10]) {{
  const ds = Math.abs(ex.test_sin(x) - Math.sin(x));
  const dc = Math.abs(ex.test_cos(x) - Math.cos(x));
  maxErr = Math.max(maxErr, ds, dc);
  if (!(ds < 1e-13 && dc < 1e-13))
    throw new Error(`trig(${{x}}) dsin=${{ds}} dcos=${{dc}}`);
}}
for (const x of [NaN, Infinity, -Infinity]) {{
  if (!Number.isNaN(ex.test_sin(x)) || !Number.isNaN(ex.test_cos(x)))
    throw new Error(`trig(${{x}}) expected NaN`);
}}
console.log(`PASS trig_large_range | ${{bytes.length}}B | max_err=${{maxErr.toExponential(2)}} | nan_inf=ok`);
""")
    print(out)


def test_arena_coalesce_edge(tmp: str) -> None:
    wasm = os.path.join(tmp, "arena_edge.wasm")
    build_wasm("tugas noop()\n    kembali 0\nselesai\n", wasm)
    out = run_node(f"""
const fs = require("fs");
const bytes = fs.readFileSync({wasm!r});
const mod = new WebAssembly.Module(bytes);
if (WebAssembly.Module.imports(mod).length !== 0) throw new Error("Expected 0 imports");

// 1. Free-coalesced spanning mark
{{
  const I = new WebAssembly.Instance(mod, {{}}).exports;
  const s0 = I.alloc_f64(4);
  new Float64Array(I.memory.buffer, s0, 4).set([11, 22, 33, 44]);
  const a = I.alloc_f64(16);
  const m = I.arena_mark();
  const b = I.alloc_f64(16);
  I.free_f64(a, 16);
  I.free_f64(b, 16);
  I.alloc_f64(64);
  I.arena_reset(m);
  if (Array.from(new Float64Array(I.memory.buffer, s0, 4)).join(",") !== "11,22,33,44")
    throw new Error("free-coalesce corrupted s0");
  const d = I.alloc_f64(16), e = I.alloc_f64(16), f = I.alloc_f64(16);
  if (new Set([s0, d, e, f]).size !== 4)
    throw new Error(`free-coalesce overlap: ${{s0}},${{d}},${{e}},${{f}}`);
  new Float64Array(I.memory.buffer, e, 16).fill(123);
  new Float64Array(I.memory.buffer, f, 16).fill(999);
  if (new Float64Array(I.memory.buffer, e, 16)[0] !== 123)
    throw new Error("free-coalesce payload clobbered");
}}

// 2. Used-coalesced spanning mark (exact fit)
{{
  const I = new WebAssembly.Instance(mod, {{}}).exports;
  const s0 = I.alloc_f64(4);
  new Float64Array(I.memory.buffer, s0, 4).set([55, 66, 77, 88]);
  const a = I.alloc_f64(16);
  const m = I.arena_mark();
  const b = I.alloc_f64(16);
  I.free_f64(a, 16);
  I.free_f64(b, 16);
  const c = I.alloc_f64(34);
  new Float64Array(I.memory.buffer, c, 34).fill(777);
  I.arena_reset(m);
  const g = I.alloc_f64(16);
  new Float64Array(I.memory.buffer, g, 16).fill(888);
  if (Array.from(new Float64Array(I.memory.buffer, s0, 4)).join(",") !== "55,66,77,88")
    throw new Error("used-exact corrupted s0");
  if (new Float64Array(I.memory.buffer, c, 34)[20] !== 777 || g < c + 34 * 8 + 16)
    throw new Error(`used-exact overlap: c=${{c}} g=${{g}}`);
}}

// 3. Used-coalesced spanning mark (split)
{{
  const I = new WebAssembly.Instance(mod, {{}}).exports;
  const a = I.alloc_f64(16);
  const m = I.arena_mark();
  const b = I.alloc_f64(16);
  I.free_f64(a, 16);
  I.free_f64(b, 16);
  const c = I.alloc_f64(20);
  new Float64Array(I.memory.buffer, c, 20).fill(4321);
  I.arena_reset(m);
  const g = I.alloc_f64(16);
  new Float64Array(I.memory.buffer, g, 16).fill(9876);
  if (new Float64Array(I.memory.buffer, c, 20)[19] !== 4321 || g < c + 20 * 8 + 16)
    throw new Error(`used-split overlap: c=${{c}} g=${{g}}`);
}}

// 4. Nested marks + bogus mark inside free header
{{
  const I = new WebAssembly.Instance(mod, {{}}).exports;
  const m0 = I.arena_mark();
  const p = I.alloc_f64(8);
  new Float64Array(I.memory.buffer, p, 8).fill(321);
  const m1 = I.arena_mark();
  const q = I.alloc_f64(8);
  I.arena_reset(m1);
  const r = I.alloc_f64(8);
  if (q !== r || new Float64Array(I.memory.buffer, p, 8)[0] !== 321)
    throw new Error("nested reset mismatch");
  I.free_f64(r, 8);
  I.arena_reset(r - 12);
  if (new Float64Array(I.memory.buffer, p, 8)[0] !== 321)
    throw new Error("bogus header mark corrupted p");
  const t = I.alloc_f64(8);
  if (t < p + 8 * 8 + 16) throw new Error(`bogus header mark overlap: p=${{p}} t=${{t}}`);
  I.arena_reset(m0);
  if (I.alloc_f64(8) !== p) throw new Error("outer reset mismatch");
}}

console.log(`PASS arena_coalesce   | ${{bytes.length}}B | free=ok | used_exact=ok | used_split=ok | nested=ok`);
""")
    print(out)


def test_alloc_overflow(tmp: str) -> None:
    wasm = os.path.join(tmp, "overflow.wasm")
    build_wasm("tugas noop()\n    kembali 0\nselesai\n", wasm)
    out = run_node(f"""
const fs = require("fs");
const bytes = fs.readFileSync({wasm!r});
const mod = new WebAssembly.Module(bytes);
if (WebAssembly.Module.imports(mod).length !== 0) throw new Error("Expected 0 imports");
const {{ alloc_f64, memory }} = new WebAssembly.Instance(mod, {{}}).exports;
const initB = memory.buffer.byteLength;
for (const n of [0, 0x1fffe001, 0x20000000, 0xffffffff]) {{
  if (alloc_f64(n) !== 0) throw new Error(`Expected 0 for alloc_f64(${{n}})`);
}}
if (memory.buffer.byteLength !== initB) throw new Error("Memory grew on invalid alloc");
console.log(`PASS alloc_overflow   | ${{bytes.length}}B | mem=${{initB}}B | guards=ok`);
""")
    print(out)


def test_math_edge_cases(tmp: str) -> None:
    wasm = os.path.join(tmp, "math_edge.wasm")
    build_wasm(
        "tugas f_hypot(x, y)\n    kembali hypot(x, y)\nselesai\n"
        "tugas f_atan2(y, x)\n    kembali atan2(y, x)\nselesai\n",
        wasm,
    )
    out = run_node(f"""
const fs = require("fs");
const bytes = fs.readFileSync({wasm!r});
const mod = new WebAssembly.Module(bytes);
if (WebAssembly.Module.imports(mod).length !== 0) throw new Error("Expected 0 imports");
const {{ f_hypot, f_atan2 }} = new WebAssembly.Instance(mod, {{}}).exports;
const near = (a, b, rel = 1e-14) => Math.abs(a - b) <= rel * Math.max(1, Math.abs(b));

if (!near(f_hypot(3e200, 4e200), 5e200)) throw new Error("hypot large overflow");
if (!near(f_hypot(3e-200, 4e-200), 5e-200, 1e-12)) throw new Error("hypot tiny underflow");
if (f_hypot(Infinity, NaN) !== Infinity) throw new Error("hypot(Inf, NaN) != Inf");
if (f_hypot(NaN, -Infinity) !== Infinity) throw new Error("hypot(NaN, -Inf) != Inf");
if (!Number.isNaN(f_hypot(NaN, 1))) throw new Error("hypot(NaN, 1) != NaN");
if (f_hypot(0, 0) !== 0) throw new Error("hypot(0, 0) != 0");

const cases = [
  [Infinity, Infinity, Math.PI / 4],
  [-Infinity, Infinity, -Math.PI / 4],
  [Infinity, -Infinity, 3 * Math.PI / 4],
  [-Infinity, -Infinity, -3 * Math.PI / 4],
  [1, Infinity, 0],
  [1, -Infinity, Math.PI],
  [-1, -Infinity, -Math.PI],
  [Infinity, 1, Math.PI / 2],
  [-Infinity, 1, -Math.PI / 2],
];
for (const [y, x, exp] of cases) {{
  const got = f_atan2(y, x);
  if (!near(got, exp)) throw new Error(`atan2(${{y}}, ${{x}}) got=${{got}} exp=${{exp}}`);
}}
if (!Number.isNaN(f_atan2(NaN, 1)) || !Number.isNaN(f_atan2(1, NaN))) {{
  throw new Error("atan2 NaN propagation failed");
}}
console.log(`PASS math_edge_cases | ${{bytes.length}}B | hypot=6/6 | atan2=11/11`);
""")
    print(out)


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        test_allocator_stress(tmp)
        test_math_accuracy(tmp)
        test_prime_parity(tmp)
        test_arena_reset(tmp)
        test_fmod_regression(tmp)
        test_trig_large_range(tmp)
        test_arena_coalesce_edge(tmp)
        test_alloc_overflow(tmp)
        test_math_edge_cases(tmp)
    print("ALL WASM TESTS PASSED (9/9)")


if __name__ == "__main__":
    main()
