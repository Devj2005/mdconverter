#!/usr/bin/env bash
#
# MD Converter installer - macOS and Linux (Fedora and friends).
#
#   bash install.sh
#
set -euo pipefail

APP_NAME="MD Converter"
SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INSTALL_DIR="$HOME/.local/share/mdconverter"
VENV="$INSTALL_DIR/venv"

say()  { printf '\n\033[1;34m==>\033[0m %s\n' "$1"; }
warn() { printf '\033[1;33m ! \033[0m %s\n' "$1"; }
die()  { printf '\033[1;31m ✗ \033[0m %s\n' "$1"; exit 1; }

case "$(uname -s)" in
  Darwin) OS=mac ;;
  Linux)  OS=linux ;;
  *) die "Unsupported OS: $(uname -s)" ;;
esac

# ---------------------------------------------------------------- 1. system
say "Checking system libraries"

if [ "$OS" = mac ]; then
  if ! command -v brew >/dev/null 2>&1; then
    warn "Homebrew not found. PDF export needs it."
    warn "Install from https://brew.sh then re-run this script."
  else
    brew list pango     >/dev/null 2>&1 || brew install pango
    brew list libffi    >/dev/null 2>&1 || brew install libffi
    brew list pandoc    >/dev/null 2>&1 || brew install pandoc || true
  fi
  PYTHON=$(command -v python3) || die "python3 not found. Run: brew install python"
else
  if command -v dnf >/dev/null 2>&1; then
    MISSING=()
    rpm -q pango        >/dev/null 2>&1 || MISSING+=(pango)
    rpm -q cairo        >/dev/null 2>&1 || MISSING+=(cairo)
    rpm -q python3-pip  >/dev/null 2>&1 || MISSING+=(python3-pip)
    rpm -q pandoc       >/dev/null 2>&1 || MISSING+=(pandoc)
    if [ ${#MISSING[@]} -gt 0 ]; then
      say "Installing: ${MISSING[*]}  (needs your password)"
      sudo dnf install -y "${MISSING[@]}" || warn "Some packages failed; continuing."
    fi
  elif command -v apt-get >/dev/null 2>&1; then
    sudo apt-get install -y libpango-1.0-0 libpangoft2-1.0-0 \
         python3-venv python3-pip pandoc || warn "Some packages failed."
  else
    warn "Unknown package manager - install pango, cairo and pandoc yourself."
  fi
  PYTHON=$(command -v python3) || die "python3 not found."
fi

PYVER=$("$PYTHON" -c 'import sys; print("%d%d" % sys.version_info[:2])')
[ "$PYVER" -ge 310 ] || die "Python 3.10+ required (found $($PYTHON -V))."

# ---------------------------------------------------------------- 2. files
say "Installing to $INSTALL_DIR"
mkdir -p "$INSTALL_DIR"
cp "$SRC_DIR/mdconvert.py" "$SRC_DIR/converter.py" "$INSTALL_DIR/"

# ---------------------------------------------------------------- 3. python
say "Creating virtual environment"
"$PYTHON" -m venv "$VENV"
"$VENV/bin/pip" install --upgrade pip --quiet

say "Installing Python packages (this takes a few minutes)"
"$VENV/bin/pip" install --quiet \
  PySide6 \
  "markitdown[pdf,docx,xlsx,pptx]" \
  pymupdf4llm \
  markdown \
  pygments \
  weasyprint || die "Package install failed."

# ---------------------------------------------------------------- 4. launcher
say "Creating launcher"

if [ "$OS" = mac ]; then
  APP_DIR="$HOME/Applications/$APP_NAME.app"
  rm -rf "$APP_DIR"
  mkdir -p "$APP_DIR/Contents/MacOS"

  cat > "$APP_DIR/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
 "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>$APP_NAME</string>
  <key>CFBundleDisplayName</key><string>$APP_NAME</string>
  <key>CFBundleIdentifier</key><string>local.mdconverter</string>
  <key>CFBundleVersion</key><string>1.0</string>
  <key>CFBundleExecutable</key><string>mdconverter</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST

  cat > "$APP_DIR/Contents/MacOS/mdconverter" <<LAUNCH
#!/bin/bash
exec "$VENV/bin/python" "$INSTALL_DIR/mdconvert.py" "\$@"
LAUNCH
  chmod +x "$APP_DIR/Contents/MacOS/mdconverter"

  say "Done"
  echo "  Open it from:  ~/Applications/$APP_NAME.app"
  echo "  (Spotlight: ⌘-Space, type 'MD Converter')"
  echo "  Tip: drag it to your Dock to keep it handy."

else
  mkdir -p "$HOME/.local/bin" "$HOME/.local/share/applications"

  cat > "$HOME/.local/bin/mdconverter" <<LAUNCH
#!/bin/bash
exec "$VENV/bin/python" "$INSTALL_DIR/mdconvert.py" "\$@"
LAUNCH
  chmod +x "$HOME/.local/bin/mdconverter"

  cat > "$HOME/.local/share/applications/mdconverter.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=$APP_NAME
Comment=Drag and drop files to convert to Markdown or PDF
Exec=$HOME/.local/bin/mdconverter %F
Icon=text-markdown
Terminal=false
Categories=Utility;Office;
MimeType=text/markdown;application/pdf;application/vnd.openxmlformats-officedocument.wordprocessingml.document;
DESKTOP

  update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true

  say "Done"
  echo "  Find '$APP_NAME' in your applications menu."
  echo "  Or run:  mdconverter"
  echo "  (If the command isn't found, add ~/.local/bin to your PATH.)"
fi
