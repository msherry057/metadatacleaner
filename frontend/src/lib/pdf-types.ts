export type PdfInspectionEngineName = "pikepdf" | "pikepdf+ExifTool";
export type PdfMetadataClassification = "identifying" | "technical";
export type PdfCategoryStatus =
  | "found"
  | "not_present"
  | "locked_encrypted"
  | "parse_error"
  | "truncated";

export type PdfStructuralStatus =
  | "intact"
  | "minor_anomalies"
  | "corrupted_or_truncated"
  | "encrypted_locked"
  | "signature_mismatch";

export type PdfFindingSeverity = "critical" | "warning" | "info";

export type PdfFindingCertainty =
  | "confirmed_structural_error"
  | "inconsistency_indicator"
  | "informational_observation";

export type PdfFindingCategory =
  | "file_signature"
  | "pdf_structure"
  | "incremental_updates"
  | "metadata_streams"
  | "embedded_files"
  | "encryption_and_signatures"
  | "active_content_indicators"
  | "metadata_anomaly";

export interface PdfEngineInfo {
  name: PdfInspectionEngineName;
  pikepdf_version: string;
  exiftool_version: string | null;
  status: "ok" | "partial_warnings";
}

export interface PdfFileInfo {
  filename: string;
  declared_extension: string | null;
  mime_type: "application/pdf";
  size_bytes: number;
  sha256: string;
  pdf_version: string | null;
  header_offset: number;
  page_count: number | null;
  page_count_exceeds_limit: boolean;
  is_linearized: boolean | null;
}

export interface PdfPermissionsSummary {
  accessibility: boolean | null;
  extract: boolean | null;
  modify_annotation: boolean | null;
  modify_assembly: boolean | null;
  modify_form: boolean | null;
  modify_other: boolean | null;
  print_lowres: boolean | null;
  print_highres: boolean | null;
}

export interface PdfSignatureCoverageEntry {
  field_name: string;
  filter_name: string | null;
  sub_filter: string | null;
  signed_at: string | null;
  byte_range: number[];
  covers_entire_file: boolean | null;
  trailing_bytes_outside_byterange: number | null;
}

export interface PdfSecuritySummary {
  is_encrypted: boolean;
  encryption_filter: string | null;
  encryption_version: number | null;
  encryption_revision: number | null;
  key_length_bits: number | null;
  password_required_to_open: boolean;
  permissions: PdfPermissionsSummary;
  has_digital_signatures: boolean;
  signature_count: number;
  signature_fields: string[];
  signatures: PdfSignatureCoverageEntry[];
}

export interface PdfDocumentInfoSummary {
  status: PdfCategoryStatus;
  title: string | null;
  author: string | null;
  subject: string | null;
  keywords: string[];
  creator: string | null;
  producer: string | null;
  creation_date: string | null;
  modification_date: string | null;
  trapped: string | null;
  custom_properties: Record<string, string>;
}

export interface PdfXmpSummary {
  status: PdfCategoryStatus;
  present: boolean;
  packet_bytes: number;
  truncated: boolean;
  namespaces: string[];
  parsed_fields: Record<string, unknown>;
  parse_warnings: string[];
}

export interface PdfEmbeddedFileEntry {
  filename: string;
  description: string | null;
  size_bytes: number | null;
  mime_type: string | null;
  creation_date: string | null;
  modification_date: string | null;
  source: "embedded_files_tree" | "associated_file" | "page_annotation";
}

export interface PdfEmbeddedFilesSummary {
  status: PdfCategoryStatus;
  count: number;
  truncated: boolean;
  files: PdfEmbeddedFileEntry[];
}

export interface PdfMetadataStreamRef {
  object_ref: string;
  owner_type: string | null;
  subtype: string | null;
  byte_length: number;
  location: "catalog" | "page" | "xobject" | "font" | "other";
}

export interface PdfRawTag {
  group: string;
  name: string;
  qualified_name: string;
  value: unknown;
  classification: PdfMetadataClassification;
  source: "pikepdf" | "exiftool";
}

