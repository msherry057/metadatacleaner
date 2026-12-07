"""Side-by-side DOCX metadata, ZIP/SHA-256, and visible text-digest comparison service."""

from typing import Any

from app.core.config import Settings
from app.schemas.compare import (
    BinaryComparisonSummary,
    CompareSideTagCounts,
    TagChangeType,
    TechnicalDiffStatus,
)
from app.schemas.docx_compare import (
    DocxCompareResponse,
    DocxCompareSide,
    DocxComparisonCountsSummary,
    DocxComparisonVerdict,
    DocxContentComparisonSummary,
    DocxMetadataDiffEntry,
    DocxMetadataDiffGroups,
    DocxPropertyDiff,
)
from app.schemas.docx_inspect import (
    DocxInspectionResponse,
    DocxMetadataClassification,
    DocxRawTag,
)
from app.services.docx_common import compute_docx_text_digest
from app.services.docx_inspector import inspect_uploaded_docx
from app.services.file_validation import FileValidationError
from app.services.image_comparator import _values_equal

DOCX_COMPARE_LIMITATIONS = [
    "DOCX comparison distinguishes raw ZIP binary equality, package metadata equality, and extracted plain-text equality (main body, headers, footers, footnotes, and endnotes) without rendering pages visually.",
    "Two DOCX files with identical visible text frequently have different SHA-256 hashes due to ZIP timestamps, compression levels, RSID values, styles, formatting XML, or metadata properties.",
    "Visual layout changes (fonts, margins, embedded drawings, or chart appearance) do not alter the extracted plain-text digest unless underlying paragraph text changes.",
]


def _inspect_side(
    *,
    field_name: str,
    raw_filename: str | None,
    data: bytes,
    settings: Settings,
) -> DocxInspectionResponse:
    try:
        return inspect_uploaded_docx(
            raw_filename=raw_filename,
            data=data,
            settings=settings,
        )
    except FileValidationError as exc:
        exc.details = {**exc.details, "field": field_name}
        raise


def _index_docx_tags(
    tags: list[DocxRawTag],
) -> tuple[list[tuple[str, int]], dict[tuple[str, int], DocxRawTag]]:
    ordered_keys: list[tuple[str, int]] = []
    indexed: dict[tuple[str, int], DocxRawTag] = {}
    counts: dict[str, int] = {}

    for tag in tags:
        occ = counts.get(tag.qualified_name, 0) + 1
        counts[tag.qualified_name] = occ
        key = (tag.qualified_name, occ)
        ordered_keys.append(key)
        indexed[key] = tag

    return ordered_keys, indexed


def _build_document_properties(
    side_a: DocxInspectionResponse,
    side_b: DocxInspectionResponse,
) -> list[DocxPropertyDiff]:
    rows = [
        ("creator", "Author / dc:creator", side_a.core_properties.creator, side_b.core_properties.creator),
        ("last_modified_by", "Last Modified By", side_a.core_properties.last_modified_by, side_b.core_properties.last_modified_by),
        ("title", "Title", side_a.core_properties.title, side_b.core_properties.title),
        ("created", "Created Timestamp", side_a.core_properties.created, side_b.core_properties.created),
        ("modified", "Modified Timestamp", side_a.core_properties.modified, side_b.core_properties.modified),
        ("revision", "Revision", side_a.core_properties.revision, side_b.core_properties.revision),
        ("application", "Application", side_a.app_properties.application, side_b.app_properties.application),
        ("company", "Company", side_a.app_properties.company, side_b.app_properties.company),
        ("manager", "Manager", side_a.app_properties.manager, side_b.app_properties.manager),
        ("template", "Template", side_a.app_properties.template, side_b.app_properties.template),
        ("pages", "Page Count", side_a.app_properties.pages, side_b.app_properties.pages),
        ("words", "Word Count", side_a.app_properties.words, side_b.app_properties.words),
        ("custom_property_count", "Custom Properties", side_a.custom_properties.count, side_b.custom_properties.count),
        ("comment_count", "Comments", side_a.collaboration.comment_count, side_b.collaboration.comment_count),
        ("tracked_change_count", "Tracked Changes", side_a.collaboration.tracked_change_count, side_b.collaboration.tracked_change_count),
        ("rsid_count", "Revision IDs (RSIDs)", side_a.collaboration.rsid_count, side_b.collaboration.rsid_count),
        ("custom_xml_parts", "CustomXML Parts", side_a.counts.custom_xml_parts, side_b.counts.custom_xml_parts),
        ("embedded_objects", "Embedded Objects", side_a.counts.embedded_objects, side_b.counts.embedded_objects),
        ("external_relationships", "External Relationships", side_a.counts.external_relationships, side_b.counts.external_relationships),
        ("signature_count", "XML Digital Signatures", side_a.security.signature_count, side_b.security.signature_count),
    ]
    diffs: list[DocxPropertyDiff] = []
    for key, label, val_a, val_b in rows:
        status: TechnicalDiffStatus
        if val_a is None and val_b is None:
            status = "not_present"
        elif val_a is None:
            status = "only_in_b"
        elif val_b is None:
            status = "only_in_a"
        elif _values_equal(val_a, val_b):
            status = "same"
        else:
            status = "changed"
        diffs.append(
            DocxPropertyDiff(
                key=key,
                label=label,
                value_a=val_a,
                value_b=val_b,
                status=status,
            )
        )
    return diffs


