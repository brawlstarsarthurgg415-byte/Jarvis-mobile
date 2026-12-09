#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
command -v python >/dev/null 2>&1 || { echo 'Instale Python: pkg install python'; exit 1; }
python -m pip install 'fastapi==0.115.12' 'pydantic<2' uvicorn websockets httpx python-multipart cryptography
mkdir -p "$PREFIX/bin"
cat > "$PREFIX/bin/jarvis-mobile" <<EOF
#!/data/data/com.termux/files/usr/bin/bash
cd "$ROOT"
exec python -u "$ROOT/android_termux/jarvis_mobile.py" "\$@"
EOF
chmod 700 "$PREFIX/bin/jarvis-mobile"
echo 'Comando instalado: jarvis-mobile'
