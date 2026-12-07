export type DocxInspectionEngineName = "zipfile+defusedxml";
export type DocxMetadataClassification = "identifying" | "technical";
export type DocxCategoryStatus =
  | "found"
  | "not_present"
  | "parse_error"
  | "truncated";

export type DocxStructuralStatus =
  | "intact"
  | "minor_anomalies"
  | "corrupted_or_truncated"
  | "encrypted_locked"
  | "signature_mismatch"
  | "unsafe_archive";

export type DocxFindingSeverity = "critical" | "warning" | "info";

export type DocxFindingCertainty =
  | "confirmed_structural_error"
  | "inconsistency_indicator"
  | "informational_observation";

export type DocxFindingCategory =
  | "file_signature"
  | "zip_structure"
  | "opc_consistency"
  | "external_relationships"
  | "embedded_objects"
  | "active_content_indicators"
  | "collaboration_artifacts"
  | "metadata_anomaly"
  | "digital_signatures";

export interface DocxEngineInfo {
  name: DocxInspectionEngineName;
  python_version: string;
  defusedxml_version: string;
  status: "ok" | "partial_warnings";
}

export interface DocxFileInfo {
  filename: string;
  declared_extension: string | null;
  mime_type: "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
  size_bytes: number;
  sha256: string;
  entry_count: number;
  total_uncompressed_bytes: number;
  main_part_path: string;
  main_content_type: string;
}

export interface DocxCorePropertiesSummary {
  status: DocxCategoryStatus;
  title: string | null;
  subject: string | null;
  creator: string | null;
  keywords: string[];
  description: string | null;
  last_modified_by: string | null;
  revision: string | null;
  created: string | null;
  modified: string | null;
  last_printed: string | null;
  category: string | null;
  content_status: string | null;
  identifier: string | null;
  language: string | null;
  version: string | null;
}

export interface DocxAppPropertiesSummary {
  status: DocxCategoryStatus;
  application: string | null;
  app_version: string | null;
  company: string | null;
  manager: string | null;
  template: string | null;
  total_time_minutes: number | null;
  pages: number | null;
  words: number | null;
  characters: number | null;
  characters_with_spaces: number | null;
  lines: number | null;
  paragraphs: number | null;
  doc_security: number | null;
  hyperlink_base: string | null;
  shared_doc: boolean | null;
}

export interface DocxCustomPropertyEntry {
  name: string;
  value_type: string | null;
  value: unknown;
  fmtid: string | null;
}

export interface DocxCustomPropertiesSummary {
  status: DocxCategoryStatus;
  count: number;
  truncated: boolean;
  properties: DocxCustomPropertyEntry[];
}

export interface DocxCollaborationSummary {
  comment_count: number;
  comment_authors: string[];
  tracked_change_count: number;
  tracked_change_authors: string[];
  rsid_count: number;
  rsid_root: string | null;
  has_people_part: boolean;
  doc_var_count: number;
}

export interface DocxEmbeddedResourceEntry {
  part_path: string;
  category:
    | "embedding"
    | "media"
    | "custom_xml"
    | "thumbnail"
    | "signature"
    | "other";
  content_type: string | null;
  size_bytes: number;
}

export interface DocxExternalRelationshipEntry {
  source_part: string;
  rel_id: string | null;
  rel_type: string;
  target: string;
  is_unc_or_local_path: boolean;
}

export interface DocxSecuritySummary {
  has_digital_signatures: boolean;
  signature_count: number;
  signature_parts: string[];
  has_macros_or_activex: boolean;
  doc_protection_flags: string[];
}

export interface DocxRawTag {
  group: string;
  name: string;
  qualified_name: string;
  value: unknown;
  classification: DocxMetadataClassification;
  source: "opc_xml" | "package";
}

export interface DocxInspectionCounts {
  total_tags: number;
  identifying_tags: number;
  technical_tags: number;
  custom_xml_parts: number;
  embedded_objects: number;
  external_relationships: number;
  raw_tags_truncated: boolean;
}

