"""In-memory DOCX metadata cleaning via fresh ZIP/OPC reconstruction and verification."""

from dataclasses import dataclass
import hashlib
from io import BytesIO
from pathlib import Path
import platform
import posixpath
import re
import xml.etree.ElementTree as ET
import zipfile

import defusedxml
from PIL import Image, ImageOps

from app.core.config import Settings
from app.schemas.clean import DownloadInfo
from app.schemas.docx_clean import (
    DocxCleaningOptionsApplied,
    DocxCleaningStatus,
    DocxCleanResponse,
    DocxCleanVerificationResult,
    DocxCleanVerificationStatus,
    DocxSignatureImpact,
)
from app.schemas.docx_inspect import DocxEngineInfo, DocxInspectionResponse
from app.services.cleaned_file_store import CleanedFileStore
from app.services.docx_common import (
    APP_EXT_NS,
    CP_CORE_NS,
    CUSTOM_PROPS_NS,
    CUSTOM_VTYPES_NS,
    DC_NS,
    DCTERMS_NS,
    DOCX_MIME_TYPE,
    DOCX_RASTER_MEDIA_EXTS,
    MAX_DOCX_MEDIA_EXIF_BYTES,
    OPC_CONTENT_TYPES_NS,
    OPC_RELS_NS,
    TRACKED_CHANGE_LOCAL_TAGS,
    WORD_MAIN_NS,
    DocxCommonError,
    compute_docx_text_digest,
    inspect_media_part_metadata,
    parse_xml_bytes_safely,
    resolve_opc_target,
    scan_zip_archive_safely,
    stream_read_zip_member,
)
from app.services.docx_inspector import inspect_uploaded_docx
from app.services.docx_validation import (
    DocxSecurityValidationError,
    MalformedDocxError,
    validate_uploaded_docx,
)
from app.services.file_validation import FileValidationError

# Register deterministic standard OOXML namespace prefixes for clean re-serialization
_STANDARD_OOXML_NAMESPACES: tuple[tuple[str, str], ...] = (
    ("w", WORD_MAIN_NS),
    ("r", "http://schemas.openxmlformats.org/officeDocument/2006/relationships"),
    ("cp", CP_CORE_NS),
    ("dc", DC_NS),
    ("dcterms", DCTERMS_NS),
    ("dcmitype", "http://purl.org/dc/dcmitype/"),
    ("xsi", "http://www.w3.org/2001/XMLSchema-instance"),
    ("vt", CUSTOM_VTYPES_NS),
    ("custom", CUSTOM_PROPS_NS),
    ("extp", APP_EXT_NS),
    ("ct", OPC_CONTENT_TYPES_NS),
    ("rel", OPC_RELS_NS),
    ("mc", "http://schemas.openxmlformats.org/markup-compatibility/2006"),
    ("w14", "http://schemas.microsoft.com/office/word/2010/wordml"),
    ("w15", "http://schemas.microsoft.com/office/word/2012/wordml"),
    ("w16cid", "http://schemas.microsoft.com/office/word/2016/wordml/cid"),
    ("c", "http://schemas.openxmlformats.org/drawingml/2006/chart"),
    ("dgm", "http://schemas.openxmlformats.org/drawingml/2006/diagram"),
    ("wp", "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"),
    ("a", "http://schemas.openxmlformats.org/drawingml/2006/main"),
    ("pic", "http://schemas.openxmlformats.org/drawingml/2006/picture"),
)
for _prefix, _uri in _STANDARD_OOXML_NAMESPACES:
    ET.register_namespace(_prefix, _uri)

DOCX_CLEANING_LIMITATIONS = [
    "DOCX cleaning reconstructs a fresh ZIP/OPC archive in memory, stripping targeted package properties and RSID session IDs without redacting visible body text, headers/footers, or embedded media.",
    "customXml parts remain preserved by default because Word templates can bind content controls to customXml data; enable remove_custom_xml explicitly if hidden vendor XML stores should be stripped.",
    "Comments and tracked changes remain preserved by default so editorial history and document meaning are never silently altered; optional tracked-change anonymization scrubs author/date attributes without accepting or rejecting revisions.",
    "Digital signature invalidation requires explicit acknowledgment; cleaning rewrites signed package XML and deletes stale _xmlsignatures/ parts.",
]

CORE_IDENTIFYING_LOCALS = frozenset(
    {
        "title",
        "subject",
        "creator",
        "lastModifiedBy",
        "description",
        "keywords",
        "category",
        "contentStatus",
        "identifier",
        "revision",
        "created",
        "modified",
        "lastPrinted",
    }
)

APP_IDENTIFYING_LOCALS = frozenset(
    {
        "Company",
        "Manager",
        "Template",
        "HyperlinkBase",
        "TotalTime",
        "HeadingPairs",
        "TitlesOfParts",
    }
)

