import sys
import re

def normalisasi_bilingual(kode):
    """Ubah keyword Bahasa Inggris di awal baris menjadi keyword Niat (ID), tanpa menyentuh string literal."""
    hasil = []
    exact_map = {
        "else": "lain",
        "end": "selesai",
        "break": "berhenti",
        "continue": "lanjut",
        "try": "coba",
        "except": "tangkap",
        "catch": "tangkap",
    }
    prefix_map = [
        ("for each ", "untuk setiap "),
        ("else if ", "lain jika "),
        ("print ", "tampil "),
        ("if ", "jika "),
        ("while ", "selama "),
        ("repeat ", "ulangi "),
        ("def ", "tugas "),
        ("func ", "tugas "),
        ("return ", "kembali "),
        ("import ", "impor "),
        ("append ", "tambah "),
        ("push ", "tambah "),
        ("save ", "simpan "),
        ("exec ", "jalankan "),
    ]
    for baris in kode.splitlines():
        lstrip = baris.lstrip()
        indent = baris[:len(baris) - len(lstrip)]
        low = lstrip.strip()
        if low in exact_map:
            hasil.append(indent + exact_map[low])
            continue
        diganti = False
        for en_p, id_p in prefix_map:
            if lstrip.startswith(en_p):
                lstrip = id_p + lstrip[len(en_p):]
                diganti = True
                break
        # Alias untuk input() / tanya di sisi kanan assignment (tanpa menyentuh isi tanda kutip)
        if not diganti and " = input " in lstrip:
            lstrip = lstrip.replace(" = input ", " = tanya ", 1)
        elif not diganti and " = read " in lstrip:
            lstrip = lstrip.replace(" = read ", " = baca ", 1)
        hasil.append(indent + lstrip)
    return "\n".join(hasil)

import os
import subprocess

# ==========================================
# PREPROCESSOR: IMPOR MODUL (impor "file.nt")
# ==========================================
def proses_impor(file_path, sudah_diimpor=None):
    if sudah_diimpor is None:
        sudah_diimpor = set()
    abs_path = os.path.abspath(file_path)
    if abs_path in sudah_diimpor:
        return ""
    if not os.path.exists(abs_path):
        print(f"[Niat Error] Modul '{file_path}' tidak ditemukan.")
        sys.exit(1)
    sudah_diimpor.add(abs_path)
    base_dir = os.path.dirname(abs_path)

    with open(abs_path, 'r', encoding='utf-8') as f:
        baris_list = f.read().splitlines()

    hasil = []
    stdlib_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stdlib")
    for baris in baris_list:
        m = re.match(r'^\s*(?:impor|import)\s+"([^"]+)"\s*$', baris)
        if m:
            target = m.group(1)
            candidates = [target] if target.endswith(".nt") else [target, target + ".nt"]
            resolved = None
            for cand in candidates:
                if os.path.isabs(cand):
                    if os.path.exists(cand):
                        resolved = cand
                        break
                else:
                    local_c = os.path.join(base_dir, cand)
                    std_c = os.path.join(stdlib_dir, cand)
                    if os.path.exists(local_c):
                        resolved = local_c
                        break
                    if os.path.exists(std_c):
                        resolved = std_c
                        break
            target_path = resolved if resolved else (target if os.path.isabs(target) else os.path.join(base_dir, target))
            hasil.append(proses_impor(target_path, sudah_diimpor))
        else:
            hasil.append(baris)
    return "\n".join(hasil)

# ==========================================
# MODE 1: INTERPRETER (niat run file.nt)
# ==========================================
class NiatReturn(Exception):
    def __init__(self, value):
        self.value = value

class NiatBreak(Exception):
    pass

class NiatContinue(Exception):
    pass

def ubah_rentang(kode):
    """untuk i dari A sampai B  ->  bentuk 'selama' untuk interpreter."""
    pola = re.compile(r'^(\s*)(?:untuk|for)\s+(\w+)\s+(?:dari|from)\s+(.+?)\s+(?:sampai|to)\s+(.+?)\s*$')
    hasil = []
    for nomor, baris in enumerate(kode.splitlines()):
        m = pola.match(baris)
        if not m:
            hasil.append(baris)
            continue
        ind, var, awal, akhir = m.groups()
        n, batas = f"niat_r{nomor}_n", f"niat_r{nomor}_akhir"
        hasil += [f"{ind}{n} = ({awal}) - 1", f"{ind}{batas} = {akhir}",
                  f"{ind}selama {n} < {batas}", f"{ind}{n} += 1", f"{ind}{var} = {n}"]
    return "\n".join(hasil)

def jalankan_niat(kode, cli_args=None):
    borrow_aliases = {}
    kode = ubah_rentang(normalisasi_bilingual(kode))
    env = {"args": list(cli_args or []), "jumlah_arg": len(cli_args or [])}
    _in_try = [False]
    fungsi = {}
    baris_list = kode.splitlines()

    def cari_selesai(start, end):
        level = 0
        pos_lain = -1
        j = start + 1
        while j < end:
            b = baris_list[j].strip()
            if b.startswith(("jika ", "ulangi ", "untuk setiap ", "selama ", "tugas ")) or b == "coba":
                level += 1
            elif b == "selesai":
                if level == 0:
                    return pos_lain, j
                level -= 1
            elif b == "lain" and level == 0:
                pos_lain = j
            j += 1
        return pos_lain, end

    def _panggil_fungsi_vals(nama_fn, arg_vals):
        param_names, f_start, f_end = fungsi[nama_fn]
        env_lama = env.copy()
        borrow_lama = dict(borrow_aliases)
        borrow_aliases.clear()
        for p, v in zip(param_names, arg_vals):
            env[p] = v
        ret_val = None
        try:
            eksekusi_blok(f_start, f_end)
        except NiatReturn as r:
            ret_val = r.value
        env.clear()
        env.update(env_lama)
        borrow_aliases.clear()
        borrow_aliases.update(borrow_lama)
        return ret_val

    def panggil_fungsi(nama_fn, arg_str):
        arg_vals = [evaluasi_ekspresi(a) for a in _split_call_args(arg_str) if a.strip()]
        return _panggil_fungsi_vals(nama_fn, arg_vals)

    def evaluasi_ekspresi(eksp):
        eksp = eksp.strip()
        for _bk, _bt in borrow_aliases.items():
            if _bt in env:
                env[_bk] = env[_bt]
        m_oper = re.match(r'^(?:oper|move)\s+(\w+)$', eksp)
        if m_oper:
            return env.get(m_oper.group(1), m_oper.group(1))
        m_hm = re.match(r'^(?:hutang|borrow)\s+(?:ubah|mut)\s+(\w+)$', eksp)
        if m_hm:
            return env.get(m_hm.group(1), m_hm.group(1))
        m_hr = re.match(r'^(?:hutang|borrow)\s+(\w+)$', eksp)
        if m_hr:
            return env.get(m_hr.group(1), m_hr.group(1))

        m_tanya = re.match(r'^tanya\s+"([^"]*)"$', eksp)
        if m_tanya:
            return input(m_tanya.group(1))

        def _niat_angka(s):
            s = str(s)
            if not re.fullmatch(r'\s*[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?\s*', s, re.ASCII):
                if not _in_try[0]:
                    print(f"[Niat Error] '{s}' bukan angka.", file=sys.stderr)
                sys.exit(1)
            return float(s)

        def _niat_baca_file(path):
            path = str(path)
            if not os.path.exists(path):
                if not _in_try[0]:
                    print(f"[Niat Error] File '{path}' tidak ditemukan.")
                sys.exit(1)
            with open(path, 'r', encoding='utf-8') as f:
                return f.read()

        m_baca = re.match(r'^baca\s+"([^"]+)"$', eksp)
        if m_baca:
            return _niat_baca_file(m_baca.group(1))
        m_baca_v = re.match(r'^baca\s+(\w+)$', eksp)
        if m_baca_v:
            return _niat_baca_file(env.get(m_baca_v.group(1), m_baca_v.group(1)))

        m_jml_teks = re.match(r'^jumlah\s+dari\s*\(\s*angka\s+di\s+(\w+)\s*\)$', eksp)
        if m_jml_teks:
            var_nama = m_jml_teks.group(1)
            teks = str(env.get(var_nama, ""))
            angka_list = re.findall(r'-?\d+(?:\.\d+)?', teks)
            return sum(float(x) if '.' in x else int(x) for x in angka_list)

        m_jml_list = re.match(r'^jumlah\s+dari\s+(\w+)$', eksp)
        if m_jml_list:
            data = env.get(m_jml_list.group(1), [])
            return sum(data) if isinstance(data, list) else 0

        m_len = re.match(r'^(?:panjang|len)\(\s*(\w+)\s*\)$', eksp)
        if m_len:
            return len(env.get(m_len.group(1), []))

        top_call = _parse_top_call(eksp)
        if top_call and top_call[0] in fungsi:
            return panggil_fungsi(top_call[0], top_call[1])

        if eksp.startswith('"') and eksp.endswith('"') and '+' not in eksp:
            return eksp[1:-1]

        try:
            niat_builtins = {
                "rapikan": lambda s: str(s).strip(),
                "trim": lambda s: str(s).strip(),
                "besar": lambda s: str(s).upper(),
                "upper": lambda s: str(s).upper(),
                "kecil": lambda s: str(s).lower(),
                "lower": lambda s: str(s).lower(),
                "ganti": lambda s, a, b: str(s).replace(str(a), str(b)),
                "replace": lambda s, a, b: str(s).replace(str(a), str(b)),
                "len": len,
                "panjang": len,
                "cari": lambda s, k: str(s).find(str(k)),
                "angka": _niat_angka,
                "pisah": lambda s, sep: list(str(s)) if str(sep) == "" else str(s).split(str(sep)),
                "gabung": lambda lst, sep: str(sep).join(str(x) for x in lst),
                "baca": _niat_baca_file,
                "read": _niat_baca_file,
            }
            user_fns = {
                _fn: (lambda *a, _n=_fn: _panggil_fungsi_vals(_n, list(a)))
                for _fn in fungsi
            }
            return eval(eksp, {"__builtins__": {}, **niat_builtins, **user_fns}, env)
        except Exception:
            # Gabungan teks + angka, mis. "- Rp " + item (samakan dengan build native)
            bagian = split_concat_terms(eksp)
            if len(bagian) > 1 and all(bagian) and any(b.startswith('"') and b.endswith('"') for b in bagian):
                return "".join(str(evaluasi_ekspresi(b)) for b in bagian)
            return env.get(eksp, eksp)

    def format_teks(teks):
        def ganti(m):
            kunci = m.group(1).strip()
            return str(env.get(kunci, f"{{{kunci}}}"))
        return re.sub(r'\{([^}]+)\}', ganti, teks)

    def cari_cabang_jika_py(start, end):
        level = 0
        cabang = [("if", start)]
        j = start + 1
        while j < end:
            b = baris_list[j].strip()
            if b.startswith(("jika ", "ulangi ", "untuk setiap ", "selama ", "tugas ")) or b == "coba":
                level += 1
            elif b == "selesai":
                if level == 0:
                    return cabang, j
                level -= 1
            elif level == 0:
                if b.startswith("lain jika "):
                    cabang.append(("elif", j))
                elif b == "lain":
                    cabang.append(("else", j))
            j += 1
        return cabang, end

    def eksekusi_blok(start, end):
        idx = start
        while idx < end:
            baris = baris_list[idx].strip()
            if not baris or baris.startswith("#"):
                idx += 1
                continue

            if baris.startswith("kembali "):
                val = evaluasi_ekspresi(baris[8:].strip())
                raise NiatReturn(val)
            elif baris == "berhenti":
                raise NiatBreak()
            elif baris == "lanjut":
                raise NiatContinue()
            elif re.match(r'^(?:lunas|release)\s+([A-Za-z_]\w*)$', baris):
                _ln = baris.split()[1]
                borrow_aliases.pop(_ln, None)
                env.pop(_ln, None)
                idx += 1
            elif baris.startswith("jalankan "):
                _cmd = baris[9:].strip().strip('"')
                import subprocess as _sp
                _sp.run(_cmd, shell=True)
                idx += 1
            elif baris.startswith("tampil "):
                hasil = evaluasi_ekspresi(baris[7:].strip())
                print(format_teks(hasil) if isinstance(hasil, str) else hasil)
                idx += 1
            elif baris.startswith("tambah "):
                m_tmb = re.match(r'^tambah\s+(.+?)\s+ke\s+(\w+)$', baris)
                if m_tmb:
                    val = evaluasi_ekspresi(m_tmb.group(1))
                    v_list = m_tmb.group(2)
                    if isinstance(val, str):
                        try:
                            val = float(val) if '.' in val else int(val)
                        except ValueError:
                            pass
                    _tlist = borrow_aliases.get(v_list, v_list)
                    if _tlist not in env or not isinstance(env[_tlist], list):
                        env[_tlist] = []
                    env[_tlist].append(val)
                idx += 1
            elif baris.startswith("simpan "):
                m_simpan_lit = re.match(r'^simpan\s+"([^"]+)"\s+(.+)$', baris)
                m_simpan_var = re.match(r'^simpan\s+(\w+)\s+(.+)$', baris)
                if m_simpan_lit:
                    path = m_simpan_lit.group(1)
                    nilai = evaluasi_ekspresi(m_simpan_lit.group(2))
                elif m_simpan_var:
                    path = str(evaluasi_ekspresi(m_simpan_var.group(1)))
                    nilai = evaluasi_ekspresi(m_simpan_var.group(2))
                else:
                    path, nilai = None, None
                if path is not None:
                    isi_tulis = format_teks(nilai) if isinstance(nilai, str) else str(nilai)
                    with open(path, 'w', encoding='utf-8') as f:
                        f.write(isi_tulis)
                idx += 1
            elif baris.startswith("tugas "):
                m_fn = re.match(r'^tugas\s+(\w+)\(([^)]*)\)$', baris)
                if m_fn:
                    nama_fn = m_fn.group(1)
                    args = [a.strip() for a in m_fn.group(2).split(",") if a.strip()]
                    _, pos_selesai = cari_selesai(idx, end)
                    fungsi[nama_fn] = (args, idx + 1, pos_selesai)
                    idx = pos_selesai + 1
                    continue
                idx += 1
            elif baris.startswith("ulangi "):
                m_ul = re.match(r'^ulangi\s+(.+?)\s+kali$', baris)
                _, pos_selesai = cari_selesai(idx, end)
                if m_ul:
                    jumlah = int(evaluasi_ekspresi(m_ul.group(1)))
                    for _ in range(jumlah):
                        try:
                            eksekusi_blok(idx + 1, pos_selesai)
                        except NiatContinue:
                            continue
                        except NiatBreak:
                            break
                idx = pos_selesai + 1
            elif baris.startswith("selama "):
                kondisi = baris[7:].strip()
                _, pos_selesai = cari_selesai(idx, end)
                while bool(evaluasi_ekspresi(kondisi)):
                    try:
                        eksekusi_blok(idx + 1, pos_selesai)
                    except NiatContinue:
                        continue
                    except NiatBreak:
                        break
                idx = pos_selesai + 1
            elif baris.startswith("untuk setiap "):
                m_fe = re.match(r'^untuk\s+setiap\s+(\w+)\s+(?:di|in)\s+(\w+)$', baris)
                _, pos_selesai = cari_selesai(idx, end)
                if m_fe:
                    var_item, var_sumber = m_fe.group(1), m_fe.group(2)
                    data = env.get(var_sumber, "")
                    items = data.splitlines() if isinstance(data, str) else list(data)
                    lama = env.get(var_item)
                    for item in items:
                        env[var_item] = item
                        try:
                            eksekusi_blok(idx + 1, pos_selesai)
                        except NiatContinue:
                            continue
                        except NiatBreak:
                            break
                    if lama is not None:
                        env[var_item] = lama
                idx = pos_selesai + 1
            elif baris == "coba":
                pos_tangkap = -1
                level = 0
                j = idx + 1
                while j < end:
                    bj = baris_list[j].strip()
                    if bj.startswith(("jika ", "ulangi ", "untuk setiap ", "selama ", "tugas ")) or bj == "coba":
                        level += 1
                    elif bj == "selesai":
                        if level == 0:
                            pos_selesai = j
                            break
                        level -= 1
                    elif bj == "tangkap" and level == 0:
                        pos_tangkap = j
                    j += 1
                try:
                    _in_try[0] = True
                    batas = pos_tangkap if pos_tangkap != -1 else pos_selesai
                    eksekusi_blok(idx + 1, batas)
                    _in_try[0] = False
                except (Exception, SystemExit):
                    _in_try[0] = False
                    if pos_tangkap != -1:
                        eksekusi_blok(pos_tangkap + 1, pos_selesai)
                idx = pos_selesai + 1
            elif baris.startswith("jika "):
                cabang, pos_selesai = cari_cabang_jika_py(idx, end)
                for _ci, (_kind, _line_idx) in enumerate(cabang):
                    _next_idx = cabang[_ci + 1][1] if _ci + 1 < len(cabang) else pos_selesai
                    if _kind == "if":
                        if bool(evaluasi_ekspresi(baris_list[_line_idx].strip()[5:].strip())):
                            eksekusi_blok(_line_idx + 1, _next_idx)
                            break
                    elif _kind == "elif":
                        if bool(evaluasi_ekspresi(baris_list[_line_idx].strip()[10:].strip())):
                            eksekusi_blok(_line_idx + 1, _next_idx)
                            break
                    else:
                        eksekusi_blok(_line_idx + 1, _next_idx)
                        break
                idx = pos_selesai + 1
            elif _parse_top_call(baris) is not None and _parse_top_call(baris)[0] in fungsi:
                _cn, _ca = _parse_top_call(baris)
                panggil_fungsi(_cn, _ca)
                idx += 1
            elif re.match(r'^(\w+)\s*(\+=|-=|\*=|/=)\s*(.+)$', baris):
                m_ca = re.match(r'^(\w+)\s*(\+=|-=|\*=|/=)\s*(.+)$', baris)
                kiri_ca, op_ca, kanan_ca = m_ca.group(1), m_ca.group(2), m_ca.group(3).strip()
                _tgt_ca = borrow_aliases.get(kiri_ca, kiri_ca)
                val_ca = evaluasi_ekspresi(kanan_ca)
                cur_ca = env.get(_tgt_ca, 0)
                if op_ca == "+=":
                    if isinstance(cur_ca, str) or isinstance(val_ca, str):
                        _res_ca = str(cur_ca) + str(val_ca)
                    else:
                        _res_ca = cur_ca + val_ca
                elif op_ca == "-=":
                    _res_ca = cur_ca - val_ca
                elif op_ca == "*=":
                    _res_ca = cur_ca * val_ca
                elif op_ca == "/=":
                    _res_ca = cur_ca / val_ca
                env[_tgt_ca] = _res_ca
                if _tgt_ca != kiri_ca:
                    env[kiri_ca] = _res_ca
                idx += 1
            elif "=" in baris:
                kiri, kanan = baris.split("=", 1)
                kiri_s = kiri.strip()
                val_rhs = evaluasi_ekspresi(kanan)
                m_idx_set = re.match(r'^(\w+)\[(.+)\]$', kiri_s)
                if m_idx_set and m_idx_set.group(1) in env and isinstance(env[m_idx_set.group(1)], (dict, list)):
                    target_obj = env[m_idx_set.group(1)]
                    key_val = evaluasi_ekspresi(m_idx_set.group(2))
                    if isinstance(target_obj, list):
                        target_obj[int(key_val)] = val_rhs
                    else:
                        target_obj[key_val] = val_rhs
                else:
                    _kanan_s = kanan.strip()
                    _mb_mut = re.match(r'^(?:hutang|borrow)\s+(?:ubah|mut)\s+(\w+)$', _kanan_s)
                    _mb_ro = re.match(r'^(?:hutang|borrow)\s+(\w+)$', _kanan_s)
                    if _mb_mut:
                        _rt = borrow_aliases.get(_mb_mut.group(1), _mb_mut.group(1))
                        borrow_aliases[kiri_s] = _rt
                        env[kiri_s] = env.get(_rt)
                    elif _mb_ro:
                        _rt = borrow_aliases.get(_mb_ro.group(1), _mb_ro.group(1))
                        borrow_aliases[kiri_s] = _rt
                        env[kiri_s] = env.get(_rt)
                    elif kiri_s in borrow_aliases:
                        _rt = borrow_aliases[kiri_s]
                        if isinstance(val_rhs, (list, dict)) and not re.match(r'^(?:oper|move)\s+\w+$', _kanan_s):
                            val_rhs = val_rhs.copy()
                        env[_rt] = val_rhs
                        env[kiri_s] = val_rhs
                    else:
                        if isinstance(val_rhs, (list, dict)) and not re.match(r'^(?:oper|move)\s+\w+$', _kanan_s):
                            val_rhs = val_rhs.copy()
                        env[kiri_s] = val_rhs
                idx += 1
            else:
                print(f"[Niat Error] Baris {idx+1} tidak dikenali: {baris}")
                sys.exit(1)

    eksekusi_blok(0, len(baris_list))

