import { getCommonHttpErrorHeading } from "./http-error-utils";
import type {
  PdfCategoryStatus,
  PdfCleanRequestOptions,
  PdfCleanResponse,
  PdfCleanVerificationResult,
  PdfCompareResponse,
  PdfFindingCategory,
  PdfFindingCertainty,
  PdfFindingSeverity,
  PdfForensicFinding,
  PdfMetadataClassification,
  PdfMetadataDiffEntry,
  PdfRawTag,
  PdfStructuralStatus,
} from "./pdf-types";

export type PdfBadgeVariant =
  | "available"
  | "planned"
  | "connected"
  | "offline"
  | "checking";

export function getPdfCategoryStatusPresentation(status: PdfCategoryStatus): {
  label: string;
  variant: PdfBadgeVariant;
} {
  switch (status) {
    case "found":
      return { label: "Detected", variant: "available" };
    case "not_present":
      return { label: "Not Present", variant: "planned" };
    case "locked_encrypted":
      return { label: "Encrypted / Locked", variant: "checking" };
    case "parse_error":
      return { label: "Parse Error", variant: "offline" };
    case "truncated":
      return { label: "Truncated (Bounded)", variant: "checking" };
  }
}

export function getPdfStructuralStatusPresentation(
  status: PdfStructuralStatus
): {
  label: string;
  variant: PdfBadgeVariant;
  description: string;
} {
  switch (status) {
    case "intact":
      return {
        label: "Structurally Intact",
        variant: "connected",
        description:
          "PDF header, cross-reference topology, and %%EOF terminators completed without structural errors.",
      };
    case "minor_anomalies":
      return {
        label: "Minor Structural or Metadata Anomalies",
        variant: "checking",
        description:
          "PDF opened cleanly, with trailing bytes, ByteRange gaps, active keys, or DocInfo/XMP differences flagged for review.",
      };
    case "corrupted_or_truncated":
      return {
        label: "Corrupted or Truncated",
        variant: "offline",
        description:
          "Confirmed structural errors such as missing %%EOF, invalid startxref offsets, or xref parse failures were detected.",
      };
    case "encrypted_locked":
      return {
        label: "Password-Locked PDF",
        variant: "checking",
        description:
          "Raw header/EOF structure was examined, while encrypted object internals remain unreadable without credentials.",
      };
    case "signature_mismatch":
      return {
        label: "Extension or MIME Mismatch",
        variant: "checking",
        description:
          "Uploaded bytes contain a %PDF- header that conflicts with the filename extension or client-declared MIME type.",
      };
  }
}

export function getPdfFindingCategoryLabel(
  category: PdfFindingCategory
): string {
  switch (category) {
    case "file_signature":
      return "Signature & Header";
    case "pdf_structure":
      return "PDF Structure";
    case "incremental_updates":
      return "Incremental Updates";
    case "metadata_streams":
      return "Metadata Streams";
    case "embedded_files":
      return "Embedded Files";
    case "encryption_and_signatures":
      return "Encryption & Signatures";
    case "active_content_indicators":
      return "Action Indicators";
    case "metadata_anomaly":
      return "Metadata Anomaly";
  }
}

export function getPdfInspectErrorHeading(
  code?: string,
  statusCode?: number
): string {
  switch (code) {
    case "UNSUPPORTED_FILE_TYPE":
      return "Unsupported File Format";
    case "EXTENSION_CONTENT_MISMATCH":
      return "Filename Extension Mismatch";
    case "EMPTY_FILE":
      return "Empty File Uploaded";
    case "FILE_TOO_LARGE":
      return "PDF Exceeds 10 MB Limit";
    case "MALFORMED_PDF":
      return "Malformed or Corrupt PDF";
    case "PDF_ENCRYPTED_PASSWORD_REQUIRED":
      return "Password-Protected PDF";
    default: {
      const common = getCommonHttpErrorHeading(code, statusCode);
      if (common) {
        return common;
      }
      return statusCode
        ? `PDF Inspection Failed (HTTP ${statusCode})`
        : "Backend Connection Error";
    }
  }
}

export function getPdfForensicsErrorHeading(
  code?: string,
  statusCode?: number
): string {
  switch (code) {
    case "UNSUPPORTED_FILE_TYPE":
      return "Unsupported File Format";
    case "EMPTY_FILE":
      return "Empty File Uploaded";
    case "FILE_TOO_LARGE":
      return "PDF Exceeds 10 MB Limit";
    case "MALFORMED_PDF":
      return "Malformed PDF Header";
    default: {
      const common = getCommonHttpErrorHeading(code, statusCode);
      if (common) {
        return common;
      }
      return statusCode
        ? `PDF Forensics Failed (HTTP ${statusCode})`
        : "Backend Connection Error";
    }
  }
}

