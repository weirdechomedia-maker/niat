import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NIAT = str(ROOT / "niat.py")


class TestPhase1And2Tools(unittest.TestCase):
    def test_method_call_gives_clear_diagnostic(self):
        code = "x = [1, 2]\nx.tambah(3)\n"
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "bad.nt"
            out = Path(td) / "bad.wasm"
            src.write_text(code, encoding="utf-8")
            res = subprocess.run(
                [sys.executable, NIAT, "--wasm", str(src), "-o", str(out)],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )
            combined = res.stdout + res.stderr
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("Method call '.tambah(...)'", combined)
            self.assertIn("help:", combined)

    def test_logical_dan_atau_bukan_and_builtins_in_wasm(self):
        code = (
            "tugas uji(st)\n"
            "    acak_seed(42)\n"
            "    r = acak()\n"
            "    v = clamp(r * 100.0, 10.0, 50.0)\n"
            "    jika v >= 10.0 dan v <= 50.0 atau bukan (v < 0.0)\n"
            "        st[0] = v\n"
            "    selesai\n"
            "    kembali st[0]\n"
            "selesai\n"
        )
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "ok.nt"
            out = Path(td) / "ok.wasm"
            src.write_text(code, encoding="utf-8")
            res = subprocess.run(
                [sys.executable, NIAT, "--wasm", str(src), "-o", str(out)],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, msg=res.stdout + res.stderr)
            self.assertTrue(out.exists() and out.stat().st_size > 0)

    def test_acak_and_clamp_runtime_native(self):
        code = (
            "acak_seed(12345)\n"
            "r1 = acak()\n"
            "r2 = acak()\n"
            "acak_seed(12345)\n"
            "r3 = acak()\n"
            "c1 = clamp(-5.0, 0.0, 10.0)\n"
            "c2 = clamp(4.5, 0.0, 10.0)\n"
            "c3 = clamp(99.0, 0.0, 10.0)\n"
            'tampil "{c1} {c2} {c3}"\n'
            "jika r1 >= 0.0 dan r1 < 1.0 dan r1 == r3 dan r1 != r2\n"
            '    tampil "RNG_OK"\n'
            "selesai\n"
        )
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "rng.nt"
            exe = Path(td) / "rng_bin"
            src.write_text(code, encoding="utf-8")
            b = subprocess.run(
                [sys.executable, NIAT, "--build", str(src), "-o", str(exe)],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )
            self.assertEqual(b.returncode, 0, msg=b.stdout + b.stderr)
            run = subprocess.run([str(exe)], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, msg=run.stderr)
            self.assertIn("0 4.5 10", run.stdout)
            self.assertIn("RNG_OK", run.stdout)


if __name__ == "__main__":
    unittest.main()
