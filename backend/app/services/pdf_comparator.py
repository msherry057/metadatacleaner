"""Side-by-side PDF metadata comparison service (binary, structural, and tag diff)."""

from typing import Any

import pikepdf

from app.core.config import Settings
from app.schemas.compare import (
    BinaryComparisonSummary,
    CompareSideTagCounts,
    TagChangeType,
    TechnicalDiffStatus,
)
from app.schemas.pdf_compare import (
    PdfCompareResponse,
    PdfCompareSide,
    PdfComparisonCountsSummary,
    PdfComparisonVerdict,
    PdfMetadataDiffEntry,
    PdfMetadataDiffGroups,
    PdfPropertyDiff,
)
from app.schemas.pdf_inspect import (
    PdfEngineInfo,
    PdfInspectionResponse,
    PdfMetadataClassification,
    PdfRawTag,
)
from app.services.file_validation import FileValidationError
from app.services.image_comparator import _values_equal
from app.services.pdf_common import decode_pdf_scalar, open_pdf_bytes
from app.services.pdf_inspector import inspect_uploaded_pdf

PDF_COMPARE_LIMITATIONS = [
    "PDF comparison analyzes binary SHA-256 digests, document properties, security indicators, and extracted metadata entries without visually rendering pages.",
    "Matching metadata or identical page counts does not prove visible page contents are identical.",
    "Different SHA-256 hashes do not necessarily mean visible page contents differ (re-serialization, compression, trailer IDs, or metadata updates change file bytes).",
]


def _inspect_side(
    *,
    field_name: str,
    raw_filename: str | None,
    data: bytes,
    settings: Settings,
) -> PdfInspectionResponse:
    try:
        return inspect_uploaded_pdf(
            raw_filename=raw_filename,
            data=data,
            settings=settings,
        )
    except FileValidationError as exc:
        exc.details = {**exc.details, "field": field_name}
        raise


def _extract_raw_docinfo_presence_tags(data: bytes) -> list[PdfRawTag]:
    """Read raw DocInfo entries preserving explicit empty string '' distinct from missing key."""
    tags: list[PdfRawTag] = []
    try:
        with open_pdf_bytes(data) as pdf:
            docinfo = pdf.docinfo
            if not isinstance(docinfo, pikepdf.Dictionary):
                return tags
            for key, raw_val in docinfo.items():
                name = str(key).lstrip("/")
                if not name:
                    continue
                if isinstance(raw_val, (pikepdf.String, bytes, bytearray)):
                    decoded = str(raw_val) if isinstance(raw_val, pikepdf.String) else bytes(raw_val).decode("utf-8", "replace")
                    if decoded == "":
                        tags.append(
                            PdfRawTag(
                                group="DocInfo",
                                name=name,
                                qualified_name=f"DocInfo:{name}",
                                value="",
                                classification="identifying",
                                source="pikepdf",
                            )
                        )
                    else:
                        clean_val = decode_pdf_scalar(raw_val)
                        if clean_val is not None:
                            tags.append(
                                PdfRawTag(
                                    group="DocInfo",
                                    name=name,
                                    qualified_name=f"DocInfo:{name}",
                                    value=clean_val,
                                    classification="identifying",
                                    source="pikepdf",
                                )
                            )
    except Exception:
        return []
    return tags


def _build_comparable_tags(
    inspection: PdfInspectionResponse,
    raw_bytes: bytes,
) -> list[PdfRawTag]:
    """Build deterministic comparable tag list including empty DocInfo strings, metadata streams, and PieceInfo."""
    if inspection.security.password_required_to_open:
        return list(inspection.raw_tags)

    # Start with non-DocInfo tags plus DocInfo preserving explicit empty strings ''
    empty_aware_docinfo = _extract_raw_docinfo_presence_tags(raw_bytes)
    docinfo_names = {t.name for t in empty_aware_docinfo}
    combined: list[PdfRawTag] = list(empty_aware_docinfo)

    for tag in inspection.raw_tags:
        if tag.group == "DocInfo" and tag.name in docinfo_names:
            continue
        combined.append(tag)

    for idx, stream_ref in enumerate(inspection.metadata_streams):
        if stream_ref.location == "catalog":
            continue
        combined.append(
            PdfRawTag(
                group="MetadataStreams",
                name=f"NonCatalogStream_{idx + 1}",
                qualified_name=f"MetadataStreams:NonCatalogStream_{idx + 1}",
                value=f"{stream_ref.location} ({stream_ref.owner_type or 'unknown'}, {stream_ref.byte_length} B)",
                classification="technical",
                source="pikepdf",
            )
        )

    return combined