export function filterPdfRawTags(
  tags: PdfRawTag[],
  options: {
    group?: string;
    classification?: "all" | PdfMetadataClassification;
    query?: string;
  }
): PdfRawTag[] {
  const groupFilter = options.group ?? "ALL";
  const classificationFilter = options.classification ?? "all";
  const query = (options.query ?? "").trim().toLowerCase();

  return tags.filter((tag) => {
    if (groupFilter !== "ALL" && tag.group !== groupFilter) {
      return false;
    }
    if (
      classificationFilter !== "all" &&
      tag.classification !== classificationFilter
    ) {
      return false;
    }
    if (!query) {
      return true;
    }
    const serialized =
      typeof tag.value === "string"
        ? tag.value
        : JSON.stringify(tag.value) ?? "";
    return (
      tag.group.toLowerCase().includes(query) ||
      tag.name.toLowerCase().includes(query) ||
      tag.qualified_name.toLowerCase().includes(query) ||
      serialized.toLowerCase().includes(query)
    );
  });
}

export function filterPdfForensicFindings(
  findings: PdfForensicFinding[],
  options: {
    severity?: "all" | PdfFindingSeverity;
    certainty?: "all" | PdfFindingCertainty;
    category?: "all" | PdfFindingCategory;
  }
): PdfForensicFinding[] {
  const severity = options.severity ?? "all";
  const certainty = options.certainty ?? "all";
  const category = options.category ?? "all";

  return findings.filter((finding) => {
    if (severity !== "all" && finding.severity !== severity) {
      return false;
    }
    if (certainty !== "all" && finding.certainty !== certainty) {
      return false;
    }
    if (category !== "all" && finding.category !== category) {
      return false;
    }
    return true;
  });
}

function sanitizeStem(filename: string): string {
  const dot = filename.lastIndexOf(".");
  const raw = dot > 0 ? filename.slice(0, dot) : filename;
  return (
    raw
      .replace(/[^A-Za-z0-9._-]+/g, "_")
      .replace(/^[._-]+|[._-]+$/g, "")
      .slice(0, 64) || "document"
  );
}

export function buildPdfInspectionExportFilename(filename: string): string {
  return `${sanitizeStem(filename)}_pdf_metadata.json`;
}

export function buildPdfForensicsExportFilename(filename: string): string {
  return `${sanitizeStem(filename)}_pdf_forensics.json`;
}

export function serializePdfTagValue(value: unknown): string {
  if (value === null || value === undefined) {
    return "-";
  }
  if (typeof value === "boolean") {
    return value ? "Yes" : "No";
  }
  if (typeof value === "string") {
    return value;
  }
  if (typeof value === "number") {
    return String(value);
  }
  if (Array.isArray(value)) {
    return value.map((item) => serializePdfTagValue(item)).join(", ");
  }
  try {
    return JSON.stringify(value);
  } catch {
    return String(value);
  }
}

// --- Stage 9A Phase 5: PDF Cleaning & Comparison Helpers ---

export function buildPdfCleanFormData(
  file: File,
  options: PdfCleanRequestOptions = {}
): FormData {
  const formData = new FormData();
  formData.append("file", file);
  formData.append("remove_doc_info", String(options.remove_doc_info ?? true));
  formData.append("remove_xmp", String(options.remove_xmp ?? true));
  formData.append(
    "remove_additional_metadata_streams",
    String(options.remove_additional_metadata_streams ?? true)
  );
  formData.append("remove_piece_info", String(options.remove_piece_info ?? true));
  formData.append(
    "remove_attachments",
    String(options.remove_attachments ?? false)
  );
  formData.append(
    "acknowledge_signature_invalidation",
    String(options.acknowledge_signature_invalidation ?? false)
  );
  return formData;
}

export function getPdfCleaningStatusPresentation(result: PdfCleanResponse): {
  label: string;
  variant: PdfBadgeVariant;
  headline: string;
} {
  switch (result.cleaning_status) {
    case "cleaned_verified":
      return {
        label: "Cleaned & Verified",
        variant: "connected",
        headline:
          "Selected PDF metadata targets were stripped via fresh non-incremental rewrite and verified clean.",
      };
    case "cleaned_no_identifying_metadata":
      return {
        label: "Verified Clean (No Metadata Found)",
        variant: "connected",
        headline:
          "PDF was rewritten non-incrementally and verified with no requested identifying metadata remaining.",
      };
    case "cleaned_partial":
      return {
        label: "Partially Verified",
        variant: "checking",
        headline:
          "PDF rewrite completed, but resource bounds or remaining checks prevented complete verification.",
      };
  }
}

export function getPdfVerificationStatusPresentation(
  verification: PdfCleanVerificationResult
): {
  label: string;
  variant: PdfBadgeVariant;
  summary: string;
} {
  switch (verification.status) {
    case "verified":
    case "verified_clean":
      return {
        label: "Verified",
        variant: "connected",
        summary:
          "Reopened output confirmed page count preservation, single %%EOF non-incremental layout, and clean requested metadata stores.",
      };
    case "partially_verified":
      return {
        label: "Partially Verified",
        variant: "checking",
        summary:
          "Cleaning finished, but configured page, object, or attachment bounds prevented exhaustive checking of all nested structures.",
      };
    case "failed":
    case "remaining_metadata_detected":
    case "verification_failed":
      return {
        label: "Verification Failed",
        variant: "offline",
        summary:
          "Post-clean re-inspection detected remaining requested metadata, attachment mismatch, or page count change.",
      };
  }
}

