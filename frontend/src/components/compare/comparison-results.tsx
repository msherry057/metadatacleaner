"use client";

import { useState } from "react";
import { useManagedBlobDownload } from "@/lib/blob-download";
import { formatCategoryLabel } from "@/lib/clean-format";
import {
  buildComparisonExportFilename,
  formatCompareByteDelta,
  getComparisonVerdictPresentation,
  getIccComparisonPresentation,
  getTechnicalStatusPresentation,
} from "@/lib/compare-format";
import type { ImageCompareResponse } from "@/lib/compare-types";
import { formatFileSize } from "@/lib/file-utils";
import { CopyButton } from "@/components/ui/copy-button";
import { DownloadIcon } from "@/components/ui/icons";
import { StatusBadge } from "@/components/ui/status-badge";
import { MetadataDiffTable } from "@/components/compare/metadata-diff-table";

function CategoryBadgeList({
  items,
  emptyLabel,
  tone = "neutral",
}: {
  items: string[];
  emptyLabel: string;
  tone?: "neutral" | "removed" | "remaining" | "added";
}) {
  if (items.length === 0) {
    return <p className="mt-1.5 text-xs text-[var(--mrl-ink-secondary)]">{emptyLabel}</p>;
  }

  const chipClass =
    tone === "removed"
      ? "border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] text-[var(--mrl-ink)]"
      : tone === "remaining"
        ? "border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] text-[var(--mrl-ink)]"
        : tone === "added"
          ? "border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] text-[var(--mrl-ink)]"
          : "border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)] text-[var(--mrl-ink-secondary)]";

  return (
    <div className="mt-1.5 flex flex-wrap gap-1.5">
      {items.map((item) => (
        <span
          key={item}
          className={`inline-flex items-center rounded border px-2 py-0.5 text-[11px] font-medium ${chipClass}`}
        >
          {formatCategoryLabel(item)}
        </span>
      ))}
    </div>
  );
}

function formatTechnicalCell(value: unknown): string {
  if (value === null || value === undefined || value === "") {
    return "-";
  }
  if (typeof value === "number") {
    return Number.isInteger(value) ? value.toLocaleString() : String(value);
  }
  return String(value);
}