def _compute_text_digest_for_side(
    data: bytes,
    insp: DocxInspectionResponse,
    settings: Settings,
) -> str | None:
    return compute_docx_text_digest(
        data,
        max_entries=settings.docx_max_entries,
        max_entry_uncompressed_bytes=settings.docx_max_entry_uncompressed_bytes,
        max_total_uncompressed_bytes=settings.docx_max_total_uncompressed_bytes,
        max_compression_ratio=settings.docx_max_compression_ratio,
        max_xml_bytes=settings.docx_max_xml_bytes,
        main_part_path=insp.file.main_part_path,
    )


def compare_uploaded_docx(
    *,
    raw_filename_a: str | None,
    data_a: bytes,
    raw_filename_b: str | None,
    data_b: bytes,
    settings: Settings,
) -> DocxCompareResponse:
    """Validate two uploaded DOCX documents, compute binary/text/metadata equality, and return structured diffs."""
    insp_a = _inspect_side(
        field_name="file_a",
        raw_filename=raw_filename_a,
        data=data_a,
        settings=settings,
    )
    insp_b = _inspect_side(
        field_name="file_b",
        raw_filename=raw_filename_b,
        data=data_b,
        settings=settings,
    )

    binary_equal = data_a == data_b
    sha_a = insp_a.file.sha256
    sha_b = insp_b.file.sha256
    binary = BinaryComparisonSummary(
        binary_equal=binary_equal,
        sha256_match=sha_a == sha_b,
        file_a_sha256=sha_a,
        file_b_sha256=sha_b,
        size_bytes_a=insp_a.file.size_bytes,
        size_bytes_b=insp_b.file.size_bytes,
        size_delta_bytes=insp_b.file.size_bytes - insp_a.file.size_bytes,
    )

    digest_a = _compute_text_digest_for_side(data_a, insp_a, settings)
    digest_b = _compute_text_digest_for_side(data_b, insp_b, settings)
    text_equal: bool | None = (
        (digest_a == digest_b)
        if (digest_a is not None and digest_b is not None)
        else None
    )

    keys_a, map_a = _index_docx_tags(insp_a.raw_tags)
    keys_b, map_b = _index_docx_tags(insp_b.raw_tags)

    all_keys: list[tuple[str, int]] = []
    seen_keys: set[tuple[str, int]] = set()
    for key in keys_a + keys_b:
        if key not in seen_keys:
            seen_keys.add(key)
            all_keys.append(key)

    added: list[DocxMetadataDiffEntry] = []
    removed: list[DocxMetadataDiffEntry] = []
    changed: list[DocxMetadataDiffEntry] = []
    identical: list[DocxMetadataDiffEntry] = []

    ident_diffs = 0
    tech_diffs = 0

    for qualified_name, occurrence in all_keys:
        tag_a = map_a.get((qualified_name, occurrence))
        tag_b = map_b.get((qualified_name, occurrence))

        sample = tag_a or tag_b
        assert sample is not None
        classification: DocxMetadataClassification = sample.classification

        val_a: Any = tag_a.value if tag_a is not None else None
        val_b: Any = tag_b.value if tag_b is not None else None

        change_type: TagChangeType
        if tag_a is not None and tag_b is None:
            change_type = "removed"
            target_list = removed
        elif tag_a is None and tag_b is not None:
            change_type = "added"
            target_list = added
        elif _values_equal(val_a, val_b):
            change_type = "identical"
            target_list = identical
        else:
            change_type = "changed"
            target_list = changed

        entry = DocxMetadataDiffEntry(
            group=sample.group,
            name=sample.name,
            qualified_name=qualified_name,
            occurrence=occurrence,
            change_type=change_type,
            classification=classification,
            value_a=val_a,
            value_b=val_b,
        )
        target_list.append(entry)

        if change_type != "identical":
            if classification == "identifying":
                ident_diffs += 1
            else:
                tech_diffs += 1

    diff_count = len(added) + len(removed) + len(changed)
    metadata_equal = diff_count == 0

    if binary_equal:
        verdict: DocxComparisonVerdict = "binary_identical"
        distinction_note = (
            "File A and File B are byte-for-byte identical: binary ZIP bytes, package metadata, "
            "and extracted plain-text digests all match."
        )
    elif text_equal is True and metadata_equal:
        verdict = "different_files_same_text_same_metadata"
        distinction_note = (
            "Raw DOCX ZIP bytes differ (SHA-256 mismatch), while extracted visible text and "
            "compared package metadata match."
        )
    elif text_equal is True and not metadata_equal:
        verdict = "different_files_same_text_different_metadata"
        distinction_note = (
            f"Extracted plain text matches between File A and File B, while {diff_count} "
            "metadata tag(s) differ (common before/after metadata cleaning)."
        )
    elif text_equal is False and metadata_equal:
        verdict = "different_files_different_text_same_metadata"
        distinction_note = (
            "Extracted visible text differs between File A and File B even though compared "
            "package metadata properties match."
        )
    else:
        verdict = "different_files_different_text_different_metadata"
        distinction_note = (
            f"Binary ZIP bytes, extracted plain text, and package metadata ({diff_count} tag "
            "difference(s)) differ between File A and File B."
        )

    warnings: list[str] = []
    if insp_a.counts.raw_tags_truncated or insp_b.counts.raw_tags_truncated:
        warnings.append(
            "One or both DOCX files reached the configured DOCX_MAX_RAW_TAGS cap; tag diff covers extracted tags within bounds."
        )

    def _to_side(insp: DocxInspectionResponse) -> DocxCompareSide:
        groups = {t.group for t in insp.raw_tags}
        return DocxCompareSide(
            file=insp.file,
            security=insp.security,
            counts=CompareSideTagCounts(
                total_tags=insp.counts.total_tags,
                identifying_tags=insp.counts.identifying_tags,
                technical_tags=insp.counts.technical_tags,
                group_count=len(groups),
            ),
            custom_xml_count=insp.counts.custom_xml_parts,
            embedded_object_count=insp.counts.embedded_objects,
            external_relationship_count=insp.counts.external_relationships,
            warnings=insp.warnings,
        )

    partial = insp_a.status == "partial" or insp_b.status == "partial" or bool(warnings)

    return DocxCompareResponse(
        status="partial" if partial else "ok",
        engine=insp_a.engine,
        verdict=verdict,
        binary=binary,
        content_comparison=DocxContentComparisonSummary(
            document_text_digest_a=digest_a,
            document_text_digest_b=digest_b,
            text_content_equal=text_equal,
            metadata_equal=metadata_equal,
            equality_distinction_note=distinction_note,
        ),
        file_a=_to_side(insp_a),
        file_b=_to_side(insp_b),
        summary=DocxComparisonCountsSummary(
            total_unique_tags_compared=len(all_keys),
            added_count=len(added),
            removed_count=len(removed),
            changed_count=len(changed),
            identical_count=len(identical),
            difference_count=diff_count,
            identifying_differences_count=ident_diffs,
            technical_differences_count=tech_diffs,
        ),
        document_properties=_build_document_properties(insp_a, insp_b),
        metadata_diff=DocxMetadataDiffGroups(
            added=added,
            removed=removed,
            changed=changed,
            identical=identical,
        ),
        warnings=warnings,
        limitations=list(DOCX_COMPARE_LIMITATIONS),
    )
