import ast
import os
import re
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple
from . import ast_nodes as A
from .parser import parse
from .typecheck import TypeInfo, analyze, _infer_expr_type, STR_BUILTINS, LEN_BUILTINS

NIAT_PY_PATH = Path(__file__).resolve().parent.parent / "niat.py"


def load_c_runtime() -> str:
    src = NIAT_PY_PATH.read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id == "C_RUNTIME":
                    return ast.literal_eval(node.value)
    raise RuntimeError("C_RUNTIME tidak ditemukan di /opt/niat/niat.py")


def load_source_with_imports(file_nt: str, visited: Optional[Set[str]] = None) -> str:
    if visited is None:
        visited = set()
    real = os.path.abspath(file_nt)
    if real in visited:
        return ""
    visited.add(real)
    base_dir = os.path.dirname(real)
    lines = Path(real).read_text(encoding="utf-8").splitlines()
    out = []
    for ln in lines:
        m = re.match(r'^\s*(?:impor|import)\s+"([^"]+)"\s*$', ln)
        if m:
            raw_inc = m.group(1)
            stdlib_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "stdlib")
            candidates = [raw_inc] if raw_inc.endswith(".nt") else [raw_inc, raw_inc + ".nt"]
            inc = None
            for cand in candidates:
                if os.path.isabs(cand):
                    if os.path.exists(cand):
                        inc = cand
                        break
                else:
                    local_c = os.path.join(base_dir, cand)
                    std_c = os.path.join(stdlib_dir, cand)
                    if os.path.exists(local_c):
                        inc = local_c
                        break
                    if os.path.exists(std_c):
                        inc = std_c
                        break
            if inc is None:
                inc = raw_inc if os.path.isabs(raw_inc) else os.path.join(base_dir, raw_inc)
            out.append(load_source_with_imports(inc, visited))
        else:
            out.append(ln)
    return "\n".join(out) + "\n"


def c_escape(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\t", "\\t")
        .replace("\r", "\\r")
    )


def c_type_for(t: str) -> str:
    if t == "str":
        return "char*"
    if t == "double":
        return "double"
    if t == "dict":
        return "NiatDict"
    if t == "list_str":
        return "char**"
    if t == "list_long":
        return "long*"
    if t == "list_double":
        return "double*"
    return "long"


def _walk_vars_in_expr(expr, out: Set[str]):
    if isinstance(expr, A.Var):
        out.add(expr.name)
    elif isinstance(expr, A.BinOp):
        _walk_vars_in_expr(expr.left, out)
        _walk_vars_in_expr(expr.right, out)
    elif isinstance(expr, A.UnaryOp):
        _walk_vars_in_expr(expr.operand, out)
    elif isinstance(expr, A.Index):
        _walk_vars_in_expr(expr.target, out)
        _walk_vars_in_expr(expr.index, out)
    elif isinstance(expr, A.Call):
        for a in expr.args:
            _walk_vars_in_expr(a, out)
    elif isinstance(expr, A.SumList):
        _walk_vars_in_expr(expr.target, out)
    elif isinstance(expr, A.ListLit):
        for it in expr.items:
            _walk_vars_in_expr(it, out)


def _has_unsafe_fast_loop_node(stmts: List[object]) -> bool:
    for node in stmts:
        if isinstance(node, (A.FuncDef, A.TryCatch, A.Return, A.Print, A.Save, A.Append, A.Exec, A.Call, A.StringLit, A.FloatLit)):
            return True
        if isinstance(node, A.BinOp):
            if node.op == "/" or _has_unsafe_fast_loop_node([node.left, node.right]):
                return True
        elif isinstance(node, A.Assign):
            if node.op == "/=" or _has_unsafe_fast_loop_node([node.value]):
                return True
        elif isinstance(node, A.IndexAssign):
            return True
        elif isinstance(node, A.UnaryOp):
            if _has_unsafe_fast_loop_node([node.operand]):
                return True
        elif isinstance(node, A.If):
            if _has_unsafe_fast_loop_node([node.cond] + node.body + node.else_body):
                return True
            if any(_has_unsafe_fast_loop_node([c] + b) for c, b in node.elifs):
                return True
        elif isinstance(node, A.While):
            if _has_unsafe_fast_loop_node([node.cond] + node.body):
                return True
        elif isinstance(node, A.Repeat):
            if _has_unsafe_fast_loop_node([node.count] + node.body):
                return True
        elif isinstance(node, A.ForEach):
            return True
        elif isinstance(node, A.ExprStmt):
            if _has_unsafe_fast_loop_node([node.expr]):
                return True
    return False


def _collect_loop_info(stmts: List[object], assigned: Set[str], used_in_mod: Set[str], in_mod: bool = False):
    for node in stmts:
        if isinstance(node, A.Assign):
            assigned.add(node.name)
            _collect_loop_info([node.value], assigned, used_in_mod, in_mod)
        elif isinstance(node, A.BinOp):
            next_mod = in_mod or (node.op == "%")
            _collect_loop_info([node.left, node.right], assigned, used_in_mod, next_mod)
        elif isinstance(node, A.UnaryOp):
            _collect_loop_info([node.operand], assigned, used_in_mod, in_mod)
        elif isinstance(node, A.Var):
            if in_mod:
                used_in_mod.add(node.name)
        elif isinstance(node, A.If):
            _collect_loop_info([node.cond] + node.body + node.else_body, assigned, used_in_mod, in_mod)
            for c, b in node.elifs:
                _collect_loop_info([c] + b, assigned, used_in_mod, in_mod)
        elif isinstance(node, A.While):
            _collect_loop_info([node.cond] + node.body, assigned, used_in_mod, in_mod)
        elif isinstance(node, A.Repeat):
            _collect_loop_info([node.count] + node.body, assigned, used_in_mod, in_mod)
        elif isinstance(node, A.ExprStmt):
            _collect_loop_info([node.expr], assigned, used_in_mod, in_mod)


_RAII_HEAP_TYPES = ("list_double", "list_long", "list_str", "dict")


def _menulis(node, nama: str) -> bool:
    """True kalau blok ini mengisi ulang atau menulis elemen variabel 'nama'."""
    import dataclasses
    if isinstance(node, (list, tuple)):
        return any(_menulis(c, nama) for c in node)
    if isinstance(node, A.Assign) and node.name == nama:
        return True
    if isinstance(node, A.IndexAssign) and isinstance(node.target, A.Var) and node.target.name == nama:
        return True
    if dataclasses.is_dataclass(node):
        return any(_menulis(getattr(node, f.name), nama) for f in dataclasses.fields(node))
    return False


def _collect_raii_sets(
    stmts: List[object], scope: Dict[str, str], params: Optional[Set[str]] = None, raw_params: bool = False
) -> Tuple[Set[str], Set[str]]:
    """Kembalikan (no_free, no_copy).
    - no_copy: pointer mentah tanpa metadata panjang (alloc_f64/alloc_long/hasil fungsi/param WASM mentah).
    - no_free: tidak boleh di-auto-free (params | no_copy | variabel yang di-kembali-kan).
      Variabel yang di-kembali-kan TIDAK masuk no_copy agar `b = a` tetap deep copy & b tetap di-free.
    """
    import dataclasses
    param_set: Set[str] = set(params) if params else set()
    no_copy: Set[str] = set(param_set) if raw_params else set()
    returned: Set[str] = set()
    copy_edges: List[Tuple[str, str]] = []
    stack: List[object] = list(stmts)
    while stack:
        n = stack.pop()
        if n is None or isinstance(n, (str, int, float, bool)):
            continue
        if isinstance(n, (list, tuple)):
            stack.extend(n)
            continue
        if isinstance(n, A.FuncDef):
            continue
        if isinstance(n, A.Assign):
            val = getattr(n, "value", None)
            nm = getattr(n, "name", None)
            if isinstance(val, A.Call) and val.name in ("alloc_f64", "alloc_long"):
                no_copy.add(nm)
            elif isinstance(val, A.Var) and scope.get(val.name) in _RAII_HEAP_TYPES:
                copy_edges.append((nm, val.name))
            elif isinstance(val, A.Move) and val.target in param_set and scope.get(val.target) in _RAII_HEAP_TYPES:
                returned.add(nm)
            elif isinstance(val, A.Call) and val.name != "pisah" and scope.get(nm) in _RAII_HEAP_TYPES:
                no_copy.add(nm)
        elif isinstance(n, A.Return):
            val = getattr(n, "value", None)
            if isinstance(val, A.Var) and scope.get(val.name) in _RAII_HEAP_TYPES:
                returned.add(val.name)
        elif isinstance(n, A.Call):
            if n.name in ("free_f64", "free_long"):
                for a in n.args:
                    if isinstance(a, A.Var):
                        no_copy.add(a.name)
        if dataclasses.is_dataclass(n) and not isinstance(n, type):
            for f in dataclasses.fields(n):
                stack.append(getattr(n, f.name))
        elif hasattr(n, "__dict__"):
            stack.extend(n.__dict__.values())
    changed = True
    while changed:
        changed = False
        for dst, src in copy_edges:
            if src in no_copy and dst not in no_copy:
                no_copy.add(dst)
                changed = True
    no_free = param_set | no_copy | returned
    return no_free, no_copy


