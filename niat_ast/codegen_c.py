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
            inc = os.path.join(base_dir, m.group(1))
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


class CCodeGen:
    def __init__(self, program: A.Program, info: TypeInfo):
        self.program = program
        self.info = info
        self.tmp_id = 0

    def next_id(self, prefix: str) -> str:
        self.tmp_id += 1
        return f"_{prefix}_{self.tmp_id}"

    def generate(self) -> str:
        runtime = load_c_runtime()
        runtime = runtime + '\n#include <sys/socket.h>\n#include <netinet/in.h>\n#include <unistd.h>\n\nstatic long niat_http_listen(long port) {\n    int srv = socket(AF_INET, SOCK_STREAM, 0);\n    if (srv < 0) return -1;\n    int opt = 1;\n    setsockopt(srv, SOL_SOCKET, SO_REUSEADDR, &opt, sizeof(opt));\n    struct sockaddr_in addr;\n    memset(&addr, 0, sizeof(addr));\n    addr.sin_family = AF_INET;\n    addr.sin_addr.s_addr = htonl(INADDR_ANY);\n    addr.sin_port = htons((uint16_t)port);\n    if (bind(srv, (struct sockaddr *)&addr, sizeof(addr)) < 0) { close(srv); return -1; }\n    if (listen(srv, 16) < 0) { close(srv); return -1; }\n    return (long)srv;\n}\n\nstatic long niat_http_accept(long srv) {\n    int cli = accept((int)srv, NULL, NULL);\n    return (long)cli;\n}\n\nstatic const char *niat_http_path(long cli) {\n    static char buf[4096];\n    static char path[1024];\n    ssize_t n = recv((int)cli, buf, sizeof(buf) - 1, 0);\n    if (n <= 0) return "/";\n    buf[n] = \'\\0\';\n    char *sp1 = strchr(buf, \' \');\n    if (!sp1) return "/";\n    sp1++;\n    char *sp2 = strchr(sp1, \' \');\n    if (!sp2) return "/";\n    size_t len = (size_t)(sp2 - sp1);\n    if (len >= sizeof(path)) len = sizeof(path) - 1;\n    memcpy(path, sp1, len);\n    path[len] = \'\\0\';\n    char *q = strchr(path, \'?\');\n    if (q) *q = \'\\0\';\n    return path;\n}\n\nstatic const char *niat_http_reason(long code) {\n    if (code == 200) return "OK";\n    if (code == 201) return "Created";\n    if (code == 301) return "Moved Permanently";\n    if (code == 302) return "Found";\n    if (code == 400) return "Bad Request";\n    if (code == 403) return "Forbidden";\n    if (code == 404) return "Not Found";\n    if (code == 500) return "Internal Server Error";\n    return "OK";\n}\n\nstatic long niat_http_send_full(long cli, long code, const char *ctype, const char *body, const char *extra_hdr) {\n    char hdr[1024];\n    size_t blen = strlen(body);\n    const char *extra = (extra_hdr && extra_hdr[0] != \'\\0\') ? extra_hdr : "";\n    int need_crlf = (extra[0] != \'\\0\' && extra[strlen(extra) - 1] != \'\\n\');\n    int hlen = snprintf(\n        hdr, sizeof(hdr),\n        "HTTP/1.1 %ld %s\\r\\n"\n        "Content-Type: %s; charset=utf-8\\r\\n"\n        "Content-Length: %zu\\r\\n"\n        "X-Powered-By: Niat\\r\\n"\n        "%s%s"\n        "Connection: close\\r\\n\\r\\n",\n        code, niat_http_reason(code), ctype, blen, extra, need_crlf ? "\\r\\n" : ""\n    );\n    if (hlen > 0) send((int)cli, hdr, (size_t)hlen, 0);\n    if (blen > 0) send((int)cli, body, blen, 0);\n    close((int)cli);\n    return 0;\n}\n\nstatic long niat_http_send(long cli, const char *ctype, const char *body) {\n    return niat_http_send_full(cli, 200, ctype, body, "");\n}\n\nstatic long niat_http_send_file(long cli, const char *filepath, const char *ctype) {\n    FILE *f = fopen(filepath, "rb");\n    if (!f) {\n        return niat_http_send_full(cli, 404, "text/html", "<h1>404 Not Found</h1><p>File tidak ditemukan.</p>", "");\n    }\n    fseek(f, 0, SEEK_END);\n    long sz = ftell(f);\n    fseek(f, 0, SEEK_SET);\n    if (sz < 0) {\n        fclose(f);\n        return niat_http_send_full(cli, 500, "text/plain", "Gagal membaca file", "");\n    }\n    char *data = (char *)malloc((size_t)sz + 1);\n    if (!data) {\n        fclose(f);\n        return niat_http_send_full(cli, 500, "text/plain", "Memori tidak cukup", "");\n    }\n    size_t nr = fread(data, 1, (size_t)sz, f);\n    fclose(f);\n    data[nr] = \'\\0\';\n\n    char hdr[512];\n    int hlen = snprintf(\n        hdr, sizeof(hdr),\n        "HTTP/1.1 200 OK\\r\\n"\n        "Content-Type: %s; charset=utf-8\\r\\n"\n        "Content-Length: %zu\\r\\n"\n        "X-Powered-By: Niat\\r\\n"\n        "Connection: close\\r\\n\\r\\n",\n        ctype, nr\n    );\n    if (hlen > 0) send((int)cli, hdr, (size_t)hlen, 0);\n    if (nr > 0) send((int)cli, data, nr, 0);\n    free(data);\n    close((int)cli);\n    return 0;\n}\n'
        func_chunks: List[str] = []
        main_stmts: List[object] = []
        func_protos: List[str] = []

        for stmt in self.program.body:
            if isinstance(stmt, A.FuncDef):
                sig = self.info.funcs[stmt.name]
                ret_c = c_type_for(sig.ret_type) if sig.has_return else "void"
                psig = ", ".join(f"{c_type_for(sig.param_types[p])} {p}" for p in sig.params)
                func_protos.append(f"static {ret_c} {stmt.name}({psig});")
            else:
                main_stmts.append(stmt)

        for stmt in self.program.body:
            if isinstance(stmt, A.FuncDef):
                sig = self.info.funcs[stmt.name]
                ret_c = c_type_for(sig.ret_type) if sig.has_return else "void"
                psig = ", ".join(f"{c_type_for(sig.param_types[p])} {p}" for p in sig.params)
                body_lines: List[str] = []
                hoisted = self._emit_hoist_decls(sig.local_types, set(sig.params), "    ")
                body_lines.extend(hoisted)
                self._emit_block(
                    stmt.body,
                    body_lines,
                    dict(sig.local_types),
                    sig.promoted_vars,
                    {},
                    "    ",
                    sig.ret_type if sig.has_return else "void",
                )
                func_chunks.append(f"static {ret_c} {stmt.name}({psig}) {{\n" + "\n".join(body_lines) + "\n}\n")

        main_lines: List[str] = [
            "    _niat_argc = argc;",
            "    _niat_argv = argv;",
        ]
        main_lines.extend(self._emit_hoist_decls(self.info.global_types, set(), "    "))
        self._emit_block(
            main_stmts,
            main_lines,
            dict(self.info.global_types),
            self.info.global_promoted,
            {},
            "    ",
            "void",
        )
        main_lines.append("    return 0;")

        parts = [runtime]
        if func_protos:
            parts.append("\n".join(func_protos) + "\n")
        if func_chunks:
            parts.append("\n".join(func_chunks))
        parts.append("int main(int argc, char** argv) {\n" + "\n".join(main_lines) + "\n}\n")
        return "\n".join(parts)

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

    def _expr_type(self, expr, scope: Dict[str, str], rename: Dict[str, str]) -> str:
        if isinstance(expr, A.Var) and expr.name in rename:
            return "long"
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
        t = self._expr_type(expr, scope, rename)
        ce = self._emit_expr(expr, scope, promoted, rename)
        if t == "str":
            return ce
        if t == "double":
            if isinstance(expr, A.Var) and expr.name in promoted and expr.name not in rename:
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
        if isinstance(expr, A.Var):
            if expr.name in rename:
                return rename[expr.name]
            if expr.name == "jumlah_arg":
                return "niat_jumlah_arg()"
            return expr.name
        if isinstance(expr, A.SumList):
            if isinstance(expr.target, A.Var):
                nm = expr.target.name
                return f"((double)niat_jumlah_long_list({nm}, {nm}_len))" if scope.get(nm) == "list_long" else f"niat_jumlah_list({nm}, {nm}_len)"
            raise RuntimeError("jumlah dari hanya mendukung nama variabel list")
        if isinstance(expr, A.UnaryOp):
            oe = self._emit_expr(expr.operand, scope, promoted, rename)
            if expr.op == "not":
                if self._expr_type(expr.operand, scope, rename) == "str":
                    return f"(!(({oe}) && ({oe})[0]))"
                return f"(!({oe}))"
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
                        call = f"niat_dict_has_int(&{te}, (long)({ie}))"
                        return call if expr.op == "!=" else f"(!{call})"
            if expr.op in ("==", "!=", "<", "<=", ">", ">=") and (lt == "str" or rt == "str"):
                le = self._emit_to_str(expr.left, scope, promoted, rename)
                re_ = self._emit_to_str(expr.right, scope, promoted, rename)
                return f"(strcmp({le}, {re_}) {expr.op} 0)"
            if expr.op == "+" and (lt == "str" or rt == "str"):
                le = self._emit_to_str(expr.left, scope, promoted, rename)
                re_ = self._emit_to_str(expr.right, scope, promoted, rename)
                return f"niat_concat_ss({le}, {re_})"
            le = self._emit_expr(expr.left, scope, promoted, rename)
            re_ = self._emit_expr(expr.right, scope, promoted, rename)
            if expr.op == "/":
                return f"((double)({le}) / (double)({re_}))"
            if expr.op == "%":
                if lt == "double" or rt == "double":
                    return f"niat_fmod((double)({le}), (double)({re_}))"
                return f"(((long)({le})) % ((long)({re_})))"
            return f"(({le}) {expr.op} ({re_}))"
        if isinstance(expr, A.Index):
            tt = self._expr_type(expr.target, scope, rename)
            te = self._emit_expr(expr.target, scope, promoted, rename)
            ie = self._emit_expr(expr.index, scope, promoted, rename)
            if tt == "dict":
                it = self._expr_type(expr.index, scope, rename)
                if it not in ("str", "double"):
                    return f"niat_dict_get_int_str(&{te}, (long)({ie}))"
                ke = self._emit_to_str(expr.index, scope, promoted, rename)
                return f"niat_dict_get_str(&{te}, {ke})"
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
            if nm in ("baca", "read"):
                return f"niat_baca({self._emit_to_str(a[0], scope, promoted, rename)})"
            if nm in ("tanya", "input"):
                return f"niat_tanya({self._emit_to_str(a[0], scope, promoted, rename)})"
            if nm in LEN_BUILTINS:
                if a and isinstance(a[0], A.Var) and scope.get(a[0].name) in ("list_long", "list_double", "list_str", "list_empty"):
                    return f"{a[0].name}_len"
                return f"niat_jumlah({self._emit_to_str(a[0], scope, promoted, rename)})"
            c_args = ", ".join(self._emit_expr(arg, scope, promoted, rename) for arg in a)
            return f"{nm}({c_args})"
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
            if isinstance(node, A.Assign):
                name = node.name
                lhs = rename.get(name, name)
                t = "long" if name in rename else scope.get(name, "long")
                if isinstance(node.value, A.ListLit) and node.op == "=":
                    out.append(f"{indent}{name} = NULL; {name}_len = 0; {name}_cap = 0;")
                    for it in node.value.items:
                        if t == "list_str":
                            out.append(
                                f"{indent}niat_str_list_push(&{name}, &{name}_len, &{name}_cap, {self._emit_to_str(it, scope, promoted, rename)});"
                            )
                        elif t == "list_long":
                            ve = self._emit_expr(it, scope, promoted, rename)
                            out.append(f"{indent}niat_long_list_push(&{name}, &{name}_len, &{name}_cap, (long)({ve}));")
                        else:
                            ve = self._emit_expr(it, scope, promoted, rename)
                            if self._expr_type(it, scope, rename) == "str":
                                ve = f"niat_str_to_double({ve})"
                            out.append(f"{indent}niat_list_push(&{name}, &{name}_len, &{name}_cap, (double)({ve}));")
                elif isinstance(node.value, A.DictLit) and node.op == "=":
                    out.append(f"{indent}{name} = niat_dict_new();")
                    for k, v in node.value.pairs:
                        ke = self._emit_to_str(k, scope, promoted, rename)
                        vt = self._expr_type(v, scope, rename)
                        if vt == "str":
                            out.append(f"{indent}niat_dict_set_str(&{name}, {ke}, {self._emit_expr(v, scope, promoted, rename)});")
                        else:
                            out.append(f"{indent}niat_dict_set_num(&{name}, {ke}, (double)({self._emit_expr(v, scope, promoted, rename)}));")
                elif node.op == "+=" and t == "str":
                    out.append(f"{indent}{lhs} = niat_concat_ss({lhs}, {self._emit_to_str(node.value, scope, promoted, rename)});")
                elif node.op == "/=":
                    out.append(f"{indent}{lhs} = ((double)({lhs}) / (double)({self._emit_expr(node.value, scope, promoted, rename)}));")
                else:
                    ve = self._emit_expr(node.value, scope, promoted, rename)
                    out.append(f"{indent}{lhs} {node.op} {ve};")

            elif isinstance(node, A.IndexAssign):
                tt = self._expr_type(node.target, scope, rename)
                te = self._emit_expr(node.target, scope, promoted, rename)
                ie = self._emit_expr(node.index, scope, promoted, rename)
                ve = self._emit_expr(node.value, scope, promoted, rename)
                if tt == "dict":
                    it = self._expr_type(node.index, scope, rename)
                    vt = self._expr_type(node.value, scope, rename)
                    if vt != "str" and it not in ("str", "double"):
                        out.append(f"{indent}niat_dict_set_int_num(&{te}, (long)({ie}), (double)({ve}));")
                    else:
                        ke = self._emit_to_str(node.index, scope, promoted, rename)
                        if vt == "str":
                            out.append(f"{indent}niat_dict_set_str(&{te}, {ke}, {ve});")
                        else:
                            out.append(f"{indent}niat_dict_set_num(&{te}, {ke}, (double)({ve}));")
                else:
                    out.append(f"{indent}{te}[(long)({ie})] {node.op} {ve};")

            elif isinstance(node, A.Append):
                if isinstance(node.target, A.Var):
                    lname = node.target.name
                    lt = scope.get(lname, "list_double")
                    if lt == "list_str":
                        ve = self._emit_to_str(node.value, scope, promoted, rename)
                        out.append(f"{indent}niat_str_list_push(&{lname}, &{lname}_len, &{lname}_cap, {ve});")
                    elif lt == "list_long":
                        ve = self._emit_expr(node.value, scope, promoted, rename)
                        out.append(f"{indent}niat_long_list_push(&{lname}, &{lname}_len, &{lname}_cap, (long)({ve}));")
                    else:
                        ve = self._emit_expr(node.value, scope, promoted, rename)
                        if self._expr_type(node.value, scope, rename) == "str":
                            ve = f"niat_str_to_double({ve})"
                        out.append(f"{indent}niat_list_push(&{lname}, &{lname}_len, &{lname}_cap, (double)({ve}));")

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
                        if t == "str":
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
                if node.value is None:
                    out.append(f"{indent}return;")
                elif ret_type == "str":
                    out.append(f"{indent}return {self._emit_to_str(node.value, scope, promoted, rename)};")
                elif ret_type == "double":
                    out.append(f"{indent}return (double)({self._emit_expr(node.value, scope, promoted, rename)});")
                else:
                    out.append(f"{indent}return (long)({self._emit_expr(node.value, scope, promoted, rename)});")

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
                    lname = node.iterable.name
                    lt = scope.get(lname, "list_double")
                    fi = self.next_id("fi")
                    elem_t = "str" if lt == "list_str" else ("long" if lt == "list_long" else "double")
                    elem_c = "char*" if elem_t == "str" else ("long" if elem_t == "long" else "double")
                    out.append(f"{indent}for (long {fi} = 0; {fi} < {lname}_len; {fi}++) {{")
                    out.append(f"{indent}    {elem_c} {node.var} = {lname}[{fi}];")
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


def transpile_ast_to_c(source: str) -> str:
    prog = parse(source)
    info = analyze(prog)
    return CCodeGen(prog, info).generate()