# ==========================================
# MODE 2: TRANSPILER KE C v0.6 (IMPOR + TANYA + RETURN + LIST + FLOAT + CONCAT)
# ==========================================
C_RUNTIME = r'''#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>
#include <math.h>
static inline double niat_fmod(double a, double b) {
    double r = fmod(a, b);
    if (r != 0.0 && ((r < 0.0) != (b < 0.0))) r += b;
    return r;
}
static inline char* _niat_fmt_long(char* buf, long v, int dot0) {
    char tmp[32]; int n = 0, neg = (v < 0), pos = 0;
    unsigned long uv = neg ? (0UL - (unsigned long)v) : (unsigned long)v;
    if (!uv) tmp[n++] = '0';
    while (uv) { tmp[n++] = (char)('0' + uv % 10UL); uv /= 10UL; }
    if (neg) buf[pos++] = '-';
    while (n) buf[pos++] = tmp[--n];
    if (dot0) { buf[pos++] = '.'; buf[pos++] = '0'; }
    buf[pos] = '\0'; return buf;
}
static inline char* niat_str_auto(double v) {
    static char _nb[32][64]; static int _ni = 0;
    char* buf = _nb[(_ni++) & 31];
    if (isfinite(v) && v >= -1e14 && v <= 1e14) {
        long iv = (long)v;
        if ((double)iv == v && !(v == 0.0 && signbit(v))) return _niat_fmt_long(buf, iv, 1);
    }
    snprintf(buf, 64, "%.15g", v);
    if (isfinite(v) && !strchr(buf, '.') && !strchr(buf, 'e') && !strchr(buf, 'E')) {
        size_t l = strlen(buf); if (l + 2 < 64) { buf[l] = '.'; buf[l+1] = '0'; buf[l+2] = '\0'; }
    }
    return buf;
}
static inline char* niat_str_alloc(size_t need) {
    static char _sb[64][256];
    static unsigned _si = 0;
    if (need <= 256) return _sb[(_si++) & 63];
    return (char*)malloc(need);
}
static inline char* niat_str_trim(const char* s) {
    if (!s) return "";
    while (*s == ' ' || *s == '\t' || *s == '\n' || *s == '\r' || *s == '\v' || *s == '\f') s++;
    size_t len = strlen(s);
    while (len > 0) {
        unsigned char c = (unsigned char)s[len - 1];
        if (c == ' ' || c == '\t' || c == '\n' || c == '\r' || c == '\v' || c == '\f') len--;
        else break;
    }
    char* out = niat_str_alloc(len + 1);
    memcpy(out, s, len);
    out[len] = '\0';
    return out;
}
static inline char* niat_str_upper(const char* s) {
    if (!s) return "";
    size_t len = strlen(s);
    char* out = niat_str_alloc(len + 1);
    for (size_t i = 0; i < len; i++) {
        unsigned char c = (unsigned char)s[i];
        out[i] = (c >= 'a' && c <= 'z') ? (char)(c - 32) : (char)c;
    }
    out[len] = '\0';
    return out;
}
static inline char* niat_str_lower(const char* s) {
    if (!s) return "";
    size_t len = strlen(s);
    char* out = niat_str_alloc(len + 1);
    for (size_t i = 0; i < len; i++) {
        unsigned char c = (unsigned char)s[i];
        out[i] = (c >= 'A' && c <= 'Z') ? (char)(c + 32) : (char)c;
    }
    out[len] = '\0';
    return out;
}
static inline char* niat_str_replace(const char* s, const char* old_s, const char* new_s) {
    if (!s || !old_s || !new_s || !*old_s) return (char*)(s ? s : "");
    const char* hit = strstr(s, old_s);
    if (!hit) return (char*)s;
    size_t slen = strlen(s), olen = strlen(old_s), nlen = strlen(new_s);
    size_t count = 1;
    const char* p = hit + olen;
    while ((p = strstr(p, old_s))) { count++; p += olen; }
    size_t out_len = (nlen >= olen) ? (slen + count * (nlen - olen)) : (slen - count * (olen - nlen));
    char* out = niat_str_alloc(out_len + 1);
    char* d = out;
    p = s;
    do {
        size_t chunk = (size_t)(hit - p);
        memcpy(d, p, chunk); d += chunk;
        memcpy(d, new_s, nlen); d += nlen;
        p = hit + olen;
    } while ((hit = strstr(p, old_s)));
    size_t tail = slen - (size_t)(p - s);
    memcpy(d, p, tail);
    d[tail] = '\0';
    return out;
}
static inline void niat_exec_cmd(const char* cmd) {
    if (cmd && *cmd) { (void)system(cmd); }
}

#include <setjmp.h>
static int _niat_in_try = 0;
static jmp_buf _niat_jmp;
#include <stdlib.h>
#include <string.h>
#include <ctype.h>

static int _niat_argc = 0;
static char** _niat_argv = NULL;

static inline long niat_jumlah_arg(void) {
    return (_niat_argc > 1) ? (long)(_niat_argc - 1) : 0;
}

static inline char* niat_arg(long idx) {
    long real_idx = idx + 1;
    if (real_idx >= 1 && real_idx < _niat_argc) return _niat_argv[real_idx];
    return "";
}

static char* niat_baca(const char* path) {
    FILE* f = fopen(path, "rb");
    if (!f) { if (_niat_in_try) longjmp(_niat_jmp, 1); fprintf(stderr, "[Niat Error] File '%s' tidak ditemukan.\n", path); exit(1); }
    fseek(f, 0, SEEK_END);
    long sz = ftell(f);
    fseek(f, 0, SEEK_SET);
    char* buf = (char*)malloc(sz + 1);
    if (!buf) exit(1);
    size_t n = fread(buf, 1, sz, f);
    buf[n] = '\0';
    fclose(f);
    return buf;
}

static char* niat_tanya(const char* prompt) {
    fputs(prompt, stdout);
    fflush(stdout);
    char tmp[1024];
    if (!fgets(tmp, sizeof(tmp), stdin)) tmp[0] = '\0';
    size_t len = strlen(tmp);
    while (len > 0 && (tmp[len - 1] == '\n' || tmp[len - 1] == '\r')) {
        tmp[--len] = '\0';
    }
    char* res = (char*)malloc(len + 1);
    if (!res) exit(1);
    memcpy(res, tmp, len + 1);
    return res;
}

static inline long niat_jumlah(const char* s) {
    long total = 0;
    long num = 0;
    int in_num = 0;
    int neg = 0;
    const unsigned char* p = (const unsigned char*)s;
    unsigned char c;
    while ((c = *p++) != '\0') {
        unsigned char d = (unsigned char)(c - '0');
        if (d <= 9u) {
            in_num = 1;
            num = (num << 3) + (num << 1) + d;
        } else if (in_num) {
            total += neg ? -num : num;
            num = 0;
            in_num = 0;
            neg = 0;
        } else if (c == '-') {
            neg = 1;
        } else {
            neg = 0;
        }
    }
    if (in_num) total += neg ? -num : num;
    return total;
}

static inline void niat_str_list_push(char*** arr, long* len, long* cap, const char* val) {
    if (*len >= *cap) {
        *cap = (*cap == 0) ? 8 : (*cap * 2);
        *arr = (char**)realloc(*arr, (size_t)(*cap) * sizeof(char*));
        if (!*arr) exit(1);
    }
    (*arr)[(*len)++] = strdup(val);
}

typedef struct {
    union {
        char* key;
        char sso[8];
    };
    char* str_val;
    double num_val;
    unsigned long long hash;
    unsigned char is_str;
    unsigned char used;
    unsigned char key_sso;
} NiatDictEntry;

typedef struct {
    NiatDictEntry* data;
    size_t cap;
    long len;
    size_t hash_len;
    size_t arr_len;
    double* arr_num;
    unsigned char* arr_used;
    size_t arr_cap;
} NiatDict;

static inline unsigned long long niat_dict_hash_len(const char* s, size_t* out_len) {
    unsigned long long h = 1469598103934665603ULL;
    const char* p = s;
    while (*p) {
        h ^= (unsigned char)*p++;
        h *= 1099511628211ULL;
    }
    if (out_len) *out_len = (size_t)(p - s);
    return h;
}
static inline unsigned long long niat_dict_hash(const char* s) {
    return niat_dict_hash_len(s, NULL);
}
static inline int niat_dict_key_eq(const NiatDictEntry* e, const char* k, size_t klen) {
    if (e->key_sso) return klen < 8 && memcmp(e->sso, k, klen + 1) == 0;
    return strcmp(e->key, k) == 0;
}
static inline void niat_dict_key_set(NiatDictEntry* e, const char* k, size_t klen) {
    if (klen < 8) {
        memcpy(e->sso, k, klen + 1);
        e->key_sso = 1;
    } else {
        e->key = (char*)malloc(klen + 1);
        if (!e->key) exit(1);
        memcpy(e->key, k, klen + 1);
        e->key_sso = 0;
    }
}
static inline int niat_dict_parse_canon_cstr(const char* s, size_t limit, size_t* out_idx) {
    if (!s || !s[0] || limit == 0) return 0;
    if (s[0] == '0') {
        if (s[1] == '\0') { *out_idx = 0; return 1; }
        return 0;
    }
    if (s[0] < '1' || s[0] > '9') return 0;
    unsigned long long v = (unsigned long long)(s[0] - '0');
    for (size_t i = 1; s[i] != '\0'; i++) {
        unsigned char c = (unsigned char)s[i];
        if (c < '0' || c > '9') return 0;
        v = v * 10ULL + (unsigned long long)(c - '0');
        if (v >= (unsigned long long)limit) return 0;
    }
    if (v >= (unsigned long long)limit) return 0;
    *out_idx = (size_t)v;
    return 1;
}

static inline NiatDict niat_dict_new(void) {
    NiatDict d;
    d.data = NULL; d.cap = 0; d.len = 0; d.hash_len = 0; d.arr_len = 0;
    d.arr_num = NULL; d.arr_used = NULL; d.arr_cap = 0;
    return d;
}
static inline void niat_dict_free(NiatDict* d) {
    if (!d) return;
    if (d->data) {
        for (size_t i = 0; i < d->cap; i++) {
            if (!d->data[i].used) continue;
            if (!d->data[i].key_sso && d->data[i].key) free(d->data[i].key);
            if (d->data[i].is_str && d->data[i].str_val) free(d->data[i].str_val);
        }
        free(d->data);
        d->data = NULL;
    }
    if (d->arr_num) { free(d->arr_num); d->arr_num = NULL; }
    if (d->arr_used) { free(d->arr_used); d->arr_used = NULL; }
    d->cap = 0;
    d->len = 0;
    d->hash_len = 0;
    d->arr_len = 0;
    d->arr_cap = 0;
}
static inline NiatDict niat_dict_clone(const NiatDict* src) {
    NiatDict dst = niat_dict_new();
    if (!src) return dst;
    dst.len = src->len;
    dst.hash_len = src->hash_len;
    dst.arr_len = src->arr_len;
    if (src->cap > 0 && src->data) {
        dst.cap = src->cap;
        dst.data = (NiatDictEntry*)calloc(src->cap, sizeof(NiatDictEntry));
        if (!dst.data) exit(1);
        for (size_t i = 0; i < src->cap; i++) {
            dst.data[i] = src->data[i];
            if (!src->data[i].used) continue;
            if (!src->data[i].key_sso && src->data[i].key) {
                dst.data[i].key = strdup(src->data[i].key);
                if (!dst.data[i].key) exit(1);
            }
            if (src->data[i].is_str && src->data[i].str_val) {
                dst.data[i].str_val = strdup(src->data[i].str_val);
                if (!dst.data[i].str_val) exit(1);
            }
        }
    }
    if (src->arr_cap > 0 && src->arr_num && src->arr_used) {
        dst.arr_cap = src->arr_cap;
        dst.arr_num = (double*)malloc(src->arr_cap * sizeof(double));
        dst.arr_used = (unsigned char*)malloc(src->arr_cap * sizeof(unsigned char));
        if (!dst.arr_num || !dst.arr_used) exit(1);
        memcpy(dst.arr_num, src->arr_num, src->arr_cap * sizeof(double));
        memcpy(dst.arr_used, src->arr_used, src->arr_cap * sizeof(unsigned char));
    }
    return dst;
}
static inline void niat_dict_hash_del(NiatDict* d, const char* k) {
    if (!k || d->cap == 0 || d->hash_len == 0) return;
    size_t klen = 0;
    unsigned long long h = niat_dict_hash_len(k, &klen);
    size_t mask = d->cap - 1;
    size_t idx = (size_t)(h & mask);
    while (d->data[idx].used) {
        if (d->data[idx].hash == h && niat_dict_key_eq(&d->data[idx], k, klen)) {
            if (!d->data[idx].key_sso && d->data[idx].key) free(d->data[idx].key);
            if (d->data[idx].is_str && d->data[idx].str_val) free(d->data[idx].str_val);
            d->hash_len--;
            d->len--;
            size_t hole = idx;
            size_t cur = (hole + 1) & mask;
            while (d->data[cur].used) {
                size_t nat = (size_t)(d->data[cur].hash & mask);
                if (((cur - nat) & mask) >= ((cur - hole) & mask)) {
                    d->data[hole] = d->data[cur];
                    hole = cur;
                }
                cur = (cur + 1) & mask;
            }
            memset(&d->data[hole], 0, sizeof(NiatDictEntry));
            return;
        }
        idx = (idx + 1) & mask;
    }
}
static inline void niat_dict_set_num(NiatDict* d, const char* k, double v);
static inline char* niat_dict_get_str(const NiatDict* d, const char* k);
static inline char* niat_str_long(long v);
static inline int niat_dict_has_str(const NiatDict* d, const char* k) {
    if (!k) return 0;
    size_t aidx = 0;
    if (d->arr_len > 0 && niat_dict_parse_canon_cstr(k, d->arr_cap, &aidx) && d->arr_used[aidx]) {
        return 1;
    }
    if (d->cap == 0 || d->hash_len == 0) return 0;
    size_t klen = 0;
    unsigned long long h = niat_dict_hash_len(k, &klen);
    size_t mask = d->cap - 1;
    size_t idx = (size_t)(h & mask);
    while (d->data[idx].used) {
        if (d->data[idx].hash == h && niat_dict_key_eq(&d->data[idx], k, klen)) return 1;
        idx = (idx + 1) & mask;
    }
    return 0;
}
static inline void niat_dict_set_int_num(NiatDict* d, long k, double v) {
    size_t max_step = d->arr_cap ? (d->arr_cap * 2u) : 1024u;
    if (max_step > 262144u) max_step = 262144u;
    if (k >= 0 && (size_t)k < max_step) {
        size_t idx = (size_t)k;
        if (idx >= d->arr_cap) {
            size_t nc = d->arr_cap ? d->arr_cap : 64u;
            while (nc <= idx) nc *= 2u;
            double* nnum = (double*)realloc(d->arr_num, nc * sizeof(double));
            if (!nnum) exit(1);
            d->arr_num = nnum;
            unsigned char* nused = (unsigned char*)realloc(d->arr_used, nc);
            if (!nused) exit(1);
            d->arr_used = nused;
            memset(d->arr_used + d->arr_cap, 0, nc - d->arr_cap);
            d->arr_cap = nc;
        }
        if (!d->arr_used[idx]) {
            if (d->hash_len > 0) niat_dict_hash_del(d, niat_str_long(k));
            d->arr_used[idx] = 1;
            d->arr_len++;
            d->len++;
        }
        d->arr_num[idx] = v;
        return;
    }
    niat_dict_set_num(d, niat_str_long(k), v);
}
static inline char* niat_dict_get_int_str(const NiatDict* d, long k) {
    if (k >= 0 && (size_t)k < d->arr_cap && d->arr_used[k]) {
        return (char*)niat_str_auto(d->arr_num[k]);
    }
    if (d->cap == 0 || d->hash_len == 0) return "";
    return niat_dict_get_str(d, niat_str_long(k));
}
static inline int niat_dict_has_int(const NiatDict* d, long k) {
    if (k >= 0 && (size_t)k < d->arr_cap && d->arr_used[k]) return 1;
    if (d->cap == 0 || d->hash_len == 0) return 0;
    return niat_dict_has_str(d, niat_str_long(k));
}

static inline void niat_dict_grow(NiatDict* d) {
    size_t ncap = d->cap ? d->cap * 2 : 16;
    NiatDictEntry* nd = (NiatDictEntry*)calloc(ncap, sizeof(NiatDictEntry));
    if (!nd) exit(1);
    size_t mask = ncap - 1;
    for (size_t i = 0; i < d->cap; i++) {
        if (!d->data[i].used) continue;
        size_t idx = (size_t)(d->data[i].hash & mask);
        while (nd[idx].used) idx = (idx + 1) & mask;
        nd[idx] = d->data[i];
    }
    free(d->data);
    d->data = nd;
    d->cap = ncap;
}

static inline void niat_dict_set_str(NiatDict* d, const char* k, const char* v) {
    if (!k) k = "";
    size_t aidx = 0;
    if (d->arr_len > 0 && niat_dict_parse_canon_cstr(k, d->arr_cap, &aidx) && d->arr_used[aidx]) {
        d->arr_used[aidx] = 0;
        d->arr_len--;
        d->len--;
    }
    size_t klen = 0;
    unsigned long long h = niat_dict_hash_len(k, &klen);
    if (d->cap > 0) {
        size_t mask = d->cap - 1;
        size_t idx = (size_t)(h & mask);
        while (d->data[idx].used) {
            if (d->data[idx].hash == h && niat_dict_key_eq(&d->data[idx], k, klen)) {
                char* copy = strdup(v ? v : "");
                if (!copy) exit(1);
                if (d->data[idx].is_str && d->data[idx].str_val) free(d->data[idx].str_val);
                d->data[idx].str_val = copy;
                d->data[idx].is_str = 1;
                return;
            }
            idx = (idx + 1) & mask;
        }
    }
    if (d->cap == 0 || (d->hash_len + 1) * 10 >= d->cap * 7) niat_dict_grow(d);
    size_t mask = d->cap - 1;
    size_t idx = (size_t)(h & mask);
    while (d->data[idx].used) idx = (idx + 1) & mask;
    niat_dict_key_set(&d->data[idx], k, klen);
    char* copy = strdup(v ? v : "");
    if (!copy) exit(1);
    d->data[idx].str_val = copy;
    d->data[idx].hash = h;
    d->data[idx].is_str = 1;
    d->data[idx].used = 1;
    d->hash_len++;
    d->len++;
}

static inline void niat_dict_set_num(NiatDict* d, const char* k, double v) {
    if (!k) k = "";
    size_t aidx = 0;
    if (d->arr_len > 0 && niat_dict_parse_canon_cstr(k, d->arr_cap, &aidx) && d->arr_used[aidx]) {
        d->arr_num[aidx] = v;
        return;
    }
    size_t klen = 0;
    unsigned long long h = niat_dict_hash_len(k, &klen);
    if (d->cap > 0) {
        size_t mask = d->cap - 1;
        size_t idx = (size_t)(h & mask);
        while (d->data[idx].used) {
            if (d->data[idx].hash == h && niat_dict_key_eq(&d->data[idx], k, klen)) {
                if (d->data[idx].is_str && d->data[idx].str_val) free(d->data[idx].str_val);
                d->data[idx].str_val = NULL;
                d->data[idx].num_val = v;
                d->data[idx].is_str = 0;
                return;
            }
            idx = (idx + 1) & mask;
        }
    }
    if (d->cap == 0 || (d->hash_len + 1) * 10 >= d->cap * 7) niat_dict_grow(d);
    size_t mask = d->cap - 1;
    size_t idx = (size_t)(h & mask);
    while (d->data[idx].used) idx = (idx + 1) & mask;
    niat_dict_key_set(&d->data[idx], k, klen);
    d->data[idx].str_val = NULL;
    d->data[idx].num_val = v;
    d->data[idx].hash = h;
    d->data[idx].is_str = 0;
    d->data[idx].used = 1;
    d->hash_len++;
    d->len++;
}

static inline char* niat_dict_get_str(const NiatDict* d, const char* k) {
    if (!k) return "";
    size_t aidx = 0;
    if (d->arr_len > 0 && niat_dict_parse_canon_cstr(k, d->arr_cap, &aidx) && d->arr_used[aidx]) {
        return (char*)niat_str_auto(d->arr_num[aidx]);
    }
    if (d->cap == 0 || d->hash_len == 0) return "";
    size_t klen = 0;
    unsigned long long h = niat_dict_hash_len(k, &klen);
    size_t mask = d->cap - 1;
    size_t idx = (size_t)(h & mask);
    while (d->data[idx].used) {
        if (d->data[idx].hash == h && niat_dict_key_eq(&d->data[idx], k, klen)) {
            if (d->data[idx].is_str) return d->data[idx].str_val;
            return (char*)niat_str_auto(d->data[idx].num_val);
        }
        idx = (idx + 1) & mask;
    }
    return "";
}

static inline int niat_dict_lookup_val(const NiatDict* d, const char* k, double* out_num, const char** out_str) {
    if (!k) { *out_str = ""; return 0; }
    size_t aidx = 0;
    if (d->arr_len > 0 && niat_dict_parse_canon_cstr(k, d->arr_cap, &aidx) && d->arr_used[aidx]) {
        *out_num = d->arr_num[aidx];
        return 1;
    }
    if (d->cap == 0 || d->hash_len == 0) { *out_str = ""; return 0; }
    size_t klen = 0;
    unsigned long long h = niat_dict_hash_len(k, &klen);
    size_t mask = d->cap - 1;
    size_t idx = (size_t)(h & mask);
    while (d->data[idx].used) {
        if (d->data[idx].hash == h && niat_dict_key_eq(&d->data[idx], k, klen)) {
            if (d->data[idx].is_str) {
                *out_str = d->data[idx].str_val ? d->data[idx].str_val : "";
                return 0;
            }
            *out_num = d->data[idx].num_val;
            return 1;
        }
        idx = (idx + 1) & mask;
    }
    *out_str = "";
    return 0;
}

static inline int niat_dict_lookup_int_val(const NiatDict* d, long k, double* out_num, const char** out_str) {
    if (k >= 0 && (size_t)k < d->arr_cap && d->arr_used[k]) {
        *out_num = d->arr_num[k];
        return 1;
    }
    if (d->cap == 0 || d->hash_len == 0) { *out_str = ""; return 0; }
    return niat_dict_lookup_val(d, niat_str_long(k), out_num, out_str);
}


static inline void niat_list_push(double** arr, long* len, long* cap, double val) {
    if (*len >= *cap) {
        *cap = (*cap == 0) ? 8 : (*cap * 2);
        *arr = (double*)realloc(*arr, (size_t)(*cap) * sizeof(double));
        if (!*arr) exit(1);
    }
    (*arr)[(*len)++] = val;
}

static inline double niat_str_to_double(const char* s) {
    return strtod(s, NULL);
}

static inline double niat_jumlah_list(const double* arr, long len) {
    double total = 0.0;
    for (long i = 0; i < len; i++) total += arr[i];
    return total;
}
static inline void niat_long_list_push(long** arr, long* len, long* cap, long val) {
    if (*len >= *cap) {
        *cap = (*cap == 0) ? 8 : (*cap * 2);
        *arr = (long*)realloc(*arr, (size_t)(*cap) * sizeof(long));
        if (!*arr) exit(1);
    }
    (*arr)[(*len)++] = val;
}
static inline long niat_jumlah_long_list(const long* arr, long len) {
    long total = 0;
    for (long i = 0; i < len; i++) total += arr[i];
    return total;
}

static void niat_simpan(const char* path, const char* content) {
    FILE* f = fopen(path, "wb");
    if (!f) { fprintf(stderr, "[Niat Error] Gagal menyimpan '%s'.\n", path); exit(1); }
    fputs(content, f);
    fclose(f);
}

static inline char* niat_concat_ss(const char* a, const char* b) {
    size_t la = strlen(a), lb = strlen(b), tot = la + lb + 1;
    char* res = (char*)malloc(tot);
    if (!res) exit(1);
    memcpy(res, a, la);
    memcpy(res + la, b, lb + 1);
    return res;
}

static inline char* niat_dict_add_val(const NiatDict* da, const char* ka, int ia, long kia,
                                      const NiatDict* db, const char* kb, int ib, long kib) {
    double na = 0.0, nb = 0.0;
    const char* sa = "";
    const char* sb = "";
    int is_na = ia ? niat_dict_lookup_int_val(da, kia, &na, &sa) : niat_dict_lookup_val(da, ka, &na, &sa);
    int is_nb = ib ? niat_dict_lookup_int_val(db, kib, &nb, &sb) : niat_dict_lookup_val(db, kb, &nb, &sb);
    if (is_na && is_nb) return (char*)niat_str_auto(na + nb);
    const char* ca = is_na ? niat_str_auto(na) : sa;
    const char* cb = is_nb ? niat_str_auto(nb) : sb;
    return niat_concat_ss((char*)ca, (char*)cb);
}

static inline char* niat_str_long(long v) {
    char* buf = (char*)malloc(32);
    if (!buf) exit(1);
    return _niat_fmt_long(buf, v, 0);
}

static char* niat_str_double(double v) {
    return niat_str_auto(v);
}
'''

