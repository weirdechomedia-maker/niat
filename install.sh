#!/usr/bin/env bash
set -euo pipefail

NIAT_VER="1.3.1"
echo "=== Menginstal Niat Language (.nt) v${NIAT_VER} ==="

suggest_install() {
    local pkg="$1"
    if command -v pkg >/dev/null 2>&1; then
        echo "pkg install ${pkg}"
    elif command -v apt-get >/dev/null 2>&1; then
        echo "sudo apt-get install -y ${pkg}"
    elif command -v dnf >/dev/null 2>&1; then
        echo "sudo dnf install -y ${pkg}"
    elif command -v pacman >/dev/null 2>&1; then
        echo "sudo pacman -S ${pkg}"
    elif command -v brew >/dev/null 2>&1; then
        echo "brew install ${pkg}"
    else
        echo "instal ${pkg} melalui package manager sistem Anda"
    fi
}

if ! command -v python3 >/dev/null 2>&1; then
    echo "[Error] python3 belum terpasang. Jalankan: $(suggest_install python3)"
    exit 1
fi

if ! command -v gcc >/dev/null 2>&1; then
    echo "[Error] gcc belum terpasang. Jalankan: $(suggest_install gcc)"
    exit 1
fi

SRC_DIR="$(cd "$(dirname "$0")" && pwd)"

# Deteksi lokasi instalasi otomatis (Termux, root Linux/macOS, atau user non-root)
if [ -n "${PREFIX:-}" ] && [ -d "${PREFIX}/bin" ] && [ -w "${PREFIX}/bin" ]; then
    BIN_DIR="${PREFIX}/bin"
    TARGET_DIR="${PREFIX}/opt/niat"
elif [ -w "/usr/local/bin" ] && { [ -w "/opt" ] || [ -w "/opt/niat" ]; }; then
    BIN_DIR="/usr/local/bin"
    TARGET_DIR="/opt/niat"
else
    BIN_DIR="${HOME}/.local/bin"
    TARGET_DIR="${HOME}/.local/share/niat"
fi

# Izinkan override manual via environment variable
BIN_DIR="${NIAT_BIN_DIR:-$BIN_DIR}"
TARGET_DIR="${NIAT_HOME:-$TARGET_DIR}"

mkdir -p "$TARGET_DIR" "$BIN_DIR"

if [ "$SRC_DIR" != "$TARGET_DIR" ]; then
    cp -f "$SRC_DIR/niat.py" "$TARGET_DIR/niat.py"
    [ -d "$SRC_DIR/niat_ast" ] && rm -rf "$TARGET_DIR/niat_ast" && cp -r "$SRC_DIR/niat_ast" "$TARGET_DIR/niat_ast"
    [ -f "$SRC_DIR/README.md" ] && cp -f "$SRC_DIR/README.md" "$TARGET_DIR/README.md"
    [ -f "$SRC_DIR/LICENSE" ] && cp -f "$SRC_DIR/LICENSE" "$TARGET_DIR/LICENSE"
    if [ -d "$SRC_DIR/examples" ]; then
        mkdir -p "$TARGET_DIR/examples"
        cp -rf "$SRC_DIR/examples/"* "$TARGET_DIR/examples/"
    fi
fi

cat <<WRAPPER > "$BIN_DIR/niat"
#!/usr/bin/env bash
exec python3 "${TARGET_DIR}/niat.py" "\$@"
WRAPPER
chmod +x "$BIN_DIR/niat"

echo "[OK] Niat Language v${NIAT_VER} berhasil dipasang"
echo "     Runtime : ${TARGET_DIR}"
echo "     Command : ${BIN_DIR}/niat"

case ":${PATH}:" in
    *":${BIN_DIR}:"*) ;;
    *) echo "[Info] Tambahkan ${BIN_DIR} ke PATH: export PATH=\"${BIN_DIR}:\$PATH\"" ;;
esac

"${BIN_DIR}/niat" version || true
echo ""
echo "Contoh uji cepat:"
if [ -f "$TARGET_DIR/examples/tes_v11_bilingual.nt" ]; then
    echo "  niat run ${TARGET_DIR}/examples/tes_v11_bilingual.nt"
fi
if [ -f "$TARGET_DIR/examples/bench.nt" ]; then
    echo "  niat build ${TARGET_DIR}/examples/bench.nt && ./bench"
fi
