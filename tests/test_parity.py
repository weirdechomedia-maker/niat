import pathlib
import subprocess
import sys
import tempfile

NIAT_PY = __import__("os").path.join(__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__))), "niat.py")


def outputs_equal(a, b):
    if a == b:
        return True
    la, lb = a.splitlines(), b.splitlines()
    if len(la) != len(lb):
        return False
    for xa, xb in zip(la, lb):
        ta, tb = xa.split(), xb.split()
        if len(ta) != len(tb):
            return False
        for wa, wb in zip(ta, tb):
            if wa == wb:
                continue
            try:
                if abs(float(wa) - float(wb)) >= 1e-6:
                    return False
            except ValueError:
                return False
    return True


def main():
    with tempfile.TemporaryDirectory() as td:
        sv_file = f"{td}/sv.txt"
        cases = [
            ("lain_jika", 'x = 2\njika x == 1\n    tampil "satu"\nlain jika x == 2\n    tampil "dua"\nlain\n    tampil "lain"\nselesai\n'),
            ("else_if_en", 'x = 2\nif x == 1\n    print "satu"\nelse if x == 2\n    print "dua"\nelse\n    print "lain"\nend\n'),
            ("for_each_in", 'a = [1, 2, 3]\ns = 0\nfor each v in a\n    s += v\nend\nprint s\n'),
            ("simpan_var", f'isi = "halo dinamis"\nf = "{sv_file}"\nsimpan f isi\ntampil baca(f)\n'),
            ("tugas_ret_str", 'tugas sapa(nama)\n    kembali "Halo " + nama\nselesai\ntampil sapa("Niat")\n'),
            ("selama_str", 's = "a"\nn = 0\nselama s != "aaa"\n    s += "a"\n    n += 1\nselesai\ntampil n\n'),
            ("logika_dan_atau", 'a = 5\nb = 10\njika a > 2 dan b < 20\n    tampil "ok"\nselesai\n'),
            ("empty_str_list", 'd = []\ntambah "halo" ke d\ntambah "dunia" ke d\ntampil len(d)\nuntuk setiap x di d\n    tampil x\nselesai\n'),
            ("str_literal_kw", 'tampil "tes besar(x) dan jumlah_arg"\n'),
            ("fn_str_cmp", 't = rapikan("  hi  ")\njika t == "hi"\n    tampil "cocok"\nselesai\n'),
            ("int_tugas_call", 'tugas jumlahkan(a, b)\n    kembali a + b\nselesai\ntampil jumlahkan(12, 30)\n'),
            ("float_tugas_call", 'tugas kali(a, b)\n    kembali a * b\nselesai\ntampil kali(2.5, 4)\n'),
            ("frac_loop_mod", 'd = 5 / 2\nacc = 0\ni = 0\nselama i < 5\n    i += 1\n    acc = (acc + i + d) % 100\nselesai\ntampil acc\n'),
            ("neg_mod_float", 'tampil (-1.5) % 5\n'),
            ("kuadrat_late_float", 'tugas kuadrat(x)\n    kembali x * x\nselesai\nr = 5 / 2\ntampil kuadrat(r)\n'),
            ("cetak_info_str_call", 'tugas cetak_info(pesan)\n    tampil pesan\nselesai\ncetak_info("halo niat")\n'),
            ("cetak_info_var_str", 'tugas cetak_info(pesan)\n    tampil pesan\nselesai\ns = rapikan("  halo var  ")\ncetak_info(s)\n'),
            ("five_promoted_doubles", 'a = 0\nb = 0\nc = 0\nd = 0\ne = 0\nf = 1 / 2\na = a + f\nb = b + f * 2\nc = c + f * 3\nd = d + f * 4\ne = e + f * 5\ntampil "{a} {b} {c} {d} {e}"\n'),
            ("impor_stdlib_id", 'impor "matematika"\ntampil tambah(10, 5)\ntampil kuadrat(4)\n'),
            ("import_stdlib_en", 'import "matematika"\nprint kali(3, 7)\n'),
            ("nested_call_all", 'tugas f(x)\n    tampil x\n    kembali x + 1\nselesai\ntugas tambah2(a, b)\n    kembali a + b\nselesai\nf(1)\nf(f(1))\ny = f(f(1))\ntampil y\nz = 10 + f(f(2))\ntampil z\na1 = f(1)\na2 = f(2)\nw = tambah2(a1, a2)\ntampil w\n'),
            ("dict_int_str_sparse", 'd = {}\nd[5] = 10\nd[5] = 25\nd[1000000] = 42\nd["nama"] = "niat"\nd["kosong"] = ""\ntampil d[5]\ntampil d[1000000]\ntampil d["nama"]\ntampil "E:" + d["kosong"] + "|"\n'),
        ]
        passed = 0
        for name, code in cases:
            f = pathlib.Path(td) / f"{name}.nt"
            f.write_text(code, encoding="utf-8")
            ri = subprocess.run(["python3", NIAT_PY, str(f)], capture_output=True, text=True, timeout=5)
            i_out = ri.stdout.strip() if ri.returncode == 0 else f"RUN_ERR({ri.returncode})"
            rb = subprocess.run(["python3", NIAT_PY, "--build", str(f)], cwd=td, capture_output=True, text=True, timeout=15)
            if rb.returncode == 0:
                rr = subprocess.run([str(pathlib.Path(td) / name)], capture_output=True, text=True, timeout=5)
                c_out = rr.stdout.strip() if rr.returncode == 0 else f"RUN_ERR({rr.returncode})"
                c_ok = (rr.returncode == 0)
            else:
                raw = (rb.stderr + "\n" + rb.stdout).splitlines()
                err = next((l for l in raw if "error:" in l.lower()), "BUILD_FAIL")
                c_out = f"BUILD_FAIL: {err.strip()[:60]}"
                c_ok = False
            ok = (ri.returncode == 0 and c_ok and outputs_equal(i_out, c_out))
            if ok:
                passed += 1
            print(f"[{'PASS' if ok else 'DIFF/FAIL':9s}] {name:22s} | PY={i_out!r} | C={c_out!r}")
        print(f"Total paritas: {passed}/{len(cases)} PASS")
        if passed != len(cases):
            sys.exit(1)


if __name__ == "__main__":
    main()
