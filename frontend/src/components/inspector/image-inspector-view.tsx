"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  ApiClientError,
  getCommonHttpErrorHeading,
  inspectDocx,
  inspectImage,
  inspectPdf,
  isCancelledApiError,
} from "@/lib/api-client";
import { useManagedBlobDownload } from "@/lib/blob-download";
import { formatFileSize, isDocxFile, isPdfFile } from "@/lib/file-utils";
import { getDocxInspectErrorHeading } from "@/lib/docx-format";
import { getPdfInspectErrorHeading } from "@/lib/pdf-format";
import type {
  GpsValidationStatus,
  ImageInspectionResponse,
} from "@/lib/inspect-types";
import { resolveRovingIndex } from "@/lib/a11y-utils";
import {
  buildInspectionExportFilename,
  buildOpenStreetMapUrl,
  extractCaptureTimestampSummary,
  extractKeyFindings,
  formatDmsCoordinate,
  formatResolution,
  formatValuePreview,
  interpretMetadataScope,
  partitionIccProfileEntries,
  type KeyFindingStatus,
} from "@/lib/metadata-format";
import { CopyButton } from "@/components/ui/copy-button";
import {
  ArrowRightIcon,
  CheckIcon,
  CleanerIcon,
  DownloadIcon,
} from "@/components/ui/icons";
import { LoadingSkeleton } from "@/components/ui/loading-skeleton";
import { Spinner } from "@/components/ui/spinner";
import { StatusBadge } from "@/components/ui/status-badge";
import { FileDropzone } from "@/components/workspace/file-dropzone";
import { useWorkspaceFile } from "@/components/workspace/workspace-file-context";
import {
  CategoryStatusBadge,
  MetadataField,
  MetadataSectionCard,
  STATUS_LEGEND_ITEMS,
} from "@/components/inspector/metadata-section-card";
import { DocxInspectionResults } from "@/components/inspector/docx-inspection-results";
import { PdfInspectionResults } from "@/components/inspector/pdf-inspection-results";
import { RawTagsTable } from "@/components/inspector/raw-tags-table";

interface InspectionErrorState {
  file: File;
  message: string;
  code?: string;
  statusCode?: number;
}

function getErrorHeading(error: InspectionErrorState): string {
  switch (error.code) {
    case "UNSUPPORTED_FILE_TYPE":
      return "Unsupported File Format";
    case "EXTENSION_CONTENT_MISMATCH":
      return "Filename Extension Mismatch";
    case "EMPTY_FILE":
      return "Empty File Uploaded";
    case "FILE_TOO_LARGE":
      return "File Exceeds 10 MB Limit";
    case "MALFORMED_IMAGE":
    case "UNREADABLE_IMAGE_METADATA":
      return "Invalid or Unreadable Image";
    case "EXIFTOOL_UNAVAILABLE":
    case "EXIFTOOL_TIMEOUT":
    case "EXIFTOOL_EXECUTION_ERROR":
      return "Metadata Processing Error";
    default: {
      const commonHeading = getCommonHttpErrorHeading(
        error.code,
        error.statusCode
      );
      if (commonHeading) {
        return commonHeading;
      }
      return error.statusCode
        ? `Inspection Request Failed (HTTP ${error.statusCode})`
        : "Backend Connection Error";
    }
  }
}

function getGpsBadge(status: GpsValidationStatus) {
  switch (status) {
    case "valid":
      return <StatusBadge variant="connected" label="Valid Coordinates" />;
    case "zero_placeholder":
      return <StatusBadge variant="checking" label="Zero Placeholder" />;
    case "invalid":
      return <StatusBadge variant="offline" label="Invalid Coordinates" />;
    default:
      return <StatusBadge variant="planned" label="Not Present" />;
  }
}

function getFindingBadgeVariant(status: KeyFindingStatus) {
  switch (status) {
    case "detected":
      return "available" as const;
    case "inconclusive":
      return "checking" as const;
    default:
      return "planned" as const;
  }
}

