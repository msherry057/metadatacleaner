"""Provenance and C2PA Content Credentials verification endpoint."""

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings, get_settings
from app.core.security import acquire_processing_slot
from app.schemas.provenance import ImageProvenanceResponse
from app.services.c2pa_runner import ProvenanceError
from app.services.file_validation import FileValidationError, read_upload_with_limit
from app.services.provenance_analyzer import inspect_image_provenance

router = APIRouter(prefix="/provenance", tags=["Provenance"])


@router.post(
    "/inspect",
    response_model=ImageProvenanceResponse,
    summary="Inspect and verify C2PA Content Credentials",
    description=(
        "Validate an uploaded image (up to 10 MB), inspect embedded C2PA Content Credentials "
        "using c2pa-python with remote manifest fetching and live OCSP disabled by default, "
        "separate cryptographic signature integrity from certificate trust, and optionally "
        "surface unverified ExifTool descriptive signals."
    ),
)
async def inspect_provenance(
    response: Response,
    file: UploadFile = File(...),
    settings: Settings = Depends(get_settings),
    _slot: None = Depends(acquire_processing_slot),
) -> ImageProvenanceResponse:
    """Inspect C2PA provenance and verification status for an uploaded image."""
    response.headers["Cache-Control"] = "no-store"

    try:
        payload = await read_upload_with_limit(file, settings.max_upload_size_bytes)
        return await run_in_threadpool(
            inspect_image_provenance,
            raw_filename=file.filename,
            data=payload,
            settings=settings,
        )
    except FileValidationError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={
                "code": exc.code,
                "message": exc.message,
                "details": exc.details,
            },
        ) from exc
    except ProvenanceError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={
                "code": exc.code,
                "message": exc.message,
            },
        ) from exc
    finally:
        await file.close()
