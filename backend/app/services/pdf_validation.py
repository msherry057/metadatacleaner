"""Binary header, extension, encryption, and structural validation for PDF uploads."""

from dataclasses import dataclass
import hashlib
from io import BytesIO
from pathlib import Path
import re

import pikepdf

from app.services.file_validation import (
    EmptyFileError,
    FileTooLargeError,
    FileValidationError,
    sanitize_filename,
)

# ISO 32000 implementation guidelines allow %PDF- header within the first 1024 bytes.
PDF_HEADER_SEARCH_WINDOW = 1024
PDF_HEADER_PATTERN = re.compile(rb"%PDF-(\d\.\d)")


class UnsupportedPdfTypeError(FileValidationError):
    """Raised when uploaded bytes do not contain a valid %PDF- header."""

    def __init__(
        self,
        message: str = "Unsupported file type. Uploaded bytes do not begin with a valid PDF header.",
    ) -> None:
        super().__init__(
            message,
            code="UNSUPPORTED_FILE_TYPE",
            status_code=415,
        )


class PdfExtensionMismatchError(FileValidationError):
    """Raised when a filename extension conflicts with detected PDF content."""

    def __init__(self, declared_extension: str) -> None:
        super().__init__(
            f"Filename extension '{declared_extension}' does not match detected PDF content.",
            code="EXTENSION_CONTENT_MISMATCH",
            status_code=400,
            details={
                "declared_extension": declared_extension,
                "detected_format": "PDF",
            },
        )


class MalformedPdfError(FileValidationError):
    """Raised when bytes contain a PDF header but fail structural PDF parsing."""

    def __init__(self, reason: str) -> None:
        super().__init__(
            f"Malformed PDF document: {reason}",
            code="MALFORMED_PDF",
            status_code=422,
            details={"detected_format": "PDF"},
        )


class EncryptedPdfPasswordError(FileValidationError):
    """Raised when a PDF requires a user password to open and cannot be unlocked without one."""

    def __init__(
        self,
        message: str = "PDF is encrypted and requires a password to open.",
    ) -> None:
        super().__init__(
            message,
            code="PDF_ENCRYPTED_PASSWORD_REQUIRED",
            status_code=422,
            details={"detected_format": "PDF", "encrypted": 1},
        )


@dataclass(frozen=True)
class ValidatedPdfUpload:
    """Validated PDF payload and header metadata ready for bounded analysis."""

    filename: str
    declared_extension: str | None
    mime_type: str
    safe_extension: str
    size_bytes: int
    sha256: str
    header_offset: int
    pdf_version: str | None
    page_count: int | None
    page_count_exceeds_limit: bool
    is_encrypted: bool
    password_required_to_open: bool
    is_linearized: bool | None
    content: bytes


def detect_pdf_header(data: bytes) -> tuple[int, str]:
    """Locate %PDF-x.y within the permitted initial 1024-byte region."""
    search_window = data[:PDF_HEADER_SEARCH_WINDOW]
    match = PDF_HEADER_PATTERN.search(search_window)
    if match is None:
        if b"%PDF-" in search_window:
            raise MalformedPdfError("invalid or incomplete %PDF- version header.")
        raise UnsupportedPdfTypeError()

    header_offset = match.start()
    version = match.group(1).decode("ascii", errors="strict")
    return header_offset, version


def validate_uploaded_pdf(
    *,
    raw_filename: str | None,
    data: bytes,
    max_upload_size_bytes: int,
    max_pages: int = 500,
    allow_password_protected: bool = True,
) -> ValidatedPdfUpload:
    """Validate PDF size, magic header, extension consistency, and baseline readability."""
    size_bytes = len(data)
    if size_bytes == 0:
        raise EmptyFileError()

    if size_bytes > max_upload_size_bytes:
        raise FileTooLargeError(size_bytes=size_bytes, max_bytes=max_upload_size_bytes)

    filename = sanitize_filename(raw_filename)
    ext = Path(filename).suffix.lower() or None

    header_offset, header_version = detect_pdf_header(data)

    if ext is not None and ext != ".pdf":
        raise PdfExtensionMismatchError(declared_extension=ext)

    sha256 = hashlib.sha256(data).hexdigest()

    is_encrypted = False
    password_required_to_open = False
    page_count: int | None = None
    page_count_exceeds_limit = False
    is_linearized: bool | None = None
    effective_version: str | None = header_version

    try:
        with pikepdf.open(BytesIO(data)) as pdf:
            is_encrypted = bool(pdf.is_encrypted)
            effective_version = str(pdf.pdf_version) if pdf.pdf_version else header_version
            is_linearized = bool(pdf.is_linearized)
            page_count = len(pdf.pages)
            page_count_exceeds_limit = page_count > max_pages
    except pikepdf.PasswordError as exc:
        if not allow_password_protected:
            raise EncryptedPdfPasswordError() from exc
        # Valid password-protected PDF: do not misclassify encryption as malformation.
        is_encrypted = True
        password_required_to_open = True
    except pikepdf.PdfError as exc:
        detail = str(exc).strip() or "unable to parse PDF cross-reference or object structure."
        raise MalformedPdfError(detail) from exc

    return ValidatedPdfUpload(
        filename=filename,
        declared_extension=ext,
        mime_type="application/pdf",
        safe_extension=".pdf",
        size_bytes=size_bytes,
        sha256=sha256,
        header_offset=header_offset,
        pdf_version=effective_version,
        page_count=page_count,
        page_count_exceeds_limit=page_count_exceeds_limit,
        is_encrypted=is_encrypted,
        password_required_to_open=password_required_to_open,
        is_linearized=is_linearized,
        content=data,
    )
