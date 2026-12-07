"""Deterministic byte-level container forensics parsers for JPEG, PNG, TIFF, WebP, and HEIC."""

from dataclasses import dataclass, field
import struct
import zlib

from app.schemas.forensics import (
    BoundedContainerSummary,
    ContainerStructureReport,
    ForensicFinding,
    JpegForensicsSummary,
    JpegSegmentRecord,
    PngChunkRecord,
    PngForensicsSummary,
)
from app.schemas.inspect import ImageFormat
from app.services.file_validation import HEIC_BRANDS, PNG_SIGNATURE

MAX_SEGMENTS_OR_CHUNKS_RETURNED = 512
MAX_CONTAINER_ITERATIONS = 4096
MAX_PNG_DECOMPRESSED_BYTES = 1024 * 1024  # 1 MB cap to defeat zlib decompression bombs
MAX_TIFF_IFDS = 32
MAX_RIFF_CHUNKS = 512
MAX_HEIC_BOXES = 512

JPEG_STANDALONE_MARKERS = {0x01, 0xD8, 0xD9} | set(range(0xD0, 0xD8))
JPEG_SOF_MARKERS = {
    0xC0: "SOF0",
    0xC1: "SOF1",
    0xC2: "SOF2",
    0xC3: "SOF3",
    0xC5: "SOF5",
    0xC6: "SOF6",
    0xC7: "SOF7",
    0xC9: "SOF9",
    0xCA: "SOF10",
    0xCB: "SOF11",
    0xCD: "SOF13",
    0xCE: "SOF14",
    0xCF: "SOF15",
}


@dataclass
class ContainerForensicResult:
    """Internal structural analysis bundle returned by container parsers."""

    structure: ContainerStructureReport
    findings: list[ForensicFinding] = field(default_factory=list)
    container_width: int | None = None
    container_height: int | None = None
    complete_container: bool = True
    truncated: bool = False
    has_confirmed_error: bool = False
    has_minor_anomaly: bool = False
    trailing_bytes_count: int = 0


def _classify_jpeg_app_payload(marker_code: int, payload: bytes) -> tuple[str | None, str | None]:
    app_index = marker_code - 0xE0
    if marker_code == 0xE0:
        if payload.startswith(b"JFIF\x00"):
            return "JFIF", "JFIF application header"
        if payload.startswith(b"JFXX\x00"):
            return "JFXX", "JFIF extension header"
    elif marker_code == 0xE1:
        if payload.startswith(b"Exif\x00\x00"):
            return "EXIF", "EXIF TIFF-IFD metadata block (may embed IFD1 thumbnail)"
        if payload.startswith(b"http://ns.adobe.com/xap/1.0/\x00"):
            return "XMP", "Adobe XMP XML packet"
        if payload.startswith(b"http://ns.adobe.com/xmp/extension/\x00"):
            return "Extended XMP", "Adobe Extended XMP chunk"
    elif marker_code == 0xE2:
        if payload.startswith(b"ICC_PROFILE\x00"):
            return "ICC Profile", "ICC color profile segment"
        if payload.startswith(b"FPXR\x00"):
            return "FlashPix", "FlashPix extension segment"
    elif marker_code == 0xEB:
        if payload.startswith(b"JP") or b"jumb" in payload[:32] or b"c2pa" in payload[:64]:
            return "JUMBF / C2PA", "JPEG Universal Metadata Box Format (APP11)"
        return "JPEG XT APP11", "APP11 extension box"
    elif marker_code == 0xED:
        if payload.startswith(b"Photoshop 3.0\x00"):
            return "Photoshop / IPTC", "Adobe Photoshop IRB / IPTC resources"
    elif marker_code == 0xEE:
        if payload.startswith(b"Adobe\x00"):
            return "Adobe", "Adobe APP14 DCT/color transform header"

    return f"APP{app_index}", f"Application segment APP{app_index}"


def _jpeg_marker_name(marker_code: int) -> str:
    if marker_code == 0xD8:
        return "SOI"
    if marker_code == 0xD9:
        return "EOI"
    if marker_code == 0xDA:
        return "SOS"
    if marker_code == 0xDB:
        return "DQT"
    if marker_code == 0xDC:
        return "DNL"
    if marker_code == 0xDD:
        return "DRI"
    if marker_code == 0xC4:
        return "DHT"
    if marker_code == 0xCC:
        return "DAC"
    if marker_code == 0xFE:
        return "COM"
    if 0xE0 <= marker_code <= 0xEF:
        return f"APP{marker_code - 0xE0}"
    if 0xD0 <= marker_code <= 0xD7:
        return f"RST{marker_code - 0xD0}"
    if marker_code in JPEG_SOF_MARKERS:
        return JPEG_SOF_MARKERS[marker_code]
    return f"0xFF{marker_code:02X}"


