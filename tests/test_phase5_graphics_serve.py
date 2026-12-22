import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NIAT = str(ROOT / "niat.py")


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class TestPhase5GraphicsAndServe(unittest.TestCase):
    def test_lerp_and_smoothstep_native_accuracy(self):
        code = (
            "l0 = lerp(10.0, 20.0, 0.0)\n"
            "l5 = lerp(10.0, 20.0, 0.5)\n"
            "l1 = lerp(10.0, 20.0, 1.0)\n"
            "s_lo = smoothstep(0.0, 10.0, -5.0)\n"
            "s_mid = smoothstep(0.0, 10.0, 5.0)\n"
            "s_hi = smoothstep(0.0, 10.0, 15.0)\n"
            "s_eq = smoothstep(5.0, 5.0, 5.0)\n"
            'tampil "{l0} {l5} {l1} {s_lo} {s_mid} {s_hi} {s_eq}"\n'
        )
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "gfx.nt"
            exe = Path(td) / "gfx_bin"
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
            self.assertIn("10.0 15.0 20.0 0.0 0.5 1.0 1.0", run.stdout)

    def test_lerp_smoothstep_wasm_and_dev_server(self):
        code = (
            "tugas tick(st)\n"
            "    a = lerp(0.0, 100.0, 0.25)\n"
            "    b = smoothstep(0.0, 100.0, a)\n"
            "    st[0] = b\n"
            "    kembali b\n"
            "selesai\n"
        )
        port = _free_port()
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "anim.nt"
            out_wasm = Path(td) / "anim.wasm"
            src.write_text(code, encoding="utf-8")

            proc = subprocess.Popen(
                [sys.executable, NIAT, "--wasm", "--serve", str(port), str(src), "-o", str(out_wasm)],
                cwd=ROOT,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            try:
                html_body = ""
                wasm_ct = ""
                wasm_cc = ""
                wasm_magic = b""
                deadline = time.time() + 15.0
                while time.time() < deadline:
                    if proc.poll() is not None:
                        out, err = proc.communicate()
                        self.fail(f"--serve keluar lebih awal:\n{out}\n{err}")
                    try:
                        with urllib.request.urlopen(f"http://127.0.0.1:{port}/anim.html", timeout=1) as r:
                            html_body = r.read().decode("utf-8")
                        with urllib.request.urlopen(f"http://127.0.0.1:{port}/anim.wasm", timeout=1) as r:
                            wasm_ct = r.headers.get("Content-Type", "")
                            wasm_cc = r.headers.get("Cache-Control", "")
                            wasm_magic = r.read(4)
                        break
                    except Exception:
                        time.sleep(0.15)

                self.assertIn("anim.wasm", html_body)
                self.assertIn("application/wasm", wasm_ct)
                self.assertIn("no-store", wasm_cc)
                self.assertEqual(wasm_magic, b"\x00asm")
            finally:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()


if __name__ == "__main__":
    unittest.main()
