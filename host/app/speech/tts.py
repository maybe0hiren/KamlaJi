"""Modular Text-to-Speech provider interface (Azure Neural female en-IN primary)."""

from __future__ import annotations

import html
import logging
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass

import httpx

logger = logging.getLogger(__name__)


class TtsError(RuntimeError):
    """Raised when speech synthesis fails."""


@dataclass(frozen=True)
class TtsAudioChunk:
    """Synthesised audio chunk ready for immediate playback on Android."""

    audio_bytes: bytes
    mime_type: str
    duration_ms: float
    voice: str


class TtsProvider(ABC):
    """Abstract Text-to-Speech provider."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Provider identifier."""

    @property
    @abstractmethod
    def voice(self) -> str:
        """Configured female voice identifier."""

    @property
    @abstractmethod
    def is_configured(self) -> bool:
        """Whether provider credentials are ready."""

    @abstractmethod
    async def synthesize(self, text: str) -> TtsAudioChunk:
        """Synthesise a single phrase/sentence into playable audio bytes."""

    @abstractmethod
    async def close(self) -> None:
        """Release HTTP resources."""


class AzureNeuralTtsProvider(TtsProvider):
    """Microsoft Azure Neural TTS using natural Indian English female voices."""

    def __init__(
        self,
        *,
        speech_key: str,
        region: str = "centralindia",
        voice_name: str = "en-IN-NeerjaNeural",
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._key = speech_key.strip()
        self._region = region.strip()
        self._voice = voice_name.strip()
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(
            timeout=httpx.Timeout(12.0),
            limits=httpx.Limits(max_connections=10, max_keepalive_connections=5),
        )

    @property
    def name(self) -> str:
        return "azure"

    @property
    def voice(self) -> str:
        return self._voice

    @property
    def is_configured(self) -> bool:
        return bool(self._key and self._region)

    async def synthesize(self, text: str) -> TtsAudioChunk:
        if not self.is_configured:
            raise TtsError("Azure Neural TTS credentials are not configured.")
        clean_text = text.strip()
        if not clean_text:
            raise TtsError("Empty text for TTS synthesis.")

        escaped = html.escape(clean_text, quote=False)
        lang = "-".join(self._voice.split("-")[:2]) if "-" in self._voice else "en-IN"
        ssml = (
            f"<speak version='1.0' xml:lang='{lang}'>"
            f"<voice xml:lang='{lang}' xml:gender='Female' name='{self._voice}'>"
            f"{escaped}"
            f"</voice></speak>"
        )

        endpoint = f"https://{self._region}.tts.speech.microsoft.com/cognitiveservices/v1"
        started = time.perf_counter()
        try:
            resp = await self._client.post(
                endpoint,
                headers={
                    "Ocp-Apim-Subscription-Key": self._key,
                    "Content-Type": "application/ssml+xml",
                    "X-Microsoft-OutputFormat": "audio-24khz-48kbitrate-mono-mp3",
                    "User-Agent": "KamlaHost/0.1",
                },
                content=ssml.encode("utf-8"),
            )
            resp.raise_for_status()
            return TtsAudioChunk(
                audio_bytes=resp.content,
                mime_type="audio/mpeg",
                duration_ms=round((time.perf_counter() - started) * 1000.0, 2),
                voice=self._voice,
            )
        except httpx.HTTPError as exc:
            logger.warning("Azure Neural TTS error: %s", exc)
            raise TtsError(f"Azure TTS synthesis failed: {exc.__class__.__name__}") from exc

    async def close(self) -> None:
        if self._owns_client:
            await self._client.aclose()


class NullTtsProvider(TtsProvider):
    """Disabled Host TTS; Android synthesises streamed text locally using en-IN female voice."""

    @property
    def name(self) -> str:
        return "none"

    @property
    def voice(self) -> str:
        return "android-local-female"

    @property
    def is_configured(self) -> bool:
        return False

    async def synthesize(self, text: str) -> TtsAudioChunk:
        raise TtsError("Host-side TTS is disabled.")

    async def close(self) -> None:
        return None