WORD_XML_SCRUB_PARTS_RE = re.compile(
    r"^word/(?:document|header\d*|footer\d*|footnotes|endnotes|styles|numbering|settings|webSettings|glossary/document|charts/[^/]+|diagrams/[^/]+|comments(?:Extended|Ids|Extensible)?)\.xml$",
    re.IGNORECASE,
)

SETTINGS_IDENTIFYING_LOCALS = frozenset(
    {"rsids", "attachedTemplate", "saveThroughXslt", "docVars", "docVar"}
)

TRACKING_ATTR_LOCALS = frozenset({"paraId", "textId", "durableId"})

NORMALIZED_ZIP_DATE_TIME = (1980, 1, 1, 0, 0, 0)

COMMENT_MARKER_LOCALS = frozenset(
    {"commentRangeStart", "commentRangeEnd", "commentReference"}
)


class SignedDocxRequiresAcknowledgmentError(FileValidationError):
    """Raised when attempting to clean a signed DOCX without acknowledging signature invalidation."""

    def __init__(self, signature_count: int) -> None:
        super().__init__(
            (
                f"DOCX contains {signature_count} XML signature part(s) under _xmlsignatures/. "
                "Reconstructing the package invalidates existing digital signatures; resend with "
                "acknowledge_signature_invalidation=true to proceed."
            ),
            code="DOCX_SIGNED_REQUIRES_ACKNOWLEDGMENT",
            status_code=422,
            details={"detected_format": "DOCX", "signature_count": signature_count},
        )


class DocxCleanRewriteError(FileValidationError):
    """Raised when rebuilding or verifying cleaned DOCX output fails unexpectedly."""

    def __init__(self, message: str, *, code: str = "DOCX_CLEANING_FAILED") -> None:
        super().__init__(
            message,
            code=code,
            status_code=502,
            details={"detected_format": "DOCX"},
        )


@dataclass(frozen=True)
class DocxCleanOptions:
    """Explicit cleaning policy toggles for POST /api/v1/clean/docx."""

    remove_core_properties: bool = True
    remove_app_properties: bool = True
    remove_custom_properties: bool = True
    remove_thumbnail: bool = True
    remove_custom_xml: bool = False
    strip_rsids: bool = True
    remove_comments: bool = False
    anonymize_revision_metadata: bool = False
    remove_embeddings: bool = False
    acknowledge_signature_invalidation: bool = False


def _build_cleaned_docx_filename(original_filename: str) -> str:
    stem = Path(original_filename).stem.strip() or "document"
    return f"{stem}_cleaned.docx"


def _serialize_xml(root: ET.Element) -> bytes:
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def _remove_child_preserving_tail(parent: ET.Element, child: ET.Element, idx: int) -> None:
    """Detach an XML child while keeping any trailing character data intact."""
    if child.tail:
        if idx > 0:
            prev = parent[idx - 1]
            prev.tail = (prev.tail or "") + child.tail
        else:
            parent.text = (parent.text or "") + child.tail
    parent.remove(child)


def _write_zip_entry(zf: zipfile.ZipFile, norm_path: str, payload: bytes) -> None:
    """Write a ZIP entry using a fixed DOS epoch timestamp so server/original times are not leaked."""
    zinfo = zipfile.ZipInfo(filename=norm_path, date_time=NORMALIZED_ZIP_DATE_TIME)
    zinfo.compress_type = zipfile.ZIP_DEFLATED
    zf.writestr(zinfo, payload)


def _strip_docx_media_metadata(
    part_path: str,
    raw_bytes: bytes,
) -> tuple[bytes, str | None]:
    """Strip EXIF/XMP/text metadata from supported embedded raster media while normalizing Orientation."""
    ext = posixpath.splitext(part_path.lower())[1]
    if ext not in DOCX_RASTER_MEDIA_EXTS or len(raw_bytes) > MAX_DOCX_MEDIA_EXIF_BYTES:
        return raw_bytes, None
    if inspect_media_part_metadata(part_path, raw_bytes) is None:
        return raw_bytes, None

    pil_format = {
        ".jpg": "JPEG",
        ".jpeg": "JPEG",
        ".png": "PNG",
        ".tif": "TIFF",
        ".tiff": "TIFF",
        ".webp": "WEBP",
    }.get(ext)
    if pil_format is None:
        return raw_bytes, None

    try:
        with Image.open(BytesIO(raw_bytes)) as img:
            raw_orient = img.getexif().get(0x0112)
            out_img = (
                ImageOps.exif_transpose(img)
                if isinstance(raw_orient, int) and 2 <= raw_orient <= 8
                else img.copy()
            )
            icc_profile = img.info.get("icc_profile")
            save_kwargs: dict[str, object] = {"format": pil_format}
            if pil_format == "JPEG":
                if out_img.mode not in ("RGB", "L"):
                    out_img = out_img.convert("RGB")
                save_kwargs.update({"quality": 95, "subsampling": 0})
            elif pil_format == "WEBP":
                save_kwargs["quality"] = 95
            elif pil_format == "TIFF":
                save_kwargs["compression"] = "tiff_deflate"
            if icc_profile:
                save_kwargs["icc_profile"] = icc_profile

            buf = BytesIO()
            out_img.save(buf, **save_kwargs)
            return buf.getvalue(), None
    except Exception:
        return (
            raw_bytes,
            f"Embedded media '{part_path}' contains metadata markers that could not be re-encoded safely; original media bytes retained.",
        )


