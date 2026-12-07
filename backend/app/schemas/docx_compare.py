"""Structured Pydantic response models for side-by-side DOCX comparison."""

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.compare import (
    BinaryComparisonSummary,
    CompareSideTagCounts,
    TagChangeType,
    TechnicalDiffStatus,
)
from app.schemas.docx_inspect import (
    DocxEngineInfo,
    DocxFileInfo,
    DocxMetadataClassification,
    DocxSecuritySummary,
)

DocxComparisonVerdict = Literal[
    "binary_identical",
    "different_files_same_text_same_metadata",
    "different_files_same_text_different_metadata",
    "different_files_different_text_same_metadata",
    "different_files_different_text_different_metadata",
]


class DocxCompareSide(BaseModel):
    """Validated file metadata, security traits, and tag counts for one DOCX side."""

    file: DocxFileInfo
    security: DocxSecuritySummary
    counts: CompareSideTagCounts
    custom_xml_count: int = Field(default=0, ge=0)
    embedded_object_count: int = Field(default=0, ge=0)
    external_relationship_count: int = Field(default=0, ge=0)
    warnings: list[str] = Field(default_factory=list)


class DocxContentComparisonSummary(BaseModel):
    """Explicit separation between raw ZIP equality, metadata equality, and visible text digest equality."""

    document_text_digest_a: str | None = Field(default=None, min_length=64, max_length=64)
    document_text_digest_b: str | None = Field(default=None, min_length=64, max_length=64)
    text_content_equal: bool | None = None
    metadata_equal: bool
    equality_distinction_note: str


class DocxPropertyDiff(BaseModel):
    """Structural or document property comparison entry across DOCX File A and File B."""

    key: str
    label: str
    value_a: Any = None
    value_b: Any = None
    status: TechnicalDiffStatus


class DocxMetadataDiffEntry(BaseModel):
    """Single tag-level metadata difference or match between DOCX A and DOCX B."""

    group: str
    name: str
    qualified_name: str
    occurrence: int = Field(default=1, ge=1)
    change_type: TagChangeType
    classification: DocxMetadataClassification
    value_a: Any = None
    value_b: Any = None


class DocxComparisonCountsSummary(BaseModel):
    """Aggregate diff counts across compared DOCX metadata entries."""

    total_unique_tags_compared: int = Field(default=0, ge=0)
    added_count: int = Field(default=0, ge=0)
    removed_count: int = Field(default=0, ge=0)
    changed_count: int = Field(default=0, ge=0)
    identical_count: int = Field(default=0, ge=0)
    difference_count: int = Field(default=0, ge=0)
    identifying_differences_count: int = Field(default=0, ge=0)
    technical_differences_count: int = Field(default=0, ge=0)


class DocxMetadataDiffGroups(BaseModel):
    """Diff entries grouped by added, removed, changed, and identical."""

    added: list[DocxMetadataDiffEntry] = Field(default_factory=list)
    removed: list[DocxMetadataDiffEntry] = Field(default_factory=list)
    changed: list[DocxMetadataDiffEntry] = Field(default_factory=list)
    identical: list[DocxMetadataDiffEntry] = Field(default_factory=list)


class DocxCompareResponse(BaseModel):
    """Complete structured response for future POST /api/v1/compare/docx."""

    status: Literal["ok", "partial"]
    engine: DocxEngineInfo
    verdict: DocxComparisonVerdict
    binary: BinaryComparisonSummary
    content_comparison: DocxContentComparisonSummary
    file_a: DocxCompareSide
    file_b: DocxCompareSide
    summary: DocxComparisonCountsSummary
    document_properties: list[DocxPropertyDiff] = Field(default_factory=list)
    metadata_diff: DocxMetadataDiffGroups
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
