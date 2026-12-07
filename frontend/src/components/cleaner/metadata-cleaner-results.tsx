"use client";

import { useEffect, useRef, useState } from "react";
import {
  calculateSizeReduction,
  formatCategoryLabel,
  formatRemainingMetadataSummary,
  getCleaningStatusPresentation,
  getIccStatusPresentation,
  getVerificationPresentation,
} from "@/lib/clean-format";
import { useCleanedOutputActions } from "@/lib/cleaner-handoff";
import type { ImageCleanResponse } from "@/lib/clean-types";
import { formatFileSize } from "@/lib/file-utils";
import {
  ArrowRightIcon,
  CheckIcon,
  CompareIcon,
  CopyIcon,
  DownloadIcon,
  InspectorIcon,
} from "@/components/ui/icons";
import { Spinner } from "@/components/ui/spinner";
import { StatusBadge } from "@/components/ui/status-badge";

function CategoryTagList({
  items,
  emptyLabel,
  tone = "neutral",
}: {
  items: string[];
  emptyLabel: string;
  tone?: "neutral" | "removed" | "remaining" | "unverified";
}) {
  if (items.length === 0) {
    return <p className="mt-1.5 text-xs text-[var(--mrl-ink-secondary)]">{emptyLabel}</p>;
  }

  const chipClasses =
    tone === "removed"
      ? "border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] text-[var(--mrl-ink)]"
      : tone === "remaining"
        ? "border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] text-[var(--mrl-ink)]"
        : tone === "unverified"
          ? "border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] text-[var(--mrl-ink)]"
          : "border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)] text-[var(--mrl-ink-secondary)]";

  return (
    <div className="mt-1.5 flex flex-wrap gap-1.5">
      {items.map((item) => (
        <span
          key={item}
          className={`inline-flex items-center rounded border px-2 py-0.5 text-[11px] font-medium ${chipClasses}`}
        >
          {formatCategoryLabel(item)}
        </span>
      ))}
    </div>
  );
}

