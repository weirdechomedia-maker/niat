import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NIAT = str(ROOT / "niat.py")
NODE = shutil.which("node")


class TestPhase7WasmRuntimeAndShadowing(unittest.TestCase):
    @unittest.skipUnless(NODE, "Node.js tidak tersedia untuk menjalankan tes runtime WASM")
    def test_wasm_runtime_math_and_graphics_values(self):
        code = (
            "tugas t_floor(x)\n"
            "    kembali floor(x)\n"
            "selesai\n"
            "\n"
            "tugas t_ceil(x)\n"
            "    kembali ceil(x)\n"
            "selesai\n"
            "\n"
            "tugas t_pow(x, y)\n"
            "    kembali pow(x, y)\n"
            "selesai\n"
            "\n"
            "tugas t_clamp(v, lo, hi)\n"
            "    kembali clamp(v, lo, hi)\n"
            "selesai\n"
            "\n"
            "tugas t_lerp(a, b, t)\n"
            "    kembali lerp(a, b, t)\n"
            "selesai\n"
            "\n"
            "tugas t_smooth(e0, e1, x)\n"
            "    kembali smoothstep(e0, e1, x)\n"
            "selesai\n"
        )
        js_runner = r"""
const fs = require("fs");
const bytes = fs.readFileSync(process.argv[1]);
WebAssembly.instantiate(bytes, {}).then(({ instance }) => {
  const ex = instance.exports;
  const out = {
    floor_pos: ex.t_floor(3.7),
    floor_neg: ex.t_floor(-3.2),
    ceil_pos: ex.t_ceil(3.2),
    ceil_neg: ex.t_ceil(-3.7),
    pow_int: ex.t_pow(2.0, 10.0),
    pow_zero: ex.t_pow(2.0, 0.0),
    pow_neg_exp: ex.t_pow(2.0, -2.0),
    pow_sqrt: ex.t_pow(9.0, 0.5),
    pow_cbrt: ex.t_pow(8.0, 1.0 / 3.0),
    pow_neg_odd: ex.t_pow(-2.0, 3.0),
    pow_neg_even: ex.t_pow(-2.0, 2.0),
    pow_neg_frac_nan: Number.isNaN(ex.t_pow(-2.0, 0.5)),
    clamp_hi: ex.t_clamp(15.0, 0.0, 10.0),
    clamp_lo: ex.t_clamp(-3.0, 0.0, 10.0),
    lerp_q: ex.t_lerp(10.0, 20.0, 0.25),
    smooth_mid: ex.t_smooth(0.0, 10.0, 5.0),
  };
  console.log(JSON.stringify(out));
}).catch((err) => {
  console.error(err);
  process.exit(1);
});
"""
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "rt_math.nt"
            wasm = Path(td) / "rt_math.wasm"
            src.write_text(code, encoding="utf-8")

            b = subprocess.run(
                [sys.executable, NIAT, "--wasm", str(src), "-o", str(wasm)],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )
            self.assertEqual(b.returncode, 0, msg=b.stdout + b.stderr)

            r = subprocess.run(
                [NODE, "-e", js_runner, str(wasm)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(r.returncode, 0, msg=r.stdout + r.stderr)
            res = json.loads(r.stdout.strip())

            self.assertEqual(res["floor_pos"], 3.0)
            self.assertEqual(res["floor_neg"], -4.0)
            self.assertEqual(res["ceil_pos"], 4.0)
            self.assertEqual(res["ceil_neg"], -3.0)
            self.assertAlmostEqual(res["pow_int"], 1024.0, places=9)
            self.assertAlmostEqual(res["pow_zero"], 1.0, places=9)
            self.assertAlmostEqual(res["pow_neg_exp"], 0.25, places=9)
            self.assertAlmostEqual(res["pow_sqrt"], 3.0, places=9)
            self.assertAlmostEqual(res["pow_cbrt"], 2.0, places=9)
            self.assertAlmostEqual(res["pow_neg_odd"], -8.0, places=9)
            self.assertAlmostEqual(res["pow_neg_even"], 4.0, places=9)
            self.assertTrue(res["pow_neg_frac_nan"])
            self.assertEqual(res["clamp_hi"], 10.0)
            self.assertEqual(res["clamp_lo"], 0.0)
            self.assertAlmostEqual(res["lerp_q"], 12.5, places=9)
            self.assertAlmostEqual(res["smooth_mid"], 0.5, places=9)

    def test_builtin_shadowing_rejected_with_e0009(self):
        cases = [
            ("shadow_clamp", "tugas clamp(x)\n    kembali x + 10\nselesai\nhasil = clamp(5)\n"),
            ("shadow_pow", "tugas pow(x)\n    kembali x * x\nselesai\nhasil = pow(4)\n"),
            ("shadow_sin", "tugas sin(a, b)\n    kembali a + b\nselesai\nhasil = sin(2, 3)\n"),
        ]
        for name, code in cases:
            for mode in ("--build", "--wasm"):
                with tempfile.TemporaryDirectory() as td:
                    src = Path(td) / f"{name}.nt"
                    out = Path(td) / (f"{name}.wasm" if mode == "--wasm" else name)
                    src.write_text(code, encoding="utf-8")
                    res = subprocess.run(
                        [sys.executable, NIAT, mode, str(src), "-o", str(out)],
                        cwd=ROOT,
                        capture_output=True,
                        text=True,
                    )
                    combined = res.stdout + res.stderr
                    self.assertNotEqual(res.returncode, 0, msg=f"{mode} {name} harusnya ditolak")
                    self.assertIn("E0009", combined, msg=f"{mode} {name}: {combined}")
                    self.assertNotIn("Traceback", combined, msg=f"{mode} {name}: {combined}")


if __name__ == "__main__":
    unittest.main()
