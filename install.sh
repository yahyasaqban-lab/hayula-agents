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

# === 1. تحقق من نظام التشغيل ===
OS="unknown"
case "$(uname -s)" in
    Darwin*)  OS="macos" ;;
    Linux*)   OS="linux" ;;
    MINGW*|MSYS*|CYGWIN*) OS="windows" ;;
esac
echo -e "  ${GREEN}✓${NC} النظام: ${OS}"

# === 2. تحقق من Python — وحمّله إذا ما موجود ===
PYTHON=""
if command -v python3 &>/dev/null; then
    PYTHON="python3"
elif command -v python &>/dev/null; then
    PYTHON="python"
else
    echo -e "  ${YELLOW}⚠ Python غير موجود. جارٍ التثبيت...${NC}"
    if [ "$OS" = "macos" ]; then
        # macOS — استخدم installer الرسمي (لا يحتاج brew)
        echo "  📥 تحميل Python 3.12 من python.org..."
        curl -sfL -o /tmp/python-installer.pkg "https://www.python.org/ftp/python/3.12.0/python-3.12.0-macos11.pkg"
        sudo installer -pkg /tmp/python-installer.pkg -target /
        PYTHON="python3"
    elif [ "$OS" = "linux" ]; then
        # Linux — استخدم apt/yum
        if command -v apt &>/dev/null; then
            sudo apt update -qq && sudo apt install -y -qq python3 python3-pip
        elif command -v yum &>/dev/null; then
            sudo yum install -y python3 python3-pip
        elif command -v apk &>/dev/null; then
            sudo apk add python3 py3-pip
        else
            echo -e "  ${RED}✗ ما عرفت أشغل مدير الحزم. ركب Python 3 يدوي.${NC}"
            exit 1
        fi
        PYTHON="python3"
    fi
fi

PY_VER=$($PYTHON -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
echo -e "  ${GREEN}✓${NC} Python ${PY_VER}"

# === 3. تحقق من pip ===
if ! $PYTHON -m pip --version &>/dev/null; then
    echo -e "  ${YELLOW}⚠ pip غير موجود. جارٍ التثبيت...${NC}"
    curl -sfL https://bootstrap.pypa.io/get-pip.py | $PYTHON
fi
echo -e "  ${GREEN}✓${NC} pip"

# === 4. إنشاء مجلد التثبيت ===
INSTALL_DIR="$HOME/hayula-agents"
mkdir -p "$INSTALL_DIR"
cd "$INSTALL_DIR"
echo -e "  ${GREEN}✓${NC} المجلد: ${INSTALL_DIR}"

# === 5. تحميل الملفات ===
echo ""
echo "  📥 تحميل الملفات..."
BASE_URL="https://git.hayula.xyz/raw/y7/hayula-agents"
FILES="hayula_agents.py setup_wizard.py setup.html"
for file in $FILES; do
    if curl -sfL --max-time 15 "$BASE_URL/branch/main/$file" -o "$file" 2>/dev/null; then
        echo -e "  ${GREEN}✓${NC} ${file}"
    else
        echo -e "  ${YELLOW}⚠ فشل تحميل ${file}${NC}"
    fi
done

# === 6. تثبيت الحزم ===
echo ""
echo "  📦 تثبيت الحزم..."
$PYTHON -m pip install --quiet --upgrade pip 2>/dev/null || true
$PYTHON -m pip install --quiet pyyaml requests 2>/dev/null
echo -e "  ${GREEN}✓${NC} الحزم الأساسية"

# === 7. اختصار التشغيل ===
cat > "$INSTALL_DIR/run.sh" << 'SCRIPT'
#!/usr/bin/env bash
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"
python3 hayula_agents.py "$@"
SCRIPT
chmod +x "$INSTALL_DIR/run.sh"

# === 8. رابط في PATH ===
mkdir -p "$HOME/.local/bin"
ln -sf "$INSTALL_DIR/run.sh" "$HOME/.local/bin/hayula" 2>/dev/null || true

echo ""
echo -e "${GREEN}  ═══════════════════════════════════════${NC}"
echo -e "${GREEN}  ✅ تم التثبيت بنجاح!${NC}"
echo -e "${GREEN}  ═══════════════════════════════════════${NC}"
echo ""
echo "  📍 ${INSTALL_DIR}"
echo ""
echo "  🚀 للبدء السريع:"
echo ""
echo "    1) افتح الإعداد في المتصفح:"
echo "       open ${INSTALL_DIR}/setup.html"
echo "       (أو افتح الملف واختر متصفح)"
echo ""
echo "    2) أو شغل الإعداد من الطرفية:"
echo "       cd ${INSTALL_DIR}"
echo "       python3 setup_wizard.py"
echo ""
echo "    3) بعد الإعداد:"
echo "       hayula \"مهمتك هنا\""
echo "       # أو: python3 hayula_agents.py \"مهمتك\""
echo ""
echo -e "${CYAN}  🐉 استمتع!${NC}"
