"""Structured Pydantic response models for static DOCX ZIP/OPC container forensics."""

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.docx_inspect import DocxFileInfo
from app.schemas.forensics import FindingCertainty, FindingSeverity

DocxStructuralStatus = Literal[
    "intact",
    "minor_anomalies",
    "corrupted_or_truncated",
    "encrypted_locked",
    "signature_mismatch",
    "unsafe_archive",
]

DocxFindingCategory = Literal[
    "file_signature",
    "zip_structure",
    "opc_consistency",
    "external_relationships",
    "embedded_objects",
    "active_content_indicators",
    "collaboration_artifacts",
    "metadata_anomaly",
    "digital_signatures",
]


class DocxZipStructureSummary(BaseModel):
    """Raw ZIP container traits, bounds, compression metrics, and CRC status."""

    magic_bytes_hex: str
    extension_matches: bool = True
    declared_mime_matches: bool | None = None
    entry_count: int = Field(default=0, ge=0)
    total_compressed_bytes: int = Field(default=0, ge=0)
    total_uncompressed_bytes: int = Field(default=0, ge=0)
    max_entry_ratio: float = Field(default=0.0, ge=0.0)
    leading_bytes_before_zip: int = Field(default=0, ge=0)
    trailing_bytes_after_eocd: int = Field(default=0, ge=0)
    has_encrypted_entries: bool = False
    crc_errors: list[str] = Field(default_factory=list)


class DocxOpcTopologySummary(BaseModel):
    """OPC package structural parts, relationship consistency, and property file presence."""

    has_content_types: bool = False
    has_root_rels: bool = False
    has_main_document: bool = False
    main_part_path: str | None = None
    orphan_parts: list[str] = Field(default_factory=list)
    missing_relationship_targets: list[str] = Field(default_factory=list)
    core_props_present: bool = False
    app_props_present: bool = False
    custom_props_present: bool = False
    custom_xml_parts: int = Field(default=0, ge=0)
    signature_parts: list[str] = Field(default_factory=list)


class DocxRiskIndicatorsSummary(BaseModel):
    """Static non-executing flags for external targets, macros, embeddings, and revisions."""

    has_macros_or_vba: bool = False
    has_activex: bool = False
    has_external_relationships: bool = False
    external_relationship_targets: list[str] = Field(default_factory=list)
    has_unc_external_targets: bool = False
    has_remote_template: bool = False
    has_dde_or_external_fields: bool = False
    embedded_object_count: int = Field(default=0, ge=0)
    embedded_object_paths: list[str] = Field(default_factory=list)
    comment_count: int = Field(default=0, ge=0)
    tracked_change_count: int = Field(default=0, ge=0)
    rsid_count: int = Field(default=0, ge=0)
    has_signatures: bool = False


class DocxForensicFinding(BaseModel):
    """Single evidentiary DOCX forensic observation or anomaly."""

    id: str
    category: DocxFindingCategory
    severity: FindingSeverity
    certainty: FindingCertainty
    title: str
    evidence: str
    part_path: str | None = None
    technical_explanation: str
    limitation_note: str


class DocxForensicsCounts(BaseModel):
    """Aggregate counts across severity and certainty classifications."""

    critical_count: int = Field(default=0, ge=0)
    warning_count: int = Field(default=0, ge=0)
    info_count: int = Field(default=0, ge=0)
    confirmed_structural_errors: int = Field(default=0, ge=0)
    inconsistency_indicators: int = Field(default=0, ge=0)
    informational_observations: int = Field(default=0, ge=0)


class DocxForensicsResponse(BaseModel):
    """Complete structured response for future POST /api/v1/forensics/docx."""

    status: Literal["ok", "partial"]
    structural_status: DocxStructuralStatus
    file: DocxFileInfo
    zip_structure: DocxZipStructureSummary
    opc_topology: DocxOpcTopologySummary
    indicators: DocxRiskIndicatorsSummary
    findings: list[DocxForensicFinding] = Field(default_factory=list)
    counts: DocxForensicsCounts
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
