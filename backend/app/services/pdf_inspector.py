"""PDF metadata extraction, normalization, and bounded inspection service."""

from typing import Any

import pikepdf

from app.core.config import Settings
from app.schemas.pdf_inspect import (
    PdfDocumentInfoSummary,
    PdfEmbeddedFilesSummary,
    PdfEngineInfo,
    PdfFileInfo,
    PdfInspectionCounts,
    PdfInspectionResponse,
    PdfMetadataClassification,
    PdfRawTag,
    PdfSecuritySummary,
    PdfXmpSummary,
)
from app.services.exiftool_runner import ExifToolError, ExifToolRunner
from app.services.image_inspector import EXCLUDED_EXIFTOOL_KEYS, EXCLUDED_GROUP_PREFIXES
from app.services.pdf_common import (
    PdfEncryptionLockedError,
    PdfStructuralParseError,
    detect_embedded_files,
    detect_pdf_signatures,
    extract_catalog_xmp,
    extract_doc_info,
    extract_extended_pdf_metadata,
    extract_security_summary,
    open_pdf_bytes,
    scan_pdf_objects,
)
from app.services.pdf_validation import MalformedPdfError, validate_uploaded_pdf

PDF_INSPECTION_LIMITATIONS = [
    "PDF inspection examines document structure, dictionaries, XMP packets, signature headers, and attachment descriptors without executing embedded scripts, actions, or external references.",
    "Unverified: Digital signature ByteRange inspection reports structural field coverage and signer metadata only; it does not perform X.509 cryptographic signature or CA trust-chain verification.",
    "Unsupported payloads: Embedded attachment binary contents, proprietary /PieceInfo vendor schemas, and dynamic XFA form XML logic are not unpacked or evaluated.",
    "Inspection honors configured bounds on page traversal, XMP packet size, attachment listing, indirect object scanning, JPEG XObject EXIF inspection, and returned raw tag count.",
]

_DOCINFO_TO_CONCEPT: dict[str, str] = {
    "title": "pdf_meta:title",
    "author": "pdf_meta:creator",
    "subject": "pdf_meta:subject",
    "keywords": "pdf_meta:keywords",
    "creator": "pdf_meta:creatortool",
    "producer": "pdf_meta:producer",
    "creationdate": "pdf_meta:createdate",
    "moddate": "pdf_meta:modifydate",
}

_XMP_TO_CONCEPT: dict[tuple[str, str], str] = {
    ("xmp-dc", "title"): "pdf_meta:title",
    ("xmp-dc", "creator"): "pdf_meta:creator",
    ("xmp-dc", "description"): "pdf_meta:subject",
    ("xmp-pdf", "keywords"): "pdf_meta:keywords",
    ("xmp-dc", "subject"): "pdf_meta:keywords",
    ("xmp-xmp", "creatortool"): "pdf_meta:creatortool",
    ("xmp-pdf", "producer"): "pdf_meta:producer",
    ("xmp-xmp", "createdate"): "pdf_meta:createdate",
    ("xmp-xmp", "modifydate"): "pdf_meta:modifydate",
}


def _normalize_value_for_dedup(value: Any, *, is_date_concept: bool) -> str:
    if isinstance(value, list):
        norm = "; ".join(str(v).strip().casefold() for v in value if str(v).strip())
    else:
        norm = str(value).strip().casefold()
    if is_date_concept and len(norm) >= 19 and "t" in norm:
        return norm[:19]
    return norm


def _count_distinct_identifying_tags(tags: list[PdfRawTag]) -> int:
    seen_concepts: set[tuple[str, str]] = set()
    count = 0
    for tag in tags:
        if tag.classification != "identifying":
            continue
        grp_low = tag.group.lower()
        name_low = tag.name.lower()
        concept: str | None = None
        if grp_low == "docinfo":
            concept = _DOCINFO_TO_CONCEPT.get(name_low)
        else:
            concept = _XMP_TO_CONCEPT.get((grp_low, name_low))

        if concept is None:
            count += 1
            continue
        key = (
            concept,
            _normalize_value_for_dedup(
                tag.value, is_date_concept=concept.endswith("date")
            ),
        )
        if key not in seen_concepts:
            seen_concepts.add(key)
            count += 1
    return count