class CCodeGen:
    def __init__(self, program: A.Program, info: TypeInfo, wasm: bool = False, safe: bool = False):
        self.program = program
        self.info = info
        self.wasm = wasm
        self.safe = safe
        self._cur_params: Set[str] = set()
        self._cur_list_ptr_params: Set[str] = set()
        self._cur_dict_ptr_params: Set[str] = set()
        self._cur_no_copy: Set[str] = set()
        self._aliases: Dict[str, str] = {}
        self._pure_borrows: Set[str] = set()
        self._cur_raii_vars: List[Tuple[str, str]] = []
        self._cur_raii_set: Set[str] = set()
        self._cur_unsafe_raii: Set[str] = set()
        self.tmp_id = 0

    def next_id(self, prefix: str) -> str:
        self.tmp_id += 1
        return f"_{prefix}_{self.tmp_id}"

    def generate(self) -> str:
        if self.wasm:
            runtime = WASM_RUNTIME_C
        else:
            runtime = load_c_runtime()
            runtime = runtime + '\n#include <sys/socket.h>\n#include <netinet/in.h>\n#include <unistd.h>\n\nstatic long niat_http_listen(long port) {\n    int srv = socket(AF_INET, SOCK_STREAM, 0);\n    if (srv < 0) return -1;\n    int opt = 1;\n    setsockopt(srv, SOL_SOCKET, SO_REUSEADDR, &opt, sizeof(opt));\n    struct sockaddr_in addr;\n    memset(&addr, 0, sizeof(addr));\n    addr.sin_family = AF_INET;\n    addr.sin_addr.s_addr = htonl(INADDR_ANY);\n    addr.sin_port = htons((uint16_t)port);\n    if (bind(srv, (struct sockaddr *)&addr, sizeof(addr)) < 0) { close(srv); return -1; }\n    if (listen(srv, 16) < 0) { close(srv); return -1; }\n    return (long)srv;\n}\n\nstatic long niat_http_accept(long srv) {\n    int cli = accept((int)srv, NULL, NULL);\n    return (long)cli;\n}\n\nstatic const char *niat_http_path(long cli) {\n    static char buf[4096];\n    static char path[1024];\n    ssize_t n = recv((int)cli, buf, sizeof(buf) - 1, 0);\n    if (n <= 0) return "/";\n    buf[n] = \'\\0\';\n    char *sp1 = strchr(buf, \' \');\n    if (!sp1) return "/";\n    sp1++;\n    char *sp2 = strchr(sp1, \' \');\n    if (!sp2) return "/";\n    size_t len = (size_t)(sp2 - sp1);\n    if (len >= sizeof(path)) len = sizeof(path) - 1;\n    memcpy(path, sp1, len);\n    path[len] = \'\\0\';\n    char *q = strchr(path, \'?\');\n    if (q) *q = \'\\0\';\n    return path;\n}\n\nstatic const char *niat_http_reason(long code) {\n    if (code == 200) return "OK";\n    if (code == 201) return "Created";\n    if (code == 301) return "Moved Permanently";\n    if (code == 302) return "Found";\n    if (code == 400) return "Bad Request";\n    if (code == 403) return "Forbidden";\n    if (code == 404) return "Not Found";\n    if (code == 500) return "Internal Server Error";\n    return "OK";\n}\n\nstatic void niat_http_send_all(int cli, const char *buf, size_t len) {\n    size_t off = 0;\n    while (off < len) {\n        ssize_t n = send(cli, buf + off, len - off, 0);\n        if (n <= 0) break;\n        off += (size_t)n;\n    }\n}\n\nstatic long niat_http_send_full(long cli, long code, const char *ctype, const char *body, const char *extra_hdr) {\n    char hdr[1024];\n    size_t blen = strlen(body);\n    const char *extra = (extra_hdr && extra_hdr[0] != \'\\0\') ? extra_hdr : "";\n    int need_crlf = (extra[0] != \'\\0\' && extra[strlen(extra) - 1] != \'\\n\');\n    int hlen = snprintf(\n        hdr, sizeof(hdr),\n        "HTTP/1.1 %ld %s\\r\\n"\n        "Content-Type: %s; charset=utf-8\\r\\n"\n        "Content-Length: %zu\\r\\n"\n        "X-Powered-By: Niat\\r\\n"\n        "%s%s"\n        "Connection: close\\r\\n\\r\\n",\n        code, niat_http_reason(code), ctype, blen, extra, need_crlf ? "\\r\\n" : ""\n    );\n    if (hlen > 0) {\n        size_t sh = ((size_t)hlen < sizeof(hdr)) ? (size_t)hlen : (sizeof(hdr) - 1);\n        niat_http_send_all((int)cli, hdr, sh);\n    }\n    if (blen > 0) niat_http_send_all((int)cli, body, blen);\n    close((int)cli);\n    return 0;\n}\n\nstatic long niat_http_send(long cli, const char *ctype, const char *body) {\n    return niat_http_send_full(cli, 200, ctype, body, "");\n}\n\nstatic long niat_http_send_file(long cli, const char *filepath, const char *ctype) {\n    FILE *f = fopen(filepath, "rb");\n    if (!f) {\n        return niat_http_send_full(cli, 404, "text/html", "<h1>404 Not Found</h1><p>File tidak ditemukan.</p>", "");\n    }\n    fseek(f, 0, SEEK_END);\n    long sz = ftell(f);\n    fseek(f, 0, SEEK_SET);\n    if (sz < 0) {\n        fclose(f);\n        return niat_http_send_full(cli, 500, "text/plain", "Gagal membaca file", "");\n    }\n    char *data = (char *)malloc((size_t)sz + 1);\n    if (!data) {\n        fclose(f);\n        return niat_http_send_full(cli, 500, "text/plain", "Memori tidak cukup", "");\n    }\n    size_t nr = fread(data, 1, (size_t)sz, f);\n    fclose(f);\n    data[nr] = \'\\0\';\n\n    char hdr[512];\n    int hlen = snprintf(\n        hdr, sizeof(hdr),\n        "HTTP/1.1 200 OK\\r\\n"\n        "Content-Type: %s; charset=utf-8\\r\\n"\n        "Content-Length: %zu\\r\\n"\n        "X-Powered-By: Niat\\r\\n"\n        "Connection: close\\r\\n\\r\\n",\n        ctype, nr\n    );\n    if (hlen > 0) {\n        size_t sh = ((size_t)hlen < sizeof(hdr)) ? (size_t)hlen : (sizeof(hdr) - 1);\n        niat_http_send_all((int)cli, hdr, sh);\n    }\n    if (nr > 0) niat_http_send_all((int)cli, data, nr);\n    free(data);\n    close((int)cli);\n    return 0;\n}\n'
            runtime = runtime + '\n#include <math.h>\n#include <time.h>\n\nstatic double niat_waktu_ms(void) {\n    struct timespec ts;\n    clock_gettime(CLOCK_MONOTONIC, &ts);\n    return (double)ts.tv_sec * 1000.0 + (double)ts.tv_nsec / 1000000.0;\n}\nstatic unsigned long long _niat_rng_state = 88172645463325252ULL;\nstatic long niat_acak_seed(long s) {\n    unsigned long long v = (unsigned long long)s;\n    _niat_rng_state = (v == 0ULL) ? 88172645463325252ULL : v;\n    return 0L;\n}\nstatic double niat_acak(void) {\n    unsigned long long x = _niat_rng_state;\n    x ^= x << 13;\n    x ^= x >> 7;\n    x ^= x << 17;\n    _niat_rng_state = x;\n    return (double)(x >> 11) * (1.0 / 9007199254740992.0);\n}\nstatic double niat_clamp(double v, double lo, double hi) {\n    return v < lo ? lo : (v > hi ? hi : v);\n}\nstatic double niat_lerp(double a, double b, double t) {\n    return a + (b - a) * t;\n}\nstatic double niat_smoothstep(double e0, double e1, double x) {\n    if (e1 == e0) return x < e0 ? 0.0 : 1.0;\n    double t = niat_clamp((x - e0) / (e1 - e0), 0.0, 1.0);\n    return t * t * (3.0 - 2.0 * t);\n}\n'
            runtime = runtime + '\n#include <sys/stat.h>\n\nstatic const char *niat_mime_type(const char *path) {\n    const char *dot = strrchr(path, \'.\');\n    if (!dot) return "application/octet-stream";\n    if (strcmp(dot, ".html") == 0 || strcmp(dot, ".htm") == 0) return "text/html; charset=utf-8";\n    if (strcmp(dot, ".css") == 0) return "text/css; charset=utf-8";\n    if (strcmp(dot, ".js") == 0 || strcmp(dot, ".mjs") == 0) return "application/javascript; charset=utf-8";\n    if (strcmp(dot, ".json") == 0) return "application/json; charset=utf-8";\n    if (strcmp(dot, ".webmanifest") == 0) return "application/manifest+json; charset=utf-8";\n    if (strcmp(dot, ".wasm") == 0) return "application/wasm";\n    if (strcmp(dot, ".svg") == 0) return "image/svg+xml";\n    if (strcmp(dot, ".png") == 0) return "image/png";\n    if (strcmp(dot, ".jpg") == 0 || strcmp(dot, ".jpeg") == 0) return "image/jpeg";\n    if (strcmp(dot, ".webp") == 0) return "image/webp";\n    if (strcmp(dot, ".ico") == 0) return "image/x-icon";\n    if (strcmp(dot, ".txt") == 0) return "text/plain; charset=utf-8";\n    if (strcmp(dot, ".xml") == 0) return "application/xml; charset=utf-8";\n    return "application/octet-stream";\n}\n\nstatic long niat_http_send_static(long cli, const char *root_dir, const char *req_path) {\n    if (!req_path || req_path[0] == \'\\0\') req_path = "/";\n    if (strstr(req_path, "..")) {\n        return niat_http_send_full(cli, 403, "text/plain", "Forbidden", "");\n    }\n\n    char full[2048];\n    if (strcmp(req_path, "/") == 0) {\n        snprintf(full, sizeof(full), "%s/index.html", root_dir);\n    } else {\n        snprintf(full, sizeof(full), "%s%s", root_dir, req_path);\n    }\n\n    struct stat st;\n    if (stat(full, &st) != 0 || S_ISDIR(st.st_mode)) {\n        // Fallback SPA jika URL tanpa ekstensi file\n        const char *slash = strrchr(req_path, \'/\');\n        const char *base = slash ? slash + 1 : req_path;\n        if (!strchr(base, \'.\')) {\n            snprintf(full, sizeof(full), "%s/index.html", root_dir);\n            if (stat(full, &st) != 0 || S_ISDIR(st.st_mode)) {\n                return niat_http_send_full(cli, 404, "text/html", "<h1>404 Not Found</h1>", "");\n            }\n        } else {\n            return niat_http_send_full(cli, 404, "text/html", "<h1>404 Not Found</h1>", "");\n        }\n    }\n\n    FILE *f = fopen(full, "rb");\n    if (!f) {\n        return niat_http_send_full(cli, 404, "text/html", "<h1>404 Not Found</h1>", "");\n    }\n    fseek(f, 0, SEEK_END);\n    long sz = ftell(f);\n    fseek(f, 0, SEEK_SET);\n    if (sz < 0) {\n        fclose(f);\n        return niat_http_send_full(cli, 500, "text/plain", "Gagal membaca file", "");\n    }\n    char *data = (char *)malloc((size_t)sz + 1);\n    if (!data) {\n        fclose(f);\n        return niat_http_send_full(cli, 500, "text/plain", "Memori tidak cukup", "");\n    }\n    size_t nr = fread(data, 1, (size_t)sz, f);\n    fclose(f);\n\n    const char *mime = niat_mime_type(full);\n    char hdr[512];\n    int hlen = snprintf(\n        hdr, sizeof(hdr),\n        "HTTP/1.1 200 OK\\r\\n"\n        "Content-Type: %s\\r\\n"\n        "Content-Length: %zu\\r\\n"\n        "X-Powered-By: Niat\\r\\n"\n        "Connection: close\\r\\n\\r\\n",\n        mime, nr\n    );\n    if (hlen > 0) {\n        size_t sh = ((size_t)hlen < sizeof(hdr)) ? (size_t)hlen : (sizeof(hdr) - 1);\n        niat_http_send_all((int)cli, hdr, sh);\n    }\n    if (nr > 0) niat_http_send_all((int)cli, data, nr);\n    free(data);\n    close((int)cli);\n    return 0;\n}\n'
        if self.wasm:
            runtime = runtime + (
                '\nstatic inline long niat_wasm_ptr_len(const void* ptr, unsigned int elem_size) { if (!ptr || elem_size == 0u) return 0L; const NiatBlock* blk = ((const NiatBlock*)ptr) - 1; return (long)(blk->size / elem_size); }\n'
            )
        if self.safe:
            if self.wasm:
                runtime = runtime + (
                    '\nstatic inline long niat_bounds_check(long idx, long len, int line) { (void)line; if (idx < 0 || idx >= len) { __builtin_trap(); } return idx; }\n'
                )
            else:
                runtime = runtime + '\nstatic inline long niat_bounds_check(long idx, long len, int line) { if (idx < 0 || idx >= len) { fprintf(stderr, "[NIAT Safe Mode] Index out of bounds (baris %d): index %ld di luar batas [0..%ld)\\n", line, idx, len); exit(1); } return idx; }\n'
        func_chunks: List[str] = []
        main_stmts: List[object] = []
        func_protos: List[str] = []

        _list_param_types = ("list_double", "list_long", "list_str")
        self._safe_len_funcs: Set[str] = set()

        def _fmt_psig(sig_obj, with_len: bool) -> str:
            parts = []
            for p_nm in sig_obj.params:
                pt = sig_obj.param_types[p_nm]
                if not self.wasm and pt in _list_param_types:
                    parts.append(f"{c_type_for(pt)}* {p_nm}, long* {p_nm}_len, long* {p_nm}_cap")
                elif not self.wasm and pt == "dict":
                    parts.append(f"NiatDict* {p_nm}")
                else:
                    parts.append(f"{c_type_for(pt)} {p_nm}")
                    if with_len and pt in _list_param_types:
                        parts.append(f"long {p_nm}_len")
            return ", ".join(parts)

        for stmt in self.program.body:
            if isinstance(stmt, A.FuncDef):
                sig = self.info.funcs[stmt.name]
                ret_c = c_type_for(sig.ret_type) if sig.has_return else "void"
                has_lp = self.wasm and self.safe and any(sig.param_types[p] in _list_param_types for p in sig.params)
                if has_lp:
                    self._safe_len_funcs.add(stmt.name)
                if has_lp and self.wasm:
                    psig_int = _fmt_psig(sig, True)
                    psig_exp = _fmt_psig(sig, False)
                    func_protos.append(f"static {ret_c} _niat_safe_{stmt.name}({psig_int});")
                    func_protos.append(f"{ret_c} {stmt.name}({psig_exp});")
                else:
                    psig = _fmt_psig(sig, has_lp)
                    func_protos.append(f"{'' if self.wasm else 'static '}{ret_c} {stmt.name}({psig});")
            else:
                main_stmts.append(stmt)

        for stmt in self.program.body:
            if isinstance(stmt, A.FuncDef):
                sig = self.info.funcs[stmt.name]
                ret_c = c_type_for(sig.ret_type) if sig.has_return else "void"
                has_lp = stmt.name in self._safe_len_funcs
                psig = _fmt_psig(sig, has_lp)
                body_lines: List[str] = []
                self._cur_params = set(sig.params)
                if not self.wasm:
                    self._cur_list_ptr_params = {p for p in sig.params if sig.param_types[p] in _list_param_types}
                    self._cur_dict_ptr_params = {p for p in sig.params if sig.param_types[p] == "dict"}
                else:
                    self._cur_list_ptr_params = set()
                    self._cur_dict_ptr_params = set()
                self._aliases = {}
                self._pure_borrows = self.info.func_pure_borrows.get(sig.name, set())
                ro_consts = set(self.info.top_consts.keys()) - self.info.func_assigned_vars.get(stmt.name, set())
                excl = set(sig.params) | self._pure_borrows | ro_consts
                hoisted = self._emit_hoist_decls(sig.local_types, excl, "    ")
                body_lines.extend(hoisted)
                unsafe_raii, no_copy = _collect_raii_sets(stmt.body, sig.local_types, set(sig.params), raw_params=self.wasm)
                self._cur_unsafe_raii = unsafe_raii
                self._cur_no_copy = no_copy
                self._cur_raii_vars = [
                    (nm, sig.local_types[nm])
                    for nm in sorted(sig.local_types.keys())
                    if nm not in excl and nm not in unsafe_raii and sig.local_types[nm] in _RAII_HEAP_TYPES
                ]
                # Backing lokal _loc_{p} (native C) dan _wloc_{p} (WASM) untuk parameter yang di-assign ulang
                rebound_ptr_params: Set[str] = set()
                returned_params: Set[str] = set()
                wasm_rebound_params: Set[str] = set()
                wasm_returned_params: Set[str] = set()
                if self._cur_list_ptr_params or self._cur_dict_ptr_params or self.wasm:
                    import dataclasses as _dc
                    _st = list(stmt.body)
                    while _st:
                        _n = _st.pop()
                        if _n is None or isinstance(_n, (str, int, float, bool)):
                            continue
                        if isinstance(_n, (list, tuple)):
                            _st.extend(_n)
                            continue
                        if isinstance(_n, A.FuncDef):
                            continue
                        if isinstance(_n, A.Assign) and _n.op == "=":
                            if _n.name in self._cur_list_ptr_params or _n.name in self._cur_dict_ptr_params:
                                rebound_ptr_params.add(_n.name)
                            if self.wasm and _n.name in self._cur_params and sig.param_types.get(_n.name) in ("list_double", "list_long"):
                                wasm_rebound_params.add(_n.name)
                        elif isinstance(_n, A.Return):
                            _rv = _n.value.value if hasattr(A, "Move") and isinstance(_n.value, A.Move) else _n.value
                            if isinstance(_rv, A.Var):
                                if _rv.name in self._cur_list_ptr_params or _rv.name in self._cur_dict_ptr_params:
                                    returned_params.add(_rv.name)
                                if self.wasm and _rv.name in self._cur_params and sig.param_types.get(_rv.name) in ("list_double", "list_long"):
                                    wasm_returned_params.add(_rv.name)
                        if _dc.is_dataclass(_n) and not isinstance(_n, type):
                            for _f in _dc.fields(_n):
                                _st.append(getattr(_n, _f.name))
                for _rp in sorted(rebound_ptr_params):
                    _rpt = sig.param_types[_rp]
                    if _rpt in _list_param_types:
                        body_lines.append(f"    {c_type_for(_rpt)} _loc_{_rp} = NULL; long _loc_{_rp}_len = 0; long _loc_{_rp}_cap = 0;")
                    elif _rpt == "dict":
                        body_lines.append(f"    NiatDict _loc_{_rp} = {{0}};")
                    if _rp not in returned_params:
                        self._cur_raii_vars.append((f"_loc_{_rp}", _rpt))
                self._cur_wasm_rebound_params = wasm_rebound_params
                for _wp in sorted(wasm_rebound_params):
                    _wpt = sig.param_types[_wp]
                    _wesz = "sizeof(long)" if _wpt == "list_long" else "sizeof(double)"
                    body_lines.append(f"    {c_type_for(_wpt)} _wloc_{_wp} = NULL; long _wloc_{_wp}_len = 0; long _wloc_{_wp}_cap = 0;")
                    body_lines.append(f"    long {_wp}_cap = 0;")
                    if not self.safe:
                        body_lines.append(f"    long {_wp}_len = niat_wasm_ptr_len((const void*){_wp}, (unsigned int){_wesz});")
                    if _wp not in wasm_returned_params:
                        self._cur_raii_vars.append((f"_wloc_{_wp}", _wpt))
                self._cur_raii_set = {nm for nm, _ in self._cur_raii_vars}
                self._emit_block(
                    stmt.body,
                    body_lines,
                    dict(sig.local_types),
                    sig.promoted_vars,
                    {},
                    "    ",
                    sig.ret_type if sig.has_return else "void",
                )
                if self._cur_raii_vars and not (stmt.body and isinstance(stmt.body[-1], A.Return)):
                    body_lines.extend(self._emit_raii_frees("    "))
                if has_lp and self.wasm:
                    func_chunks.append(f"static {ret_c} _niat_safe_{stmt.name}({psig}) {{\n" + "\n".join(body_lines) + "\n}\n")
                    psig_exp = _fmt_psig(sig, False)
                    w_args = []
                    for p_nm in sig.params:
                        pt = sig.param_types[p_nm]
                        w_args.append(p_nm)
                        if pt == "list_double":
                            w_args.append(f"niat_wasm_ptr_len((const void*){p_nm}, (unsigned int)sizeof(double))")
                        elif pt == "list_long":
                            w_args.append(f"niat_wasm_ptr_len((const void*){p_nm}, (unsigned int)sizeof(long))")
                        elif pt == "list_str":
                            w_args.append(f"niat_wasm_ptr_len((const void*){p_nm}, (unsigned int)sizeof(char*))")
                    w_call = f"_niat_safe_{stmt.name}({', '.join(w_args)})"
                    w_body = f"    {w_call};" if ret_c == "void" else f"    return {w_call};"
                    func_chunks.append(f"{ret_c} {stmt.name}({psig_exp}) {{\n{w_body}\n}}\n")
                else:
                    func_chunks.append(f"{'' if self.wasm else 'static '}{ret_c} {stmt.name}({psig}) {{\n" + "\n".join(body_lines) + "\n}\n")

        self._cur_params = set()
        self._cur_list_ptr_params = set()
        self._cur_dict_ptr_params = set()
        self._aliases = {}
        self._pure_borrows = self.info.global_pure_borrows
        main_lines: List[str] = [
            "    _niat_argc = argc;",
            "    _niat_argv = argv;",
        ]
        main_excl = self._pure_borrows | set(self.info.top_consts.keys())
        main_lines.extend(self._emit_hoist_decls(self.info.global_types, main_excl, "    "))
        main_stmts_emit = [
            s for s in main_stmts
            if not (isinstance(s, A.Assign) and s.op == "=" and s.name in self.info.top_consts)
        ]
        unsafe_main, main_no_copy = _collect_raii_sets(main_stmts_emit, self.info.global_types, raw_params=self.wasm)
        self._cur_no_copy = main_no_copy
        self._cur_unsafe_raii = unsafe_main
        self._cur_raii_vars = [
            (nm, self.info.global_types[nm])
            for nm in sorted(self.info.global_types.keys())
            if nm not in main_excl and nm not in unsafe_main and self.info.global_types[nm] in _RAII_HEAP_TYPES
        ]
        self._cur_raii_set = {nm for nm, _ in self._cur_raii_vars}
        self._emit_block(
            main_stmts_emit,
            main_lines,
            dict(self.info.global_types),
            self.info.global_promoted,
            {},
            "    ",
            "void",
        )
        if self._cur_raii_vars:
            main_lines.extend(self._emit_raii_frees("    "))
        main_lines.append("    return 0;")

        parts = [runtime]
        if self.info.top_consts:
            const_lines = [
                f"static const {c_type_for(ctype)} {cname} = {cval};"
                for cname, (ctype, cval) in self.info.top_consts.items()
            ]
            parts.append("\n".join(const_lines) + "\n")
        if func_protos:
            parts.append("\n".join(func_protos) + "\n")
        if func_chunks:
            parts.append("\n".join(func_chunks))
        if self.wasm:
            return "\n".join(parts) + "\n"
        parts.append("int main(int argc, char** argv) {\n" + "\n".join(main_lines) + "\n}\n")
        return "\n".join(parts)

    def _list_data(self, nm: str) -> str:
        return f"(*{nm})" if nm in self._cur_list_ptr_params else nm

    def _list_data_ptr(self, nm: str) -> str:
        return nm if nm in self._cur_list_ptr_params else f"&{nm}"

    def _list_len(self, nm: str) -> str:
        return f"(*{nm}_len)" if nm in self._cur_list_ptr_params else f"{nm}_len"

    def _list_len_ptr(self, nm: str) -> str:
        return f"{nm}_len" if nm in self._cur_list_ptr_params else f"&{nm}_len"

    def _list_cap(self, nm: str) -> str:
        return f"(*{nm}_cap)" if nm in self._cur_list_ptr_params else f"{nm}_cap"

    def _list_cap_ptr(self, nm: str) -> str:
        return f"{nm}_cap" if nm in self._cur_list_ptr_params else f"&{nm}_cap"

    def _dict_ptr(self, nm: str) -> str:
        return nm if nm in self._cur_dict_ptr_params else f"&{nm}"

    def _emit_hoist_decls(self, scope: Dict[str, str], exclude: Set[str], indent: str) -> List[str]:
        out = []
        for name in sorted(scope.keys()):
            if name in exclude:
                continue
            t = scope[name]
            if t == "str":
                out.append(f'{indent}char* {name} = "";')
            elif t == "double":
                out.append(f"{indent}double {name} = 0.0;")
            elif t == "long":
                out.append(f"{indent}long {name} = 0;")
            elif t == "dict":
                out.append(f"{indent}NiatDict {name} = niat_dict_new();")
            elif t == "list_long":
                out.append(f"{indent}long* {name} = NULL; long {name}_len = 0; long {name}_cap = 0;")
            elif t == "list_double":
                out.append(f"{indent}double* {name} = NULL; long {name}_len = 0; long {name}_cap = 0;")
            elif t == "list_str":
                out.append(f"{indent}char** {name} = NULL; long {name}_len = 0; long {name}_cap = 0;")
        return out

    def _emit_free_var(self, name: str, t: str, indent: str) -> str:
        if t in ("list_double", "list_long"):
            fn = "niat_free((void*)" + name + ")" if self.wasm else f"free({name})"
            return f"{indent}if ({name}) {{ {fn}; {name} = NULL; }} {name}_len = 0; {name}_cap = 0;"
        if t == "list_str":
            return (
                f"{indent}{{ if ({name}) {{ for (long _nfi = 0; _nfi < {name}_len; _nfi++) free({name}[_nfi]); "
                f"free({name}); {name} = NULL; }} {name}_len = 0; {name}_cap = 0; }}"
            )
        if t == "dict":
            return f"{indent}niat_dict_free(&{name});"
        return ""

    def _emit_raii_frees(self, indent: str) -> List[str]:
        lines: List[str] = []
        for nm, t in self._cur_raii_vars:
            line = self._emit_free_var(nm, t, indent)
            if line:
                lines.append(line)
        return lines

    def _expr_type(self, expr, scope: Dict[str, str], rename: Dict[str, str]) -> str:
        if isinstance(expr, (A.Borrow, A.Move)):
            return self._expr_type(A.Var(name=expr.target, line=expr.line, col=expr.col), scope, rename)
        if isinstance(expr, A.Var):
            nm = self._aliases.get(expr.name, expr.name)
            if nm in rename:
                return "long"
            return scope.get(nm, "unknown")
        return _infer_expr_type(expr, scope, self.info.funcs)

    def _fmt_to_printf(
        self, teks: str, scope: Dict[str, str], promoted: Set[str], rename: Dict[str, str]
    ) -> Tuple[str, List[str]]:
        fmt_parts: List[str] = []
        args: List[str] = []
        pos = 0
        for m in re.finditer(r"\{(\w+)\}", teks):
            chunk = c_escape(teks[pos:m.start()]).replace("%", "%%")
            fmt_parts.append(chunk)
            v = m.group(1)
            if v in rename:
                fmt_parts.append("%ld")
                args.append(rename[v])
            else:
                t = scope.get(v, "long")
                if t == "double" and v in promoted:
                    fmt_parts.append("%s")
                    args.append(f"niat_str_auto({v})")
                elif t == "str":
                    fmt_parts.append("%s")
                    args.append(v)
                elif t == "double":
                    fmt_parts.append("%s")
                    args.append(f"niat_str_auto({v})")
                else:
                    fmt_parts.append("%ld")
                    args.append(v)
            pos = m.end()
        fmt_parts.append(c_escape(teks[pos:]).replace("%", "%%"))
        return "".join(fmt_parts), args

    def _emit_to_str(self, expr, scope: Dict[str, str], promoted: Set[str], rename: Dict[str, str]) -> str:
        if isinstance(expr, A.UnaryOp) and expr.op == "-":
            return f"niat_str_double((double)({self._emit_expr(expr, scope, promoted, rename)}))"
        t = self._expr_type(expr, scope, rename)
        ce = self._emit_expr(expr, scope, promoted, rename)
        if t == "str":
            return ce
        if t == "double":
            if isinstance(expr, A.Var) and self._aliases.get(expr.name, expr.name) in promoted and self._aliases.get(expr.name, expr.name) not in rename:
                return f"niat_str_auto({ce})"
            return f"niat_str_double({ce})"
        return f"niat_str_long((long)({ce}))"

    def _emit_expr(self, expr, scope: Dict[str, str], promoted: Set[str], rename: Dict[str, str]) -> str:
        if isinstance(expr, A.IntLit):
            return str(expr.value)
        if isinstance(expr, A.FloatLit):
            return expr.raw or repr(expr.value)
        if isinstance(expr, A.BoolLit):
            return "1" if expr.value else "0"
        if isinstance(expr, A.StringLit):
            return f'"{c_escape(expr.value)}"'
        if isinstance(expr, (A.Borrow, A.Move)):
            return self._emit_expr(A.Var(name=expr.target, line=expr.line, col=expr.col), scope, promoted, rename)
        if isinstance(expr, A.Var):
            nm = self._aliases.get(expr.name, expr.name)
            if nm in rename:
                return rename[nm]
            if nm == "jumlah_arg":
                return "niat_jumlah_arg()"
            if nm in self._cur_list_ptr_params:
                return f"(*{nm})"
            return nm
        if isinstance(expr, A.SumList):
            if isinstance(expr.target, A.Var):
                nm = self._aliases.get(expr.target.name, expr.target.name)
                ld, ll = self._list_data(nm), self._list_len(nm)
                return f"((double)niat_jumlah_long_list({ld}, {ll}))" if scope.get(nm) == "list_long" else f"niat_jumlah_list({ld}, {ll})"
            raise RuntimeError("jumlah dari hanya mendukung nama variabel list")
        if isinstance(expr, A.UnaryOp):
            oe = self._emit_expr(expr.operand, scope, promoted, rename)
            if expr.op == "not":
                if self._expr_type(expr.operand, scope, rename) == "str":
                    return f"(!(({oe}) && ({oe})[0]))"
                return f"(!({oe}))"
            if expr.op == "-" and self._expr_type(expr.operand, scope, rename) == "str":
                oe = f"niat_str_to_double({oe})"
            return f"({expr.op}({oe}))"
        if isinstance(expr, A.BinOp):
            lt = self._expr_type(expr.left, scope, rename)
            rt = self._expr_type(expr.right, scope, rename)
            if expr.op == "and":
                le = self._emit_expr(expr.left, scope, promoted, rename)
                re_ = self._emit_expr(expr.right, scope, promoted, rename)
                return f"(({le}) && ({re_}))"
            if expr.op == "or":
                le = self._emit_expr(expr.left, scope, promoted, rename)
                re_ = self._emit_expr(expr.right, scope, promoted, rename)
                return f"(({le}) || ({re_}))"
            if expr.op in ("==", "!="):
                idx_node, empty_side = None, False
                if isinstance(expr.left, A.Index) and isinstance(expr.right, A.StringLit) and expr.right.value == "":
                    idx_node, empty_side = expr.left, True
                elif isinstance(expr.right, A.Index) and isinstance(expr.left, A.StringLit) and expr.left.value == "":
                    idx_node, empty_side = expr.right, True
                if empty_side and self._expr_type(idx_node.target, scope, rename) == "dict":
                    it = self._expr_type(idx_node.index, scope, rename)
                    if it not in ("str", "double"):
                        te = self._emit_expr(idx_node.target, scope, promoted, rename)
                        ie = self._emit_expr(idx_node.index, scope, promoted, rename)
                        call = f"niat_dict_has_int({self._dict_ptr(te)}, (long)({ie}))"
                        return call if expr.op == "!=" else f"(!{call})"
            if expr.op in ("==", "!=", "<", "<=", ">", ">=") and (lt == "str" or rt == "str"):
                le = self._emit_to_str(expr.left, scope, promoted, rename)
                re_ = self._emit_to_str(expr.right, scope, promoted, rename)
                return f"(strcmp({le}, {re_}) {expr.op} 0)"
            _l_di = isinstance(expr.left, A.Index) and self._expr_type(expr.left.target, scope, rename) == "dict"
            _r_di = isinstance(expr.right, A.Index) and self._expr_type(expr.right.target, scope, rename) == "dict"
            if expr.op == "+" and _l_di and _r_di:
                la_dp = self._dict_ptr(self._emit_expr(expr.left.target, scope, promoted, rename))
                la_it = self._expr_type(expr.left.index, scope, rename)
                if la_it not in ("str", "double"):
                    la_k, la_i, la_ki = '""', "1", f"(long)({self._emit_expr(expr.left.index, scope, promoted, rename)})"
                else:
                    la_k, la_i, la_ki = self._emit_to_str(expr.left.index, scope, promoted, rename), "0", "0L"
                ra_dp = self._dict_ptr(self._emit_expr(expr.right.target, scope, promoted, rename))
                ra_it = self._expr_type(expr.right.index, scope, rename)
                if ra_it not in ("str", "double"):
                    ra_k, ra_i, ra_ki = '""', "1", f"(long)({self._emit_expr(expr.right.index, scope, promoted, rename)})"
                else:
                    ra_k, ra_i, ra_ki = self._emit_to_str(expr.right.index, scope, promoted, rename), "0", "0L"
                return f"niat_dict_add_val({la_dp}, {la_k}, {la_i}, {la_ki}, {ra_dp}, {ra_k}, {ra_i}, {ra_ki})"
            _dict_num_add = expr.op == "+" and (
                (lt in ("long", "double") and _r_di) or (rt in ("long", "double") and _l_di)
            )
            if expr.op == "+" and not _dict_num_add and (lt == "str" or rt == "str"):
                le = self._emit_to_str(expr.left, scope, promoted, rename)
                re_ = self._emit_to_str(expr.right, scope, promoted, rename)
                return f"niat_concat_ss({le}, {re_})"
            le = self._emit_expr(expr.left, scope, promoted, rename)
            re_ = self._emit_expr(expr.right, scope, promoted, rename)
            if lt == "str" and expr.op in ("+", "-", "*", "/", "%"):
                le = f"niat_str_to_double({le})"
            if rt == "str" and expr.op in ("+", "-", "*", "/", "%"):
                re_ = f"niat_str_to_double({re_})"
            if expr.op == "/":
                return f"((double)({le}) / (double)({re_}))"
            if expr.op == "%":
                if lt in ("double", "str") or rt in ("double", "str"):
                    return f"niat_fmod((double)({le}), (double)({re_}))"
                return f"(((long)({le})) % ((long)({re_})))"
            return f"(({le}) {expr.op} ({re_}))"
        if isinstance(expr, A.Index):
            tt = self._expr_type(expr.target, scope, rename)
            te = self._emit_expr(expr.target, scope, promoted, rename)
            ie = self._emit_expr(expr.index, scope, promoted, rename)
            if tt == "dict":
                dp = self._dict_ptr(te)
                it = self._expr_type(expr.index, scope, rename)
                if it not in ("str", "double"):
                    return f"niat_dict_get_int_str({dp}, (long)({ie}))"
                ke = self._emit_to_str(expr.index, scope, promoted, rename)
                return f"niat_dict_get_str({dp}, {ke})"
            if self.safe and tt in ("list_double", "list_long", "list_str") and isinstance(expr.target, A.Var) and self._aliases.get(expr.target.name, expr.target.name) not in rename:
                ln = getattr(expr, "line", 0)
                anm = self._aliases.get(expr.target.name, expr.target.name)
                return f"{te}[niat_bounds_check((long)({ie}), {self._list_len(anm)}, {ln})]"
            return f"{te}[(long)({ie})]"
        if isinstance(expr, A.Call):
            nm = expr.name
            a = expr.args
            if nm in ("http_listen", "http_dengar"):
                return f"niat_http_listen((long)({self._emit_expr(a[0], scope, promoted, rename)}))"
            if nm in ("http_accept", "http_terima"):
                return f"niat_http_accept((long)({self._emit_expr(a[0], scope, promoted, rename)}))"
            if nm == "http_path":
                return f"niat_http_path((long)({self._emit_expr(a[0], scope, promoted, rename)}))"
            if nm == "http_html":
                c0 = self._emit_expr(a[0], scope, promoted, rename)
                b1 = self._emit_to_str(a[1], scope, promoted, rename)
                return f"niat_http_send((long)({c0}), \"text/html\", {b1})"
            if nm == "http_json":
                c0 = self._emit_expr(a[0], scope, promoted, rename)
                b1 = self._emit_to_str(a[1], scope, promoted, rename)
                return f"niat_http_send((long)({c0}), \"application/json\", {b1})"
            if nm == "http_status":
                c0 = self._emit_expr(a[0], scope, promoted, rename)
                code1 = self._emit_expr(a[1], scope, promoted, rename)
                ct2 = self._emit_to_str(a[2], scope, promoted, rename)
                b3 = self._emit_to_str(a[3], scope, promoted, rename)
                return f"niat_http_send_full((long)({c0}), (long)({code1}), {ct2}, {b3}, \"\")"
            if nm == "http_header":
                c0 = self._emit_expr(a[0], scope, promoted, rename)
                code1 = self._emit_expr(a[1], scope, promoted, rename)
                ct2 = self._emit_to_str(a[2], scope, promoted, rename)
                b3 = self._emit_to_str(a[3], scope, promoted, rename)
                h4 = self._emit_to_str(a[4], scope, promoted, rename)
                return f"niat_http_send_full((long)({c0}), (long)({code1}), {ct2}, {b3}, {h4})"
            if nm == "http_404":
                c0 = self._emit_expr(a[0], scope, promoted, rename)
                b1 = self._emit_to_str(a[1], scope, promoted, rename)
                return f"niat_http_send_full((long)({c0}), 404, \"text/html\", {b1}, \"\")"
            if nm == "waktu_ms":
                return "niat_waktu_ms()"
            if nm == "sin":
                return f"sin((double)({self._emit_expr(a[0], scope, promoted, rename)}))"
            if nm == "cos":
                return f"cos((double)({self._emit_expr(a[0], scope, promoted, rename)}))"
            if nm == "round":
                return f"round((double)({self._emit_expr(a[0], scope, promoted, rename)}))"
            if nm == "hypot":
                x0 = self._emit_expr(a[0], scope, promoted, rename)
                y1 = self._emit_expr(a[1], scope, promoted, rename)
                return f"hypot((double)({x0}), (double)({y1}))"
            if nm == "fmin":
                x0 = self._emit_expr(a[0], scope, promoted, rename)
                y1 = self._emit_expr(a[1], scope, promoted, rename)
                return f"fmin((double)({x0}), (double)({y1}))"
            if nm == "fmax":
                x0 = self._emit_expr(a[0], scope, promoted, rename)
                y1 = self._emit_expr(a[1], scope, promoted, rename)
                return f"fmax((double)({x0}), (double)({y1}))"
            if nm == "atan2":
                y0 = self._emit_expr(a[0], scope, promoted, rename)
                x1 = self._emit_expr(a[1], scope, promoted, rename)
                return f"atan2((double)({y0}), (double)({x1}))"
            if nm == "sqrt":
                return f"sqrt((double)({self._emit_expr(a[0], scope, promoted, rename)}))"
            if nm == "fabs":
                return f"fabs((double)({self._emit_expr(a[0], scope, promoted, rename)}))"
            if nm == "int_of":
                return f"((long)({self._emit_expr(a[0], scope, promoted, rename)}))"
            if nm == "acak":
                return "niat_acak()"
            if nm == "acak_seed":
                return f"niat_acak_seed((long)({self._emit_expr(a[0], scope, promoted, rename)}))"
            if nm == "clamp":
                v0 = self._emit_expr(a[0], scope, promoted, rename)
                lo1 = self._emit_expr(a[1], scope, promoted, rename)
                hi2 = self._emit_expr(a[2], scope, promoted, rename)
                return f"niat_clamp((double)({v0}), (double)({lo1}), (double)({hi2}))"
            if nm == "lerp":
                a0 = self._emit_expr(a[0], scope, promoted, rename)
                b1 = self._emit_expr(a[1], scope, promoted, rename)
                t2 = self._emit_expr(a[2], scope, promoted, rename)
                return f"niat_lerp((double)({a0}), (double)({b1}), (double)({t2}))"
            if nm == "smoothstep":
                e0 = self._emit_expr(a[0], scope, promoted, rename)
                e1 = self._emit_expr(a[1], scope, promoted, rename)
                x2 = self._emit_expr(a[2], scope, promoted, rename)
                return f"niat_smoothstep((double)({e0}), (double)({e1}), (double)({x2}))"
            if nm == "alloc_f64":
                return f"alloc_f64((unsigned int)({self._emit_expr(a[0], scope, promoted, rename)}))"
            if nm == "alloc_long":
                return f"alloc_long((unsigned int)({self._emit_expr(a[0], scope, promoted, rename)}))"
            if nm == "free_f64":
                p0 = self._emit_expr(a[0], scope, promoted, rename)
                l1 = self._emit_expr(a[1], scope, promoted, rename)
                return f"niat_free_f64_ret({p0}, (unsigned int)({l1}))"
            if nm == "free_long":
                p0 = self._emit_expr(a[0], scope, promoted, rename)
                return f"niat_free_long_ret({p0})"
            if nm == "arena_mark":
                return "arena_mark()"
            if nm == "arena_reset":
                m0 = self._emit_expr(a[0], scope, promoted, rename)
                return f"niat_arena_reset_ret((unsigned int)({m0}))"
            if nm == "http_static":
                c0 = self._emit_expr(a[0], scope, promoted, rename)
                r1 = self._emit_to_str(a[1], scope, promoted, rename)
                p2 = self._emit_to_str(a[2], scope, promoted, rename)
                return f"niat_http_send_static((long)({c0}), {r1}, {p2})"
            if nm == "http_file":
                c0 = self._emit_expr(a[0], scope, promoted, rename)
                p1 = self._emit_to_str(a[1], scope, promoted, rename)
                ct2 = self._emit_to_str(a[2], scope, promoted, rename)
                return f"niat_http_send_file((long)({c0}), {p1}, {ct2})"
            if nm == "argumen":
                return f"niat_arg((long)({self._emit_expr(a[0], scope, promoted, rename)}))"
            if nm in ("rapikan", "trim"):
                return f"niat_str_trim({self._emit_to_str(a[0], scope, promoted, rename)})"
            if nm in ("besar", "upper"):
                return f"niat_str_upper({self._emit_to_str(a[0], scope, promoted, rename)})"
            if nm in ("kecil", "lower"):
                return f"niat_str_lower({self._emit_to_str(a[0], scope, promoted, rename)})"
            if nm in ("ganti", "replace"):
                s0 = self._emit_to_str(a[0], scope, promoted, rename)
                s1 = self._emit_to_str(a[1], scope, promoted, rename)
                s2 = self._emit_to_str(a[2], scope, promoted, rename)
                return f"niat_str_replace({s0}, {s1}, {s2})"
            if nm == "cari":
                return f"niat_cari({self._emit_to_str(a[0], scope, promoted, rename)}, {self._emit_to_str(a[1], scope, promoted, rename)})"
            if nm == "angka":
                return f"niat_angka({self._emit_to_str(a[0], scope, promoted, rename)})"
            if nm == "gabung":
                sep = self._emit_to_str(a[1], scope, promoted, rename)
                if isinstance(a[0], A.Call) and a[0].name == "pisah":
                    s0 = self._emit_to_str(a[0].args[0], scope, promoted, rename)
                    s1 = self._emit_to_str(a[0].args[1], scope, promoted, rename)
                    return f"niat_gabung_pisah({s0}, {s1}, {sep})"
                if isinstance(a[0], A.ListLit) and not a[0].items:
                    return '""'
                if isinstance(a[0], A.Var):
                    lname = self._aliases.get(a[0].name, a[0].name)
                    lt = scope.get(lname, "list_str")
                    if lt == "list_empty":
                        return '""'
                    ld, ll = self._list_data(lname), self._list_len(lname)
                    if lt == "list_long":
                        return f"niat_gabung_long({ld}, {ll}, {sep})"
                    if lt == "list_double":
                        return f"niat_gabung_double({ld}, {ll}, {sep})"
                    return f"niat_gabung_str({ld}, {ll}, {sep})"
                raise RuntimeError("Argumen pertama gabung() harus berupa variabel list atau hasil pisah().")
            if nm in ("baca", "read"):
                return f"niat_baca({self._emit_to_str(a[0], scope, promoted, rename)})"
            if nm in ("tanya", "input"):
                return f"niat_tanya({self._emit_to_str(a[0], scope, promoted, rename)})"
            if nm in LEN_BUILTINS:
                if a and isinstance(a[0], A.Var):
                    anm = self._aliases.get(a[0].name, a[0].name)
                    at = scope.get(anm)
                    if at in ("list_long", "list_double", "list_str", "list_empty"):
                        if self.wasm and anm not in getattr(self, "_cur_wasm_rebound_params", set()) and ((not self.safe and anm in self._cur_params) or (anm in self._cur_no_copy and anm not in self._cur_params)):
                            esz = "sizeof(long)" if at == "list_long" else ("sizeof(char*)" if at == "list_str" else "sizeof(double)")
                            return f"niat_wasm_ptr_len((const void*){anm}, (unsigned int){esz})"
                        return self._list_len(anm)
                return f"niat_jumlah({self._emit_to_str(a[0], scope, promoted, rename)})"
            if not self.wasm and nm in self.info.funcs:
                fsig = self.info.funcs[nm]
                call_args = []
                for idx_a, arg in enumerate(a):
                    pt = fsig.param_types[fsig.params[idx_a]] if idx_a < len(fsig.params) else "unknown"
                    if pt in ("list_double", "list_long", "list_str"):
                        uarg = A.Var(name=arg.target, line=arg.line, col=arg.col) if isinstance(arg, (A.Borrow, A.Move)) else arg
                        if isinstance(uarg, A.Var):
                            anm = self._aliases.get(uarg.name, uarg.name)
                            call_args.extend([self._list_data_ptr(anm), self._list_len_ptr(anm), self._list_cap_ptr(anm)])
                        else:
                            from .typecheck import SemanticError
                            raise SemanticError(
                                f"argumen list untuk '{nm}' harus berupa variabel agar panjang & kapasitasnya dapat diteruskan. "
                                "Simpan dulu ke variabel, lalu kirim variabelnya.",
                                expr.line, expr.col, code="E0013",
                            )
                    elif pt == "dict":
                        uarg = A.Var(name=arg.target, line=arg.line, col=arg.col) if isinstance(arg, (A.Borrow, A.Move)) else arg
                        if isinstance(uarg, A.Var):
                            anm = self._aliases.get(uarg.name, uarg.name)
                            call_args.append(self._dict_ptr(anm))
                        else:
                            from .typecheck import SemanticError
                            raise SemanticError(
                                f"argumen dict untuk '{nm}' harus berupa variabel. "
                                "Simpan dulu ke variabel, lalu kirim variabelnya.",
                                expr.line, expr.col, code="E0013",
                            )
                    else:
                        ce = self._emit_expr(arg, scope, promoted, rename)
                        if isinstance(arg, (A.Index, A.Call)) and self._expr_type(arg, scope, rename) == "str":
                            ce = f"niat_salin({ce})"
                        call_args.append(ce)
                return f"{nm}({', '.join(call_args)})"
            if self.wasm and self.safe and nm in getattr(self, "_safe_len_funcs", set()):
                fsig = self.info.funcs[nm]
                call_args = []
                for idx_a, arg in enumerate(a):
                    ce = "0" if isinstance(arg, A.ListLit) else self._emit_expr(arg, scope, promoted, rename)
                    call_args.append(ce)
                    if idx_a < len(fsig.params):
                        pt = fsig.param_types[fsig.params[idx_a]]
                        if pt in ("list_double", "list_long", "list_str"):
                            if isinstance(arg, (A.Borrow, A.Move)):
                                arg = A.Var(name=arg.target, line=arg.line, col=arg.col)
                            if isinstance(arg, A.Var):
                                anm = self._aliases.get(arg.name, arg.name)
                                if anm in self._cur_no_copy and anm not in self._cur_params:
                                    esz = "sizeof(double)" if pt == "list_double" else ("sizeof(long)" if pt == "list_long" else "sizeof(char*)")
                                    call_args.append(f"niat_wasm_ptr_len((const void*){anm}, (unsigned int){esz})")
                                else:
                                    call_args.append(f"{anm}_len")
                            else:
                                from .typecheck import SemanticError
                                raise SemanticError(
                                    f"--safe: panjang argumen list untuk '{nm}' tidak diketahui. "
                                    "Simpan dulu ke variabel, lalu kirim variabelnya.",
                                    expr.line, expr.col, code="E0013",
                                )
                return f"_niat_safe_{nm}({', '.join(call_args)})"
            args_c = [self._emit_expr(arg, scope, promoted, rename) for arg in a]
            return f"{nm}({', '.join(args_c)})"
        raise RuntimeError(f"Ekspresi belum didukung oleh AST codegen: {type(expr).__name__}")

    def _detect_fast_loop(
        self, node: A.While, scope: Dict[str, str], promoted: Set[str], rename: Dict[str, str]
    ) -> Tuple[List[str], List[str]]:
        if rename or _has_unsafe_fast_loop_node(node.body):
            return [], []
        cond_vars: Set[str] = set()
        _walk_vars_in_expr(node.cond, cond_vars)
        assigned: Set[str] = set()
        used_in_mod: Set[str] = set()
        _collect_loop_info(node.body, assigned, used_in_mod)

        inv_vars = []
        for v in sorted(scope.keys()):
            if scope[v] != "double" or len(inv_vars) >= 4:
                continue
            if v in cond_vars or v in assigned:
                continue
            if v in used_in_mod:
                inv_vars.append(v)

        if not inv_vars:
            return [], []

        fast_accs = []
        for v in sorted(scope.keys()):
            if scope[v] != "double" or v not in promoted or v in inv_vars or v in cond_vars or len(fast_accs) >= 2:
                continue
            ok = True
            saw = False
            for st in node.body:
                if isinstance(st, A.Assign) and st.name == v:
                    if st.op != "=" or not isinstance(st.value, A.BinOp) or st.value.op != "%":
                        ok = False
                        break
                    rhs_vars: Set[str] = set()
                    _walk_vars_in_expr(st.value, rhs_vars)
                    if any(tok != v and tok not in inv_vars and scope.get(tok) != "long" for tok in rhs_vars):
                        ok = False
                        break
                    saw = True
                elif isinstance(st, A.Assign):
                    rv: Set[str] = set()
                    _walk_vars_in_expr(st.value, rv)
                    if v in rv:
                        ok = False
                        break
            if ok and saw:
                fast_accs.append(v)

        return inv_vars, fast_accs

    def _emit_block(
        self,
        stmts: List[object],
        out: List[str],
        scope: Dict[str, str],
        promoted: Set[str],
        rename: Dict[str, str],
        indent: str,
        ret_type: str,
    ):
        for node in stmts:
            if isinstance(node, A.Lunas):
                self._aliases.pop(node.target, None)
                continue
            if isinstance(node, A.Assign):
                if isinstance(node.value, A.Borrow) and node.op == "=":
                    self._aliases[node.name] = self._aliases.get(node.value.target, node.value.target)
                    continue
                if isinstance(node.value, A.Move) and node.op == "=":
                    src_nm = self._aliases.get(node.value.target, node.value.target)
                    dst_nm = self._aliases.get(node.name, node.name)
                    dt = scope.get(dst_nm, scope.get(src_nm, "long"))
                    if dst_nm != src_nm:
                        if dt in ("list_double", "list_long", "list_str"):
                            if dst_nm in self._cur_list_ptr_params:
                                if src_nm in self._cur_list_ptr_params:
                                    out.append(f"{indent}{dst_nm} = {src_nm}; {dst_nm}_len = {src_nm}_len; {dst_nm}_cap = {src_nm}_cap;")
                                else:
                                    if f"_loc_{dst_nm}" in self._cur_raii_set:
                                        out.append(self._emit_free_var(f"_loc_{dst_nm}", dt, indent))
                                    out.append(f"{indent}_loc_{dst_nm} = {src_nm}; _loc_{dst_nm}_len = {src_nm}_len; _loc_{dst_nm}_cap = {src_nm}_cap;")
                                    out.append(f"{indent}{dst_nm} = &_loc_{dst_nm}; {dst_nm}_len = &_loc_{dst_nm}_len; {dst_nm}_cap = &_loc_{dst_nm}_cap;")
                                    out.append(f"{indent}{src_nm} = NULL; {src_nm}_len = 0; {src_nm}_cap = 0;")
                            elif src_nm in self._cur_list_ptr_params:
                                if dst_nm in self._cur_raii_set:
                                    out.append(self._emit_free_var(dst_nm, dt, indent))
                                out.append(f"{indent}{dst_nm} = *{src_nm}; {dst_nm}_len = *{src_nm}_len; {dst_nm}_cap = *{src_nm}_cap;")
                            elif self.wasm and src_nm in self._cur_params:
                                if dst_nm in self._cur_raii_set:
                                    out.append(self._emit_free_var(dst_nm, dt, indent))
                                sl = f"{src_nm}_len" if self.safe else "0"
                                out.append(f"{indent}{dst_nm} = {src_nm}; {dst_nm}_len = {sl}; {dst_nm}_cap = 0;")
                            else:
                                if dst_nm in self._cur_raii_set:
                                    out.append(self._emit_free_var(dst_nm, dt, indent))
                                out.append(f"{indent}{dst_nm} = {src_nm}; {dst_nm}_len = {src_nm}_len; {dst_nm}_cap = {src_nm}_cap;")
                                out.append(f"{indent}{src_nm} = NULL; {src_nm}_len = 0; {src_nm}_cap = 0;")
                        elif dt == "dict":
                            if dst_nm in self._cur_dict_ptr_params:
                                if src_nm in self._cur_dict_ptr_params:
                                    out.append(f"{indent}{dst_nm} = {src_nm};")
                                else:
                                    if f"_loc_{dst_nm}" in self._cur_raii_set:
                                        out.append(self._emit_free_var(f"_loc_{dst_nm}", "dict", indent))
                                    out.append(f"{indent}_loc_{dst_nm} = {src_nm}; {dst_nm} = &_loc_{dst_nm};")
                                    out.append(f"{indent}{src_nm} = niat_dict_new();")
                            elif src_nm in self._cur_dict_ptr_params:
                                if dst_nm in self._cur_raii_set:
                                    out.append(self._emit_free_var(dst_nm, "dict", indent))
                                out.append(f"{indent}{dst_nm} = *{src_nm};")
                            else:
                                if dst_nm in self._cur_raii_set:
                                    out.append(self._emit_free_var(dst_nm, "dict", indent))
                                out.append(f"{indent}{dst_nm} = {src_nm};")
                                out.append(f"{indent}{src_nm} = niat_dict_new();")
                        else:
                            out.append(f"{indent}{dst_nm} = {src_nm};")
                    continue
                name = self._aliases.get(node.name, node.name)
                lhs = rename.get(name, name)
                t = "long" if name in rename else scope.get(name, "long")
                if isinstance(node.value, A.ListLit) and node.op == "=":
                    elem_c = {"list_str": "char*", "list_long": "long"}.get(t, "double")
                    out.append(f"{indent}{{ {elem_c}* _nl = NULL; long _nl_len = 0; long _nl_cap = 0;")
                    for it in node.value.items:
                        if t == "list_str":
                            out.append(
                                f"{indent}    niat_str_list_push(&_nl, &_nl_len, &_nl_cap, {self._emit_to_str(it, scope, promoted, rename)});"
                            )
                        elif t == "list_long":
                            ve = self._emit_expr(it, scope, promoted, rename)
                            out.append(f"{indent}    niat_long_list_push(&_nl, &_nl_len, &_nl_cap, (long)({ve}));")
                        else:
                            ve = self._emit_expr(it, scope, promoted, rename)
                            if self._expr_type(it, scope, rename) == "str":
                                ve = f"niat_str_to_double({ve})"
                            out.append(f"{indent}    niat_list_push(&_nl, &_nl_len, &_nl_cap, (double)({ve}));")
                    if name in self._cur_list_ptr_params:
                        if f"_loc_{name}" in self._cur_raii_set:
                            out.append(self._emit_free_var(f"_loc_{name}", t, indent + "    "))
                        out.append(f"{indent}    _loc_{name} = _nl; _loc_{name}_len = _nl_len; _loc_{name}_cap = _nl_cap;")
                        out.append(f"{indent}    {name} = &_loc_{name}; {name}_len = &_loc_{name}_len; {name}_cap = &_loc_{name}_cap; }}")
                    elif self.wasm and name in getattr(self, "_cur_wasm_rebound_params", set()):
                        if f"_wloc_{name}" in self._cur_raii_set:
                            out.append(self._emit_free_var(f"_wloc_{name}", t, indent + "    "))
                        out.append(f"{indent}    _wloc_{name} = _nl; _wloc_{name}_len = _nl_len; _wloc_{name}_cap = _nl_cap;")
                        out.append(f"{indent}    {name} = _wloc_{name}; {name}_len = _wloc_{name}_len; {name}_cap = _wloc_{name}_cap; }}")
                    else:
                        if name in self._cur_raii_set and t in ("list_double", "list_long", "list_str"):
                            out.append(self._emit_free_var(name, t, indent + "    "))
                        out.append(f"{indent}    {self._list_data(name)} = _nl; {self._list_len(name)} = _nl_len; {self._list_cap(name)} = _nl_cap; }}")
                elif isinstance(node.value, A.Call) and node.value.name == "pisah" and node.op == "=":
                    s0 = self._emit_to_str(node.value.args[0], scope, promoted, rename)
                    s1 = self._emit_to_str(node.value.args[1], scope, promoted, rename)
                    if name in self._cur_list_ptr_params:
                        out.append(f"{indent}{{ long _npl = 0, _npc = 0; char** _npp = niat_pisah({s0}, {s1}, &_npl, &_npc);")
                        if f"_loc_{name}" in self._cur_raii_set:
                            out.append(self._emit_free_var(f"_loc_{name}", "list_str", indent + "    "))
                        out.append(f"{indent}    _loc_{name} = _npp; _loc_{name}_len = _npl; _loc_{name}_cap = _npc;")
                        out.append(f"{indent}    {name} = &_loc_{name}; {name}_len = &_loc_{name}_len; {name}_cap = &_loc_{name}_cap; }}")
                    elif name in self._cur_raii_set:
                        out.append(f"{indent}{{ long _npl = 0, _npc = 0; char** _npp = niat_pisah({s0}, {s1}, &_npl, &_npc);")
                        out.append(self._emit_free_var(name, "list_str", indent + "    "))
                        out.append(f"{indent}    {name} = _npp; {name}_len = _npl; {name}_cap = _npc; }}")
                    else:
                        out.append(f"{indent}{name} = niat_pisah({s0}, {s1}, &{name}_len, &{name}_cap);")
                elif isinstance(node.value, A.DictLit) and node.op == "=":
                    out.append(f"{indent}{{ NiatDict _nd_tmp = niat_dict_new();")
                    for k, v in node.value.pairs:
                        ke = self._emit_to_str(k, scope, promoted, rename)
                        vt = self._expr_type(v, scope, rename)
                        if vt == "str":
                            out.append(f"{indent}    niat_dict_set_str(&_nd_tmp, {ke}, {self._emit_expr(v, scope, promoted, rename)});")
                        else:
                            out.append(f"{indent}    niat_dict_set_num(&_nd_tmp, {ke}, (double)({self._emit_expr(v, scope, promoted, rename)}));")
                    if name in self._cur_dict_ptr_params:
                        if f"_loc_{name}" in self._cur_raii_set:
                            out.append(self._emit_free_var(f"_loc_{name}", "dict", indent + "    "))
                        out.append(f"{indent}    _loc_{name} = _nd_tmp; {name} = &_loc_{name}; }}")
                    else:
                        if name in self._cur_raii_set:
                            out.append(self._emit_free_var(name, "dict", indent + "    "))
                        out.append(f"{indent}    {name} = _nd_tmp; }}")
                elif node.op == "+=" and t == "str":
                    out.append(f"{indent}{lhs} = niat_concat_ss({lhs}, {self._emit_to_str(node.value, scope, promoted, rename)});")
                elif node.op == "/=":
                    out.append(f"{indent}{lhs} = ((double)({lhs}) / (double)({self._emit_expr(node.value, scope, promoted, rename)}));")
                elif (
                    node.op == "="
                    and isinstance(node.value, A.Var)
                    and t in _RAII_HEAP_TYPES
                    and self._aliases.get(node.value.name, node.value.name) not in self._cur_no_copy
                ):
                    src_nm = self._aliases.get(node.value.name, node.value.name)
                    if name != src_nm:
                        if t in ("list_double", "list_long", "list_str"):
                            elem_c = {"list_str": "char*", "list_long": "long"}.get(t, "double")
                            sd, sl = self._list_data(src_nm), self._list_len(src_nm)
                            out.append(f"{indent}{{ {elem_c}* _nc = NULL; long _nc_len = 0; long _nc_cap = 0;")
                            if t == "list_str":
                                out.append(f"{indent}    for (long _nci = 0; _nci < {sl}; _nci++) niat_str_list_push(&_nc, &_nc_len, &_nc_cap, {sd}[_nci]);")
                            elif t == "list_long":
                                out.append(f"{indent}    for (long _nci = 0; _nci < {sl}; _nci++) niat_long_list_push(&_nc, &_nc_len, &_nc_cap, (long)({sd}[_nci]));")
                            else:
                                out.append(f"{indent}    for (long _nci = 0; _nci < {sl}; _nci++) niat_list_push(&_nc, &_nc_len, &_nc_cap, (double)({sd}[_nci]));")
                            if name in self._cur_list_ptr_params:
                                if f"_loc_{name}" in self._cur_raii_set:
                                    out.append(self._emit_free_var(f"_loc_{name}", t, indent + "    "))
                                out.append(f"{indent}    _loc_{name} = _nc; _loc_{name}_len = _nc_len; _loc_{name}_cap = _nc_cap;")
                                out.append(f"{indent}    {name} = &_loc_{name}; {name}_len = &_loc_{name}_len; {name}_cap = &_loc_{name}_cap; }}")
                            elif self.wasm and name in getattr(self, "_cur_wasm_rebound_params", set()):
                                if f"_wloc_{name}" in self._cur_raii_set:
                                    out.append(self._emit_free_var(f"_wloc_{name}", t, indent + "    "))
                                out.append(f"{indent}    _wloc_{name} = _nc; _wloc_{name}_len = _nc_len; _wloc_{name}_cap = _nc_cap;")
                                out.append(f"{indent}    {name} = _wloc_{name}; {name}_len = _wloc_{name}_len; {name}_cap = _wloc_{name}_cap; }}")
                            else:
                                if name in self._cur_raii_set:
                                    out.append(self._emit_free_var(name, t, indent + "    "))
                                out.append(f"{indent}    {self._list_data(name)} = _nc; {self._list_len(name)} = _nc_len; {self._list_cap(name)} = _nc_cap; }}")
                        elif t == "dict":
                            out.append(f"{indent}{{ NiatDict _nd_cp = niat_dict_clone({self._dict_ptr(src_nm)});")
                            if name in self._cur_dict_ptr_params:
                                if f"_loc_{name}" in self._cur_raii_set:
                                    out.append(self._emit_free_var(f"_loc_{name}", "dict", indent + "    "))
                                out.append(f"{indent}    _loc_{name} = _nd_cp; {name} = &_loc_{name}; }}")
                            else:
                                if name in self._cur_raii_set:
                                    out.append(self._emit_free_var(name, "dict", indent + "    "))
                                out.append(f"{indent}    {name} = _nd_cp; }}")
                else:
                    ve = self._emit_expr(node.value, scope, promoted, rename)
                    pinjaman = isinstance(node.value, (A.Var, A.Index, A.Call))
                    if not self.wasm and node.op == "=" and t == "str" and pinjaman:
                        ve = f"niat_salin({ve})"
                    out.append(f"{indent}{lhs} {node.op} {ve};")

            elif isinstance(node, A.IndexAssign):
                tt = self._expr_type(node.target, scope, rename)
                te = self._emit_expr(node.target, scope, promoted, rename)
                ie = self._emit_expr(node.index, scope, promoted, rename)
                ve = self._emit_expr(node.value, scope, promoted, rename)
                if tt == "dict":
                    dp = self._dict_ptr(te)
                    it = self._expr_type(node.index, scope, rename)
                    vt = self._expr_type(node.value, scope, rename)
                    if vt != "str" and it not in ("str", "double"):
                        out.append(f"{indent}niat_dict_set_int_num({dp}, (long)({ie}), (double)({ve}));")
                    else:
                        ke = self._emit_to_str(node.index, scope, promoted, rename)
                        if vt == "str":
                            out.append(f"{indent}niat_dict_set_str({dp}, {ke}, {ve});")
                        else:
                            out.append(f"{indent}niat_dict_set_num({dp}, {ke}, (double)({ve}));")
                else:
                    if self.safe and tt in ("list_double", "list_long", "list_str") and isinstance(node.target, A.Var) and self._aliases.get(node.target.name, node.target.name) not in rename:
                        ln = getattr(node, "line", 0)
                        anm = self._aliases.get(node.target.name, node.target.name)
                        slot = f"{te}[niat_bounds_check((long)({ie}), {self._list_len(anm)}, {ln})]"
                    else:
                        slot = f"{te}[(long)({ie})]"
                    if not self.wasm and tt == "list_str" and node.op in ("=", "+="):
                        fn = "niat_str_set" if node.op == "=" else "niat_str_tambah"
                        out.append(f"{indent}{fn}(&{slot}, {self._emit_to_str(node.value, scope, promoted, rename)});")
                    else:
                        out.append(f"{indent}{slot} {node.op} {ve};")

            elif isinstance(node, A.Append):
                if isinstance(node.target, A.Var):
                    lname = self._aliases.get(node.target.name, node.target.name)
                    lt = scope.get(lname, "list_double")
                    ldp, llp, lcp = self._list_data_ptr(lname), self._list_len_ptr(lname), self._list_cap_ptr(lname)
                    if lt == "list_str":
                        ve = self._emit_to_str(node.value, scope, promoted, rename)
                        out.append(f"{indent}niat_str_list_push({ldp}, {llp}, {lcp}, {ve});")
                    elif lt == "list_long":
                        ve = self._emit_expr(node.value, scope, promoted, rename)
                        out.append(f"{indent}niat_long_list_push({ldp}, {llp}, {lcp}, (long)({ve}));")
                    else:
                        ve = self._emit_expr(node.value, scope, promoted, rename)
                        if self._expr_type(node.value, scope, rename) == "str":
                            ve = f"niat_str_to_double({ve})"
                        out.append(f"{indent}niat_list_push({ldp}, {llp}, {lcp}, (double)({ve}));")

            elif isinstance(node, A.Print):
                if not node.args:
                    out.append(f'{indent}puts("");')
                elif len(node.args) == 1 and isinstance(node.args[0], A.StringLit) and re.search(r"\{\w+\}", node.args[0].value):
                    fmt, args = self._fmt_to_printf(node.args[0].value, scope, promoted, rename)
                    if args:
                        out.append(f'{indent}printf("{fmt}\\n", {", ".join(args)});')
                    else:
                        out.append(f'{indent}printf("{fmt}\\n");')
                else:
                    fmts = []
                    args = []
                    for arg in node.args:
                        t = self._expr_type(arg, scope, rename)
                        ce = self._emit_expr(arg, scope, promoted, rename)
                        if isinstance(arg, A.UnaryOp) and arg.op == "-" and t == "str":
                            fmts.append("%s")
                            args.append(f"niat_str_auto((double)({ce}))")
                        elif t == "str":
                            fmts.append("%s")
                            args.append(ce)
                        elif t == "double":
                            if isinstance(arg, A.Var) and arg.name in promoted and arg.name not in rename:
                                fmts.append("%s")
                                args.append(f"niat_str_auto({ce})")
                            else:
                                fmts.append("%s")
                                args.append(f"niat_str_auto((double)({ce}))")
                        else:
                            fmts.append("%ld")
                            args.append(f"(long)({ce})")
                    out.append(f'{indent}printf("{" ".join(fmts)}\\n", {", ".join(args)});')

            elif isinstance(node, A.Save):
                pe = self._emit_to_str(node.path, scope, promoted, rename)
                if isinstance(node.value, A.StringLit) and re.search(r"\{\w+\}", node.value.value):
                    buf = self.next_id("sb")
                    fmt, args = self._fmt_to_printf(node.value.value, scope, promoted, rename)
                    out.append(f"{indent}{{")
                    out.append(f"{indent}    char {buf}[4096];")
                    out.append(f'{indent}    snprintf({buf}, sizeof({buf}), "{fmt}", {", ".join(args)});')
                    out.append(f"{indent}    niat_simpan({pe}, {buf});")
                    out.append(f"{indent}}}")
                else:
                    ve = self._emit_to_str(node.value, scope, promoted, rename)
                    out.append(f"{indent}niat_simpan({pe}, {ve});")

            elif isinstance(node, A.Exec):
                out.append(f"{indent}niat_exec_cmd({self._emit_to_str(node.cmd, scope, promoted, rename)});")

            elif isinstance(node, A.Return):
                if not self._cur_raii_vars:
                    if node.value is None:
                        out.append(f"{indent}return;")
                    elif ret_type == "str":
                        rv = self._emit_to_str(node.value, scope, promoted, rename)
                        if not self.wasm and isinstance(node.value, A.Index):
                            rv = f"niat_salin({rv})"
                        out.append(f"{indent}return {rv};")
                    elif ret_type == "double":
                        out.append(f"{indent}return (double)({self._emit_expr(node.value, scope, promoted, rename)});")
                    else:
                        out.append(f"{indent}return (long)({self._emit_expr(node.value, scope, promoted, rename)});")
                else:
                    if node.value is None:
                        out.extend(self._emit_raii_frees(indent))
                        out.append(f"{indent}return;")
                    elif ret_type == "str":
                        rv = self._emit_to_str(node.value, scope, promoted, rename)
                        has_str_container = any(t in ("list_str", "dict") for _, t in self._cur_raii_vars)
                        out.append(f"{indent}{{ char* _niat_ret_raw = {rv};")
                        if has_str_container and not self.wasm:
                            out.append(f'{indent}    char* _niat_ret = (_niat_ret_raw && _niat_ret_raw[0]) ? strdup(_niat_ret_raw) : "";')
                        else:
                            out.append(f"{indent}    char* _niat_ret = _niat_ret_raw;")
                        out.extend(self._emit_raii_frees(indent + "    "))
                        out.append(f"{indent}    return _niat_ret; }}")
                    elif ret_type == "double":
                        rv = self._emit_expr(node.value, scope, promoted, rename)
                        out.append(f"{indent}{{ double _niat_ret = (double)({rv});")
                        out.extend(self._emit_raii_frees(indent + "    "))
                        out.append(f"{indent}    return _niat_ret; }}")
                    else:
                        rv = self._emit_expr(node.value, scope, promoted, rename)
                        out.append(f"{indent}{{ long _niat_ret = (long)({rv});")
                        out.extend(self._emit_raii_frees(indent + "    "))
                        out.append(f"{indent}    return _niat_ret; }}")

            elif isinstance(node, A.If):
                out.append(f"{indent}if ({self._emit_expr(node.cond, scope, promoted, rename)}) {{")
                self._emit_block(node.body, out, scope, promoted, rename, indent + "    ", ret_type)
                for ec, eb in node.elifs:
                    out.append(f"{indent}}} else if ({self._emit_expr(ec, scope, promoted, rename)}) {{")
                    self._emit_block(eb, out, scope, promoted, rename, indent + "    ", ret_type)
                if node.else_body:
                    out.append(f"{indent}}} else {{")
                    self._emit_block(node.else_body, out, scope, promoted, rename, indent + "    ", ret_type)
                out.append(f"{indent}}}")

            elif isinstance(node, A.While):
                inv_vars, fast_accs = self._detect_fast_loop(node, scope, promoted, rename)
                cond_c = self._emit_expr(node.cond, scope, promoted, rename)
                if inv_vars:
                    all_chk = inv_vars + fast_accs
                    chk_expr = " && ".join(
                        f"({v} >= -9007199254740992.0 && {v} <= 9007199254740992.0 && {v} == (double)(long){v})"
                        for v in all_chk
                    )
                    out.append(f"{indent}if ({chk_expr}) {{")
                    fast_ren = dict(rename)
                    fast_scope = dict(scope)
                    for v in all_chk:
                        lv = f"_li_{v}"
                        out.append(f"{indent}    long {lv} = (long){v};")
                        fast_ren[v] = lv
                        fast_scope[v] = "long"
                    out.append(f"{indent}    while ({cond_c}) {{")
                    self._emit_block(node.body, out, fast_scope, promoted, fast_ren, indent + "        ", ret_type)
                    out.append(f"{indent}    }}")
                    for v in fast_accs:
                        out.append(f"{indent}    {v} = (double)_li_{v};")
                    out.append(f"{indent}}} else {{")
                    out.append(f"{indent}    while ({cond_c}) {{")
                    self._emit_block(node.body, out, scope, promoted, rename, indent + "        ", ret_type)
                    out.append(f"{indent}    }}")
                    out.append(f"{indent}}}")
                else:
                    out.append(f"{indent}while ({cond_c}) {{")
                    self._emit_block(node.body, out, scope, promoted, rename, indent + "    ", ret_type)
                    out.append(f"{indent}}}")

            elif isinstance(node, A.Repeat):
                ri = self.next_id("rp")
                ce = self._emit_expr(node.count, scope, promoted, rename)
                out.append(f"{indent}for (long {ri} = 0; {ri} < (long)({ce}); {ri}++) {{")
                self._emit_block(node.body, out, scope, promoted, rename, indent + "    ", ret_type)
                out.append(f"{indent}}}")

            elif isinstance(node, A.ForEach):
                if isinstance(node.iterable, A.Var):
                    lname = self._aliases.get(node.iterable.name, node.iterable.name)
                    lt = scope.get(lname, "list_double")
                    fi = self.next_id("fi")
                    elem_t = "str" if lt == "list_str" else ("long" if lt == "list_long" else "double")
                    elem_c = "char*" if elem_t == "str" else ("long" if elem_t == "long" else "double")
                    out.append(f"{indent}for (long {fi} = 0; {fi} < {self._list_len(lname)}; {fi}++) {{")
                    elem = f"{self._list_data(lname)}[{fi}]"
                    if not self.wasm and elem_t == "str" and _menulis(node.body, lname):
                        elem = f"niat_salin({elem})"
                    out.append(f"{indent}    {elem_c} {node.var} = {elem};")
                    loop_scope = dict(scope)
                    loop_scope[node.var] = elem_t
                    loop_ren = {k: v for k, v in rename.items() if k != node.var}
                    self._emit_block(node.body, out, loop_scope, promoted, loop_ren, indent + "    ", ret_type)
                    out.append(f"{indent}}}")

            elif isinstance(node, A.TryCatch):
                out.append(f"{indent}_niat_in_try = 1;")
                out.append(f"{indent}if (setjmp(_niat_jmp) == 0) {{")
                self._emit_block(node.try_body, out, scope, promoted, rename, indent + "    ", ret_type)
                out.append(f"{indent}    _niat_in_try = 0;")
                out.append(f"{indent}}} else {{")
                out.append(f"{indent}    _niat_in_try = 0;")
                self._emit_block(node.catch_body, out, scope, promoted, rename, indent + "    ", ret_type)
                out.append(f"{indent}}}")

            elif isinstance(node, A.Break):
                out.append(f"{indent}break;")
            elif isinstance(node, A.Continue):
                out.append(f"{indent}continue;")
            elif isinstance(node, A.ExprStmt):
                out.append(f"{indent}{self._emit_expr(node.expr, scope, promoted, rename)};")


