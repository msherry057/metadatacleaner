"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  ApiClientError,
  inspectProvenance,
  isCancelledApiError,
} from "@/lib/api-client";
import { isDocxFile, isPdfFile } from "@/lib/file-utils";
import { getProvenanceErrorHeading } from "@/lib/provenance-format";
import { ProvenanceIcon } from "@/components/ui/icons";
import { LoadingSkeleton } from "@/components/ui/loading-skeleton";
import { Spinner } from "@/components/ui/spinner";
import { FileDropzone } from "@/components/workspace/file-dropzone";
import { useWorkspaceFile } from "@/components/workspace/workspace-file-context";
import { ProvenanceResults } from "@/components/provenance/provenance-results";

interface ProvenanceErrorState {
  file: File;
  message: string;
  code?: string;
  statusCode?: number;
}

export function ImageProvenanceView() {
  const { stagedFile, provenanceResult, setProvenanceResult } =
    useWorkspaceFile();
  const [isVerifying, setIsVerifying] = useState(false);
  const [errorState, setErrorState] = useState<ProvenanceErrorState | null>(
    null
  );
  const [cancelledNotice, setCancelledNotice] = useState<string | null>(null);
  const activeAbortRef = useRef<AbortController | null>(null);
  const isSubmittingRef = useRef(false);

  useEffect(() => {
    activeAbortRef.current?.abort();
    activeAbortRef.current = null;
    isSubmittingRef.current = false;
    Promise.resolve().then(() => {
      setIsVerifying(false);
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

  const isStagedPdf = stagedFile ? isPdfFile(stagedFile) : false;
  const isStagedDocx = stagedFile ? isDocxFile(stagedFile) : false;
  const isUnsupportedDocument = isStagedPdf || isStagedDocx;

  const handleInspectProvenance = async () => {
    if (
      !stagedFile ||
      isVerifying ||
      isSubmittingRef.current ||
      isUnsupportedDocument
    ) {
      return;
    }

    isSubmittingRef.current = true;
    const targetFile = stagedFile;
    activeAbortRef.current?.abort();
    const controller = new AbortController();
    activeAbortRef.current = controller;

    setIsVerifying(true);
    setErrorState(null);
    setCancelledNotice(null);
    setProvenanceResult(null);

    try {
      const response = await inspectProvenance(targetFile, controller.signal);
      if (!controller.signal.aborted) {
        setProvenanceResult(response, targetFile);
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
            "Unexpected error while verifying provenance for the uploaded image.",
        });
      }
    } finally {
      if (activeAbortRef.current === controller) {
        activeAbortRef.current = null;
        isSubmittingRef.current = false;
        setIsVerifying(false);
      }
    }
  };

  const handleCancel = () => {
    if (!isVerifying) {
      return;
    }
    activeAbortRef.current?.abort();
    activeAbortRef.current = null;
    isSubmittingRef.current = false;
    setIsVerifying(false);
    setCancelledNotice("Provenance verification request was cancelled.");
  };

  return (
    <div className="mrl-animate-enter space-y-6">
      <section
        aria-labelledby="provenance-page-heading"
        className="mrl-page-header flex flex-wrap items-end justify-between gap-4"
      >
        <div className="max-w-2xl">
          <p className="mrl-section-kicker">C2PA Content Credentials</p>
          <h1
            id="provenance-page-heading"
            className="mrl-display mt-1.5 text-3xl tracking-[-0.02em] text-[var(--mrl-ink)] sm:text-4xl"
          >
            AI &amp; Provenance
          </h1>
        </div>

        {stagedFile && !isUnsupportedDocument && (
          <div className="flex flex-wrap items-center gap-2">
            {isVerifying ? (
              <button
                type="button"
                onClick={handleCancel}
                className="mrl-btn-danger"
              >
                <Spinner className="h-3.5 w-3.5" />
                Cancel Verification
              </button>
            ) : (
              <button
                type="button"
                onClick={handleInspectProvenance}
                className="mrl-btn-primary"
              >
                <ProvenanceIcon className="h-4 w-4" />
                {provenanceResult
                  ? "Re-verify Content Credentials"
                  : "Verify Content Credentials"}
              </button>
            )}
          </div>
        )}
      </section>

      <FileDropzone
        stepNumber="01"
        title="Source Image"
        subtitle="Select an image to inspect C2PA Content Credentials."
        isProcessing={isVerifying}
        processingStatus={
          isVerifying
            ? "processing"
            : activeError
              ? "error"
              : provenanceResult
                ? "success"
                : "idle"
        }
        processingLabel="Verifying C2PA Content Credentials..."
        processingError={activeError?.message ?? null}
        onRetry={handleInspectProvenance}
        supportedChips={[
          { label: "JPEG" },
          { label: "PNG" },
          { label: "WebP" },
          { label: "TIFF · HEIC", limited: true },
        ]}
        dropHeadline="Drop an image file here, or choose from your device"
        dropSummary="Maximum 10 MB · Images only."
        showInspectorLink={false}
        showCleanerLink={false}
        accept=".jpg,.jpeg,.jpe,.png,.tif,.tiff,.webp,.heic,.heif,.hif,image/*"
      />

      {isVerifying && stagedFile && (
        <section
          role="status"
          aria-live="polite"
          aria-busy="true"
          className="mrl-panel space-y-4 border-[var(--mrl-ink)] bg-[var(--mrl-surface-subtle)] p-4 text-xs text-[var(--mrl-ink)]"
        >
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <Spinner className="h-4 w-4 text-[var(--mrl-ink)]" />
              <p className="font-medium">
                Verifying C2PA Content Credentials...
              </p>
            </div>
            <button
              type="button"
              onClick={handleCancel}
              className="mrl-btn-danger min-h-8 shrink-0 px-2.5 py-1 text-xs"
            >
              Cancel
            </button>
          </div>
          <LoadingSkeleton variant="provenance" />
        </section>
      )}

      {cancelledNotice && !isVerifying && (
        <section
          role="status"
          className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-bg)] px-4 py-3 text-xs text-[var(--mrl-ink-secondary)]"
        >
          {cancelledNotice}
        </section>
      )}

      {activeError && !isVerifying && (
        <section
          role="alert"
          className="rounded-md border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] p-4 text-xs text-[var(--mrl-ink)]"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-semibold text-[var(--mrl-ink)]">
              {getProvenanceErrorHeading(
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

      {stagedFile && isUnsupportedDocument && (
        <section
          role="note"
          className="rounded-md border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] p-4 text-xs text-[var(--mrl-ink)]"
        >
          <p className="font-semibold">
            C2PA Content Credentials verification applies to image files only
          </p>
          <p className="mt-1 leading-5 text-[var(--mrl-ink)]">
            <span className="font-mono">{stagedFile.name}</span> is a{" "}
            {isStagedDocx ? "Word (.docx) document" : "PDF document"}. Stage an
            image (JPEG, PNG, TIFF, WebP, or HEIC/HEIF) to inspect C2PA
            manifests, or inspect this document in{" "}
            <Link href="/inspector" className="underline">
              Metadata Inspector
            </Link>{" "}
            or{" "}
            <Link href="/forensics" className="underline">
              Digital Forensics
            </Link>
            .
          </p>
        </section>
      )}

      {stagedFile &&
        !isUnsupportedDocument &&
        !isVerifying &&
        !activeError &&
        !provenanceResult && (
        <section className="mrl-panel-muted flex flex-col items-center justify-between gap-3 p-4 sm:flex-row">
          <p className="text-xs text-[var(--mrl-ink-secondary)]">
            Ready to inspect <span className="font-mono font-medium">{stagedFile.name}</span>{" "}
            for C2PA manifests, signatures, trust status, and editing history.
          </p>
          <button
            type="button"
            onClick={handleInspectProvenance}
            className="mrl-btn-primary shrink-0"
          >
            <ProvenanceIcon className="h-4 w-4" />
            Verify Content Credentials
          </button>
        </section>
      )}

      {provenanceResult && !isVerifying && (
        <ProvenanceResults result={provenanceResult} />
      )}
    </div>
  );
}
