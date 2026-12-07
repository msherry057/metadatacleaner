"use client";

import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { isDocxFile, isPdfFile } from "@/lib/file-utils";
import { FileDropzone } from "@/components/workspace/file-dropzone";
import { useWorkspaceFile } from "@/components/workspace/workspace-file-context";

const WORKSPACE_TOOL_LINKS = [
  {
    href: "/inspector",
    label: "Metadata Inspector",
    summary: "Read EXIF, GPS, XMP, IPTC, PDF, and DOCX fields.",
    supportsDocuments: true,
  },
  {
    href: "/cleaner",
    label: "Metadata Cleaner",
    summary: "Generate a cleaned output copy and verify removal.",
    supportsDocuments: true,
  },
  {
    href: "/compare",
    label: "File Comparison",
    summary: "Diff hashes and tag-level changes between two files.",
    supportsDocuments: true,
  },
  {
    href: "/forensics",
    label: "Digital Forensics",
    summary: "Check file signatures, container bounds, and trailing data.",
    supportsDocuments: true,
  },
  {
    href: "/provenance",
    label: "AI & Provenance",
    summary: "Inspect C2PA Content Credentials in supported image files.",
    supportsDocuments: false,
  },
  {
    href: "/reports",
    label: "Audit Reports",
    summary: "Export PDF, CSV, or JSON reports from session results.",
    supportsDocuments: true,
  },
] as const;

export function WorkspaceHubView() {
  const { stagedFile, fileInfo } = useWorkspaceFile();
  const isDocument = Boolean(
    stagedFile && (isPdfFile(stagedFile) || isDocxFile(stagedFile))
  );

  return (
    <div className="mrl-animate-enter space-y-8">
      <section className="mrl-page-header flex flex-wrap items-end justify-between gap-4">
        <div className="max-w-2xl">
          <p className="mrl-section-kicker">Workspace</p>
          <h1 className="mrl-display mt-1.5 text-3xl tracking-[-0.02em] text-[var(--mrl-ink)] sm:text-4xl">
            Stage a file &amp; choose a workflow
          </h1>
        </div>

        {fileInfo && (
          <Link href="/inspector" className="mrl-btn-accent text-xs">
            <span>Inspect {fileInfo.name}</span>
            <ArrowRight strokeWidth={1.5} className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        )}
      </section>

      <FileDropzone
        stepNumber="01"
        title="Source File"
        subtitle="Stage one file for use across all tools."
        stagedNote="Staged in your active browser session. Select any workflow below without re-uploading."
        showInspectorLink
        showCleanerLink
      />

      {/* Minimal Hairline Tool Index */}
      <section aria-labelledby="workspace-tools-heading" className="space-y-4">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2
            id="workspace-tools-heading"
            className="text-sm font-medium text-[var(--mrl-ink)]"
          >
            Available Workflows
          </h2>
          <Link
            href="/tools"
            className="text-xs font-medium text-[var(--mrl-accent)] underline-offset-4 hover:underline"
          >
            Full capability reference
          </Link>
        </div>

        <div className="divide-y divide-[var(--mrl-border)] border-y border-[var(--mrl-border)]">
          {WORKSPACE_TOOL_LINKS.map((tool) => {
            const noteUnavailable = isDocument && !tool.supportsDocuments;
            return (
              <div
                key={tool.href}
                className="flex flex-col justify-between gap-3 py-3.5 transition-colors hover:bg-[var(--mrl-surface-subtle)]/50 sm:flex-row sm:items-center sm:px-2"
              >
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-sm font-medium text-[var(--mrl-ink)]">
                      {tool.label}
                    </h3>
                    {noteUnavailable && (
                      <span className="rounded-[3px] border border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)] px-1.5 py-0.5 text-[10px] font-medium text-[var(--mrl-ink-secondary)]">
                        Images only
                      </span>
                    )}
                  </div>
                  <p className="mt-0.5 text-xs text-[var(--mrl-ink-secondary)]">
                    {tool.summary}
                  </p>
                </div>

                <Link
                  href={tool.href}
                  className="inline-flex shrink-0 items-center gap-1.5 text-xs font-medium text-[var(--mrl-accent)] underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)]"
                >
                  <span>Open</span>
                  <ArrowRight strokeWidth={1.5} className="h-3.5 w-3.5" aria-hidden="true" />
                </Link>
              </div>
            );
          })}
        </div>
      </section>

      {/* Concise Format Support & Limits */}
      <section aria-labelledby="workspace-formats-heading" className="space-y-3">
        <div>
          <h2
            id="workspace-formats-heading"
            className="text-sm font-medium text-[var(--mrl-ink)]"
          >
            Format Support &amp; Scope
          </h2>
        </div>

        <dl className="divide-y divide-[var(--mrl-border)] border-y border-[var(--mrl-border)] text-sm">
          <div className="grid gap-1.5 py-3.5 sm:grid-cols-12 sm:items-baseline sm:gap-4">
            <dt className="font-medium text-[var(--mrl-ink)] sm:col-span-3">
              JPEG, PNG, WebP
            </dt>
            <dd className="text-[var(--mrl-ink-secondary)] sm:col-span-9">
              Inspection, cleaning (optional ICC retention), comparison,
              forensics, C2PA provenance, and audit reports.
            </dd>
          </div>
          <div className="grid gap-1.5 py-3.5 sm:grid-cols-12 sm:items-baseline sm:gap-4">
            <dt className="font-medium text-[var(--mrl-ink)] sm:col-span-3">
              PDF &amp; DOCX
            </dt>
            <dd className="text-[var(--mrl-ink-secondary)] sm:col-span-9">
              Inspection, cleaning, comparison, structural forensics, and
              reports. C2PA Content Credentials are not supported.
            </dd>
          </div>
          <div className="grid gap-1.5 py-3.5 sm:grid-cols-12 sm:items-baseline sm:gap-4">
            <dt className="font-medium text-[var(--mrl-ink)] sm:col-span-3">
              TIFF &amp; HEIC / HEIF
            </dt>
            <dd className="text-[var(--mrl-ink-secondary)] sm:col-span-9">
              Read-only header and container forensics only. Convert to JPEG or
              PNG for full metadata removal.
            </dd>
          </div>
        </dl>
      </section>
    </div>
  );
}
