# Kamla Debian Host — Setup & Operations Guide (Phase 1)

## 1. System Prerequisites (Debian)
```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip curl
```

## 2. Ollama & `qwen3.5:2b` Setup
Install Ollama (if not already installed):
```bash
curl -fsSL https://ollama.com/install.sh | sh
```
Start Ollama and pull the exact Phase 1 model (`qwen3.5:2b`):
```bash
ollama serve &
ollama pull qwen3.5:2b
ollama list
```
Confirm `qwen3.5:2b` appears in `ollama list`. Keep Ollama bound to `127.0.0.1:11434` (do not expose Ollama's management port publicly).

## 3. Python Backend Installation
```bash
cd host
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -e ".[dev]"
```

## 4. Environment Configuration
Copy `.env.example` to `.env` and set your secrets:
```bash
cp .env.example .env
chmod 600 .env
```

Required and optional variables:
- **`KAMLA_API_TOKEN`** *(Required)*: Strong random bearer token (`python3 -c "import secrets; print(secrets.token_urlsafe(32))"`). Enter this same token in the Android app Settings screen.
- **`KAMLA_TIMEZONE`**: Local timezone for deterministic clock/date answers (default `Asia/Kolkata`).
- **`KAMLA_OLLAMA_MODEL`**: Keep as `qwen3.5:2b` (with `KAMLA_OLLAMA_KEEP_ALIVE=-1` to keep the model warm in memory and `KAMLA_OLLAMA_THINK=false` for low-latency voice responses).
- **Google Search** *(Choose one)*:
  - `KAMLA_SEARCH_PROVIDER=serper` + `KAMLA_SERPER_API_KEY=<key>` (Serper.dev Google SERP JSON API).
  - OR `KAMLA_SEARCH_PROVIDER=google_cse` + `KAMLA_GOOGLE_CSE_API_KEY=<key>` + `KAMLA_GOOGLE_CSE_CX=<engine_id>` (Official Google Programmable Search JSON API).
- **Host STT (Optional)**: `KAMLA_STT_PROVIDER=deepgram` + `KAMLA_DEEPGRAM_API_KEY=<key>` (Deepgram Nova-2 `en-IN`).
- **Host Female TTS (Optional, recommended)**: `KAMLA_TTS_PROVIDER=azure` + `KAMLA_AZURE_SPEECH_KEY=<key>` + `KAMLA_AZURE_SPEECH_REGION=centralindia` + `KAMLA_AZURE_TTS_VOICE=en-IN-NeerjaNeural`.

## 5. Starting & Stopping the Backend
```bash
cd host
source .venv/bin/activate
uvicorn app.main:app --host 0.0.0.0 --port 8765
```
Press `Ctrl+C` to stop cleanly (or wrap in a `systemd` service for 24/7 operation).

## 6. Health Check & Diagnostics
```bash
curl -H "Authorization: Bearer <YOUR_TOKEN>" http://127.0.0.1:8765/api/v1/health
curl -H "Authorization: Bearer <YOUR_TOKEN>" http://127.0.0.1:8765/api/v1/diagnostics/latency
```

## 7. Running Tests & Linting
```bash
cd host
source .venv/bin/activate
ruff check app tests
pytest -v tests
```

## 8. Troubleshooting
- **`401 Unauthorized`**: Ensure `KAMLA_API_TOKEN` in `.env` matches the token in Android Settings.
- **`status: "degraded"` / Ollama unreachable**: Check `systemctl status ollama` or run `ollama serve`, and confirm `ollama list` contains `qwen3.5:2b`.
- **Search unavailable message**: Verify `KAMLA_SEARCH_PROVIDER` and API key in `.env`; Kamla intentionally reports search failures rather than fabricating answers.

