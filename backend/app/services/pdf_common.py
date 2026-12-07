"""Shared safe PDF parsing, normalization, XMP, encryption, signature, and attachment helpers."""

from dataclasses import dataclass, field
from io import BytesIO
import re
from typing import Any
from xml.etree.ElementTree import Element
import zlib

from defusedxml import DefusedXmlException
import defusedxml.ElementTree as DefusedET
from PIL import ExifTags, Image
import pikepdf

from app.schemas.pdf_inspect import (
    PdfDocumentInfoSummary,
    PdfEmbeddedFileEntry,
    PdfEmbeddedFilesSummary,
    PdfMetadataStreamRef,
    PdfPermissionsSummary,
    PdfSecuritySummary,
    PdfSignatureCoverageEntry,
    PdfXmpSummary,
)

PDF_DATE_PATTERN = re.compile(
    r"^D:(\d{4})(\d{2})?(\d{2})?(\d{2})?(\d{2})?(\d{2})?([+-Zz])?(?:(\d{2})'?(\d{2})?'?)?$"
)

MAX_STRING_CHARS = 4096
MAX_CUSTOM_DOCINFO_ENTRIES = 100
MAX_ACROFORM_DEPTH = 16


class PdfCommonError(Exception):
    """Base error raised by shared PDF extraction helpers."""


class PdfEncryptionLockedError(PdfCommonError):
    """Raised when a PDF is password-locked and cannot be opened without user credentials."""


class PdfStructuralParseError(PdfCommonError):
    """Raised when pikepdf cannot open or traverse a structurally invalid PDF."""


@dataclass(frozen=True)
class PdfObjectScanResult:
    """Bounded object-graph scan findings across PDF indirect objects."""

    objects_scanned: int = 0
    scan_truncated: bool = False
    metadata_streams: list[PdfMetadataStreamRef] = field(default_factory=list)
    non_catalog_metadata_streams: int = 0
    piece_info_count: int = 0
    has_javascript_keys: bool = False
    has_open_action: bool = False
    has_additional_actions: bool = False
    has_launch_action: bool = False
    has_uri_action: bool = False
    uri_target_count: int = 0


def open_pdf_bytes(data: bytes) -> pikepdf.Pdf:
    """Open raw PDF bytes in memory via pikepdf without network/JS execution."""
    try:
        return pikepdf.open(BytesIO(data))
    except pikepdf.PasswordError as exc:
        raise PdfEncryptionLockedError(
            "PDF is password-protected and cannot be opened without credentials."
        ) from exc
    except pikepdf.PdfError as exc:
        raise PdfStructuralParseError(str(exc)) from exc


def decode_pdf_scalar(value: Any, *, max_chars: int = MAX_STRING_CHARS) -> str | None:
    """Safely convert a pikepdf scalar/Name/String/bytes into a printable UTF-8 string."""
    if value is None:
        return None

    try:
        if isinstance(value, pikepdf.Name):
            text = str(value)
        elif isinstance(value, pikepdf.String):
            text = str(value)
        elif isinstance(value, (bytes, bytearray)):
            raw = bytes(value)
            if raw.startswith(b"\xfe\xff"):
                text = raw[2:].decode("utf-16-be", errors="replace")
            elif raw.startswith(b"\xff\xfe"):
                text = raw[2:].decode("utf-16-le", errors="replace")
            else:
                text = raw.decode("utf-8", errors="replace")
        elif isinstance(value, bool):
            text = "True" if value else "False"
        else:
            text = str(value)
    except Exception:
        return None

    cleaned = "".join(ch for ch in text if ord(ch) >= 32 or ch in ("\n", "\t")).strip()
    if not cleaned:
        return None
    if len(cleaned) > max_chars:
        return f"{cleaned[:max_chars]}... [truncated]"
    return cleaned


def normalize_pdf_date(raw_value: Any) -> str | None:
    """Normalize standard PDF date strings (D:YYYYMMDDHHmmSS...) to ISO-like form when valid."""
    text = decode_pdf_scalar(raw_value, max_chars=128)
    if not text:
        return None

    match = PDF_DATE_PATTERN.match(text)
    if not match:
        return text

    year = match.group(1)
    month = match.group(2) or "01"
    day = match.group(3) or "01"
    hour = match.group(4) or "00"
    minute = match.group(5) or "00"
    second = match.group(6) or "00"
    tz_sign = match.group(7)
    tz_h = match.group(8)
    tz_m = match.group(9) or "00"

    base = f"{year}-{month}-{day}T{hour}:{minute}:{second}"
    if tz_sign and tz_sign.upper() == "Z":
        return f"{base}Z"
    if tz_sign in {"+", "-"} and tz_h:
        return f"{base}{tz_sign}{tz_h}:{tz_m}"
    return base


def _split_keywords(raw_keywords: str | None) -> list[str]:
    if not raw_keywords:
        return []
    parts = re.split(r"[;,]+", raw_keywords)
    return [part.strip() for part in parts if part.strip()]


def extract_doc_info(pdf: pikepdf.Pdf) -> PdfDocumentInfoSummary:
    """Normalize PDF Document Information (/Info) dictionary entries."""
    try:
        docinfo = pdf.docinfo
    except Exception:
        return PdfDocumentInfoSummary(status="parse_error")

    if not docinfo or not isinstance(docinfo, pikepdf.Dictionary):
        return PdfDocumentInfoSummary(status="not_present")

    standard_keys = {
        "/Title",
        "/Author",
        "/Subject",
        "/Keywords",
        "/Creator",
        "/Producer",
        "/CreationDate",
        "/ModDate",
        "/Trapped",
    }

    title = decode_pdf_scalar(docinfo.get("/Title"))
    author = decode_pdf_scalar(docinfo.get("/Author"))
    subject = decode_pdf_scalar(docinfo.get("/Subject"))
    keywords = _split_keywords(decode_pdf_scalar(docinfo.get("/Keywords")))
    creator = decode_pdf_scalar(docinfo.get("/Creator"))
    producer = decode_pdf_scalar(docinfo.get("/Producer"))
    creation_date = normalize_pdf_date(docinfo.get("/CreationDate"))
    modification_date = normalize_pdf_date(docinfo.get("/ModDate"))
    trapped = decode_pdf_scalar(docinfo.get("/Trapped"))
    if trapped and trapped.startswith("/"):
        trapped = trapped[1:]

    custom_props: dict[str, str] = {}
    for key, val in docinfo.items():
        key_str = str(key)
        if key_str in standard_keys:
            continue
        if len(custom_props) >= MAX_CUSTOM_DOCINFO_ENTRIES:
            break
        cleaned_key = key_str.lstrip("/")
        cleaned_val = decode_pdf_scalar(val)
        if cleaned_key and cleaned_val is not None:
            custom_props[cleaned_key] = cleaned_val

    has_any = any(
        [
            title,
            author,
            subject,
            keywords,
            creator,
            producer,
            creation_date,
            modification_date,
            trapped,
            custom_props,
        ]
    )

    return PdfDocumentInfoSummary(
        status="found" if has_any else "not_present",
        title=title,
        author=author,
        subject=subject,
        keywords=keywords,
        creator=creator,
        producer=producer,
        creation_date=creation_date,
        modification_date=modification_date,
        trapped=trapped,
        custom_properties=custom_props,
    )


