"""Central request processor coordinating environment, search, LLM streaming, and TTS."""

from __future__ import annotations

import asyncio
import base64
import logging
from collections import OrderedDict
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

from app.context import ConversationContextManager
from app.diagnostics import DiagnosticsStore, RequestTimer
from app.environment import EnvironmentProvider
from app.llm.base import LLMError, LLMProvider
from app.schemas import LatencyReport, SourceItem
from app.search.base import SearchProvider
from app.speech.tts import TtsError, TtsProvider
from app.streaming import SpeechChunker

logger = logging.getLogger(__name__)

_ASSISTANT_BASE_SYSTEM_PROMPT = """You are Kamla, an intelligent, warm, concise personal AI voice assistant speaking to your user in natural conversational Indian English.
Rules:
- Speak naturally as if talking aloud. Keep answers clear, direct, and easy to listen to.
- Never read out raw URLs, markdown symbols, asterisks, or JSON.
- Use the HOST ENVIRONMENT block for any time, date, weekday, or timezone information. Never guess the date or time.
- If GOOGLE SEARCH RESULTS are provided, base factual claims on those results, clearly distinguish researched findings from your own general explanation, and mention source names naturally (for example, "According to Reuters...").
- If a search failed or was unavailable, state that honestly and do not invent or pretend you searched."""


@dataclass
class StreamEvent:
    """Single outbound streaming frame emitted to WebSocket or collected for REST."""

    type: str
    payload: dict[str, Any]

    def to_json_dict(self) -> dict[str, Any]:
        return {"type": self.type, **self.payload}


