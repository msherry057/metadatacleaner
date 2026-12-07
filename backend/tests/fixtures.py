"""Deterministic binary test image generators for automated inspection tests."""

import struct
import zlib


def _png_chunk(chunk_type: bytes, payload: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + payload) & 0xFFFFFFFF
    return struct.pack(">I", len(payload)) + chunk_type + payload + struct.pack(">I", crc)


def build_minimal_png(width: int = 2, height: int = 2) -> bytes:
    """Create a valid 8-bit RGB PNG with zero embedded metadata chunks."""
    signature = b"\x89PNG\r\n\x1a\n"
    ihdr_payload = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw_scanlines = b"".join(b"\x00" + (b"\x00\x00\x00" * width) for _ in range(height))
    idat_payload = zlib.compress(raw_scanlines)
    return (
        signature
        + _png_chunk(b"IHDR", ihdr_payload)
        + _png_chunk(b"IDAT", idat_payload)
        + _png_chunk(b"IEND", b"")
    )


def _rational_bytes(num: int, den: int) -> bytes:
    return struct.pack("<II", num, den)


def _build_tiff_exif_payload(
    *,
    make: str = "Canon",
    model: str = "EOS R5",
    iso: int = 400,
    include_gps: bool = False,
) -> bytes:
    """Build a valid little-endian TIFF structure with IFD0, ExifIFD, and optional GPS IFD."""
    # Little-endian TIFF header: 'II', 42, offset to IFD0 = 8
    header = bytearray(b"II*\x00" + struct.pack("<I", 8))

    make_bytes = make.encode("ascii") + b"\x00"
    model_bytes = model.encode("ascii") + b"\x00"

    # IFD0 has 4 entries (or 5 with GPSInfoIFDPointer):
    # 0x010F Make (ASCII)
    # 0x0110 Model (ASCII)
    # 0x0112 Orientation (SHORT = 1)
    # 0x8769 ExifIFDPointer (LONG)
    # 0x8825 GPSInfoIFDPointer (LONG, optional)
    ifd0_count = 5 if include_gps else 4
    ifd0_start = 8
    ifd0_size = 2 + ifd0_count * 12 + 4
    data_cursor = ifd0_start + ifd0_size

    make_offset = data_cursor
    data_cursor += len(make_bytes)
    model_offset = data_cursor
    data_cursor += len(model_bytes)

    # Place ExifIFD after IFD0 string data
    exif_ifd_offset = data_cursor
    # ExifIFD has 2 entries: 0x8827 ISOSpeedRatings (SHORT), 0x920A FocalLength (RATIONAL)
    exif_ifd_count = 2
    exif_ifd_size = 2 + exif_ifd_count * 12 + 4
    focal_offset = exif_ifd_offset + exif_ifd_size
    data_cursor = focal_offset + 8

    gps_ifd_offset = 0
    gps_ifd_bytes = b""
    gps_extra_bytes = bytearray()

    if include_gps:
        gps_ifd_offset = data_cursor
        # GPS IFD entries (sorted by tag ID):
        # 0x0001 GPSLatitudeRef (ASCII "N\0")
        # 0x0002 GPSLatitude (3 RATIONALs = 24 bytes)
        # 0x0003 GPSLongitudeRef (ASCII "W\0")
        # 0x0004 GPSLongitude (3 RATIONALs = 24 bytes)
        # 0x0006 GPSAltitude (1 RATIONAL = 8 bytes)
        gps_count = 5
        gps_ifd_size = 2 + gps_count * 12 + 4
        gps_data_start = gps_ifd_offset + gps_ifd_size

        lat_val_offset = gps_data_start
        # 37 deg 46' 29.64" N -> 37.774900
        gps_extra_bytes.extend(_rational_bytes(37, 1) + _rational_bytes(46, 1) + _rational_bytes(2964, 100))

        lon_val_offset = gps_data_start + len(gps_extra_bytes)
        # 122 deg 25' 9.84" W -> -122.419400
        gps_extra_bytes.extend(_rational_bytes(122, 1) + _rational_bytes(25, 1) + _rational_bytes(984, 100))

        alt_val_offset = gps_data_start + len(gps_extra_bytes)
        gps_extra_bytes.extend(_rational_bytes(155, 10))

        gps_entries = [
            struct.pack("<HHII", 0x0001, 2, 2, int.from_bytes(b"N\x00\x00\x00", "little")),
            struct.pack("<HHII", 0x0002, 5, 3, lat_val_offset),
            struct.pack("<HHII", 0x0003, 2, 2, int.from_bytes(b"W\x00\x00\x00", "little")),
            struct.pack("<HHII", 0x0004, 5, 3, lon_val_offset),
            struct.pack("<HHII", 0x0006, 5, 1, alt_val_offset),
        ]
        gps_ifd_bytes = (
            struct.pack("<H", gps_count)
            + b"".join(gps_entries)
            + struct.pack("<I", 0)
        )

    ifd0_entries = [
        struct.pack("<HHII", 0x010F, 2, len(make_bytes), make_offset),
        struct.pack("<HHII", 0x0110, 2, len(model_bytes), model_offset),
        struct.pack("<HHII", 0x0112, 3, 1, 1),
        struct.pack("<HHII", 0x8769, 4, 1, exif_ifd_offset),
    ]
    if include_gps:
        ifd0_entries.append(struct.pack("<HHII", 0x8825, 4, 1, gps_ifd_offset))

    ifd0_bytes = (
        struct.pack("<H", ifd0_count)
        + b"".join(ifd0_entries)
        + struct.pack("<I", 0)
    )

    exif_entries = [
        struct.pack("<HHII", 0x8827, 3, 1, iso),
        struct.pack("<HHII", 0x920A, 5, 1, focal_offset),
    ]
    exif_bytes = (
        struct.pack("<H", exif_ifd_count)
        + b"".join(exif_entries)
        + struct.pack("<I", 0)
        + _rational_bytes(50, 1)
    )

    return (
        bytes(header)
        + ifd0_bytes
        + make_bytes
        + model_bytes
        + exif_bytes
        + gps_ifd_bytes
        + bytes(gps_extra_bytes)
    )


