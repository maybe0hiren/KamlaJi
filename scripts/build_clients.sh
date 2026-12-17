#!/usr/bin/env bash
# ==============================================================================
# Kamla Client Builder — Produces fresh Android .apk and Linux .zip packages
#
# Usage:
#   ./scripts/build_clients.sh          # Builds both Android .apk and Linux .zip
#   ./scripts/build_clients.sh android  # Builds dist/kamla-android.apk only
#   ./scripts/build_clients.sh linux    # Builds dist/kamla-linux.zip only
#
# Outputs:
#   dist/kamla-android.apk
#   dist/kamla-linux.zip
# ==============================================================================

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
APP_DIR="${REPO_ROOT}/android_app"
DIST_DIR="${REPO_ROOT}/dist"
TARGET="${1:-all}"

if ! command -v flutter >/dev/null 2>&1; then
  echo "ERROR: 'flutter' CLI not found on PATH. Install Flutter SDK or use GitHub Actions release artifacts." >&2
  exit 1
fi

mkdir -p "$DIST_DIR"

cd "$APP_DIR"
flutter pub get

build_android() {
  echo "==> Building Android release APK..."
  flutter build apk --release
  cp -f "$APP_DIR/build/app/outputs/flutter-apk/app-release.apk" "$DIST_DIR/kamla-android.apk"
  echo "    Created: $DIST_DIR/kamla-android.apk"
}

build_linux() {
  echo "==> Building Linux desktop bundle..."
  # Ensure Flutter linux runner scaffold exists (creates linux/ cleanly if missing)
  if [[ ! -d "$APP_DIR/linux" ]]; then
    flutter create --platforms=linux .
  fi
  flutter config --enable-linux-desktop >/dev/null
  flutter build linux --release

  local bundle_dir="$APP_DIR/build/linux/x64/release/bundle"
  if [[ ! -d "$bundle_dir" ]]; then
    echo "ERROR: Expected Linux bundle at $bundle_dir" >&2
    exit 1
  fi

  local stage_dir
  stage_dir="$(mktemp -d)"
  trap 'rm -rf "$stage_dir"' RETURN

  cp -a "$bundle_dir/." "$stage_dir/"
  cp "$REPO_ROOT/scripts/install_linux_client.sh" "$stage_dir/install.sh"
  chmod +x "$stage_dir/install.sh"

  rm -f "$DIST_DIR/kamla-linux.zip"
  (
    cd "$stage_dir"
    zip -qr "$DIST_DIR/kamla-linux.zip" .
  )
  echo "    Created: $DIST_DIR/kamla-linux.zip"
}

case "$TARGET" in
  android) build_android ;;
  linux) build_linux ;;
  all)
    build_android
    build_linux
    ;;
  *)
    echo "Usage: $0 [all|android|linux]" >&2
    exit 1
    ;;
esac

echo "Client build complete. Artifacts in: $DIST_DIR"

