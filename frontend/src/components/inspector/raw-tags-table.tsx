"use client";

import { useMemo, useState } from "react";
import { useManagedBlobDownload } from "@/lib/blob-download";
import type { RawMetadataTag, TagClassification } from "@/lib/inspect-types";
import {
  buildRawTagsCsv,
  filterAndSortRawTags,
  inferTagClassification,
  type RawTagSortMode,
} from "@/lib/metadata-format";
import { DEFAULT_TABLE_PAGE_SIZE, paginateItems } from "@/lib/pagination";
import { MetadataValueDisplay } from "@/components/inspector/metadata-value-display";
import { DownloadIcon } from "@/components/ui/icons";
import { StatusBadge } from "@/components/ui/status-badge";
import { TablePagination } from "@/components/ui/table-pagination";

function HighlightedLabel({ text, query }: { text: string; query: string }) {
  const q = query.trim();
  if (!q) {
    return <>{text}</>;
  }
  const lower = text.toLowerCase();
  const idx = lower.indexOf(q.toLowerCase());
  if (idx === -1) {
    return <>{text}</>;
  }
  return (
    <>
      {text.slice(0, idx)}
      <mark className="rounded-xs bg-[var(--mrl-accent-fill)] px-0.5 text-[var(--mrl-accent-ink)]">
        {text.slice(idx, idx + q.length)}
      </mark>
      {text.slice(idx + q.length)}
    </>
  );
}

