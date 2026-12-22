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


PROGRAM_PG = """bagian = pisah("apel,jeruk,mangga", ",")
tampil panjang(bagian)
tampil bagian[1]
tampil gabung(bagian, " - ")

kosong = pisah("a,,b", ",")
tampil panjang(kosong)
tampil gabung(kosong, "|")

huruf = pisah("é-a", "")
tampil panjang(huruf)
tampil gabung(huruf, ".")

angka_int = [1, 2, 3]
tampil gabung(angka_int, ", ")

angka_flt = [1.5, 2.0, 3.25]
tampil gabung(angka_flt, ";")

i = 0
selama i < panjang(bagian)
    tampil ">" + bagian[i]
    i += 1
selesai
"""
HARAP_PG = (
    "3\njeruk\napel - jeruk - mangga\n"
    "3\na||b\n"
    "3\né.-.a\n"
    "1, 2, 3\n"
    "1.5;2.0;3.25\n"
    ">apel\n>jeruk\n>mangga\n"
)


def test_pisah_dan_gabung(tmp_path):
    f = tmp_path / "pg.nt"
    f.write_text(PROGRAM_PG, encoding="utf-8")
    niat = os.path.join(ROOT, "niat.py")
    r = jalan([sys.executable, niat, str(f)], tmp_path)
    assert r.stdout == HARAP_PG, r.stdout + r.stderr
    r = jalan([sys.executable, niat, "--build", str(f), "-o", str(tmp_path / "pg")], tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    r = jalan([str(tmp_path / "pg")], tmp_path)
    assert r.stdout == HARAP_PG, r.stdout + r.stderr
    r = jalan([sys.executable, niat, "--wasm", str(f)], tmp_path)
    assert r.returncode != 0 and "E0011" in r.stdout + r.stderr, r.stdout + r.stderr


PROGRAM_AUDIT = """kosong = []
tampil "[" + gabung(kosong, ",") + "]"
tampil "[" + gabung([], ",") + "]"
tampil gabung(pisah("a,b,c", ","), "-")
tampil gabung(pisah("halo", ""), ".")
"""
HARAP_AUDIT = "[]\n[]\na-b-c\nh.a.l.o\n"


def test_gabung_edge_cases(tmp_path):
    f = tmp_path / "audit.nt"
    f.write_text(PROGRAM_AUDIT, encoding="utf-8")
    niat = os.path.join(ROOT, "niat.py")
    r = jalan([sys.executable, niat, str(f)], tmp_path)
    assert r.stdout == HARAP_AUDIT, r.stdout + r.stderr
    r = jalan([sys.executable, niat, "--build", str(f), "-o", str(tmp_path / "audit")], tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    r = jalan([str(tmp_path / "audit")], tmp_path)
    assert r.stdout == HARAP_AUDIT, r.stdout + r.stderr
