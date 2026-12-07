import { getCommonHttpErrorHeading } from "./http-error-utils";
import type {
  DocxCategoryStatus,
  DocxCleanRequestOptions,
  DocxCleanResponse,
  DocxCleanVerificationResult,
  DocxCompareResponse,
  DocxFindingCategory,
  DocxFindingCertainty,
  DocxFindingSeverity,
  DocxForensicFinding,
  DocxMetadataClassification,
  DocxMetadataDiffEntry,
  DocxRawTag,
  DocxStructuralStatus,
} from "./docx-types";

export type DocxBadgeVariant =
  | "available"
  | "planned"
  | "connected"
  | "offline"
  | "checking";

export function getDocxCategoryStatusPresentation(
  status: DocxCategoryStatus
): {
  label: string;
  variant: DocxBadgeVariant;
} {
  switch (status) {
    case "found":
      return { label: "Detected", variant: "available" };
    case "not_present":
      return { label: "Not Present", variant: "planned" };
    case "parse_error":
      return { label: "Parse Error", variant: "offline" };
    case "truncated":
      return { label: "Truncated (Bounded)", variant: "checking" };
  }
}

export function getDocxStructuralStatusPresentation(
  status: DocxStructuralStatus
): {
  label: string;
  variant: DocxBadgeVariant;
  description: string;
} {
  switch (status) {
    case "intact":
      return {
        label: "Structurally Intact",
        variant: "connected",
        description:
          "ZIP central directory, CRCs, [Content_Types].xml, relationships, and document parts passed checks without structural anomalies.",
      };
    case "minor_anomalies":
      return {
        label: "Minor Structural or Metadata Anomalies",
        variant: "checking",
        description:
          "DOCX package opened cleanly, with non-critical relationship gaps, external targets, active-content flags, or timestamp/author differences noted.",
      };
    case "corrupted_or_truncated":
      return {
        label: "Corrupted or Truncated",
        variant: "offline",
        description:
          "Confirmed container damage such as CRC-32 errors, invalid ZIP headers, or missing required OPC parts was detected.",
      };
    case "encrypted_locked":
      return {
        label: "Encrypted / Password-Protected",
        variant: "checking",
        description:
          "Container uses OLE2 EncryptedPackage or encrypted ZIP entries; inner XML parts remain inaccessible without decryption.",
      };
    case "signature_mismatch":
      return {
        label: "Extension or MIME Mismatch",
        variant: "checking",
        description:
          "ZIP/OPC archive bytes conflict with the declared filename extension or MIME type.",
      };
    case "unsafe_archive":
      return {
        label: "Unsafe Archive Structure",
        variant: "offline",
        description:
          "Archive triggered path traversal, duplicate shadowing, XML safety, or decompression limit safeguards.",
      };
  }
}

export function getDocxFindingCategoryLabel(
  category: DocxFindingCategory
): string {
  switch (category) {
    case "file_signature":
      return "Signature & Header";
    case "zip_structure":
      return "ZIP Container";
    case "opc_consistency":
      return "OPC Topology";
    case "external_relationships":
      return "External Links";
    case "embedded_objects":
      return "Embedded Objects";
    case "active_content_indicators":
      return "Active Content";
    case "collaboration_artifacts":
      return "Collaboration Metadata";
    case "metadata_anomaly":
      return "Metadata Anomaly";
    case "digital_signatures":
      return "Digital Signatures";
  }
}

export function getDocxInspectErrorHeading(
  code?: string,
  statusCode?: number
): string {
  switch (code) {
    case "UNSUPPORTED_FILE_TYPE":
      return "Unsupported File Format";
    case "LEGACY_DOC_UNSUPPORTED":
      return "Legacy Binary Word (.doc) Not Supported";
    case "DOCM_UNSUPPORTED_FILE_TYPE":
      return "Macro-Enabled Document (.docm) Rejected";
    case "OFFICE_FORMAT_NOT_DOCX":
      return "Unsupported Office Document Format";
    case "EXTENSION_CONTENT_MISMATCH":
      return "Filename Extension Mismatch";
    case "EMPTY_FILE":
      return "Empty File Uploaded";
    case "FILE_TOO_LARGE":
      return "DOCX Exceeds 10 MB Limit";
    case "MALFORMED_DOCX":
      return "Malformed or Corrupt DOCX";
    case "DOCX_ENCRYPTED_PASSWORD_REQUIRED":
      return "Encrypted DOCX Requires Password";
    case "DOCX_RESOURCE_LIMIT_EXCEEDED":
    case "DOCX_XML_TOO_LARGE":
    case "DOCX_UNSAFE_ARCHIVE_PATH":
    case "DOCX_DUPLICATE_MEMBER":
    case "DOCX_UNSAFE_XML":
      return "DOCX Security Guardrail Triggered";
    default: {
      const common = getCommonHttpErrorHeading(code, statusCode);
      if (common) {
        return common;
      }
      return statusCode
        ? `DOCX Inspection Failed (HTTP ${statusCode})`
        : "Backend Connection Error";
    }
  }
}