def _strip_xml_namespace(tag: str) -> tuple[str | None, str]:
    if tag.startswith("{") and "}" in tag:
        uri, local = tag[1:].split("}", 1)
        return uri, local
    return None, tag


def _format_rdf_resource(item: Element) -> str | None:
    """Format an RDF resource/structure item (attributes and child properties) deterministically."""
    text = (item.text or "").strip()
    parts: list[str] = []
    for attr_k, attr_v in item.attrib.items():
        attr_ns, attr_local = _strip_xml_namespace(attr_k)
        if attr_local == "parseType":
            continue
        if attr_ns == XML_NS and attr_local == "lang":
            continue
        val = (attr_v or "").strip()
        if val:
            parts.append(f"{attr_local}={val}")
    for sub in item:
        _, sub_local = _strip_xml_namespace(sub.tag)
        sub_val = (sub.text or "").strip()
        if sub_val:
            parts.append(f"{sub_local}={sub_val}")
    if parts:
        if text:
            parts.insert(0, text)
        return "; ".join(parts)
    return text or None


def _collect_rdf_element_value(elem: Element) -> Any:
    """Extract clean scalar, list, or structured resource values from an XMP RDF property element."""
    children = list(elem)
    if children:
        # Handle rdf:Bag / rdf:Seq / rdf:Alt containers
        if len(children) == 1 and _strip_xml_namespace(children[0].tag)[1] in {
            "Bag",
            "Seq",
            "Alt",
        }:
            items = [
                formatted
                for child in children[0]
                if (formatted := _format_rdf_resource(child)) is not None
            ]
            if len(items) == 1:
                return items[0]
            return items or None
        nested_items = [
            formatted
            for child in children
            if (formatted := _format_rdf_resource(child)) is not None
        ]
        return nested_items or None

    formatted_self = _format_rdf_resource(elem)
    return formatted_self


XMP_NAMESPACE_PREFIXES = {
    "http://purl.org/dc/elements/1.1/": "dc",
    "http://ns.adobe.com/xap/1.0/": "xmp",
    "http://ns.adobe.com/pdf/1.3/": "pdf",
    "http://ns.adobe.com/pdfx/1.3/": "pdfx",
    "http://www.aiim.org/pdfa/ns/id/": "pdfaid",
    "http://www.aiim.org/pdfa/ns/extension/": "pdfaExtension",
    "http://ns.adobe.com/xap/1.0/mm/": "xmpMM",
    "http://ns.adobe.com/xap/1.0/t/pg/": "xmpTPg",
    "http://ns.adobe.com/xap/1.0/bj/": "xmpBJ",
    "http://ns.adobe.com/xap/1.0/sType/ResourceEvent#": "stEvt",
    "http://ns.adobe.com/xap/1.0/sType/ResourceRef#": "stRef",
    "http://ns.adobe.com/photoshop/1.0/": "photoshop",
    "http://ns.adobe.com/xap/1.0/rights/": "xmpRights",
    "http://ns.adobe.com/exif/1.0/": "exif",
    "http://ns.adobe.com/tiff/1.0/": "tiff",
    "http://iptc.org/std/Iptc4xmpCore/1.0/xmlns/": "Iptc4xmpCore",
}

RDF_NS = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
XML_NS = "http://www.w3.org/XML/1998/namespace"


def _resolve_xmp_prefix(ns_uri: str | None) -> str:
    if not ns_uri:
        return "xmp"
    if ns_uri in XMP_NAMESPACE_PREFIXES:
        return XMP_NAMESPACE_PREFIXES[ns_uri]
    tail = ns_uri.rstrip("/#").rsplit("/", 1)[-1].rsplit("#", 1)[-1]
    cleaned = re.sub(r"[^A-Za-z0-9_-]", "", tail)[:24]
    return cleaned or "xmp"


