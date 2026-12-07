"""Shared in-memory ZIP/OPC bounded reader and defusedxml helpers for DOCX files."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
from io import BytesIO
import ipaddress
import posixpath
import re
import struct
from typing import Any
from urllib.parse import urlparse
from xml.etree.ElementTree import Element
import zipfile
import zlib

from defusedxml import DefusedXmlException
import defusedxml.ElementTree as DefusedET
from PIL import ExifTags, Image

from app.schemas.docx_inspect import (
    DocxAppPropertiesSummary,
    DocxCollaborationSummary,
    DocxCorePropertiesSummary,
    DocxCustomPropertiesSummary,
    DocxCustomPropertyEntry,
    DocxEmbeddedResourceEntry,
    DocxExternalRelationshipEntry,
)

DOCX_MIME_TYPE = (
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
)

READ_CHUNK_BYTES = 64 * 1024

ZIP_LOCAL_HEADER_MAGIC = b"PK\x03\x04"
OLE2_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"

# XML namespaces used across ECMA-376 Open Packaging Conventions and WordprocessingML
OPC_CONTENT_TYPES_NS = "http://schemas.openxmlformats.org/package/2006/content-types"
OPC_RELS_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
CP_CORE_NS = "http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
DC_NS = "http://purl.org/dc/elements/1.1/"
DCTERMS_NS = "http://purl.org/dc/terms/"
APP_EXT_NS = "http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"
CUSTOM_PROPS_NS = "http://schemas.openxmlformats.org/officeDocument/2006/custom-properties"
CUSTOM_VTYPES_NS = "http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes"
WORD_MAIN_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"

REL_OFFICE_DOCUMENT = (
    "http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"
)
REL_STRICT_OFFICE_DOCUMENT = (
    "http://purl.oclc.org/ooxml/officeDocument/relationships/officeDocument"
)
REL_CORE_PROPS = (
    "http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties"
)
REL_EXTENDED_PROPS = (
    "http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties"
)
REL_CUSTOM_PROPS = (
    "http://schemas.openxmlformats.org/officeDocument/2006/relationships/custom-properties"
)

DOCX_MAIN_CONTENT_TYPES = frozenset(
    {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.template.main+xml",
    }
)
DOCM_MAIN_CONTENT_TYPES = frozenset(
    {
        "application/vnd.ms-word.document.macroEnabled.main+xml",
        "application/vnd.ms-word.template.macroEnabledTemplate.main+xml",
    }
)
XLSX_MAIN_CONTENT_TYPES = frozenset(
    {
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml",
        "application/vnd.ms-excel.sheet.macroEnabled.main+xml",
    }
)
PPTX_MAIN_CONTENT_TYPES = frozenset(
    {
        "application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml",
        "application/vnd.ms-powerpoint.presentation.macroEnabled.main+xml",
    }
)

WINDOWS_DRIVE_PREFIX_RE = re.compile(r"^[A-Za-z]:")
ISO_DATETIME_RE = re.compile(
    r"^(\d{4}-\d{2}-\d{2})(?:[T ](\d{2}:\d{2}:\d{2})(?:\.\d+)?(Z|[+-]\d{2}:?\d{2})?)?$"
)


class DocxCommonError(Exception):
    """Base error raised by shared bounded ZIP/XML helpers."""

    def __init__(self, message: str, *, code: str) -> None:
        super().__init__(message)
        self.message = message
        self.code = code


class DocxUnsafePathError(DocxCommonError):
    """Raised when a ZIP archive member contains unsafe or traversal path constructs."""

    def __init__(self, member_name: str, reason: str) -> None:
        super().__init__(
            f"Unsafe archive entry path '{member_name}': {reason}",
            code="DOCX_UNSAFE_ARCHIVE_PATH",
        )
        self.member_name = member_name


class DocxDuplicateEntryError(DocxCommonError):
    """Raised when a ZIP archive contains ambiguous duplicate or shadowed entry paths."""

    def __init__(self, member_name: str) -> None:
        super().__init__(
            f"Duplicate or case-shadowed archive entry detected: '{member_name}'.",
            code="DOCX_DUPLICATE_MEMBER",
        )
        self.member_name = member_name


class DocxArchiveLimitError(DocxCommonError):
    """Raised when ZIP decompression metrics exceed configured security limits."""

    def __init__(self, message: str, *, code: str = "DOCX_RESOURCE_LIMIT_EXCEEDED") -> None:
        super().__init__(message, code=code)


class DocxUnsafeXmlError(DocxCommonError):
    """Raised when XML content uses forbidden DTD, entity expansion, or external references."""

    def __init__(self, part_name: str, reason: str) -> None:
        super().__init__(
            f"Rejected unsafe XML construct in '{part_name}': {reason}",
            code="DOCX_UNSAFE_XML",
        )
        self.part_name = part_name


class DocxMalformedXmlError(DocxCommonError):
    """Raised when an XML package part is not valid UTF-8/XML."""

    def __init__(self, part_name: str, reason: str) -> None:
        super().__init__(
            f"Malformed XML in '{part_name}': {reason}",
            code="MALFORMED_DOCX",
        )
        self.part_name = part_name


@dataclass(frozen=True)
class OpcRelationship:
    """Single parsed relationship entry from an OPC .rels XML part."""

    rel_id: str | None
    rel_type: str
    target: str
    target_mode: str | None = None


@dataclass(frozen=True)
class ZipArchiveScanResult:
    """Validated in-memory ZIP archive metrics after streaming decompression checks."""

    entry_count: int
    total_compressed_bytes: int
    total_uncompressed_bytes: int
    max_entry_ratio: float
    members_by_path: dict[str, zipfile.ZipInfo] = field(default_factory=dict)
    members_by_lower: dict[str, zipfile.ZipInfo] = field(default_factory=dict)
    crc_errors: list[str] = field(default_factory=list)
    header_inconsistencies: list[str] = field(default_factory=list)
    has_encrypted_entries: bool = False


def validate_archive_member_path(raw_name: str, *, is_dir: bool = False) -> str:
    """Validate and normalize a ZIP entry path against traversal, absolute, and control characters."""
    if not raw_name:
        raise DocxUnsafePathError("<empty>", "entry name is empty.")
    if "\x00" in raw_name or any(ord(ch) < 32 for ch in raw_name):
        raise DocxUnsafePathError(repr(raw_name), "contains NUL or control characters.")
    if "\\" in raw_name:
        raise DocxUnsafePathError(raw_name, "contains backslashes.")
    if raw_name.startswith("/"):
        raise DocxUnsafePathError(raw_name, "absolute POSIX path is not allowed.")
    if WINDOWS_DRIVE_PREFIX_RE.match(raw_name):
        raise DocxUnsafePathError(raw_name, "Windows drive prefix is not allowed.")

    trimmed = raw_name[:-1] if (is_dir and raw_name.endswith("/")) else raw_name
    if not trimmed:
        raise DocxUnsafePathError(raw_name, "empty normalized directory path.")
    if trimmed.endswith("/") or "//" in trimmed:
        raise DocxUnsafePathError(raw_name, "contains empty path segment or trailing slash.")

    segments = trimmed.split("/")
    for seg in segments:
        if seg in ("", ".", ".."):
            raise DocxUnsafePathError(raw_name, f"contains unsafe path segment '{seg}'.")

    normalized = posixpath.normpath(trimmed)
    if normalized.startswith("..") or normalized.startswith("/"):
        raise DocxUnsafePathError(raw_name, "resolves outside archive root.")
    return normalized


def _check_compression_ratio(
    member_name: str,
    *,
    compress_type: int,
    compressed_bytes: int,
    uncompressed_bytes: int,
    max_compression_ratio: int,
) -> float:
    if compress_type == zipfile.ZIP_STORED or uncompressed_bytes == 0:
        return 1.0 if uncompressed_bytes > 0 else 0.0
    if compressed_bytes <= 0:
        raise DocxArchiveLimitError(
            f"Archive entry '{member_name}' has compressed size 0 with non-zero uncompressed data."
        )
    ratio = uncompressed_bytes / compressed_bytes
    if ratio > max_compression_ratio:
        raise DocxArchiveLimitError(
            f"Archive entry '{member_name}' compression ratio {ratio:.1f}:1 exceeds limit {max_compression_ratio}:1."
        )
    return ratio


def _validate_raw_zip_headers(raw_archive: bytes, zf: zipfile.ZipFile) -> None:
    """Inspect raw Central Directory and Local File Header filenames before Python zipfile normalizes them."""
    start_dir = getattr(zf, "start_dir", None)
    if isinstance(start_dir, int) and 0 <= start_dir < len(raw_archive):
        pos = start_dir
        archive_len = len(raw_archive)
        while pos + 46 <= archive_len and raw_archive[pos : pos + 4] == b"PK\x01\x02":
            fname_len, extra_len, comment_len = struct.unpack_from("<HHH", raw_archive, pos + 28)
            fname_end = pos + 46 + fname_len
            if fname_end > archive_len:
                break
            raw_fname = raw_archive[pos + 46 : fname_end]
            decoded = raw_fname.decode("utf-8", errors="replace")
            if b"\x00" in raw_fname:
                raise DocxUnsafePathError(repr(decoded), "contains NUL byte in central directory.")
            if b"\\" in raw_fname:
                raise DocxUnsafePathError(decoded, "contains backslash in central directory.")
            pos = fname_end + extra_len + comment_len

    for info in zf.infolist():
        off = info.header_offset
        if off + 30 <= len(raw_archive) and raw_archive[off : off + 4] == ZIP_LOCAL_HEADER_MAGIC:
            fname_len = struct.unpack_from("<H", raw_archive, off + 26)[0]
            fname_end = off + 30 + fname_len
            if fname_end <= len(raw_archive):
                raw_fname = raw_archive[off + 30 : fname_end]
                decoded = raw_fname.decode("utf-8", errors="replace")
                if b"\x00" in raw_fname:
                    raise DocxUnsafePathError(repr(decoded), "contains NUL byte in local file header.")
                if b"\\" in raw_fname:
                    raise DocxUnsafePathError(decoded, "contains backslash in local file header.")


def _locate_local_stream_slice(raw_archive: bytes, info: zipfile.ZipInfo) -> tuple[int, int] | None:
    off = info.header_offset
    if off < 0 or off + 30 > len(raw_archive):
        return None
    if raw_archive[off : off + 4] != ZIP_LOCAL_HEADER_MAGIC:
        return None
    fname_len, extra_len = struct.unpack_from("<HH", raw_archive, off + 26)
    stream_start = off + 30 + fname_len + extra_len
    stream_end = stream_start + info.compress_size
    if stream_start > len(raw_archive) or stream_end > len(raw_archive):
        return None
    return stream_start, stream_end


def stream_read_zip_member(
    zf: zipfile.ZipFile,
    info: zipfile.ZipInfo,
    *,
    max_entry_bytes: int,
    max_remaining_total_bytes: int,
    max_compression_ratio: int,
    retain_bytes: bool = True,
    entry_limit_code: str = "DOCX_RESOURCE_LIMIT_EXCEEDED",
    raw_archive: bytes | None = None,
) -> tuple[bytes, int, float]:
    """Read a single ZIP entry chunk-by-chunk while enforcing actual decompressed byte and ratio caps."""
    if info.file_size > max_entry_bytes:
        raise DocxArchiveLimitError(
            f"Archive entry '{info.filename}' declared size ({info.file_size} bytes) exceeds per-entry limit ({max_entry_bytes} bytes).",
            code=entry_limit_code,
        )
    if info.file_size > max_remaining_total_bytes:
        raise DocxArchiveLimitError(
            f"Cumulative archive uncompressed size exceeds limit ({max_remaining_total_bytes} remaining bytes).",
            code=entry_limit_code,
        )

    _check_compression_ratio(
        info.filename,
        compress_type=info.compress_type,
        compressed_bytes=info.compress_size,
        uncompressed_bytes=info.file_size,
        max_compression_ratio=max_compression_ratio,
    )

    chunks: list[bytes] = []
    actual_bytes = 0
    max_ratio = 0.0

    def _record_chunk(chunk: bytes) -> None:
        nonlocal actual_bytes, max_ratio
        actual_bytes += len(chunk)
        if actual_bytes > max_entry_bytes:
            raise DocxArchiveLimitError(
                f"Archive entry '{info.filename}' actual decompressed bytes exceed limit ({max_entry_bytes} bytes).",
                code=entry_limit_code,
            )
        if actual_bytes > max_remaining_total_bytes:
            raise DocxArchiveLimitError(
                "Archive actual cumulative decompressed bytes exceed configured limit.",
                code=entry_limit_code,
            )
        ratio = _check_compression_ratio(
            info.filename,
            compress_type=info.compress_type,
            compressed_bytes=info.compress_size,
            uncompressed_bytes=actual_bytes,
            max_compression_ratio=max_compression_ratio,
        )
        if ratio > max_ratio:
            max_ratio = ratio
        if retain_bytes:
            chunks.append(chunk)

    stream_slice = (
        _locate_local_stream_slice(raw_archive, info)
        if (raw_archive is not None and info.compress_type == zipfile.ZIP_DEFLATED)
        else None
    )
    if stream_slice is not None and raw_archive is not None:
        stream_start, stream_end = stream_slice
        pending = memoryview(raw_archive)[stream_start:stream_end]
        decompressor = zlib.decompressobj(-zlib.MAX_WBITS)
        running_crc = 0

        while len(pending) > 0:
            out = decompressor.decompress(pending, READ_CHUNK_BYTES)
            if out:
                running_crc = zlib.crc32(out, running_crc)
                _record_chunk(out)
            if decompressor.unconsumed_tail:
                pending = decompressor.unconsumed_tail
            elif decompressor.eof:
                break
            else:
                break

        while not decompressor.eof:
            tail = decompressor.flush(READ_CHUNK_BYTES)
            if not tail:
                break
            running_crc = zlib.crc32(tail, running_crc)
            _record_chunk(tail)

        if not decompressor.eof:
            raise DocxArchiveLimitError(
                f"Truncated or incomplete DEFLATE stream in entry '{info.filename}'.",
                code="MALFORMED_DOCX",
            )
        if (running_crc & 0xFFFFFFFF) != info.CRC:
            raise DocxArchiveLimitError(
                f"Bad CRC-32 for entry '{info.filename}'.",
                code="MALFORMED_DOCX",
            )
        if info.file_size != 0xFFFFFFFF and actual_bytes != info.file_size:
            raise DocxArchiveLimitError(
                f"Declared ZIP entry size ({info.file_size}) disagrees with actual decompressed size ({actual_bytes}) in '{info.filename}'.",
                code="MALFORMED_DOCX",
            )
    else:
        with zf.open(info, "r") as stream:
            while True:
                chunk = stream.read(READ_CHUNK_BYTES)
                if not chunk:
                    break
                _record_chunk(chunk)

    return (b"".join(chunks) if retain_bytes else b""), actual_bytes, max_ratio


def scan_zip_archive_safely(
    zf: zipfile.ZipFile,
    *,
    max_entries: int,
    max_entry_uncompressed_bytes: int,
    max_total_uncompressed_bytes: int,
    max_compression_ratio: int,
    raw_archive: bytes | None = None,
    tolerate_crc_errors: bool = False,
) -> ZipArchiveScanResult:
    """Validate path safety, duplicate members, encryption flags, and real decompressed byte limits."""
    infos = zf.infolist()
    if len(infos) > max_entries:
        raise DocxArchiveLimitError(
            f"Archive contains {len(infos)} entries, exceeding maximum limit of {max_entries}."
        )

    if raw_archive is not None:
        _validate_raw_zip_headers(raw_archive, zf)

    members_by_path: dict[str, zipfile.ZipInfo] = {}
    members_by_lower: dict[str, zipfile.ZipInfo] = {}
    crc_errors: list[str] = []
    header_inconsistencies: list[str] = []
    has_encrypted_entries = False
    declared_total = 0
    actual_total = 0
    total_compressed = 0
    max_ratio = 0.0

    for info in infos:
        is_dir = info.is_dir()
        normalized = validate_archive_member_path(info.filename, is_dir=is_dir)
        lowered = normalized.lower()

        if normalized in members_by_path or lowered in members_by_lower:
            raise DocxDuplicateEntryError(info.filename)

        if is_dir:
            continue

        if raw_archive is not None and not (info.flag_bits & 0x8):
            off = info.header_offset
            if off + 30 <= len(raw_archive) and raw_archive[off : off + 4] == ZIP_LOCAL_HEADER_MAGIC:
                lh_crc, lh_csize, lh_fsize = struct.unpack_from("<III", raw_archive, off + 14)
                if (
                    lh_crc != info.CRC
                    or lh_csize != info.compress_size
                    or (info.file_size != 0xFFFFFFFF and lh_fsize != info.file_size)
                ):
                    msg = (
                        f"Local header vs central directory mismatch for '{normalized}' "
                        f"(LH size={lh_fsize}/CRC={lh_crc:#x} vs CD size={info.file_size}/CRC={info.CRC:#x})."
                    )
                    if tolerate_crc_errors:
                        header_inconsistencies.append(msg)
                    else:
                        raise DocxArchiveLimitError(msg, code="MALFORMED_DOCX")

        if info.flag_bits & 0x1:
            if tolerate_crc_errors:
                has_encrypted_entries = True
                members_by_path[normalized] = info
                members_by_lower[lowered] = info
                total_compressed += max(0, info.compress_size)
                continue
            raise DocxArchiveLimitError(
                f"Archive entry '{info.filename}' uses ZIP-level encryption.",
                code="DOCX_ENCRYPTED_PASSWORD_REQUIRED",
            )

        declared_total += max(0, info.file_size)
        if declared_total > max_total_uncompressed_bytes:
            raise DocxArchiveLimitError(
                f"Cumulative archive declared size ({declared_total} bytes) exceeds limit ({max_total_uncompressed_bytes} bytes)."
            )

        remaining_budget = max_total_uncompressed_bytes - actual_total
        actual_entry_bytes = 0
        ratio = 0.0
        try:
            _, actual_entry_bytes, ratio = stream_read_zip_member(
                zf,
                info,
                max_entry_bytes=max_entry_uncompressed_bytes,
                max_remaining_total_bytes=remaining_budget,
                max_compression_ratio=max_compression_ratio,
                retain_bytes=False,
                raw_archive=raw_archive,
            )
        except DocxArchiveLimitError as exc:
            if tolerate_crc_errors and exc.code == "MALFORMED_DOCX":
                crc_errors.append(exc.message)
                actual_entry_bytes = min(max(0, info.file_size), max_entry_uncompressed_bytes)
            else:
                raise
        except (zipfile.BadZipFile, zlib.error, EOFError) as exc:
            msg = f"Corrupt ZIP stream in entry '{normalized}': {exc}"
            if tolerate_crc_errors:
                crc_errors.append(msg)
                actual_entry_bytes = min(max(0, info.file_size), max_entry_uncompressed_bytes)
            else:
                raise DocxArchiveLimitError(msg, code="MALFORMED_DOCX") from exc
        except RuntimeError as exc:
            msg = str(exc).lower()
            if "encrypted" in msg or "password" in msg:
                if tolerate_crc_errors:
                    has_encrypted_entries = True
                else:
                    raise DocxArchiveLimitError(
                        f"Archive entry '{info.filename}' requires a password.",
                        code="DOCX_ENCRYPTED_PASSWORD_REQUIRED",
                    ) from exc
            elif tolerate_crc_errors:
                crc_errors.append(f"Unable to read entry '{normalized}': {exc}")
            else:
                raise DocxArchiveLimitError(
                    f"Unable to read archive entry '{info.filename}': {exc}",
                    code="MALFORMED_DOCX",
                ) from exc

        actual_total += actual_entry_bytes
        total_compressed += max(0, info.compress_size)
        if ratio > max_ratio:
            max_ratio = ratio

        members_by_path[normalized] = info
        members_by_lower[lowered] = info

    return ZipArchiveScanResult(
        entry_count=len(members_by_path),
        total_compressed_bytes=total_compressed,
        total_uncompressed_bytes=actual_total,
        max_entry_ratio=round(max_ratio, 2),
        members_by_path=members_by_path,
        members_by_lower=members_by_lower,
        crc_errors=crc_errors,
        header_inconsistencies=header_inconsistencies,
        has_encrypted_entries=has_encrypted_entries,
    )


def parse_xml_bytes_safely(
    xml_bytes: bytes,
    *,
    max_xml_bytes: int,
    part_name: str = "XML",
) -> Element:
    """Parse XML bytes strictly in memory with DTD, entity expansion, and external reference protection."""
    if len(xml_bytes) > max_xml_bytes:
        raise DocxArchiveLimitError(
            f"XML part '{part_name}' size ({len(xml_bytes)} bytes) exceeds limit ({max_xml_bytes} bytes).",
            code="DOCX_XML_TOO_LARGE",
        )

    cleaned = xml_bytes.lstrip(b"\xef\xbb\xbf")
    try:
        return DefusedET.fromstring(
            cleaned,
            forbid_dtd=True,
            forbid_entities=True,
            forbid_external=True,
        )
    except DefusedXmlException as exc:
        raise DocxUnsafeXmlError(part_name, str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise DocxMalformedXmlError(part_name, str(exc)) from exc


def read_and_parse_xml_member(
    zf: zipfile.ZipFile,
    info: zipfile.ZipInfo,
    *,
    max_xml_bytes: int,
    max_compression_ratio: int,
) -> Element:
    """Boundedly decompress an XML member from ZIP and parse it cleanly via defusedxml."""
    raw_bytes, _, _ = stream_read_zip_member(
        zf,
        info,
        max_entry_bytes=max_xml_bytes,
        max_remaining_total_bytes=max_xml_bytes,
        max_compression_ratio=max_compression_ratio,
        retain_bytes=True,
        entry_limit_code="DOCX_XML_TOO_LARGE",
    )
    return parse_xml_bytes_safely(
        raw_bytes,
        max_xml_bytes=max_xml_bytes,
        part_name=info.filename,
    )


def parse_content_types_xml(root: Element) -> tuple[dict[str, str], dict[str, str]]:
    """Extract Default extension mappings and Override part mappings from [Content_Types].xml."""
    defaults: dict[str, str] = {}
    overrides: dict[str, str] = {}
    for child in root:
        tag_local = child.tag.rsplit("}", 1)[-1]
        if tag_local == "Default":
            ext = (child.attrib.get("Extension") or "").strip().lower()
            ctype = (child.attrib.get("ContentType") or "").strip()
            if ext and ctype:
                defaults[ext] = ctype
        elif tag_local == "Override":
            part_name = (child.attrib.get("PartName") or "").strip().lstrip("/")
            ctype = (child.attrib.get("ContentType") or "").strip()
            if part_name and ctype:
                overrides[part_name] = ctype
    return defaults, overrides


def parse_relationships_xml(root: Element) -> list[OpcRelationship]:
    """Extract all OPC relationships from a .rels XML document."""
    relationships: list[OpcRelationship] = []
    for child in root:
        if child.tag.rsplit("}", 1)[-1] != "Relationship":
            continue
        rel_type = (child.attrib.get("Type") or "").strip()
        target = (child.attrib.get("Target") or "").strip()
        rel_id = (child.attrib.get("Id") or "").strip() or None
        target_mode = (child.attrib.get("TargetMode") or "").strip() or None
        if rel_type and target:
            relationships.append(
                OpcRelationship(
                    rel_id=rel_id,
                    rel_type=rel_type,
                    target=target,
                    target_mode=target_mode,
                )
            )
    return relationships


def resolve_opc_target(source_part: str, target: str) -> str:
    """Resolve an internal OPC relative target safely against its owning part directory."""
    if not target or target.startswith("/"):
        return target.lstrip("/")
    source_dir = posixpath.dirname(source_part)
    joined = posixpath.join(source_dir, target) if source_dir else target
    return posixpath.normpath(joined).lstrip("/")


def normalize_iso_datetime(raw: str | None) -> str | None:
    """Normalize W3C/ISO-8601 timestamps found in core.xml without guessing missing parts."""
    if not raw:
        return None
    text = raw.strip()
    if not text:
        return None
    candidate = text.replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(candidate)
        if parsed.tzinfo is not None:
            return parsed.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        return parsed.strftime("%Y-%m-%dT%H:%M:%S")
    except ValueError:
        match = ISO_DATETIME_RE.match(text)
        if match:
            return text
        return text[:128]


def _clean_text(value: str | None, *, max_chars: int = 4096) -> str | None:
    if value is None:
        return None
    cleaned = "".join(ch for ch in value if ord(ch) >= 32 or ch in ("\n", "\t")).strip()
    if not cleaned:
        return None
    return cleaned[:max_chars]


def _parse_optional_nonneg_int(value: str | None) -> int | None:
    text = _clean_text(value, max_chars=32)
    if text is None:
        return None
    try:
        parsed = int(text)
        return parsed if parsed >= 0 else None
    except ValueError:
        return None


def _parse_optional_bool(value: str | None) -> bool | None:
    text = _clean_text(value, max_chars=16)
    if text is None:
        return None
    lowered = text.lower()
    if lowered in ("true", "1", "yes"):
        return True
    if lowered in ("false", "0", "no"):
        return False
    return None


def extract_core_properties(root: Element) -> DocxCorePropertiesSummary:
    """Extract normalized Dublin Core and OPC properties from parsed docProps/core.xml."""
    fields: dict[str, str] = {}
    for child in root:
        local = child.tag.rsplit("}", 1)[-1]
        text = _clean_text(child.text)
        if text is not None:
            fields[local] = text

    raw_keywords = fields.get("keywords", "")
    keywords = [
        item.strip()
        for item in re.split(r"[;,]", raw_keywords)
        if item.strip()
    ]

    return DocxCorePropertiesSummary(
        status="found" if fields else "not_present",
        title=fields.get("title"),
        subject=fields.get("subject"),
        creator=fields.get("creator"),
        keywords=keywords,
        description=fields.get("description"),
        last_modified_by=fields.get("lastModifiedBy"),
        revision=fields.get("revision"),
        created=normalize_iso_datetime(fields.get("created")),
        modified=normalize_iso_datetime(fields.get("modified")),
        last_printed=normalize_iso_datetime(fields.get("lastPrinted")),
        category=fields.get("category"),
        content_status=fields.get("contentStatus"),
        identifier=fields.get("identifier"),
        language=fields.get("language"),
        version=fields.get("version"),
    )


def extract_app_properties(root: Element) -> DocxAppPropertiesSummary:
    """Extract normalized Extended Properties from parsed docProps/app.xml."""
    fields: dict[str, str] = {}
    has_heading_pairs = False
    titles_of_parts: list[str] = []

    for child in root:
        local = child.tag.rsplit("}", 1)[-1]
        if local == "HeadingPairs":
            has_heading_pairs = True
            continue
        if local == "TitlesOfParts":
            for desc in child.iter():
                if desc is child:
                    continue
                d_local = desc.tag.rsplit("}", 1)[-1]
                if d_local in ("lpstr", "lpwstr", "bstr") and desc.text:
                    cleaned = _clean_text(desc.text, max_chars=256)
                    if cleaned and len(titles_of_parts) < 100:
                        titles_of_parts.append(cleaned)
            continue
        text = _clean_text(child.text)
        if text is not None:
            fields[local] = text

    return DocxAppPropertiesSummary(
        status="found" if (fields or has_heading_pairs or titles_of_parts) else "not_present",
        application=fields.get("Application"),
        app_version=fields.get("AppVersion"),
        company=fields.get("Company"),
        manager=fields.get("Manager"),
        template=fields.get("Template"),
        total_time_minutes=_parse_optional_nonneg_int(fields.get("TotalTime")),
        pages=_parse_optional_nonneg_int(fields.get("Pages")),
        words=_parse_optional_nonneg_int(fields.get("Words")),
        characters=_parse_optional_nonneg_int(fields.get("Characters")),
        characters_with_spaces=_parse_optional_nonneg_int(
            fields.get("CharactersWithSpaces")
        ),
        lines=_parse_optional_nonneg_int(fields.get("Lines")),
        paragraphs=_parse_optional_nonneg_int(fields.get("Paragraphs")),
        doc_security=_parse_optional_nonneg_int(fields.get("DocSecurity")),
        hyperlink_base=fields.get("HyperlinkBase"),
        shared_doc=_parse_optional_bool(fields.get("SharedDoc")),
        has_heading_pairs=has_heading_pairs,
        titles_of_parts=titles_of_parts,
    )


def extract_custom_properties(
    root: Element,
    *,
    max_listed: int = 100,
) -> DocxCustomPropertiesSummary:
    """Extract bounded user-defined properties from parsed docProps/custom.xml."""
    entries: list[DocxCustomPropertyEntry] = []
    truncated = False

    for child in root:
        if child.tag.rsplit("}", 1)[-1] != "property":
            continue
        if len(entries) >= max_listed:
            truncated = True
            break

        prop_name = _clean_text(child.attrib.get("name"), max_chars=256)
        if not prop_name:
            continue
        fmtid = _clean_text(child.attrib.get("fmtid"), max_chars=128)
        value_type: str | None = None
        value: Any = None

        for val_child in child:
            value_type = val_child.tag.rsplit("}", 1)[-1]
            value = _clean_text(val_child.text)
            break

        entries.append(
            DocxCustomPropertyEntry(
                name=prop_name,
                value_type=value_type,
                value=value,
                fmtid=fmtid,
            )
        )

    status = "truncated" if truncated else ("found" if entries else "not_present")
    return DocxCustomPropertiesSummary(
        status=status,
        count=len(entries),
        truncated=truncated,
        properties=entries,
    )


SUSPICIOUS_FIELD_KEYWORDS_RE = re.compile(
    r"\b(DDEAUTO|DDE|INCLUDETEXT|INCLUDEPICTURE)\b",
    re.IGNORECASE,
)

TRACKED_CHANGE_LOCAL_TAGS = frozenset(
    {"ins", "del", "rPrChange", "pPrChange", "moveFrom", "moveTo", "sectPrChange", "tblPrChange"}
)
COLLABORATION_SCAN_PARTS_RE = re.compile(
    r"^word/(?:document|header\d*|footer\d*|footnotes|endnotes)\.xml$",
    re.IGNORECASE,
)
RSID_AUXILIARY_PARTS_RE = re.compile(
    r"^word/(?:document|header\d*|footer\d*|footnotes|endnotes|webSettings|glossary/document|charts/[^/]+|diagrams/[^/]+)\.xml$",
    re.IGNORECASE,
)
MAX_COLLABORATION_AUTHORS = 100
MAX_RESOURCES_LISTED = 200
MAX_EXT_RELS_LISTED = 200
MAX_SUSPICIOUS_FIELDS_LISTED = 50
MAX_DOCX_MEDIA_EXIF_SCANNED = 20
MAX_DOCX_MEDIA_EXIF_BYTES = 8 * 1024 * 1024
DOCX_RASTER_MEDIA_EXTS = frozenset({".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp"})


def is_public_https_hyperlink(rel_type: str, target: str) -> bool:
    """Return True only when an external OPC relationship is a standard public https:// hyperlink."""
    rel_tail = rel_type.strip().rsplit("/", 1)[-1].lower()
    if rel_tail != "hyperlink":
        return False
    stripped = target.strip()
    if not stripped or _is_unc_or_local_target(stripped):
        return False
    parsed = urlparse(stripped)
    if parsed.scheme.lower() != "https" or not parsed.hostname:
        return False
    if parsed.username is not None or parsed.password is not None:
        return False
    host = parsed.hostname.lower().rstrip(".")
    if host in {"localhost"} or host.endswith((".local", ".internal", ".localhost")):
        return False
    try:
        ip_obj = ipaddress.ip_address(host)
        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_reserved
            or ip_obj.is_multicast
        ):
            return False
    except ValueError:
        if "." not in host:
            return False
    return True


