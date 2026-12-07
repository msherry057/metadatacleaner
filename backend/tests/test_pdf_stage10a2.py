"""Stage 10A-2 regression tests: PDF stream metadata/PieceInfo traversal, forensics, comparison, and verification."""

from io import BytesIO
from unittest.mock import patch

from fastapi.testclient import TestClient
import pikepdf
import pytest

from app.core.config import Settings
from app.main import create_app
from app.services.cleaned_file_store import CleanedFileStore, get_cleaned_file_store
from app.services.exiftool_runner import ExifToolRawResult
from tests.fixtures_pdf import build_minimal_clean_pdf


@pytest.fixture
def client() -> TestClient:
    app = create_app(
        settings=Settings(
            environment="development",
            max_upload_size_bytes=25 * 1024 * 1024,
            rate_limit_enabled=False,
        )
    )
    store = CleanedFileStore(
        ttl_seconds=60,
        max_items=16,
        max_total_bytes=16 * 1024 * 1024,
    )
    app.dependency_overrides[get_cleaned_file_store] = lambda: store
    return TestClient(app)


def _make_image_xobject(
    pdf: pikepdf.Pdf,
    *,
    payload: bytes = b"\x11\x22\x33\x44",
    xmp_bytes: bytes | None = None,
    typed_metadata_stream: bool = True,
    piece_info: bool = False,
) -> pikepdf.Stream:
    im = pdf.make_stream(payload)
    im["/Type"] = pikepdf.Name("/XObject")
    im["/Subtype"] = pikepdf.Name("/Image")
    im["/Width"] = 2
    im["/Height"] = 2
    im["/BitsPerComponent"] = 8
    im["/ColorSpace"] = pikepdf.Name("/DeviceGray")
    if xmp_bytes is not None:
        meta = pdf.make_stream(xmp_bytes)
        if typed_metadata_stream:
            meta["/Type"] = pikepdf.Name("/Metadata")
            meta["/Subtype"] = pikepdf.Name("/XML")
        im["/Metadata"] = meta
    if piece_info:
        im["/PieceInfo"] = pikepdf.Dictionary(
            {"/Photoshop": pikepdf.Dictionary({"/PrivateData": "secret-layer"})}
        )
    return im


def _build_nested_stream_and_circular_pdf() -> bytes:
    """Build a real PDF with metadata on indirect Image/Form XObjects, deep inline PieceInfo, and XObject cycles."""
    pdf = pikepdf.Pdf.new()
    page = pdf.add_blank_page(page_size=(200, 200))

    # Create metadata stream BEFORE Image XObject so its indirect obj num precedes the owner XObject.
    untyped_meta = pdf.make_stream(
        b'<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"/></x:xmpmeta>'
    )
    im = _make_image_xobject(pdf, payload=b"\xab\xcd\xef\x01", piece_info=True)
    im["/Metadata"] = untyped_meta

    # Build a Form XObject stream carrying /PieceInfo, /Metadata, deeply nested inline /PieceInfo (> 6 deep),
    # and a mutual + self-circular indirect XObject reference.
    fm_meta = pdf.make_stream(b"<x:xmpmeta xmlns:x='adobe:ns:meta/'/>")
    fm_meta["/Type"] = pikepdf.Name("/Metadata")
    fm_meta["/Subtype"] = pikepdf.Name("/XML")

    deep_leaf = pikepdf.Dictionary(
        {"/PieceInfo": pikepdf.Dictionary({"/InDesign": pikepdf.Dictionary({"/DocID": "IND-99"})})}
    )
    nested = deep_leaf
    for idx in range(9):
        nested = pikepdf.Dictionary({f"/Nest{idx}": nested})

    fm_a = pdf.make_stream(b"q /Im1 Do /FmB Do Q")
    fm_a["/Type"] = pikepdf.Name("/XObject")
    fm_a["/Subtype"] = pikepdf.Name("/Form")
    fm_a["/BBox"] = pikepdf.Array([0, 0, 100, 100])
    fm_a["/PieceInfo"] = pikepdf.Dictionary({"/Illustrator": pikepdf.Dictionary({"/Build": "28"})})
    fm_a["/Metadata"] = fm_meta

    fm_b = pdf.make_stream(b"q Q")
    fm_b["/Type"] = pikepdf.Name("/XObject")
    fm_b["/Subtype"] = pikepdf.Name("/Form")
    fm_b["/BBox"] = pikepdf.Array([0, 0, 50, 50])
    fm_b["/PieceInfo"] = pikepdf.Dictionary({"/Custom": pikepdf.Dictionary({"/Key": "Cycle"})})

    # Circular indirect links: fm_a -> fm_b -> fm_a, plus fm_a -> fm_a.
    fm_a["/Resources"] = pikepdf.Dictionary(
        {
            "/XObject": pikepdf.Dictionary({"/Im1": im, "/FmB": fm_b, "/Self": fm_a}),
            "/Properties": pikepdf.Dictionary({"/DeepHolder": nested}),
        }
    )
    fm_b["/Resources"] = pikepdf.Dictionary(
        {"/XObject": pikepdf.Dictionary({"/FmA": fm_a})}
    )

    page["/Resources"] = pikepdf.Dictionary(
        {"/XObject": pikepdf.Dictionary({"/FmA": fm_a})}
    )
    page["/Contents"] = pdf.make_stream(b"q /FmA Do Q")

    buf = BytesIO()
    pdf.save(buf)
    return buf.getvalue()