def parse_xmp_xml_bytes(
    raw_xmp: bytes,
    *,
    max_xmp_bytes: int = 512 * 1024,
) -> PdfXmpSummary:
    """Safely parse raw XMP XML packet bytes via defusedxml without external resolution."""
    packet_bytes = len(raw_xmp)
    if packet_bytes == 0:
        return PdfXmpSummary(status="not_present", present=False, packet_bytes=0)

    if packet_bytes > max_xmp_bytes:
        return PdfXmpSummary(
            status="truncated",
            present=True,
            packet_bytes=packet_bytes,
            truncated=True,
            parse_warnings=[
                f"XMP packet size ({packet_bytes} bytes) exceeds maximum parse cap ({max_xmp_bytes} bytes) and was skipped."
            ],
        )

    # Strip NUL padding commonly trailing inside XMP packets before XML parsing.
    trimmed = raw_xmp.replace(b"\x00", b"").strip()
    if not trimmed:
        return PdfXmpSummary(status="not_present", present=False, packet_bytes=packet_bytes)

    try:
        root = DefusedET.fromstring(
            trimmed,
            forbid_dtd=True,
            forbid_entities=True,
            forbid_external=True,
        )
    except DefusedXmlException as exc:
        return PdfXmpSummary(
            status="parse_error",
            present=True,
            packet_bytes=packet_bytes,
            parse_warnings=[f"Blocked unsafe XMP XML construct: {type(exc).__name__}"],
        )
    except Exception as exc:
        return PdfXmpSummary(
            status="parse_error",
            present=True,
            packet_bytes=packet_bytes,
            parse_warnings=[f"Malformed XMP XML packet: {type(exc).__name__}"],
        )

    namespaces: set[str] = set()
    parsed_fields: dict[str, Any] = {}

    for elem in root.iter():
        ns_uri, local_name = _strip_xml_namespace(elem.tag)
        if ns_uri:
            namespaces.add(ns_uri)

        # Extract rdf:Description attributes and simple or structured RDF child properties.
        if local_name == "Description":
            for attr_key, attr_val in elem.attrib.items():
                attr_ns, attr_local = _strip_xml_namespace(attr_key)
                if attr_ns:
                    namespaces.add(attr_ns)
                if attr_ns in (RDF_NS, XML_NS):
                    continue
                if attr_ns is not None and attr_val.strip():
                    prefix = _resolve_xmp_prefix(attr_ns)
                    parsed_fields[f"{prefix}:{attr_local}"] = attr_val.strip()

            for child in elem:
                child_ns, child_local = _strip_xml_namespace(child.tag)
                if child_ns:
                    namespaces.add(child_ns)
                if child_ns == RDF_NS:
                    continue
                prefix = _resolve_xmp_prefix(child_ns)
                val = _collect_rdf_element_value(child)
                if val is not None:
                    parsed_fields[f"{prefix}:{child_local}"] = val

    return PdfXmpSummary(
        status="found" if parsed_fields or namespaces else "not_present",
        present=True,
        packet_bytes=packet_bytes,
        truncated=False,
        namespaces=sorted(namespaces),
        parsed_fields=parsed_fields,
    )


def _is_empty_decode_parms(decode_parms: Any) -> bool:
    if decode_parms is None:
        return True
    if isinstance(decode_parms, pikepdf.Dictionary):
        return len(decode_parms) == 0
    if isinstance(decode_parms, pikepdf.Array):
        return all(_is_empty_decode_parms(item) for item in decode_parms)
    return False


def _read_xmp_stream_bounded(
    meta_obj: pikepdf.Stream,
    *,
    max_xmp_bytes: int,
) -> tuple[bytes | None, PdfXmpSummary | None]:
    """Read and boundedly decompress a PDF /Metadata stream without unbounded memory growth."""
    filters_obj = meta_obj.get("/Filter")
    if filters_obj is None:
        filter_names: list[str] | None = []
    elif isinstance(filters_obj, pikepdf.Name):
        filter_names = [str(filters_obj)]
    elif isinstance(filters_obj, pikepdf.Array):
        filter_names = [str(item) for item in filters_obj]
    else:
        filter_names = None

    if filter_names is None:
        return None, PdfXmpSummary(
            status="parse_error",
            present=True,
            parse_warnings=["Catalog /Metadata uses an unsupported /Filter definition."],
        )

    declared_length = int(meta_obj.get("/Length", 0) or 0)
    if not filter_names:
        if declared_length > max_xmp_bytes:
            return None, PdfXmpSummary(
                status="truncated",
                present=True,
                packet_bytes=declared_length,
                truncated=True,
                parse_warnings=[
                    f"Catalog /Metadata stream length ({declared_length} bytes) exceeds maximum parse cap ({max_xmp_bytes} bytes)."
                ],
            )
        raw_bytes = bytes(meta_obj.read_raw_bytes())
        if len(raw_bytes) > max_xmp_bytes:
            return None, PdfXmpSummary(
                status="truncated",
                present=True,
                packet_bytes=len(raw_bytes),
                truncated=True,
                parse_warnings=[
                    f"XMP packet size ({len(raw_bytes)} bytes) exceeds maximum parse cap ({max_xmp_bytes} bytes) and was skipped."
                ],
            )
        return raw_bytes, None

    decode_parms = meta_obj.get("/DecodeParms")
    if filter_names != ["/FlateDecode"] or not _is_empty_decode_parms(decode_parms):
        return None, PdfXmpSummary(
            status="parse_error",
            present=True,
            parse_warnings=[
                "Catalog /Metadata uses unsupported or parameterized stream filters and was skipped for bounded safety."
            ],
        )

    encoded = bytes(meta_obj.read_raw_bytes())
    if len(encoded) > max_xmp_bytes * 2:
        return None, PdfXmpSummary(
            status="truncated",
            present=True,
            packet_bytes=len(encoded),
            truncated=True,
            parse_warnings=[
                f"Compressed XMP stream ({len(encoded)} bytes) exceeds bounded inspection size limit."
            ],
        )

    decomp = zlib.decompressobj()
    out_chunks: list[bytes] = []
    total_out = 0
    limit = max_xmp_bytes + 1
    chunk_size = 16384

    for offset in range(0, len(encoded), chunk_size):
        piece = encoded[offset : offset + chunk_size]
        while piece:
            remaining = limit - total_out
            if remaining <= 0:
                return None, PdfXmpSummary(
                    status="truncated",
                    present=True,
                    packet_bytes=total_out,
                    truncated=True,
                    parse_warnings=[
                        f"Decompressed XMP stream exceeded maximum parse cap ({max_xmp_bytes} bytes) and was aborted."
                    ],
                )
            decompressed = decomp.decompress(piece, max_length=remaining)
            total_out += len(decompressed)
            if total_out > max_xmp_bytes:
                return None, PdfXmpSummary(
                    status="truncated",
                    present=True,
                    packet_bytes=total_out,
                    truncated=True,
                    parse_warnings=[
                        f"Decompressed XMP stream exceeded maximum parse cap ({max_xmp_bytes} bytes) and was aborted."
                    ],
                )
            if decompressed:
                out_chunks.append(decompressed)
            piece = decomp.unconsumed_tail

    remaining = limit - total_out
    tail = decomp.flush(remaining) if remaining > 0 else b""
    total_out += len(tail)
    if total_out > max_xmp_bytes:
        return None, PdfXmpSummary(
            status="truncated",
            present=True,
            packet_bytes=total_out,
            truncated=True,
            parse_warnings=[
                f"Decompressed XMP stream exceeded maximum parse cap ({max_xmp_bytes} bytes) and was aborted."
            ],
        )
    if tail:
        out_chunks.append(tail)

    return b"".join(out_chunks), None


