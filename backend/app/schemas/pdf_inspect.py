"""Structured Pydantic response models for PDF metadata inspection."""

from typing import Any, Literal

from pydantic import BaseModel, Field

PdfInspectionEngineName = Literal["pikepdf", "pikepdf+ExifTool"]
PdfMetadataClassification = Literal["identifying", "technical"]
PdfCategoryStatus = Literal[
    "found",
    "not_present",
    "locked_encrypted",
    "parse_error",
    "truncated",
]


class PdfEngineInfo(BaseModel):
    """Extraction engine details for PDF inspection."""

    name: PdfInspectionEngineName = "pikepdf"
    pikepdf_version: str
    exiftool_version: str | None = None
    status: Literal["ok", "partial_warnings"] = "ok"


class PdfFileInfo(BaseModel):
    """Validated PDF document descriptors and structural header traits."""

    filename: str
    declared_extension: str | None = None
    mime_type: Literal["application/pdf"] = "application/pdf"
    size_bytes: int = Field(ge=0)
    sha256: str = Field(min_length=64, max_length=64)
    pdf_version: str | None = None
    header_offset: int = Field(default=0, ge=0)
    page_count: int | None = Field(default=None, ge=0)
    page_count_exceeds_limit: bool = False
    is_linearized: bool | None = None


class PdfPermissionsSummary(BaseModel):
    """Explicit PDF access permission flags exposed by the encryption dictionary."""

    accessibility: bool | None = None
    extract: bool | None = None
    modify_annotation: bool | None = None
    modify_assembly: bool | None = None
    modify_form: bool | None = None
    modify_other: bool | None = None
    print_lowres: bool | None = None
    print_highres: bool | None = None


class PdfSignatureCoverageEntry(BaseModel):
    """Static inspection of an AcroForm /Sig dictionary and /ByteRange coverage."""

    field_name: str
    filter_name: str | None = None
    sub_filter: str | None = None
    signer_name: str | None = None
    reason: str | None = None
    location: str | None = None
    contact_info: str | None = None
    signed_at: str | None = None
    byte_range: list[int] = Field(default_factory=list)
    covers_entire_file: bool | None = None
    trailing_bytes_outside_byterange: int | None = Field(default=None, ge=0)


class PdfSecuritySummary(BaseModel):
    """Encryption, access restriction, and signature presence summary."""

    is_encrypted: bool
    encryption_filter: str | None = None
    encryption_version: int | None = None
    encryption_revision: int | None = None
    key_length_bits: int | None = Field(default=None, ge=0)
    password_required_to_open: bool = False
    permissions: PdfPermissionsSummary = Field(default_factory=PdfPermissionsSummary)
    has_digital_signatures: bool = False
    signature_count: int = Field(default=0, ge=0)
    signature_fields: list[str] = Field(default_factory=list)
    signatures: list[PdfSignatureCoverageEntry] = Field(default_factory=list)


class PdfDocumentInfoSummary(BaseModel):
    """Normalized PDF Document Information (/Info) dictionary metadata."""

    status: PdfCategoryStatus
    title: str | None = None
    author: str | None = None
    subject: str | None = None
    keywords: list[str] = Field(default_factory=list)
    creator: str | None = None
    producer: str | None = None
    creation_date: str | None = None
    modification_date: str | None = None
    trapped: str | None = None
    custom_properties: dict[str, str] = Field(default_factory=dict)


class PdfXmpSummary(BaseModel):
    """Safely parsed Catalog XMP XML metadata summary (defusedxml, no external fetches)."""

    status: PdfCategoryStatus
    present: bool = False
    packet_bytes: int = Field(default=0, ge=0)
    truncated: bool = False
    namespaces: list[str] = Field(default_factory=list)
    parsed_fields: dict[str, Any] = Field(default_factory=dict)
    parse_warnings: list[str] = Field(default_factory=list)


class PdfEmbeddedFileEntry(BaseModel):
    """Metadata header of a single embedded attachment inside the PDF."""

    filename: str
    description: str | None = None
    size_bytes: int | None = Field(default=None, ge=0)
    mime_type: str | None = None
    creation_date: str | None = None
    modification_date: str | None = None
    source: Literal["embedded_files_tree", "associated_file", "page_annotation"]


class PdfEmbeddedFilesSummary(BaseModel):
    """Bounded enumeration of embedded attachments detected in the PDF."""

    status: PdfCategoryStatus
    count: int = Field(default=0, ge=0)
    truncated: bool = False
    files: list[PdfEmbeddedFileEntry] = Field(default_factory=list)


class PdfMetadataStreamRef(BaseModel):
    """Reference to an embedded /Metadata stream anywhere in the scanned object graph."""

    object_ref: str
    owner_type: str | None = None
    subtype: str | None = None
    byte_length: int = Field(default=0, ge=0)
    location: Literal["catalog", "page", "xobject", "font", "other"]


class PdfRawTag(BaseModel):
    """Normalized metadata tag entry with explicit identifying/technical classification."""

    group: str
    name: str
    qualified_name: str
    value: Any
    classification: PdfMetadataClassification
    source: Literal["pikepdf", "exiftool"]


class PdfInspectionCounts(BaseModel):
    """Summary counts for extracted PDF metadata."""

    total_tags: int = Field(default=0, ge=0)
    identifying_tags: int = Field(default=0, ge=0)
    technical_tags: int = Field(default=0, ge=0)
    objects_scanned: int = Field(default=0, ge=0)
    object_scan_truncated: bool = False
    non_catalog_metadata_streams: int = Field(default=0, ge=0)
    piece_info_count: int = Field(default=0, ge=0)
    raw_tags_truncated: bool = False


class PdfInspectionResponse(BaseModel):
    """Complete structured response for POST /api/v1/inspect/pdf."""

    status: Literal["ok", "partial"]
    engine: PdfEngineInfo
    file: PdfFileInfo
    security: PdfSecuritySummary
    doc_info: PdfDocumentInfoSummary
    xmp: PdfXmpSummary
    embedded_files: PdfEmbeddedFilesSummary
    metadata_streams: list[PdfMetadataStreamRef] = Field(default_factory=list)
    raw_tags: list[PdfRawTag] = Field(default_factory=list)
    counts: PdfInspectionCounts
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
