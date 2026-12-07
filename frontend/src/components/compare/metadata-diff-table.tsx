"use client";

import { useMemo, useState } from "react";
import {
  collectDiffGroups,
  filterDiffEntries,
  getTagChangePresentation,
  type DiffChangeFilter,
  type DiffClassificationFilter,
} from "@/lib/compare-format";
import type {
  ComparisonCountsSummary,
  MetadataDiffGroups,
} from "@/lib/compare-types";
import { MetadataValueDisplay } from "@/components/inspector/metadata-value-display";

const DEFAULT_VISIBLE_LIMIT = 100;

function DiffCellValue({
  value,
  maxPreviewLength,
}: {
  value: unknown;
  maxPreviewLength: number;
}) {
  if (value === null || value === undefined) {
    return (
      <span className="font-mono text-xs text-[var(--mrl-ink-secondary)]" aria-label="Absent">
        -
      </span>
    );
  }

  if (value === "") {
    return (
      <span className="inline-flex items-center rounded border border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)] px-1.5 py-0.5 font-mono text-[11px] text-[var(--mrl-ink-secondary)]">
        &quot;&quot; (empty string)
      </span>
    );
  }

  return (
    <MetadataValueDisplay
      value={value}
      maxPreviewLength={maxPreviewLength}
    />
  );
}