def _index_pdf_tags(
    tags: list[PdfRawTag],
) -> tuple[list[tuple[str, int]], dict[tuple[str, int], PdfRawTag]]:
    ordered_keys: list[tuple[str, int]] = []
    indexed: dict[tuple[str, int], PdfRawTag] = {}
    counts: dict[str, int] = {}
    for tag in tags:
        occ = counts.get(tag.qualified_name, 0) + 1
        counts[tag.qualified_name] = occ
        key = (tag.qualified_name, occ)
        ordered_keys.append(key)
        indexed[key] = tag
    return ordered_keys, indexed


def _classify_prop_diff(value_a: Any, value_b: Any) -> TechnicalDiffStatus:
    present_a = value_a is not None
    present_b = value_b is not None
    if not present_a and not present_b:
        return "not_present"
    if present_a and not present_b:
        return "only_in_a"
    if not present_a and present_b:
        return "only_in_b"
    return "same" if _values_equal(value_a, value_b) else "changed"


def _build_document_properties(
    a: PdfInspectionResponse,
    b: PdfInspectionResponse,
) -> list[PdfPropertyDiff]:
    rows = [
        ("pdf_version", "PDF Version", a.file.pdf_version, b.file.pdf_version),
        ("page_count", "Page Count", a.file.page_count, b.file.page_count),
        ("is_linearized", "Linearized", a.file.is_linearized, b.file.is_linearized),
        ("is_encrypted", "Encrypted", a.security.is_encrypted, b.security.is_encrypted),
        (
            "password_required",
            "Password Required to Open",
            a.security.password_required_to_open,
            b.security.password_required_to_open,
        ),
        (
            "has_signatures",
            "Digital Signature Fields",
            a.security.signature_count,
            b.security.signature_count,
        ),
        ("has_xmp", "Catalog XMP Present", a.xmp.present, b.xmp.present),
        (
            "embedded_file_count",
            "Embedded Attachments",
            a.embedded_files.count,
            b.embedded_files.count,
        ),
        (
            "non_catalog_metadata_streams",
            "Non-Catalog Metadata Streams",
            a.counts.non_catalog_metadata_streams,
            b.counts.non_catalog_metadata_streams,
        ),
        (
            "piece_info_count",
            "PieceInfo Objects",
            a.counts.piece_info_count,
            b.counts.piece_info_count,
        ),
    ]
    return [
        PdfPropertyDiff(
            key=k,
            label=lbl,
            value_a=va,
            value_b=vb,
            status=_classify_prop_diff(va, vb),
        )
        for k, lbl, va, vb in rows
    ]


def _side_summary(inspection: PdfInspectionResponse) -> PdfCompareSide:
    groups = {t.group for t in inspection.raw_tags}
    return PdfCompareSide(
        file=inspection.file,
        security=inspection.security,
        counts=CompareSideTagCounts(
            total_tags=inspection.counts.total_tags,
            identifying_tags=inspection.counts.identifying_tags,
            technical_tags=inspection.counts.technical_tags,
            group_count=len(groups),
        ),
        attachment_count=inspection.embedded_files.count,
        has_xmp=inspection.xmp.present,
        warnings=list(inspection.warnings),
    )


