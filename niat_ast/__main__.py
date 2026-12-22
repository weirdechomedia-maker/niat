import os
import subprocess
import sys
from .codegen_c import load_source_with_imports, transpile_ast_to_c
from .diagnostics import format_diagnostic
from .ast_nodes import FuncDef
from .lexer import LexError
from .parser import ParseError, parse
from .typecheck import SemanticError



def _extract_wasm_exports(kode: str):
    """Ambil daftar (nama, params) dari semua definisi tugas di source."""
    prog = parse(kode)
    stmts = getattr(prog, "stmts", getattr(prog, "body", []))
    return [(s.name, list(s.params)) for s in stmts if isinstance(s, FuncDef)]


def _write_wasm_html_stub(wasm_out_path: str, exports):
    wasm_name = os.path.basename(wasm_out_path)
    base = wasm_out_path[:-5] if wasm_out_path.endswith(".wasm") else wasm_out_path
    html_path = base + ".html"
    title = os.path.splitext(wasm_name)[0]
    exp_list = ", ".join(f"{nm}({', '.join(ps)})" for nm, ps in exports) or "(tidak ada tugas)"
    init_fn = next((nm for nm, _ in exports if nm == "init" or nm.endswith("_init")), "")
    tick_fn = next((nm for nm, _ in exports if nm == "tick" or nm.endswith("_tick")), "")

    html = f"""<!DOCTYPE html>
<html lang="id">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{title} — Niat WASM</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{ width: 100%; height: 100%; overflow: hidden; background: #07192f; color: #e2e8f0; font-family: system-ui, sans-serif; }}
  canvas {{ display: block; width: 100vw; height: 100vh; }}
  #hud {{
    position: fixed; top: 12px; left: 12px; padding: 10px 14px;
    background: rgba(7, 25, 47, 0.78); border: 1px solid rgba(148, 163, 184, 0.25);
    border-radius: 10px; font-size: 12px; line-height: 1.5; backdrop-filter: blur(6px);
  }}
  #hud code {{ color: #38bdf8; }}
</style>
</head>
<body>
<canvas id="c"></canvas>
<div id="hud">
  <div><strong>{title}</strong> (Niat WASM 0-import)</div>
  <div>Status: <span id="status">Memuat {wasm_name}...</span></div>
  <div>Exports: <code>{exp_list}</code></div>
</div>
<script>
const WASM_URL = {wasm_name!r};
const INIT_FN = {init_fn!r};
const TICK_FN = {tick_fn!r};
const STATE_LEN = 2048;

const canvas = document.getElementById("c");
const ctx = canvas.getContext("2d");
const statusEl = document.getElementById("status");

function resize() {{
  const dpr = window.devicePixelRatio || 1;
  canvas.width = Math.floor(window.innerWidth * dpr);
  canvas.height = Math.floor(window.innerHeight * dpr);
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
}}
window.addEventListener("resize", resize);
resize();

async function loadWasm(url) {{
  if (WebAssembly.instantiateStreaming) {{
    try {{
      const res = await fetch(url);
      if (res.ok) return (await WebAssembly.instantiateStreaming(res, {{}})).instance;
    }} catch (_) {{}}
  }}
  const bytes = await (await fetch(url)).arrayBuffer();
  return (await WebAssembly.instantiate(bytes, {{}})).instance;
}}

loadWasm(WASM_URL).then((instance) => {{
  const ex = instance.exports;
  const ptr = ex.alloc_f64 ? ex.alloc_f64(STATE_LEN) : 0;
  const view = () => new Float64Array(ex.memory.buffer, ptr, STATE_LEN);
  const st = view();
  st[0] = window.innerWidth;
  st[1] = window.innerHeight;

  if (INIT_FN && typeof ex[INIT_FN] === "function") {{
    ex[INIT_FN](ptr);
  }}
  statusEl.textContent = "Aktif";

  let last = performance.now();
  function frame(now) {{
    const dt = Math.min(0.05, (now - last) / 1000);
    last = now;
    const buf = view();
    buf[0] = window.innerWidth;
    buf[1] = window.innerHeight;
    buf[2] = dt;
    if (TICK_FN && typeof ex[TICK_FN] === "function") {{
      ex[TICK_FN](ptr);
    }}
    ctx.clearRect(0, 0, window.innerWidth, window.innerHeight);
    requestAnimationFrame(frame);
  }}
  requestAnimationFrame(frame);
}}).catch((err) => {{
  statusEl.textContent = "Gagal: " + err.message;
  console.error(err);
}});
</script>
</body>
</html>
"""
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html)
    return html_path


def _serve_wasm_dir(wasm_out_path: str, port: int = 8080, html_path: str = ""):
    import functools
    import http.server
    import socketserver

    serve_dir = os.path.dirname(os.path.abspath(wasm_out_path)) or "."
    html_name = os.path.basename(html_path) if html_path else ""

    class NiatWasmHandler(http.server.SimpleHTTPRequestHandler):
        extensions_map = {
            **http.server.SimpleHTTPRequestHandler.extensions_map,
            ".wasm": "application/wasm",
            ".js": "application/javascript",
            ".mjs": "application/javascript",
        }

        def end_headers(self):
            self.send_header("Cache-Control", "no-store")
            super().end_headers()

    class ReusableTCPServer(socketserver.TCPServer):
        allow_reuse_address = True

    handler = functools.partial(NiatWasmHandler, directory=serve_dir)
    url = f"http://127.0.0.1:{port}/{html_name}" if html_name else f"http://127.0.0.1:{port}/"
    print(f"[Niat Dev Server] Melayani '{serve_dir}' di {url} (Ctrl+C untuk berhenti)", flush=True)
    with ReusableTCPServer(("127.0.0.1", port), handler) as httpd:
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\n[Niat Dev Server] Dihentikan.", flush=True)

