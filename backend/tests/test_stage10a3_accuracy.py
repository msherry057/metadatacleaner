"""Stage 10A-3 regression tests: accuracy improvements across Image, PDF, DOCX, and Forensics."""

from io import BytesIO
from unittest.mock import patch
import zipfile

from fastapi.testclient import TestClient
from PIL import Image
import pikepdf
import pytest

from app.core.config import Settings
from app.main import create_app
from app.schemas.inspect import RawMetadataTag
from app.services.cleaned_file_store import CleanedFileStore, get_cleaned_file_store
from app.services.docx_common import DOCX_MIME_TYPE
from app.services.exiftool_runner import ExifToolRawResult, ExifToolUnavailableError, resolve_exiftool_executable
from app.services.image_inspector import _build_additional_summary, _build_exif_summary, build_inspection_response
from app.services.metadata_anomalies import analyze_metadata_anomalies
from app.services.tag_classification import classify_tag, is_technical_tag
from tests.fixtures import build_minimal_png, build_scannable_jpeg
from tests.fixtures_pdf import build_metadata_rich_pdf, build_minimal_clean_pdf


def _is_exiftool_installed() -> bool:
    try:
        resolve_exiftool_executable(Settings())
        return True
    except ExifToolUnavailableError:
        return False


EXIFTOOL_AVAILABLE = _is_exiftool_installed()


def _make_client() -> TestClient:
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
        max_total_bytes=32 * 1024 * 1024,
    )
    app.dependency_overrides[get_cleaned_file_store] = lambda: store
    return TestClient(app)


