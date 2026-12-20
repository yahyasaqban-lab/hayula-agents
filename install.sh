#!/usr/bin/env bash
# 🐉 Hayula Agents — installer for macOS, Linux, WSL and Android (Termux)
# مثبّت Hayula Agents — يدعم macOS و Linux و WSL و أندرويد (Termux)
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

HAYULA_REF="${HAYULA_REF:-v3.2.0}"
HAYULA_REPO_URL="${HAYULA_REPO_URL:-https://github.com/yahyasaqban-lab/hayula-agents}"
INSTALL_DIR="${HAYULA_HOME:-$HOME/hayula-agents}"
EXTRAS="${HAYULA_EXTRAS:-}"

echo -e "${CYAN}"
echo "  ╔═══════════════════════════════════════╗"
echo "  ║    🐉 Hayula Agents — Installation    ║"
echo "  ╚═══════════════════════════════════════╝"
echo -e "${NC}"

# --- 1. OS / النظام ---
is_termux() { [ -n "${TERMUX_VERSION:-}" ] || [ -d /data/data/com.termux/files/usr ]; }
case "$(uname -s)" in
  Darwin*) OS="macos" ;;
  Linux*)  if is_termux; then OS="termux"; else OS="linux"; fi ;;
  *)       die "Unsupported system. On Windows use install.bat. | نظام غير مدعوم. على ويندوز استخدم install.bat" ;;
esac
ok "OS / النظام: $OS"

# Termux: some Python packages (jiter, pydantic-core) have no Android build on PyPI
# and are compiled from source, which needs Termux's own Rust and C toolchain.
if [ "$OS" = "termux" ]; then
  MISSING=""
  for tool in python rustc clang ld curl; do
    command -v "$tool" >/dev/null 2>&1 || MISSING="$MISSING $tool"
  done
  if [ -n "$MISSING" ]; then
    warn "Installing Termux packages (missing:$MISSING) | تثبيت حزم Termux"
    if ! { pkg update -y && pkg install -y python rust clang binutils curl; }; then
      die "pkg install failed. Run: pkg install python rust clang binutils curl | فشل تثبيت الحزم"
    fi
  fi
  ok "Termux packages: python rust clang binutils"
  # maturin (which builds those packages) needs the Android API level; 24 is Termux's minimum
  if [ -z "${ANDROID_API_LEVEL:-}" ]; then
    ANDROID_API_LEVEL="$(getprop ro.build.version.sdk 2>/dev/null || true)"
    case "$ANDROID_API_LEVEL" in ''|*[!0-9]*) ANDROID_API_LEVEL=24 ;; esac
  fi
  export ANDROID_API_LEVEL
  if [[ ",$EXTRAS," == *",browser,"* ]]; then
    warn "The browser extra (Playwright) doesn't run on Android; skipping it | إضافة المتصفح لا تعمل على أندرويد"
    EXTRAS="$(echo ",$EXTRAS," | sed 's/,browser,/,/g; s/^,//; s/,$//')"
  fi
fi

# --- 2. Python 3.10+ ---
PYTHON=""
for cmd in python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$cmd" >/dev/null 2>&1 && "$cmd" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
    PYTHON="$cmd"; break
  fi
done
if [ -z "$PYTHON" ]; then
  if [ "$OS" = "linux" ] && command -v apt-get >/dev/null 2>&1; then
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

# python3-venv is a separate package on Debian/Ubuntu
if ! "$PYTHON" -c "import ensurepip, venv" >/dev/null 2>&1; then
  if [ "$OS" = "linux" ] && command -v apt-get >/dev/null 2>&1; then
    PYVER="$("$PYTHON" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
    warn "Installing python${PYVER}-venv (needs sudo)"
    sudo apt-get install -y -qq "python${PYVER}-venv" || sudo apt-get install -y -qq python3-venv
  else
    die "Python's venv module is missing. Install it with your package manager."
  fi
fi

# --- 3. Source: this clone, or a verified release archive / المصدر ---
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || echo "")"
TMP=""
cleanup() { if [ -n "$TMP" ]; then rm -rf "$TMP"; fi; }
trap cleanup EXIT

