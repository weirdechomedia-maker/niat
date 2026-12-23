import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NIAT_PY = os.path.join(ROOT, "niat.py")


def _run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT)


def _has_asan():
    with tempfile.TemporaryDirectory() as td:
        c = os.path.join(td, "chk.c")
        b = os.path.join(td, "chk")
        with open(c, "w") as f:
            f.write("int main(void){return 0;}\n")
        r = _run(["gcc", "-fsanitize=address,undefined", c, "-o", b])
        if r.returncode != 0:
            return False
        env = dict(os.environ, ASAN_OPTIONS="detect_leaks=0")
        return subprocess.run([b], capture_output=True, env=env).returncode == 0


HAS_ASAN = _has_asan()


def _check_parity(code, safe=False, norm_num=False):
    with tempfile.TemporaryDirectory() as td:
        nt = os.path.join(td, "t.nt")
        exe = os.path.join(td, "t")
        with open(nt, "w", encoding="utf-8") as f:
            f.write(code)

        rp = _run([sys.executable, NIAT_PY, nt])
        assert rp.returncode == 0, f"Python gagal:\n{rp.stderr}"

        build_cmd = [sys.executable, NIAT_PY, "--build", "--keep-c", nt, "-o", exe]
        if safe:
            build_cmd.insert(3, "--safe")
        rb = _run(build_cmd)
        assert rb.returncode == 0, f"Build C gagal:\n{rb.stdout}\n{rb.stderr}"

        rc = _run([exe])
        assert rc.returncode == 0, f"Run C gagal:\n{rc.stderr}"
        def _norm(s):
            if not norm_num:
                return s.strip()
            return "\n".join(ln[:-2] if ln.endswith(".0") else ln for ln in s.strip().splitlines())

        assert _norm(rp.stdout) == _norm(rc.stdout), (
            f"Paritas mismatch:\nPY={rp.stdout!r}\nC ={rc.stdout!r}"
        )

        if HAS_ASAN:
            c_file = os.path.splitext(nt)[0] + ".c"
            asan_exe = os.path.join(td, "t_asan")
            ra = _run(["gcc", "-O1", "-g", "-fsanitize=address,undefined", c_file, "-lm", "-o", asan_exe])
            assert ra.returncode == 0, f"GCC ASan gagal:\n{ra.stderr}"
            env = dict(os.environ, ASAN_OPTIONS="detect_leaks=0")
            rr = subprocess.run([asan_exe], capture_output=True, text=True, env=env)
            assert rr.returncode == 0, f"ASan/UBSan gagal:\n{rr.stderr}"
            assert _norm(rr.stdout) == _norm(rp.stdout)


def test_b2_deep_copy_from_param():
    code = """
tugas f(a)
    b = a
    b[0] = 9
    kembali a[0] + b[0]
selesai
p = [1, 2]
tampil f(p)
tampil p[0]
"""
    _check_parity(code)
    _check_parity(code, safe=True)
    print("PASS b2_deep_copy_from_param")


def test_b2_deep_copy_returned_source():
    code = """
tugas cek(flag)
    a = [10, 20]
    b = a
    tambah 30 ke b
    b[0] = 99
    jika flag == 1
        kembali a[0]
    selesai
    kembali b[0] + panjang(b)
selesai
tampil cek(1)
tampil cek(0)
"""
    _check_parity(code)
    print("PASS b2_deep_copy_returned_source")


def test_b2_dict_param_grow():
    code = """
tugas isi(d)
    i = 0
    selama i < 100
        k = "k" + i
        d[k] = i
        i += 1
    selesai
    kembali 0
selesai
d = {"a": "satu"}
x = isi(d)
tampil d["a"]
tampil d["k99"]
"""
    _check_parity(code, norm_num=True)
    print("PASS b2_dict_param_grow")


def test_b2_dict_param_deep_copy():
    code = """
tugas cek_dict(d)
    salin = d
    salin["a"] = "ubah"
    tampil d["a"]
    tampil salin["a"]
selesai
m = {"a": "awal"}
cek_dict(m)
tampil m["a"]
"""
    _check_parity(code)
    print("PASS b2_dict_param_deep_copy")


def test_b2_list_param_len_foreach_append():
    code = """
tugas proses(arr)
    tambah 40 ke arr
    total = 0
    untuk setiap x di arr
        total += x
    selesai
    tampil panjang(arr)
    kembali total
selesai
data = [10, 20, 30]
tampil proses(data)
tampil panjang(data)
tampil data[3]
"""
    _check_parity(code)
    _check_parity(code, safe=True)
    print("PASS b2_list_param_len_foreach_append")


def test_b2_list_str_param_append_and_gabung():
    code = """
tugas tambah_kata(arr)
    tambah "niat" ke arr
    kembali gabung(arr, "-")
selesai
kata = ["halo"]
tampil tambah_kata(kata)
tampil panjang(kata)
"""
    _check_parity(code)
    _check_parity(code, safe=True)
    print("PASS b2_list_str_param_append_and_gabung")


def test_b2_wasm_export_abi_preserved():
    code = """
tugas tambah_awal(st, val)
    st[0] = st[0] + val
    kembali st[0]
selesai
"""
    with tempfile.TemporaryDirectory() as td:
        nt = os.path.join(td, "abi.nt")
        wasm = os.path.join(td, "abi.wasm")
        with open(nt, "w", encoding="utf-8") as f:
            f.write(code)
        for flags in ([], ["--safe"]):
            res = _run([sys.executable, NIAT_PY, "--wasm", *flags, nt, "-o", wasm])
            assert res.returncode == 0, f"WASM build {flags} gagal:\n{res.stderr}"
            js = f"""
const fs = require('fs');
(async () => {{
  const {{ instance }} = await WebAssembly.instantiate(fs.readFileSync({wasm!r}));
  const ptr = instance.exports.alloc_f64(4);
  const view = new Float64Array(instance.exports.memory.buffer, ptr, 4);
  view[0] = 5.0;
  const out = instance.exports.tambah_awal(ptr, 2.5);
  if (Math.abs(out - 7.5) > 1e-9) process.exit(2);
}})().catch(e => {{ console.error(e); process.exit(1); }});
"""
            rn = _run(["node", "-e", js])
            assert rn.returncode == 0, f"WASM node {flags} gagal:\n{rn.stderr}"
    print("PASS b2_wasm_export_abi_preserved")


if __name__ == "__main__":
    test_b2_deep_copy_from_param()
    test_b2_deep_copy_returned_source()
    test_b2_dict_param_grow()
    test_b2_dict_param_deep_copy()
    test_b2_list_param_len_foreach_append()
    test_b2_list_str_param_append_and_gabung()
    test_b2_wasm_export_abi_preserved()
    print(f"ALL BATCH 2 TESTS PASSED (7/7, ASan={'ON' if HAS_ASAN else 'SKIP'})")