def extract_catalog_xmp(
    pdf: pikepdf.Pdf,
    *,
    max_xmp_bytes: int = 512 * 1024,
) -> PdfXmpSummary:
    """Extract and parse Catalog /Metadata XMP XML stream safely."""
    try:
        meta_obj = pdf.Root.get("/Metadata")
    except Exception:
        return PdfXmpSummary(
            status="parse_error",
            present=False,
            parse_warnings=["Unable to inspect Catalog /Metadata entry."],
        )

    if meta_obj is None:
        return PdfXmpSummary(status="not_present", present=False, packet_bytes=0)

    if not isinstance(meta_obj, pikepdf.Stream):
        return PdfXmpSummary(
            status="parse_error",
            present=True,
            parse_warnings=["Catalog /Metadata entry is not a valid PDF stream."],
        )

    try:
        raw_bytes, early_summary = _read_xmp_stream_bounded(
            meta_obj,
            max_xmp_bytes=max_xmp_bytes,
        )
        if early_summary is not None:
            return early_summary
        assert raw_bytes is not None
    except Exception as exc:
        return PdfXmpSummary(
            status="parse_error",
            present=True,
            parse_warnings=[f"Failed to read XMP metadata stream ({type(exc).__name__})."],
        )

    return parse_xmp_xml_bytes(raw_bytes, max_xmp_bytes=max_xmp_bytes)


def detect_pdf_signatures(
    pdf: pikepdf.Pdf,
    *,
    total_file_bytes: int | None = None,
) -> list[PdfSignatureCoverageEntry]:
    """Inspect AcroForm /Sig fields and /ByteRange coverage statically without trusting or executing."""
    try:
        acroform = pdf.Root.get("/AcroForm")
        if not isinstance(acroform, pikepdf.Dictionary):
            return []
        fields = acroform.get("/Fields")
        if not isinstance(fields, pikepdf.Array):
            return []
    except Exception:
        return []

    results: list[PdfSignatureCoverageEntry] = []
    visited: set[tuple[int, int]] = set()
    stack: list[tuple[Any, int]] = [(item, 0) for item in reversed(fields)]

    while stack and len(results) < 100:
        node, depth = stack.pop()
        if depth > MAX_ACROFORM_DEPTH:
            continue
        if isinstance(node, pikepdf.Object):
            objgen = node.objgen
            if objgen != (0, 0):
                if objgen in visited:
                    continue
                visited.add(objgen)

        if not isinstance(node, pikepdf.Dictionary):
            continue

        kids = node.get("/Kids")
        if isinstance(kids, pikepdf.Array):
            for child in reversed(kids):
                stack.append((child, depth + 1))

        ft = decode_pdf_scalar(node.get("/FT"))
        sig_val = node.get("/V")
        is_sig_dict = ft == "/Sig" or (
            isinstance(sig_val, pikepdf.Dictionary) and sig_val.get("/ByteRange") is not None
        )
        if not is_sig_dict:
            continue

        field_name = decode_pdf_scalar(node.get("/T")) or f"signature_{len(results) + 1}"
        filter_name = None
        sub_filter = None
        signer_name = None
        reason = None
        location = None
        contact_info = None
        signed_at = None
        byte_range: list[int] = []
        covers_entire_file: bool | None = None
        trailing_outside: int | None = None

        if isinstance(sig_val, pikepdf.Dictionary):
            filter_name = decode_pdf_scalar(sig_val.get("/Filter"))
            sub_filter = decode_pdf_scalar(sig_val.get("/SubFilter"))
            signer_name = decode_pdf_scalar(sig_val.get("/Name"))
            reason = decode_pdf_scalar(sig_val.get("/Reason"))
            location = decode_pdf_scalar(sig_val.get("/Location"))
            contact_info = decode_pdf_scalar(sig_val.get("/ContactInfo"))
            signed_at = normalize_pdf_date(sig_val.get("/M"))
            raw_br = sig_val.get("/ByteRange")
            if isinstance(raw_br, pikepdf.Array):
                try:
                    byte_range = [int(x) for x in raw_br]
                except Exception:
                    byte_range = []

            if total_file_bytes is not None and len(byte_range) >= 4:
                signed_end = byte_range[2] + byte_range[3]
                if signed_end <= total_file_bytes:
                    trailing_outside = max(0, total_file_bytes - signed_end)
                    covers_entire_file = trailing_outside == 0
                else:
                    covers_entire_file = False
                    trailing_outside = 0

        results.append(
            PdfSignatureCoverageEntry(
                field_name=field_name,
                filter_name=filter_name.lstrip("/") if filter_name else None,
                sub_filter=sub_filter.lstrip("/") if sub_filter else None,
                signer_name=signer_name,
                reason=reason,
                location=location,
                contact_info=contact_info,
                signed_at=signed_at,
                byte_range=byte_range,
                covers_entire_file=covers_entire_file,
                trailing_bytes_outside_byterange=trailing_outside,
            )
        )

    return results


def extract_security_summary(
    pdf: pikepdf.Pdf | None,
    *,
    is_encrypted: bool,
    password_required_to_open: bool,
    signatures: list[PdfSignatureCoverageEntry] | None = None,
) -> PdfSecuritySummary:
    """Extract PDF encryption parameters, permissions, and signature field summary."""
    sigs = signatures or []
    if pdf is None or password_required_to_open:
        return PdfSecuritySummary(
            is_encrypted=is_encrypted,
            password_required_to_open=password_required_to_open,
            has_digital_signatures=len(sigs) > 0,
            signature_count=len(sigs),
            signature_fields=[s.field_name for s in sigs],
            signatures=sigs,
        )

    enc_filter: str | None = None
    enc_v: int | None = None
    enc_r: int | None = None
    enc_length: int | None = None
    perms = PdfPermissionsSummary()

    if pdf.is_encrypted:
        enc_dict = pdf.trailer.get("/Encrypt")
        if isinstance(enc_dict, pikepdf.Dictionary):
            raw_filter = decode_pdf_scalar(enc_dict.get("/Filter"))
            enc_filter = raw_filter.lstrip("/") if raw_filter else None
            for key, attr in (("/V", "v"), ("/R", "r"), ("/Length", "l")):
                raw_num = enc_dict.get(key)
                if raw_num is not None:
                    try:
                        parsed = int(raw_num)
                        if attr == "v":
                            enc_v = parsed
                        elif attr == "r":
                            enc_r = parsed
                        else:
                            enc_length = parsed
                    except Exception:
                        pass
        try:
            allow = pdf.allow
            perms = PdfPermissionsSummary(
                accessibility=bool(allow.accessibility),
                extract=bool(allow.extract),
                modify_annotation=bool(allow.modify_annotation),
                modify_assembly=bool(allow.modify_assembly),
                modify_form=bool(allow.modify_form),
                modify_other=bool(allow.modify_other),
                print_lowres=bool(allow.print_lowres),
                print_highres=bool(allow.print_highres),
            )
        except Exception:
            pass

    return PdfSecuritySummary(
        is_encrypted=bool(pdf.is_encrypted),
        encryption_filter=enc_filter,
        encryption_version=enc_v,
        encryption_revision=enc_r,
        key_length_bits=enc_length,
        password_required_to_open=False,
        permissions=perms,
        has_digital_signatures=len(sigs) > 0,
        signature_count=len(sigs),
        signature_fields=[s.field_name for s in sigs],
        signatures=sigs,
    )


