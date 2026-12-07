import type {
  FindingCategory,
  FindingCertainty,
  FindingSeverity,
  ForensicFinding,
  ImageForensicsResponse,
  JpegSegmentRecord,
  PngChunkRecord,
  SignatureAnalysisReport,
  StructuralStatus,
} from "./forensics-types";

export type BadgeVariant =
  | "available"
  | "planned"
  | "connected"
  | "offline"
  | "checking";

export function getStructuralStatusPresentation(status: StructuralStatus): {
  label: string;
  variant: BadgeVariant;
  description: string;
} {
  switch (status) {
    case "intact":
      return {
        label: "Structurally Intact",
        variant: "connected",
        description:
          "Container markers/chunks, terminators, and signature checks completed without structural errors.",
      };
    case "minor_anomalies":
      return {
        label: "Minor Structural or Metadata Anomalies",
        variant: "checking",
        description:
          "Container parsed cleanly, with trailing bytes or metadata consistency indicators flagged for review.",
      };
    case "corrupted_or_truncated":
      return {
        label: "Corrupted or Truncated",
        variant: "offline",
        description:
          "Confirmed container errors such as invalid CRC32 checksums, malformed lengths, or missing terminators were detected.",
      };
    case "signature_mismatch":
      return {
        label: "Signature / Extension Mismatch",
        variant: "checking",
        description:
          "Container completed structural parsing, but filename extension or client-declared MIME type conflicts with binary magic bytes.",
      };
  }
}

export function getFindingSeverityPresentation(severity: FindingSeverity): {
  label: string;
  chipClass: string;
} {
  switch (severity) {
    case "critical":
      return {
        label: "Critical",
        chipClass: "border-[var(--mrl-solid-bg)] bg-[var(--mrl-solid-bg)] text-[var(--mrl-solid-text)]",
      };
    case "warning":
      return {
        label: "Warning",
        chipClass: "border-[var(--mrl-stone-solid-bg)] bg-[var(--mrl-stone-solid-bg)] text-[var(--mrl-stone-solid-text)]",
      };
    case "info":
      return {
        label: "Info",
        chipClass: "border-[var(--mrl-accent)] bg-[var(--mrl-accent-soft)] text-[var(--mrl-accent)]",
      };
  }
}

export function getFindingCertaintyPresentation(certainty: FindingCertainty): {
  label: string;
  chipClass: string;
  cardBorderClass: string;
} {
  switch (certainty) {
    case "confirmed_structural_error":
      return {
        label: "Confirmed Structural Error",
        chipClass: "border-[var(--mrl-solid-bg)] bg-[var(--mrl-solid-bg)] text-[var(--mrl-solid-text)]",
        cardBorderClass: "border-l-2 border-l-[var(--mrl-ink)]",
      };
    case "inconsistency_indicator":
      return {
        label: "Inconsistency Indicator",
        chipClass: "border-[var(--mrl-stone-solid-bg)] bg-[var(--mrl-stone-solid-bg)] text-[var(--mrl-stone-solid-text)]",
        cardBorderClass: "border-l-2 border-l-[var(--mrl-ink-secondary)]",
      };
    case "informational_observation":
      return {
        label: "Informational Observation",
        chipClass: "border-[var(--mrl-accent)] bg-[var(--mrl-accent-soft)] text-[var(--mrl-accent)]",
        cardBorderClass: "border-l-2 border-l-[var(--mrl-accent)]",
      };
  }
}

export function getFindingCategoryLabel(category: FindingCategory): string {
  switch (category) {
    case "file_signature":
      return "File Signature";
    case "container_structure":
      return "Container Structure";
    case "jpeg_segments":
      return "JPEG Segments";
    case "png_chunks":
      return "PNG Chunks";
    case "metadata_anomaly":
      return "Metadata Anomaly";
    case "file_integrity":
      return "File Integrity";
  }
}

export function formatJpegSegmentLabel(segment: JpegSegmentRecord): string {
  const parts = [`#${segment.index}`, segment.name, `(${segment.marker})`];
  if (segment.classification) {
    parts.push(`- ${segment.classification}`);
  }
  return `${parts.join(" ")} · offset ${segment.offset}, ${segment.length} B`;
}

