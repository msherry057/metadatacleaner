"""Static PDF structural forensics and non-executing risk indicator analysis."""

from datetime import datetime, timezone
import hashlib
from pathlib import Path
import re

from app.core.config import Settings
from app.schemas.forensics import FindingCertainty, FindingSeverity
from app.schemas.pdf_forensics import (
    PdfFindingCategory,
    PdfForensicFinding,
    PdfForensicsCounts,
    PdfForensicsResponse,
    PdfObjectTopologySummary,
    PdfRiskIndicatorsSummary,
    PdfSignatureStructureSummary,
    PdfStructuralStatus,
)
from app.schemas.pdf_inspect import PdfFileInfo
from app.services.file_validation import EmptyFileError, FileTooLargeError, sanitize_filename
from app.services.pdf_common import (
    PdfEncryptionLockedError,
    PdfObjectScanResult,
    PdfStructuralParseError,
    detect_embedded_files,
    detect_pdf_signatures,
    extract_catalog_xmp,
    extract_doc_info,
    open_pdf_bytes,
    scan_pdf_objects,
)
from app.services.pdf_validation import detect_pdf_header

PDF_STARTXREF_PATTERN = re.compile(rb"startxref[\r\n\s]+(-?\d+)")
PDF_EOF_PATTERN = re.compile(rb"%%EOF")
PDF_XREF_TABLE_PATTERN = re.compile(rb"(?:^|[\r\n])xref(?:[\r\n\s])")
PDF_XREF_STREAM_PATTERN = re.compile(rb"/Type\s*/XRef\b")
PDF_OBJSTM_PATTERN = re.compile(rb"/Type\s*/ObjStm\b")

PDF_MIME_TYPES = {"application/pdf", "application/x-pdf"}
GENERIC_BINARY_MIMES = {"", "application/octet-stream", "binary/octet-stream"}

PDF_FORENSIC_LIMITATIONS = [
    "PDF structural forensics does not execute embedded JavaScript, launch triggers, or external URI targets, and performs no visual rendering checks.",
    "Incremental update detection reflects PDF save/edit revisions only and does not imply malicious alteration.",
    "Digital signature ByteRange checks measure byte coverage boundaries only; they do not validate PKCS#7/CAdES cryptographic hashes or CA certificate trust.",
    "Active dictionary flags (/JS, /OpenAction, /AA, /Launch, /URI) indicate structural presence, not malicious intent.",
]


def _normalize_mime_header(raw_mime: str | None) -> str | None:
    if not raw_mime:
        return None
    cleaned = raw_mime.split(";", 1)[0].strip().lower()
    return cleaned or None


def _build_finding(
    *,
    finding_id: str,
    category: PdfFindingCategory,
    severity: FindingSeverity,
    certainty: FindingCertainty,
    title: str,
    evidence: str,
    byte_offset: int | None,
    technical_explanation: str,
    limitation_note: str,
) -> PdfForensicFinding:
    return PdfForensicFinding(
        id=finding_id,
        category=category,
        severity=severity,
        certainty=certainty,
        title=title,
        evidence=evidence,
        byte_offset=byte_offset,
        technical_explanation=technical_explanation,
        limitation_note=limitation_note,
    )


PDF_STREAM_START_RE = re.compile(rb"(?:>>|\s)stream(\r\n|\n|\r)")
PDF_STREAM_END_RE = re.compile(rb"[\r\n]endstream(?=$|[\r\n\s])")
PDF_DECLARED_LENGTH_RE = re.compile(rb"/Length\s+(\d+)\b")


