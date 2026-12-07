"""Comprehensive tests for Stage 9A Phase 2 PDF Metadata Inspection (POST /api/v1/inspect/pdf)."""

from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
import pikepdf
import pytest

from app.api.routes.inspect import inspect_pdf
from app.core.config import Settings
from app.main import create_app
from app.services.exiftool_runner import (
    ExifToolExecutionError,
    ExifToolTimeoutError,
    ExifToolUnavailableError,
)
from tests.fixtures_pdf import (
    build_metadata_rich_pdf,
    build_minimal_clean_pdf,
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


def test_inspect_pdf_route_registered_and_headers_present(client: TestClient) -> None:
    pdf_bytes = build_minimal_clean_pdf()
    response = client.post(
        "/api/v1/inspect/pdf",
        files={"file": ("clean.pdf", pdf_bytes, "application/pdf")},
    )
    assert response.status_code == 200
    assert response.headers.get("cache-control") == "no-store"
    assert response.headers.get("x-content-type-options") == "nosniff"
    body = response.json()
    assert body["file"]["filename"] == "clean.pdf"
    assert body["file"]["page_count"] == 1
    assert body["doc_info"]["status"] == "not_present"
    assert body["xmp"]["status"] == "not_present"
    assert body["embedded_files"]["status"] == "not_present"
    assert body["security"]["is_encrypted"] is False


def test_inspect_pdf_standard_custom_docinfo_catalog_xmp_and_extra_streams(
    client: TestClient,
) -> None:
    pdf_bytes = build_metadata_rich_pdf(
        include_custom_info=True,
        include_catalog_xmp=True,
        include_extra_streams=True,
        include_attachments=2,
    )
    response = client.post(
        "/api/v1/inspect/pdf",
        files={"file": ("rich_sample.pdf", pdf_bytes, "application/pdf")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["file"]["page_count"] == 1
    assert body["doc_info"]["status"] == "found"
    assert body["doc_info"]["title"] == "Forensic Sample Document"
    assert body["doc_info"]["author"] == "Alice Researcher"
    assert body["doc_info"]["keywords"] == ["pdf", "audit", "xmp"]
    assert body["doc_info"]["custom_properties"]["Department"] == "Digital Forensics Lab"
    assert body["doc_info"]["custom_properties"]["CaseReference"] == "CASE-9A-001"

    assert body["xmp"]["status"] == "found"
    assert body["xmp"]["present"] is True
    assert body["xmp"]["parsed_fields"]["dc:title"] == "Forensic Sample Document"
    assert body["xmp"]["parsed_fields"]["xmp:CreatorTool"] == "MRL Suite"

    assert body["embedded_files"]["status"] == "found"
    assert body["embedded_files"]["count"] == 2
    assert {f["filename"] for f in body["embedded_files"]["files"]} == {
        "attachment_1.txt",
        "attachment_2.txt",
    }

    assert body["counts"]["non_catalog_metadata_streams"] >= 1
    assert body["counts"]["piece_info_count"] >= 1
    assert len(body["metadata_streams"]) >= 2
    assert body["counts"]["identifying_tags"] > 0
    assert body["counts"]["technical_tags"] > 0


def test_inspect_pdf_password_protected_returns_honest_partial_state(
    client: TestClient,
) -> None:
    base_bytes = build_metadata_rich_pdf(include_catalog_xmp=False)
    with pikepdf.open(BytesIO(base_bytes)) as src:
        enc_buf = BytesIO()
        src.save(
            enc_buf,
            encryption=pikepdf.Encryption(owner="owner-pw", user="user-pw"),
        )
    response = client.post(
        "/api/v1/inspect/pdf",
        files={"file": ("locked.pdf", enc_buf.getvalue(), "application/pdf")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "partial"
    assert body["security"]["is_encrypted"] is True
    assert body["security"]["password_required_to_open"] is True
    assert body["doc_info"]["status"] == "locked_encrypted"
    assert body["xmp"]["status"] == "locked_encrypted"
    assert body["embedded_files"]["status"] == "locked_encrypted"


def test_inspect_pdf_signature_byterange_does_not_claim_trust(
    client: TestClient,
) -> None:
    pdf = pikepdf.Pdf.new()
    pdf.add_blank_page()
    sig_val = pdf.make_indirect(
        pikepdf.Dictionary(
            {
                "/Type": pikepdf.Name("/Sig"),
                "/Filter": pikepdf.Name("/Adobe.PPKLite"),
                "/SubFilter": pikepdf.Name("/adbe.pkcs7.detached"),
                "/ByteRange": pikepdf.Array([0, 100, 200, 150]),
            }
        )
    )
    sig_field = pdf.make_indirect(
        pikepdf.Dictionary(
            {
                "/FT": pikepdf.Name("/Sig"),
                "/T": pikepdf.String("ApproverSig"),
                "/V": sig_val,
            }
        )
    )
    pdf.Root["/AcroForm"] = pikepdf.Dictionary({"/Fields": pikepdf.Array([sig_field])})
    buf = BytesIO()
    pdf.save(buf)

    response = client.post(
        "/api/v1/inspect/pdf",
        files={"file": ("signed.pdf", buf.getvalue(), "application/pdf")},
    )
    assert response.status_code == 200
    body = response.json()
    sec = body["security"]
    assert sec["has_digital_signatures"] is True
    assert sec["signature_count"] == 1
    assert sec["signature_fields"] == ["ApproverSig"]
    assert len(sec["signatures"]) == 1
    assert sec["signatures"][0]["sub_filter"] == "adbe.pkcs7.detached"
    assert sec["signatures"][0]["byte_range"] == [0, 100, 200, 150]
    assert any("not verified" in w.lower() for w in body["warnings"])


def test_inspect_pdf_bounds_enforce_page_xmp_attachment_and_object_caps() -> None:
    large_xmp = (
        b'<?xpacket begin="" id="W5M0MpCehiHzreSzNTczkc9d"?>\n'
        b'<x:xmpmeta xmlns:x="adobe:ns:meta/">\n'
        b'<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">\n'
        b'<rdf:Description rdf:about="" xmlns:dc="http://purl.org/dc/elements/1.1/">\n'
        b"<dc:description>"
        + b"A" * 8192
        + b"</dc:description>\n</rdf:Description>\n</rdf:RDF>\n</x:xmpmeta>"
    )
    pdf = pikepdf.Pdf.new()
    for _ in range(5):
        pdf.add_blank_page()
    for idx in range(5):
        pdf.attachments[f"attachment_{idx + 1}.txt"] = f"payload {idx}".encode("utf-8")
    meta_stream = pdf.make_stream(large_xmp)
    meta_stream["/Type"] = pikepdf.Name("/Metadata")
    meta_stream["/Subtype"] = pikepdf.Name("/XML")
    pdf.Root["/Metadata"] = meta_stream
    out = BytesIO()
    pdf.save(out)
    multi_pdf = out.getvalue()

    tiny_settings = Settings(
        pdf_max_pages=2,
        pdf_max_xmp_bytes=4096,
        pdf_max_attachments_listed=2,
        pdf_max_objects_scanned=100,
        pdf_max_raw_tags=50,
    )
    client_bounded = TestClient(create_app(settings=tiny_settings))
    response = client_bounded.post(
        "/api/v1/inspect/pdf",
        files={"file": ("bounded.pdf", multi_pdf, "application/pdf")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "partial"
    assert body["file"]["page_count"] == 5
    assert body["file"]["page_count_exceeds_limit"] is True
    assert body["xmp"]["truncated"] is True
    assert body["embedded_files"]["count"] == 2
    assert body["embedded_files"]["truncated"] is True


def test_inspect_pdf_exiftool_failures_degrade_safely_without_leaking_paths(
    client: TestClient,
) -> None:
    pdf_bytes = build_metadata_rich_pdf(include_catalog_xmp=False)
    for err in (
        ExifToolUnavailableError(r"C:\secret\path\exiftool.exe missing"),
        ExifToolTimeoutError(15),
        ExifToolExecutionError(r"C:\Users\Temp\mrl_123\orig.pdf failed"),
    ):
        with patch(
            "app.services.pdf_inspector.ExifToolRunner.extract_metadata",
            side_effect=err,
        ):
            response = client.post(
                "/api/v1/inspect/pdf",
                files={"file": ("sample.pdf", pdf_bytes, "application/pdf")},
            )
            assert response.status_code == 200
            body = response.json()
            assert body["status"] == "partial"
            assert body["engine"]["status"] == "partial_warnings"
            assert body["doc_info"]["author"] == "Alice Researcher"
            joined = " ".join(body["warnings"])
            assert "C:\\" not in joined
            assert "orig.pdf" not in joined


def test_inspect_pdf_validation_errors_size_empty_malformed_and_close_upload(
    client: TestClient,
) -> None:
    r_empty = client.post(
        "/api/v1/inspect/pdf",
        files={"file": ("empty.pdf", b"", "application/pdf")},
    )
    assert r_empty.status_code == 400
    assert r_empty.json()["detail"]["code"] == "EMPTY_FILE"

    r_bad = client.post(
        "/api/v1/inspect/pdf",
        files={"file": ("corrupt.pdf", b"%PDF-1.7\ncorrupt_xref", "application/pdf")},
    )
    assert r_bad.status_code == 422
    assert r_bad.json()["detail"]["code"] == "MALFORMED_PDF"

    small_client = TestClient(create_app(settings=Settings(max_upload_size_bytes=128)))
    r_big = small_client.post(
        "/api/v1/inspect/pdf",
        files={"file": ("big.pdf", build_minimal_clean_pdf(), "application/pdf")},
    )
    assert r_big.status_code == 413
    assert r_big.json()["detail"]["code"] == "FILE_TOO_LARGE"

    # Verify UploadFile.close() is invoked even on error paths
    closed_flag = {"closed": False}

    class SpyUpload:
        filename = "bad.pdf"
        content_type = "application/pdf"
        _read_done = False

        async def read(self, size: int = -1) -> bytes:
            if not self._read_done:
                self._read_done = True
                return b""
            return b""

        async def close(self) -> None:
            closed_flag["closed"] = True

    import asyncio
    from fastapi import HTTPException, Response

    async def _call() -> None:
        with pytest.raises(HTTPException):
            await inspect_pdf(
                response=Response(),
                file=SpyUpload(),  # type: ignore[arg-type]
                settings=Settings(),
            )

    asyncio.run(_call())
    assert closed_flag["closed"] is True


def test_inspect_pdf_never_executes_launch_actions(
    client: TestClient, tmp_path: Path
) -> None:
    sentinel = tmp_path / "should_not_exist.txt"
    pdf = pikepdf.Pdf.new()
    pdf.add_blank_page()
    pdf.Root["/OpenAction"] = pikepdf.Dictionary(
        {
            "/S": pikepdf.Name("/Launch"),
            "/F": f"cmd.exe /c echo pwned > {sentinel}",
        }
    )
    buf = BytesIO()
    pdf.save(buf)

    response = client.post(
        "/api/v1/inspect/pdf",
        files={"file": ("launch.pdf", buf.getvalue(), "application/pdf")},
    )
    assert response.status_code == 200
    assert not sentinel.exists()
