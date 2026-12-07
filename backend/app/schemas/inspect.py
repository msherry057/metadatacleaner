"""Structured response models for image metadata inspection."""

from typing import Any, Literal

from pydantic import BaseModel, Field

ImageFormat = Literal["JPEG", "PNG", "TIFF", "WebP", "HEIC"]

TagClassification = Literal["identifying", "technical"]

CategoryStatus = Literal[
    "found",
    "not_present",
    "not_checked",
    "unreadable",
    "unsupported",
    "extraction_failed",
]

GpsValidationStatus = Literal[
    "valid",
    "not_present",
    "invalid",
    "zero_placeholder",
]


class EngineInfo(BaseModel):
    """Metadata extraction engine details."""

    name: Literal["ExifTool"] = "ExifTool"
    version: str
    status: Literal["ok", "partial_warnings"]


class FileInfo(BaseModel):
    """Validated file metadata derived from binary header and extracted image traits."""

    filename: str
    declared_extension: str | None = None
    detected_format: ImageFormat
    mime_type: str
    size_bytes: int
    width: int | None = None
    height: int | None = None
    sha256: str | None = None


class ExifSummary(BaseModel):
    """Normalized EXIF camera and capture metadata."""

    status: CategoryStatus
    camera_make: str | None = None
    camera_model: str | None = None
    lens_info: str | None = None
    exposure_time: str | None = None
    aperture: str | None = None
    iso: int | str | None = None
    focal_length: str | None = None
    flash: str | None = None
    white_balance: str | None = None
    metering_mode: str | None = None
    orientation: str | None = None
    exposure_program: str | None = None
    date_time_original: str | None = None
    create_date: str | None = None
    modify_date: str | None = None
    offset_time: str | None = None
    software: str | None = None
    artist: str | None = None
    copyright: str | None = None
    user_comment: str | None = None
    image_description: str | None = None
    serial_number: str | None = None


class GpsSummary(BaseModel):
    """Validated GPS location metadata."""

    status: CategoryStatus
    validation_status: GpsValidationStatus
    latitude: float | None = None
    longitude: float | None = None
    latitude_dms: str | None = None
    longitude_dms: str | None = None
    coordinate_source: str | None = None
    altitude: float | str | None = None
    gps_timestamp: str | None = None
    direction: float | str | None = None
    validation_notes: list[str] = Field(default_factory=list)


class IptcSummary(BaseModel):
    """Normalized IPTC editorial and rights metadata."""

    status: CategoryStatus
    creator: str | None = None
    copyright: str | None = None
    description: str | None = None
    keywords: list[str] = Field(default_factory=list)
    city: str | None = None
    country: str | None = None
    state: str | None = None
    date_created: str | None = None
    byline_title: str | None = None
    originating_program: str | None = None
    credit: str | None = None


class XmpSummary(BaseModel):
    """Normalized XMP authorship, editing history, and document metadata."""

    status: CategoryStatus
    creator: str | None = None
    author: str | None = None
    software: str | None = None
    editing_application: str | None = None
    description: str | None = None
    copyright: str | None = None
    create_date: str | None = None
    modify_date: str | None = None
    metadata_date: str | None = None
    history: list[str] = Field(default_factory=list)
    document_properties: dict[str, Any] = Field(default_factory=dict)


class TechnicalSummary(BaseModel):
    """Image technical and color profile metadata."""

    status: CategoryStatus
    color_space: str | None = None
    icc_profile: dict[str, Any] = Field(default_factory=dict)
    resolution: dict[str, Any] = Field(default_factory=dict)
    compression: str | None = None
    bit_depth: int | str | None = None
    orientation: str | None = None


class AdditionalMetadataSummary(BaseModel):
    """MakerNotes, Photoshop blocks, embedded thumbnails, and remaining tag groups."""

    status: CategoryStatus
    has_maker_notes: bool = False
    maker_notes_tag_count: int = 0
    maker_notes_groups: list[str] = Field(default_factory=list)
    has_photoshop_metadata: bool = False
    photoshop_tag_count: int = 0
    has_embedded_thumbnail: bool = False
    thumbnail_info: str | None = None
    other_groups: list[str] = Field(default_factory=list)


class MetadataCategories(BaseModel):
    """Structured category summaries for the inspected image."""

    exif: ExifSummary
    gps: GpsSummary
    iptc: IptcSummary
    xmp: XmpSummary
    technical: TechnicalSummary
    additional: AdditionalMetadataSummary


class RawMetadataTag(BaseModel):
    """Single preserved metadata tag with original group, name, and value."""

    group: str
    name: str
    qualified_name: str
    value: Any
    classification: TagClassification | None = None


class MetadataCounts(BaseModel):
    """Exact counts computed from extracted tags."""

    total_tags: int
    group_count: int
    tags_by_group: dict[str, int]
    categories_present: list[str]
    identifying_tags: int = 0
    technical_tags: int = 0


class ImageInspectionResponse(BaseModel):
    """Complete structured response from POST /api/v1/inspect/image."""

    status: Literal["ok", "partial"]
    engine: EngineInfo
    file: FileInfo
    categories: MetadataCategories
    tag_groups: list[str]
    raw_tags: list[RawMetadataTag]
    counts: MetadataCounts
    warnings: list[str] = Field(default_factory=list)
    unsupported_or_unreadable: list[str] = Field(default_factory=list)
    advisory_warnings: list[str] = Field(default_factory=list)