def _strip_word_xml_metadata(
    root: ET.Element,
    *,
    part_lower: str,
    strip_rsids: bool,
    scrub_settings_metadata: bool,
    remove_comments: bool,
    anonymize_revision_metadata: bool,
    preserved_comment_para_ids: set[str],
    removed_settings_rel_ids: set[str],
) -> bool:
    """Mutate parsed WordprocessingML XML cleanly according to flags; return True if modified."""
    changed = False

    if part_lower == "word/settings.xml":
        targets_to_strip: set[str] = set()
        if strip_rsids:
            targets_to_strip.add("rsids")
        if scrub_settings_metadata:
            targets_to_strip.update(
                {"attachedTemplate", "saveThroughXslt", "docVars", "docVar"}
            )
        if targets_to_strip:
            for idx in range(len(root) - 1, -1, -1):
                child = root[idx]
                local = child.tag.rsplit("}", 1)[-1]
                if local in targets_to_strip:
                    if local in ("attachedTemplate", "saveThroughXslt"):
                        for attr_k, attr_v in child.attrib.items():
                            if attr_k.rsplit("}", 1)[-1] == "id" and attr_v.strip():
                                removed_settings_rel_ids.add(attr_v.strip())
                    _remove_child_preserving_tail(root, child, idx)
                    changed = True

    if strip_rsids:
        for elem in root.iter():
            for attr_key in list(elem.attrib.keys()):
                attr_local = attr_key.rsplit("}", 1)[-1]
                if attr_local.startswith("rsid"):
                    del elem.attrib[attr_key]
                    changed = True
                elif attr_local in TRACKING_ATTR_LOCALS:
                    if (
                        attr_local == "paraId"
                        and elem.attrib[attr_key].strip() in preserved_comment_para_ids
                    ):
                        continue
                    del elem.attrib[attr_key]
                    changed = True

    if anonymize_revision_metadata:
        for elem in root.iter():
            local = elem.tag.rsplit("}", 1)[-1]
            if local in TRACKED_CHANGE_LOCAL_TAGS:
                for attr_k in list(elem.attrib.keys()):
                    attr_local = attr_k.rsplit("}", 1)[-1]
                    if attr_local == "author" and elem.attrib[attr_k] != "":
                        elem.attrib[attr_k] = ""
                        changed = True
                    elif attr_local == "date":
                        del elem.attrib[attr_k]
                        changed = True
            elif not remove_comments and part_lower.startswith("word/comments") and local == "comment":
                for attr_k in list(elem.attrib.keys()):
                    attr_local = attr_k.rsplit("}", 1)[-1]
                    if attr_local in ("author", "initials") and elem.attrib[attr_k] != "":
                        elem.attrib[attr_k] = ""
                        changed = True
                    elif attr_local == "date":
                        del elem.attrib[attr_k]
                        changed = True

    if remove_comments:
        for parent in root.iter():
            for idx in range(len(parent) - 1, -1, -1):
                child = parent[idx]
                if child.tag.rsplit("}", 1)[-1] in COMMENT_MARKER_LOCALS:
                    _remove_child_preserving_tail(parent, child, idx)
                    changed = True

    return changed


def _source_part_for_rels(rels_path: str) -> str:
    lowered = rels_path.lower()
    if lowered == "_rels/.rels":
        return ""
    if "/" in rels_path:
        dir_name, file_name = rels_path.rsplit("/", 1)
    else:
        dir_name, file_name = "", rels_path
    if dir_name.lower().endswith("/_rels"):
        parent_dir = dir_name[:-6]
    elif dir_name.lower() == "_rels":
        parent_dir = ""
    else:
        parent_dir = dir_name
    owning_name = file_name[:-5] if file_name.lower().endswith(".rels") else file_name
    return f"{parent_dir}/{owning_name}" if parent_dir else owning_name


