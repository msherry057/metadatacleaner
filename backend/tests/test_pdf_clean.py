"""Comprehensive tests for Stage 9A Phase 3 PDF Metadata Cleaning (POST /api/v1/clean/pdf)."""

import asyncio
import hashlib
from io import BytesIO
from unittest.mock import patch

from fastapi import HTTPException, Response
from fastapi.testclient import TestClient
import pikepdf
import pytest

from app.api.routes.clean import clean_pdf
from app.core.config import Settings
from app.main import create_app
from app.services.cleaned_file_store import CleanedFileStore, get_cleaned_file_store
from tests.fixtures_pdf import (
    build_incremental_update_pdf,
    build_metadata_rich_pdf,
    build_minimal_clean_pdf,
)


@pytest.fixture
def isolated_store() -> CleanedFileStore:
    return CleanedFileStore(ttl_seconds=60, max_items=8, max_total_bytes=10 * 1024 * 1024)


@pytest.fixture
def client(isolated_store: CleanedFileStore) -> TestClient:
    app = create_app(
        settings=Settings(
            environment="development",
            max_upload_size_bytes=25 * 1024 * 1024,
        )
    )
    app.dependency_overrides[get_cleaned_file_store] = lambda: isolated_store
    return TestClient(app)


def test_clean_pdf_removes_docinfo_xmp_extra_streams_pieceinfo_and_preserves_attachments(
    client: TestClient,
) -> None:
    orig_bytes = build_metadata_rich_pdf(
        include_custom_info=True,
        include_catalog_xmp=True,
        include_extra_streams=True,
        include_attachments=2,
    )
    orig_snapshot = bytes(orig_bytes)

    # Confirm ExifTool clean_metadata is NEVER called for PDF cleaning.
    with patch(
        "app.services.exiftool_runner.ExifToolRunner.clean_metadata",
        side_effect=AssertionError("ExifTool clean_metadata must not be used for PDFs"),
    ):
        response = client.post(
            "/api/v1/clean/pdf",
            files={"file": ("report_evidence.pdf", orig_bytes, "application/pdf")},
        )

    assert orig_bytes == orig_snapshot
    assert response.status_code == 200
    assert response.headers.get("cache-control") == "no-store"
    assert response.headers.get("x-content-type-options") == "nosniff"

    body = response.json()
    assert body["original_filename"] == "report_evidence.pdf"
    assert body["cleaned_filename"] == "report_evidence_cleaned.pdf"
    assert body["original_sha256"] == hashlib.sha256(orig_snapshot).hexdigest()
    assert body["cleaning_status"] == "cleaned_partial"
    assert body["options_applied"]["rebuilt_non_incremental"] is True
    assert body["options_applied"]["embedded_files_removed"] is False
    assert body["verification"]["verified"] is False
    assert body["verification"]["status"] == "partially_verified"
    assert (
        "preserved_embedded_attachments_uninspected"
        in body["verification"]["unverified_checks"]
    )
    assert body["verification"]["page_count_preserved"] is True
    assert body["verification"]["original_page_count"] == 1
    assert body["verification"]["cleaned_page_count"] == 1
    assert body["verification"]["original_attachment_count"] == 2
    assert body["verification"]["cleaned_attachment_count"] == 2
    assert body["verification"]["original_non_catalog_metadata_streams"] >= 1
    assert body["verification"]["cleaned_non_catalog_metadata_streams"] == 0
    assert body["verification"]["original_piece_info_count"] >= 1
    assert body["verification"]["cleaned_piece_info_count"] == 0
    assert body["verification"]["non_incremental_verified"] is True

    # Download via existing endpoint & inspect rebuilt bytes
    dl_res = client.get(body["download"]["download_url"])
    assert dl_res.status_code == 200
    assert dl_res.headers.get("content-type") == "application/pdf"
    assert dl_res.headers.get("cache-control") == "no-store"
    assert "attachment" in (dl_res.headers.get("content-disposition") or "")
    cleaned_bytes = dl_res.content
    assert hashlib.sha256(cleaned_bytes).hexdigest() == body["cleaned_sha256"]
    assert cleaned_bytes.count(b"%%EOF") == 1
    assert b"Alice Researcher" not in cleaned_bytes

    inspect_after = client.post(
        "/api/v1/inspect/pdf",
        files={"file": ("cleaned.pdf", cleaned_bytes, "application/pdf")},
    )
    assert inspect_after.status_code == 200
    after_body = inspect_after.json()
    assert after_body["doc_info"]["status"] == "not_present"
    assert after_body["xmp"]["present"] is False
    assert after_body["embedded_files"]["count"] == 2
    assert after_body["counts"]["non_catalog_metadata_streams"] == 0
    assert after_body["counts"]["piece_info_count"] == 0


