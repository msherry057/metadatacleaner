export type ImageFormat = "JPEG" | "PNG" | "TIFF" | "WebP" | "HEIC";

export type StructuralStatus =
  | "intact"
  | "minor_anomalies"
  | "corrupted_or_truncated"
  | "signature_mismatch";

export type FindingSeverity = "critical" | "warning" | "info";

export type FindingCertainty =
  | "confirmed_structural_error"
  | "inconsistency_indicator"
  | "informational_observation";

export type FindingCategory =
  | "file_signature"
  | "container_structure"
  | "jpeg_segments"
  | "png_chunks"
  | "metadata_anomaly"
  | "file_integrity";

export interface ForensicFileInfo {
  filename: string;
  declared_extension: string | null;
  declared_mime_type: string | null;
  detected_format: ImageFormat;
  detected_mime_type: string;
  size_bytes: number;
  width: number | null;
  height: number | null;
}

export interface FileIntegrityReport {
  sha256: string;
  structural_status: StructuralStatus;
  signature_matches_extension: boolean;
  signature_matches_declared_mime: boolean | null;
  complete_container: boolean;
  truncated: boolean;
  trailing_bytes_count: number;
  note: string;
}

export interface SignatureAnalysisReport {
  magic_bytes_hex: string;
  detected_format: ImageFormat;
  expected_format_from_extension: ImageFormat | null;
  expected_format_from_mime: ImageFormat | null;
  extension_mismatch: boolean;
  mime_mismatch: boolean;
}

export interface JpegSegmentRecord {
  index: number;
  marker: string;
  name: string;
  offset: number;
  length: number;
  classification: string | null;
  detail: string | null;
}

export interface JpegForensicsSummary {
  has_soi: boolean;
  has_eoi: boolean;
  eoi_offset: number | null;
  trailing_bytes_after_eoi: number;
  app_segments_summary: Record<string, number>;
  app_classifications: string[];
  com_comment_count: number;
  dqt_count: number;
  dht_count: number;
  dri_count: number;
  sof_markers: string[];
  scan_count: number;
  stuffed_zero_bytes: number;
  restart_marker_count: number;
  duplicate_segment_types: string[];
  segments: JpegSegmentRecord[];
}

export interface PngChunkRecord {
  index: number;
  chunk_type: string;
  offset: number;
  length: number;
  critical: boolean;
  expected_crc: string | null;
  actual_crc: string | null;
  crc_valid: boolean;
  detail: string | null;
}

export interface PngForensicsSummary {
  has_ihdr: boolean;
  ihdr_first: boolean;
  has_idat: boolean;
  has_iend: boolean;
  iend_offset: number | null;
  trailing_bytes_after_iend: number;
  idat_count: number;
  crc_failure_count: number;
  compressed_chunks_checked: number;
  compressed_chunk_errors: string[];
  chunk_type_counts: Record<string, number>;
  chunks: PngChunkRecord[];
}

export interface BoundedContainerSummary {
  container_type: "TIFF" | "WebP" | "HEIC";
  details: Record<string, string | number | boolean | string[] | null>;
  checks_performed: string[];
  checks_not_performed: string[];
}

export interface ContainerStructureReport {
  format: ImageFormat;
  total_segments_or_chunks: number;
  segments_truncated: boolean;
  jpeg: JpegForensicsSummary | null;
  png: PngForensicsSummary | null;
  container_summary: BoundedContainerSummary | null;
  container_notes: string[];
}

export interface MetadataAnomaliesReport {
  exiftool_checked: boolean;
  dimension_discrepancies: string[];
  timestamp_inconsistencies: string[];
  identity_and_software_conflicts: string[];
  orientation_conflicts: string[];
}

export interface ForensicFinding {
  id: string;
  category: FindingCategory;
  severity: FindingSeverity;
  certainty: FindingCertainty;
  title: string;
  evidence: string;
  byte_offset: number | null;
  technical_explanation: string;
  limitation_note: string;
}

export interface ForensicFindingsCounts {
  critical_count: number;
  warning_count: number;
  info_count: number;
  confirmed_structural_errors: number;
  inconsistency_indicators: number;
  informational_observations: number;
}

export interface ImageForensicsResponse {
  status: "ok" | "partial";
  file: ForensicFileInfo;
  integrity: FileIntegrityReport;
  signature_analysis: SignatureAnalysisReport;
  structure: ContainerStructureReport;
  metadata_anomalies: MetadataAnomaliesReport;
  findings: ForensicFinding[];
  counts: ForensicFindingsCounts;
  warnings: string[];
  limitations: string[];
}