WASM_RUNTIME_C = '/* Niat freestanding WebAssembly runtime (no libc / no POSIX) */\n#ifndef NULL\n#define NULL ((void*)0)\n#endif\nextern unsigned char __heap_base;\n\ntypedef struct NiatBlock {\n    unsigned int size;\n    unsigned int used;\n    struct NiatBlock* next;\n    unsigned int _pad;\n} NiatBlock;\n\nstatic NiatBlock* _niat_heap_head = (NiatBlock*)0;\nstatic unsigned int _niat_heap_end = 0u;\n\nstatic void* niat_malloc(unsigned int bytes) {\n    if (bytes == 0u || bytes > 0xffff0000u) return (void*)0;\n    unsigned int aligned = (bytes + 7u) & ~7u;\n    if (_niat_heap_end == 0u) {\n        _niat_heap_end = ((unsigned int)(unsigned long)&__heap_base + 7u) & ~7u;\n    }\n    NiatBlock* cur = _niat_heap_head;\n    NiatBlock* prev = (NiatBlock*)0;\n    while (cur) {\n        if (!cur->used) {\n            /* Coalesce blok bebas bersebelahan */\n            while (cur->next && !cur->next->used &&\n                   ((unsigned int)(unsigned long)cur + sizeof(NiatBlock) + cur->size ==\n                    (unsigned int)(unsigned long)cur->next)) {\n                cur->size += sizeof(NiatBlock) + cur->next->size;\n                cur->next = cur->next->next;\n            }\n            if (cur->size >= aligned) {\n                if (cur->size >= aligned + sizeof(NiatBlock) + 16u) {\n                    NiatBlock* split = (NiatBlock*)((unsigned char*)(cur + 1) + aligned);\n                    split->size = cur->size - aligned - sizeof(NiatBlock);\n                    split->used = 0u;\n                    split->next = cur->next;\n                    split->_pad = 0u;\n                    cur->size = aligned;\n                    cur->next = split;\n                }\n                cur->used = 1u;\n                return (void*)(cur + 1);\n            }\n        }\n        prev = cur;\n        cur = cur->next;\n    }\n    unsigned int total = (unsigned int)sizeof(NiatBlock) + aligned;\n    if (total > 0xffffffffu - _niat_heap_end) return (void*)0;\n    unsigned int mem_bytes = (unsigned int)__builtin_wasm_memory_size(0) * 65536u;\n    if (_niat_heap_end + total > mem_bytes) {\n        unsigned int gap = _niat_heap_end + total - mem_bytes;\n        if (gap > 0xffff0000u) return (void*)0;\n        unsigned int need = (gap + 65535u) / 65536u;\n        if ((int)__builtin_wasm_memory_grow(0, need) < 0) return (void*)0;\n    }\n    NiatBlock* blk = (NiatBlock*)(unsigned long)_niat_heap_end;\n    _niat_heap_end += total;\n    blk->size = aligned;\n    blk->used = 1u;\n    blk->next = (NiatBlock*)0;\n    blk->_pad = 0u;\n    if (prev) prev->next = blk;\n    else _niat_heap_head = blk;\n    return (void*)(blk + 1);\n}\n\nstatic void niat_free(void* ptr) {\n    if (!ptr) return;\n    NiatBlock* blk = ((NiatBlock*)ptr) - 1;\n    blk->used = 0u;\n    if (blk->next && !blk->next->used &&\n        ((unsigned int)(unsigned long)blk + sizeof(NiatBlock) + blk->size ==\n         (unsigned int)(unsigned long)blk->next)) {\n        blk->size += sizeof(NiatBlock) + blk->next->size;\n        blk->next = blk->next->next;\n    }\n}\n\ndouble* alloc_f64(unsigned int len) {\n    if (len == 0u || len > (0xffff0000u / 8u)) return (double*)0;\n    double* p = (double*)niat_malloc(len * 8u);\n    if (p) {\n        for (unsigned int i = 0u; i < len; i++) p[i] = 0.0;\n    }\n    return p;\n}\n\nvoid free_f64(double* ptr, unsigned int len) {\n    if (!ptr || len == 0u) return;\n    niat_free((void*)ptr);\n}\n\nstatic long* alloc_long(unsigned int len) {\n    if (len == 0u || len > (0xffff0000u / (unsigned int)sizeof(long))) return (long*)0;\n    long* p = (long*)niat_malloc(len * (unsigned int)sizeof(long));\n    if (p) { for (unsigned int i = 0u; i < len; i++) p[i] = 0L; }\n    return p;\n}\nstatic long niat_free_f64_ret(double* ptr, unsigned int len) {\n    free_f64(ptr, len); return 0L;\n}\nstatic long niat_free_long_ret(long* ptr) {\n    if (ptr) niat_free((void*)ptr); return 0L;\n}\n\nunsigned int arena_mark(void) {\n    if (_niat_heap_end == 0u) {\n        _niat_heap_end = ((unsigned int)(unsigned long)&__heap_base + 7u) & ~7u;\n    }\n    return _niat_heap_end;\n}\nvoid arena_reset(unsigned int mark) {\n    unsigned int base = ((unsigned int)(unsigned long)&__heap_base + 7u) & ~7u;\n    if (mark < base) mark = base;\n    if (mark >= _niat_heap_end) return;\n    mark = (mark + 7u) & ~7u;\n    if (mark >= _niat_heap_end) return;\n    NiatBlock* cur = _niat_heap_head;\n    NiatBlock* prev = (NiatBlock*)0;\n    NiatBlock* prev_prev = (NiatBlock*)0;\n    while (cur && (unsigned int)(unsigned long)cur < mark) {\n        prev_prev = prev;\n        prev = cur;\n        cur = cur->next;\n    }\n    if (prev) {\n        prev->next = (NiatBlock*)0;\n        unsigned int prev_hdr_end = (unsigned int)(unsigned long)prev + (unsigned int)sizeof(NiatBlock);\n        unsigned int prev_end = prev_hdr_end + prev->size;\n        if (prev->used) {\n            if (prev_end > mark) mark = prev_end;\n        } else if (prev_end > mark) {\n            if (mark >= prev_hdr_end) {\n                prev->size = mark - prev_hdr_end;\n            } else {\n                if (prev_prev) prev_prev->next = (NiatBlock*)0;\n                else _niat_heap_head = (NiatBlock*)0;\n                mark = (unsigned int)(unsigned long)prev;\n            }\n        }\n    } else {\n        _niat_heap_head = (NiatBlock*)0;\n    }\n    _niat_heap_end = mark;\n}\nstatic long niat_arena_reset_ret(unsigned int mark) {\n    arena_reset(mark); return 0L;\n}\n\nstatic double fmin(double a, double b) { return a < b ? a : b; }\nstatic double fmax(double a, double b) { return a > b ? a : b; }\nstatic double fabs(double x) { return x < 0.0 ? -x : x; }\nstatic double sqrt(double x) { return __builtin_sqrt(x); }\nstatic double hypot(double x, double y) {\n    double ax = fabs(x), ay = fabs(y);\n    int inf_x = (ax == ax) && ((ax - ax) != 0.0);\n    int inf_y = (ay == ay) && ((ay - ay) != 0.0);\n    if (inf_x || inf_y) return inf_x ? ax : ay;\n    if (ax != ax || ay != ay) return ax + ay;\n    if (ax < ay) { double t = ax; ax = ay; ay = t; }\n    if (ax == 0.0) return 0.0;\n    double r = ay / ax;\n    return ax * sqrt(1.0 + r * r);\n}\nstatic double round(double x) {\n    return (x >= 0.0) ? __builtin_floor(x + 0.5) : __builtin_ceil(x - 0.5);\n}\nstatic double niat_sin_poly(double r) {\n    double r2 = r * r;\n    return r * (1.0 + r2 * (-1.0/6.0 + r2 * (1.0/120.0 + r2 * (-1.0/5040.0\n        + r2 * (1.0/362880.0 + r2 * (-1.0/39916800.0\n        + r2 * (1.0/6227020800.0 - r2 * (1.0/1307674368000.0))))))));\n}\nstatic double niat_cos_poly(double r) {\n    double r2 = r * r;\n    return 1.0 + r2 * (-0.5 + r2 * (1.0/24.0 + r2 * (-1.0/720.0\n        + r2 * (1.0/40320.0 + r2 * (-1.0/3628800.0 + r2 * (1.0/479001600.0\n        + r2 * (-1.0/87178291200.0 + r2 * (1.0/20922789888000.0))))))));\n}\nstatic double niat_trig_reduce(double x, int quad_offset) {\n    if (x - x != 0.0) return 0.0 / 0.0;\n    const double INV_PI_2 = 0.63661977236758134308;\n    const double PI_2_1   = 0x1.921e000000000p+0;\n    const double PI_2_2   = 0x1.b544000000000p-16;\n    const double PI_2_3   = 0x1.0b46000000000p-34;\n    const double PI_2_4   = 0x1.1a62633145c07p-54;\n    double kf = __builtin_rint(x * INV_PI_2);\n    double qf = kf - 4.0 * __builtin_floor(kf * 0.25);\n    double r = (((x - kf * PI_2_1) - kf * PI_2_2) - kf * PI_2_3) - kf * PI_2_4;\n    int q = ((int)qf + quad_offset) & 3;\n    if (q == 0) return niat_sin_poly(r);\n    if (q == 1) return niat_cos_poly(r);\n    if (q == 2) return -niat_sin_poly(r);\n    return -niat_cos_poly(r);\n}\nstatic double sin(double x) { return niat_trig_reduce(x, 0); }\nstatic double cos(double x) { return niat_trig_reduce(x, 1); }\nstatic double niat_atan_unit(double z) {\n    const double SQRT3 = 1.73205080756887729353;\n    const double TAN_PI_12 = 0.26794919243112270647;\n    const double PI_6 = 0.52359877559829887308;\n    int shifted = 0;\n    double t = z;\n    if (z > TAN_PI_12) {\n        t = (z * SQRT3 - 1.0) / (z + SQRT3);\n        shifted = 1;\n    }\n    double t2 = t * t;\n    double res = t * (1.0 + t2 * (-1.0/3.0 + t2 * (1.0/5.0 + t2 * (-1.0/7.0\n        + t2 * (1.0/9.0 + t2 * (-1.0/11.0 + t2 * (1.0/13.0 + t2 * (-1.0/15.0\n        + t2 * (1.0/17.0 + t2 * (-1.0/19.0 + t2 * (1.0/21.0 + t2 * (-1.0/23.0\n        + t2 * (1.0/25.0)))))))))))));\n    return shifted ? (PI_6 + res) : res;\n}\nstatic double atan2(double y, double x) {\n    const double PI = 3.14159265358979323846;\n    const double PI_2 = 1.57079632679489661923;\n    const double PI_4 = 0.78539816339744830962;\n    if (x != x || y != y) return x + y;\n    int inf_x = (x - x) != 0.0;\n    int inf_y = (y - y) != 0.0;\n    if (inf_x || inf_y) {\n        if (inf_x && inf_y) {\n            double a = (x < 0.0) ? (3.0 * PI_4) : PI_4;\n            return (y < 0.0) ? -a : a;\n        }\n        if (inf_y) return (y < 0.0) ? -PI_2 : PI_2;\n        return (x < 0.0) ? ((y < 0.0) ? -PI : PI) : 0.0;\n    }\n    if (x == 0.0) {\n        if (y > 0.0) return PI_2;\n        if (y < 0.0) return -PI_2;\n        return 0.0;\n    }\n    double ax = fabs(x), ay = fabs(y);\n    double a = (ay <= ax) ? niat_atan_unit(ay / ax) : (PI_2 - niat_atan_unit(ax / ay));\n    if (x < 0.0) a = PI - a;\n    return (y < 0.0) ? -a : a;\n}\nstatic double niat_ieee_fmod(double x, double y) {\n    union { double d; unsigned long long u; } ux = { x }, uy = { y };\n    int ex = (int)((ux.u >> 52) & 0x7ffULL);\n    int ey = (int)((uy.u >> 52) & 0x7ffULL);\n    unsigned long long sx = ux.u & (1ULL << 63);\n    unsigned long long my = uy.u & ((1ULL << 52) - 1ULL);\n    if ((uy.u << 1) == 0ULL || ex == 0x7ff || (ey == 0x7ff && my != 0ULL)) {\n        return 0.0 / 0.0;\n    }\n    if ((ux.u << 1) <= (uy.u << 1)) {\n        if ((ux.u << 1) == (uy.u << 1)) return sx ? -0.0 : 0.0;\n        return x;\n    }\n    unsigned long long uxi = ux.u & ((1ULL << 52) - 1ULL);\n    unsigned long long uyi = my;\n    if (ex == 0) {\n        ex = 1;\n        while ((uxi & (1ULL << 52)) == 0ULL) { uxi <<= 1; ex--; }\n    } else {\n        uxi |= (1ULL << 52);\n    }\n    if (ey == 0) {\n        ey = 1;\n        while ((uyi & (1ULL << 52)) == 0ULL) { uyi <<= 1; ey--; }\n    } else {\n        uyi |= (1ULL << 52);\n    }\n    for (; ex > ey; ex--) {\n        if (uxi >= uyi) {\n            uxi -= uyi;\n            if (uxi == 0ULL) return sx ? -0.0 : 0.0;\n        }\n        uxi <<= 1;\n    }\n    if (uxi >= uyi) {\n        uxi -= uyi;\n        if (uxi == 0ULL) return sx ? -0.0 : 0.0;\n    }\n    while ((uxi & (1ULL << 52)) == 0ULL) { uxi <<= 1; ey--; }\n    if (ey > 0) {\n        ux.u = sx | ((unsigned long long)ey << 52) | (uxi & ((1ULL << 52) - 1ULL));\n    } else {\n        int sh = 1 - ey;\n        ux.u = sx | ((sh < 64) ? (uxi >> sh) : 0ULL);\n    }\n    return ux.d;\n}\nstatic double niat_fmod(double a, double b) {\n    double r = niat_ieee_fmod(a, b);\n    if (r != 0.0 && ((r < 0.0) != (b < 0.0))) r += b;\n    return r;\n}\nstatic void niat_list_push(double** arr, long* len, long* cap, double val) {\n    if (*len >= *cap) {\n        long ncap = (*cap == 0L) ? 8L : (*cap * 2L);\n        double* narr = (double*)niat_malloc((unsigned int)ncap * (unsigned int)sizeof(double));\n        if (!narr) __builtin_trap();\n        for (long i = 0L; i < *len; i++) narr[i] = (*arr)[i];\n        if (*arr) niat_free((void*)(*arr));\n        *arr = narr;\n        *cap = ncap;\n    }\n    (*arr)[(*len)++] = val;\n}\nstatic void niat_long_list_push(long** arr, long* len, long* cap, long val) {\n    if (*len >= *cap) {\n        long ncap = (*cap == 0L) ? 8L : (*cap * 2L);\n        long* narr = (long*)niat_malloc((unsigned int)ncap * (unsigned int)sizeof(long));\n        if (!narr) __builtin_trap();\n        for (long i = 0L; i < *len; i++) narr[i] = (*arr)[i];\n        if (*arr) niat_free((void*)(*arr));\n        *arr = narr;\n        *cap = ncap;\n    }\n    (*arr)[(*len)++] = val;\n}\nstatic double niat_waktu_ms(void) { return 0.0; }\nstatic unsigned long long _niat_rng_state = 88172645463325252ULL;\nstatic long niat_acak_seed(long s) {\n    unsigned long long v = (unsigned long long)s;\n    _niat_rng_state = (v == 0ULL) ? 88172645463325252ULL : v;\n    return 0L;\n}\nstatic double niat_acak(void) {\n    unsigned long long x = _niat_rng_state;\n    x ^= x << 13;\n    x ^= x >> 7;\n    x ^= x << 17;\n    _niat_rng_state = x;\n    return (double)(x >> 11) * (1.0 / 9007199254740992.0);\n}\nstatic double niat_clamp(double v, double lo, double hi) {\n    return v < lo ? lo : (v > hi ? hi : v);\n}\nstatic double niat_lerp(double a, double b, double t) {\n    return a + (b - a) * t;\n}\nstatic double niat_smoothstep(double e0, double e1, double x) {\n    if (e1 == e0) return x < e0 ? 0.0 : 1.0;\n    double t = niat_clamp((x - e0) / (e1 - e0), 0.0, 1.0);\n    return t * t * (3.0 - 2.0 * t);\n}\n'

