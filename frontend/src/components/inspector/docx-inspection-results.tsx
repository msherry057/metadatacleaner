"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { useManagedBlobDownload } from "@/lib/blob-download";
import { formatFileSize } from "@/lib/file-utils";
import {
  buildDocxInspectionExportFilename,
  filterDocxRawTags,
  getDocxCategoryStatusPresentation,
  serializeDocxTagValue,
} from "@/lib/docx-format";
import type {
  DocxInspectionResponse,
  DocxMetadataClassification,
} from "@/lib/docx-types";
import { DEFAULT_TABLE_PAGE_SIZE, paginateItems } from "@/lib/pagination";
import { MetadataValueDisplay } from "@/components/inspector/metadata-value-display";
import { CopyButton } from "@/components/ui/copy-button";
import { DownloadIcon, ForensicsIcon } from "@/components/ui/icons";
import { StatusBadge } from "@/components/ui/status-badge";
import { TablePagination } from "@/components/ui/table-pagination";

function SummaryCard({
  title,
  statusBadge,
  children,
}: {
  title: string;
  statusBadge?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <section className="mrl-panel min-w-0 overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)] px-5 py-3">
        <h3 className="text-sm font-semibold text-[var(--mrl-ink)]">{title}</h3>
        {statusBadge}
      </div>
      <div className="min-w-0 p-4 sm:p-5">{children}</div>
    </section>
  );
}

function KeyValueItem({
  label,
  value,
  mono = false,
  fullWidth = false,
}: {
  label: string;
  value: string | number | null | undefined;
  mono?: boolean;
  fullWidth?: boolean;
}) {
  const empty = value === null || value === undefined || value === "";
  const display = empty ? "Not present" : String(value);

  return (
    <div className={`min-w-0 ${fullWidth ? "sm:col-span-2" : ""}`}>
      <dt className="mrl-section-kicker">{label}</dt>
      <dd
        className={`mt-1 [overflow-wrap:anywhere] text-xs ${
          empty ? "text-[var(--mrl-ink-secondary)]" : "text-[var(--mrl-ink)]"
        } ${mono ? "font-mono" : ""}`}
      >
        {display}
      </dd>
    </div>
  );
}

