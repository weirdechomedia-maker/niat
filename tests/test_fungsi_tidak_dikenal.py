import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_fungsi_tidak_dikenal(tmp_path):
    f = tmp_path / "salah.nt"
    f.write_text('x = fungsi_khayalan("a,b", ",")\ntampil x\n', encoding="utf-8")
    for flag in ("--build", "--wasm"):
        r = subprocess.run([sys.executable, "-m", "niat_ast", flag, str(f)], cwd=tmp_path,
                           env=dict(os.environ, PYTHONPATH=ROOT), capture_output=True, text=True)
        out = r.stdout + r.stderr
        assert r.returncode != 0, out
        assert "E0010" in out and "Traceback" not in out, out
