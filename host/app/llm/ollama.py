"""Ollama LLM provider tuned for Qwen 3.5 2B low-latency streaming and routing."""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from typing import Any

import httpx

from app.llm.base import LLMError, LLMHealth, LLMProvider, RouteDecision

logger = logging.getLogger(__name__)

_ROUTE_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "needs_search": {"type": "boolean"},
        "search_query": {"type": "string"},
        "understood_as": {"type": "string"},
    },
    "required": ["needs_search", "search_query", "understood_as"],
}

_ROUTER_SYSTEM_PROMPT = """You are Kamla's intent router. Analyse the user's message and conversation history.
Decide if answering accurately requires a live Google Search.
Set needs_search=true for:
- Current events, news, weather, prices, scores, recent developments, release dates.
- Specific factual lookups, technical research, comparisons, people, organisations, or locations where fresh/verified external information improves accuracy.
Set needs_search=false for:
- Greetings, casual conversation, personal chitchat, follow-up clarifications on what was already said, creative writing, basic conceptual definitions, or Host time/date questions (already provided in HOST ENVIRONMENT).

Return ONLY valid JSON matching the schema:
- needs_search: boolean
- search_query: concise Google search query if needs_search is true, else empty string ""
- understood_as: brief 3-10 word summary of the user's intent."""


