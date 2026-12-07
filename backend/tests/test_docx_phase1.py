"""Comprehensive Phase 1 security, validation, XML/ZIP, config, and schema tests for DOCX."""

from io import BytesIO
import struct
import zipfile

from pydantic import ValidationError
import pytest

from app.core.config import Settings
from app.schemas.clean import DownloadInfo
from app.schemas.compare import BinaryComparisonSummary, CompareSideTagCounts
from app.schemas.docx_clean import (
    DocxCleaningOptionsApplied,
    DocxCleanResponse,
    DocxCleanVerificationResult,
    DocxSignatureImpact,
)
from app.schemas.docx_compare import (
    DocxCompareResponse,
    DocxCompareSide,
    DocxComparisonCountsSummary,
    DocxContentComparisonSummary,
    DocxMetadataDiffGroups,
    DocxPropertyDiff,
)
from app.schemas.docx_forensics import (
    DocxForensicsCounts,
    DocxForensicsResponse,
    DocxOpcTopologySummary,
    DocxRiskIndicatorsSummary,
    DocxZipStructureSummary,
)
from app.schemas.docx_inspect import (
    DocxAppPropertiesSummary,
    DocxCollaborationSummary,
    DocxCorePropertiesSummary,
    DocxCustomPropertiesSummary,
    DocxEngineInfo,
    DocxFileInfo,
    DocxInspectionCounts,
    DocxInspectionResponse,
    DocxSecuritySummary,
)
from app.services.docx_common import (
    OLE2_MAGIC,
    DocxArchiveLimitError,
    DocxUnsafeXmlError,
    extract_app_properties,
    extract_core_properties,
    extract_custom_properties,
    normalize_iso_datetime,
    parse_xml_bytes_safely,
)
from app.services.docx_validation import (
    DocxExtensionMismatchError,
    DocxMacroEnabledUnsupportedError,
    DocxSecurityValidationError,
    EncryptedDocxUnsupportedError,
    LegacyDocUnsupportedError,
    MalformedDocxError,
    UnsupportedDocxTypeError,
    UnsupportedOfficeFormatError,
    validate_uploaded_docx,
)
from app.services.file_validation import EmptyFileError, FileTooLargeError

DEFAULT_CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
  <Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>
  <Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>
  <Override PartName="/docProps/custom.xml" ContentType="application/vnd.openxmlformats-officedocument.custom-properties+xml"/>
</Types>"""

DEFAULT_ROOT_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>
  <Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>
</Relationships>"""

MINIMAL_WORD_DOC = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:p><w:r><w:t>Phase 1 test document body.</w:t></w:r></w:p>
  </w:body>
</w:document>"""

CORE_XML_SAMPLE = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
  xmlns:dc="http://purl.org/dc/elements/1.1/"
  xmlns:dcterms="http://purl.org/dc/terms/">
  <dc:title>Contract Draft</dc:title>
  <dc:creator>Alice Analyst</dc:creator>
  <cp:lastModifiedBy>Bob Reviewer</cp:lastModifiedBy>
  <cp:revision>7</cp:revision>
  <cp:keywords>confidential, internal</cp:keywords>
  <dcterms:created>2026-01-15T09:30:00Z</dcterms:created>
  <dcterms:modified>2026-02-01T14:45:10+02:00</dcterms:modified>
</cp:coreProperties>"""

APP_XML_SAMPLE = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">
  <Application>Microsoft Office Word</Application>
  <AppVersion>16.0000</AppVersion>
  <Company>Acme Forensics Ltd</Company>
  <Manager>Carol Lead</Manager>
  <Template>Normal.dotm</Template>
  <TotalTime>42</TotalTime>
  <Pages>3</Pages>
  <Words>450</Words>
  <SharedDoc>false</SharedDoc>
