"""Binary signature, extension, ZIP/OPC safety, and format validation for DOCX uploads."""

from dataclasses import dataclass
import hashlib
from io import BytesIO
from pathlib import Path
import zipfile

from app.services.docx_common import (
    DOCM_MAIN_CONTENT_TYPES,
    DOCX_MAIN_CONTENT_TYPES,
    DOCX_MIME_TYPE,
    OLE2_MAGIC,
    PPTX_MAIN_CONTENT_TYPES,
    REL_OFFICE_DOCUMENT,
    REL_STRICT_OFFICE_DOCUMENT,
    XLSX_MAIN_CONTENT_TYPES,
    ZIP_LOCAL_HEADER_MAGIC,
    DocxArchiveLimitError,
    DocxCommonError,
    DocxDuplicateEntryError,
    DocxMalformedXmlError,
    DocxUnsafePathError,
    DocxUnsafeXmlError,
    ZipArchiveScanResult,
    parse_content_types_xml,
    parse_relationships_xml,
    read_and_parse_xml_member,
    resolve_opc_target,
    scan_zip_archive_safely,
)
from app.services.file_validation import (
    EmptyFileError,
    FileTooLargeError,
    FileValidationError,
    sanitize_filename,
)

# UTF-16LE directory entry names inside OLE2 Compound File Binary containers
OLE2_UTF16_ENCRYPTED_PACKAGE = "EncryptedPackage".encode("utf-16-le")
OLE2_UTF16_ENCRYPTION_INFO = "EncryptionInfo".encode("utf-16-le")
OLE2_UTF16_WORD_DOCUMENT = "WordDocument".encode("utf-16-le")


class UnsupportedDocxTypeError(FileValidationError):
    """Raised when uploaded bytes are not a valid ZIP/OPC container."""

    def __init__(
        self,
        message: str = "Unsupported file type. Uploaded bytes do not form a valid DOCX archive.",
    ) -> None:
        super().__init__(
            message,
            code="UNSUPPORTED_FILE_TYPE",
            status_code=415,
        )


class LegacyDocUnsupportedError(FileValidationError):
    """Raised when uploaded bytes use legacy binary OLE2 (.doc) format rather than DOCX."""

    def __init__(
        self,
        message: str = (
            "Legacy binary Word (.doc / OLE2) files are not supported; "
            "upload an OpenXML .docx document."
        ),
    ) -> None:
        super().__init__(
            message,
            code="LEGACY_DOC_UNSUPPORTED",
            status_code=415,
            details={"detected_format": "DOC_OLE2"},
        )


class EncryptedDocxUnsupportedError(FileValidationError):
    """Raised when a DOCX/OOXML package is encrypted and cannot be inspected without decryption."""

    def __init__(
        self,
        message: str = "Document is encrypted or password-protected and cannot be processed.",
    ) -> None:
        super().__init__(
            message,
            code="DOCX_ENCRYPTED_PASSWORD_REQUIRED",
            status_code=422,
            details={"detected_format": "DOCX", "encrypted": 1},
        )


class DocxMacroEnabledUnsupportedError(FileValidationError):
    """Raised when a macro-enabled Word (.docm) package is submitted instead of .docx."""

    def __init__(
        self,
        message: str = (
            "Macro-enabled Word documents (.docm) are rejected by the DOCX pipeline; "
            "convert or save as standard .docx first."
        ),
    ) -> None:
        super().__init__(
            message,
            code="DOCM_UNSUPPORTED_FILE_TYPE",
            status_code=415,
            details={"detected_format": "DOCM"},
        )


class UnsupportedOfficeFormatError(FileValidationError):
    """Raised when an XLSX or PPTX archive is submitted to a DOCX endpoint."""

    def __init__(self, detected_office_format: str) -> None:
        super().__init__(
            f"Unsupported Office document format '{detected_office_format}'. Only Microsoft Word (.docx) is supported.",
            code="OFFICE_FORMAT_NOT_DOCX",
            status_code=415,
            details={"detected_format": detected_office_format},
        )


class DocxExtensionMismatchError(FileValidationError):
    """Raised when a filename extension conflicts with validated DOCX content."""

    def __init__(self, declared_extension: str) -> None:
        super().__init__(
            f"Filename extension '{declared_extension}' does not match detected DOCX content.",
            code="EXTENSION_CONTENT_MISMATCH",
            status_code=400,
            details={
                "declared_extension": declared_extension,
                "detected_format": "DOCX",
            },
        )


