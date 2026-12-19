#!/usr/bin/env bash
set -e

echo "=== Menginstal Niat Language (.nt) v1.1 ==="

if ! command -v python3 >/dev/null 2>&1; then
    echo "[Error] python3 belum terpasang. Instal terlebih dahulu (mis. apt install python3)."
    exit 1
fi

if ! command -v gcc >/dev/null 2>&1; then
    echo "[Error] gcc belum terpasang. Instal terlebih dahulu (mis. apt install gcc)."
    exit 1
fi

SRC_DIR="$(cd "$(dirname "$0")" && pwd)"
TARGET_DIR="/opt/niat"

mkdir -p "$TARGET_DIR/examples"

if [ "$SRC_DIR" != "$TARGET_DIR" ]; then
    cp -f "$SRC_DIR/niat.py" "$TARGET_DIR/niat.py"
    cp -f "$SRC_DIR/README.md" "$TARGET_DIR/README.md" 2>/dev/null || true
    cp -f "$SRC_DIR/LICENSE" "$TARGET_DIR/LICENSE" 2>/dev/null || true
    cp -rf "$SRC_DIR/examples/"* "$TARGET_DIR/examples/" 2>/dev/null || true
fi

cat << 'WRAPPER' > /usr/local/bin/niat
#!/usr/bin/env bash
python3 /opt/niat/niat.py "$@"
WRAPPER

chmod +x /usr/local/bin/niat

echo "[OK] Niat Language v1.1 berhasil dipasang di $TARGET_DIR"
niat version
echo "Contoh uji cepat:"
echo "  niat run /opt/niat/examples/tes_v11_bilingual.nt"
echo "  niat build /opt/niat/examples/bench.nt && ./bench"
