from pathlib import Path
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NIAT_PY = os.path.join(ROOT, "niat.py")

def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT)

def expect_compile_err(code: str, err_code: str, label: str):
    with tempfile.TemporaryDirectory() as td:
        nt = os.path.join(td, "err.nt")
        out = os.path.join(td, "err")
        with open(nt, "w", encoding="utf-8") as f:
            f.write(code)
        res = run([sys.executable, NIAT_PY, "--build", nt, "-o", out])
        assert res.returncode != 0, f"{label}: seharusnya gagal dengan {err_code}"
        assert err_code in res.stderr and "help:" in res.stderr, (
            f"{label}: harusnya {err_code} + help:\n{res.stderr}"
        )
    print(f"PASS {label} | {err_code}")

def test_use_after_move_e0005():
    expect_compile_err("""
a = [1, 2, 3]
b = oper a
tampil a[0]
""", "E0005", "use_after_move_e0005")

def test_move_in_loop_e0005():
    expect_compile_err("""
tugas pakai(v)
    kembali v
selesai
a = 10
ulangi 2 kali
    x = pakai(oper a)
selesai
""", "E0005", "move_in_loop_e0005")

def test_move_then_reassign_ok():
    code = """
a = [10, 20]
b = oper a
a = [30, 40]
tampil b[0]
tampil a[1]
"""
    with tempfile.TemporaryDirectory() as td:
        nt = os.path.join(td, "move_ok.nt")
        out = os.path.join(td, "move_ok")
        with open(nt, "w", encoding="utf-8") as f:
            f.write(code)
        py_r = run([sys.executable, NIAT_PY, nt])
        assert py_r.returncode == 0, f"PY gagal:\n{py_r.stderr}"
        res = run([sys.executable, NIAT_PY, "--build", nt, "-o", out])
        assert res.returncode == 0, f"C build gagal:\n{res.stdout}\n{res.stderr}"
        c_r = run([out])
        assert c_r.returncode == 0 and c_r.stdout.strip() == py_r.stdout.strip() == "10\n40", (
            f"Mismatch PY={py_r.stdout!r} C={c_r.stdout!r}"
        )
    print("PASS move_then_reassign_ok")

def test_borrow_read_mutation_blocked_e0006():
    expect_compile_err("""
a = 5
r = hutang a
r += 1
""", "E0006", "borrow_read_write_self_e0006")
    expect_compile_err("""
a = 5
r = hutang a
a = 9
""", "E0006", "borrow_read_write_owner_e0006")
    expect_compile_err("""
a = 5
r = hutang a
w = hutang ubah a
""", "E0006", "borrow_read_plus_mut_e0006")

def test_borrow_mut_exclusive_e0006():
    expect_compile_err("""
a = 10
w = hutang ubah a
tampil a
""", "E0006", "borrow_mut_read_owner_e0006")
    expect_compile_err("""
a = 10
w = hutang ubah a
r = hutang a
""", "E0006", "borrow_mut_plus_read_e0006")

def test_lunas_errors_e0007():
    expect_compile_err("""
a = 10
r = hutang a
lunas r
tampil r
""", "E0007", "use_after_lunas_e0007")
    expect_compile_err("""
a = 10
lunas a
""", "E0007", "lunas_non_borrow_e0007")
    expect_compile_err("""
tugas bocor()
    x = 7
    r = hutang x
    kembali r
selesai
""", "E0007", "return_borrow_e0007")

