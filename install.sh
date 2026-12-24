#!/usr/bin/env bash
# 🐉 Hayula Agents — installer for macOS, Linux and WSL
# مثبّت Hayula Agents — يدعم macOS و Linux و WSL
#
# From a clone:      bash install.sh
# Without a clone:   download this file, then:  HAYULA_SHA256=<checksum> bash install.sh
#
# Options (environment variables):
#   HAYULA_REF       release tag to install (default: v3.2.0)
#   HAYULA_SHA256    expected SHA-256 of the release archive (strongly recommended)
#   HAYULA_EXTRAS    optional extras, e.g. "mcp,browser,keyring"
#   HAYULA_HOME      install folder (default: ~/hayula-agents)
#   HAYULA_REPO_URL  repository (default: https://github.com/yahyasaqban-lab/hayula-agents)

set -euo pipefail

RED='\033[0;31m'; GREEN='\033[0;32m'; CYAN='\033[0;36m'; YELLOW='\033[1;33m'; NC='\033[0m'
ok()   { echo -e "  ${GREEN}✓${NC} $*"; }
warn() { echo -e "  ${YELLOW}⚠${NC} $*"; }
die()  { echo -e "  ${RED}✗${NC} $*" >&2; exit 1; }

HAYULA_REF="${HAYULA_REF:-main}"
HAYULA_REPO_URL="${HAYULA_REPO_URL:-https://github.com/yahyasaqban-lab/hayula-agents}"
INSTALL_DIR="${HAYULA_HOME:-$HOME/hayula-agents}"
EXTRAS="${HAYULA_EXTRAS:-}"

echo -e "${CYAN}"
echo "  ╔═══════════════════════════════════════╗"
echo "  ║    🐉 Hayula Agents — Installation    ║"
echo "  ╚═══════════════════════════════════════╝"
echo -e "${NC}"

# --- 1. OS / النظام ---
IS_TERMUX=0
if [ -n "${TERMUX_VERSION:-}" ] || [[ "${PREFIX:-}" == *"com.termux"* ]]; then
  IS_TERMUX=1
  OS="termux"
else
  case "$(uname -s)" in
    Darwin*) OS="macos" ;;
    Linux*)  OS="linux" ;;
    *)       die "Unsupported system. On Windows use install.bat. | نظام غير مدعوم. على ويندوز استخدم install.bat" ;;
  esac
fi
if [ "$IS_TERMUX" -eq 1 ]; then ok "OS: $OS"; else ok "OS / النظام: $OS"; fi

# --- 2. Python 3.10+ ---
PYTHON=""
for cmd in python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$cmd" >/dev/null 2>&1 && "$cmd" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
    PYTHON="$cmd"; break
  fi
done
if [ -z "$PYTHON" ]; then
  if [ "$IS_TERMUX" -eq 1 ] && command -v pkg >/dev/null 2>&1; then
    warn "Termux detected; installing python and curl via pkg"
    pkg install -y python curl
    PYTHON="python3"
  elif [ "$OS" = "linux" ] && command -v apt-get >/dev/null 2>&1; then
    warn "Python 3.10+ not found; installing with apt (needs sudo) | تثبيت Python عبر apt"
    sudo apt-get update -qq && sudo apt-get install -y -qq python3 python3-venv python3-pip
    PYTHON="python3"
  elif [ "$OS" = "linux" ] && command -v dnf >/dev/null 2>&1; then
    sudo dnf install -y python3 python3-pip
    PYTHON="python3"
  else
    die "Python 3.10+ is required. macOS: 'brew install python' or https://www.python.org/downloads/ | يلزم Python 3.10 أو أحدث"
  fi
fi
ok "Python $("$PYTHON" -c 'import platform; print(platform.python_version())')"

# python3-venv is a separate package on Debian/Ubuntu — avoid sudo popups by bootstrapping pip if ensurepip is missing
USE_WITHOUT_PIP=0
if ! "$PYTHON" -c "import ensurepip, venv" >/dev/null 2>&1; then
  if [ "$IS_TERMUX" -eq 1 ]; then
    warn "ensurepip/python3-venv not installed; will bootstrap pip without sudo"
  else
    warn "ensurepip/python3-venv not installed; will bootstrap pip without sudo | سيتم تثبيت pip بدون صلاحيات root"
  fi
  USE_WITHOUT_PIP=1
fi

# --- 3. Source: this clone, or a verified release archive / المصدر ---
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || echo "")"
TMP=""
cleanup() { if [ -n "$TMP" ]; then rm -rf "$TMP"; fi; }
trap cleanup EXIT

if [ -n "$SCRIPT_DIR" ] && [ -f "$SCRIPT_DIR/pyproject.toml" ] && grep -q 'name = "hayula-agents"' "$SCRIPT_DIR/pyproject.toml"; then
  SRC="$SCRIPT_DIR"
  if [ "$IS_TERMUX" -eq 1 ]; then ok "Installing from this folder: $SRC"; else ok "Installing from this folder / التثبيت من هذا المجلد: $SRC"; fi
