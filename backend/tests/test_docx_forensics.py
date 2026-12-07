"""Comprehensive tests for Stage 9B Phase 2 DOCX Forensics (POST /api/v1/forensics/docx)."""

import asyncio
from io import BytesIO
from pathlib import Path
import zipfile

from fastapi import Response
from fastapi.testclient import TestClient
import pytest
from starlette.datastructures import UploadFile as StarletteUploadFile

from app.api.routes.forensics import analyze_docx
from app.core.config import Settings
from app.main import create_app
from app.services.docx_common import DOCX_MIME_TYPE, OLE2_MAGIC

CLEAN_CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>"""

CLEAN_ROOT_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""

CLEAN_DOC_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:p><w:r><w:t>Clean intact body text.</w:t></w:r></w:p>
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


def test_forensics_docx_intact_clean_package_and_security_headers(
    client: TestClient,
) -> None:
    clean_docx = _build_zip(
        [
            ("[Content_Types].xml", CLEAN_CONTENT_TYPES.encode("utf-8")),
            ("_rels/.rels", CLEAN_ROOT_RELS.encode("utf-8")),
            ("word/document.xml", CLEAN_DOC_XML.encode("utf-8")),
        ]
    )
    resp = client.post(
        "/api/v1/forensics/docx",
        files={"file": ("intact.docx", clean_docx, DOCX_MIME_TYPE)},
    )
    assert resp.status_code == 200
    assert resp.headers["cache-control"] == "no-store"
    assert resp.headers["x-content-type-options"] == "nosniff"
    body = resp.json()
    assert body["status"] == "ok"
    assert body["structural_status"] == "intact"
    assert body["zip_structure"]["crc_errors"] == []
    assert body["opc_topology"]["has_content_types"] is True
    assert body["opc_topology"]["has_root_rels"] is True
    assert body["opc_topology"]["has_main_document"] is True
    assert body["opc_topology"]["orphan_parts"] == []
    assert body["opc_topology"]["missing_relationship_targets"] == []
    assert body["counts"]["critical_count"] == 0
    assert body["counts"]["warning_count"] == 0


def test_forensics_docx_macros_dde_external_unc_embeddings_signatures_never_executed(
    client: TestClient, tmp_path: Path
) -> None:
    sentinel = tmp_path / "never_created_by_dde.txt"
    ct_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Default Extension="bin" ContentType="application/vnd.ms-office.vbaProject"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.ms-word.document.macroEnabled.main+xml"/>
</Types>"""

    root_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""

    doc_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rIdExt" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" Target="\\\\10.0.0.9\\share\\beacon" TargetMode="External"/>
  <Relationship Id="rIdEmb" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/oleObject" Target="embeddings/oleObject1.bin"/>
  <Relationship Id="rIdAx" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/control" Target="activeX/activeX1.xml"/>
</Relationships>"""

    settings_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rIdTpl" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/attachedTemplate" Target="https://evil.invalid/template.dotm" TargetMode="External"/>
</Relationships>"""

    doc_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:p>
      <w:r><w:instrText> DDEAUTO cmd "/c echo pwn > {sentinel}" </w:instrText></w:r>
    </w:p>
  </w:body>