export function MetadataCleanerResults({
  result,
  originalFile = null,
  onRecleanRequested,
}: {
  result: ImageCleanResponse;
  originalFile?: File | null;
  onRecleanRequested?: () => void;
}) {
  const [showInspectConfirm, setShowInspectConfirm] = useState(false);

  const [copiedHash, setCopiedHash] = useState<"original" | "cleaned" | null>(
    null
  );
  const [copyError, setCopyError] = useState<string | null>(null);
  const copyTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const [showTechnicalTags, setShowTechnicalTags] = useState(false);

  useEffect(() => {
    return () => {
      if (copyTimerRef.current) {
        clearTimeout(copyTimerRef.current);
      }
    };
  }, []);

  const cleaningStatus = getCleaningStatusPresentation(result);
  const verificationStatus = getVerificationPresentation(result.verification);
  const iccStatus = getIccStatusPresentation(result.icc_profile_handling);
  const sizeSummary = calculateSizeReduction(
    result.original_size_bytes,
    result.cleaned_size_bytes
  );

  const outputFilename = result.download.filename || result.cleaned_filename;
  const expiresMinutes = Math.max(
    1,
    Math.round(result.download.expires_in_seconds / 60)
  );

  const {
    isDownloading,
    downloadError,
    isLoadingInspector,
    isLoadingCompare,
    handoffError: inspectHandoffError,
    setHandoffError: setInspectHandoffError,
    handleDownload,
    handleOpenInInspector: handleConfirmInspectCleaned,
    handleOpenInCompare,
  } = useCleanedOutputActions({
    downloadToken: result.download.download_token,
    outputFilename,
    mimeType: result.download.mime_type || "application/octet-stream",
    originalFile,
    domainLabel: "image",
  });

  const handleCopyHash = async (
    which: "original" | "cleaned",
    digest: string
  ) => {
    setCopyError(null);
    try {
      if (typeof navigator === "undefined" || !navigator.clipboard?.writeText) {
        throw new Error("Clipboard API unavailable");
      }
      await navigator.clipboard.writeText(digest);
      setCopiedHash(which);
      if (copyTimerRef.current) {
        clearTimeout(copyTimerRef.current);
      }
      copyTimerRef.current = setTimeout(() => {
        setCopiedHash(null);
      }, 2000);
    } catch {
      setCopyError(
        "Unable to copy to clipboard in this browser context. You can select the SHA-256 text directly."
      );
    }
  };

  const identifyingRemovedState = (() => {
    if (result.verification.cleaned_identifying_tag_count === 0) {
      return result.verification.original_identifying_tag_count > 0
        ? {
            label: "Removed",
            detail: `${result.verification.original_identifying_tag_count} original tag(s) stripped`,
            tone: "connected" as const,
          }
        : {
            label: "None in source",
            detail: "Original image contained 0 identifying tags",
            tone: "available" as const,
          };
    }
    return {
      label: `${result.verification.cleaned_identifying_tag_count} remaining`,
      detail: "Review remaining identifying tags below",
      tone: "checking" as const,
    };
  })();

  const remainingMetadataState = (() => {
    const summaryText = formatRemainingMetadataSummary(result.verification);
    if (result.verification.cleaned_identifying_tag_count > 0) {
      return {
        label: "Identifying + technical remain",
        detail: summaryText,
        tone: "checking" as const,
      };
    }
    if (
      result.verification.technical_tags_retained.length > 0 ||
      result.verification.cleaned_total_tags > 0
    ) {
      return {
        label: "Technical / structural only",
        detail: summaryText,
        tone: "available" as const,
      };
    }
    return {
      label: "None detected",
      detail: summaryText,
      tone: "connected" as const,
    };
  })();

  return (
    <div className="mrl-animate-enter space-y-6">
      {/* Step 03: Cleaning Results, Before vs After Comparison & Actions */}
      <section
        aria-labelledby="cleaning-results-heading"
        className="mrl-panel overflow-hidden"
      >
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--mrl-border)] px-5 py-4">
          <div className="flex items-start gap-2.5">
            <span className="mt-0.5 inline-flex h-5 shrink-0 items-center rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-1.5 font-mono text-[11px] font-semibold tabular-nums text-[var(--mrl-ink)]">
              03
            </span>
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2.5">
                <h2
                  id="cleaning-results-heading"
                  className="text-sm font-semibold text-[var(--mrl-ink)]"
                >
                  Cleaning Results
                </h2>
                <StatusBadge
                  variant={cleaningStatus.variant}
                  label={cleaningStatus.label}
                  showDot
                />
              </div>
              <p className="mt-1 text-xs leading-5 text-[var(--mrl-ink-secondary)]">
                {cleaningStatus.description}
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={() => void handleDownload()}
            disabled={isDownloading}
            className="mrl-btn-primary shrink-0"
          >
            {isDownloading ? (
              <Spinner className="h-4 w-4" />
            ) : (
              <DownloadIcon className="h-4 w-4" />
            )}
            {isDownloading ? "Downloading..." : "Download Cleaned Image"}
          </button>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/75 px-5 py-2.5 text-xs text-[var(--mrl-ink-secondary)]">
          <span className="min-w-0 break-all">
            Output copy:{" "}
            <span className="font-mono font-medium text-[var(--mrl-ink)]">
              {outputFilename}
            </span>{" "}
            <span className="tabular-nums">
              ({formatFileSize(result.cleaned_size_bytes)})
            </span>
          </span>
          <span className="text-[11px] tabular-nums text-[var(--mrl-ink-secondary)]">
            Engine: {result.engine.name} {result.engine.version} · Download link
            expires in ~{expiresMinutes} min
          </span>
        </div>

        {downloadError && (
          <div
            role="alert"
            className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-5 py-3 text-xs text-[var(--mrl-ink)]"
          >
            <span>{downloadError}</span>
            {onRecleanRequested && (
              <button
                type="button"
                onClick={onRecleanRequested}
                className="mrl-btn-danger shrink-0 border-[var(--mrl-ink)] text-[var(--mrl-ink)]"
              >
                Clean Image Again
              </button>
            )}
          </div>
        )}

        {/* Before vs After Comparison */}
        <div className="p-5">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h3 className="mrl-section-kicker text-[var(--mrl-ink-secondary)]">
              Before vs. After Comparison
            </h3>
            <StatusBadge variant="available" label={result.detected_format} />
          </div>

          {/* Mobile stacked Before vs. After comparison (< 640px) */}
          <div className="divide-y divide-[var(--mrl-border)] rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)] sm:hidden">
            <div className="space-y-1.5 p-3.5 text-xs">
              <p className="mrl-section-kicker">Filename</p>
              <div className="space-y-1">
                <p className="break-all font-mono text-[var(--mrl-ink-secondary)]">
                  <span className="font-sans text-[11px] font-medium text-[var(--mrl-ink-secondary)]">
                    Before:{" "}
                  </span>
                  {result.original_filename}
                </p>
                <p className="break-all font-mono font-medium text-[var(--mrl-ink)]">
                  <span className="font-sans text-[11px] font-medium text-[var(--mrl-ink-secondary)]">
                    After:{" "}
                  </span>
                  {result.cleaned_filename}
                </p>
              </div>
            </div>

            <div className="space-y-1.5 p-3.5 text-xs">
              <p className="mrl-section-kicker">File Size</p>
              <div className="space-y-1 font-mono tabular-nums">
                <p className="text-[var(--mrl-ink-secondary)]">
                  <span className="font-sans text-[11px] font-medium text-[var(--mrl-ink-secondary)]">
                    Before:{" "}
                  </span>
                  {formatFileSize(result.original_size_bytes)} (
                  {result.original_size_bytes.toLocaleString()} B)
                </p>
                <p className="font-medium text-[var(--mrl-ink)]">
                  <span className="font-sans text-[11px] font-medium text-[var(--mrl-ink-secondary)]">
                    After:{" "}
                  </span>
                  {formatFileSize(result.cleaned_size_bytes)} (
                  {result.cleaned_size_bytes.toLocaleString()} B)
                </p>
                {sizeSummary.calculable && (
                  <p className="pt-0.5 font-sans">
                    <span
                      className={`inline-block rounded border px-1.5 py-0.5 text-[10.5px] font-medium ${
                        sizeSummary.direction === "reduced"
                          ? "border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] text-[var(--mrl-ink)]"
                          : "border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)] text-[var(--mrl-ink-secondary)]"
                      }`}
                    >
                      {sizeSummary.direction === "reduced"
                        ? `Reduced ${sizeSummary.deltaFormatted} (${sizeSummary.percentFormatted})`
                        : sizeSummary.direction === "unchanged"
                          ? "Unchanged (0 B)"
                          : `${sizeSummary.deltaFormatted} (${sizeSummary.percentFormatted})`}
                    </span>
                  </p>
                )}
              </div>
            </div>

            <div className="space-y-1.5 p-3.5 text-xs">
              <div className="flex items-center justify-between gap-2">
                <p className="mrl-section-kicker">Image Dimensions</p>
                <span
                  className={`rounded border px-1.5 py-0.5 text-[10.5px] font-medium ${
                    result.verification.dimensions_preserved
                      ? "border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] text-[var(--mrl-ink)]"
                      : "border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] text-[var(--mrl-ink)]"
                  }`}
                >
                  {result.verification.dimensions_preserved
                    ? "Preserved"
                    : "Changed"}
                </span>
              </div>
              <p className="font-mono tabular-nums text-[var(--mrl-ink)]">
                {result.verification.original_dimensions ?? "Not reported"} →{" "}
                {result.verification.cleaned_dimensions ?? "Not reported"}
              </p>
            </div>

            <div className="grid grid-cols-2 gap-3 p-3.5 text-xs">
              <div>
                <p className="mrl-section-kicker">Identifying Tags</p>
                <p className="mt-1 font-mono tabular-nums text-[var(--mrl-ink)]">
                  {result.verification.original_identifying_tag_count} →{" "}
                  <span className="font-semibold">
                    {result.verification.cleaned_identifying_tag_count}
                  </span>
                </p>
              </div>
              <div>
                <p className="mrl-section-kicker">Total Tags</p>
                <p className="mt-1 font-mono tabular-nums text-[var(--mrl-ink)]">
                  {result.verification.original_total_tags} →{" "}
                  <span className="font-semibold">
                    {result.verification.cleaned_total_tags}
                  </span>
                </p>
              </div>
            </div>

            {(result.original_sha256 || result.cleaned_sha256) && (
              <div className="space-y-3 p-3.5 text-xs">
                <p className="mrl-section-kicker">SHA-256 Digest</p>
                {result.original_sha256 && (
                  <div className="space-y-1">
                    <p className="text-[11px] font-medium text-[var(--mrl-ink-secondary)]">
                      Original (Before)
                    </p>
                    <code className="block break-all font-mono text-[11px] leading-4 text-[var(--mrl-ink-secondary)]">
                      {result.original_sha256}
                    </code>
                    <button
                      type="button"
                      onClick={() =>
                        void handleCopyHash("original", result.original_sha256)
                      }
                      aria-label="Copy original SHA-256 hash"
                      className="inline-flex min-h-7 items-center gap-1 rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface)] px-2.5 py-1 text-[11px] font-medium text-[var(--mrl-ink-secondary)] transition-colors hover:bg-[var(--mrl-bg)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)]"
                    >
                      {copiedHash === "original" ? (
                        <>
                          <CheckIcon className="h-3 w-3 text-[var(--mrl-ink)]" />
                          <span className="text-[var(--mrl-ink)]">Copied</span>
                        </>
                      ) : (
                        <>
                          <CopyIcon className="h-3 w-3 text-[var(--mrl-ink-secondary)]" />
                          <span>Copy original SHA-256</span>
                        </>
                      )}
                    </button>
                  </div>
                )}

                {result.cleaned_sha256 && (
                  <div className="space-y-1 border-t border-[var(--mrl-border)] pt-2.5">
                    <p className="text-[11px] font-medium text-[var(--mrl-ink-secondary)]">
                      Cleaned Output (After)
                    </p>
                    <code className="block break-all font-mono text-[11px] leading-4 text-[var(--mrl-ink)]">
                      {result.cleaned_sha256}
                    </code>
                    <button
                      type="button"
                      onClick={() =>
                        void handleCopyHash("cleaned", result.cleaned_sha256)
                      }
                      aria-label="Copy cleaned SHA-256 hash"
                      className="inline-flex min-h-7 items-center gap-1 rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface)] px-2.5 py-1 text-[11px] font-medium text-[var(--mrl-ink-secondary)] transition-colors hover:bg-[var(--mrl-bg)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)]"
                    >
                      {copiedHash === "cleaned" ? (
                        <>
                          <CheckIcon className="h-3 w-3 text-[var(--mrl-ink)]" />
                          <span className="text-[var(--mrl-ink)]">Copied</span>
                        </>
                      ) : (
                        <>
                          <CopyIcon className="h-3 w-3 text-[var(--mrl-ink-secondary)]" />
                          <span>Copy cleaned SHA-256</span>
                        </>
                      )}
                    </button>
                  </div>
                )}
              </div>
            )}
          </div>

          {/* Tablet/Desktop 3-column Before vs. After comparison (640px+) */}
          <div className="hidden overflow-x-auto rounded-md border border-[var(--mrl-border)] sm:block">
            <table className="w-full border-collapse text-left text-xs">
              <thead className="border-b border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/75 text-[11px] font-semibold uppercase tracking-wider text-[var(--mrl-ink-secondary)]">
                <tr>
                  <th scope="col" className="w-44 px-4 py-2.5">
                    Attribute
                  </th>
                  <th scope="col" className="px-4 py-2.5">
                    Original (Before)
                  </th>
                  <th scope="col" className="px-4 py-2.5">
                    Cleaned Output (After)
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--mrl-border)] bg-[var(--mrl-surface)]">
                <tr className="align-top">
                  <th
                    scope="row"
                    className="px-4 py-3 font-medium text-[var(--mrl-ink-secondary)]"
                  >
                    Filename
                  </th>
                  <td className="px-4 py-3 font-mono text-[var(--mrl-ink)] break-all">
                    {result.original_filename}
                  </td>
                  <td className="px-4 py-3 font-mono font-medium text-[var(--mrl-ink)] break-all">
                    {result.cleaned_filename}
                  </td>
                </tr>

                <tr className="align-top">
                  <th
                    scope="row"
                    className="px-4 py-3 font-medium text-[var(--mrl-ink-secondary)]"
                  >
                    File Size
                  </th>
                  <td className="px-4 py-3 font-mono tabular-nums text-[var(--mrl-ink)]">
                    {formatFileSize(result.original_size_bytes)}{" "}
                    <span className="text-[var(--mrl-ink-secondary)]">
                      ({result.original_size_bytes.toLocaleString()} B)
                    </span>
                  </td>
                  <td className="px-4 py-3 font-mono tabular-nums text-[var(--mrl-ink)]">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-medium">
                        {formatFileSize(result.cleaned_size_bytes)}{" "}
                        <span className="font-normal text-[var(--mrl-ink-secondary)]">
                          ({result.cleaned_size_bytes.toLocaleString()} B)
                        </span>
                      </span>
                      {sizeSummary.calculable && (
                        <span
                          className={`rounded border px-1.5 py-0.5 text-[10.5px] font-medium ${
                            sizeSummary.direction === "reduced"
                              ? "border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] text-[var(--mrl-ink)]"
                              : "border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)] text-[var(--mrl-ink-secondary)]"
                          }`}
                        >
                          {sizeSummary.direction === "reduced"
                            ? `Reduced ${sizeSummary.deltaFormatted} (${sizeSummary.percentFormatted})`
                            : sizeSummary.direction === "unchanged"
                              ? "Unchanged (0 B)"
                              : `${sizeSummary.deltaFormatted} (${sizeSummary.percentFormatted})`}
                        </span>
                      )}
                    </div>
                  </td>
                </tr>

                <tr className="align-top">
                  <th
                    scope="row"
                    className="px-4 py-3 font-medium text-[var(--mrl-ink-secondary)]"
                  >
                    Image Dimensions
                  </th>
                  <td className="px-4 py-3 font-mono tabular-nums text-[var(--mrl-ink)]">
                    {result.verification.original_dimensions ?? "Not reported"}
                  </td>
                  <td className="px-4 py-3 font-mono tabular-nums text-[var(--mrl-ink)]">
                    <div className="flex flex-wrap items-center gap-2">
                      <span>
                        {result.verification.cleaned_dimensions ??
                          "Not reported"}
                      </span>
                      <span
                        className={`rounded border px-1.5 py-0.5 text-[10.5px] font-medium ${
                          result.verification.dimensions_preserved
                            ? "border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] text-[var(--mrl-ink)]"
                            : "border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] text-[var(--mrl-ink)]"
                        }`}
                      >
                        {result.verification.dimensions_preserved
                          ? "Preserved"
                          : "Changed"}
                      </span>
                    </div>
                  </td>
                </tr>

                <tr className="align-top">
                  <th
                    scope="row"
                    className="px-4 py-3 font-medium text-[var(--mrl-ink-secondary)]"
                  >
                    Identifying Metadata
                  </th>
                  <td className="px-4 py-3 font-mono tabular-nums text-[var(--mrl-ink)]">
                    {result.verification.original_identifying_tag_count} tag(s)
                  </td>
                  <td className="px-4 py-3 font-mono tabular-nums font-medium text-[var(--mrl-ink)]">
                    {result.verification.cleaned_identifying_tag_count} tag(s)
                  </td>
                </tr>

                <tr className="align-top">
                  <th
                    scope="row"
                    className="px-4 py-3 font-medium text-[var(--mrl-ink-secondary)]"
                  >
                    Total Metadata Tags
                  </th>
                  <td className="px-4 py-3 font-mono tabular-nums text-[var(--mrl-ink)]">
                    {result.verification.original_total_tags} tag(s)
                  </td>
                  <td className="px-4 py-3 font-mono tabular-nums text-[var(--mrl-ink)]">
                    {result.verification.cleaned_total_tags} tag(s)
                  </td>
                </tr>

                {(result.original_sha256 || result.cleaned_sha256) && (
                  <tr className="align-top">
                    <th
                      scope="row"
                      className="px-4 py-3 font-medium text-[var(--mrl-ink-secondary)]"
                    >
                      SHA-256 Digest
                    </th>
                    <td className="px-4 py-3">
                      {result.original_sha256 ? (
                        <div className="space-y-1.5">
                          <code className="block break-all font-mono text-[11px] leading-4 text-[var(--mrl-ink-secondary)]">
                            {result.original_sha256}
                          </code>
                          <button
                            type="button"
                            onClick={() =>
                              void handleCopyHash(
                                "original",
                                result.original_sha256
                              )
                            }
                            aria-label="Copy original SHA-256 hash"
                            className="inline-flex min-h-7 items-center gap-1 rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface)] px-2.5 py-1 text-[11px] font-medium text-[var(--mrl-ink-secondary)] transition-colors hover:bg-[var(--mrl-bg)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)]"
                          >
                            {copiedHash === "original" ? (
                              <>
                                <CheckIcon className="h-3 w-3 text-[var(--mrl-ink)]" />
                                <span className="text-[var(--mrl-ink)]">Copied</span>
                              </>
                            ) : (
                              <>
                                <CopyIcon className="h-3 w-3 text-[var(--mrl-ink-secondary)]" />
                                <span>Copy SHA-256</span>
                              </>
                            )}
                          </button>
                        </div>
                      ) : (
                        <span className="font-mono text-[var(--mrl-ink-secondary)]">-</span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      {result.cleaned_sha256 ? (
                        <div className="space-y-1.5">
                          <code className="block break-all font-mono text-[11px] leading-4 text-[var(--mrl-ink)]">
                            {result.cleaned_sha256}
                          </code>
                          <button
                            type="button"
                            onClick={() =>
                              void handleCopyHash(
                                "cleaned",
                                result.cleaned_sha256
                              )
                            }
                            aria-label="Copy cleaned SHA-256 hash"
                            className="inline-flex min-h-7 items-center gap-1 rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface)] px-2.5 py-1 text-[11px] font-medium text-[var(--mrl-ink-secondary)] transition-colors hover:bg-[var(--mrl-bg)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)]"
                          >
                            {copiedHash === "cleaned" ? (
                              <>
                                <CheckIcon className="h-3 w-3 text-[var(--mrl-ink)]" />
                                <span className="text-[var(--mrl-ink)]">Copied</span>
                              </>
                            ) : (
                              <>
                                <CopyIcon className="h-3 w-3 text-[var(--mrl-ink-secondary)]" />
                                <span>Copy SHA-256</span>
                              </>
                            )}
                          </button>
                        </div>
                      ) : (
                        <span className="font-mono text-[var(--mrl-ink-secondary)]">-</span>
                      )}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>

          {copyError && (
            <p role="status" className="mt-2 text-xs text-[var(--mrl-ink)]">
              {copyError}
            </p>
          )}

          {/* Optional explicit cleaned-file handoff to Metadata Inspector */}
          <div className="mrl-panel-muted mt-5 p-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-start gap-2.5">
                <InspectorIcon className="mt-0.5 h-4 w-4 shrink-0 text-[var(--mrl-ink)]" />
                <div>
                  <p className="text-xs font-semibold text-[var(--mrl-ink)]">
                    Inspect Cleaned Output
                  </p>
                  <p className="mt-0.5 text-xs text-[var(--mrl-ink-secondary)]">
                    Optionally load the cleaned image into Metadata Inspector to
                    review every retained tag. Your current staged original
                    remains untouched unless you confirm replacing the active
                    workspace file.
                  </p>
                </div>
              </div>

              {!showInspectConfirm && (
                <div className="flex flex-wrap items-center gap-2">
                  {originalFile && (
                    <button
                      type="button"
                      disabled={isLoadingCompare || isLoadingInspector}
                      onClick={() => void handleOpenInCompare()}
                      className="mrl-btn-secondary shrink-0"
                    >
                      {isLoadingCompare ? (
                        <Spinner className="h-3.5 w-3.5" />
                      ) : (
                        <CompareIcon className="h-3.5 w-3.5 text-[var(--mrl-ink-secondary)]" />
                      )}
                      {isLoadingCompare
                        ? "Loading Compare..."
                        : "Compare Original vs Cleaned"}
                    </button>
                  )}
                  <button
                    type="button"
                    disabled={isLoadingCompare || isLoadingInspector}
                    onClick={() => {
                      setInspectHandoffError(null);
                      setShowInspectConfirm(true);
                    }}
                    className="mrl-btn-secondary shrink-0"
                  >
                    Inspect Cleaned Output
                    <ArrowRightIcon className="h-3.5 w-3.5 text-[var(--mrl-ink-secondary)]" />
                  </button>
                </div>
              )}
            </div>

            {inspectHandoffError && !showInspectConfirm && (
              <p
                role="alert"
                className="mt-2 rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-3 py-2 text-xs text-[var(--mrl-ink)]"
              >
                {inspectHandoffError}
              </p>
            )}

            {showInspectConfirm && (
              <div
                role="region"
                aria-label="Confirm workspace file switch"
                className="mrl-animate-enter mt-3 rounded-md border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface)] p-3.5"
              >
                <p className="text-xs leading-5 text-[var(--mrl-ink-secondary)]">
                  Confirm switching the active workspace file to{" "}
                  <span className="font-mono font-semibold text-[var(--mrl-ink)]">
                    {outputFilename}
                  </span>
                  ? This retrieves the cleaned image from the download endpoint
                  and replaces{" "}
                  <span className="font-mono text-[var(--mrl-ink)]">
                    {result.original_filename}
                  </span>{" "}
                  as the staged file in browser memory before opening Metadata
                  Inspector.
                </p>

                {inspectHandoffError && (
                  <p
                    role="alert"
                    className="mt-2 rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-3 py-2 text-xs text-[var(--mrl-ink)]"
                  >
                    {inspectHandoffError}
                  </p>
                )}

                <div className="mt-3 flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    disabled={isLoadingInspector}
                    onClick={() => void handleConfirmInspectCleaned()}
                    className="mrl-btn-primary"
                  >
                    {isLoadingInspector && <Spinner className="h-3.5 w-3.5" />}
                    {isLoadingInspector
                      ? "Loading Cleaned Output..."
                      : "Load & Open in Inspector"}
                  </button>
                  <button
                    type="button"
                    disabled={isLoadingInspector}
                    onClick={() => {
                      setShowInspectConfirm(false);
                      setInspectHandoffError(null);
                    }}
                    className="mrl-btn-secondary"
                  >
                    Keep Original Staged
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      </section>

      {/* Step 04: Post-Clean Verification */}
      <section
        aria-labelledby="verification-section-heading"
        className="mrl-panel overflow-hidden"
      >
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--mrl-border)] px-5 py-4">
          <div className="flex items-start gap-2.5">
            <span className="mt-0.5 inline-flex h-5 shrink-0 items-center rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-1.5 font-mono text-[11px] font-semibold tabular-nums text-[var(--mrl-ink)]">
              04
            </span>
            <div>
              <h2
                id="verification-section-heading"
                className="text-sm font-semibold text-[var(--mrl-ink)]"
              >
                Verification
              </h2>
              <p className="mt-0.5 text-xs text-[var(--mrl-ink-secondary)]">
                Verified by re-inspecting the cleaned output file.
              </p>
            </div>
          </div>

          <StatusBadge
            variant={verificationStatus.variant}
            label={verificationStatus.label}
            showDot
          />
        </div>

        <div className="space-y-5 p-5">
          {/* Four clear verification checks */}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div className="mrl-panel-muted p-3.5">
              <div className="flex items-center justify-between gap-2">
                <p className="mrl-section-kicker">Post-Clean Inspection</p>
                <StatusBadge
                  variant={result.verification.verified ? "connected" : "offline"}
                  label={result.verification.verified ? "Succeeded" : "Failed"}
                />
              </div>
              <p className="mt-2 text-xs font-medium text-[var(--mrl-ink)]">
                {result.verification.verified
                  ? "Output re-inspected cleanly"
                  : "Verification check incomplete"}
              </p>
            </div>

            <div className="mrl-panel-muted p-3.5">
              <div className="flex items-center justify-between gap-2">
                <p className="mrl-section-kicker">Image Dimensions</p>
                <StatusBadge
                  variant={
                    result.verification.dimensions_preserved
                      ? "connected"
                      : "offline"
                  }
                  label={
                    result.verification.dimensions_preserved
                      ? "Preserved"
                      : "Changed"
                  }
                />
              </div>
              <p className="mt-2 font-mono text-xs font-medium tabular-nums text-[var(--mrl-ink)]">
                {result.verification.cleaned_dimensions ?? "Not reported"}
              </p>
            </div>

            <div className="mrl-panel-muted p-3.5">
              <div className="flex items-center justify-between gap-2">
                <p className="mrl-section-kicker">Identifying Metadata</p>
                <StatusBadge
                  variant={identifyingRemovedState.tone}
                  label={identifyingRemovedState.label}
                />
              </div>
              <p className="mt-2 text-xs font-medium text-[var(--mrl-ink)]">
                {identifyingRemovedState.detail}
              </p>
            </div>

            <div className="mrl-panel-muted p-3.5">
              <div className="flex items-center justify-between gap-2">
                <p className="mrl-section-kicker">Remaining Metadata</p>
                <StatusBadge
                  variant={remainingMetadataState.tone}
                  label={remainingMetadataState.label}
                />
              </div>
              <p className="mt-2 text-xs font-medium text-[var(--mrl-ink)]">
                {remainingMetadataState.detail}
              </p>
            </div>
          </div>

          {/* Categories processed vs removed vs remaining */}
          <div className="grid grid-cols-1 gap-4 border-t border-[var(--mrl-border)] pt-4 sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <p className="mrl-section-kicker">
                Categories Processed ({result.categories_processed.length})
              </p>
              <CategoryTagList
                items={result.categories_processed}
                emptyLabel="None"
              />
            </div>

            <div>
              <p className="mrl-section-kicker">
                Categories Removed ({result.categories_removed.length})
              </p>
              <CategoryTagList
                items={result.categories_removed}
                emptyLabel="No identifying categories found in original"
                tone="removed"
              />
            </div>

            <div>
              <p className="mrl-section-kicker">
                Categories Remaining ({result.categories_remaining.length})
              </p>
              <CategoryTagList
                items={result.categories_remaining}
                emptyLabel="None detected"
                tone="remaining"
              />
            </div>

            <div>
              <p className="mrl-section-kicker">
                Categories Not Verified ({result.categories_not_verified.length})
              </p>
              <CategoryTagList
                items={result.categories_not_verified}
                emptyLabel="All categories verified"
                tone="unverified"
              />
            </div>
          </div>

          {result.verification.remaining_identifying_tags.length > 0 && (
            <div className="rounded-md border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] p-3.5">
              <p className="text-xs font-semibold text-[var(--mrl-ink)]">
                Remaining Identifying / Descriptive Tags (
                {result.verification.remaining_identifying_tags.length})
              </p>
              <ul className="mt-2 flex flex-wrap gap-1.5 font-mono text-[11px] text-[var(--mrl-ink)]">
                {result.verification.remaining_identifying_tags.map((tag) => (
                  <li
                    key={tag}
                    className="rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface)] px-2 py-0.5"
                  >
                    {tag}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {/* ICC Profile Verification & Retained Technical Tags side by side */}
          <div className="grid grid-cols-1 gap-4 border-t border-[var(--mrl-border)] pt-4 lg:grid-cols-3">
            <div className="mrl-panel-muted p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-xs font-semibold text-[var(--mrl-ink)]">
                  ICC Color Profile Verification
                </h3>
                <StatusBadge
                  variant={iccStatus.variant}
                  label={iccStatus.label}
                />
              </div>
              <dl className="mt-3 space-y-2 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <dt className="text-[var(--mrl-ink-secondary)]">Policy</dt>
                  <dd className="font-mono text-[var(--mrl-ink)]">
                    {result.icc_profile_handling.requested_action === "preserve"
                      ? "Preserve"
                      : "Remove"}
                  </dd>
                </div>
                <div className="flex items-center justify-between gap-2">
                  <dt className="text-[var(--mrl-ink-secondary)]">Original / Cleaned</dt>
                  <dd className="font-mono text-[var(--mrl-ink)]">
                    {result.icc_profile_handling.original_present
                      ? "Present"
                      : "None"}{" "}
                    →{" "}
                    {result.icc_profile_handling.cleaned_present
                      ? "Present"
                      : "None"}
                  </dd>
                </div>
              </dl>
              <p className="mt-2 border-t border-[var(--mrl-border)] pt-2 text-[11px] leading-4 text-[var(--mrl-ink-secondary)]">
                {iccStatus.description}
              </p>
            </div>

            <div className="mrl-panel-muted p-4 lg:col-span-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-xs font-semibold text-[var(--mrl-ink)]">
                  Technical &amp; Container Tags Retained (
                  {result.verification.technical_tags_retained.length})
                </h3>
                {result.verification.technical_tags_retained.length > 0 && (
                  <button
                    type="button"
                    onClick={() => setShowTechnicalTags((prev) => !prev)}
                    aria-expanded={showTechnicalTags}
                    className="rounded text-[11px] font-medium text-[var(--mrl-ink)] hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)]"
                  >
                    {showTechnicalTags
                      ? "Hide technical tags"
                      : "Show technical tags"}
                  </button>
                )}
              </div>
              <p className="mt-1.5 text-[11px] leading-4 text-[var(--mrl-ink-secondary)]">
                Structural tags (such as File attributes, Composite geometry,
                JFIF/Adobe container flags, or preserved ICC profile metadata)
                are retained for image decoding and display. They are excluded
                from identifying metadata counts.
              </p>

              {showTechnicalTags &&
                result.verification.technical_tags_retained.length > 0 && (
                  <ul className="mrl-animate-enter mt-3 flex flex-wrap gap-1.5 border-t border-[var(--mrl-border)] pt-3 font-mono text-[11px] text-[var(--mrl-ink-secondary)]">
                    {result.verification.technical_tags_retained.map((tag) => (
                      <li
                        key={tag}
                        className="rounded border border-[var(--mrl-border)] bg-[var(--mrl-surface)] px-2 py-0.5"
                      >
                        {tag}
                      </li>
                    ))}
                  </ul>
                )}
            </div>
          </div>

          {(result.warnings.length > 0 || result.limitations.length > 0) && (
            <div className="space-y-3 border-t border-[var(--mrl-border)] pt-4">
              {result.warnings.length > 0 && (
                <div className="rounded-md border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] p-3.5">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--mrl-ink)]">
                    Processing Warnings
                  </h3>
                  <ul className="mt-1.5 list-disc space-y-1 pl-5 text-xs text-[var(--mrl-ink)]">
                    {result.warnings.map((warning, idx) => (
                      <li key={idx}>{warning}</li>
                    ))}
                  </ul>
                </div>
              )}

              {result.limitations.length > 0 && (
                <div>
                  <h3 className="mrl-section-kicker">Scope &amp; Limitations</h3>
                  <ul className="mt-1.5 list-disc space-y-1 pl-5 text-xs leading-5 text-[var(--mrl-ink-secondary)]">
                    {result.limitations.map((item, idx) => (
                      <li key={idx}>{item}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
