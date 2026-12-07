"""Image and PDF metadata inspection endpoints."""

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings, get_settings
from app.core.security import acquire_processing_slot
from app.schemas.docx_inspect import DocxInspectionResponse
from app.schemas.inspect import ImageInspectionResponse
from app.schemas.pdf_inspect import PdfInspectionResponse
from app.services.docx_inspector import inspect_uploaded_docx
from app.services.exiftool_runner import ExifToolError
from app.services.file_validation import FileValidationError, read_upload_with_limit
from app.services.image_inspector import inspect_uploaded_image
from app.services.pdf_inspector import inspect_uploaded_pdf

router = APIRouter(prefix="/inspect", tags=["Inspection"])


@router.post(
    "/image",
    response_model=ImageInspectionResponse,
    summary="Inspect image metadata",
    description=(
        "Validate an uploaded image (JPEG, PNG, TIFF, WebP, or HEIC/HEIF) and "
        "extract structured metadata using ExifTool without persisting the file."
    ),
)
async def inspect_image(
    response: Response,
    file: UploadFile = File(...),
    settings: Settings = Depends(get_settings),
    _slot: None = Depends(acquire_processing_slot),
) -> ImageInspectionResponse:
    """Inspect metadata from a single multipart uploaded image."""
    response.headers["Cache-Control"] = "no-store"

    try:
        payload = await read_upload_with_limit(file, settings.max_upload_size_bytes)
        return await run_in_threadpool(
            inspect_uploaded_image,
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
    except ExifToolError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={
                "code": exc.code,
                "message": exc.message,
            },
        ) from exc
    finally:
        await file.close()


@router.post(
    "/pdf",
    response_model=PdfInspectionResponse,
    summary="Inspect PDF metadata",
    description=(
        "Validate an uploaded PDF (up to 10 MB) and inspect Document Info, Catalog XMP, "
        "non-catalog metadata streams, encryption/signature headers, and embedded attachment "
        "descriptors using pikepdf with optional supplementary ExifTool corroboration."
    ),
)
async def inspect_pdf(
    response: Response,
    file: UploadFile = File(...),
    settings: Settings = Depends(get_settings),
    _slot: None = Depends(acquire_processing_slot),
) -> PdfInspectionResponse:
    """Inspect metadata from a single multipart uploaded PDF document."""
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"

    try:
        payload = await read_upload_with_limit(file, settings.max_upload_size_bytes)
        return await run_in_threadpool(
            inspect_uploaded_pdf,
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
    finally:
        await file.close()


@router.post(
    "/docx",
    response_model=DocxInspectionResponse,
    summary="Inspect Microsoft Word (.docx) metadata",
    description=(
        "Validate an uploaded DOCX archive (up to 10 MB) strictly in memory using ZIP/OPC bounds "
        "and defusedxml without executing macros or external relationships, extracting Core, App, "
        "Custom properties, collaboration/RSID artifacts, signatures, and embedded resources."
    ),
)
async def inspect_docx(
    response: Response,
    file: UploadFile = File(...),
    settings: Settings = Depends(get_settings),
    _slot: None = Depends(acquire_processing_slot),
) -> DocxInspectionResponse:
    """Inspect metadata from a single multipart uploaded DOCX document."""
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"

    try:
        payload = await read_upload_with_limit(file, settings.max_upload_size_bytes)
        return await run_in_threadpool(
            inspect_uploaded_docx,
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
    finally:
        await file.close()