export function getDocxForensicsErrorHeading(
  code?: string,
  statusCode?: number
): string {
  switch (code) {
    case "UNSUPPORTED_FILE_TYPE":
      return "Unsupported File Format";
    case "LEGACY_DOC_UNSUPPORTED":
      return "Legacy Binary Word (.doc) Not Supported";
    case "OFFICE_FORMAT_NOT_DOCX":
      return "Unsupported Office Document Format";
    case "EMPTY_FILE":
      return "Empty File Uploaded";
    case "FILE_TOO_LARGE":
      return "DOCX Exceeds 10 MB Limit";
    case "MALFORMED_DOCX":
      return "Malformed ZIP Container";
    case "DOCX_RESOURCE_LIMIT_EXCEEDED":
    case "DOCX_XML_TOO_LARGE":
    case "DOCX_UNSAFE_ARCHIVE_PATH":
    case "DOCX_DUPLICATE_MEMBER":
    case "DOCX_UNSAFE_XML":
      return "DOCX Security Guardrail Triggered";
    default: {
      const common = getCommonHttpErrorHeading(code, statusCode);
      if (common) {
        return common;
      }
      return statusCode
        ? `DOCX Forensics Failed (HTTP ${statusCode})`
        : "Backend Connection Error";
    }
  }
}

