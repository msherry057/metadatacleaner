"""Non-incremental PDF metadata cleaning and post-clean verification via pikepdf/QPDF."""

from dataclasses import dataclass
import hashlib
from io import BytesIO
from pathlib import Path
from typing import Any

import pikepdf

from app.core.config import Settings
from app.schemas.clean import DownloadInfo
from app.schemas.pdf_clean import (
    PdfCleaningOptionsApplied,
    PdfCleaningStatus,
    PdfCleanResponse,
    PdfCleanVerificationResult,
    PdfCleanVerificationStatus,
    PdfSignatureImpact,
)
from app.schemas.pdf_inspect import PdfEngineInfo, PdfInspectionResponse
from app.services.cleaned_file_store import CleanedFileStore
from app.services.file_validation import FileValidationError
from app.services.pdf_common import (
    PdfEncryptionLockedError,
    PdfStructuralParseError,
    decode_pdf_scalar,
    open_pdf_bytes,
)
from app.services.pdf_inspector import inspect_uploaded_pdf
from app.services.pdf_validation import MalformedPdfError, validate_uploaded_pdf

PDF_CLEANING_LIMITATIONS = [
    "Metadata cleaning modifies document-level metadata stores, XMP streams, /PieceInfo, and optionally embedded attachments; it does NOT redact visible text, rendered annotations, vector graphics, or rasterized page pixels.",
    "A fresh non-incremental QPDF rewrite strips unreachable objects and incremental trailer revisions from standard metadata locations, but cannot guarantee elimination of arbitrary vendor-specific data outside inspected dictionaries.",
    "If object-graph traversal or page inspection hit configured resource bounds, full removal of nested object metadata streams cannot be exhaustively guaranteed.",
]


class EncryptedPdfCleaningUnsupportedError(FileValidationError):
    """Raised when cleaning is requested on an encrypted PDF."""

    def __init__(
        self,
        message: str = (
            "Encrypted PDFs cannot be cleaned automatically. "
            "Decrypt the document externally first; Metadata Cleaner does not bypass encryption."
        ),
        *,
        code: str = "PDF_ENCRYPTED_CLEANING_UNSUPPORTED",
    ) -> None:
        super().__init__(
            message,
            code=code,
            status_code=422,
            details={"detected_format": "PDF", "encrypted": 1},
        )


class SignedPdfRequiresAcknowledgmentError(FileValidationError):
    """Raised when attempting to clean a signed PDF without acknowledging signature invalidation."""

    def __init__(self, signature_count: int) -> None:
        super().__init__(
            (
                f"PDF contains {signature_count} digital signature field(s). "
                "Rewriting the document invalidates existing digital signatures; resend with "
                "acknowledge_signature_invalidation=true to proceed."
            ),
            code="PDF_SIGNED_REQUIRES_ACKNOWLEDGMENT",
            status_code=422,
            details={"detected_format": "PDF", "signature_count": signature_count},
        )


class PdfCleanRewriteError(FileValidationError):
    """Raised when pikepdf/QPDF fails while rewriting or post-clean verifying a PDF."""

    def __init__(self, message: str, *, code: str = "PDF_CLEANING_FAILED") -> None:
        super().__init__(
            message,
            code=code,
            status_code=502,
            details={"detected_format": "PDF"},
        )


@dataclass(frozen=True)
class PdfCleanOptions:
    """Explicit cleaning options selected for POST /api/v1/clean/pdf."""

    remove_doc_info: bool = True
    remove_xmp: bool = True
    remove_additional_metadata_streams: bool = True
    remove_piece_info: bool = True
    remove_attachments: bool = False
    acknowledge_signature_invalidation: bool = False


def _build_cleaned_pdf_filename(original_filename: str) -> str:
    stem = Path(original_filename).stem.strip() or "document"
    return f"{stem}_cleaned.pdf"


MAX_PDF_INLINE_CLEAN_DEPTH = 32


