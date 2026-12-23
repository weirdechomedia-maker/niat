import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NIAT = ROOT / "niat.py"


def _has_asan():
    with tempfile.TemporaryDirectory() as td:
        c = Path(td) / "t.c"
        b = Path(td) / "t"
        c.write_text("int main(void){return 0;}\n")
        r = subprocess.run(["gcc", "-fsanitize=address,undefined", str(c), "-o", str(b)], capture_output=True)
        if r.returncode != 0:
            return False
        env = dict(os.environ, ASAN_OPTIONS="detect_leaks=0")
        r2 = subprocess.run([str(b)], capture_output=True, env=env)
        return r2.returncode == 0


HAS_ASAN = _has_asan()


def _run_py_c(code: str, safe: bool = False):
    with tempfile.TemporaryDirectory() as td:
        nt = Path(td) / "prog.nt"
        exe = Path(td) / "prog"
        nt.write_text(code, encoding="utf-8")
        rp = subprocess.run([sys.executable, str(NIAT), str(nt)], capture_output=True, text=True)
        assert rp.returncode == 0, f"PY fail: {rp.stderr}"
        cmd = [sys.executable, str(NIAT), "--build", str(nt), "-o", str(exe), "--keep-c"]
        if safe:
            cmd.append("--safe")
        rb = subprocess.run(cmd, capture_output=True, text=True)
        assert rb.returncode == 0, f"C build fail: {rb.stderr}"
        rc = subprocess.run([str(exe)], capture_output=True, text=True)
        assert rc.returncode == 0, f"C run fail: {rc.stderr}"
        if HAS_ASAN:
            c_file = Path(str(exe) + ".c")
            a_exe = Path(td) / "prog_asan"
            ra = subprocess.run(
                ["gcc", "-O1", "-g", "-fsanitize=address,undefined", str(c_file), "-o", str(a_exe), "-lm"],
                capture_output=True, text=True,
            )
            assert ra.returncode == 0, f"ASan build fail: {ra.stderr}"
            env = dict(os.environ, ASAN_OPTIONS="detect_leaks=0")
            rr = subprocess.run([str(a_exe)], capture_output=True, text=True, env=env)
            assert rr.returncode == 0, f"ASan run fail: {rr.stderr}"
            assert rr.stdout == rc.stdout, f"ASan stdout mismatch: {rr.stdout!r} != {rc.stdout!r}"
        return rp.stdout.strip(), rc.stdout.strip()


def test_b1_param_list_reassign_var_and_lit():
    code = """
tugas f(arr, other)
    arr = other
    kembali arr[0]
selesai
tugas g(arr)
    arr = [12, 34]
    kembali arr[0]
selesai
tugas alias_same(a, b)
    a = [1, 2]
    kembali a[0] + b[0]
selesai
p = [9, 9]
q = [1, 2]
tampil f(p, q)
tampil p[0]
tampil panjang(p)
tampil g(p)
tampil p[0]
tampil alias_same(p, p)
tampil p[0]
"""
    for safe in (False, True):
        py_out, c_out = _run_py_c(code, safe=safe)
        assert py_out == "1\n9\n2\n12\n9\n10\n9", f"PY unexpected: {py_out!r}"
        assert c_out == py_out, f"C(safe={safe}) mismatch: {c_out!r} != {py_out!r}"
    print("PASS v152_param_list_reassign_var_and_lit")


def test_b1_param_dict_reassign_var_and_lit():
    code = """
tugas f(d, other)
    d = other
    kembali d["x"]
selesai
tugas g(d)
    d = {"x": "baru"}
    kembali d["x"]
selesai
m = {"x": "awal"}
n = {"x": "lain"}
tampil f(m, n)
tampil m["x"]
tampil g(m)
tampil m["x"]
"""
    py_out, c_out = _run_py_c(code)
    assert py_out == "lain\nawal\nbaru\nawal", f"PY unexpected: {py_out!r}"
    assert c_out == py_out, f"C mismatch: {c_out!r} != {py_out!r}"
    print("PASS v152_param_dict_reassign_var_and_lit")


def test_b2_oper_on_param_list_and_dict():
    code = """
tugas f(a)
    b = oper a
    b[0] = 5
    kembali b[0]
selesai
tugas fd(d)
    b = oper d
    b["k"] = "ubah"
    kembali b["k"]
selesai
p = [1, 2]
tampil f(p)
tampil p[0]
tampil panjang(p)
m = {"k": "awal"}
tampil fd(m)
tampil m["k"]
"""
    for safe in (False, True):
        py_out, c_out = _run_py_c(code, safe=safe)
        assert py_out == "5\n5\n2\nubah\nubah", f"PY unexpected: {py_out!r}"
        assert c_out == py_out, f"C(safe={safe}) mismatch: {c_out!r} != {py_out!r}"
    print("PASS v152_oper_on_param_list_and_dict")