def test_pdf_forensics_and_inspector_detect_nested_stream_metadata_without_duplicates(
    client: TestClient,
) -> None:
    pdf_bytes = _build_nested_stream_and_circular_pdf()

    insp_resp = client.post(
        "/api/v1/inspect/pdf",
        files={"file": ("nested_streams.pdf", pdf_bytes, "application/pdf")},
    )
    assert insp_resp.status_code == 200
    insp = insp_resp.json()
    assert insp["counts"]["non_catalog_metadata_streams"] == 2
    assert insp["counts"]["piece_info_count"] == 4
    # Deduplicated stream refs and accurately attributed to xobject even when stream preceded owner
    refs = insp["metadata_streams"]
    assert len(refs) == 2
    assert len({r["object_ref"] for r in refs}) == 2
    assert all(r["location"] == "xobject" for r in refs)

    foren_resp = client.post(
        "/api/v1/forensics/pdf",
        files={"file": ("nested_streams.pdf", pdf_bytes, "application/pdf")},
    )
    assert foren_resp.status_code == 200
    foren = foren_resp.json()
    assert foren["indicators"]["piece_info_objects"] == 4
    assert len(foren["indicators"]["metadata_streams"]) == 2
    meta_findings = [
        f for f in foren["findings"] if f["id"] == "PDF_NON_CATALOG_METADATA_STREAMS"
    ]
    piece_findings = [
        f for f in foren["findings"] if f["id"] == "PDF_PIECE_INFO_PRESENT"
    ]
    assert len(meta_findings) == 1
    assert len(piece_findings) == 1
    assert "2 /metadata stream(s)" in meta_findings[0]["evidence"].lower()
    assert "4 pdf object(s)" in piece_findings[0]["evidence"].lower()