class OllamaProvider(LLMProvider):
    """Async Ollama client using persistent HTTP connection pooling."""

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        keep_alive: str = "-1",
        timeout_seconds: float = 60.0,
        think: bool = False,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._keep_alive = keep_alive
        self._think = think
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(
            base_url=self._base_url,
            timeout=httpx.Timeout(connect=5.0, read=timeout_seconds, write=15.0, pool=5.0),
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
        )

    @property
    def model_name(self) -> str:
        return self._model

    def _keep_alive_payload(self) -> int | str:
        if self._keep_alive == "-1":
            return -1
        return self._keep_alive

    async def check_health(self) -> LLMHealth:
        """Verify Ollama reachability, exact model presence, and warm memory status."""
        try:
            tags_resp = await self._client.get("/api/tags", timeout=3.0)
            tags_resp.raise_for_status()
            tags_data = tags_resp.json()
            installed_names = {
                m.get("name", "") for m in tags_data.get("models", []) if isinstance(m, dict)
            }
            available = self._model in installed_names

            loaded = False
            try:
                ps_resp = await self._client.get("/api/ps", timeout=3.0)
                if ps_resp.status_code == 200:
                    ps_data = ps_resp.json()
                    running_names = {
                        m.get("name", "")
                        for m in ps_data.get("models", [])
                        if isinstance(m, dict)
                    }
                    loaded = self._model in running_names
            except httpx.HTTPError:
                loaded = False

            detail = "ready" if available else f"Model '{self._model}' is not pulled in Ollama."
            return LLMHealth(
                online=True,
                model_name=self._model,
                model_available=available,
                model_loaded=loaded,
                detail=detail,
            )
        except httpx.HTTPError as exc:
            return LLMHealth(
                online=False,
                model_name=self._model,
                model_available=False,
                model_loaded=False,
                detail=f"Ollama unreachable: {exc.__class__.__name__}",
            )

    async def warmup(self) -> bool:
        """Pre-load the exact configured model into Ollama memory without generating tokens."""
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": [],
            "keep_alive": self._keep_alive_payload(),
        }
        try:
            resp = await self._client.post("/api/chat", json=payload, timeout=30.0)
            if resp.status_code == 200:
                logger.info("Warmed Ollama model '%s' (keep_alive=%s)", self._model, self._keep_alive)
                return True
            logger.warning(
                "Ollama warmup returned status %s for model '%s'", resp.status_code, self._model
            )
            return False
        except httpx.HTTPError as exc:
            logger.warning("Ollama warmup skipped (unreachable): %s", exc)
            return False

    async def decide_route(
        self,
        *,
        user_text: str,
        environment_block: str,
        history: list[dict[str, str]],
    ) -> RouteDecision:
        """Use grammar-constrained JSON output to decide search necessity."""
        messages: list[dict[str, str]] = [
            {"role": "system", "content": f"{_ROUTER_SYSTEM_PROMPT}\n\n{environment_block}"},
        ]
        # Include up to last 2 exchanges (4 messages) so pronouns in follow-ups resolve cleanly
        if history:
            messages.extend(history[-4:])
        messages.append({"role": "user", "content": user_text})

        payload: dict[str, Any] = {
            "model": self._model,
            "messages": messages,
            "stream": False,
            "think": False,
            "format": _ROUTE_JSON_SCHEMA,
            "keep_alive": self._keep_alive_payload(),
            "options": {"temperature": 0.0, "num_predict": 120},
        }

        try:
            resp = await self._client.post("/api/chat", json=payload)
            if resp.status_code == 404:
                raise LLMError(
                    f"Configured Ollama model '{self._model}' is not installed. "
                    f"Run 'ollama pull {self._model}'."
                )
            resp.raise_for_status()
            data = resp.json()
            raw_content = data.get("message", {}).get("content", "").strip()
            parsed = json.loads(raw_content)
            needs_search = bool(parsed.get("needs_search", False))
            search_query = str(parsed.get("search_query", "")).strip()
            understood_as = str(parsed.get("understood_as", user_text[:80])).strip()
            if needs_search and not search_query:
                search_query = user_text.strip()
            return RouteDecision(
                needs_search=needs_search,
                search_query=search_query,
                understood_as=understood_as or user_text[:80],
            )
        except LLMError:
            raise
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
            logger.warning("Route decision failed (%s); falling back to direct LLM response", exc)
            return RouteDecision(
                needs_search=False,
                search_query="",
                understood_as=user_text[:80],
            )

    async def stream_response(
        self,
        *,
        system_prompt: str,
        messages: list[dict[str, str]],
    ) -> AsyncIterator[str]:
        """Stream assistant text tokens incrementally from Ollama /api/chat."""
        full_messages = [{"role": "system", "content": system_prompt}, *messages]
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": full_messages,
            "stream": True,
            "think": self._think,
            "keep_alive": self._keep_alive_payload(),
            "options": {"temperature": 0.4},
        }

        in_think_tag = False
        try:
            async with self._client.stream("POST", "/api/chat", json=payload) as resp:
                if resp.status_code == 404:
                    raise LLMError(
                        f"Configured Ollama model '{self._model}' is not installed. "
                        f"Run 'ollama pull {self._model}'."
                    )
                if resp.status_code >= 400:
                    raise LLMError(f"Ollama returned HTTP {resp.status_code}.")

                async for line in resp.aiter_lines():
                    if not line:
                        continue
                    try:
                        frame = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if frame.get("error"):
                        raise LLMError(f"Ollama error: {frame['error']}")

                    token = frame.get("message", {}).get("content", "")
                    if not token:
                        if frame.get("done"):
                            break
                        continue

                    # Guard against any stray <think>...</think> blocks reaching TTS
                    if "<think>" in token:
                        in_think_tag = True
                        token = token.split("<think>", 1)[0]
                    if in_think_tag:
                        if "</think>" in token:
                            in_think_tag = False
                            token = token.split("</think>", 1)[1]
                        else:
                            continue

                    if token:
                        yield token

                    if frame.get("done"):
                        break
        except httpx.ConnectError as exc:
            raise LLMError(
                "Could not connect to Ollama on the Debian Host. Ensure 'ollama serve' is running."
            ) from exc
        except httpx.TimeoutException as exc:
            raise LLMError("The language model timed out while generating a response.") from exc
        except httpx.HTTPError as exc:
            raise LLMError(f"Language model request failed: {exc.__class__.__name__}") from exc

    async def close(self) -> None:
        if self._owns_client:
            await self._client.aclose()

