"use client";

import { useEffect, useRef, useState } from "react";
import {
  ApiClientError,
  compareDocx,
  compareImages,
  comparePdfs,
  getCommonHttpErrorHeading,
  isCancelledApiError,
} from "@/lib/api-client";
import { getCompareErrorSlotLabel } from "@/lib/compare-format";
import { getDocxCompareErrorHeading } from "@/lib/docx-format";
import { isDocxFile, isPdfFile } from "@/lib/file-utils";
import { getPdfCompareErrorHeading } from "@/lib/pdf-format";
import { ComparisonFileSlots } from "@/components/compare/comparison-file-slots";
import { ComparisonResults } from "@/components/compare/comparison-results";
import { DocxComparisonResults } from "@/components/compare/docx-comparison-results";
import { PdfComparisonResults } from "@/components/compare/pdf-comparison-results";
import { LoadingSkeleton } from "@/components/ui/loading-skeleton";
import { Spinner } from "@/components/ui/spinner";
import { useWorkspaceFile } from "@/components/workspace/workspace-file-context";

interface CompareErrorState {
  fileA: File | null;
  fileB: File | null;
  message: string;
  code?: string;
  statusCode?: number;
  field?: "file_a" | "file_b" | null;
}

function getCompareErrorHeading(error: CompareErrorState): string {
  const slotPrefix = error.field === "file_a"
    ? "File A: "
    : error.field === "file_b"
      ? "File B: "
      : "";

  switch (error.code) {
    case "UNSUPPORTED_FILE_TYPE":
      return `${slotPrefix}Unsupported File Format`;
    case "EXTENSION_CONTENT_MISMATCH":
      return `${slotPrefix}Filename Extension Mismatch`;
    case "EMPTY_FILE":
      return `${slotPrefix}Empty File Uploaded`;
    case "FILE_TOO_LARGE":
      return `${slotPrefix}File Exceeds 10 MB Limit`;
    case "MALFORMED_IMAGE":
    case "UNREADABLE_IMAGE_METADATA":
      return `${slotPrefix}Invalid or Malformed Image`;
    case "EXIFTOOL_UNAVAILABLE":
      return "Metadata Engine Unavailable";
    case "EXIFTOOL_TIMEOUT":
      return "Comparison Timed Out";
    default: {
      const commonHeading = getCommonHttpErrorHeading(
        error.code,
        error.statusCode
      );
      if (commonHeading) {
        return `${slotPrefix}${commonHeading}`;
      }
      return error.statusCode
        ? `${slotPrefix}Comparison Failed (HTTP ${error.statusCode})`
        : "Backend Connection Error";
    }
  }
}

