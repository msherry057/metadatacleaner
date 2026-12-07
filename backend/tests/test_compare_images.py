"""Comprehensive tests for Stage 5 image comparison service and POST /api/v1/compare/images."""

import asyncio
import hashlib
from io import BytesIO
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
import pytest
from starlette.datastructures import UploadFile as StarletteUploadFile

from app.api.routes.compare import compare_images
from app.core.config import Settings
from app.main import create_app
from app.schemas.inspect import RawMetadataTag
from app.services.cleaned_file_store import CleanedFileStore, get_cleaned_file_store
from app.services.exiftool_runner import (
    ExifToolRawResult,
    ExifToolRunner,
    ExifToolTimeoutError,
    ExifToolUnavailableError,
    resolve_exiftool_executable,
)
from app.services.file_validation import validate_uploaded_image
from app.services.image_comparator import compare_inspections
from app.services.image_inspector import build_inspection_response
from tests.fixtures import (
    build_minimal_png,
    build_png_with_metadata,
    build_scannable_jpeg,
)


def _is_exiftool_installed() -> bool:
    try:
        resolve_exiftool_executable(Settings())
        return True
    except ExifToolUnavailableError:
        return False


EXIFTOOL_AVAILABLE = _is_exiftool_installed()


@pytest.fixture
def store() -> CleanedFileStore:
    return CleanedFileStore(ttl_seconds=300, max_items=16, max_total_bytes=32 * 1024 * 1024)


@pytest.fixture
def client(store: CleanedFileStore) -> TestClient:
    settings = Settings(
        environment="development",
        max_upload_size_bytes=25 * 1024 * 1024,
        exiftool_timeout_seconds=15,
    )
    app = create_app(settings=settings)
    app.dependency_overrides[get_cleaned_file_store] = lambda: store
    return TestClient(app)


def _build_mock_inspection(
    *,
    filename: str,
    data: bytes,
    raw_metadata: dict,
    version: str = "13.64",
):
    validated = validate_uploaded_image(
        raw_filename=filename,
        data=data,
        max_upload_size_bytes=25 * 1024 * 1024,
    )
    return build_inspection_response(
        validated=validated,
        exiftool_result=ExifToolRawResult(
            version=version,
            raw_metadata=raw_metadata,
            stderr_messages=[],
        ),
    )


# ---------------------------------------------------------------------------
# Live ExifTool comparison integration tests
# ---------------------------------------------------------------------------


@pytest.mark.skipif(
    not EXIFTOOL_AVAILABLE,
    reason="ExifTool binary is not installed in this environment.",
)
def test_compare_identical_image_with_itself_and_single_exiftool_run(client: TestClient) -> None:
    """1. Comparing an image with itself detects binary equality and runs ExifTool once."""
    jpeg_bytes = build_scannable_jpeg(make="Canon", model="EOS R5", iso=400, include_exif=True)
    expected_sha256 = hashlib.sha256(jpeg_bytes).hexdigest()

    call_count = 0
    original_extract = ExifToolRunner.extract_metadata

    def counting_extract(self, content: bytes, safe_extension: str) -> ExifToolRawResult:
        nonlocal call_count
        call_count += 1
        return original_extract(self, content, safe_extension)

    with patch.object(ExifToolRunner, "extract_metadata", counting_extract):
        response = client.post(
            "/api/v1/compare/images",
            files={
                "file_a": ("original.jpg", jpeg_bytes, "image/jpeg"),
                "file_b": ("copy.jpg", jpeg_bytes, "image/jpeg"),
            },
        )

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert call_count == 1

    body = response.json()
    assert body["verdict"] == "binary_identical"
    assert body["binary"]["binary_equal"] is True
    assert body["binary"]["sha256_match"] is True
    assert body["binary"]["file_a_sha256"] == expected_sha256
    assert body["binary"]["file_b_sha256"] == expected_sha256
    assert body["binary"]["size_delta_bytes"] == 0
    assert body["file_a"]["file"]["filename"] == "original.jpg"
    assert body["file_b"]["file"]["filename"] == "copy.jpg"
    assert body["summary"]["difference_count"] == 0
    assert body["summary"]["added_count"] == 0
    assert body["summary"]["removed_count"] == 0
    assert body["summary"]["changed_count"] == 0
    assert body["summary"]["identical_count"] == body["file_a"]["counts"]["total_tags"]
    assert body["technical"]["format_match"] is True
    assert body["technical"]["dimensions_match"] is True


