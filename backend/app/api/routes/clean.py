"""Image and PDF metadata cleaning and ephemeral download endpoints."""

import base64
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings, get_settings
from app.core.security import acquire_processing_slot
from app.schemas.clean import ImageCleanResponse
from app.schemas.docx_clean import DocxCleanResponse
from app.schemas.pdf_clean import PdfCleanResponse
from app.services.cleaned_file_store import CleanedFileStore, get_cleaned_file_store
from app.services.docx_cleaner import DocxCleanOptions, clean_uploaded_docx
from app.services.exiftool_runner import ExifToolError
from app.services.file_validation import (
    FileValidationError,
    read_upload_with_limit,
)
from app.services.image_cleaner import clean_uploaded_image
from app.services.pdf_cleaner import PdfCleanOptions, clean_uploaded_pdf

router = APIRouter(prefix="/clean", tags=["Cleaning"])


class CleanedFileBase64Response(BaseModel):
    """Base64-wrapped JSON payload for browser-safe cleaned file retrieval."""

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
        or "cleaned_image"
    )
    utf8_encoded = quote(filename, safe="")
    return f"attachment; filename=\"{ascii_fallback}\"; filename*=UTF-8''{utf8_encoded}"


@router.post(
    "/image",
    response_model=ImageCleanResponse,
    summary="Remove metadata from an image and verify output",
    description=(
        "Validate an uploaded image, strip identifying metadata into a separate "
        "temporary file using ExifTool (preserving ICC profiles by default unless "
        "remove_icc=true), verify the cleaned output via post-clean inspection, "
        "and return a secure ephemeral download link."
    ),
)
async def clean_image(
    response: Response,
    file: UploadFile = File(...),
    remove_icc: bool = Form(default=False),
    settings: Settings = Depends(get_settings),
    store: CleanedFileStore = Depends(get_cleaned_file_store),
    _slot: None = Depends(acquire_processing_slot),
) -> ImageCleanResponse:
    """Strip metadata from an uploaded image and verify the cleaned result."""
    response.headers["Cache-Control"] = "no-store"

    try:
        payload = await read_upload_with_limit(file, settings.max_upload_size_bytes)
        return await run_in_threadpool(
            clean_uploaded_image,
            raw_filename=file.filename,
            data=payload,
            remove_icc=remove_icc,
            settings=settings,
            store=store,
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


@router.get(
    "/download/{token}",
    responses={
        200: {
            "description": "Cleaned file bytes (encoding=binary) or Base64 JSON envelope (encoding=base64).",
            "model": CleanedFileBase64Response,
        }
    },
    summary="Download a cleaned file",
    description="Download a previously cleaned file from ephemeral memory using its opaque token.",
)
async def download_cleaned_image(
    token: str,
    encoding: Literal["binary", "base64"] = Query(
        default="binary",
        description="Response encoding: raw attachment bytes ('binary', default) or Base64 JSON envelope ('base64').",
    ),
    store: CleanedFileStore = Depends(get_cleaned_file_store),
) -> Response:
    """Serve the cleaned file bytes (or Base64 JSON envelope) for a valid, non-expired token."""
    entry = store.get(token)
    if entry is None:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "CLEANED_FILE_NOT_FOUND",
                "message": "Cleaned file token was not found or has expired.",
            },
        )

    if encoding == "base64":
        encoded_payload = CleanedFileBase64Response(
            filename=entry.filename,
            media_type=entry.mime_type,
            content_base64=base64.b64encode(entry.content).decode("ascii"),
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
        content=entry.content,
        media_type=entry.mime_type,
        headers={
            "Content-Disposition": _build_content_disposition(entry.filename),
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post(
    "/pdf",
    response_model=PdfCleanResponse,
    summary="Remove metadata from a PDF via fresh non-incremental rewrite and verify output",
    description=(
        "Validate an uploaded PDF (up to 10 MB), reject encrypted PDFs cleanly, require explicit "
        "acknowledgment when digital signatures are present, strip DocInfo, XMP, non-catalog metadata streams, "
        "/PieceInfo, and optionally embedded attachments via pikepdf/QPDF non-incremental rewrite, "
        "verify the cleaned output, and return an ephemeral download token."
    ),
)
async def clean_pdf(
    response: Response,
    file: UploadFile = File(...),
    remove_doc_info: bool = Form(default=True),
    remove_xmp: bool = Form(default=True),
    remove_additional_metadata_streams: bool = Form(default=True),
    remove_piece_info: bool = Form(default=True),
    remove_attachments: bool = Form(default=False),
    acknowledge_signature_invalidation: bool = Form(default=False),
    settings: Settings = Depends(get_settings),
    store: CleanedFileStore = Depends(get_cleaned_file_store),
    _slot: None = Depends(acquire_processing_slot),
) -> PdfCleanResponse:
    """Strip requested metadata from a PDF into a non-incremental verified copy."""
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"

    options = PdfCleanOptions(
        remove_doc_info=remove_doc_info,
        remove_xmp=remove_xmp,
        remove_additional_metadata_streams=remove_additional_metadata_streams,
        remove_piece_info=remove_piece_info,
        remove_attachments=remove_attachments,
        acknowledge_signature_invalidation=acknowledge_signature_invalidation,
    )

    try:
        payload = await read_upload_with_limit(file, settings.max_upload_size_bytes)
        return await run_in_threadpool(
            clean_uploaded_pdf,
            raw_filename=file.filename,
            data=payload,
            options=options,
            settings=settings,
            store=store,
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
    response_model=DocxCleanResponse,
    summary="Remove metadata from a DOCX via fresh ZIP/OPC reconstruction and verify output",
    description=(
        "Validate an uploaded .docx archive (up to 10 MB), reject encrypted or macro-enabled packages, "
        "require explicit acknowledgment when XML digital signatures are present, strip selected Core/App/Custom "
        "properties, thumbnails, and RSIDs while preserving customXml, comments, tracked changes, and embeddings "
        "by default unless explicitly requested, verify document text preservation, and return an ephemeral download token."
    ),
)
async def clean_docx(
    response: Response,
    file: UploadFile = File(...),
    remove_core_properties: bool = Form(default=True),
    remove_app_properties: bool = Form(default=True),
    remove_custom_properties: bool = Form(default=True),
    remove_thumbnail: bool = Form(default=True),
    remove_custom_xml: bool = Form(default=False),
    strip_rsids: bool = Form(default=True),
    remove_comments: bool = Form(default=False),
    anonymize_revision_metadata: bool = Form(default=False),
    remove_embeddings: bool = Form(default=False),
    acknowledge_signature_invalidation: bool = Form(default=False),
    settings: Settings = Depends(get_settings),
    store: CleanedFileStore = Depends(get_cleaned_file_store),
    _slot: None = Depends(acquire_processing_slot),
) -> DocxCleanResponse:
    """Strip requested metadata from a DOCX package into a fresh verified archive."""
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"

    options = DocxCleanOptions(
        remove_core_properties=remove_core_properties,
        remove_app_properties=remove_app_properties,
        remove_custom_properties=remove_custom_properties,
        remove_thumbnail=remove_thumbnail,
        remove_custom_xml=remove_custom_xml,
        strip_rsids=strip_rsids,
        remove_comments=remove_comments,
        anonymize_revision_metadata=anonymize_revision_metadata,
        remove_embeddings=remove_embeddings,
        acknowledge_signature_invalidation=acknowledge_signature_invalidation,
    )

    try:
        payload = await read_upload_with_limit(file, settings.max_upload_size_bytes)
        return await run_in_threadpool(
            clean_uploaded_docx,
            raw_filename=file.filename,
            data=payload,
            options=options,
            settings=settings,
            store=store,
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
