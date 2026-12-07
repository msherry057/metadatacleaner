"""Metadata removal orchestration and post-clean verification service."""

import hashlib
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps

from app.core.config import Settings
from app.schemas.clean import (
    CleaningStatus,
    DownloadInfo,
    IccProfileHandling,
    IccProfileStatus,
    ImageCleanResponse,
    VerificationResult,
)
from app.schemas.inspect import ImageFormat, ImageInspectionResponse
from app.services.cleaned_file_store import CleanedFileStore
from app.services.exiftool_runner import ExifToolError, ExifToolExecutionError, ExifToolRunner
from app.services.file_validation import detect_and_validate_format, validate_uploaded_image
from app.services.image_inspector import build_inspection_response
from app.services.tag_classification import (
    extract_identifying_category_presence,
    parse_exif_orientation_code,
    partition_tags_by_classification,
)


class PostCleanVerificationError(ExifToolExecutionError):
    """Raised when the cleaned output file fails structural or ExifTool verification."""

    def __init__(self, message: str) -> None:
        super().__init__(
            message,
            status_code=502,
            code="POST_CLEAN_VERIFICATION_FAILED",
        )


def _collect_unverified_categories(inspection: ImageInspectionResponse) -> list[str]:
    cats = inspection.categories
    unverified_statuses = {"unreadable", "not_checked", "unsupported", "extraction_failed"}
    checks = (
        ("exif", cats.exif.status),
        ("gps", cats.gps.status),
        ("iptc", cats.iptc.status),
        ("xmp", cats.xmp.status),
        ("additional", cats.additional.status),
    )
    return [name for name, status in checks if status in unverified_statuses]


def _build_cleaned_filename(original_filename: str, safe_extension: str) -> str:
    stem = Path(original_filename).stem.strip() or "image"
    return f"{stem}_cleaned{safe_extension}"


def _format_dimensions(inspection: ImageInspectionResponse) -> str | None:
    width = inspection.file.width
    height = inspection.file.height
    if width is not None and height is not None:
        return f"{width}x{height}"
    return None


_TRANSPOSE_BY_CODE: dict[int, Image.Transpose] = {
    2: Image.Transpose.FLIP_LEFT_RIGHT,
    3: Image.Transpose.ROTATE_180,
    4: Image.Transpose.FLIP_TOP_BOTTOM,
    5: Image.Transpose.TRANSPOSE,
    6: Image.Transpose.ROTATE_270,
    7: Image.Transpose.TRANSVERSE,
    8: Image.Transpose.ROTATE_90,
}


def _normalize_image_orientation_pixels(
    *,
    content: bytes,
    detected_format: ImageFormat,
    preserve_icc: bool,
    orientation_code: int | None,
) -> tuple[bytes, bool, bool, list[str]]:
    """Apply non-default EXIF Orientation directly to pixel data before stripping Orientation tags."""
    if orientation_code is None or orientation_code == 1:
        return content, False, False, []

    rotated_90_270 = orientation_code in {5, 6, 7, 8}
    if detected_format == "HEIC" and ".heic" not in Image.registered_extensions():
        return (
            content,
            False,
            False,
            [
                "Non-default Orientation metadata was present on a HEIC image, but HEIF pixel decoding is unavailable in this environment; output Orientation tag may be stripped without pixel rotation."
            ],
        )

    pil_formats: dict[ImageFormat, str] = {
        "JPEG": "JPEG",
        "PNG": "PNG",
        "TIFF": "TIFF",
        "WebP": "WEBP",
    }
    target_format = pil_formats.get(detected_format)
    if target_format is None:
        return content, False, False, []

    try:
        with Image.open(BytesIO(content)) as img:
            raw_exif_orient = img.getexif().get(0x0112)
            if isinstance(raw_exif_orient, int) and 2 <= raw_exif_orient <= 8:
                transposed = ImageOps.exif_transpose(img)
                rotated_90_270 = raw_exif_orient in {5, 6, 7, 8}
            else:
                op = _TRANSPOSE_BY_CODE.get(orientation_code)
                if op is None:
                    return content, False, False, []
                transposed = img.transpose(op)

            icc_bytes = img.info.get("icc_profile") if preserve_icc else None
            save_kwargs: dict[str, Any] = {"format": target_format}
            if target_format == "JPEG":
                if transposed.mode not in ("RGB", "L"):
                    transposed = transposed.convert("RGB")
                save_kwargs.update({"quality": 95, "subsampling": 0})
            elif target_format == "WEBP":
                save_kwargs["quality"] = 95
            elif target_format == "TIFF":
                save_kwargs["compression"] = "tiff_deflate"

            if icc_bytes:
                save_kwargs["icc_profile"] = icc_bytes

            out_buf = BytesIO()
            transposed.save(out_buf, **save_kwargs)
            return out_buf.getvalue(), True, rotated_90_270, []
    except Exception:
        return (
            content,
            False,
            False,
            [
                "Non-default EXIF Orientation metadata was stripped, but pixel-level orientation normalization could not be applied to this image."
            ],
        )