@pytest.mark.skipif(
    not EXIFTOOL_AVAILABLE,
    reason="ExifTool binary is not installed in this environment.",
)
def test_compare_different_images_with_identical_metadata(client: TestClient) -> None:
    """2. Different pixel payloads with identical metadata must NOT report binary equality."""
    png_a = build_minimal_png(width=4, height=4)
    # Build a second 4x4 RGB PNG with non-black pixels (different IDAT payload, identical metadata)
    import struct
    import zlib

    def chunk(kind: bytes, payload: bytes) -> bytes:
        crc = zlib.crc32(kind + payload) & 0xFFFFFFFF
        return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", crc)

    white_scanlines = b"".join(b"\x00" + (b"\xff\xff\xff" * 4) for _ in range(4))
    png_b = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 4, 4, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(white_scanlines))
        + chunk(b"IEND", b"")
    )

    response = client.post(
        "/api/v1/compare/images",
        files={
            "file_a": ("black_4x4.png", png_a, "image/png"),
            "file_b": ("white_4x4.png", png_b, "image/png"),
        },
    )
    assert response.status_code == 200
    body = response.json()

    assert body["verdict"] == "different_files_same_format_and_dimensions"
    assert body["binary"]["binary_equal"] is False
    assert body["binary"]["sha256_match"] is False
    assert body["binary"]["file_a_sha256"] != body["binary"]["file_b_sha256"]
    assert body["technical"]["format_match"] is True
    assert body["technical"]["dimensions_match"] is True
    # Only size-derived File tags (if differing in size) or 0 identifying differences
    assert body["summary"]["identifying_differences_count"] == 0


@pytest.mark.skipif(
    not EXIFTOOL_AVAILABLE,
    reason="ExifTool binary is not installed in this environment.",
)
def test_compare_original_vs_cleaned_image_and_gps_exif_removal(client: TestClient) -> None:
    """3 & 4a. Original geotagged EXIF JPEG vs cleaned JPEG from /api/v1/clean/image."""
    original_bytes = build_scannable_jpeg(
        make="Sony",
        model="ILCE-7M4",
        iso=640,
        include_exif=True,
        include_gps=True,
    )
    orig_sha = hashlib.sha256(original_bytes).hexdigest()

    clean_resp = client.post(
        "/api/v1/clean/image",
        files={"file": ("field_shot.jpg", original_bytes, "image/jpeg")},
    )
    assert clean_resp.status_code == 200
    clean_body = clean_resp.json()
    dl_resp = client.get(clean_body["download"]["download_url"])
    assert dl_resp.status_code == 200
    cleaned_bytes = dl_resp.content

    compare_resp = client.post(
        "/api/v1/compare/images",
        files={
            "file_a": ("field_shot.jpg", original_bytes, "image/jpeg"),
            "file_b": ("field_shot_cleaned.jpg", cleaned_bytes, "image/jpeg"),
        },
    )
    assert compare_resp.status_code == 200
    body = compare_resp.json()

    assert body["verdict"] == "different_files_same_format_and_dimensions"
    assert body["binary"]["binary_equal"] is False
    assert body["binary"]["sha256_match"] is False
    assert body["binary"]["file_a_sha256"] == orig_sha
    assert body["privacy"]["gps_present_a"] is True
    assert body["privacy"]["gps_present_b"] is False
    assert body["privacy"]["gps_removed"] is True
    assert body["privacy"]["all_identifying_metadata_removed"] is True
    assert body["privacy"]["identifying_metadata_reduced"] is True
    assert body["privacy"]["identifying_tags_b"] == 0
    assert "exif" in body["privacy"]["categories_removed"]
    assert "gps" in body["privacy"]["categories_removed"]
    assert body["privacy"]["categories_still_present"] == []
    assert body["summary"]["removed_count"] > 0
    assert all(
        entry["classification"] in {"identifying", "technical"}
        for entry in body["metadata_diff"]["removed"]
    )
    # Original buffer remained untouched
    assert hashlib.sha256(original_bytes).hexdigest() == orig_sha


