"use client";

import { useMemo, useState } from "react";
import { useManagedBlobDownload } from "@/lib/blob-download";
import { formatFileSize } from "@/lib/file-utils";
import { DEFAULT_TABLE_PAGE_SIZE, paginateItems } from "@/lib/pagination";
import {
  buildPdfInspectionExportFilename,
  filterPdfRawTags,
  getPdfCategoryStatusPresentation,
  serializePdfTagValue,
} from "@/lib/pdf-format";
import type {
  PdfInspectionResponse,
  PdfMetadataClassification,
} from "@/lib/pdf-types";
import { MetadataValueDisplay } from "@/components/inspector/metadata-value-display";
import { CopyButton } from "@/components/ui/copy-button";
import { DownloadIcon } from "@/components/ui/icons";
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
    <section className="mrl-panel overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)] px-5 py-3">
        <h3 className="text-sm font-semibold text-[var(--mrl-ink)]">{title}</h3>
        {statusBadge}
      </div>
      <div className="p-4 sm:p-5">{children}</div>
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
  const display =
    value === null || value === undefined || value === ""
      ? "Not present"
      : String(value);
  const empty = value === null || value === undefined || value === "";

  return (
    <div className={`min-w-0 ${fullWidth ? "sm:col-span-2" : ""}`}>
      <dt className="mrl-section-kicker">{label}</dt>
      <dd
        className={`mt-1 break-words text-xs ${
          empty ? "text-[var(--mrl-ink-secondary)]" : "text-[var(--mrl-ink)]"
        } ${mono ? "font-mono" : ""}`}
      >
        {display}
      </dd>
    </div>
  );
}

