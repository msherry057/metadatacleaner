"""Structured Pydantic response models for Stage 6 C2PA and provenance verification."""

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.inspect import FileInfo

ProvenanceVerificationStatus = Literal[
    "not_present",
    "valid_trusted",
    "valid_untrusted",
    "invalid",
    "malformed",
    "unsupported",
    "unverifiable",
]

SignatureStatus = Literal[
    "valid",
    "invalid",
    "not_present",
    "unverifiable",
]

CertificateTrustStatus = Literal[
    "trusted",
    "untrusted",
    "expired",
    "revoked",
    "not_checked",
    "not_present",
    "unverifiable",
]

TrustMode = Literal[
    "offline_configured_anchors",
    "default_sdk_trust",
    "trust_verification_disabled",
]

RevocationCheckMode = Literal[
    "stapled_ocsp_checked",
    "ocsp_skipped_offline",
    "network_ocsp_checked",
    "revoked",
    "unavailable",
    "not_applicable",
]


class ProvenanceEngineInfo(BaseModel):
    """C2PA verification SDK metadata."""

    name: Literal["c2pa-python"] = "c2pa-python"
    version: str
    sdk_version: str
    status: Literal["ok", "partial_warnings", "unavailable"]


class ValidationCodeEntry(BaseModel):
    """Single C2PA SDK validation status code entry."""

    code: str
    outcome: Literal["success", "informational", "failure"]
    explanation: str | None = None
    url: str | None = None


class SignatureInfo(BaseModel):
    """Cryptographic claim signature and asset hash binding status."""

    status: SignatureStatus
    claim_signature_valid: bool
    data_hash_valid: bool | None = None
    algorithm: str | None = None
    signed_at: str | None = None
    timestamp_authority: str | None = None


class CertificateTrustInfo(BaseModel):
    """Signing certificate trust anchor and revocation evaluation."""

    trust_status: CertificateTrustStatus
    trust_mode: TrustMode
    revocation_status: RevocationCheckMode
    network_ocsp_enabled: bool
    remote_manifest_fetch_enabled: bool
    issuer: str | None = None
    subject: str | None = None
    common_name: str | None = None
    serial_number: str | None = None
    valid_from: str | None = None
    valid_to: str | None = None
    validation_codes: list[ValidationCodeEntry] = Field(default_factory=list)


class ProvenanceAction(BaseModel):
    """Normalized C2PA editing or creation action entry."""

    action: str
    when: str | None = None
    software_agent: str | None = None
    digital_source_type: str | None = None
    description: str | None = None
    parameters: dict[str, Any] = Field(default_factory=dict)


class AiAssertionsSummary(BaseModel):
    """AI/digital-source declarations extracted from C2PA assertions (not proof of AI origin)."""

    has_ai_declarations: bool = False
    digital_source_types: list[str] = Field(default_factory=list)
    training_mining_preferences: list[dict[str, Any]] = Field(default_factory=list)
    generative_software_indicators: list[str] = Field(default_factory=list)
    interpretation_note: str


class ProvenanceIngredient(BaseModel):
    """Source asset / parent ingredient recorded in the manifest."""

    title: str | None = None
    format: str | None = None
    relationship: str | None = None
    instance_id: str | None = None
    active_manifest_id: str | None = None
    has_manifest: bool = False
    depth: int = 1
    validation_status: ProvenanceVerificationStatus
    validation_codes: list[ValidationCodeEntry] = Field(default_factory=list)


class ManifestAssertionSummary(BaseModel):
    """Normalized non-binary assertion extracted from the active C2PA manifest."""

    label: str
    kind: str | None = None
    data: Any = None


class ManifestDetails(BaseModel):
    """Parsed C2PA manifest claims, creators, actions, AI declarations, and ingredients."""

    active_manifest_id: str | None = None
    manifest_count: int = 0
    title: str | None = None
    format: str | None = None
    claim_version: int | None = None
    claim_generator: str | None = None
    software_agents: list[str] = Field(default_factory=list)
    creators: list[str] = Field(default_factory=list)
    actions: list[ProvenanceAction] = Field(default_factory=list)
    ai_assertions: AiAssertionsSummary
    ingredients: list[ProvenanceIngredient] = Field(default_factory=list)
    ingredients_truncated: bool = False
    assertions: list[ManifestAssertionSummary] = Field(default_factory=list)
    raw_manifest_truncated: bool = False
    raw_manifest_store: dict[str, Any] | None = None


class SupplementaryMetadataSignal(BaseModel):
    """Single non-cryptographic XMP/IPTC/PNG/JUMBF signal extracted via ExifTool."""

    group: str
    name: str
    qualified_name: str
    value: Any
    category: Literal["ai_or_source_type", "creator_or_tool", "c2pa_or_jumbf_tag"]


class SupplementaryMetadataSignals(BaseModel):
    """Optional unverified metadata context clearly separated from cryptographic C2PA proof."""

    checked: bool = False
    source: Literal["ExifTool"] = "ExifTool"
    signals: list[SupplementaryMetadataSignal] = Field(default_factory=list)
    note: str


class ImageProvenanceResponse(BaseModel):
    """Complete structured response from POST /api/v1/provenance/inspect."""

    status: Literal["ok", "partial"]
    engine: ProvenanceEngineInfo
    file: FileInfo
    sha256: str
    c2pa_present: bool
    is_embedded: bool | None = None
    remote_manifest_url: str | None = None
    verification_status: ProvenanceVerificationStatus
    verdict_summary: str
    signature: SignatureInfo
    certificate_trust: CertificateTrustInfo
    manifest: ManifestDetails | None = None
    supplementary_metadata_signals: SupplementaryMetadataSignals
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
