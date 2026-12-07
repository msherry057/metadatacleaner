"""Side-by-side image file comparison service (binary, hash, technical, and privacy diff)."""

import hashlib
import math
from typing import Any

from app.core.config import Settings
from app.schemas.compare import (
    BinaryComparisonSummary,
    CompareFileSide,
    CompareSideTagCounts,
    ComparisonCountsSummary,
    ComparisonVerdict,
    IccComparisonStatus,
    ImageCompareResponse,
    MetadataDiffEntry,
    MetadataDiffGroups,
    PrivacyComparison,
    TechnicalComparison,
    TechnicalDiffStatus,
    TechnicalPropertyDiff,
)
from app.schemas.inspect import EngineInfo, ImageInspectionResponse, RawMetadataTag
from app.services.exiftool_runner import ExifToolRunner
from app.services.file_validation import (
    FileValidationError,
    ValidatedImageUpload,
    validate_uploaded_image,
)
from app.services.image_inspector import build_inspection_response
from app.services.tag_classification import (
    classify_tag,
    extract_identifying_category_presence,
    partition_tags_by_classification,
)


def _validate_side(
    *,
    field_name: str,
    raw_filename: str | None,
    data: bytes,
    max_upload_size_bytes: int,
) -> ValidatedImageUpload:
    try:
        return validate_uploaded_image(
            raw_filename=raw_filename,
            data=data,
            max_upload_size_bytes=max_upload_size_bytes,
        )
    except FileValidationError as exc:
        exc.details = {**exc.details, "field": field_name}
        raise


def _values_equal(a: Any, b: Any) -> bool:
    """Compare metadata values accurately, distinguishing bool from int and handling nested types."""
    if type(a) is bool or type(b) is bool:
        return type(a) is type(b) and a == b

    if a is None or b is None:
        return a is b

    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        if isinstance(a, float) and math.isnan(a):
            return isinstance(b, float) and math.isnan(b)
        if isinstance(b, float) and math.isnan(b):
            return False
        return a == b

    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_values_equal(x, y) for x, y in zip(a, b))

    if isinstance(a, dict) and isinstance(b, dict):
        if a.keys() != b.keys():
            return False
        return all(_values_equal(a[key], b[key]) for key in a)

    return type(a) is type(b) and a == b


def _index_tags(
    tags: list[RawMetadataTag],
) -> tuple[list[tuple[str, int]], dict[tuple[str, int], RawMetadataTag]]:
    """Index tags by (qualified_name, 1-based occurrence) to preserve duplicate tags deterministically."""
    ordered_keys: list[tuple[str, int]] = []
    indexed: dict[tuple[str, int], RawMetadataTag] = {}
    counts: dict[str, int] = {}

    for tag in tags:
        occurrence = counts.get(tag.qualified_name, 0) + 1
        counts[tag.qualified_name] = occurrence
        key = (tag.qualified_name, occurrence)
        ordered_keys.append(key)
        indexed[key] = tag

    return ordered_keys, indexed


def _format_dimensions_value(inspection: ImageInspectionResponse) -> str | None:
    width = inspection.file.width
    height = inspection.file.height
    if width is not None and height is not None:
        return f"{width}x{height}"
    return None


def _format_resolution_value(resolution: dict[str, Any]) -> str | None:
    if not resolution:
        return None
    x_res = resolution.get("x_resolution")
    y_res = resolution.get("y_resolution")
    unit_label = resolution.get("unit_label")
    if x_res is not None and y_res is not None:
        base = f"{x_res} x {y_res}"
    elif x_res is not None:
        base = f"X: {x_res}"
    elif y_res is not None:
        base = f"Y: {y_res}"
    else:
        base = str(unit_label or "Present")
        return base
    return f"{base} ({unit_label})" if unit_label else base


def _format_icc_value(icc_profile: dict[str, Any]) -> str | None:
    if not icc_profile:
        return None
    desc = (
        icc_profile.get("ProfileDescription")
        or icc_profile.get("DeviceModelDesc")
        or icc_profile.get("ProfileClass")
    )
    tag_count = len(icc_profile)
    if desc:
        return f"{desc} ({tag_count} tags)"
    return f"Present ({tag_count} tags)"


def _classify_property_diff(
    value_a: Any,
    value_b: Any,
    *,
    equal_override: bool | None = None,
) -> TechnicalDiffStatus:
    present_a = value_a is not None
    present_b = value_b is not None
    if not present_a and not present_b:
        return "not_present"
    if present_a and not present_b:
        return "only_in_a"
    if not present_a and present_b:
        return "only_in_b"
    is_equal = equal_override if equal_override is not None else _values_equal(value_a, value_b)
    return "same" if is_equal else "changed"


