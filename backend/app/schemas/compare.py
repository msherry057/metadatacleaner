"""Structured Pydantic response models for side-by-side image file comparison."""

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.inspect import EngineInfo, FileInfo
from app.services.tag_classification import TagClassification

ComparisonVerdict = Literal[
    "binary_identical",
    "different_files_same_format_and_dimensions",
    "different_format_or_dimensions",
]

TagChangeType = Literal["added", "removed", "changed", "identical"]

TechnicalDiffStatus = Literal[
    "same",
    "changed",
    "only_in_a",
    "only_in_b",
    "not_present",
]

IccComparisonStatus = Literal[
    "both_present_identical",
    "both_present_different",
    "removed_in_b",
    "added_in_b",
    "not_present",
]


class BinaryComparisonSummary(BaseModel):
    """Exact byte-level and cryptographic digest comparison between File A and File B."""

    binary_equal: bool
    sha256_match: bool
    file_a_sha256: str
    file_b_sha256: str
    size_bytes_a: int
    size_bytes_b: int
    size_delta_bytes: int


class CompareSideTagCounts(BaseModel):
    """Per-file tag counts split between identifying and technical metadata."""

    total_tags: int
    identifying_tags: int
    technical_tags: int
    group_count: int


class CompareFileSide(BaseModel):
    """Validated file metadata, digest, and tag summary for one side of the comparison."""

    file: FileInfo
    sha256: str
    counts: CompareSideTagCounts
    categories_present: list[str] = Field(default_factory=list)
    identifying_categories_present: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class MetadataDiffEntry(BaseModel):
    """Single tag-level difference or match between File A and File B."""

    group: str
    name: str
    qualified_name: str
    occurrence: int = 1
    change_type: TagChangeType
    classification: TagClassification
    value_a: Any = None
    value_b: Any = None


class ComparisonCountsSummary(BaseModel):
    """Exact tag comparison counts across added, removed, changed, and identical entries."""

    total_unique_tags_compared: int
    added_count: int
    removed_count: int
    changed_count: int
    identical_count: int
    difference_count: int
    identifying_differences_count: int
    technical_differences_count: int


class TechnicalPropertyDiff(BaseModel):
    """Normalized comparison row for a single file or container technical property."""

    key: str
    label: str
    value_a: Any = None
    value_b: Any = None
    status: TechnicalDiffStatus


class TechnicalComparison(BaseModel):
    """Technical property and dimension comparison between File A and File B."""

    format_match: bool
    mime_type_match: bool
    dimensions_match: bool
    color_space_match: bool
    icc_profile_match: bool
    icc_profile_status: IccComparisonStatus
    properties: list[TechnicalPropertyDiff] = Field(default_factory=list)


class PrivacyComparison(BaseModel):
    """Privacy-focused delta summarizing identifying metadata changes from File A to File B."""

    identifying_tags_a: int
    identifying_tags_b: int
    identifying_tags_delta: int
    categories_removed: list[str] = Field(default_factory=list)
    categories_added: list[str] = Field(default_factory=list)
    categories_still_present: list[str] = Field(default_factory=list)
    categories_unchanged_absent: list[str] = Field(default_factory=list)
    gps_present_a: bool
    gps_present_b: bool
    gps_removed: bool
    all_identifying_metadata_removed: bool
    identifying_metadata_reduced: bool
    identifying_metadata_increased: bool
    icc_profile_change: IccComparisonStatus
    summary_note: str


class MetadataDiffGroups(BaseModel):
    """All compared metadata entries grouped by diff outcome."""

    added: list[MetadataDiffEntry] = Field(default_factory=list)
    removed: list[MetadataDiffEntry] = Field(default_factory=list)
    changed: list[MetadataDiffEntry] = Field(default_factory=list)
    identical: list[MetadataDiffEntry] = Field(default_factory=list)


class ImageCompareResponse(BaseModel):
    """Complete structured response from POST /api/v1/compare/images."""

    status: Literal["ok", "partial"]
    engine: EngineInfo
    verdict: ComparisonVerdict
    binary: BinaryComparisonSummary
    file_a: CompareFileSide
    file_b: CompareFileSide
    summary: ComparisonCountsSummary
    technical: TechnicalComparison
    privacy: PrivacyComparison
    metadata_diff: MetadataDiffGroups
    warnings: list[str] = Field(default_factory=list)
