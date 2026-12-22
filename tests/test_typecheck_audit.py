import os, subprocess, sys
import pytest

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


def test_use_after_move_di_tangkap(tmp_path):
    r = build_err(tmp_path, """x = [1]
coba
    y = oper x
    n = angka("oops")
tangkap
    tampil x[0]
selesai
""")
    out = r.stdout + r.stderr
    assert r.returncode != 0 and "E0005" in out, out


@pytest.mark.parametrize("panggil", ["ganti()", "panjang()", "besar()", "rapikan()", "ganti(\"a\", \"b\")"])
def test_aritas_builtin_teks_dan_len(tmp_path, panggil):
    r = build_err(tmp_path, f"tampil {panggil}\n")
    out = r.stdout + r.stderr
    assert r.returncode != 0 and "E0008" in out, out


def test_lunas_di_semua_cabang_lolos(tmp_path):
    r = build_err(tmp_path, """x = [1]
r = hutang x
jika 1
    lunas r
lain
    lunas r
selesai
y = oper x
tampil y[0]
""")
    assert r.returncode == 0, r.stdout + r.stderr


def test_lunas_sebagian_cabang_tetap_e0006(tmp_path):
    r = build_err(tmp_path, """x = [1]
r = hutang x
jika 1
    lunas r
selesai
y = oper x
tampil y[0]
""")
    out = r.stdout + r.stderr
    assert r.returncode != 0 and "E0006" in out, out