export function ImageCompareView() {
  const {
    compareFileA: fileA,
    compareFileB: fileB,
    compareResult,
    pdfCompareResult,
    docxCompareResult,
    setCompareFileA,
    setCompareFileB,
    swapCompareFiles,
    clearComparison,
    setCompareResult,
    setPdfCompareResult,
    setDocxCompareResult,
  } = useWorkspaceFile();
  const [isComparing, setIsComparing] = useState(false);
  const [errorState, setErrorState] = useState<CompareErrorState | null>(null);
  const [cancelledNotice, setCancelledNotice] = useState<string | null>(null);

  const activeAbortRef = useRef<AbortController | null>(null);
  const isSubmittingRef = useRef(false);
  const isDocxComparison = Boolean(
    fileA && fileB && isDocxFile(fileA) && isDocxFile(fileB)
  );
  const isPdfComparison = Boolean(
    fileA &&
      fileB &&
      !isDocxFile(fileA) &&
      !isDocxFile(fileB) &&
      isPdfFile(fileA) &&
      isPdfFile(fileB)
  );

  useEffect(() => {
    return () => {
      activeAbortRef.current?.abort();
      activeAbortRef.current = null;
      isSubmittingRef.current = false;
    };
  }, []);

  const resetTransientStates = () => {
    activeAbortRef.current?.abort();
    activeAbortRef.current = null;
    isSubmittingRef.current = false;
    setIsComparing(false);
    setCompareResult(null);
    setPdfCompareResult(null);
    setDocxCompareResult(null);
    setErrorState(null);
    setCancelledNotice(null);
  };

  const handleSelectFileA = (file: File) => {
    resetTransientStates();
    setCompareFileA(file);
  };

  const handleSelectFileB = (file: File) => {
    resetTransientStates();
    setCompareFileB(file);
  };

  const handleClearFileA = () => {
    resetTransientStates();
    setCompareFileA(null);
  };

  const handleClearFileB = () => {
    resetTransientStates();
    setCompareFileB(null);
  };

  const handleSwapFiles = () => {
    resetTransientStates();
    swapCompareFiles();
  };

  const handleClearBoth = () => {
    resetTransientStates();
    clearComparison();
  };

  const handleCancelCompare = () => {
    if (!isComparing) {
      return;
    }
    activeAbortRef.current?.abort();
    activeAbortRef.current = null;
    isSubmittingRef.current = false;
    setIsComparing(false);
    setCancelledNotice("Comparison request was cancelled.");
  };

  const handleCompare = async () => {
    if (!fileA || !fileB || isComparing || isSubmittingRef.current) {
      return;
    }

    const currentA = fileA;
    const currentB = fileB;
    const kindA = isDocxFile(currentA)
      ? "docx"
      : isPdfFile(currentA)
        ? "pdf"
        : "image";
    const kindB = isDocxFile(currentB)
      ? "docx"
      : isPdfFile(currentB)
        ? "pdf"
        : "image";
    if (kindA !== kindB) {
      return;
    }

    isSubmittingRef.current = true;
    activeAbortRef.current?.abort();
    const controller = new AbortController();
    activeAbortRef.current = controller;

    setIsComparing(true);
    setCompareResult(null);
    setPdfCompareResult(null);
    setDocxCompareResult(null);
    setErrorState(null);
    setCancelledNotice(null);

    try {
      if (kindA === "docx") {
        const response = await compareDocx(
          currentA,
          currentB,
          controller.signal
        );
        if (!controller.signal.aborted) {
          setDocxCompareResult(response);
        }
      } else if (kindA === "pdf") {
        const response = await comparePdfs(
          currentA,
          currentB,
          controller.signal
        );
        if (!controller.signal.aborted) {
          setPdfCompareResult(response);
        }
      } else {
        const response = await compareImages(
          currentA,
          currentB,
          controller.signal
        );
        if (!controller.signal.aborted) {
          setCompareResult(response);
        }
      }
    } catch (error) {
      if (controller.signal.aborted || isCancelledApiError(error)) {
        return;
      }
      if (error instanceof ApiClientError) {
        const slot = getCompareErrorSlotLabel(error.details);
        setErrorState({
          fileA: currentA,
          fileB: currentB,
          message: error.message,
          code: error.code,
          statusCode: error.statusCode,
          field:
            slot === "File A" ? "file_a" : slot === "File B" ? "file_b" : null,
        });
      } else {
        setErrorState({
          fileA: currentA,
          fileB: currentB,
          message:
            kindA === "docx"
              ? "Unexpected error while comparing the uploaded DOCX documents."
              : kindA === "pdf"
                ? "Unexpected error while comparing the uploaded PDFs."
                : "Unexpected error while comparing the uploaded images.",
        });
      }
    } finally {
      if (activeAbortRef.current === controller) {
        activeAbortRef.current = null;
        isSubmittingRef.current = false;
        setIsComparing(false);
      }
    }
  };

  const activeError =
    errorState &&
    errorState.fileA === fileA &&
    errorState.fileB === fileB
      ? errorState
      : null;

  return (
    <div className="mrl-animate-enter space-y-6">
      <section
        aria-labelledby="compare-page-heading"
        className="mrl-page-header flex flex-wrap items-end justify-between gap-4"
      >
        <div className="max-w-2xl">
          <p className="mrl-section-kicker">Before &amp; After Verification</p>
          <h1
            id="compare-page-heading"
            className="mrl-display mt-1.5 text-3xl tracking-[-0.02em] text-[var(--mrl-ink)] sm:text-4xl"
          >
            File Comparison
          </h1>
        </div>
      </section>

      <ComparisonFileSlots
        fileA={fileA}
        fileB={fileB}
        backendFileA={compareResult?.file_a.file}
        backendFileB={compareResult?.file_b.file}
        backendPdfA={pdfCompareResult?.file_a.file}
        backendPdfB={pdfCompareResult?.file_b.file}
        backendDocxA={docxCompareResult?.file_a.file}
        backendDocxB={docxCompareResult?.file_b.file}
        errorField={activeError?.field ?? null}
        isComparing={isComparing}
        onSelectFileA={handleSelectFileA}
        onSelectFileB={handleSelectFileB}
        onClearFileA={handleClearFileA}
        onClearFileB={handleClearFileB}
        onSwapFiles={handleSwapFiles}
        onClearBoth={handleClearBoth}
        onCompare={handleCompare}
        onCancel={handleCancelCompare}
      />

      {isComparing && (
        <section
          aria-live="polite"
          aria-busy="true"
          className="mrl-panel space-y-4 px-5 py-4 text-xs text-[var(--mrl-ink-secondary)]"
        >
          <div className="flex items-center gap-3">
            <Spinner className="h-4 w-4 text-[var(--mrl-ink)]" />
            <div>
              <p className="font-medium text-[var(--mrl-ink)]">
                {isDocxComparison
                  ? "Comparing DOCX packages..."
                  : isPdfComparison
                    ? "Comparing PDF documents..."
                    : "Comparing metadata..."}
              </p>
            </div>
          </div>
          <LoadingSkeleton variant="compare" />
        </section>
      )}

      {cancelledNotice && !isComparing && (
        <section
          role="status"
          className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-bg)] px-4 py-3 text-xs text-[var(--mrl-ink-secondary)]"
        >
          {cancelledNotice}
        </section>
      )}

      {activeError && !isComparing && (
        <section
          role="alert"
          className="rounded-md border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] p-4 text-xs text-[var(--mrl-ink)]"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-semibold text-[var(--mrl-ink)]">
              {isDocxComparison
                ? getDocxCompareErrorHeading(
                    activeError.code,
                    activeError.statusCode,
                    activeError.field === "file_a"
                      ? "File A"
                      : activeError.field === "file_b"
                        ? "File B"
                        : null
                  )
                : isPdfComparison
                  ? getPdfCompareErrorHeading(
                      activeError.code,
                      activeError.statusCode,
                      activeError.field === "file_a"
                        ? "File A"
                        : activeError.field === "file_b"
                          ? "File B"
                          : null
                    )
                  : getCompareErrorHeading(activeError)}
            </h2>
            {activeError.code && (
              <span className="rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface)] px-2 py-0.5 font-mono text-[10.5px] text-[var(--mrl-ink)]">
                {activeError.code}
              </span>
            )}
          </div>
          <p className="mt-1.5 leading-5">{activeError.message}</p>
        </section>
      )}

      {compareResult &&
        !isComparing &&
        !isPdfComparison &&
        !isDocxComparison && <ComparisonResults result={compareResult} />}

      {pdfCompareResult && !isComparing && isPdfComparison && (
        <PdfComparisonResults result={pdfCompareResult} />
      )}

      {docxCompareResult && !isComparing && isDocxComparison && (
        <DocxComparisonResults result={docxCompareResult} />
      )}
    </div>
  );
}
