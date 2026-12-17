"""Unit and integration tests for Kamla Phase 1 Debian Host backend."""

from __future__ import annotations

from collections.abc import AsyncIterator

from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import Settings
from app.context import ConversationContextManager
from app.environment import EnvironmentProvider
from app.llm.base import LLMError, LLMHealth, LLMProvider, RouteDecision
from app.main import create_app
from app.search.base import SearchOutcome, SearchProvider, SearchResult
from app.speech.stt import NullSttProvider
from app.speech.tts import TtsAudioChunk, TtsProvider
from app.streaming import SpeechChunker


class FakeLLM(LLMProvider):
    """Deterministic test double for LLMProvider."""

    def __init__(
        self,
        *,
        needs_search: bool = False,
        search_query: str = "",
        tokens: list[str] | None = None,
        raise_on_stream: bool = False,
    ) -> None:
        self._needs_search = needs_search
        self._search_query = search_query
        self._tokens = tokens or ["Hello! ", "I am Kamla, ", "ready to help you today."]
        self._raise_on_stream = raise_on_stream
        self.last_system_prompt: str = ""
        self.last_messages: list[dict[str, str]] = []
        self.warmed = False

    @property
    def model_name(self) -> str:
        return "qwen3.5:2b"

    async def check_health(self) -> LLMHealth:
        return LLMHealth(
            online=not self._raise_on_stream,
            model_name="qwen3.5:2b",
            model_available=not self._raise_on_stream,
            model_loaded=self.warmed,
        )

    async def warmup(self) -> bool:
        self.warmed = True
        return True

    async def decide_route(
        self,
        *,
        user_text: str,
        environment_block: str,
        history: list[dict[str, str]],
    ) -> RouteDecision:
        return RouteDecision(
            needs_search=self._needs_search,
            search_query=self._search_query or user_text,
            understood_as=f"Intent: {user_text[:40]}",
        )

    async def stream_response(
        self,
        *,
        system_prompt: str,
        messages: list[dict[str, str]],
    ) -> AsyncIterator[str]:
        self.last_system_prompt = system_prompt
        self.last_messages = messages
        if self._raise_on_stream:
            raise LLMError("Could not connect to Ollama on the Debian Host.")
        for tok in self._tokens:
            yield tok

    async def close(self) -> None:
        return None


class FakeSearch(SearchProvider):
    """Deterministic test double for SearchProvider."""

    def __init__(self, *, ok: bool = True) -> None:
        self._ok = ok
        self.queries: list[str] = []

    @property
    def is_configured(self) -> bool:
        return True

    async def search(self, query: str) -> SearchOutcome:
        self.queries.append(query)
        if not self._ok:
            return SearchOutcome(
                ok=False,
                query=query,
                error_message="Google Search timed out.",
                duration_ms=42.0,
            )
        return SearchOutcome(
            ok=True,
            query=query,
            results=[
                SearchResult(
                    title="Pune Weather Forecast",
                    url="https://example.com/pune-weather",
                    snippet="Pune is 24 degrees Celsius with clear skies.",
                    domain="example.com",
                )
            ],
            duration_ms=115.0,
        )

    async def close(self) -> None:
        return None


class FakeTts(TtsProvider):
    """Deterministic test double for female streaming TTS."""

    def __init__(self) -> None:
        self.synthesized_texts: list[str] = []

    @property
    def name(self) -> str:
        return "azure"

    @property
    def voice(self) -> str:
        return "en-IN-NeerjaNeural"

    @property
    def is_configured(self) -> bool:
        return True

    async def synthesize(self, text: str) -> TtsAudioChunk:
        self.synthesized_texts.append(text)
        return TtsAudioChunk(
            audio_bytes=b"FAKE_MP3_BYTES",
            mime_type="audio/mpeg",
            duration_ms=12.5,
            voice=self.voice,
        )

    async def close(self) -> None:
        return None


def _test_settings() -> Settings:
    return Settings(
        api_token=SecretStr("test-secret-token"),
        timezone="Asia/Kolkata",
        ollama_model="qwen3.5:2b",
    )