def inspect_media_part_metadata(part_path: str, raw_bytes: bytes) -> str | None:
    """Inspect bounded raster media bytes in memory for embedded EXIF, XMP, or text metadata."""
    ext = posixpath.splitext(part_path.lower())[1]
    if ext not in DOCX_RASTER_MEDIA_EXTS or not raw_bytes:
        return None
    indicators: list[str] = []
    if b"http://ns.adobe.com/xap/1.0/" in raw_bytes[:65536]:
        indicators.append("XMP")
    try:
        with Image.open(BytesIO(raw_bytes)) as img:
            exif = img.getexif()
            if exif and len(exif) > 0:
                indicators.append(f"EXIF({len(exif)} tags)")
                try:
                    if exif.get_ifd(0x8825):
                        indicators.append("GPS")
                except Exception:
                    pass
            if ext == ".png":
                # Pillow populates img.text for tEXt/zTXt/iTXt chunks.
                text_keys = getattr(img, "text", {}) or {}
                if text_keys:
                    indicators.append(f"PNGText({len(text_keys)})")
    except Exception:
        return None
    if not indicators:
        return None
    return ", ".join(indicators)


def inspect_zip_offsets(data: bytes) -> tuple[int, int]:
    """Detect prepended bytes before first ZIP local header and trailing bytes after valid EOCD."""
    first_lh = data.find(ZIP_LOCAL_HEADER_MAGIC)
    leading_bytes = first_lh if first_lh > 0 else 0

    trailing_bytes = 0
    search_end = len(data)
    while search_end >= 22:
        eocd_pos = data.rfind(b"PK\x05\x06", 0, search_end)
        if eocd_pos == -1:
            break
        if eocd_pos + 22 <= len(data):
            comment_len = struct.unpack_from("<H", data, eocd_pos + 20)[0]
            eocd_end = eocd_pos + 22 + comment_len
            if eocd_end <= len(data):
                trailing_bytes = len(data) - eocd_end
                break
        search_end = eocd_pos + 3

    return leading_bytes, trailing_bytes


