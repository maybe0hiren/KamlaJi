# Kamla Phase 1 — Architecture, Speech Rationale & API Protocol

## 1. System Topology (Phase 1)

- **Android Client (`android_app/`)**: Lightweight Flutter UI + native Kotlin Foreground Microphone Service designed for a 4 GB RAM / 64 GB storage smartphone. Handles wake word (**"Kamlaji"**), push-to-talk, streaming STT/TTS playback, state-reactive voice orb, and minimal transcript display. Never runs the LLM and never stores third-party API secrets.
- **Debian Host (`host/`)**: Python `FastAPI` modular monolith coordinating deterministic Host environment awareness, Ollama (`qwen3.5:2b`), Google Search + `trafilatura` page extraction, short-term sliding-window conversation context, streaming clause-chunked responses, optional Host-side STT/TTS, and stage-by-stage latency diagnostics.

## 2. Speech Technology Choices & Reasoning

### Speech-to-Text (STT)
- **Primary Host Option — Deepgram Nova-2 (`en-IN`)**: Chosen for top-tier Indian English accuracy, strong accent robustness, fast finalization (~150–250 ms), and zero Android CPU/RAM load. Credentials live strictly on the Debian Host (`POST /api/v1/stt`).
- **Zero-Config Streaming Option — Android `speech_to_text` (`en_IN`)**: Streams live partial transcripts directly on Android so the UI updates as you speak with zero extra API keys required during initial testing.
- **Modularity**: Both implement the same `SttService` / `SttProvider` contract so Sarvam AI or local `faster-whisper` can be added later without touching the UI or processor.

### Text-to-Speech (TTS — Consistent Female Indian English Voice)
- **Primary Host Option — Microsoft Azure Neural TTS (`en-IN-NeerjaNeural`)**: Warm, natural, conversational Indian English female voice with low first-audio latency (~150–250 ms), official REST streaming (`audio-24khz-48kbitrate-mono-mp3`), and a 500K characters/month free tier. Synthesised incrementally per clause/sentence chunk by `SpeechChunker` and streamed as ordered `audio_chunk` WebSocket frames.
- **Fallback Option — Android `flutter_tts` (`en-IN` female voice)**: Automatically speaks streamed `text_chunk` frames incrementally if Azure TTS is unconfigured or unreachable, ensuring uninterrupted voice output.

### Wake-Word Detection (**"Kamlaji"**)
- Implemented via a native Kotlin `WakeWordForegroundService` declaring `FOREGROUND_SERVICE_TYPE_MICROPHONE` (required on Android 14+) with a low-priority ongoing notification and no heavy wake locks.
- Supports dropping a custom offline model (`kamlaji_android.ppn` for Porcupine or `kamlaji.onnx` for openWakeWord) into `android_app/assets/wakeword/` without changing the Flutter pipeline.

## 3. REST & WebSocket API Reference

All endpoints require authentication via `Authorization: Bearer <KAMLA_API_TOKEN>` (or `X-API-Token` header; WebSocket also accepts `?token=<KAMLA_API_TOKEN>`).

### REST Endpoints
| Method | Path | Purpose |
| :--- | :--- | :--- |
| `GET` | `/api/v1/health` | Returns Host clock snapshot, Ollama & `qwen3.5:2b` availability/loaded status, search & speech provider config. |
| `POST` | `/api/v1/query` | Non-streaming query endpoint (`request_id`, `session_id`, `text`) returning `understood_as`, `response_text`, `sources`, and `latency`. |
| `POST` | `/api/v1/stt` | Multipart audio upload (`file`) transcribed via Host Deepgram `en-IN` STT. |
| `GET` | `/api/v1/diagnostics/latency` | Returns summary averages and recent per-request stage latency reports. |

### Persistent WebSocket: `/ws/v1/voice`

**Client → Host Frames:**
- `{"type": "query", "request_id": "<uuid>", "session_id": "<id>", "text": "...", "want_audio": true, "stt_ms": 140.0}`
- `{"type": "cancel", "request_id": "<uuid>"}`
- `{"type": "reset_context", "session_id": "<id>"}`
- `{"type": "ping"}`

**Host → Client Frames:**
- `{"type": "connected", "message": "Kamla Host ready."}`
- `{"type": "status", "request_id": "...", "state": "processing"}`
- `{"type": "understood", "request_id": "...", "understood_as": "...", "route": "direct_llm|google_search_llm|deterministic_environment"}`
- `{"type": "sources", "request_id": "...", "sources": [{"title": "...", "url": "...", "domain": "..."}]}`
- `{"type": "text_chunk", "request_id": "...", "seq": 0, "text": "..."}`
- `{"type": "audio_chunk", "request_id": "...", "seq": 0, "mime_type": "audio/mpeg", "voice": "en-IN-NeerjaNeural", "audio_b64": "..."}`
- `{"type": "done", "request_id": "...", "response_text": "...", "latency": {...}}`
- `{"type": "error", "request_id": "...", "code": "...", "message": "..."}`
- `{"type": "duplicate", "request_id": "...", "message": "..."}`
- `{"type": "cancelled", "request_id": "..."}`

