import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NIAT = str(ROOT / "niat.py")


class TestWasmCliFixes(unittest.TestCase):
    def test_wasm_flag_after_file_fails_loudly(self):
        res = subprocess.run(
            [sys.executable, NIAT, "examples/birds/birds.nt", "--wasm"],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("--wasm", res.stdout + res.stderr)

    def test_wasm_unknown_flag_fails_loudly(self):
        res = subprocess.run(
            [sys.executable, NIAT, "--wasm", "--flag-ngawur", "examples/birds/birds.nt"],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("Flag tidak dikenal", res.stdout + res.stderr)

    def test_wasm_local_from_buffer_and_hex_literal(self):
        code = (
            "tugas uji_wasm(st)\n"
            "    w = st[0]\n"
            "    h = st[1]\n"
            "    warna = 0x07192f\n"
            "    kembali w + h + warna\n"
            "selesai\n"
        )
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "uji.nt"
            out = Path(td) / "uji.wasm"
            src.write_text(code, encoding="utf-8")
            res = subprocess.run(
                [sys.executable, NIAT, "--wasm", str(src), "-o", str(out)],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, msg=res.stdout + res.stderr)
            self.assertTrue(out.exists() and out.stat().st_size > 0)


if __name__ == "__main__":
    unittest.main()