def test_hutang_parity_py_c_wasm():
    code = """
nilai = 10
r1 = hutang nilai
r2 = hutang nilai
tampil r1 + r2
lunas r1
lunas r2

w = hutang ubah nilai
w += 5
lunas w
tampil nilai

data = [10, 20, 30]
wd = hutang ubah data
wd[1] = 99
tambah 40 ke wd
tampil panjang(wd)
lunas wd
tampil data[1]
tampil data[3]
"""
    with tempfile.TemporaryDirectory() as td:
        nt = os.path.join(td, "hutang_ok.nt")
        out = os.path.join(td, "hutang_ok")
        with open(nt, "w", encoding="utf-8") as f:
            f.write(code)
        py_r = run([sys.executable, NIAT_PY, nt])
        assert py_r.returncode == 0, f"PY gagal:\n{py_r.stdout}\n{py_r.stderr}"
        b_r = run([sys.executable, NIAT_PY, "--build", nt, "-o", out])
        assert b_r.returncode == 0, f"C build gagal:\n{b_r.stdout}\n{b_r.stderr}"
        c_r = run([out])
        expected = "20\n15\n4\n99\n40"
        assert py_r.stdout.strip() == expected, f"PY beda: {py_r.stdout!r}"
        assert c_r.stdout.strip() == expected, f"C beda: {c_r.stdout!r}"

    wasm_code = """
tugas hitung_hutang(x)
    s = x
    w = hutang ubah s
    w += 5.0
    lunas w
    arr = [1.0, 2.0, 3.0]
    wa = hutang ubah arr
    wa[0] = s
    lunas wa
    out = oper arr
    kembali out[0] + out[2]
selesai
"""
    with tempfile.TemporaryDirectory() as td:
        nt = os.path.join(td, "h.nt")
        wasm = os.path.join(td, "h.wasm")
        with open(nt, "w", encoding="utf-8") as f:
            f.write(wasm_code)
        res = run([sys.executable, NIAT_PY, "--wasm", nt, "-o", wasm])
        assert res.returncode == 0, f"WASM build gagal:\n{res.stdout}\n{res.stderr}"
        js = f"""
const fs = require('fs');
(async () => {{
  const {{ instance }} = await WebAssembly.instantiate(fs.readFileSync({wasm!r}));
  const v = instance.exports.hitung_hutang(10.0);
  if (Math.abs(v - 18.0) > 1e-9) process.exit(2);
  console.log("WASM_HUTANG_OK", v);
}})().catch(e => {{ console.error(e); process.exit(1); }});
"""
        r = run(["node", "-e", js])
        assert r.returncode == 0 and "WASM_HUTANG_OK 18" in r.stdout, f"Node gagal:\n{r.stdout}\n{r.stderr}"
    print("PASS hutang_parity_py_c_wasm")



def test_t1_1_raii_and_move_overwrite_c():
    code = """
tugas ambil_nama(k)
    d = {"a": "kopi", "b": "teh"}
    arr = [10, 20, 30]
    jika k == 1
        kembali d["a"]
    selesai
    kembali d["b"]
selesai

tugas hitung_lokal(n)
    buf = [1.0, 2.0, 3.0]
    tambah n ke buf
    kembali jumlah dari buf
selesai

a = [1, 2, 3]
b = [9, 8]
b = oper a
tampil b[0]
tampil panjang(b)

d1 = {"x": "satu"}
d2 = {"x": "dua"}
d2 = oper d1
tampil d2["x"]

tampil ambil_nama(1)
tampil ambil_nama(2)
tampil hitung_lokal(4)

bagian = pisah("x,y", ",")
i = 0
selama i < 5
    bagian = pisah("p,q,r", ",")
    i += 1
selesai
tampil bagian[1]
"""
    with tempfile.TemporaryDirectory() as td:
        nt = os.path.join(td, "raii.nt")
        bin_path = os.path.join(td, "raii_bin")
        with open(nt, "w", encoding="utf-8") as f:
            f.write(code)
        r_py = run([sys.executable, NIAT_PY, nt])
        assert r_py.returncode == 0, r_py.stderr
        r_build = run([sys.executable, NIAT_PY, "--build", nt, "-o", bin_path, "--keep-c"])
        assert r_build.returncode == 0, r_build.stderr
        c_path = bin_path + ".c"
        c_code = Path(c_path).read_text(encoding="utf-8")
        assert "niat_dict_free(&d)" in c_code, "RAII auto-free dict lokal harus di-emit"
        assert "niat_dict_free(&d2)" in c_code, "oper dict harus free tujuan lama"
        assert "free(buf)" in c_code, "RAII auto-free list lokal harus di-emit"
        r_c = run([bin_path])
        assert r_c.returncode == 0, r_c.stderr
        assert r_py.stdout == r_c.stdout, f"Mismatch PY vs C:\nPY={r_py.stdout!r}\nC={r_c.stdout!r}"
    print("PASS t1_1_raii_and_move_overwrite_c")