export interface DocxInspectionResponse {
  status: "ok" | "partial";
  engine: DocxEngineInfo;
  file: DocxFileInfo;
  security: DocxSecuritySummary;
  core_properties: DocxCorePropertiesSummary;
  app_properties: DocxAppPropertiesSummary;
  custom_properties: DocxCustomPropertiesSummary;
  collaboration: DocxCollaborationSummary;
  embedded_resources: DocxEmbeddedResourceEntry[];
  external_relationships: DocxExternalRelationshipEntry[];
  raw_tags: DocxRawTag[];
  counts: DocxInspectionCounts;
  warnings: string[];
  limitations: string[];
}

export interface DocxZipStructureSummary {
  magic_bytes_hex: string;
  extension_matches: boolean;
  declared_mime_matches: boolean | null;
  entry_count: number;
  total_compressed_bytes: number;
  total_uncompressed_bytes: number;
  max_entry_ratio: number;
  leading_bytes_before_zip: number;
  trailing_bytes_after_eocd: number;
  has_encrypted_entries: boolean;
  crc_errors: string[];
}

export interface DocxOpcTopologySummary {
  has_content_types: boolean;
  has_root_rels: boolean;
  has_main_document: boolean;
  main_part_path: string | null;
  orphan_parts: string[];
  missing_relationship_targets: string[];
  core_props_present: boolean;
  app_props_present: boolean;
  custom_props_present: boolean;
  custom_xml_parts: number;
  signature_parts: string[];
}

export interface DocxRiskIndicatorsSummary {
  has_macros_or_vba: boolean;
  has_activex: boolean;
  has_external_relationships: boolean;
  external_relationship_targets: string[];
  has_unc_external_targets: boolean;
  has_remote_template: boolean;
  has_dde_or_external_fields: boolean;
  embedded_object_count: number;
  embedded_object_paths: string[];
  comment_count: number;
  tracked_change_count: number;
  rsid_count: number;
  has_signatures: boolean;
}

export interface DocxForensicFinding {
  id: string;
  category: DocxFindingCategory;
  severity: DocxFindingSeverity;
  certainty: DocxFindingCertainty;
  title: string;
  evidence: string;
  part_path: string | null;
  technical_explanation: string;
  limitation_note: string;
}

export interface DocxForensicsCounts {
  critical_count: number;
  warning_count: number;
  info_count: number;
  confirmed_structural_errors: number;
  inconsistency_indicators: number;
  informational_observations: number;
}

export interface DocxForensicsResponse {
  status: "ok" | "partial";
  structural_status: DocxStructuralStatus;
  file: DocxFileInfo;
  zip_structure: DocxZipStructureSummary;
  opc_topology: DocxOpcTopologySummary;
  indicators: DocxRiskIndicatorsSummary;
  findings: DocxForensicFinding[];
  counts: DocxForensicsCounts;
  warnings: string[];
  limitations: string[];
}

// --- Stage 9B Phase 5: DOCX Cleaner & DOCX Comparison Types ---

export type DocxCleaningStatus =
  | "cleaned_verified"
  | "cleaned_partial"
  | "cleaned_no_identifying_metadata";

export type DocxCleanVerificationStatus =
  | "verified_clean"
  | "remaining_metadata_detected"
  | "verification_inconclusive"
  | "verification_failed";

export interface DocxCleanRequestOptions {
  remove_core_properties?: boolean;
  remove_app_properties?: boolean;
  remove_custom_properties?: boolean;
  remove_thumbnail?: boolean;
  remove_custom_xml?: boolean;
  strip_rsids?: boolean;
  remove_comments?: boolean;
  anonymize_revision_metadata?: boolean;
  remove_embeddings?: boolean;
  acknowledge_signature_invalidation?: boolean;
}

export interface DocxCleaningOptionsApplied {
  core_properties_cleared: boolean;
  app_properties_cleared: boolean;
  custom_properties_removed: boolean;
  thumbnail_removed: boolean;
  custom_xml_removed: boolean;
  rsids_stripped: boolean;
  comments_removed: boolean;
  revision_metadata_anonymized: boolean;
  embeddings_removed: boolean;
  rebuilt_package: boolean;
}

export interface DocxSignatureImpact {
  had_signatures: boolean;
  signature_count_before: number;
  acknowledged_invalidation: boolean;
  signatures_stripped_or_invalidated: boolean;
  note: string;
}

