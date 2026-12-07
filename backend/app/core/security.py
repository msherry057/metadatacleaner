"""Process-local ASGI request-size, rate-limiting, security-header, and concurrency guards.

Note: Rate limiting and processing concurrency controls implemented here operate in memory
per worker process. Multi-worker or distributed deployments require external reverse-proxy
rate limits (e.g., Nginx/Envoy) and a shared artifact store.
"""

import asyncio
from collections import deque
from collections.abc import AsyncIterator
import json
import logging
import threading
import time
from typing import Any
import weakref

from fastapi import Depends, HTTPException, Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import Settings, get_settings
from app.core.logging import ERROR_LOGGER_NAME, request_id_context


class RequestBodyTooLargeError(Exception):
    """Raised during ASGI stream reading when request body exceeds configured ceiling."""

    def __init__(self, *, received_bytes: int, max_bytes: int) -> None:
        self.received_bytes = received_bytes
        self.max_bytes = max_bytes
        super().__init__(
            f"Request payload ({received_bytes} bytes) exceeds maximum limit of {max_bytes} bytes."
        )


def _json_error_bytes(
    *,
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
) -> bytes:
    payload: dict[str, Any] = {"detail": {"code": code, "message": message}}
    if details:
        payload["detail"]["details"] = details
    return json.dumps(payload).encode("utf-8")


async def _send_json_response(
    send: Send,
    *,
    status_code: int,
    body: bytes,
    extra_headers: list[tuple[bytes, bytes]] | None = None,
) -> None:
    headers: list[tuple[bytes, bytes]] = [
        (b"content-type", b"application/json"),
        (b"content-length", str(len(body)).encode("ascii")),
        (b"cache-control", b"no-store"),
        (b"x-content-type-options", b"nosniff"),
    ]
    if extra_headers:
        headers.extend(extra_headers)
    await send(
        {
            "type": "http.response.start",
            "status": status_code,
            "headers": headers,
        }
    )
    await send(
        {
            "type": "http.response.body",
            "body": body,
            "more_body": False,
        }
    )


