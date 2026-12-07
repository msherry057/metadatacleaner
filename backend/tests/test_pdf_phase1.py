"""Unit and structural tests for Stage 9A Phase 1 PDF validation, utilities, config, and schemas."""

from io import BytesIO

import pikepdf
from pydantic import ValidationError
import pytest
from reportlab.pdfgen import canvas

from app.core.config import Settings
from app.schemas.clean import DownloadInfo
from app.schemas.compare import BinaryComparisonSummary, CompareSideTagCounts
from app.schemas.pdf_clean import (
    PdfCleaningOptionsApplied,
    PdfCleanResponse,
    PdfCleanVerificationResult,
    PdfSignatureImpact,
)
from app.schemas.pdf_compare import (
    PdfCompareResponse,
    PdfCompareSide,
    PdfComparisonCountsSummary,
    PdfMetadataDiffGroups,
    PdfPropertyDiff,
)
from app.schemas.pdf_forensics import (
    PdfForensicsCounts,
    PdfForensicsResponse,
    PdfObjectTopologySummary,
    PdfRiskIndicatorsSummary,
    PdfSignatureStructureSummary,
)
from app.schemas.pdf_inspect import (
    PdfEmbeddedFilesSummary,
    PdfEngineInfo,
    PdfFileInfo,
    PdfInspectionCounts,
    PdfInspectionResponse,
    PdfSecuritySummary,
)
from app.services.file_validation import EmptyFileError, FileTooLargeError
from app.services.pdf_common import (
    PdfEncryptionLockedError,
    detect_embedded_files,
    detect_pdf_signatures,
    extract_catalog_xmp,
    extract_doc_info,
    extract_security_summary,
    normalize_pdf_date,
    open_pdf_bytes,
    parse_xmp_xml_bytes,
    scan_pdf_objects,
)
from app.services.pdf_validation import (
    EncryptedPdfPasswordError,
    MalformedPdfError,
    PdfExtensionMismatchError,
    UnsupportedPdfTypeError,
    detect_pdf_header,
    validate_uploaded_pdf,
)


def _build_basic_pdf_bytes(
    *,
    title: str = "Phase 1 Sample",
    author: str = "Alice Analyst",
    subject: str = "Forensics",
    keywords: str = "alpha, beta; gamma",
    pages: int = 1,
) -> bytes:
    buf = BytesIO()
    c = canvas.Canvas(buf)
    c.setTitle(title)
    c.setAuthor(author)
    c.setSubject(subject)
    c.setKeywords(keywords)
    c.setCreator("ReportLab Audit Generator")
    for idx in range(pages):
        c.drawString(72, 720, f"Page {idx + 1}")
        c.showPage()
    c.save()
    return buf.getvalue()


def test_pdf_config_bounds_and_defaults() -> None:
    settings = Settings()
    assert settings.pdf_max_pages == 500
    assert settings.pdf_max_xmp_bytes == 524_288
    assert settings.pdf_max_attachments_listed == 100
    assert settings.pdf_max_objects_scanned == 5000
    assert settings.pdf_max_forensic_findings == 200
    assert settings.pdf_max_raw_tags == 2000

    with pytest.raises(ValidationError):
        Settings(pdf_max_pages=0)
    with pytest.raises(ValidationError):
        Settings(pdf_max_xmp_bytes=512)
    with pytest.raises(ValidationError):
        Settings(pdf_max_attachments_listed=0)


def test_pdf_header_detection_within_initial_1024_bytes() -> None:
    valid_pdf = _build_basic_pdf_bytes()
    offset, version = detect_pdf_header(valid_pdf)
    assert offset == 0
    assert version == "1.3"

    # Leading whitespace / garbage within the first 1024 bytes is permitted per ISO 32000.
    offset_pdf = (b"\n\r  " + b"X" * 200) + valid_pdf
    offset2, version2 = detect_pdf_header(offset_pdf)
    assert offset2 == 204
    assert version2 == "1.3"

    # Header pushed beyond 1024 bytes must be rejected as unsupported.
    too_far = b" " * 1025 + valid_pdf
    with pytest.raises(UnsupportedPdfTypeError) as exc_info:
        detect_pdf_header(too_far)
    assert exc_info.value.status_code == 415
    assert exc_info.value.code == "UNSUPPORTED_FILE_TYPE"


