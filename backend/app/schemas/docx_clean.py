"""Structured Pydantic response models for DOCX metadata cleaning and verification."""

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.clean import DownloadInfo
from app.schemas.docx_inspect import DocxEngineInfo

DocxCleaningStatus = Literal[
    "cleaned_verified",
    "cleaned_partial",
    "cleaned_no_identifying_metadata",
]

DocxCleanVerificationStatus = Literal[
    "verified_clean",
    "remaining_metadata_detected",
    "verification_inconclusive",
    "verification_failed",
]


class DocxCleaningOptionsApplied(BaseModel):
    """Explicit record of DOCX metadata cleaning toggles applied.

    Note: custom_xml_removed intentionally defaults to False because some Word
    documents depend on customXml content-control data bindings.
    """

    core_properties_cleared: bool = True
    app_properties_cleared: bool = True
    custom_properties_removed: bool = True
    thumbnail_removed: bool = True
    custom_xml_removed: bool = False
    rsids_stripped: bool = True
    comments_removed: bool = False
    revision_metadata_anonymized: bool = False
    embeddings_removed: bool = False
    rebuilt_package: bool = True


class DocxSignatureImpact(BaseModel):
    """Explicit reporting of whether XML digital signatures existed and were invalidated/stripped."""

    had_signatures: bool = False
    signature_count_before: int = Field(default=0, ge=0)
    acknowledged_invalidation: bool = False
    signatures_stripped_or_invalidated: bool = False
    note: str


class DocxCleanVerificationResult(BaseModel):
    """Post-clean re-inspection summary comparing original and reconstructed DOCX packages."""

    verified: bool
    status: DocxCleanVerificationStatus
    main_text_preserved: bool
    original_text_sha256: str | None = Field(default=None, min_length=64, max_length=64)
    cleaned_text_sha256: str | None = Field(default=None, min_length=64, max_length=64)
    original_identifying_tag_count: int = Field(default=0, ge=0)
    cleaned_identifying_tag_count: int = Field(default=0, ge=0)
    original_custom_xml_count: int = Field(default=0, ge=0)
    cleaned_custom_xml_count: int = Field(default=0, ge=0)
    original_embedding_count: int = Field(default=0, ge=0)
    cleaned_embedding_count: int = Field(default=0, ge=0)
    remaining_identifying_tags: list[str] = Field(default_factory=list)
    unverified_checks: list[str] = Field(default_factory=list)


class DocxCleanResponse(BaseModel):
    """Complete structured response for future POST /api/v1/clean/docx."""

    original_filename: str
    cleaned_filename: str
    original_size_bytes: int = Field(ge=0)
    cleaned_size_bytes: int = Field(ge=0)
    original_sha256: str = Field(min_length=64, max_length=64)
    cleaned_sha256: str = Field(min_length=64, max_length=64)
    cleaning_status: DocxCleaningStatus
    engine: DocxEngineInfo
    options_applied: DocxCleaningOptionsApplied
    signature_impact: DocxSignatureImpact
    verification: DocxCleanVerificationResult
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    download: DownloadInfo
