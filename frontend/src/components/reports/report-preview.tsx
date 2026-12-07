"use client";

import { StatusBadge } from "@/components/ui/status-badge";
import { CopyButton } from "@/components/ui/copy-button";
import {
  extractDocxContextMismatch,
  extractPdfContextMismatch,
  extractPrimaryInspectionContextMismatch,
  formatBytesCompact,
  REPORT_FORMAT_METADATA,
  REPORT_TYPE_METADATA,
  resolveReportPrimaryIdentity,
} from "@/lib/reports-format";
import type {
  AnyReportModuleId,
  ReportFormat,
  ReportType,
  WorkspaceAllReportResults,
} from "@/lib/reports-types";

interface ReportPreviewProps {
  reportType: ReportType;
  format: ReportFormat;
  results: WorkspaceAllReportResults;
  includedModules: AnyReportModuleId[];
  unexecutedModules: AnyReportModuleId[];
  computedPrimarySha256: string | null;
  sha256SourceLabel: string | null;
}

const MODULE_LABELS: Record<AnyReportModuleId, string> = {
  inspection: "Metadata Inspection",
  cleaning: "Metadata Cleaning",
  comparison: "Image Comparison",
  provenance: "C2PA Provenance",
  forensics: "Digital Forensics",
  pdf_inspection: "PDF Metadata Inspection",
  pdf_cleaning: "PDF Metadata Cleaning",
  pdf_comparison: "PDF Comparison",
  pdf_forensics: "PDF Container Forensics",
  docx_inspection: "DOCX Metadata Inspection",
  docx_cleaning: "DOCX Metadata Cleaning",
  docx_comparison: "DOCX Comparison",
  docx_forensics: "DOCX Structural Forensics",
};