def analyze_jpeg_container(data: bytes) -> ContainerForensicResult:
    """Walk JPEG markers/segments using segment lengths and SOS entropy scan framing."""
    n = len(data)
    findings: list[ForensicFinding] = []
    segments: list[JpegSegmentRecord] = []
    total_segments = 0
    segments_truncated = False

    has_soi = n >= 2 and data[:2] == b"\xff\xd8"
    has_eoi = False
    eoi_offset: int | None = None
    trailing_bytes = 0
    app_summary: dict[str, int] = {}
    app_classifications: list[str] = []
    com_count = 0
    dqt_count = 0
    dht_count = 0
    dri_count = 0
    sof_markers: list[str] = []
    scan_count = 0
    stuffed_zero_bytes = 0
    restart_marker_count = 0
    seen_counts: dict[str, int] = {}

    width: int | None = None
    height: int | None = None
    has_confirmed_error = False
    has_minor_anomaly = False
    truncated = False

    def _add_segment(
        *,
        marker: str,
        name: str,
        offset: int,
        length: int,
        classification: str | None = None,
        detail: str | None = None,
    ) -> None:
        nonlocal total_segments, segments_truncated
        idx = total_segments
        total_segments += 1
        if len(segments) < MAX_SEGMENTS_OR_CHUNKS_RETURNED:
            segments.append(
                JpegSegmentRecord(
                    index=idx,
                    marker=marker,
                    name=name,
                    offset=offset,
                    length=length,
                    classification=classification,
                    detail=detail,
                )
            )
        else:
            segments_truncated = True

    if not has_soi:
        has_confirmed_error = True
        truncated = True
        findings.append(
            ForensicFinding(
                id="jpeg_missing_soi",
                category="jpeg_segments",
                severity="critical",
                certainty="confirmed_structural_error",
                title="Missing JPEG Start of Image (SOI) marker",
                evidence=f"First bytes are {data[:4].hex(' ') or 'empty'} instead of ff d8.",
                byte_offset=0,
                technical_explanation="Valid JPEG bitstreams must begin with the 2-byte SOI marker (0xFFD8).",
                limitation_note="Header corruption can result from incomplete downloads or container damage.",
            )
        )
        return ContainerForensicResult(
            structure=ContainerStructureReport(
                format="JPEG",
                total_segments_or_chunks=0,
                jpeg=JpegForensicsSummary(has_soi=False, has_eoi=False),
            ),
            findings=findings,
            complete_container=False,
            truncated=True,
            has_confirmed_error=True,
        )

    _add_segment(
        marker="0xFFD8",
        name="SOI",
        offset=0,
        length=2,
        classification="Start of Image",
        detail="JPEG stream start",
    )

    pos = 2
    iterations = 0
    iteration_limit_hit = False

    while pos < n:
        iterations += 1
        if iterations > MAX_CONTAINER_ITERATIONS:
            iteration_limit_hit = True
            has_minor_anomaly = True
            findings.append(
                ForensicFinding(
                    id="jpeg_iteration_limit",
                    category="jpeg_segments",
                    severity="warning",
                    certainty="confirmed_structural_error",
                    title="JPEG segment traversal reached iteration safety limit",
                    evidence=f"Stopped traversal after {MAX_CONTAINER_ITERATIONS} marker steps at offset {pos}.",
                    byte_offset=pos,
                    technical_explanation="Bounded traversal prevents CPU exhaustion on pathological or malformed marker streams.",
                    limitation_note="Bytes beyond the safety limit were not scanned as top-level markers.",
                )
            )
            break

        # ITU-T T.81 allows optional 0xFF padding bytes immediately before a marker
        while pos + 1 < n and data[pos] == 0xFF and data[pos + 1] == 0xFF:
            pos += 1

        if pos >= n:
            break

        if data[pos] != 0xFF:
            has_confirmed_error = True
            findings.append(
                ForensicFinding(
                    id="jpeg_unexpected_byte",
                    category="jpeg_segments",
                    severity="critical",
                    certainty="confirmed_structural_error",
                    title="Unexpected non-marker byte in JPEG segment stream",
                    evidence=f"Expected 0xFF marker prefix at offset {pos}, found 0x{data[pos]:02X}.",
                    byte_offset=pos,
                    technical_explanation="Outside entropy-coded scan segments, JPEG structures consist exclusively of 0xFF-prefixed markers.",
                    limitation_note="This may reflect bitstream corruption or non-standard trailing/embedded padding.",
                )
            )
            break

        if pos + 1 >= n:
            has_confirmed_error = True
            truncated = True
            findings.append(
                ForensicFinding(
                    id="jpeg_truncated_marker",
                    category="jpeg_segments",
                    severity="critical",
                    certainty="confirmed_structural_error",
                    title="JPEG file truncated mid-marker",
                    evidence=f"Trailing 0xFF marker prefix at EOF offset {pos}.",
                    byte_offset=pos,
                    technical_explanation="File ended after a 0xFF marker prefix before the marker identifier byte.",
                    limitation_note="Indicates an incomplete or truncated byte stream.",
                )
            )
            break

        marker_code = data[pos + 1]
        if marker_code == 0x00:
            has_confirmed_error = True
            findings.append(
                ForensicFinding(
                    id="jpeg_stray_stuffed_marker",
                    category="jpeg_segments",
                    severity="critical",
                    certainty="confirmed_structural_error",
                    title="Unexpected 0xFF00 byte sequence outside SOS scan",
                    evidence=f"Found 0xFF00 at offset {pos} outside entropy-coded scan data.",
                    byte_offset=pos,
                    technical_explanation="0xFF00 byte stuffing is only valid within SOS compressed scan payloads.",
                    limitation_note="Likely caused by a damaged segment length or truncated prior segment.",
                )
            )
            break

        marker_hex = f"0xFF{marker_code:02X}"
        marker_name = _jpeg_marker_name(marker_code)

        if marker_code == 0xD9:
            has_eoi = True
            eoi_offset = pos
            _add_segment(
                marker=marker_hex,
                name="EOI",
                offset=pos,
                length=2,
                classification="End of Image",
                detail="Primary JPEG stream terminator",
            )
            trailing_bytes = n - (pos + 2)
            break

        if marker_code in JPEG_STANDALONE_MARKERS:
            _add_segment(
                marker=marker_hex,
                name=marker_name,
                offset=pos,
                length=2,
                detail="Standalone marker",
            )
            if marker_code == 0xD8:
                has_minor_anomaly = True
                findings.append(
                    ForensicFinding(
                        id="jpeg_nested_top_level_soi",
                        category="jpeg_segments",
                        severity="warning",
                        certainty="inconsistency_indicator",
                        title="Additional SOI marker found in top-level JPEG stream",
                        evidence=f"Unexpected 0xFFD8 marker at top-level offset {pos}.",
                        byte_offset=pos,
                        technical_explanation="Embedded EXIF thumbnails contain SOI inside APP1 payload bounds; a top-level SOI after byte 0 is non-standard.",
                        limitation_note="Does not automatically indicate tampering; some multi-picture formats concatenate streams.",
                    )
                )
            pos += 2
            continue

        # Length-prefixed marker
        if pos + 4 > n:
            has_confirmed_error = True
            truncated = True
            findings.append(
                ForensicFinding(
                    id="jpeg_truncated_segment_length",
                    category="jpeg_segments",
                    severity="critical",
                    certainty="confirmed_structural_error",
                    title=f"Truncated {marker_name} segment header",
                    evidence=f"Segment {marker_name} at offset {pos} ended before its 2-byte length field.",
                    byte_offset=pos,
                    technical_explanation="JPEG variable-length markers require a 2-byte big-endian length header.",
                    limitation_note="Indicates file truncation inside container headers.",
                )
            )
            break

        seg_len = struct.unpack(">H", data[pos + 2 : pos + 4])[0]
        if seg_len < 2:
            has_confirmed_error = True
            findings.append(
                ForensicFinding(
                    id="jpeg_invalid_segment_length",
                    category="jpeg_segments",
                    severity="critical",
                    certainty="confirmed_structural_error",
                    title=f"Malformed JPEG {marker_name} segment length ({seg_len})",
                    evidence=f"{marker_name} at offset {pos} declared invalid length {seg_len} (< 2).",
                    byte_offset=pos,
                    technical_explanation="JPEG segment lengths include the 2 length bytes themselves and must be >= 2.",
                    limitation_note="Prevents reliable parsing of subsequent segments.",
                )
            )
            break

        seg_end = pos + 2 + seg_len
        if seg_end > n:
            has_confirmed_error = True
            truncated = True
            findings.append(
                ForensicFinding(
                    id="jpeg_truncated_segment_payload",
                    category="jpeg_segments",
                    severity="critical",
                    certainty="confirmed_structural_error",
                    title=f"Truncated JPEG {marker_name} segment payload",
                    evidence=(
                        f"{marker_name} at offset {pos} declared {seg_len} bytes (ends at {seg_end}), "
                        f"exceeding file size {n}."
                    ),
                    byte_offset=pos,
                    technical_explanation="Declared JPEG marker payload extends past the end of the uploaded file.",
                    limitation_note="Commonly indicates an incomplete upload or cropped file.",
                )
            )
            break

        payload = data[pos + 4 : seg_end]
        classification: str | None = None
        detail: str | None = None

        if 0xE0 <= marker_code <= 0xEF:
            app_name = marker_name
            app_summary[app_name] = app_summary.get(app_name, 0) + 1
            seen_counts[app_name] = seen_counts.get(app_name, 0) + 1
            classification, detail = _classify_jpeg_app_payload(marker_code, payload)
            if classification and classification not in app_classifications:
                app_classifications.append(classification)
        elif marker_code == 0xFE:
            com_count += 1
            seen_counts["COM"] = seen_counts.get("COM", 0) + 1
            classification = "Comment"
            preview = payload[:48].decode("utf-8", errors="replace").strip()
            detail = f"COM comment ({len(payload)} bytes)" + (f": {preview}" if preview else "")
        elif marker_code == 0xDB:
            dqt_count += 1
            seen_counts["DQT"] = seen_counts.get("DQT", 0) + 1
            classification = "Quantization Table"
            detail = f"{len(payload)} bytes DQT data"
        elif marker_code == 0xC4:
            dht_count += 1
            seen_counts["DHT"] = seen_counts.get("DHT", 0) + 1
            classification = "Huffman Table"
            detail = f"{len(payload)} bytes DHT data"
        elif marker_code == 0xDD:
            dri_count += 1
            seen_counts["DRI"] = seen_counts.get("DRI", 0) + 1
            classification = "Restart Interval"
        elif marker_code in JPEG_SOF_MARKERS:
            sof_markers.append(marker_name)
            seen_counts[marker_name] = seen_counts.get(marker_name, 0) + 1
            classification = "Start of Frame"
            if len(payload) >= 5:
                precision, sof_h, sof_w = struct.unpack(">BHH", payload[:5])
                if width is None and height is None and sof_w > 0 and sof_h > 0:
                    width, height = sof_w, sof_h
                detail = f"{sof_w}x{sof_h}, {precision}-bit precision"
        elif marker_code == 0xDA:
            scan_count += 1
            classification = "Start of Scan"
            detail = f"Scan #{scan_count} header ({len(payload)} bytes)"

        _add_segment(
            marker=marker_hex,
            name=marker_name,
            offset=pos,
            length=2 + seg_len,
            classification=classification,
            detail=detail,
        )

        if marker_code == 0xDA:
            # Walk entropy-coded scan payload until next real marker (ignoring FF00 stuffing and RST0-RST7)
            scan_pos = seg_end
            next_marker_pos: int | None = None
            while scan_pos < n:
                ff_idx = data.find(b"\xff", scan_pos)
                if ff_idx == -1:
                    break
                if ff_idx + 1 >= n:
                    has_confirmed_error = True
                    truncated = True
                    findings.append(
                        ForensicFinding(
                            id="jpeg_truncated_in_scan",
                            category="jpeg_segments",
                            severity="critical",
                            certainty="confirmed_structural_error",
                            title="JPEG truncated at 0xFF inside entropy scan",
                            evidence=f"Found trailing 0xFF at offset {ff_idx} before end of stream.",
                            byte_offset=ff_idx,
                            technical_explanation="Scan stream ended abruptly after 0xFF before an EOI or stuffed zero byte.",
                            limitation_note="Indicates a truncated JPEG image.",
                        )
                    )
                    next_marker_pos = n
                    break

                next_byte = data[ff_idx + 1]
                if next_byte == 0x00:
                    stuffed_zero_bytes += 1
                    scan_pos = ff_idx + 2
                    continue
                if 0xD0 <= next_byte <= 0xD7:
                    restart_marker_count += 1
                    scan_pos = ff_idx + 2
                    continue
                if next_byte == 0xFF:
                    scan_pos = ff_idx + 1
                    continue

                next_marker_pos = ff_idx
                break

            if next_marker_pos is None:
                # Reached EOF without finding EOI inside/after SOS scan
                truncated = True
                break
            pos = next_marker_pos
            continue

        pos = seg_end

    if not has_eoi and not has_confirmed_error and not iteration_limit_hit:
        truncated = True
        has_confirmed_error = True
        findings.append(
            ForensicFinding(
                id="jpeg_missing_eoi",
                category="jpeg_segments",
                severity="critical",
                certainty="confirmed_structural_error",
                title="Missing JPEG End of Image (EOI) marker",
                evidence=f"Reached EOF at {n} bytes without encountering 0xFFD9.",
                byte_offset=n,
                technical_explanation="Valid JPEG bitstreams terminate with an EOI (0xFFD9) marker after the final scan.",
                limitation_note="Indicates truncated file data or stripped EOI terminator.",
            )
        )
    elif not has_eoi and not any(f.id == "jpeg_missing_eoi" for f in findings):
        truncated = True
        findings.append(
            ForensicFinding(
                id="jpeg_missing_eoi",
                category="jpeg_segments",
                severity="critical",
                certainty="confirmed_structural_error",
                title="Missing JPEG End of Image (EOI) marker",
                evidence=f"No 0xFFD9 EOI terminator was reached before stream end (file size {n} bytes).",
                byte_offset=eoi_offset,
                technical_explanation="A complete JPEG bitstream terminates with 0xFFD9.",
                limitation_note="May result from incomplete transfer or structural corruption.",
            )
        )

    if trailing_bytes > 0 and eoi_offset is not None:
        trailing_slice = data[eoi_offset + 2 :]
        is_zero_padding = all(b == 0 for b in trailing_slice)
        has_minor_anomaly = True
        findings.append(
            ForensicFinding(
                id="jpeg_trailing_bytes_after_eoi",
                category="jpeg_segments",
                severity="info" if is_zero_padding else "warning",
                certainty=(
                    "informational_observation"
                    if is_zero_padding
                    else "inconsistency_indicator"
                ),
                title="Bytes detected after JPEG EOI marker",
                evidence=(
                    f"{trailing_bytes} trailing bytes present after EOI at offset {eoi_offset + 2}"
                    + (" (all 0x00 padding)." if is_zero_padding else f" (starts with {trailing_slice[:16].hex(' ')}).")
                ),
                byte_offset=eoi_offset + 2,
                technical_explanation="JPEG decoders normally stop at EOI (0xFFD9). Extra bytes after EOI may reflect sector/block padding, camera maker extensions, or appended data.",
                limitation_note="Trailing bytes are reported neutrally and do not automatically indicate malicious steganography or tampering.",
            )
        )

    duplicate_types = sorted(
        seg_type
        for seg_type, count in seen_counts.items()
        if count > 1 and seg_type not in {"DQT", "DHT"}
    )
    if duplicate_types:
        findings.append(
            ForensicFinding(
                id="jpeg_duplicate_segment_types",
                category="jpeg_segments",
                severity="info",
                certainty="informational_observation",
                title="Repeated JPEG segment markers present",
                evidence=f"Markers appearing more than once: {', '.join(f'{k} ({seen_counts[k]}x)' for k in duplicate_types)}.",
                byte_offset=None,
                technical_explanation="Cameras and editors frequently split EXIF, XMP, and multi-chunk ICC profiles across repeated APP1/APP2 segments.",
                limitation_note="Duplicate APP/DQT/DHT markers are common in valid JPEGs and do not indicate manipulation.",
            )
        )

    if com_count > 0:
        findings.append(
            ForensicFinding(
                id="jpeg_com_comments_present",
                category="jpeg_segments",
                severity="info",
                certainty="informational_observation",
                title="JPEG COM comment segment(s) detected",
                evidence=f"Found {com_count} JPEG 0xFFFE comment segment(s).",
                byte_offset=None,
                technical_explanation="COM markers carry free-form encoder or descriptive text strings outside EXIF/XMP.",
                limitation_note="Often inserted by encoders such as libjpeg, Pillow, or ImageMagick.",
            )
        )

    return ContainerForensicResult(
        structure=ContainerStructureReport(
            format="JPEG",
            total_segments_or_chunks=total_segments,
            segments_truncated=segments_truncated,
            jpeg=JpegForensicsSummary(
                has_soi=has_soi,
                has_eoi=has_eoi,
                eoi_offset=eoi_offset,
                trailing_bytes_after_eoi=trailing_bytes,
                app_segments_summary=dict(sorted(app_summary.items())),
                app_classifications=app_classifications,
                com_comment_count=com_count,
                dqt_count=dqt_count,
                dht_count=dht_count,
                dri_count=dri_count,
                sof_markers=sof_markers,
                scan_count=scan_count,
                stuffed_zero_bytes=stuffed_zero_bytes,
                restart_marker_count=restart_marker_count,
                duplicate_segment_types=duplicate_types,
                segments=segments,
            ),
        ),
        findings=findings,
        container_width=width,
        container_height=height,
        complete_container=(has_soi and has_eoi and not truncated and not has_confirmed_error),
        truncated=truncated,
        has_confirmed_error=has_confirmed_error,
        has_minor_anomaly=has_minor_anomaly,
        trailing_bytes_count=trailing_bytes,
    )


