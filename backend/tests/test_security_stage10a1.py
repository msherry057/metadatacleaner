"""Stage 10A-1 regression tests: event-loop protection, request limits, resource caps, and safe parsing."""

import asyncio
from io import BytesIO
import time
from unittest.mock import patch
import xml.etree.ElementTree as ET
import zipfile
import zlib

import httpx
from fastapi.testclient import TestClient
import pikepdf
import pytest

from app.core.config import Settings
from app.main import create_app
from app.services.cleaned_file_store import CleanedFileStore, get_cleaned_file_store
from app.services.docx_common import (
    MAX_DOCX_TEXT_XML_DEPTH,
    DocxTextDepthExceededError,
    _extract_element_text_tokens,
)
from app.services.file_validation import CleanedFileTooLargeError, FileValidationError
from app.services.pdf_common import extract_catalog_xmp, parse_xmp_xml_bytes
from tests.fixtures import build_minimal_png
from tests.fixtures_pdf import build_minimal_clean_pdf


def _build_minimal_docx(*, extra_body_xml: str = "<w:p><w:r><w:t>Hello Stage 10A-1</w:t></w:r></w:p>") -> bytes:
    ct_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-officedocument.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
  <Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>
</Types>"""
    root_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>
</Relationships>"""
    core_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
  xmlns:dc="http://purl.org/dc/elements/1.1/">
  <dc:creator>Security Audit Author</dc:creator>
</cp:coreProperties>"""
    doc_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    {extra_body_xml}
  </w:body>
</w:document>"""

    buf = BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", ct_xml)
        zf.writestr("_rels/.rels", root_rels)
        zf.writestr("docProps/core.xml", core_xml)
        zf.writestr("word/document.xml", doc_xml)
    return buf.getvalue()


def _build_deeply_nested_docx(depth: int) -> bytes:
    opening = "".join("<w:sdt><w:sdtContent>" for _ in range(depth))
    closing = "".join("</w:sdtContent></w:sdt>" for _ in range(depth))
    return _build_minimal_docx(
        extra_body_xml=f"{opening}<w:p><w:r><w:t>Deep Nested Text</w:t></w:r></w:p>{closing}"
    )


def _build_compressed_xmp_pdf(uncompressed_xmp: bytes) -> bytes:
    compressed = zlib.compress(uncompressed_xmp, level=9)
    objs = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R /Metadata 4 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] >>\nendobj\n",
        (
            f"4 0 obj\n<< /Type /Metadata /Subtype /XML /Filter /FlateDecode /Length {len(compressed)} >>\nstream\n".encode("ascii")
            + compressed
            + b"\nendstream\nendobj\n"
        ),
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objs:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(out)


def test_event_loop_stays_responsive_for_health_and_downloads_during_processing() -> None:
    app = create_app(
        settings=Settings(
            environment="development",
            max_concurrent_processing=2,
            rate_limit_enabled=False,
        )
    )
    store = CleanedFileStore(ttl_seconds=60, max_items=10, max_total_bytes=1024 * 1024)
    app.dependency_overrides[get_cleaned_file_store] = lambda: store
    stored = store.put(
        filename="ready.docx",
        mime_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        content=b"cleaned-output-bytes",
    )
    pdf_bytes = build_minimal_clean_pdf()

    def slow_inspect(*_args, **_kwargs):
        time.sleep(0.35)
        from app.services.pdf_inspector import inspect_uploaded_pdf as real_inspect

        return real_inspect(*_args, **_kwargs)

    async def scenario() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            with patch("app.api.routes.inspect.inspect_uploaded_pdf", side_effect=slow_inspect):
                processing_task = asyncio.create_task(
                    client.post(
                        "/api/v1/inspect/pdf",
                        files={"file": ("slow.pdf", pdf_bytes, "application/pdf")},
                    )
                )
                await asyncio.sleep(0.05)

                t0 = time.monotonic()
                health_resp, download_resp = await asyncio.gather(
                    client.get("/api/v1/health"),
                    client.get(f"/api/v1/clean/download/{stored.token}"),
                )
                elapsed = time.monotonic() - t0

                assert health_resp.status_code == 200
                assert download_resp.status_code == 200
                assert download_resp.content == b"cleaned-output-bytes"
                # Must finish far sooner than the 0.35s blocking worker inside threadpool.
                assert elapsed < 0.25

                proc_resp = await processing_task
                assert proc_resp.status_code == 200

    asyncio.run(scenario())


