/**
 * TypeScript interfaces matching the FastAPI POST /api/v1/clean/image response model.
 */

import type { EngineInfo, InspectedFileInfo } from "./inspect-types";

export type CleaningStatus =
  | "cleaned_verified"
  | "cleaned_partial"
  | "cleaned_no_identifying_metadata";

export type IccProfileStatus =
  | "preserved"
  | "removed"
  | "not_present"
  | "removed_unexpectedly"
  | "failed_to_remove";

export type VerificationStatus =
  | "verified_clean"
  | "remaining_metadata_detected"
  | "verification_failed";

export interface IccProfileHandling {
  requested_action: "preserve" | "remove";
  original_present: boolean;
  cleaned_present: boolean;
  status: IccProfileStatus;
  note: string;
}

export interface VerificationResult {
  verified: boolean;
  status: VerificationStatus;
  dimensions_preserved: boolean;
  original_dimensions: string | null;
  cleaned_dimensions: string | null;
  original_total_tags: number;
  cleaned_total_tags: number;
  original_identifying_tag_count: number;
  cleaned_identifying_tag_count: number;
  technical_tags_retained: string[];
  remaining_identifying_tags: string[];
}

export interface DownloadInfo {
  download_token: string;
  download_url: string;
  filename: string;
  mime_type: string;
  size_bytes: number;
  expires_in_seconds: number;
}

export interface ImageCleanResponse {
  original_filename: string;
  cleaned_filename: string;
  original_size_bytes: number;
  cleaned_size_bytes: number;
  original_sha256: string;
  cleaned_sha256: string;
  detected_format: InspectedFileInfo["detected_format"];
  cleaning_status: CleaningStatus;
  engine: EngineInfo;
  categories_processed: string[];
  categories_removed: string[];
  categories_remaining: string[];
  categories_not_verified: string[];
  icc_profile_handling: IccProfileHandling;
  verification: VerificationResult;
  warnings: string[];
  limitations: string[];
  download: DownloadInfo;
}