</Properties>"""

CUSTOM_XML_SAMPLE = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/custom-properties"
  xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">
  <property fmtid="{D5CDD505-2E9C-101B-9397-08002B2CF9AE}" pid="2" name="CaseNumber">
    <vt:lpwstr>CASE-2026-009</vt:lpwstr>
  </property>
  <property fmtid="{D5CDD505-2E9C-101B-9397-08002B2CF9AE}" pid="3" name="Reviewed">
    <vt:bool>true</vt:bool>
  </property>
</Properties>"""


def _build_zip(entries: list[tuple[str, bytes]], *, compression: int = zipfile.ZIP_DEFLATED) -> bytes:
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w", compression=compression) as zf:
        for name, data in entries:
            zf.writestr(name, data)
    return buf.getvalue()


def _build_minimal_docx(extra_entries: list[tuple[str, bytes]] | None = None) -> bytes:
    entries: list[tuple[str, bytes]] = [
        ("[Content_Types].xml", DEFAULT_CONTENT_TYPES.encode("utf-8")),
        ("_rels/.rels", DEFAULT_ROOT_RELS.encode("utf-8")),
        ("word/document.xml", MINIMAL_WORD_DOC.encode("utf-8")),
        ("docProps/core.xml", CORE_XML_SAMPLE.encode("utf-8")),
        ("docProps/app.xml", APP_XML_SAMPLE.encode("utf-8")),
        ("docProps/custom.xml", CUSTOM_XML_SAMPLE.encode("utf-8")),
    ]
    if extra_entries:
        entries.extend(extra_entries)
    return _build_zip(entries)


def test_docx_config_defaults_and_bounds() -> None:
    settings = Settings()
    assert settings.docx_max_entries == 1000
    assert settings.docx_max_entry_uncompressed_bytes == 20 * 1024 * 1024
    assert settings.docx_max_total_uncompressed_bytes == 100 * 1024 * 1024
    assert settings.docx_max_compression_ratio == 100
    assert settings.docx_max_xml_bytes == 5 * 1024 * 1024
    assert settings.docx_max_raw_tags == 2000
    assert settings.docx_max_forensic_findings == 200

    with pytest.raises(ValidationError):
        Settings(docx_max_entries=5)
    with pytest.raises(ValidationError):
        Settings(docx_max_entry_uncompressed_bytes=1024)
    with pytest.raises(ValidationError):
        Settings(docx_max_total_uncompressed_bytes=1024)
    with pytest.raises(ValidationError):
        Settings(docx_max_compression_ratio=1)
    with pytest.raises(ValidationError):
        Settings(docx_max_xml_bytes=1024)
    with pytest.raises(ValidationError):
        Settings(docx_max_raw_tags=10)
    with pytest.raises(ValidationError):
        Settings(docx_max_forensic_findings=5)


def test_valid_docx_recognized_and_xml_properties_parsed() -> None:
    docx_bytes = _build_minimal_docx()
    validated = validate_uploaded_docx(
        raw_filename="../unsafe/Contract.docx",
        data=docx_bytes,
        max_upload_size_bytes=25 * 1024 * 1024,
    )
    assert validated.filename == "Contract.docx"
    assert validated.declared_extension == ".docx"
    assert validated.safe_extension == ".docx"
    assert validated.entry_count == 6
    assert validated.main_part_path == "word/document.xml"
    assert len(validated.sha256) == 64

    core = extract_core_properties(
        parse_xml_bytes_safely(CORE_XML_SAMPLE.encode("utf-8"), max_xml_bytes=65_536)
    )
    assert core.status == "found"
    assert core.title == "Contract Draft"
    assert core.creator == "Alice Analyst"
    assert core.last_modified_by == "Bob Reviewer"
    assert core.revision == "7"
    assert core.keywords == ["confidential", "internal"]
    assert core.created == "2026-01-15T09:30:00Z"
    assert core.modified == "2026-02-01T12:45:10Z"

    app = extract_app_properties(
        parse_xml_bytes_safely(APP_XML_SAMPLE.encode("utf-8"), max_xml_bytes=65_536)
    )
    assert app.application == "Microsoft Office Word"
    assert app.company == "Acme Forensics Ltd"
    assert app.manager == "Carol Lead"
    assert app.total_time_minutes == 42
    assert app.shared_doc is False

    custom = extract_custom_properties(
        parse_xml_bytes_safely(CUSTOM_XML_SAMPLE.encode("utf-8"), max_xml_bytes=65_536)
    )
    assert custom.count == 2
    assert custom.properties[0].name == "CaseNumber"
    assert custom.properties[0].value == "CASE-2026-009"
    assert normalize_iso_datetime(None) is None