def _build_oriented_jpeg_bytes(width: int = 60, height: int = 30, orientation: int = 6) -> bytes:
    """Create a real JPEG with non-uniform top/bottom pixels and an EXIF Orientation tag."""
    img = Image.new("RGB", (width, height), color=(255, 255, 255))
    # Paint the left half blue so rotating 90 CW moves blue from left to top cleanly.
    for x in range(width // 2):
        for y in range(height):
            img.putpixel((x, y), (10, 40, 220))
    exif = Image.Exif()
    exif[0x010F] = "AuditCam"
    exif[0x0110] = "ModelR"
    exif[0x0112] = orientation
    buf = BytesIO()
    img.save(buf, format="JPEG", exif=exif, quality=95)
    return buf.getvalue()


def _build_zip(entries: list[tuple[str, bytes]]) -> bytes:
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, content in entries:
            zf.writestr(name, content)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# 1. Image Metadata Accuracy
# ---------------------------------------------------------------------------


def test_tag_classification_handles_heic_quicktime_tiff_ifd0_composite_and_vendor_makernotes() -> None:
    # HEIC QuickTime container tags must be technical; QuickTime creation/author/GPS stay identifying.
    assert is_technical_tag(RawMetadataTag(group="QuickTime", name="MajorBrand", qualified_name="QuickTime:MajorBrand", value="heic")) is True
    assert is_technical_tag(RawMetadataTag(group="QuickTime", name="CompatibleBrands", qualified_name="QuickTime:CompatibleBrands", value=["mif1", "heic"])) is True
    assert is_technical_tag(RawMetadataTag(group="QuickTime", name="ImageSpatialExtent", qualified_name="QuickTime:ImageSpatialExtent", value="4032x3024")) is True
    assert classify_tag(RawMetadataTag(group="QuickTime", name="CreateDate", qualified_name="QuickTime:CreateDate", value="2026:01:02 10:00:00")) == "identifying"
    assert classify_tag(RawMetadataTag(group="QuickTime", name="GPSCoordinates", qualified_name="QuickTime:GPSCoordinates", value="37.77 -122.41")) == "identifying"

    # TIFF IFD0 raster-structural tags must be technical; camera/author tags stay identifying.
    for structural_name in ("ImageWidth", "ImageHeight", "BitsPerSample", "Compression", "PhotometricInterpretation", "StripOffsets", "SamplesPerPixel", "RowsPerStrip", "StripByteCounts", "PlanarConfiguration"):
        assert classify_tag(RawMetadataTag(group="IFD0", name=structural_name, qualified_name=f"IFD0:{structural_name}", value=1)) == "technical"
    assert classify_tag(RawMetadataTag(group="IFD0", name="Make", qualified_name="IFD0:Make", value="Nikon")) == "identifying"
    assert classify_tag(RawMetadataTag(group="IFD0", name="Artist", qualified_name="IFD0:Artist", value="Photographer")) == "identifying"

    # Pure structural IFD0 tags must NOT trigger exif.status == "found".
    tiff_structural_tags = [
        RawMetadataTag(group="IFD0", name="ImageWidth", qualified_name="IFD0:ImageWidth", value=800),
        RawMetadataTag(group="IFD0", name="ImageHeight", qualified_name="IFD0:ImageHeight", value=600),
        RawMetadataTag(group="IFD0", name="Compression", qualified_name="IFD0:Compression", value="LZW"),
    ]
    assert _build_exif_summary(tiff_structural_tags).status == "not_present"

    # Composite GPS, Lens, Serial, and Timestamp tags must NOT be blanket-exempted.
    assert classify_tag(RawMetadataTag(group="Composite", name="GPSPosition", qualified_name="Composite:GPSPosition", value="37.7, -122.4")) == "identifying"
    assert classify_tag(RawMetadataTag(group="Composite", name="GPSLatitude", qualified_name="Composite:GPSLatitude", value=37.7)) == "identifying"
    assert classify_tag(RawMetadataTag(group="Composite", name="LensID", qualified_name="Composite:LensID", value="RF 24-70mm F2.8L")) == "identifying"
    assert classify_tag(RawMetadataTag(group="Composite", name="LensSpec", qualified_name="Composite:LensSpec", value="24-70mm f/2.8")) == "identifying"
    assert classify_tag(RawMetadataTag(group="Composite", name="SerialNumber", qualified_name="Composite:SerialNumber", value="SN-9999")) == "identifying"
    assert classify_tag(RawMetadataTag(group="Composite", name="ImageSize", qualified_name="Composite:ImageSize", value="800x600")) == "technical"
    assert classify_tag(RawMetadataTag(group="Composite", name="Megapixels", qualified_name="Composite:Megapixels", value=0.48)) == "technical"

    # Vendor MakerNotes groups from ExifTool -G1 count as maker_notes, not comments_and_text.
    vendor_tags = [
        RawMetadataTag(group="Apple", name="RunTimeValue", qualified_name="Apple:RunTimeValue", value=12345),
        RawMetadataTag(group="Canon", name="OwnerName", qualified_name="Canon:OwnerName", value="Alice"),
    ]
    add_summary = _build_additional_summary(vendor_tags)
    assert add_summary.has_maker_notes is True
    assert add_summary.maker_notes_tag_count == 2
    assert add_summary.other_groups == []


@pytest.mark.skipif(not EXIFTOOL_AVAILABLE, reason="ExifTool binary is not installed.")
def test_clean_image_normalizes_pixels_when_stripping_non_default_orientation() -> None:
    client = _make_client()
    rotated_bytes = _build_oriented_jpeg_bytes(width=60, height=30, orientation=6)

    resp = client.post(
        "/api/v1/clean/image",
        files={"file": ("portrait_rotated.jpg", rotated_bytes, "image/jpeg")},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["cleaning_status"] == "cleaned_verified"
    assert body["verification"]["verified"] is True
    assert body["verification"]["dimensions_preserved"] is True
    assert body["verification"]["original_dimensions"] == "60x30"
    assert body["verification"]["cleaned_dimensions"] == "30x60"

    dl = client.get(body["download"]["download_url"])
    assert dl.status_code == 200
    with Image.open(BytesIO(dl.content)) as out_img:
        assert out_img.size == (30, 60)
        assert out_img.getexif().get(0x0112) is None
        # Left blue half rotated 90 CW moves blue into the top half (y=2) and white to bottom (y=57).
        top_px = out_img.getpixel((15, 2))
        bot_px = out_img.getpixel((15, 57))
        assert top_px[2] > 150 and top_px[0] < 80
        assert bot_px[0] > 200 and bot_px[2] > 200


def test_clean_image_missing_dimensions_fails_verification_instead_of_none_equals_none() -> None:
    client = _make_client()
    png_bytes = build_minimal_png(width=4, height=4)
    from app.services.exiftool_runner import ExifToolCleanResult

    pre_no_dims = ExifToolRawResult(version="13.64", raw_metadata={"IFD0:Make": "Cam"}, stderr_messages=[])
    post_no_dims = ExifToolRawResult(version="13.64", raw_metadata={"File:FileType": "PNG"}, stderr_messages=[])

    with (
        patch("app.services.exiftool_runner.ExifToolRunner.extract_metadata", side_effect=[pre_no_dims, post_no_dims]),
        patch(
            "app.services.exiftool_runner.ExifToolRunner.clean_metadata",
            return_value=ExifToolCleanResult(version="13.64", cleaned_bytes=png_bytes, stderr_messages=[]),
        ),
    ):
        resp = client.post(
            "/api/v1/clean/image",
            files={"file": ("nodims.png", png_bytes, "image/png")},
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body["verification"]["dimensions_preserved"] is False
    assert body["verification"]["verified"] is False
    assert body["verification"]["status"] == "verification_failed"
    assert "dimensions" in body["categories_not_verified"]


# ---------------------------------------------------------------------------
# 2. PDF Inspector & Verification Accuracy
# ---------------------------------------------------------------------------


def test_pdf_inspector_deduplicates_docinfo_xmp_overlap_and_extracts_extended_metadata() -> None:
    client = _make_client()
    pdf = pikepdf.Pdf.new()
    page = pdf.add_blank_page(page_size=(300, 300))

    # Identical DocInfo & XMP values (should not inflate distinct identifying_tags count)
    pdf.docinfo["/Title"] = "Synced Title"
    pdf.docinfo["/Author"] = "Alice Analyst"
    pdf.docinfo["/Producer"] = "Audit PDF Engine"
    pdf.docinfo["/CreationDate"] = "D:20260301100000Z"

    xmp_packet = (
        b'<x:xmpmeta xmlns:x="adobe:ns:meta/">'
        b'<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
        b'<rdf:Description rdf:about="" '
        b'xmlns:dc="http://purl.org/dc/elements/1.1/" '
        b'xmlns:xmp="http://ns.adobe.com/xap/1.0/" '
        b'xmlns:pdf="http://ns.adobe.com/pdf/1.3/" '
        b'xmlns:pdfx="http://ns.adobe.com/pdfx/1.3/" '
        b'xmlns:xmpMM="http://ns.adobe.com/xap/1.0/mm/" '
        b'xmlns:stEvt="http://ns.adobe.com/xap/1.0/sType/ResourceEvent#" '
        b'pdf:Producer="Audit PDF Engine" '
        b'xmp:CreateDate="2026-03-01T10:00:00Z" '
        b'pdfx:Department="Legal">'
        b'<dc:title><rdf:Alt><rdf:li xml:lang="en">Synced Title</rdf:li></rdf:Alt></dc:title>'
        b'<dc:creator><rdf:Seq><rdf:li>Alice Analyst</rdf:li></rdf:Seq></dc:creator>'
        b'<xmpMM:History><rdf:Seq>'
        b'<rdf:li rdf:parseType="Resource" stEvt:action="saved" stEvt:when="2026-03-01T10:05:00Z" stEvt:softwareAgent="Acrobat"/>'
        b'</rdf:Seq></xmpMM:History>'
        b'</rdf:Description></rdf:RDF></x:xmpmeta>'
    )
    cat_meta = pdf.make_stream(xmp_packet)
    cat_meta["/Type"] = pikepdf.Name("/Metadata")
    cat_meta["/Subtype"] = pikepdf.Name("/XML")
    pdf.Root["/Metadata"] = cat_meta

    # Annotations
    page["/Annots"] = pikepdf.Array(
        [
            pikepdf.Dictionary(
                {
                    "/Type": pikepdf.Name("/Annot"),
                    "/Subtype": pikepdf.Name("/Text"),
                    "/T": pikepdf.String("ReviewerBob"),
                    "/Subj": pikepdf.String("MarginNote"),
                    "/M": pikepdf.String("D:20260302080000Z"),
                }
            )
        ]
    )

    # Outlines
    outline_item = pdf.make_indirect(pikepdf.Dictionary({"/Title": pikepdf.String("Confidential Appendix")}))
    pdf.Root["/Outlines"] = pdf.make_indirect(pikepdf.Dictionary({"/First": outline_item, "/Last": outline_item, "/Count": 1}))

    # Font
    font_obj = pdf.make_indirect(pikepdf.Dictionary({"/Type": pikepdf.Name("/Font"), "/Subtype": pikepdf.Name("/Type1"), "/BaseFont": pikepdf.Name("/ABCDEF+Helvetica")}))

    # Embedded JPEG XObject carrying real EXIF
    jpeg_with_exif = _build_oriented_jpeg_bytes(width=20, height=10, orientation=1)
    jpeg_xobj = pdf.make_stream(jpeg_with_exif)
    jpeg_xobj["/Type"] = pikepdf.Name("/XObject")
    jpeg_xobj["/Subtype"] = pikepdf.Name("/Image")
    jpeg_xobj["/Width"] = 20
    jpeg_xobj["/Height"] = 10
    jpeg_xobj["/ColorSpace"] = pikepdf.Name("/DeviceRGB")
    jpeg_xobj["/BitsPerComponent"] = 8
    jpeg_xobj["/Filter"] = pikepdf.Name("/DCTDecode")
    page["/Resources"] = pikepdf.Dictionary(
        {"/Font": pikepdf.Dictionary({"/F1": font_obj}), "/XObject": pikepdf.Dictionary({"/ImJpg": jpeg_xobj})}
    )

    # Signature with /Name, /Reason, /Location + non-sig form field + XFA indicator
    sig_val = pdf.make_indirect(
        pikepdf.Dictionary(
            {
                "/Type": pikepdf.Name("/Sig"),
                "/Filter": pikepdf.Name("/Adobe.PPKLite"),
                "/SubFilter": pikepdf.Name("/adbe.pkcs7.detached"),
                "/Name": pikepdf.String("Jane Signer"),
                "/Reason": pikepdf.String("Contract Approval"),
                "/Location": pikepdf.String("Zurich"),
                "/ByteRange": pikepdf.Array([0, 40, 80, 40]),
            }
        )
    )
    sig_field = pdf.make_indirect(pikepdf.Dictionary({"/FT": pikepdf.Name("/Sig"), "/T": pikepdf.String("SigMain"), "/V": sig_val}))
    text_field = pdf.make_indirect(pikepdf.Dictionary({"/FT": pikepdf.Name("/Tx"), "/T": pikepdf.String("EmployeeSSN")}))
    pdf.Root["/AcroForm"] = pikepdf.Dictionary(
        {
            "/Fields": pikepdf.Array([sig_field, text_field]),
            "/XFA": pdf.make_stream(b"<xdp:xdp/>"),
        }
    )

    buf = BytesIO()
    pdf.save(buf, compress_streams=False)

    # Compare against minimal single-metadata count to verify zero double-counting of DocInfo+XMP+ExifTool
    resp = client.post("/api/v1/inspect/pdf", files={"file": ("extended.pdf", buf.getvalue(), "application/pdf")})
    assert resp.status_code == 200
    body = resp.json()

    xmp_fields = body["xmp"]["parsed_fields"]
    assert "xmpMM:History" in xmp_fields
    assert "action=saved" in str(xmp_fields["xmpMM:History"])
    assert xmp_fields.get("pdfx:Department") == "Legal"

    sig = body["security"]["signatures"][0]
    assert sig["signer_name"] == "Jane Signer"
    assert sig["reason"] == "Contract Approval"
    assert sig["location"] == "Zurich"

    by_qname = {t["qualified_name"]: t for t in body["raw_tags"]}
    assert by_qname["Annotations:Authors"]["value"] == ["ReviewerBob"]
    assert by_qname["Outlines:Titles"]["value"] == ["Confidential Appendix"]
    assert by_qname["AcroForm:FieldNames"]["value"] == ["EmployeeSSN"]
    assert by_qname["AcroForm:HasXFA"]["value"] is True
    assert "ABCDEF+Helvetica" in by_qname["Fonts:BaseFonts"]["value"]
    assert any(k.startswith("XObjectJPEG:") and "AuditCam" in str(v["value"]) for k, v in by_qname.items())
    # Honest unverified/unsupported distinction
    assert any("cryptographic" in w.lower() and "unverified" in w.lower() for w in body["warnings"])
    assert any("xfa" in w.lower() and "unsupported" in w.lower() for w in body["warnings"])

    # Build a small PDF with ONLY DocInfo + synced XMP (4 synced pairs) -> distinct identifying_tags == 4 (not 8 or 12!)
    sync_pdf = pikepdf.Pdf.new()
    sync_pdf.add_blank_page()
    sync_pdf.docinfo["/Title"] = "Same"
    sync_pdf.docinfo["/Author"] = "Alice"
    sync_pdf.docinfo["/Producer"] = "ToolX"
    sync_pdf.docinfo["/CreationDate"] = "D:20260301100000Z"
    sync_xmp = (
        b'<x:xmpmeta xmlns:x="adobe:ns:meta/">'
        b'<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
        b'<rdf:Description rdf:about="" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:pdf="http://ns.adobe.com/pdf/1.3/" xmlns:xmp="http://ns.adobe.com/xap/1.0/" '
        b'pdf:Producer="ToolX" xmp:CreateDate="2026-03-01T10:00:00Z">'
        b'<dc:title><rdf:Alt><rdf:li xml:lang="en">Same</rdf:li></rdf:Alt></dc:title>'
        b'<dc:creator><rdf:Seq><rdf:li>Alice</rdf:li></rdf:Seq></dc:creator>'
        b'</rdf:Description></rdf:RDF></x:xmpmeta>'
    )
    sm = sync_pdf.make_stream(sync_xmp)
    sm["/Type"] = pikepdf.Name("/Metadata")
    sm["/Subtype"] = pikepdf.Name("/XML")
    sync_pdf.Root["/Metadata"] = sm
    sbuf = BytesIO()
    sync_pdf.save(sbuf)
    r_sync = client.post("/api/v1/inspect/pdf", files={"file": ("synced.pdf", sbuf.getvalue(), "application/pdf")}).json()
    assert r_sync["counts"]["identifying_tags"] == 4


def test_pdf_cleaner_does_not_mark_preserved_attachments_as_verified_clean() -> None:
    client = _make_client()
    pdf_with_att = build_metadata_rich_pdf(include_attachments=1, include_catalog_xmp=True)

    # Preserving attachments -> partially_verified / cleaned_partial (NOT verified)
    r_pres = client.post(
        "/api/v1/clean/pdf",
        files={"file": ("with_att.pdf", pdf_with_att, "application/pdf")},
    )
    assert r_pres.status_code == 200
    bp = r_pres.json()
    assert bp["cleaning_status"] == "cleaned_partial"
    assert bp["verification"]["verified"] is False
    assert bp["verification"]["status"] == "partially_verified"
    assert "preserved_embedded_attachments_uninspected" in bp["verification"]["unverified_checks"]

    # Removing attachments -> verified / cleaned_verified
    r_rem = client.post(
        "/api/v1/clean/pdf",
        files={"file": ("with_att.pdf", pdf_with_att, "application/pdf")},
        data={"remove_attachments": "true"},
    )
    assert r_rem.status_code == 200
    br = r_rem.json()
    assert br["cleaning_status"] == "cleaned_verified"
    assert br["verification"]["verified"] is True
    assert br["verification"]["status"] == "verified"


# ---------------------------------------------------------------------------
# 3. DOCX Cleaning & Hyperlink Accuracy
# ---------------------------------------------------------------------------


def test_docx_cleaner_strips_extended_leakage_media_exif_timestamps_and_ignores_public_https_links() -> None:
    client = _make_client()
    embedded_jpg = _build_oriented_jpeg_bytes(width=40, height=20, orientation=6)

    ct_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Default Extension="jpeg" ContentType="image/jpeg"/>
  <Default Extension="jpg" ContentType="image/jpeg"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
  <Override PartName="/word/settings.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"/>
  <Override PartName="/word/webSettings.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.webSettings+xml"/>
  <Override PartName="/word/people.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.people+xml"/>
  <Override PartName="/word/charts/chart1.xml" ContentType="application/vnd.openxmlformats-officedocument.drawingml.chart+xml"/>
  <Override PartName="/word/diagrams/data1.xml" ContentType="application/vnd.openxmlformats-officedocument.drawingml.diagramData+xml"/>
  <Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>
</Types>"""

    root_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>
</Relationships>"""

    doc_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rIdSet" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/settings" Target="settings.xml"/>
  <Relationship Id="rIdWeb" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/webSettings" Target="webSettings.xml"/>
  <Relationship Id="rIdPpl" Type="http://schemas.openxmlformats.org/officeDocument/2011/relationships/people" Target="people.xml"/>
  <Relationship Id="rIdImg" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/photo.jpg"/>
  <Relationship Id="rIdCht" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/chart" Target="charts/chart1.xml"/>
  <Relationship Id="rIdDgm" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/diagramData" Target="diagrams/data1.xml"/>
  <Relationship Id="rIdPub" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" Target="https://example.org/public-guide" TargetMode="External"/>
</Relationships>"""

    settings_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rIdTpl" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/attachedTemplate" Target="\\\\corp-dc\\templates\\secret.dotm" TargetMode="External"/>
  <Relationship Id="rIdXslt" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/saveThroughXslt" Target="file:///C:/internal/transform.xsl" TargetMode="External"/>
</Relationships>"""

    app_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"
  xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">
  <Application>Microsoft Word</Application>
  <Company>Secret Holding Corp</Company>
  <HeadingPairs><vt:vector size="2" baseType="variant"><vt:variant><vt:lpstr>Title</vt:lpstr></vt:variant><vt:variant><vt:i4>1</vt:i4></vt:variant></vt:vector></HeadingPairs>
  <TitlesOfParts><vt:vector size="1" baseType="lpstr"><vt:lpstr>Merger Valuation Secret Heading</vt:lpstr></vt:vector></TitlesOfParts>
  <Pages>2</Pages>
</Properties>"""

    doc_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
  xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml">
  <w:body>
    <w:p w:rsidR="00112233" w14:paraId="1A2B3C4D" w14:textId="5E6F7A8B">
      <w:r><w:t>Contract body remains unchanged.</w:t></w:r>
    </w:p>
  </w:body>
</w:document>"""

    settings_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:settings xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
  xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <w:attachedTemplate r:id="rIdTpl"/>
  <w:saveThroughXslt r:id="rIdXslt"/>
  <w:docVars><w:docVar w:name="EnvSecret" w:val="prod-db-01"/></w:docVars>
  <w:rsids><w:rsidRoot w:val="00112233"/><w:rsid w:val="00112233"/></w:rsids>
</w:settings>"""

    web_settings_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:webSettings xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
  xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml" w:rsidR="00112233">
  <w:optimizeForBrowser w14:paraId="CAFE0001"/>
</w:webSettings>"""

    chart_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<c:chartSpace xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart"
  xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
  xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml">
  <c:chart><c:title><c:v w:rsidR="00112233" w14:paraId="BEEF0001">Quarterly Revenue</c:v></c:title></c:chart>
</c:chartSpace>"""

    diagram_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<dgm:dataModel xmlns:dgm="http://schemas.openxmlformats.org/drawingml/2006/diagram"
  xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
  xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml">
  <dgm:ptLst><dgm:pt modelId="1" w:rsidR="00112233" w14:paraId="DEAD0001"/></dgm:ptLst>
</dgm:dataModel>"""

    people_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w15:people xmlns:w15="http://schemas.microsoft.com/office/word/2012/wordml">
  <w15:person w15:author="Secret Collaborator"/>
</w15:people>"""

    rich_docx = _build_zip(
        [
            ("[Content_Types].xml", ct_xml.encode("utf-8")),
            ("_rels/.rels", root_rels.encode("utf-8")),
            ("word/_rels/document.xml.rels", doc_rels.encode("utf-8")),
            ("word/_rels/settings.xml.rels", settings_rels.encode("utf-8")),
            ("docProps/app.xml", app_xml.encode("utf-8")),
            ("word/document.xml", doc_xml.encode("utf-8")),
            ("word/settings.xml", settings_xml.encode("utf-8")),
            ("word/webSettings.xml", web_settings_xml.encode("utf-8")),
            ("word/charts/chart1.xml", chart_xml.encode("utf-8")),
            ("word/diagrams/data1.xml", diagram_xml.encode("utf-8")),
            ("word/people.xml", people_xml.encode("utf-8")),
            ("word/media/photo.jpg", embedded_jpg),
        ]
    )

    # Pre-clean inspection detects TitlesOfParts, ParaIDCount, EmbeddedMedia, and public HTTPS classification
    insp = client.post(
        "/api/v1/inspect/docx",
        files={"file": ("stage10a3.docx", rich_docx, DOCX_MIME_TYPE)},
    )
    assert insp.status_code == 200
    ib = insp.json()
    tags_by_q = {t["qualified_name"]: t for t in ib["raw_tags"]}
    assert "Merger Valuation Secret Heading" in tags_by_q["AppProperties:TitlesOfParts"]["value"]
    assert tags_by_q["AppProperties:HasHeadingPairs"]["value"] is True
    assert tags_by_q["Collaboration:ParaIDCount"]["value"] >= 4
    assert tags_by_q["EmbeddedMedia:word/media/photo.jpg"]["classification"] == "identifying"
    assert tags_by_q["ExternalRelationship:word/document.xml#rIdPub"]["classification"] == "technical"

    # Clean DOCX: public https://example.org hyperlink must NOT force remaining_metadata_detected!
    clean_resp = client.post(
        "/api/v1/clean/docx",
        files={"file": ("stage10a3.docx", rich_docx, DOCX_MIME_TYPE)},
    )
    assert clean_resp.status_code == 200
    cb = clean_resp.json()
    assert cb["cleaning_status"] == "cleaned_verified"
    assert cb["verification"]["status"] == "verified_clean"
    assert cb["verification"]["verified"] is True
    assert cb["verification"]["cleaned_identifying_tag_count"] == 0

    dl = client.get(cb["download"]["download_url"])
    assert dl.status_code == 200
    with zipfile.ZipFile(BytesIO(dl.content), "r") as zf:
        for info in zf.infolist():
            assert info.date_time == (1980, 1, 1, 0, 0, 0)
        names = {n.lower() for n in zf.namelist()}
        assert "word/people.xml" not in names
        app_after = zf.read("docProps/app.xml").decode("utf-8")
        assert "HeadingPairs" not in app_after
        assert "TitlesOfParts" not in app_after
        assert "Merger Valuation" not in app_after
        settings_after = zf.read("word/settings.xml").decode("utf-8")
        assert "attachedTemplate" not in settings_after
        assert "saveThroughXslt" not in settings_after
        assert "docVar" not in settings_after
        settings_rels_after = zf.read("word/_rels/settings.xml.rels").decode("utf-8")
        assert "rIdTpl" not in settings_rels_after
        assert "rIdXslt" not in settings_rels_after
        chart_after = zf.read("word/charts/chart1.xml").decode("utf-8")
        assert "Quarterly Revenue" in chart_after
        assert "paraId" not in chart_after and "rsidR" not in chart_after
        diagram_after = zf.read("word/diagrams/data1.xml").decode("utf-8")
        assert "paraId" not in diagram_after and "rsidR" not in diagram_after
        web_after = zf.read("word/webSettings.xml").decode("utf-8")
        assert "paraId" not in web_after and "rsidR" not in web_after
        with Image.open(BytesIO(zf.read("word/media/photo.jpg"))) as media_img:
            assert media_img.size == (20, 40)
            assert len(media_img.getexif()) == 0

    # Zero broken OPC relationships in forensics
    foren = client.post(
        "/api/v1/forensics/docx",
        files={"file": ("stage10a3_clean.docx", dl.content, DOCX_MIME_TYPE)},
    ).json()
    assert foren["opc_topology"]["missing_relationship_targets"] == []
    assert foren["opc_topology"]["orphan_parts"] == []


# ---------------------------------------------------------------------------
# 4. Forensic Accuracy (Timezones, 90/270 Dimensions, PDF Stream Regex Masking)
# ---------------------------------------------------------------------------


def test_forensic_timestamps_preserve_timezones_and_rotated_dimensions_match() -> None:
    png_bytes = build_minimal_png(width=80, height=40)

    # 1. Valid UTC-equivalent offsets + 90-degree rotated ExifImageWidth/Height must NOT trigger false conflicts
    valid_raw = ExifToolRawResult(
        version="13.64",
        raw_metadata={
            "File:ImageWidth": 80,
            "File:ImageHeight": 40,
            "IFD0:Orientation": "Rotate 90 CW",
            "ExifIFD:ExifImageWidth": 40,
            "ExifIFD:ExifImageHeight": 80,
            "ExifIFD:DateTimeOriginal": "2025:06:01 12:00:00",
            "ExifIFD:OffsetTimeOriginal": "-05:00",  # 17:00:00 UTC
            "XMP-xmp:ModifyDate": "2025-06-01T17:05:00Z",  # 5 min AFTER capture in UTC!
            "GPS:GPSDateTime": "2025:06:01 17:00:00Z",
        },
        stderr_messages=[],
    )
    from app.services.file_validation import validate_uploaded_image

    insp_ok = build_inspection_response(
        validated=validate_uploaded_image(raw_filename="rot.png", data=png_bytes, max_upload_size_bytes=1_000_000),
        exiftool_result=valid_raw,
    )
    report_ok, findings_ok = analyze_metadata_anomalies(
        inspection=insp_ok,
        container_width=80,
        container_height=40,
    )
    assert report_ok.dimension_discrepancies == []
    assert report_ok.timestamp_inconsistencies == []
    assert findings_ok == []

    # 2. Inverted timeline revealed ONLY when timezone offsets are respected (-05:00 -> 17:00Z vs 16:00+00:00 -> 16:00Z)
    inverted_raw = ExifToolRawResult(
        version="13.64",
        raw_metadata={
            "File:ImageWidth": 80,
            "File:ImageHeight": 40,
            "ExifIFD:DateTimeOriginal": "2025:06:01 12:00:00-05:00",  # 17:00Z
            "IFD0:ModifyDate": "2025:06:01 16:00:00+00:00",  # 16:00Z (< 17:00Z!)
        },
        stderr_messages=[],
    )
    insp_inv = build_inspection_response(
        validated=validate_uploaded_image(raw_filename="inv.png", data=png_bytes, max_upload_size_bytes=1_000_000),
        exiftool_result=inverted_raw,
    )
    report_inv, findings_inv = analyze_metadata_anomalies(
        inspection=insp_inv,
        container_width=80,
        container_height=40,
    )
    assert len(report_inv.timestamp_inconsistencies) == 1
    assert any(f.id == "meta_inverted_timeline_IFD0_ModifyDate" for f in findings_inv)


def test_pdf_forensics_ignores_eof_startxref_inside_streams_and_respects_timezones() -> None:
    client = _make_client()

    # Build a single-revision PDF whose content stream literally contains %%EOF and bad startxref text
    pdf = pikepdf.Pdf.new()
    page = pdf.add_blank_page()
    fake_marker_payload = b"BT (% decoy marker\nstartxref\n999999999\n%%EOF\n) Tj ET"
    page["/Contents"] = pdf.make_stream(fake_marker_payload)

    # Also test timezone-equivalent DocInfo + XMP CreationDate (no false mismatch!)
    pdf.docinfo["/CreationDate"] = "D:20261201102030+02'00'"
    xmp = (
        b'<x:xmpmeta xmlns:x="adobe:ns:meta/">'
        b'<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
        b'<rdf:Description rdf:about="" xmlns:xmp="http://ns.adobe.com/xap/1.0/" '
        b'xmp:CreateDate="2026-12-01T08:20:30Z"/>'
        b'</rdf:RDF></x:xmpmeta>'
    )
    cat_meta = pdf.make_stream(xmp)
    cat_meta["/Type"] = pikepdf.Name("/Metadata")
    cat_meta["/Subtype"] = pikepdf.Name("/XML")
    pdf.Root["/Metadata"] = cat_meta

    out = BytesIO()
    pdf.save(out, compress_streams=False)
    pdf_bytes = out.getvalue()

    resp = client.post(
        "/api/v1/forensics/pdf",
        files={"file": ("stream_markers.pdf", pdf_bytes, "application/pdf")},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["signature_analysis"]["eof_marker_count"] == 1
    assert body["topology"]["incremental_update_count"] == 0
    finding_ids = {f["id"] for f in body["findings"]}
    assert "PDF_INVALID_STARTXREF_OFFSET" not in finding_ids
    assert "PDF_INCREMENTAL_UPDATES_DETECTED" not in finding_ids
    assert "PDF_DOCINFO_XMP_CREATION_DATE_MISMATCH" not in finding_ids
