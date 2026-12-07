"""Comprehensive backend tests for Stage 7 Digital Forensics (container, signature, integrity, and metadata anomalies)."""

import asyncio
import hashlib
from io import BytesIO
import struct
from unittest.mock import AsyncMock, patch
import zlib

from fastapi import HTTPException, Response
from fastapi.testclient import TestClient
import pytest
from starlette.datastructures import UploadFile as StarletteUploadFile

from app.api.routes.forensics import analyze_forensics
from app.core.config import Settings
from app.main import create_app
from app.services.exiftool_runner import ExifToolExecutionError, ExifToolRawResult, ExifToolRunner
from tests.fixtures import (
    _png_chunk,
    build_minimal_png,
    build_minimal_tiff,
    build_minimal_webp,
    build_png_with_metadata,
    build_scannable_jpeg,
)


@pytest.fixture
def client() -> TestClient:
    return TestClient(
        create_app(
            settings=Settings(
                environment="development",
                max_upload_size_bytes=25 * 1024 * 1024,
                exiftool_timeout_seconds=15,
            )
        )
    )


def _jpeg_segment(marker_byte: int, payload: bytes) -> bytes:
    return bytes([0xFF, marker_byte]) + struct.pack(">H", len(payload) + 2) + payload


# ---------------------------------------------------------------------------
# 1. JPEG Forensics Tests (real binary streams)
# ---------------------------------------------------------------------------


def test_jpeg_full_segment_parsing_com_app_and_embedded_thumbnail_isolation(
    client: TestClient,
) -> None:
    """Walk APP0/APP1(EXIF with embedded JPEG SOI/EOI thumbnail)/APP2/APP14/COM/DQT/SOF0/SOS/EOI cleanly."""
    # Craft an APP1 EXIF-prefixed payload containing a fake embedded thumbnail SOI..EOI inside APP1 bounds
    embedded_thumb = b"\xff\xd8\xff\xdb\x00\x04\x00\x00\xff\xd9"
    app1_exif_with_thumb = b"Exif\x00\x00II*\x00\x08\x00\x00\x00\x00\x00" + embedded_thumb
    xmp_payload = b"http://ns.adobe.com/xap/1.0/\x00<x:xmpmeta/>"
    com_payload = b"Encoded by MRL Forensic Fixture"
    jfif_payload = b"JFIF\x00\x01\x01\x00\x00\x48\x00\x48\x00\x00"

    base_jpeg = build_scannable_jpeg(
        include_exif=False,
        include_icc=True,
        include_adobe_app14=True,
    )
    # Inject JFIF + EXIF-with-thumb + XMP + COM immediately after initial SOI (FF D8)
    rich_jpeg = (
        base_jpeg[:2]
        + _jpeg_segment(0xE0, jfif_payload)
        + _jpeg_segment(0xE1, app1_exif_with_thumb)
        + _jpeg_segment(0xE1, xmp_payload)
        + _jpeg_segment(0xFE, com_payload)
        + base_jpeg[2:]
    )
    expected_sha = hashlib.sha256(rich_jpeg).hexdigest()

    response = client.post(
        "/api/v1/forensics/analyze",
        files={"file": ("rich_fixture.jpg", rich_jpeg, "image/jpeg")},
    )
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"

    body = response.json()
    assert body["integrity"]["sha256"] == expected_sha
    assert body["integrity"]["complete_container"] is True
    assert body["integrity"]["truncated"] is False
    assert body["file"]["detected_format"] == "JPEG"
    assert body["file"]["width"] == 1
    assert body["file"]["height"] == 1

    jpeg = body["structure"]["jpeg"]
    assert jpeg["has_soi"] is True
    assert jpeg["has_eoi"] is True
    assert jpeg["trailing_bytes_after_eoi"] == 0
    assert jpeg["com_comment_count"] == 1
    assert "APP1" in jpeg["duplicate_segment_types"]
    assert "EXIF" in jpeg["app_classifications"]
    assert "XMP" in jpeg["app_classifications"]
    assert "JFIF" in jpeg["app_classifications"]
    assert "ICC Profile" in jpeg["app_classifications"]
    assert "Adobe" in jpeg["app_classifications"]

    # Embedded thumbnail SOI/EOI inside APP1 must NOT trigger top-level nested SOI finding!
    finding_ids = {f["id"] for f in body["findings"]}
    assert "jpeg_nested_top_level_soi" not in finding_ids
    assert "jpeg_duplicate_segment_types" in finding_ids
    assert "jpeg_com_comments_present" in finding_ids
    # Original buffer remained untouched
    assert hashlib.sha256(rich_jpeg).hexdigest() == expected_sha