def test_rejects_empty_oversized_invalid_zip_and_extension_mismatch() -> None:
    with pytest.raises(EmptyFileError):
        validate_uploaded_docx(
            raw_filename="empty.docx",
            data=b"",
            max_upload_size_bytes=1024 * 1024,
        )

    with pytest.raises(FileTooLargeError):
        validate_uploaded_docx(
            raw_filename="huge.docx",
            data=b"PK\x03\x04" + b"A" * 2048,
            max_upload_size_bytes=1024,
        )

    with pytest.raises(UnsupportedDocxTypeError):
        validate_uploaded_docx(
            raw_filename="fake.docx",
            data=b"%PDF-1.7\nnot a docx\n%%EOF",
            max_upload_size_bytes=1024 * 1024,
        )

    # Starts with ZIP local header magic but malformed central directory
    with pytest.raises(MalformedDocxError):
        validate_uploaded_docx(
            raw_filename="corrupt.docx",
            data=b"PK\x03\x04" + b"\x00" * 64,
            max_upload_size_bytes=1024 * 1024,
        )

    # Valid DOCX disguised with wrong extension
    docx_bytes = _build_minimal_docx()
    with pytest.raises(DocxExtensionMismatchError) as exc:
        validate_uploaded_docx(
            raw_filename="disguised.pdf",
            data=docx_bytes,
            max_upload_size_bytes=1024 * 1024,
        )
    assert exc.value.status_code == 400
    assert exc.value.code == "EXTENSION_CONTENT_MISMATCH"


def test_legacy_doc_and_encrypted_ooxml_or_zip_detected_distinctly() -> None:
    legacy_doc = OLE2_MAGIC + b"\x00" * 64 + "WordDocument".encode("utf-16-le") + b"\x00" * 64
    with pytest.raises(LegacyDocUnsupportedError) as doc_exc:
        validate_uploaded_docx(
            raw_filename="legacy.doc",
            data=legacy_doc,
            max_upload_size_bytes=1024 * 1024,
        )
    assert doc_exc.value.status_code == 415
    assert doc_exc.value.code == "LEGACY_DOC_UNSUPPORTED"

    encrypted_ole2 = (
        OLE2_MAGIC
        + b"\x00" * 32
        + "EncryptionInfo".encode("utf-16-le")
        + b"\x00" * 16
        + "EncryptedPackage".encode("utf-16-le")
    )
    with pytest.raises(EncryptedDocxUnsupportedError) as enc_exc:
        validate_uploaded_docx(
            raw_filename="protected.docx",
            data=encrypted_ole2,
            max_upload_size_bytes=1024 * 1024,
        )
    assert enc_exc.value.status_code == 422
    assert enc_exc.value.code == "DOCX_ENCRYPTED_PASSWORD_REQUIRED"

    # ZIP entry with general purpose encryption flag bit (bit 0 = 0x1) set
    raw_zip = bytearray(_build_minimal_docx())
    # Patch local + central directory flags to simulate ZIP encryption bit
    first_flag_idx = raw_zip.index(b"PK\x03\x04") + 6
    raw_zip[first_flag_idx] |= 0x01
    cd_flag_idx = raw_zip.index(b"PK\x01\x02") + 8
    raw_zip[cd_flag_idx] |= 0x01
    with pytest.raises(EncryptedDocxUnsupportedError):
        validate_uploaded_docx(
            raw_filename="zip_encrypted.docx",
            data=bytes(raw_zip),
            max_upload_size_bytes=1024 * 1024,
        )


