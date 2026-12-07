"""Comprehensive tests for Stage 9B Phase 3 DOCX Cleaner (POST /api/v1/clean/docx)."""

import asyncio
from io import BytesIO
import zipfile

from fastapi import Response
from fastapi.testclient import TestClient
import pytest
from starlette.datastructures import UploadFile as StarletteUploadFile

from app.api.routes.clean import clean_docx
from app.core.config import Settings
from app.main import create_app
from app.services.cleaned_file_store import CleanedFileStore
from app.services.docx_common import DOCX_MIME_TYPE, OLE2_MAGIC


def _build_zip(entries: list[tuple[str, bytes]]) -> bytes:
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, content in entries:
            zf.writestr(name, content)
    return buf.getvalue()


def _build_rich_cleanable_docx(
    *,
    include_signatures: bool = False,
    include_comments_and_revisions: bool = True,
) -> bytes:
    sig_override = (
        '<Override PartName="/_xmlsignatures/sig1.xml" '
        'ContentType="application/vnd.openxmlformats-package.digital-signature-xmlsignature+xml"/>'
        if include_signatures
        else ""
    )
    ct_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Default Extension="png" ContentType="image/png"/>
  <Default Extension="jpeg" ContentType="image/jpeg"/>
  <Default Extension="bin" ContentType="application/vnd.openxmlformats-officedocument.oleObject"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
  <Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
  <Override PartName="/word/header1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml"/>
  <Override PartName="/word/settings.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"/>
  <Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>
  <Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>
  <Override PartName="/docProps/custom.xml" ContentType="application/vnd.openxmlformats-officedocument.custom-properties+xml"/>
  <Override PartName="/word/comments.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.comments+xml"/>
  {sig_override}
</Types>"""

    sig_rel = (
        '<Relationship Id="rIdSig" '
        'Type="http://schemas.openxmlformats.org/package/2006/relationships/digital-signature/origin" '
        'Target="_xmlsignatures/sig1.xml"/>'
        if include_signatures
        else ""
    )
    root_rels = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>
  <Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>
  <Relationship Id="rId4" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/custom-properties" Target="docProps/custom.xml"/>
  <Relationship Id="rId5" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/thumbnail" Target="docProps/thumbnail.jpeg"/>
  {sig_rel}
</Relationships>"""

    doc_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rIdSt" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
  <Relationship Id="rIdHd" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/header" Target="header1.xml"/>
  <Relationship Id="rIdSet" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/settings" Target="settings.xml"/>
  <Relationship Id="rIdCom" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/comments" Target="comments.xml"/>
  <Relationship Id="rIdImg" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/logo.png"/>
  <Relationship Id="rIdEmb" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/oleObject" Target="embeddings/sheet.bin"/>
  <Relationship Id="rIdCxml" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/customXml" Target="../customXml/item1.xml"/>
</Relationships>"""

    core_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
  xmlns:dc="http://purl.org/dc/elements/1.1/"
  xmlns:dcterms="http://purl.org/dc/terms/">
  <dc:title>Confidential Merger Memo</dc:title>
  <dc:creator>Alice Author</dc:creator>
  <cp:lastModifiedBy>Bob Editor</cp:lastModifiedBy>
  <cp:revision>9</cp:revision>
  <dcterms:created>2026-04-01T08:00:00Z</dcterms:created>
  <dcterms:modified>2026-04-02T10:30:00Z</dcterms:modified>
</cp:coreProperties>"""

    app_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">
  <Application>Microsoft Office Word</Application>
  <Company>Secret Holding Corp</Company>
  <Manager>Carol VP</Manager>
  <Template>Confidential.dotm</Template>
  <TotalTime>115</TotalTime>
  <Pages>5</Pages>
  <Words>1200</Words>
</Properties>"""

    custom_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/custom-properties"
  xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">
  <property fmtid="{D5CDD505-2E9C-101B-9397-08002B2CF9AE}" pid="2" name="DealCode">
    <vt:lpwstr>PROJECT-ATLAS</vt:lpwstr>
  </property>
</Properties>"""

    collab_body = (
        '<w:commentRangeStart w:id="0"/>'
        '<w:ins w:id="1" w:author="TrackedAuthor" w:date="2026-04-02T09:00:00Z">'
        '<w:r><w:t>Inserted clause.</w:t></w:r>'
        "</w:ins>"
        '<w:commentRangeEnd w:id="0"/>'
        '<w:r><w:commentReference w:id="0"/></w:r>'
        if include_comments_and_revisions
        else ""
    )

    doc_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:p w:rsidR="00AA11BB" w:rsidP="00CC22DD">
      <w:r w:rsidRPr="00EE33FF"><w:t>Primary agreement text stays intact. </w:t></w:r>
      {collab_body}
    </w:p>
  </w:body>
</w:document>"""

    header_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:hdr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:p w:rsidR="00AA11BB"><w:r><w:t>Section Header Text</w:t></w:r></w:p>
</w:hdr>"""

    settings_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:settings xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:rsids>
    <w:rsidRoot w:val="00AA11BB"/>
    <w:rsid w:val="00AA11BB"/>
    <w:rsid w:val="00CC22DD"/>
  </w:rsids>
