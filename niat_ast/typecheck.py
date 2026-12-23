import difflib
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple
from . import ast_nodes as A


NUMERIC_TYPES = {"long", "double"}
LIST_TYPES = {"list_empty", "list_long", "list_double", "list_str"}

STR_BUILTINS = {
    "http_path",
    "rapikan", "trim", "besar", "upper", "kecil", "lower",
    "ganti", "replace", "baca", "read", "tanya", "input", "argumen",
}
LEN_BUILTINS = {"panjang", "len"}
BUILTIN_VARS = {"jumlah_arg"}


class SemanticError(Exception):
    def __init__(self, message: str, line: int = 1, col: int = 1, code: str = "E0003"):
        super().__init__(message)
        self.line = line
        self.col = col
        self.code = code


def join_scalar(t1: str, t2: str) -> str:
    if t1 == "unknown":
        return t2
    if t2 == "unknown":
        return t1
    if t1 == t2:
        return t1
    if t1 in NUMERIC_TYPES and t2 in NUMERIC_TYPES:
        return "double"
    if "str" in (t1, t2):
        return "str"
    return t1


@dataclass
class FuncSig:
    name: str
    params: List[str]
    param_types: Dict[str, str] = field(default_factory=dict)
    ret_type: str = "double"
    has_return: bool = False
    body_has_float: bool = False
    local_types: Dict[str, str] = field(default_factory=dict)
    local_init_types: Dict[str, str] = field(default_factory=dict)
    promoted_vars: Set[str] = field(default_factory=set)
    summed_lists: Set[str] = field(default_factory=set)
    called: bool = False


@dataclass
class TypeInfo:
    global_types: Dict[str, str] = field(default_factory=dict)
    global_init_types: Dict[str, str] = field(default_factory=dict)
    global_promoted: Set[str] = field(default_factory=set)
    global_summed_lists: Set[str] = field(default_factory=set)
    funcs: Dict[str, FuncSig] = field(default_factory=dict)
    foreach_elem_types: Dict[int, str] = field(default_factory=dict)
    top_consts: Dict[str, Tuple[str, str]] = field(default_factory=dict)
    func_assigned_vars: Dict[str, Set[str]] = field(default_factory=dict)
    global_pure_borrows: Set[str] = field(default_factory=set)
    func_pure_borrows: Dict[str, Set[str]] = field(default_factory=dict)


def _subtree_has_float(stmts: List[object]) -> bool:
    for node in stmts:
        if isinstance(node, A.FloatLit):
            return True
        if isinstance(node, A.BinOp):
            if node.op == "/" or _subtree_has_float([node.left, node.right]):
                return True
        elif isinstance(node, A.Assign):
            if node.op == "/=" or _subtree_has_float([node.value]):
                return True
        elif isinstance(node, A.IndexAssign):
            if node.op == "/=" or _subtree_has_float([node.index, node.value]):
                return True
        elif isinstance(node, A.UnaryOp):
            if _subtree_has_float([node.operand]):
                return True
        elif isinstance(node, A.Call):
            if _subtree_has_float(node.args):
                return True
        elif isinstance(node, A.Return):
            if node.value is not None and _subtree_has_float([node.value]):
                return True
        elif isinstance(node, A.If):
            conds = [node.cond] + [c for c, _ in node.elifs]
            bodies = node.body + [s for _, b in node.elifs for s in b] + node.else_body
            if _subtree_has_float(conds) or _subtree_has_float(bodies):
                return True
        elif isinstance(node, A.While):
            if _subtree_has_float([node.cond]) or _subtree_has_float(node.body):
                return True
        elif isinstance(node, A.Repeat):
            if _subtree_has_float([node.count]) or _subtree_has_float(node.body):
                return True
        elif isinstance(node, A.ForEach):
            if _subtree_has_float([node.iterable]) or _subtree_has_float(node.body):
                return True
        elif isinstance(node, A.TryCatch):
            if _subtree_has_float(node.try_body) or _subtree_has_float(node.catch_body):
                return True
        elif isinstance(node, A.Print):
            if _subtree_has_float(node.args):
                return True
        elif isinstance(node, A.Save):
            if _subtree_has_float([node.path, node.value]):
                return True
        elif isinstance(node, A.Append):
            if _subtree_has_float([node.value, node.target]):
                return True
        elif isinstance(node, A.ExprStmt):
            if _subtree_has_float([node.expr]):
                return True
        elif isinstance(node, A.ListLit):
            if _subtree_has_float(node.items):
                return True
    return False


def _subtree_has_return(stmts: List[object]) -> bool:
    for node in stmts:
        if isinstance(node, A.Return):
            return node.value is not None
        if isinstance(node, A.If):
            if _subtree_has_return(node.body) or _subtree_has_return(node.else_body):
                return True
            if any(_subtree_has_return(b) for _, b in node.elifs):
                return True
        elif isinstance(node, (A.While, A.Repeat, A.ForEach)):
            if _subtree_has_return(node.body):
                return True
        elif isinstance(node, A.TryCatch):
            if _subtree_has_return(node.try_body) or _subtree_has_return(node.catch_body):
                return True
    return False


def _collect_summed_lists(stmts: List[object], out: Set[str]):
    for node in stmts:
        if isinstance(node, A.SumList):
            if isinstance(node.target, A.Var):
                out.add(node.target.name)
        elif isinstance(node, A.Assign):
            _collect_summed_lists([node.value], out)
        elif isinstance(node, A.IndexAssign):
            _collect_summed_lists([node.target, node.index, node.value], out)
        elif isinstance(node, A.BinOp):
            _collect_summed_lists([node.left, node.right], out)
        elif isinstance(node, A.UnaryOp):
            _collect_summed_lists([node.operand], out)
        elif isinstance(node, A.Call):
            _collect_summed_lists(node.args, out)
        elif isinstance(node, A.Index):
            _collect_summed_lists([node.target, node.index], out)
        elif isinstance(node, A.Print):
            _collect_summed_lists(node.args, out)
        elif isinstance(node, A.Save):
            _collect_summed_lists([node.path, node.value], out)
        elif isinstance(node, A.Append):
            _collect_summed_lists([node.value, node.target], out)
        elif isinstance(node, A.Return) and node.value is not None:
            _collect_summed_lists([node.value], out)
        elif isinstance(node, A.ExprStmt):
            _collect_summed_lists([node.expr], out)
        elif isinstance(node, A.If):
            _collect_summed_lists([node.cond] + node.body + node.else_body, out)
            for c, b in node.elifs:
                _collect_summed_lists([c] + b, out)
        elif isinstance(node, A.While):
            _collect_summed_lists([node.cond] + node.body, out)
        elif isinstance(node, A.Repeat):
            _collect_summed_lists([node.count] + node.body, out)
        elif isinstance(node, A.ForEach):
            _collect_summed_lists([node.iterable] + node.body, out)
        elif isinstance(node, A.TryCatch):
            _collect_summed_lists(node.try_body + node.catch_body, out)


