import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NIAT = str(ROOT / "niat.py")


class TestPhase3TopLevelConsts(unittest.TestCase):
    def test_top_level_consts_in_wasm(self):
        code = (
            "IDX_W = 0\n"
            "IDX_BG = 8\n"
            "WARNA_BG = 0x07192f\n"
            "GRAV = -9.8\n"
            "\n"
            "tugas init_scene(st)\n"
            "    st[IDX_W] = 800.0\n"
            "    st[IDX_BG] = WARNA_BG\n"
            "    kembali st[IDX_W] + GRAV\n"
            "selesai\n"
        )
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "consts.nt"
            out = Path(td) / "consts.wasm"
            src.write_text(code, encoding="utf-8")
            res = subprocess.run(
                [sys.executable, NIAT, "--wasm", str(src), "-o", str(out)],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, msg=res.stdout + res.stderr)
            self.assertTrue(out.exists() and out.stat().st_size > 0)

    def test_top_level_consts_native_and_shadowing(self):
        code = (
            "BASE = 100\n"
            "HEX_VAL = 0x10\n"
            "OFFSET = -2.5\n"
            "\n"
            "tugas pakai_const(x)\n"
            "    kembali x + BASE + HEX_VAL + OFFSET\n"
            "selesai\n"
            "\n"
            "tugas shadow_param(BASE)\n"
            "    kembali BASE * 2\n"
            "selesai\n"
            "\n"
            "tugas shadow_local()\n"
            "    BASE = 7\n"
            "    kembali BASE\n"
            "selesai\n"
            "\n"
            "a = pakai_const(10)\n"
            "b = shadow_param(5)\n"
            "c = shadow_local()\n"
            'tampil "{a} {b} {c} {BASE}"\n'
        )
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "consts_native.nt"
            exe = Path(td) / "consts_native_bin"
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
            self.assertIn("123.5 10 7 100", run.stdout)


if __name__ == "__main__":
    unittest.main()