def _strip_object_metadata_keys(
    root_obj: pikepdf.Dictionary | pikepdf.Stream,
    *,
    is_catalog_root: bool,
    remove_xmp: bool,
    remove_additional_metadata_streams: bool,
    remove_piece_info: bool,
    catalog_meta_objgen: tuple[int, int] | None,
) -> None:
    """Iteratively strip /PieceInfo and non-catalog /Metadata keys across dicts, streams, and inline containers."""
    stack: list[tuple[Any, int]] = [(root_obj, 0)]
    while stack:
        container, depth = stack.pop()
        if depth > MAX_PDF_INLINE_CLEAN_DEPTH:
            continue

        if isinstance(container, (pikepdf.Dictionary, pikepdf.Stream)):
            if remove_additional_metadata_streams:
                meta_val = container.get("/Metadata")
                if isinstance(meta_val, pikepdf.Stream) or (
                    "/Metadata" in container and isinstance(meta_val, pikepdf.Dictionary)
                ):
                    if depth > 0 or not is_catalog_root or remove_xmp:
                        if "/Metadata" in container:
                            del container["/Metadata"]
                    elif (
                        catalog_meta_objgen is not None
                        and isinstance(meta_val, pikepdf.Object)
                        and meta_val.objgen != catalog_meta_objgen
                    ):
                        if "/Metadata" in container:
                            del container["/Metadata"]

            if remove_piece_info and "/PieceInfo" in container:
                del container["/PieceInfo"]

            if depth >= MAX_PDF_INLINE_CLEAN_DEPTH:
                continue

            for key in list(container.keys()):
                if key in ("/Parent", "/Prev", "/PieceInfo"):
                    continue
                val = container.get(key)
                if isinstance(val, pikepdf.Object) and val.objgen != (0, 0):
                    continue
                if isinstance(val, (pikepdf.Dictionary, pikepdf.Array)):
                    stack.append((val, depth + 1))
        elif isinstance(container, pikepdf.Array):
            if depth >= MAX_PDF_INLINE_CLEAN_DEPTH:
                continue
            for item in container:
                if isinstance(item, pikepdf.Object) and item.objgen != (0, 0):
                    continue
                if isinstance(item, (pikepdf.Dictionary, pikepdf.Array)):
                    stack.append((item, depth + 1))


def _remove_signatures_after_acknowledgment(pdf: pikepdf.Pdf) -> None:
    """Clear signature values (/V) and /Perms so rewritten PDFs do not carry broken stale signature blobs."""
    if "/Perms" in pdf.Root:
        del pdf.Root["/Perms"]
    acroform = pdf.Root.get("/AcroForm")
    if not isinstance(acroform, pikepdf.Dictionary):
        return
    fields = acroform.get("/Fields")
    if not isinstance(fields, pikepdf.Array):
        return

    visited: set[tuple[int, int]] = set()
    stack: list[tuple[Any, int]] = [(f, 0) for f in fields]
    while stack:
        node, depth = stack.pop()
        if depth > 16 or not isinstance(node, pikepdf.Dictionary):
            continue
        objgen = node.objgen
        if objgen != (0, 0):
            if objgen in visited:
                continue
            visited.add(objgen)
        kids = node.get("/Kids")
        if isinstance(kids, pikepdf.Array):
            for child in kids:
                stack.append((child, depth + 1))
        ft = decode_pdf_scalar(node.get("/FT"))
        sig_val = node.get("/V")
        if ft == "/Sig" or (isinstance(sig_val, pikepdf.Dictionary) and sig_val.get("/ByteRange") is not None):
            if "/V" in node:
                del node["/V"]
            if "/AP" in node:
                del node["/AP"]
            # Strip widget flags / signature link cleanly if widget & field merged
            if "/FT" in node and ft == "/Sig":
                if "/SigFlags" in acroform:
                    del acroform["/SigFlags"]