def _infer_expr_type(expr, scope: Dict[str, str], funcs: Dict[str, FuncSig]) -> str:
    if isinstance(expr, A.IntLit):
        return "long"
    if isinstance(expr, A.FloatLit):
        return "double"
    if isinstance(expr, A.StringLit):
        return "str"
    if isinstance(expr, A.BoolLit):
        return "long"
    if isinstance(expr, A.Var):
        if expr.name == "jumlah_arg":
            return "long"
        return scope.get(expr.name, "unknown")
    if isinstance(expr, (A.Borrow, A.Move)):
        return scope.get(expr.target, "unknown")
    if isinstance(expr, A.SumList):
        return "double"
    if isinstance(expr, A.ListLit):
        if not expr.items:
            return "list_empty"
        el_types = [_infer_expr_type(it, scope, funcs) for it in expr.items]
        if all(t == "str" for t in el_types):
            return "list_str"
        if all(t == "long" for t in el_types):
            return "list_long"
        return "list_double"
    if isinstance(expr, A.DictLit):
        return "dict"
    if isinstance(expr, A.UnaryOp):
        if expr.op == "not":
            return "long"
        return _infer_expr_type(expr.operand, scope, funcs)
    if isinstance(expr, A.BinOp):
        if expr.op in ("==", "!=", "<", "<=", ">", ">=", "and", "or"):
            return "long"
        if expr.op == "/":
            return "double"
        lt = _infer_expr_type(expr.left, scope, funcs)
        rt = _infer_expr_type(expr.right, scope, funcs)
        if expr.op == "+":
            _l_di = isinstance(expr.left, A.Index) and _infer_expr_type(expr.left.target, scope, funcs) == "dict"
            _r_di = isinstance(expr.right, A.Index) and _infer_expr_type(expr.right.target, scope, funcs) == "dict"
            if (lt in NUMERIC_TYPES and _r_di) or (rt in NUMERIC_TYPES and _l_di):
                return "double"
            if lt == "str" or rt == "str":
                return "str"
            if lt == "double" or rt == "double":
                return "double"
            if lt == "unknown" or rt == "unknown":
                return "unknown"
            return "long"
        if expr.op in ("-", "*", "%"):
            if lt in ("double", "str") or rt in ("double", "str"):
                return "double"
            if lt == "unknown" or rt == "unknown":
                return "unknown"
            return "long"
    if isinstance(expr, A.Index):
        tt = _infer_expr_type(expr.target, scope, funcs)
        if tt == "dict":
            return "str"
        if tt == "list_str":
            return "str"
        if tt == "list_long":
            return "long"
        if tt == "list_double":
            return "double"
        return "unknown"
    if isinstance(expr, A.Call):
        if expr.name == "pisah":
            return "list_str"
        if expr.name in STR_BUILTINS or expr.name == "gabung":
            return "str"
        if expr.name in ("waktu_ms", "sin", "cos", "round", "hypot", "fmin", "fmax", "atan2", "sqrt", "fabs", "floor", "ceil", "pow", "angka", "acak", "clamp", "lerp", "smoothstep"):
            return "double"
        if expr.name == "alloc_f64":
            return "list_double"
        if expr.name == "alloc_long":
            return "list_long"
        if expr.name in ("free_f64", "free_long", "int_of", "acak_seed"):
            return "long"
        if expr.name in LEN_BUILTINS or expr.name in ("cari", "http_listen", "http_dengar", "http_accept", "http_terima", "http_html", "http_json", "http_status", "http_header", "http_404", "http_file", "http_static"):
            return "long"
        sig = funcs.get(expr.name)
        if sig and sig.has_return:
            return sig.ret_type
        return "unknown"
    return "unknown"


def _infer_param_str_usage(body: List[object], params: Set[str], str_params: Set[str]):
    for node in body:
        if isinstance(node, A.BinOp):
            if node.op in ("==", "!=", "+"):
                if isinstance(node.left, A.Var) and node.left.name in params and isinstance(node.right, A.StringLit):
                    str_params.add(node.left.name)
                if isinstance(node.right, A.Var) and node.right.name in params and isinstance(node.left, A.StringLit):
                    str_params.add(node.right.name)
            _infer_param_str_usage([node.left, node.right], params, str_params)
        elif isinstance(node, A.Call):
            if node.name in STR_BUILTINS | {"cari", "angka", "pisah"}:
                for arg in node.args[:2 if node.name in ("cari", "pisah") else 1]:
                    if isinstance(arg, A.Var) and arg.name in params:
                        str_params.add(arg.name)
            if node.name == "gabung" and len(node.args) >= 2:
                if isinstance(node.args[1], A.Var) and node.args[1].name in params:
                    str_params.add(node.args[1].name)
            _infer_param_str_usage(node.args, params, str_params)
        elif isinstance(node, A.Assign):
            _infer_param_str_usage([node.value], params, str_params)
        elif isinstance(node, A.Return) and node.value is not None:
            _infer_param_str_usage([node.value], params, str_params)
        elif isinstance(node, A.If):
            _infer_param_str_usage([node.cond] + node.body + node.else_body, params, str_params)
            for c, b in node.elifs:
                _infer_param_str_usage([c] + b, params, str_params)
        elif isinstance(node, A.While):
            _infer_param_str_usage([node.cond] + node.body, params, str_params)
        elif isinstance(node, A.Repeat):
            _infer_param_str_usage([node.count] + node.body, params, str_params)
        elif isinstance(node, A.ForEach):
            _infer_param_str_usage([node.iterable] + node.body, params, str_params)
        elif isinstance(node, A.TryCatch):
            _infer_param_str_usage(node.try_body + node.catch_body, params, str_params)
        elif isinstance(node, A.Print):
            _infer_param_str_usage(node.args, params, str_params)
        elif isinstance(node, A.Save):
            _infer_param_str_usage([node.path, node.value], params, str_params)
        elif isinstance(node, A.Append):
            _infer_param_str_usage([node.value, node.target], params, str_params)
        elif isinstance(node, A.ExprStmt):
            _infer_param_str_usage([node.expr], params, str_params)


def _infer_param_list_usage(body: List[object], params: Set[str], list_params: Set[str]):
    for node in body:
        if isinstance(node, (A.Index, A.IndexAssign)):
            if isinstance(node.target, A.Var) and node.target.name in params:
                list_params.add(node.target.name)
            sub = [node.target, node.index]
            if isinstance(node, A.IndexAssign):
                sub.append(node.value)
            _infer_param_list_usage(sub, params, list_params)
        elif isinstance(node, A.SumList):
            if isinstance(node.target, A.Var) and node.target.name in params:
                list_params.add(node.target.name)
            _infer_param_list_usage([node.target], params, list_params)
        elif isinstance(node, A.Append):
            if isinstance(node.target, A.Var) and node.target.name in params:
                list_params.add(node.target.name)
            _infer_param_list_usage([node.value, node.target], params, list_params)
        elif isinstance(node, A.BinOp):
            _infer_param_list_usage([node.left, node.right], params, list_params)
        elif isinstance(node, A.UnaryOp):
            _infer_param_list_usage([node.operand], params, list_params)
        elif isinstance(node, A.Call):
            if node.name in LEN_BUILTINS and node.args:
                _a0 = node.args[0]
                if isinstance(_a0, (A.Borrow, A.Move)):
                    _anm = _a0.target
                elif isinstance(_a0, A.Var):
                    _anm = _a0.name
                else:
                    _anm = None
                if _anm in params:
                    list_params.add(_anm)
            _infer_param_list_usage(node.args, params, list_params)
        elif isinstance(node, A.Assign):
            _infer_param_list_usage([node.value], params, list_params)
        elif isinstance(node, A.Return) and node.value is not None:
            _infer_param_list_usage([node.value], params, list_params)
        elif isinstance(node, A.If):
            _infer_param_list_usage([node.cond] + node.body + node.else_body, params, list_params)
            for c, b in node.elifs:
                _infer_param_list_usage([c] + b, params, list_params)
        elif isinstance(node, A.While):
            _infer_param_list_usage([node.cond] + node.body, params, list_params)
        elif isinstance(node, A.Repeat):
            _infer_param_list_usage([node.count] + node.body, params, list_params)
        elif isinstance(node, A.ForEach):
            _infer_param_list_usage([node.iterable] + node.body, params, list_params)
        elif isinstance(node, A.TryCatch):
            _infer_param_list_usage(node.try_body + node.catch_body, params, list_params)
        elif isinstance(node, A.Print):
            _infer_param_list_usage(node.args, params, list_params)
        elif isinstance(node, A.Save):
            _infer_param_list_usage([node.path, node.value], params, list_params)
        elif isinstance(node, A.ExprStmt):
            _infer_param_list_usage([node.expr], params, list_params)


