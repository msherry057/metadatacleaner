"""Structured Pydantic response models for PDF metadata cleaning and verification."""

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.clean import DownloadInfo
from app.schemas.pdf_inspect import PdfEngineInfo

PdfCleaningStatus = Literal[
    "cleaned_verified",
    "cleaned_partial",
    "cleaned_no_identifying_metadata",
]

PdfCleanVerificationStatus = Literal[
    "verified",
    "partially_verified",
    "failed",
    "verified_clean",
    "remaining_metadata_detected",
    "verification_failed",
]


class PdfCleaningOptionsApplied(BaseModel):
    """Flags documenting exactly which metadata targets and structural modes were applied."""

    doc_info_cleared: bool = True
    catalog_xmp_cleared: bool = True
    object_xmp_streams_cleared: bool = True
    piece_info_cleared: bool = True
    embedded_files_removed: bool = False
    rebuilt_non_incremental: bool = True


class PdfSignatureImpact(BaseModel):
    """Explicit reporting of whether digital signatures existed and were affected."""

    had_signatures: bool = False
    signature_count_before: int = Field(default=0, ge=0)
    acknowledged_invalidation: bool = False
    signatures_stripped_or_invalidated: bool = False
    note: str


class PdfCleanVerificationResult(BaseModel):
    """Post-clean re-inspection summary comparing original and rebuilt PDF files."""

    verified: bool
    status: PdfCleanVerificationStatus
    page_count_preserved: bool
    original_page_count: int | None = Field(default=None, ge=0)
    cleaned_page_count: int | None = Field(default=None, ge=0)
    original_identifying_tag_count: int = Field(default=0, ge=0)
    cleaned_identifying_tag_count: int = Field(default=0, ge=0)
    original_attachment_count: int = Field(default=0, ge=0)
    cleaned_attachment_count: int = Field(default=0, ge=0)
    original_non_catalog_metadata_streams: int = Field(default=0, ge=0)
    cleaned_non_catalog_metadata_streams: int = Field(default=0, ge=0)
    original_piece_info_count: int = Field(default=0, ge=0)
    cleaned_piece_info_count: int = Field(default=0, ge=0)
    remaining_identifying_tags: list[str] = Field(default_factory=list)
    non_incremental_verified: bool = True
    unverified_checks: list[str] = Field(default_factory=list)


class PdfCleanResponse(BaseModel):
    """Complete structured response for POST /api/v1/clean/pdf."""

    original_filename: str
    cleaned_filename: str
    original_size_bytes: int = Field(ge=0)
    cleaned_size_bytes: int = Field(ge=0)
    original_sha256: str = Field(min_length=64, max_length=64)
    cleaned_sha256: str = Field(min_length=64, max_length=64)
    cleaning_status: PdfCleaningStatus
    engine: PdfEngineInfo
    options_applied: PdfCleaningOptionsApplied
    signature_impact: PdfSignatureImpact
    verification: PdfCleanVerificationResult
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    download: DownloadInfo
