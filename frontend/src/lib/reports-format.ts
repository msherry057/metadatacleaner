import type {
  AnyReportModuleId,
  DocxReportModuleId,
  DocxReportType,
  ImageReportType,
  PdfReportModuleId,
  PdfReportType,
  ReportExportRequest,
  ReportFormat,
  ReportModuleId,
  ReportModuleStatus,
  ReportType,
  WorkspaceAllReportResults,
  WorkspaceDocxReportResults,
  WorkspacePdfReportResults,
  WorkspaceReportResults,
} from "./reports-types";

export const REPORT_MODULE_ORDER: readonly ReportModuleId[] = [
  "inspection",
  "cleaning",
  "comparison",
  "provenance",
  "forensics",
] as const;

export const PDF_REPORT_MODULE_ORDER: readonly PdfReportModuleId[] = [
  "pdf_inspection",
  "pdf_cleaning",
  "pdf_comparison",
  "pdf_forensics",
] as const;

export const DOCX_REPORT_MODULE_ORDER: readonly DocxReportModuleId[] = [
  "docx_inspection",
  "docx_cleaning",
  "docx_comparison",
  "docx_forensics",
] as const;

export const IMAGE_REPORT_TYPES: readonly ImageReportType[] = [
  "combined",
  "inspection",
  "cleaning",
  "comparison",
  "provenance",
  "forensics",
] as const;

export const PDF_REPORT_TYPES: readonly PdfReportType[] = [
  "pdf_combined",
  "pdf_inspection",
  "pdf_cleaning",
  "pdf_comparison",
  "pdf_forensics",
] as const;

export const DOCX_REPORT_TYPES: readonly DocxReportType[] = [
  "docx_combined",
  "docx_inspection",
  "docx_cleaning",
  "docx_comparison",
  "docx_forensics",
] as const;

export function isPdfReportType(
  reportType: ReportType
): reportType is PdfReportType {
  return (PDF_REPORT_TYPES as readonly string[]).includes(reportType);
}

export function isDocxReportType(
  reportType: ReportType
): reportType is DocxReportType {
  return (DOCX_REPORT_TYPES as readonly string[]).includes(reportType);
}

export const REPORT_TYPE_METADATA: Record<
  ReportType,
  {
    label: string;
    shortLabel: string;
    description: string;
  }
> = {
  combined: {
    label: "Combined Forensic Report",
    shortLabel: "Combined",
    description:
      "All executed modules bundled into one unified forensic export with module status tracking.",
  },
  inspection: {
    label: "Metadata Inspection Report",
    shortLabel: "Inspection",
    description:
      "File properties, privacy-category risk signals, and raw metadata groups.",
  },
  cleaning: {
    label: "Metadata Cleaning Report",
    shortLabel: "Cleaning",
    description:
      "Before/after byte sizes, SHA-256 verification, and stripped or preserved tag counts.",
  },
  comparison: {
    label: "Image Comparison Report",
    shortLabel: "Comparison",
    description:
      "Dual-file binary hashes, technical property deltas, and added/removed/changed tags.",
  },
  provenance: {
    label: "C2PA Provenance Report",
    shortLabel: "Provenance",
    description:
      "Manifest presence, signature status, trust status, signer identity, actions, and ingredients.",
  },
  forensics: {
    label: "Digital Forensics Report",
    shortLabel: "Forensics",
    description:
      "Container signature checks, JPEG segments or PNG chunk CRCs, anomalies, and findings.",
  },
  pdf_combined: {
    label: "Combined PDF Forensic Report",
    shortLabel: "Combined PDF",
    description:
      "All executed PDF modules bundled into one unified export with module status tracking.",
  },
  pdf_inspection: {
    label: "PDF Metadata Inspection Report",
    shortLabel: "PDF Inspection",
    description:
      "PDF Info dictionary, Catalog XMP, object metadata streams, encryption, and attachments.",
  },
  pdf_cleaning: {
    label: "PDF Metadata Cleaning Report",
    shortLabel: "PDF Cleaning",
    description:
      "Before/after PDF tag counts, non-incremental rebuild check, signature impact, and verification.",
  },
  pdf_comparison: {
    label: "PDF Comparison Report",
    shortLabel: "PDF Comparison",
    description:
      "Side-by-side PDF binary hashes, document property deltas, attachments, and metadata diffs.",
  },
  pdf_forensics: {
    label: "PDF Structural Forensics Report",
    shortLabel: "PDF Forensics",
    description:
      "Header/EOF offsets, xref/object topology, incremental updates, signatures, and action indicators.",
  },
  docx_combined: {
    label: "Combined DOCX Forensic Report",
    shortLabel: "Combined DOCX",
    description:
      "All executed DOCX modules bundled into one unified export with module status tracking.",
  },
  docx_inspection: {
    label: "DOCX Metadata Inspection Report",
    shortLabel: "DOCX Inspection",
    description:
      "Core/App/Custom properties, RSIDs, comments, tracked changes, external links, and signatures.",
  },
  docx_cleaning: {
    label: "DOCX Metadata Cleaning Report",
    shortLabel: "DOCX Cleaning",
    description:
      "Before/after DOCX identifying tag counts, text preservation check, signature impact, and options.",
  },
  docx_comparison: {
    label: "DOCX Comparison Report",
    shortLabel: "DOCX Comparison",
    description:
      "Side-by-side binary hashes, extracted text digests, document properties, and metadata diffs.",
  },
  docx_forensics: {
    label: "DOCX Structural Forensics Report",
    shortLabel: "DOCX Forensics",
    description:
      "ZIP bounds/CRCs, OPC topology, non-executing active-content indicators, and findings.",
  },
};

