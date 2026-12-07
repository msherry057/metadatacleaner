"""Comprehensive tests for Stage 4A metadata cleaning, ICC handling, verification, and download."""

import hashlib
from pathlib import Path
import subprocess
import tempfile
from unittest.mock import patch

from fastapi.testclient import TestClient
import pytest

from app.core.config import Settings
from app.main import create_app
from app.services.cleaned_file_store import CleanedFileStore, get_cleaned_file_store
from app.services.exiftool_runner import ExifToolRawResult, ExifToolUnavailableError, resolve_exiftool_executable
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


# ---------------------------------------------------------------------------
# Live ExifTool cleaning & post-clean verification tests
# ---------------------------------------------------------------------------


@pytest.mark.skipif(
    not EXIFTOOL_AVAILABLE,
    reason="ExifTool binary is not installed in this environment.",
)
def test_clean_jpeg_with_exif_verifies_removal_and_original_integrity(client: TestClient) -> None:
    original_bytes = build_scannable_jpeg(make="Nikon", model="Z9", iso=800, include_exif=True)
    original_sha256 = hashlib.sha256(original_bytes).hexdigest()

    response = client.post(
        "/api/v1/clean/image",
        files={"file": ("camera_shot.jpg", original_bytes, "image/jpeg")},
    )
    assert response.status_code == 200
    body = response.json()

    assert body["original_filename"] == "camera_shot.jpg"
    assert body["cleaned_filename"] == "camera_shot_cleaned.jpg"
    assert body["detected_format"] == "JPEG"
    assert body["cleaning_status"] == "cleaned_verified"
    assert body["original_sha256"] == original_sha256
    assert body["cleaned_sha256"] != original_sha256
    assert "exif" in body["categories_removed"]
    assert body["categories_remaining"] == []
    assert body["categories_not_verified"] == []
    assert body["verification"]["verified"] is True
    assert body["verification"]["status"] == "verified_clean"
    assert body["verification"]["dimensions_preserved"] is True
    assert body["verification"]["cleaned_identifying_tag_count"] == 0

    # Original local byte buffer must never be altered
    assert hashlib.sha256(original_bytes).hexdigest() == original_sha256

    # Download cleaned file and re-inspect it independently via /api/v1/inspect/image
    dl_response = client.get(body["download"]["download_url"])
    assert dl_response.status_code == 200
    assert dl_response.headers["cache-control"] == "no-store"
    assert dl_response.headers["x-content-type-options"] == "nosniff"
    assert "camera_shot_cleaned.jpg" in dl_response.headers["content-disposition"]
    assert hashlib.sha256(dl_response.content).hexdigest() == body["cleaned_sha256"]

    inspect_after = client.post(
        "/api/v1/inspect/image",
        files={"file": ("camera_shot_cleaned.jpg", dl_response.content, "image/jpeg")},
    )
    assert inspect_after.status_code == 200
    after_body = inspect_after.json()
    assert after_body["categories"]["exif"]["status"] == "not_present"


@pytest.mark.skipif(
    not EXIFTOOL_AVAILABLE,
    reason="ExifTool binary is not installed in this environment.",
)
def test_clean_jpeg_with_gps_removes_location_and_exif(client: TestClient) -> None:
    gps_jpeg = build_scannable_jpeg(include_exif=True, include_gps=True)

    response = client.post(
        "/api/v1/clean/image",
        files={"file": ("geotagged_photo.jpg", gps_jpeg, "image/jpeg")},
    )
    assert response.status_code == 200
    body = response.json()

    assert body["cleaning_status"] == "cleaned_verified"
    assert "exif" in body["categories_removed"]
    assert "gps" in body["categories_removed"]
    assert body["categories_remaining"] == []
    assert body["verification"]["verified"] is True

    dl = client.get(body["download"]["download_url"])
    assert dl.status_code == 200
    inspect_after = client.post(
        "/api/v1/inspect/image",
        files={"file": ("geotagged_photo_cleaned.jpg", dl.content, "image/jpeg")},
    )
    assert inspect_after.status_code == 200
    assert inspect_after.json()["categories"]["gps"]["status"] == "not_present"
    assert inspect_after.json()["categories"]["gps"]["validation_status"] == "not_present"


