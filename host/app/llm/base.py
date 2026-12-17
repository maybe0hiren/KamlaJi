"""Abstract LLM provider contract so inference backends can be swapped cleanly."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass


@dataclass(frozen=True)
class RouteDecision:
    """Structured intent decision produced by the LLM router."""

    needs_search: bool
    search_query: str
    understood_as: str


@dataclass(frozen=True)
class LLMHealth:
    """Live runtime status of the configured LLM provider."""

    online: bool
    model_name: str
    model_available: bool
    model_loaded: bool
    detail: str = ""


class LLMError(RuntimeError):
    """Raised when the LLM provider is unreachable or returns an invalid response."""


class LLMProvider(ABC):
    """Abstract interface decoupling Kamla's backend from any single LLM runtime."""

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Configured model identifier."""

    @abstractmethod
    async def check_health(self) -> LLMHealth:
        """Check whether the runtime is reachable and the exact model is installed/loaded."""

    @abstractmethod
    async def warmup(self) -> bool:
        """Load the model into memory to eliminate cold-start inference latency."""

    @abstractmethod
    async def decide_route(
        self,
        *,
        user_text: str,
        environment_block: str,
        history: list[dict[str, str]],
    ) -> RouteDecision:
        """Decide whether external Google Search is needed and extract a clean search query."""

    @abstractmethod
    async def stream_response(
        self,
        *,
        system_prompt: str,
        messages: list[dict[str, str]],
    ) -> AsyncIterator[str]:
        """Yield incremental assistant text tokens."""

    @abstractmethod
    async def close(self) -> None:
        """Release underlying HTTP/network resources cleanly."""

