"use client";

import { useMemo, useRef, useState, type KeyboardEvent } from "react";
import { resolveRovingIndex } from "@/lib/a11y-utils";
import { useManagedBlobDownload } from "@/lib/blob-download";
import { formatCompareByteDelta } from "@/lib/compare-format";
import {
  buildDocxComparisonExportFilename,
  filterDocxMetadataDiffEntries,
  formatDocxCompareValue,
  formatDocxDiffEntryLabel,
  getDocxCompareVerdictPresentation,
} from "@/lib/docx-format";
import type {
  DocxCompareResponse,
  DocxCompareTagChangeType,
  DocxMetadataClassification,
  DocxMetadataDiffEntry,
} from "@/lib/docx-types";
import { formatFileSize } from "@/lib/file-utils";
import { DEFAULT_TABLE_PAGE_SIZE, paginateItems } from "@/lib/pagination";
import { CopyButton } from "@/components/ui/copy-button";
import { DownloadIcon } from "@/components/ui/icons";
import { StatusBadge } from "@/components/ui/status-badge";
import { TablePagination } from "@/components/ui/table-pagination";

type DiffTab = "all" | DocxCompareTagChangeType;

function getPropertyBadge(status: string) {
  switch (status) {
    case "same":
      return <StatusBadge variant="connected" label="Match" />;
    case "changed":
      return <StatusBadge variant="checking" label="Different" />;
    case "only_in_a":
      return <StatusBadge variant="available" label="Only in A" />;
    case "only_in_b":
      return <StatusBadge variant="available" label="Only in B" />;
    default:
      return <StatusBadge variant="planned" label="Not Present" />;
  }
}

function getDiffChangeBadge(changeType: DocxCompareTagChangeType) {
  switch (changeType) {
    case "added":
      return <StatusBadge variant="available" label="Added in B" />;
    case "removed":
      return <StatusBadge variant="connected" label="Removed in B" />;
    case "changed":
      return <StatusBadge variant="checking" label="Changed" />;
    case "identical":
      return <StatusBadge variant="planned" label="Identical" />;
  }
}