def test_prevents_xlsx_pptx_and_docm_misclassification_even_when_renamed() -> None:
    xlsx_bytes = _build_zip(
        [
            (
                "[Content_Types].xml",
                b'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                b'<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/></Types>',
            ),
            ("xl/workbook.xml", b"<workbook/>"),
        ]
    )
    for name in ("sheet.xlsx", "renamed_sheet.docx"):
        with pytest.raises(UnsupportedOfficeFormatError) as exc:
            validate_uploaded_docx(
                raw_filename=name,
                data=xlsx_bytes,
                max_upload_size_bytes=1024 * 1024,
            )
        assert exc.value.code == "OFFICE_FORMAT_NOT_DOCX"
        assert exc.value.details.get("detected_format") == "XLSX"

    pptx_bytes = _build_zip(
        [
            (
                "[Content_Types].xml",
                b'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                b'<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/></Types>',
            ),
            ("ppt/presentation.xml", b"<presentation/>"),
        ]
    )
    with pytest.raises(UnsupportedOfficeFormatError) as pptx_exc:
        validate_uploaded_docx(
            raw_filename="slides.docx",
            data=pptx_bytes,
            max_upload_size_bytes=1024 * 1024,
        )
    assert pptx_exc.value.details.get("detected_format") == "PPTX"

    docm_bytes = _build_zip(
        [
            (
                "[Content_Types].xml",
                b'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                b'<Override PartName="/word/document.xml" ContentType="application/vnd.ms-word.document.macroEnabled.main+xml"/></Types>',
            ),
            ("word/document.xml", MINIMAL_WORD_DOC.encode("utf-8")),
            ("word/vbaProject.bin", b"FAKEVBA"),
        ]
    )
    for name in ("macro.docm", "macro_renamed.docx"):
        with pytest.raises(DocxMacroEnabledUnsupportedError) as docm_exc:
            validate_uploaded_docx(
                raw_filename=name,
                data=docm_bytes,
                max_upload_size_bytes=1024 * 1024,
            )
        assert docm_exc.value.status_code == 415
        assert docm_exc.value.code == "DOCM_UNSUPPORTED_FILE_TYPE"


def test_zip_entry_count_cumulative_and_per_entry_size_limits_including_spoofed_cd() -> None:
    # 1. Entry count exceeded
    many_entries = [(f"word/extra_{i}.xml", b"<x/>") for i in range(15)]
    docx_many = _build_minimal_docx(extra_entries=many_entries)
    with pytest.raises(DocxSecurityValidationError) as exc_cnt:
        validate_uploaded_docx(
            raw_filename="many.docx",
            data=docx_many,
            max_upload_size_bytes=1024 * 1024,
            max_entries=10,
        )
    assert exc_cnt.value.code == "DOCX_RESOURCE_LIMIT_EXCEEDED"

    # 2. Per-entry uncompressed limit exceeded
    big_entry = _build_minimal_docx(
        extra_entries=[("word/media/big.bin", b"ABCD" * 50_000)]
    )
    with pytest.raises(DocxSecurityValidationError) as exc_entry:
        validate_uploaded_docx(
            raw_filename="big_entry.docx",
            data=big_entry,
            max_upload_size_bytes=5 * 1024 * 1024,
            max_entry_uncompressed_bytes=100_000,
        )
    assert exc_entry.value.code == "DOCX_RESOURCE_LIMIT_EXCEEDED"

    # 3. Cumulative uncompressed limit exceeded across multiple smaller entries
    multi_medium = _build_minimal_docx(
        extra_entries=[
            ("word/media/p1.bin", b"1234567890" * 6_000),
            ("word/media/p2.bin", b"abcdefghij" * 6_000),
        ]
    )
    with pytest.raises(DocxSecurityValidationError) as exc_total:
        validate_uploaded_docx(
            raw_filename="big_total.docx",
            data=multi_medium,
            max_upload_size_bytes=5 * 1024 * 1024,
            max_entry_uncompressed_bytes=80_000,
            max_total_uncompressed_bytes=90_000,
        )
    assert exc_total.value.code == "DOCX_RESOURCE_LIMIT_EXCEEDED"

    # 4. Spoofed central directory file_size: DEFLATE stream actually expands to ~180 KB
    # (> 100 KB limit) while central directory falsely claims 16 bytes (ratio ~10:1 < 100:1)
    payload_bytes = b"".join(f"{i:06d}ABCDEF".encode("ascii") for i in range(15_000))
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", DEFAULT_CONTENT_TYPES.encode("utf-8"))
        zf.writestr("_rels/.rels", DEFAULT_ROOT_RELS.encode("utf-8"))
        zf.writestr("word/document.xml", MINIMAL_WORD_DOC.encode("utf-8"))
        zf.writestr("word/media/spoofed.bin", payload_bytes)
    spoofed = bytearray(buf.getvalue())
    marker = b"word/media/spoofed.bin"
    lh_pos = spoofed.find(marker)
    pk0304_pos = spoofed.rfind(b"PK\x03\x04", 0, lh_pos)
    struct.pack_into("<I", spoofed, pk0304_pos + 22, 16)
    cd_pos = spoofed.rfind(marker)
    pk0102_pos = spoofed.rfind(b"PK\x01\x02", 0, cd_pos)
    struct.pack_into("<I", spoofed, pk0102_pos + 24, 16)
    with pytest.raises(DocxSecurityValidationError) as exc_spoof:
        validate_uploaded_docx(
            raw_filename="spoofed_cd.docx",
            data=bytes(spoofed),
            max_upload_size_bytes=5 * 1024 * 1024,
            max_entry_uncompressed_bytes=100_000,
            max_total_uncompressed_bytes=200_000,
            max_compression_ratio=100,
        )
    assert exc_spoof.value.code == "DOCX_RESOURCE_LIMIT_EXCEEDED"