def build_ast(file_nt: str, keep_c: bool = False, output: str = "", wasm: bool = False, safe: bool = False, html: bool = False, serve: bool = False, port: int = 8080):
    kode = load_source_with_imports(file_nt)
    if output:
        out_bin = os.path.abspath(output)
        out_dir = os.path.dirname(out_bin)
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)
        file_c = out_bin + ".c"
        label_bin = output
    else:
        base_name = os.path.splitext(os.path.basename(file_nt))[0]
        out_bin = base_name + (".wasm" if wasm else "")
        file_c = out_bin + ".c"
        label_bin = out_bin

    try:
        kode_c = transpile_ast_to_c(kode, wasm=wasm, safe=safe)
    except (LexError, ParseError, SemanticError) as err:
        if isinstance(err, LexError):
            err_code = "E0001"
        elif isinstance(err, ParseError):
            err_code = "E0002"
        else:
            err_code = getattr(err, "code", "E0003")
        print(
            format_diagnostic(
                file_path=file_nt,
                source=kode,
                message=str(err),
                line=err.line,
                col=err.col,
                code=err_code,
                use_color=sys.stderr.isatty(),
            ),
            file=sys.stderr,
        )
        sys.exit(1)
    with open(file_c, "w", encoding="utf-8") as f:
        f.write(kode_c)

    if wasm:
        clang_bin = "/data/data/com.termux/files/usr/bin/clang"
        if not os.path.exists(clang_bin):
            clang_bin = "clang"
        print(f"[Niat v1.4-AST] Generated {file_c} -> compiling wasm '{label_bin}'...")
        cmd = [clang_bin, "--target=wasm32", "-mbulk-memory", "-O3", "-nostdlib", "-Wl,--no-entry", "-Wl,--export-all", file_c, "-o", out_bin]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            print("[Niat AST Error] Gagal compile wasm dengan clang:\n" + res.stderr)
            sys.exit(1)
    else:
        print(f"[Niat v1.4-AST] Generated {file_c} -> compiling binary '{label_bin}'...")
        gcc_cmd = ["gcc", "-O3", "-march=native", "-flto", "-s", file_c, "-o", out_bin]
        gcc_cmd.append("-lm")
        res = subprocess.run(gcc_cmd, capture_output=True, text=True)
        if res.returncode != 0:
            print("[Niat AST Error] Gagal compile dengan gcc:\n" + res.stderr)
            sys.exit(1)

    if not keep_c and os.path.exists(file_c):
        os.remove(file_c)
        c_status = "(file .c dibersihkan)"
    else:
        c_status = f"(menyimpan {file_c})"

    ukuran = os.path.getsize(out_bin)
    print(f"[Niat v1.4-AST] Selesai! Ukuran binary '{label_bin}': {ukuran:,} bytes ({ukuran/1024:.1f} KB) {c_status}")
    if wasm:
        exports = _extract_wasm_exports(kode)
        exp_str = ", ".join(f"{nm}({', '.join(ps)})" for nm, ps in exports) or "(tidak ada)"
        print(f"[Niat v1.4-AST] Exports: {exp_str}")
        html_path = ""
        if html:
            html_path = _write_wasm_html_stub(out_bin, exports)
            print(f"[Niat v1.4-AST] Generated HTML host: '{html_path}'")
        if serve:
            if not html_path:
                base = out_bin[:-5] if out_bin.endswith(".wasm") else out_bin
                cand = base + ".html"
                if os.path.exists(cand):
                    html_path = cand
                else:
                    html_path = _write_wasm_html_stub(out_bin, exports)
                    print(f"[Niat v1.4-AST] Generated HTML host: '{html_path}'")
            _serve_wasm_dir(out_bin, port=port, html_path=html_path)


def main():
    raw_args = sys.argv[1:]
    keep_c = False
    build = False
    wasm = False
    safe = False
    html = False
    serve = False
    port = 8080
    output = ""
    files = []
    i = 0
    while i < len(raw_args):
        a = raw_args[i]
        if a == "--keep-c":
            keep_c = True
            i += 1
        elif a == "--build":
            build = True
            i += 1
        elif a == "--wasm":
            wasm = True
            build = True
            i += 1
        elif a == "--safe":
            safe = True
            i += 1
        elif a == "--html":
            html = True
            i += 1
        elif a == "--serve":
            serve = True
            if i + 1 < len(raw_args) and raw_args[i + 1].isdigit():
                port = int(raw_args[i + 1])
                i += 2
            else:
                i += 1
        elif a == "--port":
            if i + 1 >= len(raw_args) or not raw_args[i + 1].isdigit():
                print("[Niat AST Error] Flag --port membutuhkan angka port.")
                sys.exit(1)
            port = int(raw_args[i + 1])
            i += 2
        elif a in ("-o", "--output"):
            if i + 1 >= len(raw_args):
                print("[Niat AST Error] Flag -o membutuhkan path output.")
                sys.exit(1)
            output = raw_args[i + 1]
            i += 2
        elif a.startswith("-"):
            print(f"[Niat AST Error] Flag tidak dikenal: {a}")
            sys.exit(1)
        else:
            files.append(a)
            i += 1

    if not build or not files:
        print("Pemakaian: python3 -m niat_ast --build <file.nt> [--keep-c] [-o <output>]")
        sys.exit(1)
    build_ast(files[0], keep_c=keep_c, output=output, wasm=wasm, safe=safe, html=html, serve=serve, port=port)


if __name__ == "__main__":
    main()