def _evaluate_icc_comparison(
    icc_a: dict[str, Any],
    icc_b: dict[str, Any],
) -> tuple[bool, IccComparisonStatus]:
    present_a = bool(icc_a)
    present_b = bool(icc_b)
    if not present_a and not present_b:
        return True, "not_present"
    if present_a and not present_b:
        return False, "removed_in_b"
    if not present_a and present_b:
        return False, "added_in_b"
    if _values_equal(icc_a, icc_b):
        return True, "both_present_identical"
    return False, "both_present_different"


def _build_technical_comparison(
    inspection_a: ImageInspectionResponse,
    inspection_b: ImageInspectionResponse,
) -> tuple[TechnicalComparison, bool]:
    file_a = inspection_a.file
    file_b = inspection_b.file
    tech_a = inspection_a.categories.technical
    tech_b = inspection_b.categories.technical

    format_match = file_a.detected_format == file_b.detected_format
    mime_type_match = file_a.mime_type == file_b.mime_type

    dims_a = _format_dimensions_value(inspection_a)
    dims_b = _format_dimensions_value(inspection_b)
    dimensions_known_and_equal = (
        file_a.width is not None
        and file_a.height is not None
        and file_a.width == file_b.width
        and file_a.height == file_b.height
    )

    color_space_match = _values_equal(tech_a.color_space, tech_b.color_space)
    icc_profile_match, icc_status = _evaluate_icc_comparison(
        tech_a.icc_profile,
        tech_b.icc_profile,
    )

    res_a = _format_resolution_value(tech_a.resolution)
    res_b = _format_resolution_value(tech_b.resolution)
    res_equal = _values_equal(tech_a.resolution, tech_b.resolution)

    icc_label_a = _format_icc_value(tech_a.icc_profile)
    icc_label_b = _format_icc_value(tech_b.icc_profile)

    properties = [
        TechnicalPropertyDiff(
            key="detected_format",
            label="Format",
            value_a=file_a.detected_format,
            value_b=file_b.detected_format,
            status=_classify_property_diff(file_a.detected_format, file_b.detected_format),
        ),
        TechnicalPropertyDiff(
            key="mime_type",
            label="MIME Type",
            value_a=file_a.mime_type,
            value_b=file_b.mime_type,
            status=_classify_property_diff(file_a.mime_type, file_b.mime_type),
        ),
        TechnicalPropertyDiff(
            key="size_bytes",
            label="File Size (bytes)",
            value_a=file_a.size_bytes,
            value_b=file_b.size_bytes,
            status=_classify_property_diff(file_a.size_bytes, file_b.size_bytes),
        ),
        TechnicalPropertyDiff(
            key="dimensions",
            label="Dimensions",
            value_a=dims_a,
            value_b=dims_b,
            status=_classify_property_diff(dims_a, dims_b),
        ),
        TechnicalPropertyDiff(
            key="color_space",
            label="Color Space",
            value_a=tech_a.color_space,
            value_b=tech_b.color_space,
            status=_classify_property_diff(tech_a.color_space, tech_b.color_space),
        ),
        TechnicalPropertyDiff(
            key="icc_profile",
            label="ICC Profile",
            value_a=icc_label_a,
            value_b=icc_label_b,
            status=_classify_property_diff(
                icc_label_a,
                icc_label_b,
                equal_override=icc_profile_match if (icc_label_a and icc_label_b) else None,
            ),
        ),
        TechnicalPropertyDiff(
            key="resolution",
            label="Resolution",
            value_a=res_a,
            value_b=res_b,
            status=_classify_property_diff(
                res_a,
                res_b,
                equal_override=res_equal if (res_a and res_b) else None,
            ),
        ),
        TechnicalPropertyDiff(
            key="compression",
            label="Compression",
            value_a=tech_a.compression,
            value_b=tech_b.compression,
            status=_classify_property_diff(tech_a.compression, tech_b.compression),
        ),
        TechnicalPropertyDiff(
            key="bit_depth",
            label="Bit Depth",
            value_a=tech_a.bit_depth,
            value_b=tech_b.bit_depth,
            status=_classify_property_diff(tech_a.bit_depth, tech_b.bit_depth),
        ),
        TechnicalPropertyDiff(
            key="orientation",
            label="Orientation",
            value_a=tech_a.orientation,
            value_b=tech_b.orientation,
            status=_classify_property_diff(tech_a.orientation, tech_b.orientation),
        ),
    ]

    technical = TechnicalComparison(
        format_match=format_match,
        mime_type_match=mime_type_match,
        dimensions_match=dimensions_known_and_equal,
        color_space_match=color_space_match,
        icc_profile_match=icc_profile_match,
        icc_profile_status=icc_status,
        properties=properties,
    )
    return technical, dimensions_known_and_equal