def _reconstruct_clean_docx_bytes(
    *,
    original_bytes: bytes,
    options: DocxCleanOptions,
    had_signatures: bool,
    has_active_collaboration: bool,
    settings: Settings,
) -> tuple[bytes, list[str]]:
    """Read original ZIP in memory, sanitize selected OPC XML/parts, and emit a fresh ZIP package."""
    extra_warnings: list[str] = []
    scrub_settings_metadata = any(
        [
            options.strip_rsids,
            options.remove_core_properties,
            options.remove_app_properties,
            options.remove_custom_properties,
        ]
    )
    should_drop_people = bool(
        options.remove_comments
        or options.anonymize_revision_metadata
        or (options.remove_core_properties and not has_active_collaboration)
    )
    try:
        with zipfile.ZipFile(BytesIO(original_bytes), "r") as zf:
            scan = scan_zip_archive_safely(
                zf,
                max_entries=settings.docx_max_entries,
                max_entry_uncompressed_bytes=settings.docx_max_entry_uncompressed_bytes,
                max_total_uncompressed_bytes=settings.docx_max_total_uncompressed_bytes,
                max_compression_ratio=settings.docx_max_compression_ratio,
                raw_archive=original_bytes,
            )

            dropped_parts_lower: set[str] = set()
            rewritten_parts_lower: dict[str, bytes] = {}
            removed_settings_rel_ids: set[str] = set()

            for norm_path, info in sorted(scan.members_by_path.items()):
                low = norm_path.lower()
                if low == "docprops/custom.xml" and options.remove_custom_properties:
                    dropped_parts_lower.add(low)
                elif low.startswith("docprops/thumbnail.") and options.remove_thumbnail:
                    dropped_parts_lower.add(low)
                elif low.startswith("customxml/") and not low.endswith(".rels") and options.remove_custom_xml:
                    dropped_parts_lower.add(low)
                elif low.startswith("word/embeddings/") and options.remove_embeddings:
                    dropped_parts_lower.add(low)
                elif (
                    low.startswith("word/comments")
                    and not low.endswith(".rels")
                    and options.remove_comments
                ):
                    dropped_parts_lower.add(low)
                elif low == "word/people.xml" and should_drop_people:
                    dropped_parts_lower.add(low)
                elif (
                    low.startswith("_xmlsignatures/")
                    and not low.endswith(".rels")
                    and had_signatures
                    and options.acknowledge_signature_invalidation
                ):
                    dropped_parts_lower.add(low)

            # Inspect and scrub docProps/core.xml
            if "docprops/core.xml" in scan.members_by_lower and options.remove_core_properties:
                core_info = scan.members_by_lower["docprops/core.xml"]
                core_bytes, _, _ = stream_read_zip_member(
                    zf,
                    core_info,
                    max_entry_bytes=settings.docx_max_xml_bytes,
                    max_remaining_total_bytes=settings.docx_max_xml_bytes,
                    max_compression_ratio=settings.docx_max_compression_ratio,
                    retain_bytes=True,
                    entry_limit_code="DOCX_XML_TOO_LARGE",
                    raw_archive=original_bytes,
                )
                core_root = parse_xml_bytes_safely(
                    core_bytes,
                    max_xml_bytes=settings.docx_max_xml_bytes,
                    part_name=core_info.filename,
                )
                for idx in range(len(core_root) - 1, -1, -1):
                    if core_root[idx].tag.rsplit("}", 1)[-1] in CORE_IDENTIFYING_LOCALS:
                        _remove_child_preserving_tail(core_root, core_root[idx], idx)
                if len(core_root) == 0:
                    dropped_parts_lower.add("docprops/core.xml")
                else:
                    rewritten_parts_lower["docprops/core.xml"] = _serialize_xml(core_root)

            # Inspect and scrub docProps/app.xml
            if "docprops/app.xml" in scan.members_by_lower and options.remove_app_properties:
                app_info = scan.members_by_lower["docprops/app.xml"]
                app_bytes, _, _ = stream_read_zip_member(
                    zf,
                    app_info,
                    max_entry_bytes=settings.docx_max_xml_bytes,
                    max_remaining_total_bytes=settings.docx_max_xml_bytes,
                    max_compression_ratio=settings.docx_max_compression_ratio,
                    retain_bytes=True,
                    entry_limit_code="DOCX_XML_TOO_LARGE",
                    raw_archive=original_bytes,
                )
                app_root = parse_xml_bytes_safely(
                    app_bytes,
                    max_xml_bytes=settings.docx_max_xml_bytes,
                    part_name=app_info.filename,
                )
                for idx in range(len(app_root) - 1, -1, -1):
                    if app_root[idx].tag.rsplit("}", 1)[-1] in APP_IDENTIFYING_LOCALS:
                        _remove_child_preserving_tail(app_root, app_root[idx], idx)
                if len(app_root) == 0:
                    dropped_parts_lower.add("docprops/app.xml")
                else:
                    rewritten_parts_lower["docprops/app.xml"] = _serialize_xml(app_root)

            # Drop .rels files owned directly by dropped parts
            for norm_path in list(scan.members_by_path.keys()):
                low = norm_path.lower()
                if low.endswith(".rels") and low != "_rels/.rels":
                    owner_lower = _source_part_for_rels(norm_path).lower()
                    if owner_lower in dropped_parts_lower:
                        dropped_parts_lower.add(low)

            # Collect w15/w14 paraIds linked by preserved comments so comment threads stay valid
            preserved_comment_para_ids: set[str] = set()
            if (
                not options.remove_comments
                and "word/commentsextended.xml" in scan.members_by_lower
                and "word/commentsextended.xml" not in dropped_parts_lower
            ):
                ce_info = scan.members_by_lower["word/commentsextended.xml"]
                ce_bytes, _, _ = stream_read_zip_member(
                    zf,
                    ce_info,
                    max_entry_bytes=settings.docx_max_xml_bytes,
                    max_remaining_total_bytes=settings.docx_max_xml_bytes,
                    max_compression_ratio=settings.docx_max_compression_ratio,
                    retain_bytes=True,
                    entry_limit_code="DOCX_XML_TOO_LARGE",
                    raw_archive=original_bytes,
                )
                ce_root = parse_xml_bytes_safely(
                    ce_bytes,
                    max_xml_bytes=settings.docx_max_xml_bytes,
                    part_name=ce_info.filename,
                )
                for elem in ce_root.iter():
                    for ak, av in elem.attrib.items():
                        if ak.rsplit("}", 1)[-1] == "paraId" and av.strip():
                            preserved_comment_para_ids.add(av.strip())

            # Scrub WordprocessingML XML parts (RSIDs, paraId/textId, settings template/XSLT/docVars, charts/diagrams/webSettings)
            if (
                options.strip_rsids
                or scrub_settings_metadata
                or options.remove_comments
                or options.anonymize_revision_metadata
            ):
                for norm_path, info in sorted(scan.members_by_path.items()):
                    low = norm_path.lower()
                    if low in dropped_parts_lower or not WORD_XML_SCRUB_PARTS_RE.match(low):
                        continue
                    part_bytes, _, _ = stream_read_zip_member(
                        zf,
                        info,
                        max_entry_bytes=settings.docx_max_xml_bytes,
                        max_remaining_total_bytes=settings.docx_max_xml_bytes,
                        max_compression_ratio=settings.docx_max_compression_ratio,
                        retain_bytes=True,
                        entry_limit_code="DOCX_XML_TOO_LARGE",
                        raw_archive=original_bytes,
                    )
                    part_root = parse_xml_bytes_safely(
                        part_bytes,
                        max_xml_bytes=settings.docx_max_xml_bytes,
                        part_name=norm_path,
                    )
                    if _strip_word_xml_metadata(
                        part_root,
                        part_lower=low,
                        strip_rsids=options.strip_rsids,
                        scrub_settings_metadata=scrub_settings_metadata,
                        remove_comments=options.remove_comments,
                        anonymize_revision_metadata=options.anonymize_revision_metadata,
                        preserved_comment_para_ids=preserved_comment_para_ids,
                        removed_settings_rel_ids=removed_settings_rel_ids,
                    ):
                        rewritten_parts_lower[low] = _serialize_xml(part_root)

            # Prune dropped parts and removed settings template/XSLT relationships from .rels & [Content_Types].xml
            if dropped_parts_lower or removed_settings_rel_ids or scrub_settings_metadata:
                for norm_path, info in sorted(scan.members_by_path.items()):
                    low = norm_path.lower()
                    if low in dropped_parts_lower or not low.endswith(".rels"):
                        continue
                    rels_bytes, _, _ = stream_read_zip_member(
                        zf,
                        info,
                        max_entry_bytes=settings.docx_max_xml_bytes,
                        max_remaining_total_bytes=settings.docx_max_xml_bytes,
                        max_compression_ratio=settings.docx_max_compression_ratio,
                        retain_bytes=True,
                        entry_limit_code="DOCX_XML_TOO_LARGE",
                        raw_archive=original_bytes,
                    )
                    rels_root = parse_xml_bytes_safely(
                        rels_bytes,
                        max_xml_bytes=settings.docx_max_xml_bytes,
                        part_name=norm_path,
                    )
                    source_part = _source_part_for_rels(norm_path)
                    rels_changed = False
                    for idx in range(len(rels_root) - 1, -1, -1):
                        rel_el = rels_root[idx]
                        if rel_el.tag.rsplit("}", 1)[-1] != "Relationship":
                            continue
                        rel_id = (rel_el.attrib.get("Id") or "").strip()
                        rel_type_lower = (rel_el.attrib.get("Type") or "").strip().lower()
                        if low == "word/_rels/settings.xml.rels" and (
                            rel_id in removed_settings_rel_ids
                            or (
                                scrub_settings_metadata
                                and (
                                    rel_type_lower.endswith("/attachedtemplate")
                                    or rel_type_lower.endswith("/savethroughxslt")
                                )
                            )
                        ):
                            _remove_child_preserving_tail(rels_root, rel_el, idx)
                            rels_changed = True
                            continue

                        mode = (rel_el.attrib.get("TargetMode") or "").strip().lower()
                        if mode == "external":
                            continue
                        target = (rel_el.attrib.get("Target") or "").strip()
                        resolved_lower = resolve_opc_target(source_part, target).lower()
                        if resolved_lower in dropped_parts_lower or (
                            had_signatures
                            and options.acknowledge_signature_invalidation
                            and resolved_lower.startswith("_xmlsignatures/")
                        ):
                            _remove_child_preserving_tail(rels_root, rel_el, idx)
                            rels_changed = True
                    if rels_changed:
                        rewritten_parts_lower[low] = _serialize_xml(rels_root)

                if dropped_parts_lower and "[content_types].xml" in scan.members_by_lower:
                    ct_info = scan.members_by_lower["[content_types].xml"]
                    ct_bytes, _, _ = stream_read_zip_member(
                        zf,
                        ct_info,
                        max_entry_bytes=settings.docx_max_xml_bytes,
                        max_remaining_total_bytes=settings.docx_max_xml_bytes,
                        max_compression_ratio=settings.docx_max_compression_ratio,
                        retain_bytes=True,
                        entry_limit_code="DOCX_XML_TOO_LARGE",
                        raw_archive=original_bytes,
                    )
                    ct_root = parse_xml_bytes_safely(
                        ct_bytes,
                        max_xml_bytes=settings.docx_max_xml_bytes,
                        part_name=ct_info.filename,
                    )
                    ct_changed = False
                    for idx in range(len(ct_root) - 1, -1, -1):
                        child = ct_root[idx]
                        if child.tag.rsplit("}", 1)[-1] == "Override":
                            part_lower = (child.attrib.get("PartName") or "").strip().lstrip("/").lower()
                            if part_lower in dropped_parts_lower:
                                _remove_child_preserving_tail(ct_root, child, idx)
                                ct_changed = True
                    if ct_changed:
                        rewritten_parts_lower["[content_types].xml"] = _serialize_xml(ct_root)

            # Build fresh reconstructed ZIP package cleanly in memory with normalized timestamps & clean media
            out_buf = BytesIO()
            remaining_total_budget = settings.docx_max_total_uncompressed_bytes
            with zipfile.ZipFile(out_buf, "w", compression=zipfile.ZIP_DEFLATED) as out_zf:
                for norm_path, info in sorted(scan.members_by_path.items()):
                    low = norm_path.lower()
                    if low in dropped_parts_lower:
                        continue
                    if low in rewritten_parts_lower:
                        _write_zip_entry(out_zf, norm_path, rewritten_parts_lower[low])
                    else:
                        part_raw, read_len, _ = stream_read_zip_member(
                            zf,
                            info,
                            max_entry_bytes=settings.docx_max_entry_uncompressed_bytes,
                            max_remaining_total_bytes=remaining_total_budget,
                            max_compression_ratio=settings.docx_max_compression_ratio,
                            retain_bytes=True,
                            raw_archive=original_bytes,
                        )
                        remaining_total_budget -= read_len
                        if low.startswith("word/media/"):
                            cleaned_media, media_warn = _strip_docx_media_metadata(
                                norm_path, part_raw
                            )
                            if media_warn:
                                extra_warnings.append(media_warn)
                            _write_zip_entry(out_zf, norm_path, cleaned_media)
                        else:
                            _write_zip_entry(out_zf, norm_path, part_raw)

            return out_buf.getvalue(), extra_warnings
    except DocxCommonError as exc:
        if exc.code in (
            "DOCX_UNSAFE_XML",
            "DOCX_RESOURCE_LIMIT_EXCEEDED",
            "DOCX_XML_TOO_LARGE",
            "DOCX_UNSAFE_ARCHIVE_PATH",
            "DOCX_DUPLICATE_MEMBER",
        ):
            raise DocxSecurityValidationError(exc.message, code=exc.code) from exc
        raise MalformedDocxError(exc.message) from exc
    except zipfile.BadZipFile as exc:
        raise MalformedDocxError(f"invalid ZIP container ({exc}).") from exc


