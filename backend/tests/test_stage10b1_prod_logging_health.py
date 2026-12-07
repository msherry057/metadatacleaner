"""Stage 10B-1 tests: production config, structured logging, request IDs, readiness, and safe errors."""

from io import StringIO
import json
import logging
from pathlib import Path
import shutil

from fastapi.testclient import TestClient
import pytest

from app.core.config import Settings
from app.core.logging import APP_LOGGER_NAME
from app.main import create_app


def _find_exiftool_if_present() -> str | None:
    """Locate ExifTool from default Settings/.env or system PATH if installed."""
    default_cfg = Settings()
    if default_cfg.exiftool_path and Path(default_cfg.exiftool_path).is_file():
        return default_cfg.exiftool_path
    return shutil.which("exiftool") or shutil.which("exiftool.exe")


def _attach_memory_log_capture(app_settings: Settings) -> tuple[StringIO, logging.Handler]:
    """Attach a capture handler using the active app logger formatter without modifying propagation."""
    logger = logging.getLogger(APP_LOGGER_NAME)
    stream = StringIO()
    mem_handler = logging.StreamHandler(stream)
    if logger.handlers:
        mem_handler.setFormatter(logger.handlers[0].formatter)
        for flt in logger.handlers[0].filters:
            mem_handler.addFilter(flt)
    mem_handler.setLevel(getattr(logging, app_settings.log_level, logging.INFO))
    logger.addHandler(mem_handler)
    return stream, mem_handler


# ---------------------------------------------------------------------------
# 1. Production Configuration & TrustedHost Tests
# ---------------------------------------------------------------------------


def test_production_requires_explicit_cors_and_trusted_hosts() -> None:
    with pytest.raises(ValueError, match="CORS_ORIGINS"):
        Settings(_env_file=None, environment="production")

    with pytest.raises(ValueError, match="TRUSTED_HOSTS"):
        Settings(
            _env_file=None,
            environment="production",
            cors_origins="https://app.example.com",
        )

    with pytest.raises(ValueError, match="Wildcard"):
        Settings(
            _env_file=None,
            environment="production",
            cors_origins="https://app.example.com",
            trusted_hosts="*",
        )


def test_production_settings_disable_docs_and_enforce_trusted_hosts() -> None:
    prod_settings = Settings(
        _env_file=None,
        environment="production",
        cors_origins="https://app.example.com",
        trusted_hosts="api.example.com",
        log_format="auto",
    )
    assert prod_settings.resolved_log_format == "json"

    app = create_app(settings=prod_settings)
    client = TestClient(app, base_url="https://api.example.com")

    assert client.get("/docs").status_code == 404
    assert client.get("/redoc").status_code == 404
    assert client.get("/openapi.json").status_code == 404

    ok_resp = client.get("/api/v1/health")
    assert ok_resp.status_code == 200

    bad_host_resp = client.get("/api/v1/health", headers={"Host": "evil.attacker.test"})
    assert bad_host_resp.status_code == 400


# ---------------------------------------------------------------------------
# 2. Structured Logging, Request IDs & Sensitive Data Redaction
# ---------------------------------------------------------------------------


def test_structured_json_logging_request_id_and_no_duplicates() -> None:
    settings = Settings(
        _env_file=None,
        environment="production",
        cors_origins="https://app.example.com",
        trusted_hosts="api.example.com",
        log_level="INFO",
        log_format="json",
    )
    # Call create_app multiple times to ensure handlers never stack/duplicate.
    create_app(settings=settings)
    app = create_app(settings=settings)
    app_logger = logging.getLogger(APP_LOGGER_NAME)
    assert len(app_logger.handlers) == 1
    assert app_logger.propagate is False

    stream, mem_handler = _attach_memory_log_capture(settings)
    try:
        client = TestClient(app, base_url="https://api.example.com")

        # Valid caller X-Request-ID should propagate cleanly.
        r1 = client.get("/api/v1/health", headers={"X-Request-ID": "req-trace-12345"})
        assert r1.status_code == 200
        assert r1.headers.get("x-request-id") == "req-trace-12345"

        # Invalid/CRLF X-Request-ID should be discarded in favor of generated UUID hex.
        r2 = client.get("/api/v1/health", headers={"X-Request-ID": "bad id!$$"})
        assert r2.status_code == 200
        gen_id = r2.headers.get("x-request-id")
        assert gen_id and gen_id != "bad id!$$" and len(gen_id) == 32

        # Download route must log the parameterized template, NOT the raw download token.
        r3 = client.get("/api/v1/clean/download/super-secret-token-value")
        assert r3.status_code == 404
    finally:
        app_logger.removeHandler(mem_handler)

    lines = [json.loads(line) for line in stream.getvalue().strip().splitlines() if line.strip()]
    assert len(lines) == 3

    assert lines[0]["event"] == "http_request"
    assert lines[0]["method"] == "GET"
    assert lines[0]["route"] == "/api/v1/health"
    assert lines[0]["status_code"] == 200
    assert lines[0]["request_id"] == "req-trace-12345"
    assert isinstance(lines[0]["duration_ms"], (int, float))

    assert lines[1]["request_id"] == gen_id

    assert lines[2]["route"] == "/api/v1/clean/download/{token}"
    assert "super-secret-token-value" not in stream.getvalue()