export const REPORT_FORMAT_METADATA: Record<
  ReportFormat,
  {
    label: string;
    mimeType: string;
    extension: string;
    description: string;
  }
> = {
  pdf: {
    label: "PDF Document",
    mimeType: "application/pdf",
    extension: "pdf",
    description:
      "Formatted forensic document with paginated tables, timestamps, and limitations.",
  },
  csv: {
    label: "CSV Spreadsheet",
    mimeType: "text/csv; charset=utf-8",
    extension: "csv",
    description:
      "UTF-8 CSV rows (with BOM and formula-safe escaping) across module sections.",
  },
  json: {
    label: "JSON Archive",
    mimeType: "application/json",
    extension: "json",
    description:
      "Complete losslessly serialized API payloads plus report generation metadata.",
  },
};

export function getModuleStatuses(
  results: WorkspaceReportResults
): ReportModuleStatus[] {
  return [
    {
      id: "inspection",
      label: "Metadata Inspector",
      route: "/inspector",
      available: Boolean(results.inspection),
      summary: results.inspection
        ? `${results.inspection.counts.total_tags} tags across ${results.inspection.counts.group_count} groups`
        : "No inspection result in current session.",
      primaryFilename: results.inspection?.file.filename ?? null,
      warningCount: results.inspection?.warnings.length ?? 0,
    },
    {
      id: "cleaning",
      label: "Metadata Cleaner",
      route: "/cleaner",
      available: Boolean(results.cleaning),
      summary: results.cleaning
        ? `${results.cleaning.cleaning_status.replace(/_/g, " ")} · ${results.cleaning.verification.original_identifying_tag_count} identifying -> ${results.cleaning.verification.cleaned_identifying_tag_count} remaining`
        : "No cleaning result in current session.",
      primaryFilename: results.cleaning?.original_filename ?? null,
      warningCount: results.cleaning?.warnings.length ?? 0,
    },
    {
      id: "comparison",
      label: "File Comparison",
      route: "/compare",
      available: Boolean(results.comparison),
      summary: results.comparison
        ? `${results.comparison.verdict.replace(/_/g, " ")} · ${results.comparison.summary.difference_count} tag differences`
        : "No comparison result in current session.",
      primaryFilename: results.comparison?.file_a.file.filename ?? null,
      warningCount:
        (results.comparison?.warnings.length ?? 0) +
        (results.comparison?.file_a.warnings.length ?? 0) +
        (results.comparison?.file_b.warnings.length ?? 0),
    },
    {
      id: "provenance",
      label: "C2PA Provenance",
      route: "/provenance",
      available: Boolean(results.provenance),
      summary: results.provenance
        ? `${results.provenance.verification_status.replace(/_/g, " ")} (${results.provenance.c2pa_present ? "C2PA present" : "No C2PA"})`
        : "No provenance inspection in current session.",
      primaryFilename: results.provenance?.file.filename ?? null,
      warningCount: results.provenance?.warnings.length ?? 0,
    },
    {
      id: "forensics",
      label: "Digital Forensics",
      route: "/forensics",
      available: Boolean(results.forensics),
      summary: results.forensics
        ? `${results.forensics.integrity.structural_status.replace(/_/g, " ")} · ${results.forensics.findings.length} findings`
        : "No forensics analysis in current session.",
      primaryFilename: results.forensics?.file.filename ?? null,
      warningCount: results.forensics?.warnings.length ?? 0,
    },
  ];
}

