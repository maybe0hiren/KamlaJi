#!/usr/bin/env bash
# ==============================================================================
# Kamla Debian Host — One-Line Clean Wipe, Redeploy, Test & Restart Script
#
# Usage on Debian Host after updating from GitHub:
#   git pull && ./scripts/deploy_host.sh
#
# Options:
#   --no-start     Wipe, redeploy, and test without starting the server
#   --wipe-env     Do NOT preserve existing .env secrets (creates fresh from .env.example)
#   --skip-tests   Skip ruff + pytest verification after install
#
# Environment overrides:
#   KAMLA_DEPLOY_DIR  Target runtime directory (default: ~/.local/share/kamla-host)
#   KAMLA_ENV_FILE    Persistent .env file path (default: ~/.config/kamla/host.env)
#   PYTHON_BIN        Python executable (default: python3)
# ==============================================================================

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC_HOST_DIR="${REPO_ROOT}/host"
DEPLOY_DIR="${KAMLA_DEPLOY_DIR:-$HOME/.local/share/kamla-host}"
CONFIG_DIR="${HOME}/.config/kamla"
PERSISTENT_ENV="${KAMLA_ENV_FILE:-$CONFIG_DIR/host.env}"
PYTHON_BIN="${PYTHON_BIN:-python3}"

START_SERVER=1
WIPE_ENV=0
RUN_TESTS=1

for arg in "$@"; do
  case "$arg" in
    --no-start) START_SERVER=0 ;;
    --wipe-env) WIPE_ENV=1 ;;
    --skip-tests) RUN_TESTS=0 ;;
    *)
      echo "Unknown option: $arg" >&2
      exit 1
      ;;
  esac
done

echo "==> [1/6] Stopping any running Kamla Host instance..."
if command -v systemctl >/dev/null 2>&1 && systemctl --user list-unit-files kamla-host.service >/dev/null 2>&1; then
  systemctl --user stop kamla-host.service || true
fi
pkill -f "uvicorn app.main:app" 2>/dev/null || true

echo "==> [2/6] Preserving environment configuration (unless --wipe-env)..."
mkdir -p "$CONFIG_DIR"
TMP_ENV=""
if [[ "$WIPE_ENV" -eq 0 ]]; then
  if [[ -f "$DEPLOY_DIR/.env" ]]; then
    cp "$DEPLOY_DIR/.env" "$PERSISTENT_ENV"
    chmod 600 "$PERSISTENT_ENV"
  elif [[ -f "$SRC_HOST_DIR/.env" && ! -f "$PERSISTENT_ENV" ]]; then
    cp "$SRC_HOST_DIR/.env" "$PERSISTENT_ENV"
    chmod 600 "$PERSISTENT_ENV"
  fi
  if [[ -f "$PERSISTENT_ENV" ]]; then
    TMP_ENV="$PERSISTENT_ENV"
  fi
fi

echo "==> [3/6] Completely erasing previous hosted deployment at: $DEPLOY_DIR"
rm -rf "$DEPLOY_DIR"
mkdir -p "$DEPLOY_DIR"

echo "==> [4/6] Copying fresh Host source and creating clean virtualenv..."
cp -a "$SRC_HOST_DIR/app" "$DEPLOY_DIR/"
cp -a "$SRC_HOST_DIR/tests" "$DEPLOY_DIR/"
cp -a "$SRC_HOST_DIR/pyproject.toml" "$SRC_HOST_DIR/requirements.txt" "$SRC_HOST_DIR/.env.example" "$DEPLOY_DIR/"

if [[ -n "$TMP_ENV" && -f "$TMP_ENV" ]]; then
  cp "$TMP_ENV" "$DEPLOY_DIR/.env"
  chmod 600 "$DEPLOY_DIR/.env"
  echo "    Restored persistent .env from $PERSISTENT_ENV"