EXIFTOOL_PDF_TECHNICAL_NAMES = {
    "FileType",
    "FileTypeExtension",
    "MIMEType",
    "FileSize",
    "PDFVersion",
    "Linearized",
    "PageCount",
    "PageLayout",
    "PageMode",
    "Encryption",
    "TaggedPDF",
}


def _split_exiftool_key(qualified_key: str) -> tuple[str, str]:
    if ":" in qualified_key:
        group, name = qualified_key.split(":", 1)
        return group, name
    return "General", qualified_key


def _append_tag(
    tags: list[PdfRawTag],
    *,
    group: str,
    name: str,
    value: Any,
    classification: PdfMetadataClassification,
    source: str,
    max_raw_tags: int,
) -> bool:
    """Append a normalized tag up to max_raw_tags; returns True if truncated."""
    if value is None or value == "" or value == []:
        return False
    if len(tags) >= max_raw_tags:
        return True
    tags.append(
        PdfRawTag(
            group=group,
            name=name,
            qualified_name=f"{group}:{name}",
            value=value,
            classification=classification,
            source=source,  # type: ignore[arg-type]
        )
    )
    return False


def _run_supplementary_exiftool(
    data: bytes,
    settings: Settings,
) -> tuple[str | None, dict[str, Any], str | None]:
    """Run ExifTool on PDF bytes for secondary corroboration without exposing disk paths."""
    try:
        result = ExifToolRunner(settings).extract_metadata(data, ".pdf")
        return result.version, result.raw_metadata, None
    except ExifToolError as exc:
        if exc.code == "EXIFTOOL_UNAVAILABLE":
            reason = "ExifTool is unavailable; showing primary pikepdf metadata only."
        elif exc.code == "EXIFTOOL_TIMEOUT":
            reason = "Supplementary ExifTool corroboration timed out; showing primary pikepdf metadata only."
        else:
            reason = "Supplementary ExifTool corroboration reported an error; showing primary pikepdf metadata only."
        return None, {}, reason
    except Exception:
        return None, {}, "Supplementary ExifTool corroboration failed unexpectedly; showing primary pikepdf metadata only."


