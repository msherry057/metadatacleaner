"""Static non-executing ZIP/OPC forensics and metadata anomaly analyzer for DOCX files."""

from datetime import datetime, timedelta, timezone
import hashlib
from io import BytesIO
from pathlib import Path
import zipfile

from app.core.config import Settings
from app.schemas.docx_forensics import (
    DocxFindingCategory,
    DocxForensicFinding,
    DocxForensicsCounts,
    DocxForensicsResponse,
    DocxOpcTopologySummary,
    DocxRiskIndicatorsSummary,
    DocxStructuralStatus,
    DocxZipStructureSummary,
)
from app.schemas.docx_inspect import DocxFileInfo
from app.services.docx_common import (
    DOCX_MIME_TYPE,
    OLE2_MAGIC,
    ZIP_LOCAL_HEADER_MAGIC,
    DocxCommonError,
    DocxPackageDetails,
    ZipArchiveScanResult,
    inspect_docx_package_details,
    inspect_zip_offsets,
    parse_content_types_xml,
    read_and_parse_xml_member,
    scan_zip_archive_safely,
)
from app.services.docx_validation import (
    OLE2_UTF16_ENCRYPTED_PACKAGE,
    OLE2_UTF16_ENCRYPTION_INFO,
    DocxSecurityValidationError,
    LegacyDocUnsupportedError,
    MalformedDocxError,
    UnsupportedDocxTypeError,
    UnsupportedOfficeFormatError,
)
from app.services.file_validation import EmptyFileError, FileTooLargeError, sanitize_filename

DOCX_ACCEPTED_MIME_TYPES = {
    DOCX_MIME_TYPE,
    "application/vnd.ms-word.document.macroenabled.12",
    "application/zip",
    "application/x-zip-compressed",
}
GENERIC_BINARY_MIMES = {"", "application/octet-stream", "binary/octet-stream"}

DOCX_FORENSIC_LIMITATIONS = [
    "DOCX forensics inspects ZIP headers, OPC XML parts, and relationships statically without executing VBA macros, ActiveX controls, embedded OLE objects, DDE/field instructions, or remote targets.",
    "Digital signature indicators report only structural XML signature presence under _xmlsignatures/; XMLDSig cryptographic digests and CA certificate trust chains are not validated.",
    "Presence of external relationships, macros, customXml, or metadata mismatches is an evidentiary indicator only and does not prove malicious intent or intentional forgery.",
]


def _normalize_mime_header(raw_mime: str | None) -> str | None:
    if not raw_mime:
        return None
    cleaned = raw_mime.split(";", 1)[0].strip().lower()
    return cleaned or None


def _parse_utc_timestamp(iso_str: str | None) -> datetime | None:
    if not iso_str:
        return None
    try:
        parsed = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except ValueError:
        return None