def test_pdf_validation_extensions_empty_size_and_malformed() -> None:
    valid_pdf = _build_basic_pdf_bytes()

    with pytest.raises(EmptyFileError) as empty_exc:
        validate_uploaded_pdf(
            raw_filename="empty.pdf",
            data=b"",
            max_upload_size_bytes=25 * 1024 * 1024,
        )
    assert empty_exc.value.status_code == 400
    assert empty_exc.value.code == "EMPTY_FILE"

    with pytest.raises(FileTooLargeError) as size_exc:
        validate_uploaded_pdf(
            raw_filename="large.pdf",
            data=valid_pdf,
            max_upload_size_bytes=128,
        )
    assert size_exc.value.status_code == 413
    assert size_exc.value.code == "FILE_TOO_LARGE"

    with pytest.raises(PdfExtensionMismatchError) as ext_exc:
        validate_uploaded_pdf(
            raw_filename="disguised.jpg",
            data=valid_pdf,
            max_upload_size_bytes=25 * 1024 * 1024,
        )
    assert ext_exc.value.status_code == 400
    assert ext_exc.value.code == "EXTENSION_CONTENT_MISMATCH"

    # Non-PDF bytes fail with UNSUPPORTED_FILE_TYPE
    with pytest.raises(UnsupportedPdfTypeError):
        validate_uploaded_pdf(
            raw_filename="fake.pdf",
            data=b"\xff\xd8\xff\xe0notapdf",
            max_upload_size_bytes=25 * 1024 * 1024,
        )

    # Incomplete %PDF- header or corrupt body fails with MALFORMED_PDF
    with pytest.raises(MalformedPdfError) as incomplete_hdr:
        validate_uploaded_pdf(
            raw_filename="broken.pdf",
            data=b"%PDF-broken",
            max_upload_size_bytes=25 * 1024 * 1024,
        )
    assert incomplete_hdr.value.status_code == 422
    assert incomplete_hdr.value.code == "MALFORMED_PDF"

    with pytest.raises(MalformedPdfError) as bad_xref:
        validate_uploaded_pdf(
            raw_filename="corrupt.pdf",
            data=b"%PDF-1.7\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF",
            max_upload_size_bytes=25 * 1024 * 1024,
        )
    assert bad_xref.value.code == "MALFORMED_PDF"

    # Uppercase .PDF and extensionless valid PDFs succeed
    validated = validate_uploaded_pdf(
        raw_filename="../REPORT.PDF",
        data=valid_pdf,
        max_upload_size_bytes=25 * 1024 * 1024,
        max_pages=500,
    )
    assert validated.filename == "REPORT.PDF"
    assert validated.mime_type == "application/pdf"
    assert validated.page_count == 1
    assert validated.page_count_exceeds_limit is False
    assert validated.is_encrypted is False


def test_pdf_docinfo_and_date_normalization() -> None:
    pdf_bytes = _build_basic_pdf_bytes(pages=3)
    with open_pdf_bytes(pdf_bytes) as pdf:
        doc_info = extract_doc_info(pdf)
        assert doc_info.status == "found"
        assert doc_info.title == "Phase 1 Sample"
        assert doc_info.author == "Alice Analyst"
        assert doc_info.subject == "Forensics"
        assert doc_info.keywords == ["alpha", "beta", "gamma"]
        assert doc_info.creator == "ReportLab Audit Generator"
        assert doc_info.producer is not None and "ReportLab" in doc_info.producer

    assert normalize_pdf_date("D:20261204153045+05'00'") == "2026-12-04T15:30:45+05:00"
    assert normalize_pdf_date("D:20261204Z") == "2026-12-04T00:00:00Z"


