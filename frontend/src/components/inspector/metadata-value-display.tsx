"use client";

import { useState } from "react";
import { formatValuePreview } from "@/lib/metadata-format";
import { CopyButton } from "@/components/ui/copy-button";

function renderHighlightedText(text: string, highlightQuery?: string) {
  const q = highlightQuery?.trim() ?? "";
  if (!q) {
    return text;
  }
  const lowerText = text.toLowerCase();
  const lowerQuery = q.toLowerCase();
  const idx = lowerText.indexOf(lowerQuery);
  if (idx === -1) {
    return text;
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

export function MetadataValueDisplay({
  value,
  mono = true,
  maxPreviewLength = 120,
  copyable = false,
  copyLabel = "Copy",
  highlightQuery,
}: {
  value: unknown;
  mono?: boolean;
  maxPreviewLength?: number;
  copyable?: boolean;
  copyLabel?: string;
  highlightQuery?: string;
}) {
  const [expanded, setExpanded] = useState(false);

  if (value === null || value === undefined || value === "") {
    return (
      <span className="font-mono text-xs text-[var(--mrl-ink-secondary)]" aria-label="Not present">
        -
      </span>
    );
  }

  const { preview, fullText, isExpandable, binaryInfo, isEmptyArray } =
    formatValuePreview(value, maxPreviewLength);

  if (binaryInfo) {
    return (
      <span className="inline-flex items-center rounded border border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)] px-2 py-0.5 font-mono text-[11px] text-[var(--mrl-ink-secondary)]">
        {preview}
      </span>
    );
  }

  if (isEmptyArray) {
    return (
      <span className="inline-flex items-center rounded border border-[var(--mrl-border)] bg-[var(--mrl-bg)] px-2 py-0.5 font-mono text-[11px] text-[var(--mrl-ink-secondary)]">
        {preview}
      </span>
    );
  }

  if (!isExpandable) {
    return (
      <div className="flex flex-wrap items-center gap-2">
        <span
          className={`break-words text-[13px] text-[var(--mrl-meta-value)] ${
            mono ? "font-mono tabular-nums" : ""
          }`}
        >
          {renderHighlightedText(fullText, highlightQuery)}
        </span>
        {copyable && <CopyButton value={fullText} label={copyLabel} />}
      </div>
    );
  }

  return (
    <div className="space-y-1.5">
      <div className="flex flex-wrap items-center gap-2">
        <span
          className={`break-words text-[13px] text-[var(--mrl-meta-value)] ${
            mono ? "font-mono tabular-nums" : ""
          }`}
        >
          {expanded ? "" : renderHighlightedText(preview, highlightQuery)}
        </span>

        <button
          type="button"
          onClick={() => setExpanded((prev) => !prev)}
          aria-expanded={expanded}
          className="inline-flex items-center rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface)] px-2 py-0.5 text-[11px] font-medium text-[var(--mrl-accent)] transition-colors hover:border-[var(--mrl-accent)] hover:bg-[var(--mrl-accent-soft)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)]"
        >
          {expanded ? "Hide full value" : "Show full value"}
        </button>

        <CopyButton value={fullText} label="Copy value" />
      </div>

      {expanded && (
        <pre className="mrl-animate-enter max-h-56 overflow-auto whitespace-pre-wrap break-all rounded border border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)] p-2.5 font-mono text-xs leading-5 text-[var(--mrl-meta-value)]">
          {renderHighlightedText(fullText, highlightQuery)}
        </pre>
      )}
    </div>
  );
}