export function getPdfModuleStatuses(
  results: WorkspacePdfReportResults
): ReportModuleStatus<PdfReportModuleId>[] {
  return [
    {
      id: "pdf_inspection",
      label: "PDF Metadata Inspector",
      route: "/inspector",
      available: Boolean(results.pdf_inspection),
      summary: results.pdf_inspection
        ? `${results.pdf_inspection.counts.total_tags} tags · ${results.pdf_inspection.file.page_count ?? "-"} pages · ${results.pdf_inspection.embedded_files.count} attachments`
        : "No PDF inspection result in current session.",
      primaryFilename: results.pdf_inspection?.file.filename ?? null,
      warningCount:
        (results.pdf_inspection?.warnings.length ?? 0) +
        (results.pdf_inspection?.xmp.parse_warnings.length ?? 0),
    },
    {
      id: "pdf_cleaning",
      label: "PDF Metadata Cleaner",
      route: "/cleaner",
      available: Boolean(results.pdf_cleaning),
      summary: results.pdf_cleaning
        ? `${results.pdf_cleaning.cleaning_status.replace(/_/g, " ")} · ${results.pdf_cleaning.verification.original_identifying_tag_count} identifying -> ${results.pdf_cleaning.verification.cleaned_identifying_tag_count} remaining`
        : "No PDF cleaning result in current session.",
      primaryFilename: results.pdf_cleaning?.original_filename ?? null,
      warningCount: results.pdf_cleaning?.warnings.length ?? 0,
    },
    {
      id: "pdf_comparison",
      label: "PDF File Comparison",
      route: "/compare",
      available: Boolean(results.pdf_comparison),
      summary: results.pdf_comparison
        ? `${results.pdf_comparison.verdict.replace(/_/g, " ")} · ${results.pdf_comparison.summary.difference_count} tag differences`
        : "No PDF comparison result in current session.",
      primaryFilename: results.pdf_comparison?.file_a.file.filename ?? null,
      warningCount:
        (results.pdf_comparison?.warnings.length ?? 0) +
        (results.pdf_comparison?.file_a.warnings.length ?? 0) +
        (results.pdf_comparison?.file_b.warnings.length ?? 0),
    },
    {
      id: "pdf_forensics",
      label: "PDF Container Forensics",
      route: "/forensics",
      available: Boolean(results.pdf_forensics),
      summary: results.pdf_forensics
        ? `${results.pdf_forensics.structural_status.replace(/_/g, " ")} · ${results.pdf_forensics.findings.length} findings`
        : "No PDF forensics analysis in current session.",
      primaryFilename: results.pdf_forensics?.file.filename ?? null,
      warningCount: results.pdf_forensics?.warnings.length ?? 0,
    },
  ];
}

export function getDocxModuleStatuses(
  results: WorkspaceDocxReportResults
): ReportModuleStatus<DocxReportModuleId>[] {
  return [
    {
      id: "docx_inspection",
      label: "DOCX Metadata Inspector",
      route: "/inspector",
      available: Boolean(results.docx_inspection),
      summary: results.docx_inspection
        ? `${results.docx_inspection.counts.total_tags} tags · ${results.docx_inspection.file.entry_count} ZIP entries · ${results.docx_inspection.counts.external_relationships} external rels`
        : "No DOCX inspection result in current session.",
      primaryFilename: results.docx_inspection?.file.filename ?? null,
      warningCount: results.docx_inspection?.warnings.length ?? 0,
    },
    {
      id: "docx_cleaning",
      label: "DOCX Metadata Cleaner",
      route: "/cleaner",
      available: Boolean(results.docx_cleaning),
      summary: results.docx_cleaning
        ? `${results.docx_cleaning.cleaning_status.replace(/_/g, " ")} · ${results.docx_cleaning.verification.original_identifying_tag_count} identifying -> ${results.docx_cleaning.verification.cleaned_identifying_tag_count} remaining`
        : "No DOCX cleaning result in current session.",
      primaryFilename: results.docx_cleaning?.original_filename ?? null,
      warningCount: results.docx_cleaning?.warnings.length ?? 0,
    },
    {
      id: "docx_comparison",
      label: "DOCX File Comparison",
      route: "/compare",
      available: Boolean(results.docx_comparison),
      summary: results.docx_comparison
        ? `${results.docx_comparison.verdict.replace(/_/g, " ")} · ${results.docx_comparison.summary.difference_count} tag differences`
        : "No DOCX comparison result in current session.",
      primaryFilename: results.docx_comparison?.file_a.file.filename ?? null,
      warningCount:
        (results.docx_comparison?.warnings.length ?? 0) +
        (results.docx_comparison?.file_a.warnings.length ?? 0) +
        (results.docx_comparison?.file_b.warnings.length ?? 0),
    },
    {
      id: "docx_forensics",
      label: "DOCX Package Forensics",
      route: "/forensics",
      available: Boolean(results.docx_forensics),
      summary: results.docx_forensics
        ? `${results.docx_forensics.structural_status.replace(/_/g, " ")} · ${results.docx_forensics.findings.length} findings`
        : "No DOCX forensics analysis in current session.",
      primaryFilename: results.docx_forensics?.file.filename ?? null,
      warningCount: results.docx_forensics?.warnings.length ?? 0,
    },
  ];
}