def test_request_size_limit_rejects_oversized_content_length_and_chunked_streams() -> None:
    app = create_app(
        settings=Settings(
            environment="development",
            max_upload_size_bytes=2048,
            max_multipart_overhead_bytes=4096,
            max_report_request_bytes=4096,
            rate_limit_enabled=False,
        )
    )
    client = TestClient(app)

    # 1. Content-Length over upload limit (2048 + 4096 = 6144 bytes) rejected pre-handler with 413
    oversized_payload = b"P" * 7000
    with patch("app.api.routes.inspect.read_upload_with_limit") as mocked_reader:
        r_upload = client.post(
            "/api/v1/inspect/pdf",
            files={"file": ("too_big.pdf", oversized_payload, "application/pdf")},
        )
        assert r_upload.status_code == 413
        assert r_upload.json()["detail"]["code"] == "PAYLOAD_TOO_LARGE"
        assert r_upload.headers.get("x-content-type-options") == "nosniff"
        mocked_reader.assert_not_called()

    # 2. Content-Length over report limit rejected pre-handler with 413
    huge_report = {
        "report_type": "combined",
        "format": "json",
        "padding": "X" * 5000,
    }
    r_report = client.post("/api/v1/reports/export", json=huge_report)
    assert r_report.status_code == 413
    assert r_report.json()["detail"]["code"] == "PAYLOAD_TOO_LARGE"

    # 3. Streaming / chunked body WITHOUT Content-Length exceeding limit rejected with 413
    async def chunked_overflow() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as async_client:
            async def body_stream():
                for _ in range(10):
                    yield b"Z" * 1024

            resp = await async_client.post(
                "/api/v1/reports/export",
                content=body_stream(),
                headers={"Content-Type": "application/json"},
            )
            assert resp.status_code == 413
            assert resp.json()["detail"]["code"] == "PAYLOAD_TOO_LARGE"
            assert resp.headers.get("x-content-type-options") == "nosniff"

    asyncio.run(chunked_overflow())

    # 4. Small valid upload under limit still succeeds
    small_png = build_minimal_png(width=4, height=4)
    assert len(small_png) < 2048
    r_ok = client.post(
        "/api/v1/forensics/analyze",
        files={"file": ("small.png", small_png, "image/png")},
    )
    assert r_ok.status_code == 200


def test_default_upload_limit_is_10_mb_and_rejects_oversized_files_before_processing() -> None:
    from app.services.file_validation import FileTooLargeError

    default_settings = Settings(_env_file=None)
    assert default_settings.max_upload_size_bytes == 10 * 1024 * 1024

    err = FileTooLargeError(size_bytes=10 * 1024 * 1024 + 1, max_bytes=default_settings.max_upload_size_bytes)
    assert "Maximum file size: 10 MB" in err.message

    client = TestClient(create_app(settings=default_settings))
    # Just over 10 MB (+ multipart overhead > 11 MB) is rejected pre-handler with 413.
    oversized_bytes = b"A" * (11 * 1024 * 1024 + 2048)
    with patch("app.api.routes.inspect.inspect_uploaded_image") as mocked_inspect:
        resp = client.post(
            "/api/v1/inspect/image",
            files={"file": ("huge.jpg", oversized_bytes, "image/jpeg")},
        )
        assert resp.status_code == 413
        assert resp.json()["detail"]["code"] == "PAYLOAD_TOO_LARGE"
        mocked_inspect.assert_not_called()


