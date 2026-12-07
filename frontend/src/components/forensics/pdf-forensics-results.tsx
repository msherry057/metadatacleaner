"use client";

import { useMemo, useState } from "react";
import { useManagedBlobDownload } from "@/lib/blob-download";
import { formatFileSize } from "@/lib/file-utils";
import {
  getFindingCertaintyPresentation,
  getFindingSeverityPresentation,
} from "@/lib/forensics-format";
import {
  buildPdfForensicsExportFilename,
  filterPdfForensicFindings,
  getPdfFindingCategoryLabel,
  getPdfStructuralStatusPresentation,
} from "@/lib/pdf-format";
import type {
  PdfFindingCertainty,
  PdfFindingSeverity,
  PdfForensicsResponse,
} from "@/lib/pdf-types";
import { CopyButton } from "@/components/ui/copy-button";
import { DownloadIcon } from "@/components/ui/icons";
import { StatusBadge } from "@/components/ui/status-badge";

export function PdfForensicsResults({
  result,
}: {
  result: PdfForensicsResponse;
}) {
  const { triggerDownload } = useManagedBlobDownload();
  const [severityFilter, setSeverityFilter] = useState<
    "all" | PdfFindingSeverity
  >("all");
  const [certaintyFilter, setCertaintyFilter] = useState<
    "all" | PdfFindingCertainty
  >("all");

  const statusPres = getPdfStructuralStatusPresentation(
    result.structural_status
  );

  const filteredFindings = useMemo(
    () =>
      filterPdfForensicFindings(result.findings, {
        severity: severityFilter,
        certainty: certaintyFilter,
      }),
    [result.findings, severityFilter, certaintyFilter]
  );

  const handleExportJson = () => {
    const blob = new Blob([JSON.stringify(result, null, 2)], {
      type: "application/json",
    });
    triggerDownload(
      blob,
      buildPdfForensicsExportFilename(result.file.filename)
    );
  };

  return (
    <div className="space-y-6">
      {/* Forensic Overview */}
      <section className="mrl-panel overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--mrl-border)] px-5 py-3.5">
          <div>
            <div className="flex items-center gap-2">
              <span className="inline-flex h-5 items-center rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-1.5 font-mono text-[11px] font-semibold text-[var(--mrl-ink)]">
                02
              </span>
              <h2 className="text-sm font-semibold text-[var(--mrl-ink)]">
                PDF Forensic Overview
              </h2>
            </div>
            <p className="mt-0.5 text-xs text-[var(--mrl-ink-secondary)]">
              {result.status === "ok"
                ? "Static PDF container analysis complete"
                : "Bounded or encrypted PDF structural analysis"}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge
              variant={statusPres.variant}
              label={statusPres.label}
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
            <p className="font-medium text-[var(--mrl-ink)]">
              {statusPres.description}
            </p>
          </div>

          <dl className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="min-w-0">
              <dt className="mrl-section-kicker">Header / Version</dt>
              <dd className="mt-1 font-mono text-xs font-semibold text-[var(--mrl-ink)]">
                PDF{" "}
                {result.file.pdf_version ??
                  result.signature_analysis.header_version ??
                  "Unknown"}{" "}
                (offset {result.signature_analysis.header_offset} B)
              </dd>
            </div>
            <div className="min-w-0">
              <dt className="mrl-section-kicker">Size & Pages</dt>
              <dd className="mt-1 font-mono text-xs tabular-nums text-[var(--mrl-ink)]">
                {formatFileSize(result.file.size_bytes)} ·{" "}
                {result.file.page_count !== null
                  ? `${result.file.page_count} page(s)`
                  : "Pages locked"}
              </dd>
            </div>
            <div className="min-w-0">
              <dt className="mrl-section-kicker">Revisions / %%EOF</dt>
              <dd className="mt-1 font-mono text-xs tabular-nums text-[var(--mrl-ink)]">
                {result.signature_analysis.eof_marker_count} %%EOF ·{" "}
                {result.topology.incremental_update_count} incremental update(s)
              </dd>
            </div>
            <div className="min-w-0">
              <dt className="mrl-section-kicker">Trailing Bytes</dt>
              <dd className="mt-1 font-mono text-xs tabular-nums text-[var(--mrl-ink)]">
                {result.signature_analysis.trailing_bytes_after_last_eof} B
              </dd>
            </div>
            <div className="min-w-0 sm:col-span-2 lg:col-span-4">
              <div className="flex items-center justify-between gap-2">
                <dt className="mrl-section-kicker">SHA-256</dt>
                <CopyButton value={result.file.sha256} label="Copy SHA-256" />
              </div>
              <dd className="mt-1 break-all font-mono text-xs text-[var(--mrl-ink)]">
                {result.file.sha256}
              </dd>
            </div>
          </dl>

          {result.warnings.length > 0 && (
            <div
              role="note"
              className="rounded-md border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] p-3.5 text-xs text-[var(--mrl-ink)]"
            >
              <p className="font-semibold">Forensic Notices</p>
              <ul className="mt-1.5 list-disc space-y-1 pl-4">
                {result.warnings.map((w, idx) => (
                  <li key={`${idx}-${w.slice(0, 24)}`}>{w}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </section>

      {/* Container Topology & Structural Indicators */}
      <div className="grid gap-6 lg:grid-cols-2">
        <section className="mrl-panel overflow-hidden">
          <div className="border-b border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)] px-5 py-3">
            <h3 className="text-sm font-semibold text-[var(--mrl-ink)]">
              Header, Cross-Reference & Object Topology
            </h3>
          </div>
          <dl className="grid grid-cols-1 gap-4 p-4 sm:grid-cols-2 sm:p-5">
            <div>
              <dt className="mrl-section-kicker">Magic Bytes</dt>
              <dd className="mt-1 font-mono text-xs text-[var(--mrl-ink)]">
                {result.signature_analysis.magic_bytes_hex}
              </dd>
            </div>
            <div>
              <dt className="mrl-section-kicker">Extension / MIME Match</dt>
              <dd className="mt-1 text-xs text-[var(--mrl-ink)]">
                Extension:{" "}
                <strong>
                  {result.signature_analysis.extension_matches ? "Match" : "Mismatch"}
                </strong>{" "}
                · MIME:{" "}
                <strong>
                  {result.signature_analysis.declared_mime_matches === null
                    ? "Generic/Unchecked"
                    : result.signature_analysis.declared_mime_matches
                      ? "Match"
                      : "Mismatch"}
                </strong>
              </dd>
            </div>
            <div>
              <dt className="mrl-section-kicker">Cross-Reference Format</dt>
              <dd className="mt-1 text-xs text-[var(--mrl-ink)]">
                XRef Table:{" "}
                <strong>{result.topology.has_xref_table ? "Yes" : "No"}</strong> ·
                XRef Streams:{" "}
                <strong>{result.topology.has_xref_streams ? "Yes" : "No"}</strong>
              </dd>
            </div>
            <div>
              <dt className="mrl-section-kicker">Object Streams & Linearized</dt>
              <dd className="mt-1 text-xs text-[var(--mrl-ink)]">
                ObjStm:{" "}
                <strong>{result.topology.has_object_streams ? "Yes" : "No"}</strong>{" "}
                · Linearized:{" "}
                <strong>
                  {result.topology.is_linearized === null
                    ? "Locked"
                    : result.topology.is_linearized
                      ? "Yes"
                      : "No"}
                </strong>
              </dd>
            </div>
            <div>
              <dt className="mrl-section-kicker">Objects Scanned</dt>
              <dd className="mt-1 font-mono text-xs tabular-nums text-[var(--mrl-ink)]">
                {result.topology.objects_scanned}
                {result.topology.object_count !== null
                  ? ` / ${result.topology.object_count} indirect`
                  : ""}
                {result.topology.scan_truncated ? " (truncated)" : ""}
              </dd>
            </div>
            <div className="min-w-0">
              <dt className="mrl-section-kicker">startxref Offsets</dt>
              <dd className="mt-1 break-all font-mono text-xs text-[var(--mrl-ink-secondary)]">
                {result.signature_analysis.startxref_offsets.length > 0
                  ? result.signature_analysis.startxref_offsets.join(", ")
                  : "None found"}
              </dd>
            </div>
          </dl>
        </section>

        <section className="mrl-panel overflow-hidden">
          <div className="border-b border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)] px-5 py-3">
            <h3 className="text-sm font-semibold text-[var(--mrl-ink)]">
              Structural Presence Indicators (Non-Executing)
            </h3>
          </div>
          <div className="space-y-4 p-4 text-xs sm:p-5">
            <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3">
              <div className="rounded border border-[var(--mrl-border)] p-2.5">
                <span className="mrl-section-kicker block">JavaScript Keys</span>
                <span className="mt-1 block font-semibold text-[var(--mrl-ink)]">
                  {result.indicators.has_javascript_keys ? "Detected" : "None"}
                </span>
              </div>
              <div className="rounded border border-[var(--mrl-border)] p-2.5">
                <span className="mrl-section-kicker block">OpenAction / AA</span>
                <span className="mt-1 block font-semibold text-[var(--mrl-ink)]">
                  {result.indicators.has_open_action ||
                  result.indicators.has_additional_actions
                    ? "Present"
                    : "None"}
                </span>
              </div>
              <div className="rounded border border-[var(--mrl-border)] p-2.5">
                <span className="mrl-section-kicker block">Launch / URI</span>
                <span className="mt-1 block font-semibold text-[var(--mrl-ink)]">
                  {result.indicators.has_launch_action ? "Launch" : "No Launch"} ·{" "}
                  {result.indicators.uri_target_count} URI
                </span>
              </div>
              <div className="rounded border border-[var(--mrl-border)] p-2.5">
                <span className="mrl-section-kicker block">Metadata Streams</span>
                <span className="mt-1 block font-semibold text-[var(--mrl-ink)]">
                  {result.indicators.metadata_streams.length} stream(s)
                </span>
              </div>
              <div className="rounded border border-[var(--mrl-border)] p-2.5">
                <span className="mrl-section-kicker block">PieceInfo Dicts</span>
                <span className="mt-1 block font-semibold text-[var(--mrl-ink)]">
                  {result.indicators.piece_info_objects} object(s)
                </span>
              </div>
              <div className="rounded border border-[var(--mrl-border)] p-2.5">
                <span className="mrl-section-kicker block">Embedded Files</span>
                <span className="mt-1 block font-semibold text-[var(--mrl-ink)]">
                  {result.indicators.embedded_file_count} attachment(s)
                </span>
              </div>
            </div>

            {result.indicators.signatures.length > 0 && (
              <div className="rounded border border-[var(--mrl-border)] bg-[var(--mrl-bg)] p-3">
                <p className="mrl-section-kicker mb-1.5">
                  AcroForm Signature Fields ({result.indicators.signatures.length})
                </p>
                <ul className="space-y-1 text-[11px] text-[var(--mrl-ink-secondary)]">
                  {result.indicators.signatures.map((sig, i) => (
                    <li key={`${sig.field_name}-${i}`} className="font-mono">
                      {sig.field_name} · {sig.sub_filter ?? sig.filter_name ?? "Sig"} ·
                      ByteRange [{sig.byte_range.join(", ")}]
                    </li>
                  ))}
                </ul>
              </div>
            )}

            <p className="text-[11px] leading-4 text-[var(--mrl-ink-secondary)]">
              Action and JavaScript indicators record dictionary key presence
              only and do not establish malicious intent. No embedded scripts or
              links were executed.
            </p>
          </div>
        </section>
      </div>

      {/* Findings List & Filters */}
      <section className="mrl-panel overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)] px-5 py-3.5">
          <div>
            <h3 className="text-sm font-semibold text-[var(--mrl-ink)]">
              Structural & Metadata Findings ({filteredFindings.length} of{" "}
              {result.findings.length})
            </h3>
            <p className="text-xs text-[var(--mrl-ink-secondary)]">
              Critical: {result.counts.critical_count} · Warnings:{" "}
              {result.counts.warning_count} · Info: {result.counts.info_count}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <select
              value={severityFilter}
              onChange={(e) =>
                setSeverityFilter(e.target.value as "all" | PdfFindingSeverity)
              }
              aria-label="Filter findings by severity"
              className="mrl-input w-auto text-xs"
            >
              <option value="all">All Severities</option>
              <option value="critical">Critical</option>
              <option value="warning">Warning</option>
              <option value="info">Info</option>
            </select>

            <select
              value={certaintyFilter}
              onChange={(e) =>
                setCertaintyFilter(
                  e.target.value as "all" | PdfFindingCertainty
                )
              }
              aria-label="Filter findings by certainty"
              className="mrl-input w-auto text-xs"
            >
              <option value="all">All Certainties</option>
              <option value="confirmed_structural_error">
                Confirmed Structural Error
              </option>
              <option value="inconsistency_indicator">
                Inconsistency Indicator
              </option>
              <option value="informational_observation">
                Informational Observation
              </option>
            </select>
          </div>
        </div>

        <div className="divide-y divide-[var(--mrl-border)]">
          {filteredFindings.length === 0 ? (
            <div className="p-6 text-center text-xs text-[var(--mrl-ink-secondary)]">
              {result.findings.length === 0
                ? "No structural anomalies, warnings, or action indicators were recorded."
                : "No findings match the selected severity/certainty filters."}
            </div>
          ) : (
            filteredFindings.map((finding) => {
              const sev = getFindingSeverityPresentation(finding.severity);
              const cert = getFindingCertaintyPresentation(finding.certainty);
              return (
                <article
                  key={finding.id}
                  className={`space-y-2 p-4 sm:p-5 ${cert.cardBorderClass}`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h4 className="text-xs font-semibold text-[var(--mrl-ink)]">
                      {finding.title}
                    </h4>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="rounded border border-[var(--mrl-border)] bg-[var(--mrl-bg)] px-1.5 py-0.5 font-mono text-[10px] text-[var(--mrl-ink-secondary)]">
                        {finding.id}
                      </span>
                      <span
                        className={`rounded border px-1.5 py-0.5 text-[10.5px] font-medium ${sev.chipClass}`}
                      >
                        {sev.label}
                      </span>
                      <span
                        className={`rounded border px-1.5 py-0.5 text-[10.5px] font-medium ${cert.chipClass}`}
                      >
                        {cert.label}
                      </span>
                      <span className="rounded border border-[var(--mrl-border)] bg-[var(--mrl-surface)] px-1.5 py-0.5 text-[10.5px] text-[var(--mrl-ink-secondary)]">
                        {getPdfFindingCategoryLabel(finding.category)}
                      </span>
                    </div>
                  </div>

                  <p className="break-words font-mono text-[11px] text-[var(--mrl-ink-secondary)]">
                    Evidence: {finding.evidence}
                    {finding.byte_offset !== null
                      ? ` (byte offset ${finding.byte_offset})`
                      : ""}
                  </p>
                  <p className="text-xs leading-5 text-[var(--mrl-ink-secondary)]">
                    {finding.technical_explanation}
                  </p>
                  <p className="text-[11px] leading-4 text-[var(--mrl-ink-secondary)]">
                    Limitation: {finding.limitation_note}
                  </p>
                </article>
              );
            })
          )}
        </div>
      </section>

      {/* Limitations */}
      <section className="mrl-panel-muted p-4 text-xs text-[var(--mrl-ink-secondary)]">
        <p className="font-semibold text-[var(--mrl-ink)]">
          PDF Forensic Analysis Limitations
        </p>
        <ul className="mt-1.5 list-disc space-y-1 pl-4">
          {result.limitations.map((lim, idx) => (
            <li key={`${idx}-${lim.slice(0, 24)}`}>{lim}</li>
          ))}
        </ul>
      </section>
    </div>
  );
}