@pytest.mark.skipif(
    not EXIFTOOL_AVAILABLE,
    reason="ExifTool binary is not installed in this environment.",
)
def test_compare_icc_profile_preservation_and_removal(client: TestClient) -> None:
    """6. Compare ICC preserved vs ICC removed outputs against original image."""
    original_bytes = build_scannable_jpeg(include_exif=True, include_icc=True)

    preserve_clean = client.post(
        "/api/v1/clean/image",
        files={"file": ("icc.jpg", original_bytes, "image/jpeg")},
        data={"remove_icc": "false"},
    )
    assert preserve_clean.status_code == 200
    preserved_bytes = client.get(preserve_clean.json()["download"]["download_url"]).content

    remove_clean = client.post(
        "/api/v1/clean/image",
        files={"file": ("icc.jpg", original_bytes, "image/jpeg")},
        data={"remove_icc": "true"},
    )
    assert remove_clean.status_code == 200
    removed_bytes = client.get(remove_clean.json()["download"]["download_url"]).content

    cmp_preserved = client.post(
        "/api/v1/compare/images",
        files={
            "file_a": ("icc.jpg", original_bytes, "image/jpeg"),
            "file_b": ("icc_preserved.jpg", preserved_bytes, "image/jpeg"),
        },
    )
    assert cmp_preserved.status_code == 200
    preserved_body = cmp_preserved.json()
    assert preserved_body["technical"]["icc_profile_match"] is True
    assert preserved_body["technical"]["icc_profile_status"] == "both_present_identical"
    assert preserved_body["privacy"]["icc_profile_change"] == "both_present_identical"

    cmp_removed = client.post(
        "/api/v1/compare/images",
        files={
            "file_a": ("icc.jpg", original_bytes, "image/jpeg"),
            "file_b": ("icc_removed.jpg", removed_bytes, "image/jpeg"),
        },
    )
    assert cmp_removed.status_code == 200
    removed_body = cmp_removed.json()
    assert removed_body["technical"]["icc_profile_match"] is False
    assert removed_body["technical"]["icc_profile_status"] == "removed_in_b"
    assert removed_body["privacy"]["icc_profile_change"] == "removed_in_b"


@pytest.mark.skipif(
    not EXIFTOOL_AVAILABLE,
    reason="ExifTool binary is not installed in this environment.",
)
def test_compare_different_formats_and_different_dimensions(client: TestClient) -> None:
    """7 & 8. Different formats (JPEG vs PNG) and different dimensions (4x4 vs 8x8 PNG)."""
    jpeg_bytes = build_scannable_jpeg(include_exif=False)
    png_4x4 = build_minimal_png(width=4, height=4)
    png_8x8 = build_minimal_png(width=8, height=8)

    resp_fmt = client.post(
        "/api/v1/compare/images",
        files={
            "file_a": ("a.jpg", jpeg_bytes, "image/jpeg"),
            "file_b": ("b.png", png_4x4, "image/png"),
        },
    )
    assert resp_fmt.status_code == 200
    fmt_body = resp_fmt.json()
    assert fmt_body["verdict"] == "different_format_or_dimensions"
    assert fmt_body["technical"]["format_match"] is False
    assert fmt_body["technical"]["dimensions_match"] is False
    assert any("different image formats" in w for w in fmt_body["warnings"])

    resp_dim = client.post(
        "/api/v1/compare/images",
        files={
            "file_a": ("small.png", png_4x4, "image/png"),
            "file_b": ("large.png", png_8x8, "image/png"),
        },
    )
    assert resp_dim.status_code == 200
    dim_body = resp_dim.json()
    assert dim_body["verdict"] == "different_format_or_dimensions"
    assert dim_body["technical"]["format_match"] is True
    assert dim_body["technical"]["dimensions_match"] is False
    dims_prop = next(p for p in dim_body["technical"]["properties"] if p["key"] == "dimensions")
    assert dims_prop["value_a"] == "4x4"
    assert dims_prop["value_b"] == "8x8"
    assert dims_prop["status"] == "changed"
    assert any("dimensions differ" in w.lower() for w in dim_body["warnings"])