@pytest.mark.skipif(
    not EXIFTOOL_AVAILABLE,
    reason="ExifTool binary is not installed in this environment.",
)
def test_clean_png_with_text_metadata_retains_technical_tags_only(client: TestClient) -> None:
    png_with_text = build_png_with_metadata(width=4, height=4, author="Alice", comment="Draft")

    response = client.post(
        "/api/v1/clean/image",
        files={"file": ("annotated.png", png_with_text, "image/png")},
    )
    assert response.status_code == 200
    body = response.json()

    assert body["detected_format"] == "PNG"
    assert body["cleaning_status"] == "cleaned_verified"
    assert "comments_and_text" in body["categories_removed"]
    assert body["categories_remaining"] == []
    assert body["verification"]["dimensions_preserved"] is True
    assert body["verification"]["cleaned_identifying_tag_count"] == 0
    # Technical tags (PNG:ImageWidth, File:MIMEType, etc.) remain and are clearly distinguished
    assert any(tag.startswith("PNG:") or tag.startswith("File:") for tag in body["verification"]["technical_tags_retained"])


@pytest.mark.skipif(
    not EXIFTOOL_AVAILABLE,
    reason="ExifTool binary is not installed in this environment.",
)
def test_clean_image_without_metadata_reports_no_identifying_metadata(client: TestClient) -> None:
    clean_png = build_minimal_png(width=4, height=4)

    response = client.post(
        "/api/v1/clean/image",
        files={"file": ("already_clean.png", clean_png, "image/png")},
    )
    assert response.status_code == 200
    body = response.json()

    assert body["cleaning_status"] == "cleaned_no_identifying_metadata"
    assert body["categories_removed"] == []
    assert body["categories_remaining"] == []
    assert body["icc_profile_handling"]["status"] == "not_present"
    assert body["verification"]["verified"] is True


@pytest.mark.skipif(
    not EXIFTOOL_AVAILABLE,
    reason="ExifTool binary is not installed in this environment.",
)
def test_icc_profile_is_preserved_by_default_and_removed_when_requested(client: TestClient) -> None:
    jpeg_with_icc = build_scannable_jpeg(include_exif=True, include_icc=True)

    # 1. Default behavior: preserve ICC profile
    preserve_resp = client.post(
        "/api/v1/clean/image",
        files={"file": ("color_managed.jpg", jpeg_with_icc, "image/jpeg")},
    )
    assert preserve_resp.status_code == 200
    preserve_body = preserve_resp.json()
    assert preserve_body["cleaning_status"] == "cleaned_verified"
    assert "exif" in preserve_body["categories_removed"]
    assert preserve_body["icc_profile_handling"]["requested_action"] == "preserve"
    assert preserve_body["icc_profile_handling"]["original_present"] is True
    assert preserve_body["icc_profile_handling"]["cleaned_present"] is True
    assert preserve_body["icc_profile_handling"]["status"] == "preserved"

    # 2. Explicit opt-in: remove_icc=true
    remove_resp = client.post(
        "/api/v1/clean/image",
        files={"file": ("color_managed.jpg", jpeg_with_icc, "image/jpeg")},
        data={"remove_icc": "true"},
    )
    assert remove_resp.status_code == 200
    remove_body = remove_resp.json()
    assert remove_body["cleaning_status"] == "cleaned_verified"
    assert remove_body["icc_profile_handling"]["requested_action"] == "remove"
    assert remove_body["icc_profile_handling"]["original_present"] is True
    assert remove_body["icc_profile_handling"]["cleaned_present"] is False
    assert remove_body["icc_profile_handling"]["status"] == "removed"
    assert "icc_profile" in remove_body["categories_removed"]


# ---------------------------------------------------------------------------
# Validation, error handling, partial verification, and temp cleanup tests
# ---------------------------------------------------------------------------