def test_jpeg_byte_stuffing_restart_markers_and_progressive_multiple_scans(
    client: TestClient,
) -> None:
    """SOS scan handles FF00 byte stuffing, RST0-RST7 restart markers, and progressive multiple scans."""
    dqt = _jpeg_segment(0xDB, bytes([0] + [16] * 64))
    sof2 = _jpeg_segment(0xC2, struct.pack(">BHHB", 8, 2, 2, 1) + b"\x01\x11\x00")
    dht = _jpeg_segment(0xC4, b"\x00" + bytes(16) + b"\x00")
    dri = _jpeg_segment(0xDD, struct.pack(">H", 1))
    sos_hdr = _jpeg_segment(0xDA, b"\x01\x01\x00\x00\x3f\x00")

    # Scan 1 includes FF00 stuffing and RST0 (FFD0) + RST1 (FFD1); Scan 2 follows cleanly
    scan1_entropy = b"\x12\xff\x00\x34\xff\xd0\x56\xff\xd1\x78"
    scan2_entropy = b"\xab\xff\x00\xcd"

    prog_jpeg = (
        b"\xff\xd8"
        + dqt
        + sof2
        + dht
        + dri
        + sos_hdr
        + scan1_entropy
        + sos_hdr
        + scan2_entropy
        + b"\xff\xd9"
    )

    response = client.post(
        "/api/v1/forensics/analyze",
        files={"file": ("progressive.jpg", prog_jpeg, "image/jpeg")},
    )
    assert response.status_code == 200
    body = response.json()
    jpeg = body["structure"]["jpeg"]
    assert jpeg["has_eoi"] is True
    assert jpeg["scan_count"] == 2
    assert jpeg["stuffed_zero_bytes"] == 2
    assert jpeg["restart_marker_count"] == 2
    assert jpeg["dri_count"] == 1
    assert jpeg["sof_markers"] == ["SOF2"]
    assert body["integrity"]["complete_container"] is True


def test_jpeg_missing_eoi_malformed_length_and_trailing_bytes(client: TestClient) -> None:
    """Detect missing EOI, malformed segment length (< 2), and neutral trailing bytes after EOI."""
    clean_jpeg = build_scannable_jpeg(include_exif=False)

    # A. Missing EOI (strip trailing FF D9)
    missing_eoi = clean_jpeg[:-2]
    resp_no_eoi = client.post(
        "/api/v1/forensics/analyze",
        files={"file": ("no_eoi.jpg", missing_eoi, "image/jpeg")},
    )
    assert resp_no_eoi.status_code == 200
    body_no_eoi = resp_no_eoi.json()
    assert body_no_eoi["integrity"]["structural_status"] == "corrupted_or_truncated"
    assert body_no_eoi["integrity"]["truncated"] is True
    assert body_no_eoi["structure"]["jpeg"]["has_eoi"] is False
    assert any(
        f["id"] == "jpeg_missing_eoi" and f["certainty"] == "confirmed_structural_error"
        for f in body_no_eoi["findings"]
    )

    # B. Malformed segment length (< 2) right after SOI
    malformed_len = b"\xff\xd8\xff\xe0\x00\x01" + clean_jpeg[2:]
    resp_bad_len = client.post(
        "/api/v1/forensics/analyze",
        files={"file": ("bad_len.jpg", malformed_len, "image/jpeg")},
    )
    assert resp_bad_len.status_code == 200
    assert resp_bad_len.json()["integrity"]["structural_status"] == "corrupted_or_truncated"
    assert any(
        f["id"] == "jpeg_invalid_segment_length"
        for f in resp_bad_len.json()["findings"]
    )

    # C. Trailing non-zero bytes after EOI (reported neutrally as inconsistency_indicator)
    with_trailing = clean_jpeg + b"APPENDED_TEST_BYTES"
    resp_trail = client.post(
        "/api/v1/forensics/analyze",
        files={"file": ("trailing.jpg", with_trailing, "image/jpeg")},
    )
    assert resp_trail.status_code == 200
    body_trail = resp_trail.json()
    assert body_trail["structure"]["jpeg"]["has_eoi"] is True
    assert body_trail["structure"]["jpeg"]["trailing_bytes_after_eoi"] == len(b"APPENDED_TEST_BYTES")
    assert body_trail["integrity"]["trailing_bytes_count"] == len(b"APPENDED_TEST_BYTES")
    trail_finding = next(
        f for f in body_trail["findings"] if f["id"] == "jpeg_trailing_bytes_after_eoi"
    )
    assert trail_finding["certainty"] == "inconsistency_indicator"
    assert "do not automatically indicate malicious" in trail_finding["limitation_note"].lower()


