/**
 * Pure presentation and status-mapping helpers for Metadata Cleaner results.
 */

import type {
  IccProfileHandling,
  ImageCleanResponse,
  VerificationResult,
} from "./clean-types";
import { formatFileSize } from "./file-utils";

export type CleanerBadgeVariant =
  | "connected"
  | "checking"
  | "offline"
  | "planned"
  | "available";

export interface StatusPresentation {
  label: string;
  variant: CleanerBadgeVariant;
  description: string;
}

const CATEGORY_DISPLAY_NAMES: Record<string, string> = {
  exif: "EXIF",
  gps: "GPS",
  iptc: "IPTC",
  xmp: "XMP",
  maker_notes: "MakerNotes",
  photoshop: "Photoshop",
  embedded_thumbnail: "Embedded Thumbnail",
  comments_and_text: "Comments & Text",
  icc_profile: "ICC Profile",
  additional: "Additional",
};

export function formatCategoryLabel(categoryKey: string): string {
  return CATEGORY_DISPLAY_NAMES[categoryKey] ?? categoryKey;
}

export function getCleaningStatusPresentation(
  result: ImageCleanResponse
): StatusPresentation {
  if (
    result.verification.status === "verification_failed" ||
    result.categories_not_verified.length > 0
  ) {
    return {
      label: "Verification incomplete",
      variant: "offline",
      description:
        "Cleaning completed, but one or more metadata categories could not be verified.",
    };
  }

  if (result.cleaning_status === "cleaned_partial") {
    return {
      label: "Cleaned with remaining metadata",
      variant: "checking",
      description:
        "Post-clean inspection detected metadata or ICC state that requires review.",
    };
  }

  if (result.cleaning_status === "cleaned_no_identifying_metadata") {
    return {
      label: "Cleaned and verified",
      variant: "connected",
      description:
        "No identifying metadata was present originally. Output file was verified cleanly.",
    };
  }

  return {
    label: "Cleaned and verified",
    variant: "connected",
    description:
      "Identified metadata categories were removed and verified by post-clean inspection.",
  };
}

export function getVerificationPresentation(
  verification: VerificationResult
): StatusPresentation {
  if (!verification.verified || verification.status === "verification_failed") {
    return {
      label: "Verification incomplete",
      variant: "offline",
      description:
        "Post-clean inspection could not verify all metadata categories.",
    };
  }

  if (verification.status === "remaining_metadata_detected") {
    return {
      label: "Remaining metadata detected",
      variant: "checking",
      description: `${verification.cleaned_identifying_tag_count} non-technical tag(s) remain in the cleaned file.`,
    };
  }

  return {
    label: "Verified clean",
    variant: "connected",
    description:
      "Post-clean inspection confirmed zero remaining identifying metadata tags.",
  };
}

export function getIccStatusPresentation(
  icc: IccProfileHandling
): StatusPresentation {
  switch (icc.status) {
    case "preserved":
      return {
        label: "Preserved",
        variant: "connected",
        description: icc.note,
      };
    case "removed":
      return {
        label: "Removed",
        variant: "available",
        description: icc.note,
      };
    case "not_present":
      return {
        label: "Not present",
        variant: "planned",
        description: icc.note,
      };
    case "removed_unexpectedly":
      return {
        label: "Removed unexpectedly",
        variant: "checking",
        description: icc.note,
      };
    case "failed_to_remove":
      return {
        label: "Failed to remove",
        variant: "offline",
        description: icc.note,
      };
  }
}

export interface SizeReductionSummary {
  calculable: boolean;
  direction: "reduced" | "unchanged" | "increased" | "unavailable";
  deltaFormatted: string;
  percentFormatted: string | null;
}

export function calculateSizeReduction(
  originalBytes: number,
  cleanedBytes: number
): SizeReductionSummary {
  if (
    !Number.isFinite(originalBytes) ||
    !Number.isFinite(cleanedBytes) ||
    originalBytes <= 0 ||
    cleanedBytes < 0
  ) {
    return {
      calculable: false,
      direction: "unavailable",
      deltaFormatted: "Unavailable",
      percentFormatted: null,
    };
  }

  const diff = cleanedBytes - originalBytes;
  if (diff === 0) {
    return {
      calculable: true,
      direction: "unchanged",
      deltaFormatted: "0 B",
      percentFormatted: "0.0%",
    };
  }

  const absFormatted = formatFileSize(Math.abs(diff));
  const pct = `${((Math.abs(diff) / originalBytes) * 100).toFixed(1)}%`;

  if (diff < 0) {
    return {
      calculable: true,
      direction: "reduced",
      deltaFormatted: `-${absFormatted}`,
      percentFormatted: `-${pct}`,
    };
  }

  return {
    calculable: true,
    direction: "increased",
    deltaFormatted: `+${absFormatted}`,
    percentFormatted: `+${pct}`,
  };
}

export function formatRemainingMetadataSummary(
  verification: VerificationResult
): string {
  const identifyingCount = verification.cleaned_identifying_tag_count;
  const technicalCount = verification.technical_tags_retained.length;
  const totalCount = verification.cleaned_total_tags;

  if (identifyingCount > 0) {
    if (technicalCount > 0) {
      return `${identifyingCount} identifying and ${technicalCount} technical/container tag(s) present (${totalCount} total tags)`;
    }
    return `${identifyingCount} identifying tag(s) remain (${totalCount} total tags)`;
  }

  if (technicalCount > 0 || totalCount > 0) {
    const structuralCount = technicalCount > 0 ? technicalCount : totalCount;
    return `0 identifying tags · ${structuralCount} technical/container tag(s) retained`;
  }

  return "No metadata tags detected";
}

export function formatByteDelta(
  originalBytes: number,
  cleanedBytes: number
): string {
  const summary = calculateSizeReduction(originalBytes, cleanedBytes);
  if (!summary.calculable) {
    return "Unavailable";
  }
  if (summary.direction === "unchanged") {
    return "0 B (unchanged)";
  }
  return `${summary.deltaFormatted} (${summary.percentFormatted})`;
}

export function buildCleanFormData(
  file: File,
  removeIcc: boolean
): FormData {
  const formData = new FormData();
  formData.append("file", file);
  formData.append("remove_icc", removeIcc ? "true" : "false");
  return formData;
}