def test_compression_ratio_zip_bomb_protection() -> None:
    # Highly compressible 500 KB zero buffer compresses to < 1 KB (> 500:1 ratio)
    bomb_docx = _build_minimal_docx(
        extra_entries=[("word/media/zeros.bin", b"\x00" * 500_000)]
    )
    with pytest.raises(DocxSecurityValidationError) as exc:
        validate_uploaded_docx(
            raw_filename="bomb.docx",
            data=bomb_docx,
            max_upload_size_bytes=5 * 1024 * 1024,
            max_compression_ratio=100,
        )
    assert exc.value.code == "DOCX_RESOURCE_LIMIT_EXCEEDED"


def test_duplicate_exact_and_case_shadowed_member_rejection() -> None:
    # 1. Exact duplicate entries written sequentially
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", DEFAULT_CONTENT_TYPES.encode("utf-8"))
        zf.writestr("_rels/.rels", DEFAULT_ROOT_RELS.encode("utf-8"))
        zf.writestr("word/document.xml", MINIMAL_WORD_DOC.encode("utf-8"))
        with pytest.warns(UserWarning, match="Duplicate name"):
            zf.writestr("word/document.xml", MINIMAL_WORD_DOC.encode("utf-8"))
    with pytest.raises(DocxSecurityValidationError) as dup_exc:
        validate_uploaded_docx(
            raw_filename="dup.docx",
            data=buf.getvalue(),
            max_upload_size_bytes=1024 * 1024,
        )
    assert dup_exc.value.code == "DOCX_DUPLICATE_MEMBER"

    # 2. Case-shadowed duplicate (e.g. word/document.xml and WORD/DOCUMENT.XML)
    shadowed = _build_minimal_docx(
        extra_entries=[("WORD/DOCUMENT.XML", MINIMAL_WORD_DOC.encode("utf-8"))]
    )
    with pytest.raises(DocxSecurityValidationError) as shadow_exc:
        validate_uploaded_docx(
            raw_filename="shadow.docx",
            data=shadowed,
            max_upload_size_bytes=1024 * 1024,
        )
    assert shadow_exc.value.code == "DOCX_DUPLICATE_MEMBER"