</w:settings>"""

    comments_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:comments xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:comment w:id="0" w:author="CommentReviewer" w:date="2026-04-02T09:30:00Z">
    <w:p><w:r><w:t>Editorial remark</w:t></w:r></w:p>
  </w:comment>
</w:comments>"""

    entries: list[tuple[str, bytes]] = [
        ("[Content_Types].xml", ct_xml.encode("utf-8")),
        ("_rels/.rels", root_rels.encode("utf-8")),
        ("word/_rels/document.xml.rels", doc_rels.encode("utf-8")),
        ("word/document.xml", doc_xml.encode("utf-8")),
        ("word/header1.xml", header_xml.encode("utf-8")),
        ("word/styles.xml", b'<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"/>'),
        ("word/settings.xml", settings_xml.encode("utf-8")),
        ("word/comments.xml", comments_xml.encode("utf-8")),
        ("docProps/core.xml", core_xml.encode("utf-8")),
        ("docProps/app.xml", app_xml.encode("utf-8")),
        ("docProps/custom.xml", custom_xml.encode("utf-8")),
        ("docProps/thumbnail.jpeg", b"\xff\xd8\xff\xe0THUMB\xff\xd9"),
        ("customXml/item1.xml", b"<binding><client>DataBind123</client></binding>"),
        ("word/media/logo.png", b"\x89PNG\r\n\x1a\nMEDIA"),
        ("word/embeddings/sheet.bin", b"EMBEDDED_XLS_BLOB"),
    ]
    if include_signatures:
        entries.append(
            ("_xmlsignatures/sig1.xml", b'<Signature xmlns="http://www.w3.org/2000/09/xmldsig#"/>')
        )
    return _build_zip(entries)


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


def test_clean_docx_default_policy_strips_properties_rsids_preserves_customxml_and_verifies_download(
    client: TestClient,
) -> None:
    orig_bytes = _build_rich_cleanable_docx(include_signatures=False)

    resp = client.post(
        "/api/v1/clean/docx",
        files={"file": ("memo.docx", orig_bytes, DOCX_MIME_TYPE)},
    )
    assert resp.status_code == 200
    assert resp.headers["cache-control"] == "no-store"
    assert resp.headers["x-content-type-options"] == "nosniff"
    body = resp.json()

    assert body["original_filename"] == "memo.docx"
    assert body["cleaned_filename"] == "memo_cleaned.docx"
    assert body["options_applied"]["core_properties_cleared"] is True
    assert body["options_applied"]["app_properties_cleared"] is True
    assert body["options_applied"]["custom_properties_removed"] is True
    assert body["options_applied"]["thumbnail_removed"] is True
    assert body["options_applied"]["rsids_stripped"] is True
    # Safe defaults must keep customXml, comments, tracked-change metadata, and embeddings intact
    assert body["options_applied"]["custom_xml_removed"] is False
    assert body["options_applied"]["comments_removed"] is False
    assert body["options_applied"]["revision_metadata_anonymized"] is False
    assert body["options_applied"]["embeddings_removed"] is False

    verif = body["verification"]
    assert verif["verified"] is True
    assert verif["main_text_preserved"] is True
    assert verif["original_text_sha256"] == verif["cleaned_text_sha256"]
    assert verif["cleaned_custom_xml_count"] == 1
    assert verif["cleaned_embedding_count"] == 1
    assert verif["cleaned_identifying_tag_count"] < verif["original_identifying_tag_count"]

    # Download rebuilt DOCX via existing token endpoint
    dl_resp = client.get(body["download"]["download_url"])
    assert dl_resp.status_code == 200
    cleaned_bytes = dl_resp.content
    assert cleaned_bytes != orig_bytes

    # Inspect cleaned DOCX directly and via /forensics/docx to verify zero broken relationships
    reinsp = client.post(
        "/api/v1/inspect/docx",
        files={"file": ("memo_cleaned.docx", cleaned_bytes, DOCX_MIME_TYPE)},
    )
    assert reinsp.status_code == 200
    ib = reinsp.json()
    assert ib["core_properties"]["status"] == "not_present"
    assert ib["app_properties"]["company"] is None
    assert ib["app_properties"]["manager"] is None
    assert ib["app_properties"]["template"] is None
    assert ib["app_properties"]["pages"] == 5  # Technical document stats preserved
    assert ib["custom_properties"]["status"] == "not_present"
    assert ib["collaboration"]["rsid_count"] == 0
    assert ib["collaboration"]["rsid_root"] is None
    # Default-preserved collaboration and resources remain intact
    assert ib["collaboration"]["comment_count"] == 1
    assert ib["collaboration"]["tracked_change_count"] == 1
    assert ib["counts"]["custom_xml_parts"] == 1
    assert ib["counts"]["embedded_objects"] == 1

    with zipfile.ZipFile(BytesIO(cleaned_bytes), "r") as zf:
        names = {n.lower() for n in zf.namelist()}
        assert "word/media/logo.png" in names
        assert "word/styles.xml" in names
        assert "word/header1.xml" in names
        assert "docprops/thumbnail.jpeg" not in names
        assert "docprops/custom.xml" not in names

    foren = client.post(
        "/api/v1/forensics/docx",
        files={"file": ("memo_cleaned.docx", cleaned_bytes, DOCX_MIME_TYPE)},
    )
    assert foren.status_code == 200
    assert foren.json()["opc_topology"]["missing_relationship_targets"] == []
    assert foren.json()["opc_topology"]["orphan_parts"] == []