export function getPdfCleanErrorHeading(
  code?: string,
  statusCode?: number
): string {
  switch (code) {
    case "PDF_SIGNED_REQUIRES_ACKNOWLEDGMENT":
      return "Digital Signature Confirmation Required";
    case "PDF_ENCRYPTED_PASSWORD_REQUIRED":
      return "Password-Protected PDF Cannot Be Cleaned";
    case "PDF_ENCRYPTED_CLEANING_UNSUPPORTED":
      return "Encrypted PDF Cannot Be Cleaned";
    case "MALFORMED_PDF":
      return "Malformed or Corrupt PDF";
    case "EXTENSION_CONTENT_MISMATCH":
      return "Filename Extension Mismatch";
    case "EMPTY_FILE":
      return "Empty File Uploaded";
    case "FILE_TOO_LARGE":
      return "PDF Exceeds 10 MB Limit";
    case "POST_CLEAN_VERIFICATION_FAILED":
    case "PDF_CLEANING_FAILED":
      return "PDF Cleaning Failed";
    default: {
      const common = getCommonHttpErrorHeading(code, statusCode);
      if (common) {
        return common;
      }
      return statusCode
        ? `PDF Cleaning Failed (HTTP ${statusCode})`
        : "Backend Connection Error";
    }
  }
}

export function getPdfCompareVerdictPresentation(result: PdfCompareResponse): {
  label: string;
  variant: PdfBadgeVariant;
  description: string;
} {
  switch (result.verdict) {
    case "binary_identical":
      return {
        label: "Binary Identical",
        variant: "connected",
        description:
          "File A and File B are byte-for-byte identical with matching SHA-256 digests and identical metadata.",
      };
    case "different_files_matching_structure":
      return {
        label: "Different Bytes · Matching Core Structure",
        variant: "available",
        description:
          "SHA-256 digests differ while PDF version, page count, and encryption status match. Identical metadata does not establish identical visual page content.",
      };
    case "different_files_different_structure":
      return {
        label: "Different Structure or Versions",
        variant: "checking",
        description:
          "PDF A and PDF B differ in byte identity as well as page count, PDF version, or encryption state.",
      };
  }
}

export function getPdfCompareErrorHeading(
  code?: string,
  statusCode?: number,
  slotLabel?: string | null
): string {
  const prefix = slotLabel ? `${slotLabel}: ` : "";
  switch (code) {
    case "UNSUPPORTED_FILE_TYPE":
      return `${prefix}Unsupported File Format`;
    case "EXTENSION_CONTENT_MISMATCH":
      return `${prefix}Filename Extension Mismatch`;
    case "EMPTY_FILE":
      return `${prefix}Empty File Uploaded`;
    case "FILE_TOO_LARGE":
      return `${prefix}File Exceeds 10 MB Limit`;
    case "MALFORMED_PDF":
      return `${prefix}Malformed or Corrupt PDF`;
    default: {
      const common = getCommonHttpErrorHeading(code, statusCode);
      if (common) {
        return `${prefix}${common}`;
      }
      return statusCode
        ? `${prefix}PDF Comparison Failed (HTTP ${statusCode})`
        : "Backend Connection Error";
    }
  }
}

export function formatPdfCompareValue(value: unknown): string {
  if (value === null || value === undefined) {
    return "Missing";
  }
  if (value === "") {
    return '"" (empty string)';
  }
  if (typeof value === "boolean") {
    return value ? "Yes" : "No";
  }
  if (typeof value === "number") {
    return String(value);
  }
  if (Array.isArray(value)) {
    return value.length === 0 ? "[]" : value.map(formatPdfCompareValue).join(", ");
  }
  try {
    return JSON.stringify(value);
  } catch {
    return String(value);
  }
}

export function filterPdfMetadataDiffEntries(
  entries: PdfMetadataDiffEntry[],
  options: {
    group?: string;
    classification?: "all" | PdfMetadataClassification;
    query?: string;
  }
): PdfMetadataDiffEntry[] {
  const group = options.group ?? "ALL";
  const classification = options.classification ?? "all";
  const query = (options.query ?? "").trim().toLowerCase();

  return entries.filter((entry) => {
    if (group !== "ALL" && entry.group !== group) {
      return false;
    }
    if (
      classification !== "all" &&
      entry.classification !== classification
    ) {
      return false;
    }
    if (!query) {
      return true;
    }
    return (
      entry.group.toLowerCase().includes(query) ||
      entry.name.toLowerCase().includes(query) ||
      entry.qualified_name.toLowerCase().includes(query) ||
      formatPdfCompareValue(entry.value_a).toLowerCase().includes(query) ||
      formatPdfCompareValue(entry.value_b).toLowerCase().includes(query)
    );
  });
}

export function buildPdfComparisonExportFilename(
  filenameA: string,
  filenameB: string
): string {
  return `${sanitizeStem(filenameA)}_vs_${sanitizeStem(filenameB)}_pdf_comparison.json`;
}
