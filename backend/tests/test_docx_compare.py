"""Comprehensive tests for Stage 9B Phase 3 DOCX Comparison (POST /api/v1/compare/docx)."""

import asyncio
from io import BytesIO
import time
import zipfile

from fastapi import Response
from fastapi.testclient import TestClient
import pytest
from starlette.datastructures import UploadFile as StarletteUploadFile

from app.api.routes.compare import compare_docx
from app.core.config import Settings
from app.main import create_app
from app.services.docx_common import DOCX_MIME_TYPE
from tests.test_docx_clean import _build_rich_cleanable_docx


def _build_docx_variant(
    *,
    body_text: str = "Standard contract body.",
    creator: str | None = "Alice",
    company: str | None = "Acme",
    custom_props: list[tuple[str, str]] | None = None,
    compression: int = zipfile.ZIP_DEFLATED,
) -> bytes:
    overrides = [
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
    ]
    rels = [
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
    ]
    entries: list[tuple[str, bytes]] = []

    if creator is not None:
        overrides.append(
            '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
        )
        rels.append(
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
        )
        entries.append(
            (
                "docProps/core.xml",
                (
                    '<?xml version="1.0" encoding="UTF-8"?>'
                    '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
                    'xmlns:dc="http://purl.org/dc/elements/1.1/">'
                    f"<dc:creator>{creator}</dc:creator></cp:coreProperties>"
                ).encode("utf-8"),
            )
        )

    if company is not None:
        overrides.append(
            '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>'
        )
        rels.append(
            '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>'
        )
        entries.append(
            (
                "docProps/app.xml",
                (
                    '<?xml version="1.0" encoding="UTF-8"?>'
                    '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
                    f"<Company>{company}</Company><Pages>2</Pages></Properties>"
                ).encode("utf-8"),
            )
        )

    if custom_props:
        overrides.append(
            '<Override PartName="/docProps/custom.xml" ContentType="application/vnd.openxmlformats-officedocument.custom-properties+xml"/>'
        )
        rels.append(
            '<Relationship Id="rId4" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/custom-properties" Target="docProps/custom.xml"/>'
        )
        props_xml = "".join(
            f'<property fmtid="{{D5CDD505-2E9C-101B-9397-08002B2CF9AE}}" pid="{i + 2}" name="{k}">'
            f"<vt:lpwstr>{v}</vt:lpwstr></property>"
            for i, (k, v) in enumerate(custom_props)
        )
        entries.append(
            (
                "docProps/custom.xml",
                (
                    '<?xml version="1.0" encoding="UTF-8"?>'
                    '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/custom-properties" '
                    'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
                    f"{props_xml}</Properties>"
                ).encode("utf-8"),
            )
        )

    ct_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        + "".join(overrides)
        + "</Types>"
    ).encode("utf-8")
    rels_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        + "".join(rels)
        + "</Relationships>"
    ).encode("utf-8")
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body><w:p><w:r><w:t>{body_text}</w:t></w:r></w:p></w:body></w:document>"
    ).encode("utf-8")

    buf = BytesIO()
    with zipfile.ZipFile(buf, "w", compression=compression) as zf:
        zf.writestr("[Content_Types].xml", ct_xml)
        zf.writestr("_rels/.rels", rels_xml)
        zf.writestr("word/document.xml", doc_xml)
        for name, raw in entries:
            zf.writestr(name, raw)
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


def test_compare_docx_binary_identical_files(client: TestClient) -> None:
    doc = _build_rich_cleanable_docx()
    resp = client.post(
        "/api/v1/compare/docx",
        files=[
            ("file_a", ("a.docx", doc, DOCX_MIME_TYPE)),
            ("file_b", ("b.docx", doc, DOCX_MIME_TYPE)),
        ],
    )
    assert resp.status_code == 200
    assert resp.headers["cache-control"] == "no-store"
    assert resp.headers["x-content-type-options"] == "nosniff"
    body = resp.json()
    assert body["verdict"] == "binary_identical"
    assert body["binary"]["binary_equal"] is True
    assert body["binary"]["sha256_match"] is True
    assert body["content_comparison"]["text_content_equal"] is True
    assert body["content_comparison"]["metadata_equal"] is True
    assert body["summary"]["difference_count"] == 0


def test_compare_docx_original_vs_cleaned_same_text_different_metadata(
    client: TestClient,
) -> None:
    orig = _build_rich_cleanable_docx()
    clean_resp = client.post(
        "/api/v1/clean/docx",
        files={"file": ("memo.docx", orig, DOCX_MIME_TYPE)},
    )
    assert clean_resp.status_code == 200
    cleaned = client.get(clean_resp.json()["download"]["download_url"]).content

    cmp_resp = client.post(
        "/api/v1/compare/docx",
        files=[
            ("file_a", ("memo.docx", orig, DOCX_MIME_TYPE)),
            ("file_b", ("memo_cleaned.docx", cleaned, DOCX_MIME_TYPE)),
        ],
    )
    assert cmp_resp.status_code == 200
    body = cmp_resp.json()
    assert body["verdict"] == "different_files_same_text_different_metadata"
    assert body["binary"]["binary_equal"] is False
    assert body["binary"]["sha256_match"] is False
    assert body["content_comparison"]["text_content_equal"] is True
    assert body["content_comparison"]["metadata_equal"] is False
    assert body["summary"]["identifying_differences_count"] > 0
    assert body["summary"]["removed_count"] > 0