def test_b5_param_forwarding_inference():
    code = """
tugas g(a)
    kembali a[0]
selesai
tugas f(a)
    kembali g(a)
selesai
"""
    with tempfile.TemporaryDirectory() as td:
        nt = Path(td) / "fwd.nt"
        exe = Path(td) / "fwd"
        wasm = Path(td) / "fwd.wasm"
        nt.write_text(code, encoding="utf-8")
        r1 = subprocess.run([sys.executable, str(NIAT), "--build", str(nt), "-o", str(exe)], capture_output=True, text=True)
        assert r1.returncode == 0, f"C fwd fail: {r1.stderr}"
        r2 = subprocess.run([sys.executable, str(NIAT), "--wasm", str(nt), "-o", str(wasm)], capture_output=True, text=True)
        assert r2.returncode == 0, f"WASM fwd fail: {r2.stderr}"
    print("PASS v152_param_forwarding_inference")



def test_b3_wasm_non_safe_panjang_list_param():
    import shutil
    code = """
tugas f(a)
    kembali panjang(a) + a[0]
selesai
tugas hanya_len(a)
    kembali panjang(a)
selesai
"""
    has_node = shutil.which("node") is not None
    with tempfile.TemporaryDirectory() as td:
        nt = Path(td) / "wlen.nt"
        nt.write_text(code, encoding="utf-8")
        for safe in (False, True):
            wasm = Path(td) / f"wlen_{'safe' if safe else 'fast'}.wasm"
            cmd = [sys.executable, str(NIAT), "--wasm", str(nt), "-o", str(wasm)]
            if safe:
                cmd.append("--safe")
            r = subprocess.run(cmd, capture_output=True, text=True)
            assert r.returncode == 0, f"WASM(safe={safe}) build fail: {r.stderr}"
            if has_node:
                js = f"""
const fs = require('fs');
(async () => {{
  const {{ instance }} = await WebAssembly.instantiate(fs.readFileSync({str(wasm)!r}));
  const e = instance.exports;
  const ptr = e.alloc_f64(4);
  const view = new Float64Array(e.memory.buffer, ptr, 4);
  view.set([1, 2, 3, 4]);
  console.log(e.f(ptr), e.hanya_len(ptr));
}})();
"""
                rn = subprocess.run(["node", "-e", js], capture_output=True, text=True)
                assert rn.returncode == 0, f"Node(safe={safe}) fail: {rn.stderr}"
                assert rn.stdout.strip() == "5 4", f"Node(safe={safe}) unexpected: {rn.stdout!r}"
    print(f"PASS v152_wasm_non_safe_panjang_list_param (node={'ON' if has_node else 'BUILD_ONLY'})")


def test_b4_dict_numeric_arithmetic():
    code = """
tugas f(d)
    b = d
    d = {"x": 1}
    kembali b["x"] * 10 + d["x"]
selesai
m = {"x": 9}
tampil f(m)
tampil m["x"]
tampil m["x"] - 2
tampil -m["x"]
"""
    for safe in (False, True):
        py_out, c_out = _run_py_c(code, safe=safe)
        py_vals = [float(x) for x in py_out.splitlines()]
        c_vals = [float(x) for x in c_out.splitlines()]
        assert py_vals == [91.0, 9.0, 7.0, -9.0], f"PY unexpected: {py_vals}"
        assert c_vals == py_vals, f"C(safe={safe}) mismatch: {c_vals} != {py_vals}"
    print("PASS v152_dict_numeric_arithmetic")



def test_b1_pisah_and_dict_alias_hermes():
    code = """
tugas ganti_pisah(arr)
    arr = pisah("x,y,z", ",")
    kembali panjang(arr)
selesai
tugas alias_dict(a, b)
    a = {"x": 1}
    kembali a["x"] + b["x"]
selesai
p = ["a", "b"]
tampil ganti_pisah(p)
tampil p[0]
tampil panjang(p)
m = {"x": 9}
tampil alias_dict(m, m)
tampil m["x"]
"""
    for safe in (False, True):
        py_out, c_out = _run_py_c(code, safe=safe)
        py_lines = py_out.splitlines()
        c_lines = c_out.splitlines()
        assert py_lines == ["3", "a", "2", "10", "9"], f"PY unexpected: {py_lines}"
        assert c_lines[:3] == py_lines[:3], f"C(safe={safe}) pisah mismatch: {c_lines[:3]}"
        assert [float(x) for x in c_lines[3:]] == [10.0, 9.0], f"C(safe={safe}) dict alias mismatch: {c_lines[3:]}"
    print("PASS v152_pisah_and_dict_alias_hermes")