def test_xmp_xml_parsing_and_malicious_xml_protection() -> None:
    xmp_packet = b"""<?xpacket begin="" id="W5M0MpCehiHzreSzNTczkc9d"?>
<x:xmpmeta xmlns:x="adobe:ns:meta/">
  <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
    <rdf:Description rdf:about=""
        xmlns:dc="http://purl.org/dc/elements/1.1/"
        xmlns:xmp="http://ns.adobe.com/xap/1.0/"
        xmlns:pdf="http://ns.adobe.com/pdf/1.3/"
        pdf:Producer="Custom Producer">
      <dc:title><rdf:Alt><rdf:li xml:lang="en">Confidential Brief</rdf:li></rdf:Alt></dc:title>
      <dc:creator><rdf:Seq><rdf:li>Bob Author</rdf:li></rdf:Seq></dc:creator>
      <xmp:CreatorTool>Example Writer 2.0</xmp:CreatorTool>
    </rdf:Description>
  </rdf:RDF>
</x:xmpmeta>
<?xpacket end="w"?>"""

    pdf = pikepdf.Pdf.new()
    pdf.add_blank_page()
    pdf.Root["/Metadata"] = pdf.make_stream(xmp_packet)
    pdf.Root["/Metadata"]["/Type"] = pikepdf.Name("/Metadata")
    pdf.Root["/Metadata"]["/Subtype"] = pikepdf.Name("/XML")
    buf = BytesIO()
    pdf.save(buf)

    with open_pdf_bytes(buf.getvalue()) as reopened:
        xmp_summary = extract_catalog_xmp(reopened, max_xmp_bytes=512 * 1024)
        assert xmp_summary.status == "found"
        assert xmp_summary.present is True
        assert xmp_summary.parsed_fields["dc:title"] == "Confidential Brief"
        assert xmp_summary.parsed_fields["dc:creator"] == "Bob Author"
        assert xmp_summary.parsed_fields["xmp:CreatorTool"] == "Example Writer 2.0"
        assert xmp_summary.parsed_fields["pdf:Producer"] == "Custom Producer"

        # Exceeding XMP packet byte cap triggers safe truncation without parsing
        capped = extract_catalog_xmp(reopened, max_xmp_bytes=64)
        assert capped.status == "truncated"
        assert capped.truncated is True

    # Billion laughs XML entity expansion bomb blocked by defusedxml
    billion_laughs = b"""<?xml version="1.0"?>
<!DOCTYPE lolz [
  <!ENTITY lol "lol">
  <!ENTITY lol2 "&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;">
]>
<xmp>&lol2;</xmp>"""
    res_bomb = parse_xmp_xml_bytes(billion_laughs)
    assert res_bomb.status == "parse_error"
    assert res_bomb.present is True
    assert any("Blocked unsafe XMP XML" in w for w in res_bomb.parse_warnings)

    # External XXE entity retrieval blocked cleanly by defusedxml
    xxe_payload = b"""<?xml version="1.0"?>
<!DOCTYPE foo [
  <!ELEMENT foo ANY >
  <!ENTITY xxe SYSTEM "file:///C:/Windows/win.ini" >
]>
<foo>&xxe;</foo>"""
    res_xxe = parse_xmp_xml_bytes(xxe_payload)
    assert res_xxe.status == "parse_error"
    assert any("Blocked unsafe XMP XML" in w for w in res_xxe.parse_warnings)


def test_encryption_detection_distinguishes_owner_vs_user_password_from_malformed() -> None:
    base_bytes = _build_basic_pdf_bytes()

    # 1. Owner-password-only encrypted PDF (empty user password -> opens cleanly, reports permissions)
    with pikepdf.open(BytesIO(base_bytes)) as src:
        enc_buf = BytesIO()
        src.save(
            enc_buf,
            encryption=pikepdf.Encryption(
                owner="owner-secret",
                user="",
                allow=pikepdf.Permissions(
                    extract=False,
                    modify_other=False,
                    print_highres=False,
                ),
            ),
        )
    owner_enc_bytes = enc_buf.getvalue()

    validated_owner = validate_uploaded_pdf(
        raw_filename="owner_locked.pdf",
        data=owner_enc_bytes,
        max_upload_size_bytes=25 * 1024 * 1024,
    )
    assert validated_owner.is_encrypted is True
    assert validated_owner.password_required_to_open is False
    assert validated_owner.page_count == 1

    with open_pdf_bytes(owner_enc_bytes) as owner_pdf:
        sec = extract_security_summary(
            owner_pdf,
            is_encrypted=True,
            password_required_to_open=False,
        )
        assert sec.is_encrypted is True
        assert sec.encryption_filter == "Standard"
        assert sec.permissions.extract is False
        assert sec.permissions.print_highres is False

    # 2. User-password-protected PDF (cannot open without user credentials)
    with pikepdf.open(BytesIO(base_bytes)) as src:
        user_buf = BytesIO()
        src.save(
            user_buf,
            encryption=pikepdf.Encryption(owner="owner-secret", user="open-secret"),
        )
    user_enc_bytes = user_buf.getvalue()

    validated_user = validate_uploaded_pdf(
        raw_filename="user_locked.pdf",
        data=user_enc_bytes,
        max_upload_size_bytes=25 * 1024 * 1024,
        allow_password_protected=True,
    )
    assert validated_user.is_encrypted is True
    assert validated_user.password_required_to_open is True
    assert validated_user.page_count is None

    with pytest.raises(EncryptedPdfPasswordError) as enc_err:
        validate_uploaded_pdf(
            raw_filename="user_locked.pdf",
            data=user_enc_bytes,
            max_upload_size_bytes=25 * 1024 * 1024,
            allow_password_protected=False,
        )
    assert enc_err.value.code == "PDF_ENCRYPTED_PASSWORD_REQUIRED"

    with pytest.raises(PdfEncryptionLockedError):
        open_pdf_bytes(user_enc_bytes)


