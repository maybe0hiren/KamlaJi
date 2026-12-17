# Kamla — Personal AI Voice Assistant (Phase 1)

**Kamla** is a fast, natural, voice-first personal AI assistant built around a **Debian Host** (running Python FastAPI, Ollama `qwen3.5:2b`, Google Search, deterministic environment awareness, and modular STT/TTS) and lightweight **Flutter Clients** (Android `.apk` + Linux desktop `.zip`).

---

## Quick One-Line Workflows

### 1. Debian Host — Pull, Wipe Previous Deployment, Re-Setup & Restart
Every time Host code is updated on GitHub, run this single line on your Debian Host:

```bash
git pull && ./scripts/deploy_host.sh
```

What `scripts/deploy_host.sh` does automatically:
- Stops any running Kamla Host service/process.
- Preserves your `.env` secrets in `~/.config/kamla/host.env` (pass `--wipe-env` to reset `.env` too).
- **Completely erases** the previous hosted runtime at `~/.local/share/kamla-host`.
- Copies fresh `host/` code, creates a brand-new `.venv`, installs dependencies, runs `ruff` + `pytest`, and restarts the Host (`systemd --user` service `kamla-host.service`, or background `nohup` fallback).

Verify Host health after redeploy:
```bash
curl -H "Authorization: Bearer <YOUR_KAMLA_API_TOKEN>" http://127.0.0.1:8765/api/v1/health
```

---

### 2. Building Updated Client Packages (`.apk` & `.zip`)

- **Automatic on GitHub**: Every push to `main` runs `.github/workflows/build-clients.yml`, which tests the Host backend and builds fresh downloadable artifacts:
  - `kamla-android.apk` (Android release APK)
  - `kamla-linux.zip` (Linux desktop bundle)
- **Locally** (when Flutter SDK is installed):
  ```bash
  ./scripts/build_clients.sh          # Produces dist/kamla-android.apk and dist/kamla-linux.zip
  ./scripts/build_clients.sh android  # Android .apk only
  ./scripts/build_clients.sh linux    # Linux .zip only
  ```

---

### 3. Linux Client — One-Line Setup & App Launcher Registration
Whenever a new `kamla-linux.zip` is downloaded or built, install/upgrade it and register it in your app launcher (Rofi, Wofi, Fuzzel, Walker, GNOME, KDE, etc.) in one line:

```bash
./scripts/install_linux_client.sh dist/kamla-linux.zip --launch
```

This erases any previous installation in `~/.local/share/kamla-client`, extracts the new `.zip`, symlinks `~/.local/bin/kamla`, installs `~/.local/share/applications/kamla.desktop`, refreshes the desktop database, and launches Kamla. Afterwards, launch **Kamla** directly from your app launcher.

---

### 4. Android Client — Install Updated `.apk`
```bash
adb install -r dist/kamla-android.apk
```
*(Or copy `kamla-android.apk` to your Android phone and install directly.)*

---

## Repository Structure

```text
KamlaJi/
├── host/                       # Debian Host FastAPI backend (Ollama qwen3.5:2b, Search, STT/TTS)
├── android_app/                # Flutter client (Android APK + Linux desktop ZIP)
├── scripts/
│   ├── deploy_host.sh          # One-line Debian Host full wipe, redeploy, test & restart
│   ├── build_clients.sh        # Builds dist/kamla-android.apk and dist/kamla-linux.zip
│   └── install_linux_client.sh # One-line Linux .zip install + .desktop app-launcher setup
├── .github/workflows/
│   └── build-clients.yml       # CI: Host tests + auto-build Android .apk & Linux .zip
└── documentation/
    ├── ARCHITECTURE.md         # Architecture, STT/TTS rationale, REST & WebSocket API docs
    ├── DEBIAN_HOST_SETUP.md    # Complete Debian Host, Ollama qwen3.5:2b & env setup
    └── ANDROID_SETUP.md        # Flutter build, permissions, wake-word ("Kamlaji") & testing
```

---

## Documentation
- [Architecture & API Reference](documentation/ARCHITECTURE.md)
- [Debian Host Setup & Troubleshooting](documentation/DEBIAN_HOST_SETUP.md)
- [Android & Client Setup Guide](documentation/ANDROID_SETUP.md)