def compare_uploaded_pdfs(
    *,
    raw_filename_a: str | None,
    data_a: bytes,
    raw_filename_b: str | None,
    data_b: bytes,
    settings: Settings,
) -> PdfCompareResponse:
    """Compare two PDF uploads across binary hashes, properties, security, attachments, and tags."""
    insp_a = _inspect_side(
        field_name="file_a",
        raw_filename=raw_filename_a,
        data=data_a,
        settings=settings,
    )
    binary_equal = data_a == data_b

    # Always inspect side B cleanly to preserve side B filename and validation checks.
    insp_b = _inspect_side(
        field_name="file_b",
        raw_filename=raw_filename_b,
        data=data_b,
        settings=settings,
    )

    binary = BinaryComparisonSummary(
        binary_equal=binary_equal,
        sha256_match=insp_a.file.sha256 == insp_b.file.sha256,
        file_a_sha256=insp_a.file.sha256,
        file_b_sha256=insp_b.file.sha256,
        size_bytes_a=insp_a.file.size_bytes,
        size_bytes_b=insp_b.file.size_bytes,
        size_delta_bytes=insp_b.file.size_bytes - insp_a.file.size_bytes,
    )

    tags_a = _build_comparable_tags(insp_a, data_a)
    tags_b = _build_comparable_tags(insp_b, data_b)

    keys_a, map_a = _index_pdf_tags(tags_a)
    keys_b, map_b = _index_pdf_tags(tags_b)

    merged_keys: list[tuple[str, int]] = []
    seen_keys: set[tuple[str, int]] = set()
    for k in [*keys_a, *keys_b]:
        if k not in seen_keys:
            seen_keys.add(k)
            merged_keys.append(k)

    added: list[PdfMetadataDiffEntry] = []
    removed: list[PdfMetadataDiffEntry] = []
    changed: list[PdfMetadataDiffEntry] = []
    identical: list[PdfMetadataDiffEntry] = []

    identifying_diffs = 0
    technical_diffs = 0

    for key in merged_keys:
        ta = map_a.get(key)
        tb = map_b.get(key)
        sample = ta or tb
        assert sample is not None

        if ta is None and tb is not None:
            change_type: TagChangeType = "added"
            target_list = added
        elif ta is not None and tb is None:
            change_type = "removed"
            target_list = removed
        elif _values_equal(ta.value, tb.value):  # type: ignore[union-attr]
            change_type = "identical"
            target_list = identical
        else:
            change_type = "changed"
            target_list = changed

        classification: PdfMetadataClassification = sample.classification
        if change_type != "identical":
            if classification == "identifying":
                identifying_diffs += 1
            else:
                technical_diffs += 1

        target_list.append(
            PdfMetadataDiffEntry(
                group=sample.group,
                name=sample.name,
                qualified_name=sample.qualified_name,
                occurrence=key[1],
                change_type=change_type,
                classification=classification,
                value_a=ta.value if ta is not None else None,
                value_b=tb.value if tb is not None else None,
            )
        )

    doc_props = _build_document_properties(insp_a, insp_b)
    same_structure = (
        insp_a.file.page_count is not None
        and insp_a.file.page_count == insp_b.file.page_count
        and insp_a.file.pdf_version == insp_b.file.pdf_version
        and insp_a.security.is_encrypted == insp_b.security.is_encrypted
    )

    if binary_equal:
        verdict: PdfComparisonVerdict = "binary_identical"
    elif same_structure:
        verdict = "different_files_matching_structure"
    else:
        verdict = "different_files_different_structure"

    warnings: list[str] = []
    if (
        insp_a.security.password_required_to_open
        or insp_b.security.password_required_to_open
    ):
        warnings.append(
            "One or both PDFs are password-locked; comparison is limited to header properties, encryption status, and cryptographic file hashes."
        )
    if (
        not binary_equal
        and identifying_diffs == 0
        and technical_diffs == 0
        and same_structure
        and not (
            insp_a.security.password_required_to_open
            or insp_b.security.password_required_to_open
        )
    ):
        warnings.append(
            "Uploaded PDFs have identical extracted metadata and structure despite differing SHA-256 digests; page contents, object ordering, or streams may differ."
        )

    partial = insp_a.status == "partial" or insp_b.status == "partial"
    diff_count = len(added) + len(removed) + len(changed)

    return PdfCompareResponse(
        status="partial" if partial else "ok",
        engine=PdfEngineInfo(
            name=insp_a.engine.name,
            pikepdf_version=pikepdf.__version__,
            exiftool_version=insp_a.engine.exiftool_version or insp_b.engine.exiftool_version,
            status="partial_warnings" if partial or warnings else "ok",
        ),
        verdict=verdict,
        binary=binary,
        file_a=_side_summary(insp_a),
        file_b=_side_summary(insp_b),
        summary=PdfComparisonCountsSummary(
            total_unique_tags_compared=len(merged_keys),
            added_count=len(added),
            removed_count=len(removed),
            changed_count=len(changed),
            identical_count=len(identical),
            difference_count=diff_count,
            identifying_differences_count=identifying_diffs,
            technical_differences_count=technical_diffs,
        ),
        document_properties=doc_props,
        metadata_diff=PdfMetadataDiffGroups(
            added=added,
            removed=removed,
            changed=changed,
            identical=identical,
        ),
        warnings=warnings,
        limitations=list(PDF_COMPARE_LIMITATIONS),
    )