def _split_call_args(arg_str):
    args, cur = [], []
    in_str, depth = False, 0
    for ch in arg_str:
        if ch == '"' and (not cur or cur[-1] != '\\'):
            in_str = not in_str
        elif not in_str:
            if ch in '([':
                depth += 1
            elif ch in ')]':
                depth -= 1
            elif ch == ',' and depth == 0:
                args.append("".join(cur).strip())
                cur = []
                continue
        cur.append(ch)
    last = "".join(cur).strip()
    if last or args:
        args.append(last)
    return args

_NIAT_CALL_KEYWORDS = {
    "jika", "lain", "selama", "untuk", "ulangi", "tampil",
    "kembali", "tugas", "impor", "import", "coba", "tangkap", "simpan",
    "if", "else", "elif", "while", "for", "return", "print", "def", "try", "catch", "except",
}

def _parse_top_call(text):
    s = text.strip()
    m = re.match(r'^([A-Za-z_]\w*)\(', s)
    if not m or m.group(1) in _NIAT_CALL_KEYWORDS:
        return None
    name = m.group(1)
    start = m.end() - 1
    depth = 0
    in_str = False
    esc = False
    for i in range(start, len(s)):
        ch = s[i]
        if in_str:
            if esc:
                esc = False
            elif ch == '\\':
                esc = True
            elif ch == '"':
                in_str = False
        else:
            if ch == '"':
                in_str = True
            elif ch == '(':
                depth += 1
            elif ch == ')':
                depth -= 1
                if depth == 0:
                    if i == len(s) - 1:
                        return name, s[start + 1 : i]
                    return None
                if depth < 0:
                    return None
    return None

