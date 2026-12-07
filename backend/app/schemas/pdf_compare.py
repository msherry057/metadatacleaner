"""Structured Pydantic response models for side-by-side PDF metadata comparison."""

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.compare import (
    BinaryComparisonSummary,
    CompareSideTagCounts,
    TagChangeType,
    TechnicalDiffStatus,
)
from app.schemas.pdf_inspect import (
    PdfEngineInfo,
    PdfFileInfo,
    PdfMetadataClassification,
    PdfSecuritySummary,
)

PdfComparisonVerdict = Literal[
    "binary_identical",
    "different_files_matching_structure",
    "different_files_different_structure",
]


class PdfCompareSide(BaseModel):
    """Validated file metadata, security traits, and tag counts for one PDF side."""

    file: PdfFileInfo
    security: PdfSecuritySummary
    counts: CompareSideTagCounts
    attachment_count: int = Field(default=0, ge=0)
    has_xmp: bool = False
    warnings: list[str] = Field(default_factory=list)


class PdfPropertyDiff(BaseModel):
    """Structural or document property comparison entry across File A and File B."""

    key: str
    label: str
    value_a: Any = None
    value_b: Any = None
    status: TechnicalDiffStatus


class PdfMetadataDiffEntry(BaseModel):
    """Single tag-level difference or match between PDF A and PDF B."""

    group: str
    name: str
    qualified_name: str
    occurrence: int = Field(default=1, ge=1)
    change_type: TagChangeType
    classification: PdfMetadataClassification
    value_a: Any = None
    value_b: Any = None


class PdfComparisonCountsSummary(BaseModel):
    """Aggregate diff counts across compared PDF metadata entries."""

    total_unique_tags_compared: int = Field(default=0, ge=0)
    added_count: int = Field(default=0, ge=0)
    removed_count: int = Field(default=0, ge=0)
    changed_count: int = Field(default=0, ge=0)
    identical_count: int = Field(default=0, ge=0)
    difference_count: int = Field(default=0, ge=0)
    identifying_differences_count: int = Field(default=0, ge=0)
    technical_differences_count: int = Field(default=0, ge=0)


class PdfMetadataDiffGroups(BaseModel):
    """Diff entries grouped by added, removed, changed, and identical."""

    added: list[PdfMetadataDiffEntry] = Field(default_factory=list)
    removed: list[PdfMetadataDiffEntry] = Field(default_factory=list)
    changed: list[PdfMetadataDiffEntry] = Field(default_factory=list)
    identical: list[PdfMetadataDiffEntry] = Field(default_factory=list)


class PdfCompareResponse(BaseModel):
    """Complete structured response for POST /api/v1/compare/pdfs."""

    status: Literal["ok", "partial"]
    engine: PdfEngineInfo
    verdict: PdfComparisonVerdict
    binary: BinaryComparisonSummary
    file_a: PdfCompareSide
    file_b: PdfCompareSide
    summary: PdfComparisonCountsSummary
    document_properties: list[PdfPropertyDiff] = Field(default_factory=list)
    metadata_diff: PdfMetadataDiffGroups
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
