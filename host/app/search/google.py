"""Legitimate Google Search integrations (Serper.dev & Google Programmable Search API)."""

from __future__ import annotations

import asyncio
import logging
import time

import httpx
import trafilatura

from app.search.base import SearchOutcome, SearchProvider, SearchResult, extract_domain

logger = logging.getLogger(__name__)


async def _fetch_and_extract(client: httpx.AsyncClient, url: str) -> str:
    """Fetch a webpage and extract clean article text without HTML noise."""
    try:
        resp = await client.get(
            url,
            timeout=3.0,
            follow_redirects=True,
            headers={"User-Agent": "KamlaAssistant/0.1 (+https://local.kamla)"},
        )
        if resp.status_code != 200 or "text/html" not in resp.headers.get("content-type", ""):
            return ""
        html = resp.text[:250_000]
        extracted = await asyncio.to_thread(
            trafilatura.extract,
            html,
            include_comments=False,
            include_tables=False,
            favor_precision=True,
        )
        if not extracted:
            return ""
        return " ".join(extracted.split())[:900]
    except Exception:
        return ""


class SerperGoogleSearchProvider(SearchProvider):
    """Google Search via Serper.dev structured Google SERP JSON API."""

    def __init__(
        self,
        *,
        api_key: str,
        max_results: int = 4,
        fetch_pages: int = 2,
        timeout_seconds: float = 8.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = api_key.strip()
        self._max_results = max_results
        self._fetch_pages = fetch_pages
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(
            timeout=httpx.Timeout(timeout_seconds),
            limits=httpx.Limits(max_connections=15, max_keepalive_connections=5),
        )

    @property
    def is_configured(self) -> bool:
        return bool(self._api_key)

    async def search(self, query: str) -> SearchOutcome:
        started = time.perf_counter()
        if not self.is_configured:
            return SearchOutcome(
                ok=False,
                query=query,
                error_message="Google Search API key (KAMLA_SERPER_API_KEY) is not configured.",
                duration_ms=round((time.perf_counter() - started) * 1000.0, 2),
            )

        try:
            resp = await self._client.post(
                "https://google.serper.dev/search",
                headers={"X-API-KEY": self._api_key, "Content-Type": "application/json"},
                json={"q": query, "num": self._max_results, "gl": "in", "hl": "en"},
            )
            resp.raise_for_status()
            data = resp.json()
        except httpx.HTTPError as exc:
            logger.warning("Serper Google Search failed: %s", exc)
            return SearchOutcome(
                ok=False,
                query=query,
                error_message=f"Google Search request failed ({exc.__class__.__name__}).",
                duration_ms=round((time.perf_counter() - started) * 1000.0, 2),
            )

        answer_box_raw = data.get("answerBox") or {}
        answer_box = str(
            answer_box_raw.get("answer")
            or answer_box_raw.get("snippet")
            or (data.get("knowledgeGraph") or {}).get("description")
            or ""
        ).strip()

        organic = data.get("organic", [])[: self._max_results]
        raw_items: list[tuple[str, str, str]] = []
        for item in organic:
            url = str(item.get("link", "")).strip()
            title = str(item.get("title", "")).strip()
            snippet = str(item.get("snippet", "")).strip()
            if url and title:
                raw_items.append((title, url, snippet))

        extracted_texts: list[str] = [""] * len(raw_items)
        if self._fetch_pages > 0 and raw_items and not answer_box:
            fetch_count = min(self._fetch_pages, len(raw_items))
            tasks = [_fetch_and_extract(self._client, raw_items[i][1]) for i in range(fetch_count)]
            fetched = await asyncio.gather(*tasks, return_exceptions=True)
            for idx, text in enumerate(fetched):
                if isinstance(text, str):
                    extracted_texts[idx] = text

        results = [
            SearchResult(
                title=title,
                url=url,
                snippet=snippet,
                extracted_text=extracted_texts[idx],
                domain=extract_domain(url),
            )
            for idx, (title, url, snippet) in enumerate(raw_items)
        ]

        return SearchOutcome(
            ok=True,
            query=query,
            results=results,
            answer_box=answer_box,
            duration_ms=round((time.perf_counter() - started) * 1000.0, 2),
        )

    async def close(self) -> None:
        if self._owns_client:
            await self._client.aclose()


class GoogleCustomSearchProvider(SearchProvider):
    """Official Google Programmable Search Engine (Custom Search JSON API)."""

    def __init__(
        self,
        *,
        api_key: str,
        cx: str,
        max_results: int = 4,
        fetch_pages: int = 2,
        timeout_seconds: float = 8.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = api_key.strip()
        self._cx = cx.strip()
        self._max_results = max_results
        self._fetch_pages = fetch_pages
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(
            timeout=httpx.Timeout(timeout_seconds),
            limits=httpx.Limits(max_connections=15, max_keepalive_connections=5),
        )

    @property
    def is_configured(self) -> bool:
        return bool(self._api_key and self._cx)

    async def search(self, query: str) -> SearchOutcome:
        started = time.perf_counter()
        if not self.is_configured:
            return SearchOutcome(
                ok=False,
                query=query,
                error_message="Google Custom Search credentials (KAMLA_GOOGLE_CSE_API_KEY / CX) are not configured.",
                duration_ms=round((time.perf_counter() - started) * 1000.0, 2),
            )

        try:
            resp = await self._client.get(
                "https://www.googleapis.com/customsearch/v1",
                params={
                    "key": self._api_key,
                    "cx": self._cx,
                    "q": query,
                    "num": min(self._max_results, 10),
                    "gl": "in",
                },
            )
            resp.raise_for_status()
            data = resp.json()
        except httpx.HTTPError as exc:
            logger.warning("Google Custom Search failed: %s", exc)
            return SearchOutcome(
                ok=False,
                query=query,
                error_message=f"Google Search request failed ({exc.__class__.__name__}).",
                duration_ms=round((time.perf_counter() - started) * 1000.0, 2),
            )

        items = data.get("items", [])[: self._max_results]
        raw_items = [
            (
                str(i.get("title", "")).strip(),
                str(i.get("link", "")).strip(),
                str(i.get("snippet", "")).strip(),
            )
            for i in items
            if i.get("link") and i.get("title")
        ]

        extracted_texts = [""] * len(raw_items)
        if self._fetch_pages > 0 and raw_items:
            fetch_count = min(self._fetch_pages, len(raw_items))
            tasks = [_fetch_and_extract(self._client, raw_items[i][1]) for i in range(fetch_count)]
            fetched = await asyncio.gather(*tasks, return_exceptions=True)
            for idx, text in enumerate(fetched):
                if isinstance(text, str):
                    extracted_texts[idx] = text

        results = [
            SearchResult(
                title=title,
                url=url,
                snippet=snippet,
                extracted_text=extracted_texts[idx],
                domain=extract_domain(url),
            )
            for idx, (title, url, snippet) in enumerate(raw_items)
        ]

        return SearchOutcome(
            ok=True,
            query=query,
            results=results,
            duration_ms=round((time.perf_counter() - started) * 1000.0, 2),
        )

    async def close(self) -> None:
        if self._owns_client:
            await self._client.aclose()


class NullSearchProvider(SearchProvider):
    """Explicitly disabled search provider that never fabricates results."""

    @property
    def is_configured(self) -> bool:
        return False

    async def search(self, query: str) -> SearchOutcome:
        return SearchOutcome(
            ok=False,
            query=query,
            error_message="Google Search is currently disabled in Host configuration.",
            duration_ms=0.0,
        )

    async def close(self) -> None:
        return None