def test_clean_pdf_incremental_history_purged_and_attachments_removed_when_requested(
    client: TestClient,
) -> None:
    inc_bytes = build_incremental_update_pdf()
    assert inc_bytes.count(b"%%EOF") >= 2

    r_inc = client.post(
        "/api/v1/clean/pdf",
        files={"file": ("inc.pdf", inc_bytes, "application/pdf")},
    )
    assert r_inc.status_code == 200
    dl_inc = client.get(r_inc.json()["download"]["download_url"]).content
    assert dl_inc.count(b"%%EOF") == 1
    assert b"Alice Researcher" not in dl_inc
    assert b"Updated Author Revision 2" not in dl_inc

    with_attachments = build_metadata_rich_pdf(include_attachments=2)
    r_strip_att = client.post(
        "/api/v1/clean/pdf",
        files={"file": ("att.pdf", with_attachments, "application/pdf")},
        data={"remove_attachments": "true"},
    )
    assert r_strip_att.status_code == 200
    b_att = r_strip_att.json()
    assert b_att["options_applied"]["embedded_files_removed"] is True
    assert b_att["verification"]["original_attachment_count"] == 2
    assert b_att["verification"]["cleaned_attachment_count"] == 0
    assert b_att["verification"]["status"] == "verified"

    dl_att = client.get(b_att["download"]["download_url"]).content
    with pikepdf.open(BytesIO(dl_att)) as p_clean:
        assert len(list(p_clean.attachments.keys())) == 0

    # Selective preservation: keep DocInfo while removing Catalog XMP
    both_bytes = build_metadata_rich_pdf(include_catalog_xmp=True, include_attachments=0)
    r_sel = client.post(
        "/api/v1/clean/pdf",
        files={"file": ("sel.pdf", both_bytes, "application/pdf")},
        data={"remove_doc_info": "false", "remove_xmp": "true"},
    )
    assert r_sel.status_code == 200
    b_sel = r_sel.json()
    assert b_sel["options_applied"]["doc_info_cleared"] is False
    assert b_sel["options_applied"]["catalog_xmp_cleared"] is True
    assert b_sel["verification"]["status"] == "verified"
    dl_sel = client.get(b_sel["download"]["download_url"]).content
    insp_sel = client.post(
        "/api/v1/inspect/pdf",
        files={"file": ("sel_clean.pdf", dl_sel, "application/pdf")},
    ).json()
    assert insp_sel["doc_info"]["status"] == "found"
    assert insp_sel["doc_info"]["author"] == "Alice Researcher"
    assert insp_sel["xmp"]["present"] is False