def _remove_embedded_attachments(pdf: pikepdf.Pdf, *, max_pages: int) -> None:
    """Delete /Names/EmbeddedFiles, /AF, and bounded page /FileAttachment annotations."""
    try:
        for key in list(pdf.attachments.keys()):
            del pdf.attachments[key]
    except Exception:
        pass

    names = pdf.Root.get("/Names")
    if isinstance(names, pikepdf.Dictionary) and "/EmbeddedFiles" in names:
        del names["/EmbeddedFiles"]
    if "/AF" in pdf.Root:
        del pdf.Root["/AF"]

    for page_idx, page in enumerate(pdf.pages):
        if page_idx >= max_pages:
            break
        annots = page.get("/Annots")
        if not isinstance(annots, pikepdf.Array):
            continue
        kept = []
        removed_any = False
        for annot in annots:
            if isinstance(annot, pikepdf.Dictionary) and decode_pdf_scalar(annot.get("/Subtype")) == "/FileAttachment":
                removed_any = True
                continue
            kept.append(annot)
        if removed_any:
            if kept:
                page["/Annots"] = pikepdf.Array(kept)
            elif "/Annots" in page:
                del page["/Annots"]


def _rewrite_clean_pdf_bytes(
    *,
    original_bytes: bytes,
    options: PdfCleanOptions,
    had_signatures: bool,
    settings: Settings,
) -> tuple[bytes, bool]:
    """Rewrite a fresh non-incremental PDF in memory removing requested metadata targets."""
    rewrite_scan_truncated = False

    try:
        with open_pdf_bytes(original_bytes) as pdf:
            if options.remove_doc_info:
                if "/Info" in pdf.trailer:
                    del pdf.trailer["/Info"]

            catalog_meta = pdf.Root.get("/Metadata")
            catalog_meta_objgen = (
                catalog_meta.objgen
                if isinstance(catalog_meta, pikepdf.Object) and catalog_meta.objgen != (0, 0)
                else None
            )

            if options.remove_xmp and "/Metadata" in pdf.Root:
                del pdf.Root["/Metadata"]

            scanned = 0
            visited_objgens: set[tuple[int, int]] = set()
            for obj in pdf.objects:
                if scanned >= settings.pdf_max_objects_scanned:
                    rewrite_scan_truncated = True
                    break
                scanned += 1
                if not isinstance(obj, (pikepdf.Dictionary, pikepdf.Stream)):
                    continue

                objgen = obj.objgen
                if objgen != (0, 0):
                    if objgen in visited_objgens:
                        continue
                    visited_objgens.add(objgen)

                if isinstance(obj, pikepdf.Stream) and decode_pdf_scalar(obj.get("/Type")) in {
                    "/XRef",
                    "/ObjStm",
                }:
                    continue

                _strip_object_metadata_keys(
                    obj,
                    is_catalog_root=(objgen == pdf.Root.objgen),
                    remove_xmp=options.remove_xmp,
                    remove_additional_metadata_streams=options.remove_additional_metadata_streams,
                    remove_piece_info=options.remove_piece_info,
                    catalog_meta_objgen=catalog_meta_objgen,
                )

            if had_signatures and options.acknowledge_signature_invalidation:
                _remove_signatures_after_acknowledgment(pdf)

            if options.remove_attachments:
                _remove_embedded_attachments(pdf, max_pages=settings.pdf_max_pages)

            try:
                pdf.remove_unreferenced_resources()
            except Exception:
                # pdf.save(..., object_stream_mode=generate) still drops unreferenced indirect objects.
                pass

            out_buf = BytesIO()
            pdf.save(
                out_buf,
                object_stream_mode=pikepdf.ObjectStreamMode.generate,
                compress_streams=True,
                linearize=False,
            )
            cleaned_bytes = out_buf.getvalue()
    except PdfEncryptionLockedError as exc:
        raise EncryptedPdfCleaningUnsupportedError(
            code="PDF_ENCRYPTED_PASSWORD_REQUIRED"
        ) from exc
    except PdfStructuralParseError as exc:
        raise MalformedPdfError(str(exc)) from exc
    except Exception as exc:
        raise PdfCleanRewriteError(
            f"PDF metadata rewrite failed ({type(exc).__name__})."
        ) from exc

    if not cleaned_bytes:
        raise PdfCleanRewriteError("QPDF/pikepdf produced an empty cleaned PDF output.")

    return cleaned_bytes, rewrite_scan_truncated


