#!/usr/bin/env python3
"""Automated C_RUNTIME (NiatDict) and --legacy / interpreter regression tests."""
import ast
import os
import pathlib
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NIAT = os.path.join(ROOT, "niat.py")


def _extract_c_runtime() -> str:
    src = pathlib.Path(NIAT).read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "C_RUNTIME" for t in node.targets
        ):
            return ast.literal_eval(node.value)
    raise RuntimeError("C_RUNTIME tidak ditemukan di niat.py")


def test_niat_dict_whitebox(tmp: str) -> None:
    c_rt = _extract_c_runtime()
    c_file = os.path.join(tmp, "test_dict_wb.c")
    bin_file = os.path.join(tmp, "test_dict_wb")
    harness = (
        "#include <stdio.h>\n#include <assert.h>\n"
        + c_rt
        + r'''
int main(void) {
    /* 1. Split-storage sync & exact len/hash_len/arr_len */
    NiatDict d = niat_dict_new();
    niat_dict_set_int_num(&d, 5, 10.0);
    assert(d.len == 1 && d.arr_len == 1 && d.hash_len == 0);
    assert(strcmp(niat_dict_get_int_str(&d, 5), "10.0") == 0);
    assert(strcmp(niat_dict_get_str(&d, "5"), "10.0") == 0);

    niat_dict_set_str(&d, "5", "lima");
    assert(d.len == 1 && d.arr_len == 0 && d.hash_len == 1);
    assert(strcmp(niat_dict_get_int_str(&d, 5), "lima") == 0);
    assert(strcmp(niat_dict_get_str(&d, "5"), "lima") == 0);

    /* Non-canonical "05" terpisah dari 5 */
    niat_dict_set_str(&d, "05", "nol-lima");
    assert(d.len == 2 && d.hash_len == 2);
    assert(strcmp(niat_dict_get_str(&d, "05"), "nol-lima") == 0);

    /* Kembali ke int_num menghapus "5" dari hash */
    niat_dict_set_int_num(&d, 5, 25.0);
    assert(d.len == 2 && d.arr_len == 1 && d.hash_len == 1);
    assert(strcmp(niat_dict_get_int_str(&d, 5), "25.0") == 0);
    assert(strcmp(niat_dict_get_str(&d, "5"), "25.0") == 0);
    assert(strcmp(niat_dict_get_str(&d, "05"), "nol-lima") == 0);

    /* Update lewat set_num("5", ...) memperbarui arr_num */
    niat_dict_set_num(&d, "5", 99.0);
    assert(d.len == 2 && d.arr_len == 1 && d.hash_len == 1);
    assert(strcmp(niat_dict_get_int_str(&d, 5), "99.0") == 0);

    /* 2. Empty string value pada has_int & has_str + double-free safe */
    niat_dict_set_str(&d, "7", "");
    assert(niat_dict_has_int(&d, 7) == 1);
    assert(niat_dict_has_str(&d, "7") == 1);
    assert(niat_dict_has_int(&d, 8) == 0);
    assert(strcmp(niat_dict_get_int_str(&d, 7), "") == 0);
    niat_dict_free(&d);
    assert(d.data == NULL && d.arr_num == NULL && d.arr_used == NULL);
    assert(d.len == 0 && d.hash_len == 0 && d.arr_len == 0 && d.cap == 0 && d.arr_cap == 0);
    niat_dict_free(&d);

    /* 3. hash_len vs arr_len grow guard */
    NiatDict m = niat_dict_new();
    for (long i = 0; i < 1000; i++) niat_dict_set_int_num(&m, i, (double)i);
    assert(m.len == 1000 && m.arr_len == 1000 && m.hash_len == 0 && m.cap == 0);
    for (int r = 0; r < 50; r++) niat_dict_set_str(&m, "kunci_panjang_heap", "nilai");
    assert(m.len == 1001 && m.arr_len == 1000 && m.hash_len == 1 && m.cap == 16);
    niat_dict_free(&m);

    /* 4. Sparse key 1_000_000 tidak mengalokasikan array besar */
    NiatDict sp = niat_dict_new();
    niat_dict_set_int_num(&sp, 1000000L, 42.0);
    assert(sp.arr_cap == 0 && sp.arr_len == 0 && sp.hash_len == 1 && sp.len == 1);
    assert(niat_dict_has_int(&sp, 1000000L) == 1);
    assert(strcmp(niat_dict_get_int_str(&sp, 1000000L), "42.0") == 0);
    niat_dict_set_int_num(&sp, 5000L, 99.0);
    for (long i = 0; i <= 5000; i++) niat_dict_set_int_num(&sp, i, (double)(i * 2));
    assert(sp.arr_len == 5001 && sp.hash_len == 1 && sp.len == 5002);
    assert(strcmp(niat_dict_get_int_str(&sp, 5000L), "10000.0") == 0);
    assert(strcmp(niat_dict_get_int_str(&sp, 1000000L), "42.0") == 0);
    niat_dict_free(&sp);

    /* 5. Backward-shift delete stress */
    NiatDict bd = niat_dict_new();
    for (long i = 0; i < 500; i++) {
        char kbuf[32], vbuf[32];
        snprintf(kbuf, sizeof(kbuf), "%ld", i);
        snprintf(vbuf, sizeof(vbuf), "s%ld", i);
        niat_dict_set_str(&bd, kbuf, vbuf);
    }
    for (long i = 0; i < 500; i += 2) niat_dict_set_int_num(&bd, i, (double)(i + 1000));
    assert(bd.len == 500 && bd.arr_len == 250 && bd.hash_len == 250);
    for (long i = 0; i < 500; i++) {
        char kbuf[32], exp[32];
        snprintf(kbuf, sizeof(kbuf), "%ld", i);
        if (i % 2 == 0) snprintf(exp, sizeof(exp), "%ld.0", i + 1000);
        else snprintf(exp, sizeof(exp), "s%ld", i);
        assert(niat_dict_has_int(&bd, i) == 1);
        assert(strcmp(niat_dict_get_int_str(&bd, i), exp) == 0);
        assert(strcmp(niat_dict_get_str(&bd, kbuf), exp) == 0);
    }
    niat_dict_free(&bd);
    return 0;
}
'''
    )
    pathlib.Path(c_file).write_text(harness, encoding="utf-8")
    subprocess.run(
        ["gcc", "-O2", "-Wall", "-Wextra", "-Wno-unused-function", c_file, "-lm", "-o", bin_file],
        check=True,
    )
    subprocess.run([bin_file], check=True)
    print("PASS dict_whitebox    | 5/5 invariants (sync, has_int, grow, sparse, free)")


