"use client";

import Link from "next/link";
import {
  ArrowLeftRight,
  ArrowRight,
  BadgeCheck,
  FileText,
  ScanSearch,
  Search,
  ShieldCheck,
} from "lucide-react";
import { isDocxFile, isPdfFile } from "@/lib/file-utils";
import { FileDropzone } from "@/components/workspace/file-dropzone";
import { useWorkspaceFile } from "@/components/workspace/workspace-file-context";

const WORKSPACE_TOOL_LINKS = [
  {
    href: "/inspector",
    label: "Metadata Inspector",
    summary: "Read EXIF, GPS, XMP, IPTC, PDF, and DOCX fields.",
    supportsDocuments: true,
    icon: Search,
    badgeClass:
      "bg-blue-500/12 text-blue-700 border-blue-500/25 dark:bg-blue-500/15 dark:text-blue-300 dark:border-blue-400/30",
    accentBarClass: "bg-blue-600/80 dark:bg-blue-400/80",
  },
  {
    href: "/cleaner",
    label: "Metadata Cleaner",
    summary: "Generate a cleaned output copy and verify removal.",
    supportsDocuments: true,
    icon: ShieldCheck,
    badgeClass:
      "bg-emerald-500/12 text-emerald-700 border-emerald-500/25 dark:bg-emerald-500/15 dark:text-emerald-300 dark:border-emerald-400/30",
    accentBarClass: "bg-emerald-600/80 dark:bg-emerald-400/80",
  },
  {
    href: "/compare",
    label: "File Comparison",
    summary: "Diff hashes and tag-level changes between two files.",
    supportsDocuments: true,
    icon: ArrowLeftRight,
    badgeClass:
      "bg-indigo-500/12 text-indigo-700 border-indigo-500/25 dark:bg-indigo-500/15 dark:text-indigo-300 dark:border-indigo-400/30",
    accentBarClass: "bg-indigo-600/80 dark:bg-indigo-400/80",
  },
  {
    href: "/forensics",
    label: "Digital Forensics",
    summary: "Check file signatures, container bounds, and trailing data.",
    supportsDocuments: true,
    icon: ScanSearch,
    badgeClass:
      "bg-amber-500/12 text-amber-700 border-amber-500/25 dark:bg-amber-500/15 dark:text-amber-300 dark:border-amber-400/30",
    accentBarClass: "bg-amber-600/80 dark:bg-amber-400/80",
  },
  {
    href: "/provenance",
    label: "AI & Provenance",
    summary: "Inspect C2PA Content Credentials in supported image files.",
    supportsDocuments: false,
    icon: BadgeCheck,
    badgeClass:
      "bg-violet-500/12 text-violet-700 border-violet-500/25 dark:bg-violet-500/15 dark:text-violet-300 dark:border-violet-400/30",
    accentBarClass: "bg-violet-600/80 dark:bg-violet-400/80",
  },
  {
    href: "/reports",
    label: "Audit Reports",
    summary: "Export PDF, CSV, or JSON reports from session results.",
    supportsDocuments: true,
    icon: FileText,
    badgeClass:
      "bg-rose-500/12 text-rose-700 border-rose-500/25 dark:bg-rose-500/15 dark:text-rose-300 dark:border-rose-400/30",
    accentBarClass: "bg-rose-600/80 dark:bg-rose-400/80",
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

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {WORKSPACE_TOOL_LINKS.map((tool) => {
            const noteUnavailable = isDocument && !tool.supportsDocuments;
            const Icon = tool.icon;
            return (
              <Link
                key={tool.href}
                href={tool.href}
                className="group relative flex flex-col justify-between overflow-hidden rounded-[12px] border border-[var(--mrl-border)] bg-[var(--mrl-surface)] p-5 transition-all duration-200 hover:-translate-y-0.5 hover:border-[var(--mrl-border-strong)] hover:shadow-[0_10px_24px_rgba(7,16,19,0.06)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)] dark:hover:shadow-[0_10px_24px_rgba(0,0,0,0.45)]"
              >
                <span
                  aria-hidden="true"
                  className={`absolute inset-x-0 top-0 h-[3px] ${tool.accentBarClass}`}
                />
                <div>
                  <div className="flex items-start justify-between gap-3">
                    <span
                      className={`inline-flex h-9 w-9 items-center justify-center rounded-[9px] border ${tool.badgeClass}`}
                    >
                      <Icon className="h-4.5 w-4.5" strokeWidth={1.75} />
                    </span>
                    {noteUnavailable && (
                      <span className="rounded-[5px] border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[10px] font-semibold text-amber-700 dark:text-amber-300">
                        Images only
                      </span>
                    )}
                  </div>
                  <h3 className="mt-3.5 text-sm font-semibold text-[var(--mrl-ink)]">
                    {tool.label}
                  </h3>
                  <p className="mt-1 text-xs leading-relaxed text-[var(--mrl-ink-secondary)]">
                    {tool.summary}
                  </p>
                </div>

                <div className="mt-4 flex items-center gap-1.5 text-xs font-semibold text-[var(--mrl-accent)]">
                  <span>Open workflow</span>
                  <ArrowRight
                    strokeWidth={1.75}
                    className="h-3.5 w-3.5 transition-transform duration-150 group-hover:translate-x-0.5"
                    aria-hidden="true"
                  />
                </div>
              </Link>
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

        <dl className="divide-y divide-[var(--mrl-border)] overflow-hidden rounded-[10px] border border-[var(--mrl-border)] bg-[var(--mrl-surface)] text-sm">
          <div className="grid gap-2 px-4 py-3.5 sm:grid-cols-12 sm:items-center sm:gap-4">
            <dt className="flex items-center gap-2 font-medium text-[var(--mrl-ink)] sm:col-span-4">
              <span className="h-2 w-2 rounded-full bg-emerald-600 dark:bg-emerald-400" />
              <span>JPEG, PNG, WebP</span>
            </dt>
            <dd className="text-[var(--mrl-ink-secondary)] sm:col-span-8">
              Inspection, cleaning (optional ICC retention), comparison,
              forensics, C2PA provenance, and audit reports.
            </dd>
          </div>
          <div className="grid gap-2 px-4 py-3.5 sm:grid-cols-12 sm:items-center sm:gap-4">
            <dt className="flex items-center gap-2 font-medium text-[var(--mrl-ink)] sm:col-span-4">
              <span className="h-2 w-2 rounded-full bg-blue-600 dark:bg-blue-400" />
              <span>PDF &amp; DOCX</span>
            </dt>
            <dd className="text-[var(--mrl-ink-secondary)] sm:col-span-8">
              Inspection, cleaning, comparison, structural forensics, and
              reports. C2PA Content Credentials are not supported.
            </dd>
          </div>
          <div className="grid gap-2 px-4 py-3.5 sm:grid-cols-12 sm:items-center sm:gap-4">
            <dt className="flex items-center gap-2 font-medium text-[var(--mrl-ink)] sm:col-span-4">
              <span className="h-2 w-2 rounded-full bg-amber-600 dark:bg-amber-400" />
              <span>TIFF &amp; HEIC / HEIF</span>
            </dt>
            <dd className="text-[var(--mrl-ink-secondary)] sm:col-span-8">
              Read-only header and container forensics only. Convert to JPEG or
              PNG for full metadata removal.
            </dd>
          </div>
        </dl>
      </section>
    </div>
  );
}
