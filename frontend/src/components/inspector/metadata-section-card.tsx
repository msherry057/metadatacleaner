"use client";

import { useState, type ReactNode } from "react";
import type { CategoryStatus } from "@/lib/inspect-types";
import { MetadataValueDisplay } from "@/components/inspector/metadata-value-display";

const STATUS_STYLES: Record<
  CategoryStatus,
  { label: string; className: string; description: string }
> = {
  found: {
    label: "Found",
    className: "border-[var(--mrl-accent-fill)] bg-[var(--mrl-accent-fill)] text-[var(--mrl-accent-ink)]",
    description: "Tags for this category were extracted from the file.",
  },
  not_present: {
    label: "Not present",
    className: "border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] text-[var(--mrl-ink-secondary)]",
    description: "Category was checked and no matching tags were found.",
  },
  not_checked: {
    label: "Not checked",
    className: "border-[var(--mrl-border-strong)] bg-[var(--mrl-surface)] text-[var(--mrl-ink-secondary)] border-dashed",
    description: "Category was not evaluated during this inspection pass.",
  },
  unreadable: {
    label: "Unreadable",
    className: "border-[var(--mrl-ink)] bg-[var(--mrl-surface)] text-[var(--mrl-ink)] font-semibold",
    description: "Metadata block exists but could not be parsed cleanly.",
  },
  unsupported: {
    label: "Unsupported",
    className: "border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] text-[var(--mrl-ink-secondary)]",
    description: "Format or metadata block is not supported by this engine.",
  },
  extraction_failed: {
    label: "Extraction failed",
    className: "border-[var(--mrl-ink)] bg-[var(--mrl-surface)] text-[var(--mrl-ink)] font-semibold",
    description: "The extraction engine encountered an error reading this block.",
  },
};

export const STATUS_LEGEND_ITEMS: Array<{
  status: CategoryStatus;
  label: string;
  description: string;
}> = (
  [
    "found",
    "not_present",
    "not_checked",
    "unreadable",
    "unsupported",
    "extraction_failed",
  ] as const
).map((status) => ({
  status,
  label: STATUS_STYLES[status].label,
  description: STATUS_STYLES[status].description,
}));

export function CategoryStatusBadge({ status }: { status: CategoryStatus }) {
  const style = STATUS_STYLES[status];
  return (
    <span
      title={style.description}
      className={`inline-flex shrink-0 items-center rounded border px-2 py-0.5 text-[11px] font-medium leading-4 ${style.className}`}
    >
      {style.label}
    </span>
  );
}

export function MetadataSectionCard({
  id,
  title,
  subtitle,
  status,
  badgeOverride,
  emptyMessage,
  collapsible = false,
  defaultOpen = true,
  children,
}: {
  id?: string;
  title: string;
  subtitle?: string;
  status?: CategoryStatus;
  badgeOverride?: ReactNode;
  emptyMessage?: string;
  collapsible?: boolean;
  defaultOpen?: boolean;
  children: ReactNode;
}) {
  const [isOpen, setIsOpen] = useState(defaultOpen);
  const isErrorLike =
    status === "unreadable" ||
    status === "extraction_failed" ||
    status === "unsupported";
  const isEmptyState =
    (status === "not_present" || status === "not_checked") &&
    Boolean(emptyMessage);

  const badgeNode =
    badgeOverride ?? (status ? <CategoryStatusBadge status={status} /> : null);

  return (
    <section
      id={id}
      className="mrl-panel scroll-mt-24 overflow-hidden transition-colors"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)] px-5 py-3.5">
        <div className="min-w-0 flex-1">
          <h2 className="text-sm font-bold text-[var(--mrl-ink)]">{title}</h2>
          {subtitle && (
            <p className="mt-0.5 text-xs text-[var(--mrl-ink-secondary)]">{subtitle}</p>
          )}
        </div>

        <div className="flex items-center gap-2">
          {badgeNode}
          {collapsible && (
            <button
              type="button"
              onClick={() => setIsOpen((prev) => !prev)}
              aria-expanded={isOpen}
              aria-label={`${isOpen ? "Collapse" : "Expand"} ${title}`}
              className="inline-flex h-7 items-center gap-1 rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface)] px-2 font-mono text-[11px] font-medium text-[var(--mrl-ink-secondary)] transition-colors hover:border-[var(--mrl-border-strong)] hover:text-[var(--mrl-ink)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)]"
            >
              <span>{isOpen ? "Hide" : "Show"}</span>
              <span
                aria-hidden="true"
                className={`transition-transform duration-150 ${
                  isOpen ? "rotate-180" : ""
                }`}
              >
                ▾
              </span>
            </button>
          )}
        </div>
      </div>

      {(!collapsible || isOpen) && (
        <div className="p-5">
          {isEmptyState ? (
            <p className="text-xs leading-5 text-[var(--mrl-ink-secondary)]">{emptyMessage}</p>
          ) : isErrorLike && !children ? (
            <p className="text-xs leading-5 text-[var(--mrl-ink)]">
              {STATUS_STYLES[status].description}
            </p>
          ) : (
            <>
              {isErrorLike && (
                <div
                  role="status"
                  className="mb-4 rounded-md border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-3 py-2 text-xs text-[var(--mrl-ink)]"
                >
                  {STATUS_STYLES[status].description}
                </div>
              )}
              {children}
            </>
          )}
        </div>
      )}
    </section>
  );
}

export function MetadataField({
  label,
  value,
  mono = true,
  fullWidth = false,
  copyable = false,
}: {
  label: string;
  value: unknown;
  mono?: boolean;
  fullWidth?: boolean;
  copyable?: boolean;
}) {
  return (
    <div
      className={`border-t border-[var(--mrl-border)]/75 pt-2.5 pb-1 ${
        fullWidth ? "sm:col-span-full" : "min-w-0"
      }`}
    >
      <dt className="text-xs font-bold tracking-[0.06em] text-[var(--mrl-ink)] uppercase">
        {label}
      </dt>
      <dd className="mt-1 min-w-0">
        <MetadataValueDisplay value={value} mono={mono} copyable={copyable} />
      </dd>
    </div>
  );
}
