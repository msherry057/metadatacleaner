"use client";

import { calculateSizeReduction } from "@/lib/clean-format";
import { useCleanedOutputActions } from "@/lib/cleaner-handoff";
import { formatFileSize } from "@/lib/file-utils";
import {
  getPdfCleaningStatusPresentation,
  getPdfVerificationStatusPresentation,
} from "@/lib/pdf-format";
import type { PdfCleanResponse } from "@/lib/pdf-types";
import { CopyButton } from "@/components/ui/copy-button";
import {
  CompareIcon,
  DownloadIcon,
  InspectorIcon,
} from "@/components/ui/icons";
import { Spinner } from "@/components/ui/spinner";
import { StatusBadge } from "@/components/ui/status-badge";

export function PdfCleanerResults({
  result,
  originalFile = null,
  onRecleanRequested,
}: {
  result: PdfCleanResponse;
  originalFile?: File | null;
  onRecleanRequested?: () => void;
}) {
  const cleaningStatus = getPdfCleaningStatusPresentation(result);
  const verificationStatus = getPdfVerificationStatusPresentation(
    result.verification
  );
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
    handleDownload: handleDownloadPdf,
    handleOpenInInspector,
    handleOpenInCompare,
  } = useCleanedOutputActions({
    downloadToken: result.download.download_token,
    outputFilename,
    mimeType: "application/pdf",
    originalFile,
    domainLabel: "PDF",
  });

  return (
    <div className="mrl-panel-reveal space-y-6">
      {/* Cleaning Results Overview & Actions */}
      <section
        aria-labelledby="pdf-clean-results-heading"
        className="mrl-panel overflow-hidden"
      >
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--mrl-border)] px-5 py-3.5">
          <div>
            <div className="flex items-center gap-2">
              <span className="inline-flex h-5 items-center rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-1.5 font-mono text-[11px] font-semibold text-[var(--mrl-ink)]">
                03
              </span>
              <h2
                id="pdf-clean-results-heading"
                className="text-sm font-semibold text-[var(--mrl-ink)]"
              >
                PDF Cleaning Results
              </h2>
            </div>
            <p className="mt-0.5 text-xs text-[var(--mrl-ink-secondary)]">
              Non-incremental PDF cleaning · Token expires in ~{expiresMinutes}{" "}
              min
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge
              variant={cleaningStatus.variant}
              label={cleaningStatus.label}
              showDot
            />
            <StatusBadge
              variant={verificationStatus.variant}
              label={verificationStatus.label}
            />
          </div>
        </div>

        <div className="space-y-4 p-4 sm:p-5">
          <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/60 p-3.5 text-xs">
            <p className="font-semibold text-[var(--mrl-ink)]">
              {cleaningStatus.headline}
            </p>
            <p className="mt-1 text-[var(--mrl-ink-secondary)]">{verificationStatus.summary}</p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              onClick={() => void handleDownloadPdf()}
              disabled={isDownloading}
              className="mrl-btn-primary"
            >
              {isDownloading ? (
                <Spinner className="h-4 w-4 text-current" />
              ) : (
                <DownloadIcon className="h-4 w-4" />
              )}
              <span>
                {isDownloading ? "Downloading..." : "Download Cleaned PDF"}
              </span>
            </button>

            <button
              type="button"
              onClick={() => void handleOpenInInspector()}
              disabled={isLoadingInspector || isLoadingCompare}
              className="mrl-btn-secondary"
            >
              {isLoadingInspector ? (
                <Spinner className="h-4 w-4" />
              ) : (
                <InspectorIcon className="h-4 w-4" />
              )}
              <span>
                {isLoadingInspector
                  ? "Opening in Inspector..."
                  : "Open Cleaned PDF in Inspector"}
              </span>
            </button>

            {originalFile && (
              <button
                type="button"
                onClick={() => void handleOpenInCompare()}
                disabled={isLoadingInspector || isLoadingCompare}
                className="mrl-btn-secondary"
              >
                {isLoadingCompare ? (
                  <Spinner className="h-4 w-4" />
                ) : (
                  <CompareIcon className="h-4 w-4" />
                )}
                <span>
                  {isLoadingCompare
                    ? "Loading Compare..."
                    : "Compare Original vs Cleaned"}
                </span>
              </button>
            )}

            {onRecleanRequested && (
              <button
                type="button"
                onClick={onRecleanRequested}
                className="mrl-btn-secondary"
              >
                Clean PDF Again
              </button>
            )}
          </div>

          {downloadError && (
            <div
              role="alert"
              className="rounded-md border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-3.5 py-2.5 text-xs text-[var(--mrl-ink)]"
            >
              {downloadError}
            </div>
          )}

          {inspectHandoffError && (
            <div
              role="alert"
              className="rounded-md border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-3.5 py-2.5 text-xs text-[var(--mrl-ink)]"
            >
              {inspectHandoffError}
            </div>
          )}

          <dl className="grid grid-cols-1 gap-4 rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)] p-4 sm:grid-cols-2">
            <div className="min-w-0">
              <dt className="mrl-section-kicker">Original File</dt>
              <dd className="mt-1 truncate font-mono text-xs font-semibold text-[var(--mrl-ink)]">
                {result.original_filename}
              </dd>
              <dd className="mt-0.5 font-mono text-[11px] text-[var(--mrl-ink-secondary)] tabular-nums">
                {formatFileSize(result.original_size_bytes)} (
                {result.original_size_bytes.toLocaleString()} B)
              </dd>
              <div className="mt-2 flex items-center justify-between gap-2">
                <span className="text-[10px] font-medium uppercase text-[var(--mrl-ink-secondary)]">
                  Original SHA-256
                </span>
                <CopyButton
                  value={result.original_sha256}
                  label="Copy SHA-256"
                />
              </div>
              <dd className="mt-0.5 break-all font-mono text-[11px] text-[var(--mrl-ink-secondary)]">
                {result.original_sha256}
              </dd>
            </div>

            <div className="min-w-0 border-t border-[var(--mrl-border)] pt-3 sm:border-l sm:border-t-0 sm:pl-4 sm:pt-0">
              <dt className="mrl-section-kicker">Cleaned Output File</dt>
              <dd className="mt-1 truncate font-mono text-xs font-semibold text-[var(--mrl-ink)]">
                {outputFilename}
              </dd>
              <dd className="mt-0.5 font-mono text-[11px] text-[var(--mrl-ink-secondary)] tabular-nums">
                {formatFileSize(result.cleaned_size_bytes)} (
                {result.cleaned_size_bytes.toLocaleString()} B
                {sizeSummary.calculable
                  ? ` · ${sizeSummary.deltaFormatted}, ${sizeSummary.percentFormatted}`
                  : ""}
                )
              </dd>
              <div className="mt-2 flex items-center justify-between gap-2">
                <span className="text-[10px] font-medium uppercase text-[var(--mrl-ink-secondary)]">
                  Cleaned SHA-256
                </span>
                <CopyButton value={result.cleaned_sha256} label="Copy SHA-256" />
              </div>
              <dd className="mt-0.5 break-all font-mono text-[11px] text-[var(--mrl-ink-secondary)]">
                {result.cleaned_sha256}
              </dd>
            </div>
          </dl>
        </div>
      </section>

      {/* Step 04: Verification & Before/After Target Summary */}
      <section
        aria-labelledby="pdf-clean-verify-heading"
        className="mrl-panel overflow-hidden"
      >
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)] px-5 py-3">
          <div className="flex items-center gap-2">
            <span className="inline-flex h-5 items-center rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-1.5 font-mono text-[11px] font-semibold text-[var(--mrl-ink)]">
              04
            </span>
            <h3
              id="pdf-clean-verify-heading"
              className="text-sm font-semibold text-[var(--mrl-ink)]"
            >
              Post-Clean Verification & Signature Impact
            </h3>
          </div>
          <StatusBadge
            variant={verificationStatus.variant}
            label={verificationStatus.label}
          />
        </div>

        <div className="space-y-4 p-4 sm:p-5">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
            <div className="rounded border border-[var(--mrl-border)] p-3">
              <p className="mrl-section-kicker">Page Count</p>
              <p className="mt-1 font-mono text-xs font-semibold text-[var(--mrl-ink)]">
                {result.verification.original_page_count ?? "?"} →{" "}
                {result.verification.cleaned_page_count ?? "?"}
              </p>
              <p className="mt-0.5 text-[11px] text-[var(--mrl-ink-secondary)]">
                {result.verification.page_count_preserved
                  ? "Preserved"
                  : "Mismatch"}
              </p>
            </div>

            <div className="rounded border border-[var(--mrl-border)] p-3">
              <p className="mrl-section-kicker">Identifying Tags</p>
              <p className="mt-1 font-mono text-xs font-semibold text-[var(--mrl-ink)]">
                {result.verification.original_identifying_tag_count} →{" "}
                {result.verification.cleaned_identifying_tag_count}
              </p>
              <p className="mt-0.5 text-[11px] text-[var(--mrl-ink-secondary)]">Before → After</p>
            </div>

            <div className="rounded border border-[var(--mrl-border)] p-3">
              <p className="mrl-section-kicker">Extra XMP Streams</p>
              <p className="mt-1 font-mono text-xs font-semibold text-[var(--mrl-ink)]">
                {result.verification.original_non_catalog_metadata_streams} →{" "}
                {result.verification.cleaned_non_catalog_metadata_streams}
              </p>
              <p className="mt-0.5 text-[11px] text-[var(--mrl-ink-secondary)]">Non-catalog</p>
            </div>

            <div className="rounded border border-[var(--mrl-border)] p-3">
              <p className="mrl-section-kicker">PieceInfo Dicts</p>
              <p className="mt-1 font-mono text-xs font-semibold text-[var(--mrl-ink)]">
                {result.verification.original_piece_info_count} →{" "}
                {result.verification.cleaned_piece_info_count}
              </p>
              <p className="mt-0.5 text-[11px] text-[var(--mrl-ink-secondary)]">App state</p>
            </div>

            <div className="rounded border border-[var(--mrl-border)] p-3">
              <p className="mrl-section-kicker">Attachments</p>
              <p className="mt-1 font-mono text-xs font-semibold text-[var(--mrl-ink)]">
                {result.verification.original_attachment_count} →{" "}
                {result.verification.cleaned_attachment_count}
              </p>
              <p className="mt-0.5 text-[11px] text-[var(--mrl-ink-secondary)]">
                {result.options_applied.embedded_files_removed
                  ? "Removed"
                  : "Preserved"}
              </p>
            </div>
          </div>

          <div className="grid gap-3 rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-bg)] p-3.5 text-xs sm:grid-cols-2 lg:grid-cols-3">
            <div>
              DocInfo (/Info):{" "}
              <strong>
                {result.options_applied.doc_info_cleared
                  ? "Cleared"
                  : "Preserved"}
              </strong>
            </div>
            <div>
              Catalog XMP:{" "}
              <strong>
                {result.options_applied.catalog_xmp_cleared
                  ? "Cleared"
                  : "Preserved"}
              </strong>
            </div>
            <div>
              Extra /Metadata Streams:{" "}
              <strong>
                {result.options_applied.object_xmp_streams_cleared
                  ? "Cleared"
                  : "Preserved"}
              </strong>
            </div>
            <div>
              /PieceInfo:{" "}
              <strong>
                {result.options_applied.piece_info_cleared
                  ? "Cleared"
                  : "Preserved"}
              </strong>
            </div>
            <div>
              Embedded Files:{" "}
              <strong>
                {result.options_applied.embedded_files_removed
                  ? "Removed"
                  : "Preserved"}
              </strong>
            </div>
            <div>
              Non-Incremental Rewrite:{" "}
              <strong>
                {result.verification.non_incremental_verified
                  ? "Verified (single %%EOF)"
                  : "Check warning"}
              </strong>
            </div>
          </div>

          {/* Signature Impact */}
          <div
            className={`rounded-md border p-3.5 text-xs ${
              result.signature_impact.had_signatures
                ? "border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] text-[var(--mrl-ink)]"
                : "border-[var(--mrl-border)] bg-[var(--mrl-surface)] text-[var(--mrl-ink-secondary)]"
            }`}
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="font-semibold">Digital Signature Impact</p>
              <StatusBadge
                variant={
                  result.signature_impact.signatures_stripped_or_invalidated
                    ? "checking"
                    : "planned"
                }
                label={
                  result.signature_impact.signatures_stripped_or_invalidated
                    ? "Signatures Invalidated / Cleared"
                    : "No Signatures Present"
                }
              />
            </div>
            <p className="mt-1 leading-5">{result.signature_impact.note}</p>
          </div>

          {result.verification.unverified_checks.length > 0 && (
            <div
              role="note"
              className="rounded-md border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] p-3.5 text-xs text-[var(--mrl-ink)]"
            >
              <p className="font-semibold">
                Limited / Unverified Checks (Partial Verification)
              </p>
              <ul className="mt-1 list-disc space-y-1 pl-4">
                {result.verification.unverified_checks.map((item, i) => (
                  <li key={`${i}-${item.slice(0, 20)}`}>{item}</li>
                ))}
              </ul>
            </div>
          )}

          {result.verification.remaining_identifying_tags.length > 0 && (
            <div
              role="alert"
              className="rounded-md border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] p-3.5 text-xs text-[var(--mrl-ink)]"
            >
              <p className="font-semibold">Remaining Items After Rewrite</p>
              <ul className="mt-1 list-disc space-y-1 pl-4">
                {result.verification.remaining_identifying_tags.map((item, i) => (
                  <li key={`${i}-${item.slice(0, 20)}`}>{item}</li>
                ))}
              </ul>
            </div>
          )}

          {result.warnings.length > 0 && (
            <div className="rounded-md border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] p-3.5 text-xs text-[var(--mrl-ink)]">
              <p className="font-semibold">Warnings</p>
              <ul className="mt-1 list-disc space-y-1 pl-4">
                {result.warnings.map((w, i) => (
                  <li key={`${i}-${w.slice(0, 20)}`}>{w}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </section>

      <section className="mrl-panel-muted p-4 text-xs text-[var(--mrl-ink-secondary)]">
        <p className="font-semibold text-[var(--mrl-ink)]">
          PDF Cleaning Scope & Limitations
        </p>
        <ul className="mt-1.5 list-disc space-y-1 pl-4">
          {result.limitations.map((lim, i) => (
            <li key={`${i}-${lim.slice(0, 20)}`}>{lim}</li>
          ))}
        </ul>
      </section>
    </div>
  );
}