export function getIncludedModules(
  reportType: ImageReportType,
  results: WorkspaceReportResults
): ReportModuleId[] {
  if (reportType === "combined") {
    return REPORT_MODULE_ORDER.filter((moduleId) => Boolean(results[moduleId]));
  }
  return results[reportType] ? [reportType] : [];
}

export function getIncludedAnyModules(
  reportType: ReportType,
  results: WorkspaceAllReportResults
): AnyReportModuleId[] {
  if (reportType === "docx_combined") {
    return DOCX_REPORT_MODULE_ORDER.filter((moduleId) => Boolean(results[moduleId]));
  }
  if (isDocxReportType(reportType)) {
    return results[reportType] ? [reportType] : [];
  }
  if (reportType === "pdf_combined") {
    return PDF_REPORT_MODULE_ORDER.filter((moduleId) => Boolean(results[moduleId]));
  }
  if (isPdfReportType(reportType)) {
    return results[reportType] ? [reportType] : [];
  }
  return getIncludedModules(reportType, results);
}

export function getUnexecutedModules(
  includedModules: ReportModuleId[]
): ReportModuleId[] {
  const included = new Set<ReportModuleId>(includedModules);
  return REPORT_MODULE_ORDER.filter((moduleId) => !included.has(moduleId));
}

export function getUnexecutedAnyModules(
  reportType: ReportType,
  includedModules: AnyReportModuleId[]
): AnyReportModuleId[] {
  const included = new Set<AnyReportModuleId>(includedModules);
  const order = isDocxReportType(reportType)
    ? DOCX_REPORT_MODULE_ORDER
    : isPdfReportType(reportType)
      ? PDF_REPORT_MODULE_ORDER
      : REPORT_MODULE_ORDER;
  return order.filter((moduleId) => !included.has(moduleId));
}

function normalizeAllReportResults(
  results: WorkspaceAllReportResults | WorkspaceReportResults
): WorkspaceAllReportResults {
  return {
    pdf_inspection: null,
    pdf_cleaning: null,
    pdf_comparison: null,
    pdf_forensics: null,
    docx_inspection: null,
    docx_cleaning: null,
    docx_comparison: null,
    docx_forensics: null,
    ...results,
  };
}

export function canExportReportType(
  reportType: ReportType,
  results: WorkspaceAllReportResults | WorkspaceReportResults
): boolean {
  return (
    getIncludedAnyModules(reportType, normalizeAllReportResults(results)).length >
    0
  );
}

export function getReportAvailabilityReason(
  reportType: ReportType,
  results: WorkspaceAllReportResults | WorkspaceReportResults
): string | null {
  if (canExportReportType(reportType, results)) {
    return null;
  }
  if (reportType === "combined") {
    return "Run at least one analysis module (Inspector, Cleaner, Compare, Provenance, or Forensics) before exporting a combined report.";
  }
  if (reportType === "pdf_combined") {
    return "Run at least one PDF analysis module (Inspector, Cleaner, Compare, or Forensics) before exporting a combined PDF report.";
  }
  if (reportType === "docx_combined") {
    return "Run at least one DOCX analysis module (Inspector, Cleaner, Compare, or Forensics) before exporting a combined DOCX report.";
  }
  return `No ${REPORT_TYPE_METADATA[reportType].shortLabel} result is available in the current session. Run that tool first to export an individual report.`;
}