def _had_any_identifying_metadata(
    inspection: PdfInspectionResponse,
    options: PdfCleanOptions,
) -> bool:
    doc_has = inspection.doc_info.status == "found"
    xmp_has = inspection.xmp.present
    extra_streams_has = inspection.counts.non_catalog_metadata_streams > 0
    piece_has = inspection.counts.piece_info_count > 0
    attach_has = options.remove_attachments and inspection.embedded_files.count > 0
    return any(
        [
            options.remove_doc_info and doc_has,
            options.remove_xmp and xmp_has,
            options.remove_additional_metadata_streams and extra_streams_has,
            options.remove_piece_info and piece_has,
            attach_has,
        ]
    )


def _evaluate_verification(
    *,
    original: PdfInspectionResponse,
    cleaned: PdfInspectionResponse,
    cleaned_bytes: bytes,
    options: PdfCleanOptions,
    rewrite_scan_truncated: bool,
) -> tuple[PdfCleanVerificationResult, PdfCleaningStatus, list[str]]:
    """Re-verify the rebuilt PDF and check requested removals against resource limits."""
    warnings: list[str] = []
    remaining_tags: list[str] = []
    unverified_checks: list[str] = []

    page_count_preserved = (
        original.file.page_count is not None
        and cleaned.file.page_count == original.file.page_count
    )

    if not page_count_preserved:
        unverified_checks.append("page_count_preservation")

    if options.remove_doc_info and (
        cleaned.doc_info.status == "found" or bool(cleaned.doc_info.custom_properties)
    ):
        remaining_tags.append("DocInfo dictionary entries remain present")
    elif options.remove_doc_info and cleaned.doc_info.status in ("parse_error", "truncated"):
        unverified_checks.append("doc_info_inspection")

    if options.remove_xmp and cleaned.xmp.present:
        remaining_tags.append("Catalog /Metadata XMP packet remains present")
    elif (
        options.remove_xmp
        and cleaned.xmp.status in ("parse_error", "truncated")
        and not cleaned.xmp.present
    ):
        unverified_checks.append("catalog_xmp_inspection")

    if (
        options.remove_additional_metadata_streams
        and cleaned.counts.non_catalog_metadata_streams > 0
    ):
        remaining_tags.append(
            f"{cleaned.counts.non_catalog_metadata_streams} non-catalog /Metadata stream(s) remain"
        )
    if options.remove_piece_info and cleaned.counts.piece_info_count > 0:
        remaining_tags.append(
            f"{cleaned.counts.piece_info_count} /PieceInfo dictionary entries remain"
        )
    if options.remove_attachments and cleaned.embedded_files.count > 0:
        remaining_tags.append(
            f"{cleaned.embedded_files.count} embedded attachment(s) remain"
        )
    if (
        not options.remove_attachments
        and cleaned.embedded_files.count != original.embedded_files.count
    ):
        remaining_tags.append(
            "Embedded attachment count changed despite preservation default"
        )
    elif not options.remove_attachments and cleaned.embedded_files.count > 0:
        unverified_checks.append(
            "preserved_embedded_attachments_uninspected"
        )
        warnings.append(
            f"Preserved {cleaned.embedded_files.count} embedded attachment(s) whose internal file contents and nested metadata were not inspected or cleaned; document is not verified metadata-free."
        )

    leftover_exiftool_tags: list[str] = []
    for tag in cleaned.raw_tags:
        if tag.classification != "identifying" or tag.source != "exiftool":
            continue
        if options.remove_doc_info and tag.group == "DocInfo":
            leftover_exiftool_tags.append(tag.qualified_name)
        elif (
            options.remove_xmp
            and options.remove_additional_metadata_streams
            and tag.group.startswith("XMP")
        ):
            leftover_exiftool_tags.append(tag.qualified_name)
        elif options.remove_attachments and tag.group == "EmbeddedFiles":
            leftover_exiftool_tags.append(tag.qualified_name)
    if leftover_exiftool_tags:
        remaining_tags.append(
            "Supplementary corroboration detected remaining identifying tag(s): "
            + ", ".join(leftover_exiftool_tags[:10])
        )

    eof_count = cleaned_bytes.count(b"%%EOF")
    non_incremental_verified = eof_count == 1
    if not non_incremental_verified:
        warnings.append(
            f"Expected a single %%EOF marker in rebuilt non-incremental PDF, observed {eof_count}."
        )

    bounded_check_hit = any(
        [
            rewrite_scan_truncated,
            cleaned.counts.object_scan_truncated,
            original.counts.object_scan_truncated,
            cleaned.counts.raw_tags_truncated,
            original.counts.raw_tags_truncated,
            cleaned.file.page_count_exceeds_limit,
            cleaned.embedded_files.truncated,
            cleaned.xmp.truncated,
        ]
    )
    if bounded_check_hit:
        unverified_checks.append(
            "Resource bounds (object/page/attachment limits) prevented exhaustive verification of the full object graph."
        )
        warnings.append(
            "Verification hit configured resource limits; nested objects or pages beyond bounds were not checked."
        )

    if not page_count_preserved:
        v_status: PdfCleanVerificationStatus = "failed"
        c_status: PdfCleaningStatus = "cleaned_partial"
        verified = False
    elif remaining_tags:
        v_status = "failed"
        c_status = "cleaned_partial"
        verified = False
        warnings.append(
            "Post-clean re-inspection detected remaining requested metadata or attachment discrepancy."
        )
    elif unverified_checks:
        v_status = "partially_verified"
        c_status = "cleaned_partial"
        verified = False
    else:
        v_status = "verified"
        verified = True
        had_targets = _had_any_identifying_metadata(original, options)
        c_status = "cleaned_verified" if had_targets else "cleaned_no_identifying_metadata"

    return (
        PdfCleanVerificationResult(
            verified=verified,
            status=v_status,
            page_count_preserved=page_count_preserved,
            original_page_count=original.file.page_count,
            cleaned_page_count=cleaned.file.page_count,
            original_identifying_tag_count=original.counts.identifying_tags,
            cleaned_identifying_tag_count=cleaned.counts.identifying_tags,
            original_attachment_count=original.embedded_files.count,
            cleaned_attachment_count=cleaned.embedded_files.count,
            original_non_catalog_metadata_streams=original.counts.non_catalog_metadata_streams,
            cleaned_non_catalog_metadata_streams=cleaned.counts.non_catalog_metadata_streams,
            original_piece_info_count=original.counts.piece_info_count,
            cleaned_piece_info_count=cleaned.counts.piece_info_count,
            remaining_identifying_tags=remaining_tags,
            non_incremental_verified=non_incremental_verified,
            unverified_checks=unverified_checks,
        ),
        c_status,
        warnings,
    )