else
  command -v curl >/dev/null 2>&1 || die "curl is required"
  TMP="$(mktemp -d)"
  URL="$HAYULA_REPO_URL/archive/$HAYULA_REF.tar.gz"
  echo "  📥 $URL"
  curl -fsSL --max-time 120 "$URL" -o "$TMP/src.tar.gz" || die "Download failed"
  if command -v sha256sum >/dev/null 2>&1; then
    GOT="$(sha256sum "$TMP/src.tar.gz" | awk '{print $1}')"
  else
    GOT="$(shasum -a 256 "$TMP/src.tar.gz" | awk '{print $1}')"
  fi
  if [ -n "${HAYULA_SHA256:-}" ]; then
    [ "$GOT" = "$HAYULA_SHA256" ] || die "Checksum mismatch (expected $HAYULA_SHA256, got $GOT)"
    if [ "$IS_TERMUX" -eq 1 ]; then ok "Checksum verified"; else ok "Checksum verified / تم التحقق من الـ checksum"; fi
  else
    warn "No HAYULA_SHA256 given; archive not verified (sha256: $GOT)"
    if [ "$IS_TERMUX" -ne 1 ]; then
      warn "لم يتم التحقق من الملف. يُنصح بتمرير HAYULA_SHA256 من صفحة الإصدار."
    fi
  fi
  tar -xzf "$TMP/src.tar.gz" -C "$TMP"
  SRC="$(find "$TMP" -mindepth 1 -maxdepth 1 -type d | head -n 1)"
  [ -f "$SRC/pyproject.toml" ] || die "Unexpected archive layout"
fi

# --- 4. Virtual environment + package / البيئة والحزمة ---
mkdir -p "$INSTALL_DIR"
if [ "$USE_WITHOUT_PIP" -eq 1 ]; then
  rm -rf "$INSTALL_DIR/venv"
  "$PYTHON" -m venv --without-pip "$INSTALL_DIR/venv"
  TMP_PIP="$(mktemp /tmp/get-pip.XXXXXX.py)"
  curl -fsSL "https://bootstrap.pypa.io/get-pip.py" -o "$TMP_PIP"
  "$INSTALL_DIR/venv/bin/python" "$TMP_PIP" --quiet
  rm -f "$TMP_PIP"
else
  "$PYTHON" -m venv "$INSTALL_DIR/venv"
fi
"$INSTALL_DIR/venv/bin/python" -m pip install --upgrade pip -q
SPEC="$SRC"
if [ -n "$EXTRAS" ]; then SPEC="${SRC}[${EXTRAS}]"; fi
"$INSTALL_DIR/venv/bin/python" -m pip install -q --upgrade "$SPEC"
if [ "$IS_TERMUX" -eq 1 ]; then ok "Package installed"; else ok "Package installed / تم تثبيت الحزمة"; fi

if [[ ",$EXTRAS," == *",browser,"* ]]; then
  "$INSTALL_DIR/venv/bin/python" -m playwright install chromium || warn "playwright browser install failed"
fi

# Files from versions before 3.0 are no longer used
for old in run.sh hayula_agents.py setup_wizard.py dashboard_server.py dashboard.html index.html setup.html; do
  if [ -f "$INSTALL_DIR/$old" ]; then rm -f "$INSTALL_DIR/$old"; fi
done

# --- 5. `hayula` command on PATH ---
mkdir -p "$HOME/.local/bin"
ln -sf "$INSTALL_DIR/venv/bin/hayula" "$HOME/.local/bin/hayula"
if [ "$IS_TERMUX" -eq 1 ] && [ -n "${PREFIX:-}" ]; then
  mkdir -p "$PREFIX/bin"
  ln -sf "$INSTALL_DIR/venv/bin/hayula" "$PREFIX/bin/hayula"
fi
case ":$PATH:" in
  *":$HOME/.local/bin:"*) ;;
  *)
    for rc in "$HOME/.zshrc" "$HOME/.bashrc"; do
      if [ -f "$rc" ] || { [ "$rc" = "$HOME/.zshrc" ] && [ "$OS" = "macos" ]; }; then
        if ! grep -qs 'hayula-agents PATH' "$rc"; then
          # $HOME must stay literal in the rc file
          # shellcheck disable=SC2016
          printf '\n# hayula-agents PATH\nexport PATH="$HOME/.local/bin:$PATH"\n' >> "$rc"
          ok "Added ~/.local/bin to PATH in $rc"
        fi
      fi
    done
    ;;
esac

# --- 6. Done / تم ---
echo ""
if [ "$IS_TERMUX" -eq 1 ]; then
  echo "  🎉 Installed!"
else
  echo "  🎉 Installed! / تم التثبيت!"
fi
echo ""
echo "  Open a new terminal, then / افتح طرفية جديدة ثم:"
echo "    hayula setup                 # first-time setup / الإعداد الأول"
echo "    hayula \"your task\"           # run a task / تشغيل مهمة"
echo "    hayula dashboard             # web dashboard / لوحة التحكم"
echo ""
