"""Comprehensive tests for Stage 9A Phase 3 PDF Comparison (POST /api/v1/compare/pdfs)."""

import asyncio
from io import BytesIO

from fastapi import HTTPException, Response
from fastapi.testclient import TestClient
import pikepdf
import pytest

from app.api.routes.compare import compare_pdfs
from app.core.config import Settings
from app.main import create_app
from tests.fixtures_pdf import build_metadata_rich_pdf, build_minimal_clean_pdf


@pytest.fixture
def client() -> TestClient:
    return TestClient(
        create_app(
            settings=Settings(
                environment="development",
                max_upload_size_bytes=25 * 1024 * 1024,
            )
        )
    )


def test_compare_pdfs_binary_identical(client: TestClient) -> None:
    pdf_bytes = build_metadata_rich_pdf()
    response = client.post(
        "/api/v1/compare/pdfs",
        files=[
            ("file_a", ("a.pdf", pdf_bytes, "application/pdf")),
            ("file_b", ("b.pdf", pdf_bytes, "application/pdf")),
        ],
    )
    assert response.status_code == 200
    assert response.headers.get("cache-control") == "no-store"
    assert response.headers.get("x-content-type-options") == "nosniff"
    body = response.json()
    assert body["verdict"] == "binary_identical"
    assert body["binary"]["binary_equal"] is True
    assert body["binary"]["sha256_match"] is True
    assert body["summary"]["difference_count"] == 0
    assert body["summary"]["identical_count"] > 0


def test_compare_pdfs_docinfo_xmp_streams_attachments_and_page_diffs(
    client: TestClient,
) -> None:
    pdf_a = build_metadata_rich_pdf(
        include_custom_info=True,
        include_catalog_xmp=True,
        include_extra_streams=True,
        include_attachments=1,
    )

    # Build distinct PDF B (2 pages, modified Author, no extra stream, different attachment)
    p_b = pikepdf.Pdf.new()
    p_b.add_blank_page()
    p_b.add_blank_page()
    p_b.docinfo["/Title"] = "Forensic Sample Document"
    p_b.docinfo["/Author"] = "Bob Reviewer"
    p_b.docinfo["/NewCustomKey"] = "AddedInB"
    p_b.attachments["other_file.txt"] = b"different attachment"
    buf_b = BytesIO()
    p_b.save(buf_b)
    pdf_b = buf_b.getvalue()

    response = client.post(
        "/api/v1/compare/pdfs",
        files=[
            ("file_a", ("a.pdf", pdf_a, "application/pdf")),
            ("file_b", ("b.pdf", pdf_b, "application/pdf")),
        ],
    )
    assert response.status_code == 200
    body = response.json()
    assert body["verdict"] == "different_files_different_structure"
    assert body["binary"]["binary_equal"] is False
    assert body["binary"]["sha256_match"] is False

    props = {p["key"]: p for p in body["document_properties"]}
    assert props["page_count"]["value_a"] == 1
    assert props["page_count"]["value_b"] == 2
    assert props["page_count"]["status"] == "changed"
    assert props["has_xmp"]["value_a"] is True
    assert props["has_xmp"]["value_b"] is False

    diff = body["metadata_diff"]
    changed_q = {e["qualified_name"]: e for e in diff["changed"]}
    removed_q = {e["qualified_name"]: e for e in diff["removed"]}
    added_q = {e["qualified_name"]: e for e in diff["added"]}

    assert changed_q["DocInfo:Author"]["value_a"] == "Alice Researcher"
    assert changed_q["DocInfo:Author"]["value_b"] == "Bob Reviewer"
    assert "DocInfo:NewCustomKey" in added_q
    assert "DocInfo:Department" in removed_q
    assert "MetadataStreams:NonCatalogStream_1" in removed_q or "PDF:NonCatalogMetadataStreams" in changed_q
    assert body["summary"]["difference_count"] > 0
    assert body["summary"]["identifying_differences_count"] > 0


