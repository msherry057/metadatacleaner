"""Structured Pydantic response models for Stage 7 Digital Forensics analysis."""

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.inspect import ImageFormat

StructuralStatus = Literal[
    "intact",
    "minor_anomalies",
    "corrupted_or_truncated",
    "signature_mismatch",
]

FindingSeverity = Literal["critical", "warning", "info"]

FindingCertainty = Literal[
    "confirmed_structural_error",
    "inconsistency_indicator",
    "informational_observation",
]

FindingCategory = Literal[
    "file_signature",
    "container_structure",
    "jpeg_segments",
    "png_chunks",
    "metadata_anomaly",
    "file_integrity",
]


class ForensicFileInfo(BaseModel):
    """Uploaded file descriptors and magic-byte vs. declared identity."""

    filename: str
    declared_extension: str | None = None
    declared_mime_type: str | None = None
    detected_format: ImageFormat
    detected_mime_type: str
    size_bytes: int
    width: int | None = None
    height: int | None = None


class FileIntegrityReport(BaseModel):
    """Cryptographic digest and structural completeness summary."""

    sha256: str
    structural_status: StructuralStatus
    signature_matches_extension: bool
    signature_matches_declared_mime: bool | None = None
    complete_container: bool
    truncated: bool
    trailing_bytes_count: int = 0
    note: str


class SignatureAnalysisReport(BaseModel):
    """Magic-byte comparison against extension and HTTP multipart Content-Type."""

    magic_bytes_hex: str
    detected_format: ImageFormat
    expected_format_from_extension: ImageFormat | None = None
    expected_format_from_mime: ImageFormat | None = None
    extension_mismatch: bool = False
    mime_mismatch: bool = False


class JpegSegmentRecord(BaseModel):
    """Single parsed JPEG marker/segment at an exact byte offset."""

    index: int
    marker: str
    name: str
    offset: int
    length: int
    classification: str | None = None
    detail: str | None = None


class JpegForensicsSummary(BaseModel):
    """Detailed JPEG marker, entropy scan, and segment findings summary."""

    has_soi: bool
    has_eoi: bool
    eoi_offset: int | None = None
    trailing_bytes_after_eoi: int = 0
    app_segments_summary: dict[str, int] = Field(default_factory=dict)
    app_classifications: list[str] = Field(default_factory=list)
    com_comment_count: int = 0
    dqt_count: int = 0
    dht_count: int = 0
    dri_count: int = 0
    sof_markers: list[str] = Field(default_factory=list)
    scan_count: int = 0
    stuffed_zero_bytes: int = 0
    restart_marker_count: int = 0
    duplicate_segment_types: list[str] = Field(default_factory=list)
    segments: list[JpegSegmentRecord] = Field(default_factory=list)


class PngChunkRecord(BaseModel):
    """Single parsed PNG chunk with offset, length, and CRC32 verification status."""

    index: int
    chunk_type: str
    offset: int
    length: int
    critical: bool
    expected_crc: str | None = None
    actual_crc: str | None = None
    crc_valid: bool
    detail: str | None = None


class PngForensicsSummary(BaseModel):
    """Detailed PNG chunk ordering, CRC32, decompression, and IEND summary."""

    has_ihdr: bool
    ihdr_first: bool
    has_idat: bool
    has_iend: bool
    iend_offset: int | None = None
    trailing_bytes_after_iend: int = 0
    idat_count: int = 0
    crc_failure_count: int = 0
    compressed_chunks_checked: int = 0
    compressed_chunk_errors: list[str] = Field(default_factory=list)
    chunk_type_counts: dict[str, int] = Field(default_factory=dict)
    chunks: list[PngChunkRecord] = Field(default_factory=list)


class BoundedContainerSummary(BaseModel):
    """Structural summary for TIFF, WebP, or HEIC containers."""

    container_type: Literal["TIFF", "WebP", "HEIC"]
    details: dict[str, str | int | bool | list[str] | None] = Field(
        default_factory=dict
    )
    checks_performed: list[str] = Field(default_factory=list)
    checks_not_performed: list[str] = Field(default_factory=list)


class ContainerStructureReport(BaseModel):
    """Normalized structural inspection output across supported image formats."""

    format: ImageFormat
    total_segments_or_chunks: int = 0
    segments_truncated: bool = False
    jpeg: JpegForensicsSummary | None = None
    png: PngForensicsSummary | None = None
    container_summary: BoundedContainerSummary | None = None
    container_notes: list[str] = Field(default_factory=list)


class MetadataAnomaliesReport(BaseModel):
    """Structured metadata consistency indicators derived from ExifTool output."""

    exiftool_checked: bool
    dimension_discrepancies: list[str] = Field(default_factory=list)
    timestamp_inconsistencies: list[str] = Field(default_factory=list)
    identity_and_software_conflicts: list[str] = Field(default_factory=list)
    orientation_conflicts: list[str] = Field(default_factory=list)


class ForensicFinding(BaseModel):
    """Single evidentiary forensic finding with certainty, evidence, and limitations."""

    id: str
    category: FindingCategory
    severity: FindingSeverity
    certainty: FindingCertainty
    title: str
    evidence: str
    byte_offset: int | None = None
    technical_explanation: str
    limitation_note: str


class ForensicFindingsCounts(BaseModel):
    """Aggregate counts split by severity and certainty."""

    critical_count: int = 0
    warning_count: int = 0
    info_count: int = 0
    confirmed_structural_errors: int = 0
    inconsistency_indicators: int = 0
    informational_observations: int = 0


class ImageForensicsResponse(BaseModel):
    """Complete structured response from POST /api/v1/forensics/analyze."""

    status: Literal["ok", "partial"]
    file: ForensicFileInfo
    integrity: FileIntegrityReport
    signature_analysis: SignatureAnalysisReport
    structure: ContainerStructureReport
    metadata_anomalies: MetadataAnomaliesReport
    findings: list[ForensicFinding] = Field(default_factory=list)
    counts: ForensicFindingsCounts
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