export interface DocxCleanVerificationResult {
  verified: boolean;
  status: DocxCleanVerificationStatus;
  main_text_preserved: boolean;
  original_text_sha256: string | null;
  cleaned_text_sha256: string | null;
  original_identifying_tag_count: number;
  cleaned_identifying_tag_count: number;
  original_custom_xml_count: number;
  cleaned_custom_xml_count: number;
  original_embedding_count: number;
  cleaned_embedding_count: number;
  remaining_identifying_tags: string[];
  unverified_checks: string[];
}

export interface DocxDownloadInfo {
  download_token: string;
  download_url: string;
  filename: string;
  mime_type: string;
  size_bytes: number;
  expires_in_seconds: number;
}

export interface DocxCleanResponse {
  original_filename: string;
  cleaned_filename: string;
  original_size_bytes: number;
  cleaned_size_bytes: number;
  original_sha256: string;
  cleaned_sha256: string;
  cleaning_status: DocxCleaningStatus;
  engine: DocxEngineInfo;
  options_applied: DocxCleaningOptionsApplied;
  signature_impact: DocxSignatureImpact;
  verification: DocxCleanVerificationResult;
  warnings: string[];
  limitations: string[];
  download: DocxDownloadInfo;
}

export type DocxComparisonVerdict =
  | "binary_identical"
  | "different_files_same_text_same_metadata"
  | "different_files_same_text_different_metadata"
  | "different_files_different_text_same_metadata"
  | "different_files_different_text_different_metadata";

export type DocxCompareTagChangeType =
  | "added"
  | "removed"
  | "changed"
  | "identical";

export type DocxTechnicalDiffStatus =
  | "same"
  | "changed"
  | "only_in_a"
  | "only_in_b"
  | "not_present";

export interface DocxBinaryComparisonSummary {
  binary_equal: boolean;
  sha256_match: boolean;
  file_a_sha256: string;
  file_b_sha256: string;
  size_bytes_a: number;
  size_bytes_b: number;
  size_delta_bytes: number;
}

export interface DocxCompareSideTagCounts {
  total_tags: number;
  identifying_tags: number;
  technical_tags: number;
  group_count: number;
}

export interface DocxCompareSide {
  file: DocxFileInfo;
  security: DocxSecuritySummary;
  counts: DocxCompareSideTagCounts;
  custom_xml_count: number;
  embedded_object_count: number;
  external_relationship_count: number;
  warnings: string[];
}

export interface DocxContentComparisonSummary {
  document_text_digest_a: string | null;
  document_text_digest_b: string | null;
  text_content_equal: boolean | null;
  metadata_equal: boolean;
  equality_distinction_note: string;
}

export interface DocxPropertyDiff {
  key: string;
  label: string;
  value_a: unknown;
  value_b: unknown;
  status: DocxTechnicalDiffStatus;
}

export interface DocxMetadataDiffEntry {
  group: string;
  name: string;
  qualified_name: string;
  occurrence: number;
  change_type: DocxCompareTagChangeType;
  classification: DocxMetadataClassification;
  value_a: unknown;
  value_b: unknown;
}

export interface DocxComparisonCountsSummary {
  total_unique_tags_compared: number;
  added_count: number;
  removed_count: number;
  changed_count: number;
  identical_count: number;
  difference_count: number;
  identifying_differences_count: number;
  technical_differences_count: number;
}

export interface DocxMetadataDiffGroups {
  added: DocxMetadataDiffEntry[];
  removed: DocxMetadataDiffEntry[];
  changed: DocxMetadataDiffEntry[];
  identical: DocxMetadataDiffEntry[];
}

export interface DocxCompareResponse {
  status: "ok" | "partial";
  engine: DocxEngineInfo;
  verdict: DocxComparisonVerdict;
  binary: DocxBinaryComparisonSummary;
  content_comparison: DocxContentComparisonSummary;
  file_a: DocxCompareSide;
  file_b: DocxCompareSide;
  summary: DocxComparisonCountsSummary;
  document_properties: DocxPropertyDiff[];
  metadata_diff: DocxMetadataDiffGroups;
  warnings: string[];
  limitations: string[];
}