def _extract_calls_in_line(line, target_name):
    calls = []
    i, n = 0, len(line)
    tlen = len(target_name)
    in_str = False
    while i < n:
        ch = line[i]
        if ch == '"' and (i == 0 or line[i - 1] != '\\'):
            in_str = not in_str
            i += 1
            continue
        if not in_str and line[i:i + tlen] == target_name:
            prev_ok = (i == 0 or not (line[i - 1].isalnum() or line[i - 1] == '_'))
            after = i + tlen
            if prev_ok and after < n and line[after] == '(':
                depth = 0
                j = after
                s_in = False
                while j < n:
                    cj = line[j]
                    if cj == '"' and (j == 0 or line[j - 1] != '\\'):
                        s_in = not s_in
                    elif not s_in:
                        if cj == '(':
                            depth += 1
                        elif cj == ')':
                            depth -= 1
                            if depth == 0:
                                calls.append(_split_call_args(line[after + 1:j]))
                                break
                    j += 1
                i = after + 1
                continue
        i += 1
    return calls

def fmt_to_printf(teks, var_types, promoted_vars=None):
    fmt = ""
    args = []
    pos = 0
    for m in re.finditer(r'\{(\w+)\}', teks):
        chunk = teks[pos:m.start()].replace('\\', '\\\\').replace('"', '\\"').replace('%', '%%')
        fmt += chunk
        v = m.group(1)
        t = var_types.get(v, "long")
        if promoted_vars and v in promoted_vars and t == "double":
            fmt += "%s"
            args.append(f"niat_str_auto({v})")
        elif t == "str":
            fmt += "%s"
            args.append(v)
        elif t == "double":
            fmt += "%s"
            args.append(f"niat_str_auto({v})")
        else:
            fmt += "%ld"
            args.append(v)
        pos = m.end()
    tail = teks[pos:].replace('\\', '\\\\').replace('"', '\\"').replace('%', '%%')
    fmt += tail
    return fmt, args

def split_concat_terms(eksp):
    parts, cur = [], []
    in_str = False
    depth = 0
    for ch in eksp:
        if ch == '"' and (not cur or cur[-1] != '\\'):
            in_str = not in_str
        elif not in_str:
            if ch in '([':
                depth += 1
            elif ch in ')]':
                depth -= 1
            elif ch == '+' and depth == 0:
                parts.append("".join(cur).strip())
                cur = []
                continue
        cur.append(ch)
    parts.append("".join(cur).strip())
    return parts

_NIAT_STR_FN_PREFIXES = (
    "argumen(", "niat_arg(",
    "rapikan(", "trim(", "besar(", "upper(",
    "kecil(", "lower(", "ganti(", "replace(",
    "baca(", "baca ", "read(", "read ", "niat_baca(",
    "niat_str_trim(", "niat_str_upper(", "niat_str_lower(",
    "niat_str_replace(", "niat_dict_get_str(",
)

def _is_str_atom(p, var_types, func_ret_types=None):
    p = p.strip()
    if p.startswith('"') and p.endswith('"'):
        return True
    if var_types.get(p) == "str" or p.startswith(_NIAT_STR_FN_PREFIXES):
        return True
    if func_ret_types:
        m_fc = re.match(r'^(\w+)\(', p)
        if m_fc and func_ret_types.get(m_fc.group(1)) == "str":
            return True
    if '[' in p:
        _base = p.split('[')[0].strip()
        if var_types.get(_base) in ("list_str", "dict"):
            return True
    return False

def is_string_expr(eksp, var_types, func_ret_types=None):
    parts = split_concat_terms(eksp)
    if len(parts) == 1:
        return _is_str_atom(parts[0], var_types, func_ret_types)
    return any(_is_str_atom(p, var_types, func_ret_types) for p in parts)

def detect_num_type(eksp, var_types, func_ret_types):
    if re.search(r'\d+\.\d+|\(double\)|niat_fmod\(', eksp) or '/' in eksp:
        return "double"
    for tok in re.findall(r'\b[a-zA-Z_]\w*\b', eksp):
        if var_types.get(tok) == "double" or func_ret_types.get(tok) == "double":
            return "double"
    return "long"

def _scan_left_operand(buf):
    j = len(buf) - 1
    while j >= 0 and buf[j].isspace():
        j -= 1
    end_j = j + 1
    if j < 0:
        return buf, ""
    if buf[j] in (')', ']'):
        close_c = buf[j]
        open_c = '(' if close_c == ')' else '['
        depth = 0
        while j >= 0:
            if buf[j] == close_c:
                depth += 1
            elif buf[j] == open_c:
                depth -= 1
                if depth == 0:
                    j -= 1
                    break
            j -= 1
        while j >= 0 and (buf[j].isalnum() or buf[j] == '_'):
            j -= 1
    else:
        while j >= 0 and (buf[j].isalnum() or buf[j] in '._'):
            j -= 1
    return buf[:j + 1], buf[j + 1:end_j].strip()

def _scan_right_operand(s, pos):
    n = len(s)
    j = pos
    while j < n and s[j].isspace():
        j += 1
    start_j = j
    if j < n and s[j] in '+-!':
        j += 1
        while j < n and s[j].isspace():
            j += 1
    if j < n and s[j] == '(':
        depth = 0
        while j < n:
            if s[j] == '(':
                depth += 1
            elif s[j] == ')':
                depth -= 1
                if depth == 0:
                    j += 1
                    break
            j += 1
    else:
        while j < n and (s[j].isalnum() or s[j] in '._'):
            j += 1
        if j < n and s[j] in ('(', '['):
            open_c = s[j]
            close_c = ')' if open_c == '(' else ']'
            depth = 0
            while j < n:
                if s[j] == open_c:
                    depth += 1
                elif s[j] == close_c:
                    depth -= 1
                    if depth == 0:
                        j += 1
                        break
                j += 1
    return s[start_j:j].strip(), j

def fix_c_div(eksp):
    if '/' not in eksp:
        return eksp
    out = ""
    i = 0
    n = len(eksp)
    in_str = False
    while i < n:
        ch = eksp[i]
        if ch == '"' and (i == 0 or eksp[i - 1] != '\\'):
            in_str = not in_str
            out += ch
            i += 1
        elif (not in_str and ch == '/'
              and (i == 0 or eksp[i - 1] not in ('/', '*'))
              and (i + 1 >= n or eksp[i + 1] not in ('=', '/', '*'))):
            prefix, left = _scan_left_operand(out)
            if left and not left.startswith("(double)"):
                out = f"{prefix}(double)({left}) /"
            else:
                out += ch
            i += 1
        else:
            out += ch
            i += 1
    return out

def _is_double_operand(e, var_types, func_ret_types):
    return detect_num_type(e, var_types or {}, func_ret_types or {}) == "double"