def test_compare_pdfs_distinguishes_missing_key_vs_empty_string_and_same_metadata_diff_bytes(
    client: TestClient,
) -> None:
    p1 = pikepdf.Pdf.new()
    p1.add_blank_page()
    if "/Info" in p1.trailer:
        del p1.trailer["/Info"]
    b1 = BytesIO()
    p1.save(b1)

    p2 = pikepdf.Pdf.new()
    p2.add_blank_page()
    # Explicit empty string Subject key in /Info
    p2.docinfo["/Subject"] = ""
    b2 = BytesIO()
    p2.save(b2)

    res = client.post(
        "/api/v1/compare/pdfs",
        files=[
            ("file_a", ("missing.pdf", b1.getvalue(), "application/pdf")),
            ("file_b", ("empty_str.pdf", b2.getvalue(), "application/pdf")),
        ],
    )
    assert res.status_code == 200
    body = res.json()
    added_q = {e["qualified_name"]: e for e in body["metadata_diff"]["added"]}
    assert "DocInfo:Subject" in added_q
    assert added_q["DocInfo:Subject"]["value_a"] is None
    assert added_q["DocInfo:Subject"]["value_b"] == ""

    # Clean PDF vs resaved copy (different SHA-256 due to trailer /ID, identical metadata)
    clean_a = build_minimal_clean_pdf()
    with pikepdf.open(BytesIO(clean_a)) as reopened:
        b_copy = BytesIO()
        reopened.save(b_copy)
    clean_b = b_copy.getvalue()
    assert clean_a != clean_b

    res_same_meta = client.post(
        "/api/v1/compare/pdfs",
        files=[
            ("file_a", ("clean_a.pdf", clean_a, "application/pdf")),
            ("file_b", ("clean_b.pdf", clean_b, "application/pdf")),
        ],
    )
    assert res_same_meta.status_code == 200
    sm_body = res_same_meta.json()
    assert sm_body["binary"]["sha256_match"] is False
    assert sm_body["verdict"] == "different_files_matching_structure"
    assert any("does not prove visible page contents are identical" in lim.lower() for lim in sm_body["limitations"])

    # Duplicate qualified_name metadata entries (e.g., two attachments -> EmbeddedFiles:Attachment_1, 2 or identical XMP/custom occurrence indexing)
    p_dup_a = build_metadata_rich_pdf(include_attachments=2, include_catalog_xmp=False)
    p_dup_b = build_metadata_rich_pdf(include_attachments=3, include_catalog_xmp=False)
    r_dup = client.post(
        "/api/v1/compare/pdfs",
        files=[
            ("file_a", ("dup_a.pdf", p_dup_a, "application/pdf")),
            ("file_b", ("dup_b.pdf", p_dup_b, "application/pdf")),
        ],
    )
    assert r_dup.status_code == 200
    assert any(
        e["qualified_name"] == "EmbeddedFiles:Attachment_3"
        for e in r_dup.json()["metadata_diff"]["added"]
    )


def test_compare_pdfs_encrypted_malformed_limits_and_stream_cleanup(
    client: TestClient,
) -> None:
    clean = build_minimal_clean_pdf()
    with pikepdf.open(BytesIO(clean)) as src:
        enc_buf = BytesIO()
        src.save(enc_buf, encryption=pikepdf.Encryption(owner="o", user="secret"))

    # Encrypted vs normal succeeds partially with honest warning
    r_enc = client.post(
        "/api/v1/compare/pdfs",
        files=[
            ("file_a", ("clean.pdf", clean, "application/pdf")),
            ("file_b", ("locked.pdf", enc_buf.getvalue(), "application/pdf")),
        ],
    )
    assert r_enc.status_code == 200
    assert r_enc.json()["status"] == "partial"
    assert r_enc.json()["file_b"]["security"]["password_required_to_open"] is True

    # Malformed side B attributes field='file_b'
    r_bad = client.post(
        "/api/v1/compare/pdfs",
        files=[
            ("file_a", ("clean.pdf", clean, "application/pdf")),
            ("file_b", ("corrupt.pdf", b"%PDF-1.7\nbad", "application/pdf")),
        ],
    )
    assert r_bad.status_code == 422
    assert r_bad.json()["detail"]["code"] == "MALFORMED_PDF"
    assert r_bad.json()["detail"]["details"]["field"] == "file_b"

    # Oversized limit attributes failing side cleanly
    small_client = TestClient(create_app(settings=Settings(max_upload_size_bytes=128)))
    r_big = small_client.post(
        "/api/v1/compare/pdfs",
        files=[
            ("file_a", ("big.pdf", clean, "application/pdf")),
            ("file_b", ("other.pdf", clean, "application/pdf")),
        ],
    )
    assert r_big.status_code == 413
    assert r_big.json()["detail"]["details"]["field"] == "file_a"

    closed = {"a": False, "b": False}

    class SpyUpload:
        def __init__(self, key: str) -> None:
            self.key = key
            self.filename = f"{key}.pdf"
            self.content_type = "application/pdf"
            self._sent = False

        async def read(self, size: int = -1) -> bytes:
            if not self._sent:
                self._sent = True
                return b""
            return b""

        async def close(self) -> None:
            closed[self.key] = True

    async def _run() -> None:
        with pytest.raises(HTTPException):
            await compare_pdfs(
                response=Response(),
                file_a=SpyUpload("a"),  # type: ignore[arg-type]
                file_b=SpyUpload("b"),  # type: ignore[arg-type]
                settings=Settings(),
            )

    asyncio.run(_run())
    assert closed == {"a": True, "b": True}