class SecurityHeadersMiddleware:
    """Pure ASGI middleware adding baseline HTTP security headers without buffering bodies."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                raw_headers = list(message.get("headers", []))
                existing = {k.lower() for k, _ in raw_headers}
                if b"x-content-type-options" not in existing:
                    raw_headers.append((b"x-content-type-options", b"nosniff"))
                if b"x-frame-options" not in existing:
                    raw_headers.append((b"x-frame-options", b"DENY"))
                if b"referrer-policy" not in existing:
                    raw_headers.append(
                        (b"referrer-policy", b"strict-origin-when-cross-origin")
                    )
                message = {**message, "headers": raw_headers}
            await send(message)

        await self.app(scope, receive, send_with_headers)


class RequestSizeLimitMiddleware:
    """Pure ASGI request-body size cap enforced before multipart spooling or JSON parsing."""

    def __init__(self, app: ASGIApp, *, settings: Settings) -> None:
        self.app = app
        self.settings = settings

    def _resolve_max_bytes(self, path: str) -> int:
        prefix = self.settings.api_v1_prefix
        if path == f"{prefix}/reports/export":
            return self.settings.max_report_request_bytes
        if path.startswith(f"{prefix}/compare/"):
            return (
                self.settings.max_upload_size_bytes * 2
                + self.settings.max_multipart_overhead_bytes * 2
            )
        return self.settings.max_upload_size_bytes + self.settings.max_multipart_overhead_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        method = scope.get("method", "GET").upper()
        if method not in ("POST", "PUT", "PATCH"):
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        max_bytes = self._resolve_max_bytes(path)

        content_length_raw: bytes | None = None
        for key, value in scope.get("headers", ()):
            if key.lower() == b"content-length":
                content_length_raw = value
                break

        if content_length_raw is not None:
            try:
                content_length = int(content_length_raw.decode("ascii").strip())
            except ValueError:
                body = _json_error_bytes(
                    code="INVALID_CONTENT_LENGTH",
                    message="Invalid Content-Length header.",
                )
                await _send_json_response(send, status_code=400, body=body)
                return

            if content_length > max_bytes:
                body = _json_error_bytes(
                    code="PAYLOAD_TOO_LARGE",
                    message=(
                        f"Request payload ({content_length} bytes) exceeds maximum limit "
                        f"of {max_bytes} bytes."
                    ),
                    details={
                        "size_bytes": content_length,
                        "max_request_bytes": max_bytes,
                    },
                )
                await _send_json_response(send, status_code=413, body=body)
                return

        total_received = 0
        response_started = False
        overflow_exc: RequestBodyTooLargeError | None = None

        async def bounded_receive() -> Message:
            nonlocal total_received, overflow_exc
            message = await receive()
            if message["type"] == "http.request":
                chunk = message.get("body", b"")
                total_received += len(chunk)
                if total_received > max_bytes:
                    overflow_exc = RequestBodyTooLargeError(
                        received_bytes=total_received,
                        max_bytes=max_bytes,
                    )
                    raise overflow_exc
            return message

        async def tracked_send(message: Message) -> None:
            nonlocal response_started
            if overflow_exc is not None:
                # Suppress inner 400/500 responses produced after body reading aborted on size overflow.
                return
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, bounded_receive, tracked_send)
        except RequestBodyTooLargeError as exc:
            if overflow_exc is None:
                overflow_exc = exc

        if overflow_exc is not None and not response_started:
            body = _json_error_bytes(
                code="PAYLOAD_TOO_LARGE",
                message=str(overflow_exc),
                details={
                    "size_bytes": overflow_exc.received_bytes,
                    "max_request_bytes": overflow_exc.max_bytes,
                },
            )
            await _send_json_response(send, status_code=413, body=body)


class ProcessLocalRateLimiter:
    """Thread-safe sliding-window per-IP rate limiter scoped to one worker process."""

    def __init__(self, *, max_requests: int, window_seconds: int, max_clients: int = 4096) -> None:
        self._max_requests = max_requests
        self._window_seconds = float(window_seconds)
        self._max_clients = max_clients
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = {}

    def check(self, client_key: str) -> tuple[bool, int]:
        """Record a request if under limit; returns (allowed, retry_after_seconds)."""
        now = time.monotonic()
        cutoff = now - self._window_seconds

        with self._lock:
            if len(self._buckets) >= self._max_clients and client_key not in self._buckets:
                stale_keys = [
                    k for k, q in self._buckets.items() if not q or q[-1] <= cutoff
                ]
                for k in stale_keys:
                    del self._buckets[k]
                if len(self._buckets) >= self._max_clients:
                    oldest_key = next(iter(self._buckets))
                    del self._buckets[oldest_key]

            bucket = self._buckets.setdefault(client_key, deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= self._max_requests:
                retry_after = max(1, int(bucket[0] + self._window_seconds - now) + 1)
                return False, retry_after

            bucket.append(now)
            return True, 0


class RateLimitMiddleware:
    """Process-local sliding-window rate limiter exempting health and readiness endpoints."""

    def __init__(self, app: ASGIApp, *, settings: Settings) -> None:
        self.app = app
        self.settings = settings
        self.limiter = ProcessLocalRateLimiter(
            max_requests=settings.rate_limit_requests,
            window_seconds=settings.rate_limit_window_seconds,
        )
        prefix = settings.api_v1_prefix
        self._exempt_paths = frozenset(
            {"/health", f"{prefix}/health", "/ready", f"{prefix}/ready"}
        )

    def _resolve_client_key(self, scope: Scope) -> str:
        client = scope.get("client")
        direct_ip = client[0] if client and client[0] else "unknown"
        if not self.settings.trust_proxy_headers:
            return direct_ip

        for key, value in scope.get("headers", ()):
            if key.lower() == b"x-forwarded-for":
                decoded = value.decode("ascii", errors="ignore")
                parts = [part.strip() for part in decoded.split(",") if part.strip()]
                if parts:
                    # Take the client IP appended closest to our trusted reverse proxy.
                    return parts[-1][:64]
                break
        return direct_ip

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not self.settings.rate_limit_enabled:
            await self.app(scope, receive, send)
            return

        method = scope.get("method", "GET").upper()
        path = scope.get("path", "")
        if method == "OPTIONS" or path in self._exempt_paths:
            await self.app(scope, receive, send)
            return

        client_key = self._resolve_client_key(scope)
        allowed, retry_after = self.limiter.check(client_key)
        if not allowed:
            body = _json_error_bytes(
                code="RATE_LIMIT_EXCEEDED",
                message=(
                    f"Rate limit exceeded for this worker process ({self.settings.rate_limit_requests} "
                    f"requests per {self.settings.rate_limit_window_seconds}s). Retry later."
                ),
                details={"retry_after_seconds": retry_after, "scope": "process_local"},
            )
            await _send_json_response(
                send,
                status_code=429,
                body=body,
                extra_headers=[(b"retry-after", str(retry_after).encode("ascii"))],
            )
            return

        await self.app(scope, receive, send)


class ProcessingConcurrencyLimiter:
    """Process-local per-event-loop bounded semaphore guarding expensive operations."""

    def __init__(self, *, max_concurrent: int, acquire_timeout_seconds: float) -> None:
        self._max_concurrent = max_concurrent
        self._acquire_timeout_seconds = acquire_timeout_seconds
        self._semaphores: weakref.WeakKeyDictionary[
            asyncio.AbstractEventLoop, asyncio.Semaphore
        ] = weakref.WeakKeyDictionary()

    def _get_semaphore(self) -> asyncio.Semaphore:
        loop = asyncio.get_running_loop()
        sem = self._semaphores.get(loop)
        if sem is None:
            sem = asyncio.Semaphore(self._max_concurrent)
            self._semaphores[loop] = sem
        return sem

    async def acquire(self) -> asyncio.Semaphore:
        sem = self._get_semaphore()
        try:
            await asyncio.wait_for(
                sem.acquire(),
                timeout=self._acquire_timeout_seconds,
            )
        except TimeoutError as exc:
            raise HTTPException(
                status_code=503,
                detail={
                    "code": "SERVER_BUSY",
                    "message": (
                        "Server processing capacity is currently busy. "
                        "Retry shortly."
                    ),
                    "details": {
                        "max_concurrent_processing": self._max_concurrent,
                        "scope": "process_local",
                    },
                },
                headers={"Retry-After": "2", "Cache-Control": "no-store"},
            ) from exc
        return sem


def create_processing_limiter(settings: Settings) -> ProcessingConcurrencyLimiter:
    """Construct a concurrency limiter configured from Settings."""
    return ProcessingConcurrencyLimiter(
        max_concurrent=settings.max_concurrent_processing,
        acquire_timeout_seconds=settings.processing_acquire_timeout_seconds,
    )


async def acquire_processing_slot(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> AsyncIterator[None]:
    """FastAPI dependency bounding concurrent CPU/subprocess work per worker process."""
    limiter: ProcessingConcurrencyLimiter | None = getattr(
        request.app.state, "processing_limiter", None
    )
    if limiter is None:
        limiter = create_processing_limiter(settings)
        request.app.state.processing_limiter = limiter

    sem = await limiter.acquire()
    try:
        yield
    finally:
        sem.release()


async def request_body_too_large_handler(
    _request: Request, exc: RequestBodyTooLargeError
) -> JSONResponse:
    """Translate RequestBodyTooLargeError raised inside routing into HTTP 413."""
    return JSONResponse(
        status_code=413,
        content={
            "detail": {
                "code": "PAYLOAD_TOO_LARGE",
                "message": str(exc),
                "details": {
                    "size_bytes": exc.received_bytes,
                    "max_request_bytes": exc.max_bytes,
                },
            }
        },
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )


async def unhandled_exception_handler(
    request: Request, exc: Exception
) -> JSONResponse:
    """Log unexpected internal failures safely and return a generic HTTP 500 JSON error."""
    request_id = getattr(request.state, "request_id", None) or request_id_context.get()
    route = request.scope.get("route")
    route_path = getattr(route, "path", None) or request.url.path
    error_logger = logging.getLogger(ERROR_LOGGER_NAME)
    error_logger.exception(
        "Unhandled exception on %s %s (%s)",
        request.method,
        route_path,
        type(exc).__name__,
        extra={
            "request_id": request_id,
            "event": "unhandled_exception",
            "method": request.method,
            "route": route_path,
            "status_code": 500,
            "error_type": type(exc).__name__,
        },
    )

    detail: dict[str, Any] = {
        "code": "INTERNAL_SERVER_ERROR",
        "message": "An unexpected internal error occurred.",
    }
    if request_id:
        detail["request_id"] = request_id

    headers = {
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
    }
    if request_id:
        headers["X-Request-ID"] = str(request_id)

    return JSONResponse(status_code=500, content={"detail": detail}, headers=headers)
