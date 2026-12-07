"use client";

import { useEffect, useRef, useState } from "react";
import {
  analyzeDocxForensics,
  analyzeForensics,
  analyzePdfForensics,
  ApiClientError,
  isCancelledApiError,
} from "@/lib/api-client";
import { isDocxFile, isPdfFile } from "@/lib/file-utils";
import { getDocxForensicsErrorHeading } from "@/lib/docx-format";
import { getForensicsErrorHeading } from "@/lib/forensics-format";
import { getPdfForensicsErrorHeading } from "@/lib/pdf-format";
import { ForensicsIcon } from "@/components/ui/icons";
import { LoadingSkeleton } from "@/components/ui/loading-skeleton";
import { Spinner } from "@/components/ui/spinner";
import { FileDropzone } from "@/components/workspace/file-dropzone";
import { useWorkspaceFile } from "@/components/workspace/workspace-file-context";
import { DocxForensicsResults } from "@/components/forensics/docx-forensics-results";
import { ForensicsResults } from "@/components/forensics/forensics-results";
import { PdfForensicsResults } from "@/components/forensics/pdf-forensics-results";

interface ForensicsErrorState {
  file: File;
  message: string;
  code?: string;
  statusCode?: number;
}

export function ImageForensicsView() {
  const {
    stagedFile,
    forensicsResult,
    setForensicsResult,
    pdfForensicsResult,
    setPdfForensicsResult,
    docxForensicsResult,
    setDocxForensicsResult,
  } = useWorkspaceFile();
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [errorState, setErrorState] = useState<ForensicsErrorState | null>(
    null
  );
  const [cancelledNotice, setCancelledNotice] = useState<string | null>(null);
  const activeAbortRef = useRef<AbortController | null>(null);
  const isSubmittingRef = useRef(false);

  const isDocx = stagedFile ? isDocxFile(stagedFile) : false;
  const isPdf = stagedFile ? !isDocx && isPdfFile(stagedFile) : false;
  const activeResult = isDocx
    ? docxForensicsResult
    : isPdf
      ? pdfForensicsResult
      : forensicsResult;

  useEffect(() => {
    activeAbortRef.current?.abort();
    activeAbortRef.current = null;
    isSubmittingRef.current = false;
    Promise.resolve().then(() => {
      setIsAnalyzing(false);
      setCancelledNotice(null);
    });

    return () => {
      activeAbortRef.current?.abort();
      activeAbortRef.current = null;
      isSubmittingRef.current = false;
    };
  }, [stagedFile]);

  const activeError =
    stagedFile && errorState?.file === stagedFile ? errorState : null;

  const handleAnalyzeForensics = async () => {
    if (!stagedFile || isAnalyzing || isSubmittingRef.current) {
      return;
    }

    isSubmittingRef.current = true;
    const targetFile = stagedFile;
    const targetIsDocx = isDocxFile(targetFile);
    const targetIsPdf = !targetIsDocx && isPdfFile(targetFile);
    activeAbortRef.current?.abort();
    const controller = new AbortController();
    activeAbortRef.current = controller;

    setIsAnalyzing(true);
    setErrorState(null);
    setCancelledNotice(null);
    if (targetIsDocx) {
      setDocxForensicsResult(null);
    } else if (targetIsPdf) {
      setPdfForensicsResult(null);
    } else {
      setForensicsResult(null);
    }

    try {
      if (targetIsDocx) {
        const response = await analyzeDocxForensics(
          targetFile,
          controller.signal
        );
        if (!controller.signal.aborted) {
          setDocxForensicsResult(response, targetFile);
        }
      } else if (targetIsPdf) {
        const response = await analyzePdfForensics(
          targetFile,
          controller.signal
        );
        if (!controller.signal.aborted) {
          setPdfForensicsResult(response, targetFile);
        }
      } else {
        const response = await analyzeForensics(targetFile, controller.signal);
        if (!controller.signal.aborted) {
          setForensicsResult(response, targetFile);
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
          message: targetIsDocx
            ? "Unexpected error while running forensic analysis on the uploaded DOCX."
            : targetIsPdf
              ? "Unexpected error while running forensic analysis on the uploaded PDF."
              : "Unexpected error while running forensic analysis on the uploaded image.",
        });
      }
    } finally {
      if (activeAbortRef.current === controller) {
        activeAbortRef.current = null;
        isSubmittingRef.current = false;
        setIsAnalyzing(false);
      }
    }
  };

  const handleCancel = () => {
    if (!isAnalyzing) {
      return;
    }
    activeAbortRef.current?.abort();
    activeAbortRef.current = null;
    isSubmittingRef.current = false;
    setIsAnalyzing(false);
    setCancelledNotice("Forensic analysis request was cancelled.");
  };

  return (
    <div className="mrl-animate-enter space-y-6">
      <section
        aria-labelledby="forensics-page-heading"
        className="mrl-page-header flex flex-wrap items-end justify-between gap-4"
      >
        <div className="max-w-2xl">
          <p className="mrl-section-kicker">Container &amp; Byte Integrity</p>
          <h1
            id="forensics-page-heading"
            className="mrl-display mt-1.5 text-3xl tracking-[-0.02em] text-[var(--mrl-ink)] sm:text-4xl"
          >
            Digital Forensics
          </h1>
        </div>

        {stagedFile && (
          <div className="flex flex-wrap items-center gap-2">
            {isAnalyzing ? (
              <button
                type="button"
                onClick={handleCancel}
                className="mrl-btn-danger"
              >
                <Spinner className="h-3.5 w-3.5" />
                Cancel Analysis
              </button>
            ) : (
              <button
                type="button"
                onClick={handleAnalyzeForensics}
                className="mrl-btn-primary"
              >
                <ForensicsIcon className="h-4 w-4" />
                {activeResult
                  ? "Re-run Forensic Analysis"
                  : "Run Forensic Analysis"}
              </button>
            )}
          </div>
        )}
      </section>

      <FileDropzone
        stepNumber="01"
        title="Source File"
        subtitle="Select an image or document for structural forensics."
        isProcessing={isAnalyzing}
        processingStatus={
          isAnalyzing
            ? "processing"
            : activeError
              ? "error"
              : activeResult
                ? "success"
                : "idle"
        }
        processingLabel="Running structural forensics..."
        processingError={activeError?.message ?? null}
        onRetry={handleAnalyzeForensics}
        supportedChips={[
          { label: "JPEG" },
          { label: "PNG" },
          { label: "WebP" },
          { label: "PDF" },
          { label: "DOCX" },
          { label: "TIFF · HEIC (Read-only)", limited: true },
        ]}
        dropSummary="Maximum 10 MB per upload"
        showInspectorLink={false}
        showCleanerLink={false}
        accept=".jpg,.jpeg,.jpe,.png,.tif,.tiff,.webp,.heic,.heif,.hif,.pdf,.docx,image/*,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
      />

      {isAnalyzing && stagedFile && (
        <section
          role="status"
          aria-live="polite"
          aria-busy="true"
          className="mrl-panel space-y-4 border-[var(--mrl-ink)] bg-[var(--mrl-surface-subtle)] p-4 text-xs text-[var(--mrl-ink)]"
        >
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <Spinner className="h-4 w-4 text-[var(--mrl-ink)]" />
              <p className="font-medium">Running forensic checks...</p>
            </div>
            <button
              type="button"
              onClick={handleCancel}
              className="mrl-btn-danger min-h-8 shrink-0 px-2.5 py-1 text-xs"
            >
              Cancel
            </button>
          </div>
          <LoadingSkeleton variant="forensics" />
        </section>
      )}

      {cancelledNotice && !isAnalyzing && (
        <section
          role="status"
          className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-bg)] px-4 py-3 text-xs text-[var(--mrl-ink-secondary)]"
        >
          {cancelledNotice}
        </section>
      )}

      {activeError && !isAnalyzing && (
        <section
          role="alert"
          className="rounded-md border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] p-4 text-xs text-[var(--mrl-ink)]"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-semibold text-[var(--mrl-ink)]">
              {isDocx
                ? getDocxForensicsErrorHeading(
                    activeError.code,
                    activeError.statusCode
                  )
                : isPdf
                  ? getPdfForensicsErrorHeading(
                      activeError.code,
                      activeError.statusCode
                    )
                  : getForensicsErrorHeading(
                      activeError.code,
                      activeError.statusCode
                    )}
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

      {stagedFile && !isAnalyzing && !activeError && !activeResult && (
        <section className="mrl-panel-muted flex flex-col items-center justify-between gap-3 p-4 sm:flex-row">
          <p className="text-xs text-[var(--mrl-ink-secondary)]">
            Ready to inspect{" "}
            <span className="font-mono font-medium">{stagedFile.name}</span>{" "}
            for signature mismatches, structural errors, and metadata anomalies.
          </p>
          <button
            type="button"
            onClick={handleAnalyzeForensics}
            className="mrl-btn-primary shrink-0"
          >
            <ForensicsIcon className="h-4 w-4" />
            Run Forensic Analysis
          </button>
        </section>
      )}

      {!isPdf && !isDocx && forensicsResult && !isAnalyzing && (
        <ForensicsResults result={forensicsResult} />
      )}

      {isPdf && pdfForensicsResult && !isAnalyzing && (
        <PdfForensicsResults result={pdfForensicsResult} />
      )}

      {isDocx && docxForensicsResult && !isAnalyzing && (
        <DocxForensicsResults result={docxForensicsResult} />
      )}
    </div>
  );
}
