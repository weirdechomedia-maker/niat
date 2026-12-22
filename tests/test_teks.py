import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROGRAM = """tugas posisi(teks, kata)
    kembali cari(teks, kata)
selesai

s = "kopi susu"
tampil cari(s, "susu")
tampil cari(s, "teh")
tampil posisi("é-abc", "abc")
h = "1500"
total = angka(h) * 2
tampil total
tampil angka(" -2.5 ")
coba
    x = angka("12abc")
    tampil "salah"
tangkap
    tampil "bukan angka"
selesai
"""
HARAP = "5\n-1\n2\n3000.0\n-2.5\nbukan angka\n"


def jalan(cmd, cwd):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                          env=dict(os.environ, PYTHONPATH=ROOT))


def test_cari_dan_angka(tmp_path):
    f = tmp_path / "t.nt"
    f.write_text(PROGRAM, encoding="utf-8")
    niat = os.path.join(ROOT, "niat.py")
    r = jalan([sys.executable, niat, str(f)], tmp_path)
    assert r.stdout == HARAP, r.stdout + r.stderr
    r = jalan([sys.executable, niat, "--build", str(f), "-o", str(tmp_path / "t")], tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    r = jalan([str(tmp_path / "t")], tmp_path)
    assert r.stdout == HARAP, r.stdout + r.stderr
    r = jalan([sys.executable, niat, "--wasm", str(f)], tmp_path)
    assert r.returncode != 0 and "E0011" in r.stdout + r.stderr, r.stdout + r.stderr