def test_clean_pdf_rejects_encrypted_pdfs_cleanly(client: TestClient) -> None:
    base = build_minimal_clean_pdf()
    with pikepdf.open(BytesIO(base)) as src:
        enc_user = BytesIO()
        src.save(enc_user, encryption=pikepdf.Encryption(owner="o", user="u"))
        enc_owner = BytesIO()
        src.save(enc_owner, encryption=pikepdf.Encryption(owner="o", user=""))

    r_user = client.post(
        "/api/v1/clean/pdf",
        files={"file": ("user_locked.pdf", enc_user.getvalue(), "application/pdf")},
    )
    assert r_user.status_code == 422
    assert r_user.json()["detail"]["code"] == "PDF_ENCRYPTED_PASSWORD_REQUIRED"

    r_owner = client.post(
        "/api/v1/clean/pdf",
        files={"file": ("owner_locked.pdf", enc_owner.getvalue(), "application/pdf")},
    )
    assert r_owner.status_code == 422
    assert r_owner.json()["detail"]["code"] == "PDF_ENCRYPTED_CLEANING_UNSUPPORTED"


def test_clean_pdf_requires_acknowledgment_for_signed_pdfs(
    client: TestClient,
) -> None:
    pdf = pikepdf.Pdf.new()
    pdf.add_blank_page()
    pdf.docinfo["/Author"] = "Signed Author"
    sig_val = pdf.make_indirect(
        pikepdf.Dictionary(
            {
                "/Type": pikepdf.Name("/Sig"),
                "/Filter": pikepdf.Name("/Adobe.PPKLite"),
                "/SubFilter": pikepdf.Name("/adbe.pkcs7.detached"),
                "/ByteRange": pikepdf.Array([0, 50, 100, 50]),
            }
        )
    )
    sig_field = pdf.make_indirect(
        pikepdf.Dictionary(
            {
                "/FT": pikepdf.Name("/Sig"),
                "/T": pikepdf.String("Sig1"),
                "/V": sig_val,
            }
        )
    )
    pdf.Root["/AcroForm"] = pikepdf.Dictionary({"/Fields": pikepdf.Array([sig_field])})
    buf = BytesIO()
    pdf.save(buf)
    signed_bytes = buf.getvalue()

    # Blocked without acknowledgment
    r_blocked = client.post(
        "/api/v1/clean/pdf",
        files={"file": ("signed.pdf", signed_bytes, "application/pdf")},
    )
    assert r_blocked.status_code == 422
    assert r_blocked.json()["detail"]["code"] == "PDF_SIGNED_REQUIRES_ACKNOWLEDGMENT"

    # Proceeds when acknowledge_signature_invalidation=true and reports impact explicitly
    r_ok = client.post(
        "/api/v1/clean/pdf",
        files={"file": ("signed.pdf", signed_bytes, "application/pdf")},
        data={"acknowledge_signature_invalidation": "true"},
    )
    assert r_ok.status_code == 200
    body = r_ok.json()
    assert body["signature_impact"]["had_signatures"] is True
    assert body["signature_impact"]["signature_count_before"] == 1
    assert body["signature_impact"]["acknowledged_invalidation"] is True
    assert body["signature_impact"]["signatures_stripped_or_invalidated"] is True
    assert "invalidated" in body["signature_impact"]["note"].lower()
    assert body["verification"]["status"] == "verified"