def _collect_assigned_and_mutated(stmts: List[object], assign_counts: Dict[str, int], mutated: Set[str]):
    def scan_expr(e):
        if e is None:
            return
        if isinstance(e, A.Move):
            mutated.add(e.target)
        elif isinstance(e, A.Borrow):
            mutated.add(e.target)
        elif isinstance(e, A.BinOp):
            scan_expr(e.left)
            scan_expr(e.right)
        elif isinstance(e, A.UnaryOp):
            scan_expr(e.operand)
        elif isinstance(e, A.Index):
            scan_expr(e.target)
            scan_expr(e.index)
        elif isinstance(e, A.Call):
            for a in e.args:
                scan_expr(a)
        elif isinstance(e, A.ListLit):
            for it in e.items:
                scan_expr(it)
        elif isinstance(e, A.DictLit):
            for k, v in e.pairs:
                scan_expr(k)
                scan_expr(v)

    for node in stmts:
        if isinstance(node, A.Assign):
            assign_counts[node.name] = assign_counts.get(node.name, 0) + 1
            if node.op != "=":
                mutated.add(node.name)
            scan_expr(node.value)
        elif isinstance(node, A.IndexAssign):
            scan_expr(node.target)
            scan_expr(node.index)
            scan_expr(node.value)
        elif isinstance(node, A.Append):
            scan_expr(node.target)
            scan_expr(node.value)
        elif isinstance(node, A.Print):
            for a in node.args:
                scan_expr(a)
        elif isinstance(node, A.Save):
            scan_expr(node.path)
            scan_expr(node.value)
        elif isinstance(node, A.Exec):
            scan_expr(node.cmd)
        elif isinstance(node, A.ExprStmt):
            scan_expr(node.expr)
        elif isinstance(node, A.Return):
            scan_expr(node.value)
        elif isinstance(node, A.If):
            scan_expr(node.cond)
            _collect_assigned_and_mutated(node.body, assign_counts, mutated)
            for c, b in getattr(node, "elif_branches", []):
                scan_expr(c)
                _collect_assigned_and_mutated(b, assign_counts, mutated)
            _collect_assigned_and_mutated(node.else_body, assign_counts, mutated)
        elif isinstance(node, A.While):
            scan_expr(node.cond)
            _collect_assigned_and_mutated(node.body, assign_counts, mutated)
        elif isinstance(node, A.Repeat):
            scan_expr(node.count)
            _collect_assigned_and_mutated(node.body, assign_counts, mutated)
        elif isinstance(node, A.ForEach):
            scan_expr(node.iterable)
            mutated.add(node.var)
            _collect_assigned_and_mutated(node.body, assign_counts, mutated)
        elif isinstance(node, A.TryCatch):
            _collect_assigned_and_mutated(node.try_body, assign_counts, mutated)
            if node.err_var:
                mutated.add(node.err_var)
            _collect_assigned_and_mutated(node.catch_body, assign_counts, mutated)


def _extract_numeric_const(expr) -> Optional[Tuple[str, str]]:
    if isinstance(expr, A.IntLit):
        return ("long", f"{expr.value}L")
    if isinstance(expr, A.FloatLit):
        return ("double", expr.raw)
    if isinstance(expr, A.UnaryOp) and expr.op in ("-", "+"):
        sign = "-" if expr.op == "-" else ""
        if isinstance(expr.operand, A.IntLit):
            return ("long", f"{sign}{expr.operand.value}L")
        if isinstance(expr.operand, A.FloatLit):
            return ("double", f"{sign}{expr.operand.raw}")
    return None


def _collect_top_consts(main_stmts: List[object]) -> Dict[str, Tuple[str, str]]:
    counts: Dict[str, int] = {}
    mutated: Set[str] = set()
    _collect_assigned_and_mutated(main_stmts, counts, mutated)
    consts: Dict[str, Tuple[str, str]] = {}
    for node in main_stmts:
        if isinstance(node, A.Assign) and node.op == "=":
            if counts.get(node.name, 0) == 1 and node.name not in mutated:
                lit = _extract_numeric_const(node.value)
                if lit is not None:
                    consts[node.name] = lit
    return consts


def _check_definite_init(main_stmts: List[object], func_nodes: List[A.FuncDef], top_consts: Optional[Set[str]] = None):
    def check_expr(expr, inited: Set[str]):
        if expr is None:
            return
        if isinstance(expr, (A.Borrow, A.Move)):
            if expr.target not in inited and expr.target not in BUILTIN_VARS:
                raise SemanticError(
                    f"Variabel '{expr.target}' dipakai sebelum diinisialisasi.",
                    getattr(expr, "line", 1) or 1,
                    getattr(expr, "col", 1) or 1,
                    code="E0004",
                )
            return
        if isinstance(expr, A.Var):
            if expr.name not in inited and expr.name not in BUILTIN_VARS:
                raise SemanticError(
                    f"Variabel '{expr.name}' dipakai sebelum diinisialisasi.",
                    getattr(expr, "line", 1) or 1,
                    getattr(expr, "col", 1) or 1,
                    code="E0004",
                )
        elif isinstance(expr, A.BinOp):
            check_expr(expr.left, inited)
            check_expr(expr.right, inited)
        elif isinstance(expr, A.UnaryOp):
            check_expr(expr.operand, inited)
        elif isinstance(expr, A.Index):
            check_expr(expr.target, inited)
            check_expr(expr.index, inited)
        elif isinstance(expr, A.Member):
            check_expr(expr.target, inited)
        elif isinstance(expr, A.SumList):
            check_expr(expr.target, inited)
        elif isinstance(expr, A.Call):
            for arg in expr.args:
                check_expr(arg, inited)
        elif isinstance(expr, A.ListLit):
            for it in expr.items:
                check_expr(it, inited)
        elif isinstance(expr, A.DictLit):
            for k, v in expr.pairs:
                check_expr(k, inited)
                check_expr(v, inited)

    def check_stmts(stmts: List[object], inited: Set[str]) -> Tuple[Set[str], bool]:
        cur = set(inited)
        for node in stmts:
            if isinstance(node, A.Assign):
                if node.op != "=" and node.name not in cur and node.name not in BUILTIN_VARS:
                    raise SemanticError(
                        f"Variabel '{node.name}' dipakai dengan '{node.op}' sebelum diinisialisasi.",
                        getattr(node, "line", 1) or 1,
                        getattr(node, "col", 1) or 1,
                        code="E0004",
                    )
                check_expr(node.value, cur)
                cur.add(node.name)
            elif isinstance(node, A.IndexAssign):
                check_expr(node.target, cur)
                check_expr(node.index, cur)
                check_expr(node.value, cur)
            elif isinstance(node, A.Append):
                check_expr(node.target, cur)
                check_expr(node.value, cur)
            elif isinstance(node, A.Print):
                for a in node.args:
                    check_expr(a, cur)
            elif isinstance(node, A.Save):
                check_expr(node.path, cur)
                check_expr(node.value, cur)
            elif isinstance(node, A.Exec):
                check_expr(node.cmd, cur)
            elif isinstance(node, A.ExprStmt):
                check_expr(node.expr, cur)
            elif isinstance(node, A.Return):
                check_expr(node.value, cur)
                return cur, True
            elif isinstance(node, (A.Break, A.Continue)):
                return cur, True
            elif isinstance(node, A.If):
                check_expr(node.cond, cur)
                branch_outs: List[Set[str]] = []
                b_out, b_term = check_stmts(node.body, cur)
                if not b_term:
                    branch_outs.append(b_out)
                for ec, eb in node.elifs:
                    check_expr(ec, cur)
                    eo, et = check_stmts(eb, cur)
                    if not et:
                        branch_outs.append(eo)
                if node.else_body:
                    eo, et = check_stmts(node.else_body, cur)
                    if not et:
                        branch_outs.append(eo)
                else:
                    branch_outs.append(set(cur))
                if not branch_outs:
                    return cur, True
                merged = set(branch_outs[0])
                for s in branch_outs[1:]:
                    merged &= s
                cur = merged
            elif isinstance(node, A.While):
                check_expr(node.cond, cur)
                check_stmts(node.body, cur)
            elif isinstance(node, A.Repeat):
                check_expr(node.count, cur)
                check_stmts(node.body, cur)
            elif isinstance(node, A.ForEach):
                check_expr(node.iterable, cur)
                check_stmts(node.body, cur | {node.var})
            elif isinstance(node, A.TryCatch):
                t_out, t_term = check_stmts(node.try_body, cur)
                c_init = set(cur)
                if node.err_var:
                    c_init.add(node.err_var)
                c_out, c_term = check_stmts(node.catch_body, c_init)
                outs: List[Set[str]] = []
                if not t_term:
                    outs.append(t_out)
                if not c_term:
                    outs.append(c_out)
                if not outs:
                    return cur, True
                merged = set(outs[0])
                for s in outs[1:]:
                    merged &= s
                cur = merged
        return cur, False

    check_stmts(main_stmts, set())
    const_set = top_consts or set()
    for fn in func_nodes:
        check_stmts(fn.body, set(fn.params) | const_set)