def _build_privacy_summary_note(
    *,
    binary_equal: bool,
    identifying_a: int,
    identifying_b: int,
    categories_removed: list[str],
    categories_added: list[str],
    categories_still_present: list[str],
) -> str:
    if binary_equal:
        if identifying_a == 0:
            return "Both files are byte-for-byte identical with 0 identifying metadata tags detected."
        return (
            f"Both files are byte-for-byte identical ({identifying_a} identifying "
            "metadata tags present in each file)."
        )

    if identifying_a > 0 and identifying_b == 0:
        return (
            f"All {identifying_a} identifying metadata tags present in File A are absent in File B."
        )

    if identifying_a == 0 and identifying_b == 0:
        return "Neither File A nor File B contains identifying metadata tags."

    if identifying_b < identifying_a:
        removed_part = (
            f" Categories removed: {', '.join(categories_removed)}."
            if categories_removed
            else ""
        )
        still_part = (
            f" Categories still present in File B: {', '.join(categories_still_present)}."
            if categories_still_present
            else ""
        )
        return (
            f"Identifying metadata decreased from {identifying_a} tags in File A "
            f"to {identifying_b} tags in File B.{removed_part}{still_part}"
        )

    if identifying_b > identifying_a:
        added_part = (
            f" Categories added: {', '.join(categories_added)}."
            if categories_added
            else ""
        )
        return (
            f"Identifying metadata increased from {identifying_a} tags in File A "
            f"to {identifying_b} tags in File B.{added_part}"
        )

    return (
        f"Both File A and File B contain {identifying_a} identifying metadata tags; "
        "check the metadata diff for value-level or tag-level differences."
    )


def _merge_warnings(
    inspection_a: ImageInspectionResponse,
    inspection_b: ImageInspectionResponse,
    *,
    binary_equal: bool,
    format_match: bool,
    dimensions_match: bool,
) -> list[str]:
    warnings: list[str] = []

    def _append_unique(msg: str) -> None:
        if msg not in warnings:
            warnings.append(msg)

    for note in inspection_a.warnings + inspection_a.unsupported_or_unreadable:
        _append_unique(note if binary_equal else f"File A: {note}")

    if not binary_equal:
        for note in inspection_b.warnings + inspection_b.unsupported_or_unreadable:
            _append_unique(f"File B: {note}")

    if not format_match:
        _append_unique(
            f"File A ({inspection_a.file.detected_format}) and File B "
            f"({inspection_b.file.detected_format}) use different image formats."
        )

    if (
        inspection_a.file.width is not None
        and inspection_a.file.height is not None
        and inspection_b.file.width is not None
        and inspection_b.file.height is not None
        and not dimensions_match
    ):
        _append_unique(
            f"Image dimensions differ between File A ({inspection_a.file.width}x{inspection_a.file.height}) "
            f"and File B ({inspection_b.file.width}x{inspection_b.file.height})."
        )
    elif (
        inspection_a.file.width is None
        or inspection_a.file.height is None
        or inspection_b.file.width is None
        or inspection_b.file.height is None
    ):
        _append_unique("Image dimensions could not be verified for at least one file.")

    return warnings