export function ComparisonResults({
  result,
}: {
  result: ImageCompareResponse;
}) {
  const { triggerDownload } = useManagedBlobDownload();
  const [techExpanded, setTechExpanded] = useState(true);

  const verdict = getComparisonVerdictPresentation(result);
  const iccPres = getIccComparisonPresentation(
    result.technical.icc_profile_status
  );

  const handleExportJson = () => {
    const jsonText = JSON.stringify(result, null, 2);
    const blob = new Blob([jsonText], { type: "application/json" });
    triggerDownload(
      blob,
      buildComparisonExportFilename(
        result.file_a.file.filename,
        result.file_b.file.filename
      )
    );
  };

  const privacyTrendLabel = result.privacy.all_identifying_metadata_removed
    ? "All identifying metadata removed"
    : result.privacy.identifying_metadata_reduced
      ? "Identifying metadata reduced"
      : result.privacy.identifying_metadata_increased
        ? "Identifying metadata increased"
        : "No identifying count change";

  const privacyTrendVariant = result.privacy.all_identifying_metadata_removed
    ? "connected"
    : result.privacy.identifying_metadata_reduced
      ? "available"
      : result.privacy.identifying_metadata_increased
        ? "checking"
        : "planned";

  return (
    <div className="space-y-6">
      {/* 1. Comparison Overview */}
      <section
        aria-labelledby="compare-overview-heading"
        className="mrl-panel overflow-hidden"
      >
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--mrl-border)] px-5 py-3.5">
          <div>
            <div className="flex items-center gap-2">
              <span className="inline-flex h-5 items-center rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-1.5 font-mono text-[11px] font-semibold text-[var(--mrl-ink)]">
                02
              </span>
              <h2
                id="compare-overview-heading"
                className="text-sm font-semibold text-[var(--mrl-ink)]"
              >
                Comparison Overview
              </h2>
            </div>
            <p className="mt-0.5 text-xs text-[var(--mrl-ink-secondary)]">
              {result.engine.name} {result.engine.version} · Side-by-side binary
              digest and tag summary
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge
              variant={verdict.variant}
              label={verdict.label}
              showDot
            />
            <button
              type="button"
              onClick={handleExportJson}
              className="mrl-btn-secondary min-h-8 px-2.5 py-1 text-xs"
            >
              <DownloadIcon className="h-3.5 w-3.5" />
              Export JSON
            </button>
          </div>
        </div>

        <div className="space-y-5 p-4 sm:p-5">
          <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/60 p-3.5">
            <p className="text-xs font-medium text-[var(--mrl-ink)]">
              {verdict.description}
            </p>
          </div>

          {/* Primary verification strip */}
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
            <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)] p-3">
              <p className="mrl-section-kicker">Binary Equality</p>
              <p className="mt-1.5 font-mono text-sm font-semibold text-[var(--mrl-ink)]">
                {result.binary.binary_equal ? "Identical" : "Different"}
              </p>
            </div>

            <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)] p-3">
              <p className="mrl-section-kicker">SHA-256 Match</p>
              <p className="mt-1.5 font-mono text-sm font-semibold text-[var(--mrl-ink)]">
                {result.binary.sha256_match ? "Match" : "Mismatch"}
              </p>
            </div>

            <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)] p-3">
              <p className="mrl-section-kicker">Removed Tags</p>
              <p className="mt-1.5 font-mono text-sm font-semibold tabular-nums text-[var(--mrl-ink)]">
                {result.summary.removed_count}
              </p>
            </div>

            <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)] p-3">
              <p className="mrl-section-kicker">Added Tags</p>
              <p className="mt-1.5 font-mono text-sm font-semibold tabular-nums text-[var(--mrl-ink)]">
                {result.summary.added_count}
              </p>
            </div>

            <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)] p-3">
              <p className="mrl-section-kicker">Changed Tags</p>
              <p className="mt-1.5 font-mono text-sm font-semibold tabular-nums text-[var(--mrl-ink)]">
                {result.summary.changed_count}
              </p>
            </div>

            <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)] p-3">
              <p className="mrl-section-kicker">Identical Tags</p>
              <p className="mt-1.5 font-mono text-sm font-semibold tabular-nums text-[var(--mrl-ink)]">
                {result.summary.identical_count}
              </p>
            </div>
          </div>

          {/* Side-by-side SHA-256 & File Size Summary */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            {[
              { label: "File A", side: result.file_a },
              { label: "File B", side: result.file_b },
            ].map(({ label, side }) => (
              <div
                key={label}
                className="min-w-0 rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)] p-3.5"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="mrl-section-kicker">{label}</p>
                  <span className="font-mono text-[11px] text-[var(--mrl-ink-secondary)] tabular-nums">
                    {side.file.detected_format} ·{" "}
                    {formatFileSize(side.file.size_bytes)} ·{" "}
                    {side.counts.total_tags} tags
                  </span>
                </div>
                <p
                  title={side.file.filename}
                  className="mt-1 break-all font-mono text-xs font-semibold text-[var(--mrl-ink)]"
                >
                  {side.file.filename}
                </p>
                <div className="mt-2.5 flex flex-wrap items-center gap-2 rounded border border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/60 px-2.5 py-2">
                  <span className="text-[10.5px] font-semibold uppercase tracking-wider text-[var(--mrl-ink-secondary)]">
                    SHA-256
                  </span>
                  <code className="min-w-0 flex-1 break-all font-mono text-[11px] text-[var(--mrl-ink)]">
                    {side.sha256}
                  </code>
                  <CopyButton value={side.sha256} label={`Copy ${label} SHA-256`} />
                </div>
              </div>
            ))}
          </div>

          <p className="text-xs text-[var(--mrl-ink-secondary)] tabular-nums">
            Size delta (File B vs File A):{" "}
            <span className="font-mono font-medium text-[var(--mrl-ink)]">
              {formatCompareByteDelta(result.binary.size_delta_bytes)}
            </span>
          </p>
        </div>
      </section>

      {/* Warnings Banner (when present) */}
      {result.warnings.length > 0 && (
        <section
          aria-label="Comparison warnings"
          className="rounded-md border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] p-4 text-xs text-[var(--mrl-ink)]"
        >
          <p className="font-semibold">Comparison Notes &amp; Warnings</p>
          <ul className="mt-1.5 list-disc space-y-1 pl-4">
            {result.warnings.map((warning) => (
              <li key={warning}>{warning}</li>
            ))}
          </ul>
        </section>
      )}

      {/* 2. Privacy Comparison */}
      <section
        aria-labelledby="compare-privacy-heading"
        className="mrl-panel overflow-hidden"
      >
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--mrl-border)] px-5 py-3.5">
          <div>
            <div className="flex items-center gap-2">
              <span className="inline-flex h-5 items-center rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-1.5 font-mono text-[11px] font-semibold text-[var(--mrl-ink)]">
                03
              </span>
              <h2
                id="compare-privacy-heading"
                className="text-sm font-semibold text-[var(--mrl-ink)]"
              >
                Privacy Metadata Comparison
              </h2>
            </div>
            <p className="mt-0.5 text-xs text-[var(--mrl-ink-secondary)]">
              Identifying metadata tags and category changes between File A and
              File B (excluding container/technical tags).
            </p>
          </div>

          <StatusBadge
            variant={privacyTrendVariant}
            label={privacyTrendLabel}
            showDot
          />
        </div>

        <div className="space-y-4 p-4 sm:p-5">
          <p className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/60 p-3 text-xs text-[var(--mrl-ink)]">
            {result.privacy.summary_note}
          </p>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)] p-3">
              <p className="mrl-section-kicker">Identifying Tags (File A)</p>
              <p className="mt-1.5 font-mono text-sm font-semibold tabular-nums text-[var(--mrl-ink)]">
                {result.privacy.identifying_tags_a}
              </p>
            </div>

            <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)] p-3">
              <p className="mrl-section-kicker">Identifying Tags (File B)</p>
              <p className="mt-1.5 font-mono text-sm font-semibold tabular-nums text-[var(--mrl-ink)]">
                {result.privacy.identifying_tags_b}
              </p>
            </div>

            <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)] p-3">
              <p className="mrl-section-kicker">Net Identifying Delta</p>
              <p className="mt-1.5 font-mono text-sm font-semibold tabular-nums text-[var(--mrl-ink)]">
                {result.privacy.identifying_tags_delta > 0
                  ? `+${result.privacy.identifying_tags_delta}`
                  : result.privacy.identifying_tags_delta}
              </p>
            </div>

            <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)] p-3">
              <p className="mrl-section-kicker">GPS Status</p>
              <p className="mt-1.5 text-xs font-semibold text-[var(--mrl-ink)]">
                {result.privacy.gps_removed
                  ? "GPS removed in File B"
                  : result.privacy.gps_present_a && result.privacy.gps_present_b
                    ? "GPS present in both files"
                    : !result.privacy.gps_present_a &&
                        result.privacy.gps_present_b
                      ? "GPS added in File B"
                      : "GPS not present in either file"}
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)] p-3.5">
              <p className="mrl-section-kicker">Categories Removed</p>
              <CategoryBadgeList
                items={result.privacy.categories_removed}
                emptyLabel="No identifying categories removed."
                tone="removed"
              />
            </div>

            <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)] p-3.5">
              <p className="mrl-section-kicker">Categories Still Present</p>
              <CategoryBadgeList
                items={result.privacy.categories_still_present}
                emptyLabel="No shared identifying categories remain."
                tone="remaining"
              />
            </div>

            <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)] p-3.5">
              <p className="mrl-section-kicker">Categories Added in File B</p>
              <CategoryBadgeList
                items={result.privacy.categories_added}
                emptyLabel="No identifying categories added."
                tone="added"
              />
            </div>
          </div>
        </div>
      </section>

      {/* 3. Technical Comparison */}
      <section
        aria-labelledby="compare-technical-heading"
        className="mrl-panel overflow-hidden"
      >
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--mrl-border)] px-5 py-3.5">
          <div>
            <div className="flex items-center gap-2">
              <span className="inline-flex h-5 items-center rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-1.5 font-mono text-[11px] font-semibold text-[var(--mrl-ink)]">
                04
              </span>
              <h2
                id="compare-technical-heading"
                className="text-sm font-semibold text-[var(--mrl-ink)]"
              >
                Technical Comparison
              </h2>
            </div>
            <p className="mt-0.5 text-xs text-[var(--mrl-ink-secondary)]">
              Format, MIME type, image dimensions, color space, ICC profile,
              resolution, compression, bit depth, and orientation.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge
              variant={iccPres.variant}
              label={`ICC: ${iccPres.label}`}
            />
            <button
              type="button"
              onClick={() => setTechExpanded((prev) => !prev)}
              aria-expanded={techExpanded}
              className="mrl-btn-secondary min-h-8 px-2.5 py-1 text-xs"
            >
              {techExpanded ? "Collapse" : "Expand"}
            </button>
          </div>
        </div>

        {techExpanded && (
          <>
            {/* Mobile stacked view */}
            <div className="divide-y divide-[var(--mrl-border)] md:hidden">
              {result.technical.properties.map((prop) => {
                const status = getTechnicalStatusPresentation(prop.status);
                return (
                  <div key={prop.key} className="space-y-2 px-4 py-3 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-[var(--mrl-ink)]">
                        {prop.label}
                      </span>
                      <StatusBadge
                        variant={status.variant}
                        label={status.label}
                      />
                    </div>
                    <div className="grid grid-cols-2 gap-2 rounded border border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/50 p-2.5">
                      <div className="min-w-0">
                        <p className="text-[10px] font-semibold uppercase tracking-wider text-[var(--mrl-ink-secondary)]">
                          File A
                        </p>
                        <p className="mt-0.5 break-words font-mono text-[11px] text-[var(--mrl-ink)]">
                          {formatTechnicalCell(prop.value_a)}
                        </p>
                      </div>
                      <div className="min-w-0">
                        <p className="text-[10px] font-semibold uppercase tracking-wider text-[var(--mrl-ink-secondary)]">
                          File B
                        </p>
                        <p className="mt-0.5 break-words font-mono text-[11px] text-[var(--mrl-ink)]">
                          {formatTechnicalCell(prop.value_b)}
                        </p>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>

            {/* Desktop table */}
            <div className="hidden overflow-x-auto md:block">
              <table className="w-full border-collapse text-left text-xs">
                <thead className="border-b border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/75 text-[11px] font-semibold uppercase tracking-wider text-[var(--mrl-ink-secondary)]">
                  <tr>
                    <th scope="col" className="w-48 px-5 py-2.5">
                      Property
                    </th>
                    <th scope="col" className="px-4 py-2.5">
                      File A
                    </th>
                    <th scope="col" className="px-4 py-2.5">
                      File B
                    </th>
                    <th scope="col" className="w-36 px-5 py-2.5">
                      Status
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--mrl-border)] bg-[var(--mrl-surface)]">
                  {result.technical.properties.map((prop) => {
                    const status = getTechnicalStatusPresentation(prop.status);
                    return (
                      <tr key={prop.key} className="align-top">
                        <th
                          scope="row"
                          className="px-5 py-2.5 font-medium text-[var(--mrl-ink)]"
                        >
                          {prop.label}
                        </th>
                        <td className="px-4 py-2.5 font-mono text-[11.5px] text-[var(--mrl-ink)]">
                          {formatTechnicalCell(prop.value_a)}
                        </td>
                        <td className="px-4 py-2.5 font-mono text-[11.5px] text-[var(--mrl-ink)]">
                          {formatTechnicalCell(prop.value_b)}
                        </td>
                        <td className="px-5 py-2.5">
                          <StatusBadge
                            variant={status.variant}
                            label={status.label}
                          />
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </>
        )}
      </section>

      {/* 4. Detailed Metadata Differences */}
      <MetadataDiffTable
        metadataDiff={result.metadata_diff}
        summary={result.summary}
        filenameA={result.file_a.file.filename}
        filenameB={result.file_b.file.filename}
      />
    </div>
  );
}