# ---------------------------------------------------------------------------
# 2. PNG Forensics Tests (CRCs, ordering, truncation, trailing, bounded zlib)
# ---------------------------------------------------------------------------


def test_png_valid_and_invalid_crc_plus_missing_iend_and_trailing_bytes(
    client: TestClient,
) -> None:
    """Verify full PNG chunk CRCs, detect bad CRC, missing IEND, and trailing bytes after IEND."""
    valid_png = build_png_with_metadata(width=4, height=4, include_icc=True)
    resp_ok = client.post(
        "/api/v1/forensics/analyze",
        files={"file": ("valid.png", valid_png, "image/png")},
    )
    assert resp_ok.status_code == 200
    ok_body = resp_ok.json()
    assert ok_body["integrity"]["structural_status"] == "intact"
    png_ok = ok_body["structure"]["png"]
    assert png_ok["has_ihdr"] is True
    assert png_ok["ihdr_first"] is True
    assert png_ok["has_idat"] is True
    assert png_ok["has_iend"] is True
    assert png_ok["crc_failure_count"] == 0
    assert png_ok["compressed_chunks_checked"] == 1  # iCCP chunk checked cleanly
    assert all(ch["crc_valid"] is True for ch in png_ok["chunks"])

    # Corrupt 1 byte inside tEXt chunk data without updating CRC
    bad_crc_png = bytearray(valid_png)
    idx_text = bad_crc_png.find(b"tEXt")
    assert idx_text != -1
    bad_crc_png[idx_text + 6] ^= 0xFF
    resp_bad_crc = client.post(
        "/api/v1/forensics/analyze",
        files={"file": ("bad_crc.png", bytes(bad_crc_png), "image/png")},
    )
    assert resp_bad_crc.status_code == 200
    bad_body = resp_bad_crc.json()
    assert bad_body["integrity"]["structural_status"] == "corrupted_or_truncated"
    assert bad_body["structure"]["png"]["crc_failure_count"] >= 1
    assert any(
        f["certainty"] == "confirmed_structural_error" and "CRC32" in f["title"]
        for f in bad_body["findings"]
    )

    # Missing IEND (strip last 12-byte IEND chunk)
    min_png = build_minimal_png(width=4, height=4)
    no_iend_png = min_png[:-12]
    resp_no_iend = client.post(
        "/api/v1/forensics/analyze",
        files={"file": ("no_iend.png", no_iend_png, "image/png")},
    )
    assert resp_no_iend.status_code == 200
    assert resp_no_iend.json()["structure"]["png"]["has_iend"] is False
    assert resp_no_iend.json()["integrity"]["truncated"] is True
    assert any(f["id"] == "png_missing_iend" for f in resp_no_iend.json()["findings"])

    # Trailing bytes after IEND
    trailing_png = min_png + b"EXTRA_PNG_TAIL"
    resp_tail = client.post(
        "/api/v1/forensics/analyze",
        files={"file": ("tail.png", trailing_png, "image/png")},
    )
    assert resp_tail.status_code == 200
    tail_body = resp_tail.json()
    assert tail_body["structure"]["png"]["trailing_bytes_after_iend"] == len(b"EXTRA_PNG_TAIL")
    assert any(f["id"] == "png_trailing_bytes_after_iend" for f in tail_body["findings"])