def _is_unc_or_local_target(target: str) -> bool:
    stripped = target.strip()
    lowered = stripped.lower()
    return (
        stripped.startswith("\\\\")
        or lowered.startswith("file:")
        or bool(WINDOWS_DRIVE_PREFIX_RE.match(stripped))
    )


def _source_part_for_rels(rels_path: str) -> str:
    """Resolve the OPC source owning part path corresponding to a .rels file."""
    lowered = rels_path.lower()
    if lowered == "_rels/.rels":
        return ""
    dir_name, file_name = posixpath.split(rels_path)
    if dir_name.lower().endswith("/_rels"):
        parent_dir = dir_name[:-6]
    elif dir_name.lower() == "_rels":
        parent_dir = ""
    else:
        parent_dir = dir_name
    owning_name = file_name[:-5] if file_name.lower().endswith(".rels") else file_name
    return posixpath.join(parent_dir, owning_name) if parent_dir else owning_name


@dataclass(frozen=True)
class DocxPackageDetails:
    """Bounded in-memory extraction of DOCX properties, collaboration state, resources, and topology."""

    has_content_types: bool
    has_root_rels: bool
    has_main_document: bool
    main_part_path: str | None
    main_content_type: str | None
    core_properties: DocxCorePropertiesSummary
    app_properties: DocxAppPropertiesSummary
    custom_properties: DocxCustomPropertiesSummary
    collaboration: DocxCollaborationSummary
    embedded_resources: list[DocxEmbeddedResourceEntry] = field(default_factory=list)
    external_relationships: list[DocxExternalRelationshipEntry] = field(default_factory=list)
    signature_parts: list[str] = field(default_factory=list)
    custom_xml_parts: int = 0
    embedded_object_count: int = 0
    media_count: int = 0
    thumbnail_present: bool = False
    has_macros_or_vba: bool = False
    has_activex: bool = False
    has_remote_template: bool = False
    attached_template: str | None = None
    save_through_xslt: str | None = None
    doc_protection_flags: list[str] = field(default_factory=list)
    suspicious_field_instructions: list[tuple[str, str]] = field(default_factory=list)
    missing_relationship_targets: list[str] = field(default_factory=list)
    orphan_parts: list[str] = field(default_factory=list)
    media_metadata_entries: list[tuple[str, str]] = field(default_factory=list)
    para_id_count: int = 0
    warnings: list[str] = field(default_factory=list)


