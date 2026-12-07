"""Comprehensive tests for Stage 9A Phase 2 PDF Structural Forensics (POST /api/v1/forensics/pdf)."""

import asyncio
from io import BytesIO
from pathlib import Path

from fastapi import HTTPException, Response
from fastapi.testclient import TestClient
import pikepdf
import pytest

from app.api.routes.forensics import analyze_pdf
from app.core.config import Settings
from app.main import create_app
from tests.fixtures_pdf import (
    build_incremental_update_pdf,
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
            )
        )
    )


def test_forensics_pdf_clean_intact_structure_and_headers(client: TestClient) -> None:
    pdf_bytes = build_minimal_clean_pdf()
    response = client.post(
        "/api/v1/forensics/pdf",
        files={"file": ("intact.pdf", pdf_bytes, "application/pdf")},
    )
    assert response.status_code == 200
    assert response.headers.get("cache-control") == "no-store"
    assert response.headers.get("x-content-type-options") == "nosniff"
    body = response.json()
    assert body["status"] == "ok"
    assert body["structural_status"] == "intact"
    assert body["signature_analysis"]["eof_marker_count"] == 1
    assert body["signature_analysis"]["trailing_bytes_after_last_eof"] == 0
    assert body["topology"]["incremental_update_count"] == 0