def analyze_docx_forensics(
    *,
    raw_filename: str | None,
    declared_mime_type: str | None,
    data: bytes,
    settings: Settings,
) -> DocxForensicsResponse:
    """Perform static read-only structural, OPC, active-content, and anomaly forensics on a DOCX file."""
    size_bytes = len(data)
    if size_bytes == 0:
        raise EmptyFileError()
    if size_bytes > settings.max_upload_size_bytes:
        raise FileTooLargeError(size_bytes=size_bytes, max_bytes=settings.max_upload_size_bytes)

    filename = sanitize_filename(raw_filename)
    ext = Path(filename).suffix.lower() or None
    sha256 = hashlib.sha256(data).hexdigest()

    extension_matches = ext is None or ext == ".docx"
    normalized_mime = _normalize_mime_header(declared_mime_type)
    declared_mime_matches: bool | None = None
    if normalized_mime and normalized_mime not in GENERIC_BINARY_MIMES:
        declared_mime_matches = normalized_mime in DOCX_ACCEPTED_MIME_TYPES

    findings: list[DocxForensicFinding] = []
    warnings: list[str] = []
    limitations: list[str] = list(DOCX_FORENSIC_LIMITATIONS)

    def _add_finding(
        finding_id: str,
        category: DocxFindingCategory,
        severity: str,
        certainty: str,
        title: str,
        evidence: str,
        part_path: str | None,
        technical_explanation: str,
        limitation_note: str,
    ) -> None:
        if len(findings) < settings.docx_max_forensic_findings:
            findings.append(
                DocxForensicFinding(
                    id=finding_id,
                    category=category,
                    severity=severity,  # type: ignore[arg-type]
                    certainty=certainty,  # type: ignore[arg-type]
                    title=title,
                    evidence=evidence,
                    part_path=part_path,
                    technical_explanation=technical_explanation,
                    limitation_note=limitation_note,
                )
            )

    magic_hex = data[:8].hex()

    # Check OLE2 non-ZIP signatures before opening ZipFile
    if data.startswith(OLE2_MAGIC):
        if (
            OLE2_UTF16_ENCRYPTED_PACKAGE in data
            or OLE2_UTF16_ENCRYPTION_INFO in data
        ):
            _add_finding(
                "DOCX_ENCRYPTED_OLE2_PACKAGE",
                "file_signature",
                "info",
                "confirmed_structural_error",
                "Encrypted OOXML container (OLE2 EncryptedPackage)",
                "Header matches OLE2 Compound File Binary containing EncryptedPackage / EncryptionInfo.",
                None,
                "Password-protected Word .docx files store an encrypted AES/Agile package inside an OLE2 wrapper rather than plain ZIP entries.",
                "Without user credentials, inner XML parts, metadata, and active-content indicators cannot be inspected.",
            )
            counts = _count_findings(findings)
            return DocxForensicsResponse(
                status="partial",
                structural_status="encrypted_locked",
                file=DocxFileInfo(
                    filename=filename,
                    declared_extension=ext,
                    size_bytes=size_bytes,
                    sha256=sha256,
                    entry_count=0,
                    total_uncompressed_bytes=0,
                    main_part_path="EncryptedPackage",
                    main_content_type="application/x-ole-storage",
                ),
                zip_structure=DocxZipStructureSummary(
                    magic_bytes_hex=magic_hex,
                    extension_matches=extension_matches,
                    declared_mime_matches=declared_mime_matches,
                    has_encrypted_entries=True,
                ),
                opc_topology=DocxOpcTopologySummary(),
                indicators=DocxRiskIndicatorsSummary(),
                findings=findings,
                counts=counts,
                warnings=["Document is encrypted; inner ZIP/OPC parts could not be accessed."],
                limitations=limitations,
            )
        raise LegacyDocUnsupportedError()

    leading_bytes, trailing_bytes = inspect_zip_offsets(data)
    if not data.startswith(ZIP_LOCAL_HEADER_MAGIC) and b"PK\x03\x04" not in data[:1024]:
        raise UnsupportedDocxTypeError()

    if leading_bytes > 0:
        _add_finding(
            "DOCX_LEADING_BYTES_BEFORE_ZIP",
            "zip_structure",
            "warning",
            "inconsistency_indicator",
            "Unexpected bytes prepended before ZIP archive header",
            f"First PK\\x03\\x04 header occurs at byte offset {leading_bytes}.",
            None,
            "Standard DOCX archives begin at byte 0 with a local ZIP header; leading data can indicate a polyglot wrapper or transport prefix.",
            "Prepending alone does not alter WordprocessingML semantics unless exploited by polyglot parsers.",
        )

    if not extension_matches:
        _add_finding(
            "DOCX_EXTENSION_MISMATCH",
            "file_signature",
            "warning",
            "inconsistency_indicator",
            "Filename extension does not match DOCX archive",
            f"Declared extension '{ext}' differs from expected '.docx' (ZIP/OPC WordprocessingML).",
            None,
            "Extension mismatches can occur after manual renaming, MIME confusion, or macro-enabled file masquerading.",
            "Extension strings are untrusted caller metadata.",
        )

    if declared_mime_matches is False:
        _add_finding(
            "DOCX_MIME_MISMATCH",
            "file_signature",
            "warning",
            "inconsistency_indicator",
            "Declared Content-Type differs from DOCX MIME type",
            f"HTTP Content-Type declared as '{normalized_mime}'.",
            None,
            "The uploaded part declared a non-WordprocessingML MIME header alongside a ZIP/DOCX container.",
            "Browser and client MIME guesses depend on local OS extension mappings.",
        )

    bad_zip_reason: str | None = None
    scan = ZipArchiveScanResult(
        entry_count=0,
        total_compressed_bytes=0,
        total_uncompressed_bytes=0,
        max_entry_ratio=0.0,
    )
    details: DocxPackageDetails | None = None

    try:
        zf = zipfile.ZipFile(BytesIO(data), "r")
    except zipfile.BadZipFile as exc:
        bad_zip_reason = str(exc).strip() or "invalid ZIP container"
        _add_finding(
            "DOCX_BAD_ZIP_CONTAINER",
            "zip_structure",
            "critical",
            "confirmed_structural_error",
            "Corrupted or truncated ZIP central directory",
            bad_zip_reason,
            None,
            "zipfile failed to parse the ZIP end-of-central-directory or header structure cleanly.",
            "Severely damaged containers prevent bounded XML enumeration.",
        )
    else:
        with zf:
            try:
                scan = scan_zip_archive_safely(
                    zf,
                    max_entries=settings.docx_max_entries,
                    max_entry_uncompressed_bytes=settings.docx_max_entry_uncompressed_bytes,
                    max_total_uncompressed_bytes=settings.docx_max_total_uncompressed_bytes,
                    max_compression_ratio=settings.docx_max_compression_ratio,
                    raw_archive=data,
                    tolerate_crc_errors=True,
                )
            except DocxCommonError as exc:
                if exc.code in (
                    "DOCX_UNSAFE_ARCHIVE_PATH",
                    "DOCX_DUPLICATE_MEMBER",
                    "DOCX_RESOURCE_LIMIT_EXCEEDED",
                    "DOCX_XML_TOO_LARGE",
                    "DOCX_UNSAFE_XML",
                ):
                    raise DocxSecurityValidationError(exc.message, code=exc.code) from exc
                raise MalformedDocxError(exc.message) from exc

            # Prevent XLSX/PPTX upload to DOCX forensics
            if "xl/workbook.xml" in scan.members_by_lower:
                raise UnsupportedOfficeFormatError("XLSX")
            if "ppt/presentation.xml" in scan.members_by_lower:
                raise UnsupportedOfficeFormatError("PPTX")
            if "[content_types].xml" in scan.members_by_lower:
                try:
                    ct_root = read_and_parse_xml_member(
                        zf,
                        scan.members_by_lower["[content_types].xml"],
                        max_xml_bytes=settings.docx_max_xml_bytes,
                        max_compression_ratio=settings.docx_max_compression_ratio,
                    )
                    _, ct_overrides = parse_content_types_xml(ct_root)
                    for ct_val in ct_overrides.values():
                        if "spreadsheetml.sheet" in ct_val or "ms-excel.sheet" in ct_val:
                            raise UnsupportedOfficeFormatError("XLSX")
                        if "presentationml.presentation" in ct_val or "ms-powerpoint.presentation" in ct_val:
                            raise UnsupportedOfficeFormatError("PPTX")
                except DocxCommonError as exc:
                    if exc.code == "DOCX_UNSAFE_XML":
                        raise DocxSecurityValidationError(exc.message, code=exc.code) from exc
                    warnings.append(f"[Content_Types].xml parse issue: {exc.message}")

            try:
                details = inspect_docx_package_details(
                    zf,
                    scan,
                    max_xml_bytes=settings.docx_max_xml_bytes,
                    max_compression_ratio=settings.docx_max_compression_ratio,
                    raw_archive=data,
                )
            except DocxCommonError as exc:
                if exc.code == "DOCX_UNSAFE_XML":
                    raise DocxSecurityValidationError(exc.message, code=exc.code) from exc
                warnings.append(exc.message)

    if trailing_bytes > 0 and bad_zip_reason is None:
        _add_finding(
            "DOCX_TRAILING_BYTES_AFTER_EOCD",
            "zip_structure",
            "warning",
            "inconsistency_indicator",
            "Trailing payload bytes after ZIP End of Central Directory",
            f"{trailing_bytes} trailing byte(s) remain past EOCD terminator.",
            None,
            "Standard ZIP archives end immediately after EOCD + declared comment length; appended bytes can indicate appended data or hybrid containers.",
            "Benign transport wrappers occasionally append padding bytes.",
        )

    for crc_err in scan.crc_errors[:25]:
        _add_finding(
            f"DOCX_CRC_OR_STREAM_ERROR_{len(findings) + 1}",
            "zip_structure",
            "critical",
            "confirmed_structural_error",
            "Corrupt ZIP entry CRC-32 or DEFLATE stream",
            crc_err,
            None,
            "Entry decompression failed CRC-32 validation or encountered a truncated DEFLATE stream.",
            "Corrupted archive members may fail to open cleanly or trigger recovery prompts in Word.",
        )

    for hdr_err in scan.header_inconsistencies[:25]:
        _add_finding(
            f"DOCX_ZIP_HEADER_MISMATCH_{len(findings) + 1}",
            "zip_structure",
            "warning",
            "inconsistency_indicator",
            "Local ZIP header disagrees with Central Directory",
            hdr_err,
            None,
            "A mismatch between PK\\x03\\x04 local metadata and PK\\x01\\x02 central directory metadata indicates inconsistent ZIP serialization or header tampering.",
            "Some non-standard archivers write mismatched local metadata outside bit-3 data descriptors.",
        )

    if scan.max_entry_ratio >= 40.0:
        _add_finding(
            "DOCX_HIGH_COMPRESSION_RATIO",
            "zip_structure",
            "info",
            "informational_observation",
            "Elevated DEFLATE compression ratio observed",
            f"Maximum entry compression ratio {scan.max_entry_ratio:.2f}:1 (limit {settings.docx_max_compression_ratio}:1).",
            None,
            "Repetitive XML markup or zero-padded blobs compress at higher ratios than typical mixed media.",
            "High ratio below configured safety cap does not imply a ZIP bomb.",
        )

    if scan.has_encrypted_entries:
        _add_finding(
            "DOCX_ZIP_ENCRYPTED_ENTRIES",
            "zip_structure",
            "warning",
            "confirmed_structural_error",
            "ZIP-level encrypted entry flags present",
            "One or more ZIP entries declare general-purpose encryption bit 0x1.",
            None,
            "Encrypted ZIP members cannot be inspected or verified without keys.",
            "Standard Word password protection uses OLE2 EncryptedPackage rather than ZIP member encryption.",
        )

    # OPC topology & active-content + anomaly checks
    opc_topology = DocxOpcTopologySummary()
    indicators = DocxRiskIndicatorsSummary()
    main_part_path = "word/document.xml"
    main_content_type = DOCX_MIME_TYPE

    if details is not None:
        warnings.extend(details.warnings)
        main_part_path = details.main_part_path or "word/document.xml"
        main_content_type = details.main_content_type or DOCX_MIME_TYPE

        opc_topology = DocxOpcTopologySummary(
            has_content_types=details.has_content_types,
            has_root_rels=details.has_root_rels,
            has_main_document=details.has_main_document,
            main_part_path=details.main_part_path,
            orphan_parts=details.orphan_parts[:50],
            missing_relationship_targets=details.missing_relationship_targets[:50],
            core_props_present=details.core_properties.status != "not_present",
            app_props_present=details.app_properties.status != "not_present",
            custom_props_present=details.custom_properties.status != "not_present",
            custom_xml_parts=details.custom_xml_parts,
            signature_parts=details.signature_parts,
        )

        ext_targets = [r.target for r in details.external_relationships[:50]]
        has_unc = any(r.is_unc_or_local_path for r in details.external_relationships)
        emb_paths = [r.part_path for r in details.embedded_resources if r.category == "embedding"][:50]

        indicators = DocxRiskIndicatorsSummary(
            has_macros_or_vba=details.has_macros_or_vba,
            has_activex=details.has_activex,
            has_external_relationships=bool(details.external_relationships),
            external_relationship_targets=ext_targets,
            has_unc_external_targets=has_unc,
            has_remote_template=details.has_remote_template,
            has_dde_or_external_fields=bool(details.suspicious_field_instructions),
            embedded_object_count=details.embedded_object_count,
            embedded_object_paths=emb_paths,
            comment_count=details.collaboration.comment_count,
            tracked_change_count=details.collaboration.tracked_change_count,
            rsid_count=details.collaboration.rsid_count,
            has_signatures=bool(details.signature_parts),
        )

        if not details.has_content_types:
            _add_finding(
                "DOCX_MISSING_CONTENT_TYPES",
                "opc_consistency",
                "critical",
                "confirmed_structural_error",
                "Missing [Content_Types].xml package manifest",
                "Required OPC '[Content_Types].xml' part is absent.",
                "[Content_Types].xml",
                "ECMA-376 Open Packaging Conventions require [Content_Types].xml at the package root.",
                "Without [Content_Types].xml, compliant Word readers reject or repair the document.",
            )

        if not details.has_root_rels:
            _add_finding(
                "DOCX_MISSING_ROOT_RELS",
                "opc_consistency",
                "warning",
                "confirmed_structural_error",
                "Missing root _rels/.rels package relationships",
                "Required OPC '_rels/.rels' part is absent.",
                "_rels/.rels",
                "Root relationships bind the main officeDocument part and package property parts.",
                "Some tools fall back heuristically to word/document.xml.",
            )

        if not details.has_main_document:
            _add_finding(
                "DOCX_MISSING_MAIN_DOCUMENT",
                "opc_consistency",
                "critical",
                "confirmed_structural_error",
                "Missing WordprocessingML main document XML",
                f"Expected main document part '{main_part_path}' not present in ZIP.",
                main_part_path,
                "A valid DOCX package must contain a readable WordprocessingML main body part.",
                "Missing main part indicates an incomplete or damaged OOXML package.",
            )

        if details.missing_relationship_targets:
            _add_finding(
                "DOCX_MISSING_REL_TARGETS",
                "opc_consistency",
                "warning",
                "inconsistency_indicator",
                "Internal OPC relationship references missing archive part(s)",
                f"Missing targets ({len(details.missing_relationship_targets)}): {', '.join(details.missing_relationship_targets[:5])}",
                None,
                "An internal .rels target resolves to a part path absent from the ZIP central directory.",
                "Partially stripped packages sometimes leave stale relationship pointers.",
            )

        if details.orphan_parts:
            _add_finding(
                "DOCX_ORPHAN_PARTS",
                "opc_consistency",
                "warning",
                "inconsistency_indicator",
                "Unreferenced orphan package parts detected",
                f"{len(details.orphan_parts)} part(s) unreferenced from _rels/.rels: {', '.join(details.orphan_parts[:5])}",
                details.orphan_parts[0],
                "Files exist inside the ZIP archive with no incoming relationship chain from _rels/.rels.",
                "Some editors omit docProps or helper relationships; inspect orphan paths manually if unexpected.",
            )

        if details.has_macros_or_vba:
            _add_finding(
                "DOCX_VBA_MACROS_DETECTED",
                "active_content_indicators",
                "warning",
                "inconsistency_indicator",
                "VBA macro storage or macro-enabled content type detected",
                "Archive contains VBA macro binary parts (e.g. word/vbaProject.bin) or macro-enabled main content type.",
                "word/vbaProject.bin",
                "Standard .docx documents should not embed VBA macro projects; presence inside a .docx-named file indicates macro-capable active content or extension spoofing.",
                "Static analysis detects presence only and never executes VBA code.",
            )

        if details.has_activex:
            _add_finding(
                "DOCX_ACTIVEX_DETECTED",
                "active_content_indicators",
                "warning",
                "informational_observation",
                "Embedded ActiveX controls detected",
                "Parts detected under word/activeX/.",
                "word/activeX/",
                "ActiveX parts store binary/XML control bindings inside the document package.",
                "Controls are not instantiated or executed during inspection.",
            )

        if details.external_relationships:
            non_public_ext = [
                r for r in details.external_relationships if not r.is_public_https_hyperlink
            ]
            sample_target = (
                non_public_ext[0].target if non_public_ext else ext_targets[0]
            )
            _add_finding(
                "DOCX_EXTERNAL_RELATIONSHIPS",
                "external_relationships",
                "warning" if (has_unc or details.has_remote_template) else "info",
                "informational_observation",
                "External OPC relationship targets declared",
                f"{len(details.external_relationships)} external relationship(s) ({len(non_public_ext)} non-public/non-hyperlink); sample: {sample_target}",
                None,
                (
                    "External relationships include remote template/resource URIs, UNC paths, or non-HTTPS links outside the archive."
                    if non_public_ext
                    else "External relationships consist only of standard public HTTPS hyperlinks in document content."
                )
                + (" UNC or local file paths detected (potential credential-leakage risk if opened in Word)." if has_unc else ""),
                "External targets are never fetched or resolved by Metadata Cleaner.",
            )

        if details.suspicious_field_instructions:
            sample_part, sample_instr = details.suspicious_field_instructions[0]
            _add_finding(
                "DOCX_SUSPICIOUS_FIELD_CODES",
                "active_content_indicators",
                "warning",
                "inconsistency_indicator",
                "Dynamic field instruction indicator (DDE / external include)",
                f"Detected {len(details.suspicious_field_instructions)} field instruction(s); first in {sample_part}: {sample_instr[:140]}",
                sample_part,
                "Word field instructions containing DDE, DDEAUTO, INCLUDETEXT, or INCLUDEPICTURE can invoke external commands or links when opened/updated by Word.",
                "Presence of text inside w:instrText/w:fldSimple is reported statically and does not prove malicious execution.",
            )

        if details.embedded_object_count > 0:
            _add_finding(
                "DOCX_EMBEDDED_OBJECTS",
                "embedded_objects",
                "info",
                "informational_observation",
                "Embedded OLE/binary objects detected",
                f"{details.embedded_object_count} part(s) under word/embeddings/: {', '.join(emb_paths[:3])}",
                emb_paths[0] if emb_paths else "word/embeddings/",
                "Embedded objects may hold spreadsheets, PDFs, legacy OLE streams, or secondary metadata outside Word's docProps.",
                "Embedded object internals are not extracted or recursively executed here.",
            )

        if details.signature_parts:
            _add_finding(
                "DOCX_DIGITAL_SIGNATURES_PRESENT",
                "digital_signatures",
                "info",
                "informational_observation",
                "OOXML digital signature parts present",
                f"{len(details.signature_parts)} XML signature part(s): {', '.join(details.signature_parts[:3])}",
                details.signature_parts[0],
                "Package contains _xmlsignatures/ XMLDSig artifacts. Modifying any signed part without re-signing invalidates signatures.",
                "Cryptographic signature hashes and CA trust chains are not validated.",
            )

        # Metadata anomalies
        created_dt = _parse_utc_timestamp(details.core_properties.created)
        modified_dt = _parse_utc_timestamp(details.core_properties.modified)
        if created_dt and modified_dt and modified_dt < created_dt:
            _add_finding(
                "DOCX_MODIFIED_BEFORE_CREATED",
                "metadata_anomaly",
                "warning",
                "inconsistency_indicator",
                "Document modified timestamp precedes created timestamp",
                f"created={details.core_properties.created}, modified={details.core_properties.modified}",
                "docProps/core.xml",
                "dcterms:modified is earlier than dcterms:created in docProps/core.xml, indicating system clock skew or manual timestamp editing.",
                "Timestamp anomalies can stem from benign clock differences across editing machines.",
            )

        now_utc = datetime.now(timezone.utc)
        for label, ts in (("created", created_dt), ("modified", modified_dt)):
            if ts and ts > now_utc + timedelta(minutes=10):
                _add_finding(
                    f"DOCX_FUTURE_{label.upper()}_TIMESTAMP",
                    "metadata_anomaly",
                    "info",
                    "inconsistency_indicator",
                    f"Document {label} timestamp is in the future",
                    f"{label}={ts.strftime('%Y-%m-%dT%H:%M:%SZ')} compared against server UTC.",
                    "docProps/core.xml",
                    "A core property timestamp lies noticeably ahead of current UTC time.",
                    "Incorrect workstation clocks can produce future timestamps innocently.",
                )

        creator = details.core_properties.creator
        last_mod = details.core_properties.last_modified_by
        distinct_collab = set(details.collaboration.comment_authors) | set(details.collaboration.tracked_change_authors)
        if creator and last_mod and creator.strip().lower() != last_mod.strip().lower():
            _add_finding(
                "DOCX_AUTHOR_MODIFIER_DIFFER",
                "metadata_anomaly",
                "info",
                "informational_observation",
                "Creator differs from LastModifiedBy",
                f"dc:creator='{creator}' vs cp:lastModifiedBy='{last_mod}'",
                "docProps/core.xml",
                "Multiple user identities are recorded across creation and modification metadata.",
                "Normal collaborative workflows routinely show different creator and last-modifier names.",
            )
        elif creator and any(a.strip().lower() != creator.strip().lower() for a in distinct_collab):
            _add_finding(
                "DOCX_COLLABORATION_AUTHORS_DIFFER",
                "collaboration_artifacts",
                "info",
                "informational_observation",
                "Comment or tracked-change authors differ from core Creator",
                f"core Creator='{creator}', collaboration authors={sorted(distinct_collab)[:5]}",
                None,
                "Secondary author identities exist inside comments or revision markup even when omitted from core.xml.",
                "Standard review/comment workflows naturally introduce multiple author names.",
            )

        if details.custom_xml_parts > 0 or details.collaboration.doc_var_count > 0:
            _add_finding(
                "DOCX_HIDDEN_CUSTOM_STORES",
                "metadata_anomaly",
                "info",
                "informational_observation",
                "Hidden CustomXML or Document Variable stores present",
                f"customXml parts={details.custom_xml_parts}, w:docVar count={details.collaboration.doc_var_count}",
                None,
                "CustomXML parts and w:docVar elements can store vendor, DMS, or SharePoint properties hidden from basic property dialogs.",
                "Some Word documents depend on customXml bindings for structured content controls.",
            )

        rev_num: int | None = None
        if details.core_properties.revision and details.core_properties.revision.isdigit():
            rev_num = int(details.core_properties.revision)
        total_time = details.app_properties.total_time_minutes
        if rev_num is not None and rev_num <= 1 and total_time is not None and total_time > 240:
            _add_finding(
                "DOCX_REVISION_TIME_INCONSISTENCY",
                "metadata_anomaly",
                "info",
                "inconsistency_indicator",
                "Low revision number alongside unusually high TotalTime",
                f"cp:revision={rev_num}, app:TotalTime={total_time} minutes",
                "docProps/app.xml",
                "High cumulative editing time with minimal revision count can arise from metadata resets or automated document assembly.",
                "Editing time counters in app.xml are software-reported heuristics and vary across editors.",
            )

    counts = _count_findings(findings)

    structural_status: DocxStructuralStatus
    if bad_zip_reason is not None or scan.crc_errors or (details is not None and (not details.has_content_types or not details.has_main_document)):
        structural_status = "corrupted_or_truncated"
    elif scan.has_encrypted_entries:
        structural_status = "encrypted_locked"
    elif not extension_matches or declared_mime_matches is False:
        structural_status = "signature_mismatch"
    elif counts.confirmed_structural_errors > 0 or counts.inconsistency_indicators > 0 or counts.warning_count > 0:
        structural_status = "minor_anomalies"
    else:
        structural_status = "intact"

    zip_summary = DocxZipStructureSummary(
        magic_bytes_hex=magic_hex,
        extension_matches=extension_matches,
        declared_mime_matches=declared_mime_matches,
        entry_count=scan.entry_count,
        total_compressed_bytes=scan.total_compressed_bytes,
        total_uncompressed_bytes=scan.total_uncompressed_bytes,
        max_entry_ratio=scan.max_entry_ratio,
        leading_bytes_before_zip=leading_bytes,
        trailing_bytes_after_eocd=trailing_bytes,
        has_encrypted_entries=scan.has_encrypted_entries,
        crc_errors=scan.crc_errors[:25],
    )

    file_info = DocxFileInfo(
        filename=filename,
        declared_extension=ext,
        mime_type=DOCX_MIME_TYPE,
        size_bytes=size_bytes,
        sha256=sha256,
        entry_count=scan.entry_count,
        total_uncompressed_bytes=scan.total_uncompressed_bytes,
        main_part_path=main_part_path,
        main_content_type=main_content_type,
    )

    partial = bad_zip_reason is not None or bool(scan.crc_errors) or scan.has_encrypted_entries or bool(warnings)
    return DocxForensicsResponse(
        status="partial" if partial else "ok",
        structural_status=structural_status,
        file=file_info,
        zip_structure=zip_summary,
        opc_topology=opc_topology,
        indicators=indicators,
        findings=findings,
        counts=counts,
        warnings=warnings,
        limitations=limitations,
    )


def _count_findings(findings: list[DocxForensicFinding]) -> DocxForensicsCounts:
    return DocxForensicsCounts(
        critical_count=sum(1 for f in findings if f.severity == "critical"),
        warning_count=sum(1 for f in findings if f.severity == "warning"),
        info_count=sum(1 for f in findings if f.severity == "info"),
        confirmed_structural_errors=sum(
            1 for f in findings if f.certainty == "confirmed_structural_error"
        ),
        inconsistency_indicators=sum(
            1 for f in findings if f.certainty == "inconsistency_indicator"
        ),
        informational_observations=sum(
            1 for f in findings if f.certainty == "informational_observation"
        ),
    )