def test_clean_pdf_strips_xobject_stream_metadata_nested_pieceinfo_and_preserves_stream_data(
    client: TestClient,
) -> None:
    orig_bytes = _build_nested_stream_and_circular_pdf()

    clean_resp = client.post(
        "/api/v1/clean/pdf",
        files={"file": ("nested_streams.pdf", orig_bytes, "application/pdf")},
    )
    assert clean_resp.status_code == 200
    body = clean_resp.json()
    assert body["cleaning_status"] == "cleaned_verified"
    assert body["verification"]["verified"] is True
    assert body["verification"]["status"] == "verified"
    assert body["verification"]["original_non_catalog_metadata_streams"] == 2
    assert body["verification"]["cleaned_non_catalog_metadata_streams"] == 0
    assert body["verification"]["original_piece_info_count"] == 4
    assert body["verification"]["cleaned_piece_info_count"] == 0
    assert body["verification"]["remaining_identifying_tags"] == []

    dl_resp = client.get(body["download"]["download_url"])
    assert dl_resp.status_code == 200
    cleaned_bytes = dl_resp.content

    # Re-open rebuilt PDF directly to verify structure, stream bytes, and total key removal.
    with pikepdf.open(BytesIO(cleaned_bytes)) as pdf_after:
        assert len(pdf_after.pages) == 1
        found_image_payload = False
        found_form_payload = False
        for obj in pdf_after.objects:
            if isinstance(obj, (pikepdf.Dictionary, pikepdf.Stream)):
                assert "/PieceInfo" not in obj
                assert "/Metadata" not in obj
                if isinstance(obj, pikepdf.Stream):
                    if obj.get("/Subtype") == pikepdf.Name("/Image"):
                        assert obj.read_bytes() == b"\xab\xcd\xef\x01"
                        found_image_payload = True
                    elif obj.get("/Subtype") == pikepdf.Name("/Form") and b"/Im1 Do" in obj.read_bytes():
                        found_form_payload = True
        assert found_image_payload is True
        assert found_form_payload is True

    # Compare original vs cleaned confirms removal of non-catalog streams & PieceInfo.
    cmp_resp = client.post(
        "/api/v1/compare/pdfs",
        files=[
            ("file_a", ("orig.pdf", orig_bytes, "application/pdf")),
            ("file_b", ("cleaned.pdf", cleaned_bytes, "application/pdf")),
        ],
    )
    assert cmp_resp.status_code == 200
    cmp_body = cmp_resp.json()
    props = {p["key"]: p for p in cmp_body["document_properties"]}
    assert props["non_catalog_metadata_streams"]["value_a"] == 2
    assert props["non_catalog_metadata_streams"]["value_b"] == 0
    assert props["piece_info_count"]["value_a"] == 4
    assert props["piece_info_count"]["value_b"] == 0
    assert props["page_count"]["value_a"] == 1
    assert props["page_count"]["value_b"] == 1


def test_valid_pdf_with_xobjects_and_no_metadata_stays_intact_and_clean(
    client: TestClient,
) -> None:
    pdf = pikepdf.Pdf.new()
    page = pdf.add_blank_page(page_size=(100, 100))
    if "/Info" in pdf.trailer:
        del pdf.trailer["/Info"]
    im = _make_image_xobject(pdf, payload=b"\x01\x02\x03\x04", xmp_bytes=None, piece_info=False)
    page["/Resources"] = pikepdf.Dictionary({"/XObject": pikepdf.Dictionary({"/Im1": im})})
    out = BytesIO()
    pdf.save(out)
    clean_xobj_pdf = out.getvalue()

    foren = client.post(
        "/api/v1/forensics/pdf",
        files={"file": ("clean_xobj.pdf", clean_xobj_pdf, "application/pdf")},
    ).json()
    assert foren["structural_status"] == "intact"
    assert foren["indicators"]["piece_info_objects"] == 0
    assert foren["indicators"]["metadata_streams"] == []

    cleaned = client.post(
        "/api/v1/clean/pdf",
        files={"file": ("clean_xobj.pdf", clean_xobj_pdf, "application/pdf")},
    ).json()
    assert cleaned["cleaning_status"] == "cleaned_no_identifying_metadata"
    assert cleaned["verification"]["verified"] is True
    assert cleaned["verification"]["status"] == "verified"

    empty_pdf = build_minimal_clean_pdf()
    cleaned_empty = client.post(
        "/api/v1/clean/pdf",
        files={"file": ("minimal.pdf", empty_pdf, "application/pdf")},
    ).json()
    assert cleaned_empty["cleaning_status"] == "cleaned_no_identifying_metadata"
    assert cleaned_empty["verification"]["status"] == "verified"