def test_clean_pdf_resource_limits_report_partially_verified() -> None:
    many_pages = build_minimal_clean_pdf(pages=60)
    app = create_app(settings=Settings(pdf_max_objects_scanned=100))
    app.dependency_overrides[get_cleaned_file_store] = lambda: CleanedFileStore()
    c = TestClient(app)

    res = c.post(
        "/api/v1/clean/pdf",
        files={"file": ("many.pdf", many_pages, "application/pdf")},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["cleaning_status"] == "cleaned_partial"
    assert body["verification"]["status"] == "partially_verified"
    assert body["verification"]["verified"] is False
    assert len(body["verification"]["unverified_checks"]) > 0


def test_clean_pdf_store_ttl_expiration_and_validation_errors_close_stream(
    client: TestClient,
) -> None:
    assert client.post(
        "/api/v1/clean/pdf",
        files={"file": ("empty.pdf", b"", "application/pdf")},
    ).status_code == 400

    assert client.post(
        "/api/v1/clean/pdf",
        files={"file": ("bad.pdf", b"%PDF-1.7\ncorrupt_body", "application/pdf")},
    ).status_code == 422

    small_app = create_app(settings=Settings(max_upload_size_bytes=128))
    small_client = TestClient(small_app)
    assert small_client.post(
        "/api/v1/clean/pdf",
        files={"file": ("big.pdf", build_minimal_clean_pdf(), "application/pdf")},
    ).status_code == 413

    # Short TTL expiration check in store
    expiring_store = CleanedFileStore(ttl_seconds=0)
    exp_app = create_app(settings=Settings(cleaned_download_ttl_seconds=0))
    exp_app.dependency_overrides[get_cleaned_file_store] = lambda: expiring_store
    exp_client = TestClient(exp_app)
    res = exp_client.post(
        "/api/v1/clean/pdf",
        files={"file": ("sample.pdf", build_minimal_clean_pdf(), "application/pdf")},
    )
    assert res.status_code == 200
    dl_expired = exp_client.get(res.json()["download"]["download_url"])
    assert dl_expired.status_code == 404

    closed_flag = {"closed": False}

    class SpyUpload:
        filename = "bad.pdf"
        content_type = "application/pdf"
        _sent = False

        async def read(self, size: int = -1) -> bytes:
            if not self._sent:
                self._sent = True
                return b""
            return b""

        async def close(self) -> None:
            closed_flag["closed"] = True

    async def _run() -> None:
        with pytest.raises(HTTPException):
            await clean_pdf(
                response=Response(),
                file=SpyUpload(),  # type: ignore[arg-type]
                settings=Settings(),
                store=expiring_store,
            )

    asyncio.run(_run())
    assert closed_flag["closed"] is True


def test_clean_pdf_download_supports_binary_default_and_base64_json_envelope(
    client: TestClient,
) -> None:
    """Verify binary download default stays intact while encoding=base64 returns a matching JSON envelope."""
    import base64

    pdf_bytes = build_metadata_rich_pdf()
    res = client.post(
        "/api/v1/clean/pdf",
        files={"file": ("quarterly brief.pdf", pdf_bytes, "application/pdf")},
    )
    assert res.status_code == 200
    cleaned_meta = res.json()
    dl_url = cleaned_meta["download"]["download_url"]
    expected_filename = cleaned_meta["download"]["filename"]
    expected_sha256 = cleaned_meta["cleaned_sha256"]

    bin_resp = client.get(dl_url)
    assert bin_resp.status_code == 200
    assert bin_resp.headers["content-type"].startswith("application/pdf")
    assert "attachment;" in bin_resp.headers["content-disposition"]
    assert bin_resp.headers.get("cache-control") == "no-store"
    assert bin_resp.headers.get("x-content-type-options") == "nosniff"
    assert bin_resp.content.startswith(b"%PDF-")
    assert hashlib.sha256(bin_resp.content).hexdigest() == expected_sha256

    b64_resp = client.get(f"{dl_url}?encoding=base64")
    assert b64_resp.status_code == 200
    assert b64_resp.headers["content-type"].startswith("application/json")
    assert b64_resp.headers.get("cache-control") == "no-store"
    assert b64_resp.headers.get("x-content-type-options") == "nosniff"
    envelope = b64_resp.json()
    assert envelope["filename"] == expected_filename
    assert envelope["media_type"] == "application/pdf"
    decoded = base64.b64decode(envelope["content_base64"], validate=True)
    assert decoded == bin_resp.content
    assert hashlib.sha256(decoded).hexdigest() == expected_sha256

    bad_enc = client.get(f"{dl_url}?encoding=hex")
    assert bad_enc.status_code == 422

    missing = client.get("/api/v1/clean/download/nonexistent-token?encoding=base64")
    assert missing.status_code == 404
    assert missing.json()["detail"]["code"] == "CLEANED_FILE_NOT_FOUND"