def _evaluate_icc_handling(
    *,
    remove_icc: bool,
    original_present: bool,
    cleaned_present: bool,
) -> IccProfileHandling:
    requested_action = "remove" if remove_icc else "preserve"

    if not original_present:
        return IccProfileHandling(
            requested_action=requested_action,
            original_present=False,
            cleaned_present=cleaned_present,
            status="not_present",
            note="No embedded ICC color profile was present in the original image.",
        )

    if not remove_icc:
        if cleaned_present:
            return IccProfileHandling(
                requested_action="preserve",
                original_present=True,
                cleaned_present=True,
                status="preserved",
                note="Embedded ICC color profile was preserved to maintain color accuracy.",
            )
        return IccProfileHandling(
            requested_action="preserve",
            original_present=True,
            cleaned_present=False,
            status="removed_unexpectedly",
            note="ICC color profile was present originally but could not be retained in the cleaned file.",
        )

    if not cleaned_present:
        return IccProfileHandling(
            requested_action="remove",
            original_present=True,
            cleaned_present=False,
            status="removed",
            note="Embedded ICC color profile was explicitly removed as requested.",
        )

    return IccProfileHandling(
        requested_action="remove",
        original_present=True,
        cleaned_present=True,
        status="failed_to_remove",
        note="ICC color profile removal was requested, but ICC profile tags remain in the cleaned file.",
    )


def _filter_clean_warnings(
    raw_warnings: list[str],
    *,
    icc_handling: IccProfileHandling,
) -> list[str]:
    filtered: list[str] = []
    for warning in raw_warnings:
        # ExifTool emits this warning whenever -all= runs, even if -tagsfromfile @ -icc_profile
        # immediately restores the ICC profile. Only keep it if ICC was actually removed.
        if (
            "icc_profile deleted" in warning.lower()
            and icc_handling.status == "preserved"
        ):
            continue
        if warning not in filtered:
            filtered.append(warning)
    return filtered


