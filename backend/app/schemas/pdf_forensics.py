"""Structured Pydantic response models for static PDF container & structure forensics."""

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.forensics import FindingCertainty, FindingSeverity
from app.schemas.pdf_inspect import (
    PdfFileInfo,
    PdfMetadataStreamRef,
    PdfSignatureCoverageEntry,
)

PdfStructuralStatus = Literal[
    "intact",
    "minor_anomalies",
    "corrupted_or_truncated",
    "encrypted_locked",
    "signature_mismatch",
]

PdfFindingCategory = Literal[
    "file_signature",
    "pdf_structure",
    "incremental_updates",
    "metadata_streams",
    "embedded_files",
    "encryption_and_signatures",
    "active_content_indicators",
    "metadata_anomaly",
]


class PdfSignatureStructureSummary(BaseModel):
    """Raw PDF header, EOF, and startxref layout details."""

    magic_bytes_hex: str
    header_offset: int = Field(default=0, ge=0)
    header_version: str | None = None
    extension_matches: bool = True
    declared_mime_matches: bool | None = None
    eof_marker_count: int = Field(default=0, ge=0)
    startxref_offsets: list[int] = Field(default_factory=list)
    trailing_bytes_after_last_eof: int = Field(default=0, ge=0)


class PdfObjectTopologySummary(BaseModel):
    """Cross-reference tables, object streams, and incremental update indicators."""

    has_xref_table: bool = False
    has_xref_streams: bool = False
    has_object_streams: bool = False
    incremental_update_count: int = Field(default=0, ge=0)
    object_count: int | None = Field(default=None, ge=0)
    objects_scanned: int = Field(default=0, ge=0)
    scan_truncated: bool = False
    is_linearized: bool | None = None


class PdfRiskIndicatorsSummary(BaseModel):
    """Non-executing presence flags for active PDF dictionaries, encryption, and attachments."""

    is_encrypted: bool = False
    password_required_to_open: bool = False
    has_signatures: bool = False
    signatures: list[PdfSignatureCoverageEntry] = Field(default_factory=list)
    embedded_file_count: int = Field(default=0, ge=0)
    embedded_file_names: list[str] = Field(default_factory=list)
    metadata_streams: list[PdfMetadataStreamRef] = Field(default_factory=list)
    piece_info_objects: int = Field(default=0, ge=0)
    has_javascript_keys: bool = False
    has_open_action: bool = False
    has_additional_actions: bool = False
    has_launch_action: bool = False
    has_uri_action: bool = False
    uri_target_count: int = Field(default=0, ge=0)


class PdfForensicFinding(BaseModel):
    """Single evidentiary PDF forensic observation or anomaly."""

    id: str
    category: PdfFindingCategory
    severity: FindingSeverity
    certainty: FindingCertainty
    title: str
    evidence: str
    byte_offset: int | None = None
    technical_explanation: str
    limitation_note: str


class PdfForensicsCounts(BaseModel):
    """Aggregate counts across severity and certainty classifications."""

    critical_count: int = Field(default=0, ge=0)
    warning_count: int = Field(default=0, ge=0)
    info_count: int = Field(default=0, ge=0)
    confirmed_structural_errors: int = Field(default=0, ge=0)
    inconsistency_indicators: int = Field(default=0, ge=0)
    informational_observations: int = Field(default=0, ge=0)


class PdfForensicsResponse(BaseModel):
    """Complete structured response for POST /api/v1/forensics/pdf."""

    status: Literal["ok", "partial"]
    structural_status: PdfStructuralStatus
    file: PdfFileInfo
    signature_analysis: PdfSignatureStructureSummary
    topology: PdfObjectTopologySummary
    indicators: PdfRiskIndicatorsSummary
    findings: list[PdfForensicFinding] = Field(default_factory=list)
    counts: PdfForensicsCounts
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