def test_clean_rejects_unsupported_mismatched_empty_oversized_and_malformed(
    store: CleanedFileStore,
) -> None:
    client = TestClient(create_app(settings=Settings(max_upload_size_bytes=256)))

    # Unsupported file
    resp_unsup = client.post(
        "/api/v1/clean/image",
        files={"file": ("notes.txt", b"plain text", "text/plain")},
    )
    assert resp_unsup.status_code == 415
    assert resp_unsup.json()["detail"]["code"] == "UNSUPPORTED_FILE_TYPE"

    # Incorrect extension
    resp_mismatch = client.post(
        "/api/v1/clean/image",
        files={"file": ("wrong.png", build_scannable_jpeg()[:128], "image/png")},
    )
    assert resp_mismatch.status_code == 400
    assert resp_mismatch.json()["detail"]["code"] == "EXTENSION_CONTENT_MISMATCH"

    # Empty upload
    resp_empty = client.post(
        "/api/v1/clean/image",
        files={"file": ("empty.png", b"", "image/png")},
    )
    assert resp_empty.status_code == 400
    assert resp_empty.json()["detail"]["code"] == "EMPTY_FILE"

    # Oversized upload
    resp_large = client.post(
        "/api/v1/clean/image",
        files={"file": ("big.png", build_minimal_png() + (b"\x00" * 300), "image/png")},
    )
    assert resp_large.status_code == 413
    assert resp_large.json()["detail"]["code"] == "FILE_TOO_LARGE"

    # Malformed image
    resp_malformed = client.post(
        "/api/v1/clean/image",
        files={"file": ("bad.jpg", b"\xff\xd8\xff\x00corrupt", "image/jpeg")},
    )
    assert resp_malformed.status_code == 422
    assert resp_malformed.json()["detail"]["code"] == "MALFORMED_IMAGE"


def test_clean_exiftool_unavailable_returns_503(store: CleanedFileStore) -> None:
    app = create_app(settings=Settings(exiftool_path=r"D:\missing\exiftool.exe"))
    app.dependency_overrides[get_cleaned_file_store] = lambda: store
    test_client = TestClient(app)

    resp = test_client.post(
        "/api/v1/clean/image",
        files={"file": ("clean.png", build_minimal_png(), "image/png")},
    )
    assert resp.status_code == 503
    assert resp.json()["detail"]["code"] == "EXIFTOOL_UNAVAILABLE"


def test_clean_timeout_returns_504_and_cleans_all_temp_directories(
    store: CleanedFileStore,
) -> None:
    app = create_app(settings=Settings(exiftool_timeout_seconds=2))
    app.dependency_overrides[get_cleaned_file_store] = lambda: store
    test_client = TestClient(app)

    temp_root = Path(tempfile.gettempdir())
    before_dirs = set(temp_root.glob("mrl_*"))

    pre_inspect_raw = ExifToolRawResult(
        version="13.64",
        raw_metadata={"File:ImageWidth": 2, "File:ImageHeight": 2, "IFD0:Make": "Test"},
        stderr_messages=[],
    )

    with (
        patch("app.services.exiftool_runner.resolve_exiftool_executable", return_value="exiftool"),
        patch("app.services.exiftool_runner.get_exiftool_version", return_value="13.64"),
        patch("app.services.exiftool_runner.ExifToolRunner.extract_metadata", return_value=pre_inspect_raw),
        patch(
            "app.services.exiftool_runner.subprocess.run",
            side_effect=subprocess.TimeoutExpired(cmd=["exiftool"], timeout=2),
        ),
    ):
        resp = test_client.post(
            "/api/v1/clean/image",
            files={"file": ("sample.png", build_minimal_png(), "image/png")},
        )

    assert resp.status_code == 504
    assert resp.json()["detail"]["code"] == "EXIFTOOL_TIMEOUT"
    after_dirs = set(temp_root.glob("mrl_*"))
    assert after_dirs == before_dirs


def test_clean_failure_and_verification_failure_return_502(
    store: CleanedFileStore,
) -> None:
    app = create_app(settings=Settings())
    app.dependency_overrides[get_cleaned_file_store] = lambda: store
    test_client = TestClient(app)

    pre_inspect_raw = ExifToolRawResult(
        version="13.64",
        raw_metadata={"File:ImageWidth": 2, "File:ImageHeight": 2},
        stderr_messages=[],
    )
    failed_proc = subprocess.CompletedProcess(
        args=["exiftool"],
        returncode=1,
        stdout="",
        stderr="Error writing output file",
    )

    with (
        patch("app.services.exiftool_runner.resolve_exiftool_executable", return_value="exiftool"),
        patch("app.services.exiftool_runner.get_exiftool_version", return_value="13.64"),
        patch("app.services.exiftool_runner.ExifToolRunner.extract_metadata", return_value=pre_inspect_raw),
        patch("app.services.exiftool_runner.subprocess.run", return_value=failed_proc),
    ):
        resp = test_client.post(
            "/api/v1/clean/image",
            files={"file": ("sample.png", build_minimal_png(), "image/png")},
        )

    assert resp.status_code == 502
    assert resp.json()["detail"]["code"] == "EXIFTOOL_CLEANING_FAILED"