def _filespec_to_entry(
    spec: pikepdf.Dictionary,
    *,
    fallback_name: str,
    source: str,
) -> PdfEmbeddedFileEntry | None:
    """Extract embedded file metadata headers without inflating payload bytes."""
    filename = (
        decode_pdf_scalar(spec.get("/UF"))
        or decode_pdf_scalar(spec.get("/F"))
        or fallback_name
    )
    description = decode_pdf_scalar(spec.get("/Desc"))
    size_bytes: int | None = None
    mime_type: str | None = None
    creation_date: str | None = None
    modification_date: str | None = None

    ef = spec.get("/EF")
    if isinstance(ef, pikepdf.Dictionary):
        stream_obj = ef.get("/UF") or ef.get("/F")
        if isinstance(stream_obj, pikepdf.Stream):
            raw_subtype = decode_pdf_scalar(stream_obj.get("/Subtype"))
            if raw_subtype:
                mime_type = raw_subtype.lstrip("/").replace("#2F", "/")
            params = stream_obj.get("/Params")
            if isinstance(params, pikepdf.Dictionary):
                raw_size = params.get("/Size")
                if raw_size is not None:
                    try:
                        size_bytes = max(0, int(raw_size))
                    except Exception:
                        size_bytes = None
                creation_date = normalize_pdf_date(params.get("/CreationDate"))
                modification_date = normalize_pdf_date(params.get("/ModDate"))
            if size_bytes is None and stream_obj.get("/DL") is not None:
                try:
                    size_bytes = max(0, int(stream_obj.get("/DL")))
                except Exception:
                    size_bytes = None

    return PdfEmbeddedFileEntry(
        filename=filename,
        description=description,
        size_bytes=size_bytes,
        mime_type=mime_type,
        creation_date=creation_date,
        modification_date=modification_date,
        source=source,  # type: ignore[arg-type]
    )


def detect_embedded_files(
    pdf: pikepdf.Pdf,
    *,
    max_attachments_listed: int = 100,
    max_pages_checked: int = 500,
) -> PdfEmbeddedFilesSummary:
    """Detect embedded files in /Names/EmbeddedFiles, /AF, and page annotations without extracting payloads."""
    entries: list[PdfEmbeddedFileEntry] = []
    truncated = False
    visited_trees: set[tuple[int, int]] = set()
    seen_specs: set[tuple[int, int]] = set()

    def _add_spec(spec: Any, fallback_name: str, source: str) -> None:
        nonlocal truncated
        if not isinstance(spec, pikepdf.Dictionary):
            return
        objgen = spec.objgen
        if objgen != (0, 0):
            if objgen in seen_specs:
                return
            seen_specs.add(objgen)
        if len(entries) >= max_attachments_listed:
            truncated = True
            return
        entry = _filespec_to_entry(spec, fallback_name=fallback_name, source=source)
        if entry is not None:
            entries.append(entry)

    # 1. /Root/Names/EmbeddedFiles name tree (iterative traversal)
    try:
        names = pdf.Root.get("/Names")
        if isinstance(names, pikepdf.Dictionary):
            ef_tree = names.get("/EmbeddedFiles")
            stack = [ef_tree] if isinstance(ef_tree, pikepdf.Dictionary) else []
            while stack:
                node = stack.pop()
                if not isinstance(node, pikepdf.Dictionary):
                    continue
                objgen = node.objgen
                if objgen != (0, 0):
                    if objgen in visited_trees:
                        continue
                    visited_trees.add(objgen)

                names_arr = node.get("/Names")
                if isinstance(names_arr, pikepdf.Array):
                    for idx in range(0, len(names_arr) - 1, 2):
                        key_name = decode_pdf_scalar(names_arr[idx]) or f"attachment_{len(entries) + 1}"
                        _add_spec(names_arr[idx + 1], key_name, "embedded_files_tree")

                kids = node.get("/Kids")
                if isinstance(kids, pikepdf.Array):
                    for kid in reversed(kids):
                        if isinstance(kid, pikepdf.Dictionary):
                            stack.append(kid)
    except Exception:
        pass

    # 2. /Root/AF associated files
    try:
        af = pdf.Root.get("/AF")
        if isinstance(af, pikepdf.Array):
            for idx, item in enumerate(af):
                _add_spec(item, f"associated_file_{idx + 1}", "associated_file")
    except Exception:
        pass

    # 3. Page /FileAttachment annotations (bounded by max_pages_checked)
    try:
        for page_idx, page in enumerate(pdf.pages):
            if page_idx >= max_pages_checked:
                break
            annots = page.get("/Annots")
            if not isinstance(annots, pikepdf.Array):
                continue
            for annot in annots:
                if not isinstance(annot, pikepdf.Dictionary):
                    continue
                if decode_pdf_scalar(annot.get("/Subtype")) == "/FileAttachment":
                    _add_spec(
                        annot.get("/FS"),
                        f"page_{page_idx + 1}_attachment",
                        "page_annotation",
                    )
    except Exception:
        pass

    return PdfEmbeddedFilesSummary(
        status="found" if entries else "not_present",
        count=len(entries),
        truncated=truncated,
        files=entries,
    )


MAX_PDF_INLINE_SCAN_DEPTH = 32


