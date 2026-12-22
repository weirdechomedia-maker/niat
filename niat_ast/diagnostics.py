"""Rust-style error diagnostic formatter for Niat compiler."""
import re
from typing import Optional


def _suggest_hint(message: str) -> Optional[str]:
    low = message.lower()
    if "method call" in low:
        return "gunakan fungsi biasa (mis. fungsi(data, nilai)) atau flat buffer (st[i]) untuk target freestanding WASM."
    if "belum ditutup dengan selesai/end" in low:
        return "tambahkan 'selesai' (ID) atau 'end' (EN) untuk menutup blok ini."
    if "string tidak ditutup" in low:
        return "pastikan setiap tanda kutip ganda (\") memiliki pasangan penutup."
    if "karakter tidak dikenal" in low:
        return "hapus karakter ilegal tersebut atau bungkus di dalam string \"...\"."
    if "target assignment tidak valid" in low:
        return "sisi kiri '=' hanya boleh berupa nama variabel atau akses indeks (mis. a[0])."
    if "butuh " in low and "argumen" in low:
        return "periksa kembali jumlah parameter pada definisi 'tugas' dan argumen saat memanggilnya."
    if "belum diinisialisasi" in low:
        return "beri nilai awal (mis. x = 0 atau x = \"\") sebelum variabel ini dibaca."
    if "dipindahkan ('oper')" in low or "sudah dipindahkan" in low:
        return "gunakan 'hutang' bila hanya ingin meminjam sementara, atau isi ulang variabel sebelum dipakai lagi."
    if "sedang dihutang" in low or "pinjaman baca" in low or "hutang ubah" in low:
        return "tutup pinjaman dengan 'lunas <nama>' terlebih dahulu, atau gunakan 'hutang ubah' bila perlu memodifikasi."
    if "sudah lunas" in low or "bukan pinjaman" in low or "mengembalikan pinjaman" in low:
        return "pastikan variabel berasal dari 'hutang'/'hutang ubah' yang masih aktif dan belum ditutup dengan 'lunas'."
    return None


def format_diagnostic(
    file_path: str,
    source: str,
    message: str,
    line: int,
    col: int,
    code: str = "E0001",
    use_color: bool = False,
) -> str:
    red = "\033[1;31m" if use_color else ""
    blue = "\033[1;34m" if use_color else ""
    cyan = "\033[1;36m" if use_color else ""
    reset = "\033[0m" if use_color else ""

    # Bersihkan prefix "[Baris X, Kolom Y] " jika sudah ada di message
    clean_msg = re.sub(r"^\[Baris \d+,\s*Kolom \d+\]\s*", "", message).strip()
    lines = source.splitlines()
    src_line = lines[line - 1] if 1 <= line <= len(lines) else ""
    gutter_w = max(2, len(str(max(1, line))))
    pad = " " * gutter_w
    caret_pos = max(0, min(col - 1, len(src_line))) if src_line else max(0, col - 1)
    caret_line = " " * caret_pos + "^"

    out = [
        f"{red}error[{code}]{reset}: {clean_msg}",
        f"{pad}{blue}-->{reset} {file_path}:{line}:{col}",
        f"{pad} {blue}|{reset}",
        f"{blue}{line:>{gutter_w}} |{reset} {src_line}",
        f"{pad} {blue}|{reset} {red}{caret_line}{reset}",
    ]
    hint = _suggest_hint(clean_msg)
    if hint:
        out.append(f"{pad} {cyan}={reset} {cyan}help{reset}: {hint}")
    return "\n".join(out)
