"""Automated tests for Stage 3A image validation, ExifTool runner, normalization, and API endpoint."""

import subprocess
import tempfile
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
import pytest

from app.core.config import Settings
from app.main import create_app
from app.services.exiftool_runner import (
    ExifToolRawResult,
    ExifToolRunner,
    ExifToolUnavailableError,
    resolve_exiftool_executable,
)
from app.services.file_validation import ValidatedImageUpload, validate_uploaded_image
from app.services.image_inspector import build_inspection_response
from tests.fixtures import (
    build_jpeg_with_exif,
    build_jpeg_with_jfif,
    build_minimal_png,
    build_minimal_tiff,
    build_minimal_webp,
)


def _is_exiftool_installed() -> bool:
    try:
        resolve_exiftool_executable(Settings())
        return True
    except ExifToolUnavailableError:
        return False


EXIFTOOL_AVAILABLE = _is_exiftool_installed()


@pytest.fixture
def client() -> TestClient:
    settings = Settings(
        environment="development",
        max_upload_size_bytes=25 * 1024 * 1024,
        exiftool_timeout_seconds=15,
    )
    return TestClient(create_app(settings=settings))


# ---------------------------------------------------------------------------
# Controlled integration tests (run against real ExifTool when installed)
# ---------------------------------------------------------------------------