def test_png_chunk_ordering_truncation_and_bounded_zlib_decompression(
    client: TestClient,
) -> None:
    """Detect out-of-order PNG chunks, truncated chunk payload, corrupt zlib, and decompression limit."""
    # Out-of-order: PLTE after IDAT
    ihdr = _png_chunk(b"IHDR", struct.pack(">IIBBBBB", 2, 2, 8, 2, 0, 0, 0))
    idat = _png_chunk(b"IDAT", zlib.compress(b"\x00\x00\x00\x00\x00\x00\x00" * 2))
    plte = _png_chunk(b"PLTE", b"\x00\x00\x00")
    iend = _png_chunk(b"IEND", b"")
    bad_order_png = b"\x89PNG\r\n\x1a\n" + ihdr + idat + plte + iend

    resp_order = client.post(
        "/api/v1/forensics/analyze",
        files={"file": ("bad_order.png", bad_order_png, "image/png")},
    )
    assert resp_order.status_code == 200
    assert any(f["id"] == "png_plte_after_idat" for f in resp_order.json()["findings"])

    # Corrupt zlib inside zTXt chunk + oversized (>1 MB) compressed zTXt bomb check
    bad_ztxt = _png_chunk(b"zTXt", b"Comment\x00\x00NOT_VALID_ZLIB_BYTES")
    bomb_ztxt = _png_chunk(b"zTXt", b"BigBomb\x00\x00" + zlib.compress(b"A" * (1200 * 1024)))
    zlib_png = b"\x89PNG\r\n\x1a\n" + ihdr + bad_ztxt + bomb_ztxt + idat + iend

    resp_zlib = client.post(
        "/api/v1/forensics/analyze",
        files={"file": ("zlib_cases.png", zlib_png, "image/png")},
    )
    assert resp_zlib.status_code == 200
    zlib_ids = {f["id"] for f in resp_zlib.json()["findings"]}
    assert any(fid.startswith("png_ztxt_zlib_error_") for fid in zlib_ids)
    assert any(fid.startswith("png_ztxt_size_limit_") for fid in zlib_ids)

    # Truncated chunk payload (drop last 6 bytes before EOF inside last chunk)
    trunc_chunk_png = (b"\x89PNG\r\n\x1a\n" + ihdr + idat)[:-6]
    resp_trunc = client.post(
        "/api/v1/forensics/analyze",
        files={"file": ("trunc_chunk.png", trunc_chunk_png, "image/png")},
    )
    assert resp_trunc.status_code == 200
    assert resp_trunc.json()["integrity"]["truncated"] is True
    assert any(f["id"] == "png_truncated_chunk_payload" for f in resp_trunc.json()["findings"])


# ---------------------------------------------------------------------------
# 3. Signature/MIME mismatches + TIFF/WebP/HEIC container bounds
# ---------------------------------------------------------------------------