def _mask_pdf_stream_bodies(data: bytes) -> bytes:
    """Replace stream...endstream payload bytes with spaces while preserving exact byte offsets."""
    masked = bytearray(data)
    pos = 0
    total = len(data)
    while pos < total:
        m = PDF_STREAM_START_RE.search(data, pos)
        if m is None:
            break
        body_start = m.end()
        if body_start >= total:
            break

        # Use declared /Length from adjacent dictionary when it points directly to endstream
        lookback_start = max(0, m.start() - 512)
        header_slice = data[lookback_start : m.start() + 2]
        declared_lengths = PDF_DECLARED_LENGTH_RE.findall(header_slice)
        body_end: int | None = None
        next_pos = total
        if declared_lengths:
            try:
                declared_len = int(declared_lengths[-1])
                candidate = body_start + declared_len
                if 0 <= declared_len and candidate <= total:
                    tail_slice = data[candidate : min(total, candidate + 16)].lstrip(b"\r\n ")
                    if tail_slice.startswith(b"endstream"):
                        body_end = candidate
                        end_kw = data.find(b"endstream", candidate)
                        next_pos = end_kw + len(b"endstream") if end_kw != -1 else candidate
            except ValueError:
                body_end = None

        if body_end is None:
            end_m = PDF_STREAM_END_RE.search(data, body_start)
            if end_m is None:
                # Truncated stream without endstream: mask up to EOF? Keep trailing structural keywords safe if endstream missing
                pos = body_start
                continue
            body_end = end_m.start()
            next_pos = end_m.end()

        if body_end > body_start:
            masked[body_start:body_end] = b" " * (body_end - body_start)
        pos = max(next_pos, body_start + 1)

    return bytes(masked)


def _parse_iso_instant(raw: str | None) -> tuple[datetime | None, bool]:
    if not raw:
        return None, False
    text = raw.strip()
    if len(text) < 10:
        return None, False
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if dt.tzinfo is not None:
            return dt.astimezone(timezone.utc), True
        return dt, False
    except ValueError:
        return None, False


def _date_prefix_matches(first: str | None, second: str | None) -> bool:
    """Compare normalized PDF/XMP dates at second resolution, converting explicit timezones to UTC."""
    if not first or not second:
        return True
    dt1, has_tz1 = _parse_iso_instant(first)
    dt2, has_tz2 = _parse_iso_instant(second)
    if dt1 is not None and dt2 is not None and has_tz1 and has_tz2:
        return dt1.replace(microsecond=0) == dt2.replace(microsecond=0)

    p1 = first.strip()[:19]
    p2 = second.strip()[:19]
    if len(p1) < 10 or len(p2) < 10:
        return True
    # Only compare full second prefix if both include time; otherwise compare YYYY-MM-DD.
    cmp_len = 19 if ("T" in p1 and "T" in p2 and len(p1) >= 19 and len(p2) >= 19) else 10
    return p1[:cmp_len] == p2[:cmp_len]


