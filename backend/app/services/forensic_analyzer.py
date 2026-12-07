"""Digital forensics orchestration service combining signature, container, and metadata analysis."""

import hashlib
from pathlib import Path

from app.core.config import Settings
from app.schemas.forensics import (
    FileIntegrityReport,
    ForensicFileInfo,
    ForensicFinding,
    ForensicFindingsCounts,
    ImageForensicsResponse,
    MetadataAnomaliesReport,
    SignatureAnalysisReport,
    StructuralStatus,
)
from app.schemas.inspect import ImageFormat
from app.services.container_forensics import analyze_container_structure
from app.services.exiftool_runner import ExifToolError, ExifToolRunner
from app.services.file_validation import (
    EXTENSION_TO_FORMAT,
    EmptyFileError,
    FORMAT_MIME_TYPES,
    FORMAT_SAFE_EXTENSIONS,
    FileTooLargeError,
    HEIC_BRANDS,
    PNG_SIGNATURE,
    UnsupportedFileTypeError,
    ValidatedImageUpload,
    sanitize_filename,
)
from app.services.image_inspector import build_inspection_response
from app.services.metadata_anomalies import analyze_metadata_anomalies

MIME_TO_FORMAT: dict[str, ImageFormat] = {
    "image/jpeg": "JPEG",
    "image/jpg": "JPEG",
    "image/pjpeg": "JPEG",
    "image/png": "PNG",
    "image/tiff": "TIFF",
    "image/x-tiff": "TIFF",
    "image/webp": "WebP",
    "image/heic": "HEIC",
    "image/heif": "HEIC",
    "image/heic-sequence": "HEIC",
    "image/heif-sequence": "HEIC",
}

GENERIC_BINARY_MIMES = {"", "application/octet-stream", "binary/octet-stream"}

FORENSIC_LIMITATIONS = [
    "Structural anomalies, trailing bytes, and metadata inconsistencies are diagnostic indicators, not proof of malicious tampering.",
    "Digital Forensics examines file signatures, containers, and metadata rather than pixel-level noise, ELA, or sensor pattern analysis.",
    "SHA-256 identifies exact file byte identity; matching metadata between two files does not imply identical bytes or pixels.",
]


def _detect_binary_format_for_forensics(data: bytes) -> ImageFormat:
    """Identify image format from magic bytes without rejecting malformed or truncated headers."""
    if data.startswith(b"\xff\xd8"):
        return "JPEG"
    if data.startswith(PNG_SIGNATURE) or data.startswith(b"\x89PNG"):
        return "PNG"
    if data[:4] in {b"II*\x00", b"MM\x00*"}:
        return "TIFF"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "WebP"
    if len(data) >= 12 and data[4:8] == b"ftyp":
        major = data[8:12]
        if major in HEIC_BRANDS:
            return "HEIC"
        box_size = int.from_bytes(data[:4], "big")
        comp_end = min(box_size, len(data))
        for off in range(16, comp_end - 3, 4):
            if data[off : off + 4] in HEIC_BRANDS:
                return "HEIC"

    raise UnsupportedFileTypeError()


def _normalize_mime_header(raw_mime: str | None) -> str | None:
    if not raw_mime:
        return None
    cleaned = raw_mime.split(";", 1)[0].strip().lower()
    return cleaned or None