def transpile_ast_to_c(source: str, wasm: bool = False, safe: bool = False) -> str:
    prog = parse(source)
    info = analyze(prog)
    if wasm:
        _tolak_di_wasm(prog)
    code = CCodeGen(prog, info, wasm=wasm, safe=safe).generate()
    if not wasm:
        tanda = "static char* niat_tanya("
        code = code.replace(tanda, _TEKS_C + _MILIK_STR_C + tanda, 1)
    if wasm:
        code = _wasm_math_prelude(prog) + code
    return code


_WASM_MATH = {
"floor": "static double floor(double x) { return __builtin_floor(x); }\n",
"ceil": "static double ceil(double x) { return __builtin_ceil(x); }\n",
"pow": r'''
static double niat_pw_log(double x) {
    union { double d; unsigned long long u; } v = { x };
    int e = 0;
    if (v.u < (1ULL << 52)) { v.d *= 0x1p54; e = -54; }
    e += (int)(v.u >> 52) - 1023;
    v.u = (v.u & ((1ULL << 52) - 1ULL)) | (1023ULL << 52);
    if (v.d > 1.41421356237309504880) { v.d *= 0.5; e++; }
    double s = (v.d - 1.0) / (v.d + 1.0), s2 = s * s, sum = 0.0;
    for (int k = 23; k >= 3; k -= 2) sum = (sum + 1.0 / k) * s2;
    return e * 6.93147180369123816490e-01
        + (2.0 * s + 2.0 * s * sum + e * 1.90821492927058770002e-10);
}
static double niat_pw_exp(double z) {
    if (z > 709.782712893384) return __builtin_inf();
    if (z < -745.2) return 0.0;
    double k = __builtin_rint(z * 1.44269504088896338700);
    double r = (z - k * 6.93147180369123816490e-01) - k * 1.90821492927058770002e-10;
    double p = 1.0;
    for (int i = 14; i >= 1; i--) p = 1.0 + p * r / i;
    int n = (int)k, h = n / 2;
    union { unsigned long long u; double d; } a, b;
    a.u = (unsigned long long)(1023 + h) << 52;
    b.u = (unsigned long long)(1023 + n - h) << 52;
    return p * a.d * b.d;
}
static double pow(double x, double y) {
    if (y == 0.0 || x == 1.0) return 1.0;
    if (x != x || y != y) return x + y;
    double ax = __builtin_fabs(x), ay = __builtin_fabs(y), inf = __builtin_inf();
    if (ay == inf) return ax == 1.0 ? 1.0 : (((ax > 1.0) == (y > 0.0)) ? inf : 0.0);
    int bulat = __builtin_floor(y) == y;
    int ganjil = bulat && __builtin_floor(y * 0.5) != y * 0.5;
    if (x == 0.0 || ax == inf) {
        double m = ((ax == inf) == (y > 0.0)) ? inf : 0.0;
        return ganjil ? __builtin_copysign(m, x) : m;
    }
    if (x < 0.0 && !bulat) return __builtin_nan("");
    if (bulat && ay <= 64.0) {
        double r = 1.0, b = x;
        for (int n = (int)ay; n; n >>= 1) { if (n & 1) r *= b; b *= b; }
        double ar = __builtin_fabs(r);
        if (ar > 1e-300 && ar < 1e300) return y < 0.0 ? 1.0 / r : r;
    }
    double r = niat_pw_exp(y * niat_pw_log(ax));
    return (x < 0.0 && ganjil) ? -r : r;
}
''',
}