else
  cp "$DEPLOY_DIR/.env.example" "$DEPLOY_DIR/.env"
  chmod 600 "$DEPLOY_DIR/.env"
  echo "    Created fresh $DEPLOY_DIR/.env from .env.example — remember to set KAMLA_API_TOKEN!"
fi

"$PYTHON_BIN" -m venv "$DEPLOY_DIR/.venv"
"$DEPLOY_DIR/.venv/bin/pip" install --quiet --upgrade pip
"$DEPLOY_DIR/.venv/bin/pip" install --quiet -e "$DEPLOY_DIR[dev]"

if [[ "$RUN_TESTS" -eq 1 ]]; then
  echo "==> [5/6] Running static checks (ruff) and test suite (pytest)..."
  (
    cd "$DEPLOY_DIR"
    "$DEPLOY_DIR/.venv/bin/ruff" check app tests
    "$DEPLOY_DIR/.venv/bin/pytest" -q tests
  )
else
  echo "==> [5/6] Skipping tests (--skip-tests)."
fi

# Non-fatal Ollama check so you see model status right away
if command -v ollama >/dev/null 2>&1; then
  if ! ollama list 2>/dev/null | grep -q "qwen3.5:2b"; then
    echo "    [WARN] Ollama model 'qwen3.5:2b' not detected. Run: ollama pull qwen3.5:2b"
  fi
else
  echo "    [WARN] 'ollama' CLI not found on PATH."
fi

if [[ "$START_SERVER" -eq 0 ]]; then
  echo "==> [6/6] Deployment complete (--no-start). Deployed at: $DEPLOY_DIR"
  exit 0
fi

echo "==> [6/6] Starting Kamla Host..."
# Load port/host for display
KAMLA_PORT_VAL="$(grep -E '^KAMLA_PORT=' "$DEPLOY_DIR/.env" | tail -n1 | cut -d'=' -f2 || true)"
KAMLA_PORT_VAL="${KAMLA_PORT_VAL:-8765}"
KAMLA_HOST_VAL="$(grep -E '^KAMLA_HOST=' "$DEPLOY_DIR/.env" | tail -n1 | cut -d'=' -f2 || true)"
KAMLA_HOST_VAL="${KAMLA_HOST_VAL:-0.0.0.0}"

# Install/refresh systemd user unit when available, else launch via nohup
if command -v systemctl >/dev/null 2>&1 && systemctl --user status >/dev/null 2>&1; then
  SYSTEMD_USER_DIR="$HOME/.config/systemd/user"
  mkdir -p "$SYSTEMD_USER_DIR"
  cat > "$SYSTEMD_USER_DIR/kamla-host.service" <<EOF
[Unit]
Description=Kamla Debian Host Voice Assistant Backend
After=network-online.target

[Service]
Type=simple
WorkingDirectory=$DEPLOY_DIR
EnvironmentFile=$DEPLOY_DIR/.env
ExecStart=$DEPLOY_DIR/.venv/bin/uvicorn app.main:app --host $KAMLA_HOST_VAL --port $KAMLA_PORT_VAL
Restart=on-failure
RestartSec=3

[Install]
WantedBy=default.target
EOF
  systemctl --user daemon-reload
  systemctl --user enable kamla-host.service >/dev/null 2>&1 || true
  systemctl --user restart kamla-host.service
  echo "    Started via systemd user service: kamla-host.service"
  echo "    Logs: journalctl --user -u kamla-host.service -f"
else
  LOG_FILE="$DEPLOY_DIR/kamla-host.log"
  (
    cd "$DEPLOY_DIR"
    nohup "$DEPLOY_DIR/.venv/bin/uvicorn" app.main:app \
      --host "$KAMLA_HOST_VAL" --port "$KAMLA_PORT_VAL" \
      > "$LOG_FILE" 2>&1 &
  )
  echo "    Started in background (nohup). Logs: $LOG_FILE"
fi

echo "Done! Kamla Host is deployed cleanly at $DEPLOY_DIR (port $KAMLA_PORT_VAL)."