def test_b2_oper_list_wasm():
    import shutil
    code = """
tugas f(a)
    b = oper a
    b[0] = 5
    kembali b[0]
selesai
"""
    has_node = shutil.which("node") is not None
    with tempfile.TemporaryDirectory() as td:
        nt = Path(td) / "woper.nt"
        nt.write_text(code, encoding="utf-8")
        for safe in (False, True):
            wasm = Path(td) / f"woper_{'safe' if safe else 'fast'}.wasm"
            cmd = [sys.executable, str(NIAT), "--wasm", str(nt), "-o", str(wasm)]
            if safe:
                cmd.append("--safe")
            r = subprocess.run(cmd, capture_output=True, text=True)
            assert r.returncode == 0, f"WASM oper(safe={safe}) build fail: {r.stderr}"
            if has_node:
                js = f"""
const fs = require('fs');
(async () => {{
  const {{ instance }} = await WebAssembly.instantiate(fs.readFileSync({str(wasm)!r}));
  const e = instance.exports;
  const ptr = e.alloc_f64(2);
  const view = new Float64Array(e.memory.buffer, ptr, 2);
  view.set([1, 2]);
  console.log(e.f(ptr), view[0]);
}})();
"""
                rn = subprocess.run(["node", "-e", js], capture_output=True, text=True)
                assert rn.returncode == 0, f"Node oper(safe={safe}) fail: {rn.stderr}"
                assert rn.stdout.strip() == "5 5", f"Node oper(safe={safe}) unexpected: {rn.stdout!r}"
    print(f"PASS v152_oper_list_wasm (node={'ON' if has_node else 'BUILD_ONLY'})")


def test_b4_dict_add_num_vs_str():
    code = """
m = {"x": 9, "s": "a"}
tampil m["x"] + 1
tampil 1 + m["x"]
tampil m["s"] + "a"
"""
    for safe in (False, True):
        py_out, c_out = _run_py_c(code, safe=safe)
        py_lines = py_out.splitlines()
        c_lines = c_out.splitlines()
        assert [float(x) for x in py_lines[:2]] == [10.0, 10.0], f"PY num add unexpected: {py_lines}"
        assert [float(x) for x in c_lines[:2]] == [10.0, 10.0], f"C(safe={safe}) num add mismatch: {c_lines}"
        assert py_lines[2] == "aa" and c_lines[2] == "aa", f"Str concat mismatch: PY={py_lines[2]!r} C={c_lines[2]!r}"
    print("PASS v152_dict_add_num_vs_str")


def test_b5_forwarding_3hop_and_len_helper():
    code = """
tugas g(a)
    kembali a[0]
selesai
tugas f(a)
    kembali g(a)
selesai
tugas h(a)
    kembali f(a)
selesai
tugas len_helper(a)
    kembali panjang(a)
selesai
tugas len_fwd(a)
    kembali len_helper(a)
selesai
"""
    with tempfile.TemporaryDirectory() as td:
        nt = Path(td) / "fwd3.nt"
        exe = Path(td) / "fwd3"
        nt.write_text(code, encoding="utf-8")
        r1 = subprocess.run([sys.executable, str(NIAT), "--build", str(nt), "-o", str(exe)], capture_output=True, text=True)
        assert r1.returncode == 0, f"C fwd3 fail: {r1.stderr}"
        for safe in (False, True):
            wasm = Path(td) / f"fwd3_{'safe' if safe else 'fast'}.wasm"
            cmd = [sys.executable, str(NIAT), "--wasm", str(nt), "-o", str(wasm)]
            if safe:
                cmd.append("--safe")
            r2 = subprocess.run(cmd, capture_output=True, text=True)
            assert r2.returncode == 0, f"WASM fwd3(safe={safe}) fail: {r2.stderr}"
    print("PASS v152_forwarding_3hop_and_len_helper")


if __name__ == "__main__":
    test_b1_param_list_reassign_var_and_lit()
    test_b1_param_dict_reassign_var_and_lit()
    test_b2_oper_on_param_list_and_dict()
    test_b5_param_forwarding_inference()
    test_b3_wasm_non_safe_panjang_list_param()
    test_b4_dict_numeric_arithmetic()
    test_b1_pisah_and_dict_alias_hermes()
    test_b2_oper_list_wasm()
    test_b4_dict_add_num_vs_str()
    test_b5_forwarding_3hop_and_len_helper()
    print(f"ALL v1.5.2 TESTS PASSED (10/10, ASan={'ON' if HAS_ASAN else 'SKIP'})")