# ---------------------------------------------------------------------------
# Controlled comparison tests covering IPTC/XMP, added/changed tags & tricky types
# ---------------------------------------------------------------------------


def test_compare_gps_exif_iptc_xmp_removal_and_added_changed_tags(client: TestClient) -> None:
    """4b & 5. Verify IPTC, XMP, GPS, EXIF removal plus added & changed metadata values."""
    png_a = build_png_with_metadata(width=4, height=4)
    png_b = build_minimal_png(width=4, height=4)

    raw_a = ExifToolRawResult(
        version="13.64",
        raw_metadata={
            "File:ImageWidth": 4,
            "File:ImageHeight": 4,
            "File:MIMEType": "image/png",
            "IFD0:Make": "Canon",
            "IFD0:Model": "EOS R5",
            "GPS:GPSLatitude": 37.7749,
            "GPS:GPSLongitude": -122.4194,
            "IPTC:By-line": "Jane Doe",
            "XMP-dc:Creator": "Jane Doe",
            "XMP-xmp:CreatorTool": "Adobe Lightroom 13.0",
        },
        stderr_messages=[],
    )
    raw_b = ExifToolRawResult(
        version="13.64",
        raw_metadata={
            "File:ImageWidth": 4,
            "File:ImageHeight": 4,
            "File:MIMEType": "image/png",
            "IFD0:Make": "Canon",
            "IFD0:Model": "EOS R6",  # changed value
            "PNG-pHYs:PixelsPerUnitX": 2835,  # added tag
            "PNG:Comment": "Exported copy",  # added descriptive tag
        },
        stderr_messages=[],
    )

    with patch.object(ExifToolRunner, "extract_metadata", side_effect=[raw_a, raw_b]):
        response = client.post(
            "/api/v1/compare/images",
            files={
                "file_a": ("a.png", png_a, "image/png"),
                "file_b": ("b.png", png_b, "image/png"),
            },
        )

    assert response.status_code == 200
    body = response.json()

    assert body["privacy"]["gps_removed"] is True
    for removed_cat in ("gps", "iptc", "xmp"):
        assert removed_cat in body["privacy"]["categories_removed"]
    assert "exif" in body["privacy"]["categories_still_present"]
    assert "comments_and_text" in body["privacy"]["categories_added"]

    changed_names = {entry["qualified_name"] for entry in body["metadata_diff"]["changed"]}
    added_names = {entry["qualified_name"] for entry in body["metadata_diff"]["added"]}
    removed_names = {entry["qualified_name"] for entry in body["metadata_diff"]["removed"]}
    identical_names = {entry["qualified_name"] for entry in body["metadata_diff"]["identical"]}

    assert "IFD0:Model" in changed_names
    assert "PNG:Comment" in added_names
    assert "PNG-pHYs:PixelsPerUnitX" in added_names
    assert "IPTC:By-line" in removed_names
    assert "XMP-dc:Creator" in removed_names
    assert "GPS:GPSLatitude" in removed_names
    assert "IFD0:Make" in identical_names