def _safe_zlib_validate(compressed: bytes, *, chunk_label: str, offset: int) -> tuple[bool, bool, str | None]:
    """Decompress PNG zlib payload with strict output limit; returns (ok, limit_hit, error_msg)."""
    try:
        decomp = zlib.decompressobj()
        out = decomp.decompress(compressed, MAX_PNG_DECOMPRESSED_BYTES + 1)
        if len(out) > MAX_PNG_DECOMPRESSED_BYTES or decomp.unconsumed_tail:
            return (
                True,
                True,
                f"{chunk_label} at offset {offset} exceeded bounded {MAX_PNG_DECOMPRESSED_BYTES}-byte decompression limit.",
            )
        # Flush trailing zlib stream checksum cleanly
        tail = decomp.flush(MAX_PNG_DECOMPRESSED_BYTES + 1)
        if len(out) + len(tail) > MAX_PNG_DECOMPRESSED_BYTES:
            return (
                True,
                True,
                f"{chunk_label} at offset {offset} exceeded bounded {MAX_PNG_DECOMPRESSED_BYTES}-byte decompression limit.",
            )
        return True, False, None
    except zlib.error as exc:
        return False, False, f"{chunk_label} zlib stream error at offset {offset}: {exc}"


def analyze_png_container(data: bytes) -> ContainerForensicResult:
    """Walk all PNG chunks, validate offsets, ordering, CRC32 checksums, and bounded zlib streams."""
    n = len(data)
    findings: list[ForensicFinding] = []
    chunks: list[PngChunkRecord] = []
    total_chunks = 0
    chunks_truncated = False

    has_ihdr = False
    ihdr_first = False
    has_idat = False
    has_iend = False
    iend_offset: int | None = None
    trailing_bytes = 0
    idat_count = 0
    crc_failure_count = 0
    compressed_checked = 0
    compressed_errors: list[str] = []
    chunk_counts: dict[str, int] = {}

    width: int | None = None
    height: int | None = None
    has_confirmed_error = False
    has_minor_anomaly = False
    truncated = False

    seen_non_idat_after_idat = False
    seen_plte = False

    if n < 8 or data[:8] != PNG_SIGNATURE:
        return ContainerForensicResult(
            structure=ContainerStructureReport(
                format="PNG",
                total_segments_or_chunks=0,
                png=PngForensicsSummary(
                    has_ihdr=False,
                    ihdr_first=False,
                    has_idat=False,
                    has_iend=False,
                ),
            ),
            findings=[
                ForensicFinding(
                    id="png_invalid_signature",
                    category="png_chunks",
                    severity="critical",
                    certainty="confirmed_structural_error",
                    title="Invalid PNG file signature",
                    evidence=f"Opening bytes are {data[:8].hex(' ') or 'empty'}.",
                    byte_offset=0,
                    technical_explanation="Valid PNG files must begin with the 8-byte signature 89 50 4E 47 0D 0A 1A 0A.",
                    limitation_note="Indicates non-PNG content or severe header damage.",
                )
            ],
            complete_container=False,
            truncated=True,
            has_confirmed_error=True,
        )

    pos = 8
    iterations = 0
    while pos < n:
        iterations += 1
        if iterations > MAX_CONTAINER_ITERATIONS:
            chunks_truncated = True
            has_minor_anomaly = True
            findings.append(
                ForensicFinding(
                    id="png_iteration_limit",
                    category="png_chunks",
                    severity="warning",
                    certainty="confirmed_structural_error",
                    title="PNG chunk traversal reached iteration safety limit",
                    evidence=f"Stopped traversal after {MAX_CONTAINER_ITERATIONS} chunks at offset {pos}.",
                    byte_offset=pos,
                    technical_explanation="Bounded traversal prevents excessive processing on malformed files with thousands of chunks.",
                    limitation_note="Chunks beyond the limit were not enumerated.",
                )
            )
            break

        if pos + 8 > n:
            has_confirmed_error = True
            truncated = True
            findings.append(
                ForensicFinding(
                    id="png_truncated_chunk_header",
                    category="png_chunks",
                    severity="critical",
                    certainty="confirmed_structural_error",
                    title="Truncated PNG chunk header",
                    evidence=f"Only {n - pos} bytes remain at offset {pos}; minimum chunk header is 8 bytes.",
                    byte_offset=pos,
                    technical_explanation="Each PNG chunk starts with a 4-byte length and 4-byte chunk type.",
                    limitation_note="Indicates truncated file data.",
                )
            )
            break

        length = struct.unpack(">I", data[pos : pos + 4])[0]
        raw_type = data[pos + 4 : pos + 8]
        chunk_type = raw_type.decode("latin-1")
        is_critical = (raw_type[0] & 0x20) == 0

        data_start = pos + 8
        data_end = data_start + length
        crc_end = data_end + 4

        idx = total_chunks
        total_chunks += 1
        chunk_counts[chunk_type] = chunk_counts.get(chunk_type, 0) + 1

        if crc_end > n:
            has_confirmed_error = True
            truncated = True
            crc_failure_count += 1
            if len(chunks) < MAX_SEGMENTS_OR_CHUNKS_RETURNED:
                chunks.append(
                    PngChunkRecord(
                        index=idx,
                        chunk_type=chunk_type,
                        offset=pos,
                        length=length,
                        critical=is_critical,
                        crc_valid=False,
                        detail=f"Truncated payload (needs {crc_end} bytes, file ends at {n})",
                    )
                )
            else:
                chunks_truncated = True
            findings.append(
                ForensicFinding(
                    id="png_truncated_chunk_payload",
                    category="png_chunks",
                    severity="critical",
                    certainty="confirmed_structural_error",
                    title=f"Truncated PNG {chunk_type} chunk",
                    evidence=f"Chunk '{chunk_type}' at offset {pos} declares {length} bytes (+CRC), exceeding file length {n}.",
                    byte_offset=pos,
                    technical_explanation="Chunk length exceeds available bytes in the uploaded file.",
                    limitation_note="Indicates file truncation or corrupt chunk length.",
                )
            )
            break

        chunk_data = data[data_start:data_end]
        expected_crc = struct.unpack(">I", data[data_end:crc_end])[0]
        actual_crc = zlib.crc32(raw_type + chunk_data) & 0xFFFFFFFF
        crc_valid = expected_crc == actual_crc

        if not crc_valid:
            crc_failure_count += 1
            has_confirmed_error = True
            findings.append(
                ForensicFinding(
                    id=f"png_crc_mismatch_{idx}",
                    category="png_chunks",
                    severity="critical",
                    certainty="confirmed_structural_error",
                    title=f"PNG {chunk_type} chunk CRC32 verification failed",
                    evidence=(
                        f"Chunk '{chunk_type}' at offset {pos}: stored CRC 0x{expected_crc:08X} "
                        f"does not match computed CRC 0x{actual_crc:08X}."
                    ),
                    byte_offset=pos,
                    technical_explanation="PNG stores a 32-bit CRC over the chunk type and chunk data to detect bit-level corruption or un-recomputed edits.",
                    limitation_note="A CRC failure proves byte modification or corruption within the chunk, not intent.",
                )
            )

        detail: str | None = None
        if chunk_type == "IHDR":
            if idx == 0:
                ihdr_first = True
            else:
                has_confirmed_error = True
                findings.append(
                    ForensicFinding(
                        id="png_ihdr_not_first",
                        category="png_chunks",
                        severity="critical",
                        certainty="confirmed_structural_error",
                        title="PNG IHDR chunk is not first",
                        evidence=f"IHDR appeared at chunk index {idx} (offset {pos}).",
                        byte_offset=pos,
                        technical_explanation="The PNG specification requires IHDR to be the very first chunk.",
                        limitation_note="Indicates invalid PNG chunk ordering.",
                    )
                )
            if has_ihdr:
                has_confirmed_error = True
                findings.append(
                    ForensicFinding(
                        id="png_duplicate_ihdr",
                        category="png_chunks",
                        severity="critical",
                        certainty="confirmed_structural_error",
                        title="Duplicate PNG IHDR chunk",
                        evidence=f"Additional IHDR chunk found at offset {pos}.",
                        byte_offset=pos,
                        technical_explanation="Only one IHDR chunk is permitted per PNG datastream.",
                        limitation_note="Violates PNG container specification.",
                    )
                )
            has_ihdr = True
            if length != 13:
                has_confirmed_error = True
                findings.append(
                    ForensicFinding(
                        id="png_invalid_ihdr_length",
                        category="png_chunks",
                        severity="critical",
                        certainty="confirmed_structural_error",
                        title=f"Invalid PNG IHDR length ({length})",
                        evidence=f"IHDR at offset {pos} has length {length}; expected 13.",
                        byte_offset=pos,
                        technical_explanation="IHDR payload is fixed at 13 bytes.",
                        limitation_note="Invalid header structure.",
                    )
                )
            else:
                ihdr_w, ihdr_h, bit_depth, color_type = struct.unpack(">IIBB", chunk_data[:10])
                width, height = ihdr_w, ihdr_h
                detail = f"{ihdr_w}x{ihdr_h}, bit_depth={bit_depth}, color_type={color_type}"
                if ihdr_w == 0 or ihdr_h == 0:
                    has_confirmed_error = True
                    findings.append(
                        ForensicFinding(
                            id="png_zero_dimensions",
                            category="png_chunks",
                            severity="critical",
                            certainty="confirmed_structural_error",
                            title="PNG IHDR declares zero width or height",
                            evidence=f"IHDR dimensions are {ihdr_w}x{ihdr_h}.",
                            byte_offset=pos,
                            technical_explanation="PNG width and height must both be > 0.",
                            limitation_note="Malformed image dimensions.",
                        )
                    )
        elif chunk_type == "PLTE":
            seen_plte = True
            if has_idat:
                has_confirmed_error = True
                findings.append(
                    ForensicFinding(
                        id="png_plte_after_idat",
                        category="png_chunks",
                        severity="critical",
                        certainty="confirmed_structural_error",
                        title="PNG PLTE chunk appears after IDAT",
                        evidence=f"PLTE chunk at offset {pos} appeared after IDAT.",
                        byte_offset=pos,
                        technical_explanation="PNG requires PLTE palette chunks to precede all IDAT image data chunks.",
                        limitation_note="Spec-invalid chunk ordering.",
                    )
                )
            detail = f"{length // 3} palette entries"
        elif chunk_type == "IDAT":
            has_idat = True
            idat_count += 1
            if seen_non_idat_after_idat:
                has_confirmed_error = True
                findings.append(
                    ForensicFinding(
                        id="png_non_consecutive_idat",
                        category="png_chunks",
                        severity="critical",
                        certainty="confirmed_structural_error",
                        title="PNG IDAT chunks are non-consecutive",
                        evidence=f"IDAT chunk at offset {pos} is separated from earlier IDAT chunks by another chunk.",
                        byte_offset=pos,
                        technical_explanation="All IDAT chunks in a PNG stream must appear consecutively.",
                        limitation_note="Indicates non-compliant chunk ordering.",
                    )
                )
            detail = f"Compressed image data (#{idat_count})"
        else:
            if has_idat and chunk_type != "IEND":
                seen_non_idat_after_idat = True

            if chunk_type == "tEXt":
                sep = chunk_data.find(b"\x00")
                kw = chunk_data[:sep].decode("latin-1", errors="replace") if sep != -1 else "?"
                detail = f"Text keyword: {kw}"
            elif chunk_type == "zTXt":
                sep = chunk_data.find(b"\x00")
                if sep == -1 or sep + 2 > len(chunk_data):
                    has_confirmed_error = True
                    msg = f"zTXt chunk at offset {pos} is missing keyword terminator or compression method byte."
                    compressed_errors.append(msg)
                    findings.append(
                        ForensicFinding(
                            id=f"png_malformed_ztxt_{idx}",
                            category="png_chunks",
                            severity="warning",
                            certainty="confirmed_structural_error",
                            title="Malformed PNG zTXt chunk",
                            evidence=msg,
                            byte_offset=pos,
                            technical_explanation="zTXt requires a null-terminated keyword and 1-byte compression method.",
                            limitation_note="Text payload could not be parsed.",
                        )
                    )
                else:
                    kw = chunk_data[:sep].decode("latin-1", errors="replace")
                    comp_method = chunk_data[sep + 1]
                    compressed_checked += 1
                    ok, limit_hit, err = _safe_zlib_validate(
                        chunk_data[sep + 2 :],
                        chunk_label=f"zTXt({kw})",
                        offset=pos,
                    )
                    if not ok and err:
                        has_confirmed_error = True
                        compressed_errors.append(err)
                        findings.append(
                            ForensicFinding(
                                id=f"png_ztxt_zlib_error_{idx}",
                                category="png_chunks",
                                severity="critical",
                                certainty="confirmed_structural_error",
                                title=f"Corrupt zlib stream in PNG zTXt ({kw})",
                                evidence=err,
                                byte_offset=pos,
                                technical_explanation="zTXt compressed text payload failed zlib decompression.",
                                limitation_note="Indicates corrupted or malformed chunk payload.",
                            )
                        )
                    elif limit_hit and err:
                        has_minor_anomaly = True
                        compressed_errors.append(err)
                        findings.append(
                            ForensicFinding(
                                id=f"png_ztxt_size_limit_{idx}",
                                category="png_chunks",
                                severity="warning",
                                certainty="inconsistency_indicator",
                                title=f"PNG zTXt ({kw}) exceeded bounded decompression limit",
                                evidence=err,
                                byte_offset=pos,
                                technical_explanation="Decompression was halted at 1 MB to protect against zlib decompression bombs.",
                                limitation_note="Large benign compressed text chunks over 1 MB are capped for safety.",
                            )
                        )
                    detail = f"Compressed text keyword: {kw} (method {comp_method})"
            elif chunk_type == "iCCP":
                sep = chunk_data.find(b"\x00")
                if sep != -1 and sep + 2 <= len(chunk_data):
                    prof_name = chunk_data[:sep].decode("latin-1", errors="replace")
                    compressed_checked += 1
                    ok, limit_hit, err = _safe_zlib_validate(
                        chunk_data[sep + 2 :],
                        chunk_label=f"iCCP({prof_name})",
                        offset=pos,
                    )
                    if not ok and err:
                        has_confirmed_error = True
                        compressed_errors.append(err)
                        findings.append(
                            ForensicFinding(
                                id=f"png_iccp_zlib_error_{idx}",
                                category="png_chunks",
                                severity="critical",
                                certainty="confirmed_structural_error",
                                title="Corrupt zlib stream in PNG iCCP profile",
                                evidence=err,
                                byte_offset=pos,
                                technical_explanation="iCCP embedded ICC profile failed zlib decompression.",
                                limitation_note="Profile payload is damaged.",
                            )
                        )
                    elif limit_hit and err:
                        has_minor_anomaly = True
                        compressed_errors.append(err)
                        findings.append(
                            ForensicFinding(
                                id=f"png_iccp_size_limit_{idx}",
                                category="png_chunks",
                                severity="warning",
                                certainty="inconsistency_indicator",
                                title="PNG iCCP exceeded bounded decompression limit",
                                evidence=err,
                                byte_offset=pos,
                                technical_explanation="Decompression halted at 1 MB safety cap.",
                                limitation_note="Large ICC profiles over 1 MB are capped.",
                            )
                        )
                    detail = f"ICC profile: {prof_name}"
            elif chunk_type == "iTXt":
                sep1 = chunk_data.find(b"\x00")
                if sep1 != -1 and sep1 + 3 <= len(chunk_data):
                    kw = chunk_data[:sep1].decode("latin-1", errors="replace")
                    comp_flag = chunk_data[sep1 + 1]
                    if comp_flag == 1:
                        sep_lang = chunk_data.find(b"\x00", sep1 + 3)
                        sep_trans = chunk_data.find(b"\x00", sep_lang + 1) if sep_lang != -1 else -1
                        if sep_trans != -1:
                            compressed_checked += 1
                            ok, limit_hit, err = _safe_zlib_validate(
                                chunk_data[sep_trans + 1 :],
                                chunk_label=f"iTXt({kw})",
                                offset=pos,
                            )
                            if not ok and err:
                                has_confirmed_error = True
                                compressed_errors.append(err)
                                findings.append(
                                    ForensicFinding(
                                        id=f"png_itxt_zlib_error_{idx}",
                                        category="png_chunks",
                                        severity="critical",
                                        certainty="confirmed_structural_error",
                                        title=f"Corrupt zlib stream in PNG iTXt ({kw})",
                                        evidence=err,
                                        byte_offset=pos,
                                        technical_explanation="Compressed iTXt payload failed zlib decompression.",
                                        limitation_note="Indicates damaged text chunk.",
                                    )
                                )
                            elif limit_hit and err:
                                has_minor_anomaly = True
                                compressed_errors.append(err)
                                findings.append(
                                    ForensicFinding(
                                        id=f"png_itxt_size_limit_{idx}",
                                        category="png_chunks",
                                        severity="warning",
                                        certainty="inconsistency_indicator",
                                        title=f"PNG iTXt ({kw}) exceeded bounded decompression limit",
                                        evidence=err,
                                        byte_offset=pos,
                                        technical_explanation="Decompression halted at 1 MB safety cap.",
                                        limitation_note="Very large iTXt XML/XMP payloads over 1 MB are capped.",
                                    )
                                )
                    detail = f"International text keyword: {kw}"
            elif chunk_type == "eXIf":
                detail = f"Embedded EXIF block ({length} bytes)"
            elif chunk_type == "caBX":
                detail = f"C2PA / JUMBF container chunk ({length} bytes)"
            elif chunk_type == "IEND":
                has_iend = True
                iend_offset = pos
                if length != 0:
                    has_confirmed_error = True
                    findings.append(
                        ForensicFinding(
                            id="png_nonempty_iend",
                            category="png_chunks",
                            severity="critical",
                            certainty="confirmed_structural_error",
                            title=f"PNG IEND chunk has non-zero length ({length})",
                            evidence=f"IEND at offset {pos} declared {length} bytes; expected 0.",
                            byte_offset=pos,
                            technical_explanation="PNG specification mandates an empty (0-byte) IEND terminator chunk.",
                            limitation_note="Extra bytes inside IEND indicate non-compliant structure.",
                        )
                    )
                detail = "PNG stream terminator"

        if len(chunks) < MAX_SEGMENTS_OR_CHUNKS_RETURNED:
            chunks.append(
                PngChunkRecord(
                    index=idx,
                    chunk_type=chunk_type,
                    offset=pos,
                    length=length,
                    critical=is_critical,
                    expected_crc=f"0x{expected_crc:08X}",
                    actual_crc=f"0x{actual_crc:08X}",
                    crc_valid=crc_valid,
                    detail=detail,
                )
            )
        else:
            chunks_truncated = True

        if chunk_type == "IEND":
            trailing_bytes = n - crc_end
            break

        pos = crc_end

    if not has_ihdr:
        has_confirmed_error = True
        findings.append(
            ForensicFinding(
                id="png_missing_ihdr",
                category="png_chunks",
                severity="critical",
                certainty="confirmed_structural_error",
                title="Missing PNG IHDR chunk",
                evidence="No IHDR chunk found in PNG stream.",
                byte_offset=8,
                technical_explanation="Every PNG image requires an IHDR header chunk.",
                limitation_note="File is structurally incomplete.",
            )
        )

    if not has_idat:
        has_confirmed_error = True
        findings.append(
            ForensicFinding(
                id="png_missing_idat",
                category="png_chunks",
                severity="critical",
                certainty="confirmed_structural_error",
                title="Missing PNG IDAT image data",
                evidence="No IDAT chunk found in PNG stream.",
                byte_offset=None,
                technical_explanation="PNG streams must include at least one IDAT pixel-data chunk.",
                limitation_note="Image cannot represent valid raster pixel data without IDAT.",
            )
        )

    if not has_iend:
        has_confirmed_error = True
        truncated = True
        findings.append(
            ForensicFinding(
                id="png_missing_iend",
                category="png_chunks",
                severity="critical",
                certainty="confirmed_structural_error",
                title="Missing PNG IEND terminator chunk",
                evidence=f"Reached EOF ({n} bytes) without an IEND chunk.",
                byte_offset=n,
                technical_explanation="A valid PNG datastream terminates with a 0-byte IEND chunk.",
                limitation_note="Indicates file truncation or incomplete write.",
            )
        )

    if trailing_bytes > 0 and iend_offset is not None:
        has_minor_anomaly = True
        findings.append(
            ForensicFinding(
                id="png_trailing_bytes_after_iend",
                category="png_chunks",
                severity="warning",
                certainty="inconsistency_indicator",
                title="Trailing bytes detected after PNG IEND chunk",
                evidence=f"{trailing_bytes} bytes appear after IEND terminator (after offset {iend_offset}).",
                byte_offset=iend_offset + 12,
                technical_explanation="Standard PNG decoders stop at IEND. Appended data after IEND is ignored during normal display.",
                limitation_note="Trailing bytes are reported neutrally and do not confirm malicious intent.",
            )
        )

    # Suppress unused variable warning for seen_plte while allowing future checks
    _ = seen_plte

    return ContainerForensicResult(
        structure=ContainerStructureReport(
            format="PNG",
            total_segments_or_chunks=total_chunks,
            segments_truncated=chunks_truncated,
            png=PngForensicsSummary(
                has_ihdr=has_ihdr,
                ihdr_first=ihdr_first,
                has_idat=has_idat,
                has_iend=has_iend,
                iend_offset=iend_offset,
                trailing_bytes_after_iend=trailing_bytes,
                idat_count=idat_count,
                crc_failure_count=crc_failure_count,
                compressed_chunks_checked=compressed_checked,
                compressed_chunk_errors=compressed_errors,
                chunk_type_counts=dict(sorted(chunk_counts.items())),
                chunks=chunks,
            ),
        ),
        findings=findings,
        container_width=width,
        container_height=height,
        complete_container=(has_ihdr and ihdr_first and has_idat and has_iend and not truncated and not has_confirmed_error),
        truncated=truncated,
        has_confirmed_error=has_confirmed_error,
        has_minor_anomaly=has_minor_anomaly,
        trailing_bytes_count=trailing_bytes,
    )