def test_forensics_pdf_incremental_updates_and_non_malicious_framing(
    client: TestClient,
) -> None:
    inc_bytes = build_incremental_update_pdf()
    response = client.post(
        "/api/v1/forensics/pdf",
        files={"file": ("incremental.pdf", inc_bytes, "application/pdf")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["signature_analysis"]["eof_marker_count"] >= 2
    assert len(body["signature_analysis"]["startxref_offsets"]) >= 2
    assert body["topology"]["incremental_update_count"] >= 1
    finding_ids = {f["id"]: f for f in body["findings"]}
    assert "PDF_INCREMENTAL_UPDATES_DETECTED" in finding_ids
    inc_finding = finding_ids["PDF_INCREMENTAL_UPDATES_DETECTED"]
    assert inc_finding["severity"] == "info"
    assert inc_finding["certainty"] == "informational_observation"
    assert "do not imply tampering" in inc_finding["limitation_note"].lower()


def test_forensics_pdf_missing_eof_and_trailing_bytes(client: TestClient) -> None:
    clean_bytes = build_minimal_clean_pdf()

    # 1. Strip %%EOF -> confirmed structural error
    no_eof = clean_bytes.replace(b"%%EOF", b"     ")
    r1 = client.post(
        "/api/v1/forensics/pdf",
        files={"file": ("no_eof.pdf", no_eof, "application/pdf")},
    )
    assert r1.status_code == 200
    b1 = r1.json()
    assert b1["structural_status"] == "corrupted_or_truncated"
    assert b1["signature_analysis"]["eof_marker_count"] == 0
    assert any(f["id"] == "PDF_MISSING_EOF_MARKER" for f in b1["findings"])

    # 2. Trailing bytes appended after final %%EOF
    with_trailing = clean_bytes + b"EXTRA_TRAILING_BYTES"
    r2 = client.post(
        "/api/v1/forensics/pdf",
        files={"file": ("trailing.pdf", with_trailing, "application/pdf")},
    )
    assert r2.status_code == 200
    b2 = r2.json()
    assert b2["signature_analysis"]["trailing_bytes_after_last_eof"] > 0
    assert any(f["id"] == "PDF_TRAILING_BYTES_AFTER_EOF" for f in b2["findings"])


def test_forensics_pdf_invalid_startxref_and_malformed_body(client: TestClient) -> None:
    bad_startxref = (
        b"%PDF-1.7\n"
        b"1 0 obj\n<< /Type /Catalog >>\nendobj\n"
        b"startxref\n999999999\n%%EOF\n"
    )
    response = client.post(
        "/api/v1/forensics/pdf",
        files={"file": ("bad_xref.pdf", bad_startxref, "application/pdf")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["structural_status"] == "corrupted_or_truncated"
    finding_ids = {f["id"] for f in body["findings"]}
    assert "PDF_INVALID_STARTXREF_OFFSET" in finding_ids
    assert "PDF_STRUCTURAL_PARSE_ERROR" in finding_ids


def test_forensics_pdf_password_locked_vs_signature_and_active_content(
    client: TestClient, tmp_path: Path
) -> None:
    # 1. Password locked PDF -> encrypted_locked, not corrupted
    base_bytes = build_minimal_clean_pdf()
    with pikepdf.open(BytesIO(base_bytes)) as src:
        enc_buf = BytesIO()
        src.save(
            enc_buf,
            encryption=pikepdf.Encryption(owner="owner", user="secret"),
        )
    r_enc = client.post(
        "/api/v1/forensics/pdf",
        files={"file": ("locked.pdf", enc_buf.getvalue(), "application/pdf")},
    )
    assert r_enc.status_code == 200
    b_enc = r_enc.json()
    assert b_enc["status"] == "partial"
    assert b_enc["structural_status"] == "encrypted_locked"
    assert b_enc["indicators"]["password_required_to_open"] is True
    assert any(f["id"] == "PDF_ENCRYPTED_PASSWORD_REQUIRED" for f in b_enc["findings"])

    # 2. Signatures + ByteRange gap + JS/OpenAction/AA/Launch/URI + DocInfo vs XMP mismatch
    sentinel = tmp_path / "never_created.txt"
    pdf = pikepdf.Pdf.new()
    page = pdf.add_blank_page()
    pdf.docinfo["/Producer"] = "Tool A"
    pdf.docinfo["/CreationDate"] = "D:20250101000000Z"

    conflict_xmp = (
        b'<x:xmpmeta xmlns:x="adobe:ns:meta/">'
        b'<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
        b'<rdf:Description rdf:about="" '
        b'xmlns:pdf="http://ns.adobe.com/pdf/1.3/" '
        b'xmlns:xmp="http://ns.adobe.com/xap/1.0/" '
        b'pdf:Producer="Different Tool B" '
        b'xmp:CreateDate="2026-12-01T12:00:00Z"/>'
        b"</rdf:RDF></x:xmpmeta>"
    )
    meta_stream = pdf.make_stream(conflict_xmp)
    meta_stream["/Type"] = pikepdf.Name("/Metadata")
    meta_stream["/Subtype"] = pikepdf.Name("/XML")
    pdf.Root["/Metadata"] = meta_stream

    page_meta = pdf.make_stream(b"<x:xmpmeta xmlns:x='adobe:ns:meta/'/>")
    page_meta["/Type"] = pikepdf.Name("/Metadata")
    page["/Metadata"] = page_meta
    page["/PieceInfo"] = pikepdf.Dictionary({"/App": pikepdf.Dictionary({"/K": "V"})})

    pdf.Root["/OpenAction"] = pikepdf.Dictionary(
        {"/S": pikepdf.Name("/JavaScript"), "/JS": pikepdf.String("app.alert(1);")}
    )
    pdf.Root["/AA"] = pikepdf.Dictionary(
        {
            "/WC": pikepdf.Dictionary(
                {"/S": pikepdf.Name("/Launch"), "/F": f"calc.exe {sentinel}"}
            )
        }
    )
    page["/Annots"] = pikepdf.Array(
        [
            pikepdf.Dictionary(
                {
                    "/Subtype": pikepdf.Name("/Link"),
                    "/A": pikepdf.Dictionary(
                        {"/S": pikepdf.Name("/URI"), "/URI": "http://127.0.0.1:9/no_fetch"}
                    ),
                }
            )
        ]
    )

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
                "/T": pikepdf.String("SigField1"),
                "/V": sig_val,
            }
        )
    )
    pdf.Root["/AcroForm"] = pikepdf.Dictionary({"/Fields": pikepdf.Array([sig_field])})
    pdf.attachments["doc.txt"] = b"attached payload"

    out = BytesIO()
    pdf.save(out)
    r_risk = client.post(
        "/api/v1/forensics/pdf",
        files={"file": ("risk.pdf", out.getvalue(), "application/pdf")},
    )
    assert r_risk.status_code == 200
    assert not sentinel.exists()
    br = r_risk.json()
    ids = {f["id"]: f for f in br["findings"]}
    assert "PDF_SIGNATURE_FIELDS_DETECTED" in ids
    assert "PDF_SIGNATURE_BYTERANGE_GAP" in ids
    assert "PDF_JAVASCRIPT_KEYS_PRESENT" in ids
    assert "PDF_OPEN_ACTION_PRESENT" in ids
    assert "PDF_ADDITIONAL_ACTIONS_PRESENT" in ids
    assert "PDF_LAUNCH_ACTION_PRESENT" in ids
    assert "PDF_URI_ACTION_PRESENT" in ids
    assert "PDF_DOCINFO_XMP_CREATION_DATE_MISMATCH" in ids
    assert "PDF_DOCINFO_XMP_PRODUCER_CONFLICT" in ids
    assert "PDF_NON_CATALOG_METADATA_STREAMS" in ids
    assert "PDF_PIECE_INFO_PRESENT" in ids
    assert "PDF_EMBEDDED_FILES_DETECTED" in ids

    # Honest framing assertions: never claim JS proves malice or ByteRange validates crypto
    js_finding = ids["PDF_JAVASCRIPT_KEYS_PRESENT"]
    assert "does not prove malicious intent" in js_finding["limitation_note"].lower()
    sig_finding = ids["PDF_SIGNATURE_FIELDS_DETECTED"]
    assert "does not verify" in sig_finding["limitation_note"].lower()


def test_forensics_pdf_bounds_upload_errors_and_stream_cleanup() -> None:
    empty_client = TestClient(create_app(settings=Settings()))
    assert empty_client.post(
        "/api/v1/forensics/pdf",
        files={"file": ("empty.pdf", b"", "application/pdf")},
    ).status_code == 400

    assert empty_client.post(
        "/api/v1/forensics/pdf",
        files={"file": ("not_pdf.jpg", b"\xff\xd8\xff\xe0jpeg", "image/jpeg")},
    ).status_code == 415

    capped_client = TestClient(
        create_app(
            settings=Settings(
                max_upload_size_bytes=512,
            )
        )
    )
    assert capped_client.post(
        "/api/v1/forensics/pdf",
        files={"file": ("big.pdf", build_minimal_clean_pdf(), "application/pdf")},
    ).status_code == 413

    # Object scan bound triggers PDF_ANALYSIS_BOUNDED cleanly
    many_pages = build_minimal_clean_pdf(pages=60)
    bound_client = TestClient(
        create_app(settings=Settings(pdf_max_objects_scanned=100))
    )
    r_bounded = bound_client.post(
        "/api/v1/forensics/pdf",
        files={"file": ("many.pdf", many_pages, "application/pdf")},
    )
    assert r_bounded.status_code == 200
    assert r_bounded.json()["topology"]["scan_truncated"] is True
    assert any(f["id"] == "PDF_ANALYSIS_BOUNDED" for f in r_bounded.json()["findings"])

    # Verify UploadFile.close() is invoked on error paths
    closed_flag = {"closed": False}

    class SpyUpload:
        filename = "bad.pdf"
        content_type = "application/pdf"
        _done = False

        async def read(self, size: int = -1) -> bytes:
            if not self._done:
                self._done = True
                return b"not-a-pdf"
            return b""

        async def close(self) -> None:
            closed_flag["closed"] = True

    async def _run() -> None:
        with pytest.raises(HTTPException):
            await analyze_pdf(
                response=Response(),
                file=SpyUpload(),  # type: ignore[arg-type]
                settings=Settings(),
            )

    asyncio.run(_run())
    assert closed_flag["closed"] is True
    assert bound_client.get("/api/v1/health").status_code == 200
