"use client";

import Link from "next/link";
import {
  useEffect,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent,
} from "react";
import { resolveRovingIndex } from "@/lib/a11y-utils";
import {
  ApiClientError,
  exportReport,
  getCommonHttpErrorHeading,
  isCancelledApiError,
} from "@/lib/api-client";
import { useManagedBlobDownload } from "@/lib/blob-download";
import { isDocxFile, isPdfFile } from "@/lib/file-utils";
import {
  buildReportExportPayload,
  canExportReportType,
  DOCX_REPORT_TYPES,
  formatBytesCompact,
  getDocxModuleStatuses,
  getIncludedAnyModules,
  getModuleStatuses,
  getPdfModuleStatuses,
  getReportAvailabilityReason,
  getUnexecutedAnyModules,
  IMAGE_REPORT_TYPES,
  isDocxReportType,
  isPdfReportType,
  PDF_REPORT_TYPES,
  REPORT_FORMAT_METADATA,
  REPORT_TYPE_METADATA,
  resolveReportPrimaryIdentity,
} from "@/lib/reports-format";
import type {
  DocxReportType,
  ImageReportType,
  PdfReportType,
  ReportFormat,
  ReportScope,
  ReportType,
  WorkspaceAllReportResults,
} from "@/lib/reports-types";
import { ReportPreview } from "@/components/reports/report-preview";
import { AdobePdfIcon, DownloadIcon } from "@/components/ui/icons";
import { LoadingSkeleton } from "@/components/ui/loading-skeleton";
import { Spinner } from "@/components/ui/spinner";
import { useWorkspaceFile } from "@/components/workspace/workspace-file-context";

const REPORT_FORMATS: readonly ReportFormat[] = ["pdf", "csv", "json"] as const;
const REPORT_SCOPES: readonly ReportScope[] = ["image", "pdf", "docx"] as const;

interface ExportSuccessBanner {
  filename: string;
  sizeBytes: number;
  format: ReportFormat;
  reportType: ReportType;
  exportedAt: string;
}

interface ExportErrorBanner {
  message: string;
  code?: string;
  statusCode?: number;
}

function getExportErrorHeading(error: ExportErrorBanner): string {
  switch (error.code) {
    case "MISSING_REPORT_DATA":
      return "Missing Analysis Data";
    case "REPORT_TYPE_DATA_MISMATCH":
      return "Report Type Mismatch";
    case "REPORT_SHA256_MISMATCH":
      return "File Hash Mismatch";
    case "UNSUPPORTED_REPORT_FORMAT":
    case "UNSUPPORTED_REPORT_TYPE":
      return "Invalid Export Option";
    default: {
      const common = getCommonHttpErrorHeading(error.code, error.statusCode);
      if (common) {
        return common;
      }
      return error.statusCode
        ? `Export Failed (HTTP ${error.statusCode})`
        : "Export Request Error";
    }
  }
}