def fix_c_modulo(eksp, var_types=None, func_ret_types=None):
    if '%' not in eksp:
        return eksp
    out = ""
    i = 0
    n = len(eksp)
    in_str = False
    while i < n:
        ch = eksp[i]
        if ch == '"' and (i == 0 or eksp[i - 1] != '\\'):
            in_str = not in_str
            out += ch
            i += 1
        elif (not in_str and ch == '%'
              and (i == 0 or eksp[i - 1] != '%')
              and (i + 1 >= n or eksp[i + 1] not in ('=', '%'))):
            prefix, left = _scan_left_operand(out)
            right, next_i = _scan_right_operand(eksp, i + 1)
            if left and right:
                right_f = fix_c_modulo(right, var_types, func_ret_types)
                if _is_double_operand(left, var_types, func_ret_types) or _is_double_operand(right_f, var_types, func_ret_types):
                    out = f"{prefix}niat_fmod({left}, {right_f})"
                else:
                    out = f"{prefix}((long)({left}) % (long)({right_f}))"
                i = next_i
            else:
                out += ch
                i += 1
        else:
            out += ch
            i += 1
    return out

def _preprocess_code_chunk(chunk, list_lens):
    chunk = re.sub(r'\bjumlah_arg\b', 'niat_jumlah_arg()', chunk)
    chunk = re.sub(r'\bargumen\(\s*([^)]+)\s*\)', r'niat_arg(\1)', chunk)
    chunk = re.sub(r'\b(?:rapikan|trim)\(', 'niat_str_trim(', chunk)
    chunk = re.sub(r'\b(?:besar|upper)\(', 'niat_str_upper(', chunk)
    chunk = re.sub(r'\b(?:kecil|lower)\(', 'niat_str_lower(', chunk)
    chunk = re.sub(r'\b(?:ganti|replace)\(', 'niat_str_replace(', chunk)
    chunk = re.sub(r'\b(?:baca|read)\(', 'niat_baca(', chunk)
    chunk = re.sub(r'\b(?:baca|read)\s+(\w+)\b', r'niat_baca(\1)', chunk)
    def repl_len(m):
        v = m.group(1)
        return list_lens.get(v, f"{v}_len")
    chunk = re.sub(r'\b(?:panjang|len)\(\s*(\w+)\s*\)', repl_len, chunk)
    def repl_sum(m):
        v = m.group(1)
        return f"niat_jumlah_list({v}, {list_lens.get(v, v + '_len')})"
    chunk = re.sub(r'\bjumlah\s+dari\s+(\w+)\b(?!\s*\()', repl_sum, chunk)
    chunk = re.sub(r'\b(?:dan|and)\b', '&&', chunk)
    chunk = re.sub(r'\b(?:atau|or)\b', '||', chunk)
    chunk = re.sub(r'\b(?:bukan|not)\b', '!', chunk)
    return chunk

def preprocess_expr(eksp, list_lens, var_types=None, func_ret_types=None):
    pat = re.compile(r'(\b\w+\["[^"]*"\]|\b(?:baca|read)\s+"[^"]*"|"(?:\\.|[^"\\])*")')
    out = []
    pos = 0
    for m in pat.finditer(eksp):
        if m.start() > pos:
            out.append(_preprocess_code_chunk(eksp[pos:m.start()], list_lens))
        tok = m.group(0)
        if tok.startswith('"'):
            out.append(tok)
        elif re.match(r'^(?:baca|read)\s+"', tok):
            m_q = re.match(r'^(?:baca|read)\s+"([^"]*)"$', tok)
            out.append(f'niat_baca("{m_q.group(1)}")')
        else:
            m_d = re.match(r'^(\w+)\["([^"]*)"\]$', tok)
            out.append(f'niat_dict_get_str(&{m_d.group(1)}, "{m_d.group(2)}")')
        pos = m.end()
    if pos < len(eksp):
        out.append(_preprocess_code_chunk(eksp[pos:], list_lens))
    return fix_c_modulo(fix_c_div("".join(out)), var_types, func_ret_types)

def build_concat_c(eksp, var_types, func_ret_types, list_lens):
    parts = split_concat_terms(eksp)
    def term_to_str(p):
        p = preprocess_expr(p, list_lens, var_types, func_ret_types)
        if p.startswith('"') and p.endswith('"'):
            return p
        if p.startswith(("niat_dict_get_str(", "niat_arg(", "niat_baca(", "niat_str_trim(", "niat_str_upper(", "niat_str_lower(", "niat_str_replace(")):
            return p
        m_fc = re.match(r'^(\w+)\(', p)
        if m_fc and func_ret_types.get(m_fc.group(1)) == "str":
            return p
        t = var_types.get(p)
        if t == "str":
            return p
        if t == "double":
            return f"niat_str_double({p})"
        if re.match(r'^\d+\.\d+$', p):
            return f"niat_str_double({p})"
        if re.match(r'^\d+$', p):
            return f"niat_str_long({p})"
        if '[' in p:
            base = p.split('[')[0].strip()
            if var_types.get(base) == "list_str":
                return p
            if var_types.get(base) == "list_double":
                return f"niat_str_double({p})"
        return f"niat_str_double({p})" if detect_num_type(p, var_types, func_ret_types) == "double" else f"niat_str_long({p})"

    c_expr = term_to_str(parts[0])
    for p in parts[1:]:
        c_expr = f"niat_concat_ss({c_expr}, {term_to_str(p)})"
    return c_expr