def inspect_docx_package_details(
    zf: zipfile.ZipFile,
    scan: ZipArchiveScanResult,
    *,
    max_xml_bytes: int,
    max_compression_ratio: int,
    raw_archive: bytes | None = None,
    main_part_hint: str | None = None,
    main_ctype_hint: str | None = None,
) -> DocxPackageDetails:
    """Inspect all DOCX metadata XML parts, relationships, and auxiliary resources in memory safely."""
    warnings: list[str] = []

    def _safe_parse_member(member_lower: str) -> Element | None:
        info = scan.members_by_lower.get(member_lower)
        if info is None:
            return None
        try:
            raw_bytes, _, _ = stream_read_zip_member(
                zf,
                info,
                max_entry_bytes=max_xml_bytes,
                max_remaining_total_bytes=max_xml_bytes,
                max_compression_ratio=max_compression_ratio,
                retain_bytes=True,
                entry_limit_code="DOCX_XML_TOO_LARGE",
                raw_archive=raw_archive,
            )
            return parse_xml_bytes_safely(
                raw_bytes,
                max_xml_bytes=max_xml_bytes,
                part_name=info.filename,
            )
        except DocxUnsafeXmlError:
            raise
        except DocxArchiveLimitError as exc:
            if exc.code == "DOCX_XML_TOO_LARGE":
                warnings.append(
                    f"XML part '{info.filename}' exceeded DOCX_MAX_XML_BYTES and was skipped."
                )
            else:
                warnings.append(
                    f"Could not read XML part '{info.filename}' cleanly ({exc.code})."
                )
            return None
        except (DocxMalformedXmlError, zipfile.BadZipFile, zlib.error, RuntimeError):
            warnings.append(f"XML part '{info.filename}' failed structural or XML parsing.")
            return None

    defaults: dict[str, str] = {}
    overrides: dict[str, str] = {}
    has_content_types = "[content_types].xml" in scan.members_by_lower
    if has_content_types:
        ct_root = _safe_parse_member("[content_types].xml")
        if ct_root is not None:
            defaults, overrides = parse_content_types_xml(ct_root)

    overrides_lower = {k.lower(): v for k, v in overrides.items()}

    def _content_type_for(part_path: str) -> str | None:
        lower = part_path.lower()
        if lower in overrides_lower:
            return overrides_lower[lower]
        ext = posixpath.splitext(lower)[1].lstrip(".")
        return defaults.get(ext)

    # Relationships scan across all .rels parts
    has_root_rels = "_rels/.rels" in scan.members_by_lower
    external_relationships: list[DocxExternalRelationshipEntry] = []
    missing_targets: list[str] = []
    reachable_from_root: set[str] = set()
    internal_edges: dict[str, list[str]] = {}
    rels_to_ext_targets: dict[tuple[str, str], str] = {}
    main_part_path = main_part_hint

    for norm_path in sorted(scan.members_by_path.keys()):
        if not norm_path.lower().endswith(".rels"):
            continue
        rels_root = _safe_parse_member(norm_path.lower())
        if rels_root is None:
            continue
        source_part = _source_part_for_rels(norm_path)
        source_key = source_part.lower()
        for rel in parse_relationships_xml(rels_root):
            if rel.target_mode and rel.target_mode.lower() == "external":
                if len(external_relationships) < MAX_EXT_RELS_LISTED:
                    external_relationships.append(
                        DocxExternalRelationshipEntry(
                            source_part=source_part or "[package]",
                            rel_id=rel.rel_id,
                            rel_type=rel.rel_type,
                            target=rel.target[:512],
                            is_unc_or_local_path=_is_unc_or_local_target(rel.target),
                            is_public_https_hyperlink=is_public_https_hyperlink(
                                rel.rel_type, rel.target
                            ),
                        )
                    )
                if rel.rel_id:
                    rels_to_ext_targets[(source_key, rel.rel_id)] = rel.target
            else:
                resolved = resolve_opc_target(source_part, rel.target)
                resolved_lower = resolved.lower()
                if (
                    norm_path.lower() == "_rels/.rels"
                    and rel.rel_type in (REL_OFFICE_DOCUMENT, REL_STRICT_OFFICE_DOCUMENT)
                    and main_part_path is None
                ):
                    main_part_path = resolved
                if resolved_lower in scan.members_by_lower:
                    internal_edges.setdefault(source_key, []).append(resolved_lower)
                elif resolved_lower and not resolved_lower.startswith("#"):
                    if resolved not in missing_targets and len(missing_targets) < 100:
                        missing_targets.append(resolved)

    if main_part_path is None and "word/document.xml" in scan.members_by_lower:
        main_part_path = scan.members_by_lower["word/document.xml"].filename
    has_main_document = bool(
        main_part_path and main_part_path.lower() in scan.members_by_lower
    )
    main_content_type = main_ctype_hint or (
        _content_type_for(main_part_path) if main_part_path else None
    )

    # Compute reachable OPC parts from package root _rels/.rels
    if has_root_rels:
        queue = [""]
        visited_sources: set[str] = set()
        while queue:
            src = queue.pop(0)
            if src in visited_sources:
                continue
            visited_sources.add(src)
            for tgt in internal_edges.get(src, []):
                reachable_from_root.add(tgt)
                queue.append(tgt)

    orphan_parts: list[str] = []
    if has_root_rels:
        for norm_path in sorted(scan.members_by_path.keys()):
            low = norm_path.lower()
            if low == "[content_types].xml" or low.endswith(".rels"):
                continue
            if low not in reachable_from_root:
                orphan_parts.append(norm_path)

    # Core / App / Custom Properties
    core_props = DocxCorePropertiesSummary(status="not_present")
    if "docprops/core.xml" in scan.members_by_lower:
        core_root = _safe_parse_member("docprops/core.xml")
        core_props = (
            extract_core_properties(core_root)
            if core_root is not None
            else DocxCorePropertiesSummary(status="parse_error")
        )

    app_props = DocxAppPropertiesSummary(status="not_present")
    if "docprops/app.xml" in scan.members_by_lower:
        app_root = _safe_parse_member("docprops/app.xml")
        app_props = (
            extract_app_properties(app_root)
            if app_root is not None
            else DocxAppPropertiesSummary(status="parse_error")
        )

    custom_props = DocxCustomPropertiesSummary(status="not_present")
    if "docprops/custom.xml" in scan.members_by_lower:
        custom_root = _safe_parse_member("docprops/custom.xml")
        custom_props = (
            extract_custom_properties(custom_root)
            if custom_root is not None
            else DocxCustomPropertiesSummary(status="parse_error")
        )

    # Collaboration, Settings & Static Field Indicators
    comment_count = 0
    comment_authors: list[str] = []
    tracked_change_count = 0
    tracked_change_authors: list[str] = []
    rsids: set[str] = set()
    rsid_root: str | None = None
    doc_var_count = 0
    doc_protection_flags: list[str] = []
    attached_template: str | None = None
    save_through_xslt: str | None = None
    has_remote_template = False
    suspicious_fields: list[tuple[str, str]] = []

    if "word/comments.xml" in scan.members_by_lower:
        comments_root = _safe_parse_member("word/comments.xml")
        if comments_root is not None:
            for elem in comments_root.iter():
                if elem.tag.rsplit("}", 1)[-1] == "comment":
                    comment_count += 1
                    for k, v in elem.attrib.items():
                        if k.rsplit("}", 1)[-1] == "author":
                            author = _clean_text(v, max_chars=256)
                            if (
                                author
                                and author not in comment_authors
                                and len(comment_authors) < MAX_COLLABORATION_AUTHORS
                            ):
                                comment_authors.append(author)

    has_people_part = "word/people.xml" in scan.members_by_lower

    if "word/settings.xml" in scan.members_by_lower:
        settings_root = _safe_parse_member("word/settings.xml")
        if settings_root is not None:
            for elem in settings_root.iter():
                local = elem.tag.rsplit("}", 1)[-1]
                if local == "rsidRoot":
                    for k, v in elem.attrib.items():
                        if k.rsplit("}", 1)[-1] == "val" and v.strip():
                            rsid_root = v.strip()[:32]
                            rsids.add(rsid_root)
                elif local == "rsid":
                    for k, v in elem.attrib.items():
                        if k.rsplit("}", 1)[-1] == "val" and v.strip():
                            rsids.add(v.strip()[:32])
                elif local in ("documentProtection", "writeProtection"):
                    edit_val = None
                    for k, v in elem.attrib.items():
                        if k.rsplit("}", 1)[-1] == "edit":
                            edit_val = v
                    flag = f"{local}:{edit_val}" if edit_val else local
                    if flag not in doc_protection_flags:
                        doc_protection_flags.append(flag)
                elif local == "attachedTemplate":
                    rid = next(
                        (v for k, v in elem.attrib.items() if k.rsplit("}", 1)[-1] == "id"),
                        None,
                    )
                    if rid:
                        ext_target = rels_to_ext_targets.get(("word/settings.xml", rid))
                        if ext_target:
                            attached_template = ext_target[:512]
                            has_remote_template = True
                elif local == "saveThroughXslt":
                    rid = next(
                        (v for k, v in elem.attrib.items() if k.rsplit("}", 1)[-1] == "id"),
                        None,
                    )
                    save_through_xslt = rels_to_ext_targets.get(
                        ("word/settings.xml", rid or ""), rid or "configured"
                    )
                elif local == "docVar":
                    doc_var_count += 1

    # Also check external attachedTemplate rel directly on settings.xml
    for ext_rel in external_relationships:
        if "attachedtemplate" in ext_rel.rel_type.lower():
            has_remote_template = True
            if not attached_template:
                attached_template = ext_rel.target

    para_ids: set[str] = set()
    for norm_path, _info in sorted(scan.members_by_path.items()):
        low = norm_path.lower()
        is_collab_part = bool(COLLABORATION_SCAN_PARTS_RE.match(low)) or (
            main_part_path is not None and low == main_part_path.lower()
        )
        is_aux_rsid_part = bool(RSID_AUXILIARY_PARTS_RE.match(low))
        if not is_collab_part and not is_aux_rsid_part:
            continue
        part_root = _safe_parse_member(low)
        if part_root is None:
            continue
        for elem in part_root.iter():
            local = elem.tag.rsplit("}", 1)[-1]
            for attr_k, attr_v in elem.attrib.items():
                attr_local = attr_k.rsplit("}", 1)[-1]
                if attr_local.startswith("rsid") and attr_v.strip():
                    rsids.add(attr_v.strip()[:32])
                elif attr_local in ("paraId", "textId", "durableId") and attr_v.strip():
                    para_ids.add(attr_v.strip()[:32])
            if not is_collab_part:
                continue
            if local in TRACKED_CHANGE_LOCAL_TAGS:
                tracked_change_count += 1
                for attr_k, attr_v in elem.attrib.items():
                    if attr_k.rsplit("}", 1)[-1] == "author":
                        author = _clean_text(attr_v, max_chars=256)
                        if (
                            author
                            and author not in tracked_change_authors
                            and len(tracked_change_authors) < MAX_COLLABORATION_AUTHORS
                        ):
                            tracked_change_authors.append(author)
            elif local == "instrText" and elem.text:
                txt = _clean_text(elem.text, max_chars=256)
                if (
                    txt
                    and SUSPICIOUS_FIELD_KEYWORDS_RE.search(txt)
                    and len(suspicious_fields) < MAX_SUSPICIOUS_FIELDS_LISTED
                ):
                    suspicious_fields.append((norm_path, txt))
            elif local == "fldSimple":
                for attr_k, attr_v in elem.attrib.items():
                    if attr_k.rsplit("}", 1)[-1] == "instr":
                        txt = _clean_text(attr_v, max_chars=256)
                        if (
                            txt
                            and SUSPICIOUS_FIELD_KEYWORDS_RE.search(txt)
                            and len(suspicious_fields) < MAX_SUSPICIOUS_FIELDS_LISTED
                        ):
                            suspicious_fields.append((norm_path, txt))

    # Auxiliary resource inventory (embeddings, media, customXml, thumbnail, signatures, macros/activeX)
    embedded_resources: list[DocxEmbeddedResourceEntry] = []
    signature_parts: list[str] = []
    custom_xml_parts = 0
    embedded_object_count = 0
    media_count = 0
    media_metadata_entries: list[tuple[str, str]] = []
    media_exif_scanned = 0
    thumbnail_present = False
    has_macros_or_vba = False
    has_activex = False

    if any(ct in DOCM_MAIN_CONTENT_TYPES for ct in overrides_lower.values()):
        has_macros_or_vba = True

    for norm_path, info in sorted(scan.members_by_path.items()):
        low = norm_path.lower()
        ctype = _content_type_for(norm_path)
        category: str | None = None

        if low.startswith("word/embeddings/"):
            embedded_object_count += 1
            category = "embedding"
        elif low.startswith("word/media/"):
            media_count += 1
            category = "media"
            media_ext = posixpath.splitext(low)[1]
            if (
                media_ext in DOCX_RASTER_MEDIA_EXTS
                and media_exif_scanned < MAX_DOCX_MEDIA_EXIF_SCANNED
                and info.file_size <= MAX_DOCX_MEDIA_EXIF_BYTES
            ):
                media_exif_scanned += 1
                try:
                    m_bytes, _, _ = stream_read_zip_member(
                        zf,
                        info,
                        max_entry_bytes=MAX_DOCX_MEDIA_EXIF_BYTES,
                        max_remaining_total_bytes=MAX_DOCX_MEDIA_EXIF_BYTES,
                        max_compression_ratio=max_compression_ratio,
                        retain_bytes=True,
                        raw_archive=raw_archive,
                    )
                    m_summary = inspect_media_part_metadata(norm_path, m_bytes)
                    if m_summary:
                        media_metadata_entries.append((norm_path, m_summary))
                except Exception:
                    pass
        elif low.startswith("customxml/") and not low.endswith(".rels"):
            custom_xml_parts += 1
            category = "custom_xml"
        elif low.startswith("docprops/thumbnail."):
            thumbnail_present = True
            category = "thumbnail"
        elif low.startswith("_xmlsignatures/") and not low.endswith(".rels"):
            signature_parts.append(norm_path)
            category = "signature"
        elif "vbaproject" in low or "vbadata" in low:
            has_macros_or_vba = True
            category = "other"
        elif low.startswith("word/activex/") and not low.endswith(".rels"):
            has_activex = True
            category = "other"

        if category is not None and len(embedded_resources) < MAX_RESOURCES_LISTED:
            embedded_resources.append(
                DocxEmbeddedResourceEntry(
                    part_path=norm_path,
                    category=category,  # type: ignore[arg-type]
                    content_type=ctype,
                    size_bytes=max(0, info.file_size),
                )
            )

    collaboration = DocxCollaborationSummary(
        comment_count=comment_count,
        comment_authors=comment_authors,
        tracked_change_count=tracked_change_count,
        tracked_change_authors=tracked_change_authors,
        rsid_count=len(rsids),
        rsid_root=rsid_root,
        has_people_part=has_people_part,
        doc_var_count=doc_var_count,
    )

    return DocxPackageDetails(
        has_content_types=has_content_types,
        has_root_rels=has_root_rels,
        has_main_document=has_main_document,
        main_part_path=main_part_path,
        main_content_type=main_content_type,
        core_properties=core_props,
        app_properties=app_props,
        custom_properties=custom_props,
        collaboration=collaboration,
        embedded_resources=embedded_resources,
        external_relationships=external_relationships,
        signature_parts=signature_parts,
        custom_xml_parts=custom_xml_parts,
        embedded_object_count=embedded_object_count,
        media_count=media_count,
        thumbnail_present=thumbnail_present,
        has_macros_or_vba=has_macros_or_vba,
        has_activex=has_activex,
        has_remote_template=has_remote_template,
        attached_template=attached_template,
        save_through_xslt=save_through_xslt,
        doc_protection_flags=doc_protection_flags,
        suspicious_field_instructions=suspicious_fields,
        missing_relationship_targets=missing_targets,
        orphan_parts=orphan_parts,
        media_metadata_entries=media_metadata_entries,
        para_id_count=len(para_ids),
        warnings=warnings,
    )


