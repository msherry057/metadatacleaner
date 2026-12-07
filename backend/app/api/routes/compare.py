"""Side-by-side image and PDF file comparison endpoints."""

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings, get_settings
from app.core.security import acquire_processing_slot
from app.schemas.compare import ImageCompareResponse
from app.schemas.docx_compare import DocxCompareResponse
from app.schemas.pdf_compare import PdfCompareResponse
from app.services.docx_comparator import compare_uploaded_docx
from app.services.exiftool_runner import ExifToolError
from app.services.file_validation import FileValidationError, read_upload_with_limit
from app.services.image_comparator import compare_uploaded_images
from app.services.pdf_comparator import compare_uploaded_pdfs

router = APIRouter(prefix="/compare", tags=["Comparison"])


async def _read_side_upload(
    upload: UploadFile,
    *,
    field_name: str,
    max_bytes: int,
) -> bytes:
    try:
        return await read_upload_with_limit(upload, max_bytes)
    except FileValidationError as exc:
        exc.details = {**exc.details, "field": field_name}
        raise


@router.post(
    "/images",
    response_model=ImageCompareResponse,
    summary="Compare two image files",
    description=(
        "Validate two uploaded images independently (up to 10 MB each), compute SHA-256 digests "
        "and byte equality, extract metadata via ExifTool, and return a structured binary, "
        "technical, privacy, and tag-level comparison without mutating or persisting files."
    ),
)
async def compare_images(
    response: Response,
    file_a: UploadFile = File(...),
    file_b: UploadFile = File(...),
    settings: Settings = Depends(get_settings),
    _slot: None = Depends(acquire_processing_slot),
) -> ImageCompareResponse:
    """Compare two uploaded images side by side."""
    response.headers["Cache-Control"] = "no-store"

    try:
        payload_a = await _read_side_upload(
            file_a,
            field_name="file_a",
            max_bytes=settings.max_upload_size_bytes,
        )
        payload_b = await _read_side_upload(
            file_b,
            field_name="file_b",
            max_bytes=settings.max_upload_size_bytes,
        )
        return await run_in_threadpool(
            compare_uploaded_images,
            raw_filename_a=file_a.filename,
            data_a=payload_a,
            raw_filename_b=file_b.filename,
            data_b=payload_b,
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
        try:
            await file_a.close()
        finally:
            await file_b.close()


@router.post(
    "/pdfs",
    response_model=PdfCompareResponse,
    summary="Compare two PDF files",
    description=(
        "Validate two uploaded PDF files independently (up to 10 MB each), compute SHA-256 digests "
        "and byte equality, compare versions, page counts, encryption, signatures, attachments, "
        "Document Info, XMP, and metadata streams without mutating or persisting files."
    ),
)
async def compare_pdfs(
    response: Response,
    file_a: UploadFile = File(...),
    file_b: UploadFile = File(...),
    settings: Settings = Depends(get_settings),
    _slot: None = Depends(acquire_processing_slot),
) -> PdfCompareResponse:
    """Compare two uploaded PDF files side by side."""
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"

    try:
        payload_a = await _read_side_upload(
            file_a,
            field_name="file_a",
            max_bytes=settings.max_upload_size_bytes,
        )
        payload_b = await _read_side_upload(
            file_b,
            field_name="file_b",
            max_bytes=settings.max_upload_size_bytes,
        )
        return await run_in_threadpool(
            compare_uploaded_pdfs,
            raw_filename_a=file_a.filename,
            data_a=payload_a,
            raw_filename_b=file_b.filename,
            data_b=payload_b,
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
        try:
            await file_a.close()
        finally:
            await file_b.close()


@router.post(
    "/docx",
    response_model=DocxCompareResponse,
    summary="Compare two Microsoft Word (.docx) files",
    description=(
        "Validate two uploaded DOCX packages independently (up to 10 MB each), compute SHA-256 digests "
        "and raw ZIP binary equality, extract normalized plain-text digests, and diff Core, App, Custom, "
        "collaboration, and package metadata without mutating or persisting files."
    ),
)
async def compare_docx(
    response: Response,
    file_a: UploadFile = File(...),
    file_b: UploadFile = File(...),
    settings: Settings = Depends(get_settings),
    _slot: None = Depends(acquire_processing_slot),
) -> DocxCompareResponse:
    """Compare two uploaded DOCX documents side by side."""
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"

    try:
        payload_a = await _read_side_upload(
            file_a,
            field_name="file_a",
            max_bytes=settings.max_upload_size_bytes,
        )
        payload_b = await _read_side_upload(
            file_b,
            field_name="file_b",
            max_bytes=settings.max_upload_size_bytes,
        )
        return await run_in_threadpool(
            compare_uploaded_docx,
            raw_filename_a=file_a.filename,
            data_a=payload_a,
            raw_filename_b=file_b.filename,
            data_b=payload_b,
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
        try:
            await file_a.close()
        finally:
            await file_b.close()
