"use client";

import { TABLE_PAGE_SIZE_OPTIONS } from "@/lib/pagination";

export function TablePagination({
  currentPage,
  totalPages,
  totalItems,
  startIndex,
  endIndex,
  pageSize,
  itemLabel = "entries",
  onPageChange,
  onPageSizeChange,
}: {
  currentPage: number;
  totalPages: number;
  totalItems: number;
  startIndex: number;
  endIndex: number;
  pageSize: number;
  itemLabel?: string;
  onPageChange: (page: number) => void;
  onPageSizeChange?: (pageSize: number) => void;
}) {
  if (totalItems === 0) {
    return null;
  }

  return (
    <div
      aria-label="Pagination controls"
      className="flex flex-wrap items-center justify-between gap-3 border-t border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)] px-4 py-2.5 text-xs text-[var(--mrl-ink-secondary)] sm:px-5"
    >
      <p aria-live="polite" className="text-[11px] tabular-nums">
        Showing {startIndex.toLocaleString()}–{endIndex.toLocaleString()} of{" "}
        {totalItems.toLocaleString()} {itemLabel}
      </p>

      <div className="flex flex-wrap items-center gap-2">
        {onPageSizeChange && (
          <label className="inline-flex items-center gap-1.5 text-[11px] text-[var(--mrl-ink-secondary)]">
            <span>Rows</span>
            <select
              aria-label="Rows per page"
              value={pageSize}
              onChange={(event) => onPageSizeChange(Number(event.target.value))}
              className="mrl-input min-h-7 px-2 py-0.5 text-[11px]"
            >
              {TABLE_PAGE_SIZE_OPTIONS.map((option) => (
                <option key={option} value={option}>
                  {option}
                </option>
              ))}
            </select>
          </label>
        )}

        <div className="inline-flex items-center gap-1.5">
          <button
            type="button"
            disabled={currentPage <= 1}
            onClick={() => onPageChange(currentPage - 1)}
            aria-label="Previous page"
            className="mrl-btn-secondary min-h-7 px-2.5 py-0.5 text-[11px]"
          >
            Previous
          </button>
          <span className="px-1.5 text-[11px] tabular-nums text-[var(--mrl-ink)]">
            Page {currentPage} of {totalPages}
          </span>
          <button
            type="button"
            disabled={currentPage >= totalPages}
            onClick={() => onPageChange(currentPage + 1)}
            aria-label="Next page"
            className="mrl-btn-secondary min-h-7 px-2.5 py-0.5 text-[11px]"
          >
            Next
          </button>
        </div>
      </div>
    </div>
  );
}