def _check_hutang(main_stmts: List[object], func_nodes: List[A.FuncDef]) -> Tuple[Set[str], Dict[str, Set[str]]]:
    def active_readers(borrows: Dict[str, Tuple[str, bool]], target: str) -> List[str]:
        return [b for b, (t, mut) in borrows.items() if t == target and not mut]

    def active_writer(borrows: Dict[str, Tuple[str, bool]], target: str) -> Optional[str]:
        for b, (t, mut) in borrows.items():
            if t == target and mut:
                return b
        return None

    def check_read_name(name: str, line: int, col: int, moved: Set[str], borrows: Dict[str, Tuple[str, bool]], released: Set[str]):
        if name in released:
            raise SemanticError(
                f"Pinjaman '{name}' dipakai setelah sudah lunas.",
                line, col, code="E0007",
            )
        if name in moved:
            raise SemanticError(
                f"Variabel '{name}' dipakai setelah kepemilikannya dipindahkan ('oper').",
                line, col, code="E0005",
            )
        w = active_writer(borrows, name)
        if w is not None:
            raise SemanticError(
                f"Variabel '{name}' tidak bisa diakses karena sedang dihutang ubah oleh '{w}'.",
                line, col, code="E0006",
            )

    def check_write_name(name: str, line: int, col: int, moved: Set[str], borrows: Dict[str, Tuple[str, bool]], released: Set[str], is_direct_assign: bool = False):
        if name in released and not is_direct_assign:
            raise SemanticError(
                f"Pinjaman '{name}' dipakai setelah sudah lunas.",
                line, col, code="E0007",
            )
        if name in borrows:
            tgt, is_mut = borrows[name]
            if not is_mut:
                raise SemanticError(
                    f"Tidak bisa mengubah data melalui pinjaman baca '{name}' (dari '{tgt}').",
                    line, col, code="E0006",
                )
            return
        if name in moved and not is_direct_assign:
            raise SemanticError(
                f"Variabel '{name}' dipakai setelah kepemilikannya dipindahkan ('oper').",
                line, col, code="E0005",
            )
        w = active_writer(borrows, name)
        if w is not None:
            raise SemanticError(
                f"Tidak bisa mengubah '{name}' saat sedang dihutang ubah oleh '{w}'.",
                line, col, code="E0006",
            )
        rs = active_readers(borrows, name)
        if rs:
            raise SemanticError(
                f"Tidak bisa mengubah '{name}' saat sedang dihutang baca oleh '{rs[0]}'.",
                line, col, code="E0006",
            )

    def check_expr(expr, moved: Set[str], borrows: Dict[str, Tuple[str, bool]], released: Set[str], pending_moves: List[Tuple[str, int, int]]):
        if expr is None:
            return
        ln = getattr(expr, "line", 1) or 1
        cl = getattr(expr, "col", 1) or 1
        if isinstance(expr, A.Var):
            check_read_name(expr.name, ln, cl, moved, borrows, released)
        elif isinstance(expr, A.Borrow):
            t = expr.target
            if t in released:
                raise SemanticError(f"Pinjaman '{t}' sudah lunas dan tidak bisa dihutang ulang.", ln, cl, code="E0007")
            if t in moved:
                raise SemanticError(f"Variabel '{t}' sudah dipindahkan ('oper') dan tidak bisa dihutang.", ln, cl, code="E0005")
            if t in borrows:
                raise SemanticError(f"Tidak bisa menghutang dari variabel pinjaman '{t}' secara langsung.", ln, cl, code="E0006")
            w = active_writer(borrows, t)
            if w is not None:
                raise SemanticError(
                    f"Tidak bisa membuka pinjaman baru untuk '{t}' karena sedang dihutang ubah oleh '{w}'.",
                    ln, cl, code="E0006",
                )
            if expr.mutable:
                rs = active_readers(borrows, t)
                if rs:
                    raise SemanticError(
                        f"Tidak bisa membuka 'hutang ubah' untuk '{t}' karena sedang dihutang baca oleh '{rs[0]}'.",
                        ln, cl, code="E0006",
                    )
        elif isinstance(expr, A.Move):
            t = expr.target
            if t in released:
                raise SemanticError(f"Pinjaman '{t}' sudah lunas dan tidak bisa dipindahkan.", ln, cl, code="E0007")
            if t in moved:
                raise SemanticError(f"Variabel '{t}' sudah dipindahkan ('oper') sebelumnya.", ln, cl, code="E0005")
            if t in borrows:
                raise SemanticError(f"Tidak bisa memindahkan ('oper') variabel pinjaman '{t}'.", ln, cl, code="E0006")
            w = active_writer(borrows, t)
            if w is not None:
                raise SemanticError(f"Tidak bisa memindahkan '{t}' saat sedang dihutang ubah oleh '{w}'.", ln, cl, code="E0006")
            rs = active_readers(borrows, t)
            if rs:
                raise SemanticError(f"Tidak bisa memindahkan '{t}' saat sedang dihutang baca oleh '{rs[0]}'.", ln, cl, code="E0006")
            pending_moves.append((t, ln, cl))
        elif isinstance(expr, A.BinOp):
            check_expr(expr.left, moved, borrows, released, pending_moves)
            check_expr(expr.right, moved, borrows, released, pending_moves)
        elif isinstance(expr, A.UnaryOp):
            check_expr(expr.operand, moved, borrows, released, pending_moves)
        elif isinstance(expr, A.Index):
            check_expr(expr.target, moved, borrows, released, pending_moves)
            check_expr(expr.index, moved, borrows, released, pending_moves)
        elif isinstance(expr, A.Member):
            check_expr(expr.target, moved, borrows, released, pending_moves)
        elif isinstance(expr, A.SumList):
            check_expr(expr.target, moved, borrows, released, pending_moves)
        elif isinstance(expr, A.Call):
            for arg in expr.args:
                check_expr(arg, moved, borrows, released, pending_moves)
        elif isinstance(expr, A.ListLit):
            for it in expr.items:
                check_expr(it, moved, borrows, released, pending_moves)
        elif isinstance(expr, A.DictLit):
            for k, v in expr.pairs:
                check_expr(k, moved, borrows, released, pending_moves)
                check_expr(v, moved, borrows, released, pending_moves)

    def apply_moves(moved: Set[str], pending_moves: List[Tuple[str, int, int]]):
        for t, ln, cl in pending_moves:
            if t in moved:
                raise SemanticError(f"Variabel '{t}' dipindahkan ('oper') lebih dari sekali dalam satu ekspresi.", ln, cl, code="E0005")
            moved.add(t)

    def check_block(stmts: List[object], moved_in: Set[str], borrows_in: Dict[str, Tuple[str, bool]], released_in: Set[str], borrow_vars_seen: Set[str], non_borrow_assigned: Set[str]) -> Tuple[Set[str], Dict[str, Tuple[str, bool]], Set[str], bool]:
        moved = set(moved_in)
        borrows = dict(borrows_in)
        released = set(released_in)
        outer_borrow_keys = set(borrows_in.keys())

        for node in stmts:
            ln = getattr(node, "line", 1) or 1
            cl = getattr(node, "col", 1) or 1
            if isinstance(node, A.Lunas):
                if node.target not in borrows:
                    if node.target in released:
                        raise SemanticError(f"Pinjaman '{node.target}' sudah lunas sebelumnya.", ln, cl, code="E0007")
                    raise SemanticError(f"Variabel '{node.target}' bukan pinjaman aktif sehingga tidak bisa di-'lunas'.", ln, cl, code="E0007")
                borrows.pop(node.target, None)
                released.add(node.target)
            elif isinstance(node, A.Assign):
                pm: List[Tuple[str, int, int]] = []
                if isinstance(node.value, A.Borrow) and node.op == "=":
                    if node.name in borrows:
                        raise SemanticError(
                            f"Lunasi pinjaman '{node.name}' dengan 'lunas {node.name}' sebelum memakai ulang namanya.",
                            ln, cl, code="E0006",
                        )
                    check_expr(node.value, moved, borrows, released, pm)
                    w = active_writer(borrows, node.name)
                    rs = active_readers(borrows, node.name)
                    if w is not None or rs:
                        raise SemanticError(f"Tidak bisa menimpa '{node.name}' saat sedang dihutang.", ln, cl, code="E0006")
                    borrows[node.name] = (node.value.target, node.value.mutable)
                    released.discard(node.name)
                    moved.discard(node.name)
                    borrow_vars_seen.add(node.name)
                else:
                    if node.op != "=":
                        check_write_name(node.name, ln, cl, moved, borrows, released, is_direct_assign=False)
                        check_expr(node.value, moved, borrows, released, pm)
                        apply_moves(moved, pm)
                        if node.name not in borrows:
                            non_borrow_assigned.add(node.name)
                    else:
                        check_expr(node.value, moved, borrows, released, pm)
                        apply_moves(moved, pm)
                        if node.name in borrows:
                            tgt, is_mut = borrows[node.name]
                            if not is_mut:
                                raise SemanticError(
                                    f"Tidak bisa mengubah data melalui pinjaman baca '{node.name}' (dari '{tgt}').",
                                    ln, cl, code="E0006",
                                )
                        else:
                            check_write_name(node.name, ln, cl, moved, borrows, released, is_direct_assign=True)
                            moved.discard(node.name)
                            released.discard(node.name)
                            non_borrow_assigned.add(node.name)
            elif isinstance(node, A.IndexAssign):
                pm = []
                if isinstance(node.target, A.Var):
                    check_write_name(node.target.name, ln, cl, moved, borrows, released)
                else:
                    check_expr(node.target, moved, borrows, released, pm)
                check_expr(node.index, moved, borrows, released, pm)
                check_expr(node.value, moved, borrows, released, pm)
                apply_moves(moved, pm)
            elif isinstance(node, A.Append):
                pm = []
                if isinstance(node.target, A.Var):
                    check_write_name(node.target.name, ln, cl, moved, borrows, released)
                else:
                    check_expr(node.target, moved, borrows, released, pm)
                check_expr(node.value, moved, borrows, released, pm)
                apply_moves(moved, pm)
            elif isinstance(node, A.Print):
                pm = []
                for a in node.args:
                    check_expr(a, moved, borrows, released, pm)
                apply_moves(moved, pm)
            elif isinstance(node, A.Save):
                pm = []
                check_expr(node.path, moved, borrows, released, pm)
                check_expr(node.value, moved, borrows, released, pm)
                apply_moves(moved, pm)
            elif isinstance(node, A.Exec):
                pm = []
                check_expr(node.cmd, moved, borrows, released, pm)
                apply_moves(moved, pm)
            elif isinstance(node, A.ExprStmt):
                pm = []
                check_expr(node.expr, moved, borrows, released, pm)
                apply_moves(moved, pm)
            elif isinstance(node, A.Return):
                if isinstance(node.value, A.Borrow):
                    raise SemanticError("Tidak bisa mengembalikan pinjaman ('hutang') dari fungsi.", ln, cl, code="E0007")
                if isinstance(node.value, A.Var) and node.value.name in borrows:
                    raise SemanticError(f"Tidak bisa mengembalikan pinjaman '{node.value.name}' dari fungsi.", ln, cl, code="E0007")
                pm = []
                check_expr(node.value, moved, borrows, released, pm)
                apply_moves(moved, pm)
                return moved, borrows, released, True
            elif isinstance(node, (A.Break, A.Continue)):
                return moved, borrows, released, True
            elif isinstance(node, A.If):
                pm = []
                check_expr(node.cond, moved, borrows, released, pm)
                apply_moves(moved, pm)
                m_outs: List[Set[str]] = []
                b_outs: List[Dict[str, Tuple[str, bool]]] = []
                r_outs: List[Set[str]] = []
                bm, bb, br, bt = check_block(node.body, moved, borrows, released, borrow_vars_seen, non_borrow_assigned)
                if not bt:
                    m_outs.append(bm); b_outs.append(bb); r_outs.append(br)
                for ec, eb in node.elifs:
                    epm: List[Tuple[str, int, int]] = []
                    check_expr(ec, moved, borrows, released, epm)
                    apply_moves(moved, epm)
                    em, eb_out, er, et = check_block(eb, moved, borrows, released, borrow_vars_seen, non_borrow_assigned)
                    if not et:
                        m_outs.append(em); b_outs.append(eb_out); r_outs.append(er)
                if node.else_body:
                    em, eb_out, er, et = check_block(node.else_body, moved, borrows, released, borrow_vars_seen, non_borrow_assigned)
                    if not et:
                        m_outs.append(em); b_outs.append(eb_out); r_outs.append(er)
                else:
                    m_outs.append(set(moved)); b_outs.append(dict(borrows)); r_outs.append(set(released))
                if not m_outs:
                    return moved, borrows, released, True
                moved = set().union(*m_outs)
                merged_b: Dict[str, Tuple[str, bool]] = {}
                for bo in b_outs:
                    merged_b.update(bo)
                borrows = merged_b
                released = set().union(*r_outs)
            elif isinstance(node, A.While):
                pm = []
                check_expr(node.cond, moved, borrows, released, pm)
                apply_moves(moved, pm)
                bm, _, br, _ = check_block(node.body, moved, borrows, released, borrow_vars_seen, non_borrow_assigned)
                if bm - moved:
                    pm2: List[Tuple[str, int, int]] = []
                    check_expr(node.cond, bm, borrows, br, pm2)
                    check_block(node.body, bm, borrows, br, borrow_vars_seen, non_borrow_assigned)
                moved |= bm
                released |= br
            elif isinstance(node, A.Repeat):
                pm = []
                check_expr(node.count, moved, borrows, released, pm)
                apply_moves(moved, pm)
                bm, _, br, _ = check_block(node.body, moved, borrows, released, borrow_vars_seen, non_borrow_assigned)
                if bm - moved:
                    check_block(node.body, bm, borrows, br, borrow_vars_seen, non_borrow_assigned)
                moved |= bm
                released |= br
            elif isinstance(node, A.ForEach):
                pm = []
                check_expr(node.iterable, moved, borrows, released, pm)
                apply_moves(moved, pm)
                bm, _, br, _ = check_block(node.body, moved - {node.var}, borrows, released - {node.var}, borrow_vars_seen, non_borrow_assigned)
                if (bm - {node.var}) - moved:
                    check_block(node.body, (bm - {node.var}), borrows, br - {node.var}, borrow_vars_seen, non_borrow_assigned)
                moved |= (bm - {node.var})
                released |= (br - {node.var})
            elif isinstance(node, A.TryCatch):
                tm, tb, tr, tt = check_block(node.try_body, moved, borrows, released, borrow_vars_seen, non_borrow_assigned)
                cm, cb, cr, ct = check_block(node.catch_body, moved | tm, borrows, released | tr, borrow_vars_seen, non_borrow_assigned)
                outs_m, outs_b, outs_r = [], [], []
                if not tt:
                    outs_m.append(tm); outs_b.append(tb); outs_r.append(tr)
                if not ct:
                    outs_m.append(cm); outs_b.append(cb); outs_r.append(cr)
                if not outs_m:
                    return moved, borrows, released, True
                moved = set().union(*outs_m)
                merged_tb: Dict[str, Tuple[str, bool]] = {}
                for bo in outs_b:
                    merged_tb.update(bo)
                borrows = merged_tb
                released = set().union(*outs_r)

        for k in list(borrows.keys()):
            if k not in outer_borrow_keys:
                borrows.pop(k, None)
        return moved, borrows, released, False

    g_bseen: Set[str] = set()
    g_nb: Set[str] = set()
    check_block(main_stmts, set(), {}, set(), g_bseen, g_nb)
    global_pure = g_bseen - g_nb

    func_pure: Dict[str, Set[str]] = {}
    for fn in func_nodes:
        f_bseen: Set[str] = set()
        f_nb: Set[str] = set()
        check_block(fn.body, set(), {}, set(), f_bseen, f_nb)
        func_pure[fn.name] = f_bseen - f_nb

    return global_pure, func_pure