def test_t1_1_wasm_raii_no_leak():
    code = """
tugas kerja(n)
    arr = [1.0, 2.0, 3.0, 4.0]
    tambah n ke arr
    kembali arr[4]
selesai

tugas tes_loop(kali)
    total = 0.0
    i = 0
    selama i < kali
        total += kerja(i)
        i += 1
    selesai
    kembali total
selesai
"""
    with tempfile.TemporaryDirectory() as td:
        nt = os.path.join(td, "wasm_raii.nt")
        wasm_path = os.path.join(td, "wasm_raii.wasm")
        with open(nt, "w", encoding="utf-8") as f:
            f.write(code)
        r_build = run([sys.executable, NIAT_PY, "--wasm", nt, "-o", wasm_path])
        assert r_build.returncode == 0, r_build.stderr
        js = (
            "const fs=require('fs');"
            f"const buf=fs.readFileSync({wasm_path!r});"
            "WebAssembly.instantiate(buf,{}).then(({instance})=>{"
            "const e=instance.exports;"
            "const r1=e.tes_loop(200);"
            "const m1=e.memory.buffer.byteLength;"
            "const r2=e.tes_loop(2000);"
            "const m2=e.memory.buffer.byteLength;"
            "console.log(JSON.stringify({r1,r2,m1,m2}));"
            "});"
        )
        r_node = run(["node", "-e", js])
        assert r_node.returncode == 0, r_node.stderr
        import json
        res = json.loads(r_node.stdout.strip())
        assert res["r1"] == 19900.0, res
        assert res["r2"] == 1999000.0, res
        assert res["m1"] == res["m2"], f"WASM memory bocor: m1={res['m1']} -> m2={res['m2']}"
    print("PASS t1_1_wasm_raii_no_leak")




def test_t1_2_deep_copy_alias_safety_c_py():
    code = """
data = [10, 20, 30]
salinan = data
salinan[0] = 99
tambah 40 ke salinan

baru = oper data
tambah 50 ke baru
tambah 60 ke baru

tampil salinan[0]
tampil panjang(salinan)
tampil baru[0]
tampil panjang(baru)

d1 = {"k": "lama", 1: 10}
d2 = d1
d2["k"] = "baru"
d2[1] = 20
d3 = oper d1

tampil d2["k"]
tampil d2[1]
tampil d3["k"]
tampil d3[1]
"""
    with tempfile.TemporaryDirectory() as td:
        nt = os.path.join(td, "deepcopy.nt")
        bin_path = os.path.join(td, "deepcopy_bin")
        with open(nt, "w", encoding="utf-8") as f:
            f.write(code)
        r_py = run([sys.executable, NIAT_PY, nt])
        assert r_py.returncode == 0, r_py.stderr
        r_build = run([sys.executable, NIAT_PY, "--build", nt, "-o", bin_path, "--keep-c"])
        assert r_build.returncode == 0, r_build.stderr
        c_code = Path(bin_path + ".c").read_text(encoding="utf-8")
        assert "niat_dict_clone(&d1)" in c_code, "dict assign biasa harus memanggil niat_dict_clone"
        assert "niat_dict_free(&d2)" in c_code, "salinan dict harus ikut RAII auto-free"
        assert "free(salinan)" in c_code, "salinan list harus ikut RAII auto-free"
        r_c = run([bin_path])
        assert r_c.returncode == 0, r_c.stderr
        # Normalisasi 20 vs 20.0 pada NiatDict numerik
        py_lines = [x.removesuffix(".0") if x.endswith(".0") else x for x in r_py.stdout.splitlines()]
        c_lines = [x.removesuffix(".0") if x.endswith(".0") else x for x in r_c.stdout.splitlines()]
        assert py_lines == c_lines, f"Mismatch PY vs C:\nPY={r_py.stdout!r}\nC={r_c.stdout!r}"
    print("PASS t1_2_deep_copy_alias_safety_c_py")


def test_t1_2_wasm_deep_copy_no_leak():
    code = """
tugas salin_hitung(n)
    a = [1.0, 2.0, 3.0]
    b = a
    b[0] = 9.0
    tambah n ke b
    kembali a[0] + b[0] + b[3]
selesai

tugas loop_salin(kali)
    total = 0.0
    i = 0
    selama i < kali
        total += salin_hitung(i)
        i += 1
    selesai
    kembali total
selesai
"""
    with tempfile.TemporaryDirectory() as td:
        nt = os.path.join(td, "wasm_dc.nt")
        wasm_path = os.path.join(td, "wasm_dc.wasm")
        with open(nt, "w", encoding="utf-8") as f:
            f.write(code)
        r_build = run([sys.executable, NIAT_PY, "--wasm", nt, "-o", wasm_path])
        assert r_build.returncode == 0, r_build.stderr
        js = (
            "const fs=require('fs');"
            f"const buf=fs.readFileSync({wasm_path!r});"
            "WebAssembly.instantiate(buf,{}).then(({instance})=>{"
            "const e=instance.exports;"
            "const r1=e.loop_salin(100);"
            "const m1=e.memory.buffer.byteLength;"
            "const r2=e.loop_salin(1000);"
            "const m2=e.memory.buffer.byteLength;"
            "console.log(JSON.stringify({r1,r2,m1,m2}));"
            "});"
        )
        r_node = run(["node", "-e", js])
        assert r_node.returncode == 0, r_node.stderr
        import json
        res = json.loads(r_node.stdout.strip())
        # per iterasi: 1.0 + 9.0 + i = 10 + i
        assert res["r1"] == 1000.0 + 4950.0, res
        assert res["r2"] == 10000.0 + 499500.0, res
        assert res["m1"] == res["m2"], f"WASM deep copy bocor: m1={res['m1']} -> m2={res['m2']}"
    print("PASS t1_2_wasm_deep_copy_no_leak")