export function formatPngChunkCrcStatus(chunk: PngChunkRecord): {
  label: string;
  variant: BadgeVariant;
  detail: string;
} {
  if (chunk.crc_valid) {
    return {
      label: "CRC Valid",
      variant: "connected",
      detail: chunk.expected_crc ?? "Valid",
    };
  }
  return {
    label: "CRC Failed",
    variant: "offline",
    detail:
      chunk.expected_crc && chunk.actual_crc
        ? `Stored ${chunk.expected_crc} vs computed ${chunk.actual_crc}`
        : "Truncated or unreadable CRC",
  };
}

export function getSignatureMismatchPresentation(
  sig: SignatureAnalysisReport
): {
  label: string;
  variant: BadgeVariant;
  summary: string;
} {
  if (sig.extension_mismatch && sig.mime_mismatch) {
    return {
      label: "Extension & MIME Mismatch",
      variant: "checking",
      summary: `Binary magic bytes match ${sig.detected_format}, while both filename extension (${sig.expected_format_from_extension ?? "unknown"}) and client MIME (${sig.expected_format_from_mime ?? "other"}) conflict.`,
    };
  }
  if (sig.extension_mismatch) {
    return {
      label: "Extension Mismatch",
      variant: "checking",
      summary: `Binary magic bytes match ${sig.detected_format}, conflicting with expected format from extension (${sig.expected_format_from_extension ?? "unknown"}).`,
    };
  }
  if (sig.mime_mismatch) {
    return {
      label: "Client MIME Mismatch",
      variant: "checking",
      summary: `Binary magic bytes match ${sig.detected_format}, conflicting with client-declared MIME type (${sig.expected_format_from_mime ?? "non-matching"}).`,
    };
  }
  return {
    label: "Signature Consistent",
    variant: "connected",
    summary: `Binary signature (${sig.detected_format}) aligns with available extension and MIME declarations.`,
  };
}

export function getPartialAnalysisSummary(result: ImageForensicsResponse): {
  isPartial: boolean;
  label: string;
} {
  if (!result.metadata_anomalies.exiftool_checked) {
    return {
      isPartial: true,
      label:
        "Image metadata extraction could not complete; byte-level container findings remain available.",
    };
  }
  if (result.status === "partial") {
    return {
      isPartial: true,
      label: "Forensic analysis completed with extraction or structural warnings.",
    };
  }
  return {
    isPartial: false,
    label: "Container structure and metadata consistency checks completed.",
  };
}

export function filterForensicFindings(
  findings: ForensicFinding[],
  options: {
    severityFilter: "all" | FindingSeverity;
    certaintyFilter: "all" | FindingCertainty;
  }
): ForensicFinding[] {
  return findings.filter((finding) => {
    if (
      options.severityFilter !== "all" &&
      finding.severity !== options.severityFilter
    ) {
      return false;
    }
    if (
      options.certaintyFilter !== "all" &&
      finding.certainty !== options.certaintyFilter
    ) {
      return false;
    }
    return true;
  });
}

import { getCommonHttpErrorHeading } from "./http-error-utils";

export function getForensicsErrorHeading(
  code?: string,
  statusCode?: number
): string {
  switch (code) {
    case "UNSUPPORTED_FILE_TYPE":
      return "Unrecognized or Unsupported File Type";
    case "EMPTY_FILE":
      return "Empty File Uploaded";
    case "FILE_TOO_LARGE":
      return "File Exceeds 10 MB Limit";
    default: {
      const common = getCommonHttpErrorHeading(code, statusCode);
      if (common) {
        return common;
      }
      return statusCode
        ? `Forensic Analysis Failed (HTTP ${statusCode})`
        : "Backend Connection Error";
    }
  }
}

export function buildForensicsExportFilename(filename: string): string {
  const stem =
    (filename.replace(/\.[^.]+$/, "") || "image")
      .replace(/[^a-zA-Z0-9._-]+/g, "_")
      .slice(0, 60);
  return `${stem}_forensics.json`;
}
