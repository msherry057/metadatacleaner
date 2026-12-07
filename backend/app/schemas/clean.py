"""Structured Pydantic schemas for metadata cleaning and post-clean verification."""

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.inspect import EngineInfo, ImageFormat

CleaningStatus = Literal[
    "cleaned_verified",
    "cleaned_partial",
    "cleaned_no_identifying_metadata",
]

IccProfileStatus = Literal[
    "preserved",
    "removed",
    "not_present",
    "removed_unexpectedly",
    "failed_to_remove",
]

VerificationStatus = Literal[
    "verified_clean",
    "remaining_metadata_detected",
    "verification_failed",
]


class IccProfileHandling(BaseModel):
    """Explicit ICC color profile policy and verified outcome."""

    requested_action: Literal["preserve", "remove"]
    original_present: bool
    cleaned_present: bool
    status: IccProfileStatus
    note: str


class VerificationResult(BaseModel):
    """Post-clean inspection comparison between original and cleaned files."""

    verified: bool
    status: VerificationStatus
    dimensions_preserved: bool
    original_dimensions: str | None = None
    cleaned_dimensions: str | None = None
    original_total_tags: int
    cleaned_total_tags: int
    original_identifying_tag_count: int
    cleaned_identifying_tag_count: int
    technical_tags_retained: list[str] = Field(default_factory=list)
    remaining_identifying_tags: list[str] = Field(default_factory=list)


class DownloadInfo(BaseModel):
    """Secure ephemeral download reference for the cleaned output file."""

    download_token: str
    download_url: str
    filename: str
    mime_type: str
    size_bytes: int
    expires_in_seconds: int


class ImageCleanResponse(BaseModel):
    """Complete structured response from POST /api/v1/clean/image."""

    original_filename: str
    cleaned_filename: str
    original_size_bytes: int
    cleaned_size_bytes: int
    original_sha256: str
    cleaned_sha256: str
    detected_format: ImageFormat
    cleaning_status: CleaningStatus
    engine: EngineInfo
    categories_processed: list[str] = Field(default_factory=list)
    categories_removed: list[str] = Field(default_factory=list)
    categories_remaining: list[str] = Field(default_factory=list)
    categories_not_verified: list[str] = Field(default_factory=list)
    icc_profile_handling: IccProfileHandling
    verification: VerificationResult
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    download: DownloadInfo