class MalformedDocxError(FileValidationError):
    """Raised when bytes look like a ZIP/OPC container but fail ZIP or WordprocessingML validation."""

    def __init__(self, reason: str, *, code: str = "MALFORMED_DOCX") -> None:
        super().__init__(
            f"Malformed DOCX document: {reason}",
            code=code,
            status_code=422,
            details={"detected_format": "DOCX"},
        )


class DocxSecurityValidationError(FileValidationError):
    """Raised when ZIP path traversal, duplicate shadowing, bomb limits, or unsafe XML triggers."""

    def __init__(self, message: str, *, code: str) -> None:
        super().__init__(
            message,
            code=code,
            status_code=422,
            details={"detected_format": "DOCX"},
        )


@dataclass(frozen=True)
class ValidatedDocxUpload:
    """Validated DOCX payload and OPC/ZIP metadata ready for read-only analysis."""

    filename: str
    declared_extension: str | None
    mime_type: str
    safe_extension: str
    size_bytes: int
    sha256: str
    entry_count: int
    total_compressed_bytes: int
    total_uncompressed_bytes: int
    max_entry_ratio: float
    main_part_path: str
    main_content_type: str
    content: bytes


def _map_common_error(exc: DocxCommonError) -> FileValidationError:
    if isinstance(exc, (DocxUnsafePathError, DocxDuplicateEntryError, DocxUnsafeXmlError)):
        return DocxSecurityValidationError(exc.message, code=exc.code)
    if isinstance(exc, DocxArchiveLimitError):
        if exc.code == "DOCX_ENCRYPTED_PASSWORD_REQUIRED":
            return EncryptedDocxUnsupportedError(exc.message)
        if exc.code == "MALFORMED_DOCX":
            return MalformedDocxError(exc.message)
        return DocxSecurityValidationError(exc.message, code=exc.code)
    if isinstance(exc, DocxMalformedXmlError):
        return MalformedDocxError(exc.message)
    return MalformedDocxError(exc.message)


def _classify_non_zip_header(data: bytes, declared_ext: str | None) -> None:
    """Distinguish OLE2 encrypted OOXML and legacy .doc containers from generic non-ZIP bytes."""
    if data.startswith(OLE2_MAGIC):
        if (
            OLE2_UTF16_ENCRYPTED_PACKAGE in data
            or OLE2_UTF16_ENCRYPTION_INFO in data
        ):
            raise EncryptedDocxUnsupportedError(
                "DOCX container is encrypted (OLE2 EncryptedPackage) and cannot be opened without decryption."
            )
        if OLE2_UTF16_WORD_DOCUMENT in data or declared_ext == ".doc":
            raise LegacyDocUnsupportedError()
        raise LegacyDocUnsupportedError(
            "OLE2 compound binary document is not supported; upload an unencrypted .docx package."
        )
    raise UnsupportedDocxTypeError()


def _detect_ooxml_product(
    *,
    scan: ZipArchiveScanResult,
    overrides: dict[str, str],
    root_rels_targets: list[str],
    declared_ext: str | None,
) -> tuple[str, str]:
    """Identify the OOXML application type cleanly and prevent XLSX/PPTX/DOCM misclassification."""
    override_types = set(overrides.values())

    if (
        override_types & XLSX_MAIN_CONTENT_TYPES
        or "xl/workbook.xml" in scan.members_by_lower
    ):
        raise UnsupportedOfficeFormatError("XLSX")

    if (
        override_types & PPTX_MAIN_CONTENT_TYPES
        or "ppt/presentation.xml" in scan.members_by_lower
    ):
        raise UnsupportedOfficeFormatError("PPTX")

    if override_types & DOCM_MAIN_CONTENT_TYPES or "word/vbaproject.bin" in scan.members_by_lower:
        raise DocxMacroEnabledUnsupportedError()

    if declared_ext == ".docm":
        raise DocxMacroEnabledUnsupportedError()

    # Locate the primary WordprocessingML document part via _rels/.rels or canonical path
    main_part: str | None = None
    for target in root_rels_targets:
        candidate = resolve_opc_target("", target)
        if candidate.lower() in scan.members_by_lower:
            main_part = candidate
            break

    if main_part is None and "word/document.xml" in scan.members_by_lower:
        main_part = scan.members_by_lower["word/document.xml"].filename

    if main_part is None:
        raise MalformedDocxError(
            "missing WordprocessingML main document part (word/document.xml)."
        )

    main_ctype = overrides.get(main_part) or overrides.get(main_part.lower())
    if main_ctype is None:
        for k, v in overrides.items():
            if k.lower() == main_part.lower():
                main_ctype = v
                break

    if main_ctype and main_ctype in DOCX_MAIN_CONTENT_TYPES:
        return main_part, main_ctype

    # Fallback when main document exists under word/ without explicit Override content type
    if main_part.lower().startswith("word/"):
        return main_part, main_ctype or (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
        )

    raise MalformedDocxError(
        f"unexpected main document part '{main_part}' (content type: {main_ctype or 'unknown'})."
    )