def test_clean_docx_explicit_options_anonymize_revisions_and_strip_optional_targets(
    client: TestClient,
) -> None:
    orig_bytes = _build_rich_cleanable_docx(include_signatures=False)

    resp = client.post(
        "/api/v1/clean/docx",
        files={"file": ("full_scrub.docx", orig_bytes, DOCX_MIME_TYPE)},
        data={
            "remove_custom_xml": "true",
            "remove_comments": "true",
            "anonymize_revision_metadata": "true",
            "remove_embeddings": "true",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["cleaning_status"] == "cleaned_verified"
    assert body["verification"]["verified"] is True
    assert body["verification"]["status"] == "verified_clean"
    assert body["verification"]["main_text_preserved"] is True
    assert body["verification"]["cleaned_identifying_tag_count"] == 0
    assert body["verification"]["cleaned_custom_xml_count"] == 0
    assert body["verification"]["cleaned_embedding_count"] == 0

    cleaned_bytes = client.get(body["download"]["download_url"]).content
    with zipfile.ZipFile(BytesIO(cleaned_bytes), "r") as zf:
        doc_xml = zf.read("word/document.xml").decode("utf-8")
        # Tracked revision <w:ins> remains intact with visible text preserved while author/date are cleared
        assert "Inserted clause." in doc_xml
        assert "TrackedAuthor" not in doc_xml
        assert "2026-04-02T09:00:00Z" not in doc_xml
        assert "Primary agreement text stays intact." in doc_xml

    foren = client.post(
        "/api/v1/forensics/docx",
        files={"file": ("full_scrub_cleaned.docx", cleaned_bytes, DOCX_MIME_TYPE)},
    )
    assert foren.status_code == 200
    assert foren.json()["structural_status"] == "intact"


def test_clean_docx_signed_document_requires_acknowledgment_then_strips_signatures(
    client: TestClient,
) -> None:
    signed_docx = _build_rich_cleanable_docx(include_signatures=True)

    # Without explicit acknowledgment -> 422
    r_blocked = client.post(
        "/api/v1/clean/docx",
        files={"file": ("signed.docx", signed_docx, DOCX_MIME_TYPE)},
    )
    assert r_blocked.status_code == 422
    assert r_blocked.json()["detail"]["code"] == "DOCX_SIGNED_REQUIRES_ACKNOWLEDGMENT"

    # With acknowledgment -> strips _xmlsignatures and reports signature_impact
    r_ok = client.post(
        "/api/v1/clean/docx",
        files={"file": ("signed.docx", signed_docx, DOCX_MIME_TYPE)},
        data={"acknowledge_signature_invalidation": "true"},
    )
    assert r_ok.status_code == 200
    body = r_ok.json()
    sig = body["signature_impact"]
    assert sig["had_signatures"] is True
    assert sig["signature_count_before"] == 1
    assert sig["acknowledged_invalidation"] is True
    assert sig["signatures_stripped_or_invalidated"] is True
    assert "invalidated" in sig["note"].lower()

    cleaned_bytes = client.get(body["download"]["download_url"]).content
    reinsp = client.post(
        "/api/v1/inspect/docx",
        files={"file": ("signed_cleaned.docx", cleaned_bytes, DOCX_MIME_TYPE)},
    ).json()
    assert reinsp["security"]["has_digital_signatures"] is False


def test_clean_docx_validation_errors_and_upload_file_closed(
    client: TestClient,
) -> None:
    enc_ole2 = OLE2_MAGIC + "EncryptionInfo".encode("utf-16-le") + "EncryptedPackage".encode("utf-16-le")
    r_enc = client.post("/api/v1/clean/docx", files={"file": ("locked.docx", enc_ole2, DOCX_MIME_TYPE)})
    assert r_enc.status_code == 422
    assert r_enc.json()["detail"]["code"] == "DOCX_ENCRYPTED_PASSWORD_REQUIRED"

    assert client.post("/api/v1/clean/docx", files={"file": ("empty.docx", b"", DOCX_MIME_TYPE)}).status_code == 400
    assert client.post("/api/v1/clean/docx", files={"file": ("bad.docx", b"not zip", DOCX_MIME_TYPE)}).status_code == 415

    class TrackingUploadFile(StarletteUploadFile):
        closed_flag = False

        async def close(self) -> None:
            self.closed_flag = True
            await super().close()

    upload = TrackingUploadFile(filename="bad.docx", file=BytesIO(b"PK\x03\x04broken"))
    with pytest.raises(Exception):
        asyncio.run(
            clean_docx(
                response=Response(),
                file=upload,
                settings=Settings(environment="development"),
                store=CleanedFileStore(),
            )
        )
    assert upload.closed_flag is True