def test_speech_chunker_low_ttfa_and_clean_speech():
    chunker = SpeechChunker(first_chunk_min_chars=20, max_chunk_chars=120)
    out: list[str] = []
    stream = [
        "Hello! ",
        "Today is **Friday**, ",
        "and the weather in Pune is clear. ",
        "Check https://example.com for details.",
    ]
    for token in stream:
        out.extend(chunker.push(token))
    tail = chunker.flush()
    if tail:
        out.append(tail)

    assert len(out) >= 2
    assert out[0] == "Hello!"
    joined = " ".join(out)
    assert "**" not in joined
    assert "https://" not in joined


def test_environment_deterministic_clock_and_weekday():
    env = EnvironmentProvider("Asia/Kolkata")
    res = env.try_deterministic_answer("What day is today?")
    assert res is not None
    understood, answer = res
    assert "weekday" in understood.lower()
    assert "Today is" in answer

    res_tomorrow = env.try_deterministic_answer("Hey Kamlaji what day is tomorrow?")
    assert res_tomorrow is not None
    assert "Tomorrow is" in res_tomorrow[1]

    # Non-deterministic questions must NOT be intercepted
    assert env.try_deterministic_answer("Explain how neural networks work") is None


def test_context_manager_sliding_window_and_reset():
    ctx = ConversationContextManager(max_turns=2, max_sessions=2)
    ctx.append_turn("s1", "Tell me about RL", "RL is learning by rewards.")
    ctx.append_turn("s1", "What about PPO?", "PPO clips policy updates.")
    ctx.append_turn("s1", "And GRPO?", "GRPO uses group baselines.")
    msgs = ctx.get_messages("s1")
    # Only last 2 turns = 4 messages retained
    assert len(msgs) == 4
    assert msgs[0]["content"] == "What about PPO?"
    ctx.reset("s1")
    assert ctx.get_messages("s1") == []


def test_auth_required_on_rest_and_websocket():
    app = create_app(
        settings=_test_settings(),
        llm_provider=FakeLLM(),
        search_provider=FakeSearch(),
        stt_provider=NullSttProvider(),
        tts_provider=FakeTts(),
    )
    with TestClient(app) as client:
        # Missing auth rejected
        assert client.get("/api/v1/health").status_code == 401
        assert client.get("/api/v1/health", headers={"Authorization": "Bearer wrong"}).status_code == 401

        # Valid auth succeeds
        ok = client.get("/api/v1/health", headers={"Authorization": "Bearer test-secret-token"})
        assert ok.status_code == 200
        body = ok.json()
        assert body["status"] == "ok"
        assert body["environment"]["model_name"] == "qwen3.5:2b"
        assert body["tts_voice"] == "en-IN-NeerjaNeural"


def test_deterministic_query_and_deduplication():
    app = create_app(
        settings=_test_settings(),
        llm_provider=FakeLLM(),
        search_provider=FakeSearch(),
        stt_provider=NullSttProvider(),
        tts_provider=FakeTts(),
    )
    headers = {"Authorization": "Bearer test-secret-token"}
    with TestClient(app) as client:
        r1 = client.post(
            "/api/v1/query",
            headers=headers,
            json={"request_id": "req-1", "session_id": "s1", "text": "What time is it?"},
        )
        assert r1.status_code == 200
        data = r1.json()
        assert data["latency"]["route"] == "deterministic_environment"
        assert data["latency"]["used_search"] is False
        assert "It is " in data["response_text"]

        # Duplicate request_id safely ignored without re-running
        r2 = client.post(
            "/api/v1/query",
            headers=headers,
            json={"request_id": "req-1", "session_id": "s1", "text": "What time is it?"},
        )
        assert r2.status_code == 200
        assert r2.json()["latency"]["route"] == "duplicate"