</w:document>"""

    settings_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:settings xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
  xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <w:attachedTemplate r:id="rIdTpl"/>
</w:settings>"""

    active_docx = _build_zip(
        [
            ("[Content_Types].xml", ct_xml.encode("utf-8")),
            ("_rels/.rels", root_rels.encode("utf-8")),
            ("word/_rels/document.xml.rels", doc_rels.encode("utf-8")),
            ("word/_rels/settings.xml.rels", settings_rels.encode("utf-8")),
            ("word/document.xml", doc_xml.encode("utf-8")),
            ("word/settings.xml", settings_xml.encode("utf-8")),
            ("word/vbaProject.bin", b"FAKE_VBA_PAYLOAD"),
            ("word/embeddings/oleObject1.bin", b"FAKE_OLE_OBJECT"),
            ("word/activeX/activeX1.xml", b"<ocx/>"),
            ("_xmlsignatures/sig1.xml", b'<Signature xmlns="http://www.w3.org/2000/09/xmldsig#"/>'),
        ]
    )

    resp = client.post(
        "/api/v1/forensics/docx",
        files={"file": ("suspect.docx", active_docx, DOCX_MIME_TYPE)},
    )
    assert resp.status_code == 200
    assert not sentinel.exists()
    body = resp.json()
    assert body["structural_status"] == "minor_anomalies"

    ind = body["indicators"]
    assert ind["has_macros_or_vba"] is True
    assert ind["has_activex"] is True
    assert ind["has_external_relationships"] is True
    assert ind["has_unc_external_targets"] is True
    assert ind["has_remote_template"] is True
    assert ind["has_dde_or_external_fields"] is True
    assert ind["embedded_object_count"] == 1
    assert ind["has_signatures"] is True

    finding_ids = {f["id"] for f in body["findings"]}
    assert "DOCX_VBA_MACROS_DETECTED" in finding_ids
    assert "DOCX_ACTIVEX_DETECTED" in finding_ids
    assert "DOCX_EXTERNAL_RELATIONSHIPS" in finding_ids
    assert "DOCX_SUSPICIOUS_FIELD_CODES" in finding_ids
    assert "DOCX_EMBEDDED_OBJECTS" in finding_ids
    assert "DOCX_DIGITAL_SIGNATURES_PRESENT" in finding_ids


def test_forensics_docx_corrupt_crc_prefix_trailing_missing_and_orphan_parts(
    client: TestClient,
) -> None:
    # 1. Corrupt CRC-32 + prefix + trailing bytes
    base = bytearray(
        _build_zip(
            [
                ("[Content_Types].xml", CLEAN_CONTENT_TYPES.encode("utf-8")),
                ("_rels/.rels", CLEAN_ROOT_RELS.encode("utf-8")),
                ("word/document.xml", CLEAN_DOC_XML.encode("utf-8")),
                ("word/extra.txt", b"Hello checksum integrity check!"),
            ]
        )
    )
    # Flip a byte inside word/extra.txt compressed payload without updating CRC-32
    idx = base.find(b"word/extra.txt")
    assert idx != -1
    # Corrupt last few bytes right before central directory PK\x01\x02
    cd_start = base.find(b"PK\x01\x02")
    base[cd_start - 3] ^= 0xFF
    wrapped = b"JUNKPREFIX" + bytes(base) + b"TRAILING_PAYLOAD_DATA"

    resp_crc = client.post(
        "/api/v1/forensics/docx",
        files={"file": ("corrupt.docx", wrapped, DOCX_MIME_TYPE)},
    )
    assert resp_crc.status_code == 200
    body_crc = resp_crc.json()
    assert body_crc["structural_status"] == "corrupted_or_truncated"
    assert body_crc["zip_structure"]["leading_bytes_before_zip"] == len(b"JUNKPREFIX")
    assert body_crc["zip_structure"]["trailing_bytes_after_eocd"] == len(b"TRAILING_PAYLOAD_DATA")
    assert len(body_crc["zip_structure"]["crc_errors"]) >= 1
    finding_ids = {f["id"] for f in body_crc["findings"]}
    assert "DOCX_LEADING_BYTES_BEFORE_ZIP" in finding_ids
    assert "DOCX_TRAILING_BYTES_AFTER_EOCD" in finding_ids

    # 2. Missing OPC parts, broken internal relationship target, and orphan unreferenced part
    broken_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
  <Relationship Id="rIdMissing" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="word/missing_styles.xml"/>
</Relationships>"""
    broken_pkg = _build_zip(
        [
            ("_rels/.rels", broken_rels.encode("utf-8")),
            ("word/document.xml", CLEAN_DOC_XML.encode("utf-8")),
            ("word/unreferenced_orphan.bin", b"ORPHAN"),
        ]
    )
    resp_opc = client.post(
        "/api/v1/forensics/docx",
        files={"file": ("missing_opc.docx", broken_pkg, DOCX_MIME_TYPE)},
    )
    assert resp_opc.status_code == 200
    body_opc = resp_opc.json()
    assert body_opc["structural_status"] == "corrupted_or_truncated"
    assert body_opc["opc_topology"]["has_content_types"] is False
    assert "word/missing_styles.xml" in body_opc["opc_topology"]["missing_relationship_targets"]
    assert "word/unreferenced_orphan.bin" in body_opc["opc_topology"]["orphan_parts"]


def test_forensics_docx_metadata_date_author_and_revision_anomalies(
    client: TestClient,
) -> None:
    core_xml = """<?xml version="1.0" encoding="UTF-8"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
  xmlns:dc="http://purl.org/dc/elements/1.1/"
  xmlns:dcterms="http://purl.org/dc/terms/">
  <dc:creator>Alice Origin</dc:creator>
  <cp:lastModifiedBy>Bob Modifier</cp:lastModifiedBy>
  <cp:revision>1</cp:revision>
  <dcterms:created>2026-06-15T12:00:00Z</dcterms:created>
  <dcterms:modified>2025-01-01T12:00:00Z</dcterms:modified>
