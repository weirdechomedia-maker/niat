import os
import subprocess
import sys
from .codegen_c import load_source_with_imports, transpile_ast_to_c


def build_ast(file_nt: str, keep_c: bool = False, output: str = ""):
    kode = load_source_with_imports(file_nt)
    if output:
        out_bin = os.path.abspath(output)
        out_dir = os.path.dirname(out_bin)
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)
        file_c = out_bin + ".c"
        label_bin = output
    else:
        out_bin = os.path.splitext(os.path.basename(file_nt))[0]
        file_c = out_bin + ".c"
        label_bin = out_bin

    kode_c = transpile_ast_to_c(kode)
    with open(file_c, "w", encoding="utf-8") as f:
        f.write(kode_c)

    print(f"[Niat v1.3-AST] Generated {file_c} -> compiling binary '{label_bin}'...")
    gcc_cmd = ["gcc", "-O3", "-march=native", "-flto", "-s", file_c, "-o", out_bin]
    if kode_c.count("niat_fmod(") > 1:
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
    print(f"[Niat v1.3-AST] Selesai! Ukuran binary '{label_bin}': {ukuran:,} bytes ({ukuran/1024:.1f} KB) {c_status}")


def main():
    raw_args = sys.argv[1:]
    keep_c = False
    build = False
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
    build_ast(files[0], keep_c=keep_c, output=output)


if __name__ == "__main__":
    main()