function prefersReducedMotion(): boolean {
  if (typeof window === "undefined" || !window.matchMedia) {
    return false;
  }
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

function scrollToElementId(id: string) {
  const el = document.getElementById(id);
  if (!el) {
    return;
  }
  el.scrollIntoView({
    behavior: prefersReducedMotion() ? "auto" : "smooth",
    block: "start",
  });
}

export function ImageInspectorView() {
  const {
    stagedFile,
    inspectionResult,
    setInspectionResult,
    pdfInspectionResult,
    setPdfInspectionResult,
    docxInspectionResult,
    setDocxInspectionResult,
  } = useWorkspaceFile();
  const [errorState, setErrorState] = useState<InspectionErrorState | null>(null);
  const [cancelledFile, setCancelledFile] = useState<File | null>(null);
  const [runTick, setRunTick] = useState(0);
  const activeAbortRef = useRef<AbortController | null>(null);

  const isDocx = stagedFile ? isDocxFile(stagedFile) : false;
  const isPdf = stagedFile ? !isDocx && isPdfFile(stagedFile) : false;
  const activeResult = isDocx
    ? docxInspectionResult
    : isPdf
      ? pdfInspectionResult
      : inspectionResult;
  const isCancelledForFile = Boolean(stagedFile && cancelledFile === stagedFile);
  const activeError =
    stagedFile && errorState?.file === stagedFile ? errorState : null;
  const isLoading = Boolean(
    stagedFile && !activeResult && !activeError && !isCancelledForFile
  );

  useEffect(() => {
    if (!stagedFile || activeResult || isCancelledForFile) {
      return;
    }

    const controller = new AbortController();
    activeAbortRef.current = controller;

    async function runInspection(
      targetFile: File,
      targetKind: "docx" | "pdf" | "image"
    ) {
      try {
        if (targetKind === "docx") {
          const docxResult = await inspectDocx(targetFile, controller.signal);
          if (!controller.signal.aborted) {
            setErrorState(null);
            setDocxInspectionResult(docxResult, targetFile);
          }
        } else if (targetKind === "pdf") {
          const pdfResult = await inspectPdf(targetFile, controller.signal);
          if (!controller.signal.aborted) {
            setErrorState(null);
            setPdfInspectionResult(pdfResult, targetFile);
          }
        } else {
          const imgResult = await inspectImage(targetFile, controller.signal);
          if (!controller.signal.aborted) {
            setErrorState(null);
            setInspectionResult(imgResult, targetFile);
          }
        }
      } catch (error) {
        if (controller.signal.aborted || isCancelledApiError(error)) {
          return;
        }
        if (error instanceof ApiClientError) {
          setErrorState({
            file: targetFile,
            message: error.message,
            code: error.code,
            statusCode: error.statusCode,
          });
        } else {
          setErrorState({
            file: targetFile,
            message:
              targetKind === "docx"
                ? "Unexpected error while inspecting the uploaded DOCX."
                : targetKind === "pdf"
                  ? "Unexpected error while inspecting the uploaded PDF."
                  : "Unexpected error while inspecting the uploaded image.",
          });
        }
      } finally {
        if (activeAbortRef.current === controller) {
          activeAbortRef.current = null;
        }
      }
    }

    const targetKind = isDocx ? "docx" : isPdf ? "pdf" : "image";
    void runInspection(stagedFile, targetKind);

    return () => {
      controller.abort();
      if (activeAbortRef.current === controller) {
        activeAbortRef.current = null;
      }
    };
  }, [
    stagedFile,
    isDocx,
    isPdf,
    activeResult,
    isCancelledForFile,
    runTick,
    setInspectionResult,
    setPdfInspectionResult,
    setDocxInspectionResult,
  ]);

  const handleReinspect = () => {
    if (!stagedFile) {
      return;
    }
    setCancelledFile(null);
    setErrorState(null);
    if (isDocx) {
      setDocxInspectionResult(null);
    } else if (isPdf) {
      setPdfInspectionResult(null);
    } else {
      setInspectionResult(null);
    }
    setRunTick((tick) => tick + 1);
  };

  const handleCancelInspection = () => {
    if (!stagedFile || !isLoading) {
      return;
    }
    activeAbortRef.current?.abort();
    activeAbortRef.current = null;
    setCancelledFile(stagedFile);
  };

  return (
    <div className="mrl-animate-enter space-y-6">
      <section className="mrl-page-header flex flex-wrap items-end justify-between gap-4">
        <div className="max-w-2xl">
          <p className="mrl-section-kicker">Read-Only Inspection</p>
          <h1 className="mrl-display mt-1.5 text-3xl tracking-[-0.02em] text-[var(--mrl-ink)] sm:text-4xl">
            Metadata Inspector
          </h1>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {stagedFile && isLoading && (
            <button
              type="button"
              onClick={handleCancelInspection}
              className="mrl-btn-danger"
            >
              Cancel Inspection
            </button>
          )}
          {stagedFile && !isLoading && (
            <button
              type="button"
              onClick={handleReinspect}
              className="mrl-btn-secondary"
            >
              {isCancelledForFile ? "Run Inspection" : "Re-inspect File"}
            </button>
          )}
          {stagedFile &&
            (inspectionResult || pdfInspectionResult || docxInspectionResult) &&
            !isLoading && (
              <Link href="/cleaner" className="mrl-btn-primary">
                <CleanerIcon className="h-3.5 w-3.5" />
                {isDocx
                  ? "Clean This DOCX"
                  : isPdf
                    ? "Clean This PDF"
                    : "Clean This Image"}
              </Link>
            )}
        </div>
      </section>

      <FileDropzone
        stepNumber="01"
        title="Source File"
        subtitle="Select an image, PDF, or DOCX file."
        showInspectorLink={false}
        isProcessing={isLoading}
        processingStatus={
          isLoading
            ? "processing"
            : activeError
              ? "error"
              : activeResult
                ? "success"
                : "idle"
        }
        processingLabel={
          isDocx
            ? "Inspecting DOCX metadata..."
            : isPdf
              ? "Inspecting PDF metadata..."
              : "Inspecting image metadata..."
        }
        processingError={activeError?.message ?? null}
        onRetry={handleReinspect}
        dropSummary="Maximum 10 MB per upload"
        accept=".jpg,.jpeg,.jpe,.png,.tif,.tiff,.webp,.heic,.heif,.hif,.pdf,.docx,image/*,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
      />

      {isLoading && stagedFile && (
        <section
          role="status"
          aria-live="polite"
          aria-busy="true"
          className="mrl-animate-enter mrl-panel border-[var(--mrl-ink)] bg-[var(--mrl-surface-subtle)] p-5"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2.5 text-[var(--mrl-ink)]">
              <Spinner className="h-4 w-4 text-[var(--mrl-ink)]" />
              <h2 className="text-sm font-medium">
                {isDocx
                  ? "Inspecting DOCX metadata..."
                  : isPdf
                    ? "Inspecting PDF metadata..."
                    : "Inspecting image metadata..."}
              </h2>
            </div>
            <div className="flex items-center gap-2">
              <span className="text-[11px] tabular-nums text-[var(--mrl-ink-secondary)]">
                {stagedFile.name} ({formatFileSize(stagedFile.size)})
              </span>
              <button
                type="button"
                onClick={handleCancelInspection}
                className="mrl-btn-danger min-h-7 px-2.5 py-0.5 text-xs"
              >
                Cancel
              </button>
            </div>
          </div>

          <LoadingSkeleton variant="inspector" className="mt-4" />
        </section>
      )}

      {isCancelledForFile && stagedFile && !isLoading && !activeResult && (
        <section
          role="status"
          className="rounded-sm border border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)] px-4 py-3 text-xs text-[var(--mrl-ink-secondary)]"
        >
          Inspection cancelled for <span>{stagedFile.name}</span>. Click{" "}
          <strong>Run Inspection</strong> above to retry.
        </section>
      )}

      {activeError && (
        <section
          role="alert"
          className="mrl-animate-enter rounded-sm border border-[var(--mrl-ink)] bg-[var(--mrl-surface-subtle)] p-5"
        >
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-sm font-medium text-[var(--mrl-ink)]">
                  {isDocx
                    ? getDocxInspectErrorHeading(
                        activeError.code,
                        activeError.statusCode
                      )
                    : isPdf
                      ? getPdfInspectErrorHeading(
                          activeError.code,
                          activeError.statusCode
                        )
                      : getErrorHeading(activeError)}
                </h2>
                {activeError.code && (
                  <span className="rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface)] px-1.5 py-0.5 font-mono text-[11px] text-[var(--mrl-ink)]">
                    {activeError.code}
                  </span>
                )}
              </div>
              <p className="mt-1.5 text-xs leading-5 text-[var(--mrl-ink)]">
                {activeError.message}
              </p>
            </div>

            <button
              type="button"
              onClick={handleReinspect}
              className="mrl-btn-danger shrink-0 border-[var(--mrl-ink)] text-[var(--mrl-ink)]"
            >
              Retry
            </button>
          </div>
        </section>
      )}

      {!isPdf && !isDocx && inspectionResult && (
        <InspectionResults
          result={inspectionResult}
          hasStagedFile={Boolean(stagedFile)}
        />
      )}

      {isPdf && pdfInspectionResult && (
        <PdfInspectionResults result={pdfInspectionResult} />
      )}

      {isDocx && docxInspectionResult && (
        <DocxInspectionResults result={docxInspectionResult} />
      )}
    </div>
  );
}

type InspectorViewMode = "organized" | "technical" | "raw";

const INSPECTOR_VIEW_MODES: readonly {
  id: InspectorViewMode;
  label: string;
}[] = [
  { id: "organized", label: "Organized Metadata" },
  { id: "technical", label: "Advanced Technical" },
  { id: "raw", label: "Raw Metadata" },
];

function InspectionResults({
  result,
  hasStagedFile,
}: {
  result: ImageInspectionResponse;
  hasStagedFile: boolean;
}) {
  const [viewMode, setViewMode] = useState<InspectorViewMode>("organized");
  const [hideEmptyCategories, setHideEmptyCategories] = useState(false);
  const [selectedRawGroup, setSelectedRawGroup] = useState<string>("ALL");
  const [showStatusLegend, setShowStatusLegend] = useState(false);
  const [showDetailedIcc, setShowDetailedIcc] = useState(false);
  const viewTabRefs = useRef<Array<HTMLButtonElement | null>>([]);
  const [exportStatus, setExportStatus] = useState<
    | { kind: "idle" }
    | { kind: "success"; filename: string }
    | { kind: "error"; message: string }
  >({ kind: "idle" });
  const exportTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const { triggerDownload } = useManagedBlobDownload();

  useEffect(() => {
    return () => {
      if (exportTimerRef.current) {
        clearTimeout(exportTimerRef.current);
      }
    };
  }, []);

  const {
    file,
    engine,
    categories,
    counts,
    warnings,
    unsupported_or_unreadable,
    advisory_warnings = [],
  } = result;
  const { exif, gps, iptc, xmp, technical, additional } = categories;

  const dimensions =
    file.width !== null && file.height !== null
      ? `${file.width} × ${file.height} px`
      : "Not reported";

  const formattedResolution = formatResolution(technical.resolution);
  const { summaryEntries: iccSummary, detailedEntries: iccDetailed } =
    partitionIccProfileEntries(technical.icc_profile);
  const xmpDocEntries = Object.entries(xmp.document_properties);
  const captureSummary = extractCaptureTimestampSummary(result);

  const hasConfirmedGps =
    gps.validation_status === "valid" &&
    gps.latitude !== null &&
    gps.longitude !== null;

  const interpretation = interpretMetadataScope(result);
  const keyFindings = extractKeyFindings(result);

  const hasWarnings =
    warnings.length > 0 ||
    unsupported_or_unreadable.length > 0 ||
    advisory_warnings.length > 0;

  const identifyingCount =
    counts.identifying_tags ??
    result.raw_tags.filter((t) => t.classification === "identifying").length;
  const technicalCount =
    counts.technical_tags ?? Math.max(0, counts.total_tags - identifyingCount);

  const handleViewTabKeyDown = (
    event: React.KeyboardEvent<HTMLButtonElement>,
    index: number
  ) => {
    const nextIndex = resolveRovingIndex(
      event.key,
      index,
      INSPECTOR_VIEW_MODES.length
    );
    if (nextIndex === null) return;
    event.preventDefault();
    const next = INSPECTOR_VIEW_MODES[nextIndex];
    setViewMode(next.id);
    viewTabRefs.current[nextIndex]?.focus();
  };

  const jumpToGroupInRawTags = (group: string) => {
    setSelectedRawGroup(group);
    setViewMode("raw");
    requestAnimationFrame(() => scrollToElementId("inspector-view-tabs"));
  };

  const handleExportJson = () => {
    if (exportTimerRef.current) {
      clearTimeout(exportTimerRef.current);
    }

    try {
      const jsonText = JSON.stringify(result, null, 2);
      const blob = new Blob([jsonText], {
        type: "application/json;charset=utf-8",
      });
      const filename = buildInspectionExportFilename(result.file.filename);
      triggerDownload(blob, filename);

      setExportStatus({ kind: "success", filename });
      exportTimerRef.current = setTimeout(() => {
        setExportStatus({ kind: "idle" });
      }, 3500);
    } catch {
      setExportStatus({
        kind: "error",
        message: "Unable to export the inspection JSON file in this browser.",
      });
    }
  };

  const isLimitedReadOnlyFormat =
    file.detected_format === "TIFF" || file.detected_format === "HEIC";

  const technicalGroupEntries = (
    ["File", "JFIF", "PNG", "RIFF", "Adobe", "Composite"] as const
  )
    .map((group) => ({
      group,
      tags: result.raw_tags.filter((tag) => tag.group === group),
    }))
    .filter((entry) => entry.tags.length > 0);

  const binaryInventory = result.raw_tags
    .map((tag) => ({ tag, parsed: formatValuePreview(tag.value).binaryInfo }))
    .filter((item) => item.parsed !== null);

  return (
    <div className="mrl-animate-enter space-y-6">
      {/* Compact Overview Card */}
      <section
        id="section-summary"
        aria-label="Inspection summary"
        className="mrl-panel scroll-mt-24 overflow-hidden"
      >
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)] px-5 py-3.5">
          <div>
            <div className="flex flex-wrap items-center gap-2.5">
              <h2 className="text-sm font-bold text-[var(--mrl-ink)]">
                Inspection Overview
              </h2>
              <StatusBadge
                variant={result.status === "ok" ? "connected" : "checking"}
                label={
                  result.status === "ok"
                    ? "Inspection Complete"
                    : "Completed With Warnings"
                }
                showDot
              />
              <span className="mrl-chip">
                {engine.name} {engine.version}
              </span>
            </div>
            <p className="mt-0.5 text-xs text-[var(--mrl-ink-secondary)]">
              Read-only image metadata extraction · {file.filename}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setShowStatusLegend((prev) => !prev)}
              aria-expanded={showStatusLegend}
              className="mrl-btn-secondary min-h-8 py-1 text-[11px]"
            >
              {showStatusLegend ? "Hide status guide" : "Status guide"}
            </button>

            <button
              type="button"
              onClick={handleExportJson}
              className="mrl-btn-secondary min-h-8 py-1 text-xs"
            >
              {exportStatus.kind === "success" ? (
                <>
                  <CheckIcon className="h-3.5 w-3.5 text-[var(--mrl-ink)]" />
                  <span className="text-[var(--mrl-ink)]">Exported JSON</span>
                </>
              ) : (
                <>
                  <DownloadIcon className="h-3.5 w-3.5 text-[var(--mrl-ink-secondary)]" />
                  <span>Export JSON</span>
                </>
              )}
            </button>

            {hasStagedFile && !isLimitedReadOnlyFormat && (
              <Link href="/cleaner" className="mrl-btn-primary min-h-8 py-1 text-xs">
                Clean This Image
                <ArrowRightIcon className="h-3.5 w-3.5" />
              </Link>
            )}
          </div>
        </div>

        {exportStatus.kind !== "idle" && (
          <div
            role="status"
            className={`border-b px-5 py-2 text-xs ${
              exportStatus.kind === "success"
                ? "border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] text-[var(--mrl-ink)]"
                : "border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] text-[var(--mrl-ink)]"
            }`}
          >
            {exportStatus.kind === "success" ? (
              <>
                Exported full inspection JSON as{" "}
                <span className="font-mono font-medium">
                  {exportStatus.filename}
                </span>
                .
              </>
            ) : (
              exportStatus.message
            )}
          </div>
        )}

        {showStatusLegend && (
          <div className="mrl-panel-reveal border-b border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/80 px-5 py-3.5">
            <p className="mrl-section-kicker">Category Status Definitions</p>
            <dl className="mt-2.5 grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
              {STATUS_LEGEND_ITEMS.map((item) => (
                <div
                  key={item.status}
                  className="flex items-start gap-2 rounded border border-[var(--mrl-border)] bg-[var(--mrl-surface)] p-2.5"
                >
                  <CategoryStatusBadge status={item.status} />
                  <dd className="text-[11px] leading-4 text-[var(--mrl-ink-secondary)]">
                    {item.description}
                  </dd>
                </div>
              ))}
            </dl>
          </div>
        )}

        {isLimitedReadOnlyFormat && (
          <div className="border-b border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-5 py-2.5 text-xs text-[var(--mrl-ink)]">
            <span className="font-semibold">
              {file.detected_format} read-only inspection:
            </span>{" "}
            Extracted embedded tags cleanly, but browser image preview and
            sanitized output generation are limited for TIFF and HEIC/HEIF. Use{" "}
            <Link href="/forensics" className="font-semibold underline">
              Digital Forensics
            </Link>{" "}
            for container header checks.
          </div>
        )}

        {/* Compact Telemetry Grid */}
        <div className="grid grid-cols-2 gap-3 border-b border-[var(--mrl-border)] p-5 sm:grid-cols-3 lg:grid-cols-6">
          <div className="rounded-[8px] border border-blue-500/20 bg-blue-500/[0.04] p-3 dark:border-blue-400/25 dark:bg-blue-500/[0.08]">
            <p className="mrl-section-kicker text-blue-700 dark:text-blue-300">Format</p>
            <p className="mt-1 font-mono text-base font-bold text-[var(--mrl-ink)]">
              {file.detected_format}
            </p>
            <p className="font-mono text-[11px] text-[var(--mrl-ink-secondary)]">
              {formatFileSize(file.size_bytes)}
            </p>
          </div>
          <div className="rounded-[8px] border border-[var(--mrl-border)] bg-[var(--mrl-bg)] p-3">
            <p className="mrl-section-kicker">Dimensions</p>
            <p className="mt-1 font-mono text-base font-bold tabular-nums text-[var(--mrl-ink)]">
              {dimensions}
            </p>
            <p className="font-mono text-[11px] text-[var(--mrl-ink-secondary)]">
              {file.mime_type}
            </p>
          </div>
          <div className="rounded-[8px] border border-indigo-500/20 bg-indigo-500/[0.04] p-3 dark:border-indigo-400/25 dark:bg-indigo-500/[0.08]">
            <p className="mrl-section-kicker text-indigo-700 dark:text-indigo-300">Total Tags</p>
            <p className="mt-1 font-mono text-base font-bold tabular-nums text-[var(--mrl-ink)]">
              {counts.total_tags}
            </p>
            <p className="font-mono text-[11px] text-[var(--mrl-ink-secondary)]">
              {counts.group_count} group(s)
            </p>
          </div>
          <div
            className={`rounded-[8px] border p-3 ${
              identifyingCount > 0
                ? "border-amber-500/30 bg-amber-500/[0.07] dark:border-amber-400/30 dark:bg-amber-500/[0.1]"
                : "border-emerald-500/25 bg-emerald-500/[0.05] dark:border-emerald-400/25 dark:bg-emerald-500/[0.08]"
            }`}
          >
            <p
              className={`mrl-section-kicker ${
                identifyingCount > 0
                  ? "text-amber-700 dark:text-amber-300"
                  : "text-emerald-700 dark:text-emerald-300"
              }`}
            >
              Identifying
            </p>
            <p className="mt-1 font-mono text-base font-bold tabular-nums text-[var(--mrl-ink)]">
              {identifyingCount}
            </p>
            <p className="text-[11px] text-[var(--mrl-ink-secondary)]">Descriptive / PII</p>
          </div>
          <div className="rounded-[8px] border border-[var(--mrl-border)] bg-[var(--mrl-bg)] p-3">
            <p className="mrl-section-kicker">Technical</p>
            <p className="mt-1 font-mono text-base font-bold tabular-nums text-[var(--mrl-ink)]">
              {technicalCount}
            </p>
            <p className="text-[11px] text-[var(--mrl-ink-secondary)]">Container / Spec</p>
          </div>
          <div className="col-span-2 rounded-[8px] border border-[var(--mrl-border)] bg-[var(--mrl-bg)] p-3 sm:col-span-1">
            <p className="mrl-section-kicker">SHA-256 Digest</p>
            {file.sha256 ? (
              <div className="mt-1 flex items-center gap-1.5">
                <span
                  title={file.sha256}
                  className="truncate font-mono text-xs font-semibold text-[var(--mrl-ink)]"
                >
                  {file.sha256.slice(0, 12)}…{file.sha256.slice(-6)}
                </span>
                <CopyButton
                  value={file.sha256}
                  label="Copy"
                  ariaLabel="Copy SHA-256 digest"
                />
              </div>
            ) : (
              <p className="mt-1 font-mono text-xs text-[var(--mrl-ink-secondary)]">-</p>
            )}
            <p className="mt-0.5 truncate font-mono text-[11px] text-[var(--mrl-ink-secondary)]">
              {captureSummary.value ?? "No timestamp tag"}
            </p>
          </div>
        </div>

        {/* Scope Interpretation & Clickable Tag Groups */}
        <div className="border-b border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/50 px-5 py-4">
          <p className="text-xs font-semibold text-[var(--mrl-ink)]">
            {interpretation.headline}
          </p>
          <p className="mt-1 text-xs leading-5 text-[var(--mrl-ink-secondary)]">
            {interpretation.detail}
          </p>
        </div>

        <div className="space-y-4 px-5 py-4">
          <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-6">
            {(
              [
                ["EXIF", "Camera & Dates", exif.status],
                ["GPS", "Location", gps.status],
                ["IPTC", "Editorial / Rights", iptc.status],
                ["XMP", "Author / History", xmp.status],
                ["Additional", "Maker / Thumb", additional.status],
                ["Technical", "ICC / Resolution", technical.status],
              ] as const
            ).map(([label, role, status]) => (
              <div
                key={label}
                className="flex flex-col justify-between gap-1.5 rounded border border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/60 p-2.5"
              >
                <div className="flex items-center justify-between gap-1.5">
                  <span className="text-xs font-semibold text-[var(--mrl-ink)]">
                    {label}
                  </span>
                  <CategoryStatusBadge status={status} />
                </div>
                <span className="text-[11px] text-[var(--mrl-ink-secondary)]">{role}</span>
              </div>
            ))}
          </div>

          {result.tag_groups.length > 0 && (
            <div className="border-t border-[var(--mrl-border)] pt-3.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="mrl-section-kicker">
                  Extracted Tag Groups (Click to inspect in Raw Metadata)
                </p>
                {selectedRawGroup !== "ALL" && (
                  <button
                    type="button"
                    onClick={() => setSelectedRawGroup("ALL")}
                    className="rounded text-[11px] font-medium text-[var(--mrl-ink)] hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)]"
                  >
                    Show all groups
                  </button>
                )}
              </div>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {result.tag_groups.map((group) => {
                  const isActive =
                    viewMode === "raw" && selectedRawGroup === group;
                  const count = counts.tags_by_group[group] ?? 0;
                  return (
                    <button
                      key={group}
                      type="button"
                      onClick={() => jumpToGroupInRawTags(group)}
                      className={`inline-flex items-center gap-1.5 rounded border px-2 py-0.5 font-mono text-[11px] transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)] ${
                        isActive
                          ? "border-[var(--mrl-ink)] bg-[var(--mrl-surface-subtle)] text-[var(--mrl-ink)]"
                          : "border-[var(--mrl-border)] bg-[var(--mrl-surface)] text-[var(--mrl-ink-secondary)] hover:border-[var(--mrl-border-strong)] hover:bg-[var(--mrl-bg)]"
                      }`}
                    >
                      <span>{group}</span>
                      <span className="tabular-nums text-[var(--mrl-ink-secondary)]">
                        ({count})
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      </section>

      {/* Key Findings */}
      <section
        id="section-findings"
        aria-labelledby="key-findings-heading"
        className="mrl-panel scroll-mt-24 overflow-hidden"
      >
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)] px-5 py-3.5">
          <div>
            <h2
              id="key-findings-heading"
              className="text-sm font-bold text-[var(--mrl-ink)]"
            >
              Key Findings
            </h2>
            <p className="mt-0.5 text-xs text-[var(--mrl-ink-secondary)]">
              Highlights derived directly from extracted categories.
            </p>
          </div>
          {captureSummary.value && (
            <span className="mrl-chip">Captured: {captureSummary.value}</span>
          )}
        </div>

        <dl className="divide-y divide-[var(--mrl-border)]">
          {keyFindings.map((finding) => (
            <div
              key={finding.id}
              className="flex flex-col gap-2 px-5 py-3 sm:flex-row sm:items-center sm:justify-between sm:gap-4"
            >
              <div className="flex min-w-0 items-center justify-between gap-2 sm:min-w-[190px] sm:justify-start">
                <dt className="text-xs font-semibold text-[var(--mrl-ink)] sm:w-36">
                  {finding.label}
                </dt>
                <StatusBadge
                  variant={getFindingBadgeVariant(finding.status)}
                  label={finding.statusLabel}
                />
              </div>

              <dd className="flex min-w-0 flex-1 flex-wrap items-center justify-between gap-2">
                <div className="min-w-0">
                  <p
                    className={`break-words text-xs ${
                      finding.status === "detected"
                        ? "font-mono font-medium text-[var(--mrl-ink)]"
                        : "text-[var(--mrl-ink-secondary)]"
                    }`}
                  >
                    {finding.value}
                  </p>
                  {finding.note && (
                    <p className="mt-0.5 text-[11px] text-[var(--mrl-ink-secondary)]">
                      {finding.note}
                    </p>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  {finding.id === "gps" && hasConfirmedGps && (
                    <a
                      href={buildOpenStreetMapUrl(gps.latitude!, gps.longitude!)}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex min-h-7 items-center rounded-[4px] border border-[var(--mrl-accent)] bg-[var(--mrl-surface)] px-2.5 py-1 text-[11px] font-medium text-[var(--mrl-accent)] transition-colors hover:bg-[var(--mrl-accent-soft)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)]"
                    >
                      View on OpenStreetMap ↗
                    </a>
                  )}
                  {finding.copyValue && (
                    <CopyButton
                      value={finding.copyValue}
                      label={
                        finding.id === "gps" ? "Copy coordinates" : "Copy value"
                      }
                      ariaLabel={`Copy ${finding.label}: ${finding.copyValue}`}
                    />
                  )}
                </div>
              </dd>
            </div>
          ))}
        </dl>
      </section>

      {hasWarnings && (
        <section
          id="section-warnings"
          aria-label="Extraction warnings and advisory notes"
          className="scroll-mt-24 rounded-sm border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] p-5"
        >
          <h2 className="text-sm font-bold text-[var(--mrl-ink)]">
            Warnings, Conflicts &amp; Unreadable Notices
          </h2>
          <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-[var(--mrl-ink)]">
            {warnings.map((warning, index) => (
              <li key={`warn-${index}`}>{warning}</li>
            ))}
            {unsupported_or_unreadable.map((item, index) => (
              <li key={`unread-${index}`}>{item}</li>
            ))}
            {advisory_warnings.map((item, index) => (
              <li key={`adv-${index}`}>{item}</li>
            ))}
          </ul>
        </section>
      )}

      {/* Three Viewing Modes Tab Bar */}
      <div
        id="inspector-view-tabs"
        className="scroll-mt-24 flex flex-wrap items-center justify-between gap-3 rounded-sm border border-[var(--mrl-border)] bg-[var(--mrl-surface)] px-4 py-3"
      >
        <div
          role="tablist"
          aria-label="Metadata inspection view modes"
          className="grid w-full grid-cols-1 gap-1 rounded-sm border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] p-1 sm:inline-flex sm:w-auto"
        >
          {INSPECTOR_VIEW_MODES.map((mode, index) => {
            const selected = viewMode === mode.id;
            const badgeLabel =
              mode.id === "raw"
                ? `${mode.label} (${counts.total_tags})`
                : mode.label;
            return (
              <button
                key={mode.id}
                ref={(el) => {
                  viewTabRefs.current[index] = el;
                }}
                id={`inspector-tab-${mode.id}`}
                role="tab"
                type="button"
                aria-selected={selected}
                aria-controls={`inspector-panel-${mode.id}`}
                tabIndex={selected ? 0 : -1}
                onClick={() => setViewMode(mode.id)}
                onKeyDown={(event) => handleViewTabKeyDown(event, index)}
                className={`rounded-sm px-3.5 py-1.5 text-xs font-medium transition-colors duration-150 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)] ${
                  selected
                    ? "bg-[var(--mrl-accent-fill)] text-[var(--mrl-accent-ink)]"
                    : "text-[var(--mrl-ink-secondary)] hover:bg-[var(--mrl-surface-subtle)] hover:text-[var(--mrl-ink)]"
                }`}
              >
                {badgeLabel}
              </button>
            );
          })}
        </div>

        {viewMode === "organized" && (
          <label className="inline-flex cursor-pointer items-center gap-2 text-xs font-medium text-[var(--mrl-ink-secondary)]">
            <input
              type="checkbox"
              checked={hideEmptyCategories}
              onChange={(event) => setHideEmptyCategories(event.target.checked)}
              className="h-4 w-4 rounded border-[var(--mrl-border-strong)] text-[var(--mrl-ink)] accent-[var(--mrl-accent)]"
            />
            <span>Hide empty categories</span>
          </label>
        )}
      </div>

      {/* Mode 1: Organized Metadata (Default) */}
      {viewMode === "organized" && (
        <div
          key="organized"
          id="inspector-panel-organized"
          role="tabpanel"
          aria-labelledby="inspector-tab-organized"
          className="mrl-panel-reveal space-y-6"
        >
          <MetadataSectionCard
            id="section-file-info"
            title="File Information"
            subtitle="Validated binary format, dimensions, size, and cryptographic digest."
            collapsible
            badgeOverride={
              <StatusBadge variant="available" label={file.detected_format} />
            }
          >
            <dl className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
              <MetadataField label="Filename" value={file.filename} copyable />
              <MetadataField label="Detected Format" value={file.detected_format} />
              <MetadataField label="MIME Type" value={file.mime_type} />
              <MetadataField
                label="File Size"
                value={`${formatFileSize(file.size_bytes)} (${file.size_bytes.toLocaleString()} bytes)`}
              />
              <MetadataField
                label="Image Dimensions"
                value={dimensions}
                copyable={dimensions !== "Not reported"}
              />
              <MetadataField
                label="Declared Extension"
                value={file.declared_extension ?? "None"}
              />
              <MetadataField
                label="SHA-256 Digest"
                value={file.sha256 ?? null}
                copyable={Boolean(file.sha256)}
                fullWidth
              />
            </dl>
          </MetadataSectionCard>

          {(!hideEmptyCategories ||
            exif.status !== "not_present" ||
            gps.validation_status !== "not_present") && (
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              {(!hideEmptyCategories || exif.status !== "not_present") && (
                <MetadataSectionCard
                  id="section-exif"
                  title="EXIF Metadata"
                  subtitle="Camera hardware, exposure parameters, timestamps, and author strings."
                  status={exif.status}
                  collapsible
                  emptyMessage="No EXIF metadata blocks were found in this image."
                >
                  <dl className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <MetadataField label="Camera Make" value={exif.camera_make} />
                    <MetadataField label="Camera Model" value={exif.camera_model} />
                    <MetadataField label="Lens" value={exif.lens_info} />
                    <MetadataField label="Capture Time" value={exif.date_time_original} />
                    <MetadataField label="Create Date" value={exif.create_date} />
                    <MetadataField label="Modify Date" value={exif.modify_date} />
                    <MetadataField label="Timezone Offset" value={exif.offset_time} />
                    <MetadataField label="Exposure Time" value={exif.exposure_time} />
                    <MetadataField label="Aperture" value={exif.aperture} />
                    <MetadataField label="ISO" value={exif.iso} />
                    <MetadataField label="Focal Length" value={exif.focal_length} />
                    <MetadataField label="Flash" value={exif.flash} />
                    <MetadataField label="White Balance" value={exif.white_balance} />
                    <MetadataField label="Metering Mode" value={exif.metering_mode} />
                    <MetadataField label="Orientation" value={exif.orientation} />
                    <MetadataField label="Exposure Program" value={exif.exposure_program} />
                    <MetadataField label="Software" value={exif.software} />
                    <MetadataField label="Artist" value={exif.artist} />
                    <MetadataField label="Copyright" value={exif.copyright} />
                    <MetadataField label="Serial Number" value={exif.serial_number} />
                    <MetadataField
                      label="Image Description"
                      value={exif.image_description}
                      mono={false}
                      fullWidth
                    />
                    <MetadataField
                      label="User Comment"
                      value={exif.user_comment}
                      mono={false}
                      fullWidth
                    />
                  </dl>
                </MetadataSectionCard>
              )}

              {(!hideEmptyCategories ||
                gps.validation_status !== "not_present" ||
                gps.status !== "not_present") && (
                <MetadataSectionCard
                  id="section-gps"
                  title="GPS Information"
                  subtitle="Validated coordinates (decimal & DMS) with source attribution."
                  status={gps.status}
                  collapsible
                  badgeOverride={getGpsBadge(gps.validation_status)}
                >
                  {hasConfirmedGps ? (
                    <div className="space-y-4">
                      <dl className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                        <MetadataField
                          label={
                            gps.coordinate_source
                              ? `Coordinates (${gps.coordinate_source})`
                              : "Coordinates (Lat, Lon)"
                          }
                          value={`${gps.latitude}, ${gps.longitude}`}
                          copyable
                          fullWidth
                        />
                        <MetadataField
                          label="Latitude (Decimal / DMS)"
                          value={`${gps.latitude} (${gps.latitude_dms ?? formatDmsCoordinate(gps.latitude!, true)})`}
                        />
                        <MetadataField
                          label="Longitude (Decimal / DMS)"
                          value={`${gps.longitude} (${gps.longitude_dms ?? formatDmsCoordinate(gps.longitude!, false)})`}
                        />
                        <MetadataField label="Altitude" value={gps.altitude} />
                        <MetadataField label="GPS Timestamp" value={gps.gps_timestamp} />
                        <MetadataField label="Direction" value={gps.direction} />
                      </dl>

                      {gps.validation_notes.length > 0 && (
                        <ul className="space-y-1 rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-3 py-2 text-xs text-[var(--mrl-ink)]">
                          {gps.validation_notes.map((note, idx) => (
                            <li key={idx}>{note}</li>
                          ))}
                        </ul>
                      )}

                      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--mrl-border)] pt-3 text-xs">
                        <span className="text-[var(--mrl-ink-secondary)]">
                          Map links only open when clicked (no automatic map lookup).
                        </span>
                        <a
                          href={buildOpenStreetMapUrl(gps.latitude!, gps.longitude!)}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="mrl-btn-secondary min-h-8 py-1 text-xs"
                        >
                          Open on OpenStreetMap ↗
                        </a>
                      </div>
                    </div>
                  ) : (
                    <div className="space-y-3">
                      <p className="text-xs leading-5 text-[var(--mrl-ink-secondary)]">
                        {gps.validation_status === "not_present"
                          ? "No GPS coordinates are present in this image."
                          : "No confirmed GPS location coordinates can be displayed."}
                      </p>

                      {gps.validation_notes.length > 0 && (
                        <ul className="space-y-1 rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-3 py-2 text-xs text-[var(--mrl-ink)]">
                          {gps.validation_notes.map((note, idx) => (
                            <li key={idx}>{note}</li>
                          ))}
                        </ul>
                      )}

                      {(gps.altitude !== null ||
                        gps.gps_timestamp !== null ||
                        gps.direction !== null) && (
                        <dl className="grid grid-cols-1 gap-3 border-t border-[var(--mrl-border)] pt-3 sm:grid-cols-2">
                          <MetadataField label="Altitude" value={gps.altitude} />
                          <MetadataField
                            label="GPS Timestamp"
                            value={gps.gps_timestamp}
                          />
                          <MetadataField label="Direction" value={gps.direction} />
                        </dl>
                      )}
                    </div>
                  )}
                </MetadataSectionCard>
              )}
            </div>
          )}

          {(!hideEmptyCategories ||
            iptc.status !== "not_present" ||
            xmp.status !== "not_present") && (
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              {(!hideEmptyCategories || iptc.status !== "not_present") && (
                <MetadataSectionCard
                  id="section-iptc"
                  title="IPTC Metadata"
                  subtitle="Editorial attribution, rights, datelines, and location descriptions."
                  status={iptc.status}
                  collapsible
                  emptyMessage="No IPTC metadata tags were found in this image."
                >
                  <div className="space-y-4">
                    <dl className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                      <MetadataField label="Creator" value={iptc.creator} />
                      <MetadataField label="By-line Title" value={iptc.byline_title} />
                      <MetadataField label="Copyright" value={iptc.copyright} />
                      <MetadataField label="Credit / Source" value={iptc.credit} />
                      <MetadataField label="Date Created" value={iptc.date_created} />
                      <MetadataField label="Program" value={iptc.originating_program} />
                      <MetadataField label="City" value={iptc.city} />
                      <MetadataField label="Province / State" value={iptc.state} />
                      <MetadataField label="Country" value={iptc.country} />
                      <MetadataField
                        label="Description"
                        value={iptc.description}
                        mono={false}
                        fullWidth
                      />
                    </dl>

                    <div>
                      <p className="mrl-section-kicker">Keywords</p>
                      {iptc.keywords.length > 0 ? (
                        <div className="mt-1.5 flex flex-wrap gap-1.5">
                          {iptc.keywords.map((keyword, idx) => (
                            <span
                              key={`${keyword}-${idx}`}
                              className="rounded border border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)] px-2 py-0.5 text-xs text-[var(--mrl-ink-secondary)]"
                            >
                              {keyword}
                            </span>
                          ))}
                        </div>
                      ) : (
                        <p className="mt-1 font-mono text-xs text-[var(--mrl-ink-secondary)]">-</p>
                      )}
                    </div>
                  </div>
                </MetadataSectionCard>
              )}

              {(!hideEmptyCategories || xmp.status !== "not_present") && (
                <MetadataSectionCard
                  id="section-xmp"
                  title="XMP Metadata"
                  subtitle="Authorship, editing software, dates, and document properties."
                  status={xmp.status}
                  collapsible
                  emptyMessage="No XMP metadata blocks were found in this image."
                >
                  <div className="space-y-4">
                    <dl className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                      <MetadataField label="Creator" value={xmp.creator} />
                      <MetadataField label="Author" value={xmp.author} />
                      <MetadataField label="Software" value={xmp.software} />
                      <MetadataField
                        label="Editing Application"
                        value={xmp.editing_application}
                      />
                      <MetadataField label="Create Date" value={xmp.create_date} />
                      <MetadataField label="Modify Date" value={xmp.modify_date} />
                      <MetadataField label="Metadata Date" value={xmp.metadata_date} />
                      <MetadataField label="Copyright" value={xmp.copyright} />
                      <MetadataField
                        label="Description"
                        value={xmp.description}
                        mono={false}
                        fullWidth
                      />
                    </dl>

                    {xmp.history.length > 0 && (
                      <div className="border-t border-[var(--mrl-border)] pt-3">
                        <p className="mrl-section-kicker">
                          XMP History ({xmp.history.length})
                        </p>
                        <ul className="mt-1.5 space-y-1 font-mono text-xs text-[var(--mrl-ink-secondary)]">
                          {xmp.history.map((entry, idx) => (
                            <li key={idx} className="break-words">
                              {entry}
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}

                    {xmpDocEntries.length > 0 && (
                      <div className="border-t border-[var(--mrl-border)] pt-3">
                        <p className="mrl-section-kicker">
                          Document Properties ({xmpDocEntries.length})
                        </p>
                        <dl className="mt-2 grid grid-cols-1 gap-3 sm:grid-cols-2">
                          {xmpDocEntries.map(([key, val]) => (
                            <MetadataField key={key} label={key} value={val} />
                          ))}
                        </dl>
                      </div>
                    )}
                  </div>
                </MetadataSectionCard>
              )}
            </div>
          )}

          {(!hideEmptyCategories || additional.status !== "not_present") && (
            <MetadataSectionCard
              id="section-additional"
              title="Additional Metadata & Vendor Blocks"
              subtitle="Camera MakerNotes, Photoshop blocks, embedded thumbnails, and remaining groups."
              status={additional.status}
              collapsible
              emptyMessage="No MakerNotes, Photoshop metadata, embedded thumbnails, or additional tag groups were detected."
            >
              <dl className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)]/70 px-3 py-2.5">
                  <dt className="mrl-section-kicker">MakerNotes</dt>
                  <dd className="mt-1.5 space-y-2 text-xs">
                    {additional.has_maker_notes ? (
                      <>
                        <p className="font-mono font-medium text-[var(--mrl-ink)]">
                          Present ({additional.maker_notes_tag_count} tags)
                        </p>
                        {additional.maker_notes_groups &&
                          additional.maker_notes_groups.length > 0 && (
                            <div className="flex flex-wrap gap-1.5">
                              {additional.maker_notes_groups.map((grp) => (
                                <button
                                  key={grp}
                                  type="button"
                                  onClick={() => jumpToGroupInRawTags(grp)}
                                  className="rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-2 py-0.5 font-mono text-[11px] font-medium text-[var(--mrl-ink)] hover:bg-[var(--mrl-surface-subtle)]"
                                >
                                  Inspect {grp} →
                                </button>
                              ))}
                            </div>
                          )}
                      </>
                    ) : (
                      <p className="font-mono text-[var(--mrl-ink-secondary)]">Not present</p>
                    )}
                  </dd>
                </div>

                <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)]/70 px-3 py-2.5">
                  <dt className="mrl-section-kicker">Photoshop Metadata</dt>
                  <dd className="mt-1.5 space-y-2 text-xs">
                    {additional.has_photoshop_metadata ? (
                      <>
                        <p className="font-mono font-medium text-[var(--mrl-ink)]">
                          Present ({additional.photoshop_tag_count} tags)
                        </p>
                        <button
                          type="button"
                          onClick={() => jumpToGroupInRawTags("Photoshop")}
                          className="rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-2 py-0.5 font-mono text-[11px] font-medium text-[var(--mrl-ink)] hover:bg-[var(--mrl-surface-subtle)]"
                        >
                          Inspect Photoshop tags →
                        </button>
                      </>
                    ) : (
                      <p className="font-mono text-[var(--mrl-ink-secondary)]">Not present</p>
                    )}
                  </dd>
                </div>

                <MetadataField
                  label="Embedded Thumbnail"
                  value={
                    additional.has_embedded_thumbnail
                      ? additional.thumbnail_info ?? "Present"
                      : "Not present"
                  }
                  fullWidth
                />

                <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)]/70 px-3 py-2.5 sm:col-span-full">
                  <dt className="mrl-section-kicker">Other Tag Groups</dt>
                  <dd className="mt-1.5 text-xs">
                    {additional.other_groups.length > 0 ? (
                      <div className="flex flex-wrap gap-1.5">
                        {additional.other_groups.map((grp) => (
                          <button
                            key={grp}
                            type="button"
                            onClick={() => jumpToGroupInRawTags(grp)}
                            className="rounded border border-[var(--mrl-border)] bg-[var(--mrl-surface)] px-2 py-0.5 font-mono text-[11px] font-medium text-[var(--mrl-ink-secondary)] hover:border-[var(--mrl-ink)] hover:text-[var(--mrl-ink)]"
                          >
                            {grp} →
                          </button>
                        ))}
                      </div>
                    ) : (
                      <span className="font-mono text-[var(--mrl-ink-secondary)]">None</span>
                    )}
                  </dd>
                </div>
              </dl>
            </MetadataSectionCard>
          )}
        </div>
      )}

      {/* Mode 2: Advanced Technical */}
      {viewMode === "technical" && (
        <div
          key="technical"
          id="inspector-panel-technical"
          role="tabpanel"
          aria-labelledby="inspector-tab-technical"
          className="mrl-panel-reveal space-y-6"
        >
          <MetadataSectionCard
            id="section-technical"
            title="Rendering, Resolution & Color Parameters"
            subtitle="Structural rendering parameters and ICC profile breakdown."
            status={technical.status}
            emptyMessage="No technical image parameters were reported."
          >
            <div className="space-y-4">
              {formattedResolution && !formattedResolution.unitSpecified && (
                <div className="rounded-md border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-3.5 py-2.5 text-xs text-[var(--mrl-ink)]">
                  Resolution unit is unspecified or set to None (`
                  {formattedResolution.display}`), so physical print DPI cannot
                  be assumed from the tag alone.
                </div>
              )}

              <dl className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                <MetadataField
                  label="Color Space"
                  value={technical.color_space}
                  copyable={Boolean(technical.color_space)}
                />
                <MetadataField label="Compression" value={technical.compression} />
                <MetadataField label="Bit Depth" value={technical.bit_depth} />
                <MetadataField label="Orientation" value={technical.orientation} />
                <MetadataField
                  label={
                    formattedResolution?.sourceGroup
                      ? `Resolution (${formattedResolution.sourceGroup})`
                      : "Resolution"
                  }
                  value={formattedResolution?.display ?? null}
                  copyable={Boolean(formattedResolution?.display)}
                  fullWidth
                />
              </dl>

              <div className="border-t border-[var(--mrl-border)] pt-3.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="mrl-section-kicker">ICC Color Profile</p>
                  {iccDetailed.length > 0 && (
                    <button
                      type="button"
                      onClick={() => setShowDetailedIcc((prev) => !prev)}
                      aria-expanded={showDetailedIcc}
                      className="rounded text-[11px] font-medium text-[var(--mrl-ink)] hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)]"
                    >
                      {showDetailedIcc
                        ? `Hide ${iccDetailed.length} technical ICC tags`
                        : `Show ${iccDetailed.length} technical ICC tags`}
                    </button>
                  )}
                </div>

                {iccSummary.length === 0 && iccDetailed.length === 0 ? (
                  <p className="mt-1.5 text-xs text-[var(--mrl-ink-secondary)]">
                    No embedded ICC profile tags detected.
                  </p>
                ) : (
                  <div className="mt-2.5 space-y-3">
                    {iccSummary.length > 0 && (
                      <dl className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                        {iccSummary.map(([key, val]) => (
                          <MetadataField
                            key={key}
                            label={key}
                            value={val}
                            copyable={key === "ProfileDescription"}
                          />
                        ))}
                      </dl>
                    )}

                    {(showDetailedIcc || iccSummary.length === 0) &&
                      iccDetailed.length > 0 && (
                        <dl className="grid grid-cols-1 gap-3 border-t border-[var(--mrl-border)] pt-3 sm:grid-cols-2">
                          {iccDetailed.map(([key, val]) => (
                            <MetadataField key={key} label={key} value={val} />
                          ))}
                        </dl>
                      )}
                  </div>
                )}
              </div>
            </div>
          </MetadataSectionCard>

          <div className="grid gap-6 lg:grid-cols-2">
            <MetadataSectionCard
              title="Container & Structural Tag Breakdown"
              subtitle="Non-identifying technical framing groups present in the image."
              badgeOverride={
                <span className="mrl-chip">
                  {technicalGroupEntries.length} container group(s)
                </span>
              }
            >
              {technicalGroupEntries.length === 0 ? (
                <p className="text-xs text-[var(--mrl-ink-secondary)]">
                  No structural container tag groups extracted.
                </p>
              ) : (
                <div className="space-y-3">
                  {technicalGroupEntries.map(({ group, tags }) => (
                    <div
                      key={group}
                      className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)] p-3"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono text-xs font-bold text-[var(--mrl-ink)]">
                          {group}
                        </span>
                        <button
                          type="button"
                          onClick={() => jumpToGroupInRawTags(group)}
                          className="font-mono text-[11px] font-medium text-[var(--mrl-ink)] hover:underline"
                        >
                          View {tags.length} tags in Raw →
                        </button>
                      </div>
                      <p className="mt-1 truncate font-mono text-[11px] text-[var(--mrl-ink-secondary)]">
                        {tags
                          .slice(0, 6)
                          .map((t) => t.name)
                          .join(", ")}
                        {tags.length > 6 ? ` (+${tags.length - 6} more)` : ""}
                      </p>
                    </div>
                  ))}
                </div>
              )}
            </MetadataSectionCard>

            <MetadataSectionCard
              title="Binary Blocks & Vendor Summary"
              subtitle="Bounded non-decoded binary notices and vendor MakerNotes counts."
              badgeOverride={
                <span className="mrl-chip">
                  {binaryInventory.length} binary notice(s)
                </span>
              }
            >
              <div className="space-y-4">
                <dl className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <MetadataField
                    label="MakerNotes Groups"
                    value={
                      additional.maker_notes_groups?.length
                        ? additional.maker_notes_groups.join(", ")
                        : additional.has_maker_notes
                          ? `${additional.maker_notes_tag_count} tags`
                          : "None"
                    }
                  />
                  <MetadataField
                    label="Embedded Thumbnail"
                    value={
                      additional.has_embedded_thumbnail
                        ? additional.thumbnail_info ?? "Present"
                        : "None"
                    }
                  />
                </dl>

                {binaryInventory.length > 0 && (
                  <div className="space-y-2 border-t border-[var(--mrl-border)] pt-3">
                    <p className="mrl-section-kicker">Binary Block Notices</p>
                    <ul className="space-y-1.5 text-xs">
                      {binaryInventory.map(({ tag, parsed }) => (
                        <li
                          key={tag.qualified_name}
                          className="flex flex-wrap items-center justify-between gap-2 rounded border border-[var(--mrl-border)] bg-[var(--mrl-surface)] px-3 py-1.5"
                        >
                          <span className="font-mono font-medium text-[var(--mrl-ink)]">
                            {tag.qualified_name}
                          </span>
                          <span className="font-mono text-[11px] text-[var(--mrl-ink-secondary)]">
                            {parsed?.summary}
                          </span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            </MetadataSectionCard>
          </div>
        </div>
      )}

      {/* Mode 3: Raw Metadata */}
      {viewMode === "raw" && (
        <div
          key="raw"
          id="inspector-panel-raw"
          role="tabpanel"
          aria-labelledby="inspector-tab-raw"
          className="mrl-panel-reveal"
        >
          <RawTagsTable
            rawTags={result.raw_tags}
            tagGroups={result.tag_groups}
            tagsByGroup={result.counts.tags_by_group}
            filename={file.filename}
            selectedGroup={selectedRawGroup}
            onSelectGroup={setSelectedRawGroup}
          />
        </div>
      )}
    </div>
  );
}
