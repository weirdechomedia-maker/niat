import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NIAT = str(ROOT / "niat.py")


class TestPhase4WasmTooling(unittest.TestCase):
    def test_wasm_prints_exports_and_generates_html_host(self):
        code = (
            "IDX_W = 0\n"
            "tugas demo_init(st)\n"
            "    st[IDX_W] = 640.0\n"
            "    kembali 1\n"
            "selesai\n"
            "\n"
            "tugas demo_tick(st)\n"
            "    kembali st[IDX_W]\n"
            "selesai\n"
        )
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "demo.nt"
            out_wasm = Path(td) / "demo.wasm"
            out_html = Path(td) / "demo.html"
            src.write_text(code, encoding="utf-8")

            res = subprocess.run(
                [sys.executable, NIAT, "--wasm", "--html", str(src), "-o", str(out_wasm)],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )
            combined = res.stdout + res.stderr
            self.assertEqual(res.returncode, 0, msg=combined)
            self.assertTrue(out_wasm.exists() and out_wasm.stat().st_size > 0)
            self.assertTrue(out_html.exists() and out_html.stat().st_size > 0)
            self.assertIn("Exports: demo_init(st), demo_tick(st)", combined)
            self.assertIn("Generated HTML host:", combined)

            html_text = out_html.read_text(encoding="utf-8")
            self.assertIn("demo.wasm", html_text)
            self.assertIn("demo_init", html_text)
            self.assertIn("demo_tick", html_text)
            self.assertIn("Float64Array", html_text)
            self.assertIn("WebAssembly", html_text)


if __name__ == "__main__":
    unittest.main()
