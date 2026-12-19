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
    for baris in baris_list:
        m = re.match(r'^\s*impor\s+"([^"]+)"\s*$', baris)
        if m:
            target = m.group(1)
            target_path = target if os.path.isabs(target) else os.path.join(base_dir, target)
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

def jalankan_niat(kode, cli_args=None):
    kode = normalisasi_bilingual(kode)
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

    def panggil_fungsi(nama_fn, arg_str):
        param_names, f_start, f_end = fungsi[nama_fn]
        arg_vals = [evaluasi_ekspresi(a) for a in arg_str.split(",") if a.strip()]
        env_lama = env.copy()
        for p, v in zip(param_names, arg_vals):
            env[p] = v
        ret_val = None
        try:
            eksekusi_blok(f_start, f_end)
        except NiatReturn as r:
            ret_val = r.value
        env.clear()
        env.update(env_lama)
        return ret_val

    def evaluasi_ekspresi(eksp):
        eksp = eksp.strip()

        m_tanya = re.match(r'^tanya\s+"([^"]*)"$', eksp)
        if m_tanya:
            return input(m_tanya.group(1))

        m_baca = re.match(r'^baca\s+"([^"]+)"$', eksp)
        if m_baca:
            path = m_baca.group(1)
            if not os.path.exists(path):
                if not _in_try[0]:
                    print(f"[Niat Error] File '{path}' tidak ditemukan.")
                sys.exit(1)
            with open(path, 'r', encoding='utf-8') as f:
                return f.read()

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

        m_len = re.match(r'^panjang\(\s*(\w+)\s*\)$', eksp)
        if m_len:
            return len(env.get(m_len.group(1), []))

        m_call = re.match(r'^(\w+)\(([^)]*)\)$', eksp)
        if m_call and m_call.group(1) in fungsi:
            return panggil_fungsi(m_call.group(1), m_call.group(2))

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
            }
            return eval(eksp, {"__builtins__": {}, **niat_builtins}, env)
        except Exception:
            return env.get(eksp, eksp)

    def format_teks(teks):
        def ganti(m):
            kunci = m.group(1).strip()
            return str(env.get(kunci, f"{{{kunci}}}"))
        return re.sub(r'\{([^}]+)\}', ganti, teks)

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
                    if v_list not in env or not isinstance(env[v_list], list):
                        env[v_list] = []
                    env[v_list].append(val)
                idx += 1
            elif baris.startswith("simpan "):
                m_simpan = re.match(r'^simpan\s+"([^"]+)"\s+(.+)$', baris)
                if m_simpan:
                    path = m_simpan.group(1)
                    nilai = evaluasi_ekspresi(m_simpan.group(2))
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
                m_fe = re.match(r'^untuk\s+setiap\s+(\w+)\s+di\s+(\w+)$', baris)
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
                kondisi = baris[5:].strip()
                hasil_kondisi = bool(evaluasi_ekspresi(kondisi))
                pos_lain, pos_selesai = cari_selesai(idx, end)
                if hasil_kondisi:
                    batas = pos_lain if pos_lain != -1 else pos_selesai
                    eksekusi_blok(idx + 1, batas)
                elif pos_lain != -1:
                    eksekusi_blok(pos_lain + 1, pos_selesai)
                idx = pos_selesai + 1
            elif re.match(r'^(\w+)\(([^)]*)\)$', baris):
                m_call = re.match(r'^(\w+)\(([^)]*)\)$', baris)
                if m_call.group(1) in fungsi:
                    panggil_fungsi(m_call.group(1), m_call.group(2))
                idx += 1
            elif "=" in baris:
                kiri, kanan = baris.split("=", 1)
                env[kiri.strip()] = evaluasi_ekspresi(kanan)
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
static inline char* niat_str_trim(const char* s) {
    if (!s) return "";
    while (*s && isspace((unsigned char)*s)) s++;
    size_t len = strlen(s);
    while (len > 0 && isspace((unsigned char)s[len - 1])) len--;
    char* out = (char*)malloc(len + 1);
    memcpy(out, s, len);
    out[len] = '\0';
    return out;
}
static inline char* niat_str_upper(const char* s) {
    if (!s) return "";
    size_t len = strlen(s);
    char* out = (char*)malloc(len + 1);
    for (size_t i = 0; i < len; i++) out[i] = (char)toupper((unsigned char)s[i]);
    out[len] = '\0';
    return out;
}
static inline char* niat_str_lower(const char* s) {
    if (!s) return "";
    size_t len = strlen(s);
    char* out = (char*)malloc(len + 1);
    for (size_t i = 0; i < len; i++) out[i] = (char)tolower((unsigned char)s[i]);
    out[len] = '\0';
    return out;
}
static inline char* niat_str_replace(const char* s, const char* old_s, const char* new_s) {
    if (!s || !old_s || !new_s || !*old_s) return strdup(s ? s : "");
    size_t olen = strlen(old_s), nlen = strlen(new_s);
    const char* p = s;
    size_t count = 0;
    while ((p = strstr(p, old_s))) { count++; p += olen; }
    char* out = (char*)malloc(strlen(s) + count * (nlen - olen) + 1);
    char* d = out;
    p = s;
    const char* hit;
    while ((hit = strstr(p, old_s))) {
        size_t chunk = (size_t)(hit - p);
        memcpy(d, p, chunk); d += chunk;
        memcpy(d, new_s, nlen); d += nlen;
        p = hit + olen;
    }
    strcpy(d, p);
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
    const char* keys[64];
    char* str_vals[64];
    double num_vals[64];
    int is_str[64];
    long len;
} NiatDict;