def build_jpeg_with_exif(
    *,
    make: str = "Canon",
    model: str = "EOS R5",
    iso: int = 400,
    include_gps: bool = False,
) -> bytes:
    """Create a minimal valid JPEG containing a real APP1 EXIF (and optional GPS) segment."""
    exif_payload = b"Exif\x00\x00" + _build_tiff_exif_payload(
        make=make,
        model=model,
        iso=iso,
        include_gps=include_gps,
    )
    app1_segment = b"\xff\xe1" + struct.pack(">H", len(exif_payload) + 2) + exif_payload

    # Minimal 1x1 baseline SOF0 + DQT + EOI structure sufficient for header & ExifTool parsing
    dqt_table = bytes([0] + [16] * 64)
    dqt_segment = b"\xff\xdb" + struct.pack(">H", len(dqt_table) + 2) + dqt_table

    sof0_payload = struct.pack(">BHHB", 8, 1, 1, 1) + b"\x01\x11\x00"
    sof0_segment = b"\xff\xc0" + struct.pack(">H", len(sof0_payload) + 2) + sof0_payload

    return b"\xff\xd8" + app1_segment + dqt_segment + sof0_segment + b"\xff\xd9"


def build_jpeg_with_jfif(
    *,
    x_res: int = 72,
    y_res: int = 72,
    unit: int = 0,
) -> bytes:
    """Create a minimal valid JPEG containing an APP0 JFIF segment."""
    jfif_payload = b"JFIF\x00" + struct.pack(">BBBHHBB", 1, 1, unit, x_res, y_res, 0, 0)
    app0_segment = b"\xff\xe0" + struct.pack(">H", len(jfif_payload) + 2) + jfif_payload
    dqt_table = bytes([0] + [16] * 64)
    dqt_segment = b"\xff\xdb" + struct.pack(">H", len(dqt_table) + 2) + dqt_table
    sof0_payload = struct.pack(">BHHB", 8, 1, 1, 1) + b"\x01\x11\x00"
    sof0_segment = b"\xff\xc0" + struct.pack(">H", len(sof0_payload) + 2) + sof0_payload
    return b"\xff\xd8" + app0_segment + dqt_segment + sof0_segment + b"\xff\xd9"


def build_minimal_tiff() -> bytes:
    """Create a valid minimal little-endian TIFF file."""
    return _build_tiff_exif_payload(make="TestMake", model="TestModel", iso=100)


def build_minimal_webp() -> bytes:
    """Create a minimal RIFF/WEBP container header with a VP8X canvas chunk."""
    vp8x_payload = struct.pack("<I", 0) + (2).to_bytes(3, "little") + (2).to_bytes(3, "little")
    vp8x_chunk = b"VP8X" + struct.pack("<I", len(vp8x_payload)) + vp8x_payload
    riff_size = 4 + len(vp8x_chunk)
    return b"RIFF" + struct.pack("<I", riff_size) + b"WEBP" + vp8x_chunk