def transpile_ke_c(kode):
    kode = normalisasi_bilingual(kode)
    baris_list = kode.splitlines()
    funcs_c = []
    main_c = []
    global_types = {}
    func_ret_types = {}
    list_lens = {}
    promoted_vars = set()

    def cari_selesai(start, end):
        level = 0
        pos_lain = -1
        j = start + 1
        while j < end:
            b = baris_list[j].strip()
            if b.startswith(("jika ", "ulangi ", "untuk setiap ", "selama ", "tugas ")) or b == "coba":
                level += 1
            elif b == "selesai":
                if level == 0:
                    return pos_lain, j
                level -= 1
            elif b == "lain" and level == 0:
                pos_lain = j
            j += 1
        return pos_lain, end

    def cari_cabang_jika(start, end):
        level = 0
        cabang = [("if", start)]
        j = start + 1
        while j < end:
            b = baris_list[j].strip()
            if b.startswith(("jika ", "ulangi ", "untuk setiap ", "selama ", "tugas ")) or b == "coba":
                level += 1
            elif b == "selesai":
                if level == 0:
                    return cabang, j
                level -= 1
            elif level == 0:
                if b.startswith("lain jika "):
                    cabang.append(("elif", j))
                elif b == "lain":
                    cabang.append(("else", j))
            j += 1
        return cabang, end

    def _format_atom_kondisi_c(atom, var_types):
        atom = atom.strip()
        m_str_cmp = re.match(r'^(\w+|\w+\([^)]*\))\s*(==|!=)\s*"([^"]*)"$', atom)
        if m_str_cmp:
            v_l, op_c, s_r = m_str_cmp.group(1), m_str_cmp.group(2), m_str_cmp.group(3)
            if is_string_expr(v_l, var_types, func_ret_types):
                return f'(strcmp({v_l}, "{s_r}") {op_c} 0)'
        m_str_cmp_r = re.match(r'^"([^"]*)"\s*(==|!=)\s*(\w+|\w+\([^)]*\))$', atom)
        if m_str_cmp_r:
            s_l, op_c, v_r = m_str_cmp_r.group(1), m_str_cmp_r.group(2), m_str_cmp_r.group(3)
            if is_string_expr(v_r, var_types, func_ret_types):
                return f'(strcmp("{s_l}", {v_r}) {op_c} 0)'
        m_var_cmp = re.match(r'^(\w+)\s*(==|!=)\s*(\w+)$', atom)
        if m_var_cmp:
            v_l, op_c, v_r = m_var_cmp.group(1), m_var_cmp.group(2), m_var_cmp.group(3)
            if var_types.get(v_l) == "str" and var_types.get(v_r) == "str":
                return f'(strcmp({v_l}, {v_r}) {op_c} 0)'
        return atom

    def format_kondisi_c(raw_cond, var_types):
        kondisi = preprocess_expr(raw_cond.strip(), list_lens, var_types, func_ret_types)
        parts, buf = [], []
        in_str, depth, i, n = False, 0, 0, len(kondisi)
        while i < n:
            ch = kondisi[i]
            if ch == '"' and (i == 0 or kondisi[i - 1] != '\\'):
                in_str = not in_str
                buf.append(ch)
                i += 1
            elif not in_str and ch in '([':
                depth += 1
                buf.append(ch)
                i += 1
            elif not in_str and ch in ')]':
                depth -= 1
                buf.append(ch)
                i += 1
            elif not in_str and depth == 0 and kondisi[i:i + 2] in ('&&', '||'):
                parts.append((_format_atom_kondisi_c("".join(buf), var_types), f" {kondisi[i:i + 2]} "))
                buf = []
                i += 2
            else:
                buf.append(ch)
                i += 1
        parts.append((_format_atom_kondisi_c("".join(buf), var_types), ""))
        return "".join(a + sep for a, sep in parts)

    def _prescan_program():
        fn_defs = {}
        i = 0
        n = len(baris_list)
        while i < n:
            b = baris_list[i].strip()
            if b.startswith("tugas "):
                m_f = re.match(r'^tugas\s+(\w+)\(([^)]*)\)$', b)
                _, ps = cari_selesai(i, n)
                if m_f:
                    fn_defs[m_f.group(1)] = (i, ps, [a.strip() for a in m_f.group(2).split(",") if a.strip()])
                i = ps + 1
            else:
                i += 1

        p_vars = {}
        p_fn_ret = {}
        p_fn_str_params = {nm: set() for nm in fn_defs}
        p_fn_float_params = {nm: False for nm in fn_defs}

        for nm, (fi, ps, params) in fn_defs.items():
            for _p in params:
                _ep = re.escape(_p)
                for _k in range(fi + 1, ps):
                    _bk = baris_list[_k].strip()
                    if (re.search(rf'\b{_ep}\s*(?:==|!=)\s*"', _bk)
                            or re.search(rf'"\s*(?:==|!=)\s*{_ep}\b', _bk)
                            or re.search(rf'"[^"]*"\s*\+\s*{_ep}\b', _bk)
                            or re.search(rf'\b{_ep}\s*\+\s*"[^"]*"', _bk)
                            or re.search(rf'\b(?:rapikan|trim|besar|upper|kecil|lower|ganti|replace|baca|read)\(\s*{_ep}\b', _bk)):
                        p_fn_str_params[nm].add(_p)
                        break

        def _is_fn_body_float(fi, ps):
            for _k in range(fi + 1, ps):
                _bl = baris_list[_k].strip()
                if not _bl or _bl.startswith("#"):
                    continue
                _nostr = re.sub(r'"(?:\\.|[^"\\])*"', '', _bl)
                if '/' in _nostr or re.search(r'\d+\.\d+', _nostr):
                    return True
            return False

        for _pass in range(3):
            in_fn_end = -1
            for _i, _raw in enumerate(baris_list):
                if _i <= in_fn_end:
                    continue
                _b = _raw.strip()
                if not _b or _b.startswith("#"):
                    continue
                if _b.startswith("tugas "):
                    _, ps = cari_selesai(_i, n)
                    in_fn_end = ps
                    continue
                _mfe = re.match(r'^untuk\s+setiap\s+(\w+)\s+(?:di|in)\s+(\w+)$', _b)
                if _mfe:
                    _it, _sr = _mfe.group(1), _mfe.group(2)
                    p_vars[_it] = "double" if p_vars.get(_sr) == "list_double" else "str"
                    continue
                _mca = re.match(r'^(\w+)\s*(\+=|-=|\*=|/=)\s*(.+)$', _b)
                if _mca:
                    _k, _op, _rv = _mca.group(1), _mca.group(2), _mca.group(3).strip()
                    if _op == "/=":
                        p_vars[_k] = "double"
                    elif _op == "+=" and is_string_expr(_rv, p_vars, p_fn_ret):
                        p_vars[_k] = "str"
                    else:
                        _rp = preprocess_expr(_rv, list_lens, p_vars, p_fn_ret)
                        if detect_num_type(_rp, p_vars, p_fn_ret) == "double":
                            p_vars[_k] = "double"
                    continue
                _mtmb = re.match(r'^tambah\s+(.+?)\s+ke\s+(\w+)$', _b)
                if _mtmb:
                    _val_e, _vl = _mtmb.group(1).strip(), _mtmb.group(2)
                    if p_vars.get(_vl) == "list_empty":
                        p_vars[_vl] = "list_str" if is_string_expr(_val_e, p_vars, p_fn_ret) else "list_double"
                    continue
                if _b.startswith(("tampil ", "simpan ", "jika ", "lain ", "selama ", "ulangi ", "jalankan ", "kembali ", "berhenti", "lanjut", "coba", "tangkap", "selesai")):
                    continue
                _ma = re.match(r'^(\w+)\s*=\s*(.+)$', _b)
                if _ma and not _ma.group(2).startswith("="):
                    _k, _rv = _ma.group(1), _ma.group(2).strip()
                    if re.match(r'^tanya\s+"', _rv) or re.match(r'^baca\s+', _rv):
                        p_vars[_k] = "str"
                    elif re.match(r'^jumlah\s+dari\s*\(', _rv):
                        if p_vars.get(_k) != "double":
                            p_vars[_k] = "long"
                    elif re.match(r'^jumlah\s+dari\s+\w+$', _rv):
                        p_vars[_k] = "double"
                    elif _rv.startswith("{") and _rv.endswith("}"):
                        p_vars[_k] = "dict"
                    elif _rv.startswith("[") and _rv.endswith("]"):
                        _inner = _rv[1:-1].strip()
                        if not _inner:
                            p_vars[_k] = p_vars.get(_k, "list_empty")
                        else:
                            _els = [e.strip() for e in _inner.split(",") if e.strip()]
                            p_vars[_k] = "list_str" if all(e.startswith('"') and e.endswith('"') for e in _els) else "list_double"
                    elif is_string_expr(_rv, p_vars, p_fn_ret):
                        p_vars[_k] = "str"
                    else:
                        _rp = preprocess_expr(_rv, list_lens, p_vars, p_fn_ret)
                        _nt = detect_num_type(_rp, p_vars, p_fn_ret)
                        if p_vars.get(_k) != "double":
                            p_vars[_k] = _nt

            fn_has_calls = {nm: False for nm in fn_defs}
            fn_all_int = {nm: True for nm in fn_defs}
            for nm, (fi, ps, params) in fn_defs.items():
                if _is_fn_body_float(fi, ps):
                    fn_all_int[nm] = False

            def _inspect_calls(line, scope_vars, owner_fn=None):
                for nm, (fi, ps, params) in fn_defs.items():
                    for cargs in _extract_calls_in_line(line, nm):
                        if len(cargs) != len(params):
                            if owner_fn != nm:
                                fn_all_int[nm] = False
                            continue
                        is_self_rec = (owner_fn == nm)
                        if is_self_rec and all(cargs[pi] == params[pi] for pi in range(len(params))):
                            continue
                        if not is_self_rec:
                            fn_has_calls[nm] = True
                        for pi, pn in enumerate(params):
                            ae = cargs[pi].strip()
                            if is_self_rec and ae == pn:
                                continue
                            if is_string_expr(ae, scope_vars, p_fn_ret):
                                p_fn_str_params[nm].add(pn)
                                continue
                            if not ae or '.' in ae or '/' in ae:
                                fn_all_int[nm] = False
                            else:
                                _ap = preprocess_expr(ae, list_lens, scope_vars, p_fn_ret)
                                if detect_num_type(_ap, scope_vars, p_fn_ret) == "double":
                                    fn_all_int[nm] = False

            active_fn = None
            active_end = -1
            local_scope = p_vars
            for _i, _raw in enumerate(baris_list):
                _b = _raw.strip()
                if not _b or _b.startswith("#"):
                    continue
                if active_fn is not None and _i >= active_end:
                    active_fn = None
                    local_scope = p_vars
                if active_fn is None and _b.startswith("tugas "):
                    m_f = re.match(r'^tugas\s+(\w+)\(([^)]*)\)$', _b)
                    _, ps = cari_selesai(_i, n)
                    if m_f:
                        active_fn = m_f.group(1)
                        active_end = ps
                        local_scope = dict(p_vars)
                        _fnt = "long" if (fn_all_int[active_fn] and not p_fn_float_params[active_fn]) else "double"
                        for p in fn_defs[active_fn][2]:
                            local_scope[p] = "str" if p in p_fn_str_params[active_fn] else _fnt
                    continue
                if active_fn is not None:
                    _ma = re.match(r'^(\w+)\s*=\s*(.+)$', _b)
                    if _ma and not _ma.group(2).startswith("=") and not _b.startswith(("jika ", "lain ", "selama ", "untuk ", "ulangi ", "tampil ", "simpan ", "kembali ")):
                        _lk, _rv = _ma.group(1), _ma.group(2).strip()
                        if is_string_expr(_rv, local_scope, p_fn_ret):
                            local_scope[_lk] = "str"
                        else:
                            _rp = preprocess_expr(_rv, list_lens, local_scope, p_fn_ret)
                            local_scope[_lk] = detect_num_type(_rp, local_scope, p_fn_ret)
                _inspect_calls(_b, local_scope, active_fn)

            for nm, (fi, ps, params) in fn_defs.items():
                has_ret = any(baris_list[k].strip().startswith("kembali ") for k in range(fi + 1, ps))
                f_is_long = (not _is_fn_body_float(fi, ps)) and fn_has_calls[nm] and fn_all_int[nm]
                p_fn_float_params[nm] = not f_is_long
                if not has_ret:
                    continue
                fn_num_t = "long" if f_is_long else "double"
                sc = dict(p_vars)
                for p in params:
                    sc[p] = "str" if p in p_fn_str_params[nm] else fn_num_t
                r_str = False
                r_dbl = (fn_num_t == "double")
                for k in range(fi + 1, ps):
                    bk = baris_list[k].strip()
                    if bk.startswith("kembali "):
                        re_e = bk[8:].strip()
                        if is_string_expr(re_e, sc, p_fn_ret):
                            r_str = True
                        elif detect_num_type(preprocess_expr(re_e, list_lens, sc, p_fn_ret), sc, p_fn_ret) == "double":
                            r_dbl = True
                    elif not bk.startswith(("jika ", "lain ", "selama ", "untuk ", "ulangi ", "tugas ", "tampil ", "simpan ", "tambah ", "jalankan ", "#")):
                        _ma = re.match(r'^(\w+)\s*=\s*(.+)$', bk)
                        if _ma and not _ma.group(2).startswith("="):
                            _rv = _ma.group(2).strip()
                            if is_string_expr(_rv, sc, p_fn_ret):
                                sc[_ma.group(1)] = "str"
                            else:
                                _nt = detect_num_type(preprocess_expr(_rv, list_lens, sc, p_fn_ret), sc, p_fn_ret)
                                sc[_ma.group(1)] = _nt
                                if _nt == "double":
                                    r_dbl = True
                p_fn_ret[nm] = "str" if r_str else ("long" if (not r_dbl and not _is_fn_body_float(fi, ps)) else "double")

        return p_vars, p_fn_str_params, p_fn_float_params, p_fn_ret

    def _should_promote_double(v, from_idx, to_idx, base_types, in_main):
        ev = re.escape(v)
        scan_t = dict(base_types)
        in_fn = False
        fn_lvl = 0
        for _k in range(from_idx, to_idx):
            _bk = baris_list[_k].strip()
            if not _bk or _bk.startswith("#"):
                continue
            if in_main and not in_fn and _bk.startswith("tugas "):
                in_fn = True
                fn_lvl = 1
                continue
            if in_fn:
                if _bk.startswith(("jika ", "ulangi ", "untuk setiap ", "selama ", "tugas ")) or _bk == "coba":
                    fn_lvl += 1
                elif _bk == "selesai":
                    fn_lvl -= 1
                    if fn_lvl == 0:
                        in_fn = False
                continue
            _mfe = re.match(r'^untuk\s+setiap\s+(\w+)\s+(?:di|in)\s+(\w+)$', _bk)
            if _mfe:
                _it, _sr = _mfe.group(1), _mfe.group(2)
                if scan_t.get(_sr) == "list_double":
                    scan_t[_it] = "double"
                elif scan_t.get(_sr) == "list_str":
                    scan_t[_it] = "str"
                continue
            _mca = re.match(rf'^{ev}\s*(\+=|-=|\*=|/=)\s*(.+)$', _bk)
            if _mca:
                if _mca.group(1) == "/=":
                    return True
                _rp = preprocess_expr(_mca.group(2).strip(), list_lens, scan_t, func_ret_types)
                if detect_num_type(_rp, scan_t, func_ret_types) == "double":
                    return True
                continue
            _ma = re.match(r'^(\w+)\s*=\s*(.+)$', _bk)
            if _ma and not _ma.group(2).startswith("="):
                _lk, _rv = _ma.group(1), _ma.group(2).strip()
                if re.match(r'^\[', _rv) or _rv.startswith("{"):
                    continue
                if re.match(r'^jumlah\s+dari\s+\w+$', _rv):
                    scan_t[_lk] = "double"
                    if _lk == v:
                        return True
                    continue
                if is_string_expr(_rv, scan_t, func_ret_types):
                    scan_t[_lk] = "str"
                else:
                    _rp = preprocess_expr(_rv, list_lens, scan_t, func_ret_types)
                    _nt = detect_num_type(_rp, scan_t, func_ret_types)
                    if _lk == v and _nt == "double":
                        return True
                    if _lk != v:
                        scan_t[_lk] = _nt
        return False

    def kompilasi_blok(start, end, out, var_types, indent="    ", is_main=False, ret_type="double"):
        idx = start
        loop_counter = 0
        while idx < end:
            baris = baris_list[idx].strip()
            if not baris or baris.startswith("#"):
                idx += 1
                continue

            if is_main and baris.startswith("tugas "):
                m_fn = re.match(r'^tugas\s+(\w+)\(([^)]*)\)$', baris)
                _, pos_selesai = cari_selesai(idx, end)
                if m_fn:
                    nama_fn = m_fn.group(1)
                    params = [a.strip() for a in m_fn.group(2).split(",") if a.strip()]
                    str_params = set(prescan_fn_str_params.get(nama_fn, set()))
                    has_return = any(baris_list[k].strip().startswith("kembali ") for k in range(idx + 1, pos_selesai))
                    body_lines = [baris_list[_k].strip() for _k in range(idx + 1, pos_selesai)]
                    body_has_float_op = any(
                        (not _bl.startswith("#")) and (
                            '/' in re.sub(r'"(?:\\.|[^"\\])*"', '', _bl)
                            or re.search(r'\d+\.\d+', re.sub(r'"(?:\\.|[^"\\])*"', '', _bl))
                        )
                        for _bl in body_lines
                    )
                    fn_num_type = "long" if (not body_has_float_op and not prescan_fn_float_params.get(nama_fn, True)) else "double"
                    param_sig = ", ".join(f"{'char*' if p in str_params else fn_num_type} {p}" for p in params)
                    fn_types = dict(var_types)
                    for p in params:
                        fn_types[p] = "str" if p in str_params else fn_num_type
                    scan_types = dict(fn_types)
                    ret_is_str = False
                    ret_has_double = (fn_num_type == "double")
                    merged_ret = {**prescan_fn_ret, **func_ret_types}
                    for _bk in body_lines:
                        if _bk.startswith("kembali "):
                            _re = _bk[8:].strip()
                            if is_string_expr(_re, scan_types, merged_ret):
                                ret_is_str = True
                            elif detect_num_type(preprocess_expr(_re, list_lens, scan_types, merged_ret), scan_types, merged_ret) == "double":
                                ret_has_double = True
                        elif not _bk.startswith(("jika ", "lain ", "selama ", "untuk ", "ulangi ", "tugas ", "tampil ", "simpan ", "tambah ", "jalankan ", "#")):
                            _ma = re.match(r'^(\w+)\s*=\s*(.+)$', _bk)
                            if _ma and not _ma.group(2).startswith("="):
                                _rv = _ma.group(2).strip()
                                if is_string_expr(_rv, scan_types, merged_ret):
                                    scan_types[_ma.group(1)] = "str"
                                else:
                                    _nt = detect_num_type(preprocess_expr(_rv, list_lens, scan_types, merged_ret), scan_types, merged_ret)
                                    scan_types[_ma.group(1)] = _nt
                                    if _nt == "double":
                                        ret_has_double = True
                    ret_kind = "str" if ret_is_str else ("long" if (not ret_has_double and not body_has_float_op) else "double")
                    if has_return and prescan_fn_ret.get(nama_fn) == "str":
                        ret_kind = "str"
                    elif has_return and prescan_fn_ret.get(nama_fn) == "double" and ret_kind == "long":
                        ret_kind = "double"
                    ret_c = ("char*" if ret_kind == "str" else ret_kind) if has_return else "void"
                    if has_return:
                        func_ret_types[nama_fn] = ret_kind
                    fn_body = []
                    kompilasi_blok(idx + 1, pos_selesai, fn_body, fn_types, "    ", False, ret_kind)
                    funcs_c.append(f"static {ret_c} {nama_fn}({param_sig}) {{\n" + "\n".join(fn_body) + "\n}\n")
                idx = pos_selesai + 1
                continue

            if baris.startswith("kembali "):
                raw_ret = baris[8:].strip()
                if ret_type == "str":
                    eksp_r = preprocess_expr(raw_ret, list_lens, var_types, func_ret_types)
                    c_ret = build_concat_c(eksp_r, var_types, func_ret_types, list_lens) if len(split_concat_terms(eksp_r)) > 1 else eksp_r
                    out.append(f"{indent}return {c_ret};")
                else:
                    eksp = preprocess_expr(raw_ret, list_lens, var_types, func_ret_types)
                    out.append(f"{indent}return ({'long' if ret_type == 'long' else 'double'})({eksp});")
                idx += 1

            elif baris == "berhenti":
                out.append(f"{indent}break;")
                idx += 1

            elif baris == "lanjut":
                out.append(f"{indent}continue;")
                idx += 1

            elif baris.startswith("jalankan "):
                _cexpr = baris[9:].strip()
                out.append(f"{indent}niat_exec_cmd({_cexpr});")
                idx += 1

            elif baris.startswith("tampil "):
                eksp = baris[7:].strip()
                _t_parts = split_concat_terms(eksp)
                if len(_t_parts) == 1 and eksp.startswith('"') and eksp.endswith('"'):
                    fmt, args = fmt_to_printf(eksp[1:-1], var_types, promoted_vars)
                    if args:
                        out.append(f'{indent}printf("{fmt}\\n", {", ".join(args)});')
                    else:
                        out.append(f'{indent}printf("{fmt}\\n");')
                elif is_string_expr(eksp, var_types, func_ret_types):
                    eksp_p_str = preprocess_expr(eksp, list_lens)
                    c_str = build_concat_c(eksp_p_str, var_types, func_ret_types, list_lens) if len(_t_parts) > 1 else eksp_p_str
                    out.append(f'{indent}printf("%s\\n", {c_str});')
                else:
                    eksp_p = preprocess_expr(eksp, list_lens, var_types, func_ret_types)
                    t = var_types.get(eksp_p) if re.match(r'^\w+$', eksp_p) else detect_num_type(eksp_p, var_types, func_ret_types)
                    if eksp_p in promoted_vars and t == "double":
                        out.append(f'{indent}printf("%s\\n", niat_str_auto({eksp_p}));')
                    elif t == "double" or '[' in eksp_p:
                        out.append(f'{indent}printf("%s\\n", niat_str_auto((double)({eksp_p})));')
                    else:
                        out.append(f'{indent}printf("%ld\\n", (long)({eksp_p}));')
                idx += 1

            elif baris.startswith("tambah "):
                m_tmb = re.match(r'^tambah\s+(.+?)\s+ke\s+(\w+)$', baris)
                if m_tmb:
                    v_expr = m_tmb.group(1).strip()
                    v_list = m_tmb.group(2)
                    len_var = list_lens.get(v_list, f"{v_list}_len")
                    cap_var = f"{v_list}_cap"
                    if var_types.get(v_expr) == "str" or (v_expr.startswith('"') and v_expr.endswith('"')):
                        c_val = f"niat_str_to_double({v_expr})"
                    else:
                        c_val = f"(double)({preprocess_expr(v_expr, list_lens)})"
                    if var_types.get(v_list) == "list_str":
                        _vp = preprocess_expr(v_expr, list_lens)
                        _cs = build_concat_c(_vp, var_types, func_ret_types, list_lens) if len(split_concat_terms(_vp)) > 1 else _vp
                        out.append(f"{indent}niat_str_list_push(&{v_list}, &{len_var}, &{cap_var}, {_cs});")
                    else:
                        out.append(f"{indent}niat_list_push(&{v_list}, &{len_var}, &{cap_var}, {c_val});")
                idx += 1

            elif baris.startswith("simpan "):
                m_s_lit = re.match(r'^simpan\s+"([^"]+)"\s+(.+)$', baris)
                m_s_var = re.match(r'^simpan\s+(\w+)\s+(.+)$', baris)
                if m_s_lit:
                    c_path, raw_val = f'"{m_s_lit.group(1)}"', m_s_lit.group(2).strip()
                elif m_s_var:
                    c_path, raw_val = m_s_var.group(1), m_s_var.group(2).strip()
                else:
                    c_path, raw_val = None, None
                if c_path is not None:
                    if len(split_concat_terms(raw_val)) == 1 and raw_val.startswith('"') and raw_val.endswith('"'):
                        fmt, args = fmt_to_printf(raw_val[1:-1], var_types, promoted_vars)
                        out.append(f'{indent}{{ char _buf[1024]; snprintf(_buf, sizeof(_buf), "{fmt}"' + (f', {", ".join(args)}' if args else '') + f'); niat_simpan({c_path}, _buf); }}')
                    elif is_string_expr(raw_val, var_types, func_ret_types):
                        _vp = preprocess_expr(raw_val, list_lens)
                        _cs = build_concat_c(_vp, var_types, func_ret_types, list_lens) if len(split_concat_terms(_vp)) > 1 else _vp
                        out.append(f"{indent}niat_simpan({c_path}, {_cs});")
                    else:
                        _vp = preprocess_expr(raw_val, list_lens)
                        _fn = "niat_str_double" if detect_num_type(_vp, var_types, func_ret_types) == "double" else "niat_str_long"
                        out.append(f"{indent}niat_simpan({c_path}, {_fn}({_vp}));")
                idx += 1

            elif baris.startswith("ulangi "):
                m_ul = re.match(r'^ulangi\s+(.+?)\s+kali$', baris)
                _, pos_selesai = cari_selesai(idx, end)
                if m_ul:
                    lv = f"_i{loop_counter}"
                    loop_counter += 1
                    out.append(f"{indent}for (long {lv} = 0; {lv} < ({m_ul.group(1)}); {lv}++) {{")
                    kompilasi_blok(idx + 1, pos_selesai, out, var_types, indent + "    ")
                    out.append(f"{indent}}}")
                idx = pos_selesai + 1

            elif baris.startswith("selama "):
                kondisi = format_kondisi_c(baris[7:], var_types)
                _, pos_selesai = cari_selesai(idx, end)
                _slice = [baris_list[_k].strip() for _k in range(idx + 1, pos_selesai)]
                _unsafe_loop = any(_b.startswith(("tugas ", "coba", "kembali ")) for _b in _slice)
                _inv_vars = []
                if not _unsafe_loop:
                    for _v, _vt in sorted(var_types.items()):
                        if _vt != "double" or len(_inv_vars) >= 4:
                            continue
                        if re.search(rf'\b{re.escape(_v)}\b', kondisi):
                            continue
                        _used_mod = False
                        _safe_use = True
                        for _b in _slice:
                            if not _b or _b.startswith("#"):
                                continue
                            if not re.search(rf'\b{re.escape(_v)}\b', _b):
                                continue
                            if re.match(rf'^{re.escape(_v)}\s*(?:=|\+=|-=|\*=|/=)(?!=)', _b) or re.match(rf'^tambah\s+.+\s+ke\s+{re.escape(_v)}$', _b):
                                _safe_use = False
                                break
                            if ('"' in _b or '/' in _b or re.search(r'\b\w+\s*\(', _b)
                                    or _b.startswith(("tampil ", "simpan ", "kembali ", "jalankan ", "tambah "))):
                                _safe_use = False
                                break
                            if re.search(r'(?<!%)%(?![=%])', _b):
                                _used_mod = True
                        if _used_mod and _safe_use:
                            _inv_vars.append(_v)
                _fast_accs = []
                if not _unsafe_loop and _inv_vars:
                    for _v, _vt in sorted(var_types.items()):
                        if _vt != "double" or _v not in promoted_vars or _v in _inv_vars or len(_fast_accs) >= 2:
                            continue
                        if re.search(rf'\b{re.escape(_v)}\b', kondisi):
                            continue
                        _ok_acc = True
                        _saw_upd = False
                        for _b in _slice:
                            if not _b or _b.startswith("#"):
                                continue
                            if not re.search(rf'\b{re.escape(_v)}\b', _b):
                                continue
                            _ma = re.match(rf'^{re.escape(_v)}\s*=\s*(.+)$', _b)
                            if (not _ma or _ma.group(1).startswith("=") or '"' in _b or '/' in _b
                                    or re.search(r'\d+\.\d+', _b) or re.search(r'\b\w+\s*\(', _b)
                                    or '%' not in _ma.group(1)):
                                _ok_acc = False
                                break
                            _rhs_toks = re.findall(r'\b[a-zA-Z_]\w*\b', _ma.group(1))
                            if any(tok != _v and tok not in _inv_vars and var_types.get(tok) != "long" for tok in _rhs_toks):
                                _ok_acc = False
                                break
                            _saw_upd = True
                        if _ok_acc and _saw_upd:
                            _fast_accs.append(_v)
                if _inv_vars:
                    _all_chk = _inv_vars + _fast_accs
                    _cond_parts = [
                        f"({_v} >= -9007199254740992.0 && {_v} <= 9007199254740992.0 && {_v} == (double)(long){_v})"
                        for _v in _all_chk
                    ]
                    out.append(f"{indent}if ({' && '.join(_cond_parts)}) {{")
                    for _v in _all_chk:
                        out.append(f"{indent}    long _li_{_v} = (long){_v};")
                    _orig_slice = list(baris_list[idx + 1:pos_selesai])
                    _fast_types = dict(var_types)
                    try:
                        for _off, _raw in enumerate(_orig_slice):
                            _ns = _raw
                            for _v in _all_chk:
                                _ns = re.sub(rf'\b{re.escape(_v)}\b', f'_li_{_v}', _ns)
                            baris_list[idx + 1 + _off] = _ns
                        for _v in _all_chk:
                            _fast_types[f"_li_{_v}"] = "long"
                        out.append(f"{indent}    while ({kondisi}) {{")
                        kompilasi_blok(idx + 1, pos_selesai, out, _fast_types, indent + "        ", False, ret_type)
                        out.append(f"{indent}    }}")
                    finally:
                        baris_list[idx + 1:pos_selesai] = _orig_slice
                    for _v in _fast_accs:
                        out.append(f"{indent}    {_v} = (double)_li_{_v};")
                    out.append(f"{indent}}} else {{")
                    out.append(f"{indent}    while ({kondisi}) {{")
                    kompilasi_blok(idx + 1, pos_selesai, out, dict(var_types), indent + "        ", False, ret_type)
                    out.append(f"{indent}    }}")
                    out.append(f"{indent}}}")
                else:
                    out.append(f"{indent}while ({kondisi}) {{")
                    kompilasi_blok(idx + 1, pos_selesai, out, var_types, indent + "    ", False, ret_type)
                    out.append(f"{indent}}}")
                idx = pos_selesai + 1

            elif baris.startswith("untuk setiap "):
                m_fe = re.match(r'^untuk\s+setiap\s+(\w+)\s+(?:di|in)\s+(\w+)$', baris)
                _, pos_selesai = cari_selesai(idx, end)
                if m_fe:
                    v_item, v_src = m_fe.group(1), m_fe.group(2)
                    old_type = var_types.get(v_item)
                    if var_types.get(v_src) == "list_str":
                        lv = f"_ls{loop_counter}"
                        loop_counter += 1
                        var_types[v_item] = "str"
                        len_var = list_lens.get(v_src, f"{v_src}_len")
                        out.append(f"{indent}for (long {lv} = 0; {lv} < {len_var}; {lv}++) {{")
                        out.append(f"{indent}    char* {v_item} = {v_src}[{lv}];")
                        kompilasi_blok(idx + 1, pos_selesai, out, var_types, indent + "    ")
                        out.append(f"{indent}}}")
                    elif var_types.get(v_src) == "list_double":
                        lv = f"_li{loop_counter}"
                        loop_counter += 1
                        var_types[v_item] = "double"
                        len_var = list_lens.get(v_src, f"{v_src}_len")
                        out.append(f"{indent}for (long {lv} = 0; {lv} < {len_var}; {lv}++) {{")
                        out.append(f"{indent}    double {v_item} = {v_src}[{lv}];")
                        kompilasi_blok(idx + 1, pos_selesai, out, var_types, indent + "    ")
                        out.append(f"{indent}}}")
                    else:
                        var_types[v_item] = "str"
                        out.append(f"{indent}{{ char* _dup = strdup({v_src}); char* {v_item} = strtok(_dup, \"\\n\");")
                        out.append(f"{indent}while ({v_item}) {{")
                        kompilasi_blok(idx + 1, pos_selesai, out, var_types, indent + "    ")
                        out.append(f"{indent}    {v_item} = strtok(NULL, \"\\n\");")
                        out.append(f"{indent}}} free(_dup); }}")
                    if old_type is None:
                        del var_types[v_item]
                    else:
                        var_types[v_item] = old_type
                idx = pos_selesai + 1

            elif baris == "coba":
                pos_tangkap = -1
                level = 0
                j = idx + 1
                while j < end:
                    bj = baris_list[j].strip()
                    if bj.startswith(("jika ", "ulangi ", "untuk setiap ", "selama ", "tugas ")) or bj == "coba":
                        level += 1
                    elif bj == "selesai":
                        if level == 0:
                            pos_selesai = j
                            break
                        level -= 1
                    elif bj == "tangkap" and level == 0:
                        pos_tangkap = j
                    j += 1
                out.append(f"{indent}_niat_in_try = 1;")
                out.append(f"{indent}if (setjmp(_niat_jmp) == 0) {{")
                batas = pos_tangkap if pos_tangkap != -1 else pos_selesai
                kompilasi_blok(idx + 1, batas, out, var_types, indent + "    ")
                out.append(f"{indent}    _niat_in_try = 0;")
                out.append(f"{indent}}} else {{")
                out.append(f"{indent}    _niat_in_try = 0;")
                if pos_tangkap != -1:
                    kompilasi_blok(pos_tangkap + 1, pos_selesai, out, var_types, indent + "    ")
                out.append(f"{indent}}}")
                idx = pos_selesai + 1

            elif baris.startswith("jika "):
                cabang, pos_selesai = cari_cabang_jika(idx, end)
                for _ci, (_kind, _line_idx) in enumerate(cabang):
                    _next_idx = cabang[_ci + 1][1] if _ci + 1 < len(cabang) else pos_selesai
                    if _kind == "if":
                        _k = format_kondisi_c(baris_list[_line_idx].strip()[5:], var_types)
                        out.append(f"{indent}if ({_k}) {{")
                    elif _kind == "elif":
                        _k = format_kondisi_c(baris_list[_line_idx].strip()[10:], var_types)
                        out.append(f"{indent}}} else if ({_k}) {{")
                    else:
                        out.append(f"{indent}}} else {{")
                    kompilasi_blok(_line_idx + 1, _next_idx, out, var_types, indent + "    ")
                out.append(f"{indent}}}")
                idx = pos_selesai + 1

            elif _parse_top_call(baris) is not None:
                out.append(f"{indent}{preprocess_expr(baris, list_lens, var_types, func_ret_types)};")
                idx += 1

            elif re.match(r'^(\w+)\s*(\+=|-=|\*=|/=)\s*(.+)$', baris):
                m_ca = re.match(r'^(\w+)\s*(\+=|-=|\*=|/=)\s*(.+)$', baris)
                kiri_ca, op_ca, kanan_ca = m_ca.group(1), m_ca.group(2), m_ca.group(3).strip()
                if op_ca == "+=" and var_types.get(kiri_ca) == "str":
                    c_cat = build_concat_c(f"{kiri_ca} + {kanan_ca}", var_types, func_ret_types, list_lens)
                    out.append(f"{indent}{kiri_ca} = {c_cat};")
                else:
                    out.append(f"{indent}{kiri_ca} {op_ca} {preprocess_expr(kanan_ca, list_lens, var_types, func_ret_types)};")
                idx += 1

            elif "=" in baris:
                kiri, kanan = [x.strip() for x in baris.split("=", 1)]
                m_tanya = re.match(r'^tanya\s+"([^"]*)"$', kanan)
                m_baca = re.match(r'^baca\s+"([^"]+)"$', kanan)
                m_jml_teks = re.match(r'^jumlah\s+dari\s*\(\s*angka\s+di\s+(\w+)\s*\)$', kanan)
                m_jml_list = re.match(r'^jumlah\s+dari\s+(\w+)$', kanan)
                m_list = re.match(r'^\[([^\]]*)\]$', kanan)
                if m_tanya:
                    prompt = m_tanya.group(1)
                    if kiri not in var_types:
                        out.append(f'{indent}char* {kiri} = niat_tanya("{prompt}");')
                        var_types[kiri] = "str"
                    else:
                        out.append(f'{indent}{kiri} = niat_tanya("{prompt}");')
                elif kanan.startswith("{") and kanan.endswith("}"):
                    var_types[kiri] = "dict"
                    out.append(f"{indent}NiatDict {kiri} = niat_dict_new();")
                    inner = kanan[1:-1].strip()
                    if inner:
                        for pair in inner.split(","):
                            if ":" in pair:
                                dk, dv = [x.strip() for x in pair.split(":", 1)]
                                dk = dk.strip('"')
                                if dv.startswith('"') and dv.endswith('"'):
                                    out.append(f'{indent}niat_dict_set_str(&{kiri}, "{dk}", {dv});')
                                else:
                                    out.append(f'{indent}niat_dict_set_num(&{kiri}, "{dk}", (double)({dv}));')
                elif m_list:
                    elems = [e.strip() for e in m_list.group(1).split(",") if e.strip()]
                    len_var = f"{kiri}_len"
                    cap_var = f"{kiri}_cap"
                    list_lens[kiri] = len_var
                    is_str_list = len(elems) > 0 and all(e.startswith('"') and e.endswith('"') for e in elems)
                    if len(elems) == 0:
                        _scan_lt = dict(var_types)
                        for _k in range(idx + 1, end):
                            _bk = baris_list[_k].strip()
                            _mt = re.match(rf'^tambah\s+(.+?)\s+ke\s+{re.escape(kiri)}$', _bk)
                            if _mt and is_string_expr(_mt.group(1).strip(), _scan_lt, func_ret_types):
                                is_str_list = True
                                break
                            if _bk.startswith(("jika ", "lain ", "selama ", "untuk ", "ulangi ", "tugas ", "tampil ", "simpan ", "kembali ", "jalankan ", "#")):
                                continue
                            _ma = re.match(r'^(\w+)\s*=\s*(.+)$', _bk)
                            if _ma and not _ma.group(2).startswith("="):
                                _scan_lt[_ma.group(1)] = "str" if is_string_expr(_ma.group(2).strip(), _scan_lt, func_ret_types) else "double"
                    if is_str_list:
                        var_types[kiri] = "list_str"
                        n_el = len(elems)
                        init_cap = max(8, n_el)
                        out.append(f"{indent}long {len_var} = {n_el}; long {cap_var} = {init_cap};")
                        out.append(f"{indent}char** {kiri} = (char**)malloc((size_t){cap_var} * sizeof(char*));")
                        for _idx, _el in enumerate(elems):
                            out.append(f"{indent}{kiri}[{_idx}] = strdup({_el});")
                        idx += 1
                        continue
                    var_types[kiri] = "list_double"
                    n_el = len(elems)
                    cap_var = f"{kiri}_cap"
                    init_cap = max(8, n_el)
                    out.append(f"{indent}long {len_var} = {n_el}; long {cap_var} = {init_cap};")
                    out.append(f"{indent}double* {kiri} = (double*)malloc((size_t){cap_var} * sizeof(double));")
                    for _idx, _el in enumerate(elems):
                        out.append(f"{indent}{kiri}[{_idx}] = (double)({_el});")
                elif m_baca:
                    if kiri not in var_types:
                        out.append(f'{indent}char* {kiri} = niat_baca("{m_baca.group(1)}");')
                        var_types[kiri] = "str"
                    else:
                        out.append(f'{indent}{kiri} = niat_baca("{m_baca.group(1)}");')
                elif m_jml_teks:
                    if kiri not in var_types:
                        out.append(f"{indent}long {kiri} = niat_jumlah({m_jml_teks.group(1)});")
                        var_types[kiri] = "long"
                    else:
                        out.append(f"{indent}{kiri} = niat_jumlah({m_jml_teks.group(1)});")
                elif m_jml_list:
                    v_src = m_jml_list.group(1)
                    len_var = list_lens.get(v_src, f"{v_src}_len")
                    if kiri not in var_types:
                        out.append(f"{indent}double {kiri} = niat_jumlah_list({v_src}, {len_var});")
                        var_types[kiri] = "double"
                    else:
                        out.append(f"{indent}{kiri} = niat_jumlah_list({v_src}, {len_var});")
                elif is_string_expr(kanan, var_types, func_ret_types):
                    kanan_p_str = preprocess_expr(kanan, list_lens)
                    c_val = build_concat_c(kanan_p_str, var_types, func_ret_types, list_lens) if len(split_concat_terms(kanan_p_str)) > 1 else kanan_p_str
                    if kiri not in var_types:
                        out.append(f"{indent}char* {kiri} = {c_val};")
                        var_types[kiri] = "str"
                    else:
                        out.append(f"{indent}{kiri} = {c_val};")
                else:
                    kanan_p = preprocess_expr(kanan, list_lens, var_types, func_ret_types)
                    nt = detect_num_type(kanan_p, var_types, func_ret_types)
                    if kiri not in var_types and nt == "long" and _should_promote_double(kiri, idx + 1, end, var_types, is_main):
                        nt = "double"
                        promoted_vars.add(kiri)
                    c_type = "double" if nt == "double" else "long"
                    if kiri not in var_types:
                        out.append(f"{indent}{c_type} {kiri} = {kanan_p};")
                        var_types[kiri] = nt
                    else:
                        out.append(f"{indent}{kiri} = {kanan_p};")
                idx += 1
            else:
                raise SyntaxError(f"[Niat Error] Baris {idx+1} tidak dikenali (legacy): {baris}")

    prescan_vars, prescan_fn_str_params, prescan_fn_float_params, prescan_fn_ret = _prescan_program()
    kompilasi_blok(0, len(baris_list), main_c, global_types, "    ", True)
    free_stmts = [f"    free({v});" for v, t in global_types.items() if t in ("list_double", "list_str")] + [f"    niat_dict_free(&{v});" for v, t in global_types.items() if t == "dict"]
    free_block = ("\n" + "\n".join(free_stmts)) if free_stmts else ""
    kode_c = C_RUNTIME + "\n" + "\n".join(funcs_c) + "\nint main(int argc, char** argv) {\n    _niat_argc = argc; _niat_argv = argv;\n" + "\n".join(main_c) + free_block + "\n    return 0;\n}\n"
    return kode_c