def test_concurrency_limiter_returns_503_when_saturated_and_releases_slot() -> None:
    app = create_app(
        settings=Settings(
            environment="development",
            max_concurrent_processing=1,
            processing_acquire_timeout_seconds=0.05,
            rate_limit_enabled=False,
        )
    )
    docx_bytes = _build_minimal_docx(
        extra_body_xml="".join(
            f"<w:p><w:r><w:t>Line {i}: {hash(str(i)) * 17}</w:t></w:r></w:p>"
            for i in range(120)
        )
    )

    def slow_docx(*args, **kwargs):
        time.sleep(0.25)
        from app.services.docx_inspector import inspect_uploaded_docx as real_inspect

        return real_inspect(*args, **kwargs)

    async def scenario() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            with patch("app.api.routes.inspect.inspect_uploaded_docx", side_effect=slow_docx):
                t1 = asyncio.create_task(
                    client.post(
                        "/api/v1/inspect/docx",
                        files={
                            "file": (
                                "one.docx",
                                docx_bytes,
                                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                            )
                        },
                    )
                )
                await asyncio.sleep(0.03)
                r2 = await client.post(
                    "/api/v1/inspect/docx",
                    files={
                        "file": (
                            "two.docx",
                            docx_bytes,
                            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        )
                    },
                )
                r1 = await t1

                assert r1.status_code == 200
                assert r2.status_code == 503
                assert r2.json()["detail"]["code"] == "SERVER_BUSY"
                assert r2.json()["detail"]["details"]["scope"] == "process_local"
                assert r2.headers.get("retry-after") == "2"

        # Subsequent request after slot release must succeed.
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            r3 = await client.post(
                "/api/v1/inspect/docx",
                files={
                    "file": (
                        "three.docx",
                        docx_bytes,
                        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    )
                },
            )
            assert r3.status_code == 200

    asyncio.run(scenario())


def test_rate_limiter_enforces_429_and_exempts_health_plus_security_headers() -> None:
    app = create_app(
        settings=Settings(
            environment="development",
            rate_limit_enabled=True,
            rate_limit_requests=2,
            rate_limit_window_seconds=60,
        )
    )
    client = TestClient(app)

    r1 = client.get("/api/v1/clean/download/token_one")
    r2 = client.get("/api/v1/clean/download/token_two")
    r3 = client.get("/api/v1/clean/download/token_three")

    assert r1.status_code == 404
    assert r2.status_code == 404
    assert r3.status_code == 429
    assert r3.json()["detail"]["code"] == "RATE_LIMIT_EXCEEDED"
    assert r3.json()["detail"]["details"]["scope"] == "process_local"
    assert int(r3.headers["retry-after"]) >= 1
    assert r3.headers.get("x-content-type-options") == "nosniff"
    assert r3.headers.get("cache-control") == "no-store"

    # Health endpoints remain exempt even while IP bucket is exhausted
    h1 = client.get("/health")
    h2 = client.get("/api/v1/health")
    assert h1.status_code == 200
    assert h2.status_code == 200
    assert h2.headers.get("x-frame-options") == "DENY"
    assert h2.headers.get("referrer-policy") == "strict-origin-when-cross-origin"