def clean_uploaded_pdf(
    *,
    raw_filename: str | None,
    data: bytes,
    options: PdfCleanOptions,
    settings: Settings,
    store: CleanedFileStore,
) -> PdfCleanResponse:
    """Clean metadata from an uploaded PDF cleanly, verify output, and stage download token."""
    validated = validate_uploaded_pdf(
        raw_filename=raw_filename,
        data=data,
        max_upload_size_bytes=settings.max_upload_size_bytes,
        max_pages=settings.pdf_max_pages,
        allow_password_protected=True,
    )

    if validated.password_required_to_open:
        raise EncryptedPdfCleaningUnsupportedError(
            "PDF is password-protected and encrypted. Decrypt it before cleaning; Metadata Cleaner does not bypass PDF encryption.",
            code="PDF_ENCRYPTED_PASSWORD_REQUIRED",
        )

    if validated.is_encrypted:
        raise EncryptedPdfCleaningUnsupportedError(
            "PDF contains an /Encrypt dictionary (owner/permissions encryption). Cleaning encrypted PDFs is blocked to avoid altering document encryption or permissions silently.",
            code="PDF_ENCRYPTED_CLEANING_UNSUPPORTED",
        )

    original_inspection = inspect_uploaded_pdf(
        raw_filename=validated.filename,
        data=validated.content,
        settings=settings,
    )

    sig_count = original_inspection.security.signature_count
    had_signatures = original_inspection.security.has_digital_signatures
    if had_signatures and not options.acknowledge_signature_invalidation:
        raise SignedPdfRequiresAcknowledgmentError(sig_count)

    cleaned_bytes, rewrite_scan_truncated = _rewrite_clean_pdf_bytes(
        original_bytes=validated.content,
        options=options,
        had_signatures=had_signatures,
        settings=settings,
    )

    cleaned_filename = _build_cleaned_pdf_filename(validated.filename)

    try:
        cleaned_inspection = inspect_uploaded_pdf(
            raw_filename=cleaned_filename,
            data=cleaned_bytes,
            settings=settings,
        )
    except FileValidationError as exc:
        raise PdfCleanRewriteError(
            f"Cleaned PDF failed post-clean structural verification ({exc.code}).",
            code="POST_CLEAN_VERIFICATION_FAILED",
        ) from exc

    verification, cleaning_status, verify_warnings = _evaluate_verification(
        original=original_inspection,
        cleaned=cleaned_inspection,
        cleaned_bytes=cleaned_bytes,
        options=options,
        rewrite_scan_truncated=rewrite_scan_truncated,
    )

    if had_signatures:
        sig_impact = PdfSignatureImpact(
            had_signatures=True,
            signature_count_before=sig_count,
            acknowledged_invalidation=True,
            signatures_stripped_or_invalidated=True,
            note=(
                f"{sig_count} digital signature field(s) existed on the original PDF; "
                "non-incremental rewriting invalidated cryptographic signature bindings and cleared stale signature values."
            ),
        )
    else:
        sig_impact = PdfSignatureImpact(
            had_signatures=False,
            signature_count_before=0,
            acknowledged_invalidation=options.acknowledge_signature_invalidation,
            signatures_stripped_or_invalidated=False,
            note="No digital signature fields were detected in the original PDF.",
        )

    warnings: list[str] = list(verify_warnings)
    if (
        not options.remove_attachments
        and original_inspection.embedded_files.count > 0
    ):
        warnings.append(
            f"Preserved {original_inspection.embedded_files.count} embedded attachment(s) by default; embedded attachments may still contain internal metadata."
        )
    if original_inspection.embedded_files.truncated:
        warnings.append(
            "Original attachment listing was truncated at configured limits."
        )

    cleaned_sha256 = hashlib.sha256(cleaned_bytes).hexdigest()
    stored = store.put(
        filename=cleaned_filename,
        mime_type="application/pdf",
        content=cleaned_bytes,
    )

    download_info = DownloadInfo(
        download_token=stored.token,
        download_url=f"{settings.api_v1_prefix}/clean/download/{stored.token}",
        filename=stored.filename,
        mime_type=stored.mime_type,
        size_bytes=len(cleaned_bytes),
        expires_in_seconds=settings.cleaned_download_ttl_seconds,
    )

    return PdfCleanResponse(
        original_filename=validated.filename,
        cleaned_filename=cleaned_filename,
        original_size_bytes=validated.size_bytes,
        cleaned_size_bytes=len(cleaned_bytes),
        original_sha256=validated.sha256,
        cleaned_sha256=cleaned_sha256,
        cleaning_status=cleaning_status,
        engine=PdfEngineInfo(
            name=cleaned_inspection.engine.name,
            pikepdf_version=pikepdf.__version__,
            exiftool_version=cleaned_inspection.engine.exiftool_version,
            status="partial_warnings" if warnings else "ok",
        ),
        options_applied=PdfCleaningOptionsApplied(
            doc_info_cleared=options.remove_doc_info,
            catalog_xmp_cleared=options.remove_xmp,
            object_xmp_streams_cleared=options.remove_additional_metadata_streams,
            piece_info_cleared=options.remove_piece_info,
            embedded_files_removed=options.remove_attachments,
            rebuilt_non_incremental=True,
        ),
        signature_impact=sig_impact,
        verification=verification,
        warnings=warnings,
        limitations=list(PDF_CLEANING_LIMITATIONS),
        download=download_info,
    )