def _evaluate_verification(
    *,
    original: DocxInspectionResponse,
    cleaned: DocxInspectionResponse,
    original_text_sha256: str | None,
    cleaned_text_sha256: str | None,
    options: DocxCleanOptions,
) -> tuple[DocxCleanVerificationResult, DocxCleaningStatus, list[str]]:
    """Compare original vs. cleaned inspection results and verify text digest preservation."""
    warnings: list[str] = []
    unverified_checks: list[str] = []

    text_digest_unavailable = (
        original_text_sha256 is None or cleaned_text_sha256 is None
    )
    main_text_preserved = (
        not text_digest_unavailable
        and original_text_sha256 == cleaned_text_sha256
    )
    if text_digest_unavailable:
        unverified_checks.append("main_document_text_digest")
        warnings.append(
            "Document text digest could not be computed cleanly (for example due to XML depth or structural parse bounds); text preservation is inconclusive."
        )
    elif not main_text_preserved:
        unverified_checks.append("main_document_text_digest")
        warnings.append(
            "Document text digest did not match identically after cleaning."
        )

    remaining_identifying_tags = [
        t.qualified_name
        for t in cleaned.raw_tags
        if t.classification == "identifying"
    ]

    orig_ident = original.counts.identifying_tags
    clean_ident = cleaned.counts.identifying_tags

    targeted_failed = False
    if options.remove_custom_properties and cleaned.custom_properties.count > 0:
        targeted_failed = True
    if options.strip_rsids and cleaned.collaboration.rsid_count > 0:
        targeted_failed = True
    if options.remove_comments and cleaned.collaboration.comment_count > 0:
        targeted_failed = True
    if options.remove_embeddings and cleaned.counts.embedded_objects > 0:
        targeted_failed = True
    if options.remove_custom_xml and cleaned.counts.custom_xml_parts > 0:
        targeted_failed = True
    if (
        not options.remove_custom_xml
        and cleaned.counts.custom_xml_parts != original.counts.custom_xml_parts
    ):
        targeted_failed = True

    if cleaned.counts.raw_tags_truncated or original.counts.raw_tags_truncated:
        unverified_checks.append(
            f"Raw tag counts hit configured cap ({len(cleaned.raw_tags)} tags returned); exhaustive tag comparison truncated."
        )

    status: DocxCleanVerificationStatus
    cleaning_status: DocxCleaningStatus
    verified = main_text_preserved and not targeted_failed

    if targeted_failed or (not text_digest_unavailable and not main_text_preserved):
        status = "verification_failed"
        cleaning_status = "cleaned_partial"
        verified = False
    elif text_digest_unavailable:
        status = "verification_inconclusive"
        cleaning_status = "cleaned_partial"
        verified = False
    elif clean_ident > 0:
        status = "remaining_metadata_detected"
        cleaning_status = "cleaned_partial"
    else:
        status = "verified_clean"
        cleaning_status = (
            "cleaned_no_identifying_metadata" if orig_ident == 0 else "cleaned_verified"
        )

    verification = DocxCleanVerificationResult(
        verified=verified,
        status=status,
        main_text_preserved=main_text_preserved,
        original_text_sha256=original_text_sha256,
        cleaned_text_sha256=cleaned_text_sha256,
        original_identifying_tag_count=orig_ident,
        cleaned_identifying_tag_count=clean_ident,
        original_custom_xml_count=original.counts.custom_xml_parts,
        cleaned_custom_xml_count=cleaned.counts.custom_xml_parts,
        original_embedding_count=original.counts.embedded_objects,
        cleaned_embedding_count=cleaned.counts.embedded_objects,
        remaining_identifying_tags=remaining_identifying_tags[:100],
        unverified_checks=unverified_checks,
    )
    return verification, cleaning_status, warnings