export function resolveReportPrimaryIdentity(
  results: WorkspaceAllReportResults | WorkspaceReportResults,
  includedModules: AnyReportModuleId[],
  computedPrimarySha256?: string | null
): {
  filename: string;
  sha256: string | null;
} {
  const fullResults = normalizeAllReportResults(results);
  const includesDoc = includedModules.some(
    (m) => m.startsWith("pdf_") || m.startsWith("docx_")
  );

  const filename =
    (includedModules.includes("inspection") && fullResults.inspection?.file.filename) ||
    (includedModules.includes("cleaning") && fullResults.cleaning?.original_filename) ||
    (includedModules.includes("provenance") && fullResults.provenance?.file.filename) ||
    (includedModules.includes("forensics") && fullResults.forensics?.file.filename) ||
    (includedModules.includes("comparison") && fullResults.comparison?.file_a.file.filename) ||
    (includedModules.includes("pdf_inspection") && fullResults.pdf_inspection?.file.filename) ||
    (includedModules.includes("pdf_cleaning") && fullResults.pdf_cleaning?.original_filename) ||
    (includedModules.includes("pdf_forensics") && fullResults.pdf_forensics?.file.filename) ||
    (includedModules.includes("pdf_comparison") && fullResults.pdf_comparison?.file_a.file.filename) ||
    (includedModules.includes("docx_inspection") && fullResults.docx_inspection?.file.filename) ||
    (includedModules.includes("docx_cleaning") && fullResults.docx_cleaning?.original_filename) ||
    (includedModules.includes("docx_forensics") && fullResults.docx_forensics?.file.filename) ||
    (includedModules.includes("docx_comparison") && fullResults.docx_comparison?.file_a.file.filename) ||
    (includesDoc ? "document-analysis" : "image-analysis");

  const sha256FromModule =
    (includedModules.includes("cleaning") && fullResults.cleaning?.original_sha256) ||
    (includedModules.includes("provenance") && fullResults.provenance?.sha256) ||
    (includedModules.includes("forensics") && fullResults.forensics?.integrity.sha256) ||
    (includedModules.includes("comparison") && fullResults.comparison?.file_a.sha256) ||
    (includedModules.includes("pdf_inspection") && fullResults.pdf_inspection?.file.sha256) ||
    (includedModules.includes("pdf_cleaning") && fullResults.pdf_cleaning?.original_sha256) ||
    (includedModules.includes("pdf_forensics") && fullResults.pdf_forensics?.file.sha256) ||
    (includedModules.includes("pdf_comparison") && fullResults.pdf_comparison?.file_a.file.sha256) ||
    (includedModules.includes("docx_inspection") && fullResults.docx_inspection?.file.sha256) ||
    (includedModules.includes("docx_cleaning") && fullResults.docx_cleaning?.original_sha256) ||
    (includedModules.includes("docx_forensics") && fullResults.docx_forensics?.file.sha256) ||
    (includedModules.includes("docx_comparison") && fullResults.docx_comparison?.file_a.file.sha256) ||
    null;

  const trimmedComputed = computedPrimarySha256?.trim().toLowerCase() || null;
  const sha256 = sha256FromModule ?? trimmedComputed;

  return { filename, sha256 };
}

export function buildReportExportPayload(
  reportType: ReportType,
  format: ReportFormat,
  results: WorkspaceAllReportResults | WorkspaceReportResults,
  computedPrimarySha256?: string | null
): ReportExportRequest {
  const fullResults = normalizeAllReportResults(results);
  const included = getIncludedAnyModules(reportType, fullResults);
  const { sha256 } = resolveReportPrimaryIdentity(
    fullResults,
    included,
    computedPrimarySha256
  );

  const payload: ReportExportRequest = {
    report_type: reportType,
    format,
  };

  if (sha256 && /^[0-9a-fA-F]{64}$/.test(sha256)) {
    payload.primary_file_sha256 = sha256.toLowerCase();
  }

  for (const moduleId of included) {
    if (moduleId === "inspection" && fullResults.inspection) {
      payload.inspection = fullResults.inspection;
    } else if (moduleId === "cleaning" && fullResults.cleaning) {
      payload.cleaning = fullResults.cleaning;
    } else if (moduleId === "comparison" && fullResults.comparison) {
      payload.comparison = fullResults.comparison;
    } else if (moduleId === "provenance" && fullResults.provenance) {
      payload.provenance = fullResults.provenance;
    } else if (moduleId === "forensics" && fullResults.forensics) {
      payload.forensics = fullResults.forensics;
    } else if (moduleId === "pdf_inspection" && fullResults.pdf_inspection) {
      payload.pdf_inspection = fullResults.pdf_inspection;
    } else if (moduleId === "pdf_cleaning" && fullResults.pdf_cleaning) {
      payload.pdf_cleaning = fullResults.pdf_cleaning;
    } else if (moduleId === "pdf_comparison" && fullResults.pdf_comparison) {
      payload.pdf_comparison = fullResults.pdf_comparison;
    } else if (moduleId === "pdf_forensics" && fullResults.pdf_forensics) {
      payload.pdf_forensics = fullResults.pdf_forensics;
    } else if (moduleId === "docx_inspection" && fullResults.docx_inspection) {
      payload.docx_inspection = fullResults.docx_inspection;
    } else if (moduleId === "docx_cleaning" && fullResults.docx_cleaning) {
      payload.docx_cleaning = fullResults.docx_cleaning;
    } else if (moduleId === "docx_comparison" && fullResults.docx_comparison) {
      payload.docx_comparison = fullResults.docx_comparison;
    } else if (moduleId === "docx_forensics" && fullResults.docx_forensics) {
      payload.docx_forensics = fullResults.docx_forensics;
    }
  }

  return payload;
}