def validate_uploaded_docx(
    *,
    raw_filename: str | None,
    data: bytes,
    max_upload_size_bytes: int,
    max_entries: int = 1000,
    max_entry_uncompressed_bytes: int = 20 * 1024 * 1024,
    max_total_uncompressed_bytes: int = 100 * 1024 * 1024,
    max_compression_ratio: int = 100,
    max_xml_bytes: int = 5 * 1024 * 1024,
) -> ValidatedDocxUpload:
    """Validate upload size, ZIP/OPC structure, resource bounds, XML safety, and WordprocessingML identity."""
    size_bytes = len(data)
    if size_bytes == 0:
        raise EmptyFileError()

    if size_bytes > max_upload_size_bytes:
        raise FileTooLargeError(size_bytes=size_bytes, max_bytes=max_upload_size_bytes)

    filename = sanitize_filename(raw_filename)
    ext = Path(filename).suffix.lower() or None

    if not data.startswith(ZIP_LOCAL_HEADER_MAGIC):
        _classify_non_zip_header(data, ext)

    try:
        zf = zipfile.ZipFile(BytesIO(data), "r")
    except zipfile.BadZipFile as exc:
        raise MalformedDocxError(f"invalid ZIP container ({exc}).") from exc

    with zf:
        try:
            scan = scan_zip_archive_safely(
                zf,
                max_entries=max_entries,
                max_entry_uncompressed_bytes=max_entry_uncompressed_bytes,
                max_total_uncompressed_bytes=max_total_uncompressed_bytes,
                max_compression_ratio=max_compression_ratio,
                raw_archive=data,
            )
        except DocxCommonError as exc:
            raise _map_common_error(exc) from exc

        ct_info = scan.members_by_lower.get("[content_types].xml")
        if ct_info is None:
            raise MalformedDocxError("missing required OPC '[Content_Types].xml' part.")

        try:
            ct_root = read_and_parse_xml_member(
                zf,
                ct_info,
                max_xml_bytes=max_xml_bytes,
                max_compression_ratio=max_compression_ratio,
            )
        except DocxCommonError as exc:
            raise _map_common_error(exc) from exc

        _, overrides = parse_content_types_xml(ct_root)

        rels_targets: list[str] = []
        rels_info = scan.members_by_lower.get("_rels/.rels")
        if rels_info is not None:
            try:
                rels_root = read_and_parse_xml_member(
                    zf,
                    rels_info,
                    max_xml_bytes=max_xml_bytes,
                    max_compression_ratio=max_compression_ratio,
                )
            except DocxCommonError as exc:
                raise _map_common_error(exc) from exc
            for rel in parse_relationships_xml(rels_root):
                if (
                    rel.target_mode != "External"
                    and rel.rel_type in (REL_OFFICE_DOCUMENT, REL_STRICT_OFFICE_DOCUMENT)
                ):
                    rels_targets.append(rel.target)

        main_part_path, main_content_type = _detect_ooxml_product(
            scan=scan,
            overrides=overrides,
            root_rels_targets=rels_targets,
            declared_ext=ext,
        )

    if ext is not None and ext != ".docx":
        raise DocxExtensionMismatchError(declared_extension=ext)

    sha256 = hashlib.sha256(data).hexdigest()

    return ValidatedDocxUpload(
        filename=filename,
        declared_extension=ext,
        mime_type=DOCX_MIME_TYPE,
        safe_extension=".docx",
        size_bytes=size_bytes,
        sha256=sha256,
        entry_count=scan.entry_count,
        total_compressed_bytes=scan.total_compressed_bytes,
        total_uncompressed_bytes=scan.total_uncompressed_bytes,
        max_entry_ratio=scan.max_entry_ratio,
        main_part_path=main_part_path,
        main_content_type=main_content_type,
        content=data,
    )
