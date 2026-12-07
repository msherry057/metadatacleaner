"""Automated tests for Stage 9B Phase 6 DOCX Reports Integration (POST /api/v1/reports/export)."""

import csv
import hashlib
import io
import json
import zipfile

from fastapi.testclient import TestClient
import pikepdf
import pytest

from app.core.config import Settings
from app.main import create_app
from app.services.docx_common import DOCX_MIME_TYPE
from app.services.report_generator import PDF_MAX_FINDINGS, PDF_MAX_RAW_TAGS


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


def _build_report_docx(
    *,
    title: str = "Quarterly DOCX Evidence",
    creator: str = "Alice Analyst",
    subject: str = "Forensic Scope",
    keywords: str = "confidential,docx",
    body_text: str = "Verified body paragraph text.",
    custom_props: list[tuple[str, str]] | None = None,
    orphan_count: int = 1,
) -> bytes:
    extra_props = ""
    for idx, (name, val) in enumerate(custom_props or [("CaseID", "MRL-9B-P6")], start=2):
        extra_props += (
            f'<property fmtid="{{D5CDD505-2E9C-101B-9397-08002B2CF9AE}}" pid="{idx}" name="{name}">'
            f"<vt:lpwstr>{val}</vt:lpwstr></property>"
        )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "[Content_Types].xml",
            """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/contenttypes">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
  <Override PartName="/word/comments.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.comments+xml"/>
  <Override PartName="/word/settings.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"/>
  <Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>
  <Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>
  <Override PartName="/docProps/custom.xml" ContentType="application/vnd.openxmlformats-officedocument.custom-properties+xml"/>
</Types>""",
        )
        zf.writestr(
            "_rels/.rels",
            """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>
  <Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>
  <Relationship Id="rId4" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/custom-properties" Target="docProps/custom.xml"/>
</Relationships>""",
        )
        zf.writestr(
            "docProps/core.xml",
            f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
  xmlns:dc="http://purl.org/dc/elements/1.1/"
  xmlns:dcterms="http://purl.org/dc/terms/"
  xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
  <dc:title>{title}</dc:title>
  <dc:creator>{creator}</dc:creator>
  <dc:subject>{subject}</dc:subject>
  <cp:keywords>{keywords}</cp:keywords>
  <cp:lastModifiedBy>Bob Reviewer</cp:lastModifiedBy>
  <cp:revision>3</cp:revision>
  <dcterms:created xsi:type="dcterms:W3CDTF">2026-10-01T10:00:00Z</dcterms:created>
  <dcterms:modified xsi:type="dcterms:W3CDTF">2026-11-15T14:30:00Z</dcterms:modified>
</cp:coreProperties>""",
        )
        zf.writestr(
            "docProps/app.xml",
            """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">
  <Application>Microsoft Office Word</Application>
  <Company>Contoso Security Lab</Company>
  <Manager>Carol Director</Manager>
  <Pages>2</Pages>
  <Words>180</Words>
</Properties>""",
        )
        zf.writestr(
            "docProps/custom.xml",
            f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/custom-properties"
  xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">
  {extra_props}
</Properties>""",
        )
        zf.writestr(
            "word/document.xml",
            f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body><w:p w:rsidR="00AA1122"><w:r><w:t>{body_text}</w:t></w:r></w:p></w:body>
</w:document>""",
        )
        zf.writestr(
            "word/_rels/document.xml.rels",
            """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/settings" Target="settings.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/comments" Target="comments.xml"/>
  <Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" Target="https://example.org/ref" TargetMode="External"/>
</Relationships>""",
        )
        zf.writestr(
            "word/settings.xml",
            """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:settings xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:rsids><w:rsidRoot w:val="00AA1122"/><w:rsid w:val="00AA1122"/></w:rsids>
</w:settings>""",
        )
        zf.writestr(
            "word/comments.xml",
            """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:comments xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:comment w:id="1" w:author="Alice Analyst" w:date="2026-11-15T12:00:00Z">
    <w:p><w:r><w:t>Check classification</w:t></w:r></w:p>
  </w:comment>
</w:comments>""",
        )
        for idx in range(orphan_count):
            zf.writestr(f"customXml/orphan_{idx}.xml", f"<item>{idx}</item>")
    return buf.getvalue()


def _generate_live_docx_module_responses(client: TestClient) -> dict:
    docx_orig = _build_report_docx()

    insp_resp = client.post(
        "/api/v1/inspect/docx",
        files={"file": ("evidence_brief.docx", docx_orig, DOCX_MIME_TYPE)},
    )
    assert insp_resp.status_code == 200
    docx_inspection = insp_resp.json()

    clean_resp = client.post(
        "/api/v1/clean/docx",
        files={"file": ("evidence_brief.docx", docx_orig, DOCX_MIME_TYPE)},
        data={"remove_comments": "true"},
    )
    assert clean_resp.status_code == 200
    docx_cleaning = clean_resp.json()

    dl_resp = client.get(docx_cleaning["download"]["download_url"])
    assert dl_resp.status_code == 200
    cleaned_bytes = dl_resp.content

    cmp_resp = client.post(
        "/api/v1/compare/docx",
        files=[
            ("file_a", ("evidence_brief.docx", docx_orig, DOCX_MIME_TYPE)),
            ("file_b", ("evidence_brief_cleaned.docx", cleaned_bytes, DOCX_MIME_TYPE)),
        ],
    )
    assert cmp_resp.status_code == 200
    docx_comparison = cmp_resp.json()

    foren_resp = client.post(
        "/api/v1/forensics/docx",
        files={"file": ("evidence_brief.docx", docx_orig, DOCX_MIME_TYPE)},
    )
    assert foren_resp.status_code == 200
    docx_forensics = foren_resp.json()

    return {
        "sha256": hashlib.sha256(docx_orig).hexdigest(),
        "docx_inspection": docx_inspection,
        "docx_cleaning": docx_cleaning,
        "docx_comparison": docx_comparison,
        "docx_forensics": docx_forensics,
    }


def test_docx_combined_export_across_pdf_csv_and_json(client: TestClient) -> None:
    """Combined DOCX report exports readable PDF, formula-safe CSV, and exact JSON."""
    outputs = _generate_live_docx_module_responses(client)

    pdf_resp = client.post(
        "/api/v1/reports/export",
        json={
            "report_type": "docx_combined",
            "format": "pdf",
            "primary_file_sha256": outputs["sha256"],
            "docx_inspection": outputs["docx_inspection"],
            "docx_cleaning": outputs["docx_cleaning"],
            "docx_comparison": outputs["docx_comparison"],
            "docx_forensics": outputs["docx_forensics"],
        },
    )
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    assert pdf_resp.headers["cache-control"] == "no-store"
    assert pdf_resp.headers["x-content-type-options"] == "nosniff"
    assert "evidence_brief_docx_combined_report.pdf" in pdf_resp.headers["content-disposition"]
    assert pdf_resp.content.startswith(b"%PDF-1.")
    assert b"%%EOF" in pdf_resp.content[-64:]
    with pikepdf.Pdf.open(io.BytesIO(pdf_resp.content)) as reopened:
        assert len(reopened.pages) >= 2

    csv_resp = client.post(
        "/api/v1/reports/export",
        json={
            "report_type": "docx_combined",
            "format": "csv",
            "primary_file_sha256": outputs["sha256"],
            "docx_inspection": outputs["docx_inspection"],
            "docx_cleaning": outputs["docx_cleaning"],
            "docx_comparison": outputs["docx_comparison"],
            "docx_forensics": outputs["docx_forensics"],
        },
    )
    assert csv_resp.status_code == 200
    assert csv_resp.headers["cache-control"] == "no-store"
    assert csv_resp.content.startswith(b"\xef\xbb\xbf")
    rows = list(csv.reader(io.StringIO(csv_resp.content.decode("utf-8-sig"))))
    assert rows[0] == [
        "Section",
        "Category",
        "Field_Or_Tag",
        "Primary_Or_FileA",
        "Secondary_Or_FileB",
        "Status_Or_Classification",
        "Notes",
    ]
    sections = {r[0] for r in rows[1:]}
    assert {"DOCX_Inspection", "DOCX_Cleaning", "DOCX_Comparison", "DOCX_Forensics", "Limitations"} <= sections

    json_resp = client.post(
        "/api/v1/reports/export",
        json={
            "report_type": "docx_combined",
            "format": "json",
            "primary_file_sha256": outputs["sha256"],
            "docx_inspection": outputs["docx_inspection"],
            "docx_cleaning": outputs["docx_cleaning"],
            "docx_comparison": outputs["docx_comparison"],
            "docx_forensics": outputs["docx_forensics"],
        },
    )
    assert json_resp.status_code == 200
    bundle = json.loads(json_resp.content.decode("utf-8"))
    meta = bundle["report_metadata"]
    assert meta["report_type"] == "docx_combined"
    assert meta["included_modules"] == [
        "docx_inspection",
        "docx_cleaning",
        "docx_comparison",
        "docx_forensics",
    ]
    assert meta["unexecuted_modules"] == []
    assert meta["primary_file_sha256"] == outputs["sha256"]
    assert bundle["docx_inspection"] == outputs["docx_inspection"]
    assert bundle["docx_cleaning"] == outputs["docx_cleaning"]
    assert bundle["docx_comparison"] == outputs["docx_comparison"]
    assert bundle["docx_forensics"] == outputs["docx_forensics"]


def test_docx_single_module_reports_across_modules_and_formats(client: TestClient) -> None:
    """Each single DOCX report exports cleanly across PDF, CSV, and JSON formats."""
    outputs = _generate_live_docx_module_responses(client)

    for module_name in (
        "docx_inspection",
        "docx_cleaning",
        "docx_comparison",
        "docx_forensics",
    ):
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
        rows = list(csv.reader(io.StringIO(csv_resp.content.decode("utf-8-sig"))))
        assert any(r[0].startswith("DOCX_") for r in rows[1:])

        json_resp = client.post(
            "/api/v1/reports/export",
            json={"report_type": module_name, "format": "json", module_name: outputs[module_name]},
        )
        assert json_resp.status_code == 200
        bundle = json.loads(json_resp.content.decode("utf-8"))
        assert bundle["report_metadata"]["report_type"] == module_name
        assert bundle["report_metadata"]["included_modules"] == [module_name]
        assert bundle[module_name] == outputs[module_name]


def test_docx_json_export_preserves_data_and_unexecuted_modules(client: TestClient) -> None:
    """Partial docx_combined export accurately reports included and unexecuted DOCX modules."""
    outputs = _generate_live_docx_module_responses(client)

    resp = client.post(
        "/api/v1/reports/export",
        json={
            "report_type": "docx_combined",
            "format": "json",
            "docx_inspection": outputs["docx_inspection"],
            "docx_forensics": outputs["docx_forensics"],
        },
    )
    assert resp.status_code == 200
    bundle = json.loads(resp.content.decode("utf-8"))
    meta = bundle["report_metadata"]
    assert meta["included_modules"] == ["docx_inspection", "docx_forensics"]
    assert meta["unexecuted_modules"] == ["docx_cleaning", "docx_comparison"]
    assert meta["primary_file_sha256"] == outputs["sha256"]
    assert "docx_cleaning" not in bundle
    assert "docx_comparison" not in bundle


def test_docx_reports_escape_xml_and_formula_injection(client: TestClient) -> None:
    """Untrusted XML markup and spreadsheet formulas escape safely in DOCX PDF and CSV exports."""
    evil_docx = _build_report_docx(
        title="&lt;script&gt;alert('xss')&lt;/script&gt; &amp; &lt;para&gt;",
        creator="=CMD|' /C calc'!A0",
        subject="+1+1",
        keywords="@SUM(A1:A2)",
    )

    insp_resp = client.post(
        "/api/v1/inspect/docx",
        files={"file": ("../../evil<tag>.docx", evil_docx, DOCX_MIME_TYPE)},
    )
    assert insp_resp.status_code == 200
    insp = insp_resp.json()

    pdf_resp = client.post(
        "/api/v1/reports/export",
        json={"report_type": "docx_inspection", "format": "pdf", "docx_inspection": insp},
    )
    assert pdf_resp.status_code == 200
    with pikepdf.Pdf.open(io.BytesIO(pdf_resp.content)) as reopened:
        assert len(reopened.pages) >= 1
    assert ".." not in pdf_resp.headers["content-disposition"]
    assert "<" not in pdf_resp.headers["content-disposition"]

    csv_resp = client.post(
        "/api/v1/reports/export",
        json={"report_type": "docx_inspection", "format": "csv", "docx_inspection": insp},
    )
    assert csv_resp.status_code == 200
    rows = list(csv.reader(io.StringIO(csv_resp.content.decode("utf-8-sig"))))
    core_tags = {r[2]: r[3] for r in rows if r[0] == "DOCX_Inspection" and r[1] == "Tag:CoreProperties"}
    assert core_tags["CoreProperties:Creator"] == "'=CMD|' /C calc'!A0"
    assert core_tags["CoreProperties:Subject"] == "'+1+1"
    assert core_tags["CoreProperties:Keywords"] == "'@SUM(A1:A2)"


def test_docx_pdf_truncation_limits_apply_to_large_tag_and_finding_lists(client: TestClient) -> None:
    """PDF exports bound long tag and forensic finding tables while keeping valid paginated PDFs."""
    outputs = _generate_live_docx_module_responses(client)

    insp = dict(outputs["docx_inspection"])
    base_tag = insp["raw_tags"][0]
    insp["raw_tags"] = [
        {**base_tag, "name": f"Prop{i}", "qualified_name": f"Custom:Prop{i}", "value": f"val-{i}"}
        for i in range(PDF_MAX_RAW_TAGS + 25)
    ]

    foren = dict(outputs["docx_forensics"])
    base_finding = foren["findings"][0]
    foren["findings"] = [
        {**base_finding, "id": f"finding-{i}", "title": f"Finding #{i}"}
        for i in range(PDF_MAX_FINDINGS + 15)
    ]

    resp = client.post(
        "/api/v1/reports/export",
        json={
            "report_type": "docx_combined",
            "format": "pdf",
            "docx_inspection": insp,
            "docx_forensics": foren,
        },
    )
    assert resp.status_code == 200
    assert resp.content.startswith(b"%PDF-1.")
    with pikepdf.Pdf.open(io.BytesIO(resp.content)) as reopened:
        assert len(reopened.pages) >= 2


def test_docx_report_validation_rejects_cross_domain_missing_and_mismatched_sha256(
    client: TestClient,
) -> None:
    """Reject empty docx_combined, mismatched single modules, cross-domain mixing, and bad SHA-256."""
    outputs = _generate_live_docx_module_responses(client)

    r_empty = client.post(
        "/api/v1/reports/export",
        json={"report_type": "docx_combined", "format": "pdf"},
    )
    assert r_empty.status_code == 422
    assert r_empty.json()["detail"]["code"] == "MISSING_REPORT_DATA"

    r_missing = client.post(
        "/api/v1/reports/export",
        json={
            "report_type": "docx_cleaning",
            "format": "json",
            "docx_inspection": outputs["docx_inspection"],
        },
    )
    assert r_missing.status_code == 422
    assert r_missing.json()["detail"]["code"] == "MISSING_REPORT_DATA"

    r_mismatch = client.post(
        "/api/v1/reports/export",
        json={
            "report_type": "docx_inspection",
            "format": "csv",
            "docx_inspection": outputs["docx_inspection"],
            "docx_forensics": outputs["docx_forensics"],
        },
    )
    assert r_mismatch.status_code == 422
    assert r_mismatch.json()["detail"]["code"] == "REPORT_TYPE_DATA_MISMATCH"

    # Cross-domain rejection: docx_inspection into image or pdf combined
    for bad_type in ("combined", "pdf_combined"):
        r_cross = client.post(
            "/api/v1/reports/export",
            json={
                "report_type": bad_type,
                "format": "json",
                "docx_inspection": outputs["docx_inspection"],
            },
        )
        assert r_cross.status_code == 422
        assert r_cross.json()["detail"]["code"] == "REPORT_TYPE_DATA_MISMATCH"

    r_sha = client.post(
        "/api/v1/reports/export",
        json={
            "report_type": "docx_forensics",
            "format": "pdf",
            "primary_file_sha256": "f" * 64,
            "docx_forensics": outputs["docx_forensics"],
        },
    )
    assert r_sha.status_code == 422
    assert r_sha.json()["detail"]["code"] == "REPORT_SHA256_MISMATCH"