export function buildClientReportFilename(
  primaryFilename: string,
  reportType: ReportType,
  format: ReportFormat
): string {
  const dotIndex = primaryFilename.lastIndexOf(".");
  const rawStem = dotIndex > 0 ? primaryFilename.slice(0, dotIndex) : primaryFilename;
  const safeStem =
    rawStem
      .replace(/[^A-Za-z0-9._-]+/g, "_")
      .replace(/^[._-]+|[._-]+$/g, "")
      .slice(0, 64) || "report";

  return `${safeStem}_${reportType}_report.${format}`;
}

export function parseContentDispositionFilename(
  headerValue: string | null
): string | null {
  if (!headerValue) {
    return null;
  }
  const utf8Match = headerValue.match(/filename\*\s*=\s*UTF-8''([^;]+)/i);
  if (utf8Match?.[1]) {
    try {
      return decodeURIComponent(utf8Match[1].trim().replace(/^"|"$/g, ""));
    } catch {
      return utf8Match[1].trim().replace(/^"|"$/g, "");
    }
  }
  const plainMatch = headerValue.match(/filename\s*=\s*"([^"]+)"|filename\s*=\s*([^;\s]+)/i);
  const raw = plainMatch?.[1] ?? plainMatch?.[2];
  return raw ? raw.trim() : null;
}

export function extractPrimaryInspectionContextMismatch(
  results: WorkspaceReportResults
): boolean {
  const filenames = new Set<string>();
  if (results.inspection?.file.filename) {
    filenames.add(results.inspection.file.filename);
  }
  if (results.cleaning?.original_filename) {
    filenames.add(results.cleaning.original_filename);
  }
  if (results.provenance?.file.filename) {
    filenames.add(results.provenance.file.filename);
  }
  if (results.forensics?.file.filename) {
    filenames.add(results.forensics.file.filename);
  }
  return filenames.size > 1;
}

export function extractPdfContextMismatch(
  results: WorkspacePdfReportResults
): boolean {
  const filenames = new Set<string>();
  if (results.pdf_inspection?.file.filename) {
    filenames.add(results.pdf_inspection.file.filename);
  }
  if (results.pdf_cleaning?.original_filename) {
    filenames.add(results.pdf_cleaning.original_filename);
  }
  if (results.pdf_forensics?.file.filename) {
    filenames.add(results.pdf_forensics.file.filename);
  }
  return filenames.size > 1;
}

export function extractDocxContextMismatch(
  results: WorkspaceDocxReportResults
): boolean {
  const filenames = new Set<string>();
  if (results.docx_inspection?.file.filename) {
    filenames.add(results.docx_inspection.file.filename);
  }
  if (results.docx_cleaning?.original_filename) {
    filenames.add(results.docx_cleaning.original_filename);
  }
  if (results.docx_forensics?.file.filename) {
    filenames.add(results.docx_forensics.file.filename);
  }
  return filenames.size > 1;
}

export function formatBytesCompact(bytes: number | null | undefined): string {
  if (typeof bytes !== "number" || !Number.isFinite(bytes) || bytes < 0) {
    return "-";
  }
  if (bytes < 1024) {
    return `${bytes} B`;
  }
  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toFixed(1)} KB`;
  }
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}