def test_t1_3_bilingual_en_errors():
    expect_compile_err("""
a = [1, 2, 3]
b = move a
print a[0]
""", "E0005", "en_use_after_move_e0005")

    expect_compile_err("""
a = [1, 2, 3]
r = borrow a
r[0] = 9
""", "E0006", "en_borrow_read_write_e0006")

    expect_compile_err("""
x = 10
r = borrow x
release r
print r
""", "E0007", "en_use_after_release_e0007")


def test_t1_3_bilingual_en_parity_py_c_wasm():
    code = """
val = 10
r1 = borrow val
r2 = borrow val
print r1 + r2
release r1
release r2

w = borrow mut val
w += 5
release w
print val

data = [10, 20, 30]
wd = borrow mut data
wd[1] = 99
append 40 ke wd
print panjang(wd)
release wd
print data[1]
print data[3]

moved = move data
print moved[0]
"""
    with tempfile.TemporaryDirectory() as td:
        nt = os.path.join(td, "en_hutang.nt")
        bin_path = os.path.join(td, "en_hutang_bin")
        with open(nt, "w", encoding="utf-8") as f:
            f.write(code)
        r_py = run([sys.executable, NIAT_PY, nt])
        assert r_py.returncode == 0, r_py.stderr
        r_build = run([sys.executable, NIAT_PY, "--build", nt, "-o", bin_path])
        assert r_build.returncode == 0, r_build.stderr
        r_c = run([bin_path])
        assert r_c.returncode == 0, r_c.stderr
        assert r_py.stdout == r_c.stdout == "20\n15\n4\n99\n40\n10\n", (
            f"PY={r_py.stdout!r}, C={r_c.stdout!r}"
        )

    wasm_code = """
func en_ownership(x)
    arr = [1.0, 2.0, 3.0]
    wm = borrow mut arr
    wm[0] = x
    release wm
    arr2 = move arr
    r = borrow arr2
    out = r[0] + r[2]
    release r
    return out
end
"""
    with tempfile.TemporaryDirectory() as td:
        nt = os.path.join(td, "en_wasm.nt")
        wasm_path = os.path.join(td, "en_wasm.wasm")
        with open(nt, "w", encoding="utf-8") as f:
            f.write(wasm_code)
        r_build = run([sys.executable, NIAT_PY, "--wasm", nt, "-o", wasm_path])
        assert r_build.returncode == 0, r_build.stderr
        js = (
            "const fs=require('fs');"
            f"const buf=fs.readFileSync({wasm_path!r});"
            "WebAssembly.instantiate(buf,{}).then(({instance})=>{"
            "console.log(instance.exports.en_ownership(7.0));"
            "});"
        )
        r_node = run(["node", "-e", js])
        assert r_node.returncode == 0, r_node.stderr
        assert float(r_node.stdout.strip()) == 10.0, r_node.stdout
    print("PASS t1_3_bilingual_en_parity_py_c_wasm")


if __name__ == "__main__":
    test_use_after_move_e0005()
    test_move_in_loop_e0005()
    test_move_then_reassign_ok()
    test_borrow_read_mutation_blocked_e0006()
    test_borrow_mut_exclusive_e0006()
    test_lunas_errors_e0007()
    test_hutang_parity_py_c_wasm()
    print("ALL HUTANG TESTS PASSED (7/7)")
    test_t1_1_raii_and_move_overwrite_c()
    test_t1_1_wasm_raii_no_leak()
    test_t1_2_deep_copy_alias_safety_c_py()
    test_t1_2_wasm_deep_copy_no_leak()
    test_t1_3_bilingual_en_errors()
    test_t1_3_bilingual_en_parity_py_c_wasm()