@pytest.mark.parametrize(
    ("placeholder", "raw_override"),
    [
        ("../escape.xml", None),
        ("word/../../escape.xml", None),
        ("/etc/passwd", None),
        ("word/nested_bs.xml", b"word\\nested_bs.xml"),
        ("C:word/drive.xml", None),
        ("word/nullxbyte.xml", b"word/null\x00byte.xml"),
        ("word//emptyseg.xml", None),
    ],
)
def test_zip_path_traversal_and_unsafe_paths_rejected(
    placeholder: str,
    raw_override: bytes | None,
) -> None:
    bad_docx = _build_minimal_docx(extra_entries=[(placeholder, b"<x/>")])
    if raw_override is not None:
        raw_placeholder = placeholder.encode("ascii")
        assert len(raw_placeholder) == len(raw_override)
        bad_docx = bad_docx.replace(raw_placeholder, raw_override)
    with pytest.raises(DocxSecurityValidationError) as exc:
        validate_uploaded_docx(
            raw_filename="traversal.docx",
            data=bad_docx,
            max_upload_size_bytes=1024 * 1024,
        )
    assert exc.value.code == "DOCX_UNSAFE_ARCHIVE_PATH"


def test_xml_size_limit_and_xxe_dtd_protection() -> None:
    # Distinct indexed overrides keep DEFLATE compression ratio well under 100:1 while exceeding 20 KB
    overrides = "".join(
        f'<Override PartName="/word/section_{i:04d}_{i * 7919}.xml" '
        f'ContentType="application/vnd.openxmlformats-officedocument.customXml+xml"/>'
        for i in range(400)
    )
    oversized_ct = (
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Override PartName="/word/document.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        + overrides
        + "</Types>"
    ).encode("utf-8")
    docx_large_xml = _build_zip(
        [
            ("[Content_Types].xml", oversized_ct),
            ("word/document.xml", MINIMAL_WORD_DOC.encode("utf-8")),
        ]
    )
    with pytest.raises(DocxSecurityValidationError) as xml_size_exc:
        validate_uploaded_docx(
            raw_filename="large_xml.docx",
            data=docx_large_xml,
            max_upload_size_bytes=1024 * 1024,
            max_xml_bytes=20_000,
        )
    assert xml_size_exc.value.code == "DOCX_XML_TOO_LARGE"

    # XXE / external DTD attempt inside [Content_Types].xml
    xxe_payload = (
        b'<?xml version="1.0" encoding="UTF-8"?>'
        b'<!DOCTYPE foo [<!ENTITY xxe SYSTEM "http://127.0.0.1:9999/secret">]>'
        b'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">&xxe;</Types>'
    )
    with pytest.raises(DocxUnsafeXmlError):
        parse_xml_bytes_safely(xxe_payload, max_xml_bytes=65_536, part_name="xxe.xml")

    xxe_docx = _build_zip(
        [
            ("[Content_Types].xml", xxe_payload),
            ("word/document.xml", MINIMAL_WORD_DOC.encode("utf-8")),
        ]
    )
    with pytest.raises(DocxSecurityValidationError) as xxe_exc:
        validate_uploaded_docx(
            raw_filename="xxe.docx",
            data=xxe_docx,
            max_upload_size_bytes=1024 * 1024,
        )
    assert xxe_exc.value.code == "DOCX_UNSAFE_XML"

    # Entity expansion (Billion Laughs) protection
    billion_laughs = (
        b'<?xml version="1.0"?>'
        b'<!DOCTYPE lolz [<!ENTITY lol "lol"><!ENTITY lol2 "&lol;&lol;&lol;">]>'
        b"<lolz>&lol2;</lolz>"
    )
    with pytest.raises(DocxUnsafeXmlError):
        parse_xml_bytes_safely(billion_laughs, max_xml_bytes=65_536)

    with pytest.raises(DocxArchiveLimitError):
        parse_xml_bytes_safely(b"<a/>" * 50, max_xml_bytes=50)