def test_compare_duplicate_tags_bool_vs_int_arrays_nested_binary_and_empty_strings() -> None:
    """12, 13, 14. Duplicate tags, bool-vs-int, arrays, nested dicts, binary values, empty strings."""
    png_a = build_minimal_png(width=4, height=4)
    png_b = build_minimal_png(width=4, height=4)

    insp_a = _build_mock_inspection(
        filename="a.png",
        data=png_a,
        raw_metadata={
            "File:ImageWidth": 4,
            "File:ImageHeight": 4,
            "IFD0:Orientation": "Horizontal (normal)",
            "IFD1:Orientation": "Rotate 90 CW",
            "ExifIFD:BoolVsInt": True,
            "ExifIFD:FalseVsZero": False,
            "IPTC:Keywords": ["nature", "forest"],
            "XMP-xmpMM:History": {"action": "saved", "when": "2026-01-01", "flag": True},
            "Photoshop:Thumbnail": "(Binary data 256 bytes, use -b option to extract)",
            "PNG:EmptyTag": "",
        },
    )
    insp_b = _build_mock_inspection(
        filename="b.png",
        data=png_b,
        raw_metadata={
            "File:ImageWidth": 4,
            "File:ImageHeight": 4,
            "IFD0:Orientation": "Horizontal (normal)",
            "IFD1:Orientation": "Horizontal (normal)",
            "ExifIFD:BoolVsInt": 1,
            "ExifIFD:FalseVsZero": 0,
            "IPTC:Keywords": ["nature", "mountain"],
            "XMP-xmpMM:History": {"action": "saved", "when": "2026-01-01", "flag": 1},
            "Photoshop:Thumbnail": "(Binary data 512 bytes, use -b option to extract)",
            # PNG:EmptyTag missing here vs "" in A; PNG:AddedEmptyTag present as ""
            "PNG:AddedEmptyTag": "",
        },
    )

    # Inject duplicate identical qualified_name tags explicitly to verify occurrence-based diffing
    insp_a.raw_tags.extend(
        [
            RawMetadataTag(group="IPTC", name="SubjectCode", qualified_name="IPTC:SubjectCode", value="A1"),
            RawMetadataTag(group="IPTC", name="SubjectCode", qualified_name="IPTC:SubjectCode", value="A2"),
        ]
    )
    insp_b.raw_tags.extend(
        [
            RawMetadataTag(group="IPTC", name="SubjectCode", qualified_name="IPTC:SubjectCode", value="A1"),
        ]
    )

    result = compare_inspections(
        inspection_a=insp_a,
        inspection_b=insp_b,
        sha256_a=hashlib.sha256(png_a).hexdigest(),
        sha256_b=hashlib.sha256(png_b).hexdigest(),
        binary_equal=False,
    )

    changed_map = {
        (e.qualified_name, e.occurrence): e for e in result.metadata_diff.changed
    }
    identical_map = {
        (e.qualified_name, e.occurrence): e for e in result.metadata_diff.identical
    }
    removed_map = {
        (e.qualified_name, e.occurrence): e for e in result.metadata_diff.removed
    }
    added_map = {
        (e.qualified_name, e.occurrence): e for e in result.metadata_diff.added
    }

    # Bool vs int must ALWAYS be reported as changed, never identical
    assert ("ExifIFD:BoolVsInt", 1) in changed_map
    assert changed_map[("ExifIFD:BoolVsInt", 1)].value_a is True
    assert changed_map[("ExifIFD:BoolVsInt", 1)].value_b == 1
    assert ("ExifIFD:FalseVsZero", 1) in changed_map
    assert ("XMP-xmpMM:History", 1) in changed_map  # nested dict True != 1

    # Arrays and binary summaries detected accurately
    assert ("IPTC:Keywords", 1) in changed_map
    assert ("Photoshop:Thumbnail", 1) in changed_map

    # Duplicate group/tag names across IFD0 vs IFD1
    assert ("IFD0:Orientation", 1) in identical_map
    assert ("IFD1:Orientation", 1) in changed_map

    # Duplicate identical qualified_name occurrences tracked deterministically
    assert ("IPTC:SubjectCode", 1) in identical_map
    assert ("IPTC:SubjectCode", 2) in removed_map

    # Empty string vs missing key must not match
    assert ("PNG:EmptyTag", 1) in removed_map
    assert removed_map[("PNG:EmptyTag", 1)].value_a == ""
    assert ("PNG:AddedEmptyTag", 1) in added_map
    assert added_map[("PNG:AddedEmptyTag", 1)].value_b == ""


