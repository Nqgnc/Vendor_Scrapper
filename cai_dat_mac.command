#!/bin/bash
set -u
cd "$(dirname "$0")" || exit 1

echo "====================================================================="
echo "   CAI DAT MOI TRUONG - GIAHUY SCRAPER V2 (macOS)"
echo "====================================================================="
echo ""

# Go bo co quarantine neu file duoc tai/copy qua AirDrop hoac Zip
xattr -dr com.apple.quarantine "$PWD" 2>/dev/null || true

# Tim Python 3.10+ (uu tien python3 trong PATH, Homebrew, python.org)
PY_BIN=""
for candidate in \
    "$(command -v python3 2>/dev/null)" \
    "/opt/homebrew/bin/python3" \
    "/usr/local/bin/python3" \
    "/Library/Frameworks/Python.framework/Versions/3.13/bin/python3" \
    "/Library/Frameworks/Python.framework/Versions/3.12/bin/python3" \
    "/Library/Frameworks/Python.framework/Versions/3.11/bin/python3" \
    "/Library/Frameworks/Python.framework/Versions/3.10/bin/python3"; do
    if [ -n "$candidate" ] && [ -x "$candidate" ]; then
        if "$candidate" -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >/dev/null 2>&1; then
            PY_BIN="$candidate"
            break
        fi
    fi
done

if [ -z "$PY_BIN" ]; then
    echo "[LOI] May chua cai Python 3.10+!"
    echo "Vui long cai bang Homebrew:  brew install python"
    echo "Hoac tai tai: https://www.python.org/downloads/macos/"
    read -r -p "Nhan Enter de dong..."
    exit 1
fi

echo "[*] Su dung Python: $PY_BIN ($("$PY_BIN" --version))"

echo ""
echo "[1/3] Dang tao/kiem tra moi truong ao (.venv)..."
if [ ! -d ".venv" ]; then
    "$PY_BIN" -m venv .venv
    if [ $? -ne 0 ]; then
        echo "[LOI] Khong tao duoc .venv!"
        read -r -p "Nhan Enter de dong..."
        exit 1
    fi
fi

# shellcheck disable=SC1091
source ".venv/bin/activate"

echo ""
echo "[2/3] Dang cai dat thu vien trong requirements.txt..."
if [ ! -f "requirements.txt" ]; then
    echo "[LOI] Khong tim thay file requirements.txt trong thu muc hien tai!"
    read -r -p "Nhan Enter de dong..."
    exit 1
fi

python -m pip install --upgrade pip
python -m pip install -r "requirements.txt"
if [ $? -ne 0 ]; then
    echo "[LOI] Cai dat thu vien that bai. Vui long kiem tra ket noi mang!"
    read -r -p "Nhan Enter de dong..."
    exit 1
fi

echo ""
echo "[3/3] Dang tai trinh duyet Chromium cho Playwright..."
python -m playwright install chromium
if [ $? -ne 0 ]; then
    echo "[LOI] Tai Chromium that bai!"
    read -r -p "Nhan Enter de dong..."
    exit 1
fi

# Cap quyen thuc thi cho cac file .command
chmod +x "$PWD"/*.command 2>/dev/null || true

echo ""
echo "====================================================================="
echo "  [HOAN TAT] May Mac da san sang chay!"
echo "  - De dang nhap Google Maps: chay 'source .venv/bin/activate && python login_account.py'"
echo "  - De bat dau cao du lieu: nhan dup vao menu_mac.command (hoac chay ./menu_mac.command)"
echo "====================================================================="
read -r -p "Nhan Enter de dong..."