def scan_pdf_objects(
    pdf: pikepdf.Pdf,
    *,
    max_objects_scanned: int = 5000,
) -> PdfObjectScanResult:
    """Walk PDF objects within a strict ceiling to find metadata streams, PieceInfo, and active keys."""
    objects_scanned = 0
    scan_truncated = False
    metadata_refs_by_objgen: dict[tuple[int, int], PdfMetadataStreamRef] = {}
    non_catalog_objgens: set[tuple[int, int]] = set()
    visited_objgens: set[tuple[int, int]] = set()
    piece_info_count = 0
    has_javascript_keys = False
    has_open_action = False
    has_additional_actions = False
    has_launch_action = False
    has_uri_action = False
    uri_target_count = 0

    try:
        catalog_meta_objgen = (
            pdf.Root.get("/Metadata").objgen
            if isinstance(pdf.Root.get("/Metadata"), pikepdf.Object)
            else None
        )
        if pdf.Root.get("/OpenAction") is not None:
            has_open_action = True
        if pdf.Root.get("/AA") is not None:
            has_additional_actions = True
        names = pdf.Root.get("/Names")
        if isinstance(names, pikepdf.Dictionary) and names.get("/JavaScript") is not None:
            has_javascript_keys = True
    except Exception:
        catalog_meta_objgen = None

    def _classify_owner_location(
        owner_obj: pikepdf.Dictionary | pikepdf.Stream,
    ) -> tuple[str | None, str]:
        owner_type = decode_pdf_scalar(owner_obj.get("/Type"))
        subtype = decode_pdf_scalar(owner_obj.get("/Subtype"))
        clean_type = owner_type.lstrip("/") if owner_type else None
        clean_subtype = subtype.lstrip("/") if subtype else None
        if clean_type == "Catalog":
            return clean_type, "catalog"
        if clean_type == "Page":
            return clean_type, "page"
        if clean_type == "XObject" or clean_subtype in {"Image", "Form", "PS"}:
            return clean_type or clean_subtype, "xobject"
        if clean_type == "Font":
            return clean_type, "font"
        return clean_type, "other"

    def _record_metadata_stream(
        meta_stream: pikepdf.Stream,
        *,
        owner_type: str | None,
        location: str,
    ) -> None:
        meta_objgen = meta_stream.objgen
        is_cat = (
            location == "catalog"
            or (catalog_meta_objgen is not None and meta_objgen == catalog_meta_objgen)
        )
        resolved_location = "catalog" if is_cat else location
        resolved_owner = "Catalog" if is_cat and owner_type is None else owner_type

        if is_cat:
            non_catalog_objgens.discard(meta_objgen)
        else:
            non_catalog_objgens.add(meta_objgen)

        sub = decode_pdf_scalar(meta_stream.get("/Subtype"))
        existing = metadata_refs_by_objgen.get(meta_objgen)
        if existing is not None:
            # Upgrade generic prior classification when an owning Page/XObject/Catalog is seen later.
            should_upgrade = (
                (existing.location == "other" and resolved_location != "other")
                or (existing.owner_type is None and resolved_owner is not None)
            )
            if not should_upgrade:
                return
        metadata_refs_by_objgen[meta_objgen] = PdfMetadataStreamRef(
            object_ref=f"{meta_objgen[0]} {meta_objgen[1]} R",
            owner_type=resolved_owner,
            subtype=sub.lstrip("/") if sub else None,
            byte_length=int(meta_stream.get("/Length", 0) or 0),
            location=resolved_location,  # type: ignore[arg-type]
        )

    def _scan_object_containers(root_obj: pikepdf.Dictionary | pikepdf.Stream) -> None:
        nonlocal has_javascript_keys, has_open_action, has_additional_actions
        nonlocal has_launch_action, has_uri_action, uri_target_count
        nonlocal piece_info_count

        root_owner_type, root_location = _classify_owner_location(root_obj)
        stack: list[tuple[Any, int]] = [(root_obj, 0)]
        while stack:
            target, depth = stack.pop()
            if depth > MAX_PDF_INLINE_SCAN_DEPTH:
                continue

            if isinstance(target, (pikepdf.Dictionary, pikepdf.Stream)):
                if target.get("/PieceInfo") is not None:
                    piece_info_count += 1
                if target.get("/OpenAction") is not None:
                    has_open_action = True
                if target.get("/JS") is not None or target.get("/JavaScript") is not None:
                    has_javascript_keys = True
                if target.get("/AA") is not None:
                    has_additional_actions = True
                action_s = decode_pdf_scalar(target.get("/S"))
                if action_s == "/JavaScript":
                    has_javascript_keys = True
                elif action_s == "/Launch":
                    has_launch_action = True
                elif action_s == "/URI" or target.get("/URI") is not None:
                    has_uri_action = True
                    uri_target_count += 1

                meta_ref = target.get("/Metadata")
                if isinstance(meta_ref, pikepdf.Stream):
                    owner_type, location = _classify_owner_location(target)
                    if depth > 0 and location == "other" and root_location != "other":
                        owner_type, location = root_owner_type, root_location
                    _record_metadata_stream(
                        meta_ref,
                        owner_type=owner_type,
                        location=location,
                    )

                if depth >= MAX_PDF_INLINE_SCAN_DEPTH:
                    continue

                for key in list(target.keys()):
                    if key in ("/Parent", "/Prev", "/PieceInfo", "/Metadata"):
                        continue
                    val = target.get(key)
                    if isinstance(val, pikepdf.Object) and val.objgen != (0, 0):
                        continue
                    if isinstance(val, (pikepdf.Dictionary, pikepdf.Array)):
                        stack.append((val, depth + 1))
            elif isinstance(target, pikepdf.Array):
                if depth >= MAX_PDF_INLINE_SCAN_DEPTH:
                    continue
                for item in target:
                    if isinstance(item, pikepdf.Object) and item.objgen != (0, 0):
                        continue
                    if isinstance(item, (pikepdf.Dictionary, pikepdf.Array)):
                        stack.append((item, depth + 1))

    for obj in pdf.objects:
        if objects_scanned >= max_objects_scanned:
            scan_truncated = True
            break
        objects_scanned += 1

        if not isinstance(obj, (pikepdf.Dictionary, pikepdf.Stream)):
            continue

        objgen = obj.objgen
        if objgen != (0, 0):
            if objgen in visited_objgens:
                continue
            visited_objgens.add(objgen)

        if isinstance(obj, pikepdf.Stream):
            stream_type = decode_pdf_scalar(obj.get("/Type"))
            if stream_type in {"/XRef", "/ObjStm"}:
                continue
            stream_subtype = decode_pdf_scalar(obj.get("/Subtype"))
            if stream_type == "/Metadata" or stream_subtype == "/XML":
                is_cat = catalog_meta_objgen is not None and objgen == catalog_meta_objgen
                _record_metadata_stream(
                    obj,
                    owner_type="Catalog" if is_cat else None,
                    location="catalog" if is_cat else "other",
                )

        _scan_object_containers(obj)

    metadata_streams = list(metadata_refs_by_objgen.values())[:100]
    return PdfObjectScanResult(
        objects_scanned=objects_scanned,
        scan_truncated=scan_truncated,
        metadata_streams=metadata_streams,
        non_catalog_metadata_streams=len(non_catalog_objgens),
        piece_info_count=piece_info_count,
        has_javascript_keys=has_javascript_keys,
        has_open_action=has_open_action,
        has_additional_actions=has_additional_actions,
        has_launch_action=has_launch_action,
        has_uri_action=has_uri_action,
        uri_target_count=uri_target_count,
    )