def build_niat(file_nt, keep_c=False):
    kode = proses_impor(file_nt)
    base = os.path.splitext(os.path.basename(file_nt))[0]
    file_c = base + ".c"
    try:
        kode_c = transpile_ke_c(kode)
    except SyntaxError as e:
        print(e)
        sys.exit(1)
    with open(file_c, 'w', encoding='utf-8') as f:
        f.write(kode_c)

    print(f"[Niat v1.2.4] Generated {file_c} -> compiling binary '{base}'...")
    gcc_cmd = ["gcc", "-O3", "-march=native", "-flto", "-s", file_c, "-o", base]
    if True:
        gcc_cmd.append("-lm")
    res = subprocess.run(gcc_cmd, capture_output=True, text=True)
    if res.returncode != 0:
        print("[Niat Error] Gagal compile dengan gcc:\n" + res.stderr)
        sys.exit(1)

    if not keep_c and os.path.exists(file_c):
        os.remove(file_c)
        c_status = "(file .c dibersihkan)"
    else:
        c_status = f"(menyimpan {file_c})"

    ukuran = os.path.getsize(base)
    print(f"[Niat v1.2.4] Selesai! Ukuran binary '{base}': {ukuran:,} bytes ({ukuran/1024:.1f} KB) {c_status}")