def compare_inspections(
    *,
    inspection_a: ImageInspectionResponse,
    inspection_b: ImageInspectionResponse,
    sha256_a: str,
    sha256_b: str,
    binary_equal: bool,
) -> ImageCompareResponse:
    """Compare two structured inspection results into a complete ImageCompareResponse."""
    identifying_a, technical_a = partition_tags_by_classification(inspection_a.raw_tags)
    identifying_b, technical_b = partition_tags_by_classification(inspection_b.raw_tags)

    presence_a = extract_identifying_category_presence(inspection_a)
    presence_b = extract_identifying_category_presence(inspection_b)

    ident_cats_a = [cat for cat, present in presence_a.items() if present]
    ident_cats_b = [cat for cat, present in presence_b.items() if present]

    keys_a, map_a = _index_tags(inspection_a.raw_tags)
    keys_b, map_b = _index_tags(inspection_b.raw_tags)

    all_keys = list(keys_a)
    seen_keys = set(keys_a)
    for key in keys_b:
        if key not in seen_keys:
            all_keys.append(key)
            seen_keys.add(key)

    added: list[MetadataDiffEntry] = []
    removed: list[MetadataDiffEntry] = []
    changed: list[MetadataDiffEntry] = []
    identical: list[MetadataDiffEntry] = []

    identifying_diff_count = 0
    technical_diff_count = 0

    for key in all_keys:
        qualified_name, occurrence = key
        tag_a = map_a.get(key)
        tag_b = map_b.get(key)

        if tag_a is None and tag_b is not None:
            classification = classify_tag(tag_b)
            entry = MetadataDiffEntry(
                group=tag_b.group,
                name=tag_b.name,
                qualified_name=qualified_name,
                occurrence=occurrence,
                change_type="added",
                classification=classification,
                value_a=None,
                value_b=tag_b.value,
            )
            added.append(entry)
            if classification == "identifying":
                identifying_diff_count += 1
            else:
                technical_diff_count += 1
        elif tag_b is None and tag_a is not None:
            classification = classify_tag(tag_a)
            entry = MetadataDiffEntry(
                group=tag_a.group,
                name=tag_a.name,
                qualified_name=qualified_name,
                occurrence=occurrence,
                change_type="removed",
                classification=classification,
                value_a=tag_a.value,
                value_b=None,
            )
            removed.append(entry)
            if classification == "identifying":
                identifying_diff_count += 1
            else:
                technical_diff_count += 1
        elif tag_a is not None and tag_b is not None:
            classification = classify_tag(tag_a)
            if _values_equal(tag_a.value, tag_b.value):
                identical.append(
                    MetadataDiffEntry(
                        group=tag_a.group,
                        name=tag_a.name,
                        qualified_name=qualified_name,
                        occurrence=occurrence,
                        change_type="identical",
                        classification=classification,
                        value_a=tag_a.value,
                        value_b=tag_b.value,
                    )
                )
            else:
                changed.append(
                    MetadataDiffEntry(
                        group=tag_a.group,
                        name=tag_a.name,
                        qualified_name=qualified_name,
                        occurrence=occurrence,
                        change_type="changed",
                        classification=classification,
                        value_a=tag_a.value,
                        value_b=tag_b.value,
                    )
                )
                if classification == "identifying":
                    identifying_diff_count += 1
                else:
                    technical_diff_count += 1

    technical_comparison, dimensions_known_and_equal = _build_technical_comparison(
        inspection_a,
        inspection_b,
    )

    if binary_equal:
        verdict: ComparisonVerdict = "binary_identical"
    elif technical_comparison.format_match and dimensions_known_and_equal:
        verdict = "different_files_same_format_and_dimensions"
    else:
        verdict = "different_format_or_dimensions"

    categories_removed = [cat for cat in presence_a if presence_a[cat] and not presence_b[cat]]
    categories_added = [cat for cat in presence_b if not presence_a[cat] and presence_b[cat]]
    categories_still_present = [cat for cat in presence_a if presence_a[cat] and presence_b[cat]]
    categories_unchanged_absent = [
        cat for cat in presence_a if not presence_a[cat] and not presence_b[cat]
    ]

    ident_count_a = len(identifying_a)
    ident_count_b = len(identifying_b)

    privacy = PrivacyComparison(
        identifying_tags_a=ident_count_a,
        identifying_tags_b=ident_count_b,
        identifying_tags_delta=ident_count_b - ident_count_a,
        categories_removed=categories_removed,
        categories_added=categories_added,
        categories_still_present=categories_still_present,
        categories_unchanged_absent=categories_unchanged_absent,
        gps_present_a=presence_a["gps"],
        gps_present_b=presence_b["gps"],
        gps_removed=presence_a["gps"] and not presence_b["gps"],
        all_identifying_metadata_removed=(ident_count_a > 0 and ident_count_b == 0),
        identifying_metadata_reduced=ident_count_b < ident_count_a,
        identifying_metadata_increased=ident_count_b > ident_count_a,
        icc_profile_change=technical_comparison.icc_profile_status,
        summary_note=_build_privacy_summary_note(
            binary_equal=binary_equal,
            identifying_a=ident_count_a,
            identifying_b=ident_count_b,
            categories_removed=categories_removed,
            categories_added=categories_added,
            categories_still_present=categories_still_present,
        ),
    )

    warnings = _merge_warnings(
        inspection_a,
        inspection_b,
        binary_equal=binary_equal,
        format_match=technical_comparison.format_match,
        dimensions_match=dimensions_known_and_equal,
    )

    has_engine_warnings = (
        inspection_a.engine.status == "partial_warnings"
        or inspection_b.engine.status == "partial_warnings"
        or bool(warnings)
    )

    difference_count = len(added) + len(removed) + len(changed)

    return ImageCompareResponse(
        status="partial" if has_engine_warnings else "ok",
        engine=EngineInfo(
            version=inspection_a.engine.version,
            status=(
                "partial_warnings"
                if (
                    inspection_a.engine.status == "partial_warnings"
                    or inspection_b.engine.status == "partial_warnings"
                )
                else "ok"
            ),
        ),
        verdict=verdict,
        binary=BinaryComparisonSummary(
            binary_equal=binary_equal,
            sha256_match=(sha256_a == sha256_b),
            file_a_sha256=sha256_a,
            file_b_sha256=sha256_b,
            size_bytes_a=inspection_a.file.size_bytes,
            size_bytes_b=inspection_b.file.size_bytes,
            size_delta_bytes=inspection_b.file.size_bytes - inspection_a.file.size_bytes,
        ),
        file_a=CompareFileSide(
            file=inspection_a.file,
            sha256=sha256_a,
            counts=CompareSideTagCounts(
                total_tags=inspection_a.counts.total_tags,
                identifying_tags=ident_count_a,
                technical_tags=len(technical_a),
                group_count=inspection_a.counts.group_count,
            ),
            categories_present=inspection_a.counts.categories_present,
            identifying_categories_present=ident_cats_a,
            warnings=inspection_a.warnings,
        ),
        file_b=CompareFileSide(
            file=inspection_b.file,
            sha256=sha256_b,
            counts=CompareSideTagCounts(
                total_tags=inspection_b.counts.total_tags,
                identifying_tags=ident_count_b,
                technical_tags=len(technical_b),
                group_count=inspection_b.counts.group_count,
            ),
            categories_present=inspection_b.counts.categories_present,
            identifying_categories_present=ident_cats_b,
            warnings=inspection_b.warnings,
        ),
        summary=ComparisonCountsSummary(
            total_unique_tags_compared=len(all_keys),
            added_count=len(added),
            removed_count=len(removed),
            changed_count=len(changed),
            identical_count=len(identical),
            difference_count=difference_count,
            identifying_differences_count=identifying_diff_count,
            technical_differences_count=technical_diff_count,
        ),
        technical=technical_comparison,
        privacy=privacy,
        metadata_diff=MetadataDiffGroups(
            added=added,
            removed=removed,
            changed=changed,
            identical=identical,
        ),
        warnings=warnings,
    )