MAX_DOCX_TEXT_XML_DEPTH = 128


class DocxTextDepthExceededError(DocxCommonError):
    """Raised when WordprocessingML XML element nesting exceeds safe traversal depth."""

    def __init__(self, depth: int, max_depth: int) -> None:
        super().__init__(
            f"WordprocessingML XML nesting depth ({depth}) exceeded maximum traversal limit ({max_depth}).",
            code="DOCX_XML_DEPTH_EXCEEDED",
        )


def _extract_element_text_tokens(
    elem: Element,
    tokens: list[str],
    *,
    max_depth: int = MAX_DOCX_TEXT_XML_DEPTH,
) -> None:
    """Walk WordprocessingML XML iteratively collecting visible text and paragraph boundaries."""
    stack: list[tuple[Element, int, bool]] = [(elem, 0, False)]
    while stack:
        node, depth, exiting = stack.pop()
        if depth > max_depth:
            raise DocxTextDepthExceededError(depth, max_depth)

        local = node.tag.rsplit("}", 1)[-1]
        if exiting:
            if local == "p":
                tokens.append("\n")
            continue

        if local in ("t", "delText", "instrText"):
            if local != "instrText" and node.text:
                tokens.append(node.text)
            continue
        if local == "tab":
            tokens.append("\t")
            continue
        if local in ("br", "cr"):
            tokens.append("\n")
            continue

        if local == "p":
            stack.append((node, depth, True))

        children = list(node)
        if children:
            next_depth = depth + 1
            if next_depth > max_depth:
                raise DocxTextDepthExceededError(next_depth, max_depth)
            for child in reversed(children):
                stack.append((child, next_depth, False))


