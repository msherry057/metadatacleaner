import type { EngineInfo, InspectedFileInfo } from "./inspect-types";

export type ComparisonVerdict =
  | "binary_identical"
  | "different_files_same_format_and_dimensions"
  | "different_format_or_dimensions";

export type TagChangeType = "added" | "removed" | "changed" | "identical";

export type TagClassification = "identifying" | "technical";

export type TechnicalDiffStatus =
  | "same"
  | "changed"
  | "only_in_a"
  | "only_in_b"
  | "not_present";

export type IccComparisonStatus =
  | "both_present_identical"
  | "both_present_different"
  | "removed_in_b"
  | "added_in_b"
  | "not_present";

export interface BinaryComparisonSummary {
  binary_equal: boolean;
  sha256_match: boolean;
  file_a_sha256: string;
  file_b_sha256: string;
  size_bytes_a: number;
  size_bytes_b: number;
  size_delta_bytes: number;
}

export interface CompareSideTagCounts {
  total_tags: number;
  identifying_tags: number;
  technical_tags: number;
  group_count: number;
}

export interface CompareFileSide {
  file: InspectedFileInfo;
  sha256: string;
  counts: CompareSideTagCounts;
  categories_present: string[];
  identifying_categories_present: string[];
  warnings: string[];
}

export interface MetadataDiffEntry {
  group: string;
  name: string;
  qualified_name: string;
  occurrence: number;
  change_type: TagChangeType;
  classification: TagClassification;
  value_a: unknown;
  value_b: unknown;
}

export interface ComparisonCountsSummary {
  total_unique_tags_compared: number;
  added_count: number;
  removed_count: number;
  changed_count: number;
  identical_count: number;
  difference_count: number;
  identifying_differences_count: number;
  technical_differences_count: number;
}

export interface TechnicalPropertyDiff {
  key: string;
  label: string;
  value_a: unknown;
  value_b: unknown;
  status: TechnicalDiffStatus;
}

export interface TechnicalComparison {
  format_match: boolean;
  mime_type_match: boolean;
  dimensions_match: boolean;
  color_space_match: boolean;
  icc_profile_match: boolean;
  icc_profile_status: IccComparisonStatus;
  properties: TechnicalPropertyDiff[];
}

export interface PrivacyComparison {
  identifying_tags_a: number;
  identifying_tags_b: number;
  identifying_tags_delta: number;
  categories_removed: string[];
  categories_added: string[];
  categories_still_present: string[];
  categories_unchanged_absent: string[];
  gps_present_a: boolean;
  gps_present_b: boolean;
  gps_removed: boolean;
  all_identifying_metadata_removed: boolean;
  identifying_metadata_reduced: boolean;
  identifying_metadata_increased: boolean;
  icc_profile_change: IccComparisonStatus;
  summary_note: string;
}

export interface MetadataDiffGroups {
  added: MetadataDiffEntry[];
  removed: MetadataDiffEntry[];
  changed: MetadataDiffEntry[];
  identical: MetadataDiffEntry[];
}

export interface ImageCompareResponse {
  status: "ok" | "partial";
  engine: EngineInfo;
  verdict: ComparisonVerdict;
  binary: BinaryComparisonSummary;
  file_a: CompareFileSide;
  file_b: CompareFileSide;
  summary: ComparisonCountsSummary;
  technical: TechnicalComparison;
  privacy: PrivacyComparison;
  metadata_diff: MetadataDiffGroups;
  warnings: string[];
}
