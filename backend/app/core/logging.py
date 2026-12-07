"""Structured application logging and HTTP request-ID tracing middleware."""

from contextvars import ContextVar
from datetime import datetime, timezone
import json
import logging
import re
import sys
import time
from typing import Any
import uuid

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import Settings

APP_LOGGER_NAME = "metadataremoverlab"
REQUEST_LOGGER_NAME = "metadataremoverlab.request"
ERROR_LOGGER_NAME = "metadataremoverlab.error"

_SAFE_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{8,64}$")
_PATH_REDACTION_RE = re.compile(
    r"(?:[A-Za-z]:\\[^\s'\"]+|/(?:tmp|var|home|Users|mnt|app|etc|usr)/[^\s'\"]+)"
)

request_id_context: ContextVar[str | None] = ContextVar("mrl_request_id", default=None)


def sanitize_log_text(text: str, *, max_length: int = 300) -> str:
    """Strip filesystem path segments and control characters from log messages."""
    cleaned = re.sub(r"[\r\n\t]+", " ", text)
    cleaned = _PATH_REDACTION_RE.sub("<path-redacted>", cleaned).strip()
    if len(cleaned) > max_length:
        return f"{cleaned[:max_length]}..."
    return cleaned


def resolve_or_create_request_id(raw_header_value: str | None) -> str:
    """Keep valid caller X-Request-ID or generate a fresh hex UUID4 token."""
    if raw_header_value:
        candidate = raw_header_value.strip()
        if _SAFE_REQUEST_ID_RE.fullmatch(candidate):
            return candidate
    return uuid.uuid4().hex


class RequestContextFilter(logging.Filter):
    """Attach the active request_id to every log record emitted during a request."""

    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "request_id") or record.request_id is None:
            record.request_id = request_id_context.get()
        return True


class StructuredJsonFormatter(logging.Formatter):
    """Emit single-line JSON log entries safe for log aggregation."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": sanitize_log_text(record.getMessage()),
        }
        request_id = getattr(record, "request_id", None)
        if request_id:
            payload["request_id"] = request_id

        for key in ("event", "method", "route", "status_code", "duration_ms", "error_type"):
            val = getattr(record, key, None)
            if val is not None:
                payload[key] = val

        if record.exc_info:
            exc_type = record.exc_info[0].__name__ if record.exc_info[0] else "Exception"
            payload["error_type"] = payload.get("error_type") or exc_type
            # Include traceback in internal logs (stdout/stderr) while omitting any file payloads.
            payload["traceback"] = self.formatException(record.exc_info)

        return json.dumps(payload, ensure_ascii=True, separators=(",", ":"))


class DevelopmentTextFormatter(logging.Formatter):
    """Readable single-line formatter for local development."""

    def format(self, record: logging.LogRecord) -> str:
        ts = datetime.fromtimestamp(record.created, tz=timezone.utc).strftime("%H:%M:%S.%f")[:-3]
        request_id = getattr(record, "request_id", None) or "-"
        base = f"{ts} [{record.levelname}] [{request_id}] {record.name}: {sanitize_log_text(record.getMessage())}"
        if record.exc_info:
            return f"{base}\n{self.formatException(record.exc_info)}"
        return base


def configure_logging(settings: Settings) -> logging.Logger:
    """Configure root application logger without stacking duplicate handlers."""
    app_logger = logging.getLogger(APP_LOGGER_NAME)
    level = getattr(logging, settings.log_level, logging.INFO)
    app_logger.setLevel(level)
    app_logger.propagate = False

    # Replace existing handlers cleanly so repeated create_app() calls do not duplicate logs.
    for existing in list(app_logger.handlers):
        app_logger.removeHandler(existing)

    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(level)
    handler.addFilter(RequestContextFilter())

    if settings.resolved_log_format == "json":
        handler.setFormatter(StructuredJsonFormatter())
    else:
        handler.setFormatter(DevelopmentTextFormatter())

    app_logger.addHandler(handler)
    return app_logger


class RequestLoggingMiddleware:
    """Pure ASGI middleware assigning X-Request-ID and logging request timing/status safely."""

    def __init__(self, app: ASGIApp, *, api_v1_prefix: str = "/api/v1") -> None:
        self.app = app
        self._api_v1_prefix = api_v1_prefix.rstrip("/")
        self._logger = logging.getLogger(REQUEST_LOGGER_NAME)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        incoming_request_id: str | None = None
        for key, value in scope.get("headers", ()):
            if key.lower() == b"x-request-id":
                try:
                    incoming_request_id = value.decode("ascii", errors="ignore")
                except Exception:  # noqa: BLE001
                    incoming_request_id = None
                break

        request_id = resolve_or_create_request_id(incoming_request_id)
        scope.setdefault("state", {})["request_id"] = request_id
        token = request_id_context.set(request_id)

        method = str(scope.get("method", "GET")).upper()
        fallback_path = str(scope.get("path", "/"))
        status_code = 500
        started = time.perf_counter()

        async def send_with_request_id(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message.get("status", 500))
                headers = list(message.get("headers", []))
                existing = {k.lower() for k, _ in headers}
                if b"x-request-id" not in existing:
                    headers.append((b"x-request-id", request_id.encode("ascii")))
                message = {**message, "headers": headers}
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            duration_ms = round((time.perf_counter() - started) * 1000.0, 2)
            matched_route = scope.get("route")
            # Prefer parameterized route template (e.g. /api/v1/clean/download/{token}) over raw path with token.
            route_path = getattr(matched_route, "path", None)
            if isinstance(route_path, str) and route_path:
                prefix = self._api_v1_prefix
                if (
                    prefix
                    and fallback_path.startswith(f"{prefix}/")
                    and not route_path.startswith(f"{prefix}/")
                    and route_path != prefix
                ):
                    logged_route = f"{prefix}{route_path}"
                else:
                    logged_route = route_path
            else:
                logged_route = fallback_path[:200]

            self._logger.info(
                "%s %s -> %s (%.2fms)",
                method,
                logged_route,
                status_code,
                duration_ms,
                extra={
                    "request_id": request_id,
                    "event": "http_request",
                    "method": method,
                    "route": logged_route,
                    "status_code": status_code,
                    "duration_ms": duration_ms,
                },
            )
            request_id_context.reset(token)
