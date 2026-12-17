"""Modular Speech-to-Text provider interface (Deepgram Nova-2 en-IN primary)."""

from __future__ import annotations

import logging
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass

import httpx

logger = logging.getLogger(__name__)


class SttError(RuntimeError):
    """Raised when transcription fails or is not configured."""


@dataclass(frozen=True)
class SttResult:
    """Structured transcription result with latency measurement."""

    text: str
    provider: str
    duration_ms: float
    confidence: float | None = None


class SttProvider(ABC):
    """Abstract Speech-to-Text provider."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Provider name."""

    @property
    @abstractmethod
    def is_configured(self) -> bool:
        """Whether credentials are configured."""

    @abstractmethod
    async def transcribe(self, audio_bytes: bytes, content_type: str = "audio/wav") -> SttResult:
        """Transcribe an audio buffer into text."""

    @abstractmethod
    async def close(self) -> None:
        """Release resources."""


class DeepgramSttProvider(SttProvider):
    """Deepgram Nova-2/Nova-3 en-IN STT over persistent HTTP/2 connection."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str = "nova-2",
        language: str = "en-IN",
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = api_key.strip()
        self._model = model
        self._language = language
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(
            timeout=httpx.Timeout(15.0),
            limits=httpx.Limits(max_connections=10, max_keepalive_connections=5),
        )

    @property
    def name(self) -> str:
        return f"deepgram:{self._model}:{self._language}"

    @property
    def is_configured(self) -> bool:
        return bool(self._api_key)

    async def transcribe(self, audio_bytes: bytes, content_type: str = "audio/wav") -> SttResult:
        if not self.is_configured:
            raise SttError("Deepgram API key (KAMLA_DEEPGRAM_API_KEY) is not configured on Host.")
        if not audio_bytes:
            raise SttError("Empty audio buffer received.")

        started = time.perf_counter()
        try:
            resp = await self._client.post(
                "https://api.deepgram.com/v1/listen",
                params={
                    "model": self._model,
                    "language": self._language,
                    "smart_format": "true",
                    "punctuate": "true",
                },
                headers={
                    "Authorization": f"Token {self._api_key}",
                    "Content-Type": content_type,
                },
                content=audio_bytes,
            )
            resp.raise_for_status()
            data = resp.json()
            alt = (
                data.get("results", {})
                .get("channels", [{}])[0]
                .get("alternatives", [{}])[0]
            )
            transcript = str(alt.get("transcript", "")).strip()
            confidence = alt.get("confidence")
            return SttResult(
                text=transcript,
                provider=self.name,
                duration_ms=round((time.perf_counter() - started) * 1000.0, 2),
                confidence=float(confidence) if confidence is not None else None,
            )
        except httpx.HTTPError as exc:
            logger.warning("Deepgram STT error: %s", exc)
            raise SttError(f"STT service failed: {exc.__class__.__name__}") from exc

    async def close(self) -> None:
        if self._owns_client:
            await self._client.aclose()


class NullSttProvider(SttProvider):
    """Used when STT is handled on Android rather than on the Debian Host."""

    @property
    def name(self) -> str:
        return "none"

    @property
    def is_configured(self) -> bool:
        return False

    async def transcribe(self, audio_bytes: bytes, content_type: str = "audio/wav") -> SttResult:
        raise SttError("Host-side STT is disabled; configure Deepgram or use Android STT.")

    async def close(self) -> None:
        return None

