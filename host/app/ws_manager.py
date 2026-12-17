"""Persistent WebSocket session manager with live streaming and cancellation."""

from __future__ import annotations

import asyncio
import logging
import uuid

from fastapi import WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from app.context import ConversationContextManager
from app.processor import RequestProcessor
from app.schemas import WsClientMessage

logger = logging.getLogger(__name__)


class VoiceWebSocketSession:
    """Manages a single persistent Android ↔ Debian Host WebSocket connection."""

    def __init__(
        self,
        *,
        websocket: WebSocket,
        processor: RequestProcessor,
        context: ConversationContextManager,
        max_text_chars: int = 4000,
    ) -> None:
        self._ws = websocket
        self._processor = processor
        self._context = context
        self._max_text_chars = max_text_chars
        self._send_lock = asyncio.Lock()
        self._active_task: asyncio.Task | None = None
        self._active_cancel: asyncio.Event | None = None

    async def _send_json(self, data: dict) -> None:
        async with self._send_lock:
            await self._ws.send_json(data)

    async def _cancel_active(self) -> None:
        if self._active_cancel is not None:
            self._active_cancel.set()
        if self._active_task is not None and not self._active_task.done():
            self._active_task.cancel()
            try:
                await self._active_task
            except (asyncio.CancelledError, Exception):
                pass
        self._active_task = None
        self._active_cancel = None

    async def _run_query(self, msg: WsClientMessage, cancel_event: asyncio.Event) -> None:
        request_id = msg.request_id or str(uuid.uuid4())
        text = (msg.text or "").strip()
        if not text or len(text) > self._max_text_chars:
            await self._send_json(
                {
                    "type": "error",
                    "request_id": request_id,
                    "code": "invalid_input",
                    "message": "Text must be non-empty and within the configured length limit.",
                }
            )
            return

        try:
            async for event in self._processor.process_stream(
                request_id=request_id,
                session_id=msg.session_id,
                text=text,
                want_audio=msg.want_audio,
                stt_ms=msg.stt_ms,
                cancel_event=cancel_event,
            ):
                await self._send_json(event.to_json_dict())
        except asyncio.CancelledError:
            await self._send_json({"type": "cancelled", "request_id": request_id})
        except WebSocketDisconnect:
            logger.info("WebSocket disconnected while streaming request %s", request_id)

    async def serve(self) -> None:
        """Main receive loop for the persistent WebSocket connection."""
        await self._send_json({"type": "connected", "message": "Kamla Host ready."})
        try:
            while True:
                raw = await self._ws.receive_json()
                try:
                    msg = WsClientMessage.model_validate(raw)
                except ValidationError:
                    await self._send_json(
                        {
                            "type": "error",
                            "code": "invalid_frame",
                            "message": "Malformed WebSocket message.",
                        }
                    )
                    continue

                if msg.type == "ping":
                    await self._send_json({"type": "pong"})
                elif msg.type == "reset_context":
                    self._context.reset(msg.session_id)
                    await self._send_json(
                        {"type": "context_reset", "session_id": msg.session_id}
                    )
                elif msg.type == "cancel":
                    await self._cancel_active()
                    await self._send_json(
                        {"type": "cancelled", "request_id": msg.request_id}
                    )
                elif msg.type == "query":
                    # Interrupt any previous spoken response cleanly before starting the new turn
                    await self._cancel_active()
                    cancel_event = asyncio.Event()
                    self._active_cancel = cancel_event
                    self._active_task = asyncio.create_task(
                        self._run_query(msg, cancel_event)
                    )
        except WebSocketDisconnect:
            logger.info("Android client disconnected from voice WebSocket")
        finally:
            await self._cancel_active()