export interface PdfInspectionCounts {
  total_tags: number;
  identifying_tags: number;
  technical_tags: number;
  objects_scanned: number;
  object_scan_truncated: boolean;
  non_catalog_metadata_streams: number;
  piece_info_count: number;
  raw_tags_truncated: boolean;
}

export interface PdfInspectionResponse {
  status: "ok" | "partial";
  engine: PdfEngineInfo;
  file: PdfFileInfo;
  security: PdfSecuritySummary;
  doc_info: PdfDocumentInfoSummary;
  xmp: PdfXmpSummary;
  embedded_files: PdfEmbeddedFilesSummary;
  metadata_streams: PdfMetadataStreamRef[];
  raw_tags: PdfRawTag[];
  counts: PdfInspectionCounts;
  warnings: string[];
  limitations: string[];
}

export interface PdfSignatureStructureSummary {
  magic_bytes_hex: string;
  header_offset: number;
  header_version: string | null;
  extension_matches: boolean;
  declared_mime_matches: boolean | null;
  eof_marker_count: number;
  startxref_offsets: number[];
  trailing_bytes_after_last_eof: number;
}

export interface PdfObjectTopologySummary {
  has_xref_table: boolean;
  has_xref_streams: boolean;
  has_object_streams: boolean;
  incremental_update_count: number;
  object_count: number | null;
  objects_scanned: number;
  scan_truncated: boolean;
  is_linearized: boolean | null;
}

export interface PdfRiskIndicatorsSummary {
  is_encrypted: boolean;
  password_required_to_open: boolean;
  has_signatures: boolean;
  signatures: PdfSignatureCoverageEntry[];
  embedded_file_count: number;
  embedded_file_names: string[];
  metadata_streams: PdfMetadataStreamRef[];
  piece_info_objects: number;
  has_javascript_keys: boolean;
  has_open_action: boolean;
  has_additional_actions: boolean;
  has_launch_action: boolean;
  has_uri_action: boolean;
  uri_target_count: number;
}

export interface PdfForensicFinding {
  id: string;
  category: PdfFindingCategory;
  severity: PdfFindingSeverity;
  certainty: PdfFindingCertainty;
  title: string;
  evidence: string;
  byte_offset: number | null;
  technical_explanation: string;
  limitation_note: string;
}

export interface PdfForensicsCounts {
  critical_count: number;
  warning_count: number;
  info_count: number;
  confirmed_structural_errors: number;
  inconsistency_indicators: number;
  informational_observations: number;
}

export interface PdfForensicsResponse {
  status: "ok" | "partial";
  structural_status: PdfStructuralStatus;
  file: PdfFileInfo;
  signature_analysis: PdfSignatureStructureSummary;
  topology: PdfObjectTopologySummary;
  indicators: PdfRiskIndicatorsSummary;
  findings: PdfForensicFinding[];
  counts: PdfForensicsCounts;
  warnings: string[];
  limitations: string[];
}

// --- Stage 9A Phase 5: PDF Cleaner & PDF Comparison ---

export interface PdfCleanRequestOptions {
  remove_doc_info?: boolean;
  remove_xmp?: boolean;
  remove_additional_metadata_streams?: boolean;
  remove_piece_info?: boolean;
  remove_attachments?: boolean;
  acknowledge_signature_invalidation?: boolean;
}

export type PdfCleaningStatus =
  | "cleaned_verified"
  | "cleaned_partial"
  | "cleaned_no_identifying_metadata";

export type PdfCleanVerificationStatus =
  | "verified"
  | "partially_verified"
  | "failed"
  | "verified_clean"
  | "remaining_metadata_detected"
  | "verification_failed";

export interface PdfCleaningOptionsApplied {
  doc_info_cleared: boolean;
  catalog_xmp_cleared: boolean;
  object_xmp_streams_cleared: boolean;
  piece_info_cleared: boolean;
  embedded_files_removed: boolean;
  rebuilt_non_incremental: boolean;
}

