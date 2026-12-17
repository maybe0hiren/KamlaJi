#!/usr/bin/env bash
# ==============================================================================
# Kamla Linux Client — One-Line Clean Install & App Launcher Registration
#
# Usage:
#   ./scripts/install_linux_client.sh dist/kamla-linux.zip
#   ./scripts/install_linux_client.sh dist/kamla-linux.zip --launch
#
# What it does:
#   1. Erases any previous Kamla Linux client installation.
#   2. Extracts kamla-linux.zip cleanly to ~/.local/share/kamla-client.
#   3. Symlinks the binary to ~/.local/bin/kamla.
#   4. Installs ~/.local/share/applications/kamla.desktop so Kamla appears
#      immediately in Rofi, Wofi, Fuzzel, Walker, GNOME, KDE, or any XDG launcher.
# ==============================================================================

set -euo pipefail

if [[ $# -lt 1 ]]; then
  echo "Usage: $0 <path-to-kamla-linux.zip> [--launch]" >&2
  exit 1
fi

ZIP_PATH="$1"
LAUNCH_NOW=0
if [[ "${2:-}" == "--launch" ]]; then
  LAUNCH_NOW=1
fi

if [[ ! -f "$ZIP_PATH" ]]; then
  echo "ERROR: Zip file not found: $ZIP_PATH" >&2
  exit 1
fi

INSTALL_DIR="${KAMLA_CLIENT_DIR:-$HOME/.local/share/kamla-client}"
BIN_DIR="$HOME/.local/bin"
DESKTOP_DIR="$HOME/.local/share/applications"

echo "==> [1/4] Stopping running Kamla Linux client and erasing previous version..."
pkill -x kamla_android 2>/dev/null || true
rm -rf "$INSTALL_DIR"
mkdir -p "$INSTALL_DIR" "$BIN_DIR" "$DESKTOP_DIR"

echo "==> [2/4] Extracting $ZIP_PATH into $INSTALL_DIR..."
unzip -qo "$ZIP_PATH" -d "$INSTALL_DIR"

# Locate the compiled Flutter Linux executable inside the extracted bundle
BINARY_PATH=""
if [[ -x "$INSTALL_DIR/kamla_android" ]]; then
  BINARY_PATH="$INSTALL_DIR/kamla_android"
else
  BINARY_PATH="$(find "$INSTALL_DIR" -maxdepth 2 -type f -executable ! -name '*.so*' ! -name 'install.sh' | head -n 1 || true)"
fi

if [[ -z "$BINARY_PATH" || ! -x "$BINARY_PATH" ]]; then
  echo "ERROR: Could not find executable Kamla binary inside $ZIP_PATH" >&2
  exit 1
fi

echo "==> [3/4] Linking $BIN_DIR/kamla -> $BINARY_PATH"
ln -sf "$BINARY_PATH" "$BIN_DIR/kamla"

echo "==> [4/4] Registering XDG desktop entry for your app launcher..."
cat > "$DESKTOP_DIR/kamla.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Kamla
GenericName=Personal AI Voice Assistant
Comment=Talk to Kamla personal AI assistant
Exec=$BIN_DIR/kamla
Icon=audio-input-microphone
Terminal=false
Categories=Utility;AudioVideo;
StartupNotify=true
EOF

if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$DESKTOP_DIR" 2>/dev/null || true
fi

echo "Done! Search for 'Kamla' in your app launcher or run: $BIN_DIR/kamla"

if [[ "$LAUNCH_NOW" -eq 1 ]]; then
  nohup "$BIN_DIR/kamla" >/dev/null 2>&1 &
  echo "Launched Kamla!"
fi