def clean_uploaded_image(
    *,
    raw_filename: str | None,
    data: bytes,
    remove_icc: bool,
    settings: Settings,
    store: CleanedFileStore,
) -> ImageCleanResponse:
    """Validate an uploaded image, strip metadata safely, verify output, and stage download."""
    validated = validate_uploaded_image(
        raw_filename=raw_filename,
        data=data,
        max_upload_size_bytes=settings.max_upload_size_bytes,
    )

    runner = ExifToolRunner(settings)

    # 1. Pre-clean inspection of the original upload (unmodified bytes)
    original_raw = runner.extract_metadata(
        content=validated.content,
        safe_extension=validated.safe_extension,
    )
    original_inspection = build_inspection_response(
        validated=validated,
        exiftool_result=original_raw,
    )
    original_icc_present = bool(original_inspection.categories.technical.icc_profile)

    # 2. Normalize non-default EXIF Orientation into pixels before stripping tags
    orig_orientation_code = parse_exif_orientation_code(
        original_inspection.categories.exif.orientation
    )
    if orig_orientation_code is None:
        orig_orientation_code = parse_exif_orientation_code(
            original_inspection.categories.technical.orientation
        )
    bytes_to_clean, orientation_normalized, orientation_swapped_axes, orient_warnings = (
        _normalize_image_orientation_pixels(
            content=validated.content,
            detected_format=validated.detected_format,
            preserve_icc=not remove_icc,
            orientation_code=orig_orientation_code,
        )
    )

    # 3. Clean metadata into a separate temporary output file
    clean_result = runner.clean_metadata(
        content=bytes_to_clean,
        safe_extension=validated.safe_extension,
        preserve_icc=not remove_icc,
        has_icc_profile=original_icc_present,
    )

    # 3. Structural & ExifTool post-clean verification on the cleaned bytes
    try:
        cleaned_format = detect_and_validate_format(clean_result.cleaned_bytes)
        if cleaned_format != validated.detected_format:
            raise PostCleanVerificationError(
                f"Cleaned file format '{cleaned_format}' does not match original '{validated.detected_format}'."
            )
        cleaned_raw = runner.extract_metadata(
            content=clean_result.cleaned_bytes,
            safe_extension=validated.safe_extension,
        )
    except ExifToolError as exc:
        raise PostCleanVerificationError(
            f"Post-clean verification failed: {exc.message}"
        ) from exc
    except Exception as exc:
        raise PostCleanVerificationError(
            f"Cleaned output failed structural validation: {exc}"
        ) from exc

    cleaned_filename = _build_cleaned_filename(
        validated.filename,
        validated.safe_extension,
    )
    cleaned_validated = validate_uploaded_image(
        raw_filename=cleaned_filename,
        data=clean_result.cleaned_bytes,
        max_upload_size_bytes=settings.max_upload_size_bytes,
    )
    cleaned_inspection = build_inspection_response(
        validated=cleaned_validated,
        exiftool_result=cleaned_raw,
    )

    # 4. Compare original vs cleaned metadata categories & tags
    original_presence = extract_identifying_category_presence(original_inspection)
    cleaned_presence = extract_identifying_category_presence(cleaned_inspection)

    categories_processed = list(original_presence.keys())
    if remove_icc:
        categories_processed.append("icc_profile")

    categories_removed = [
        name
        for name in original_presence
        if original_presence[name] and not cleaned_presence[name]
    ]
    categories_remaining = [
        name for name in cleaned_presence if cleaned_presence[name]
    ]
    categories_not_verified = _collect_unverified_categories(cleaned_inspection)

    cleaned_icc_present = bool(cleaned_inspection.categories.technical.icc_profile)
    icc_handling = _evaluate_icc_handling(
        remove_icc=remove_icc,
        original_present=original_icc_present,
        cleaned_present=cleaned_icc_present,
    )
    if icc_handling.status == "removed":
        categories_removed.append("icc_profile")
    elif icc_handling.status == "failed_to_remove":
        categories_remaining.append("icc_profile")

    original_identifying_tags, _ = partition_tags_by_classification(
        original_inspection.raw_tags
    )
    cleaned_identifying_tags, cleaned_technical_tags = partition_tags_by_classification(
        cleaned_inspection.raw_tags
    )
    technical_tags_retained = [tag.qualified_name for tag in cleaned_technical_tags]
    remaining_identifying_names = [
        tag.qualified_name for tag in cleaned_identifying_tags
    ]

    orig_dims = _format_dimensions(original_inspection)
    clean_dims = _format_dimensions(cleaned_inspection)
    orig_w = original_inspection.file.width
    orig_h = original_inspection.file.height
    clean_w = cleaned_inspection.file.width
    clean_h = cleaned_inspection.file.height

    if (
        orig_w is None
        or orig_h is None
        or clean_w is None
        or clean_h is None
    ):
        dimensions_preserved = False
        if "dimensions" not in categories_not_verified:
            categories_not_verified.append("dimensions")
    else:
        expected_w = orig_h if orientation_swapped_axes else orig_w
        expected_h = orig_w if orientation_swapped_axes else orig_h
        dimensions_preserved = clean_w == expected_w and clean_h == expected_h

    has_remaining_identifying = (
        len(cleaned_identifying_tags) > 0
        or len(categories_remaining) > 0
        or icc_handling.status in {"removed_unexpectedly", "failed_to_remove"}
    )

    if categories_not_verified:
        verification_status = "verification_failed"
        verified = False
        cleaning_status: CleaningStatus = "cleaned_partial"
    elif has_remaining_identifying:
        verification_status = "remaining_metadata_detected"
        verified = True
        cleaning_status = "cleaned_partial"
    elif not any(original_presence.values()) and not (
        remove_icc and original_icc_present
    ):
        verification_status = "verified_clean"
        verified = True
        cleaning_status = "cleaned_no_identifying_metadata"
    else:
        verification_status = "verified_clean"
        verified = True
        cleaning_status = "cleaned_verified"

    warnings = _filter_clean_warnings(
        original_inspection.warnings
        + orient_warnings
        + clean_result.stderr_messages
        + cleaned_inspection.warnings,
        icc_handling=icc_handling,
    )
    if icc_handling.status in {"removed_unexpectedly", "failed_to_remove"}:
        warnings.append(icc_handling.note)
    if orientation_normalized and orientation_swapped_axes and dimensions_preserved:
        warnings.append(
            f"Normalized pixel orientation before removing EXIF Orientation tag; stored pixel dimensions updated from {orig_dims} to {clean_dims}."
        )
    elif not dimensions_preserved:
        warnings.append(
            f"Image dimensions could not be verified as preserved ({orig_dims} -> {clean_dims})."
        )

    limitations = [
        "Technical and container tags required for image decoding (such as File, JFIF, PNG, or RIFF headers) remain present and are not personal metadata.",
        "Metadata stripping does not alter pixel data, remove visual watermarks, or detect steganographic payloads.",
    ]
    if icc_handling.status == "preserved":
        limitations.append(
            "Embedded ICC color profile tags were intentionally preserved to avoid color shifts; set remove_icc=true to strip them."
        )

    # 5. Store cleaned bytes in ephemeral memory for secure download
    stored = store.put(
        filename=cleaned_filename,
        mime_type=validated.mime_type,
        content=clean_result.cleaned_bytes,
    )

    original_sha256 = hashlib.sha256(validated.content).hexdigest()
    cleaned_sha256 = hashlib.sha256(clean_result.cleaned_bytes).hexdigest()

    return ImageCleanResponse(
        original_filename=validated.filename,
        cleaned_filename=cleaned_filename,
        original_size_bytes=validated.size_bytes,
        cleaned_size_bytes=len(clean_result.cleaned_bytes),
        original_sha256=original_sha256,
        cleaned_sha256=cleaned_sha256,
        detected_format=validated.detected_format,
        cleaning_status=cleaning_status,
        engine=cleaned_inspection.engine,
        categories_processed=categories_processed,
        categories_removed=categories_removed,
        categories_remaining=categories_remaining,
        categories_not_verified=categories_not_verified,
        icc_profile_handling=icc_handling,
        verification=VerificationResult(
            verified=verified,
            status=verification_status,
            dimensions_preserved=dimensions_preserved,
            original_dimensions=orig_dims,
            cleaned_dimensions=clean_dims,
            original_total_tags=original_inspection.counts.total_tags,
            cleaned_total_tags=cleaned_inspection.counts.total_tags,
            original_identifying_tag_count=len(original_identifying_tags),
            cleaned_identifying_tag_count=len(cleaned_identifying_tags),
            technical_tags_retained=technical_tags_retained,
            remaining_identifying_tags=remaining_identifying_names,
        ),
        warnings=warnings,
        limitations=limitations,
        download=DownloadInfo(
            download_token=stored.token,
            download_url=f"{settings.api_v1_prefix}/clean/download/{stored.token}",
            filename=stored.filename,
            mime_type=stored.mime_type,
            size_bytes=len(stored.content),
            expires_in_seconds=settings.cleaned_download_ttl_seconds,
        ),
    )