def test_clean_pdf_verification_fails_when_targeted_metadata_remains(
    client: TestClient,
) -> None:
    pdf_bytes = _build_nested_stream_and_circular_pdf()

    # 1. Simulate a rewrite that failed to strip the input PDF's XObject /Metadata & /PieceInfo.
    with patch(
        "app.services.pdf_cleaner._rewrite_clean_pdf_bytes",
        return_value=(pdf_bytes, False),
    ):
        resp = client.post(
            "/api/v1/clean/pdf",
            files={"file": ("uncleaned.pdf", pdf_bytes, "application/pdf")},
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body["cleaning_status"] == "cleaned_partial"
    assert body["verification"]["verified"] is False
    assert body["verification"]["status"] == "failed"
    assert len(body["verification"]["remaining_identifying_tags"]) >= 2
    assert any(
        "non-catalog /metadata" in msg.lower()
        for msg in body["verification"]["remaining_identifying_tags"]
    )
    assert any(
        "/pieceinfo" in msg.lower()
        for msg in body["verification"]["remaining_identifying_tags"]
    )

    # 2. Supplementary ExifTool finding leftover XMP/DocInfo triggers verification failure.
    clean_bytes = build_minimal_clean_pdf()
    fake_raw = ExifToolRawResult(
        version="13.64",
        raw_metadata={"XMP-dc:Creator": "Hidden Author"},
        stderr_messages=[],
    )
    with patch(
        "app.services.pdf_inspector.ExifToolRunner.extract_metadata",
        return_value=fake_raw,
    ):
        resp_exif = client.post(
            "/api/v1/clean/pdf",
            files={"file": ("leftover_xmp.pdf", clean_bytes, "application/pdf")},
        )
    assert resp_exif.status_code == 200
    b_exif = resp_exif.json()
    assert b_exif["cleaning_status"] == "cleaned_partial"
    assert b_exif["verification"]["verified"] is False
    assert b_exif["verification"]["status"] == "failed"
    assert any(
        "XMP-dc:Creator" in msg
        for msg in b_exif["verification"]["remaining_identifying_tags"]
    )


def test_clean_pdf_verification_distinguishes_inconclusive_and_preserves_signature_flow(
    client: TestClient,
) -> None:
    # Build a signed PDF that also contains XObject /Metadata and /PieceInfo.
    pdf = pikepdf.Pdf.new()
    page = pdf.add_blank_page()
    im = _make_image_xobject(
        pdf,
        xmp_bytes=b"<x:xmpmeta xmlns:x='adobe:ns:meta/'/>",
        piece_info=True,
    )
    page["/Resources"] = pikepdf.Dictionary({"/XObject": pikepdf.Dictionary({"/Im1": im})})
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
                "/T": pikepdf.String("SigXObj"),
                "/V": sig_val,
            }
        )
    )
    pdf.Root["/AcroForm"] = pikepdf.Dictionary({"/Fields": pikepdf.Array([sig_field])})
    buf = BytesIO()
    pdf.save(buf)
    signed_bytes = buf.getvalue()

    # Signature acknowledgment still required
    blocked = client.post(
        "/api/v1/clean/pdf",
        files={"file": ("signed_xobj.pdf", signed_bytes, "application/pdf")},
    )
    assert blocked.status_code == 422
    assert blocked.json()["detail"]["code"] == "PDF_SIGNED_REQUIRES_ACKNOWLEDGMENT"

    # With acknowledgment, signature impact is reported AND nested XObject metadata is removed cleanly.
    ok_resp = client.post(
        "/api/v1/clean/pdf",
        files={"file": ("signed_xobj.pdf", signed_bytes, "application/pdf")},
        data={"acknowledge_signature_invalidation": "true"},
    )
    assert ok_resp.status_code == 200
    ok_body = ok_resp.json()
    assert ok_body["signature_impact"]["had_signatures"] is True
    assert ok_body["signature_impact"]["signatures_stripped_or_invalidated"] is True
    assert ok_body["verification"]["status"] == "verified"
    assert ok_body["verification"]["cleaned_non_catalog_metadata_streams"] == 0
    assert ok_body["verification"]["cleaned_piece_info_count"] == 0

    # When scan limit prevents exhaustive inspection -> partially_verified (inconclusive), distinct from failed.
    many_pages = build_minimal_clean_pdf(pages=60)
    capped_app = create_app(
        settings=Settings(
            environment="development",
            pdf_max_objects_scanned=100,
            rate_limit_enabled=False,
        )
    )
    capped_app.dependency_overrides[get_cleaned_file_store] = lambda: CleanedFileStore()
    capped_client = TestClient(capped_app)
    inc_resp = capped_client.post(
        "/api/v1/clean/pdf",
        files={"file": ("capped.pdf", many_pages, "application/pdf")},
    )
    assert inc_resp.status_code == 200
    inc_body = inc_resp.json()
    assert inc_body["cleaning_status"] == "cleaned_partial"
    assert inc_body["verification"]["verified"] is False
    assert inc_body["verification"]["status"] == "partially_verified"
    assert inc_body["verification"]["remaining_identifying_tags"] == []
    assert len(inc_body["verification"]["unverified_checks"]) > 0