def _infer_param_list_via_aliases(body: List[object], params: Set[str], list_params: Set[str]):
    def walk(stmts: List[object], origins: Dict[str, str]):
        cur = dict(origins)

        def check_expr(e):
            if e is None:
                return
            if isinstance(e, A.Index):
                if isinstance(e.target, A.Var) and not isinstance(e.index, A.StringLit):
                    if e.target.name in cur:
                        list_params.add(cur[e.target.name])
                check_expr(e.target)
                check_expr(e.index)
            elif isinstance(e, A.SumList):
                if isinstance(e.target, A.Var) and e.target.name in cur:
                    list_params.add(cur[e.target.name])
                check_expr(e.target)
            elif isinstance(e, A.BinOp):
                check_expr(e.left)
                check_expr(e.right)
            elif isinstance(e, A.UnaryOp):
                check_expr(e.operand)
            elif isinstance(e, A.Call):
                if e.name in LEN_BUILTINS and len(e.args) == 1 and isinstance(e.args[0], A.Var):
                    if e.args[0].name in cur:
                        list_params.add(cur[e.args[0].name])
                for a in e.args:
                    check_expr(a)
            elif isinstance(e, A.ListLit):
                for it in e.items:
                    check_expr(it)
            elif isinstance(e, A.DictLit):
                for k, v in e.pairs:
                    check_expr(k)
                    check_expr(v)

        for node in stmts:
            if isinstance(node, A.Assign):
                check_expr(node.value)
                if node.op == "=":
                    val = node.value
                    src = None
                    if isinstance(val, (A.Move, A.Borrow)):
                        src = val.target
                    elif isinstance(val, A.Var):
                        src = val.name
                    if src is not None:
                        if src in params:
                            cur[node.name] = src
                        elif src in cur:
                            cur[node.name] = cur[src]
                        else:
                            cur.pop(node.name, None)
                    else:
                        cur.pop(node.name, None)
            elif isinstance(node, A.IndexAssign):
                if isinstance(node.target, A.Var) and not isinstance(node.index, A.StringLit):
                    if node.target.name in cur:
                        list_params.add(cur[node.target.name])
                check_expr(node.target)
                check_expr(node.index)
                check_expr(node.value)
            elif isinstance(node, A.Append):
                if isinstance(node.target, A.Var) and node.target.name in cur:
                    list_params.add(cur[node.target.name])
                check_expr(node.value)
                check_expr(node.target)
            elif isinstance(node, A.Return) and node.value is not None:
                check_expr(node.value)
            elif isinstance(node, A.Print):
                for a in node.args:
                    check_expr(a)
            elif isinstance(node, A.Save):
                check_expr(node.path)
                check_expr(node.value)
            elif isinstance(node, A.Exec):
                check_expr(node.cmd)
            elif isinstance(node, A.ExprStmt):
                check_expr(node.expr)
            elif isinstance(node, A.If):
                check_expr(node.cond)
                walk(node.body, cur)
                for ec, eb in node.elifs:
                    check_expr(ec)
                    walk(eb, cur)
                if node.else_body:
                    walk(node.else_body, cur)
            elif isinstance(node, A.While):
                check_expr(node.cond)
                walk(node.body, cur)
            elif isinstance(node, A.Repeat):
                check_expr(node.count)
                walk(node.body, cur)
            elif isinstance(node, A.ForEach):
                if isinstance(node.iterable, A.Var) and node.iterable.name in cur:
                    list_params.add(cur[node.iterable.name])
                check_expr(node.iterable)
                walk(node.body, {k: v for k, v in cur.items() if k != node.var})
            elif isinstance(node, A.TryCatch):
                walk(node.try_body, cur)
                walk(node.catch_body, cur)

    walk(body, {})