export function ReportPreview({
  reportType,
  format,
  results,
  includedModules,
  computedPrimarySha256,
  sha256SourceLabel,
}: ReportPreviewProps) {
  const { filename, sha256 } = resolveReportPrimaryIdentity(
    results,
    includedModules,
    computedPrimarySha256
  );

  const hasMixedFilenames =
    (reportType === "combined" &&
      extractPrimaryInspectionContextMismatch(results)) ||
    (reportType === "pdf_combined" && extractPdfContextMismatch(results)) ||
    (reportType === "docx_combined" && extractDocxContextMismatch(results));

  const inspectionWarnings = results.inspection?.warnings ?? [];
  const cleaningWarnings = results.cleaning?.warnings ?? [];
  const comparisonWarnings = [
    ...(results.comparison?.warnings ?? []),
    ...(results.comparison?.file_a.warnings ?? []),
    ...(results.comparison?.file_b.warnings ?? []),
  ];
  const provenanceWarnings = results.provenance?.warnings ?? [];
  const forensicsWarnings = results.forensics?.warnings ?? [];

  const pdfInspectionWarnings = [
    ...(results.pdf_inspection?.warnings ?? []),
    ...(results.pdf_inspection?.xmp.parse_warnings ?? []),
  ];
  const pdfCleaningWarnings = results.pdf_cleaning?.warnings ?? [];
  const pdfComparisonWarnings = [
    ...(results.pdf_comparison?.warnings ?? []),
    ...(results.pdf_comparison?.file_a.warnings ?? []),
    ...(results.pdf_comparison?.file_b.warnings ?? []),
  ];
  const pdfForensicsWarnings = results.pdf_forensics?.warnings ?? [];

  const docxInspectionWarnings = results.docx_inspection?.warnings ?? [];
  const docxCleaningWarnings = results.docx_cleaning?.warnings ?? [];
  const docxComparisonWarnings = [
    ...(results.docx_comparison?.warnings ?? []),
    ...(results.docx_comparison?.file_a.warnings ?? []),
    ...(results.docx_comparison?.file_b.warnings ?? []),
  ];
  const docxForensicsWarnings = results.docx_forensics?.warnings ?? [];

  const collectedWarnings: string[] = [];
  if (includedModules.includes("inspection")) {
    collectedWarnings.push(...inspectionWarnings);
  }
  if (includedModules.includes("cleaning")) {
    collectedWarnings.push(...cleaningWarnings);
  }
  if (includedModules.includes("comparison")) {
    collectedWarnings.push(...comparisonWarnings);
  }
  if (includedModules.includes("provenance")) {
    collectedWarnings.push(...provenanceWarnings);
  }
  if (includedModules.includes("forensics")) {
    collectedWarnings.push(...forensicsWarnings);
  }
  if (includedModules.includes("pdf_inspection")) {
    collectedWarnings.push(...pdfInspectionWarnings);
  }
  if (includedModules.includes("pdf_cleaning")) {
    collectedWarnings.push(...pdfCleaningWarnings);
  }
  if (includedModules.includes("pdf_comparison")) {
    collectedWarnings.push(...pdfComparisonWarnings);
  }
  if (includedModules.includes("pdf_forensics")) {
    collectedWarnings.push(...pdfForensicsWarnings);
  }
  if (includedModules.includes("docx_inspection")) {
    collectedWarnings.push(...docxInspectionWarnings);
  }
  if (includedModules.includes("docx_cleaning")) {
    collectedWarnings.push(...docxCleaningWarnings);
  }
  if (includedModules.includes("docx_comparison")) {
    collectedWarnings.push(...docxComparisonWarnings);
  }
  if (includedModules.includes("docx_forensics")) {
    collectedWarnings.push(...docxForensicsWarnings);
  }

  return (
    <section
      aria-labelledby="report-preview-heading"
      className="border-t border-[var(--mrl-border-strong)] pt-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 pb-4">
        <h2
          id="report-preview-heading"
          className="text-sm font-semibold text-[var(--mrl-ink)]"
        >
          Report Summary
        </h2>
        <div className="flex items-center gap-2">
          <StatusBadge
            variant="available"
            label={REPORT_TYPE_METADATA[reportType].shortLabel}
          />
          <StatusBadge
            variant="planned"
            label={REPORT_FORMAT_METADATA[format].extension.toUpperCase()}
          />
        </div>
      </div>

      <div className="space-y-5">
        {hasMixedFilenames && (
          <div
            role="note"
            className="rounded-[10px] border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-3.5 py-2.5 text-xs text-[var(--mrl-ink)]"
          >
            Included modules belong to different source filenames.
          </div>
        )}

        <dl className="grid gap-4 border-y border-[var(--mrl-border)] py-4 sm:grid-cols-2">
          <div className="min-w-0">
            <dt className="mrl-section-kicker">Primary File</dt>
            <dd className="mt-1 truncate font-mono text-sm font-medium text-[var(--mrl-ink)]">
              {includedModules.length > 0 ? filename : "None"}
            </dd>
          </div>
          <div className="min-w-0">
            <div className="flex items-center justify-between gap-2">
              <dt className="mrl-section-kicker">Primary SHA-256</dt>
              {sha256 && <CopyButton value={sha256} label="Copy SHA-256" />}
            </div>
            {sha256 ? (
              <dd className="mt-1 break-all font-mono text-xs leading-5 text-[var(--mrl-ink)]">
                {sha256}
                {sha256SourceLabel ? (
                  <span className="ml-1.5 font-sans text-[11px] text-[var(--mrl-ink-secondary)]">
                    ({sha256SourceLabel})
                  </span>
                ) : null}
              </dd>
            ) : (
              <dd className="mt-1 text-xs text-[var(--mrl-ink-secondary)]">-</dd>
            )}
          </div>
        </dl>

        {includedModules.length > 0 && (
          <div className="divide-y divide-[var(--mrl-border)] border-b border-[var(--mrl-border)]">
            {includedModules.map((moduleId) => (
              <div key={moduleId} className="flex items-center justify-between py-2.5 text-sm">
                <span className="font-medium text-[var(--mrl-ink)]">
                  {MODULE_LABELS[moduleId]}
                </span>
                <StatusBadge variant="connected" label="Ready" />
              </div>
            ))}
          </div>
        )}

        {includedModules.length > 0 ? (
          <div className="divide-y divide-[var(--mrl-border)]">
            {includedModules.includes("inspection") && results.inspection && (
              <div className="py-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-sm font-medium text-[var(--mrl-ink)]">
                    Metadata Inspection
                  </span>
                  <span className="font-mono text-xs text-[var(--mrl-ink-secondary)]">
                    {results.inspection.file.detected_format ?? results.inspection.file.mime_type}{" "}
                    · {formatBytesCompact(results.inspection.file.size_bytes)}
                  </span>
                </div>
                <p className="mt-1 text-xs text-[var(--mrl-ink-secondary)]">
                  {results.inspection.counts.total_tags} tags across{" "}
                  {results.inspection.counts.group_count} groups
                </p>
              </div>
            )}

            {includedModules.includes("cleaning") && results.cleaning && (
              <div className="py-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-sm font-medium text-[var(--mrl-ink)]">
                    Metadata Cleaning
                  </span>
                  <span className="font-mono text-xs text-[var(--mrl-ink-secondary)]">
                    {results.cleaning.cleaning_status}
                  </span>
                </div>
                <p className="mt-1 text-xs text-[var(--mrl-ink-secondary)]">
                  {formatBytesCompact(results.cleaning.original_size_bytes)} -&gt;{" "}
                  {formatBytesCompact(results.cleaning.cleaned_size_bytes)} ·{" "}
                  {results.cleaning.verification.original_identifying_tag_count} -&gt;{" "}
                  {results.cleaning.verification.cleaned_identifying_tag_count}{" "}
                  identifying tags
                </p>
              </div>
            )}

            {includedModules.includes("comparison") && results.comparison && (
              <div className="py-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-sm font-medium text-[var(--mrl-ink)]">
                    Image Comparison
                  </span>
                  <span className="font-mono text-xs text-[var(--mrl-ink-secondary)]">
                    {results.comparison.binary.sha256_match
                      ? "SHA-256 Match"
                      : "SHA-256 Different"}
                  </span>
                </div>
                <p className="mt-1 text-xs text-[var(--mrl-ink-secondary)]">
                  {results.comparison.file_a.file.filename} vs{" "}
                  {results.comparison.file_b.file.filename} ·{" "}
                  {results.comparison.summary.difference_count} differences
                </p>
              </div>
            )}

            {includedModules.includes("provenance") && results.provenance && (
              <div className="py-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-sm font-medium text-[var(--mrl-ink)]">
                    C2PA Provenance
                  </span>
                  <span className="font-mono text-xs text-[var(--mrl-ink-secondary)]">
                    {results.provenance.verification_status}
                  </span>
                </div>
                <p className="mt-1 text-xs text-[var(--mrl-ink-secondary)]">
                  {results.provenance.verdict_summary}
                </p>
              </div>
            )}

            {includedModules.includes("forensics") && results.forensics && (
              <div className="py-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-sm font-medium text-[var(--mrl-ink)]">
                    Digital Forensics
                  </span>
                  <span className="font-mono text-xs text-[var(--mrl-ink-secondary)]">
                    {results.forensics.integrity.structural_status}
                  </span>
                </div>
                <p className="mt-1 text-xs text-[var(--mrl-ink-secondary)]">
                  {results.forensics.file.detected_format} ·{" "}
                  {results.forensics.findings.length} finding(s)
                </p>
              </div>
            )}

            {includedModules.includes("pdf_inspection") && results.pdf_inspection && (
              <div className="py-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-sm font-medium text-[var(--mrl-ink)]">
                    PDF Metadata Inspection
                  </span>
                  <span className="font-mono text-xs text-[var(--mrl-ink-secondary)]">
                    PDF {results.pdf_inspection.file.pdf_version ?? "-"} ·{" "}
                    {results.pdf_inspection.file.page_count ?? "-"} pages
                  </span>
                </div>
                <p className="mt-1 text-xs text-[var(--mrl-ink-secondary)]">
                  {results.pdf_inspection.counts.total_tags} tags (
                  {results.pdf_inspection.counts.identifying_tags} identifying)
                </p>
              </div>
            )}

            {includedModules.includes("pdf_cleaning") && results.pdf_cleaning && (
              <div className="py-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-sm font-medium text-[var(--mrl-ink)]">
                    PDF Metadata Cleaning
                  </span>
                  <span className="font-mono text-xs text-[var(--mrl-ink-secondary)]">
                    {results.pdf_cleaning.cleaning_status}
                  </span>
                </div>
                <p className="mt-1 text-xs text-[var(--mrl-ink-secondary)]">
                  {formatBytesCompact(results.pdf_cleaning.original_size_bytes)} -&gt;{" "}
                  {formatBytesCompact(results.pdf_cleaning.cleaned_size_bytes)} ·{" "}
                  {results.pdf_cleaning.verification.original_identifying_tag_count} -&gt;{" "}
                  {results.pdf_cleaning.verification.cleaned_identifying_tag_count}{" "}
                  identifying
                </p>
              </div>
            )}

            {includedModules.includes("pdf_comparison") && results.pdf_comparison && (
              <div className="py-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-sm font-medium text-[var(--mrl-ink)]">
                    PDF Comparison
                  </span>
                  <span className="font-mono text-xs text-[var(--mrl-ink-secondary)]">
                    {results.pdf_comparison.binary.sha256_match
                      ? "SHA-256 Match"
                      : "SHA-256 Different"}
                  </span>
                </div>
                <p className="mt-1 text-xs text-[var(--mrl-ink-secondary)]">
                  {results.pdf_comparison.file_a.file.filename} vs{" "}
                  {results.pdf_comparison.file_b.file.filename} ·{" "}
                  {results.pdf_comparison.summary.difference_count} differences
                </p>
              </div>
            )}

            {includedModules.includes("pdf_forensics") && results.pdf_forensics && (
              <div className="py-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-sm font-medium text-[var(--mrl-ink)]">
                    PDF Structural Forensics
                  </span>
                  <span className="font-mono text-xs text-[var(--mrl-ink-secondary)]">
                    {results.pdf_forensics.structural_status}
                  </span>
                </div>
                <p className="mt-1 text-xs text-[var(--mrl-ink-secondary)]">
                  Header v{results.pdf_forensics.signature_analysis.header_version ?? "-"} ·{" "}
                  {results.pdf_forensics.findings.length} finding(s)
                </p>
              </div>
            )}

            {includedModules.includes("docx_inspection") && results.docx_inspection && (
              <div className="py-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-sm font-medium text-[var(--mrl-ink)]">
                    DOCX Metadata Inspection
                  </span>
                  <span className="font-mono text-xs text-[var(--mrl-ink-secondary)]">
                    {results.docx_inspection.file.entry_count} ZIP entries
                  </span>
                </div>
                <p className="mt-1 text-xs text-[var(--mrl-ink-secondary)]">
                  {results.docx_inspection.counts.total_tags} tags (
                  {results.docx_inspection.counts.identifying_tags} identifying)
                </p>
              </div>
            )}

            {includedModules.includes("docx_cleaning") && results.docx_cleaning && (
              <div className="py-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-sm font-medium text-[var(--mrl-ink)]">
                    DOCX Metadata Cleaning
                  </span>
                  <span className="font-mono text-xs text-[var(--mrl-ink-secondary)]">
                    {results.docx_cleaning.cleaning_status}
                  </span>
                </div>
                <p className="mt-1 text-xs text-[var(--mrl-ink-secondary)]">
                  {formatBytesCompact(results.docx_cleaning.original_size_bytes)} -&gt;{" "}
                  {formatBytesCompact(results.docx_cleaning.cleaned_size_bytes)} ·{" "}
                  {results.docx_cleaning.verification.original_identifying_tag_count} -&gt;{" "}
                  {results.docx_cleaning.verification.cleaned_identifying_tag_count}{" "}
                  identifying
                </p>
              </div>
            )}

            {includedModules.includes("docx_comparison") && results.docx_comparison && (
              <div className="py-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-sm font-medium text-[var(--mrl-ink)]">
                    DOCX Comparison
                  </span>
                  <span className="font-mono text-xs text-[var(--mrl-ink-secondary)]">
                    {results.docx_comparison.binary.sha256_match
                      ? "SHA-256 Match"
                      : "SHA-256 Different"}
                  </span>
                </div>
                <p className="mt-1 text-xs text-[var(--mrl-ink-secondary)]">
                  {results.docx_comparison.file_a.file.filename} vs{" "}
                  {results.docx_comparison.file_b.file.filename} ·{" "}
                  {results.docx_comparison.summary.difference_count} differences
                </p>
              </div>
            )}

            {includedModules.includes("docx_forensics") && results.docx_forensics && (
              <div className="py-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-sm font-medium text-[var(--mrl-ink)]">
                    DOCX Structural Forensics
                  </span>
                  <span className="font-mono text-xs text-[var(--mrl-ink-secondary)]">
                    {results.docx_forensics.structural_status}
                  </span>
                </div>
                <p className="mt-1 text-xs text-[var(--mrl-ink-secondary)]">
                  {results.docx_forensics.zip_structure.entry_count} ZIP entries ·{" "}
                  {results.docx_forensics.findings.length} finding(s)
                </p>
              </div>
            )}
          </div>
        ) : (
          <p className="text-sm text-[var(--mrl-ink-secondary)]">
            No completed analysis outputs for this selection yet.
          </p>
        )}

        {collectedWarnings.length > 0 && (
          <div className="border-t border-[var(--mrl-border)] pt-4">
            <p className="mrl-section-kicker">Warnings</p>
            <ul className="mt-2 list-disc space-y-1 pl-4 text-xs text-[var(--mrl-ink-secondary)]">
              {collectedWarnings.slice(0, 6).map((warning, index) => (
                <li key={`${index}-${warning.slice(0, 24)}`}>{warning}</li>
              ))}
              {collectedWarnings.length > 6 && (
                <li>
                  +{collectedWarnings.length - 6} more warnings included in the
                  full export.
                </li>
              )}
            </ul>
          </div>
        )}
      </div>
    </section>
  );
}