def test_clean_reports_partial_status_if_remaining_metadata_detected_by_verifier(
    client: TestClient,
) -> None:
    """Ensure post-clean verification never claims complete removal if tags remain."""
    png_bytes = build_minimal_png()
    pre_raw = ExifToolRawResult(
        version="13.64",
        raw_metadata={"File:ImageWidth": 2, "File:ImageHeight": 2, "IFD0:Make": "TestCam", "GPS:GPSLatitude": 10.0, "GPS:GPSLongitude": 20.0},
        stderr_messages=[],
    )
    post_raw_with_residual = ExifToolRawResult(
        version="13.64",
        raw_metadata={"File:ImageWidth": 2, "File:ImageHeight": 2, "XMP-dc:Creator": "ResidualAuthor"},
        stderr_messages=[],
    )

    from app.services.exiftool_runner import ExifToolCleanResult

    with (
        patch(
            "app.services.exiftool_runner.ExifToolRunner.extract_metadata",
            side_effect=[pre_raw, post_raw_with_residual],
        ),
        patch(
            "app.services.exiftool_runner.ExifToolRunner.clean_metadata",
            return_value=ExifToolCleanResult(version="13.64", cleaned_bytes=png_bytes, stderr_messages=[]),
        ),
    ):
        resp = client.post(
            "/api/v1/clean/image",
            files={"file": ("sample.png", png_bytes, "image/png")},
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["cleaning_status"] == "cleaned_partial"
    assert body["verification"]["status"] == "remaining_metadata_detected"
    assert "xmp" in body["categories_remaining"]
    assert "XMP-dc:Creator" in body["verification"]["remaining_identifying_tags"]
    assert "exif" in body["categories_removed"]
    assert "gps" in body["categories_removed"]


def test_download_unknown_or_expired_token_returns_404(client: TestClient) -> None:
    resp = client.get("/api/v1/clean/download/nonexistent-token-123")
    assert resp.status_code == 404
    assert resp.json()["detail"]["code"] == "CLEANED_FILE_NOT_FOUND"


@pytest.mark.skipif(
    not EXIFTOOL_AVAILABLE,
    reason="ExifTool binary is not installed in this environment.",
)
def test_live_clean_jpeg_with_adobe_app14_retains_adobe_as_technical(client: TestClient) -> None:
    """Real JPEG with EXIF + Adobe APP14 strips EXIF, retains Adobe encoding tags, and verifies clean."""
    adobe_jpeg = build_scannable_jpeg(include_exif=True, include_adobe_app14=True)

    response = client.post(
        "/api/v1/clean/image",
        files={"file": ("adobe_encoded.jpg", adobe_jpeg, "image/jpeg")},
    )
    assert response.status_code == 200
    body = response.json()

    assert body["cleaning_status"] == "cleaned_verified"
    assert body["verification"]["status"] == "verified_clean"
    assert body["categories_removed"] == ["exif"]
    assert body["categories_remaining"] == []
    assert body["verification"]["cleaned_identifying_tag_count"] == 0
    retained = body["verification"]["technical_tags_retained"]
    assert "Adobe:DCTEncodeVersion" in retained
    assert "Adobe:APP14Flags0" in retained
    assert "Adobe:APP14Flags1" in retained
    assert "Adobe:ColorTransform" in retained


def test_clean_verification_treats_file_adobe_and_composite_as_technical(
    client: TestClient,
) -> None:
    """Reproduces the 15-tag post-clean output (File: 9, Adobe: 4, Composite: 2) without false comments_and_text."""
    from app.services.exiftool_runner import ExifToolCleanResult

    jpeg_bytes = build_scannable_jpeg(include_exif=True)
    pre_raw = ExifToolRawResult(
        version="13.64",
        raw_metadata={
            "File:FileType": "JPEG",
            "File:ImageWidth": 1,
            "File:ImageHeight": 1,
            "IFD0:Make": "Canon",
            "IFD0:Model": "EOS R5",
            "GPS:GPSLatitude": 37.7749,
            "GPS:GPSLongitude": -122.4194,
            "IPTC:By-line": "Reporter",
            "XMP-dc:Creator": "Reporter",
            "Adobe:DCTEncodeVersion": 100,
            "Adobe:APP14Flags0": "[14]",
            "Adobe:APP14Flags1": "(none)",
            "Adobe:ColorTransform": "YCbCr",
        },
        stderr_messages=[],
    )
    post_raw = ExifToolRawResult(
        version="13.64",
        raw_metadata={
            "File:FileType": "JPEG",
            "File:FileTypeExtension": "jpg",
            "File:MIMEType": "image/jpeg",
            "File:ImageWidth": 1,
            "File:ImageHeight": 1,
            "File:EncodingProcess": "Baseline DCT, Huffman coding",
            "File:BitsPerSample": 8,
            "File:ColorComponents": 3,
            "File:YCbCrSubSampling": "YCbCr4:2:0 (2 2)",
            "Adobe:DCTEncodeVersion": 100,
            "Adobe:APP14Flags0": "[14]",
            "Adobe:APP14Flags1": "(none)",
            "Adobe:ColorTransform": "YCbCr",
            "Composite:ImageSize": "1x1",
            "Composite:Megapixels": 0.000001,
        },
        stderr_messages=[],
    )

    with (
        patch(
            "app.services.exiftool_runner.ExifToolRunner.extract_metadata",
            side_effect=[pre_raw, post_raw],
        ),
        patch(
            "app.services.exiftool_runner.ExifToolRunner.clean_metadata",
            return_value=ExifToolCleanResult(
                version="13.64",
                cleaned_bytes=jpeg_bytes,
                stderr_messages=[],
            ),
        ),
    ):
        resp = client.post(
            "/api/v1/clean/image",
            files={"file": ("photo.jpg", jpeg_bytes, "image/jpeg")},
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["cleaning_status"] == "cleaned_verified"
    assert body["categories_remaining"] == []
    assert set(body["categories_removed"]) == {"exif", "gps", "iptc", "xmp"}
    assert body["verification"]["status"] == "verified_clean"
    assert body["verification"]["cleaned_total_tags"] == 15
    assert body["verification"]["cleaned_identifying_tag_count"] == 0
    assert len(body["verification"]["technical_tags_retained"]) == 15
    assert body["verification"]["remaining_identifying_tags"] == []


def test_clean_still_flags_file_comment_as_identifying_metadata(client: TestClient) -> None:
    """Ensure File:Comment (JPEG COM marker) is still caught if left after cleaning."""
    from app.services.exiftool_runner import ExifToolCleanResult

    jpeg_bytes = build_scannable_jpeg(include_exif=False)
    pre_raw = ExifToolRawResult(
        version="13.64",
        raw_metadata={"File:ImageWidth": 1, "File:ImageHeight": 1, "File:Comment": "Creator note"},
        stderr_messages=[],
    )
    post_raw = ExifToolRawResult(
        version="13.64",
        raw_metadata={"File:ImageWidth": 1, "File:ImageHeight": 1, "File:Comment": "Creator note"},
        stderr_messages=[],
    )

    with (
        patch(
            "app.services.exiftool_runner.ExifToolRunner.extract_metadata",
            side_effect=[pre_raw, post_raw],
        ),
        patch(
            "app.services.exiftool_runner.ExifToolRunner.clean_metadata",
            return_value=ExifToolCleanResult(
                version="13.64",
                cleaned_bytes=jpeg_bytes,
                stderr_messages=[],
            ),
        ),
    ):
        resp = client.post(
            "/api/v1/clean/image",
            files={"file": ("commented.jpg", jpeg_bytes, "image/jpeg")},
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["cleaning_status"] == "cleaned_partial"
    assert body["categories_remaining"] == ["comments_and_text"]
    assert body["verification"]["remaining_identifying_tags"] == ["File:Comment"]
