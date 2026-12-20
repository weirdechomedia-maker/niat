#!/usr/bin/env python3
"""Automated rustc-style diagnostics test suite for Niat."""
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NIAT = os.path.join(ROOT, "niat.py")


def run_build(src_path: str, out_path: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, NIAT, "--build", src_path, "-o", out_path],
        capture_output=True,
        text=True,
    )


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        # 1. ParseError (E0002): unclosed function block
        p1 = os.path.join(tmp, "unclosed.nt")
        with open(p1, "w", encoding="utf-8") as f:
            f.write("tugas hitung(x)\n    kembali x + 1\n")
        r1 = run_build(p1, os.path.join(tmp, "unclosed"))
        assert r1.returncode != 0, "Expected non-zero exit for E0002"
        assert "error[E0002]:" in r1.stderr, r1.stderr
        assert "unclosed.nt:1:1" in r1.stderr, r1.stderr
        assert "= help:" in r1.stderr, r1.stderr
        print("PASS diag_parse_unclosed | E0002 | caret & help ok")

        # 2. LexError (E0001): unclosed string literal
        p2 = os.path.join(tmp, "badstr.nt")
        with open(p2, "w", encoding="utf-8") as f:
            f.write('nama = "Niat belum ditutup\n')
        r2 = run_build(p2, os.path.join(tmp, "badstr"))
        assert r2.returncode != 0, "Expected non-zero exit for E0001"
        assert "error[E0001]:" in r2.stderr, r2.stderr
        assert "badstr.nt:1:8" in r2.stderr, r2.stderr
        assert "= help:" in r2.stderr, r2.stderr
        print("PASS diag_lex_unclosed_str | E0001 | caret & help ok")

    print("ALL DIAGNOSTIC TESTS PASSED (2/2)")


if __name__ == "__main__":
    main()