def build_valid_icc_profile(description: str = "sRGB Test Profile") -> bytes:
    """Build a minimal spec-compliant ICC v2 profile with a 'desc' tag readable by ExifTool."""
    desc_ascii = description.encode("ascii") + b"\x00"
    # 'desc' tag type: signature 'desc' + 4 reserved + 4-byte ASCII count + ASCII bytes
    # plus 7 bytes trailing zero padding for scriptcode/mac fields, padded to 4-byte boundary.
    tag_payload = bytearray(b"desc\x00\x00\x00\x00" + struct.pack(">I", len(desc_ascii)) + desc_ascii)
    tag_payload.extend(b"\x00" * 7)
    while len(tag_payload) % 4 != 0:
        tag_payload.append(0)

    header_size = 128
    tag_table_size = 4 + 12  # 1 tag entry
    tag_offset = header_size + tag_table_size
    total_size = tag_offset + len(tag_payload)

    header = bytearray(header_size)
    struct.pack_into(">I", header, 0, total_size)
    header[4:8] = b"ADBE"
    struct.pack_into(">I", header, 8, 0x02100000)
    header[12:16] = b"mntr"
    header[16:20] = b"RGB "
    header[20:24] = b"XYZ "
    header[36:40] = b"acsp"
    header[40:44] = b"MSFT"

    tag_table = struct.pack(">I", 1) + b"desc" + struct.pack(">II", tag_offset, len(tag_payload))
    return bytes(header) + tag_table + bytes(tag_payload)


def build_scannable_jpeg(
    *,
    make: str = "Canon",
    model: str = "EOS R5",
    iso: int = 400,
    include_exif: bool = True,
    include_gps: bool = False,
    include_icc: bool = False,
    include_adobe_app14: bool = False,
) -> bytes:
    """Create a complete 1x1 JPEG with valid DHT/SOS/EOI and optional EXIF, GPS, ICC, and Adobe APP14."""
    segments: list[bytes] = [b"\xff\xd8"]

    if include_exif or include_gps:
        exif_payload = b"Exif\x00\x00" + _build_tiff_exif_payload(
            make=make,
            model=model,
            iso=iso,
            include_gps=include_gps,
        )
        segments.append(b"\xff\xe1" + struct.pack(">H", len(exif_payload) + 2) + exif_payload)

    if include_icc:
        icc_bytes = build_valid_icc_profile()
        app2_payload = b"ICC_PROFILE\x00\x01\x01" + icc_bytes
        segments.append(b"\xff\xe2" + struct.pack(">H", len(app2_payload) + 2) + app2_payload)

    if include_adobe_app14:
        app14_payload = b"Adobe\x00" + struct.pack(">HHHB", 100, 0x8000, 0, 0)
        segments.append(b"\xff\xee" + struct.pack(">H", len(app14_payload) + 2) + app14_payload)

    dqt_table = bytes([0] + [16] * 64)
    segments.append(b"\xff\xdb" + struct.pack(">H", len(dqt_table) + 2) + dqt_table)
    sof0_payload = struct.pack(">BHHB", 8, 1, 1, 1) + b"\x01\x11\x00"
    segments.append(b"\xff\xc0" + struct.pack(">H", len(sof0_payload) + 2) + sof0_payload)
    dht_dc = (
        b"\xff\xc4\x00\x1f\x00\x00\x01\x05\x01\x01\x01\x01\x01\x01"
        b"\x00\x00\x00\x00\x00\x00\x00\x00\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0a\x0b"
    )
    segments.append(dht_dc)
    segments.append(b"\xff\xda\x00\x08\x01\x01\x00\x00\x3f\x00\x7f\xff\xd9")
    return b"".join(segments)


def build_png_with_metadata(
    *,
    width: int = 4,
    height: int = 4,
    author: str = "Alice Investigator",
    comment: str = "Confidential internal draft",
    include_icc: bool = False,
) -> bytes:
    """Create a valid PNG containing tEXt metadata chunks and optional iCCP ICC profile."""
    chunks: list[bytes] = [
        b"\x89PNG\r\n\x1a\n",
        _png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)),
        _png_chunk(b"tEXt", b"Author\x00" + author.encode("latin-1")),
        _png_chunk(b"tEXt", b"Comment\x00" + comment.encode("latin-1")),
    ]
    if include_icc:
        icc_compressed = zlib.compress(build_valid_icc_profile("PNG sRGB Profile"))
        iccp_payload = b"sRGB\x00\x00" + icc_compressed
        chunks.append(_png_chunk(b"iCCP", iccp_payload))

    raw_scanlines = b"".join(b"\x00" + (b"\x00\x00\x00" * width) for _ in range(height))
    chunks.append(_png_chunk(b"IDAT", zlib.compress(raw_scanlines)))
    chunks.append(_png_chunk(b"IEND", b""))
    return b"".join(chunks)