def analyze_pdf_forensics(
    *,
    raw_filename: str | None,
    declared_mime_type: str | None,
    data: bytes,
    settings: Settings,
) -> PdfForensicsResponse:
    """Perform static byte-layout, object-topology, and metadata anomaly forensics on a PDF."""
    size_bytes = len(data)
    if size_bytes == 0:
        raise EmptyFileError()
    if size_bytes > settings.max_upload_size_bytes:
        raise FileTooLargeError(size_bytes=size_bytes, max_bytes=settings.max_upload_size_bytes)

    # Locate %PDF- signature; non-PDF uploads are rejected cleanly (415 UNSUPPORTED_FILE_TYPE).
    header_offset, header_version = detect_pdf_header(data)
    filename = sanitize_filename(raw_filename)
    ext = Path(filename).suffix.lower() or None
    sha256 = hashlib.sha256(data).hexdigest()

    extension_matches = ext is None or ext == ".pdf"
    normalized_mime = _normalize_mime_header(declared_mime_type)
    declared_mime_matches: bool | None = None
    if normalized_mime and normalized_mime not in GENERIC_BINARY_MIMES:
        declared_mime_matches = normalized_mime in PDF_MIME_TYPES

    findings: list[PdfForensicFinding] = []
    warnings: list[str] = []
    limitations = list(PDF_FORENSIC_LIMITATIONS)

    def _add_finding(
        finding_id: str,
        category: PdfFindingCategory,
        severity: FindingSeverity,
        certainty: FindingCertainty,
        title: str,
        evidence: str,
        byte_offset: int | None,
        technical_explanation: str,
        limitation_note: str,
    ) -> None:
        if len(findings) < settings.pdf_max_forensic_findings:
            findings.append(
                _build_finding(
                    finding_id=finding_id,
                    category=category,
                    severity=severity,
                    certainty=certainty,
                    title=title,
                    evidence=evidence,
                    byte_offset=byte_offset,
                    technical_explanation=technical_explanation,
                    limitation_note=limitation_note,
                )
            )

    # 1. Signature / Header / Extension / MIME checks
    if header_offset > 0:
        _add_finding(
            "PDF_HEADER_NONZERO_OFFSET",
            "file_signature",
            "warning",
            "inconsistency_indicator",
            "PDF header begins after byte offset 0",
            f"%PDF-{header_version} signature located at byte offset {header_offset}.",
            header_offset,
            "While PDF specifications allow leading bytes before %PDF- within the first 1024 bytes, prepended headers can also indicate wrapped or polyglot container artifacts.",
            "Offset alone does not establish tampering; benign editors or transport wrappers occasionally prepend whitespace or comments.",
        )

    if not extension_matches:
        _add_finding(
            "PDF_EXTENSION_MISMATCH",
            "file_signature",
            "warning",
            "inconsistency_indicator",
            "Filename extension does not match PDF file signature",
            f"Declared extension '{ext}' conflicts with %PDF-{header_version} magic bytes.",
            header_offset,
            "The uploaded bytes match a PDF header even though the filename extension claims another format.",
            "Extension mismatches may result from accidental renaming or intentional obfuscation.",
        )

    if declared_mime_matches is False:
        _add_finding(
            "PDF_MIME_MISMATCH",
            "file_signature",
            "warning",
            "inconsistency_indicator",
            "Uploaded Content-Type conflicts with PDF signature",
            f"Declared MIME type '{normalized_mime}' conflicts with application/pdf.",
            header_offset,
            "The HTTP multipart MIME header disagrees with the detected %PDF- header.",
            "Browser or client MIME inference depends on extension and OS registry settings.",
        )

    # 2. Raw byte EOF, startxref, xref, and incremental update layout (mask stream payloads)
    structural_data = _mask_pdf_stream_bodies(data)
    eof_matches = list(PDF_EOF_PATTERN.finditer(structural_data))
    eof_marker_count = len(eof_matches)
    last_eof_end = eof_matches[-1].end() if eof_matches else None

    if last_eof_end is not None:
        trailing_slice = data[last_eof_end:].strip(b"\r\n\t \x00")
        trailing_bytes = len(data) - last_eof_end if trailing_slice else 0
    else:
        trailing_bytes = 0

    startxref_matches = list(PDF_STARTXREF_PATTERN.finditer(structural_data))
    startxref_offsets: list[int] = []
    invalid_startxref = False
    for match in startxref_matches:
        try:
            offset_val = int(match.group(1))
        except ValueError:
            invalid_startxref = True
            continue
        startxref_offsets.append(offset_val)
        if offset_val < 0 or offset_val >= size_bytes:
            invalid_startxref = True
            _add_finding(
                "PDF_INVALID_STARTXREF_OFFSET",
                "pdf_structure",
                "critical",
                "confirmed_structural_error",
                "Out-of-bounds startxref offset",
                f"startxref declares offset {offset_val}, outside file size {size_bytes} bytes.",
                match.start(),
                "The PDF startxref pointer references a byte offset past the end of the file or negative, indicating truncation or cross-reference corruption.",
                "Broken startxref prevents compliant cross-reference loading unless repaired heuristically.",
            )
        else:
            target_window = data[offset_val : offset_val + 40].lstrip()
            if not (
                target_window.startswith(b"xref")
                or re.match(rb"^\d+\s+\d+\s+obj\b", target_window)
            ):
                _add_finding(
                    "PDF_STARTXREF_TARGET_MISMATCH",
                    "pdf_structure",
                    "warning",
                    "inconsistency_indicator",
                    "startxref offset does not align cleanly with xref or XRef stream",
                    f"Bytes at startxref target offset {offset_val} begin with {target_window[:16]!r}.",
                    offset_val,
                    "A valid startxref offset normally lands directly on an 'xref' table keyword or a compressed /Type /XRef object definition.",
                    "Leading whitespace or shifted offsets (for example due to prepended bytes) can offset raw startxref pointers.",
                )

    if eof_marker_count == 0:
        _add_finding(
            "PDF_MISSING_EOF_MARKER",
            "pdf_structure",
            "critical",
            "confirmed_structural_error",
            "Missing %%EOF end-of-file marker",
            "No %%EOF terminator was found anywhere in the PDF byte stream.",
            None,
            "Compliant PDF files end each revision body/trailer with a %%EOF marker; its absence strongly indicates truncation or incomplete serialization.",
            "Some tolerant viewers reconstruct pages heuristically even when %%EOF is missing.",
        )

    if trailing_bytes > 0 and last_eof_end is not None:
        _add_finding(
            "PDF_TRAILING_BYTES_AFTER_EOF",
            "pdf_structure",
            "warning",
            "inconsistency_indicator",
            "Non-whitespace trailing bytes after final %%EOF",
            f"{trailing_bytes} byte(s) remain after final %%EOF at offset {last_eof_end}.",
            last_eof_end,
            "Unexpected payload bytes exist past the final PDF revision terminator.",
            "Trailing bytes can indicate appended non-PDF data, incomplete edits, or benign post-save padding by legacy tools.",
        )

    has_xref_table = bool(PDF_XREF_TABLE_PATTERN.search(structural_data))
    has_xref_streams = bool(PDF_XREF_STREAM_PATTERN.search(structural_data))
    has_object_streams = bool(PDF_OBJSTM_PATTERN.search(structural_data))

    revision_count = max(eof_marker_count, len(startxref_offsets), 1)
    incremental_update_count = max(0, revision_count - 1)
    if incremental_update_count > 0:
        _add_finding(
            "PDF_INCREMENTAL_UPDATES_DETECTED",
            "incremental_updates",
            "info",
            "informational_observation",
            "Multiple PDF revisions / incremental updates detected",
            f"Found {eof_marker_count} %%EOF marker(s) and {len(startxref_offsets)} startxref pointer(s) ({incremental_update_count} incremental update(s)).",
            startxref_offsets[-1] if startxref_offsets else None,
            "Incremental updates append modified objects after the previous trailer instead of rewriting the whole file. Earlier metadata, deleted objects, or previous text states may remain recoverable at earlier byte offsets.",
            "Incremental updates are standard behavior in Acrobat, macOS Preview, and digital signing workflows and do not imply tampering.",
        )

    # 3. Open with pikepdf safely for topology, objects, signatures, and metadata consistency
    effective_version: str | None = header_version
    page_count: int | None = None
    page_count_exceeds_limit = False
    is_linearized: bool | None = None
    object_count: int | None = None
    scan = PdfObjectScanResult()
    is_encrypted = False
    password_required = False
    parse_failed = False
    signatures = []
    embedded_file_names: list[str] = []
    embedded_file_count = 0

    try:
        with open_pdf_bytes(data) as pdf:
            is_encrypted = bool(pdf.is_encrypted)
            effective_version = str(pdf.pdf_version) if pdf.pdf_version else header_version
            is_linearized = bool(pdf.is_linearized)
            page_count = len(pdf.pages)
            page_count_exceeds_limit = page_count > settings.pdf_max_pages

            try:
                object_count = len(pdf.objects)
            except Exception:
                object_count = None

            signatures = detect_pdf_signatures(pdf, total_file_bytes=size_bytes)
            embedded = detect_embedded_files(
                pdf,
                max_attachments_listed=settings.pdf_max_attachments_listed,
                max_pages_checked=settings.pdf_max_pages,
            )
            embedded_file_count = embedded.count
            embedded_file_names = [entry.filename for entry in embedded.files]
            doc_info = extract_doc_info(pdf)
            xmp = extract_catalog_xmp(pdf, max_xmp_bytes=settings.pdf_max_xmp_bytes)
            scan = scan_pdf_objects(pdf, max_objects_scanned=settings.pdf_max_objects_scanned)

            if is_encrypted:
                _add_finding(
                    "PDF_ENCRYPTION_PRESENT",
                    "encryption_and_signatures",
                    "info",
                    "informational_observation",
                    "PDF encryption dictionary present (opened with empty user password)",
                    "PDF contains /Encrypt restrictions while allowing viewing without a user password.",
                    None,
                    "Owner-password restriction flags restrict printing or copying in compliant viewers, though objects can still be parsed.",
                    "Permission bits are advisory enforcement hints for PDF readers.",
                )

            if signatures:
                _add_finding(
                    "PDF_SIGNATURE_FIELDS_DETECTED",
                    "encryption_and_signatures",
                    "info",
                    "informational_observation",
                    "Digital signature field(s) detected in AcroForm",
                    f"Detected {len(signatures)} signature field(s): {', '.join(s.field_name for s in signatures)}.",
                    None,
                    "The PDF declares signature dictionary structures with ByteRange bounds.",
                    "Signature inspection checks /ByteRange structure only; it does NOT verify PKCS#7/CAdES cryptographic validity or CA certificate trust.",
                )
                for sig in signatures:
                    if sig.covers_entire_file is False and sig.trailing_bytes_outside_byterange:
                        _add_finding(
                            "PDF_SIGNATURE_BYTERANGE_GAP",
                            "encryption_and_signatures",
                            "warning",
                            "inconsistency_indicator",
                            f"Bytes exist outside signature ByteRange for '{sig.field_name}'",
                            f"{sig.trailing_bytes_outside_byterange} byte(s) follow the declared ByteRange {sig.byte_range}.",
                            (sig.byte_range[2] + sig.byte_range[3]) if len(sig.byte_range) >= 4 else None,
                            "Bytes were appended after the byte range covered by this signature field.",
                            "Uncovered trailing bytes can reflect post-signing incremental annotations, LTV timestamps, multi-signer saves, or unauthorized edits; structural inspection does not verify cryptographic validity.",
                        )

            if scan.non_catalog_metadata_streams > 0:
                _add_finding(
                    "PDF_NON_CATALOG_METADATA_STREAMS",
                    "metadata_streams",
                    "info",
                    "informational_observation",
                    "Non-Catalog /Metadata streams discovered",
                    f"Discovered {scan.non_catalog_metadata_streams} /Metadata stream(s) attached to Page/XObject/Font/Other objects.",
                    None,
                    "Embedded images, forms, or pages can carry separate XMP metadata independent of the Catalog /Metadata packet.",
                    "Inspecting only Catalog /Metadata misses object-level metadata streams.",
                )

            if scan.piece_info_count > 0:
                _add_finding(
                    "PDF_PIECE_INFO_PRESENT",
                    "metadata_streams",
                    "info",
                    "informational_observation",
                    "Application-private /PieceInfo dictionaries present",
                    f"Detected /PieceInfo metadata dictionaries on {scan.piece_info_count} PDF object(s).",
                    None,
                    "Authoring tools such as Illustrator, Photoshop, or InDesign often store proprietary editing state inside /PieceInfo dictionaries.",
                    "Proprietary /PieceInfo schemas vary by vendor and are not parsed beyond presence counting.",
                )

            if embedded.count > 0:
                _add_finding(
                    "PDF_EMBEDDED_FILES_DETECTED",
                    "embedded_files",
                    "warning" if embedded.truncated else "info",
                    "informational_observation",
                    "Embedded file attachment(s) present",
                    f"Detected {embedded.count} embedded attachment(s) (truncated={embedded.truncated}).",
                    None,
                    "PDF containers can bundle arbitrary secondary files inside /Names/EmbeddedFiles, /AF, or page annotations, each potentially containing its own metadata.",
                    "Attachment payload streams are not extracted, decompressed, or malware-scanned.",
                )

            if scan.has_javascript_keys:
                _add_finding(
                    "PDF_JAVASCRIPT_KEYS_PRESENT",
                    "active_content_indicators",
                    "warning",
                    "inconsistency_indicator",
                    "PDF JavaScript dictionary keys detected",
                    "Found /JS, /JavaScript, or /S /JavaScript action keys during bounded object scan.",
                    None,
                    "The PDF declares script-bearing dictionaries or form/document script triggers.",
                    "Presence of JavaScript does NOT prove malicious intent; interactive forms and enterprise workflows routinely use PDF scripts. No scripts were executed.",
                )

            if scan.has_open_action:
                _add_finding(
                    "PDF_OPEN_ACTION_PRESENT",
                    "active_content_indicators",
                    "info",
                    "informational_observation",
                    "Document /OpenAction trigger present",
                    "Catalog defines an automatic /OpenAction behavior when the PDF is opened.",
                    None,
                    "Commonly sets initial page view/zoom, though it can also reference URI/Launch/JavaScript actions.",
                    "No open action was evaluated or executed.",
                )

            if scan.has_additional_actions:
                _add_finding(
                    "PDF_ADDITIONAL_ACTIONS_PRESENT",
                    "active_content_indicators",
                    "info",
                    "informational_observation",
                    "Additional Actions (/AA) trigger dictionaries present",
                    "Detected /AA action trigger entries on catalog, page, or form objects.",
                    None,
                    "/AA attaches event-driven actions (open/close/print/save/focus).",
                    "Presence is informational; no actions were executed.",
                )

            if scan.has_launch_action:
                _add_finding(
                    "PDF_LAUNCH_ACTION_PRESENT",
                    "active_content_indicators",
                    "warning",
                    "inconsistency_indicator",
                    "External /Launch action dictionary detected",
                    "Detected /S /Launch action entry in PDF objects.",
                    None,
                    "/Launch dictionaries request opening an external local file or application from the viewer.",
                    "External execution was NOT attempted and presence alone does not establish malicious intent.",
                )

            if scan.has_uri_action:
                _add_finding(
                    "PDF_URI_ACTION_PRESENT",
                    "active_content_indicators",
                    "info",
                    "informational_observation",
                    "External URI link action(s) present",
                    f"Detected {scan.uri_target_count} /URI dictionary reference(s).",
                    None,
                    "Interactive hyperlinks or action dictionaries reference external URLs.",
                    "No external URLs were resolved or fetched.",
                )

            # Metadata consistency indicators: DocInfo vs Catalog XMP
            xmp_create = xmp.parsed_fields.get("xmp:CreateDate")
            xmp_mod = xmp.parsed_fields.get("xmp:ModifyDate")
            if isinstance(xmp_create, str) and doc_info.creation_date and not _date_prefix_matches(doc_info.creation_date, xmp_create):
                _add_finding(
                    "PDF_DOCINFO_XMP_CREATION_DATE_MISMATCH",
                    "metadata_anomaly",
                    "warning",
                    "inconsistency_indicator",
                    "DocInfo CreationDate disagrees with XMP xmp:CreateDate",
                    f"DocInfo CreationDate='{doc_info.creation_date}' vs XMP xmp:CreateDate='{xmp_create}'.",
                    None,
                    "Discrepancies between /Info timestamps and XMP XML timestamps commonly arise when one metadata store was updated or stripped without synchronizing the other.",
                    "Timezone normalization or post-processing tools can also cause benign timestamp differences.",
                )

            if isinstance(xmp_mod, str) and doc_info.modification_date and not _date_prefix_matches(doc_info.modification_date, xmp_mod):
                _add_finding(
                    "PDF_DOCINFO_XMP_MOD_DATE_MISMATCH",
                    "metadata_anomaly",
                    "warning",
                    "inconsistency_indicator",
                    "DocInfo ModDate disagrees with XMP xmp:ModifyDate",
                    f"DocInfo ModDate='{doc_info.modification_date}' vs XMP xmp:ModifyDate='{xmp_mod}'.",
                    None,
                    "The PDF /Info modification timestamp differs from Catalog XMP ModifyDate.",
                    "Partial metadata edits or resave tools frequently update only one store.",
                )

            xmp_producer = xmp.parsed_fields.get("pdf:Producer")
            if (
                isinstance(xmp_producer, str)
                and doc_info.producer
                and doc_info.producer.strip().lower() != xmp_producer.strip().lower()
            ):
                _add_finding(
                    "PDF_DOCINFO_XMP_PRODUCER_CONFLICT",
                    "metadata_anomaly",
                    "warning",
                    "inconsistency_indicator",
                    "DocInfo Producer conflicts with XMP pdf:Producer",
                    f"DocInfo Producer='{doc_info.producer}' vs XMP pdf:Producer='{xmp_producer}'.",
                    None,
                    "Authoring/conversion tools may write mismatched producer strings when re-saving without rebuilding XMP.",
                    "Different formatting or version strings across tools do not prove deceptive modification.",
                )

            if scan.scan_truncated or page_count_exceeds_limit or xmp.truncated:
                _add_finding(
                    "PDF_ANALYSIS_BOUNDED",
                    "pdf_structure",
                    "info",
                    "informational_observation",
                    "Structural scan hit configured safety bounds",
                    (
                        f"objects_scanned={scan.objects_scanned} (truncated={scan.scan_truncated}), "
                        f"pages={page_count} (exceeds_limit={page_count_exceeds_limit}), "
                        f"xmp_truncated={xmp.truncated}."
                    ),
                    None,
                    "Inspection halted at configured safety caps to prevent memory or CPU exhaustion.",
                    "Uninspected objects beyond configured bounds may contain additional indicators.",
                )
    except PdfEncryptionLockedError:
        is_encrypted = True
        password_required = True
        _add_finding(
            "PDF_ENCRYPTED_PASSWORD_REQUIRED",
            "encryption_and_signatures",
            "warning",
            "informational_observation",
            "PDF is password-protected; object-level inspection skipped",
            "Document encryption requires a user password before indirect objects can be decrypted.",
            None,
            "Raw header, EOF, and startxref layout were still analyzed, while internal dictionaries, metadata streams, signatures, and embedded files remain encrypted.",
            "No password cracking or brute-force attempts were performed.",
        )
    except PdfStructuralParseError as exc:
        parse_failed = True
        sanitized_err = str(exc).splitlines()[0][:240]
        _add_finding(
            "PDF_STRUCTURAL_PARSE_ERROR",
            "pdf_structure",
            "critical",
            "confirmed_structural_error",
            "PDF structure failed parser validation",
            f"Parser reported structural error: {sanitized_err}",
            None,
            "pikepdf/libqpdf could not cleanly open the PDF cross-reference or trailer object graph.",
            "Severely malformed PDFs can still preserve raw bytes inspectable via header/EOF findings above.",
        )

    critical_count = sum(1 for f in findings if f.severity == "critical")
    warning_count = sum(1 for f in findings if f.severity == "warning")
    info_count = sum(1 for f in findings if f.severity == "info")

    if critical_count > 0 or parse_failed or invalid_startxref or eof_marker_count == 0:
        structural_status: PdfStructuralStatus = "corrupted_or_truncated"
    elif password_required:
        structural_status = "encrypted_locked"
    elif not extension_matches or declared_mime_matches is False:
        structural_status = "signature_mismatch"
    elif warning_count > 0:
        structural_status = "minor_anomalies"
    else:
        structural_status = "intact"

    if len(findings) >= settings.pdf_max_forensic_findings:
        warnings.append(
            f"Findings list capped at configured maximum ({settings.pdf_max_forensic_findings})."
        )
    if scan.scan_truncated:
        warnings.append(
            f"Object scan capped at {settings.pdf_max_objects_scanned} indirect objects."
        )
    if password_required:
        warnings.append(
            "PDF requires a user password; only unencrypted container structure was checked."
        )

    response_status = "partial" if (password_required or parse_failed or scan.scan_truncated) else "ok"

    return PdfForensicsResponse(
        status=response_status,
        structural_status=structural_status,
        file=PdfFileInfo(
            filename=filename,
            declared_extension=ext,
            size_bytes=size_bytes,
            sha256=sha256,
            pdf_version=effective_version,
            header_offset=header_offset,
            page_count=page_count,
            page_count_exceeds_limit=page_count_exceeds_limit,
            is_linearized=is_linearized,
        ),
        signature_analysis=PdfSignatureStructureSummary(
            magic_bytes_hex=data[:8].hex(),
            header_offset=header_offset,
            header_version=header_version,
            extension_matches=extension_matches,
            declared_mime_matches=declared_mime_matches,
            eof_marker_count=eof_marker_count,
            startxref_offsets=startxref_offsets[:100],
            trailing_bytes_after_last_eof=trailing_bytes,
        ),
        topology=PdfObjectTopologySummary(
            has_xref_table=has_xref_table,
            has_xref_streams=has_xref_streams,
            has_object_streams=has_object_streams,
            incremental_update_count=incremental_update_count,
            object_count=object_count,
            objects_scanned=scan.objects_scanned,
            scan_truncated=scan.scan_truncated,
            is_linearized=is_linearized,
        ),
        indicators=PdfRiskIndicatorsSummary(
            is_encrypted=is_encrypted,
            password_required_to_open=password_required,
            has_signatures=len(signatures) > 0,
            signatures=signatures,
            embedded_file_count=embedded_file_count,
            embedded_file_names=embedded_file_names,
            metadata_streams=scan.metadata_streams,
            piece_info_objects=scan.piece_info_count,
            has_javascript_keys=scan.has_javascript_keys,
            has_open_action=scan.has_open_action,
            has_additional_actions=scan.has_additional_actions,
            has_launch_action=scan.has_launch_action,
            has_uri_action=scan.has_uri_action,
            uri_target_count=scan.uri_target_count,
        ),
        findings=findings,
        counts=PdfForensicsCounts(
            critical_count=critical_count,
            warning_count=warning_count,
            info_count=info_count,
            confirmed_structural_errors=sum(
                1 for f in findings if f.certainty == "confirmed_structural_error"
            ),
            inconsistency_indicators=sum(
                1 for f in findings if f.certainty == "inconsistency_indicator"
            ),
            informational_observations=sum(
                1 for f in findings if f.certainty == "informational_observation"
            ),
        ),
        warnings=warnings,
        limitations=limitations,
    )