def test_logs_never_record_uploaded_file_bytes_or_metadata() -> None:
    settings = Settings(
        _env_file=None,
        environment="production",
        cors_origins="https://app.example.com",
        trusted_hosts="api.example.com",
        log_level="INFO",
        log_format="json",
    )
    app = create_app(settings=settings)
    app_logger = logging.getLogger(APP_LOGGER_NAME)
    stream, mem_handler = _attach_memory_log_capture(settings)
    secret_payload = b"CONFIDENTIAL_USER_UPLOAD_CONTENT_998877"
    try:
        client = TestClient(app, base_url="https://api.example.com")
        resp = client.post(
            "/api/v1/inspect/pdf",
            files={"file": ("private_contract.pdf", secret_payload, "application/pdf")},
        )
        assert resp.status_code == 415
    finally:
        app_logger.removeHandler(mem_handler)

    raw_logs = stream.getvalue()
    assert "CONFIDENTIAL_USER_UPLOAD_CONTENT_998877" not in raw_logs
    assert "private_contract.pdf" not in raw_logs
    assert "/api/v1/inspect/pdf" in raw_logs


# ---------------------------------------------------------------------------
# 3. Health Liveness vs Readiness Probes & Rate-Limit Exemption
# ---------------------------------------------------------------------------


def test_readiness_degrades_gracefully_when_exiftool_missing_without_leaking_paths() -> None:
    missing_path = "Z:\\secret_internal_dir\\nonexistent_exiftool.exe"
    settings = Settings(
        _env_file=None,
        environment="development",
        exiftool_path=missing_path,
        rate_limit_enabled=True,
        rate_limit_requests=1,
        rate_limit_window_seconds=60,
    )
    app = create_app(settings=settings)
    client = TestClient(app)

    # Liveness probe stays 200 even when external ExifTool dependency is missing.
    liveness = client.get("/health")
    assert liveness.status_code == 200
    assert liveness.json()["status"] == "ok"

    # Readiness probes must return 503 with safe status labels and no leaked filesystem path.
    for path in ("/ready", "/api/v1/ready"):
        ready_resp = client.get(path)
        assert ready_resp.status_code == 503
        body = ready_resp.json()
        assert body["status"] == "not_ready"
        assert body["checks"]["exiftool"] == "unavailable"
        assert body["checks"]["temp_storage"] == "ok"
        assert body["checks"]["pdf_engine"] == "ok"
        assert body["checks"]["docx_engine"] == "ok"
        assert body["checks"]["report_engine"] == "ok"
        assert "secret_internal_dir" not in ready_resp.text
        assert missing_path not in ready_resp.text


def test_readiness_returns_200_when_dependencies_available() -> None:
    exiftool_bin = _find_exiftool_if_present()
    if not exiftool_bin:
        pytest.skip("ExifTool binary is not installed in this environment.")

    settings = Settings(
        _env_file=None,
        environment="production",
        cors_origins="https://app.example.com",
        trusted_hosts="api.example.com",
        exiftool_path=exiftool_bin,
    )
    app = create_app(settings=settings)
    client = TestClient(app, base_url="https://api.example.com")

    for path in ("/ready", "/api/v1/ready"):
        resp = client.get(path)
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "ready"
        assert body["checks"]["temp_storage"] == "ok"
        assert body["checks"]["exiftool"] == "ok"
        assert body["checks"]["pdf_engine"] == "ok"
        assert body["checks"]["docx_engine"] == "ok"
        assert body["checks"]["report_engine"] == "ok"
        assert exiftool_bin not in resp.text


# ---------------------------------------------------------------------------
# 4. Safe Production Exception Handling
# ---------------------------------------------------------------------------


def test_unhandled_exception_returns_safe_500_without_stack_trace_or_paths() -> None:
    settings = Settings(
        _env_file=None,
        environment="production",
        cors_origins="https://app.example.com",
        trusted_hosts="api.example.com",
        log_format="json",
    )
    app = create_app(settings=settings)

    @app.get("/api/v1/_test_crash")
    def crash_route() -> None:
        raise RuntimeError(r"Sensitive internal failure at D:\PrivateKeys\prod.pem")

    app_logger = logging.getLogger(APP_LOGGER_NAME)
    stream, mem_handler = _attach_memory_log_capture(settings)
    try:
        client = TestClient(
            app,
            base_url="https://api.example.com",
            raise_server_exceptions=False,
        )
        resp = client.get(
            "/api/v1/_test_crash",
            headers={"X-Request-ID": "crash-trace-9999"},
        )
    finally:
        app_logger.removeHandler(mem_handler)

    assert resp.status_code == 500
    assert resp.headers.get("x-request-id") == "crash-trace-9999"
    assert resp.headers.get("cache-control") == "no-store"
    assert resp.headers.get("x-content-type-options") == "nosniff"

    payload = resp.json()
    assert payload["detail"]["code"] == "INTERNAL_SERVER_ERROR"
    assert payload["detail"]["message"] == "An unexpected internal error occurred."
    assert payload["detail"]["request_id"] == "crash-trace-9999"
    assert "PrivateKeys" not in resp.text
    assert "RuntimeError" not in resp.text
    assert "Traceback" not in resp.text

    log_records = [json.loads(line) for line in stream.getvalue().strip().splitlines() if line.strip()]
    error_logs = [entry for entry in log_records if entry.get("event") == "unhandled_exception"]
    assert len(error_logs) == 1
    assert error_logs[0]["request_id"] == "crash-trace-9999"
    assert error_logs[0]["error_type"] == "RuntimeError"
    assert error_logs[0]["status_code"] == 500
    assert "RuntimeError" in error_logs[0]["traceback"]
