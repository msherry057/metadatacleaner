"""In-memory DOCX metadata inspection, normalization, and classification service."""

from io import BytesIO
import platform
from typing import Any
import zipfile

import defusedxml

from app.core.config import Settings
from app.schemas.docx_inspect import (
    DocxEngineInfo,
    DocxFileInfo,
    DocxInspectionCounts,
    DocxInspectionResponse,
    DocxMetadataClassification,
    DocxRawTag,
    DocxSecuritySummary,
)
from app.services.docx_common import (
    DocxCommonError,
    inspect_docx_package_details,
    scan_zip_archive_safely,
)
from app.services.docx_validation import (
    DocxSecurityValidationError,
    MalformedDocxError,
    validate_uploaded_docx,
)

DOCX_INSPECTION_LIMITATIONS = [
    "DOCX inspection reads ZIP/OPC XML parts in memory without executing macros, ActiveX controls, embedded OLE objects, field codes, or external relationship targets.",
    "XML digital signature presence (_xmlsignatures/) reflects container structure only; it does not perform XMLDSig cryptographic verification or CA certificate trust validation.",
    "Removing metadata properties does not redact visible document body text, headers/footers, comments, or embedded media/objects unless separately modified.",
    "Inspection enforces configured resource caps on ZIP entry count, per-entry and cumulative decompressed bytes, compression ratio, XML part size, and returned raw tag count.",
]


def _append_tag(
    tags: list[DocxRawTag],
    *,
    group: str,
    name: str,
    value: Any,
    classification: DocxMetadataClassification,
    max_raw_tags: int,
    source: str = "opc_xml",
) -> bool:
    """Append a normalized tag up to max_raw_tags; returns True if truncated."""
    if value is None or value == "" or value == []:
        return False
    if len(tags) >= max_raw_tags:
        return True
    tags.append(
        DocxRawTag(
            group=group,
            name=name,
            qualified_name=f"{group}:{name}",
            value=value,
            classification=classification,
            source=source,  # type: ignore[arg-type]
        )
    )
    return False