@pytest.mark.skipif(
    not EXIFTOOL_AVAILABLE,
    reason="ExifTool binary is not installed in this environment.",
)
def test_live_exiftool_jpeg_with_exif(client: TestClient) -> None:
    """1. Real JPEG with controlled EXIF metadata."""
    jpeg_bytes = build_jpeg_with_exif(make="Canon", model="EOS R5", iso=400)
    response = client.post(
        "/api/v1/inspect/image",
        files={"file": ("sample_canon.jpg", jpeg_bytes, "image/jpeg")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["engine"]["name"] == "ExifTool"
    assert body["file"]["detected_format"] == "JPEG"
    assert body["categories"]["exif"]["status"] == "found"
    assert body["categories"]["exif"]["camera_make"] == "Canon"
    assert body["categories"]["exif"]["camera_model"] == "EOS R5"
    assert body["categories"]["exif"]["iso"] == 400
    assert body["categories"]["gps"]["status"] == "not_present"
    assert body["counts"]["total_tags"] > 0


@pytest.mark.skipif(
    not EXIFTOOL_AVAILABLE,
    reason="ExifTool binary is not installed in this environment.",
)
def test_live_exiftool_png_without_metadata(client: TestClient) -> None:
    """2. Real PNG without embedded EXIF/XMP/IPTC/GPS metadata."""
    png_bytes = build_minimal_png(width=4, height=4)
    response = client.post(
        "/api/v1/inspect/image",
        files={"file": ("clean.png", png_bytes, "image/png")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["file"]["detected_format"] == "PNG"
    assert body["file"]["width"] == 4
    assert body["file"]["height"] == 4
    assert body["categories"]["exif"]["status"] == "not_present"
    assert body["categories"]["gps"]["status"] == "not_present"
    assert body["categories"]["iptc"]["status"] == "not_present"
    assert body["categories"]["xmp"]["status"] == "not_present"


@pytest.mark.skipif(
    not EXIFTOOL_AVAILABLE,
    reason="ExifTool binary is not installed in this environment.",
)
def test_live_exiftool_jpeg_with_gps(client: TestClient) -> None:
    """3. Real JPEG with controlled GPS coordinates."""
    jpeg_gps = build_jpeg_with_exif(include_gps=True)
    response = client.post(
        "/api/v1/inspect/image",
        files={"file": ("geotagged.jpg", jpeg_gps, "image/jpeg")},
    )
    assert response.status_code == 200
    body = response.json()
    gps = body["categories"]["gps"]
    assert gps["status"] == "found"
    assert gps["validation_status"] == "valid"
    assert gps["latitude"] == pytest.approx(37.7749, abs=1e-4)
    assert gps["longitude"] == pytest.approx(-122.4194, abs=1e-4)


# ---------------------------------------------------------------------------
# Endpoint upload validation & ExifTool failure-mode tests (Cases 4-10)
# ---------------------------------------------------------------------------


def test_unsupported_file_is_rejected(client: TestClient) -> None:
    """4. Unsupported non-image file (PDF / plain text) returns 415."""
    response = client.post(
        "/api/v1/inspect/image",
        files={"file": ("document.pdf", b"%PDF-1.7\n%sample", "application/pdf")},
    )
    assert response.status_code == 415
    assert response.json()["detail"]["code"] == "UNSUPPORTED_FILE_TYPE"


def test_incorrect_extension_is_rejected(client: TestClient) -> None:
    """5. Valid JPEG bytes uploaded with a .png extension triggers mismatch rejection."""
    jpeg_bytes = build_jpeg_with_exif()
    response = client.post(
        "/api/v1/inspect/image",
        files={"file": ("disguised.png", jpeg_bytes, "image/png")},
    )
    assert response.status_code == 400
    detail = response.json()["detail"]
    assert detail["code"] == "EXTENSION_CONTENT_MISMATCH"
    assert detail["details"]["declared_extension"] == ".png"
    assert detail["details"]["detected_format"] == "JPEG"


def test_empty_upload_is_rejected(client: TestClient) -> None:
    """6. Empty 0-byte upload returns 400 EMPTY_FILE."""
    response = client.post(
        "/api/v1/inspect/image",
        files={"file": ("empty.jpg", b"", "image/jpeg")},
    )
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "EMPTY_FILE"


def test_oversized_upload_is_rejected() -> None:
    """7. Upload exceeding max_upload_size_bytes returns 413 FILE_TOO_LARGE."""
    small_limit_settings = Settings(max_upload_size_bytes=128)
    limited_client = TestClient(create_app(settings=small_limit_settings))
    png_bytes = build_minimal_png(width=8, height=8)
    assert len(png_bytes) <= 512

    oversized_payload = build_jpeg_with_exif() + (b"\x00" * 512)
    response = limited_client.post(
        "/api/v1/inspect/image",
        files={"file": ("large.jpg", oversized_payload, "image/jpeg")},
    )
    assert response.status_code == 413
    assert response.json()["detail"]["code"] == "FILE_TOO_LARGE"


def test_malformed_jpeg_and_png_are_rejected(client: TestClient) -> None:
    """8. Malformed image signatures/headers return 422 MALFORMED_IMAGE."""
    malformed_jpeg = b"\xff\xd8\xff\x00corrupted_jpeg_payload"
    resp_jpeg = client.post(
        "/api/v1/inspect/image",
        files={"file": ("broken.jpg", malformed_jpeg, "image/jpeg")},
    )
    assert resp_jpeg.status_code == 422
    assert resp_jpeg.json()["detail"]["code"] == "MALFORMED_IMAGE"

    # PNG with tampered CRC in IHDR
    valid_png = bytearray(build_minimal_png())
    valid_png[30] ^= 0xFF
    resp_png = client.post(
        "/api/v1/inspect/image",
        files={"file": ("broken.png", bytes(valid_png), "image/png")},
    )
    assert resp_png.status_code == 422
    assert resp_png.json()["detail"]["code"] == "MALFORMED_IMAGE"


def test_exiftool_unavailable_returns_503() -> None:
    """9. Missing ExifTool returns 503 with official installation guidance."""
    settings = Settings(exiftool_path=r"D:\nonexistent\missing_exiftool.exe")
    test_client = TestClient(create_app(settings=settings))
    png_bytes = build_minimal_png()

    response = test_client.post(
        "/api/v1/inspect/image",
        files={"file": ("clean.png", png_bytes, "image/png")},
    )
    assert response.status_code == 503
    detail = response.json()["detail"]
    assert detail["code"] == "EXIFTOOL_UNAVAILABLE"
    assert "https://exiftool.org/" in detail["message"]


def test_exiftool_timeout_returns_504_and_cleans_temp_files() -> None:
    """10a. Subprocess timeout returns 504 EXIFTOOL_TIMEOUT and removes temporary files."""
    settings = Settings(exiftool_timeout_seconds=2)
    test_client = TestClient(create_app(settings=settings))
    png_bytes = build_minimal_png()
    temp_root = Path(tempfile.gettempdir())
    before_dirs = set(temp_root.glob("mrl_inspect_*"))

    with (
        patch("app.services.exiftool_runner.resolve_exiftool_executable", return_value="exiftool"),
        patch("app.services.exiftool_runner.get_exiftool_version", return_value="13.00"),
        patch(
            "app.services.exiftool_runner.subprocess.run",
            side_effect=subprocess.TimeoutExpired(cmd=["exiftool"], timeout=2),
        ),
    ):
        response = test_client.post(
            "/api/v1/inspect/image",
            files={"file": ("clean.png", png_bytes, "image/png")},
        )

    assert response.status_code == 504
    assert response.json()["detail"]["code"] == "EXIFTOOL_TIMEOUT"
    after_dirs = set(temp_root.glob("mrl_inspect_*"))
    assert after_dirs == before_dirs


def test_exiftool_process_failure_returns_502() -> None:
    """10b. Invalid ExifTool JSON or process failure returns 502 EXIFTOOL_EXECUTION_ERROR."""
    settings = Settings()
    test_client = TestClient(create_app(settings=settings))
    png_bytes = build_minimal_png()

    failed_proc = subprocess.CompletedProcess(
        args=["exiftool"],
        returncode=1,
        stdout="",
        stderr="Fatal error reading file",
    )

    with (
        patch("app.services.exiftool_runner.resolve_exiftool_executable", return_value="exiftool"),
        patch("app.services.exiftool_runner.get_exiftool_version", return_value="13.00"),
        patch("app.services.exiftool_runner.subprocess.run", return_value=failed_proc),
    ):
        response = test_client.post(
            "/api/v1/inspect/image",
            files={"file": ("clean.png", png_bytes, "image/png")},
        )

    assert response.status_code == 502
    assert response.json()["detail"]["code"] == "EXIFTOOL_EXECUTION_ERROR"


# ---------------------------------------------------------------------------
# Unit tests for format validation & normalizer/GPS validation logic
# ---------------------------------------------------------------------------


def test_format_validation_accepts_tiff_and_webp_and_sanitizes_filename() -> None:
    tiff = validate_uploaded_image(
        raw_filename="../../evil/path/sample.tif",
        data=build_minimal_tiff(),
        max_upload_size_bytes=1024 * 1024,
    )
    assert tiff.filename == "sample.tif"
    assert tiff.detected_format == "TIFF"

    webp = validate_uploaded_image(
        raw_filename="photo.webp",
        data=build_minimal_webp(),
        max_upload_size_bytes=1024 * 1024,
    )
    assert webp.detected_format == "WebP"


def test_normalizer_rejects_zero_and_invalid_gps_and_strips_temp_paths() -> None:
    validated = ValidatedImageUpload(
        filename="sample.jpg",
        declared_extension=".jpg",
        detected_format="JPEG",
        mime_type="image/jpeg",
        safe_extension=".jpg",
        size_bytes=100,
        content=b"stub",
    )

    # Zero-placeholder GPS (0, 0) must never be reported as a confirmed location
    zero_gps_result = ExifToolRawResult(
        version="13.00",
        raw_metadata={
            "SourceFile": "C:/Temp/mrl_inspect_123/abc.jpg",
            "File:Directory": "C:/Temp/mrl_inspect_123",
            "File:FileName": "abc.jpg",
            "File:ImageWidth": 1920,
            "File:ImageHeight": 1080,
            "GPS:GPSLatitude": 0.0,
            "GPS:GPSLongitude": 0.0,
            "CustomVendor:OpaqueTag": "retained-value",
        },
        stderr_messages=[],
    )
    resp_zero = build_inspection_response(validated=validated, exiftool_result=zero_gps_result)
    assert resp_zero.categories.gps.validation_status == "zero_placeholder"
    assert resp_zero.categories.gps.latitude is None
    assert resp_zero.categories.gps.longitude is None
    assert all(tag.qualified_name != "File:Directory" for tag in resp_zero.raw_tags)
    assert any(tag.qualified_name == "CustomVendor:OpaqueTag" for tag in resp_zero.raw_tags)

    # Out-of-bounds GPS (latitude 120.0) must be marked invalid and withheld
    invalid_gps_result = ExifToolRawResult(
        version="13.00",
        raw_metadata={
            "GPS:GPSLatitude": 120.0,
            "GPS:GPSLongitude": -122.4,
        },
        stderr_messages=[],
    )
    resp_invalid = build_inspection_response(validated=validated, exiftool_result=invalid_gps_result)
    assert resp_invalid.categories.gps.validation_status == "invalid"
    assert resp_invalid.categories.gps.latitude is None
    assert resp_invalid.categories.gps.longitude is None


def test_normalizer_maps_categories_and_preserves_all_tags() -> None:
    validated = ValidatedImageUpload(
        filename="studio.jpg",
        declared_extension=".jpg",
        detected_format="JPEG",
        mime_type="image/jpeg",
        safe_extension=".jpg",
        size_bytes=2048,
        content=b"stub",
    )
    rich_result = ExifToolRawResult(
        version="13.00",
        raw_metadata={
            "File:ImageWidth": 4000,
            "File:ImageHeight": 3000,
            "File:MIMEType": "image/jpeg",
            "IFD0:Make": "Nikon",
            "IFD0:Model": "Z8",
            "IFD0:Orientation": "Horizontal (normal)",
            "ExifIFD:ExposureTime": "1/250",
            "ExifIFD:FNumber": 2.8,
            "ExifIFD:ISO": 200,
            "ExifIFD:FocalLength": "50.0 mm",
            "GPS:GPSLatitude": 48.8566,
            "GPS:GPSLongitude": 2.3522,
            "IPTC:By-line": "Jane Doe",
            "IPTC:Keywords": ["architecture", "paris"],
            "XMP-xmp:CreatorTool": "Adobe Lightroom",
            "XMP-xmpMM:HistoryAction": "saved",
            "ICC_Profile:ProfileDescription": "sRGB IEC61966-2.1",
            "MakerNotes:ShutterCount": 1420,
            "Photoshop:PhotoshopQuality": 12,
            "IFD1:ThumbnailImage": "(Binary data 8192 bytes, use -b option to extract)",
        },
        stderr_messages=[],
    )

    resp = build_inspection_response(validated=validated, exiftool_result=rich_result)
    assert resp.status == "ok"
    assert resp.file.width == 4000
    assert resp.file.height == 3000
    assert resp.categories.exif.status == "found"
    assert resp.categories.exif.camera_make == "Nikon"
    assert resp.categories.exif.iso == 200
    assert resp.categories.gps.validation_status == "valid"
    assert resp.categories.gps.latitude == pytest.approx(48.8566)
    assert resp.categories.iptc.keywords == ["architecture", "paris"]
    assert resp.categories.xmp.software == "Adobe Lightroom"
    assert resp.categories.technical.icc_profile["ProfileDescription"] == "sRGB IEC61966-2.1"
    assert resp.categories.additional.has_maker_notes is True
    assert resp.categories.additional.has_photoshop_metadata is True
    assert resp.categories.additional.has_embedded_thumbnail is True
    assert resp.counts.total_tags == 20
    assert "MakerNotes" in resp.tag_groups


@pytest.mark.skipif(
    not EXIFTOOL_AVAILABLE,
    reason="ExifTool binary is not installed in this environment.",
)
def test_live_exiftool_jfif_group_and_unspecified_resolution_unit(client: TestClient) -> None:
    """Live JFIF JPEG preserves 'JFIF' group name and marks unit=0 as unspecified."""
    jfif_jpeg = build_jpeg_with_jfif(x_res=72, y_res=72, unit=0)
    response = client.post(
        "/api/v1/inspect/image",
        files={"file": ("jfif_sample.jpg", jfif_jpeg, "image/jpeg")},
    )
    assert response.status_code == 200
    body = response.json()
    assert "JFIF" in body["tag_groups"]
    assert "FIF" not in body["tag_groups"]
    assert body["counts"]["tags_by_group"]["JFIF"] >= 3
    assert any(tag["group"] == "JFIF" for tag in body["raw_tags"])

    res = body["categories"]["technical"]["resolution"]
    assert res["x_resolution"] == 72
    assert res["y_resolution"] == 72
    assert res["unit_specified"] is False
    assert res["unit_label"] == "Unit not specified"


def test_resolution_interpretation_handles_specified_and_unspecified_units() -> None:
    validated = ValidatedImageUpload(
        filename="res.jpg",
        declared_extension=".jpg",
        detected_format="JPEG",
        mime_type="image/jpeg",
        safe_extension=".jpg",
        size_bytes=512,
        content=b"stub",
    )

    jfif_none = ExifToolRawResult(
        version="13.64",
        raw_metadata={
            "JFIF:JFIFVersion": 1.01,
            "JFIF:ResolutionUnit": "None",
            "JFIF:XResolution": 72,
            "JFIF:YResolution": 72,
        },
        stderr_messages=[],
    )
    resp_none = build_inspection_response(validated=validated, exiftool_result=jfif_none)
    assert resp_none.tag_groups == ["JFIF"]
    assert resp_none.categories.technical.resolution["unit_specified"] is False
    assert resp_none.categories.technical.resolution["unit_label"] == "Unit not specified"

    ifd0_inches = ExifToolRawResult(
        version="13.64",
        raw_metadata={
            "JFIF:XResolution": 72,
            "JFIF:YResolution": 72,
            "JFIF:ResolutionUnit": "None",
            "IFD0:XResolution": 300,
            "IFD0:YResolution": 300,
            "IFD0:ResolutionUnit": "inches",
        },
        stderr_messages=[],
    )
    resp_inches = build_inspection_response(validated=validated, exiftool_result=ifd0_inches)
    assert resp_inches.categories.technical.resolution["source_group"] == "IFD0"
    assert resp_inches.categories.technical.resolution["x_resolution"] == 300
    assert resp_inches.categories.technical.resolution["unit_specified"] is True
    assert resp_inches.categories.technical.resolution["unit_label"] == "inches (DPI)"

    cm_result = ExifToolRawResult(
        version="13.64",
        raw_metadata={
            "IFD0:XResolution": 118,
            "IFD0:YResolution": 118,
            "IFD0:ResolutionUnit": "cm",
        },
        stderr_messages=[],
    )
    resp_cm = build_inspection_response(validated=validated, exiftool_result=cm_result)
    assert resp_cm.categories.technical.resolution["unit_specified"] is True
    assert resp_cm.categories.technical.resolution["unit_label"] == "pixels/cm"


def test_inspector_classifies_adobe_file_and_composite_as_technical_and_preserves_raw_tags() -> None:
    validated = ValidatedImageUpload(
        filename="cleaned_adobe.jpg",
        declared_extension=".jpg",
        detected_format="JPEG",
        mime_type="image/jpeg",
        safe_extension=".jpg",
        size_bytes=4096,
        content=b"stub",
    )
    cleaned_adobe_result = ExifToolRawResult(
        version="13.64",
        raw_metadata={
            "File:FileType": "JPEG",
            "File:FileTypeExtension": "jpg",
            "File:MIMEType": "image/jpeg",
            "File:ImageWidth": 1200,
            "File:ImageHeight": 800,
            "File:EncodingProcess": "Baseline DCT, Huffman coding",
            "File:BitsPerSample": 8,
            "File:ColorComponents": 3,
            "File:YCbCrSubSampling": "YCbCr4:2:0 (2 2)",
            "Adobe:DCTEncodeVersion": 100,
            "Adobe:APP14Flags0": "[14], Encoded with Blend=1 downsampling",
            "Adobe:APP14Flags1": "(none)",
            "Adobe:ColorTransform": "YCbCr",
            "Composite:ImageSize": "1200x800",
            "Composite:Megapixels": 0.96,
        },
        stderr_messages=[],
    )

    resp = build_inspection_response(validated=validated, exiftool_result=cleaned_adobe_result)
    assert resp.counts.total_tags == 15
    assert resp.tag_groups == ["Adobe", "Composite", "File"]
    assert resp.categories.exif.status == "not_present"
    assert resp.categories.gps.status == "not_present"
    assert resp.categories.iptc.status == "not_present"
    assert resp.categories.xmp.status == "not_present"
    assert resp.categories.additional.status == "not_present"
    assert resp.categories.technical.status == "found"
    assert any(t.qualified_name == "Adobe:DCTEncodeVersion" for t in resp.raw_tags)


def test_exiftool_runner_rejects_missing_path_before_subprocess() -> None:
    runner = ExifToolRunner(Settings(exiftool_path=""))
    with patch("app.services.exiftool_runner.shutil.which", return_value=None):
        with pytest.raises(ExifToolUnavailableError):
            runner.extract_metadata(b"data", ".png")


def test_inspector_extracts_extended_exif_iptc_xmp_sha256_and_classifications() -> None:
    import hashlib

    raw_bytes = b"sample-jpeg-bytes-for-sha"
    validated = ValidatedImageUpload(
        filename="portrait.jpg",
        declared_extension=".jpg",
        detected_format="JPEG",
        mime_type="image/jpeg",
        safe_extension=".jpg",
        size_bytes=len(raw_bytes),
        content=raw_bytes,
    )
    raw_result = ExifToolRawResult(
        version="13.64",
        raw_metadata={
            "File:FileType": "JPEG",
            "File:ImageWidth": 1000,
            "File:ImageHeight": 800,
            "IFD0:Make": "Canon",
            "IFD0:Model": "Canon EOS R5",
            "IFD0:Software": "Adobe Lightroom 7.2",
            "IFD0:Artist": "Jane Doe",
            "IFD0:Copyright": "2026 Jane Doe",
            "IFD0:ImageDescription": "Portrait sample",
            "IFD0:ModifyDate": "2026:05:10 14:20:00",
            "ExifIFD:DateTimeOriginal": "2026:05:10 12:00:00",
            "ExifIFD:CreateDate": "2026:05:10 12:00:00",
            "ExifIFD:OffsetTimeOriginal": "+05:00",
            "ExifIFD:UserComment": "Editorial photo",
            "ExifIFD:SerialNumber": "SN-998877",
            "GPS:GPSLatitude": "37 deg 46' 29.64\" N",
            "GPS:GPSLongitude": "122 deg 25' 9.84\" W",
            "IPTC:DateCreated": "2026:05:10",
            "IPTC:TimeCreated": "12:00:00+05:00",
            "IPTC:By-lineTitle": "Staff Photographer",
            "IPTC:OriginatingProgram": "Lightroom",
            "IPTC:Credit": "Archive",
            "IPTC:Province-State": "CA",
            "XMP-xmp:CreateDate": "2026-05-10T12:00:00+05:00",
            "XMP-xmp:ModifyDate": "2026-05-10T14:20:00+05:00",
            "XMP-xmp:MetadataDate": "2026-05-10T14:25:00+05:00",
            "Canon:CameraType": "EOS",
        },
        stderr_messages=[],
    )

    resp = build_inspection_response(validated=validated, exiftool_result=raw_result)
    assert resp.file.sha256 == hashlib.sha256(raw_bytes).hexdigest()

    exif = resp.categories.exif
    assert exif.date_time_original == "2026:05:10 12:00:00"
    assert exif.offset_time == "+05:00"
    assert exif.software == "Adobe Lightroom 7.2"
    assert exif.artist == "Jane Doe"
    assert exif.copyright == "2026 Jane Doe"
    assert exif.user_comment == "Editorial photo"
    assert exif.image_description == "Portrait sample"
    assert exif.serial_number == "SN-998877"

    gps = resp.categories.gps
    assert gps.validation_status == "valid"
    assert gps.coordinate_source == "EXIF GPS"
    assert gps.latitude == pytest.approx(37.7749, abs=1e-4)
    assert gps.longitude == pytest.approx(-122.4194, abs=1e-4)
    assert gps.latitude_dms and "N" in gps.latitude_dms
    assert gps.longitude_dms and "W" in gps.longitude_dms

    iptc = resp.categories.iptc
    assert iptc.date_created == "2026:05:10 12:00:00+05:00"
    assert iptc.byline_title == "Staff Photographer"
    assert iptc.originating_program == "Lightroom"
    assert iptc.credit == "Archive"
    assert iptc.state == "CA"

    xmp = resp.categories.xmp
    assert xmp.create_date == "2026-05-10T12:00:00+05:00"
    assert xmp.modify_date == "2026-05-10T14:20:00+05:00"
    assert xmp.metadata_date == "2026-05-10T14:25:00+05:00"

    assert resp.categories.additional.maker_notes_groups == ["Canon"]
    assert resp.counts.identifying_tags > 0
    assert resp.counts.technical_tags >= 3
    by_name = {t.qualified_name: t for t in resp.raw_tags}
    assert by_name["File:ImageWidth"].classification == "technical"
    assert by_name["IFD0:Make"].classification == "identifying"
    assert by_name["Canon:CameraType"].classification == "identifying"


def test_inspector_gps_fallbacks_conflicts_and_unreadable() -> None:
    validated = ValidatedImageUpload(
        filename="heic_sample.heic",
        declared_extension=".heic",
        detected_format="HEIC",
        mime_type="image/heic",
        safe_extension=".heic",
        size_bytes=512,
        content=b"heic",
    )

    qt_res = build_inspection_response(
        validated=validated,
        exiftool_result=ExifToolRawResult(
            version="13.64",
            raw_metadata={"QuickTime:GPSCoordinates": "31.5204 74.3587"},
            stderr_messages=[],
        ),
    )
    assert qt_res.categories.gps.validation_status == "valid"
    assert qt_res.categories.gps.coordinate_source == "QuickTime GPS"
    assert qt_res.categories.gps.latitude == pytest.approx(31.5204, abs=1e-4)
    assert qt_res.categories.gps.longitude == pytest.approx(74.3587, abs=1e-4)

    conflict_res = build_inspection_response(
        validated=validated,
        exiftool_result=ExifToolRawResult(
            version="13.64",
            raw_metadata={
                "GPS:GPSLatitude": 31.5204,
                "GPS:GPSLongitude": 74.3587,
                "XMP-exif:GPSLatitude": 24.8607,
                "XMP-exif:GPSLongitude": 67.0011,
            },
            stderr_messages=[],
        ),
    )
    assert conflict_res.categories.gps.validation_status == "valid"
    assert any("differ from EXIF GPS" in note for note in conflict_res.categories.gps.validation_notes)

    unreadable_res = build_inspection_response(
        validated=validated,
        exiftool_result=ExifToolRawResult(
            version="13.64",
            raw_metadata={
                "GPS:GPSLatitude": "not-a-coord",
                "GPS:GPSLongitude": "74.3587",
            },
            stderr_messages=[],
        ),
    )
    assert unreadable_res.categories.gps.status == "unreadable"
    assert unreadable_res.categories.gps.validation_status == "invalid"
    assert unreadable_res.status == "partial"
    assert unreadable_res.unsupported_or_unreadable
    assert unreadable_res.advisory_warnings


def test_inspector_surfaces_advisory_anomalies_without_breaking_status_ok() -> None:
    validated = ValidatedImageUpload(
        filename="mismatch.jpg",
        declared_extension=".jpg",
        detected_format="JPEG",
        mime_type="image/jpeg",
        safe_extension=".jpg",
        size_bytes=512,
        content=b"jpg",
    )
    res = build_inspection_response(
        validated=validated,
        exiftool_result=ExifToolRawResult(
            version="13.64",
            raw_metadata={
                "File:ImageWidth": 800,
                "File:ImageHeight": 600,
                "ExifIFD:ExifImageWidth": 1600,
                "ExifIFD:ExifImageHeight": 1200,
                "IFD0:Make": "Sony",
                "IFD0:Artist": "Alice",
                "XMP-dc:Creator": "Bob",
            },
            stderr_messages=[],
        ),
    )
    assert res.status == "ok"
    assert any("Conflicting" in w or "differs" in w for w in res.advisory_warnings)