def test_niat_dict_e2e_sync(tmp: str) -> None:
    nt = os.path.join(tmp, "dict_sync.nt")
    out_bin = os.path.join(tmp, "dict_sync")
    pathlib.Path(nt).write_text(
        'd = {}\n'
        'd[5] = 10\n'
        'tampil "A:" + d[5] + "|" + d["5"]\n'
        'd["5"] = "lima"\n'
        'tampil "B:" + d[5] + "|" + d["5"]\n'
        'd[5] = 25\n'
        'tampil "C:" + d[5] + "|" + d["5"]\n'
        'd["5"] = 99\n'
        'tampil "D:" + d[5] + "|" + d["5"]\n'
        'd["7"] = ""\n'
        'tampil "E:" + d[7] + "|" + d["7"]\n'
        'd[1000000] = 42\n'
        'tampil "S:" + d[1000000] + "|" + d["1000000"]\n',
        encoding="utf-8",
    )
    subprocess.run(
        [sys.executable, NIAT, "--build", nt, "-o", out_bin],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    res = subprocess.run([out_bin], check=True, capture_output=True, text=True)
    got = res.stdout.strip().splitlines()
    exp = ["A:10.0|10.0", "B:lima|lima", "C:25.0|25.0", "D:99.0|99.0", "E:|", "S:42.0|42.0"]
    if got != exp:
        raise AssertionError(f"dict_e2e_sync mismatch: got={got} exp={exp}")
    print("PASS dict_e2e_sync    | 6/6 native AST lines match")


def test_legacy_nested_and_no_silent_drop(tmp: str) -> None:
    nt = os.path.join(tmp, "leg_nested.nt")
    pathlib.Path(nt).write_text(
        'tugas f(x)\n    tampil x\n    kembali x + 1\nselesai\n'
        'tugas tambah2(a, b)\n    kembali a + b\nselesai\n'
        'f(1)\nf(f(1))\ny = f(f(1))\ntampil y\n'
        'z = 10 + f(f(2))\ntampil z\n'
        'a1 = f(1)\na2 = f(2)\nw = tambah2(a1, a2)\ntampil w\ntampil "DONE"\n',
        encoding="utf-8",
    )
    subprocess.run(
        [sys.executable, NIAT, "--build", nt, "--legacy"],
        cwd=tmp,
        check=True,
        stdout=subprocess.DEVNULL,
    )
    res = subprocess.run([os.path.join(tmp, "leg_nested")], check=True, capture_output=True, text=True)
    got = res.stdout.strip().splitlines()
    exp = ["1", "1", "2", "1", "2", "3", "2", "3", "14", "1", "2", "5", "DONE"]
    if got != exp:
        raise AssertionError(f"legacy nested mismatch: got={got} exp={exp}")

    bad = os.path.join(tmp, "bad_syntax.nt")
    pathlib.Path(bad).write_text('baris_sampah_tidak_valid\ntampil "NO"\n', encoding="utf-8")
    r_py = subprocess.run([sys.executable, NIAT, bad], capture_output=True, text=True)
    if r_py.returncode == 0:
        raise AssertionError("Interpreter silently accepted invalid line")
    r_leg = subprocess.run(
        [sys.executable, NIAT, "--build", bad, "--legacy"],
        cwd=tmp,
        capture_output=True,
        text=True,
    )
    if r_leg.returncode == 0:
        raise AssertionError("--legacy silently dropped invalid line")
    print("PASS legacy_and_drop  | nested=13/13 | py_reject=ok | legacy_reject=ok")


def test_string_concat_no_overwrite(tmp: str) -> None:
    nt = os.path.join(tmp, "str_ring_reg.nt")
    pathlib.Path(nt).write_text(
        'a = "awal_"\nb = "0"\ns0 = a + b\n'
        'c = "kedua_"\nd = "1"\ns1 = c + d\n'
        'p = "timpa_"\nq = "x"\n'
        'i = 0\n'
        'selama i < 100\n'
        '    tmp_s = p + q\n'
        '    i = i + 1\n'
        'selesai\n'
        'tampil s0\ntampil s1\n',
        encoding="utf-8",
    )
    subprocess.run(
        [sys.executable, NIAT, "--build", nt],
        cwd=tmp,
        check=True,
        stdout=subprocess.DEVNULL,
    )
    res = subprocess.run([os.path.join(tmp, "str_ring_reg")], check=True, capture_output=True, text=True)
    got = res.stdout.strip().splitlines()
    exp = ["awal_0", "kedua_1"]
    if got != exp:
        raise AssertionError(f"string concat overwrite regression: got={got} exp={exp}")
    print("PASS str_concat_safe | 100x loop | no_ring_overwrite=ok")


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        test_niat_dict_whitebox(tmp)
        test_niat_dict_e2e_sync(tmp)
        test_legacy_nested_and_no_silent_drop(tmp)
        test_string_concat_no_overwrite(tmp)
    print("ALL RUNTIME TESTS PASSED (4/4)")


if __name__ == "__main__":
    main()