</cp:coreProperties>"""

    app_xml = """<?xml version="1.0" encoding="UTF-8"?>
<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">
  <TotalTime>600</TotalTime>
</Properties>"""

    root_rels = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>
  <Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>
</Relationships>"""

    anomaly_docx = _build_zip(
        [
            ("[Content_Types].xml", CLEAN_CONTENT_TYPES.encode("utf-8")),
            ("_rels/.rels", root_rels.encode("utf-8")),
            ("word/document.xml", CLEAN_DOC_XML.encode("utf-8")),
            ("docProps/core.xml", core_xml.encode("utf-8")),
            ("docProps/app.xml", app_xml.encode("utf-8")),
            ("customXml/item1.xml", b"<meta>hidden</meta>"),
        ]
    )
    resp = client.post(
        "/api/v1/forensics/docx",
        files={"file": ("anomalies.docx", anomaly_docx, DOCX_MIME_TYPE)},
    )
    assert resp.status_code == 200
    body = resp.json()
    ids = {f["id"] for f in body["findings"]}
    assert "DOCX_MODIFIED_BEFORE_CREATED" in ids
    assert "DOCX_AUTHOR_MODIFIER_DIFFER" in ids
    assert "DOCX_REVISION_TIME_INCONSISTENCY" in ids
    assert "DOCX_HIDDEN_CUSTOM_STORES" in ids


def test_forensics_docx_encrypted_resource_limits_errors_and_upload_cleanup(
    client: TestClient,
) -> None:
    # Encrypted OLE2 returns partial encrypted_locked rather than crash
    enc_ole2 = OLE2_MAGIC + "EncryptionInfo".encode("utf-16-le") + "EncryptedPackage".encode("utf-16-le")
    r_enc = client.post("/api/v1/forensics/docx", files={"file": ("locked.docx", enc_ole2, DOCX_MIME_TYPE)})
    assert r_enc.status_code == 200
    assert r_enc.json()["structural_status"] == "encrypted_locked"
    assert r_enc.json()["status"] == "partial"

    # Non-DOCX rejected cleanly with 415
    assert client.post("/api/v1/forensics/docx", files={"file": ("plain.docx", b"hello world", DOCX_MIME_TYPE)}).status_code == 415

    # ZIP bomb compression ratio rejected cleanly with 422
    bomb_docx = _build_zip(
        [
            ("[Content_Types].xml", CLEAN_CONTENT_TYPES.encode("utf-8")),
            ("_rels/.rels", CLEAN_ROOT_RELS.encode("utf-8")),
            ("word/document.xml", CLEAN_DOC_XML.encode("utf-8")),
            ("word/media/bomb.bin", b"\x00" * 500_000),
        ]
    )
    r_bomb = client.post("/api/v1/forensics/docx", files={"file": ("bomb.docx", bomb_docx, DOCX_MIME_TYPE)})
    assert r_bomb.status_code == 422
    assert r_bomb.json()["detail"]["code"] == "DOCX_RESOURCE_LIMIT_EXCEEDED"

    # Empty upload -> 400 and UploadFile closed
    class TrackingUploadFile(StarletteUploadFile):
        closed_flag = False

        async def close(self) -> None:
            self.closed_flag = True
            await super().close()

    upload = TrackingUploadFile(filename="empty.docx", file=BytesIO(b""))
    with pytest.raises(Exception):
        asyncio.run(
            analyze_docx(
                response=Response(),
                file=upload,
                settings=Settings(environment="development"),
            )
        )
    assert upload.closed_flag is True