def inspect_uploaded_pdf(
    *,
    raw_filename: str | None,
    data: bytes,
    settings: Settings,
) -> PdfInspectionResponse:
    """Inspect metadata, security flags, attachments, and XMP streams from an uploaded PDF."""
    validated = validate_uploaded_pdf(
        raw_filename=raw_filename,
        data=data,
        max_upload_size_bytes=settings.max_upload_size_bytes,
        max_pages=settings.pdf_max_pages,
        allow_password_protected=True,
    )

    file_info = PdfFileInfo(
        filename=validated.filename,
        declared_extension=validated.declared_extension,
        size_bytes=validated.size_bytes,
        sha256=validated.sha256,
        pdf_version=validated.pdf_version,
        header_offset=validated.header_offset,
        page_count=validated.page_count,
        page_count_exceeds_limit=validated.page_count_exceeds_limit,
        is_linearized=validated.is_linearized,
    )

    warnings: list[str] = []
    limitations = list(PDF_INSPECTION_LIMITATIONS)
    raw_tags: list[PdfRawTag] = []
    raw_tags_truncated = False

    def _add(
        group: str,
        name: str,
        value: Any,
        classification: PdfMetadataClassification,
        source: str = "pikepdf",
    ) -> None:
        nonlocal raw_tags_truncated
        if _append_tag(
            raw_tags,
            group=group,
            name=name,
            value=value,
            classification=classification,
            source=source,
            max_raw_tags=settings.pdf_max_raw_tags,
        ):
            raw_tags_truncated = True

    _add("PDF", "PDFVersion", validated.pdf_version, "technical")
    _add("PDF", "HeaderOffset", validated.header_offset, "technical")
    _add("PDF", "IsEncrypted", validated.is_encrypted, "technical")

    # Password-locked PDFs: preserve honest encrypted partial state instead of raising MALFORMED_PDF.
    if validated.password_required_to_open:
        warnings.append(
            "PDF is password-protected; Document Info, Catalog XMP, attachments, and internal objects cannot be read without a user password."
        )
        limitations.append(
            "Password-protected PDF contents remain encrypted and uninspected; no password guessing or brute-force decryption was attempted."
        )
        _add("PDF", "PasswordRequired", True, "technical")
        security = extract_security_summary(
            None,
            is_encrypted=True,
            password_required_to_open=True,
            signatures=[],
        )
        return PdfInspectionResponse(
            status="partial",
            engine=PdfEngineInfo(
                name="pikepdf",
                pikepdf_version=pikepdf.__version__,
                exiftool_version=None,
                status="partial_warnings",
            ),
            file=file_info,
            security=security,
            doc_info=PdfDocumentInfoSummary(status="locked_encrypted"),
            xmp=PdfXmpSummary(status="locked_encrypted", present=False),
            embedded_files=PdfEmbeddedFilesSummary(status="locked_encrypted"),
            metadata_streams=[],
            raw_tags=raw_tags,
            counts=PdfInspectionCounts(
                total_tags=len(raw_tags),
                identifying_tags=sum(1 for t in raw_tags if t.classification == "identifying"),
                technical_tags=sum(1 for t in raw_tags if t.classification == "technical"),
                objects_scanned=0,
                object_scan_truncated=False,
                raw_tags_truncated=raw_tags_truncated,
            ),
            warnings=warnings,
            limitations=limitations,
        )

    # Open readable (unencrypted or owner-restricted) PDF in memory.
    try:
        with open_pdf_bytes(validated.content) as pdf:
            signatures = detect_pdf_signatures(pdf, total_file_bytes=validated.size_bytes)
            security = extract_security_summary(
                pdf,
                is_encrypted=validated.is_encrypted,
                password_required_to_open=False,
                signatures=signatures,
            )
            doc_info = extract_doc_info(pdf)
            xmp = extract_catalog_xmp(pdf, max_xmp_bytes=settings.pdf_max_xmp_bytes)
            embedded_files = detect_embedded_files(
                pdf,
                max_attachments_listed=settings.pdf_max_attachments_listed,
                max_pages_checked=settings.pdf_max_pages,
            )
            object_scan = scan_pdf_objects(
                pdf,
                max_objects_scanned=settings.pdf_max_objects_scanned,
            )
            extended_meta = extract_extended_pdf_metadata(
                pdf,
                max_pages_checked=settings.pdf_max_pages,
                max_objects_scanned=settings.pdf_max_objects_scanned,
            )
    except PdfEncryptionLockedError:
        security = extract_security_summary(
            None,
            is_encrypted=True,
            password_required_to_open=True,
            signatures=[],
        )
        return PdfInspectionResponse(
            status="partial",
            engine=PdfEngineInfo(
                name="pikepdf",
                pikepdf_version=pikepdf.__version__,
                status="partial_warnings",
            ),
            file=file_info,
            security=security,
            doc_info=PdfDocumentInfoSummary(status="locked_encrypted"),
            xmp=PdfXmpSummary(status="locked_encrypted", present=False),
            embedded_files=PdfEmbeddedFilesSummary(status="locked_encrypted"),
            counts=PdfInspectionCounts(total_tags=len(raw_tags), technical_tags=len(raw_tags)),
            warnings=[
                "PDF requires a user password to open; internal metadata could not be inspected."
            ],
            limitations=limitations,
        )
    except PdfStructuralParseError as exc:
        raise MalformedPdfError(str(exc)) from exc

    # Populate primary normalized raw tags from pikepdf extraction.
    _add("PDF", "PageCount", validated.page_count, "technical")
    _add("PDF", "Linearized", validated.is_linearized, "technical")
    _add("PDF", "HasDigitalSignatures", security.has_digital_signatures, "technical")
    _add("PDF", "SignatureCount", security.signature_count, "technical")
    _add("PDF", "EmbeddedFileCount", embedded_files.count, "technical")
    _add("PDF", "NonCatalogMetadataStreams", object_scan.non_catalog_metadata_streams, "technical")
    _add("PDF", "PieceInfoCount", object_scan.piece_info_count, "technical")
    if security.encryption_filter:
        _add("PDF", "EncryptionFilter", security.encryption_filter, "technical")
    if security.key_length_bits is not None:
        _add("PDF", "EncryptionKeyLengthBits", security.key_length_bits, "technical")

    for field_name, val in (
        ("Title", doc_info.title),
        ("Author", doc_info.author),
        ("Subject", doc_info.subject),
        ("Keywords", doc_info.keywords),
        ("Creator", doc_info.creator),
        ("Producer", doc_info.producer),
        ("CreationDate", doc_info.creation_date),
        ("ModDate", doc_info.modification_date),
        ("Trapped", doc_info.trapped),
    ):
        _add("DocInfo", field_name, val, "identifying")
    for custom_k, custom_v in doc_info.custom_properties.items():
        _add("DocInfo", custom_k, custom_v, "identifying")

    for xmp_key, xmp_val in xmp.parsed_fields.items():
        group_part, name_part = _split_exiftool_key(xmp_key)
        _add(f"XMP-{group_part}", name_part, xmp_val, "identifying")

    for idx, ef in enumerate(embedded_files.files):
        desc_parts = [ef.filename]
        if ef.mime_type:
            desc_parts.append(ef.mime_type)
        if ef.size_bytes is not None:
            desc_parts.append(f"{ef.size_bytes} B")
        _add("EmbeddedFiles", f"Attachment_{idx + 1}", " · ".join(desc_parts), "identifying")

    for idx, sig in enumerate(security.signatures):
        cov = (
            "covers full file"
            if sig.covers_entire_file is True
            else f"{sig.trailing_bytes_outside_byterange} trailing bytes outside ByteRange"
            if sig.covers_entire_file is False and sig.trailing_bytes_outside_byterange is not None
            else "ByteRange not declared"
        )
        sig_label = sig.field_name or f"Signature_{idx + 1}"
        _add(
            "Signature",
            sig_label,
            f"{sig.sub_filter or sig.filter_name or 'Sig'} ({cov})",
            "technical",
        )
        if sig.signer_name:
            _add("Signature", f"{sig_label}_SignerName", sig.signer_name, "identifying")
        if sig.reason:
            _add("Signature", f"{sig_label}_Reason", sig.reason, "identifying")
        if sig.location:
            _add("Signature", f"{sig_label}_Location", sig.location, "identifying")
        if sig.contact_info:
            _add("Signature", f"{sig_label}_ContactInfo", sig.contact_info, "identifying")
        if sig.signed_at:
            _add("Signature", f"{sig_label}_SignedAt", sig.signed_at, "identifying")

    if extended_meta.annotation_count > 0:
        _add("Annotations", "Count", extended_meta.annotation_count, "technical")
        if extended_meta.annotation_authors:
            _add("Annotations", "Authors", extended_meta.annotation_authors, "identifying")
        if extended_meta.annotation_subjects:
            _add("Annotations", "Subjects", extended_meta.annotation_subjects, "identifying")
        if extended_meta.annotation_mod_dates:
            _add("Annotations", "ModificationDates", extended_meta.annotation_mod_dates, "identifying")

    if extended_meta.outline_count > 0:
        _add("Outlines", "Count", extended_meta.outline_count, "technical")
        if extended_meta.outline_titles:
            _add("Outlines", "Titles", extended_meta.outline_titles, "identifying")

    if extended_meta.form_field_count > 0 or extended_meta.has_xfa_forms:
        _add("AcroForm", "FieldCount", extended_meta.form_field_count, "technical")
        if extended_meta.form_field_names:
            _add("AcroForm", "FieldNames", extended_meta.form_field_names, "identifying")
        if extended_meta.has_xfa_forms:
            _add("AcroForm", "HasXFA", True, "technical")

    if extended_meta.font_names:
        _add("Fonts", "BaseFonts", extended_meta.font_names, "technical")

    if extended_meta.jpeg_xobjects_with_metadata > 0:
        _add(
            "XObjectJPEG",
            "ImagesWithEmbeddedMetadata",
            extended_meta.jpeg_xobjects_with_metadata,
            "technical",
        )
        for j_name, j_val in extended_meta.jpeg_xobject_exif_entries:
            _add("XObjectJPEG", j_name, j_val, "identifying")

    # Secondary supplementary ExifTool corroboration (graceful partial downgrade on failure).
    exiftool_ver, exiftool_raw, exiftool_warn = _run_supplementary_exiftool(
        validated.content, settings
    )
    if exiftool_warn:
        warnings.append(exiftool_warn)

    existing_keys = {(t.group.lower(), t.name.lower()) for t in raw_tags}
    docinfo_alias_names = {
        t.name.lower() for t in raw_tags if t.group == "DocInfo"
    }
    for key, val in exiftool_raw.items():
        if key in EXCLUDED_EXIFTOOL_KEYS or key == "ExifTool:Error":
            continue
        group, name = _split_exiftool_key(key)
        if group in EXCLUDED_GROUP_PREFIXES:
            continue
        # Avoid redundant echoing of already-extracted primary PDF/DocInfo and XMP tags.
        if (group.lower(), name.lower()) in existing_keys:
            continue
        if group.lower().startswith("xmp") and "-" in name:
            base_xmp_name = name.split("-", 1)[0].lower()
            if (group.lower(), base_xmp_name) in existing_keys:
                continue
        if group == "PDF":
            canonical_pdf_name = name.lower()
            if (
                canonical_pdf_name in docinfo_alias_names
                or (canonical_pdf_name == "createdate" and "creationdate" in docinfo_alias_names)
                or (canonical_pdf_name == "modifydate" and "moddate" in docinfo_alias_names)
            ):
                continue
        classification: PdfMetadataClassification = (
            "technical"
            if (group == "File" or (group == "PDF" and name in EXIFTOOL_PDF_TECHNICAL_NAMES))
            else "identifying"
        )
        _add(group, name, val, classification, source="exiftool")

    # Surface bounded execution warnings explicitly.
    if validated.page_count_exceeds_limit:
        warnings.append(
            f"PDF has {validated.page_count} pages, exceeding the configured page inspection bound ({settings.pdf_max_pages}); page-level annotation checks stopped at page {settings.pdf_max_pages}."
        )
    if xmp.truncated:
        warnings.extend(xmp.parse_warnings)
    elif xmp.parse_warnings:
        warnings.extend(xmp.parse_warnings)
    if embedded_files.truncated:
        warnings.append(
            f"Embedded attachment listing was capped at {settings.pdf_max_attachments_listed} items; additional attachments exist."
        )
    if object_scan.scan_truncated:
        warnings.append(
            f"Indirect object scan reached the configured limit ({settings.pdf_max_objects_scanned} objects); additional non-catalog metadata streams or action dictionaries may exist beyond the cap."
        )
    if raw_tags_truncated:
        warnings.append(
            f"Returned metadata tag list reached the configured limit ({settings.pdf_max_raw_tags} tags) and was truncated."
        )
    if security.has_digital_signatures:
        warnings.append(
            "Unverified: Digital signature fields detected. Only structural ByteRange headers and signer labels were inspected; cryptographic signature validity and certificate trust were not verified."
        )
    if extended_meta.has_xfa_forms:
        warnings.append(
            "Unsupported: PDF contains dynamic XFA (/AcroForm/XFA) XML form structures whose internal template/submission scripts are not parsed or executed."
        )
    if extended_meta.truncated_notes:
        warnings.extend(extended_meta.truncated_notes)

    has_partial_condition = any(
        [
            exiftool_warn is not None,
            validated.page_count_exceeds_limit,
            xmp.truncated,
            xmp.status == "parse_error",
            embedded_files.truncated,
            object_scan.scan_truncated,
            raw_tags_truncated,
            bool(extended_meta.truncated_notes),
        ]
    )

    identifying_count = _count_distinct_identifying_tags(raw_tags)
    technical_count = sum(1 for t in raw_tags if t.classification == "technical")

    return PdfInspectionResponse(
        status="partial" if has_partial_condition else "ok",
        engine=PdfEngineInfo(
            name="pikepdf+ExifTool" if exiftool_ver else "pikepdf",
            pikepdf_version=pikepdf.__version__,
            exiftool_version=exiftool_ver,
            status="partial_warnings" if has_partial_condition else "ok",
        ),
        file=file_info,
        security=security,
        doc_info=doc_info,
        xmp=xmp,
        embedded_files=embedded_files,
        metadata_streams=object_scan.metadata_streams,
        raw_tags=raw_tags,
        counts=PdfInspectionCounts(
            total_tags=len(raw_tags),
            identifying_tags=identifying_count,
            technical_tags=technical_count,
            objects_scanned=object_scan.objects_scanned,
            object_scan_truncated=object_scan.scan_truncated,
            non_catalog_metadata_streams=object_scan.non_catalog_metadata_streams,
            piece_info_count=object_scan.piece_info_count,
            raw_tags_truncated=raw_tags_truncated,
        ),
        warnings=warnings,
        limitations=limitations,
    )