def analyze_image_forensics(
    *,
    raw_filename: str | None,
    declared_mime_type: str | None,
    data: bytes,
    settings: Settings,
) -> ImageForensicsResponse:
    """Analyze file signature, container structure, integrity, and metadata anomalies safely."""
    size_bytes = len(data)
    if size_bytes == 0:
        raise EmptyFileError()
    if size_bytes > settings.max_upload_size_bytes:
        raise FileTooLargeError(size_bytes=size_bytes, max_bytes=settings.max_upload_size_bytes)

    filename = sanitize_filename(raw_filename)
    ext = Path(filename).suffix.lower() or None
    normalized_mime = _normalize_mime_header(declared_mime_type)

    detected_format = _detect_binary_format_for_forensics(data)
    detected_mime = FORMAT_MIME_TYPES[detected_format]
    safe_ext = FORMAT_SAFE_EXTENSIONS[detected_format]
    sha256_digest = hashlib.sha256(data).hexdigest()

    expected_from_ext = EXTENSION_TO_FORMAT.get(ext) if ext else None
    extension_mismatch = expected_from_ext is not None and expected_from_ext != detected_format

    expected_from_mime = MIME_TO_FORMAT.get(normalized_mime) if normalized_mime else None
    mime_is_generic = (normalized_mime or "") in GENERIC_BINARY_MIMES
    mime_mismatch = (
        normalized_mime is not None
        and not mime_is_generic
        and expected_from_mime != detected_format
    )

    findings: list[ForensicFinding] = []
    warnings: list[str] = []

    if extension_mismatch:
        findings.append(
            ForensicFinding(
                id="sig_extension_mismatch",
                category="file_signature",
                severity="warning",
                certainty="confirmed_structural_error",
                title="Filename extension conflicts with detected file signature",
                evidence=(
                    f"Filename extension '{ext}' implies {expected_from_ext}, "
                    f"but magic bytes ({data[:8].hex(' ')}) match {detected_format}."
                ),
                byte_offset=0,
                technical_explanation="File extension metadata does not match the actual binary container signature.",
                limitation_note="Frequently caused by renamed files or incorrect download extensions rather than malicious spoofing.",
            )
        )
    elif ext is not None and expected_from_ext is None:
        findings.append(
            ForensicFinding(
                id="sig_unrecognized_extension",
                category="file_signature",
                severity="info",
                certainty="informational_observation",
                title="Unrecognized filename extension for image container",
                evidence=f"Extension '{ext}' is not mapped to standard raster image types while content is {detected_format}.",
                byte_offset=0,
                technical_explanation="Non-standard file extension used on an image binary.",
                limitation_note="Client filenames can be changed arbitrarily outside the container.",
            )
        )

    if mime_mismatch:
        findings.append(
            ForensicFinding(
                id="sig_mime_mismatch",
                category="file_signature",
                severity="warning",
                certainty="inconsistency_indicator",
                title="Declared MIME type disagrees with detected binary format",
                evidence=(
                    f"Declared Content-Type '{normalized_mime}' conflicts with detected format "
                    f"{detected_format} ({detected_mime})."
                ),
                byte_offset=0,
                technical_explanation="HTTP Content-Type is a client-supplied label and did not match the uploaded magic bytes.",
                limitation_note="Browsers and upload clients sometimes supply imprecise MIME headers.",
            )
        )

    # 1. Deterministic container forensics
    container_res = analyze_container_structure(detected_format=detected_format, data=data)
    findings.extend(container_res.findings)

    # 2. ExifTool metadata extraction + anomaly checks (degrade safely on corrupt files)
    exif_width: int | None = None
    exif_height: int | None = None
    metadata_anomalies = MetadataAnomaliesReport(exiftool_checked=False)

    try:
        runner = ExifToolRunner(settings)
        raw_exif = runner.extract_metadata(content=data, safe_extension=safe_ext)
        synthetic_valid = ValidatedImageUpload(
            filename=filename,
            declared_extension=ext,
            detected_format=detected_format,
            mime_type=detected_mime,
            safe_extension=safe_ext,
            size_bytes=size_bytes,
            content=data,
        )
        inspection = build_inspection_response(
            validated=synthetic_valid,
            exiftool_result=raw_exif,
        )
        exif_width = inspection.file.width
        exif_height = inspection.file.height

        ref_width = container_res.container_width or exif_width
        ref_height = container_res.container_height or exif_height
        metadata_anomalies, meta_findings = analyze_metadata_anomalies(
            inspection=inspection,
            container_width=ref_width,
            container_height=ref_height,
        )
        findings.extend(meta_findings)
        for w in inspection.warnings:
            if w not in warnings:
                warnings.append(w)
    except ExifToolError as exc:
        warnings.append(
            f"ExifTool metadata extraction did not complete on this file ({exc.message}); "
            "structural container findings remain valid."
        )

    resolved_width = container_res.container_width or exif_width
    resolved_height = container_res.container_height or exif_height

    # 3. Aggregate counts and overall structural status
    critical_count = sum(1 for f in findings if f.severity == "critical")
    warning_count = sum(1 for f in findings if f.severity == "warning")
    info_count = sum(1 for f in findings if f.severity == "info")
    confirmed_errors = sum(
        1 for f in findings if f.certainty == "confirmed_structural_error"
    )
    inconsistencies = sum(
        1 for f in findings if f.certainty == "inconsistency_indicator"
    )
    observations = sum(
        1 for f in findings if f.certainty == "informational_observation"
    )

    if container_res.has_confirmed_error or container_res.truncated:
        structural_status: StructuralStatus = "corrupted_or_truncated"
    elif extension_mismatch or mime_mismatch:
        structural_status = "signature_mismatch"
    elif container_res.has_minor_anomaly or inconsistencies > 0:
        structural_status = "minor_anomalies"
    else:
        structural_status = "intact"

    signature_matches_mime: bool | None = (
        None
        if (normalized_mime is None or mime_is_generic)
        else not mime_mismatch
    )

    return ImageForensicsResponse(
        status="partial" if warnings else "ok",
        file=ForensicFileInfo(
            filename=filename,
            declared_extension=ext,
            declared_mime_type=normalized_mime,
            detected_format=detected_format,
            detected_mime_type=detected_mime,
            size_bytes=size_bytes,
            width=resolved_width,
            height=resolved_height,
        ),
        integrity=FileIntegrityReport(
            sha256=sha256_digest,
            structural_status=structural_status,
            signature_matches_extension=not extension_mismatch,
            signature_matches_declared_mime=signature_matches_mime,
            complete_container=container_res.complete_container,
            truncated=container_res.truncated,
            trailing_bytes_count=container_res.trailing_bytes_count,
            note="SHA-256 digest verifies exact uploaded byte identity independently of container metadata.",
        ),
        signature_analysis=SignatureAnalysisReport(
            magic_bytes_hex=data[:8].hex(" "),
            detected_format=detected_format,
            expected_format_from_extension=expected_from_ext,
            expected_format_from_mime=expected_from_mime,
            extension_mismatch=extension_mismatch,
            mime_mismatch=mime_mismatch,
        ),
        structure=container_res.structure,
        metadata_anomalies=metadata_anomalies,
        findings=findings,
        counts=ForensicFindingsCounts(
            critical_count=critical_count,
            warning_count=warning_count,
            info_count=info_count,
            confirmed_structural_errors=confirmed_errors,
            inconsistency_indicators=inconsistencies,
            informational_observations=observations,
        ),
        warnings=warnings,
        limitations=list(FORENSIC_LIMITATIONS),
    )