def compare_uploaded_images(
    *,
    raw_filename_a: str | None,
    data_a: bytes,
    raw_filename_b: str | None,
    data_b: bytes,
    settings: Settings,
) -> ImageCompareResponse:
    """Validate two uploaded images, extract metadata via ExifTool, and compute full comparison."""
    validated_a = _validate_side(
        field_name="file_a",
        raw_filename=raw_filename_a,
        data=data_a,
        max_upload_size_bytes=settings.max_upload_size_bytes,
    )
    validated_b = _validate_side(
        field_name="file_b",
        raw_filename=raw_filename_b,
        data=data_b,
        max_upload_size_bytes=settings.max_upload_size_bytes,
    )

    sha256_a = hashlib.sha256(validated_a.content).hexdigest()
    sha256_b = hashlib.sha256(validated_b.content).hexdigest()
    binary_equal = validated_a.content == validated_b.content

    runner = ExifToolRunner(settings)

    raw_a = runner.extract_metadata(
        content=validated_a.content,
        safe_extension=validated_a.safe_extension,
    )
    inspection_a = build_inspection_response(
        validated=validated_a,
        exiftool_result=raw_a,
    )

    if binary_equal:
        # Both uploads contain identical bytes; reuse ExifTool extraction while keeping file_b metadata/filename.
        inspection_b = build_inspection_response(
            validated=validated_b,
            exiftool_result=raw_a,
        )
    else:
        raw_b = runner.extract_metadata(
            content=validated_b.content,
            safe_extension=validated_b.safe_extension,
        )
        inspection_b = build_inspection_response(
            validated=validated_b,
            exiftool_result=raw_b,
        )

    return compare_inspections(
        inspection_a=inspection_a,
        inspection_b=inspection_b,
        sha256_a=sha256_a,
        sha256_b=sha256_b,
        binary_equal=binary_equal,
    )