def clean_uploaded_docx(
    *,
    raw_filename: str | None,
    data: bytes,
    options: DocxCleanOptions,
    settings: Settings,
    store: CleanedFileStore,
) -> DocxCleanResponse:
    """Clean identifying metadata from an uploaded DOCX package and return verified download info."""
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

    original_inspection = inspect_uploaded_docx(
        raw_filename=validated.filename,
        data=validated.content,
        settings=settings,
    )

    sig_count = original_inspection.security.signature_count
    had_signatures = original_inspection.security.has_digital_signatures
    if had_signatures and not options.acknowledge_signature_invalidation:
        raise SignedDocxRequiresAcknowledgmentError(sig_count)

    orig_text_sha256 = compute_docx_text_digest(
        validated.content,
        max_entries=settings.docx_max_entries,
        max_entry_uncompressed_bytes=settings.docx_max_entry_uncompressed_bytes,
        max_total_uncompressed_bytes=settings.docx_max_total_uncompressed_bytes,
        max_compression_ratio=settings.docx_max_compression_ratio,
        max_xml_bytes=settings.docx_max_xml_bytes,
        main_part_path=validated.main_part_path,
    )

    has_active_collaboration = (
        original_inspection.collaboration.comment_count > 0
        or original_inspection.collaboration.tracked_change_count > 0
    )
    cleaned_bytes, reconstruct_warnings = _reconstruct_clean_docx_bytes(
        original_bytes=validated.content,
        options=options,
        had_signatures=had_signatures,
        has_active_collaboration=has_active_collaboration,
        settings=settings,
    )
    cleaned_filename = _build_cleaned_docx_filename(validated.filename)

    try:
        cleaned_inspection = inspect_uploaded_docx(
            raw_filename=cleaned_filename,
            data=cleaned_bytes,
            settings=settings,
        )
    except FileValidationError as exc:
        raise DocxCleanRewriteError(
            f"Cleaned DOCX failed post-clean structural verification ({exc.code}).",
            code="POST_CLEAN_VERIFICATION_FAILED",
        ) from exc

    cleaned_text_sha256 = compute_docx_text_digest(
        cleaned_bytes,
        max_entries=settings.docx_max_entries,
        max_entry_uncompressed_bytes=settings.docx_max_entry_uncompressed_bytes,
        max_total_uncompressed_bytes=settings.docx_max_total_uncompressed_bytes,
        max_compression_ratio=settings.docx_max_compression_ratio,
        max_xml_bytes=settings.docx_max_xml_bytes,
        main_part_path=cleaned_inspection.file.main_part_path,
    )

    verification, cleaning_status, warnings = _evaluate_verification(
        original=original_inspection,
        cleaned=cleaned_inspection,
        original_text_sha256=orig_text_sha256,
        cleaned_text_sha256=cleaned_text_sha256,
        options=options,
    )

    if had_signatures:
        sig_impact = DocxSignatureImpact(
            had_signatures=True,
            signature_count_before=sig_count,
            acknowledged_invalidation=True,
            signatures_stripped_or_invalidated=True,
            note=(
                f"{sig_count} XML signature part(s) existed on the original DOCX; "
                "fresh package reconstruction invalidated signatures and stripped stale _xmlsignatures/ parts."
            ),
        )
    else:
        sig_impact = DocxSignatureImpact(
            had_signatures=False,
            signature_count_before=0,
            acknowledged_invalidation=options.acknowledge_signature_invalidation,
            signatures_stripped_or_invalidated=False,
            note="No XML digital signatures were detected in the original DOCX package.",
        )

    if not options.remove_custom_xml and original_inspection.counts.custom_xml_parts > 0:
        warnings.append(
            f"Preserved {original_inspection.counts.custom_xml_parts} customXml part(s) by default to protect content-control data bindings."
        )
    if not options.remove_comments and original_inspection.collaboration.comment_count > 0:
        warnings.append(
            f"Preserved {original_inspection.collaboration.comment_count} comment(s) by default; comment authors remain in word/comments.xml."
        )
    if (
        not options.anonymize_revision_metadata
        and original_inspection.collaboration.tracked_change_count > 0
    ):
        warnings.append(
            f"Retained {original_inspection.collaboration.tracked_change_count} tracked revision(s) with author/date attributes by default."
        )
    if not options.remove_embeddings and original_inspection.counts.embedded_objects > 0:
        warnings.append(
            f"Preserved {original_inspection.counts.embedded_objects} embedded object(s) by default; embedded objects may retain internal metadata."
        )
    non_public_ext_rels = [
        r
        for r in cleaned_inspection.external_relationships
        if not r.is_public_https_hyperlink
    ]
    if non_public_ext_rels:
        warnings.append(
            f"{len(non_public_ext_rels)} non-public external relationship target(s) remain inside package .rels."
        )
    for rw in reconstruct_warnings:
        if rw not in warnings:
            warnings.append(rw)

    cleaned_sha256 = hashlib.sha256(cleaned_bytes).hexdigest()
    stored = store.put(
        filename=cleaned_filename,
        mime_type=DOCX_MIME_TYPE,
        content=cleaned_bytes,
    )

    options_applied = DocxCleaningOptionsApplied(
        core_properties_cleared=options.remove_core_properties,
        app_properties_cleared=options.remove_app_properties,
        custom_properties_removed=options.remove_custom_properties,
        thumbnail_removed=options.remove_thumbnail,
        custom_xml_removed=options.remove_custom_xml,
        rsids_stripped=options.strip_rsids,
        comments_removed=options.remove_comments,
        revision_metadata_anonymized=options.anonymize_revision_metadata,
        embeddings_removed=options.remove_embeddings,
        rebuilt_package=True,
    )

    return DocxCleanResponse(
        original_filename=validated.filename,
        cleaned_filename=cleaned_filename,
        original_size_bytes=validated.size_bytes,
        cleaned_size_bytes=len(cleaned_bytes),
        original_sha256=validated.sha256,
        cleaned_sha256=cleaned_sha256,
        cleaning_status=cleaning_status,
        engine=DocxEngineInfo(
            name="zipfile+defusedxml",
            python_version=platform.python_version(),
            defusedxml_version=str(getattr(defusedxml, "__version__", "unknown")),
            status="partial_warnings" if warnings else "ok",
        ),
        options_applied=options_applied,
        signature_impact=sig_impact,
        verification=verification,
        warnings=warnings,
        limitations=list(DOCX_CLEANING_LIMITATIONS),
        download=DownloadInfo(
            download_token=stored.token,
            download_url=f"{settings.api_v1_prefix}/clean/download/{stored.token}",
            filename=stored.filename,
            mime_type=stored.mime_type,
            size_bytes=len(cleaned_bytes),
            expires_in_seconds=settings.cleaned_download_ttl_seconds,
        ),
    )
