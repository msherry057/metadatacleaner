"""Automated tests for Stage 8 PDF, JSON, and CSV reports export (POST /api/v1/reports/export)."""

import csv
import hashlib
import io
import json
from unittest.mock import patch

from fastapi.testclient import TestClient
import pikepdf
import pytest

from app.core.config import Settings
from app.main import create_app
from app.services.exiftool_runner import ExifToolRawResult, ExifToolRunner
from tests.fixtures import build_minimal_png, build_scannable_jpeg
from tests.fixtures_pdf import build_metadata_rich_pdf
from tests.test_provenance import _build_test_pki, _sign_jpeg_fixture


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


def _generate_live_module_responses(client: TestClient) -> dict:
    """Produce authentic inspection, cleaning, comparison, provenance, and forensics responses."""
    jpeg_orig = build_scannable_jpeg(
        make="Canon",
        model="EOS R5",
        iso=400,
        include_exif=True,
        include_gps=True,
        include_icc=True,
    )

    insp_resp = client.post(
        "/api/v1/inspect/image",
        files={"file": ("evidence_shot.jpg", jpeg_orig, "image/jpeg")},
    )
    assert insp_resp.status_code == 200
    inspection = insp_resp.json()

    clean_resp = client.post(
        "/api/v1/clean/image",
        files={"file": ("evidence_shot.jpg", jpeg_orig, "image/jpeg")},
    )
    assert clean_resp.status_code == 200
    cleaning = clean_resp.json()

    cleaned_bytes = client.get(cleaning["download"]["download_url"]).content

    cmp_resp = client.post(
        "/api/v1/compare/images",
        files={
            "file_a": ("evidence_shot.jpg", jpeg_orig, "image/jpeg"),
            "file_b": ("evidence_shot_cleaned.jpg", cleaned_bytes, "image/jpeg"),
        },
    )
    assert cmp_resp.status_code == 200
    comparison = cmp_resp.json()

    _, chain, key = _build_test_pki()
    c2pa_jpeg = _sign_jpeg_fixture(
        build_scannable_jpeg(include_exif=False),
        chain_pem=chain,
        leaf_key=key,
        manifest_def={
            "claim_generator_info": [{"name": "MRL Reporter", "version": "1.0"}],
            "title": "signed_shot.jpg",
            "assertions": [
                {
                    "label": "c2pa.actions",
                    "data": {
                        "actions": [
                            {
                                "action": "c2pa.created",
                                "digitalSourceType": "http://cv.iptc.org/newscodes/digitalsourcetype/digitalCapture",
                            }
                        ]
                    },
                }
            ],
        },
    )
    prov_resp = client.post(
        "/api/v1/provenance/inspect",
        files={"file": ("signed_shot.jpg", c2pa_jpeg, "image/jpeg")},
    )
    assert prov_resp.status_code == 200
    provenance = prov_resp.json()

    foren_resp = client.post(
        "/api/v1/forensics/analyze",
        files={"file": ("evidence_shot.jpg", jpeg_orig, "image/jpeg")},
    )
    assert foren_resp.status_code == 200
    forensics = foren_resp.json()

    return {
        "sha256": hashlib.sha256(jpeg_orig).hexdigest(),
        "inspection": inspection,
        "cleaning": cleaning,
        "comparison": comparison,
        "provenance": provenance,
        "forensics": forensics,
    }


