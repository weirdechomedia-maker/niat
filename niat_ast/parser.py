from typing import List, Tuple
from .lexer import Token, tokenize
from .ast_nodes import (
    Program, Assign, IndexAssign, FuncDef, Return, Print, Save, Append, Exec,
    Import, If, While, Repeat, ForEach, TryCatch, Break, Continue, Lunas, ExprStmt,
    IntLit, FloatLit, StringLit, BoolLit, Var, ListLit, DictLit,
    UnaryOp, BinOp, Call, Index, Member, SumList, Borrow, Move,
)

ASSIGN_OPS = {
    "EQ": "=",
    "PLUSEQ": "+=",
    "MINUSEQ": "-=",
    "STAREQ": "*=",
    "SLASHEQ": "/=",
}

COMP_OPS = {
    "EQEQ": "==",
    "NEQ": "!=",
    "LT": "<",
    "LTE": "<=",
    "GT": ">",
    "GTE": ">=",
}

NON_ARG_WORDS = {"dan", "and", "atau", "or", "ke", "to", "di", "in", "kali", "times", "sampai"}


class ParseError(Exception):
    def __init__(self, message: str, line: int, col: int):
        super().__init__(f"[Baris {line}, Kolom {col}] {message}")
        self.line = line
        self.col = col


class Parser:
    def __init__(self, tokens: List[Token]):
        self.tokens = tokens
        self.pos = 0

    @property
    def cur(self) -> Token:
        return self.tokens[self.pos]

    def peek(self, offset: int = 1) -> Token:
        idx = self.pos + offset
        if idx >= len(self.tokens):
            return self.tokens[-1]
        return self.tokens[idx]

    def advance(self) -> Token:
        tok = self.tokens[self.pos]
        if self.pos < len(self.tokens) - 1:
            self.pos += 1
        return tok

    def expect(self, kind: str, msg: str = "") -> Token:
        if self.cur.kind != kind:
            detail = msg or f"Diharapkan {kind}, ditemukan {self.cur.kind} ({self.cur.value!r})"
            raise ParseError(detail, self.cur.line, self.cur.col)
        return self.advance()

    def skip_newlines(self):
        while self.cur.kind in ("NEWLINE", "SEMI"):
            self.advance()

    def expect_eol(self):
        if self.cur.kind in ("NEWLINE", "SEMI"):
            self.skip_newlines()
        elif self.cur.kind != "EOF":
            raise ParseError(
                f"Diharapkan akhir baris, ditemukan {self.cur.kind} ({self.cur.value!r})",
                self.cur.line, self.cur.col,
            )

    def parse_rentang(self, kw, var_tok) -> list:
        # untuk i dari A sampai B (inklusif) diubah menjadi while, aman untuk 'lanjut'
        self.advance()
        awal = self.parse_expr()
        if not self._is_kw("sampai", "to"):
            raise ParseError("Diharapkan kata kunci 'sampai' atau 'to'", self.cur.line, self.cur.col)
        self.advance()
        akhir = self.parse_expr()
        self.expect_eol()
        body = self.parse_block(("selesai", "end"))
        if not self._is_kw("selesai", "end"):
            raise ParseError("Blok untuk/for belum ditutup dengan selesai/end", kw.line, kw.col)
        self.advance()
        self.expect_eol()
        pos = dict(line=kw.line, col=kw.col)
        n, batas = f"niat_r{kw.line}_{kw.col}_n", f"niat_r{kw.line}_{kw.col}_akhir"
        satu = IntLit(value=1, **pos)
        kepala = [
            Assign(name=n, op="+=", value=satu, **pos),
            Assign(name=var_tok.value, op="=", value=Var(name=n, **pos), **pos),
        ]
        return [
            Assign(name=n, op="=", value=BinOp(op="-", left=awal, right=satu, **pos), **pos),
            Assign(name=batas, op="=", value=akhir, **pos),
            While(cond=BinOp(op="<", left=Var(name=n, **pos), right=Var(name=batas, **pos), **pos),
                  body=kepala + body, **pos),
        ]

    def _is_kw(self, *names: str) -> bool:
        return self.cur.kind == "IDENT" and self.cur.value in names

    def _is_assign_ahead(self) -> bool:
        return self.peek(1).kind in ASSIGN_OPS

    def _is_append_stmt(self) -> bool:
        if self.peek(1).kind != "LPAREN":
            return True
        k = 1
        depth = 0
        while True:
            t = self.peek(k)
            if t.kind == "EOF" or (t.kind == "NEWLINE" and depth == 0):
                return False
            if t.kind in ("LPAREN", "LBRACK", "LBRACE"):
                depth += 1
            elif t.kind in ("RPAREN", "RBRACK", "RBRACE"):
                depth = max(0, depth - 1)
            elif depth == 0 and t.kind == "IDENT" and t.value in ("ke", "to"):
                return True
            k += 1

    def parse_program(self) -> Program:
        self.skip_newlines()
        body = []
        while self.cur.kind != "EOF":
            stmt = self.parse_stmt()
            body.extend(stmt if isinstance(stmt, list) else [stmt])
            self.skip_newlines()
        return Program(body=body)

    def parse_block(self, stop_words: Tuple[str, ...]) -> List[object]:
        self.skip_newlines()
        stmts = []
        while self.cur.kind != "EOF":
            if self.cur.kind == "IDENT" and self.cur.value in stop_words and not self._is_assign_ahead():
                break
            stmt = self.parse_stmt()
            stmts.extend(stmt if isinstance(stmt, list) else [stmt])
            self.skip_newlines()
        return stmts

    def parse_stmt(self):
        tok = self.cur
        if tok.kind == "IDENT" and not self._is_assign_ahead():
            w = tok.value
            if w in ("tugas", "def", "func"):
                return self.parse_func_def()
            if w in ("kembali", "return"):
                return self.parse_return()
            if w in ("tampil", "print"):
                return self.parse_print()
            if w in ("simpan", "save"):
                return self.parse_save()
            if w in ("tambah", "append", "push") and self._is_append_stmt():
                return self.parse_append()
            if w in ("jalankan", "exec"):
                return self.parse_exec()
            if w in ("impor", "import"):
                return self.parse_import()
            if w in ("jika", "if"):
                return self.parse_if()
            if w in ("selama", "while"):
                return self.parse_while()
            if w in ("ulangi", "repeat"):
                return self.parse_repeat()
            if w in ("untuk", "for"):
                return self.parse_foreach()
            if w in ("coba", "try"):
                return self.parse_try()
            if w in ("berhenti", "break"):
                self.advance()
                self.expect_eol()
                return Break(line=tok.line, col=tok.col)
            if w in ("lanjut", "continue"):
                self.advance()
                self.expect_eol()
                return Continue(line=tok.line, col=tok.col)
            if w == "lunas" or (w == "release" and self.peek(1).kind not in ASSIGN_OPS and self.peek(1).kind != "LPAREN"):
                self.advance()
                if self.cur.kind != "IDENT":
                    raise ParseError(f"Diharapkan nama variabel pinjaman setelah '{w}'", self.cur.line, self.cur.col)
                t_tok = self.advance()
                self.expect_eol()
                return Lunas(target=t_tok.value, line=tok.line, col=tok.col)
            if w in ("lain", "else", "selain", "elif", "selesai", "end", "tangkap", "catch"):
                raise ParseError(f"Kata kunci '{w}' tidak terduga di luar blok yang sesuai", tok.line, tok.col)

        expr = self.parse_expr()
        if self.cur.kind in ASSIGN_OPS:
            op_tok = self.advance()
            op = ASSIGN_OPS[op_tok.kind]
            rhs = self.parse_expr()
            self.expect_eol()
            if isinstance(expr, Var):
                return Assign(name=expr.name, op=op, value=rhs, line=tok.line, col=tok.col)
            if isinstance(expr, Index):
                return IndexAssign(target=expr.target, index=expr.index, op=op, value=rhs, line=tok.line, col=tok.col)
            raise ParseError("Target assignment tidak valid", tok.line, tok.col)

        self.expect_eol()
        return ExprStmt(expr=expr, line=tok.line, col=tok.col)

    def parse_func_def(self) -> FuncDef:
        kw = self.advance()
        name_tok = self.expect("IDENT", "Diharapkan nama fungsi")
        self.expect("LPAREN")
        self.skip_newlines()
        params = []
        if self.cur.kind != "RPAREN":
            while True:
                p = self.expect("IDENT", "Diharapkan nama parameter")
                params.append(p.value)
                self.skip_newlines()
                if self.cur.kind == "COMMA":
                    self.advance()
                    self.skip_newlines()
                else:
                    break
        self.expect("RPAREN")
        self.expect_eol()
        body = self.parse_block(("selesai", "end"))
        if not self._is_kw("selesai", "end"):
            raise ParseError(f"Blok fungsi '{name_tok.value}' belum ditutup dengan selesai/end", kw.line, kw.col)
        self.advance()
        self.expect_eol()
        return FuncDef(name=name_tok.value, params=params, body=body, line=kw.line, col=kw.col)

    def parse_return(self) -> Return:
        kw = self.advance()
        if self.cur.kind in ("NEWLINE", "SEMI", "EOF"):
            self.expect_eol()
            return Return(value=None, line=kw.line, col=kw.col)
        val = self.parse_expr()
        self.expect_eol()
        return Return(value=val, line=kw.line, col=kw.col)

    def parse_print(self) -> Print:
        kw = self.advance()
        args = []
        if self.cur.kind not in ("NEWLINE", "SEMI", "EOF"):
            args.append(self.parse_expr())
            while self.cur.kind == "COMMA":
                self.advance()
                args.append(self.parse_expr())
        self.expect_eol()
        return Print(args=args, line=kw.line, col=kw.col)

    def parse_save(self) -> Save:
        kw = self.advance()
        path = self.parse_postfix()
        if self.cur.kind == "COMMA":
            self.advance()
        val = self.parse_expr()
        self.expect_eol()
        return Save(path=path, value=val, line=kw.line, col=kw.col)

    def parse_append(self) -> Append:
        kw = self.advance()
        val = self.parse_expr()
        if not self._is_kw("ke", "to"):
            raise ParseError("Diharapkan kata kunci 'ke' atau 'to' setelah nilai tambah", self.cur.line, self.cur.col)
        self.advance()
        target = self.parse_postfix()
        self.expect_eol()
        return Append(value=val, target=target, line=kw.line, col=kw.col)

    def parse_exec(self) -> Exec:
        kw = self.advance()
        cmd = self.parse_expr()
        self.expect_eol()
        return Exec(cmd=cmd, line=kw.line, col=kw.col)

    def parse_import(self) -> Import:
        kw = self.advance()
        if self.cur.kind == "STRING":
            mod = self.advance().value
        elif self.cur.kind == "IDENT":
            parts = [self.advance().value]
            while self.cur.kind == "DOT" and self.peek(1).kind == "IDENT":
                self.advance()
                parts.append(self.advance().value)
            mod = ".".join(parts)
        else:
            raise ParseError("Diharapkan nama file atau modul setelah impor", self.cur.line, self.cur.col)
        self.expect_eol()
        return Import(module=mod, line=kw.line, col=kw.col)

    def parse_if(self) -> If:
        kw = self.advance()
        cond = self.parse_expr()
        self.expect_eol()
        stops = ("lain", "else", "elif", "selesai", "end")
        body = self.parse_block(stops)
        elifs = []
        else_body = []

        while self.cur.kind == "IDENT" and not self._is_assign_ahead():
            if self.cur.value in ("lain", "else") and self.peek(1).kind == "IDENT" and self.peek(1).value in ("jika", "if"):
                self.advance()
                self.advance()
                ec = self.parse_expr()
                self.expect_eol()
                eb = self.parse_block(stops)
                elifs.append((ec, eb))
            elif self.cur.value == "elif":
                self.advance()
                ec = self.parse_expr()
                self.expect_eol()
                eb = self.parse_block(stops)
                elifs.append((ec, eb))
            else:
                break

        if self._is_kw("lain", "else") and not self._is_assign_ahead():
            self.advance()
            self.expect_eol()
            else_body = self.parse_block(("selesai", "end"))

        if not self._is_kw("selesai", "end"):
            raise ParseError("Blok jika/if belum ditutup dengan selesai/end", kw.line, kw.col)
        self.advance()
        self.expect_eol()
        return If(cond=cond, body=body, elifs=elifs, else_body=else_body, line=kw.line, col=kw.col)

    def parse_while(self) -> While:
        kw = self.advance()
        cond = self.parse_expr()
        self.expect_eol()
        body = self.parse_block(("selesai", "end"))
        if not self._is_kw("selesai", "end"):
            raise ParseError("Blok selama/while belum ditutup dengan selesai/end", kw.line, kw.col)
        self.advance()
        self.expect_eol()
        return While(cond=cond, body=body, line=kw.line, col=kw.col)

    def parse_repeat(self) -> Repeat:
        kw = self.advance()
        count = self.parse_expr()
        if self._is_kw("kali", "times"):
            self.advance()
        self.expect_eol()
        body = self.parse_block(("selesai", "end"))
        if not self._is_kw("selesai", "end"):
            raise ParseError("Blok ulangi/repeat belum ditutup dengan selesai/end", kw.line, kw.col)
        self.advance()
        self.expect_eol()
        return Repeat(count=count, body=body, line=kw.line, col=kw.col)

    def parse_foreach(self) -> ForEach:
        kw = self.advance()
        if kw.value == "untuk" and self._is_kw("setiap"):
            self.advance()
        elif kw.value == "for" and self._is_kw("each"):
            self.advance()
        var_tok = self.expect("IDENT", "Diharapkan nama variabel iterasi")
        if self._is_kw("dari", "from"):
            return self.parse_rentang(kw, var_tok)
        if not self._is_kw("di", "in"):
            raise ParseError("Diharapkan kata kunci 'di' atau 'in'", self.cur.line, self.cur.col)
        self.advance()
        iterable = self.parse_expr()
        self.expect_eol()
        body = self.parse_block(("selesai", "end"))
        if not self._is_kw("selesai", "end"):
            raise ParseError("Blok untuk setiap/for each belum ditutup dengan selesai/end", kw.line, kw.col)
        self.advance()
        self.expect_eol()
        return ForEach(var=var_tok.value, iterable=iterable, body=body, line=kw.line, col=kw.col)

    def parse_try(self) -> TryCatch:
        kw = self.advance()
        self.expect_eol()
        try_body = self.parse_block(("tangkap", "except", "catch", "selesai", "end"))
        err_var = None
        catch_body = []
        if self._is_kw("tangkap", "except", "catch") and not self._is_assign_ahead():
            self.advance()
            if self.cur.kind == "IDENT":
                err_var = self.advance().value
            self.expect_eol()
            catch_body = self.parse_block(("selesai", "end"))
        if not self._is_kw("selesai", "end"):
            raise ParseError("Blok coba/try belum ditutup dengan selesai/end", kw.line, kw.col)
        self.advance()
        self.expect_eol()
        return TryCatch(try_body=try_body, err_var=err_var, catch_body=catch_body, line=kw.line, col=kw.col)

    # --- Expression parsing (precedence climbing) ---

    def parse_expr(self):
        depth = getattr(self, '_expr_depth', 0) + 1
        if depth > 64:
            raise ParseError('Ekspresi terlalu dalam (melebihi batas 64 tingkat)', self.cur.line, self.cur.col)
        self._expr_depth = depth
        try:
            return self.parse_or()
        finally:
            self._expr_depth = depth - 1

    def parse_or(self):
        left = self.parse_and()
        while self.cur.kind == "OROR" or self._is_kw("atau", "or"):
            op_tok = self.advance()
            right = self.parse_and()
            left = BinOp(op="or", left=left, right=right, line=op_tok.line, col=op_tok.col)
        return left

    def parse_and(self):
        left = self.parse_not()
        while self.cur.kind == "ANDAND" or self._is_kw("dan", "and"):
            op_tok = self.advance()
            right = self.parse_not()
            left = BinOp(op="and", left=left, right=right, line=op_tok.line, col=op_tok.col)
        return left

    def parse_not(self):
        if self.cur.kind == "BANG" or self._is_kw("bukan", "not"):
            op_tok = self.advance()
            operand = self.parse_not()
            return UnaryOp(op="not", operand=operand, line=op_tok.line, col=op_tok.col)
        return self.parse_comparison()

    def parse_comparison(self):
        left = self.parse_additive()
        while self.cur.kind in COMP_OPS:
            op_tok = self.advance()
            right = self.parse_additive()
            left = BinOp(op=COMP_OPS[op_tok.kind], left=left, right=right, line=op_tok.line, col=op_tok.col)
        return left

    def parse_additive(self):
        left = self.parse_multiplicative()
        while self.cur.kind in ("PLUS", "MINUS"):
            op_tok = self.advance()
            right = self.parse_multiplicative()
            left = BinOp(op=op_tok.value, left=left, right=right, line=op_tok.line, col=op_tok.col)
        return left

    def parse_multiplicative(self):
        left = self.parse_unary()
        while self.cur.kind in ("STAR", "SLASH", "PERCENT"):
            op_tok = self.advance()
            right = self.parse_unary()
            left = BinOp(op=op_tok.value, left=left, right=right, line=op_tok.line, col=op_tok.col)
        return left

    def parse_unary(self):
        if self.cur.kind in ("MINUS", "PLUS"):
            op_tok = self.advance()
            operand = self.parse_unary()
            return UnaryOp(op=op_tok.value, operand=operand, line=op_tok.line, col=op_tok.col)
        return self.parse_postfix()

    def parse_postfix(self):
        node = self.parse_primary()
        while True:
            if self.cur.kind == "LPAREN" and isinstance(node, Member):
                raise ParseError(
                    f"Method call '.{node.attr}(...)' tidak didukung di compiler AST/WASM",
                    self.cur.line,
                    self.cur.col,
                )
            if self.cur.kind == "LPAREN" and isinstance(node, Var):
                self.advance()
                self.skip_newlines()
                args = []
                if self.cur.kind != "RPAREN":
                    while True:
                        args.append(self.parse_expr())
                        self.skip_newlines()
                        if self.cur.kind == "COMMA":
                            self.advance()
                            self.skip_newlines()
                        else:
                            break
                self.expect("RPAREN")
                node = Call(name=node.name, args=args, line=node.line, col=node.col)
            elif self.cur.kind == "LBRACK":
                br = self.advance()
                idx_expr = self.parse_expr()
                self.expect("RBRACK")
                node = Index(target=node, index=idx_expr, line=br.line, col=br.col)
            elif self.cur.kind == "DOT" and self.peek(1).kind == "IDENT":
                dot = self.advance()
                attr = self.advance().value
                node = Member(target=node, attr=attr, line=dot.line, col=dot.col)
            else:
                break
        return node

    def parse_primary(self):
        tok = self.cur

        if tok.kind == "INT":
            self.advance()
            try:
                val = int(tok.value)
            except ValueError:
                raise ParseError("Literal bilangan bulat tidak valid atau terlalu besar", tok.line, tok.col)
            return IntLit(value=val, line=tok.line, col=tok.col)

        if tok.kind == "FLOAT":
            self.advance()
            try:
                val = float(tok.value)
            except ValueError:
                raise ParseError("Literal desimal tidak valid", tok.line, tok.col)
            return FloatLit(value=val, raw=tok.value, line=tok.line, col=tok.col)

        if tok.kind == "STRING":
            self.advance()
            return StringLit(value=tok.value, line=tok.line, col=tok.col)

        if tok.kind == "LPAREN":
            self.advance()
            self.skip_newlines()
            expr = self.parse_expr()
            self.skip_newlines()
            self.expect("RPAREN")
            return expr

        if tok.kind == "LBRACK":
            self.advance()
            self.skip_newlines()
            items = []
            if self.cur.kind != "RBRACK":
                while True:
                    items.append(self.parse_expr())
                    self.skip_newlines()
                    if self.cur.kind == "COMMA":
                        self.advance()
                        self.skip_newlines()
                        if self.cur.kind == "RBRACK":
                            break
                    else:
                        break
            self.expect("RBRACK")
            return ListLit(items=items, line=tok.line, col=tok.col)

        if tok.kind == "LBRACE":
            self.advance()
            self.skip_newlines()
            pairs = []
            if self.cur.kind != "RBRACE":
                while True:
                    if self.cur.kind == "IDENT" and self.peek(1).kind == "COLON":
                        kt = self.advance()
                        key = StringLit(value=kt.value, line=kt.line, col=kt.col)
                    else:
                        key = self.parse_expr()
                    self.expect("COLON")
                    val = self.parse_expr()
                    pairs.append((key, val))
                    self.skip_newlines()
                    if self.cur.kind == "COMMA":
                        self.advance()
                        self.skip_newlines()
                        if self.cur.kind == "RBRACE":
                            break
                    else:
                        break
            self.expect("RBRACE")
            return DictLit(pairs=pairs, line=tok.line, col=tok.col)

        if tok.kind == "IDENT":
            if tok.value in ("benar", "true"):
                self.advance()
                return BoolLit(value=True, line=tok.line, col=tok.col)
            if tok.value in ("salah", "false"):
                self.advance()
                return BoolLit(value=False, line=tok.line, col=tok.col)
            if tok.value == "jumlah" and self.peek(1).kind == "IDENT" and self.peek(1).value == "dari":
                self.advance()
                self.advance()
                target = self.parse_postfix()
                return SumList(target=target, line=tok.line, col=tok.col)
            if tok.value in ("hutang", "borrow"):
                if self.peek(1).kind == "IDENT" and self.peek(1).value in ("ubah", "mut"):
                    if self.peek(2).kind != "IDENT":
                        bad = self.peek(2)
                        raise ParseError(f"Diharapkan nama variabel setelah '{tok.value} {self.peek(1).value}'", bad.line, bad.col)
                    self.advance()
                    self.advance()
                    t_tok = self.advance()
                    return Borrow(target=t_tok.value, mutable=True, line=tok.line, col=tok.col)
                if self.peek(1).kind == "IDENT" and self.peek(1).value not in NON_ARG_WORDS:
                    self.advance()
                    t_tok = self.advance()
                    return Borrow(target=t_tok.value, mutable=False, line=tok.line, col=tok.col)
            if tok.value in ("oper", "move"):
                if self.peek(1).kind == "IDENT" and self.peek(1).value not in NON_ARG_WORDS:
                    self.advance()
                    t_tok = self.advance()
                    return Move(target=t_tok.value, line=tok.line, col=tok.col)
            if tok.value in ("tanya", "input", "baca", "read") and self.peek(1).kind != "LPAREN":
                nxt = self.peek(1)
                if nxt.kind in ("STRING", "IDENT", "INT", "FLOAT") and not (nxt.kind == "IDENT" and nxt.value in NON_ARG_WORDS):
                    self.advance()
                    arg = self.parse_postfix()
                    return Call(name=tok.value, args=[arg], line=tok.line, col=tok.col)
            self.advance()
            return Var(name=tok.value, line=tok.line, col=tok.col)

        raise ParseError(f"Token tidak terduga: {tok.kind} ({tok.value!r})", tok.line, tok.col)


def parse(source: str) -> Program:
    tokens, lex_errors = tokenize(source)
    if lex_errors:
        raise lex_errors[0]
    return Parser(tokens).parse_program()