MAX_EXTENDED_ANNOTS = 200
MAX_EXTENDED_OUTLINES = 200
MAX_EXTENDED_FORM_FIELDS = 200
MAX_EXTENDED_FONTS = 100
MAX_JPEG_XOBJECTS_INSPECTED = 10
MAX_JPEG_XOBJECT_BYTES = 4 * 1024 * 1024

_JPEG_EXIF_TARGET_TAGS = {
    0x010F: "Make",
    0x0110: "Model",
    0x0112: "Orientation",
    0x0131: "Software",
    0x0132: "DateTime",
    0x013B: "Artist",
    0x8298: "Copyright",
}


@dataclass(frozen=True)
class PdfExtendedMetadataSummary:
    """Bounded extraction of annotation, outline, form, font, and embedded JPEG XObject EXIF metadata."""

    annotation_count: int = 0
    annotation_authors: list[str] = field(default_factory=list)
    annotation_subjects: list[str] = field(default_factory=list)
    annotation_mod_dates: list[str] = field(default_factory=list)
    outline_count: int = 0
    outline_titles: list[str] = field(default_factory=list)
    form_field_count: int = 0
    form_field_names: list[str] = field(default_factory=list)
    has_xfa_forms: bool = False
    font_names: list[str] = field(default_factory=list)
    jpeg_xobjects_with_metadata: int = 0
    jpeg_xobject_exif_entries: list[tuple[str, str]] = field(default_factory=list)
    truncated_notes: list[str] = field(default_factory=list)


def _extract_jpeg_stream_exif(stream: pikepdf.Stream, obj_label: str) -> list[tuple[str, str]]:
    """Inspect a DCTDecode JPEG XObject stream for embedded EXIF/GPS/XMP without disk I/O."""
    declared_len = int(stream.get("/Length", 0) or 0)
    if declared_len > MAX_JPEG_XOBJECT_BYTES:
        return []
    raw_bytes = bytes(stream.read_raw_bytes())
    if len(raw_bytes) > MAX_JPEG_XOBJECT_BYTES or not raw_bytes.startswith(b"\xff\xd8"):
        return []

    findings: list[tuple[str, str]] = []
    if b"http://ns.adobe.com/xap/1.0/\x00" in raw_bytes[:65536]:
        findings.append((f"{obj_label}_XMP", "Embedded XMP packet inside JPEG XObject stream"))

    try:
        with Image.open(BytesIO(raw_bytes)) as img:
            exif = img.getexif()
            if exif:
                for tag_id, label in _JPEG_EXIF_TARGET_TAGS.items():
                    val = exif.get(tag_id)
                    if val is not None and str(val).strip():
                        findings.append((f"{obj_label}_{label}", str(val).strip()[:256]))
                try:
                    gps_ifd = exif.get_ifd(0x8825)
                    if gps_ifd:
                        gps_names = [
                            str(ExifTags.GPSTAGS.get(k, k))
                            for k in list(gps_ifd.keys())[:10]
                        ]
                        findings.append(
                            (
                                f"{obj_label}_GPS",
                                f"GPS IFD tags present ({', '.join(gps_names)})",
                            )
                        )
                except Exception:
                    pass
                try:
                    exif_ifd = exif.get_ifd(0x8769)
                    if exif_ifd and 0x9003 in exif_ifd:
                        findings.append(
                            (f"{obj_label}_DateTimeOriginal", str(exif_ifd[0x9003]).strip()[:128])
                        )
                except Exception:
                    pass
    except Exception:
        return findings

    return findings


