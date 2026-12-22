import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NIAT = str(ROOT / "niat.py")


class TestPhase6AuditFixes(unittest.TestCase):
    def test_builtin_arity_errors_no_crash(self):
        cases = [
            ("clamp_kurang", "tugas f(x)\n    kembali clamp(x, 0.0)\nselesai\n"),
            ("sin_kosong", "tugas f()\n    kembali sin()\nselesai\n"),
            ("acak_lebih", "tugas f()\n    kembali acak(1)\nselesai\n"),
            ("pow_kurang", "tugas f(x)\n    kembali pow(x)\nselesai\n"),
        ]
        for name, code in cases:
            with tempfile.TemporaryDirectory() as td:
                src = Path(td) / f"{name}.nt"
                out = Path(td) / f"{name}.wasm"
                src.write_text(code, encoding="utf-8")
                res = subprocess.run(
                    [sys.executable, NIAT, "--wasm", str(src), "-o", str(out)],
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                )
                combined = res.stdout + res.stderr
                self.assertNotEqual(res.returncode, 0, msg=f"{name} harusnya gagal")
                self.assertIn("E0008", combined, msg=f"{name}: {combined}")
                self.assertNotIn("Traceback", combined, msg=f"{name}: {combined}")

    def test_floor_ceil_pow_native_and_wasm(self):
        code = (
            "a = floor(3.7)\n"
            "b = floor(-3.2)\n"
            "c = ceil(3.2)\n"
            "d = ceil(-3.7)\n"
            "p1 = pow(2.0, 10.0)\n"
            "p2 = pow(2.0, 0.0)\n"
            "p3 = pow(2.0, -2.0)\n"
            "p4 = pow(9.0, 0.5)\n"
            "p5 = pow(-2.0, 3.0)\n"
            'tampil "{a} {b} {c} {d} | {p1} {p2} {p3} {p4} {p5}"\n'
        )
        wasm_code = (
            "tugas hitung(x)\n"
            "    kembali floor(x) + ceil(x) + pow(x, 2.0)\n"
            "selesai\n"
        )
        with tempfile.TemporaryDirectory() as td:
            src_n = Path(td) / "math_n.nt"
            exe_n = Path(td) / "math_n"
            src_n.write_text(code, encoding="utf-8")
            bn = subprocess.run(
                [sys.executable, NIAT, "--build", str(src_n), "-o", str(exe_n)],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )
            self.assertEqual(bn.returncode, 0, msg=bn.stdout + bn.stderr)
            rn = subprocess.run([str(exe_n)], capture_output=True, text=True)
            self.assertEqual(rn.returncode, 0, msg=rn.stderr)
            self.assertIn("3.0 -4.0 4.0 -3.0 | 1024.0 1.0 0.25 3.0 -8.0", rn.stdout)

            src_w = Path(td) / "math_w.nt"
            out_w = Path(td) / "math_w.wasm"
            src_w.write_text(wasm_code, encoding="utf-8")
            bw = subprocess.run(
                [sys.executable, NIAT, "--wasm", str(src_w), "-o", str(out_w)],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )
            self.assertEqual(bw.returncode, 0, msg=bw.stdout + bw.stderr)
            self.assertTrue(out_w.exists() and out_w.stat().st_size > 0)

    def test_wasm_default_extension_and_module_cli_safe(self):
        code = "tugas f(x)\n    kembali x + 1\nselesai\n"
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "autoext.nt"
            src.write_text(code, encoding="utf-8")
            res = subprocess.run(
                [sys.executable, "-m", "niat_ast", "--wasm", "--safe", "--html", str(src)],
                cwd=td,
                env={**os.environ, "PYTHONPATH": str(ROOT)},
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, msg=res.stdout + res.stderr)
            self.assertTrue((Path(td) / "autoext.wasm").exists())
            self.assertTrue((Path(td) / "autoext.html").exists())
            html = (Path(td) / "autoext.html").read_text(encoding="utf-8")
            self.assertIn("autoext.wasm", html)


if __name__ == "__main__":
    unittest.main()