def compute_docx_text_digest(
    data: bytes,
    *,
    max_entries: int,
    max_entry_uncompressed_bytes: int,
    max_total_uncompressed_bytes: int,
    max_compression_ratio: int,
    max_xml_bytes: int,
    main_part_path: str | None = None,
) -> str | None:
    """Compute a deterministic SHA-256 digest over extracted WordprocessingML text runs.

    Covers main document, headers, footers, footnotes, and endnotes in sorted part order.
    Ignores XML formatting attributes (including rsid* and tracked-change author/date metadata)
    so metadata scrubbing leaves extracted visible text digests intact.
    """
    try:
        with zipfile.ZipFile(BytesIO(data), "r") as zf:
            scan = scan_zip_archive_safely(
                zf,
                max_entries=max_entries,
                max_entry_uncompressed_bytes=max_entry_uncompressed_bytes,
                max_total_uncompressed_bytes=max_total_uncompressed_bytes,
                max_compression_ratio=max_compression_ratio,
                raw_archive=data,
            )

            target_parts = [
                norm
                for norm in sorted(scan.members_by_path.keys(), key=str.lower)
                if COLLABORATION_SCAN_PARTS_RE.match(norm.lower())
                or (main_part_path is not None and norm.lower() == main_part_path.lower())
            ]
            if not target_parts:
                return None

            hasher = hashlib.sha256()
            for part in target_parts:
                info = scan.members_by_path[part]
                raw_bytes, _, _ = stream_read_zip_member(
                    zf,
                    info,
                    max_entry_bytes=max_xml_bytes,
                    max_remaining_total_bytes=max_xml_bytes,
                    max_compression_ratio=max_compression_ratio,
                    retain_bytes=True,
                    entry_limit_code="DOCX_XML_TOO_LARGE",
                    raw_archive=data,
                )
                root = parse_xml_bytes_safely(
                    raw_bytes,
                    max_xml_bytes=max_xml_bytes,
                    part_name=part,
                )
                tokens: list[str] = []
                _extract_element_text_tokens(root, tokens)
                hasher.update(f"PART:{part.lower()}\n".encode("utf-8"))
                hasher.update("".join(tokens).encode("utf-8"))
                hasher.update(b"\n")
            return hasher.hexdigest()
    except Exception:
        return None

