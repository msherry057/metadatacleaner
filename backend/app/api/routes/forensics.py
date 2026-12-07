"""Digital forensics container, signature, and metadata anomaly endpoints."""

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings, get_settings
from app.core.security import acquire_processing_slot
from app.schemas.docx_forensics import DocxForensicsResponse
from app.schemas.forensics import ImageForensicsResponse
from app.schemas.pdf_forensics import PdfForensicsResponse
from app.services.docx_forensics import analyze_docx_forensics
from app.services.file_validation import FileValidationError, read_upload_with_limit
from app.services.forensic_analyzer import analyze_image_forensics
from app.services.pdf_forensics import analyze_pdf_forensics

router = APIRouter(prefix="/forensics", tags=["Forensics"])


@router.post(
    "/analyze",
    response_model=ImageForensicsResponse,
    summary="Analyze image container structure, signatures, and metadata anomalies",
    description=(
        "Inspect uploaded image bytes (up to 10 MB) for magic-byte vs. extension/MIME consistency, "
        "JPEG segment or PNG chunk integrity, bounded TIFF/WebP/HEIC container bounds, SHA-256 digest, "
        "and cross-field metadata anomalies without modifying or persisting the original file."
    ),
)
async def analyze_forensics(
    response: Response,
    file: UploadFile = File(...),
    settings: Settings = Depends(get_settings),
    _slot: None = Depends(acquire_processing_slot),
) -> ImageForensicsResponse:
    """Perform structural and metadata forensic analysis on an uploaded image."""
    response.headers["Cache-Control"] = "no-store"

    try:
        payload = await read_upload_with_limit(file, settings.max_upload_size_bytes)
        return await run_in_threadpool(
            analyze_image_forensics,
            raw_filename=file.filename,
            declared_mime_type=file.content_type,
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
    "/pdf",
    response_model=PdfForensicsResponse,
    summary="Analyze PDF structure, incremental revisions, metadata streams, and risk indicators",
    description=(
        "Inspect uploaded PDF bytes (up to 10 MB) for header, EOF, startxref, xref/object stream topology, "
        "incremental updates, signature ByteRange coverage, embedded attachments, non-executing action flags, "
        "and DocInfo-vs-XMP metadata anomalies without modifying or executing document contents."
    ),
)
async def analyze_pdf(
    response: Response,
    file: UploadFile = File(...),
    settings: Settings = Depends(get_settings),
    _slot: None = Depends(acquire_processing_slot),
) -> PdfForensicsResponse:
    """Perform static read-only forensic analysis on an uploaded PDF document."""
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"

    try:
        payload = await read_upload_with_limit(file, settings.max_upload_size_bytes)
        return await run_in_threadpool(
            analyze_pdf_forensics,
            raw_filename=file.filename,
            declared_mime_type=file.content_type,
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
    response_model=DocxForensicsResponse,
    summary="Analyze DOCX ZIP integrity, OPC topology, active-content indicators, and metadata anomalies",
    description=(
        "Inspect uploaded DOCX bytes (up to 10 MB) statically in memory for ZIP CRC/header integrity, "
        "missing or orphan OPC parts, non-executing VBA/ActiveX/DDE/external-relationship indicators, "
        "digital signature presence, and metadata anomalies without executing document content."
    ),
)
async def analyze_docx(
    response: Response,
    file: UploadFile = File(...),
    settings: Settings = Depends(get_settings),
    _slot: None = Depends(acquire_processing_slot),
) -> DocxForensicsResponse:
    """Perform static read-only forensic analysis on an uploaded DOCX document."""
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"

    try:
        payload = await read_upload_with_limit(file, settings.max_upload_size_bytes)
        return await run_in_threadpool(
            analyze_docx_forensics,
            raw_filename=file.filename,
            declared_mime_type=file.content_type,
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
