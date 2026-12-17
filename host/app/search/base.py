"""Abstract search provider and structured Google Search result models."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from urllib.parse import urlparse

from app.schemas import SourceItem


def extract_domain(url: str) -> str:
    """Return clean hostname without leading www."""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


@dataclass(frozen=True)
class SearchResult:
    """Single retrieved Google Search result with optional extracted page text."""

    title: str
    url: str
    snippet: str
    extracted_text: str = ""
    domain: str = ""

    def to_source_item(self) -> SourceItem:
        return SourceItem(
            title=self.title,
            url=self.url,
            domain=self.domain or extract_domain(self.url),
            snippet=self.snippet,
        )


@dataclass(frozen=True)
class SearchOutcome:
    """Structured outcome of a Google Search attempt (including explicit failures)."""

    ok: bool
    query: str
    results: list[SearchResult] = field(default_factory=list)
    answer_box: str = ""
    error_message: str = ""
    duration_ms: float = 0.0

    def format_for_llm(self, max_chars: int = 3200) -> str:
        """Render compact grounded evidence block for Qwen 3.5 2B."""
        parts: list[str] = [f"GOOGLE SEARCH RESULTS FOR: {self.query}"]
        if self.answer_box:
            parts.append(f"[Direct Answer]: {self.answer_box}")
        for idx, item in enumerate(self.results, start=1):
            domain = item.domain or extract_domain(item.url)
            body = item.extracted_text or item.snippet
            parts.append(f"[S{idx} - {domain}] {item.title}: {body[:650]}")
        joined = "\n".join(parts)
        return joined[:max_chars]


class SearchProvider(ABC):
    """Abstract interface for supported Google Search integrations."""

    @property
    @abstractmethod
    def is_configured(self) -> bool:
        """Whether required API credentials are configured."""

    @abstractmethod
    async def search(self, query: str) -> SearchOutcome:
        """Execute a Google Search and optionally extract clean page content."""

    @abstractmethod
    async def close(self) -> None:
        """Release HTTP resources."""