def test_forensics_reports_extension_and_mime_mismatches_without_rejecting(
    client: TestClient,
) -> None:
    """Extension & Content-Type mismatches are reported as findings instead of HTTP 400 rejection."""
    png_bytes = build_minimal_png(width=4, height=4)
    response = client.post(
        "/api/v1/forensics/analyze",
        files={"file": ("misleading.jpg", png_bytes, "image/jpeg")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["file"]["detected_format"] == "PNG"
    assert body["file"]["declared_extension"] == ".jpg"
    assert body["file"]["declared_mime_type"] == "image/jpeg"
    assert body["signature_analysis"]["extension_mismatch"] is True
    assert body["signature_analysis"]["mime_mismatch"] is True
    assert body["integrity"]["structural_status"] == "signature_mismatch"

    finding_ids = {f["id"] for f in body["findings"]}
    assert "sig_extension_mismatch" in finding_ids
    assert "sig_mime_mismatch" in finding_ids


def test_tiff_cyclic_ifd_webp_bounds_and_heic_boxes(client: TestClient) -> None:
    """Bounded TIFF (including cyclic IFD loop guard), WebP RIFF bounds, and HEIC ISOBMFF boxes."""
    # Valid TIFF
    valid_tiff = build_minimal_tiff()
    resp_tiff = client.post(
        "/api/v1/forensics/analyze",
        files={"file": ("valid.tif", valid_tiff, "image/tiff")},
    )
    assert resp_tiff.status_code == 200
    assert resp_tiff.json()["structure"]["container_summary"]["container_type"] == "TIFF"

    # Cyclic TIFF IFD: IFD0 points its next_ifd back to offset 8!
    cyclic_tiff = bytearray(b"II*\x00" + struct.pack("<I", 8))
    cyclic_tiff.extend(struct.pack("<H", 1))
    cyclic_tiff.extend(struct.pack("<HHII", 0x0100, 4, 1, 10))
    cyclic_tiff.extend(struct.pack("<I", 8))  # loops back to IFD0 at offset 8
    resp_cyclic = client.post(
        "/api/v1/forensics/analyze",
        files={"file": ("cyclic.tif", bytes(cyclic_tiff), "image/tiff")},
    )
    assert resp_cyclic.status_code == 200
    assert any(f["id"] == "tiff_cyclic_ifd" for f in resp_cyclic.json()["findings"])

    # WebP with trailing bytes beyond RIFF declared size
    webp_with_tail = build_minimal_webp() + b"WEBP_TAIL"
    resp_webp = client.post(
        "/api/v1/forensics/analyze",
        files={"file": ("tail.webp", webp_with_tail, "image/webp")},
    )
    assert resp_webp.status_code == 200
    webp_body = resp_webp.json()
    assert webp_body["structure"]["container_summary"]["container_type"] == "WebP"
    assert webp_body["integrity"]["trailing_bytes_count"] == len(b"WEBP_TAIL")
    assert any(f["id"] == "webp_trailing_bytes" for f in webp_body["findings"])

    # HEIC ftyp box + truncated second box
    ftyp_payload = b"heic\x00\x00\x00\x00mif1heic"
    ftyp_box = struct.pack(">I", 8 + len(ftyp_payload)) + b"ftyp" + ftyp_payload
    truncated_meta_box = struct.pack(">I", 500) + b"meta\x00\x00\x00\x00"
    heic_bytes = ftyp_box + truncated_meta_box
    resp_heic = client.post(
        "/api/v1/forensics/analyze",
        files={"file": ("trunc.heic", heic_bytes, "image/heic")},
    )
    assert resp_heic.status_code == 200
    heic_body = resp_heic.json()
    assert heic_body["file"]["detected_format"] == "HEIC"
    assert heic_body["structure"]["container_summary"]["container_type"] == "HEIC"
    assert any(f["id"] == "heic_truncated_box_payload" for f in heic_body["findings"])


# ---------------------------------------------------------------------------
# 4. Metadata anomalies, ExifTool failure resilience, bounds & UploadFile closing
# ---------------------------------------------------------------------------


def test_metadata_anomalies_and_exiftool_failure_fallback(client: TestClient) -> None:
    """Detect dimension, timestamp, creator/software, orientation conflicts; survive ExifTool failure."""
    jpeg_bytes = build_scannable_jpeg(include_exif=False)

    anomalous_exif = ExifToolRawResult(
        version="13.64",
        raw_metadata={
            "File:ImageWidth": 1,
            "File:ImageHeight": 1,
            "ExifIFD:ExifImageWidth": 4000,
            "ExifIFD:ExifImageHeight": 3000,
            "ExifIFD:DateTimeOriginal": "2025:05:10 12:00:00",
            "IFD0:ModifyDate": "2024:01:01 08:00:00",  # precedes DateTimeOriginal
            "XMP-xmp:CreateDate": "2099:01:01 00:00:00",  # future timestamp
            "IFD0:Artist": "Alice",
            "XMP-dc:Creator": "Bob",
            "IFD0:Software": "Camera Firmware 1.0",
            "XMP-xmp:CreatorTool": "Editor Suite 3.0",
            "IFD0:Orientation": "Horizontal (normal)",
            "XMP-tiff:Orientation": "Rotate 90 CW",
        },
        stderr_messages=[],
    )

    with patch.object(ExifToolRunner, "extract_metadata", return_value=anomalous_exif):
        resp = client.post(
            "/api/v1/forensics/analyze",
            files={"file": ("anomalies.jpg", jpeg_bytes, "image/jpeg")},
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body["metadata_anomalies"]["exiftool_checked"] is True
    assert len(body["metadata_anomalies"]["dimension_discrepancies"]) == 1
    assert len(body["metadata_anomalies"]["timestamp_inconsistencies"]) >= 2
    assert len(body["metadata_anomalies"]["identity_and_software_conflicts"]) == 2
    assert len(body["metadata_anomalies"]["orientation_conflicts"]) == 1

    finding_ids = {f["id"] for f in body["findings"]}
    assert "meta_exif_dimension_mismatch" in finding_ids
    assert "meta_inverted_timeline_IFD0_ModifyDate" in finding_ids
    assert "meta_creator_conflict" in finding_ids
    assert "meta_orientation_ifd0_xmp_conflict" in finding_ids

    # ExifTool failure on corrupted image must still return full container analysis
    with patch.object(
        ExifToolRunner,
        "extract_metadata",
        side_effect=ExifToolExecutionError("ExifTool failed on corrupt stream"),
    ):
        resp_fallback = client.post(
            "/api/v1/forensics/analyze",
            files={"file": ("corrupt_meta.jpg", jpeg_bytes[:-2], "image/jpeg")},
        )
    assert resp_fallback.status_code == 200
    fb_body = resp_fallback.json()
    assert fb_body["status"] == "partial"
    assert fb_body["metadata_anomalies"]["exiftool_checked"] is False
    assert fb_body["structure"]["jpeg"]["has_eoi"] is False
    assert any("structural container findings remain valid" in w for w in fb_body["warnings"])


def test_forensics_rejects_empty_oversized_and_unrecognized_files_and_closes_upload() -> None:
    """Empty (400), oversized (413), unrecognized binary (415), and guaranteed UploadFile.close()."""
    small_client = TestClient(
        create_app(settings=Settings(environment="development", max_upload_size_bytes=512))
    )

    r_empty = small_client.post(
        "/api/v1/forensics/analyze",
        files={"file": ("empty.jpg", b"", "image/jpeg")},
    )
    assert r_empty.status_code == 400
    assert r_empty.json()["detail"]["code"] == "EMPTY_FILE"

    r_big = small_client.post(
        "/api/v1/forensics/analyze",
        files={"file": ("big.png", b"\x89PNG\r\n\x1a\n" + (b"Z" * 700), "image/png")},
    )
    assert r_big.status_code == 413
    assert r_big.json()["detail"]["code"] == "FILE_TOO_LARGE"

    r_unknown = small_client.post(
        "/api/v1/forensics/analyze",
        files={"file": ("unknown.bin", b"MZ\x90\x00not_an_image", "application/octet-stream")},
    )
    assert r_unknown.status_code == 415
    assert r_unknown.json()["detail"]["code"] == "UNSUPPORTED_FILE_TYPE"

    valid_png = build_minimal_png(width=4, height=4)

    async def _check_close() -> None:
        bad_upload = StarletteUploadFile(filename="big.png", file=BytesIO(b"A" * 700))
        with patch.object(bad_upload, "close", new=AsyncMock()) as close_bad:
            with pytest.raises(HTTPException) as exc:
                await analyze_forensics(
                    response=Response(),
                    file=bad_upload,
                    settings=Settings(environment="development", max_upload_size_bytes=512),
                )
            assert exc.value.status_code == 413
            close_bad.assert_awaited_once()

        ok_upload = StarletteUploadFile(filename="ok.png", file=BytesIO(valid_png))
        with patch.object(ok_upload, "close", new=AsyncMock()) as close_ok:
            res = await analyze_forensics(
                response=Response(),
                file=ok_upload,
                settings=Settings(environment="development"),
            )
            assert res.file.detected_format == "PNG"
            close_ok.assert_awaited_once()

    asyncio.run(_check_close())