export function DocxComparisonResults({
  result,
}: {
  result: DocxCompareResponse;
}) {
  const { triggerDownload } = useManagedBlobDownload();
  const [activeTab, setActiveTab] = useState<DiffTab>("all");
  const [groupFilter, setGroupFilter] = useState("ALL");
  const [classificationFilter, setClassificationFilter] = useState<
    "all" | DocxMetadataClassification
  >("all");
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(DEFAULT_TABLE_PAGE_SIZE);
  const tabRefs = useRef<Array<HTMLButtonElement | null>>([]);

  const verdict = getDocxCompareVerdictPresentation(result);

  const allEntries: DocxMetadataDiffEntry[] = useMemo(
    () => [
      ...result.metadata_diff.removed,
      ...result.metadata_diff.added,
      ...result.metadata_diff.changed,
      ...result.metadata_diff.identical,
    ],
    [result.metadata_diff]
  );

  const tabPool = useMemo(() => {
    switch (activeTab) {
      case "added":
        return result.metadata_diff.added;
      case "removed":
        return result.metadata_diff.removed;
      case "changed":
        return result.metadata_diff.changed;
      case "identical":
        return result.metadata_diff.identical;
      default:
        return allEntries;
    }
  }, [activeTab, allEntries, result.metadata_diff]);

  const allGroups = useMemo(() => {
    const groups = new Set<string>();
    for (const entry of allEntries) {
      groups.add(entry.group);
    }
    return Array.from(groups).sort();
  }, [allEntries]);

  const filteredDiffs = useMemo(
    () =>
      filterDocxMetadataDiffEntries(tabPool, {
        group: groupFilter,
        classification: classificationFilter,
        query,
      }),
    [tabPool, groupFilter, classificationFilter, query]
  );

  const pagination = useMemo(
    () => paginateItems(filteredDiffs, page, pageSize),
    [filteredDiffs, page, pageSize]
  );

  const handleExportJson = () => {
    const blob = new Blob([JSON.stringify(result, null, 2)], {
      type: "application/json",
    });
    triggerDownload(
      blob,
      buildDocxComparisonExportFilename(
        result.file_a.file.filename,
        result.file_b.file.filename
      )
    );
  };

  return (
    <div className="min-w-0 space-y-6">
      {/* Overview & Binary / Text / Metadata Equality */}
      <section className="mrl-panel min-w-0 overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--mrl-border)] px-5 py-3.5">
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <span className="inline-flex h-5 items-center rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-1.5 font-mono text-[11px] font-semibold text-[var(--mrl-ink)]">
                02
              </span>
              <h2 className="text-sm font-semibold text-[var(--mrl-ink)]">
                DOCX Comparison Overview
              </h2>
            </div>
            <p className="mt-0.5 text-xs text-[var(--mrl-ink-secondary)]">
              Read-only Word (.docx) package and property diff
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

        <div className="space-y-4 p-4 sm:p-5">
          <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/60 p-3.5 text-xs">
            <p className="font-semibold text-[var(--mrl-ink)]">{verdict.description}</p>
            <p className="mt-1.5 leading-5 text-[var(--mrl-ink-secondary)]">
              {result.content_comparison.equality_distinction_note}
            </p>
          </div>

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="min-w-0 rounded border border-[var(--mrl-border)] p-3">
              <p className="mrl-section-kicker">Binary Package</p>
              <p className="mt-1 text-xs font-semibold text-[var(--mrl-ink)]">
                {result.binary.binary_equal
                  ? "Identical Bytes"
                  : "Different Bytes"}
              </p>
              <p className="mt-0.5 font-mono text-[11px] text-[var(--mrl-ink-secondary)]">
                Delta: {formatCompareByteDelta(result.binary.size_delta_bytes)}
              </p>
            </div>

            <div className="min-w-0 rounded border border-[var(--mrl-border)] p-3">
              <p className="mrl-section-kicker">Extracted Text</p>
              <p className="mt-1 text-xs font-semibold text-[var(--mrl-ink)]">
                {result.content_comparison.text_content_equal === true
                  ? "Equal Text Digest"
                  : result.content_comparison.text_content_equal === false
                    ? "Different Text"
                    : "Unavailable"}
              </p>
              <p className="mt-0.5 text-[11px] text-[var(--mrl-ink-secondary)]">
                Formatting &amp; layout not compared
              </p>
            </div>

            <div className="min-w-0 rounded border border-[var(--mrl-border)] p-3">
              <p className="mrl-section-kicker">Package Metadata</p>
              <p className="mt-1 text-xs font-semibold text-[var(--mrl-ink)]">
                {result.content_comparison.metadata_equal
                  ? "Equal Metadata"
                  : `${result.summary.difference_count} Difference(s)`}
              </p>
              <p className="mt-0.5 text-[11px] text-[var(--mrl-ink-secondary)]">
                {result.summary.identifying_differences_count} identifying
              </p>
            </div>

            <div className="min-w-0 rounded border border-[var(--mrl-border)] p-3">
              <p className="mrl-section-kicker">Tag Breakdown</p>
              <p className="mt-1 font-mono text-xs font-semibold tabular-nums text-[var(--mrl-ink)]">
                +{result.summary.added_count} / -{result.summary.removed_count} / ~
                {result.summary.changed_count}
              </p>
              <p className="mt-0.5 text-[11px] text-[var(--mrl-ink-secondary)]">
                {result.summary.identical_count} identical of{" "}
                {result.summary.total_unique_tags_compared}
              </p>
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            {(
              [
                [
                  "File A",
                  result.file_a,
                  result.content_comparison.document_text_digest_a,
                ],
                [
                  "File B",
                  result.file_b,
                  result.content_comparison.document_text_digest_b,
                ],
              ] as const
            ).map(([label, side, textDigest]) => (
              <div
                key={label}
                className="min-w-0 rounded-md border border-[var(--mrl-border)] p-3.5 text-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-[var(--mrl-ink)] [overflow-wrap:anywhere]">
                    {label}:{" "}
                    <span className="font-mono">{side.file.filename}</span>
                  </span>
                  <span className="font-mono text-[11px] text-[var(--mrl-ink-secondary)]">
                    {formatFileSize(side.file.size_bytes)}
                  </span>
                </div>
                <p className="mt-1.5 text-[11px] text-[var(--mrl-ink-secondary)]">
                  {side.file.entry_count} ZIP entries · CustomXML:{" "}
                  {side.custom_xml_count} · Embedded:{" "}
                  {side.embedded_object_count} · External Rels:{" "}
                  {side.external_relationship_count} · Tags:{" "}
                  {side.counts.total_tags} ({side.counts.identifying_tags}{" "}
                  identifying)
                </p>

                <div className="mt-2 flex items-center justify-between gap-2">
                  <span className="text-[10px] font-medium uppercase text-[var(--mrl-ink-secondary)]">
                    Package SHA-256
                  </span>
                  <CopyButton value={side.file.sha256} label="Copy SHA-256" />
                </div>
                <p className="mt-0.5 break-all font-mono text-[11px] text-[var(--mrl-ink-secondary)]">
                  {side.file.sha256}
                </p>

                {textDigest && (
                  <div className="mt-2 border-t border-[var(--mrl-border)] pt-2">
                    <span className="text-[10px] font-medium uppercase text-[var(--mrl-ink-secondary)]">
                      Extracted Text Digest (SHA-256)
                    </span>
                    <p className="mt-0.5 break-all font-mono text-[11px] text-[var(--mrl-ink-secondary)]">
                      {textDigest}
                    </p>
                  </div>
                )}
              </div>
            ))}
          </div>

          {result.warnings.length > 0 && (
            <div
              role="note"
              className="rounded-md border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] p-3.5 text-xs text-[var(--mrl-ink)]"
            >
              <p className="font-semibold">Comparison Notices</p>
              <ul className="mt-1 list-disc space-y-1 pl-4">
                {result.warnings.map((w, i) => (
                  <li key={`${i}-${w.slice(0, 20)}`}>{w}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </section>

      {/* Document Properties & Collaboration/Structure Comparison */}
      <section className="mrl-panel min-w-0 overflow-hidden">
        <div className="border-b border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)] px-5 py-3">
          <h3 className="text-sm font-semibold text-[var(--mrl-ink)]">
            Document Properties, Collaboration &amp; Package Structure Diff
          </h3>
        </div>
        <div className="w-full max-w-full overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-[var(--mrl-border)] bg-[var(--mrl-bg)] text-[11px] uppercase text-[var(--mrl-ink-secondary)]">
              <tr>
                <th className="px-4 py-2.5">Property</th>
                <th className="px-4 py-2.5">File A</th>
                <th className="px-4 py-2.5">File B</th>
                <th className="px-4 py-2.5">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--mrl-border)]">
              {result.document_properties.map((prop) => (
                <tr key={prop.key} className="hover:bg-[var(--mrl-bg)]">
                  <td className="px-4 py-2.5 font-medium text-[var(--mrl-ink)]">
                    {prop.label}
                  </td>
                  <td className="max-w-xs [overflow-wrap:anywhere] px-4 py-2.5 font-mono text-[var(--mrl-ink-secondary)]">
                    {formatDocxCompareValue(prop.value_a)}
                  </td>
                  <td className="max-w-xs [overflow-wrap:anywhere] px-4 py-2.5 font-mono text-[var(--mrl-ink-secondary)]">
                    {formatDocxCompareValue(prop.value_b)}
                  </td>
                  <td className="px-4 py-2.5">{getPropertyBadge(prop.status)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* Filterable Metadata Tag Differences */}
      <section className="mrl-panel min-w-0 overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)] px-5 py-3.5">
          <div>
            <h3 className="text-sm font-semibold text-[var(--mrl-ink)]">
              Metadata Entries Comparison ({filteredDiffs.length} of{" "}
              {tabPool.length})
            </h3>
            <p className="text-xs text-[var(--mrl-ink-secondary)]">
              Compares Core, App, Custom, Collaboration, Security, and Package
              tags including repeated tag occurrences.
            </p>
          </div>
        </div>

        <div
          role="tablist"
          aria-label="Filter DOCX diff status"
          className="flex flex-wrap items-center gap-2 border-b border-[var(--mrl-border)] px-5 py-3"
        >
          {(
            [
              ["all", `All (${allEntries.length})`],
              ["changed", `Changed (${result.summary.changed_count})`],
              ["removed", `Removed (${result.summary.removed_count})`],
              ["added", `Added (${result.summary.added_count})`],
              ["identical", `Identical (${result.summary.identical_count})`],
            ] as const
          ).map(([tabKey, tabLabel], tabIndex, tabEntries) => {
            const selected = activeTab === tabKey;
            const handleTabKeyDown = (
              event: KeyboardEvent<HTMLButtonElement>
            ) => {
              const nextIdx = resolveRovingIndex(
                event.key,
                tabIndex,
                tabEntries.length
              );
              if (nextIdx === null) {
                return;
              }
              event.preventDefault();
              setActiveTab(tabEntries[nextIdx][0]);
              setPage(1);
              tabRefs.current[nextIdx]?.focus();
            };
            return (
              <button
                ref={(el) => {
                  tabRefs.current[tabIndex] = el;
                }}
                key={tabKey}
                type="button"
                role="tab"
                aria-selected={selected}
                tabIndex={selected ? 0 : -1}
                onClick={() => {
                  setActiveTab(tabKey);
                  setPage(1);
                }}
                onKeyDown={handleTabKeyDown}
                className={`rounded-md border px-2.5 py-1 text-xs font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)] ${
                  selected
                    ? "border-[var(--mrl-ink)] bg-[var(--mrl-surface-subtle)] text-[var(--mrl-ink)]"
                    : "border-[var(--mrl-border)] bg-[var(--mrl-surface)] text-[var(--mrl-ink-secondary)] hover:bg-[var(--mrl-bg)]"
                }`}
              >
                {tabLabel}
              </button>
            );
          })}
        </div>

        <div className="flex flex-wrap items-center gap-3 border-b border-[var(--mrl-border)] px-5 py-3">
          <input
            type="search"
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setPage(1);
            }}
            placeholder="Filter tag name or value..."
            aria-label="Filter compared DOCX tags"
            className="mrl-input min-w-[180px] flex-1"
          />

          <select
            value={groupFilter}
            onChange={(e) => {
              setGroupFilter(e.target.value);
              setPage(1);
            }}
            aria-label="Filter by DOCX tag group"
            className="mrl-input w-auto"
          >
            <option value="ALL">All Groups ({allGroups.length})</option>
            {allGroups.map((g) => (
              <option key={g} value={g}>
                {g}
              </option>
            ))}
          </select>

          <select
            value={classificationFilter}
            onChange={(e) => {
              setClassificationFilter(
                e.target.value as "all" | DocxMetadataClassification
              );
              setPage(1);
            }}
            aria-label="Filter by metadata classification"
            className="mrl-input w-auto"
          >
            <option value="all">All Classifications</option>
            <option value="identifying">Identifying Only</option>
            <option value="technical">Technical Only</option>
          </select>
        </div>

        {filteredDiffs.length === 0 ? (
          <div className="p-6 text-center text-xs text-[var(--mrl-ink-secondary)]">
            No metadata entries match the active filters.
          </div>
        ) : (
          <>
            <div className="w-full max-w-full overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-[var(--mrl-border)] bg-[var(--mrl-bg)] text-[11px] uppercase text-[var(--mrl-ink-secondary)]">
                  <tr>
                    <th className="px-4 py-2.5">Tag</th>
                    <th className="px-4 py-2.5">Status</th>
                    <th className="px-4 py-2.5">File A Value</th>
                    <th className="px-4 py-2.5">File B Value</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--mrl-border)]">
                  {pagination.pageItems.map((entry, idx) => (
                    <tr
                      key={`${entry.qualified_name}-${entry.occurrence}-${entry.change_type}-${pagination.startIndex + idx}`}
                      className="align-top hover:bg-[var(--mrl-bg)]"
                    >
                      <td className="px-4 py-2.5">
                        <p className="font-mono font-medium text-[var(--mrl-ink)]">
                          {formatDocxDiffEntryLabel(entry)}
                        </p>
                        <span className="text-[10.5px] text-[var(--mrl-ink-secondary)]">
                          {entry.classification}
                          {entry.occurrence > 1
                            ? ` · Occurrence #${entry.occurrence}`
                            : ""}
                        </span>
                      </td>
                      <td className="px-4 py-2.5">
                        {getDiffChangeBadge(entry.change_type)}
                      </td>
                      <td className="max-w-xs [overflow-wrap:anywhere] px-4 py-2.5 font-mono text-[11px] text-[var(--mrl-ink-secondary)]">
                        {formatDocxCompareValue(entry.value_a)}
                      </td>
                      <td className="max-w-xs [overflow-wrap:anywhere] px-4 py-2.5 font-mono text-[11px] text-[var(--mrl-ink-secondary)]">
                        {formatDocxCompareValue(entry.value_b)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <TablePagination
              currentPage={pagination.currentPage}
              totalPages={pagination.totalPages}
              totalItems={pagination.totalItems}
              startIndex={pagination.startIndex}
              endIndex={pagination.endIndex}
              pageSize={pagination.pageSize}
              itemLabel="diff entries"
              onPageChange={setPage}
              onPageSizeChange={(nextSize) => {
                setPageSize(nextSize);
                setPage(1);
              }}
            />
          </>
        )}
      </section>

      <section className="mrl-panel-muted p-4 text-xs text-[var(--mrl-ink-secondary)]">
        <p className="font-semibold text-[var(--mrl-ink)]">
          DOCX Comparison Scope &amp; Limitations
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