def test_google_search_grounding_and_failure_honesty():
    # Case 1: Successful search
    llm = FakeLLM(
        needs_search=True,
        search_query="Pune weather today",
        tokens=["According to example.com, ", "Pune is 24 degrees Celsius with clear skies."],
    )
    search = FakeSearch(ok=True)
    app = create_app(
        settings=_test_settings(),
        llm_provider=llm,
        search_provider=search,
        stt_provider=NullSttProvider(),
        tts_provider=FakeTts(),
    )
    headers = {"Authorization": "Bearer test-secret-token"}
    with TestClient(app) as client:
        resp = client.post(
            "/api/v1/query",
            headers=headers,
            json={"request_id": "req-search-1", "text": "What is the weather in Pune?"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["latency"]["used_search"] is True
        assert len(body["sources"]) == 1
        assert search.queries == ["Pune weather today"]
        assert "GOOGLE SEARCH RESULTS FOR" in llm.last_system_prompt

    # Case 2: Failed search injects explicit honesty instruction
    llm_fail = FakeLLM(
        needs_search=True,
        search_query="latest AI news",
        tokens=["I couldn't reach Google Search right now."],
    )
    search_fail = FakeSearch(ok=False)
    app_fail = create_app(
        settings=_test_settings(),
        llm_provider=llm_fail,
        search_provider=search_fail,
        stt_provider=NullSttProvider(),
        tts_provider=FakeTts(),
    )
    with TestClient(app_fail) as client:
        resp = client.post(
            "/api/v1/query",
            headers=headers,
            json={"request_id": "req-search-2", "text": "Search for latest AI news"},
        )
        assert resp.status_code == 200
        assert "GOOGLE SEARCH FAILED" in llm_fail.last_system_prompt
        assert resp.json()["sources"] == []


def test_websocket_streaming_text_audio_and_context_continuity():
    llm = FakeLLM(
        needs_search=False,
        tokens=[
            "Reinforcement learning trains agents through rewards. ",
            "It balances exploration and exploitation.",
        ],
    )
    tts = FakeTts()
    app = create_app(
        settings=_test_settings(),
        llm_provider=llm,
        search_provider=FakeSearch(),
        stt_provider=NullSttProvider(),
        tts_provider=tts,
    )
    with TestClient(app) as client:
        with client.websocket_connect("/ws/v1/voice?token=test-secret-token") as ws:
            welcome = ws.receive_json()
            assert welcome["type"] == "connected"

            ws.send_json(
                {
                    "type": "query",
                    "request_id": "ws-1",
                    "session_id": "conv-1",
                    "text": "Tell me about reinforcement learning.",
                    "want_audio": True,
                }
            )

            events = []
            while True:
                evt = ws.receive_json()
                events.append(evt)
                if evt["type"] in {"done", "error"}:
                    break

            types = [e["type"] for e in events]
            assert "status" in types
            assert "text_chunk" in types
            assert "audio_chunk" in types
            assert types[-1] == "done"

            audio_chunks = [e for e in events if e["type"] == "audio_chunk"]
            assert [c["seq"] for c in audio_chunks] == list(range(len(audio_chunks)))
            assert all(c["voice"] == "en-IN-NeerjaNeural" for c in audio_chunks)

            # Follow-up turn retains conversational context
            ws.send_json(
                {
                    "type": "query",
                    "request_id": "ws-2",
                    "session_id": "conv-1",
                    "text": "What about PPO?",
                    "want_audio": False,
                }
            )
            while True:
                evt = ws.receive_json()
                if evt["type"] in {"done", "error"}:
                    break
            assert any("reinforcement learning" in m["content"].lower() for m in llm.last_messages)


def test_ollama_failure_handled_gracefully():
    llm_down = FakeLLM(raise_on_stream=True)
    app = create_app(
        settings=_test_settings(),
        llm_provider=llm_down,
        search_provider=FakeSearch(),
        stt_provider=NullSttProvider(),
        tts_provider=FakeTts(),
    )
    headers = {"Authorization": "Bearer test-secret-token"}
    with TestClient(app) as client:
        resp = client.post(
            "/api/v1/query",
            headers=headers,
            json={"request_id": "req-err-1", "text": "Explain quantum computing"},
        )
        assert resp.status_code == 502
        assert "Ollama" in resp.json()["detail"]
        # Stack trace / secrets must never leak
        assert "test-secret-token" not in resp.text
        assert "Traceback" not in resp.text