if [ -n "$SCRIPT_DIR" ] && [ -f "$SCRIPT_DIR/pyproject.toml" ] && grep -q 'name = "hayula-agents"' "$SCRIPT_DIR/pyproject.toml"; then
  SRC="$SCRIPT_DIR"
  ok "Installing from this folder / التثبيت من هذا المجلد: $SRC"
else
  command -v curl >/dev/null 2>&1 || die "curl is required"
  TMP="$(mktemp -d)"
  URL="$HAYULA_REPO_URL/archive/$HAYULA_REF.tar.gz"
  echo "  📥 $URL"
  curl -fsSL --max-time 120 "$URL" -o "$TMP/src.tar.gz" || die "Download failed | فشل التحميل"
  if command -v sha256sum >/dev/null 2>&1; then
    GOT="$(sha256sum "$TMP/src.tar.gz" | awk '{print $1}')"
  else
    GOT="$(shasum -a 256 "$TMP/src.tar.gz" | awk '{print $1}')"
  fi
  if [ -n "${HAYULA_SHA256:-}" ]; then
    [ "$GOT" = "$HAYULA_SHA256" ] || die "Checksum mismatch | الـ checksum غير مطابق\n    expected $HAYULA_SHA256\n    got      $GOT"
    ok "Checksum verified / تم التحقق من الـ checksum"
  else
    warn "No HAYULA_SHA256 given; archive not verified (sha256: $GOT)"
    warn "لم يتم التحقق من الملف. يُنصح بتمرير HAYULA_SHA256 من صفحة الإصدار."
  fi
  tar -xzf "$TMP/src.tar.gz" -C "$TMP"
  SRC="$(find "$TMP" -mindepth 1 -maxdepth 1 -type d | head -n 1)"
  [ -f "$SRC/pyproject.toml" ] || die "Unexpected archive layout"
fi

# --- 4. Virtual environment + package / البيئة والحزمة ---
mkdir -p "$INSTALL_DIR"
"$PYTHON" -m venv "$INSTALL_DIR/venv"
"$INSTALL_DIR/venv/bin/python" -m pip install --upgrade pip -q
SPEC="$SRC"
if [ -n "$EXTRAS" ]; then SPEC="${SRC}[${EXTRAS}]"; fi
if [ "$OS" = "termux" ]; then
  # Android needs Rust extensions linked to libpython explicitly, or they fail to load
  PYVER="$("$PYTHON" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
  export RUSTFLAGS="${RUSTFLAGS:+$RUSTFLAGS }-C link-arg=-lpython$PYVER"
  warn "Building Rust parts of the dependencies. This takes about 5-15 minutes on a phone; don't close Termux."
  warn "يتم بناء بعض المكتبات على الجهاز، وقد يستغرق ذلك 5-15 دقيقة. لا تغلق Termux."
  "$INSTALL_DIR/venv/bin/python" -m pip install --progress-bar on --upgrade "$SPEC"
else
  "$INSTALL_DIR/venv/bin/python" -m pip install -q --upgrade "$SPEC"
fi
ok "Package installed / تم تثبيت الحزمة"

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
case ":$PATH:" in
  *":$HOME/.local/bin:"*) ;;
  *)
    for rc in "$HOME/.zshrc" "$HOME/.bashrc"; do
      if [ -f "$rc" ] || { [ "$rc" = "$HOME/.zshrc" ] && [ "$OS" = "macos" ]; } \
         || { [ "$rc" = "$HOME/.bashrc" ] && [ "$OS" = "termux" ]; }; then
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
echo "  🎉 Installed! / تم التثبيت!"
echo ""
if [ "$OS" = "termux" ]; then
  echo "  Run 'source ~/.bashrc' (or restart Termux), then / نفّذ source ~/.bashrc أو أعد فتح Termux ثم:"
else
  echo "  Open a new terminal, then / افتح طرفية جديدة ثم:"
fi
echo "    hayula setup                 # first-time setup / الإعداد الأول"
echo "    hayula \"your task\"           # run a task / تشغيل مهمة"
echo "    hayula dashboard             # web dashboard / لوحة التحكم"
echo ""
