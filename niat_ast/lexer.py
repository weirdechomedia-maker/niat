from dataclasses import dataclass

TWO_CHAR_OPS = {
    "==": "EQEQ",
    "!=": "NEQ",
    "<=": "LTE",
    ">=": "GTE",
    "+=": "PLUSEQ",
    "-=": "MINUSEQ",
    "*=": "STAREQ",
    "/=": "SLASHEQ",
    "&&": "ANDAND",
    "||": "OROR",
}

ONE_CHAR_TOKS = {
    "+": "PLUS",
    "-": "MINUS",
    "*": "STAR",
    "/": "SLASH",
    "%": "PERCENT",
    "=": "EQ",
    "<": "LT",
    ">": "GT",
    "!": "BANG",
    "(": "LPAREN",
    ")": "RPAREN",
    "[": "LBRACK",
    "]": "RBRACK",
    "{": "LBRACE",
    "}": "RBRACE",
    ",": "COMMA",
    ":": "COLON",
    ".": "DOT",
    ";": "SEMI",
}


@dataclass(frozen=True)
class Token:
    kind: str
    value: str
    line: int
    col: int


class LexError(Exception):
    def __init__(self, message: str, line: int, col: int):
        super().__init__(f"[Baris {line}, Kolom {col}] {message}")
        self.line = line
        self.col = col


def tokenize(source: str):
    src = source.replace("\r\n", "\n").replace("\r", "\n")
    tokens = []
    errors = []
    n = len(src)
    i = 0
    line = 1
    col = 1

    while i < n:
        ch = src[i]

        if ch in (" ", "\t"):
            i += 1
            col += 1
            continue

        if ch == "\n":
            if tokens and tokens[-1].kind != "NEWLINE":
                tokens.append(Token("NEWLINE", "\n", line, col))
            i += 1
            line += 1
            col = 1
            continue

        if ch == "#":
            while i < n and src[i] != "\n":
                i += 1
                col += 1
            continue

        if ch in ('"', "'"):
            quote = ch
            start_line, start_col = line, col
            buf = []
            i += 1
            col += 1
            closed = False
            while i < n:
                c = src[i]
                if c == "\\" and i + 1 < n and src[i + 1] != "\n":
                    nxt = src[i + 1]
                    if nxt == "n":
                        buf.append("\n")
                    elif nxt == "t":
                        buf.append("\t")
                    elif nxt == "r":
                        buf.append("\r")
                    elif nxt == "\\":
                        buf.append("\\")
                    elif nxt == quote:
                        buf.append(quote)
                    else:
                        buf.append("\\")
                        buf.append(nxt)
                    i += 2
                    col += 2
                    continue
                if c == quote:
                    i += 1
                    col += 1
                    closed = True
                    break
                if c == "\n":
                    errors.append(LexError("String tidak ditutup sebelum akhir baris", start_line, start_col))
                    break
                buf.append(c)
                i += 1
                col += 1
            if not closed and i >= n:
                errors.append(LexError("String tidak ditutup sampai EOF", start_line, start_col))
            tokens.append(Token("STRING", "".join(buf), start_line, start_col))
            continue

        if "0" <= ch <= "9":
            start_line, start_col = line, col
            start = i
            if ch == "0" and i + 1 < n and src[i + 1] in ("x", "X"):
                i += 2
                col += 2
                hex_start = i
                while i < n and src[i] in "0123456789abcdefABCDEF":
                    i += 1
                    col += 1
                if i == hex_start:
                    errors.append(LexError("Literal heksadesimal tidak valid", start_line, start_col))
                else:
                    try:
                        tokens.append(Token("INT", str(int(src[start:i], 16)), start_line, start_col))
                    except ValueError:
                        errors.append(LexError("Literal heksadesimal terlalu besar", start_line, start_col))
                continue
            while i < n and "0" <= src[i] <= "9":
                i += 1
                col += 1
            kind = "INT"
            if i < n and src[i] == "." and i + 1 < n and "0" <= src[i + 1] <= "9":
                kind = "FLOAT"
                i += 1
                col += 1
                while i < n and "0" <= src[i] <= "9":
                    i += 1
                    col += 1
            tokens.append(Token(kind, src[start:i], start_line, start_col))
            continue

        if ch.isalpha() or ch == "_":
            start_line, start_col = line, col
            start = i
            while i < n and (src[i].isalnum() or src[i] == "_"):
                i += 1
                col += 1
            tokens.append(Token("IDENT", src[start:i], start_line, start_col))
            continue

        two = src[i:i + 2]
        if two in TWO_CHAR_OPS:
            tokens.append(Token(TWO_CHAR_OPS[two], two, line, col))
            i += 2
            col += 2
            continue

        if ch in ONE_CHAR_TOKS:
            tokens.append(Token(ONE_CHAR_TOKS[ch], ch, line, col))
            i += 1
            col += 1
            continue

        errors.append(LexError(f"Karakter tidak dikenal: {ch!r}", line, col))
        i += 1
        col += 1

    if tokens and tokens[-1].kind != "NEWLINE":
        tokens.append(Token("NEWLINE", "\n", line, col))
    tokens.append(Token("EOF", "", line, col))
    return tokens, errors