export function MetadataDiffTable({
  metadataDiff,
  summary,
  filenameA,
  filenameB,
}: {
  metadataDiff: MetadataDiffGroups;
  summary: ComparisonCountsSummary;
  filenameA: string;
  filenameB: string;
}) {
  const [isExpanded, setIsExpanded] = useState(true);
  const [changeFilter, setChangeFilter] = useState<DiffChangeFilter>(
    summary.difference_count > 0 ? "differences" : "all"
  );
  const [classificationFilter, setClassificationFilter] =
    useState<DiffClassificationFilter>("all");
  const [groupFilter, setGroupFilter] = useState<string>("ALL");
  const [searchQuery, setSearchQuery] = useState("");
  const [visibleLimit, setVisibleLimit] = useState(DEFAULT_VISIBLE_LIMIT);

  const groups = useMemo(
    () => collectDiffGroups(metadataDiff),
    [metadataDiff]
  );

  const filteredEntries = useMemo(
    () =>
      filterDiffEntries(metadataDiff, {
        changeFilter,
        classificationFilter,
        groupFilter,
        searchQuery,
      }),
    [metadataDiff, changeFilter, classificationFilter, groupFilter, searchQuery]
  );

  const visibleEntries = useMemo(
    () => filteredEntries.slice(0, visibleLimit),
    [filteredEntries, visibleLimit]
  );

  const remainingHidden = Math.max(0, filteredEntries.length - visibleEntries.length);

  const filterButtons: {
    id: DiffChangeFilter;
    label: string;
    count: number;
  }[] = [
    {
      id: "differences",
      label: "All Differences",
      count: summary.difference_count,
    },
    { id: "removed", label: "Removed", count: summary.removed_count },
    { id: "added", label: "Added", count: summary.added_count },
    { id: "changed", label: "Changed", count: summary.changed_count },
    { id: "identical", label: "Identical", count: summary.identical_count },
    { id: "all", label: "All Tags", count: summary.total_unique_tags_compared },
  ];

  const hasCustomFilter =
    classificationFilter !== "all" ||
    groupFilter !== "ALL" ||
    searchQuery.trim() !== "";

  return (
    <section
      id="metadata-diff-section"
      aria-labelledby="metadata-diff-heading"
      className="mrl-panel scroll-mt-20 overflow-hidden"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--mrl-border)] px-5 py-3.5">
        <div>
          <h2
            id="metadata-diff-heading"
            className="text-sm font-semibold text-[var(--mrl-ink)]"
          >
            Detailed Metadata Differences
          </h2>
          <p className="mt-0.5 text-xs text-[var(--mrl-ink-secondary)]">
            Tag-level diff between{" "}
            <span className="font-mono text-[var(--mrl-ink-secondary)]">{filenameA}</span> and{" "}
            <span className="font-mono text-[var(--mrl-ink-secondary)]">{filenameB}</span>,
            distinguishing identifying metadata from technical/container tags.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <span className="font-mono text-xs tabular-nums text-[var(--mrl-ink-secondary)]">
            {filteredEntries.length} matching tags
          </span>
          <button
            type="button"
            onClick={() => setIsExpanded((prev) => !prev)}
            aria-expanded={isExpanded}
            className="mrl-btn-secondary min-h-8 px-2.5 py-1 text-xs"
          >
            {isExpanded ? "Collapse" : "Expand"}
          </button>
        </div>
      </div>

      {isExpanded && (
        <>
          <div className="space-y-3 border-b border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/75 px-4 py-3.5 sm:px-5">
            {/* Diff category tabs */}
            <div
              role="group"
              aria-label="Filter by diff category"
              className="flex flex-wrap gap-1.5"
            >
              {filterButtons.map((tab) => {
                const active = changeFilter === tab.id;
                return (
                  <button
                    key={tab.id}
                    type="button"
                    aria-pressed={active}
                    onClick={() => {
                      setChangeFilter(tab.id);
                      setVisibleLimit(DEFAULT_VISIBLE_LIMIT);
                    }}
                    className={`inline-flex items-center gap-1.5 rounded border px-2.5 py-1 text-xs font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)] ${
                      active
                        ? "border-[var(--mrl-ink)] bg-[var(--mrl-surface-subtle)] text-[var(--mrl-ink)]"
                        : "border-[var(--mrl-border-strong)] bg-[var(--mrl-surface)] text-[var(--mrl-ink-secondary)] hover:bg-[var(--mrl-bg)]"
                    }`}
                  >
                    <span>{tab.label}</span>
                    <span className="font-mono text-[11px] tabular-nums opacity-80">
                      {tab.count}
                    </span>
                  </button>
                );
              })}
            </div>

            {/* Search, classification scope, and group filter */}
            <div className="flex flex-col gap-2.5 sm:flex-row sm:flex-wrap sm:items-center">
              <div className="min-w-0 flex-1 sm:min-w-[220px]">
                <label htmlFor="compare-diff-search" className="sr-only">
                  Search metadata differences
                </label>
                <input
                  id="compare-diff-search"
                  type="search"
                  value={searchQuery}
                  onChange={(event) => {
                    setSearchQuery(event.target.value);
                    setVisibleLimit(DEFAULT_VISIBLE_LIMIT);
                  }}
                  placeholder="Filter by group, tag name, or value..."
                  className="mrl-input min-h-9 w-full px-3 py-1.5"
                />
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <label htmlFor="compare-diff-classification" className="sr-only">
                  Filter by metadata classification
                </label>
                <select
                  id="compare-diff-classification"
                  value={classificationFilter}
                  onChange={(event) => {
                    setClassificationFilter(
                      event.target.value as DiffClassificationFilter
                    );
                    setVisibleLimit(DEFAULT_VISIBLE_LIMIT);
                  }}
                  className="mrl-input min-h-9 w-full px-2.5 py-1.5 text-xs sm:w-auto"
                >
                  <option value="all">All Classifications</option>
                  <option value="identifying">Identifying Metadata Only</option>
                  <option value="technical">Technical / Container Only</option>
                </select>

                <label htmlFor="compare-diff-group" className="sr-only">
                  Filter by metadata group
                </label>
                <select
                  id="compare-diff-group"
                  value={groupFilter}
                  onChange={(event) => {
                    setGroupFilter(event.target.value);
                    setVisibleLimit(DEFAULT_VISIBLE_LIMIT);
                  }}
                  className="mrl-input min-h-9 w-full px-2.5 py-1.5 font-mono text-xs sm:w-auto"
                >
                  <option value="ALL">All Groups ({groups.length})</option>
                  {groups.map((group) => (
                    <option key={group} value={group}>
                      {group}
                    </option>
                  ))}
                </select>

                {hasCustomFilter && (
                  <button
                    type="button"
                    onClick={() => {
                      setClassificationFilter("all");
                      setGroupFilter("ALL");
                      setSearchQuery("");
                      setVisibleLimit(DEFAULT_VISIBLE_LIMIT);
                    }}
                    className="mrl-btn-secondary min-h-9 px-2.5 py-1 text-xs"
                  >
                    Reset Filters
                  </button>
                )}
              </div>
            </div>
          </div>

          {filteredEntries.length === 0 ? (
            <div className="px-5 py-10 text-center text-xs text-[var(--mrl-ink-secondary)]">
              No metadata entries match the active diff filter.
            </div>
          ) : (
            <>
              {/* Mobile stacked card layout */}
              <div className="divide-y divide-[var(--mrl-border)] md:hidden">
                {visibleEntries.map((entry) => {
                  const change = getTagChangePresentation(entry.change_type);
                  return (
                    <article
                      key={`${entry.qualified_name}:${entry.occurrence}:${entry.change_type}`}
                      className="space-y-2.5 px-4 py-3.5"
                    >
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div className="min-w-0">
                          <span className="inline-block rounded border border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)] px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[var(--mrl-ink-secondary)]">
                            {entry.group}
                          </span>
                          <p className="mt-1 break-all font-mono text-xs font-semibold text-[var(--mrl-ink)]">
                            {entry.name}
                            {entry.occurrence > 1 ? ` (#${entry.occurrence})` : ""}
                          </p>
                        </div>

                        <div className="flex shrink-0 flex-wrap items-center gap-1.5">
                          <span
                            className={`inline-flex items-center rounded border px-1.5 py-0.5 text-[10px] font-medium ${
                              entry.classification === "identifying"
                                ? "border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] text-[var(--mrl-ink)]"
                                : "border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)] text-[var(--mrl-ink-secondary)]"
                            }`}
                          >
                            {entry.classification === "identifying"
                              ? "Identifying"
                              : "Technical"}
                          </span>
                          <span
                            className={`inline-flex items-center rounded border px-1.5 py-0.5 text-[10px] font-medium ${change.chipClass}`}
                          >
                            {change.label}
                          </span>
                        </div>
                      </div>

                      <div className="grid grid-cols-1 gap-2 rounded border border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/45 p-2.5">
                        <div className="min-w-0">
                          <p className="text-[10px] font-semibold uppercase tracking-wider text-[var(--mrl-ink-secondary)]">
                            File A
                          </p>
                          <div className="mt-1">
                            <DiffCellValue
                              value={entry.value_a}
                              maxPreviewLength={120}
                            />
                          </div>
                        </div>
                        <div className="min-w-0 border-t border-[var(--mrl-border)] pt-2">
                          <p className="text-[10px] font-semibold uppercase tracking-wider text-[var(--mrl-ink-secondary)]">
                            File B
                          </p>
                          <div className="mt-1">
                            <DiffCellValue
                              value={entry.value_b}
                              maxPreviewLength={120}
                            />
                          </div>
                        </div>
                      </div>
                    </article>
                  );
                })}
              </div>

              {/* Tablet & Desktop comparison table */}
              <div className="hidden overflow-x-auto md:block">
                <table className="mrl-table">
                  <thead>
                    <tr>
                      <th scope="col" className="w-28">
                        Status
                      </th>
                      <th scope="col" className="w-28">
                        Scope
                      </th>
                      <th scope="col" className="w-56">
                        Group / Tag
                      </th>
                      <th scope="col">
                        File A Value
                      </th>
                      <th scope="col">
                        File B Value
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {visibleEntries.map((entry) => {
                      const change = getTagChangePresentation(entry.change_type);
                      return (
                        <tr
                          key={`${entry.qualified_name}:${entry.occurrence}:${entry.change_type}`}
                        >
                          <td>
                            <span
                              className={`inline-flex items-center rounded border px-2 py-0.5 text-[11px] font-medium ${change.chipClass}`}
                            >
                              {change.label}
                            </span>
                          </td>
                          <td>
                            <span className="text-xs font-medium text-[var(--mrl-ink-secondary)]">
                              {entry.classification === "identifying"
                                ? "Identifying"
                                : "Technical"}
                            </span>
                          </td>
                          <td>
                            <span className="font-mono text-[11px] font-medium text-[var(--mrl-ink-secondary)]">
                              {entry.group}
                            </span>
                            <p className="mt-0.5 break-all font-mono text-[13px] font-medium text-[var(--mrl-ink)]">
                              {entry.name}
                              {entry.occurrence > 1
                                ? ` (#${entry.occurrence})`
                                : ""}
                            </p>
                          </td>
                          <td className="max-w-xs">
                            <DiffCellValue
                              value={entry.value_a}
                              maxPreviewLength={140}
                            />
                          </td>
                          <td className="max-w-xs">
                            <DiffCellValue
                              value={entry.value_b}
                              maxPreviewLength={140}
                            />
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              {remainingHidden > 0 && (
                <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/50 px-5 py-3 text-xs">
                  <span className="text-[var(--mrl-ink-secondary)]">
                    Showing {visibleEntries.length} of {filteredEntries.length}{" "}
                    matching tags
                  </span>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => setVisibleLimit((prev) => prev + 100)}
                      className="mrl-btn-secondary min-h-8 px-2.5 py-1 text-xs"
                    >
                      Show 100 more
                    </button>
                    <button
                      type="button"
                      onClick={() => setVisibleLimit(filteredEntries.length)}
                      className="mrl-btn-secondary min-h-8 px-2.5 py-1 text-xs"
                    >
                      Show all ({filteredEntries.length})
                    </button>
                  </div>
                </div>
              )}
            </>
          )}
        </>
      )}
    </section>
  );
}