class RequestProcessor:
    """Orchestrates end-to-end Phase 1 request handling with streaming and deduplication."""

    def __init__(
        self,
        *,
        environment: EnvironmentProvider,
        llm: LLMProvider,
        search: SearchProvider,
        tts: TtsProvider,
        context: ConversationContextManager,
        diagnostics: DiagnosticsStore,
        dedup_cache_size: int = 256,
    ) -> None:
        self._env = environment
        self._llm = llm
        self._search = search
        self._tts = tts
        self._context = context
        self._diagnostics = diagnostics
        self._dedup_cache_size = dedup_cache_size
        self._seen_requests: OrderedDict[str, str] = OrderedDict()
        self._in_flight: set[str] = set()

    def _check_duplicate(self, request_id: str) -> tuple[bool, str | None]:
        """Return (is_duplicate, cached_response_or_none)."""
        if request_id in self._in_flight:
            return True, None
        if request_id in self._seen_requests:
            self._seen_requests.move_to_end(request_id)
            return True, self._seen_requests[request_id]
        return False, None

    def _record_completed(self, request_id: str, response_text: str) -> None:
        self._seen_requests[request_id] = response_text
        self._seen_requests.move_to_end(request_id)
        while len(self._seen_requests) > self._dedup_cache_size:
            self._seen_requests.popitem(last=False)

    async def _maybe_synthesize(
        self,
        *,
        request_id: str,
        seq: int,
        text_chunk: str,
        want_audio: bool,
        timer: RequestTimer,
    ) -> StreamEvent | None:
        if not want_audio or not self._tts.is_configured:
            return None
        try:
            audio = await self._tts.synthesize(text_chunk)
            timer.used_host_tts = True
            timer.mark_first_audio(tts_synth_ms=audio.duration_ms)
            return StreamEvent(
                type="audio_chunk",
                payload={
                    "request_id": request_id,
                    "seq": seq,
                    "mime_type": audio.mime_type,
                    "voice": audio.voice,
                    "audio_b64": base64.b64encode(audio.audio_bytes).decode("ascii"),
                },
            )
        except TtsError as exc:
            logger.warning("Host TTS failed for chunk %s: %s", seq, exc)
            return None

    async def process_stream(
        self,
        *,
        request_id: str,
        session_id: str,
        text: str,
        want_audio: bool = True,
        stt_ms: float | None = None,
        cancel_event: asyncio.Event | None = None,
    ) -> AsyncIterator[StreamEvent]:
        """Process a user utterance and yield ordered streaming frames."""
        cleaned_text = text.strip()
        if not cleaned_text:
            yield StreamEvent(
                type="error",
                payload={
                    "request_id": request_id,
                    "code": "invalid_input",
                    "message": "Empty request text.",
                },
            )
            return

        is_dup, cached_reply = self._check_duplicate(request_id)
        if is_dup:
            yield StreamEvent(
                type="duplicate",
                payload={
                    "request_id": request_id,
                    "message": "Duplicate request ignored.",
                    "cached_response": cached_reply,
                },
            )
            return

        self._in_flight.add(request_id)
        timer = RequestTimer(request_id=request_id, stt_ms=stt_ms)
        cancel = cancel_event or asyncio.Event()
        sources: list[SourceItem] = []
        collected_chunks: list[str] = []
        understood_as = cleaned_text[:80]

        try:
            yield StreamEvent(
                type="status",
                payload={"request_id": request_id, "state": "processing"},
            )

            # 1. Deterministic Host environment fast-path (clock, date, weekday, host status)
            det = self._env.try_deterministic_answer(
                cleaned_text,
                ollama_online=True,
                model_name=self._llm.model_name,
            )
            if det is not None:
                understood_as, answer = det
                # If user asked specifically about Host/Ollama status, verify Ollama live
                if understood_as == "Check Host availability":
                    health = await self._llm.check_health()
                    det_live = self._env.try_deterministic_answer(
                        cleaned_text,
                        ollama_online=health.online and health.model_available,
                        model_name=health.model_name,
                    )
                    if det_live is not None:
                        understood_as, answer = det_live

                timer.route = "deterministic_environment"
                timer.mark_routing_done()
                timer.mark_llm_first_token()

                yield StreamEvent(
                    type="understood",
                    payload={
                        "request_id": request_id,
                        "understood_as": understood_as,
                        "route": timer.route,
                    },
                )
                yield StreamEvent(
                    type="text_chunk",
                    payload={"request_id": request_id, "seq": 0, "text": answer},
                )
                audio_evt = await self._maybe_synthesize(
                    request_id=request_id,
                    seq=0,
                    text_chunk=answer,
                    want_audio=want_audio,
                    timer=timer,
                )
                if audio_evt is not None:
                    yield audio_evt
                else:
                    timer.mark_first_audio()

                self._context.append_turn(session_id, cleaned_text, answer)
                self._record_completed(request_id, answer)
                report = timer.finalize()
                self._diagnostics.record(report)
                yield StreamEvent(
                    type="done",
                    payload={
                        "request_id": request_id,
                        "response_text": answer,
                        "understood_as": understood_as,
                        "sources": [],
                        "latency": report.model_dump(),
                    },
                )
                return

            if cancel.is_set():
                yield StreamEvent(type="cancelled", payload={"request_id": request_id})
                return

            # 2. Natural intent routing via LLM (decides whether Google Search is needed)
            env_block = self._env.build_llm_context_block()
            history = self._context.get_messages(session_id)
            decision = await self._llm.decide_route(
                user_text=cleaned_text,
                environment_block=env_block,
                history=history,
            )
            understood_as = decision.understood_as
            timer.mark_routing_done()

            if cancel.is_set():
                yield StreamEvent(type="cancelled", payload={"request_id": request_id})
                return

            # 3. Execute Google Search when external research is required
            search_context_block = ""
            if decision.needs_search:
                timer.route = "google_search_llm"
                timer.used_search = True
                yield StreamEvent(
                    type="understood",
                    payload={
                        "request_id": request_id,
                        "understood_as": understood_as,
                        "route": timer.route,
                        "searching_query": decision.search_query,
                    },
                )
                outcome = await self._search.search(decision.search_query)
                timer.search_ms = outcome.duration_ms
                if outcome.ok and (outcome.results or outcome.answer_box):
                    sources = [r.to_source_item() for r in outcome.results]
                    search_context_block = outcome.format_for_llm()
                    yield StreamEvent(
                        type="sources",
                        payload={
                            "request_id": request_id,
                            "sources": [s.model_dump() for s in sources],
                        },
                    )
                else:
                    # Explicit grounded failure so LLM never fabricates search results
                    search_context_block = (
                        f"GOOGLE SEARCH FAILED: {outcome.error_message}\n"
                        "Tell the user clearly that Google Search could not be completed right now "
                        "and do not pretend you retrieved live search results."
                    )
            else:
                timer.route = "direct_llm"
                yield StreamEvent(
                    type="understood",
                    payload={
                        "request_id": request_id,
                        "understood_as": understood_as,
                        "route": timer.route,
                    },
                )

            if cancel.is_set():
                yield StreamEvent(type="cancelled", payload={"request_id": request_id})
                return

            # 4. Stream natural response from Qwen 3.5 2B & chunk into speakable phrases
            system_parts = [_ASSISTANT_BASE_SYSTEM_PROMPT, env_block]
            if search_context_block:
                system_parts.append(search_context_block)
            system_prompt = "\n\n".join(system_parts)

            messages = [*history, {"role": "user", "content": cleaned_text}]
            chunker = SpeechChunker()
            seq = 0

            async for token in self._llm.stream_response(
                system_prompt=system_prompt,
                messages=messages,
            ):
                if cancel.is_set():
                    yield StreamEvent(type="cancelled", payload={"request_id": request_id})
                    return

                timer.mark_llm_first_token()
                ready_phrases = chunker.push(token)
                for phrase in ready_phrases:
                    if cancel.is_set():
                        yield StreamEvent(type="cancelled", payload={"request_id": request_id})
                        return
                    collected_chunks.append(phrase)
                    yield StreamEvent(
                        type="text_chunk",
                        payload={"request_id": request_id, "seq": seq, "text": phrase},
                    )
                    audio_evt = await self._maybe_synthesize(
                        request_id=request_id,
                        seq=seq,
                        text_chunk=phrase,
                        want_audio=want_audio,
                        timer=timer,
                    )
                    if audio_evt is not None:
                        yield audio_evt
                    elif timer.ttfa_host_ms is None:
                        timer.mark_first_audio()
                    seq += 1

            tail = chunker.flush()
            if tail and not cancel.is_set():
                collected_chunks.append(tail)
                yield StreamEvent(
                    type="text_chunk",
                    payload={"request_id": request_id, "seq": seq, "text": tail},
                )
                audio_evt = await self._maybe_synthesize(
                    request_id=request_id,
                    seq=seq,
                    text_chunk=tail,
                    want_audio=want_audio,
                    timer=timer,
                )
                if audio_evt is not None:
                    yield audio_evt
                elif timer.ttfa_host_ms is None:
                    timer.mark_first_audio()

            full_response = " ".join(collected_chunks).strip()
            if not full_response:
                full_response = "I'm sorry, I couldn't generate a response for that."

            self._context.append_turn(session_id, cleaned_text, full_response)
            self._record_completed(request_id, full_response)
            report = timer.finalize()
            self._diagnostics.record(report)

            yield StreamEvent(
                type="done",
                payload={
                    "request_id": request_id,
                    "response_text": full_response,
                    "understood_as": understood_as,
                    "sources": [s.model_dump() for s in sources],
                    "latency": report.model_dump(),
                },
            )

        except LLMError as exc:
            logger.error("LLM error for request %s: %s", request_id, exc)
            yield StreamEvent(
                type="error",
                payload={
                    "request_id": request_id,
                    "code": "llm_unavailable",
                    "message": str(exc),
                },
            )
        except Exception:
            logger.exception("Unexpected error processing request %s", request_id)
            yield StreamEvent(
                type="error",
                payload={
                    "request_id": request_id,
                    "code": "internal_error",
                    "message": "An unexpected error occurred on the Host while processing your request.",
                },
            )
        finally:
            self._in_flight.discard(request_id)

    async def process_once(
        self,
        *,
        request_id: str,
        session_id: str,
        text: str,
        stt_ms: float | None = None,
    ) -> tuple[str, str, list[SourceItem], LatencyReport]:
        """Collect streaming output into a single response (for REST /api/v1/query)."""
        understood_as = text[:80]
        response_text = ""
        sources: list[SourceItem] = []
        latency: LatencyReport | None = None

        async for event in self.process_stream(
            request_id=request_id,
            session_id=session_id,
            text=text,
            want_audio=False,
            stt_ms=stt_ms,
        ):
            if event.type == "error":
                raise RuntimeError(event.payload.get("message", "Request failed"))
            if event.type == "duplicate":
                cached = event.payload.get("cached_response") or ""
                return understood_as, cached, [], LatencyReport(request_id=request_id, route="duplicate")
            if event.type == "done":
                response_text = event.payload.get("response_text", "")
                understood_as = event.payload.get("understood_as", understood_as)
                sources = [SourceItem(**s) for s in event.payload.get("sources", [])]
                latency = LatencyReport(**event.payload["latency"])

        return (
            understood_as,
            response_text,
            sources,
            latency or LatencyReport(request_id=request_id),
        )

