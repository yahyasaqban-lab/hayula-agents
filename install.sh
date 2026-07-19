#!/usr/bin/env bash
# 🐉 Hayula Agents — One-Command Installer
# يدعم Linux + macOS + WSL
# لا يحتاج Git, Brew, Snap, أو أي حزمة مسبقة

set -e
RED='\033[0;31m'; GREEN='\033[0;32m'; CYAN='\033[0;36m'; YELLOW='\033[1;33m'; NC='\033[0m'

echo -e "${CYAN}"
echo "  ╔═══════════════════════════════════════╗"
echo "  ║    🐉 Hayula Agents — Installation    ║"
echo "  ╚═══════════════════════════════════════╝"
echo -e "${NC}"

# === 1. نظام التشغيل ===
OS="unknown"
case "$(uname -s)" in
    Darwin*)  OS="macos" ;;
    Linux*)   OS="linux" ;;
    MINGW*|MSYS*|CYGWIN*) OS="windows" ;;
esac
echo -e "  ${GREEN}✓${NC} النظام: ${OS}"

# === 2. Python ===
PYTHON=""
for cmd in python3.12 python3.11 python3; do
    if command -v $cmd &>/dev/null; then
        PYTHON=$cmd
        break
    fi
done

if [ -z "$PYTHON" ]; then
    echo -e "  ${YELLOW}⚠ Python غير موجود. جارٍ التثبيت...${NC}"
    if [ "$OS" = "macos" ]; then
        curl -sfL -o /tmp/python-installer.pkg "https://www.python.org/ftp/python/3.12.0/python-3.12.0-macos11.pkg"
        sudo installer -pkg /tmp/python-installer.pkg -target /
        PYTHON="python3"
    elif [ "$OS" = "linux" ]; then
        if command -v apt &>/dev/null; then
            sudo apt update -qq && sudo apt install -y -qq python3 python3-venv python3-pip
        elif command -v yum &>/dev/null; then
            sudo yum install -y python3 python3-pip
        elif command -v apk &>/dev/null; then
            sudo apk add python3 py3-pip
        else
            echo -e "  ${RED}✗ ما عرفت مدير الحزم. ركب Python 3 يدوي.${NC}"
            exit 1
        fi
        PYTHON="python3"
    fi
fi

PY_VER=$($PYTHON -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
echo -e "  ${GREEN}✓${NC} Python ${PY_VER}"

# === 3. مجلد التثبيت ===
INSTALL_DIR="$HOME/hayula-agents"
mkdir -p "$INSTALL_DIR"
cd "$INSTALL_DIR"
echo -e "  ${GREEN}✓${NC} المجلد: ${INSTALL_DIR}"

# === 4. تنزيل الملفات ===
echo ""
echo "  📥 تحميل الملفات..."
BASE_URL="https://git.hayula.xyz/y7/hayula-agents/raw/branch/main"
FILES="hayula_agents.py setup_wizard.py setup.html dashboard.html index.html"
for file in $FILES; do
    if curl -sfL --max-time 15 "$BASE_URL/$file" -o "$file" 2>/dev/null; then
        echo -e "  ${GREEN}✓${NC} ${file}"
    else
        echo -e "  ${YELLOW}⚠ فشل تحميل ${file}${NC}"
    fi
done

# === 5. التأكد من توفر venv ===
echo ""
echo "  🔧 تجهيز البيئة الافتراضية..."
if ! $PYTHON -c "import ensurepip" &>/dev/null 2>&1; then
    echo -e "  ${YELLOW}⚠ python3-venv غير مثبت. جارٍ التثبيت...${NC}"
    if command -v apt &>/dev/null; then
        sudo apt install -y -qq ${PYTHON}-venv 2>/dev/null || sudo apt install -y -qq python3-venv python3-pip
    elif command -v yum &>/dev/null; then
        sudo yum install -y python3-venv
    fi
fi
$PYTHON -m venv venv
source venv/bin/activate
pip install --upgrade pip -q
pip install pyyaml requests -q
echo -e "  ${GREEN}✓${NC} الحزم الأساسية (في venv)"

# === 6. اختصار التشغيل + Dashboard ===
cat > "$INSTALL_DIR/run.sh" << 'SCRIPT'
#!/usr/bin/env bash
DIR="$(cd "$(dirname "$(readlink -f "$0" 2>/dev/null || echo "$0")")" && pwd)"
cd "$DIR"
source "$DIR/venv/bin/activate" 2>/dev/null
if [ "$1" = "dashboard" ]; then
    echo ""
    echo "  🐉 Hayula Agent Dashboard"
    echo "  ─────────────────────────"
    echo "  افتح: http://localhost:5050"
    echo ""
    cd "$DIR"
    python3 -m http.server 5050 --bind 0.0.0.0 2>/dev/null
else
    python hayula_agents.py "$@"
fi
SCRIPT
chmod +x "$INSTALL_DIR/run.sh"

# === 7. رابط في PATH + تشغيل تلقائي ===
mkdir -p "$HOME/.local/bin"
ln -sf "$INSTALL_DIR/run.sh" "$HOME/.local/bin/hayula" 2>/dev/null || true

# أضف ~/.local/bin لـ PATH تلقائياً (Linux) — عشان تكتب hayula مباشرة
if [ "$OS" = "linux" ]; then
    BASHRC="$HOME/.bashrc"
    if [ -f "$BASHRC" ]; then
        if ! grep -q '\.local/bin.*PATH' "$BASHRC" 2>/dev/null; then
            echo '' >> "$BASHRC"
            echo '# Hayula Agent' >> "$BASHRC"
            echo 'export PATH="$HOME/.local/bin:$PATH"' >> "$BASHRC"
            echo -e "  ${GREEN}✓${NC} 'hayula' أمر متاح: أضيف إلى ~/.bashrc"
        fi
    fi
fi

# === 8. تم! ===
echo ""
echo "  🎉 تم التثبيت!"
echo ""
echo "  افتح terminal جديد واكتب:"
echo "    hayula \"مهمتك هنا\"     # تشغيل المهمة"
echo "    hayula dashboard        # فتح لوحة التحكم"
echo "    hayula --interactive    # محادثة تفاعلية"
echo ""