def analyze_tiff_container(data: bytes) -> ContainerForensicResult:
    """Bounded TIFF byte-order, IFD chain traversal, and cyclic pointer check."""
    n = len(data)
    findings: list[ForensicFinding] = []
    if n < 8 or data[:4] not in {b"II*\x00", b"MM\x00*"}:
        return ContainerForensicResult(
            structure=ContainerStructureReport(
                format="TIFF",
                container_summary=BoundedContainerSummary(
                    container_type="TIFF",
                    checks_performed=["TIFF 8-byte header signature"],
                    checks_not_performed=["Full tag value stream and raster strip/tile decoding"],
                ),
            ),
            findings=[
                ForensicFinding(
                    id="tiff_invalid_header",
                    category="container_structure",
                    severity="critical",
                    certainty="confirmed_structural_error",
                    title="Invalid or truncated TIFF header",
                    evidence=f"Header bytes: {data[:8].hex(' ') or 'empty'}.",
                    byte_offset=0,
                    technical_explanation="TIFF requires 'II*\\0' or 'MM\\0*' header followed by a 4-byte IFD0 offset.",
                    limitation_note="Malformed container header.",
                )
            ],
            complete_container=False,
            truncated=True,
            has_confirmed_error=True,
        )

    endian = "<" if data[:2] == b"II" else ">"
    endian_label = "little-endian (Intel)" if endian == "<" else "big-endian (Motorola)"
    ifd_offset = struct.unpack(f"{endian}I", data[4:8])[0]

    visited: set[int] = set()
    ifd_offsets: list[int] = []
    width: int | None = None
    height: int | None = None
    has_confirmed_error = False
    truncated = False

    curr = ifd_offset
    while curr != 0 and len(ifd_offsets) < MAX_TIFF_IFDS:
        if curr in visited:
            has_confirmed_error = True
            findings.append(
                ForensicFinding(
                    id="tiff_cyclic_ifd",
                    category="container_structure",
                    severity="critical",
                    certainty="confirmed_structural_error",
                    title="Cyclic TIFF IFD pointer detected",
                    evidence=f"IFD chain revisited offset {curr}.",
                    byte_offset=curr,
                    technical_explanation="Cyclic IFD chains violate the TIFF structure and can cause infinite loops in naive parsers.",
                    limitation_note="Traversal stopped safely on cycle detection.",
                )
            )
            break

        if curr < 8 or curr + 2 > n:
            has_confirmed_error = True
            truncated = True
            findings.append(
                ForensicFinding(
                    id="tiff_ifd_out_of_bounds",
                    category="container_structure",
                    severity="critical",
                    certainty="confirmed_structural_error",
                    title="TIFF IFD offset points outside file bounds",
                    evidence=f"IFD offset {curr} is outside valid file bounds (8..{n}).",
                    byte_offset=curr if curr < n else None,
                    technical_explanation="Each IFD directory must reside inside file bounds after the 8-byte TIFF header.",
                    limitation_note="Indicates truncated or corrupt TIFF structure.",
                )
            )
            break

        visited.add(curr)
        ifd_offsets.append(curr)
        entry_count = struct.unpack(f"{endian}H", data[curr : curr + 2])[0]
        table_end = curr + 2 + entry_count * 12 + 4
        if entry_count == 0 or table_end > n:
            has_confirmed_error = True
            truncated = True
            findings.append(
                ForensicFinding(
                    id="tiff_truncated_ifd",
                    category="container_structure",
                    severity="critical",
                    certainty="confirmed_structural_error",
                    title="Truncated or empty TIFF IFD table",
                    evidence=f"IFD at offset {curr} declares {entry_count} entries requiring up to byte {table_end} (file size {n}).",
                    byte_offset=curr,
                    technical_explanation="Directory table entries extend past EOF or declare zero entries.",
                    limitation_note="Indicates incomplete or damaged TIFF structure.",
                )
            )
            break

        if len(ifd_offsets) == 1:
            for i in range(entry_count):
                e_off = curr + 2 + i * 12
                tag_id, tag_type, count, val_raw = struct.unpack(
                    f"{endian}HHII", data[e_off : e_off + 12]
                )
                if tag_id in (0x0100, 0x0101) and count == 1 and tag_type in (3, 4):
                    val = (
                        struct.unpack(f"{endian}H", data[e_off + 8 : e_off + 10])[0]
                        if tag_type == 3
                        else val_raw
                    )
                    if tag_id == 0x0100:
                        width = val
                    else:
                        height = val

        next_ifd = struct.unpack(f"{endian}I", data[table_end - 4 : table_end])[0]
        curr = next_ifd

    return ContainerForensicResult(
        structure=ContainerStructureReport(
            format="TIFF",
            total_segments_or_chunks=len(ifd_offsets),
            container_summary=BoundedContainerSummary(
                container_type="TIFF",
                details={
                    "byte_order": endian_label,
                    "ifd_count": len(ifd_offsets),
                    "ifd_offsets": [str(x) for x in ifd_offsets],
                },
                checks_performed=[
                    "Byte-order signature (II/MM)",
                    "IFD directory offset and table boundary checks",
                    "Cyclic IFD pointer loop protection",
                ],
                checks_not_performed=[
                    "Out-of-line TIFF tag value offset decoding",
                    "Strip/tile compressed pixel stream decoding",
                ],
            ),
        ),
        findings=findings,
        container_width=width,
        container_height=height,
        complete_container=(len(ifd_offsets) > 0 and not truncated and not has_confirmed_error),
        truncated=truncated,
        has_confirmed_error=has_confirmed_error,
    )