# ---------------------------------------------------------------------------
# Validation, security, error handling, and UploadFile lifecycle tests
# ---------------------------------------------------------------------------


def test_compare_validation_errors_empty_unsupported_oversized_and_extension_mismatch(
    store: CleanedFileStore,
) -> None:
    """9, 10, 11. Validation failures identify the offending field cleanly."""
    valid_png = build_minimal_png(width=4, height=4)
    small_limit_settings = Settings(
        environment="development",
        max_upload_size_bytes=512,
        exiftool_timeout_seconds=15,
    )
    app = create_app(settings=small_limit_settings)
    app.dependency_overrides[get_cleaned_file_store] = lambda: store
    small_client = TestClient(app)

    # 9a. Empty file_a
    resp_empty = small_client.post(
        "/api/v1/compare/images",
        files={
            "file_a": ("empty.png", b"", "image/png"),
            "file_b": ("ok.png", valid_png, "image/png"),
        },
    )
    assert resp_empty.status_code == 400
    assert resp_empty.json()["detail"]["code"] == "EMPTY_FILE"
    assert resp_empty.json()["detail"]["details"]["field"] == "file_a"

    # 9b. Unsupported file_b
    resp_unsupported = small_client.post(
        "/api/v1/compare/images",
        files={
            "file_a": ("ok.png", valid_png, "image/png"),
            "file_b": ("notes.txt", b"not an image", "text/plain"),
        },
    )
    assert resp_unsupported.status_code == 415
    assert resp_unsupported.json()["detail"]["code"] == "UNSUPPORTED_FILE_TYPE"
    assert resp_unsupported.json()["detail"]["details"]["field"] == "file_b"

    # 10. Oversized file_b (> 512 bytes configured max)
    oversized = b"\x89PNG\r\n\x1a\n" + (b"A" * 700)
    resp_large = small_client.post(
        "/api/v1/compare/images",
        files={
            "file_a": ("ok.png", valid_png, "image/png"),
            "file_b": ("huge.png", oversized, "image/png"),
        },
    )
    assert resp_large.status_code == 413
    assert resp_large.json()["detail"]["code"] == "FILE_TOO_LARGE"
    assert resp_large.json()["detail"]["details"]["field"] == "file_b"

    # 11. Extension/content mismatch (valid PNG bytes with .jpg extension)
    resp_mismatch = small_client.post(
        "/api/v1/compare/images",
        files={
            "file_a": ("spoofed.jpg", valid_png, "image/jpeg"),
            "file_b": ("ok.png", valid_png, "image/png"),
        },
    )
    assert resp_mismatch.status_code == 400
    assert resp_mismatch.json()["detail"]["code"] == "EXTENSION_CONTENT_MISMATCH"
    assert resp_mismatch.json()["detail"]["details"]["field"] == "file_a"