def inspect_uploaded_docx(
    *,
    raw_filename: str | None,
    data: bytes,
    settings: Settings,
) -> DocxInspectionResponse:
    """Validate and extract structured + classified raw metadata from an uploaded .docx file."""
    validated = validate_uploaded_docx(
        raw_filename=raw_filename,
        data=data,
        max_upload_size_bytes=settings.max_upload_size_bytes,
        max_entries=settings.docx_max_entries,
        max_entry_uncompressed_bytes=settings.docx_max_entry_uncompressed_bytes,
        max_total_uncompressed_bytes=settings.docx_max_total_uncompressed_bytes,
        max_compression_ratio=settings.docx_max_compression_ratio,
        max_xml_bytes=settings.docx_max_xml_bytes,
    )

    try:
        with zipfile.ZipFile(BytesIO(validated.content), "r") as zf:
            scan = scan_zip_archive_safely(
                zf,
                max_entries=settings.docx_max_entries,
                max_entry_uncompressed_bytes=settings.docx_max_entry_uncompressed_bytes,
                max_total_uncompressed_bytes=settings.docx_max_total_uncompressed_bytes,
                max_compression_ratio=settings.docx_max_compression_ratio,
                raw_archive=validated.content,
            )
            details = inspect_docx_package_details(
                zf,
                scan,
                max_xml_bytes=settings.docx_max_xml_bytes,
                max_compression_ratio=settings.docx_max_compression_ratio,
                raw_archive=validated.content,
                main_part_hint=validated.main_part_path,
                main_ctype_hint=validated.main_content_type,
            )
    except DocxCommonError as exc:
        if exc.code in ("DOCX_UNSAFE_XML", "DOCX_RESOURCE_LIMIT_EXCEEDED", "DOCX_UNSAFE_ARCHIVE_PATH", "DOCX_DUPLICATE_MEMBER"):
            raise DocxSecurityValidationError(exc.message, code=exc.code) from exc
        raise MalformedDocxError(exc.message) from exc
    except zipfile.BadZipFile as exc:
        raise MalformedDocxError(f"invalid ZIP container ({exc}).") from exc

    warnings: list[str] = list(details.warnings)
    limitations: list[str] = list(DOCX_INSPECTION_LIMITATIONS)

    security = DocxSecuritySummary(
        has_digital_signatures=bool(details.signature_parts),
        signature_count=len(details.signature_parts),
        signature_parts=details.signature_parts,
        has_macros_or_activex=details.has_macros_or_vba or details.has_activex,
        doc_protection_flags=details.doc_protection_flags,
    )

    tags: list[DocxRawTag] = []
    truncated = False

    def add_tag(
        group: str,
        name: str,
        value: Any,
        classification: DocxMetadataClassification,
        source: str = "opc_xml",
    ) -> None:
        nonlocal truncated
        if _append_tag(
            tags,
            group=group,
            name=name,
            value=value,
            classification=classification,
            max_raw_tags=settings.docx_max_raw_tags,
            source=source,
        ):
            truncated = True

    core = details.core_properties
    add_tag("CoreProperties", "Title", core.title, "identifying")
    add_tag("CoreProperties", "Subject", core.subject, "identifying")
    add_tag("CoreProperties", "Creator", core.creator, "identifying")
    add_tag("CoreProperties", "LastModifiedBy", core.last_modified_by, "identifying")
    add_tag("CoreProperties", "Description", core.description, "identifying")
    add_tag("CoreProperties", "Keywords", core.keywords, "identifying")
    add_tag("CoreProperties", "Category", core.category, "identifying")
    add_tag("CoreProperties", "ContentStatus", core.content_status, "identifying")
    add_tag("CoreProperties", "Identifier", core.identifier, "identifying")
    add_tag("CoreProperties", "Revision", core.revision, "identifying")
    add_tag("CoreProperties", "Created", core.created, "identifying")
    add_tag("CoreProperties", "Modified", core.modified, "identifying")
    add_tag("CoreProperties", "LastPrinted", core.last_printed, "identifying")
    add_tag("CoreProperties", "Language", core.language, "technical")
    add_tag("CoreProperties", "Version", core.version, "technical")

    app = details.app_properties
    add_tag("AppProperties", "Application", app.application, "technical")
    add_tag("AppProperties", "AppVersion", app.app_version, "technical")
    add_tag("AppProperties", "Company", app.company, "identifying")
    add_tag("AppProperties", "Manager", app.manager, "identifying")
    add_tag("AppProperties", "Template", app.template, "identifying")
    add_tag("AppProperties", "HyperlinkBase", app.hyperlink_base, "identifying")
    add_tag("AppProperties", "TotalTimeMinutes", app.total_time_minutes, "identifying")
    if app.has_heading_pairs:
        add_tag("AppProperties", "HasHeadingPairs", True, "identifying")
    if app.titles_of_parts:
        add_tag("AppProperties", "TitlesOfParts", app.titles_of_parts, "identifying")
    add_tag("AppProperties", "Pages", app.pages, "technical")
    add_tag("AppProperties", "Words", app.words, "technical")
    add_tag("AppProperties", "Characters", app.characters, "technical")
    add_tag("AppProperties", "CharactersWithSpaces", app.characters_with_spaces, "technical")
    add_tag("AppProperties", "Lines", app.lines, "technical")
    add_tag("AppProperties", "Paragraphs", app.paragraphs, "technical")
    add_tag("AppProperties", "DocSecurity", app.doc_security, "technical")
    add_tag("AppProperties", "SharedDoc", app.shared_doc, "technical")

    for custom in details.custom_properties.properties:
        add_tag("CustomProperties", custom.name, custom.value, "identifying")

    collab = details.collaboration
    add_tag("Collaboration", "CommentCount", collab.comment_count, "identifying" if collab.comment_count > 0 else "technical")
    add_tag("Collaboration", "CommentAuthors", collab.comment_authors, "identifying")
    add_tag("Collaboration", "TrackedChangeCount", collab.tracked_change_count, "technical")
    add_tag("Collaboration", "TrackedChangeAuthors", collab.tracked_change_authors, "identifying")
    add_tag("Collaboration", "RSIDRoot", collab.rsid_root, "identifying")
    add_tag("Collaboration", "RSIDCount", collab.rsid_count, "technical")
    add_tag("Collaboration", "HasPeoplePart", collab.has_people_part, "identifying" if collab.has_people_part else "technical")
    add_tag("Collaboration", "DocVarCount", collab.doc_var_count, "identifying" if collab.doc_var_count > 0 else "technical")
    if details.para_id_count > 0:
        add_tag("Collaboration", "ParaIDCount", details.para_id_count, "identifying")

    add_tag("Package", "EntryCount", validated.entry_count, "technical", source="package")
    add_tag("Package", "TotalUncompressedBytes", validated.total_uncompressed_bytes, "technical", source="package")
    add_tag("Package", "MainPartPath", validated.main_part_path, "technical", source="package")
    add_tag("Package", "MainContentType", validated.main_content_type, "technical", source="package")
    add_tag("Package", "CustomXMLParts", details.custom_xml_parts, "identifying" if details.custom_xml_parts > 0 else "technical", source="package")
    add_tag("Package", "ThumbnailPresent", details.thumbnail_present, "identifying" if details.thumbnail_present else "technical", source="package")
    add_tag("Package", "EmbeddedObjectCount", details.embedded_object_count, "identifying" if details.embedded_object_count > 0 else "technical", source="package")
    add_tag("Package", "MediaCount", details.media_count, "technical", source="package")
    non_public_ext_rels = [
        r for r in details.external_relationships if not r.is_public_https_hyperlink
    ]
    add_tag(
        "Package",
        "ExternalRelationshipCount",
        len(details.external_relationships),
        "identifying" if non_public_ext_rels else "technical",
        source="package",
    )
    add_tag("Package", "SignatureCount", security.signature_count, "technical", source="package")
    add_tag("Package", "AttachedTemplate", details.attached_template, "identifying", source="opc_xml")
    add_tag("Package", "SaveThroughXslt", details.save_through_xslt, "identifying", source="opc_xml")
    add_tag("Package", "ProtectionFlags", details.doc_protection_flags, "technical", source="opc_xml")

    for media_part, media_summary in details.media_metadata_entries:
        add_tag("EmbeddedMedia", media_part, media_summary, "identifying", source="package")

    for idx, ext_rel in enumerate(details.external_relationships, start=1):
        add_tag(
            "ExternalRelationship",
            f"{ext_rel.source_part}#{ext_rel.rel_id or idx}",
            ext_rel.target,
            "technical" if ext_rel.is_public_https_hyperlink else "identifying",
            source="opc_xml",
        )

    if security.has_digital_signatures:
        warnings.append(
            f"Document contains {security.signature_count} XML signature part(s) under _xmlsignatures/. "
            "Presence is reported structurally only; cryptographic signature trust is not verified, and future metadata cleaning would invalidate signatures."
        )
    if non_public_ext_rels:
        warnings.append(
            f"Detected {len(non_public_ext_rels)} non-public or non-hyperlink external relationship target(s). Targets were not fetched or resolved over the network."
        )
    elif details.external_relationships:
        warnings.append(
            f"Detected {len(details.external_relationships)} public HTTPS hyperlink relationship(s); links were not fetched over the network."
        )
    if collab.comment_count > 0 or collab.tracked_change_count > 0:
        warnings.append(
            f"Collaboration artifacts present ({collab.comment_count} comment(s), {collab.tracked_change_count} tracked change(s)) that may contain author names and editorial history."
        )
    if details.custom_xml_parts > 0:
        warnings.append(
            f"Found {details.custom_xml_parts} customXml part(s); some Word templates depend on customXml for content-control data bindings."
        )
    if details.has_activex:
        warnings.append(
            "ActiveX control XML/binary parts were detected in word/activeX/; contents were not executed."
        )
    if truncated:
        warnings.append(
            f"Extracted DOCX tag list reached configured cap ({settings.docx_max_raw_tags}) and was truncated."
        )

    identifying_count = sum(1 for t in tags if t.classification == "identifying")
    technical_count = sum(1 for t in tags if t.classification == "technical")

    file_info = DocxFileInfo(
        filename=validated.filename,
        declared_extension=validated.declared_extension,
        mime_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        size_bytes=validated.size_bytes,
        sha256=validated.sha256,
        entry_count=validated.entry_count,
        total_uncompressed_bytes=validated.total_uncompressed_bytes,
        main_part_path=validated.main_part_path,
        main_content_type=validated.main_content_type,
    )

    partial = bool(
        truncated
        or details.warnings
        or core.status == "parse_error"
        or app.status == "parse_error"
        or details.custom_properties.status in ("parse_error", "truncated")
    )

    engine = DocxEngineInfo(
        name="zipfile+defusedxml",
        python_version=platform.python_version(),
        defusedxml_version=str(getattr(defusedxml, "__version__", "unknown")),
        status="partial_warnings" if partial else "ok",
    )

    counts = DocxInspectionCounts(
        total_tags=len(tags),
        identifying_tags=identifying_count,
        technical_tags=technical_count,
        custom_xml_parts=details.custom_xml_parts,
        embedded_objects=details.embedded_object_count,
        external_relationships=len(details.external_relationships),
        raw_tags_truncated=truncated,
    )

    return DocxInspectionResponse(
        status="partial" if partial else "ok",
        engine=engine,
        file=file_info,
        security=security,
        core_properties=core,
        app_properties=app,
        custom_properties=details.custom_properties,
        collaboration=collab,
        embedded_resources=details.embedded_resources,
        external_relationships=details.external_relationships,
        raw_tags=tags,
        counts=counts,
        warnings=warnings,
        limitations=limitations,
    )