export interface PdfSignatureImpact {
  had_signatures: boolean;
  signature_count_before: number;
  acknowledged_invalidation: boolean;
  signatures_stripped_or_invalidated: boolean;
  note: string;
}

export interface PdfCleanVerificationResult {
  verified: boolean;
  status: PdfCleanVerificationStatus;
  page_count_preserved: boolean;
  original_page_count: number | null;
  cleaned_page_count: number | null;
  original_identifying_tag_count: number;
  cleaned_identifying_tag_count: number;
  original_attachment_count: number;
  cleaned_attachment_count: number;
  original_non_catalog_metadata_streams: number;
  cleaned_non_catalog_metadata_streams: number;
  original_piece_info_count: number;
  cleaned_piece_info_count: number;
  remaining_identifying_tags: string[];
  non_incremental_verified: boolean;
  unverified_checks: string[];
}

export interface PdfCleanDownloadInfo {
  download_token: string;
  download_url: string;
  filename: string;
  mime_type: string;
  size_bytes: number;
  expires_in_seconds: number;
}

export interface PdfCleanResponse {
  original_filename: string;
  cleaned_filename: string;
  original_size_bytes: number;
  cleaned_size_bytes: number;
  original_sha256: string;
  cleaned_sha256: string;
  cleaning_status: PdfCleaningStatus;
  engine: PdfEngineInfo;
  options_applied: PdfCleaningOptionsApplied;
  signature_impact: PdfSignatureImpact;
  verification: PdfCleanVerificationResult;
  warnings: string[];
  limitations: string[];
  download: PdfCleanDownloadInfo;
}

export type PdfComparisonVerdict =
  | "binary_identical"
  | "different_files_matching_structure"
  | "different_files_different_structure";

export type PdfCompareTagChangeType =
  | "added"
  | "removed"
  | "changed"
  | "identical";

export type PdfComparePropertyStatus =
  | "same"
  | "changed"
  | "only_in_a"
  | "only_in_b"
  | "not_present";

export interface PdfBinaryComparisonSummary {
  binary_equal: boolean;
  sha256_match: boolean;
  file_a_sha256: string;
  file_b_sha256: string;
  size_bytes_a: number;
  size_bytes_b: number;
  size_delta_bytes: number;
}

export interface PdfCompareSideTagCounts {
  total_tags: number;
  identifying_tags: number;
  technical_tags: number;
  group_count: number;
}

export interface PdfCompareSide {
  file: PdfFileInfo;
  security: PdfSecuritySummary;
  counts: PdfCompareSideTagCounts;
  attachment_count: number;
  has_xmp: boolean;
  warnings: string[];
}

export interface PdfPropertyDiff {
  key: string;
  label: string;
  value_a: unknown;
  value_b: unknown;
  status: PdfComparePropertyStatus;
}

export interface PdfMetadataDiffEntry {
  group: string;
  name: string;
  qualified_name: string;
  occurrence: number;
  change_type: PdfCompareTagChangeType;
  classification: PdfMetadataClassification;
  value_a: unknown;
  value_b: unknown;
}

export interface PdfComparisonCountsSummary {
  total_unique_tags_compared: number;
  added_count: number;
  removed_count: number;
  changed_count: number;
  identical_count: number;
  difference_count: number;
  identifying_differences_count: number;
  technical_differences_count: number;
}

export interface PdfMetadataDiffGroups {
  added: PdfMetadataDiffEntry[];
  removed: PdfMetadataDiffEntry[];
  changed: PdfMetadataDiffEntry[];
  identical: PdfMetadataDiffEntry[];
}

export interface PdfCompareResponse {
  status: "ok" | "partial";
  engine: PdfEngineInfo;
  verdict: PdfComparisonVerdict;
  binary: PdfBinaryComparisonSummary;
  file_a: PdfCompareSide;
  file_b: PdfCompareSide;
  summary: PdfComparisonCountsSummary;
  document_properties: PdfPropertyDiff[];
  metadata_diff: PdfMetadataDiffGroups;
  warnings: string[];
  limitations: string[];
}