def _wasm_math_prelude(prog):
    user, stack = set(), [prog]
    while stack:
        n = stack.pop()
        if isinstance(n, (list, tuple)):
            stack.extend(n)
        elif hasattr(n, "__dict__"):
            if isinstance(n, A.FuncDef):
                user.add(n.name)
            stack.extend(vars(n).values())
    return "".join(c for nama, c in _WASM_MATH.items() if nama not in user)


# Kepemilikan string: isi list_str/dict dimiliki wadahnya, jadi nilai yang keluar harus disalin.
_MILIK_STR_C = r'''static char* niat_salin(const char* s) {
    char* d = strdup(s ? s : "");
    if (!d) exit(1);
    return d;
}

static void niat_str_set(char** slot, const char* v) {
    char* d = niat_salin(v);
    free(*slot);
    *slot = d;
}

static void niat_str_tambah(char** slot, const char* v) {
    size_t la = strlen(*slot), lb = strlen(v);
    char* d = (char*)malloc(la + lb + 1);
    if (!d) exit(1);
    memcpy(d, *slot, la);
    memcpy(d + la, v, lb + 1);
    free(*slot);
    *slot = d;
}

'''

_TEKS_C = r'''static long niat_cari(const char* teks, const char* kata) {
    const char* p = strstr(teks, kata);
    if (!p) return -1L;
    long pos = 0;
    for (const char* q = teks; q < p; q++)
        if (((unsigned char)*q & 0xC0) != 0x80) pos++;
    return pos;
}

static double niat_angka(const char* s) {
    const char* a = s;
    while (isspace((unsigned char)*a)) a++;
    size_t n = strspn(a, "0123456789+-.eE");
    char* akhir = (char*)a;
    double v = n ? strtod(a, &akhir) : 0.0;
    int sah = n && akhir == a + n;
    const char* sisa = a + n;
    while (isspace((unsigned char)*sisa)) sisa++;
    if (!sah || *sisa) {
        if (_niat_in_try) longjmp(_niat_jmp, 1);
        fprintf(stderr, "[Niat Error] '%s' bukan angka.\n", s);
        exit(1);
    }
    return v;
}

static void _niat_pisah_push(char*** arr, long* len, long* cap, const char* val) {
    if (*len >= *cap) {
        *cap = (*cap == 0) ? 8 : (*cap * 2);
        *arr = (char**)realloc(*arr, (size_t)(*cap) * sizeof(char*));
        if (!*arr) exit(1);
    }
    char* dup = strdup(val);
    if (!dup) exit(1);
    (*arr)[(*len)++] = dup;
}

static char** niat_pisah(const char* teks, const char* sep, long* out_len, long* out_cap) {
    char** arr = NULL;
    long len = 0, cap = 0;
    size_t slen = strlen(sep);
    if (slen == 0) {
        const char* p = teks;
        while (*p) {
            size_t clen = 1;
            while (p[clen] && ((unsigned char)p[clen] & 0xC0) == 0x80) clen++;
            char* part = (char*)malloc(clen + 1);
            if (!part) exit(1);
            memcpy(part, p, clen);
            part[clen] = '\0';
            _niat_pisah_push(&arr, &len, &cap, part);
            free(part);
            p += clen;
        }
    } else {
        const char* p = teks;
        const char* f;
        while ((f = strstr(p, sep)) != NULL) {
            size_t plen = (size_t)(f - p);
            char* part = (char*)malloc(plen + 1);
            if (!part) exit(1);
            memcpy(part, p, plen);
            part[plen] = '\0';
            _niat_pisah_push(&arr, &len, &cap, part);
            free(part);
            p = f + slen;
        }
        _niat_pisah_push(&arr, &len, &cap, p);
    }
    *out_len = len;
    *out_cap = cap;
    return arr;
}

static void _niat_buf_append(char** buf, size_t* len, size_t* cap, const char* s, size_t n) {
    if (*len + n + 1 > *cap) {
        size_t nc = (*cap == 0) ? 64 : *cap;
        while (nc < *len + n + 1) nc *= 2;
        *buf = (char*)realloc(*buf, nc);
        if (!*buf) exit(1);
        *cap = nc;
    }
    memcpy(*buf + *len, s, n);
    *len += n;
    (*buf)[*len] = '\0';
}

static char* niat_gabung_str(char** arr, long len, const char* sep) {
    char* out = (char*)malloc(1);
    if (!out) exit(1);
    out[0] = '\0';
    size_t olen = 0, ocap = 1, slen = strlen(sep);
    for (long i = 0; i < len; i++) {
        const char* s = arr[i] ? arr[i] : "";
        _niat_buf_append(&out, &olen, &ocap, s, strlen(s));
        if (i + 1 < len && slen > 0) _niat_buf_append(&out, &olen, &ocap, sep, slen);
    }
    return out;
}

static char* niat_gabung_pisah(const char* teks, const char* psep, const char* gsep) {
    long len = 0, cap = 0;
    char** arr = niat_pisah(teks, psep, &len, &cap);
    char* res = niat_gabung_str(arr, len, gsep);
    for (long i = 0; i < len; i++) free(arr[i]);
    free(arr);
    return res;
}

static char* niat_gabung_long(long* arr, long len, const char* sep) {
    char* out = (char*)malloc(1);
    if (!out) exit(1);
    out[0] = '\0';
    size_t olen = 0, ocap = 1, slen = strlen(sep);
    char tmp[64];
    for (long i = 0; i < len; i++) {
        int n = snprintf(tmp, sizeof(tmp), "%ld", arr[i]);
        _niat_buf_append(&out, &olen, &ocap, tmp, (size_t)n);
        if (i + 1 < len && slen > 0) _niat_buf_append(&out, &olen, &ocap, sep, slen);
    }
    return out;
}

static char* niat_gabung_double(double* arr, long len, const char* sep) {
    char* out = (char*)malloc(1);
    if (!out) exit(1);
    out[0] = '\0';
    size_t olen = 0, ocap = 1, slen = strlen(sep);
    char tmp[64];
    for (long i = 0; i < len; i++) {
        int n = snprintf(tmp, sizeof(tmp), "%.15g", arr[i]);
        if (isfinite(arr[i]) && !strchr(tmp, '.') && !strchr(tmp, 'e') && !strchr(tmp, 'E')) {
            tmp[n++] = '.';
            tmp[n++] = '0';
            tmp[n] = '\0';
        }
        _niat_buf_append(&out, &olen, &ocap, tmp, (size_t)n);
        if (i + 1 < len && slen > 0) _niat_buf_append(&out, &olen, &ocap, sep, slen);
    }
    return out;
}

'''


def _tolak_di_wasm(prog):
    from .typecheck import SemanticError, _walk
    for n in _walk(prog):
        if isinstance(n, A.Call) and n.name in ("cari", "angka", "pisah", "gabung"):
            raise SemanticError(
                f"'{n.name}' belum didukung di target --wasm.",
                getattr(n, "line", 1), getattr(n, "col", 1), code="E0011",
            )