def analyze(program: A.Program) -> TypeInfo:
    _check_arity(program)
    info = TypeInfo()
    func_nodes: List[A.FuncDef] = []
    inferred_list_params: Dict[str, Set[str]] = {}
    main_stmts: List[object] = []

    for stmt in program.body:
        if isinstance(stmt, A.FuncDef):
            func_nodes.append(stmt)
            sig = FuncSig(
                name=stmt.name,
                params=list(stmt.params),
                param_types={p: "unknown" for p in stmt.params},
                ret_type="unknown",
                has_return=_subtree_has_return(stmt.body),
                body_has_float=_subtree_has_float(stmt.body),
            )
            str_ps: Set[str] = set()
            _infer_param_str_usage(stmt.body, set(stmt.params), str_ps)
            for p in str_ps:
                sig.param_types[p] = "str"
            list_ps: Set[str] = set()
            _infer_param_list_usage(stmt.body, set(stmt.params), list_ps)
            _infer_param_list_via_aliases(stmt.body, set(stmt.params), list_ps)
            inferred_list_params[stmt.name] = list_ps
            _collect_summed_lists(stmt.body, sig.summed_lists)
            info.funcs[stmt.name] = sig
        else:
            main_stmts.append(stmt)

    _collect_summed_lists(main_stmts, info.global_summed_lists)

    def scan_expr_calls(expr, scope: Dict[str, str], owner: Optional[FuncSig]) -> bool:
        changed = False
        if isinstance(expr, A.Call):
            for arg in expr.args:
                if scan_expr_calls(arg, scope, owner):
                    changed = True
            sig = info.funcs.get(expr.name)
            if sig and len(expr.args) != len(sig.params):
                raise SemanticError(
                    f"Fungsi '{sig.name}' butuh {len(sig.params)} argumen, tapi dipanggil dengan {len(expr.args)} argumen.",
                    getattr(expr, "line", 1),
                    getattr(expr, "col", 1),
                )
            if sig and len(expr.args) == len(sig.params):
                is_self = owner is not None and owner.name == sig.name
                if not is_self and not sig.called:
                    sig.called = True
                    changed = True
                for pname, arg in zip(sig.params, expr.args):
                    if is_self and isinstance(arg, A.Var) and arg.name == pname:
                        continue
                    at = _infer_expr_type(arg, scope, info.funcs)
                    if at == "unknown":
                        if owner is not None:
                            anm = None
                            if isinstance(arg, A.Var):
                                anm = arg.name
                            elif isinstance(arg, (A.Borrow, A.Move)):
                                anm = arg.target
                            if anm is not None and anm in owner.param_types:
                                if pname in inferred_list_params.get(sig.name, set()):
                                    o_lp = inferred_list_params.setdefault(owner.name, set())
                                    if anm not in o_lp:
                                        o_lp.add(anm)
                                        changed = True
                                callee_pt = sig.param_types.get(pname, "unknown")
                                if callee_pt != "unknown" and owner.param_types[anm] == "unknown":
                                    owner.param_types[anm] = callee_pt
                                    changed = True
                        continue
                    old = sig.param_types[pname]
                    if at in LIST_TYPES:
                        new = at if old == "unknown" else old
                    else:
                        new = join_scalar(old, at)
                    if new != old:
                        sig.param_types[pname] = new
                        changed = True
        elif isinstance(expr, A.BinOp):
            if scan_expr_calls(expr.left, scope, owner):
                changed = True
            if scan_expr_calls(expr.right, scope, owner):
                changed = True
        elif isinstance(expr, A.UnaryOp):
            if scan_expr_calls(expr.operand, scope, owner):
                changed = True
        elif isinstance(expr, A.Index):
            if scan_expr_calls(expr.target, scope, owner):
                changed = True
            if scan_expr_calls(expr.index, scope, owner):
                changed = True
        elif isinstance(expr, A.ListLit):
            for it in expr.items:
                if scan_expr_calls(it, scope, owner):
                    changed = True
        elif isinstance(expr, A.DictLit):
            for k, v in expr.pairs:
                if scan_expr_calls(k, scope, owner):
                    changed = True
                if scan_expr_calls(v, scope, owner):
                    changed = True
        return changed

    alias_maps: Dict[str, Dict[str, str]] = {}

    def scan_stmts(
        stmts: List[object],
        scope: Dict[str, str],
        init_types: Dict[str, str],
        promoted: Set[str],
        summed_lists: Set[str],
        owner: Optional[FuncSig],
        params_set: Set[str],
    ) -> bool:
        alias_map = alias_maps.setdefault(owner.name if owner else "__main__", {})
        changed = False
        for node in stmts:
            if isinstance(node, A.Lunas):
                alias_map.pop(node.target, None)
                continue
            if isinstance(node, A.Assign):
                if scan_expr_calls(node.value, scope, owner):
                    changed = True
                raw_name = node.name
                if isinstance(node.value, A.Borrow) and node.op == "=":
                    alias_map[raw_name] = alias_map.get(node.value.target, node.value.target)
                name = alias_map.get(raw_name, raw_name) if (node.op != "=" or (raw_name in alias_map and not isinstance(node.value, A.Borrow))) else raw_name
                vt = _infer_expr_type(node.value, scope, info.funcs)
                if node.op == "/=":
                    old = scope.get(name, "unknown")
                    if name not in init_types:
                        init_types[name] = old if old != "unknown" else "double"
                    if old != "double":
                        if old == "long":
                            promoted.add(name)
                        scope[name] = "double"
                        changed = True
                elif node.op == "+=" and scope.get(name) == "str":
                    pass
                elif node.op in ("+=", "-=", "*="):
                    old = scope.get(name, "unknown")
                    if old == "str" or vt == "str":
                        new = "str"
                    else:
                        new = join_scalar(old, vt)
                    if name not in init_types and new != "unknown":
                        init_types[name] = new
                    if new != old:
                        if init_types.get(name) == "long" and new == "double":
                            promoted.add(name)
                        scope[name] = new
                        changed = True
                else:
                    if vt == "list_empty" and name in summed_lists:
                        vt = "list_double"
                    if name in params_set:
                        continue
                    old = scope.get(name, "unknown")
                    if vt == "list_empty":
                        if old == "unknown":
                            scope[name] = "list_empty"
                            changed = True
                    elif vt in LIST_TYPES:
                        new = "list_double" if name in summed_lists else vt
                        if old == "list_double" and new == "list_long":
                            new = "list_double"
                        if old != new:
                            scope[name] = new
                            changed = True
                    elif vt == "dict":
                        if old != "dict":
                            scope[name] = "dict"
                            changed = True
                    elif vt != "unknown":
                        if name not in init_types:
                            init_types[name] = vt
                            if old != vt:
                                scope[name] = vt
                                changed = True
                        else:
                            new = join_scalar(old, vt)
                            if init_types[name] == "long" and new == "double" and name not in promoted:
                                promoted.add(name)
                                changed = True
                            if new != old:
                                scope[name] = new
                                changed = True
                if raw_name != name and name in scope and scope.get(raw_name) != scope[name]:
                    scope[raw_name] = scope[name]
                    changed = True
            elif isinstance(node, A.IndexAssign):
                if scan_expr_calls(node.target, scope, owner):
                    changed = True
                if scan_expr_calls(node.index, scope, owner):
                    changed = True
                if scan_expr_calls(node.value, scope, owner):
                    changed = True
            elif isinstance(node, A.Append):
                if scan_expr_calls(node.value, scope, owner):
                    changed = True
                if isinstance(node.target, A.Var):
                    lname = alias_maps.get(owner.name if owner else "__main__", {}).get(node.target.name, node.target.name)
                    if lname in summed_lists:
                        if scope.get(lname) != "list_double":
                            scope[lname] = "list_double"
                            changed = True
                    elif scope.get(lname, "list_empty") == "list_empty":
                        vt = _infer_expr_type(node.value, scope, info.funcs)
                        if vt != "unknown":
                            new_lt = "list_str" if vt == "str" else ("list_long" if vt == "long" else "list_double")
                            if scope.get(lname) != new_lt:
                                scope[lname] = new_lt
                                changed = True
                    elif scope.get(lname) == "list_long":
                        vt = _infer_expr_type(node.value, scope, info.funcs)
                        if vt == "double":
                            scope[lname] = "list_double"
                            changed = True
            elif isinstance(node, A.Print):
                for a in node.args:
                    if scan_expr_calls(a, scope, owner):
                        changed = True
            elif isinstance(node, A.Save):
                if scan_expr_calls(node.path, scope, owner):
                    changed = True
                if scan_expr_calls(node.value, scope, owner):
                    changed = True
            elif isinstance(node, A.Exec):
                if scan_expr_calls(node.cmd, scope, owner):
                    changed = True
            elif isinstance(node, A.Return) and node.value is not None:
                if scan_expr_calls(node.value, scope, owner):
                    changed = True
                if owner is not None:
                    rt = _infer_expr_type(node.value, scope, info.funcs)
                    if rt != "unknown":
                        new_r = join_scalar(owner.ret_type, rt)
                        if new_r != owner.ret_type:
                            owner.ret_type = new_r
                            changed = True
            elif isinstance(node, A.ExprStmt):
                if scan_expr_calls(node.expr, scope, owner):
                    changed = True
            elif isinstance(node, A.If):
                if scan_expr_calls(node.cond, scope, owner):
                    changed = True
                if scan_stmts(node.body, scope, init_types, promoted, summed_lists, owner, params_set):
                    changed = True
                for ec, eb in node.elifs:
                    if scan_expr_calls(ec, scope, owner):
                        changed = True
                    if scan_stmts(eb, scope, init_types, promoted, summed_lists, owner, params_set):
                        changed = True
                if scan_stmts(node.else_body, scope, init_types, promoted, summed_lists, owner, params_set):
                    changed = True
            elif isinstance(node, A.While):
                if scan_expr_calls(node.cond, scope, owner):
                    changed = True
                if scan_stmts(node.body, scope, init_types, promoted, summed_lists, owner, params_set):
                    changed = True
            elif isinstance(node, A.Repeat):
                if scan_expr_calls(node.count, scope, owner):
                    changed = True
                if scan_stmts(node.body, scope, init_types, promoted, summed_lists, owner, params_set):
                    changed = True
            elif isinstance(node, A.ForEach):
                if scan_expr_calls(node.iterable, scope, owner):
                    changed = True
                it_t = _infer_expr_type(node.iterable, scope, info.funcs)
                elem_t = "str" if it_t == "list_str" else ("long" if it_t == "list_long" else ("double" if it_t == "list_double" else "unknown"))
                if elem_t != "unknown" and info.foreach_elem_types.get(id(node)) != elem_t:
                    info.foreach_elem_types[id(node)] = elem_t
                    changed = True
                loop_scope = dict(scope)
                if elem_t != "unknown":
                    loop_scope[node.var] = elem_t
                loop_inits = dict(init_types)
                loop_inits[node.var] = elem_t
                before_keys = set(loop_scope.keys())
                if scan_stmts(node.body, loop_scope, loop_inits, promoted, summed_lists, owner, params_set | {node.var}):
                    changed = True
                for k, v in loop_scope.items():
                    if k == node.var:
                        continue
                    if k not in before_keys or scope.get(k) != v:
                        scope[k] = v
                        if k in loop_inits and k not in init_types:
                            init_types[k] = loop_inits[k]
                        changed = True
            elif isinstance(node, A.TryCatch):
                if scan_stmts(node.try_body, scope, init_types, promoted, summed_lists, owner, params_set):
                    changed = True
                if scan_stmts(node.catch_body, scope, init_types, promoted, summed_lists, owner, params_set):
                    changed = True
        return changed

    # Kumpulkan konstanta numerik top-level agar terbaca di fungsi WASM & native
    info.top_consts = _collect_top_consts(main_stmts)
    for fn in func_nodes:
        fn_counts: Dict[str, int] = {}
        fn_mut: Set[str] = set()
        _collect_assigned_and_mutated(fn.body, fn_counts, fn_mut)
        assigned = set(fn.params) | set(fn_counts.keys()) | fn_mut
        info.func_assigned_vars[fn.name] = assigned
        sig = info.funcs[fn.name]
        for cname, (ctype, _) in info.top_consts.items():
            if cname not in assigned:
                sig.local_types[cname] = ctype

    # Fixed-point iteration until types converge
    for _ in range(10):
        changed = scan_stmts(
            main_stmts,
            info.global_types,
            info.global_init_types,
            info.global_promoted,
            info.global_summed_lists,
            None,
            set(),
        )
        for fn in func_nodes:
            sig = info.funcs[fn.name]
            for p in sig.params:
                if sig.param_types[p] != "unknown":
                    sig.local_types[p] = sig.param_types[p]
            if scan_stmts(
                fn.body,
                sig.local_types,
                sig.local_init_types,
                sig.promoted_vars,
                sig.summed_lists,
                sig,
                set(sig.params),
            ):
                changed = True
        if not changed:
            break

    # Finalize unresolved types
    for k, v in list(info.global_types.items()):
        if v == "unknown":
            info.global_types[k] = "long"
        elif v == "list_empty":
            info.global_types[k] = "list_double"

    for fn in func_nodes:
        sig = info.funcs[fn.name]
        for p in sig.params:
            if sig.param_types[p] == "unknown":
                if p in inferred_list_params.get(fn.name, set()):
                    sig.param_types[p] = "list_double"
                else:
                    sig.param_types[p] = "double"
            sig.local_types[p] = sig.param_types[p]
        _prop_changed = True
        while _prop_changed:
            _prop_changed = False
            _stk = list(fn.body)
            while _stk:
                _nd = _stk.pop()
                if _nd is None:
                    continue
                if isinstance(_nd, A.Assign) and _nd.op == "=":
                    _vt = _infer_expr_type(_nd.value, sig.local_types, info.funcs)
                    if _vt in LIST_TYPES and sig.local_types.get(_nd.name, "unknown") in ("unknown", "list_empty"):
                        sig.local_types[_nd.name] = _vt
                        _prop_changed = True
                elif isinstance(_nd, A.Return) and _nd.value is not None:
                    _rt = _infer_expr_type(_nd.value, sig.local_types, info.funcs)
                    if _rt != "unknown":
                        _nr = join_scalar(sig.ret_type, _rt)
                        if _nr != sig.ret_type:
                            sig.ret_type = _nr
                            _prop_changed = True
                elif isinstance(_nd, A.If):
                    _stk.extend(_nd.body)
                    for _, _eb in _nd.elifs:
                        _stk.extend(_eb)
                    _stk.extend(_nd.else_body)
                elif isinstance(_nd, (A.While, A.Repeat, A.ForEach)):
                    _stk.extend(_nd.body)
                elif isinstance(_nd, A.TryCatch):
                    _stk.extend(_nd.try_body)
                    _stk.extend(_nd.catch_body)
        for k, v in list(sig.local_types.items()):
            if v == "unknown":
                sig.local_types[k] = "long"
            elif v == "list_empty":
                sig.local_types[k] = "list_double"
        if sig.has_return and sig.ret_type == "unknown":
            sig.ret_type = "double" if sig.body_has_float else "long"

    # Second pass refresh for any functions that just had unknown params defaulted to double
    for fn in func_nodes:
        sig = info.funcs[fn.name]
        if sig.has_return and sig.ret_type == "long" and any(sig.param_types[p] == "double" for p in sig.params):
            sig.ret_type = "double"

    _check_definite_init(main_stmts, func_nodes, set(info.top_consts.keys()))
    info.global_pure_borrows, info.func_pure_borrows = _check_hutang(main_stmts, func_nodes)
    # Re-scan lokal setelah parameter 'unknown' dipromosikan (penting untuk fungsi ekspor WASM)
    for _ in range(4):
        changed2 = False
        for fn in func_nodes:
            sig = info.funcs[fn.name]
            for p in sig.params:
                if sig.param_types[p] != "unknown":
                    sig.local_types[p] = sig.param_types[p]
            if scan_stmts(
                fn.body,
                sig.local_types,
                sig.local_init_types,
                sig.promoted_vars,
                sig.summed_lists,
                sig,
                set(sig.params),
            ):
                changed2 = True
        if not changed2:
            break

    return info


