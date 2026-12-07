import type { InspectedFileInfo } from "./inspect-types";

export type ProvenanceVerificationStatus =
  | "not_present"
  | "valid_trusted"
  | "valid_untrusted"
  | "invalid"
  | "malformed"
  | "unsupported"
  | "unverifiable";

export type SignatureStatus =
  | "valid"
  | "invalid"
  | "not_present"
  | "unverifiable";

export type CertificateTrustStatus =
  | "trusted"
  | "untrusted"
  | "expired"
  | "revoked"
  | "not_checked"
  | "not_present"
  | "unverifiable";

export type TrustMode =
  | "offline_configured_anchors"
  | "default_sdk_trust"
  | "trust_verification_disabled";

export type RevocationCheckMode =
  | "stapled_ocsp_checked"
  | "ocsp_skipped_offline"
  | "network_ocsp_checked"
  | "revoked"
  | "unavailable"
  | "not_applicable";

export interface ProvenanceEngineInfo {
  name: "c2pa-python";
  version: string;
  sdk_version: string;
  status: "ok" | "partial_warnings" | "unavailable";
}

export interface ValidationCodeEntry {
  code: string;
  outcome: "success" | "informational" | "failure";
  explanation: string | null;
  url: string | null;
}

export interface SignatureInfo {
  status: SignatureStatus;
  claim_signature_valid: boolean;
  data_hash_valid: boolean | null;
  algorithm: string | null;
  signed_at: string | null;
  timestamp_authority: string | null;
}

export interface CertificateTrustInfo {
  trust_status: CertificateTrustStatus;
  trust_mode: TrustMode;
  revocation_status: RevocationCheckMode;
  network_ocsp_enabled: boolean;
  remote_manifest_fetch_enabled: boolean;
  issuer: string | null;
  subject: string | null;
  common_name: string | null;
  serial_number: string | null;
  valid_from: string | null;
  valid_to: string | null;
  validation_codes: ValidationCodeEntry[];
}

export interface ProvenanceAction {
  action: string;
  when: string | null;
  software_agent: string | null;
  digital_source_type: string | null;
  description: string | null;
  parameters: Record<string, unknown>;
}

export interface AiAssertionsSummary {
  has_ai_declarations: boolean;
  digital_source_types: string[];
  training_mining_preferences: Record<string, unknown>[];
  generative_software_indicators: string[];
  interpretation_note: string;
}

export interface ProvenanceIngredient {
  title: string | null;
  format: string | null;
  relationship: string | null;
  instance_id: string | null;
  active_manifest_id: string | null;
  has_manifest: boolean;
  depth: number;
  validation_status: ProvenanceVerificationStatus;
  validation_codes: ValidationCodeEntry[];
}

export interface ManifestAssertionSummary {
  label: string;
  kind: string | null;
  data: unknown;
}

export interface ManifestDetails {
  active_manifest_id: string | null;
  manifest_count: number;
  title: string | null;
  format: string | null;
  claim_version: number | null;
  claim_generator: string | null;
  software_agents: string[];
  creators: string[];
  actions: ProvenanceAction[];
  ai_assertions: AiAssertionsSummary;
  ingredients: ProvenanceIngredient[];
  ingredients_truncated: boolean;
  assertions: ManifestAssertionSummary[];
  raw_manifest_truncated: boolean;
  raw_manifest_store: Record<string, unknown> | null;
}

export interface SupplementaryMetadataSignal {
  group: string;
  name: string;
  qualified_name: string;
  value: unknown;
  category: "ai_or_source_type" | "creator_or_tool" | "c2pa_or_jumbf_tag";
}

export interface SupplementaryMetadataSignals {
  checked: boolean;
  source: "ExifTool";
  signals: SupplementaryMetadataSignal[];
  note: string;
}

export interface ImageProvenanceResponse {
  status: "ok" | "partial";
  engine: ProvenanceEngineInfo;
  file: InspectedFileInfo;
  sha256: string;
  c2pa_present: boolean;
  is_embedded: boolean | null;
  remote_manifest_url: string | null;
  verification_status: ProvenanceVerificationStatus;
  verdict_summary: string;
  signature: SignatureInfo;
  certificate_trust: CertificateTrustInfo;
  manifest: ManifestDetails | null;
  supplementary_metadata_signals: SupplementaryMetadataSignals;
  warnings: string[];
  limitations: string[];
}
