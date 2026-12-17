"""Centralised environment-driven configuration for Kamla Host."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env file."""

    model_config = SettingsConfigDict(
        env_prefix="KAMLA_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Server
    host: str = Field(default="127.0.0.1")
    port: int = Field(default=8765, ge=1, le=65535)
    log_level: str = Field(default="INFO")
    timezone: str = Field(default="Asia/Kolkata")

    # Security
    api_token: SecretStr = Field(default=SecretStr(""))
    max_request_bytes: int = Field(default=10 * 1024 * 1024, ge=1024)
    max_text_chars: int = Field(default=4000, ge=64, le=32000)

    # Ollama / LLM
    ollama_base_url: str = Field(default="http://127.0.0.1:11434")
    ollama_model: str = Field(default="qwen3.5:2b")
    ollama_keep_alive: str = Field(default="-1")
    ollama_timeout_seconds: float = Field(default=60.0, gt=1.0)
    ollama_think: bool = Field(default=False)

    # Short-term conversation context
    context_max_turns: int = Field(default=8, ge=1, le=30)
    context_max_sessions: int = Field(default=16, ge=1, le=200)
    dedup_cache_size: int = Field(default=256, ge=16, le=4096)

    # Google Search
    search_provider: Literal["serper", "google_cse", "none"] = Field(default="serper")
    serper_api_key: SecretStr = Field(default=SecretStr(""))
    google_cse_api_key: SecretStr = Field(default=SecretStr(""))
    google_cse_cx: str = Field(default="")
    search_max_results: int = Field(default=4, ge=1, le=10)
    search_fetch_pages: int = Field(default=2, ge=0, le=5)
    search_timeout_seconds: float = Field(default=8.0, gt=1.0)

    # Host-coordinated STT
    stt_provider: Literal["deepgram", "none"] = Field(default="deepgram")
    deepgram_api_key: SecretStr = Field(default=SecretStr(""))
    deepgram_model: str = Field(default="nova-2")
    deepgram_language: str = Field(default="en-IN")

    # Host-coordinated streaming female TTS
    tts_provider: Literal["azure", "none"] = Field(default="azure")
    azure_speech_key: SecretStr = Field(default=SecretStr(""))
    azure_speech_region: str = Field(default="centralindia")
    azure_tts_voice: str = Field(default="en-IN-NeerjaNeural")

    @property
    def configured_api_token(self) -> str:
        return self.api_token.get_secret_value().strip()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached singleton Settings instance."""
    return Settings()

