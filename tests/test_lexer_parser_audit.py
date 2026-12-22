import os, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def build_err(tmp_path, code: str):
    f = tmp_path / "uji.nt"
    f.write_text(code, encoding="utf-8")
    return subprocess.run(
        [sys.executable, "-m", "niat_ast", "--build", str(f)],
        cwd=tmp_path,
        env=dict(os.environ, PYTHONPATH=ROOT),
        capture_output=True,
        text=True,
    )


def test_digit_unicode_ditolak_rapi(tmp_path):
    r = build_err(tmp_path, "tampil ²\n")
    out = r.stdout + r.stderr
    assert r.returncode != 0 and "E0001" in out and "Traceback" not in out, out


def test_ekspresi_terlalu_dalam_e0002(tmp_path):
    dalam = "(" * 200 + "1" + ")" * 200
    r = build_err(tmp_path, f"tampil {dalam}\n")
    out = r.stdout + r.stderr
    assert r.returncode != 0 and "E0002" in out and "RecursionError" not in out, out


def test_lain_ganda_e0002(tmp_path):
    r = build_err(tmp_path, """jika benar
    tampil 1
lain
    tampil 2
lain
    tampil 3
selesai
""")
    out = r.stdout + r.stderr
    assert r.returncode != 0 and "E0002" in out, out


def test_caret_lunas_menunjuk_token_salah(tmp_path):
    r = build_err(tmp_path, "lunas 123\n")
    out = r.stdout + r.stderr
    assert r.returncode != 0 and "E0002" in out and ":1:7" in out, out


def test_panggil_fungsi_tambah_dan_append_kurung(tmp_path):
    code = """tugas tambah(a, b)
    tampil a + b
selesai

tambah(1, 2)
daftar = [10]
tambah (3 + 4) ke daftar
tampil daftar[1]
"""
    f = tmp_path / "tambah_ok.nt"
    f.write_text(code, encoding="utf-8")
    bin_path = tmp_path / "tambah_ok"
    r = subprocess.run(
        [sys.executable, "-m", "niat_ast", "--build", str(f), "-o", str(bin_path)],
        cwd=tmp_path,
        env=dict(os.environ, PYTHONPATH=ROOT),
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    run = subprocess.run([str(bin_path)], capture_output=True, text=True)
    assert run.stdout == "3\n7\n", run.stdout + run.stderr