def test_signature_attachment_and_bounded_object_scan() -> None:
    pdf = pikepdf.Pdf.new()
    page = pdf.add_blank_page()

    # Non-catalog metadata stream attached to page + PieceInfo + active JS/URI dictionary keys
    page_meta = pdf.make_stream(b"<x:xmpmeta xmlns:x='adobe:ns:meta/'/>")
    page_meta["/Type"] = pikepdf.Name("/Metadata")
    page_meta["/Subtype"] = pikepdf.Name("/XML")
    page["/Metadata"] = page_meta
    page["/PieceInfo"] = pikepdf.Dictionary({"/SampleApp": pikepdf.Dictionary({"/Private": "v1"})})
    pdf.Root["/OpenAction"] = pikepdf.Dictionary({"/S": pikepdf.Name("/URI"), "/URI": "https://example.invalid"})

    # Simulated AcroForm /Sig signature dictionary
    sig_val = pdf.make_indirect(
        pikepdf.Dictionary(
            {
                "/Type": pikepdf.Name("/Sig"),
                "/Filter": pikepdf.Name("/Adobe.PPKLite"),
                "/SubFilter": pikepdf.Name("/adbe.pkcs7.detached"),
                "/M": pikepdf.String("D:20261204120000Z"),
                "/ByteRange": pikepdf.Array([0, 120, 220, 200]),
            }
        )
    )
    sig_field = pdf.make_indirect(
        pikepdf.Dictionary(
            {
                "/FT": pikepdf.Name("/Sig"),
                "/T": pikepdf.String("Signature1"),
                "/V": sig_val,
            }
        )
    )
    pdf.Root["/AcroForm"] = pikepdf.Dictionary({"/Fields": pikepdf.Array([sig_field])})

    # Embedded files in /Names/EmbeddedFiles and /AF
    pdf.attachments["notes.txt"] = b"Secret embedded attachment content"
    pdf.attachments["second.bin"] = b"12345"

    out = BytesIO()
    pdf.save(out)
    raw = out.getvalue()

    with open_pdf_bytes(raw) as reopened:
        sigs = detect_pdf_signatures(reopened, total_file_bytes=len(raw))
        assert len(sigs) == 1
        assert sigs[0].field_name == "Signature1"
        assert sigs[0].filter_name == "Adobe.PPKLite"
        assert sigs[0].sub_filter == "adbe.pkcs7.detached"
        assert sigs[0].byte_range == [0, 120, 220, 200]
        assert sigs[0].covers_entire_file is False
        assert sigs[0].trailing_bytes_outside_byterange == len(raw) - 420

        attachments = detect_embedded_files(reopened, max_attachments_listed=100)
        assert attachments.status == "found"
        assert attachments.count == 2
        assert attachments.truncated is False
        assert {entry.filename for entry in attachments.files} == {"notes.txt", "second.bin"}

        capped_attachments = detect_embedded_files(reopened, max_attachments_listed=1)
        assert capped_attachments.count == 1
        assert capped_attachments.truncated is True

        scan_full = scan_pdf_objects(reopened, max_objects_scanned=5000)
        assert scan_full.scan_truncated is False
        assert scan_full.non_catalog_metadata_streams >= 1
        assert scan_full.piece_info_count >= 1
        assert scan_full.has_open_action is True
        assert scan_full.has_uri_action is True
        assert scan_full.uri_target_count >= 1

        scan_tiny = scan_pdf_objects(reopened, max_objects_scanned=2)
        assert scan_tiny.scan_truncated is True
        assert scan_tiny.objects_scanned == 2