export function DocxInspectionResults({
  result,
}: {
  result: DocxInspectionResponse;
}) {
  const { triggerDownload } = useManagedBlobDownload();
  const [groupFilter, setGroupFilter] = useState("ALL");
  const [classificationFilter, setClassificationFilter] = useState<
    "all" | DocxMetadataClassification
  >("all");
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(DEFAULT_TABLE_PAGE_SIZE);
  const [exportStatus, setExportStatus] = useState<string | null>(null);

  const coreStatus = getDocxCategoryStatusPresentation(
    result.core_properties.status
  );
  const appStatus = getDocxCategoryStatusPresentation(
    result.app_properties.status
  );
  const customStatus = getDocxCategoryStatusPresentation(
    result.custom_properties.status
  );

  const rawGroups = useMemo(() => {
    const groups = new Set<string>();
    for (const tag of result.raw_tags) {
      groups.add(tag.group);
    }
    return Array.from(groups).sort();
  }, [result.raw_tags]);

  const filteredTags = useMemo(
    () =>
      filterDocxRawTags(result.raw_tags, {
        group: groupFilter,
        classification: classificationFilter,
        query,
      }),
    [result.raw_tags, groupFilter, classificationFilter, query]
  );

  const pagination = useMemo(
    () => paginateItems(filteredTags, page, pageSize),
    [filteredTags, page, pageSize]
  );

  const handleExportJson = () => {
    const filename = buildDocxInspectionExportFilename(result.file.filename);
    const blob = new Blob([JSON.stringify(result, null, 2)], {
      type: "application/json",
    });
    triggerDownload(blob, filename);
    setExportStatus(`Exported ${filename}`);
  };

  const hasActiveFilters =
    groupFilter !== "ALL" ||
    classificationFilter !== "all" ||
    query.trim() !== "";

  const resetFilters = () => {
    setGroupFilter("ALL");
    setClassificationFilter("all");
    setQuery("");
    setPage(1);
  };

  return (
    <div className="min-w-0 space-y-6">
      {/* Inspection Summary Header */}
      <section className="mrl-panel min-w-0 overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--mrl-border)] px-5 py-3.5">
          <div>
            <h2 className="text-sm font-semibold text-[var(--mrl-ink)]">
              DOCX Package Metadata Overview
            </h2>
            <p className="mt-0.5 text-xs text-[var(--mrl-ink-secondary)]">
              Read-only Word (.docx) package and XML inspection without
              executing macros or loading external links.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge
              variant={result.status === "ok" ? "connected" : "checking"}
              label={
                result.status === "ok"
                  ? "Inspection Complete"
                  : "Partial / Bounded Warnings"
              }
              showDot
            />
            <Link href="/forensics" className="mrl-btn-secondary min-h-8 px-2.5 py-1 text-xs">
              <ForensicsIcon className="h-3.5 w-3.5" />
              Run DOCX Forensics
            </Link>
            <button
              type="button"
              onClick={handleExportJson}
              className="mrl-btn-secondary min-h-8 px-2.5 py-1 text-xs"
            >
              <DownloadIcon className="h-3.5 w-3.5" />
              {exportStatus ? "Exported JSON" : "Export JSON"}
            </button>
          </div>
        </div>
        {exportStatus && (
          <div
            role="status"
            className="border-b border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-5 py-2 text-xs font-medium text-[var(--mrl-ink)]"
          >
            {exportStatus}
          </div>
        )}

        <div className="grid grid-cols-2 gap-4 p-4 sm:grid-cols-3 lg:grid-cols-6 sm:p-5">
          <div>
            <p className="mrl-section-kicker">Total Tags</p>
            <p className="mt-1 font-mono text-lg font-semibold text-[var(--mrl-ink)] tabular-nums">
              {result.counts.total_tags}
            </p>
          </div>
          <div>
            <p className="mrl-section-kicker">Identifying</p>
            <p className="mt-1 font-mono text-lg font-semibold text-[var(--mrl-ink)] tabular-nums">
              {result.counts.identifying_tags}
            </p>
          </div>
          <div>
            <p className="mrl-section-kicker">Technical</p>
            <p className="mt-1 font-mono text-lg font-semibold text-[var(--mrl-ink-secondary)] tabular-nums">
              {result.counts.technical_tags}
            </p>
          </div>
          <div>
            <p className="mrl-section-kicker">ZIP Entries</p>
            <p className="mt-1 font-mono text-lg font-semibold text-[var(--mrl-ink)] tabular-nums">
              {result.file.entry_count}
            </p>
          </div>
          <div>
            <p className="mrl-section-kicker">Custom XML / Embedded</p>
            <p className="mt-1 font-mono text-lg font-semibold text-[var(--mrl-ink)] tabular-nums">
              {result.counts.custom_xml_parts} / {result.counts.embedded_objects}
            </p>
          </div>
          <div>
            <p className="mrl-section-kicker">External Links</p>
            <p className="mt-1 font-mono text-lg font-semibold text-[var(--mrl-ink)] tabular-nums">
              {result.counts.external_relationships}
            </p>
          </div>
        </div>

        {/* File & SHA-256 bar */}
        <div className="border-t border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/45 px-5 py-3.5">
          <dl className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <KeyValueItem label="Filename" value={result.file.filename} mono />
            <KeyValueItem
              label="Compressed / Uncompressed Size"
              value={`${formatFileSize(result.file.size_bytes)} / ${formatFileSize(result.file.total_uncompressed_bytes)}`}
              mono
            />
            <KeyValueItem
              label="Main Part"
              value={result.file.main_part_path}
              mono
            />
            <KeyValueItem
              label="Content Type"
              value={result.file.main_content_type}
              mono
            />
            <div className="sm:col-span-2 lg:col-span-4">
              <dt className="mrl-section-kicker">SHA-256 Digest</dt>
              <dd className="mt-1 flex flex-wrap items-center gap-2 font-mono text-xs text-[var(--mrl-ink)]">
                <span className="break-all">{result.file.sha256}</span>
                <CopyButton value={result.file.sha256} label="Copy" />
              </dd>
            </div>
          </dl>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--mrl-border)] bg-[var(--mrl-bg)] px-5 py-3 text-xs text-[var(--mrl-ink-secondary)]">
          <span>
            Ready to strip identifying Word metadata or compare against another
            DOCX revision?
          </span>
          <div className="flex flex-wrap items-center gap-2">
            <Link href="/cleaner" className="mrl-btn-secondary min-h-8 px-2.5 py-1 text-xs">
              Clean This DOCX
            </Link>
            <Link href="/compare" className="mrl-btn-secondary min-h-8 px-2.5 py-1 text-xs">
              Compare DOCX Files
            </Link>
          </div>
        </div>
      </section>

      {/* Security & Signature Presence */}
      <SummaryCard
        title="Digital Signature Structure & Security Flags"
        statusBadge={
          <StatusBadge
            variant={
              result.security.has_digital_signatures ||
              result.security.has_macros_or_activex
                ? "checking"
                : "connected"
            }
            label={
              result.security.has_digital_signatures
                ? `${result.security.signature_count} Signature Part(s)`
                : "No Signature Parts"
            }
          />
        }
      >
        <dl className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <KeyValueItem
            label="XML Digital Signatures (_xmlsignatures/)"
            value={
              result.security.has_digital_signatures
                ? `Present (${result.security.signature_count} part(s))`
                : "Not present"
            }
          />
          <KeyValueItem
            label="Macros / ActiveX"
            value={
              result.security.has_macros_or_activex
                ? "Detected (not executed)"
                : "None detected"
            }
          />
          <KeyValueItem
            label="Document Protection Flags"
            value={
              result.security.doc_protection_flags.length > 0
                ? result.security.doc_protection_flags.join(", ")
                : "None declared"
            }
            mono
          />
        </dl>
        {result.security.signature_parts.length > 0 && (
          <div className="mt-3 rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] p-3 text-xs text-[var(--mrl-ink)]">
            <p className="font-semibold">
              Cryptographic XMLDSig signature verification is not performed
            </p>
            <p className="mt-1 text-[var(--mrl-ink)]">
              Detected signature artifact(s):{" "}
              <span className="font-mono">
                {result.security.signature_parts.join(", ")}
              </span>
              . Modifying package XML parts or properties invalidates existing
              signatures.
            </p>
          </div>
        )}
      </SummaryCard>

      {/* Core & App Properties */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <SummaryCard
          title="Core Properties (docProps/core.xml)"
          statusBadge={
            <StatusBadge
              variant={coreStatus.variant}
              label={coreStatus.label}
            />
          }
        >
          <dl className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <KeyValueItem
              label="Creator (Author)"
              value={result.core_properties.creator}
            />
            <KeyValueItem
              label="Last Modified By"
              value={result.core_properties.last_modified_by}
            />
            <KeyValueItem
              label="Title"
              value={result.core_properties.title}
            />
            <KeyValueItem
              label="Subject"
              value={result.core_properties.subject}
            />
            <KeyValueItem
              label="Created (UTC)"
              value={result.core_properties.created}
              mono
            />
            <KeyValueItem
              label="Modified (UTC)"
              value={result.core_properties.modified}
              mono
            />
            <KeyValueItem
              label="Last Printed"
              value={result.core_properties.last_printed}
              mono
            />
            <KeyValueItem
              label="Revision"
              value={result.core_properties.revision}
              mono
            />
            <KeyValueItem
              label="Keywords"
              value={result.core_properties.keywords.join(", ")}
            />
            <KeyValueItem
              label="Category / Status"
              value={
                [
                  result.core_properties.category,
                  result.core_properties.content_status,
                ]
                  .filter(Boolean)
                  .join(" · ") || null
              }
            />
            <KeyValueItem
              label="Description"
              value={result.core_properties.description}
              fullWidth
            />
          </dl>
        </SummaryCard>

        <SummaryCard
          title="Application Properties (docProps/app.xml)"
          statusBadge={
            <StatusBadge variant={appStatus.variant} label={appStatus.label} />
          }
        >
          <dl className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <KeyValueItem
              label="Application"
              value={
                [
                  result.app_properties.application,
                  result.app_properties.app_version,
                ]
                  .filter(Boolean)
                  .join(" ") || null
              }
            />
            <KeyValueItem
              label="Template"
              value={result.app_properties.template}
              mono
            />
            <KeyValueItem
              label="Company"
              value={result.app_properties.company}
            />
            <KeyValueItem
              label="Manager"
              value={result.app_properties.manager}
            />
            <KeyValueItem
              label="Editing Time (min)"
              value={result.app_properties.total_time_minutes}
              mono
            />
            <KeyValueItem
              label="Hyperlink Base"
              value={result.app_properties.hyperlink_base}
              mono
            />
            <KeyValueItem
              label="Pages / Words / Paragraphs"
              value={`${result.app_properties.pages ?? "-"} pages · ${result.app_properties.words ?? "-"} words · ${result.app_properties.paragraphs ?? "-"} paragraphs`}
              mono
            />
            <KeyValueItem
              label="Document Security / Shared"
              value={`Security flag: ${result.app_properties.doc_security ?? "-"} · Shared: ${result.app_properties.shared_doc === null ? "-" : result.app_properties.shared_doc ? "Yes" : "No"}`}
              mono
            />
          </dl>
        </SummaryCard>
      </div>

      {/* Custom Properties & Collaboration Leakage */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <SummaryCard
          title={`Custom Properties (docProps/custom.xml: ${result.custom_properties.count})`}
          statusBadge={
            <StatusBadge
              variant={customStatus.variant}
              label={customStatus.label}
            />
          }
        >
          {result.custom_properties.properties.length > 0 ? (
            <div className="overflow-x-auto rounded border border-[var(--mrl-border)]">
              <table className="w-full border-collapse text-left text-xs">
                <thead className="border-b border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/70 text-[11px] font-semibold uppercase tracking-wider text-[var(--mrl-ink-secondary)]">
                  <tr>
                    <th scope="col" className="px-3 py-2">
                      Name
                    </th>
                    <th scope="col" className="px-3 py-2">
                      Type
                    </th>
                    <th scope="col" className="px-3 py-2">
                      Value
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--mrl-border)] bg-[var(--mrl-surface)]">
                  {result.custom_properties.properties.map((prop, idx) => (
                    <tr key={`${prop.name}-${idx}`}>
                      <td className="px-3 py-2 font-mono font-medium text-[var(--mrl-ink)]">
                        {prop.name}
                      </td>
                      <td className="px-3 py-2 font-mono text-[var(--mrl-ink-secondary)]">
                        {prop.value_type ?? "-"}
                      </td>
                      <td className="px-3 py-2 break-words text-[var(--mrl-ink)]">
                        {serializeDocxTagValue(prop.value)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="text-xs text-[var(--mrl-ink-secondary)]">
              No custom properties declared in this DOCX package.
            </p>
          )}
        </SummaryCard>

        <SummaryCard
          title="Collaboration Metadata & Session IDs (RSIDs)"
          statusBadge={
            <StatusBadge
              variant={
                result.collaboration.comment_count > 0 ||
                result.collaboration.tracked_change_count > 0 ||
                result.collaboration.rsid_count > 0
                  ? "available"
                  : "planned"
              }
              label={
                result.collaboration.comment_count > 0 ||
                result.collaboration.tracked_change_count > 0
                  ? "Collaboration Data Found"
                  : `${result.collaboration.rsid_count} RSID(s)`
              }
            />
          }
        >
          <dl className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <KeyValueItem
              label="Comments"
              value={result.collaboration.comment_count}
              mono
            />
            <KeyValueItem
              label="Comment Authors"
              value={result.collaboration.comment_authors.join(", ")}
            />
            <KeyValueItem
              label="Tracked Revisions (w:ins/w:del)"
              value={result.collaboration.tracked_change_count}
              mono
            />
            <KeyValueItem
              label="Revision Authors"
              value={result.collaboration.tracked_change_authors.join(", ")}
            />
            <KeyValueItem
              label="RSID Count / Root"
              value={`${result.collaboration.rsid_count} (${result.collaboration.rsid_root ?? "no root"})`}
              mono
            />
            <KeyValueItem
              label="People Part / Document Variables"
              value={`people.xml=${result.collaboration.has_people_part ? "Present" : "Absent"} · docVars=${result.collaboration.doc_var_count}`}
              mono
            />
          </dl>
        </SummaryCard>
      </div>

      {/* External Relationships & Embedded Resources */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <SummaryCard
          title={`External Relationships (${result.external_relationships.length})`}
        >
          {result.external_relationships.length > 0 ? (
            <div className="space-y-2">
              <p className="text-[11px] text-[var(--mrl-ink-secondary)]">
                External relationship URIs are listed read-only and never fetched.
              </p>
              <ul className="divide-y divide-[var(--mrl-border)] rounded border border-[var(--mrl-border)]">
                {result.external_relationships.map((rel, idx) => (
                  <li key={`${rel.source_part}-${rel.rel_id}-${idx}`} className="p-3 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-mono text-[11px] font-semibold text-[var(--mrl-ink-secondary)]">
                        {rel.source_part} ({rel.rel_id ?? "no-id"})
                      </span>
                      {rel.is_unc_or_local_path && (
                        <StatusBadge variant="checking" label="UNC / Local Path" />
                      )}
                    </div>
                    <p className="mt-1 break-all font-mono text-[11px] text-[var(--mrl-ink)]">
                      {rel.target}
                    </p>
                    <p className="mt-0.5 truncate text-[10.5px] text-[var(--mrl-ink-secondary)]">
                      {rel.rel_type}
                    </p>
                  </li>
                ))}
              </ul>
            </div>
          ) : (
            <p className="text-xs text-[var(--mrl-ink-secondary)]">
              No external relationships detected in any OPC .rels part.
            </p>
          )}
        </SummaryCard>

        <SummaryCard
          title={`Embedded & Auxiliary Package Parts (${result.embedded_resources.length})`}
        >
          {result.embedded_resources.length > 0 ? (
            <div className="max-h-72 overflow-auto rounded border border-[var(--mrl-border)]">
              <table className="w-full border-collapse text-left text-xs">
                <thead className="sticky top-0 border-b border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)] text-[11px] font-semibold uppercase tracking-wider text-[var(--mrl-ink-secondary)]">
                  <tr>
                    <th scope="col" className="px-3 py-2">
                      Part Path
                    </th>
                    <th scope="col" className="px-3 py-2">
                      Category
                    </th>
                    <th scope="col" className="px-3 py-2">
                      Size
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--mrl-border)] bg-[var(--mrl-surface)]">
                  {result.embedded_resources.map((res) => (
                    <tr key={res.part_path}>
                      <td className="break-all px-3 py-2 font-mono text-[11px] text-[var(--mrl-ink)]">
                        {res.part_path}
                      </td>
                      <td className="px-3 py-2 font-mono text-[11px] text-[var(--mrl-ink-secondary)]">
                        {res.category}
                      </td>
                      <td className="px-3 py-2 font-mono text-[11px] text-[var(--mrl-ink-secondary)] tabular-nums">
                        {formatFileSize(res.size_bytes)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="text-xs text-[var(--mrl-ink-secondary)]">
              No embeddings, media, customXml, thumbnail, or signature parts found.
            </p>
          )}
        </SummaryCard>
      </div>

      {/* Raw Metadata Tags Table */}
      <SummaryCard
        title={`Normalized Metadata Tags (${filteredTags.length} of ${result.raw_tags.length})`}
        statusBadge={
          result.counts.raw_tags_truncated ? (
            <StatusBadge variant="checking" label="Truncated at Limit" />
          ) : undefined
        }
      >
        <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Filter DOCX tags by group"
              value={groupFilter}
              onChange={(e) => {
                setGroupFilter(e.target.value);
                setPage(1);
              }}
              className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)] px-2.5 py-1.5 text-xs text-[var(--mrl-ink)]"
            >
              <option value="ALL">All Groups</option>
              {rawGroups.map((g) => (
                <option key={g} value={g}>
                  {g}
                </option>
              ))}
            </select>

            <select
              aria-label="Filter DOCX tags by classification"
              value={classificationFilter}
              onChange={(e) => {
                setClassificationFilter(
                  e.target.value as "all" | DocxMetadataClassification
                );
                setPage(1);
              }}
              className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)] px-2.5 py-1.5 text-xs text-[var(--mrl-ink)]"
            >
              <option value="all">All Classifications</option>
              <option value="identifying">Identifying Only</option>
              <option value="technical">Technical Only</option>
            </select>
          </div>

          <div className="flex w-full items-center gap-2 sm:w-auto">
            <input
              type="search"
              aria-label="Search DOCX metadata tags"
              placeholder="Search tag name or value..."
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setPage(1);
              }}
              className="w-full rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)] px-3 py-1.5 text-xs text-[var(--mrl-ink)] sm:w-64"
            />
            {hasActiveFilters && (
              <button
                type="button"
                onClick={resetFilters}
                className="mrl-btn-secondary min-h-8 shrink-0 px-2.5 py-1 text-xs"
              >
                Reset
              </button>
            )}
          </div>
        </div>

        {pagination.pageItems.length > 0 ? (
          <div className="min-w-0 space-y-3">
            <div className="divide-y divide-[var(--mrl-border)] rounded border border-[var(--mrl-border)] bg-[var(--mrl-surface)] md:hidden">
              {pagination.pageItems.map((tag, idx) => (
                <div
                  key={`${tag.qualified_name}-${pagination.startIndex + idx}`}
                  className="space-y-2 p-3 text-xs"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-mono text-[11px] font-semibold text-[var(--mrl-ink)] [overflow-wrap:anywhere]">
                      {tag.name}
                    </span>
                    <StatusBadge
                      variant={
                        tag.classification === "identifying"
                          ? "checking"
                          : "planned"
                      }
                      label={tag.classification}
                    />
                  </div>
                  <div className="font-mono text-[11px] text-[var(--mrl-ink-secondary)]">
                    Group: {tag.group}
                  </div>
                  <div className="rounded bg-[var(--mrl-bg)] p-2">
                    <MetadataValueDisplay
                      value={tag.value}
                      maxPreviewLength={140}
                      copyable
                    />
                  </div>
                </div>
              ))}
            </div>

            <div className="hidden w-full max-w-full overflow-x-auto border-y border-[var(--mrl-border)] md:block">
              <table className="mrl-table">
                <thead>
                  <tr>
                    <th scope="col">
                      Group
                    </th>
                    <th scope="col">
                      Tag
                    </th>
                    <th scope="col">
                      Classification
                    </th>
                    <th scope="col">
                      Value
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {pagination.pageItems.map((tag, idx) => (
                    <tr
                      key={`${tag.qualified_name}-${pagination.startIndex + idx}`}
                    >
                      <td className="font-mono text-xs text-[var(--mrl-ink-secondary)]">
                        {tag.group}
                      </td>
                      <td className="font-mono text-[13px] font-medium text-[var(--mrl-ink)]">
                        {tag.name}
                      </td>
                      <td>
                        <StatusBadge
                          variant={
                            tag.classification === "identifying"
                              ? "checking"
                              : "planned"
                          }
                          label={tag.classification}
                        />
                      </td>
                      <td className="max-w-md [overflow-wrap:anywhere]">
                        <MetadataValueDisplay
                          value={tag.value}
                          maxPreviewLength={140}
                          copyable
                        />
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
              itemLabel="tags"
              onPageChange={setPage}
              onPageSizeChange={(nextSize) => {
                setPageSize(nextSize);
                setPage(1);
              }}
            />
          </div>
        ) : (
          <div className="space-y-2 py-2 text-xs text-[var(--mrl-ink-secondary)]">
            <p>No metadata tags match the active filter.</p>
            {hasActiveFilters && (
              <button
                type="button"
                onClick={resetFilters}
                className="font-medium text-[var(--mrl-ink)] underline underline-offset-2 hover:text-[var(--mrl-ink)]"
              >
                Reset filters
              </button>
            )}
          </div>
        )}
      </SummaryCard>

      {/* Warnings & Limitations */}
      <SummaryCard title="Warnings & Scope Limitations">
        {result.warnings.length > 0 && (
          <div className="mb-4 rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] p-3 text-xs text-[var(--mrl-ink)]">
            <p className="font-semibold">Warnings ({result.warnings.length})</p>
            <ul className="mt-1.5 list-disc space-y-1 pl-4">
              {result.warnings.map((w, i) => (
                <li key={i}>{w}</li>
              ))}
            </ul>
          </div>
        )}
        <ul className="list-disc space-y-1.5 pl-4 text-xs leading-5 text-[var(--mrl-ink-secondary)]">
          {result.limitations.map((lim, i) => (
            <li key={i}>{lim}</li>
          ))}
        </ul>
      </SummaryCard>
    </div>
  );
}