def test_docx_pydantic_schemas_and_custom_xml_default_false() -> None:
    file_info = DocxFileInfo(
        filename="contract.docx",
        declared_extension=".docx",
        size_bytes=4096,
        sha256="a" * 64,
        entry_count=6,
        total_uncompressed_bytes=12_000,
        main_part_path="word/document.xml",
        main_content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml",
    )
    engine = DocxEngineInfo(
        python_version="3.12.4",
        defusedxml_version="0.7.1",
        status="ok",
    )
    security = DocxSecuritySummary(has_digital_signatures=False, signature_count=0)

    insp = DocxInspectionResponse(
        status="ok",
        engine=engine,
        file=file_info,
        security=security,
        core_properties=DocxCorePropertiesSummary(status="found", creator="Alice"),
        app_properties=DocxAppPropertiesSummary(status="found", company="Acme"),
        custom_properties=DocxCustomPropertiesSummary(status="not_present"),
        collaboration=DocxCollaborationSummary(),
        counts=DocxInspectionCounts(total_tags=2, identifying_tags=2, technical_tags=0),
    )
    assert insp.file.mime_type.endswith("wordprocessingml.document")

    # Critical design invariant: custom_xml_removed must default to False
    default_options = DocxCleaningOptionsApplied()
    assert default_options.custom_xml_removed is False

    cln = DocxCleanResponse(
        original_filename="contract.docx",
        cleaned_filename="contract_cleaned.docx",
        original_size_bytes=4096,
        cleaned_size_bytes=3500,
        original_sha256="a" * 64,
        cleaned_sha256="b" * 64,
        cleaning_status="cleaned_verified",
        engine=engine,
        options_applied=default_options,
        signature_impact=DocxSignatureImpact(note="No XML digital signatures detected."),
        verification=DocxCleanVerificationResult(
            verified=True,
            status="verified_clean",
            main_text_preserved=True,
            original_text_sha256="c" * 64,
            cleaned_text_sha256="c" * 64,
        ),
        download=DownloadInfo(
            download_token="tok",
            download_url="/api/v1/clean/download/tok",
            filename="contract_cleaned.docx",
            mime_type=file_info.mime_type,
            size_bytes=3500,
            expires_in_seconds=600,
        ),
    )
    assert cln.options_applied.custom_xml_removed is False

    cmp_side = DocxCompareSide(
        file=file_info,
        security=security,
        counts=CompareSideTagCounts(
            total_tags=2,
            identifying_tags=2,
            technical_tags=0,
            group_count=1,
        ),
    )
    cmp_res = DocxCompareResponse(
        status="ok",
        engine=engine,
        verdict="binary_identical",
        binary=BinaryComparisonSummary(
            binary_equal=True,
            sha256_match=True,
            file_a_sha256="a" * 64,
            file_b_sha256="a" * 64,
            size_bytes_a=4096,
            size_bytes_b=4096,
            size_delta_bytes=0,
        ),
        content_comparison=DocxContentComparisonSummary(
            document_text_digest_a="c" * 64,
            document_text_digest_b="c" * 64,
            text_content_equal=True,
            metadata_equal=True,
            equality_distinction_note="Binary, metadata, and extracted document text match.",
        ),
        file_a=cmp_side,
        file_b=cmp_side,
        summary=DocxComparisonCountsSummary(),
        document_properties=[DocxPropertyDiff(key="creator", label="Author", value_a="Alice", value_b="Alice", status="same")],
        metadata_diff=DocxMetadataDiffGroups(),
    )
    assert cmp_res.content_comparison.text_content_equal is True

    foren = DocxForensicsResponse(
        status="ok",
        structural_status="intact",
        file=file_info,
        zip_structure=DocxZipStructureSummary(magic_bytes_hex="504b0304", entry_count=6),
        opc_topology=DocxOpcTopologySummary(has_content_types=True, has_root_rels=True, has_main_document=True),
        indicators=DocxRiskIndicatorsSummary(),
        counts=DocxForensicsCounts(),
    )
    assert foren.structural_status == "intact"