export function PdfInspectionResults({
  result,
}: {
  result: PdfInspectionResponse;
}) {
  const { triggerDownload } = useManagedBlobDownload();
  const [groupFilter, setGroupFilter] = useState("ALL");
  const [classificationFilter, setClassificationFilter] = useState<
    "all" | PdfMetadataClassification
  >("all");
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(DEFAULT_TABLE_PAGE_SIZE);
  const [exportStatus, setExportStatus] = useState<string | null>(null);

  const docInfoStatus = getPdfCategoryStatusPresentation(result.doc_info.status);
  const xmpStatus = getPdfCategoryStatusPresentation(result.xmp.status);
  const attachStatus = getPdfCategoryStatusPresentation(
    result.embedded_files.status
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
      filterPdfRawTags(result.raw_tags, {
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

  const customDocInfoEntries = Object.entries(result.doc_info.custom_properties);
  const xmpEntries = Object.entries(result.xmp.parsed_fields);

  const handleExportJson = () => {
    const filename = buildPdfInspectionExportFilename(result.file.filename);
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
    <div className="space-y-6">
      {/* Summary Header & Actions */}
      <section className="mrl-panel overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--mrl-border)] px-5 py-3.5">
          <div className="min-w-0">
            <h2 className="text-sm font-semibold text-[var(--mrl-ink)]">
              PDF Inspection Overview
            </h2>
            <p className="mt-0.5 text-xs text-[var(--mrl-ink-secondary)]">
              Read-only PDF metadata and structure inspection
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge
              variant={result.status === "ok" ? "connected" : "checking"}
              label={
                result.status === "ok"
                  ? "Inspection Complete"
                  : "Partial Inspection"
              }
              showDot
            />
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

        <div className="space-y-4 p-4 sm:p-5">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
            <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-bg)] p-3">
              <p className="mrl-section-kicker">Total Tags</p>
              <p className="mt-1 font-mono text-base font-semibold tabular-nums text-[var(--mrl-ink)]">
                {result.counts.total_tags}
              </p>
            </div>
            <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-bg)] p-3">
              <p className="mrl-section-kicker">Identifying</p>
              <p className="mt-1 font-mono text-base font-semibold tabular-nums text-[var(--mrl-ink)]">
                {result.counts.identifying_tags}
              </p>
            </div>
            <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-bg)] p-3">
              <p className="mrl-section-kicker">Technical</p>
              <p className="mt-1 font-mono text-base font-semibold tabular-nums text-[var(--mrl-ink-secondary)]">
                {result.counts.technical_tags}
              </p>
            </div>
            <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-bg)] p-3">
              <p className="mrl-section-kicker">Attachments</p>
              <p className="mt-1 font-mono text-base font-semibold tabular-nums text-[var(--mrl-ink)]">
                {result.embedded_files.count}
              </p>
            </div>
            <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-bg)] p-3">
              <p className="mrl-section-kicker">Extra XMP</p>
              <p className="mt-1 font-mono text-base font-semibold tabular-nums text-[var(--mrl-ink)]">
                {result.counts.non_catalog_metadata_streams}
              </p>
            </div>
            <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-bg)] p-3">
              <p className="mrl-section-kicker">PieceInfo</p>
              <p className="mt-1 font-mono text-base font-semibold tabular-nums text-[var(--mrl-ink)]">
                {result.counts.piece_info_count}
              </p>
            </div>
          </div>

          {result.warnings.length > 0 && (
            <div
              role="note"
              className="rounded-md border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] p-3.5 text-xs text-[var(--mrl-ink)]"
            >
              <p className="font-semibold">Inspection Notices & Warnings</p>
              <ul className="mt-1.5 list-disc space-y-1 pl-4">
                {result.warnings.map((warn, idx) => (
                  <li key={`${idx}-${warn.slice(0, 24)}`}>{warn}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </section>

      {/* File Identity & SHA-256 */}
      <SummaryCard title="File Identity & Cryptographic Digest">
        <dl className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <KeyValueItem label="Filename" value={result.file.filename} mono />
          <KeyValueItem
            label="PDF Version"
            value={
              result.file.pdf_version ? `PDF ${result.file.pdf_version}` : null
            }
            mono
          />
          <KeyValueItem
            label="Size"
            value={`${formatFileSize(result.file.size_bytes)} (${result.file.size_bytes.toLocaleString()} B)`}
            mono
          />
          <KeyValueItem
            label="Page Count"
            value={
              result.file.page_count !== null
                ? `${result.file.page_count}${
                    result.file.page_count_exceeds_limit
                      ? " (exceeds scan bound)"
                      : ""
                  }`
                : "Unavailable (encrypted)"
            }
            mono
          />
          <KeyValueItem
            label="Linearized"
            value={
              result.file.is_linearized === null
                ? "Unavailable"
                : result.file.is_linearized
                  ? "Yes"
                  : "No"
            }
          />
          <KeyValueItem
            label="Header Offset"
            value={`${result.file.header_offset} bytes`}
            mono
          />
          <div className="min-w-0 sm:col-span-2 lg:col-span-3">
            <div className="flex items-center justify-between gap-2">
              <dt className="mrl-section-kicker">SHA-256</dt>
              <CopyButton value={result.file.sha256} label="Copy SHA-256" />
            </div>
            <dd className="mt-1 break-all font-mono text-xs text-[var(--mrl-ink)]">
              {result.file.sha256}
            </dd>
          </div>
        </dl>
      </SummaryCard>

      {/* Security, Encryption & Digital Signature Structure */}
      <SummaryCard
        title="Security, Encryption & Signature Fields"
        statusBadge={
          <StatusBadge
            variant={
              result.security.password_required_to_open
                ? "checking"
                : result.security.has_digital_signatures
                  ? "available"
                  : "planned"
            }
            label={
              result.security.password_required_to_open
                ? "Password Required"
                : result.security.is_encrypted
                  ? "Encrypted (Restricted)"
                  : result.security.has_digital_signatures
                    ? `${result.security.signature_count} Signature Field(s)`
                    : "Unencrypted · Unsigned"
            }
          />
        }
      >
        <div className="space-y-4">
          <dl className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <KeyValueItem
              label="Encrypted"
              value={result.security.is_encrypted ? "Yes" : "No"}
            />
            <KeyValueItem
              label="Password to Open"
              value={result.security.password_required_to_open ? "Required" : "No"}
            />
            <KeyValueItem
              label="Encryption Filter"
              value={result.security.encryption_filter}
              mono
            />
            <KeyValueItem
              label="Key Length"
              value={
                result.security.key_length_bits !== null
                  ? `${result.security.key_length_bits}-bit`
                  : null
              }
              mono
            />
          </dl>

          {result.security.is_encrypted &&
            !result.security.password_required_to_open && (
              <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-bg)] p-3">
                <p className="mrl-section-kicker mb-2">PDF Access Permissions</p>
                <div className="grid grid-cols-2 gap-2 text-xs sm:grid-cols-4">
                  <span>
                    Extract:{" "}
                    <strong>
                      {result.security.permissions.extract ? "Allowed" : "Restricted"}
                    </strong>
                  </span>
                  <span>
                    Print (High):{" "}
                    <strong>
                      {result.security.permissions.print_highres
                        ? "Allowed"
                        : "Restricted"}
                    </strong>
                  </span>
                  <span>
                    Modify Annot:{" "}
                    <strong>
                      {result.security.permissions.modify_annotation
                        ? "Allowed"
                        : "Restricted"}
                    </strong>
                  </span>
                  <span>
                    Modify Form:{" "}
                    <strong>
                      {result.security.permissions.modify_form
                        ? "Allowed"
                        : "Restricted"}
                    </strong>
                  </span>
                </div>
              </div>
            )}

          {result.security.signatures.length > 0 && (
            <div className="space-y-2">
              <p className="mrl-section-kicker">
                Digital Signature Structural Coverage (Non-Cryptographic)
              </p>
              <div className="divide-y divide-[var(--mrl-border)] rounded-md border border-[var(--mrl-border)]">
                {result.security.signatures.map((sig, idx) => (
                  <div
                    key={`${sig.field_name}-${idx}`}
                    className="space-y-1 p-3 text-xs"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-mono font-semibold text-[var(--mrl-ink)]">
                        {sig.field_name}
                      </span>
                      <StatusBadge
                        variant={
                          sig.covers_entire_file === false ? "checking" : "planned"
                        }
                        label={
                          sig.covers_entire_file === true
                            ? "ByteRange covers file"
                            : sig.covers_entire_file === false
                              ? `${sig.trailing_bytes_outside_byterange ?? 0} B outside ByteRange`
                              : "ByteRange header present"
                        }
                      />
                    </div>
                    <p className="text-[var(--mrl-ink-secondary)]">
                      Filter: {sig.filter_name ?? "Unknown"} · SubFilter:{" "}
                      {sig.sub_filter ?? "Unknown"}
                      {sig.signed_at ? ` · Declared time: ${sig.signed_at}` : ""}
                    </p>
                    {sig.byte_range.length > 0 && (
                      <p className="font-mono text-[11px] text-[var(--mrl-ink-secondary)]">
                        ByteRange: [{sig.byte_range.join(", ")}]
                      </p>
                    )}
                  </div>
                ))}
              </div>
              <p className="text-[11px] text-[var(--mrl-ink-secondary)]">
                Structural inspection reports /Sig dictionary headers and byte
                coverage only; cryptographic signature validity and certificate
                trust were not verified.
              </p>
            </div>
          )}
        </div>
      </SummaryCard>

      {/* Document Info (/Info) & Catalog XMP */}
      <div className="grid gap-6 lg:grid-cols-2">
        <SummaryCard
          title="Document Information (/Info)"
          statusBadge={
            <StatusBadge
              variant={docInfoStatus.variant}
              label={docInfoStatus.label}
            />
          }
        >
          {result.doc_info.status === "locked_encrypted" ? (
            <p className="text-xs text-[var(--mrl-ink)]">
              Document Info dictionary is encrypted and unavailable without the
              user password.
            </p>
          ) : result.doc_info.status === "not_present" ? (
            <p className="text-xs text-[var(--mrl-ink-secondary)]">
              No PDF Document Information (/Info) fields were detected.
            </p>
          ) : (
            <div className="space-y-4">
              <dl className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <KeyValueItem label="Title" value={result.doc_info.title} />
                <KeyValueItem label="Author" value={result.doc_info.author} />
                <KeyValueItem label="Subject" value={result.doc_info.subject} />
                <KeyValueItem
                  label="Keywords"
                  value={
                    result.doc_info.keywords.length > 0
                      ? result.doc_info.keywords.join(", ")
                      : null
                  }
                />
                <KeyValueItem label="Creator" value={result.doc_info.creator} />
                <KeyValueItem
                  label="Producer"
                  value={result.doc_info.producer}
                />
                <KeyValueItem
                  label="Creation Date"
                  value={result.doc_info.creation_date}
                  mono
                />
                <KeyValueItem
                  label="Modification Date"
                  value={result.doc_info.modification_date}
                  mono
                />
                <KeyValueItem label="Trapped" value={result.doc_info.trapped} />
              </dl>

              {customDocInfoEntries.length > 0 && (
                <div className="border-t border-[var(--mrl-border)] pt-3">
                  <p className="mrl-section-kicker mb-2">
                    Custom /Info Fields ({customDocInfoEntries.length})
                  </p>
                  <dl className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    {customDocInfoEntries.map(([k, v]) => (
                      <KeyValueItem key={k} label={k} value={v} />
                    ))}
                  </dl>
                </div>
              )}
            </div>
          )}
        </SummaryCard>

        <SummaryCard
          title="Catalog XMP Metadata"
          statusBadge={
            <StatusBadge variant={xmpStatus.variant} label={xmpStatus.label} />
          }
        >
          {result.xmp.status === "locked_encrypted" ? (
            <p className="text-xs text-[var(--mrl-ink)]">
              Catalog XMP packet cannot be inspected while the PDF is password
              locked.
            </p>
          ) : !result.xmp.present ? (
            <p className="text-xs text-[var(--mrl-ink-secondary)]">
              No Catalog /Metadata XMP stream was found.
            </p>
          ) : (
            <div className="space-y-3">
              <p className="font-mono text-[11px] text-[var(--mrl-ink-secondary)]">
                Packet Size: {result.xmp.packet_bytes.toLocaleString()} B ·
                Namespaces: {result.xmp.namespaces.length}
                {result.xmp.truncated ? " · Truncated at packet limit" : ""}
              </p>

              {result.xmp.parse_warnings.length > 0 && (
                <div className="rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-3 py-2 text-xs text-[var(--mrl-ink)]">
                  {result.xmp.parse_warnings.join(" ")}
                </div>
              )}

              {xmpEntries.length > 0 ? (
                <dl className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  {xmpEntries.map(([k, v]) => (
                    <KeyValueItem
                      key={k}
                      label={k}
                      value={serializePdfTagValue(v)}
                    />
                  ))}
                </dl>
              ) : (
                <p className="text-xs text-[var(--mrl-ink-secondary)]">
                  XMP stream present without recognized Dublin Core/XMP/PDF
                  attributes.
                </p>
              )}
            </div>
          )}
        </SummaryCard>
      </div>

      {/* Additional Metadata Streams & Embedded Attachments */}
      <div className="grid gap-6 lg:grid-cols-2">
        <SummaryCard
          title="Discovered /Metadata Streams"
          statusBadge={
            <StatusBadge
              variant={result.metadata_streams.length > 0 ? "available" : "planned"}
              label={`${result.metadata_streams.length} Stream(s)`}
            />
          }
        >
          {result.metadata_streams.length === 0 ? (
            <p className="text-xs text-[var(--mrl-ink-secondary)]">
              No Catalog or object-level /Metadata streams were discovered
              {result.security.password_required_to_open
                ? " (PDF encrypted)."
                : "."}
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-[var(--mrl-border)] text-[11px] uppercase text-[var(--mrl-ink-secondary)]">
                  <tr>
                    <th className="py-2 pr-3">Object</th>
                    <th className="py-2 pr-3">Location</th>
                    <th className="py-2 pr-3">Owner Type</th>
                    <th className="py-2 text-right">Size</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--mrl-border)]">
                  {result.metadata_streams.map((stream) => (
                    <tr key={stream.object_ref}>
                      <td className="py-2 pr-3 font-mono text-[var(--mrl-ink)]">
                        {stream.object_ref}
                      </td>
                      <td className="py-2 pr-3 text-[var(--mrl-ink-secondary)]">
                        {stream.location}
                      </td>
                      <td className="py-2 pr-3 font-mono text-[var(--mrl-ink-secondary)]">
                        {stream.owner_type ?? "-"}
                      </td>
                      <td className="py-2 text-right font-mono tabular-nums text-[var(--mrl-ink-secondary)]">
                        {stream.byte_length.toLocaleString()} B
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </SummaryCard>

        <SummaryCard
          title="Embedded File Attachments"
          statusBadge={
            <StatusBadge
              variant={attachStatus.variant}
              label={`${result.embedded_files.count} Listed${
                result.embedded_files.truncated ? " (Capped)" : ""
              }`}
            />
          }
        >
          {result.embedded_files.status === "locked_encrypted" ? (
            <p className="text-xs text-[var(--mrl-ink)]">
              Attachment catalog could not be inspected while encrypted.
            </p>
          ) : result.embedded_files.files.length === 0 ? (
            <p className="text-xs text-[var(--mrl-ink-secondary)]">
              No embedded file attachments detected.
            </p>
          ) : (
            <div className="divide-y divide-[var(--mrl-border)]">
              {result.embedded_files.files.map((ef, idx) => (
                <div
                  key={`${ef.filename}-${idx}`}
                  className="py-2.5 first:pt-0 last:pb-0"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="break-all font-mono text-xs font-semibold text-[var(--mrl-ink)]">
                      {ef.filename}
                    </span>
                    <span className="font-mono text-[11px] tabular-nums text-[var(--mrl-ink-secondary)]">
                      {ef.size_bytes !== null
                        ? `${ef.size_bytes.toLocaleString()} B`
                        : "Size unknown"}
                    </span>
                  </div>
                  <p className="mt-0.5 text-[11px] text-[var(--mrl-ink-secondary)]">
                    {ef.mime_type ?? "Unspecified MIME"} · Source:{" "}
                    {ef.source.replace(/_/g, " ")}
                    {ef.description ? ` · ${ef.description}` : ""}
                  </p>
                </div>
              ))}
            </div>
          )}
        </SummaryCard>
      </div>

      {/* Filterable Raw PDF Tags Table */}
      <section className="mrl-panel overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)] px-5 py-3.5">
          <div>
            <h3 className="text-sm font-semibold text-[var(--mrl-ink)]">
              Raw PDF Metadata Tags ({filteredTags.length} of{" "}
              {result.raw_tags.length})
            </h3>
            <p className="text-xs text-[var(--mrl-ink-secondary)]">
              Filter by group, classification (identifying vs. technical), or
              keyword.
            </p>
          </div>
          {result.counts.raw_tags_truncated && (
            <StatusBadge variant="checking" label="Tag List Bounded" />
          )}
        </div>

        <div className="flex flex-wrap items-center gap-3 border-b border-[var(--mrl-border)] px-5 py-3">
          <input
            type="search"
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setPage(1);
            }}
            placeholder="Filter tags or values..."
            aria-label="Filter raw PDF tags"
            className="mrl-input min-w-[180px] flex-1"
          />

          <select
            value={groupFilter}
            onChange={(e) => {
              setGroupFilter(e.target.value);
              setPage(1);
            }}
            aria-label="Filter by metadata group"
            className="mrl-input w-auto"
          >
            <option value="ALL">All Groups ({rawGroups.length})</option>
            {rawGroups.map((group) => (
              <option key={group} value={group}>
                {group}
              </option>
            ))}
          </select>

          <select
            value={classificationFilter}
            onChange={(e) => {
              setClassificationFilter(
                e.target.value as "all" | PdfMetadataClassification
              );
              setPage(1);
            }}
            aria-label="Filter by classification"
            className="mrl-input w-auto"
          >
            <option value="all">All Classifications</option>
            <option value="identifying">Identifying Only</option>
            <option value="technical">Technical Only</option>
          </select>

          {hasActiveFilters && (
            <button
              type="button"
              onClick={resetFilters}
              className="mrl-btn-secondary min-h-8 px-2.5 py-1 text-xs"
            >
              Reset
            </button>
          )}
        </div>

        {filteredTags.length === 0 ? (
          <div className="space-y-2 p-6 text-center text-xs text-[var(--mrl-ink-secondary)]">
            <p>No metadata tags match the selected filters.</p>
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
        ) : (
          <>
            <div className="divide-y divide-[var(--mrl-border)] md:hidden">
              {pagination.pageItems.map((tag, idx) => (
                <div
                  key={`${tag.qualified_name}-${tag.source}-${pagination.startIndex + idx}`}
                  className="space-y-2 px-4 py-3 text-xs"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-mono font-semibold text-[var(--mrl-ink)] [overflow-wrap:anywhere]">
                      {tag.qualified_name}
                    </span>
                    <StatusBadge
                      variant={
                        tag.classification === "identifying"
                          ? "available"
                          : "planned"
                      }
                      label={tag.classification}
                    />
                  </div>
                  <div className="font-mono text-[11px] text-[var(--mrl-ink-secondary)]">
                    Source: {tag.source}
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

            <div className="hidden overflow-x-auto md:block">
              <table className="mrl-table">
                <thead>
                  <tr>
                    <th>Tag</th>
                    <th>Classification</th>
                    <th>Source</th>
                    <th>Value</th>
                  </tr>
                </thead>
                <tbody>
                  {pagination.pageItems.map((tag, idx) => (
                    <tr
                      key={`${tag.qualified_name}-${tag.source}-${pagination.startIndex + idx}`}
                    >
                      <td className="font-mono text-[13px] font-medium text-[var(--mrl-ink)]">
                        {tag.qualified_name}
                      </td>
                      <td>
                        <StatusBadge
                          variant={
                            tag.classification === "identifying"
                              ? "available"
                              : "planned"
                          }
                          label={tag.classification}
                        />
                      </td>
                      <td className="font-mono text-xs text-[var(--mrl-ink-secondary)]">
                        {tag.source}
                      </td>
                      <td className="max-w-md break-words">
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
          </>
        )}
      </section>

      {/* Limitations */}
      <section className="mrl-panel-muted p-4 text-xs text-[var(--mrl-ink-secondary)]">
        <p className="font-semibold text-[var(--mrl-ink)]">
          Inspection Scope & Limitations
        </p>
        <ul className="mt-1.5 list-disc space-y-1 pl-4">
          {result.limitations.map((item, idx) => (
            <li key={`${idx}-${item.slice(0, 24)}`}>{item}</li>
          ))}
        </ul>
      </section>
    </div>
  );
}