export function filterDocxRawTags(
  tags: DocxRawTag[],
  options: {
    group?: string;
    classification?: "all" | DocxMetadataClassification;
    query?: string;
  }
): DocxRawTag[] {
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

export function filterDocxForensicFindings(
  findings: DocxForensicFinding[],
  options: {
    severity?: "all" | DocxFindingSeverity;
    certainty?: "all" | DocxFindingCertainty;
    category?: "all" | DocxFindingCategory;
  }
): DocxForensicFinding[] {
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

export function buildDocxInspectionExportFilename(filename: string): string {
  return `${sanitizeStem(filename)}_docx_metadata.json`;
}

export function buildDocxForensicsExportFilename(filename: string): string {
  return `${sanitizeStem(filename)}_docx_forensics.json`;
}

export function serializeDocxTagValue(value: unknown): string {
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
    return value.map((item) => serializeDocxTagValue(item)).join(", ");
  }
  try {
    return JSON.stringify(value);
  } catch {
    return String(value);
  }
}

// --- Stage 9B Phase 5: DOCX Cleaning & Comparison Helpers ---

export function buildDocxCleanFormData(
  file: File,
  options: DocxCleanRequestOptions = {}
): FormData {
  const formData = new FormData();
  formData.append("file", file);
  formData.append(
    "remove_core_properties",
    String(options.remove_core_properties ?? true)
  );
  formData.append(
    "remove_app_properties",
    String(options.remove_app_properties ?? true)
  );
  formData.append(
    "remove_custom_properties",
    String(options.remove_custom_properties ?? true)
  );
  formData.append("remove_thumbnail", String(options.remove_thumbnail ?? true));
  formData.append(
    "remove_custom_xml",
    String(options.remove_custom_xml ?? false)
  );
  formData.append("strip_rsids", String(options.strip_rsids ?? true));
  formData.append("remove_comments", String(options.remove_comments ?? false));
  formData.append(
    "anonymize_revision_metadata",
    String(options.anonymize_revision_metadata ?? false)
  );
  formData.append(
    "remove_embeddings",
    String(options.remove_embeddings ?? false)
  );
  formData.append(
    "acknowledge_signature_invalidation",
    String(options.acknowledge_signature_invalidation ?? false)
  );
  return formData;
}

export function getDocxCleaningStatusPresentation(result: DocxCleanResponse): {
  label: string;
  variant: DocxBadgeVariant;
  headline: string;
} {
  switch (result.cleaning_status) {
    case "cleaned_verified":
      return {
        label: "Cleaned & Verified",
        variant: "connected",
        headline:
          "Targeted DOCX metadata properties and identifiers were stripped via fresh ZIP/OPC reconstruction and verified clean.",
      };
    case "cleaned_no_identifying_metadata":
      return {
        label: "Verified Clean (No Identifying Tags)",
        variant: "connected",
        headline:
          "DOCX package was reconstructed cleanly with zero identifying metadata tags detected.",
      };
    case "cleaned_partial":
      return {
        label: "Partially Cleaned",
        variant: "checking",
        headline:
          "Package reconstruction completed, with remaining metadata, preserved optional stores, or unverified checks requiring attention.",
      };
  }
}

export function getDocxVerificationStatusPresentation(
  verification: DocxCleanVerificationResult
): {
  label: string;
  variant: DocxBadgeVariant;
  summary: string;
} {
  switch (verification.status) {
    case "verified_clean":
      return {
        label: "Verified Clean",
        variant: "connected",
        summary:
          "Post-clean re-inspection confirmed text-digest preservation and clean requested metadata stores.",
      };
    case "remaining_metadata_detected":
      return {
        label: "Remaining Metadata Detected",
        variant: "checking",
        summary:
          "Package reconstruction completed, but identifying metadata tags remain in inspected or preserved parts.",
      };
    case "verification_inconclusive":
      return {
        label: "Verification Inconclusive",
        variant: "checking",
        summary:
          "Package reconstruction completed, but post-clean text-digest verification could not safely complete across bounded XML structures.",
      };
    case "verification_failed":
      return {
        label: "Verification Failed",
        variant: "offline",
        summary:
          "Post-clean check detected a document text digest mismatch or failed a structural verification condition.",
      };
  }
}

export function getDocxCleanErrorHeading(
  code?: string,
  statusCode?: number
): string {
  switch (code) {
    case "DOCX_SIGNED_REQUIRES_ACKNOWLEDGMENT":
      return "Digital Signature Confirmation Required";
    case "DOCX_ENCRYPTED_PASSWORD_REQUIRED":
      return "Encrypted DOCX Cannot Be Cleaned";
    case "LEGACY_DOC_UNSUPPORTED":
      return "Legacy Binary Word (.doc) Not Supported";
    case "DOCM_UNSUPPORTED_FILE_TYPE":
      return "Macro-Enabled Document (.docm) Rejected";
    case "OFFICE_FORMAT_NOT_DOCX":
      return "Unsupported Office Document Format";
    case "MALFORMED_DOCX":
      return "Malformed or Corrupt DOCX";
    case "EXTENSION_CONTENT_MISMATCH":
      return "Filename Extension Mismatch";
    case "EMPTY_FILE":
      return "Empty File Uploaded";
    case "FILE_TOO_LARGE":
      return "DOCX Exceeds 10 MB Limit";
    case "DOCX_RESOURCE_LIMIT_EXCEEDED":
    case "DOCX_XML_TOO_LARGE":
    case "DOCX_UNSAFE_ARCHIVE_PATH":
    case "DOCX_DUPLICATE_MEMBER":
    case "DOCX_UNSAFE_XML":
      return "DOCX Security Guardrail Triggered";
    case "POST_CLEAN_VERIFICATION_FAILED":
    case "DOCX_CLEANING_FAILED":
      return "DOCX Cleaning Failed";
    default: {
      const common = getCommonHttpErrorHeading(code, statusCode);
      if (common) {
        return common;
      }
      return statusCode
        ? `DOCX Cleaning Failed (HTTP ${statusCode})`
        : "Backend Connection Error";
    }
  }
}

export function getDocxCompareVerdictPresentation(result: DocxCompareResponse): {
  label: string;
  variant: DocxBadgeVariant;
  description: string;
} {
  switch (result.verdict) {
    case "binary_identical":
      return {
        label: "Binary Identical",
        variant: "connected",
        description:
          "DOCX File A and File B have identical bytes, SHA-256 digests, extracted text digests, and package metadata.",
      };
    case "different_files_same_text_same_metadata":
      return {
        label: "Different Bytes · Same Text & Metadata",
        variant: "available",
        description:
          "Package bytes differ (for example ZIP timestamps, compression, or XML formatting), while extracted plain-text digests and compared metadata match. This does not establish identical visual layout or embedded assets.",
      };
    case "different_files_same_text_different_metadata":
      return {
        label: "Different Bytes · Same Text · Different Metadata",
        variant: "checking",
        description:
          "Extracted plain-text digests match between File A and File B, while package metadata or properties differ.",
      };
    case "different_files_different_text_same_metadata":
      return {
        label: "Different Text · Matching Metadata",
        variant: "checking",
        description:
          "Extracted document text differs between File A and File B even though compared metadata tags match.",
      };
    case "different_files_different_text_different_metadata":
      return {
        label: "Different Text & Different Metadata",
        variant: "checking",
        description:
          "DOCX File A and File B differ in raw package bytes, extracted plain-text digests, and metadata.",
      };
  }
}

export function getDocxCompareErrorHeading(
  code?: string,
  statusCode?: number,
  slotLabel?: string | null
): string {
  const prefix = slotLabel ? `${slotLabel}: ` : "";
  switch (code) {
    case "UNSUPPORTED_FILE_TYPE":
      return `${prefix}Unsupported File Format`;
    case "LEGACY_DOC_UNSUPPORTED":
      return `${prefix}Legacy Binary Word (.doc) Not Supported`;
    case "DOCM_UNSUPPORTED_FILE_TYPE":
      return `${prefix}Macro-Enabled Document (.docm) Rejected`;
    case "OFFICE_FORMAT_NOT_DOCX":
      return `${prefix}Unsupported Office Document Format`;
    case "EXTENSION_CONTENT_MISMATCH":
      return `${prefix}Filename Extension Mismatch`;
    case "EMPTY_FILE":
      return `${prefix}Empty File Uploaded`;
    case "FILE_TOO_LARGE":
      return `${prefix}File Exceeds 10 MB Limit`;
    case "MALFORMED_DOCX":
      return `${prefix}Malformed or Corrupt DOCX`;
    case "DOCX_ENCRYPTED_PASSWORD_REQUIRED":
      return `${prefix}Encrypted DOCX Cannot Be Compared`;
    case "DOCX_RESOURCE_LIMIT_EXCEEDED":
    case "DOCX_XML_TOO_LARGE":
    case "DOCX_UNSAFE_ARCHIVE_PATH":
    case "DOCX_DUPLICATE_MEMBER":
    case "DOCX_UNSAFE_XML":
      return `${prefix}DOCX Security Guardrail Triggered`;
    default: {
      const common = getCommonHttpErrorHeading(code, statusCode);
      if (common) {
        return `${prefix}${common}`;
      }
      return statusCode
        ? `${prefix}DOCX Comparison Failed (HTTP ${statusCode})`
        : "Backend Connection Error";
    }
  }
}

export function formatDocxCompareValue(value: unknown): string {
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
    return value.length === 0
      ? "[]"
      : value.map(formatDocxCompareValue).join(", ");
  }
  try {
    return JSON.stringify(value);
  } catch {
    return String(value);
  }
}

export function formatDocxDiffEntryLabel(entry: DocxMetadataDiffEntry): string {
  return entry.occurrence > 1
    ? `${entry.qualified_name} (#${entry.occurrence})`
    : entry.qualified_name;
}

export function filterDocxMetadataDiffEntries(
  entries: DocxMetadataDiffEntry[],
  options: {
    group?: string;
    classification?: "all" | DocxMetadataClassification;
    query?: string;
  }
): DocxMetadataDiffEntry[] {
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
      formatDocxDiffEntryLabel(entry).toLowerCase().includes(query) ||
      formatDocxCompareValue(entry.value_a).toLowerCase().includes(query) ||
      formatDocxCompareValue(entry.value_b).toLowerCase().includes(query)
    );
  });
}

export function buildDocxComparisonExportFilename(
  filenameA: string,
  filenameB: string
): string {
  return `${sanitizeStem(filenameA)}_vs_${sanitizeStem(filenameB)}_docx_comparison.json`;
}
