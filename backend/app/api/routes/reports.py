"""Archival PDF, JSON, and CSV report export endpoint."""

import base64
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from app.core.security import acquire_processing_slot
from app.schemas.reports import ReportExportRequest
from app.services.report_generator import ReportValidationError, generate_report

router = APIRouter(prefix="/reports", tags=["Reports"])


class ReportExportBase64Response(BaseModel):
    """Base64-wrapped JSON report payload for browser-safe binary retrieval."""

    filename: str
    media_type: str
    content_base64: str


def _build_content_disposition(filename: str) -> str:
    ascii_fallback = (
        filename.encode("ascii", errors="ignore")
        .decode("ascii")
        .replace('"', "")
        .replace("\\", "")
        .strip()
        or "report"
    )
    utf8_encoded = quote(filename, safe="")
    return f"attachment; filename=\"{ascii_fallback}\"; filename*=UTF-8''{utf8_encoded}"


@router.post(
    "/export",
    responses={
        200: {
            "description": "Report bytes (encoding=binary) or Base64 JSON envelope (encoding=base64).",
            "model": ReportExportBase64Response,
        }
    },
    summary="Generate and download a PDF, JSON, or CSV technical report",
    description=(
        "Render a combined or single-module archival report in PDF, JSON, or CSV format "
        "from already-executed Metadata Cleaner analysis responses without persisting "
        "data or duplicating analysis logic."
    ),
)
async def export_report(
    payload: ReportExportRequest,
    encoding: Literal["binary", "base64"] = Query(
        default="binary",
        description="Response encoding: raw attachment bytes ('binary', default) or Base64 JSON envelope ('base64').",
    ),
    _slot: None = Depends(acquire_processing_slot),
) -> Response:
    """Export an in-memory PDF, JSON, or CSV report for completed analyses."""
    try:
        generated = await run_in_threadpool(generate_report, payload)
    except ReportValidationError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={
                "code": exc.code,
                "message": exc.message,
            },
        ) from exc

    if encoding == "base64":
        encoded_payload = ReportExportBase64Response(
            filename=generated.filename,
            media_type=generated.media_type,
            content_base64=base64.b64encode(generated.content).decode("ascii"),
        )
        return JSONResponse(
            status_code=200,
            content=encoded_payload.model_dump(),
            headers={
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
            },
        )

    return Response(
        content=generated.content,
        media_type=generated.media_type,
        headers={
            "Content-Disposition": _build_content_disposition(generated.filename),
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
