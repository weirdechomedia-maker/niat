"""Regresi Batch 1: kepemilikan string, literal list, argumen --safe, dan 'release'."""
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NIAT = os.path.join(ROOT, "niat.py")


def prog(*baris):
    return "\n".join(baris) + "\n"


def fungsi(kepala, *isi):
    return [kepala] + ["    " + b for b in isi] + ["selesai"]


KASUS = {
    # 1: tulis elemen list_str
    "tulis_elemen": prog('a = ["x", "y"]', 'a[0] = "z"', "a[1] = a[0]", "a[0] = a[0]", "tampil a[0]", "tampil a[1]"),
    "salinan_ditulis": prog('a = ["x", "y"]', "b = a", 'b[0] = "zz"', "tampil a[0]", "tampil b[0]"),
    # 2: string yang keluar dari wadah
    "elemen_lalu_isi_ulang": prog('s = ["halo_panjang_sekali"]', "x = s[0]", 's = ["baru"]', "tampil x"),
    "elemen_lalu_tulis": prog('s = ["halo_panjang_sekali"]', "x = s[0]", 's[0] = "baru"', "tampil x"),
    "elemen_pisah": prog('s = pisah("alpha_panjang,beta", ",")', "x = s[0]", "y = x", 's = pisah("c,d", ",")', "tampil x", "tampil y"),
    "nilai_dict": prog('d = {"k": "nilai_panjang_sekali"}', 'v = d["k"]', 'd["k"] = "lain"', "tampil v", 'd = {"k": "x"}', "tampil v"),
    "loop_isi_ulang": prog('s = ["satu_panjang", "dua_panjang"]', "untuk setiap w di s", '    s = ["a", "b"]', "    tampil w", "    berhenti", "selesai"),
    "loop_tulis": prog('s = ["satu_panjang"]', "untuk setiap w di s", '    s[0] = "diganti"', "    tampil w", "selesai"),
    "kembali_elemen": prog(*fungsi("tugas f()", 's = ["abc_panjang"]', "kembali s[0]"), "x = f()", "tampil x"),
    "kembali_elemen_param": prog(*fungsi("tugas f(s)", "kembali s[0]"), 'p = ["abc_panjang"]', "x = f(p)", 'p[0] = "lain"', "tampil x"),
    "elemen_jadi_argumen": prog(*fungsi("tugas g(a, w)", 'a[0] = "baru"', "tampil w", "kembali 0"), 'p = ["lama_panjang_sekali"]', "x = g(p, p[0])"),
    "hasil_builtin_dari_elemen": prog('s = ["TANPA_SPASI"]', "x = rapikan(s[0])", "y = besar(s[0])", 'z = ganti(s[0], "tidak_ada", "q")', 's[0] = "baru"', "tampil x", "tampil y", "tampil z"),
    # 4: literal yang membaca dirinya sendiri
    "literal_angka_diri": prog("a = [1,2]", "a = [a[0]+a[1]]", "tampil a[0]"),
    "literal_str_diri": prog('s = ["abc_panjang"]', 's = [s[0], "x"]', "tampil s[0]", "tampil s[1]"),
    "literal_silang": prog("a = [1,2]", "b = [a[1], 5]", "a = [b[0], a[0]]", "tampil a[0]", "tampil a[1]"),
    "literal_diri_di_tugas": prog(*fungsi("tugas f()", "a = [3]", "a = [a[0], a[0]]", "kembali a[1]"), "x = f()", "tampil x"),
    "dict_diri": prog('d = {"a": "nilai_panjang_sekali"}', 'd = {"b": d["a"]}', 'tampil d["b"]'),
    # 7: release sebagai nama variabel
    "release_variabel": prog("release = 3", "release += 1", "tampil release"),
    "release_pinjaman": prog("x = [1]", "r = borrow x", "release r", "tampil x[0]"),
}

SAFE = {
    "hutang_arg": prog(*fungsi("tugas f(a)", "kembali a[0]"), "p = [4,5]", "tampil f(hutang p)"),
    "borrow_arg": prog(*fungsi("tugas f(a)", "kembali a[1]"), "p = [4,5]", "tampil f(borrow p)"),
    "oper_arg": prog(*fungsi("tugas f(a)", "kembali a[0]"), "p = [4,5]", "tampil f(oper p)"),
}


def jalan(cmd, cwd, **env):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=120,
                          env=dict(os.environ, PYTHONPATH=ROOT, **env))


def periksa(tmp_path, kode, safe, harap=None):
    f = tmp_path / "p.nt"
    f.write_text(kode, encoding="utf-8")
    py = jalan([sys.executable, NIAT, str(f)], tmp_path)
    assert py.returncode == 0, py.stdout + py.stderr
    harap = py.stdout if harap is None else harap
    extra = ["--safe"] if safe else []
    r = jalan([sys.executable, NIAT, "--build", str(f), "-o", str(tmp_path / "p"), "--keep-c", *extra], tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    c = jalan([str(tmp_path / "p")], tmp_path)
    assert c.returncode == 0 and c.stdout == harap, (harap, c.stdout, c.stderr)

    g = jalan(["gcc", "-g", "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
               str(next(tmp_path.glob("*.c"))), "-o", str(tmp_path / "asan"), "-lm"], tmp_path)
    if g.returncode != 0:
        pytest.skip("ASan tidak tersedia")
    # Deteksi leak dimatikan: kebocoran yang diketahui dikerjakan terpisah.
    a = jalan([str(tmp_path / "asan")], tmp_path, ASAN_OPTIONS="detect_leaks=0")
    if "virtual address" in a.stderr or "ReserveShadowMemoryRange" in a.stderr:
        pytest.skip("ASan tidak bisa jalan di lingkungan ini (mis. proot)")
    assert a.returncode == 0 and a.stdout == harap, a.stderr[:3000]


@pytest.mark.parametrize("nama", sorted(KASUS))
def test_kasus(tmp_path, nama):
    periksa(tmp_path, KASUS[nama], safe=False)


def test_tambah_elemen(tmp_path):
    # interpreter belum mendukung '+=' pada elemen, jadi hasil native dicek langsung
    periksa(tmp_path, prog('a = ["p"]', 'a[0] += "q"', "tampil a[0]"), safe=False, harap="pq\n")


@pytest.mark.parametrize("nama", sorted(SAFE))
def test_safe_argumen(tmp_path, nama):
    periksa(tmp_path, SAFE[nama], safe=True)


@pytest.mark.parametrize("flag", ["--build", "--wasm"])
def test_safe_panjang_tak_diketahui_ditolak(tmp_path, flag):
    f = tmp_path / "p.nt"
    f.write_text(prog(*fungsi("tugas f(a)", "kembali a[0]"), *fungsi("tugas g()", "kembali f([1, 2])")), encoding="utf-8")
    r = jalan([sys.executable, NIAT, flag, str(f), "--safe"], tmp_path)
    out = r.stdout + r.stderr
    assert r.returncode != 0 and "E0013" in out and "Traceback" not in out, out