def test_pdf_xmp_bounded_flatedecode_and_dtd_entity_blocking() -> None:
    # 1. Compressed XMP bomb (compresses 128 KB down to ~250 bytes)
    huge_xmp = b'<x:xmpmeta xmlns:x="adobe:ns:meta/">' + (b"A" * (128 * 1024)) + b"</x:xmpmeta>"
    pdf_bytes = _build_compressed_xmp_pdf(huge_xmp)

    with pikepdf.open(BytesIO(pdf_bytes)) as pdf:
        summary = extract_catalog_xmp(pdf, max_xmp_bytes=4096)
        assert summary.status == "truncated"
        assert summary.present is True
        assert summary.truncated is True
        assert summary.packet_bytes <= 4097
        assert any("aborted" in w.lower() or "exceeded" in w.lower() for w in summary.parse_warnings)

    # Full endpoint integration with pdf_max_xmp_bytes=4096
    app = create_app(
        settings=Settings(
            environment="development",
            pdf_max_xmp_bytes=4096,
            rate_limit_enabled=False,
        )
    )
    client = TestClient(app)
    resp = client.post(
        "/api/v1/inspect/pdf",
        files={"file": ("xmp_bomb.pdf", pdf_bytes, "application/pdf")},
    )
    assert resp.status_code == 200
    assert resp.json()["xmp"]["status"] == "truncated"
    assert resp.json()["xmp"]["truncated"] is True

    # 2. DTD / entity injection XML blocked cleanly
    dtd_xml = b'<?xml version="1.0"?><!DOCTYPE foo [<!ENTITY secret "leak">]><x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"/></x:xmpmeta>'
    parsed_dtd = parse_xmp_xml_bytes(dtd_xml)
    assert parsed_dtd.status == "parse_error"
    assert parsed_dtd.present is True
    assert parsed_dtd.parse_warnings

    ext_xml = b'<?xml version="1.0"?><!DOCTYPE foo SYSTEM "http://127.0.0.1:9999/evil.dtd"><x:xmpmeta xmlns:x="adobe:ns:meta/"/>'
    parsed_ext = parse_xmp_xml_bytes(ext_xml)
    assert parsed_ext.status == "parse_error"