def extract_extended_pdf_metadata(
    pdf: pikepdf.Pdf,
    *,
    max_pages_checked: int = 500,
    max_objects_scanned: int = 5000,
) -> PdfExtendedMetadataSummary:
    """Safely extract bounded annotation, outline, form, font, and JPEG XObject EXIF metadata."""
    annot_count = 0
    annot_authors: list[str] = []
    annot_subjects: list[str] = []
    annot_dates: list[str] = []
    outline_count = 0
    outline_titles: list[str] = []
    form_field_count = 0
    form_field_names: list[str] = []
    has_xfa_forms = False
    font_names: list[str] = []
    jpeg_xobjects_inspected = 0
    jpeg_xobjects_with_meta = 0
    jpeg_exif_entries: list[tuple[str, str]] = []
    truncated_notes: list[str] = []

    # 1. Bounded page annotations scan
    annots_capped = False
    for page_idx, page in enumerate(pdf.pages):
        if page_idx >= max_pages_checked or annots_capped:
            break
        raw_annots = page.get("/Annots")
        if not isinstance(raw_annots, pikepdf.Array):
            continue
        for annot in raw_annots:
            if annot_count >= MAX_EXTENDED_ANNOTS:
                annots_capped = True
                break
            if not isinstance(annot, pikepdf.Dictionary):
                continue
            annot_count += 1
            author = decode_pdf_scalar(annot.get("/T"), max_chars=256)
            if author and author not in annot_authors and len(annot_authors) < 50:
                annot_authors.append(author)
            subj = decode_pdf_scalar(annot.get("/Subj"), max_chars=256)
            if subj and subj not in annot_subjects and len(annot_subjects) < 50:
                annot_subjects.append(subj)
            mod_dt = normalize_pdf_date(annot.get("/M"))
            if mod_dt and mod_dt not in annot_dates and len(annot_dates) < 50:
                annot_dates.append(mod_dt)
    if annots_capped:
        truncated_notes.append(f"Annotation enumeration capped at {MAX_EXTENDED_ANNOTS} items.")

    # 2. Bounded Outlines / Bookmarks scan
    try:
        outlines_root = pdf.Root.get("/Outlines")
        if isinstance(outlines_root, pikepdf.Dictionary):
            visited_outlines: set[tuple[int, int]] = set()
            first_child = outlines_root.get("/First")
            stack: list[Any] = [first_child] if isinstance(first_child, pikepdf.Dictionary) else []
            outlines_capped = False
            while stack:
                node = stack.pop()
                if not isinstance(node, pikepdf.Dictionary):
                    continue
                objgen = node.objgen
                if objgen != (0, 0):
                    if objgen in visited_outlines:
                        continue
                    visited_outlines.add(objgen)
                if outline_count >= MAX_EXTENDED_OUTLINES:
                    outlines_capped = True
                    break
                outline_count += 1
                title = decode_pdf_scalar(node.get("/Title"), max_chars=256)
                if title and len(outline_titles) < 50:
                    outline_titles.append(title)
                nxt = node.get("/Next")
                if isinstance(nxt, pikepdf.Dictionary):
                    stack.append(nxt)
                child = node.get("/First")
                if isinstance(child, pikepdf.Dictionary):
                    stack.append(child)
            if outlines_capped:
                truncated_notes.append(f"Outline/bookmark scan capped at {MAX_EXTENDED_OUTLINES} items.")
    except Exception:
        pass

    # 3. Bounded AcroForm non-signature fields and XFA check
    try:
        acroform = pdf.Root.get("/AcroForm")
        if isinstance(acroform, pikepdf.Dictionary):
            has_xfa_forms = acroform.get("/XFA") is not None
            fields = acroform.get("/Fields")
            if isinstance(fields, pikepdf.Array):
                visited_form: set[tuple[int, int]] = set()
                f_stack: list[tuple[Any, int]] = [(item, 0) for item in reversed(fields)]
                forms_capped = False
                while f_stack:
                    node, depth = f_stack.pop()
                    if depth > MAX_ACROFORM_DEPTH or not isinstance(node, pikepdf.Dictionary):
                        continue
                    objgen = node.objgen
                    if objgen != (0, 0):
                        if objgen in visited_form:
                            continue
                        visited_form.add(objgen)
                    kids = node.get("/Kids")
                    if isinstance(kids, pikepdf.Array):
                        for ch in reversed(kids):
                            f_stack.append((ch, depth + 1))
                    ft = decode_pdf_scalar(node.get("/FT"))
                    if ft == "/Sig":
                        continue
                    if form_field_count >= MAX_EXTENDED_FORM_FIELDS:
                        forms_capped = True
                        break
                    form_field_count += 1
                    fname = decode_pdf_scalar(node.get("/T"), max_chars=128)
                    if fname and fname not in form_field_names and len(form_field_names) < 50:
                        form_field_names.append(fname)
                if forms_capped:
                    truncated_notes.append(f"AcroForm field scan capped at {MAX_EXTENDED_FORM_FIELDS} fields.")
    except Exception:
        pass

    # 4. Bounded Font names + embedded JPEG XObject EXIF scan
    visited_objs: set[tuple[int, int]] = set()
    jpeg_capped = False
    for idx, obj in enumerate(pdf.objects):
        if idx >= max_objects_scanned:
            break
        if not isinstance(obj, (pikepdf.Dictionary, pikepdf.Stream)):
            continue
        objgen = obj.objgen
        if objgen != (0, 0):
            if objgen in visited_objs:
                continue
            visited_objs.add(objgen)

        obj_type = decode_pdf_scalar(obj.get("/Type"))
        if obj_type == "/Font":
            base_font = decode_pdf_scalar(obj.get("/BaseFont"), max_chars=128)
            if base_font:
                clean_font = base_font.lstrip("/")
                if clean_font not in font_names and len(font_names) < MAX_EXTENDED_FONTS:
                    font_names.append(clean_font)
            continue

        if isinstance(obj, pikepdf.Stream) and decode_pdf_scalar(obj.get("/Subtype")) == "/Image":
            filt = obj.get("/Filter")
            is_jpeg = False
            if isinstance(filt, pikepdf.Name) and str(filt) == "/DCTDecode":
                is_jpeg = True
            elif isinstance(filt, pikepdf.Array) and any(str(f) == "/DCTDecode" for f in filt):
                is_jpeg = True
            if is_jpeg:
                if jpeg_xobjects_inspected >= MAX_JPEG_XOBJECTS_INSPECTED:
                    jpeg_capped = True
                    continue
                jpeg_xobjects_inspected += 1
                obj_label = f"Obj_{objgen[0]}_{objgen[1]}" if objgen != (0, 0) else f"Idx_{jpeg_xobjects_inspected}"
                entries = _extract_jpeg_stream_exif(obj, obj_label)
                if entries:
                    jpeg_xobjects_with_meta += 1
                    for k, v in entries:
                        if len(jpeg_exif_entries) < 50:
                            jpeg_exif_entries.append((k, v))

    if jpeg_capped:
        truncated_notes.append(
            f"Embedded JPEG XObject EXIF scan capped at {MAX_JPEG_XOBJECTS_INSPECTED} image streams."
        )

    return PdfExtendedMetadataSummary(
        annotation_count=annot_count,
        annotation_authors=annot_authors,
        annotation_subjects=annot_subjects,
        annotation_mod_dates=annot_dates,
        outline_count=outline_count,
        outline_titles=outline_titles,
        form_field_count=form_field_count,
        form_field_names=form_field_names,
        has_xfa_forms=has_xfa_forms,
        font_names=font_names,
        jpeg_xobjects_with_metadata=jpeg_xobjects_with_meta,
        jpeg_xobject_exif_entries=jpeg_exif_entries,
        truncated_notes=truncated_notes,
    )
