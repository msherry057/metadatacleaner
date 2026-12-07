"""Health liveness and readiness endpoints for service and dependency monitoring."""

from datetime import datetime, timezone
from pathlib import Path
import tempfile
from typing import Literal

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings, get_settings
from app.services.exiftool_runner import ExifToolError, resolve_exiftool_executable

router = APIRouter(tags=["Health"])

CheckState = Literal["ok", "unavailable", "misconfigured"]


class HealthResponse(BaseModel):
    """Lightweight process liveness response (no external subprocess or I/O probes)."""

    status: Literal["ok"]
    service: str
    version: str
    environment: str
    timestamp: datetime


class ReadinessChecks(BaseModel):
    """Dependency readiness signals without exposing paths, secrets, or env internals."""

    temp_storage: CheckState
    exiftool: CheckState
    pdf_engine: CheckState
    docx_engine: CheckState
    report_engine: CheckState
    c2pa_engine: CheckState


class ReadinessResponse(BaseModel):
    """Structured readiness response for orchestrator and load-balancer probes."""

    status: Literal["ready", "not_ready"]
    service: str
    version: str
    checks: ReadinessChecks
    timestamp: datetime


def evaluate_readiness(settings: Settings) -> tuple[bool, ReadinessChecks]:
    """Run fast dependency and temporary workspace checks without leaking host paths."""
    temp_status: CheckState = "unavailable"
    try:
        with tempfile.TemporaryDirectory(prefix="mrl-ready-"):
            temp_status = "ok"
    except OSError:
        temp_status = "unavailable"

    exiftool_status: CheckState = "unavailable"
    try:
        resolve_exiftool_executable(settings)
        exiftool_status = "ok"
    except ExifToolError:
        exiftool_status = "unavailable"

    pdf_status: CheckState = "unavailable"
    try:
        import pikepdf  # noqa: F401
        pdf_status = "ok"
    except Exception:  # noqa: BLE001
        pdf_status = "unavailable"

    docx_status: CheckState = "unavailable"
    try:
        import zipfile  # noqa: F401
        import defusedxml.ElementTree  # noqa: F401
        docx_status = "ok"
    except Exception:  # noqa: BLE001
        docx_status = "unavailable"

    report_status: CheckState = "unavailable"
    try:
        import reportlab  # noqa: F401
        report_status = "ok"
    except Exception:  # noqa: BLE001
        report_status = "unavailable"

    c2pa_status: CheckState = "unavailable"
    try:
        import c2pa  # noqa: F401
        if settings.c2pa_trust_anchors_path:
            anchor_path = Path(settings.c2pa_trust_anchors_path)
            if not anchor_path.is_file():
                c2pa_status = "misconfigured"
            else:
                # Verify readability without surfacing file paths or content.
                with anchor_path.open("rb") as fh:
                    fh.read(1)
                c2pa_status = "ok"
        else:
            c2pa_status = "ok"
    except OSError:
        c2pa_status = "misconfigured"
    except Exception:  # noqa: BLE001
        c2pa_status = "unavailable"

    checks = ReadinessChecks(
        temp_storage=temp_status,
        exiftool=exiftool_status,
        pdf_engine=pdf_status,
        docx_engine=docx_status,
        report_engine=report_status,
        c2pa_engine=c2pa_status,
    )

    is_ready = (
        temp_status == "ok"
        and exiftool_status == "ok"
        and pdf_status == "ok"
        and docx_status == "ok"
        and report_status == "ok"
        and c2pa_status != "misconfigured"
    )
    return is_ready, checks


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Service liveness check",
    description="Returns fast non-blocking process liveness without revealing secrets or host paths.",
)
def read_health(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Return lightweight backend liveness status."""
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
        timestamp=datetime.now(timezone.utc),
    )


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    responses={503: {"model": ReadinessResponse, "description": "Required dependencies not ready"}},
    summary="Service readiness check",
    description="Checks temporary workspace writability and required metadata/document engines without exposing paths or secrets.",
)
async def read_readiness(settings: Settings = Depends(get_settings)) -> JSONResponse:
    """Return application readiness for orchestration and monitoring probes."""
    is_ready, checks = await run_in_threadpool(evaluate_readiness, settings)
    payload = ReadinessResponse(
        status="ready" if is_ready else "not_ready",
        service=settings.app_name,
        version=settings.app_version,
        checks=checks,
        timestamp=datetime.now(timezone.utc),
    )
    return JSONResponse(
        status_code=200 if is_ready else 503,
        content=payload.model_dump(mode="json"),
        headers={"Cache-Control": "no-store"},
    )