if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "--wasm":
        keep_c = False
        safe = False
        gen_html = False
        serve = False
        port = 8080
        out_path = ""
        files = []
        i = 2
        while i < len(sys.argv):
            a = sys.argv[i]
            if a == "--keep-c":
                keep_c = True
                i += 1
            elif a == "--safe":
                safe = True
                i += 1
            elif a == "--html":
                gen_html = True
                i += 1
            elif a == "--serve":
                serve = True
                if i + 1 < len(sys.argv) and sys.argv[i + 1].isdigit():
                    port = int(sys.argv[i + 1])
                    i += 2
                else:
                    i += 1
            elif a == "--port":
                if i + 1 >= len(sys.argv) or not sys.argv[i + 1].isdigit():
                    print("[Niat Error] Flag --port membutuhkan angka port.")
                    sys.exit(1)
                port = int(sys.argv[i + 1])
                i += 2
            elif a in ("-o", "--output"):
                if i + 1 >= len(sys.argv):
                    print("[Niat Error] Flag -o membutuhkan path output.")
                    sys.exit(1)
                out_path = sys.argv[i + 1]
                i += 2
            elif a.startswith("-"):
                print(f"[Niat Error] Flag tidak dikenal: {a}")
                sys.exit(1)
            else:
                files.append(a)
                i += 1
        if not files:
            print("Pemakaian: niat --wasm <file.nt> [--keep-c] [-o out.wasm]")
            sys.exit(1)
        from niat_ast.__main__ import build_ast
        build_ast(files[0], keep_c=keep_c, output=out_path, wasm=True, safe=safe, html=gen_html, serve=serve, port=port)
        sys.exit(0)

    if len(sys.argv) >= 2 and sys.argv[1] == "--build":
        raw_args = sys.argv[2:]
        keep_c = False
        safe = False
        use_legacy = False
        out_path = ""
        files = []
        i = 0
        while i < len(raw_args):
            a = raw_args[i]
            if a == "--keep-c":
                keep_c = True
                i += 1
            elif a == "--safe":
                safe = True
                i += 1
            elif a == "--legacy":
                use_legacy = True
                i += 1
            elif a == "--ast":
                use_legacy = False
                i += 1
            elif a in ("-o", "--output"):
                if i + 1 >= len(raw_args):
                    print("[Niat Error] Flag -o membutuhkan path output.")
                    sys.exit(1)
                out_path = raw_args[i + 1]
                i += 2
            elif a.startswith("-"):
                print(f"[Niat Error] Flag tidak dikenal: {a}")
                sys.exit(1)
            else:
                files.append(a)
                i += 1
        if not files:
            print("[Niat Error] File .nt tidak disebutkan.")
            sys.exit(1)
        if use_legacy:
            if out_path:
                print("[Niat Error] Flag -o tidak didukung pada mode --legacy.")
                sys.exit(1)
            build_niat(files[0], keep_c=keep_c)
        else:
            niat_dir = os.path.dirname(os.path.abspath(__file__))
            if niat_dir not in sys.path:
                sys.path.insert(0, niat_dir)
            from niat_ast.__main__ import build_ast
            build_ast(files[0], keep_c=keep_c, output=out_path, safe=safe)
    elif len(sys.argv) >= 2 and sys.argv[1] in ("-v", "--version", "version"):
        print("Niat Language v1.5.0")
    elif len(sys.argv) >= 2 and sys.argv[1] in ("-h", "--help", "help"):
        print("Pemakaian:")
        print("  niat                                             (mode interaktif / REPL)")
        print("  niat <file.nt>                                   (jalankan langsung)")
        print("  niat --build <file.nt> [--keep-c] [-o out]       (compile native via AST + C)")
        print("  niat --wasm <file.nt> [--html] [--serve [port]]  (compile & preview WASM 0-import)")
        print("  niat --build <file.nt> --legacy [--keep-c]       (fallback: engine regex v1.2.4)")
        print("  niat --version | -v | version                    (tampilkan versi)")
        print("  niat --help | -h | help                          (tampilkan bantuan)")
    elif len(sys.argv) >= 2:
        if sys.argv[1].startswith("-"):
            print(f"[Niat Error] Flag tidak dikenal: {sys.argv[1]}")
            sys.exit(1)
        for bad_flag in ("--wasm", "--build"):
            if bad_flag in sys.argv[2:]:
                print(f"[Niat Error] Flag '{bad_flag}' harus diletakkan sebelum nama file: niat {bad_flag} {sys.argv[1]}")
                sys.exit(1)
        kode = proses_impor(sys.argv[1])
        jalankan_niat(kode, sys.argv[2:])
    else:
        print("Niat Language v1.5.0 — REPL Interaktif (ketik 'keluar' atau 'exit' untuk berhenti)")
        buffer = []
        while True:
            try:
                prompt = "...  " if buffer else "niat> "
                baris = input(prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not buffer and baris.strip().lower() in ("keluar", "exit", "quit"):
                break
            if buffer and baris.strip() == "":
                kode = "\n".join(buffer)
                buffer.clear()
                try:
                    jalankan_niat(kode, [])
                except Exception as e:
                    print(f"[Niat Error] {e}")
                continue
            if baris.strip().endswith(":") or buffer:
                buffer.append(baris)
                continue
            if not baris.strip():
                continue
            try:
                jalankan_niat(baris, [])
            except Exception as e:
                print(f"[Niat Error] {e}")