def test_cleaned_file_store_rejects_oversized_payload_without_evicting_existing() -> None:
    store = CleanedFileStore(ttl_seconds=60, max_items=5, max_total_bytes=1024)
    kept = store.put(
        filename="valid.png",
        mime_type="image/png",
        content=b"A" * 600,
    )

    with pytest.raises(CleanedFileTooLargeError) as exc_info:
        store.put(
            filename="oversized.png",
            mime_type="image/png",
            content=b"B" * 2048,
        )
    assert isinstance(exc_info.value, FileValidationError)
    assert isinstance(exc_info.value, ValueError)
    assert exc_info.value.status_code == 413
    assert exc_info.value.code == "CLEANED_FILE_TOO_LARGE"

    # Existing valid entry must still be intact!
    retrieved = store.get(kept.token)
    assert retrieved is not None
    assert retrieved.filename == "valid.png"
    assert len(retrieved.content) == 600

    # Normal bounded eviction when payload fits within max_total_bytes
    second = store.put(
        filename="second.png",
        mime_type="image/png",
        content=b"C" * 700,
    )
    assert store.get(kept.token) is None
    assert store.get(second.token) is not None

    # End-to-end clean route returns 413 instead of clearing cache when output exceeds max_total_bytes
    app = create_app(
        settings=Settings(
            environment="development",
            cleaned_store_max_bytes=1024,
            rate_limit_enabled=False,
        )
    )
    limited_store = CleanedFileStore(ttl_seconds=60, max_items=5, max_total_bytes=1024)
    pre_existing = limited_store.put(
        filename="existing.docx",
        mime_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        content=b"Z" * 512,
    )
    app.dependency_overrides[get_cleaned_file_store] = lambda: limited_store
    client = TestClient(app)
    docx_bytes = _build_minimal_docx(
        extra_body_xml="".join(
            f"<w:p><w:r><w:t>Line {i}: {hash(str(i)) * 17}</w:t></w:r></w:p>"
            for i in range(120)
        )
    )
    res = client.post(
        "/api/v1/clean/docx",
        files={
            "file": (
                "bigger_than_1024.docx",
                docx_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert res.status_code == 413
    assert res.json()["detail"]["code"] == "CLEANED_FILE_TOO_LARGE"
    assert limited_store.get(pre_existing.token) is not None


def test_docx_deep_xml_nesting_never_recurses_and_reports_verification_inconclusive() -> None:
    # Direct iterative depth guard check (> MAX_DOCX_TEXT_XML_DEPTH)
    root = ET.Element("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}document")
    cur = root
    for _ in range(MAX_DOCX_TEXT_XML_DEPTH + 10):
        cur = ET.SubElement(cur, "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}sdt")
    p = ET.SubElement(cur, "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p")
    r = ET.SubElement(p, "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}r")
    t = ET.SubElement(r, "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t")
    t.text = "Nested"

    with pytest.raises(DocxTextDepthExceededError):
        _extract_element_text_tokens(root, [])

    # End-to-end DOCX clean with nesting depth > 128 reports verification_inconclusive
    deep_docx = _build_deeply_nested_docx(160)
    app = create_app(settings=Settings(environment="development", rate_limit_enabled=False))
    client = TestClient(app)
    resp = client.post(
        "/api/v1/clean/docx",
        files={
            "file": (
                "deep_nested.docx",
                deep_docx,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["cleaning_status"] == "cleaned_partial"
    assert body["verification"]["status"] == "verification_inconclusive"
    assert body["verification"]["verified"] is False
    assert body["verification"]["original_text_sha256"] is None
    assert body["verification"]["cleaned_text_sha256"] is None
    assert "main_document_text_digest" in body["verification"]["unverified_checks"]


def test_report_export_rejects_excessive_collections_with_422() -> None:
    app = create_app(
        settings=Settings(
            environment="development",
            max_report_request_bytes=16 * 1024 * 1024,
            rate_limit_enabled=False,
        )
    )
    client = TestClient(app)

    png_bytes = build_minimal_png(width=4, height=4)
    base_forensics = client.post(
        "/api/v1/forensics/analyze",
        files={"file": ("report_bounds.png", png_bytes, "image/png")},
    ).json()

    # Excessive warnings (> 250)
    bad_warnings = {**base_forensics, "warnings": ["w"] * 251}
    r_warn = client.post(
        "/api/v1/reports/export",
        json={"report_type": "forensics", "format": "json", "forensics": bad_warnings},
    )
    assert r_warn.status_code == 422
    assert r_warn.json()["detail"]["code"] == "REPORT_PAYLOAD_LIMIT_EXCEEDED"

    # Excessive limitations (> 100)
    bad_limitations = {**base_forensics, "limitations": ["l"] * 101}
    r_lim = client.post(
        "/api/v1/reports/export",
        json={"report_type": "forensics", "format": "json", "forensics": bad_limitations},
    )
    assert r_lim.status_code == 422
    assert r_lim.json()["detail"]["code"] == "REPORT_PAYLOAD_LIMIT_EXCEEDED"

    # Excessive findings (> 500)
    if base_forensics["findings"]:
        sample_finding = base_forensics["findings"][0]
    else:
        sample_finding = {
            "id": "f-1",
            "category": "container_structure",
            "severity": "info",
            "certainty": "informational_observation",
            "title": "Sample",
            "evidence": "None",
            "technical_explanation": "Sample finding",
            "limitation_note": "None",
        }
    bad_findings = {**base_forensics, "findings": [sample_finding] * 501}
    r_find = client.post(
        "/api/v1/reports/export",
        json={"report_type": "forensics", "format": "json", "forensics": bad_findings},
    )
    assert r_find.status_code == 422
    assert r_find.json()["detail"]["code"] == "REPORT_PAYLOAD_LIMIT_EXCEEDED"

    # Excessive DOCX raw_tags (> 2500)
    docx_bytes = _build_minimal_docx(
        extra_body_xml="".join(
            f"<w:p><w:r><w:t>Line {i}: {hash(str(i)) * 17}</w:t></w:r></w:p>"
            for i in range(120)
        )
    )
    base_docx_insp = client.post(
        "/api/v1/inspect/docx",
        files={
            "file": (
                "bounds.docx",
                docx_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    ).json()
    sample_tag = base_docx_insp["raw_tags"][0]
    bad_raw_tags = {**base_docx_insp, "raw_tags": [sample_tag] * 2501}
    r_tags = client.post(
        "/api/v1/reports/export",
        json={
            "report_type": "docx_inspection",
            "format": "json",
            "docx_inspection": bad_raw_tags,
        },
    )
    assert r_tags.status_code == 422
    assert r_tags.json()["detail"]["code"] == "REPORT_PAYLOAD_LIMIT_EXCEEDED"
