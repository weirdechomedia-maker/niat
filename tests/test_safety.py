import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NIAT_PY = os.path.join(ROOT, "niat.py")

def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT)

def test_wasm_auto_list_param_inference():
    code = """
tugas tambah_awal(st, val)
    st[0] = st[0] + val
    kembali st[0]
selesai
"""
    with tempfile.TemporaryDirectory() as td:
        nt = os.path.join(td, "auto_ptr.nt")
        wasm = os.path.join(td, "auto_ptr.wasm")
        with open(nt, "w", encoding="utf-8") as f:
            f.write(code)
        res = run([sys.executable, NIAT_PY, "--wasm", nt, "-o", wasm])
        assert res.returncode == 0, f"WASM build gagal:\n{res.stdout}\n{res.stderr}"
        js = f"""
const fs = require('fs');
(async () => {{
  const {{ instance }} = await WebAssembly.instantiate(fs.readFileSync({wasm!r}));
  const ptr = instance.exports.alloc_f64(4);
  const view = new Float64Array(instance.exports.memory.buffer, ptr, 4);
  view[0] = 10.5;
  const out = instance.exports.tambah_awal(ptr, 2.5);
  if (Math.abs(out - 13.0) > 1e-9 || Math.abs(view[0] - 13.0) > 1e-9) process.exit(2);
  console.log("OK", out);
}})().catch(e => {{ console.error(e); process.exit(1); }});
"""
        r = run(["node", "-e", js])
        assert r.returncode == 0 and "OK 13" in r.stdout, f"Node test gagal:\n{r.stdout}\n{r.stderr}"
    print("PASS wasm_auto_list_param_inference")

def test_arity_error_e0003():
    code = """
tugas jumlah(a, b)
    kembali a + b
selesai
x = jumlah(10)
tampil x
"""
    with tempfile.TemporaryDirectory() as td:
        nt = os.path.join(td, "bad_arity.nt")
        out = os.path.join(td, "bad_arity")
        with open(nt, "w", encoding="utf-8") as f:
            f.write(code)
        res = run([sys.executable, NIAT_PY, "--build", nt, "-o", out])
        assert res.returncode != 0, "Seharusnya gagal karena salah jumlah argumen"
        assert "E0003" in res.stderr, f"Harusnya E0003:\n{res.stderr}"
    print("PASS arity_error_e0003")

def test_native_safe_bounds_check():
    code = """
data = [10, 20, 30]
tampil data[1]
tampil data[5]
"""
    with tempfile.TemporaryDirectory() as td:
        nt = os.path.join(td, "oob.nt")
        out = os.path.join(td, "oob")
        with open(nt, "w", encoding="utf-8") as f:
            f.write(code)
        res = run([sys.executable, NIAT_PY, "--build", "--safe", nt, "-o", out])
        assert res.returncode == 0, f"Build --safe gagal:\n{res.stdout}\n{res.stderr}"
        r = run([out])
        assert r.returncode != 0, "Seharusnya exit != 0 saat out-of-bounds"
        assert "[NIAT Safe Mode]" in r.stderr, f"Pesan Safe Mode tidak muncul:\n{r.stderr}"
    print("PASS native_safe_bounds_check")

def test_wasm_safe_bounds_trap():
    code = """
tugas akses(i)
    arr = [1.0, 2.0, 3.0]
    kembali arr[i]
selesai
"""
    with tempfile.TemporaryDirectory() as td:
        nt = os.path.join(td, "oob_wasm.nt")
        wasm = os.path.join(td, "oob_wasm.wasm")
        with open(nt, "w", encoding="utf-8") as f:
            f.write(code)
        res = run([sys.executable, NIAT_PY, "--wasm", "--safe", nt, "-o", wasm])
        assert res.returncode == 0, f"WASM --safe build gagal:\n{res.stdout}\n{res.stderr}"
        js = f"""
const fs = require('fs');
(async () => {{
  const {{ instance }} = await WebAssembly.instantiate(fs.readFileSync({wasm!r}));
  const ok = instance.exports.akses(1);
  if (Math.abs(ok - 2.0) > 1e-9) process.exit(2);
  let trapped = false;
  try {{ instance.exports.akses(9); }} catch (e) {{ trapped = true; }}
  if (!trapped) process.exit(3);
  console.log("TRAPPED_OK");
}})().catch(e => {{ console.error(e); process.exit(1); }});
"""
        r = run(["node", "-e", js])
        assert r.returncode == 0 and "TRAPPED_OK" in r.stdout, f"WASM trap gagal:\n{r.stdout}\n{r.stderr}"
    print("PASS wasm_safe_bounds_trap")

if __name__ == "__main__":
    test_wasm_auto_list_param_inference()
    test_arity_error_e0003()
    test_native_safe_bounds_check()
    test_wasm_safe_bounds_trap()
    print("ALL SAFETY TESTS PASSED (4/4)")
