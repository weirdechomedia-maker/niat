from dataclasses import dataclass, field
from typing import List, Optional, Tuple


# --- Expressions ---

@dataclass
class IntLit:
    value: int
    line: int = 0
    col: int = 0


@dataclass
class FloatLit:
    value: float
    raw: str = ""
    line: int = 0
    col: int = 0


@dataclass
class StringLit:
    value: str
    line: int = 0
    col: int = 0


@dataclass
class BoolLit:
    value: bool
    line: int = 0
    col: int = 0


@dataclass
class Var:
    name: str
    line: int = 0
    col: int = 0


@dataclass
class ListLit:
    items: List[object] = field(default_factory=list)
    line: int = 0
    col: int = 0


@dataclass
class DictLit:
    pairs: List[Tuple[object, object]] = field(default_factory=list)
    line: int = 0
    col: int = 0


@dataclass
class UnaryOp:
    op: str
    operand: object
    line: int = 0
    col: int = 0


@dataclass
class BinOp:
    op: str
    left: object
    right: object
    line: int = 0
    col: int = 0


@dataclass
class Call:
    name: str
    args: List[object] = field(default_factory=list)
    line: int = 0
    col: int = 0


@dataclass
class Index:
    target: object
    index: object
    line: int = 0
    col: int = 0


@dataclass
class Member:
    target: object
    attr: str
    line: int = 0
    col: int = 0


@dataclass
class SumList:
    target: object
    line: int = 0
    col: int = 0


@dataclass
class Borrow:
    target: str
    mutable: bool = False
    line: int = 0
    col: int = 0


@dataclass
class Move:
    target: str
    line: int = 0
    col: int = 0


# --- Statements ---

@dataclass
class Assign:
    name: str
    op: str
    value: object
    line: int = 0
    col: int = 0


@dataclass
class IndexAssign:
    target: object
    index: object
    op: str
    value: object
    line: int = 0
    col: int = 0


@dataclass
class FuncDef:
    name: str
    params: List[str]
    body: List[object]
    line: int = 0
    col: int = 0


@dataclass
class Return:
    value: Optional[object] = None
    line: int = 0
    col: int = 0


@dataclass
class Print:
    args: List[object] = field(default_factory=list)
    line: int = 0
    col: int = 0


@dataclass
class Save:
    path: object
    value: object
    line: int = 0
    col: int = 0


@dataclass
class Append:
    value: object
    target: object
    line: int = 0
    col: int = 0


@dataclass
class Exec:
    cmd: object
    line: int = 0
    col: int = 0


@dataclass
class Import:
    module: str
    line: int = 0
    col: int = 0


@dataclass
class If:
    cond: object
    body: List[object]
    elifs: List[Tuple[object, List[object]]] = field(default_factory=list)
    else_body: List[object] = field(default_factory=list)
    line: int = 0
    col: int = 0


@dataclass
class While:
    cond: object
    body: List[object]
    line: int = 0
    col: int = 0


@dataclass
class Repeat:
    count: object
    body: List[object]
    line: int = 0
    col: int = 0


@dataclass
class ForEach:
    var: str
    iterable: object
    body: List[object]
    line: int = 0
    col: int = 0


@dataclass
class TryCatch:
    try_body: List[object]
    err_var: Optional[str] = None
    catch_body: List[object] = field(default_factory=list)
    line: int = 0
    col: int = 0


@dataclass
class Break:
    line: int = 0
    col: int = 0


@dataclass
class Continue:
    line: int = 0
    col: int = 0


@dataclass
class Lunas:
    target: str
    line: int = 0
    col: int = 0


@dataclass
class ExprStmt:
    expr: object
    line: int = 0
    col: int = 0


@dataclass
class Program:
    body: List[object] = field(default_factory=list)