def test_compare_docx_distinguishes_text_equality_from_binary_and_metadata_equality(
    client: TestClient,
) -> None:
    # 1. Different ZIP compression (DEFLATED vs STORED), same text, same metadata
    doc_deflated = _build_docx_variant(compression=zipfile.ZIP_DEFLATED)
    time.sleep(0.01)
    doc_stored = _build_docx_variant(compression=zipfile.ZIP_STORED)
    r_same = client.post(
        "/api/v1/compare/docx",
        files=[
            ("file_a", ("deflated.docx", doc_deflated, DOCX_MIME_TYPE)),
            ("file_b", ("stored.docx", doc_stored, DOCX_MIME_TYPE)),
        ],
    )
    assert r_same.status_code == 200
    b_same = r_same.json()
    assert b_same["verdict"] == "different_files_same_text_same_metadata"
    assert b_same["binary"]["binary_equal"] is False
    assert b_same["content_comparison"]["text_content_equal"] is True
    assert b_same["content_comparison"]["metadata_equal"] is True

    # 2. Different text, identical metadata
    doc_text_1 = _build_docx_variant(body_text="Version one visible text.")
    doc_text_2 = _build_docx_variant(body_text="Version two visible text.")
    r_text = client.post(
        "/api/v1/compare/docx",
        files=[
            ("file_a", ("v1.docx", doc_text_1, DOCX_MIME_TYPE)),
            ("file_b", ("v2.docx", doc_text_2, DOCX_MIME_TYPE)),
        ],
    )
    assert r_text.status_code == 200
    b_text = r_text.json()
    assert b_text["verdict"] == "different_files_different_text_same_metadata"
    assert b_text["content_comparison"]["text_content_equal"] is False
    assert b_text["content_comparison"]["metadata_equal"] is True


def test_compare_docx_missing_added_changed_and_duplicate_custom_tags(
    client: TestClient,
) -> None:
    doc_a = _build_docx_variant(
        creator="Alice",
        company="Company A",
        custom_props=[("Label", "FirstA"), ("Label", "SecondA"), ("OnlyA", "1")],
    )
    doc_b = _build_docx_variant(
        creator="Alice",
        company=None,
        custom_props=[("Label", "FirstA"), ("Label", "SecondB"), ("OnlyB", "2")],
    )

    resp = client.post(
        "/api/v1/compare/docx",
        files=[
            ("file_a", ("a.docx", doc_a, DOCX_MIME_TYPE)),
            ("file_b", ("b.docx", doc_b, DOCX_MIME_TYPE)),
        ],
    )
    assert resp.status_code == 200
    body = resp.json()
    diff = body["metadata_diff"]

    removed_names = {e["qualified_name"] for e in diff["removed"]}
    added_names = {e["qualified_name"] for e in diff["added"]}
    changed_entries = {(e["qualified_name"], e["occurrence"]): e for e in diff["changed"]}

    assert "AppProperties:Company" in removed_names
    assert "CustomProperties:OnlyA" in removed_names
    assert "CustomProperties:OnlyB" in added_names
    # Duplicate tag CustomProperties:Label preserves occurrence #2 diff while occurrence #1 matches
    assert ("CustomProperties:Label", 2) in changed_entries
    assert changed_entries[("CustomProperties:Label", 2)]["value_a"] == "SecondA"
    assert changed_entries[("CustomProperties:Label", 2)]["value_b"] == "SecondB"


def test_compare_docx_errors_resource_limits_and_closes_both_uploads(
    client: TestClient,
) -> None:
    valid = _build_docx_variant()

    # Invalid file in slot B reports field="file_b"
    r_bad = client.post(
        "/api/v1/compare/docx",
        files=[
            ("file_a", ("a.docx", valid, DOCX_MIME_TYPE)),
            ("file_b", ("bad.docx", b"not a zip", DOCX_MIME_TYPE)),
        ],
    )
    assert r_bad.status_code == 415
    assert r_bad.json()["detail"]["details"]["field"] == "file_b"

    # Malformed ZIP in slot A reports field="file_a"
    r_mal = client.post(
        "/api/v1/compare/docx",
        files=[
            ("file_a", ("corrupt.docx", b"PK\x03\x04bad", DOCX_MIME_TYPE)),
            ("file_b", ("b.docx", valid, DOCX_MIME_TYPE)),
        ],
    )
    assert r_mal.status_code == 422
    assert r_mal.json()["detail"]["details"]["field"] == "file_a"

    class TrackingUploadFile(StarletteUploadFile):
        closed_flag = False

        async def close(self) -> None:
            self.closed_flag = True
            await super().close()

    up_a = TrackingUploadFile(filename="a.docx", file=BytesIO(b"bad"))
    up_b = TrackingUploadFile(filename="b.docx", file=BytesIO(valid))
    with pytest.raises(Exception):
        asyncio.run(
            compare_docx(
                response=Response(),
                file_a=up_a,
                file_b=up_b,
                settings=Settings(environment="development"),
            )
        )
    assert up_a.closed_flag is True
    assert up_b.closed_flag is True