def analyze_webp_container(data: bytes) -> ContainerForensicResult:
    """Bounded WebP RIFF container size and chunk boundary analysis."""
    n = len(data)
    findings: list[ForensicFinding] = []
    if n < 12 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        return ContainerForensicResult(
            structure=ContainerStructureReport(
                format="WebP",
                container_summary=BoundedContainerSummary(
                    container_type="WebP",
                    checks_performed=["RIFF/WEBP header"],
                    checks_not_performed=["VP8/VP8L bitstream frame decoding"],
                ),
            ),
            findings=[
                ForensicFinding(
                    id="webp_invalid_header",
                    category="container_structure",
                    severity="critical",
                    certainty="confirmed_structural_error",
                    title="Invalid WebP RIFF header",
                    evidence=f"Header bytes: {data[:12].hex(' ') or 'empty'}.",
                    byte_offset=0,
                    technical_explanation="Valid WebP files start with a RIFF container header and 'WEBP' form type.",
                    limitation_note="Malformed container.",
                )
            ],
            complete_container=False,
            truncated=True,
            has_confirmed_error=True,
        )

    riff_size = struct.unpack("<I", data[4:8])[0]
    declared_end = 8 + riff_size
    has_confirmed_error = False
    has_minor_anomaly = False
    truncated = False
    trailing = max(0, n - declared_end)

    if n < declared_end:
        has_confirmed_error = True
        truncated = True
        findings.append(
            ForensicFinding(
                id="webp_riff_truncated",
                category="container_structure",
                severity="critical",
                certainty="confirmed_structural_error",
                title="WebP file shorter than RIFF header declared size",
                evidence=f"RIFF declares total container end at {declared_end} bytes, actual file size is {n} bytes.",
                byte_offset=n,
                technical_explanation="RIFF header specifies container length excluding the 8-byte RIFF preamble.",
                limitation_note="Indicates truncated file upload or damaged header.",
            )
        )
    elif trailing > 0:
        has_minor_anomaly = True
        findings.append(
            ForensicFinding(
                id="webp_trailing_bytes",
                category="container_structure",
                severity="warning",
                certainty="inconsistency_indicator",
                title="Bytes detected beyond RIFF container boundary",
                evidence=f"{trailing} trailing bytes after RIFF declared end at offset {declared_end}.",
                byte_offset=declared_end,
                technical_explanation="RIFF decoders stop at the declared RIFF size boundary.",
                limitation_note="Trailing bytes are reported neutrally without inferring intent.",
            )
        )

    pos = 12
    chunk_names: list[str] = []
    width: int | None = None
    height: int | None = None
    limit_end = min(n, declared_end)

    while pos < limit_end and len(chunk_names) < MAX_RIFF_CHUNKS:
        if pos + 8 > limit_end:
            has_confirmed_error = True
            truncated = True
            findings.append(
                ForensicFinding(
                    id="webp_truncated_chunk",
                    category="container_structure",
                    severity="critical",
                    certainty="confirmed_structural_error",
                    title="Truncated WebP RIFF chunk header",
                    evidence=f"Incomplete chunk header at offset {pos}.",
                    byte_offset=pos,
                    technical_explanation="Every RIFF sub-chunk requires an 8-byte FourCC + size header.",
                    limitation_note="Indicates file truncation.",
                )
            )
            break

        fourcc = data[pos : pos + 4].decode("latin-1", errors="replace")
        c_size = struct.unpack("<I", data[pos + 4 : pos + 8])[0]
        c_end = pos + 8 + c_size
        chunk_names.append(fourcc)

        if c_end > limit_end:
            has_confirmed_error = True
            truncated = True
            findings.append(
                ForensicFinding(
                    id="webp_chunk_overflow",
                    category="container_structure",
                    severity="critical",
                    certainty="confirmed_structural_error",
                    title=f"WebP chunk '{fourcc}' exceeds container bounds",
                    evidence=f"Chunk '{fourcc}' at offset {pos} declares {c_size} bytes (ends at {c_end} > {limit_end}).",
                    byte_offset=pos,
                    technical_explanation="Chunk length exceeds the enclosing RIFF container or file size.",
                    limitation_note="Corrupt or truncated container.",
                )
            )
            break

        if fourcc == "VP8X" and c_size >= 10:
            w_m1 = int.from_bytes(data[pos + 12 : pos + 15], "little")
            h_m1 = int.from_bytes(data[pos + 15 : pos + 18], "little")
            width = w_m1 + 1
            height = h_m1 + 1

        # RIFF chunks are padded to even byte boundaries
        pos = c_end + (c_size % 2)

    return ContainerForensicResult(
        structure=ContainerStructureReport(
            format="WebP",
            total_segments_or_chunks=len(chunk_names),
            container_summary=BoundedContainerSummary(
                container_type="WebP",
                details={
                    "riff_declared_end": declared_end,
                    "chunk_types": chunk_names,
                    "trailing_bytes": trailing,
                },
                checks_performed=[
                    "RIFF/WEBP container size parity check",
                    "Top-level RIFF chunk boundaries and even-byte padding",
                    "Trailing-byte detection beyond RIFF boundary",
                ],
                checks_not_performed=[
                    "VP8/VP8L intra-frame bitstream decoding",
                    "Nested ANMF animation sub-frame bitstreams",
                ],
            ),
        ),
        findings=findings,
        container_width=width,
        container_height=height,
        complete_container=(len(chunk_names) > 0 and not truncated and not has_confirmed_error),
        truncated=truncated,
        has_confirmed_error=has_confirmed_error,
        has_minor_anomaly=has_minor_anomaly,
        trailing_bytes_count=trailing,
    )