static inline NiatDict niat_dict_new(void) {
    NiatDict d;
    d.len = 0;
    return d;
}

static inline void niat_dict_set_str(NiatDict* d, const char* k, const char* v) {
    for (long i = 0; i < d->len; i++) {
        if (strcmp(d->keys[i], k) == 0) { d->str_vals[i] = strdup(v); d->is_str[i] = 1; return; }
    }
    if (d->len < 64) {
        d->keys[d->len] = k;
        d->str_vals[d->len] = strdup(v);
        d->is_str[d->len] = 1;
        d->len++;
    }
}

static inline void niat_dict_set_num(NiatDict* d, const char* k, double v) {
    for (long i = 0; i < d->len; i++) {
        if (strcmp(d->keys[i], k) == 0) { d->num_vals[i] = v; d->is_str[i] = 0; return; }
    }
    if (d->len < 64) {
        d->keys[d->len] = k;
        d->num_vals[d->len] = v;
        d->is_str[d->len] = 0;
        d->len++;
    }
}

static inline char* niat_dict_get_str(const NiatDict* d, const char* k) {
    for (long i = 0; i < d->len; i++) {
        if (strcmp(d->keys[i], k) == 0) {
            if (d->is_str[i]) return d->str_vals[i];
            char* buf = (char*)malloc(64);
            snprintf(buf, 64, "%.2f", d->num_vals[i]);
            return buf;
        }
    }
    return "";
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

static void niat_simpan(const char* path, const char* content) {
    FILE* f = fopen(path, "wb");
    if (!f) { fprintf(stderr, "[Niat Error] Gagal menyimpan '%s'.\n", path); exit(1); }
    fputs(content, f);
    fclose(f);
}

static char* niat_concat_ss(const char* a, const char* b) {
    size_t la = strlen(a), lb = strlen(b);
    char* res = (char*)malloc(la + lb + 1);
    if (!res) exit(1);
    memcpy(res, a, la);
    memcpy(res + la, b, lb + 1);
    return res;
}

static char* niat_str_long(long v) {
    char* buf = (char*)malloc(32);
    if (!buf) exit(1);
    snprintf(buf, 32, "%ld", v);
    return buf;
}

static char* niat_str_double(double v) {
    char* buf = (char*)malloc(64);
    if (!buf) exit(1);
    snprintf(buf, 64, "%.2f", v);
    return buf;
}
'''

def fmt_to_printf(teks, var_types):
    fmt = ""
    args = []
    pos = 0
    for m in re.finditer(r'\{(\w+)\}', teks):
        chunk = teks[pos:m.start()].replace('\\', '\\\\').replace('"', '\\"').replace('%', '%%')
        fmt += chunk
        v = m.group(1)
        t = var_types.get(v, "long")
        if t == "str":
            fmt += "%s"
        elif t == "double":
            fmt += "%.2f"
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

def is_string_expr(eksp, var_types):
    parts = split_concat_terms(eksp)
    if len(parts) == 1:
        p = parts[0]
        if p.startswith('"') and p.endswith('"'): return True
        if var_types.get(p) == "str" or p.startswith("argumen(") or p.startswith("niat_arg("): return True
        if '[' in p:
            _base = p.split('[')[0].strip()
            if var_types.get(_base) in ("list_str", "dict"): return True
        return False
    return any((p.startswith('"') and p.endswith('"')) or var_types.get(p) == "str" for p in parts)

def detect_num_type(eksp, var_types, func_ret_types):
    if re.search(r'\d+\.\d+', eksp) or '/' in eksp:
        return "double"
    for tok in re.findall(r'\b[a-zA-Z_]\w*\b', eksp):
        if var_types.get(tok) == "double" or func_ret_types.get(tok) == "double":
            return "double"
    return "long"

def preprocess_expr(eksp, list_lens):
    eksp = re.sub(r'\bjumlah_arg\b', 'niat_jumlah_arg()', eksp)
    eksp = re.sub(r'\bargumen\(\s*([^)]+)\s*\)', r'niat_arg(\1)', eksp)
    eksp = re.sub(r'\b(?:rapikan|trim)\(', 'niat_str_trim(', eksp)
    eksp = re.sub(r'\b(?:besar|upper)\(', 'niat_str_upper(', eksp)
    eksp = re.sub(r'\b(?:kecil|lower)\(', 'niat_str_lower(', eksp)
    eksp = re.sub(r'\b(?:ganti|replace)\(', 'niat_str_replace(', eksp)
    eksp = re.sub(r'\b(\w+)\["([^"]+)"\]', r'niat_dict_get_str(&\1, "\2")', eksp)
    def repl_len(m):
        v = m.group(1)
        return list_lens.get(v, f"{v}_len")
    eksp = re.sub(r'\bpanjang\(\s*(\w+)\s*\)', repl_len, eksp)
    def repl_sum(m):
        v = m.group(1)
        return f"niat_jumlah_list({v}, {list_lens.get(v, v + '_len')})"
    eksp = re.sub(r'\bjumlah\s+dari\s+(\w+)\b(?!\s*\()', repl_sum, eksp)
    return eksp

def build_concat_c(eksp, var_types, func_ret_types, list_lens):
    parts = split_concat_terms(eksp)
    def term_to_str(p):
        p = preprocess_expr(p, list_lens)
        if p.startswith('"') and p.endswith('"'):
            return p
        if p.startswith(("niat_dict_get_str(", "niat_arg(", "niat_str_trim(", "niat_str_upper(", "niat_str_lower(", "niat_str_replace(")):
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

    def kompilasi_blok(start, end, out, var_types, indent="    ", is_main=False):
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
                    param_sig = ", ".join(f"double {p}" for p in params)
                    has_return = any(baris_list[k].strip().startswith("kembali ") for k in range(idx + 1, pos_selesai))
                    ret_c = "double" if has_return else "void"
                    if has_return:
                        func_ret_types[nama_fn] = "double"
                    fn_types = dict(var_types)
                    for p in params:
                        fn_types[p] = "double"
                    fn_body = []
                    kompilasi_blok(idx + 1, pos_selesai, fn_body, fn_types, "    ", False)
                    funcs_c.append(f"static {ret_c} {nama_fn}({param_sig}) {{\n" + "\n".join(fn_body) + "\n}\n")
                idx = pos_selesai + 1
                continue

            if baris.startswith("kembali "):
                eksp = preprocess_expr(baris[8:].strip(), list_lens)
                out.append(f"{indent}return (double)({eksp});")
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
                if eksp.startswith('"') and eksp.endswith('"') and '+' not in eksp:
                    fmt, args = fmt_to_printf(eksp[1:-1], var_types)
                    if args:
                        out.append(f'{indent}printf("{fmt}\\n", {", ".join(args)});')
                    else:
                        out.append(f'{indent}printf("{fmt}\\n");')
                elif is_string_expr(eksp, var_types):
                    c_str = build_concat_c(eksp, var_types, func_ret_types, list_lens) if '+' in eksp else eksp
                    out.append(f'{indent}printf("%s\\n", {c_str});')
                else:
                    eksp_p = preprocess_expr(eksp, list_lens)
                    t = var_types.get(eksp_p) if re.match(r'^\w+$', eksp_p) else detect_num_type(eksp_p, var_types, func_ret_types)
                    if t == "double" or '[' in eksp_p:
                        out.append(f'{indent}printf("%.2f\\n", (double)({eksp_p}));')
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
                        out.append(f"{indent}niat_str_list_push(&{v_list}, &{len_var}, &{cap_var}, {v_expr});")
                    else:
                        out.append(f"{indent}niat_list_push(&{v_list}, &{len_var}, &{cap_var}, {c_val});")
                idx += 1

            elif baris.startswith("simpan "):
                m_s = re.match(r'^simpan\s+"([^"]+)"\s+"([^"]*)"$', baris)
                if m_s:
                    path, teks = m_s.group(1), m_s.group(2)
                    fmt, args = fmt_to_printf(teks, var_types)
                    out.append(f'{indent}{{ char _buf[1024]; snprintf(_buf, sizeof(_buf), "{fmt}"' + (f', {", ".join(args)}' if args else '') + f'); niat_simpan("{path}", _buf); }}')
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
                kondisi = preprocess_expr(baris[7:].strip(), list_lens)
                _, pos_selesai = cari_selesai(idx, end)
                out.append(f"{indent}while ({kondisi}) {{")
                kompilasi_blok(idx + 1, pos_selesai, out, var_types, indent + "    ")
                out.append(f"{indent}}}")
                idx = pos_selesai + 1

            elif baris.startswith("untuk setiap "):
                m_fe = re.match(r'^untuk\s+setiap\s+(\w+)\s+di\s+(\w+)$', baris)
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
                kondisi = preprocess_expr(baris[5:].strip(), list_lens)
                m_str_cmp = re.match(r'^(\w+)\s*(==|!=)\s*"([^"]*)"$', kondisi)
                if m_str_cmp:
                    v_l, op_c, s_r = m_str_cmp.group(1), m_str_cmp.group(2), m_str_cmp.group(3)
                    if var_types.get(v_l) == "str":
                        kondisi = f'(strcmp({v_l}, "{s_r}") {op_c} 0)'
                else:
                    m_var_cmp = re.match(r'^(\w+)\s*(==|!=)\s*(\w+)$', kondisi)
                    if m_var_cmp:
                        v_l, op_c, v_r = m_var_cmp.group(1), m_var_cmp.group(2), m_var_cmp.group(3)
                        if var_types.get(v_l) == "str" and var_types.get(v_r) == "str":
                            kondisi = f'(strcmp({v_l}, {v_r}) {op_c} 0)' 
                pos_lain, pos_selesai = cari_selesai(idx, end)
                out.append(f"{indent}if ({kondisi}) {{")
                batas = pos_lain if pos_lain != -1 else pos_selesai
                kompilasi_blok(idx + 1, batas, out, var_types, indent + "    ")
                if pos_lain != -1:
                    out.append(f"{indent}}} else {{")
                    kompilasi_blok(pos_lain + 1, pos_selesai, out, var_types, indent + "    ")
                out.append(f"{indent}}}")
                idx = pos_selesai + 1

            elif re.match(r'^(\w+)\(([^)]*)\)$', baris):
                out.append(f"{indent}{baris};")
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
                elif is_string_expr(kanan, var_types):
                    kanan_p_str = preprocess_expr(kanan, list_lens)
                    c_val = build_concat_c(kanan_p_str, var_types, func_ret_types, list_lens) if '+' in kanan_p_str else kanan_p_str
                    if kiri not in var_types:
                        out.append(f"{indent}char* {kiri} = {c_val};")
                        var_types[kiri] = "str"
                    else:
                        out.append(f"{indent}{kiri} = {c_val};")
                else:
                    kanan_p = preprocess_expr(kanan, list_lens)
                    nt = detect_num_type(kanan_p, var_types, func_ret_types)
                    c_type = "double" if nt == "double" else "long"
                    if kiri not in var_types:
                        out.append(f"{indent}{c_type} {kiri} = {kanan_p};")
                        var_types[kiri] = nt
                    else:
                        out.append(f"{indent}{kiri} = {kanan_p};")
                idx += 1
            else:
                idx += 1

    kompilasi_blok(0, len(baris_list), main_c, global_types, "    ", True)
    free_stmts = [f"    free({v});" for v, t in global_types.items() if t in ("list_double", "list_str")]
    free_block = ("\n" + "\n".join(free_stmts)) if free_stmts else ""
    kode_c = C_RUNTIME + "\n" + "\n".join(funcs_c) + "\nint main(int argc, char** argv) {\n    _niat_argc = argc; _niat_argv = argv;\n" + "\n".join(main_c) + free_block + "\n    return 0;\n}\n"
    return kode_c

def build_niat(file_nt, keep_c=False):
    kode = proses_impor(file_nt)
    base = os.path.splitext(os.path.basename(file_nt))[0]
    file_c = base + ".c"
    kode_c = transpile_ke_c(kode)
    with open(file_c, 'w', encoding='utf-8') as f:
        f.write(kode_c)

    print(f"[Niat v1.2] Generated {file_c} -> compiling binary '{base}'...")
    res = subprocess.run(["gcc", "-O3", "-march=native", "-flto", "-s", file_c, "-o", base], capture_output=True, text=True)
    if res.returncode != 0:
        print("[Niat Error] Gagal compile dengan gcc:\n" + res.stderr)
        sys.exit(1)

    if not keep_c and os.path.exists(file_c):
        os.remove(file_c)
        c_status = "(file .c dibersihkan)"
    else:
        c_status = f"(menyimpan {file_c})"

    ukuran = os.path.getsize(base)
    print(f"[Niat v1.2] Selesai! Ukuran binary '{base}': {ukuran:,} bytes ({ukuran/1024:.1f} KB) {c_status}")

if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--build":
        keep_c = "--keep-c" in sys.argv[2:]
        args = [a for a in sys.argv[2:] if a != "--keep-c"]
        if not args:
            print("[Niat Error] File .nt tidak disebutkan.")
            sys.exit(1)
        build_niat(args[0], keep_c=keep_c)
    elif len(sys.argv) >= 2:
        kode = proses_impor(sys.argv[1])
        jalankan_niat(kode, sys.argv[2:])
    else:
        print("Pemakaian:")
        print("  niat run <file.nt>    (jalankan langsung)")
        print("  niat build <file.nt>  (compile ke native binary via C)")
