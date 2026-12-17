"""Authentication, request size limiting, and safe error handling."""

from __future__ import annotations

import secrets
from collections.abc import Callable

from fastapi import Depends, Header, HTTPException, Request, WebSocket, status
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse, Response

from app.config import Settings, get_settings


def verify_token_value(provided: str | None, expected: str) -> bool:
    """Constant-time token comparison. Rejects empty or unconfigured tokens."""
    if not expected or not provided:
        return False
    return secrets.compare_digest(provided.strip(), expected)


async def require_api_auth(
    authorization: str | None = Header(default=None),
    x_api_token: str | None = Header(default=None),
    settings: Settings = Depends(get_settings),
) -> None:
    """FastAPI dependency protecting REST endpoints via Bearer or X-API-Token header."""
    expected = settings.configured_api_token
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Host authentication is not configured.",
        )

    token: str | None = x_api_token
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()

    if not verify_token_value(token, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing authentication token.",
        )


def authenticate_websocket(websocket: WebSocket, settings: Settings) -> bool:
    """Authenticate WebSocket via Authorization header, X-API-Token, or ?token= query."""
    expected = settings.configured_api_token
    if not expected:
        return False

    auth_header = websocket.headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        if verify_token_value(auth_header[7:], expected):
            return True

    if verify_token_value(websocket.headers.get("x-api-token"), expected):
        return True

    if verify_token_value(websocket.query_params.get("token"), expected):
        return True

    return False


class RequestSizeLimitMiddleware(BaseHTTPMiddleware):
    """Reject HTTP bodies exceeding configured max_request_bytes."""

    def __init__(self, app, max_bytes: int) -> None:
        super().__init__(app)
        self.max_bytes = max_bytes

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        content_length = request.headers.get("content-length")
        if content_length is not None:
            try:
                if int(content_length) > self.max_bytes:
                    return JSONResponse(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        content={"detail": "Request payload exceeds maximum allowed size."},
                    )
            except ValueError:
                return JSONResponse(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    content={"detail": "Invalid Content-Length header."},
                )
        return await call_next(request)
