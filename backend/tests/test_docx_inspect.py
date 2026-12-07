"""Comprehensive tests for Stage 9B Phase 2 DOCX Inspector (POST /api/v1/inspect/docx)."""

import asyncio
from io import BytesIO
import zipfile

from fastapi import Response
from fastapi.testclient import TestClient
import pytest
from starlette.datastructures import UploadFile as StarletteUploadFile

from app.api.routes.inspect import inspect_docx
from app.core.config import Settings
from app.main import create_app
from app.services.docx_common import OLE2_MAGIC

MINIMAL_CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>"""

MINIMAL_ROOT_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""

MINIMAL_DOC_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:p><w:r><w:t>Simple document text.</w:t></w:r></w:p>
  </w:body>
</w:document>"""


def _build_zip(entries: list[tuple[str, bytes]]) -> bytes:
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, content in entries:
            zf.writestr(name, content)
    return buf.getvalue()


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


def test_inspect_docx_minimal_document_headers_and_absent_categories(
    client: TestClient,
) -> None:
    docx_bytes = _build_zip(
        [
            ("[Content_Types].xml", MINIMAL_CONTENT_TYPES.encode("utf-8")),
            ("_rels/.rels", MINIMAL_ROOT_RELS.encode("utf-8")),
            ("word/document.xml", MINIMAL_DOC_XML.encode("utf-8")),
        ]
    )
    resp = client.post(
        "/api/v1/inspect/docx",
        files={
            "file": (
                "minimal.docx",
                docx_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert resp.status_code == 200
    assert resp.headers["cache-control"] == "no-store"
    assert resp.headers["x-content-type-options"] == "nosniff"
    body = resp.json()
    assert body["status"] == "ok"
    assert body["file"]["filename"] == "minimal.docx"
    assert body["file"]["entry_count"] == 3
    assert body["core_properties"]["status"] == "not_present"
    assert body["app_properties"]["status"] == "not_present"
    assert body["custom_properties"]["status"] == "not_present"
    assert body["security"]["has_digital_signatures"] is False
    assert len(body["limitations"]) >= 3


def test_inspect_docx_rich_metadata_collaboration_external_rels_and_signatures(
    client: TestClient,
) -> None:
    ct_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Default Extension="png" ContentType="image/png"/>
  <Default Extension="jpeg" ContentType="image/jpeg"/>
  <Default Extension="bin" ContentType="application/vnd.openxmlformats-officedocument.oleObject"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
  <Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>
  <Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>
  <Override PartName="/docProps/custom.xml" ContentType="application/vnd.openxmlformats-officedocument.custom-properties+xml"/>
  <Override PartName="/word/comments.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.comments+xml"/>
  <Override PartName="/word/settings.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"/>
</Types>"""

    root_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>
  <Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>
  <Relationship Id="rId4" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/custom-properties" Target="docProps/custom.xml"/>
  <Relationship Id="rId5" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/thumbnail" Target="docProps/thumbnail.jpeg"/>
</Relationships>"""

    doc_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId10" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" Target="https://example.invalid/audit" TargetMode="External"/>
  <Relationship Id="rId11" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/comments" Target="comments.xml"/>
  <Relationship Id="rId12" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/settings" Target="settings.xml"/>
  <Relationship Id="rId13" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/oleObject" Target="embeddings/oleObject1.bin"/>
  <Relationship Id="rId14" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/image1.png"/>
</Relationships>"""

    settings_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rIdTpl" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/attachedTemplate" Target="\\\\fileserver\\templates\\corp.dotm" TargetMode="External"/>
</Relationships>"""

    core_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
  xmlns:dc="http://purl.org/dc/elements/1.1/"
  xmlns:dcterms="http://purl.org/dc/terms/">
  <dc:title>M&amp;A Memo</dc:title>
  <dc:creator>Alice Counsel</dc:creator>
  <cp:lastModifiedBy>Bob Partner</cp:lastModifiedBy>
  <cp:revision>12</cp:revision>
  <dcterms:created>2026-03-01T10:00:00Z</dcterms:created>
  <dcterms:modified>2026-03-02T11:15:00Z</dcterms:modified>
</cp:coreProperties>"""

    app_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">
  <Application>Microsoft Office Word</Application>
  <AppVersion>16.0000</AppVersion>
  <Company>Secret Legal LLP</Company>
  <Manager>Managing Partner</Manager>
  <Template>SecretTemplate.dotm</Template>
  <TotalTime>87</TotalTime>
  <Pages>4</Pages>
  <Words>920</Words>
</Properties>"""

    custom_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/custom-properties"
  xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">
  <property fmtid="{D5CDD505-2E9C-101B-9397-08002B2CF9AE}" pid="2" name="MatterID">
    <vt:lpwstr>MAT-9921</vt:lpwstr>
  </property>
</Properties>"""

    doc_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:p w:rsidR="00AA11BB" w:rsidP="00CC22DD">
      <w:ins w:id="1" w:author="Carol Editor" w:date="2026-03-02T11:00:00Z">
        <w:r><w:t>Edited clause</w:t></w:r>
      </w:ins>
      <w:del w:id="2" w:author="Dave Reviewer" w:date="2026-03-02T11:05:00Z">
        <w:r><w:delText>Old clause</w:delText></w:r>
      </w:del>
    </w:p>
  </w:body>
</w:document>"""

    comments_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:comments xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:comment w:id="0" w:author="Eve Auditor" w:date="2026-03-02T11:10:00Z">
    <w:p><w:r><w:t>Check indemnity cap.</w:t></w:r></w:p>
  </w:comment>
</w:comments>"""

    settings_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:settings xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
  xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <w:attachedTemplate r:id="rIdTpl"/>
  <w:documentProtection w:edit="comments" w:enforcement="1"/>
  <w:docVars><w:docVar w:name="InternalEnv" w:val="prod-west"/></w:docVars>
  <w:rsids>
    <w:rsidRoot w:val="00AA11BB"/>
    <w:rsid w:val="00AA11BB"/>
    <w:rsid w:val="00EE33FF"/>
  </w:rsids>
</w:settings>"""

    rich_docx = _build_zip(
        [
            ("[Content_Types].xml", ct_xml.encode("utf-8")),
            ("_rels/.rels", root_rels.encode("utf-8")),
            ("word/_rels/document.xml.rels", doc_rels.encode("utf-8")),
            ("word/_rels/settings.xml.rels", settings_rels.encode("utf-8")),
            ("word/document.xml", doc_xml.encode("utf-8")),
            ("word/comments.xml", comments_xml.encode("utf-8")),
            ("word/settings.xml", settings_xml.encode("utf-8")),
            ("word/people.xml", b'<w15:people xmlns:w15="http://schemas.microsoft.com/office/word/2012/wordml"/>'),
            ("docProps/core.xml", core_xml.encode("utf-8")),
            ("docProps/app.xml", app_xml.encode("utf-8")),
            ("docProps/custom.xml", custom_xml.encode("utf-8")),
            ("docProps/thumbnail.jpeg", b"\xff\xd8\xff\xd9"),
            ("customXml/item1.xml", b"<root><case>123</case></root>"),
            ("word/embeddings/oleObject1.bin", b"FAKEOLE"),
            ("word/media/image1.png", b"\x89PNG\r\n\x1a\n"),
            ("_xmlsignatures/sig1.xml", b'<Signature xmlns="http://www.w3.org/2000/09/xmldsig#"/>'),
        ]
    )

    resp = client.post(
        "/api/v1/inspect/docx",
        files={"file": ("rich_contract.docx", rich_docx, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert resp.status_code == 200
    body = resp.json()

    assert body["core_properties"]["creator"] == "Alice Counsel"
    assert body["core_properties"]["last_modified_by"] == "Bob Partner"
    assert body["core_properties"]["revision"] == "12"
    assert body["app_properties"]["company"] == "Secret Legal LLP"
    assert body["app_properties"]["manager"] == "Managing Partner"
    assert body["custom_properties"]["count"] == 1
    assert body["custom_properties"]["properties"][0]["name"] == "MatterID"

    collab = body["collaboration"]
    assert collab["comment_count"] == 1
    assert collab["comment_authors"] == ["Eve Auditor"]
    assert collab["tracked_change_count"] == 2
    assert set(collab["tracked_change_authors"]) == {"Carol Editor", "Dave Reviewer"}
    assert collab["rsid_root"] == "00AA11BB"
    assert collab["rsid_count"] >= 3
    assert collab["has_people_part"] is True
    assert collab["doc_var_count"] == 1

    sec = body["security"]
    assert sec["has_digital_signatures"] is True
    assert sec["signature_count"] == 1
    assert sec["signature_parts"] == ["_xmlsignatures/sig1.xml"]
    assert "documentProtection:comments" in sec["doc_protection_flags"]

    counts = body["counts"]
    assert counts["custom_xml_parts"] == 1
    assert counts["embedded_objects"] == 1
    assert counts["external_relationships"] == 2
    assert counts["identifying_tags"] > 0
    assert counts["technical_tags"] > 0
    assert any("signatures" in w.lower() for w in body["warnings"])
    assert any("customxml" in w.lower() for w in body["warnings"])


def test_inspect_docx_raw_tag_limit_truncates_cleanly() -> None:
    custom_props = "".join(
        f'<property fmtid="{{D5CDD505-2E9C-101B-9397-08002B2CF9AE}}" pid="{i + 2}" name="Prop_{i:03d}">'
        f"<vt:lpwstr>Val_{i:03d}</vt:lpwstr></property>"
        for i in range(80)
    )
    custom_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/custom-properties" '
        'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
        + custom_props
        + "</Properties>"
    ).encode("utf-8")

    docx_many = _build_zip(
        [
            ("[Content_Types].xml", MINIMAL_CONTENT_TYPES.encode("utf-8")),
            ("_rels/.rels", MINIMAL_ROOT_RELS.encode("utf-8")),
            ("word/document.xml", MINIMAL_DOC_XML.encode("utf-8")),
            ("docProps/custom.xml", custom_xml),
        ]
    )
    limited_client = TestClient(
        create_app(
            settings=Settings(environment="development", docx_max_raw_tags=50)
        )
    )
    resp = limited_client.post(
        "/api/v1/inspect/docx",
        files={"file": ("many_props.docx", docx_many, "application/octet-stream")},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "partial"
    assert body["counts"]["raw_tags_truncated"] is True
    assert len(body["raw_tags"]) == 50
    assert any("cap" in w.lower() for w in body["warnings"])


def test_inspect_docx_rejects_errors_and_always_closes_upload_file(
    client: TestClient,
) -> None:
    # Empty file -> 400
    assert client.post("/api/v1/inspect/docx", files={"file": ("e.docx", b"", "application/octet-stream")}).status_code == 400

    # Encrypted OLE2 -> 422
    enc_ole2 = OLE2_MAGIC + "EncryptionInfo".encode("utf-16-le") + "EncryptedPackage".encode("utf-16-le")
    r_enc = client.post("/api/v1/inspect/docx", files={"file": ("locked.docx", enc_ole2, "application/octet-stream")})
    assert r_enc.status_code == 422
    assert r_enc.json()["detail"]["code"] == "DOCX_ENCRYPTED_PASSWORD_REQUIRED"

    # Non-DOCX -> 415
    assert client.post("/api/v1/inspect/docx", files={"file": ("bad.docx", b"not zip", "application/octet-stream")}).status_code == 415

    # Ensure UploadFile.close() runs even on validation error
    class TrackingUploadFile(StarletteUploadFile):
        closed_flag = False

        async def close(self) -> None:
            self.closed_flag = True
            await super().close()

    upload = TrackingUploadFile(filename="bad.docx", file=BytesIO(b"not a zip"))
    with pytest.raises(Exception):
        asyncio.run(
            inspect_docx(
                response=Response(),
                file=upload,
                settings=Settings(environment="development"),
            )
        )
    assert upload.closed_flag is True
