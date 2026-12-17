"""FastAPI application entry point for Kamla Debian Host (Phase 1)."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile, WebSocket, status
from fastapi.responses import JSONResponse

from app.config import Settings, get_settings
from app.context import ConversationContextManager
from app.diagnostics import DiagnosticsStore
from app.environment import EnvironmentProvider
from app.llm.base import LLMProvider
from app.llm.ollama import OllamaProvider
from app.processor import RequestProcessor
from app.schemas import HealthResponse, QueryRequest, QueryResponse, SttResponse
from app.search.base import SearchProvider
from app.search.google import (
    GoogleCustomSearchProvider,
    NullSearchProvider,
    SerperGoogleSearchProvider,
)
from app.security import RequestSizeLimitMiddleware, authenticate_websocket, require_api_auth
from app.speech.stt import DeepgramSttProvider, NullSttProvider, SttError, SttProvider
from app.speech.tts import AzureNeuralTtsProvider, NullTtsProvider, TtsProvider
from app.ws_manager import VoiceWebSocketSession

logger = logging.getLogger("kamla.host")


def _build_search_provider(settings: Settings) -> SearchProvider:
    if settings.search_provider == "serper":
        return SerperGoogleSearchProvider(
            api_key=settings.serper_api_key.get_secret_value(),
            max_results=settings.search_max_results,
            fetch_pages=settings.search_fetch_pages,
            timeout_seconds=settings.search_timeout_seconds,
        )
    if settings.search_provider == "google_cse":
        return GoogleCustomSearchProvider(
            api_key=settings.google_cse_api_key.get_secret_value(),
            cx=settings.google_cse_cx,
            max_results=settings.search_max_results,
            fetch_pages=settings.search_fetch_pages,
            timeout_seconds=settings.search_timeout_seconds,
        )
    return NullSearchProvider()


def _build_stt_provider(settings: Settings) -> SttProvider:
    if settings.stt_provider == "deepgram":
        return DeepgramSttProvider(
            api_key=settings.deepgram_api_key.get_secret_value(),
            model=settings.deepgram_model,
            language=settings.deepgram_language,
        )
    return NullSttProvider()


def _build_tts_provider(settings: Settings) -> TtsProvider:
    if settings.tts_provider == "azure":
        return AzureNeuralTtsProvider(
            speech_key=settings.azure_speech_key.get_secret_value(),
            region=settings.azure_speech_region,
            voice_name=settings.azure_tts_voice,
        )
    return NullTtsProvider()


def create_app(
    *,
    settings: Settings | None = None,
    llm_provider: LLMProvider | None = None,
    search_provider: SearchProvider | None = None,
    stt_provider: SttProvider | None = None,
    tts_provider: TtsProvider | None = None,
) -> FastAPI:
    """Create and wire the modular Kamla Host FastAPI application."""
    cfg = settings or get_settings()
    logging.basicConfig(
        level=getattr(logging, cfg.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )

    env_provider = EnvironmentProvider(timezone_name=cfg.timezone)
    context_mgr = ConversationContextManager(
        max_turns=cfg.context_max_turns,
        max_sessions=cfg.context_max_sessions,
    )
    diagnostics = DiagnosticsStore()

    llm = llm_provider or OllamaProvider(
        base_url=cfg.ollama_base_url,
        model=cfg.ollama_model,
        keep_alive=cfg.ollama_keep_alive,
        timeout_seconds=cfg.ollama_timeout_seconds,
        think=cfg.ollama_think,
    )
    search = search_provider or _build_search_provider(cfg)
    stt = stt_provider or _build_stt_provider(cfg)
    tts = tts_provider or _build_tts_provider(cfg)

    processor = RequestProcessor(
        environment=env_provider,
        llm=llm,
        search=search,
        tts=tts,
        context=context_mgr,
        diagnostics=diagnostics,
        dedup_cache_size=cfg.dedup_cache_size,
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if not cfg.configured_api_token:
            logger.warning(
                "KAMLA_API_TOKEN is empty! Authenticated endpoints will reject all requests."
            )
        await llm.warmup()
        yield
        await llm.close()
        await search.close()
        await stt.close()
        await tts.close()

    app = FastAPI(
        title="Kamla Debian Host",
        version="0.1.0",
        docs_url=None,
        redoc_url=None,
        lifespan=lifespan,
    )
    app.add_middleware(RequestSizeLimitMiddleware, max_bytes=cfg.max_request_bytes)

    # Override dependency so tests injecting custom Settings work cleanly
    app.dependency_overrides[get_settings] = lambda: cfg

    @app.exception_handler(Exception)
    async def safe_exception_handler(_request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled server exception: %s", exc)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "Internal Host error."},
        )

    @app.get(
        "/api/v1/health",
        response_model=HealthResponse,
        dependencies=[Depends(require_api_auth)],
    )
    async def health() -> HealthResponse:
        llm_health = await llm.check_health()
        env_snap = env_provider.snapshot(
            ollama_online=llm_health.online and llm_health.model_available,
            model_name=llm_health.model_name,
            model_loaded=llm_health.model_loaded,
        )
        return HealthResponse(
            status="ok" if (llm_health.online and llm_health.model_available) else "degraded",
            environment=env_snap,
            search_configured=search.is_configured,
            stt_provider=stt.name if stt.is_configured else "android-client",
            tts_provider=tts.name if tts.is_configured else "android-client",
            tts_voice=tts.voice,
        )

    @app.post(
        "/api/v1/query",
        response_model=QueryResponse,
        dependencies=[Depends(require_api_auth)],
    )
    async def query(req: QueryRequest) -> QueryResponse:
        if len(req.text) > cfg.max_text_chars:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Input text exceeds maximum allowed length.",
            )
        try:
            understood, answer, sources, latency = await processor.process_once(
                request_id=req.request_id,
                session_id=req.session_id,
                text=req.text,
                stt_ms=req.stt_ms,
            )
        except RuntimeError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=str(exc),
            ) from exc

        return QueryResponse(
            request_id=req.request_id,
            session_id=req.session_id,
            understood_as=understood,
            response_text=answer,
            sources=sources,
            latency=latency,
        )

    @app.post(
        "/api/v1/stt",
        response_model=SttResponse,
        dependencies=[Depends(require_api_auth)],
    )
    async def transcribe_audio(file: UploadFile = File(...)) -> SttResponse:
        audio_bytes = await file.read()
        if len(audio_bytes) > cfg.max_request_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="Audio payload exceeds maximum allowed size.",
            )
        try:
            result = await stt.transcribe(
                audio_bytes,
                content_type=file.content_type or "audio/wav",
            )
        except SttError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(exc),
            ) from exc
        return SttResponse(
            text=result.text,
            provider=result.provider,
            stt_ms=result.duration_ms,
            confidence=result.confidence,
        )

    @app.get(
        "/api/v1/diagnostics/latency",
        dependencies=[Depends(require_api_auth)],
    )
    async def latency_diagnostics(limit: int = 20) -> dict:
        clamped = max(1, min(limit, 100))
        return {
            "summary": diagnostics.summary(),
            "recent": [r.model_dump() for r in diagnostics.recent(clamped)],
        }

    @app.websocket("/ws/v1/voice")
    async def voice_websocket(websocket: WebSocket) -> None:
        if not authenticate_websocket(websocket, cfg):
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        await websocket.accept()
        session = VoiceWebSocketSession(
            websocket=websocket,
            processor=processor,
            context=context_mgr,
            max_text_chars=cfg.max_text_chars,
        )
        await session.serve()

    return app


app = create_app()