def test_compare_exiftool_timeout_and_unavailable(client: TestClient) -> None:
    """15. ExifTool timeout (504) and unavailable (503) propagate properly."""
    png_a = build_minimal_png(width=4, height=4)
    png_b = build_minimal_png(width=8, height=8)

    with patch.object(
        ExifToolRunner,
        "extract_metadata",
        side_effect=ExifToolTimeoutError(15),
    ):
        resp_timeout = client.post(
            "/api/v1/compare/images",
            files={
                "file_a": ("a.png", png_a, "image/png"),
                "file_b": ("b.png", png_b, "image/png"),
            },
        )
    assert resp_timeout.status_code == 504
    assert resp_timeout.json()["detail"]["code"] == "EXIFTOOL_TIMEOUT"

    with patch.object(
        ExifToolRunner,
        "extract_metadata",
        side_effect=ExifToolUnavailableError("missing exiftool"),
    ):
        resp_unavail = client.post(
            "/api/v1/compare/images",
            files={
                "file_a": ("a.png", png_a, "image/png"),
                "file_b": ("b.png", png_b, "image/png"),
            },
        )
    assert resp_unavail.status_code == 503
    assert resp_unavail.json()["detail"]["code"] == "EXIFTOOL_UNAVAILABLE"


def test_compare_endpoint_always_closes_both_upload_files() -> None:
    """16. Both file_a and file_b UploadFile handles are always closed on success and error."""
    valid_png = build_minimal_png(width=4, height=4)
    settings = Settings(environment="development", max_upload_size_bytes=512)

    from fastapi import HTTPException, Response

    async def _exercise_upload_closing() -> None:
        # Case A: validation fails early on file_a (oversized) -> file_b must STILL be closed
        upload_a = StarletteUploadFile(filename="a.png", file=BytesIO(b"A" * 700))
        upload_b = StarletteUploadFile(filename="b.png", file=BytesIO(valid_png))

        with (
            patch.object(upload_a, "close", new=AsyncMock()) as close_a,
            patch.object(upload_b, "close", new=AsyncMock()) as close_b,
        ):
            with pytest.raises(HTTPException) as exc_info:
                await compare_images(
                    response=Response(),
                    file_a=upload_a,
                    file_b=upload_b,
                    settings=settings,
                )
            assert exc_info.value.status_code == 413
            close_a.assert_awaited_once()
            close_b.assert_awaited_once()

        # Case B: validation fails on file_b -> file_a and file_b must both be closed
        upload_a2 = StarletteUploadFile(filename="a.png", file=BytesIO(valid_png))
        upload_b2 = StarletteUploadFile(filename="b.png", file=BytesIO(b"A" * 700))

        with (
            patch.object(upload_a2, "close", new=AsyncMock()) as close_a2,
            patch.object(upload_b2, "close", new=AsyncMock()) as close_b2,
        ):
            with pytest.raises(HTTPException) as exc_info2:
                await compare_images(
                    response=Response(),
                    file_a=upload_a2,
                    file_b=upload_b2,
                    settings=settings,
                )
            assert exc_info2.value.status_code == 413
            close_a2.assert_awaited_once()
            close_b2.assert_awaited_once()

        # Case C: success -> both closed
        raw_ok = ExifToolRawResult(
            version="13.64",
            raw_metadata={"File:ImageWidth": 4, "File:ImageHeight": 4, "File:MIMEType": "image/png"},
            stderr_messages=[],
        )
        upload_ok_a = StarletteUploadFile(filename="a.png", file=BytesIO(valid_png))
        upload_ok_b = StarletteUploadFile(filename="b.png", file=BytesIO(valid_png))

        with (
            patch.object(ExifToolRunner, "extract_metadata", return_value=raw_ok),
            patch.object(upload_ok_a, "close", new=AsyncMock()) as close_ok_a,
            patch.object(upload_ok_b, "close", new=AsyncMock()) as close_ok_b,
        ):
            result = await compare_images(
                response=Response(),
                file_a=upload_ok_a,
                file_b=upload_ok_b,
                settings=Settings(environment="development", max_upload_size_bytes=25 * 1024 * 1024),
            )
            assert result.binary.binary_equal is True
            close_ok_a.assert_awaited_once()
            close_ok_b.assert_awaited_once()

    asyncio.run(_exercise_upload_closing())