def analyze_heic_container(data: bytes) -> ContainerForensicResult:
    """Bounded HEIC/HEIF top-level ISOBMFF box bounds and ftyp brand check."""
    n = len(data)
    findings: list[ForensicFinding] = []
    pos = 0
    boxes: list[str] = []
    major_brand: str | None = None
    has_heic_brand = False
    has_confirmed_error = False
    truncated = False

    while pos < n and len(boxes) < MAX_HEIC_BOXES:
        if pos + 8 > n:
            has_confirmed_error = True
            truncated = True
            findings.append(
                ForensicFinding(
                    id="heic_truncated_box_header",
                    category="container_structure",
                    severity="critical",
                    certainty="confirmed_structural_error",
                    title="Truncated ISOBMFF box header",
                    evidence=f"Incomplete 8-byte box header at offset {pos}.",
                    byte_offset=pos,
                    technical_explanation="ISOBMFF/HEIC containers consist of length-prefixed boxes.",
                    limitation_note="Indicates truncated file.",
                )
            )
            break

        box_size = struct.unpack(">I", data[pos : pos + 4])[0]
        box_type = data[pos + 4 : pos + 8].decode("latin-1", errors="replace")
        header_len = 8

        if box_size == 1:
            if pos + 16 > n:
                has_confirmed_error = True
                truncated = True
                findings.append(
                    ForensicFinding(
                        id="heic_truncated_largesize",
                        category="container_structure",
                        severity="critical",
                        certainty="confirmed_structural_error",
                        title=f"Truncated 64-bit box header for '{box_type}'",
                        evidence=f"Extended box header at offset {pos} truncated before EOF {n}.",
                        byte_offset=pos,
                        technical_explanation="ISOBMFF size==1 uses an 8-byte 64-bit length header.",
                        limitation_note="Incomplete box header.",
                    )
                )
                break
            actual_size = struct.unpack(">Q", data[pos + 8 : pos + 16])[0]
            header_len = 16
        elif box_size == 0:
            actual_size = n - pos
        else:
            actual_size = box_size

        if actual_size < header_len:
            has_confirmed_error = True
            findings.append(
                ForensicFinding(
                    id="heic_invalid_box_size",
                    category="container_structure",
                    severity="critical",
                    certainty="confirmed_structural_error",
                    title=f"Malformed HEIC box size ({actual_size}) for '{box_type}'",
                    evidence=f"Box '{box_type}' at offset {pos} declared size {actual_size} (< {header_len}).",
                    byte_offset=pos,
                    technical_explanation="ISOBMFF box size must be >= its header size.",
                    limitation_note="Prevents further top-level box traversal.",
                )
            )
            break

        if pos + actual_size > n:
            has_confirmed_error = True
            truncated = True
            findings.append(
                ForensicFinding(
                    id="heic_truncated_box_payload",
                    category="container_structure",
                    severity="critical",
                    certainty="confirmed_structural_error",
                    title=f"Truncated HEIC '{box_type}' box",
                    evidence=f"Box '{box_type}' at offset {pos} ends at {pos + actual_size}, exceeding EOF {n}.",
                    byte_offset=pos,
                    technical_explanation="Top-level box length exceeds total file size.",
                    limitation_note="Indicates truncated or incomplete HEIC upload.",
                )
            )
            break

        boxes.append(box_type)
        if box_type == "ftyp" and actual_size >= 16:
            mb = data[pos + 8 : pos + 12]
            major_brand = mb.decode("latin-1", errors="replace")
            if mb in HEIC_BRANDS:
                has_heic_brand = True
            for off in range(pos + 16, min(pos + actual_size, n) - 3, 4):
                if data[off : off + 4] in HEIC_BRANDS:
                    has_heic_brand = True

        pos += actual_size

    return ContainerForensicResult(
        structure=ContainerStructureReport(
            format="HEIC",
            total_segments_or_chunks=len(boxes),
            container_summary=BoundedContainerSummary(
                container_type="HEIC",
                details={
                    "major_brand": major_brand,
                    "has_heic_brand": has_heic_brand,
                    "top_level_boxes": boxes,
                },
                checks_performed=[
                    "Top-level ISOBMFF box boundary checks (including 64-bit largesize)",
                    "ftyp major and compatible HEIC/HEIF brand validation",
                ],
                checks_not_performed=[
                    "Nested meta/iprp/iloc item tree parsing",
                    "HEVC/AV1 bitstream frame decoding",
                ],
            ),
        ),
        findings=findings,
        complete_container=(len(boxes) > 0 and "ftyp" in boxes and not truncated and not has_confirmed_error),
        truncated=truncated,
        has_confirmed_error=has_confirmed_error,
    )


def analyze_container_structure(
    *,
    detected_format: ImageFormat,
    data: bytes,
) -> ContainerForensicResult:
    """Dispatch binary container analysis for the detected image format."""
    if detected_format == "JPEG":
        return analyze_jpeg_container(data)
    if detected_format == "PNG":
        return analyze_png_container(data)
    if detected_format == "TIFF":
        return analyze_tiff_container(data)
    if detected_format == "WebP":
        return analyze_webp_container(data)
    return analyze_heic_container(data)