def test_combined_pdf_export_from_real_module_outputs_and_security_headers(
    client: TestClient,
) -> None:
    """Combined PDF export builds a valid multi-section PDF with proper headers and filename."""
    outputs = _generate_live_module_responses(client)

    resp = client.post(
        "/api/v1/reports/export",
        json={
            "report_type": "combined",
            "format": "pdf",
            "primary_file_sha256": outputs["sha256"],
            "inspection": outputs["inspection"],
            "cleaning": outputs["cleaning"],
            "comparison": outputs["comparison"],
            "forensics": outputs["forensics"],
        },
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/pdf"
    assert resp.headers["cache-control"] == "no-store"
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert "evidence_shot_combined_report.pdf" in resp.headers["content-disposition"]

    pdf_bytes = resp.content
    assert pdf_bytes.startswith(b"%PDF-1.")
    assert b"%%EOF" in pdf_bytes[-64:]
    assert len(pdf_bytes) > 2000
    with pikepdf.open(io.BytesIO(pdf_bytes)) as pdf_doc:
        assert str(pdf_doc.docinfo.get("/Author")) == "Metadata Cleaner"
        assert "Metadata Cleaner Report" in str(pdf_doc.docinfo.get("/Title"))


def test_single_module_provenance_pdf_with_xml_special_chars_escaped(
    client: TestClient,
) -> None:
    """Special XML/markup characters (<script>&\"') in metadata safely escape without breaking ReportLab."""
    png_bytes = build_minimal_png(width=4, height=4)
    evil_exif = ExifToolRawResult(
        version="13.64",
        raw_metadata={
            "File:ImageWidth": 4,
            "File:ImageHeight": 4,
            "File:MIMEType": "image/png",
            "PNG:Comment": "<script>alert('xss')</script> & <b>unclosed & \"quotes\" <para>",
            "IFD0:Artist": "Alice & <Bob> \"Test\"",
        },
        stderr_messages=[],
    )
    with patch.object(ExifToolRunner, "extract_metadata", return_value=evil_exif):
        insp_resp = client.post(
            "/api/v1/inspect/image",
            files={"file": ("../../evil<tag>.png", png_bytes, "image/png")},
        )
    assert insp_resp.status_code == 200

    pdf_resp = client.post(
        "/api/v1/reports/export",
        json={
            "report_type": "inspection",
            "format": "pdf",
            "inspection": insp_resp.json(),
        },
    )
    assert pdf_resp.status_code == 200
    assert pdf_resp.content.startswith(b"%PDF-1.")
    assert b"%%EOF" in pdf_resp.content[-64:]
    # Filename must strip path traversal and angle brackets safely
    disp = pdf_resp.headers["content-disposition"]
    assert ".." not in disp
    assert "<" not in disp and ">" not in disp
    assert "_inspection_report.pdf" in disp


def test_csv_export_utf8_bom_headers_and_formula_injection_protection(
    client: TestClient,
) -> None:
    """CSV export uses UTF-8 BOM, 7 exact columns, and neutralizes Excel formula triggers."""
    png_bytes = build_minimal_png(width=4, height=4)
    formula_exif = ExifToolRawResult(
        version="13.64",
        raw_metadata={
            "File:ImageWidth": 4,
            "File:ImageHeight": 4,
            "File:MIMEType": "image/png",
            "PNG:Author": "=CMD|' /C calc'!A0",
            "PNG:Comment": "+1+1",
            "PNG:Copyright": "-2+3",
            "PNG:Software": "@SUM(A1:A2)",
            "PNG:Source": " =HYPERLINK(\"http://bad.example\")",
        },
        stderr_messages=[],
    )
    with patch.object(ExifToolRunner, "extract_metadata", return_value=formula_exif):
        insp_resp = client.post(
            "/api/v1/inspect/image",
            files={"file": ("spreadsheet_test.png", png_bytes, "image/png")},
        )
    assert insp_resp.status_code == 200

    csv_resp = client.post(
        "/api/v1/reports/export",
        json={
            "report_type": "inspection",
            "format": "csv",
            "primary_file_sha256": hashlib.sha256(png_bytes).hexdigest(),
            "inspection": insp_resp.json(),
        },
    )
    assert csv_resp.status_code == 200
    assert csv_resp.headers["content-type"] == "text/csv; charset=utf-8"
    assert csv_resp.headers["cache-control"] == "no-store"
    assert csv_resp.headers["x-content-type-options"] == "nosniff"
    assert csv_resp.content.startswith(b"\xef\xbb\xbf")  # UTF-8 BOM

    decoded = csv_resp.content.decode("utf-8-sig")
    rows = list(csv.reader(io.StringIO(decoded)))
    assert rows[0] == [
        "Section",
        "Category",
        "Field_Or_Tag",
        "Primary_Or_FileA",
        "Secondary_Or_FileB",
        "Status_Or_Classification",
        "Notes",
    ]

    tag_values = {row[2]: row[3] for row in rows if row[0] == "Inspection" and row[1].startswith("Tag:")}
    assert tag_values["PNG:Author"] == "'=CMD|' /C calc'!A0"
    assert tag_values["PNG:Comment"] == "'+1+1"
    assert tag_values["PNG:Copyright"] == "'-2+3"
    assert tag_values["PNG:Software"] == "'@SUM(A1:A2)"
    assert tag_values["PNG:Source"] == "' =HYPERLINK(\"http://bad.example\")"


def test_json_export_preserves_exact_data_and_combined_partial_modules(
    client: TestClient,
) -> None:
    """JSON export preserves unmodified API responses and omits unexecuted modules honestly."""
    jpeg_bytes = build_scannable_jpeg(include_exif=True)
    insp = client.post(
        "/api/v1/inspect/image",
        files={"file": ("partial.jpg", jpeg_bytes, "image/jpeg")},
    ).json()
    foren = client.post(
        "/api/v1/forensics/analyze",
        files={"file": ("partial.jpg", jpeg_bytes, "image/jpeg")},
    ).json()

    resp = client.post(
        "/api/v1/reports/export",
        json={
            "report_type": "combined",
            "format": "json",
            "inspection": insp,
            "forensics": foren,
        },
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/json"

    bundle = json.loads(resp.content.decode("utf-8"))
    meta = bundle["report_metadata"]
    assert meta["generator"] == "Metadata Cleaner Report Exporter"
    assert meta["report_type"] == "combined"
    assert meta["included_modules"] == ["inspection", "forensics"]
    assert meta["unexecuted_modules"] == ["cleaning", "comparison", "provenance"]
    assert meta["primary_file_sha256"] == foren["integrity"]["sha256"]
    assert bundle["inspection"] == insp
    assert bundle["forensics"] == foren
    assert "cleaning" not in bundle
    assert "comparison" not in bundle
    assert "provenance" not in bundle


def test_report_validation_rejects_empty_mismatched_and_bad_sha256_requests(
    client: TestClient,
) -> None:
    """Reject missing sections, single-type payload mismatches, and conflicting/bad SHA-256."""
    png_bytes = build_minimal_png(width=4, height=4)
    insp = client.post(
        "/api/v1/inspect/image",
        files={"file": ("a.png", png_bytes, "image/png")},
    ).json()
    foren = client.post(
        "/api/v1/forensics/analyze",
        files={"file": ("a.png", png_bytes, "image/png")},
    ).json()

    # 1. Combined with zero modules
    r_empty = client.post(
        "/api/v1/reports/export",
        json={"report_type": "combined", "format": "pdf"},
    )
    assert r_empty.status_code == 422
    assert r_empty.json()["detail"]["code"] == "MISSING_REPORT_DATA"

    # 2. Single module requested without its payload
    r_missing = client.post(
        "/api/v1/reports/export",
        json={"report_type": "cleaning", "format": "json", "inspection": insp},
    )
    assert r_missing.status_code == 422
    assert r_missing.json()["detail"]["code"] == "MISSING_REPORT_DATA"

    # 3. Single module requested with extra mismatched section
    r_mismatch = client.post(
        "/api/v1/reports/export",
        json={
            "report_type": "inspection",
            "format": "csv",
            "inspection": insp,
            "forensics": foren,
        },
    )
    assert r_mismatch.status_code == 422
    assert r_mismatch.json()["detail"]["code"] == "REPORT_TYPE_DATA_MISMATCH"

    # 4. Conflicting SHA-256
    r_sha_conflict = client.post(
        "/api/v1/reports/export",
        json={
            "report_type": "forensics",
            "format": "pdf",
            "primary_file_sha256": "0" * 64,
            "forensics": foren,
        },
    )
    assert r_sha_conflict.status_code == 422
    assert r_sha_conflict.json()["detail"]["code"] == "REPORT_SHA256_MISMATCH"

    # 5. Malformed SHA-256 string (rejected by Pydantic)
    r_bad_sha = client.post(
        "/api/v1/reports/export",
        json={
            "report_type": "inspection",
            "format": "json",
            "primary_file_sha256": "not-hex",
            "inspection": insp,
        },
    )
    assert r_bad_sha.status_code == 422


def test_pdf_resource_limits_handle_large_tag_volumes_cleanly(client: TestClient) -> None:
    """Large tag volumes (>150 raw tags) build valid PDFs cleanly while CSV preserves every row."""
    png_bytes = build_minimal_png(width=4, height=4)
    many_tags = {
        "File:ImageWidth": 4,
        "File:ImageHeight": 4,
        "File:MIMEType": "image/png",
        **{f"XMP-dc:CustomTag{i:03d}": f"Value_{i}_" + ("X" * 50) for i in range(210)},
    }
    with patch.object(
        ExifToolRunner,
        "extract_metadata",
        return_value=ExifToolRawResult(version="13.64", raw_metadata=many_tags, stderr_messages=[]),
    ):
        insp = client.post(
            "/api/v1/inspect/image",
            files={"file": ("many_tags.png", png_bytes, "image/png")},
        ).json()

    pdf_resp = client.post(
        "/api/v1/reports/export",
        json={"report_type": "inspection", "format": "pdf", "inspection": insp},
    )
    assert pdf_resp.status_code == 200
    assert pdf_resp.content.startswith(b"%PDF-1.")
    assert b"%%EOF" in pdf_resp.content[-64:]

    csv_resp = client.post(
        "/api/v1/reports/export",
        json={"report_type": "inspection", "format": "csv", "inspection": insp},
    )
    assert csv_resp.status_code == 200
    rows = list(csv.reader(io.StringIO(csv_resp.content.decode("utf-8-sig"))))
    csv_tag_rows = [r for r in rows if r[0] == "Inspection" and r[1].startswith("Tag:")]
    assert len(csv_tag_rows) == insp["counts"]["total_tags"]


# ---------------------------------------------------------------------------
# Stage 9A Phase 6: PDF Report Exports (PDF / CSV / JSON)
# ---------------------------------------------------------------------------


def _generate_live_pdf_module_responses(client: TestClient) -> dict:
    """Produce authentic PDF inspection, cleaning, comparison, and forensics responses."""
    pdf_orig = build_metadata_rich_pdf(
        include_custom_info=True,
        include_catalog_xmp=True,
        include_extra_streams=True,
        include_attachments=1,
    )

    insp_resp = client.post(
        "/api/v1/inspect/pdf",
        files={"file": ("evidence_doc.pdf", pdf_orig, "application/pdf")},
    )
    assert insp_resp.status_code == 200
    pdf_inspection = insp_resp.json()

    clean_resp = client.post(
        "/api/v1/clean/pdf",
        files={"file": ("evidence_doc.pdf", pdf_orig, "application/pdf")},
    )
    assert clean_resp.status_code == 200
    pdf_cleaning = clean_resp.json()

    cleaned_bytes = client.get(pdf_cleaning["download"]["download_url"]).content

    cmp_resp = client.post(
        "/api/v1/compare/pdfs",
        files=[
            ("file_a", ("evidence_doc.pdf", pdf_orig, "application/pdf")),
            ("file_b", ("evidence_doc_cleaned.pdf", cleaned_bytes, "application/pdf")),
        ],
    )
    assert cmp_resp.status_code == 200
    pdf_comparison = cmp_resp.json()

    foren_resp = client.post(
        "/api/v1/forensics/pdf",
        files={"file": ("evidence_doc.pdf", pdf_orig, "application/pdf")},
    )
    assert foren_resp.status_code == 200
    pdf_forensics = foren_resp.json()

    return {
        "sha256": hashlib.sha256(pdf_orig).hexdigest(),
        "pdf_inspection": pdf_inspection,
        "pdf_cleaning": pdf_cleaning,
        "pdf_comparison": pdf_comparison,
        "pdf_forensics": pdf_forensics,
    }


def test_pdf_combined_export_and_reopen_with_pikepdf(client: TestClient) -> None:
    """Combined PDF report builds a readable PDF with all 4 PDF modules and security headers."""
    outputs = _generate_live_pdf_module_responses(client)

    resp = client.post(
        "/api/v1/reports/export",
        json={
            "report_type": "pdf_combined",
            "format": "pdf",
            "primary_file_sha256": outputs["sha256"],
            "pdf_inspection": outputs["pdf_inspection"],
            "pdf_cleaning": outputs["pdf_cleaning"],
            "pdf_comparison": outputs["pdf_comparison"],
            "pdf_forensics": outputs["pdf_forensics"],
        },
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/pdf"
    assert resp.headers["cache-control"] == "no-store"
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert "evidence_doc_pdf_combined_report.pdf" in resp.headers["content-disposition"]

    assert resp.content.startswith(b"%PDF-1.")
    assert b"%%EOF" in resp.content[-64:]
    with pikepdf.Pdf.open(io.BytesIO(resp.content)) as reopened:
        assert len(reopened.pages) >= 2


def test_pdf_single_module_reports_across_modules_and_formats(client: TestClient) -> None:
    """Each single PDF module report exports cleanly across PDF, CSV, and JSON formats."""
    outputs = _generate_live_pdf_module_responses(client)

    for module_name in ("pdf_inspection", "pdf_cleaning", "pdf_comparison", "pdf_forensics"):
        pdf_resp = client.post(
            "/api/v1/reports/export",
            json={"report_type": module_name, "format": "pdf", module_name: outputs[module_name]},
        )
        assert pdf_resp.status_code == 200
        assert f"_{module_name}_report.pdf" in pdf_resp.headers["content-disposition"]
        with pikepdf.Pdf.open(io.BytesIO(pdf_resp.content)) as reopened:
            assert len(reopened.pages) >= 1

        csv_resp = client.post(
            "/api/v1/reports/export",
            json={"report_type": module_name, "format": "csv", module_name: outputs[module_name]},
        )
        assert csv_resp.status_code == 200
        assert csv_resp.content.startswith(b"\xef\xbb\xbf")
        rows = list(csv.reader(io.StringIO(csv_resp.content.decode("utf-8-sig"))))
        assert rows[0][0] == "Section"
        assert any(r[0].startswith("PDF_") for r in rows[1:])

        json_resp = client.post(
            "/api/v1/reports/export",
            json={"report_type": module_name, "format": "json", module_name: outputs[module_name]},
        )
        assert json_resp.status_code == 200
        bundle = json.loads(json_resp.content.decode("utf-8"))
        assert bundle["report_metadata"]["report_type"] == module_name
        assert bundle["report_metadata"]["included_modules"] == [module_name]
        assert bundle[module_name] == outputs[module_name]


def test_pdf_json_export_preserves_exact_data_and_unexecuted_modules(
    client: TestClient,
) -> None:
    """Partial pdf_combined JSON export preserves unmodified PDF payloads and lists unexecuted modules."""
    outputs = _generate_live_pdf_module_responses(client)

    resp = client.post(
        "/api/v1/reports/export",
        json={
            "report_type": "pdf_combined",
            "format": "json",
            "pdf_inspection": outputs["pdf_inspection"],
            "pdf_forensics": outputs["pdf_forensics"],
        },
    )
    assert resp.status_code == 200
    bundle = json.loads(resp.content.decode("utf-8"))
    meta = bundle["report_metadata"]
    assert meta["report_type"] == "pdf_combined"
    assert meta["included_modules"] == ["pdf_inspection", "pdf_forensics"]
    assert meta["unexecuted_modules"] == ["pdf_cleaning", "pdf_comparison"]
    assert meta["primary_file_sha256"] == outputs["sha256"]
    assert bundle["pdf_inspection"] == outputs["pdf_inspection"]
    assert bundle["pdf_forensics"] == outputs["pdf_forensics"]
    assert "pdf_cleaning" not in bundle
    assert "pdf_comparison" not in bundle


def test_pdf_reports_escape_xml_and_formula_injection_metadata(client: TestClient) -> None:
    """Untrusted XML markup and spreadsheet formulas in PDF metadata escape safely in PDF and CSV reports."""
    p = pikepdf.Pdf.new()
    p.add_blank_page()
    p.docinfo["/Author"] = "=CMD|' /C calc'!A0"
    p.docinfo["/Title"] = "<script>alert('xss')</script> & \"Test\" <para>"
    p.docinfo["/Subject"] = "+1+1"
    p.docinfo["/Keywords"] = "@SUM(A1:A2)"
    buf = io.BytesIO()
    p.save(buf)
    evil_pdf = buf.getvalue()

    insp_resp = client.post(
        "/api/v1/inspect/pdf",
        files={"file": ("../../evil<tag>.pdf", evil_pdf, "application/pdf")},
    )
    assert insp_resp.status_code == 200
    insp = insp_resp.json()

    pdf_resp = client.post(
        "/api/v1/reports/export",
        json={"report_type": "pdf_inspection", "format": "pdf", "pdf_inspection": insp},
    )
    assert pdf_resp.status_code == 200
    with pikepdf.Pdf.open(io.BytesIO(pdf_resp.content)) as reopened:
        assert len(reopened.pages) >= 1
    assert ".." not in pdf_resp.headers["content-disposition"]
    assert "<" not in pdf_resp.headers["content-disposition"]

    csv_resp = client.post(
        "/api/v1/reports/export",
        json={"report_type": "pdf_inspection", "format": "csv", "pdf_inspection": insp},
    )
    assert csv_resp.status_code == 200
    rows = list(csv.reader(io.StringIO(csv_resp.content.decode("utf-8-sig"))))
    docinfo_rows = {r[2]: r[3] for r in rows if r[0] == "PDF_Inspection" and r[1] == "Tag:DocInfo"}
    assert docinfo_rows["DocInfo:Author"] == "'=CMD|' /C calc'!A0"
    assert docinfo_rows["DocInfo:Subject"] == "'+1+1"
    assert docinfo_rows["DocInfo:Keywords"] == "'@SUM(A1:A2)"


def test_pdf_report_validation_rejects_cross_domain_missing_and_mismatched_sha256(
    client: TestClient,
) -> None:
    """Reject empty PDF combined, cross-domain image/PDF mixing, mismatched single payloads, and bad SHA-256."""
    outputs = _generate_live_pdf_module_responses(client)
    png_bytes = build_minimal_png(width=4, height=4)
    img_insp = client.post(
        "/api/v1/inspect/image",
        files={"file": ("img.png", png_bytes, "image/png")},
    ).json()

    r_empty = client.post(
        "/api/v1/reports/export",
        json={"report_type": "pdf_combined", "format": "pdf"},
    )
    assert r_empty.status_code == 422
    assert r_empty.json()["detail"]["code"] == "MISSING_REPORT_DATA"

    r_missing = client.post(
        "/api/v1/reports/export",
        json={
            "report_type": "pdf_cleaning",
            "format": "json",
            "pdf_inspection": outputs["pdf_inspection"],
        },
    )
    assert r_missing.status_code == 422
    assert r_missing.json()["detail"]["code"] == "MISSING_REPORT_DATA"

    r_mismatch = client.post(
        "/api/v1/reports/export",
        json={
            "report_type": "pdf_inspection",
            "format": "csv",
            "pdf_inspection": outputs["pdf_inspection"],
            "pdf_forensics": outputs["pdf_forensics"],
        },
    )
    assert r_mismatch.status_code == 422
    assert r_mismatch.json()["detail"]["code"] == "REPORT_TYPE_DATA_MISMATCH"

    r_cross_1 = client.post(
        "/api/v1/reports/export",
        json={
            "report_type": "pdf_combined",
            "format": "json",
            "inspection": img_insp,
        },
    )
    assert r_cross_1.status_code == 422
    assert r_cross_1.json()["detail"]["code"] == "REPORT_TYPE_DATA_MISMATCH"

    r_cross_2 = client.post(
        "/api/v1/reports/export",
        json={
            "report_type": "combined",
            "format": "json",
            "pdf_inspection": outputs["pdf_inspection"],
        },
    )
    assert r_cross_2.status_code == 422
    assert r_cross_2.json()["detail"]["code"] == "REPORT_TYPE_DATA_MISMATCH"

    r_sha = client.post(
        "/api/v1/reports/export",
        json={
            "report_type": "pdf_forensics",
            "format": "pdf",
            "primary_file_sha256": "f" * 64,
            "pdf_forensics": outputs["pdf_forensics"],
        },
    )
    assert r_sha.status_code == 422
    assert r_sha.json()["detail"]["code"] == "REPORT_SHA256_MISMATCH"


def test_pdf_report_export_supports_binary_default_and_base64_json_envelope(
    client: TestClient,
) -> None:
    """Ensure default binary PDF export stays intact while encoding=base64 returns a matching JSON payload."""
    import base64

    pdf_bytes = build_metadata_rich_pdf()
    insp_resp = client.post(
        "/api/v1/inspect/pdf",
        files={"file": ("evidence_brief.pdf", pdf_bytes, "application/pdf")},
    )
    assert insp_resp.status_code == 200
    pdf_inspection = insp_resp.json()

    payload = {
        "report_type": "pdf_inspection",
        "format": "pdf",
        "pdf_inspection": pdf_inspection,
    }

    bin_resp = client.post("/api/v1/reports/export", json=payload)
    assert bin_resp.status_code == 200
    assert bin_resp.headers["content-type"].startswith("application/pdf")
    assert "attachment;" in bin_resp.headers["content-disposition"]
    assert bin_resp.content.startswith(b"%PDF-")

    b64_resp = client.post("/api/v1/reports/export?encoding=base64", json=payload)
    assert b64_resp.status_code == 200
    assert b64_resp.headers["content-type"].startswith("application/json")
    assert b64_resp.headers.get("cache-control") == "no-store"
    assert b64_resp.headers.get("x-content-type-options") == "nosniff"
    body = b64_resp.json()
    assert body["filename"] == "evidence_brief_pdf_inspection_report.pdf"
    assert body["media_type"] == "application/pdf"
    decoded = base64.b64decode(body["content_base64"], validate=True)
    assert decoded.startswith(b"%PDF-")
    assert len(decoded) > 1000
    # Ignore dynamic second-precision generation timestamp differences if boundary crossed; structure must match.
    assert b"/Pages" in decoded and b"%%EOF" in decoded

    bad_encoding = client.post("/api/v1/reports/export?encoding=hex", json=payload)
    assert bad_encoding.status_code == 422
