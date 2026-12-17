"""Typed Pydantic models for REST APIs, WebSocket frames, and diagnostics."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class SourceItem(BaseModel):
    """A retrieved web search source for optional UI display (never read aloud as URL)."""

    title: str
    url: str
    domain: str
    snippet: str = ""


class LatencyReport(BaseModel):
    """Measured stage-by-stage timing in milliseconds."""

    request_id: str
    stt_ms: float | None = None
    routing_ms: float | None = None
    search_ms: float | None = None
    llm_ttft_ms: float | None = None
    tts_ttfa_ms: float | None = None
    ttfa_host_ms: float | None = None
    total_ms: float | None = None
    route: str = "unknown"
    used_search: bool = False
    used_host_tts: bool = False


class EnvironmentSnapshot(BaseModel):
    """Deterministic Host clock and runtime environment state."""

    iso_timestamp: str
    date_display: str
    time_display: str
    weekday: str
    month: str
    year: int
    timezone: str
    hostname: str
    host_online: bool = True
    ollama_online: bool = False
    model_name: str = ""
    model_loaded: bool = False


class HealthResponse(BaseModel):
    """Public/authenticated health payload."""

    status: Literal["ok", "degraded"]
    environment: EnvironmentSnapshot
    search_configured: bool
    stt_provider: str
    tts_provider: str
    tts_voice: str


class QueryRequest(BaseModel):
    """REST request to process a natural-language user utterance."""

    request_id: str = Field(..., min_length=1, max_length=128)
    session_id: str = Field(default="default", min_length=1, max_length=128)
    text: str = Field(..., min_length=1, max_length=4000)
    want_audio: bool = Field(default=False)
    stt_ms: float | None = Field(default=None, ge=0.0)


class QueryResponse(BaseModel):
    """Non-streaming REST response for diagnostics and fallback clients."""

    request_id: str
    session_id: str
    understood_as: str
    response_text: str
    sources: list[SourceItem] = Field(default_factory=list)
    latency: LatencyReport


class SttResponse(BaseModel):
    """Result of Host-coordinated speech transcription."""

    text: str
    provider: str
    stt_ms: float
    confidence: float | None = None


class WsClientMessage(BaseModel):
    """Incoming WebSocket frame from Android."""

    type: Literal["query", "cancel", "ping", "reset_context"]
    request_id: str | None = None
    session_id: str = "default"
    text: str | None = None
    want_audio: bool = True
    stt_ms: float | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