def test_pdf_resource_bounds_page_limit_flag() -> None:
    multi_page = _build_basic_pdf_bytes(pages=5)
    validated = validate_uploaded_pdf(
        raw_filename="five_pages.pdf",
        data=multi_page,
        max_upload_size_bytes=25 * 1024 * 1024,
        max_pages=3,
    )
    assert validated.page_count == 5
    assert validated.page_count_exceeds_limit is True


def test_pdf_response_schemas_validate_cleanly() -> None:
    sha = "a" * 64
    file_info = PdfFileInfo(
        filename="sample.pdf",
        declared_extension=".pdf",
        size_bytes=1024,
        sha256=sha,
        pdf_version="1.7",
        page_count=1,
        is_linearized=False,
    )
    engine = PdfEngineInfo(pikepdf_version=pikepdf.__version__)

    inspect_model = PdfInspectionResponse(
        status="ok",
        engine=engine,
        file=file_info,
        security=PdfSecuritySummary(is_encrypted=False),
        doc_info={"status": "not_present"},  # type: ignore[arg-type]
        xmp={"status": "not_present"},  # type: ignore[arg-type]
        embedded_files=PdfEmbeddedFilesSummary(status="not_present"),
        counts=PdfInspectionCounts(),
    )
    assert inspect_model.file.mime_type == "application/pdf"

    clean_model = PdfCleanResponse(
        original_filename="sample.pdf",
        cleaned_filename="sample_cleaned.pdf",
        original_size_bytes=1024,
        cleaned_size_bytes=900,
        original_sha256=sha,
        cleaned_sha256="b" * 64,
        cleaning_status="cleaned_verified",
        engine=engine,
        options_applied=PdfCleaningOptionsApplied(),
        signature_impact=PdfSignatureImpact(note="No digital signatures detected."),
        verification=PdfCleanVerificationResult(
            verified=True,
            status="verified_clean",
            page_count_preserved=True,
            original_page_count=1,
            cleaned_page_count=1,
        ),
        download=DownloadInfo(
            download_token="tok123",
            download_url="/api/v1/clean/download/tok123",
            filename="sample_cleaned.pdf",
            mime_type="application/pdf",
            size_bytes=900,
            expires_in_seconds=600,
        ),
    )
    assert clean_model.cleaning_status == "cleaned_verified"

    compare_side = PdfCompareSide(
        file=file_info,
        security=PdfSecuritySummary(is_encrypted=False),
        counts=CompareSideTagCounts(
            total_tags=0,
            identifying_tags=0,
            technical_tags=0,
            group_count=0,
        ),
    )
    compare_model = PdfCompareResponse(
        status="ok",
        engine=engine,
        verdict="binary_identical",
        binary=BinaryComparisonSummary(
            binary_equal=True,
            sha256_match=True,
            file_a_sha256=sha,
            file_b_sha256=sha,
            size_bytes_a=1024,
            size_bytes_b=1024,
            size_delta_bytes=0,
        ),
        file_a=compare_side,
        file_b=compare_side,
        summary=PdfComparisonCountsSummary(),
        document_properties=[
            PdfPropertyDiff(
                key="page_count",
                label="Page Count",
                value_a=1,
                value_b=1,
                status="same",
            )
        ],
        metadata_diff=PdfMetadataDiffGroups(),
    )
    assert compare_model.verdict == "binary_identical"

    forensics_model = PdfForensicsResponse(
        status="ok",
        structural_status="intact",
        file=file_info,
        signature_analysis=PdfSignatureStructureSummary(magic_bytes_hex="255044462d312e37"),
        topology=PdfObjectTopologySummary(incremental_update_count=0),
        indicators=PdfRiskIndicatorsSummary(),
        counts=PdfForensicsCounts(),
    )
    assert forensics_model.structural_status == "intact"

    # Invalid sha256 length rejected strictly
    with pytest.raises(ValidationError):
        PdfFileInfo(
            filename="bad.pdf",
            size_bytes=10,
            sha256="short",
        )