BUILTIN_ARITY = {
    "waktu_ms": 0, "acak": 0, "acak_seed": 1,
    "sin": 1, "cos": 1, "sqrt": 1, "fabs": 1, "round": 1, "floor": 1, "ceil": 1,
    "pow": 2, "cari": 2, "angka": 1, "pisah": 2, "gabung": 2, "hypot": 2, "fmin": 2, "fmax": 2, "atan2": 2,
    "clamp": 3, "lerp": 3, "smoothstep": 3,
    "rapikan": 1, "trim": 1, "besar": 1, "upper": 1, "kecil": 1, "lower": 1,
    "ganti": 3, "replace": 3, "baca": 1, "read": 1, "tanya": 1, "input": 1, "argumen": 1,
    "panjang": 1, "len": 1,
}


BUILTIN_FUNGSI = STR_BUILTINS | LEN_BUILTINS | set(BUILTIN_ARITY) | {
    "http_listen", "http_dengar", "http_accept", "http_terima", "http_path",
    "http_html", "http_json", "http_status", "http_header", "http_404",
    "http_file", "http_static",
    "int_of", "alloc_f64", "alloc_long", "free_f64", "free_long",
    "arena_mark", "arena_reset",
}


def _walk(node):
    stack = [node]
    while stack:
        cur = stack.pop()
        if isinstance(cur, (list, tuple)):
            for child in reversed(cur):
                stack.append(child)
        elif hasattr(cur, "__dict__"):
            yield cur
            for child in reversed(list(vars(cur).values())):
                stack.append(child)


def _check_arity(program):
    for n in _walk(program):
        if isinstance(n, A.FuncDef) and n.name in BUILTIN_ARITY:
            raise SemanticError(
                f"Nama fungsi '{n.name}' sudah dipakai oleh fungsi bawaan (builtin); gunakan nama lain.",
                getattr(n, "line", 1), getattr(n, "col", 1), code="E0009",
            )
    user = {n.name for n in _walk(program) if isinstance(n, A.FuncDef)}
    kenal = user | BUILTIN_FUNGSI
    for n in _walk(program):
        if isinstance(n, A.Call):
            if n.name not in kenal:
                mirip = difflib.get_close_matches(n.name, sorted(kenal), n=1)
                saran = f" Maksudnya '{mirip[0]}'?" if mirip else ""
                raise SemanticError(
                    f"Fungsi '{n.name}' tidak dikenal.{saran}",
                    getattr(n, "line", 1), getattr(n, "col", 1), code="E0010",
                )
            want = BUILTIN_ARITY.get(n.name)
            if want is not None and len(n.args) != want:
                raise SemanticError(
                    f"'{n.name}' butuh {want} argumen, diberi {len(n.args)}.",
                    getattr(n, "line", 1), getattr(n, "col", 1), code="E0008",
                )