export function RawTagsTable({
  rawTags,
  tagGroups,
  tagsByGroup,
  filename = "image",
  selectedGroup: controlledGroup,
  onSelectGroup,
}: {
  rawTags: RawMetadataTag[];
  tagGroups: string[];
  tagsByGroup: Record<string, number>;
  filename?: string;
  selectedGroup?: string;
  onSelectGroup?: (group: string) => void;
}) {
  const [searchQuery, setSearchQuery] = useState("");
  const [internalGroup, setInternalGroup] = useState<string>("ALL");
  const [classificationFilter, setClassificationFilter] = useState<
    "ALL" | TagClassification
  >("ALL");
  const [sortMode, setSortMode] = useState<RawTagSortMode>("default");
  const [pageState, setPageState] = useState<{ key: string; page: number }>({
    key: "ALL",
    page: 1,
  });
  const [pageSize, setPageSize] = useState(DEFAULT_TABLE_PAGE_SIZE);
  const { triggerDownload } = useManagedBlobDownload();

  const activeGroup = controlledGroup ?? internalGroup;
  const setActiveGroup = (nextGroup: string) => {
    setPageState({ key: nextGroup, page: 1 });
    if (onSelectGroup) {
      onSelectGroup(nextGroup);
    } else {
      setInternalGroup(nextGroup);
    }
  };

  const groupCounts = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const tag of rawTags) {
      counts[tag.group] = (counts[tag.group] ?? 0) + 1;
    }
    return counts;
  }, [rawTags]);

  const effectiveGroup =
    activeGroup === "ALL" || groupCounts[activeGroup] ? activeGroup : "ALL";

  const currentPage = pageState.key === effectiveGroup ? pageState.page : 1;

  const setPage = (nextPage: number) => {
    setPageState({ key: effectiveGroup, page: nextPage });
  };

  const orderedGroups = useMemo(() => {
    const seen = new Set<string>();
    const list: string[] = [];
    for (const group of tagGroups) {
      if (groupCounts[group] && !seen.has(group)) {
        seen.add(group);
        list.push(group);
      }
    }
    for (const group of Object.keys(groupCounts).sort()) {
      if (!seen.has(group)) {
        seen.add(group);
        list.push(group);
      }
    }
    return list;
  }, [tagGroups, groupCounts]);

  const filteredTags = useMemo(
    () =>
      filterAndSortRawTags(rawTags, {
        group: effectiveGroup,
        classification: classificationFilter,
        searchQuery,
        sort: sortMode,
      }),
    [rawTags, effectiveGroup, classificationFilter, searchQuery, sortMode]
  );

  const pagination = useMemo(
    () => paginateItems(filteredTags, currentPage, pageSize),
    [filteredTags, currentPage, pageSize]
  );

  const hasFilters =
    searchQuery.trim() !== "" ||
    effectiveGroup !== "ALL" ||
    classificationFilter !== "ALL" ||
    sortMode !== "default";

  const safeBaseFilename = (
    filename.split(/[/\\]/).pop()?.replace(/\.[^.]+$/, "") || "image"
  ).replace(/[<>:"/\\|?*\x00-\x1f]/g, "_");

  const handleExportCsv = () => {
    if (filteredTags.length === 0) return;
    const csv = buildRawTagsCsv(filteredTags);
    triggerDownload(
      new Blob([csv], { type: "text/csv;charset=utf-8" }),
      `${safeBaseFilename}_raw_tags.csv`
    );
  };

  const handleExportFilteredJson = () => {
    if (filteredTags.length === 0) return;
    const json = JSON.stringify(filteredTags, null, 2);
    triggerDownload(
      new Blob([json], { type: "application/json;charset=utf-8" }),
      `${safeBaseFilename}_raw_tags.json`
    );
  };

  return (
    <section
      id="raw-tags-section"
      aria-labelledby="raw-tags-heading"
      className="mrl-panel scroll-mt-24 overflow-hidden"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)] px-5 py-3.5">
        <div>
          <h2 id="raw-tags-heading" className="text-sm font-semibold text-[var(--mrl-ink)]">
            Raw Metadata Tags
          </h2>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span className="font-mono text-xs tabular-nums text-[var(--mrl-ink-secondary)]">
            {filteredTags.length === 0
              ? `Showing 0 of ${rawTags.length} tags`
              : `Showing ${pagination.startIndex}–${pagination.endIndex} of ${filteredTags.length} matching (${rawTags.length} total)`}
          </span>
          <button
            type="button"
            disabled={filteredTags.length === 0}
            onClick={handleExportCsv}
            className="mrl-btn-secondary min-h-8 px-2.5 py-1 text-xs"
          >
            <DownloadIcon className="h-3.5 w-3.5" />
            CSV
          </button>
          <button
            type="button"
            disabled={filteredTags.length === 0}
            onClick={handleExportFilteredJson}
            className="mrl-btn-secondary min-h-8 px-2.5 py-1 text-xs"
          >
            <DownloadIcon className="h-3.5 w-3.5" />
            JSON
          </button>
        </div>
      </div>

      <div className="flex flex-col gap-3 border-b border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/65 px-4 py-3 sm:flex-row sm:flex-wrap sm:items-center sm:px-5">
        <div className="min-w-0 w-full sm:min-w-[200px] sm:flex-1">
          <label htmlFor="raw-tag-search" className="sr-only">
            Filter metadata tags
          </label>
          <input
            id="raw-tag-search"
            type="search"
            value={searchQuery}
            onChange={(event) => {
              setSearchQuery(event.target.value);
              setPage(1);
            }}
            placeholder="Search group, tag name, or value..."
            className="mrl-input min-h-9 w-full px-3 py-1.5"
          />
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <label htmlFor="raw-tag-group" className="sr-only">
            Filter by metadata group
          </label>
          <select
            id="raw-tag-group"
            value={effectiveGroup}
            onChange={(event) => setActiveGroup(event.target.value)}
            className="mrl-input min-h-9 w-full px-3 py-1.5 text-[var(--mrl-ink)] sm:w-auto"
          >
            <option value="ALL">All groups ({rawTags.length})</option>
            {orderedGroups.map((group) => (
              <option key={group} value={group}>
                {group} ({groupCounts[group] ?? tagsByGroup[group] ?? 0})
              </option>
            ))}
          </select>

          <label htmlFor="raw-tag-classification" className="sr-only">
            Filter by classification
          </label>
          <select
            id="raw-tag-classification"
            value={classificationFilter}
            onChange={(event) => {
              setClassificationFilter(
                event.target.value as "ALL" | TagClassification
              );
              setPage(1);
            }}
            className="mrl-input min-h-9 w-full px-3 py-1.5 text-[var(--mrl-ink)] sm:w-auto"
          >
            <option value="ALL">All classifications</option>
            <option value="identifying">Identifying only</option>
            <option value="technical">Technical only</option>
          </select>

          <label htmlFor="raw-tag-sort" className="sr-only">
            Sort raw tags
          </label>
          <select
            id="raw-tag-sort"
            value={sortMode}
            onChange={(event) => {
              setSortMode(event.target.value as RawTagSortMode);
              setPage(1);
            }}
            className="mrl-input min-h-9 w-full px-3 py-1.5 text-[var(--mrl-ink)] sm:w-auto"
          >
            <option value="default">Sort: Extraction order</option>
            <option value="group_asc">Sort: Group (A–Z)</option>
            <option value="name_asc">Sort: Tag Name (A–Z)</option>
            <option value="classification">Sort: Identifying first</option>
          </select>

          {hasFilters && (
            <button
              type="button"
              onClick={() => {
                setSearchQuery("");
                setActiveGroup("ALL");
                setClassificationFilter("ALL");
                setSortMode("default");
                setPage(1);
              }}
              className="mrl-btn-secondary w-full sm:w-auto"
            >
              Reset
            </button>
          )}
        </div>
      </div>

      {filteredTags.length === 0 ? (
        <div className="px-5 py-8 text-center text-xs text-[var(--mrl-ink-secondary)]">
          {rawTags.length === 0
            ? "No metadata tags were returned for this image."
            : "No extracted tags match the current filter."}
        </div>
      ) : (
        <>
          <div className="max-h-[560px] overflow-y-auto overflow-x-hidden">
            {/* Mobile stacked layout (< 768px) */}
            <ul className="divide-y divide-[var(--mrl-border)] md:hidden">
              {pagination.pageItems.map((tag, index) => {
                const classification = inferTagClassification(tag);
                return (
                  <li
                    key={`mobile-${tag.qualified_name}-${pagination.startIndex + index}`}
                    className="space-y-2 px-4 py-3"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <span className="min-w-0 break-all font-mono text-xs font-semibold text-[var(--mrl-ink)]">
                        <HighlightedLabel text={tag.name} query={searchQuery} />
                      </span>
                      <div className="flex shrink-0 items-center gap-1.5">
                        <StatusBadge
                          variant={
                            classification === "identifying"
                              ? "available"
                              : "planned"
                          }
                          label={classification}
                        />
                        <span className="rounded border border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)] px-1.5 py-0.5 font-mono text-[11px] font-medium text-[var(--mrl-ink-secondary)]">
                          <HighlightedLabel
                            text={tag.group}
                            query={searchQuery}
                          />
                        </span>
                      </div>
                    </div>
                    <div className="min-w-0">
                      <MetadataValueDisplay
                        value={tag.value}
                        maxPreviewLength={140}
                        copyable
                        highlightQuery={searchQuery}
                      />
                    </div>
                  </li>
                );
              })}
            </ul>

            {/* Tablet/Desktop structured table (768px+) */}
            <table className="mrl-table hidden table-fixed md:table">
              <thead className="sticky top-0 z-10">
                <tr>
                  <th scope="col" className="w-28 lg:w-36">
                    Group
                  </th>
                  <th scope="col" className="w-48 lg:w-56">
                    Tag Name
                  </th>
                  <th scope="col" className="w-32">
                    Class
                  </th>
                  <th scope="col">
                    Value
                  </th>
                </tr>
              </thead>
              <tbody>
                {pagination.pageItems.map((tag, index) => {
                  const classification = inferTagClassification(tag);
                  return (
                    <tr
                      key={`${tag.qualified_name}-${pagination.startIndex + index}`}
                    >
                      <td className="font-mono text-xs font-medium text-[var(--mrl-ink-secondary)]">
                        <HighlightedLabel
                          text={tag.group}
                          query={searchQuery}
                        />
                      </td>
                      <td className="break-words font-mono text-[13px] font-bold text-[var(--mrl-ink)]">
                        <HighlightedLabel text={tag.name} query={searchQuery} />
                      </td>
                      <td>
                        <span className="inline-flex items-center gap-1.5 text-xs font-medium capitalize text-[var(--mrl-ink-secondary)]">
                          <span
                            aria-hidden="true"
                            className={`h-1.5 w-1.5 rounded-full ${
                              classification === "identifying"
                                ? "bg-[var(--mrl-accent)]"
                                : "bg-[var(--mrl-ink-secondary)]/45"
                            }`}
                          />
                          <span
                            className={
                              classification === "identifying"
                                ? "text-[var(--mrl-ink)]"
                                : undefined
                            }
                          >
                            {classification}
                          </span>
                        </span>
                      </td>
                      <td className="min-w-0 break-words">
                        <MetadataValueDisplay
                          value={tag.value}
                          maxPreviewLength={140}
                          copyable
                          highlightQuery={searchQuery}
                        />
                      </td>
                    </tr>
                  );
                })}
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
            itemLabel="tags"
            onPageChange={setPage}
            onPageSizeChange={(nextSize) => {
              setPageSize(nextSize);
              setPage(1);
            }}
          />
        </>
      )}
    </section>
  );
}