export function ReportsView() {
  const {
    stagedFile,
    stagedFileSha256,
    inspectionResult,
    cleanResult,
    provenanceResult,
    forensicsResult,
    compareResult,
    pdfInspectionResult,
    pdfCleanResult,
    pdfCompareResult,
    pdfForensicsResult,
    docxInspectionResult,
    docxCleanResult,
    docxCompareResult,
    docxForensicsResult,
  } = useWorkspaceFile();
  const { triggerDownload } = useManagedBlobDownload();

  const [scopeOverride, setScopeOverride] = useState<ReportScope | null>(null);
  const [imageReportType, setImageReportType] =
    useState<ImageReportType>("combined");
  const [pdfReportType, setPdfReportType] =
    useState<PdfReportType>("pdf_combined");
  const [docxReportType, setDocxReportType] =
    useState<DocxReportType>("docx_combined");
  const [format, setFormat] = useState<ReportFormat>("pdf");
  const [isExporting, setIsExporting] = useState(false);
  const [successBanner, setSuccessBanner] = useState<ExportSuccessBanner | null>(
    null
  );
  const [errorBanner, setErrorBanner] = useState<ExportErrorBanner | null>(null);
  const [cancelledNotice, setCancelledNotice] = useState<string | null>(null);

  const activeAbortRef = useRef<AbortController | null>(null);
  const isSubmittingRef = useRef(false);
  const scopeTabRefs = useRef<Array<HTMLButtonElement | null>>([]);
  const typeRadioRefs = useRef<Array<HTMLButtonElement | null>>([]);
  const formatRadioRefs = useRef<Array<HTMLButtonElement | null>>([]);

  useEffect(() => {
    return () => {
      activeAbortRef.current?.abort();
      activeAbortRef.current = null;
      isSubmittingRef.current = false;
    };
  }, []);

  const results: WorkspaceAllReportResults = useMemo(
    () => ({
      inspection: inspectionResult,
      cleaning: cleanResult,
      comparison: compareResult,
      provenance: provenanceResult,
      forensics: forensicsResult,
      pdf_inspection: pdfInspectionResult,
      pdf_cleaning: pdfCleanResult,
      pdf_comparison: pdfCompareResult,
      pdf_forensics: pdfForensicsResult,
      docx_inspection: docxInspectionResult,
      docx_cleaning: docxCleanResult,
      docx_comparison: docxCompareResult,
      docx_forensics: docxForensicsResult,
    }),
    [
      inspectionResult,
      cleanResult,
      compareResult,
      provenanceResult,
      forensicsResult,
      pdfInspectionResult,
      pdfCleanResult,
      pdfCompareResult,
      pdfForensicsResult,
      docxInspectionResult,
      docxCleanResult,
      docxCompareResult,
      docxForensicsResult,
    ]
  );

  const imageModuleStatuses = useMemo(
    () => getModuleStatuses(results),
    [results]
  );
  const pdfModuleStatuses = useMemo(
    () => getPdfModuleStatuses(results),
    [results]
  );
  const docxModuleStatuses = useMemo(
    () => getDocxModuleStatuses(results),
    [results]
  );

  const availableImageCount = imageModuleStatuses.filter(
    (m) => m.available
  ).length;
  const availablePdfCount = pdfModuleStatuses.filter((m) => m.available).length;
  const availableDocxCount = docxModuleStatuses.filter(
    (m) => m.available
  ).length;

  const defaultScope: ReportScope =
    availableDocxCount > 0 &&
    availableImageCount === 0 &&
    availablePdfCount === 0
      ? "docx"
      : availablePdfCount > 0 && availableImageCount === 0
        ? "pdf"
        : stagedFile &&
            isDocxFile(stagedFile) &&
            availableImageCount === 0 &&
            availablePdfCount === 0
          ? "docx"
          : stagedFile && isPdfFile(stagedFile) && availableImageCount === 0
            ? "pdf"
            : "image";
  const activeScope: ReportScope = scopeOverride ?? defaultScope;
  const reportType: ReportType =
    activeScope === "docx"
      ? docxReportType
      : activeScope === "pdf"
        ? pdfReportType
        : imageReportType;
  const visibleReportTypes =
    activeScope === "docx"
      ? DOCX_REPORT_TYPES
      : activeScope === "pdf"
        ? PDF_REPORT_TYPES
        : IMAGE_REPORT_TYPES;
  const moduleStatuses =
    activeScope === "docx"
      ? docxModuleStatuses
      : activeScope === "pdf"
        ? pdfModuleStatuses
        : imageModuleStatuses;

  const includedModules = useMemo(
    () => getIncludedAnyModules(reportType, results),
    [reportType, results]
  );
  const unexecutedModules = useMemo(
    () => getUnexecutedAnyModules(reportType, includedModules),
    [reportType, includedModules]
  );

  const existingBackendSha256 = useMemo(
    () =>
      resolveReportPrimaryIdentity(results, includedModules, null).sha256,
    [results, includedModules]
  );

  // Context already binds results.inspection strictly to active stagedFile by file identity.
  const effectiveComputedSha256 =
    !existingBackendSha256 &&
    includedModules.includes("inspection") &&
    results.inspection !== null
      ? stagedFileSha256
      : null;

  const sha256SourceLabel = existingBackendSha256
    ? "from module output"
    : effectiveComputedSha256
      ? "computed locally from staged file"
      : null;

  const canExport = canExportReportType(reportType, results);
  const availabilityReason = getReportAvailabilityReason(reportType, results);
  const availableModuleCount =
    activeScope === "docx"
      ? availableDocxCount
      : activeScope === "pdf"
        ? availablePdfCount
        : availableImageCount;
  const executedModules = moduleStatuses.filter((mod) => mod.available);

  const handleSelectScope = (nextScope: ReportScope) => {
    setScopeOverride(nextScope);
    setErrorBanner(null);
    setCancelledNotice(null);
  };

  const handleSelectReportType = (nextType: ReportType) => {
    if (isDocxReportType(nextType)) {
      setDocxReportType(nextType);
      setScopeOverride("docx");
    } else if (isPdfReportType(nextType)) {
      setPdfReportType(nextType);
      setScopeOverride("pdf");
    } else {
      setImageReportType(nextType);
      setScopeOverride("image");
    }
    setErrorBanner(null);
    setCancelledNotice(null);
  };

  const handleSelectFormat = (nextFormat: ReportFormat) => {
    setFormat(nextFormat);
    setErrorBanner(null);
    setCancelledNotice(null);
  };

  const handleCancelExport = () => {
    if (!isExporting) {
      return;
    }
    activeAbortRef.current?.abort();
    activeAbortRef.current = null;
    isSubmittingRef.current = false;
    setIsExporting(false);
    setCancelledNotice("Report generation request was cancelled.");
  };

  const handleScopeKeyDown = (
    event: KeyboardEvent<HTMLButtonElement>,
    index: number
  ) => {
    const nextIndex = resolveRovingIndex(
      event.key,
      index,
      REPORT_SCOPES.length
    );
    if (nextIndex === null) {
      return;
    }
    event.preventDefault();
    const nextScope = REPORT_SCOPES[nextIndex];
    handleSelectScope(nextScope);
    scopeTabRefs.current[nextIndex]?.focus();
  };

  const handleReportTypeKeyDown = (
    event: KeyboardEvent<HTMLButtonElement>,
    index: number
  ) => {
    const nextIndex = resolveRovingIndex(
      event.key,
      index,
      visibleReportTypes.length
    );
    if (nextIndex === null) {
      return;
    }
    event.preventDefault();
    handleSelectReportType(visibleReportTypes[nextIndex]);
    typeRadioRefs.current[nextIndex]?.focus();
  };

  const handleFormatKeyDown = (
    event: KeyboardEvent<HTMLButtonElement>,
    index: number
  ) => {
    const nextIndex = resolveRovingIndex(
      event.key,
      index,
      REPORT_FORMATS.length
    );
    if (nextIndex === null) {
      return;
    }
    event.preventDefault();
    handleSelectFormat(REPORT_FORMATS[nextIndex]);
    formatRadioRefs.current[nextIndex]?.focus();
  };

  const handleExport = async () => {
    if (!canExport || isExporting || isSubmittingRef.current) {
      return;
    }

    isSubmittingRef.current = true;
    activeAbortRef.current?.abort();
    const controller = new AbortController();
    activeAbortRef.current = controller;

    setIsExporting(true);
    setErrorBanner(null);
    setCancelledNotice(null);
    setSuccessBanner(null);

    try {
      const payload = buildReportExportPayload(
        reportType,
        format,
        results,
        effectiveComputedSha256
      );
      const exportResult = await exportReport(payload, controller.signal);

      if (controller.signal.aborted) {
        return;
      }

      triggerDownload(exportResult.blob, exportResult.filename);

      setSuccessBanner({
        filename: exportResult.filename,
        sizeBytes: exportResult.blob.size,
        format,
        reportType,
        exportedAt: new Date().toLocaleTimeString(),
      });
    } catch (error) {
      if (controller.signal.aborted || isCancelledApiError(error)) {
        return;
      }
      if (error instanceof ApiClientError) {
        setErrorBanner({
          message: error.message,
          code: error.code,
          statusCode: error.statusCode,
        });
      } else {
        setErrorBanner({
          message: "Unexpected error while generating the report export.",
        });
      }
    } finally {
      if (activeAbortRef.current === controller) {
        activeAbortRef.current = null;
        isSubmittingRef.current = false;
        setIsExporting(false);
      }
    }
  };

  return (
    <div className="mrl-animate-enter space-y-6">
      <section
        aria-labelledby="reports-page-heading"
        className="mrl-page-header flex flex-wrap items-end justify-between gap-4"
      >
        <div className="max-w-2xl">
          <p className="mrl-section-kicker">Audit Export</p>
          <h1
            id="reports-page-heading"
            className="mrl-display mt-1.5 text-3xl tracking-[-0.02em] text-[var(--mrl-ink)] sm:text-4xl"
          >
            Reports
          </h1>
        </div>

        <div
          role="tablist"
          aria-label="Report Analysis Domain"
          className="grid w-full grid-cols-3 rounded-[10px] border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] p-1 sm:inline-flex sm:w-auto"
        >
          <button
            ref={(el) => {
              scopeTabRefs.current[0] = el;
            }}
            type="button"
            role="tab"
            aria-selected={activeScope === "image"}
            tabIndex={activeScope === "image" ? 0 : -1}
            onClick={() => handleSelectScope("image")}
            onKeyDown={(e) => handleScopeKeyDown(e, 0)}
            className={`rounded-[7px] px-3 py-1.5 text-center text-xs font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)] ${
              activeScope === "image"
                ? "bg-[var(--mrl-solid-bg)] text-[var(--mrl-solid-text)]"
                : "text-[var(--mrl-ink-secondary)] hover:text-[var(--mrl-ink)]"
            }`}
          >
            Image{availableImageCount > 0 ? ` (${availableImageCount})` : ""}
          </button>
          <button
            ref={(el) => {
              scopeTabRefs.current[1] = el;
            }}
            type="button"
            role="tab"
            aria-selected={activeScope === "pdf"}
            tabIndex={activeScope === "pdf" ? 0 : -1}
            onClick={() => handleSelectScope("pdf")}
            onKeyDown={(e) => handleScopeKeyDown(e, 1)}
            className={`rounded-[7px] px-3 py-1.5 text-center text-xs font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)] ${
              activeScope === "pdf"
                ? "bg-[var(--mrl-solid-bg)] text-[var(--mrl-solid-text)]"
                : "text-[var(--mrl-ink-secondary)] hover:text-[var(--mrl-ink)]"
            }`}
          >
            PDF{availablePdfCount > 0 ? ` (${availablePdfCount})` : ""}
          </button>
          <button
            ref={(el) => {
              scopeTabRefs.current[2] = el;
            }}
            type="button"
            role="tab"
            aria-selected={activeScope === "docx"}
            tabIndex={activeScope === "docx" ? 0 : -1}
            onClick={() => handleSelectScope("docx")}
            onKeyDown={(e) => handleScopeKeyDown(e, 2)}
            className={`rounded-[7px] px-3 py-1.5 text-center text-xs font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)] ${
              activeScope === "docx"
                ? "bg-[var(--mrl-solid-bg)] text-[var(--mrl-solid-text)]"
                : "text-[var(--mrl-ink-secondary)] hover:text-[var(--mrl-ink)]"
            }`}
          >
            DOCX{availableDocxCount > 0 ? ` (${availableDocxCount})` : ""}
          </button>
        </div>
      </section>

      <div key={activeScope} className="mrl-panel-reveal grid gap-8 lg:grid-cols-12">
        <div className="min-w-0 space-y-6 lg:col-span-5">
          <section
            aria-labelledby="report-config-heading"
            className="space-y-6 border-t border-[var(--mrl-border-strong)] pt-5"
          >
            {executedModules.length > 0 ? (
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="mrl-section-kicker mr-1">Ready:</span>
                {executedModules.map((mod) => (
                  <Link
                    key={mod.id}
                    href={mod.route}
                    className="mrl-chip hover:border-[var(--mrl-accent)]"
                  >
                    {mod.label}
                  </Link>
                ))}
              </div>
            ) : (
              <div className="flex flex-wrap items-center gap-2 text-xs text-[var(--mrl-ink-secondary)]">
                <span>Run a workflow first:</span>
                <Link href="/inspector" className="font-medium text-[var(--mrl-accent)] hover:underline">
                  Inspector
                </Link>
                <span>·</span>
                <Link href="/cleaner" className="font-medium text-[var(--mrl-accent)] hover:underline">
                  Cleaner
                </Link>
                <span>·</span>
                <Link href="/compare" className="font-medium text-[var(--mrl-accent)] hover:underline">
                  Compare
                </Link>
                <span>·</span>
                <Link href="/forensics" className="font-medium text-[var(--mrl-accent)] hover:underline">
                  Forensics
                </Link>
              </div>
            )}

            <div className="space-y-2.5">
              <h2
                id="report-config-heading"
                className="text-sm font-semibold text-[var(--mrl-ink)]"
              >
                Report Scope
              </h2>
              <div
                role="radiogroup"
                aria-label="Report Type"
                className="flex flex-wrap gap-2"
              >
                {visibleReportTypes.map((typeOption, typeIndex) => {
                  const meta = REPORT_TYPE_METADATA[typeOption];
                  const eligible = canExportReportType(typeOption, results);
                  const selected = reportType === typeOption;
                  return (
                    <button
                      ref={(el) => {
                        typeRadioRefs.current[typeIndex] = el;
                      }}
                      key={typeOption}
                      type="button"
                      role="radio"
                      aria-checked={selected}
                      tabIndex={selected ? 0 : -1}
                      onClick={() => handleSelectReportType(typeOption)}
                      onKeyDown={(e) => handleReportTypeKeyDown(e, typeIndex)}
                      className={`inline-flex items-center gap-2 rounded-[10px] border px-3.5 py-2 text-xs font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)] ${
                        selected
                          ? "border-[var(--mrl-accent)] bg-[var(--mrl-accent-soft)] text-[var(--mrl-ink)]"
                          : "border-[var(--mrl-border)] bg-[var(--mrl-surface)] text-[var(--mrl-ink-secondary)] hover:border-[var(--mrl-border-strong)] hover:text-[var(--mrl-ink)]"
                      }`}
                    >
                      <span>{meta.shortLabel}</span>
                      {eligible && (
                        <span
                          aria-label="Ready"
                          className="h-1.5 w-1.5 rounded-full bg-[var(--mrl-accent)]"
                        />
                      )}
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="space-y-2.5">
              <p className="text-sm font-semibold text-[var(--mrl-ink)]">
                Format
              </p>
              <div
                role="radiogroup"
                aria-label="Export Format"
                className="grid grid-cols-3 gap-2.5"
              >
                {REPORT_FORMATS.map((fmtOption, fmtIndex) => {
                  const meta = REPORT_FORMAT_METADATA[fmtOption];
                  const selected = format === fmtOption;
                  const isPdfFmt = fmtOption === "pdf";
                  return (
                    <button
                      ref={(el) => {
                        formatRadioRefs.current[fmtIndex] = el;
                      }}
                      key={fmtOption}
                      type="button"
                      role="radio"
                      aria-checked={selected}
                      tabIndex={selected ? 0 : -1}
                      onClick={() => handleSelectFormat(fmtOption)}
                      onKeyDown={(e) => handleFormatKeyDown(e, fmtIndex)}
                      className={`flex items-center gap-2.5 rounded-[10px] border px-3.5 py-2.5 text-left transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)] ${
                        selected
                          ? isPdfFmt
                            ? "border-[#C41E1E] bg-[#C41E1E]/10 text-[var(--mrl-ink)]"
                            : "border-[var(--mrl-accent)] bg-[var(--mrl-accent-soft)] text-[var(--mrl-ink)]"
                          : "border-[var(--mrl-border)] bg-[var(--mrl-surface)] text-[var(--mrl-ink)] hover:border-[var(--mrl-border-strong)]"
                      }`}
                    >
                      {isPdfFmt && <AdobePdfIcon className="h-5 w-5 shrink-0" />}
                      <div className="min-w-0">
                        <span className="block font-mono text-xs font-semibold uppercase">
                          {meta.extension}
                        </span>
                        <span className="block truncate text-[11px] text-[var(--mrl-ink-secondary)]">
                          {isPdfFmt ? "Document" : meta.label}
                        </span>
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>

            {availabilityReason && availableModuleCount > 0 && (
              <p role="status" className="text-xs text-[var(--mrl-ink-secondary)]">
                {availabilityReason}
              </p>
            )}

            <div className="flex flex-wrap items-center gap-3 pt-1">
              <button
                type="button"
                onClick={handleExport}
                disabled={!canExport || isExporting}
                className={format === "pdf" ? "mrl-btn-pdf" : "mrl-btn-primary"}
              >
                {isExporting ? (
                  <>
                    <Spinner className="h-4 w-4 text-current" />
                    <span>
                      {format === "pdf"
                        ? "Creating PDF..."
                        : `Exporting ${format.toUpperCase()}...`}
                    </span>
                  </>
                ) : format === "pdf" ? (
                  <>
                    <AdobePdfIcon variant="inverted" className="h-5 w-5 shrink-0" />
                    <span>Create PDF Report</span>
                  </>
                ) : (
                  <>
                    <DownloadIcon className="h-4 w-4" />
                    <span>Export {format.toUpperCase()} Report</span>
                  </>
                )}
              </button>

              {isExporting && (
                <button
                  type="button"
                  onClick={handleCancelExport}
                  className="mrl-btn-secondary"
                >
                  Cancel
                </button>
              )}
            </div>

            {isExporting && (
              <div role="status" aria-live="polite" aria-busy="true">
                <LoadingSkeleton variant="reports" />
              </div>
            )}

            {cancelledNotice && (
              <div
                role="status"
                className="rounded-[10px] border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-3.5 py-2.5 text-xs text-[var(--mrl-ink)]"
              >
                {cancelledNotice}
              </div>
            )}

            {errorBanner && (
              <div
                role="alert"
                className="rounded-[10px] border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-3.5 py-3 text-xs text-[var(--mrl-ink)]"
              >
                <p className="font-semibold">
                  {getExportErrorHeading(errorBanner)}
                </p>
                <p className="mt-1 leading-5">{errorBanner.message}</p>
              </div>
            )}

            {successBanner && (
              <div
                role="status"
                className="rounded-[10px] border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-3.5 py-3 text-xs text-[var(--mrl-ink)]"
              >
                <p className="font-semibold">Report exported successfully</p>
                <p className="mt-1 break-all font-mono text-xs text-[var(--mrl-ink)]">
                  {successBanner.filename} ·{" "}
                  {formatBytesCompact(successBanner.sizeBytes)} ·{" "}
                  {successBanner.format.toUpperCase()} ({successBanner.exportedAt})
                </p>
              </div>
            )}
          </section>
        </div>

        <div className="lg:col-span-7">
          <ReportPreview
            reportType={reportType}
            format={format}
            results={results}
            includedModules={includedModules}
            unexecutedModules={unexecutedModules}
            computedPrimarySha256={effectiveComputedSha256}
            sha256SourceLabel={sha256SourceLabel}
          />
        </div>
      </div>
    </div>
  );
}
