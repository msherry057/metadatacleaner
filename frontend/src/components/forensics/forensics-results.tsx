"use client";

import { useMemo, useState } from "react";
import { useManagedBlobDownload } from "@/lib/blob-download";
import { formatFileSize } from "@/lib/file-utils";
import {
  buildForensicsExportFilename,
  filterForensicFindings,
  getFindingCategoryLabel,
  getFindingCertaintyPresentation,
  getFindingSeverityPresentation,
  getPartialAnalysisSummary,
  getSignatureMismatchPresentation,
  getStructuralStatusPresentation,
} from "@/lib/forensics-format";
import type {
  FindingCertainty,
  FindingSeverity,
  ImageForensicsResponse,
} from "@/lib/forensics-types";
import { CopyButton } from "@/components/ui/copy-button";
import { DownloadIcon } from "@/components/ui/icons";
import { StatusBadge } from "@/components/ui/status-badge";
import { ContainerStructurePanel } from "@/components/forensics/container-structure-panel";

function AnomalyCategoryCard({
  title,
  items,
  emptyLabel,
  exiftoolChecked,
}: {
  title: string;
  items: string[];
  emptyLabel: string;
  exiftoolChecked: boolean;
}) {
  const [open, setOpen] = useState(items.length > 0);

  return (
    <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)]">
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        aria-expanded={open}
        className="flex w-full items-center justify-between gap-2 px-4 py-3 text-left text-xs font-semibold text-[var(--mrl-ink)] hover:bg-[var(--mrl-bg)] focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-[var(--mrl-accent)]"
      >
        <span>{title}</span>
        <span className="font-mono text-[11px] tabular-nums text-[var(--mrl-ink-secondary)]">
          {exiftoolChecked ? `${items.length} detected` : "Not checked"} ·{" "}
          {open ? "Hide" : "Show"}
        </span>
      </button>

      {open && (
        <div className="border-t border-[var(--mrl-border)] px-4 py-3 text-xs">
          {!exiftoolChecked ? (
            <p className="text-[var(--mrl-ink-secondary)]">
              Metadata inspection could not complete on this file.
            </p>
          ) : items.length === 0 ? (
            <p className="text-[var(--mrl-ink-secondary)]">{emptyLabel}</p>
          ) : (
            <ul className="list-disc space-y-1.5 pl-4 text-[var(--mrl-ink-secondary)]">
              {items.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}

export function ForensicsResults({
  result,
}: {
  result: ImageForensicsResponse;
}) {
  const { triggerDownload } = useManagedBlobDownload();
  const [severityFilter, setSeverityFilter] = useState<"all" | FindingSeverity>(
    "all"
  );
  const [certaintyFilter, setCertaintyFilter] = useState<
    "all" | FindingCertainty
  >("all");

  const statusPres = getStructuralStatusPresentation(
    result.integrity.structural_status
  );
  const sigPres = getSignatureMismatchPresentation(result.signature_analysis);
  const partialSummary = getPartialAnalysisSummary(result);

  const filteredFindings = useMemo(
    () =>
      filterForensicFindings(result.findings, {
        severityFilter,
        certaintyFilter,
      }),
    [result.findings, severityFilter, certaintyFilter]
  );

  const handleExportJson = () => {
    const jsonText = JSON.stringify(result, null, 2);
    const blob = new Blob([jsonText], { type: "application/json" });
    triggerDownload(blob, buildForensicsExportFilename(result.file.filename));
  };

  return (
    <div className="space-y-6">
      {/* 2. Forensic Overview */}
      <section
        aria-labelledby="forensics-overview-heading"
        className="mrl-panel overflow-hidden"
      >
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--mrl-border)] px-5 py-3.5">
          <div>
            <div className="flex items-center gap-2">
              <span className="inline-flex h-5 items-center rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-1.5 font-mono text-[11px] font-semibold text-[var(--mrl-ink)]">
                02
              </span>
              <h2
                id="forensics-overview-heading"
                className="text-sm font-semibold text-[var(--mrl-ink)]"
              >
                Forensic Overview
              </h2>
            </div>
            <p className="mt-0.5 text-xs text-[var(--mrl-ink-secondary)]">
              {partialSummary.label}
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
            <p className="mt-1 text-[var(--mrl-ink-secondary)]">{result.integrity.note}</p>
          </div>

          <dl className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="min-w-0">
              <dt className="mrl-section-kicker">Detected Format</dt>
              <dd className="mt-1 font-mono text-xs font-semibold text-[var(--mrl-ink)]">
                {result.file.detected_format} ({result.file.detected_mime_type})
              </dd>
            </div>

            <div className="min-w-0">
              <dt className="mrl-section-kicker">Dimensions</dt>
              <dd className="mt-1 font-mono text-xs tabular-nums text-[var(--mrl-ink)]">
                {result.file.width && result.file.height
                  ? `${result.file.width} × ${result.file.height}`
                  : "Unavailable"}
              </dd>
            </div>

            <div className="min-w-0">
              <dt className="mrl-section-kicker">File Size</dt>
              <dd className="mt-1 font-mono text-xs tabular-nums text-[var(--mrl-ink)]">
                {formatFileSize(result.file.size_bytes)} (
                {result.file.size_bytes.toLocaleString()} bytes)
              </dd>
            </div>

            <div className="min-w-0">
              <dt className="mrl-section-kicker">Container Completeness</dt>
              <dd className="mt-1 font-mono text-xs text-[var(--mrl-ink)]">
                {result.integrity.complete_container
                  ? "Complete"
                  : result.integrity.truncated
                    ? "Truncated / Incomplete"
                    : "Structural Issues Detected"}
              </dd>
            </div>
          </dl>

          {/* Findings summary by certainty */}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div className="rounded-md border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] p-3">
              <p className="mrl-section-kicker text-[var(--mrl-ink)]">
                Confirmed Structural Errors
              </p>
              <p className="mt-1 font-mono text-lg font-semibold tabular-nums text-[var(--mrl-ink)]">
                {result.counts.confirmed_structural_errors}
              </p>
            </div>
            <div className="rounded-md border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] p-3">
              <p className="mrl-section-kicker text-[var(--mrl-ink)]">
                Inconsistency Indicators
              </p>
              <p className="mt-1 font-mono text-lg font-semibold tabular-nums text-[var(--mrl-ink)]">
                {result.counts.inconsistency_indicators}
              </p>
            </div>
            <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)] p-3">
              <p className="mrl-section-kicker">Informational Observations</p>
              <p className="mt-1 font-mono text-lg font-semibold tabular-nums text-[var(--mrl-ink)]">
                {result.counts.informational_observations}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 rounded border border-[var(--mrl-border)] bg-[var(--mrl-surface)] px-3 py-2">
            <span className="mrl-section-kicker">SHA-256</span>
            <code className="min-w-0 flex-1 break-all font-mono text-[11px] text-[var(--mrl-ink)]">
              {result.integrity.sha256}
            </code>
            <CopyButton value={result.integrity.sha256} label="Copy SHA-256" />
          </div>
        </div>
      </section>

      {/* 3. File Signature Analysis */}
      <section
        aria-labelledby="forensics-signature-heading"
        className="mrl-panel overflow-hidden"
      >
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--mrl-border)] px-5 py-3.5">
          <div>
            <div className="flex items-center gap-2">
              <span className="inline-flex h-5 items-center rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-1.5 font-mono text-[11px] font-semibold text-[var(--mrl-ink)]">
                03
              </span>
              <h2
                id="forensics-signature-heading"
                className="text-sm font-semibold text-[var(--mrl-ink)]"
              >
                File Signature Analysis
              </h2>
            </div>
            <p className="mt-0.5 text-xs text-[var(--mrl-ink-secondary)]">
              Binary magic-byte detection vs. client-declared extension and
              Content-Type.
            </p>
          </div>
          <StatusBadge variant={sigPres.variant} label={sigPres.label} showDot />
        </div>

        <div className="space-y-4 p-4 sm:p-5">
          <p className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/60 p-3 text-xs text-[var(--mrl-ink-secondary)]">
            {sigPres.summary} Client-supplied MIME types and filename extensions
            are declarative metadata only and are not authoritative proof of
            binary file format.
          </p>

          <dl className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <div>
              <dt className="mrl-section-kicker">Magic Bytes (Hex)</dt>
              <dd className="mt-1 font-mono text-xs font-semibold text-[var(--mrl-ink)]">
                {result.signature_analysis.magic_bytes_hex}
              </dd>
            </div>
            <div>
              <dt className="mrl-section-kicker">Detected Format</dt>
              <dd className="mt-1 font-mono text-xs font-semibold text-[var(--mrl-ink)]">
                {result.signature_analysis.detected_format}
              </dd>
            </div>
            <div>
              <dt className="mrl-section-kicker">Expected From Extension</dt>
              <dd className="mt-1 font-mono text-xs text-[var(--mrl-ink)]">
                {result.signature_analysis.expected_format_from_extension ??
                  "Unrecognized / None"}{" "}
                ({result.file.declared_extension ?? "no extension"})
              </dd>
            </div>
            <div>
              <dt className="mrl-section-kicker">Expected From Client MIME</dt>
              <dd className="mt-1 font-mono text-xs text-[var(--mrl-ink)]">
                {result.signature_analysis.expected_format_from_mime ??
                  "None / Generic"}{" "}
                ({result.file.declared_mime_type ?? "unset"})
              </dd>
            </div>
            <div>
              <dt className="mrl-section-kicker">Extension Mismatch</dt>
              <dd className="mt-1 font-mono text-xs font-semibold text-[var(--mrl-ink)]">
                {result.signature_analysis.extension_mismatch ? "Yes" : "No"}
              </dd>
            </div>
            <div>
              <dt className="mrl-section-kicker">MIME Mismatch</dt>
              <dd className="mt-1 font-mono text-xs font-semibold text-[var(--mrl-ink)]">
                {result.signature_analysis.mime_mismatch ? "Yes" : "No"}
              </dd>
            </div>
          </dl>
        </div>
      </section>

      {/* 4. Container Structure Explorer */}
      <ContainerStructurePanel structure={result.structure} />

      {/* 5. Forensic Findings Explorer */}
      <section
        aria-labelledby="forensics-findings-heading"
        className="mrl-panel overflow-hidden"
      >
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--mrl-border)] px-5 py-3.5">
          <div>
            <div className="flex items-center gap-2">
              <span className="inline-flex h-5 items-center rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-1.5 font-mono text-[11px] font-semibold text-[var(--mrl-ink)]">
                05
              </span>
              <h2
                id="forensics-findings-heading"
                className="text-sm font-semibold text-[var(--mrl-ink)]"
              >
                Forensic Findings Explorer
              </h2>
            </div>
            <p className="mt-0.5 text-xs text-[var(--mrl-ink-secondary)]">
              Separates confirmed container errors from consistency indicators
              and informational observations.
            </p>
          </div>

          <span className="font-mono text-xs tabular-nums text-[var(--mrl-ink-secondary)]">
            Showing {filteredFindings.length} of {result.findings.length}{" "}
            findings
          </span>
        </div>

        <div className="flex flex-col gap-2.5 border-b border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/75 px-4 py-3 sm:flex-row sm:flex-wrap sm:items-center sm:px-5">
          <div className="flex flex-wrap items-center gap-2">
            <label htmlFor="forensics-severity-filter" className="text-xs font-medium text-[var(--mrl-ink-secondary)]">
              Severity:
            </label>
            <select
              id="forensics-severity-filter"
              value={severityFilter}
              onChange={(event) =>
                setSeverityFilter(event.target.value as "all" | FindingSeverity)
              }
              className="mrl-input min-h-8 px-2.5 py-1 text-xs"
            >
              <option value="all">All ({result.findings.length})</option>
              <option value="critical">
                Critical ({result.counts.critical_count})
              </option>
              <option value="warning">
                Warning ({result.counts.warning_count})
              </option>
              <option value="info">Info ({result.counts.info_count})</option>
            </select>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <label htmlFor="forensics-certainty-filter" className="text-xs font-medium text-[var(--mrl-ink-secondary)]">
              Certainty:
            </label>
            <select
              id="forensics-certainty-filter"
              value={certaintyFilter}
              onChange={(event) =>
                setCertaintyFilter(
                  event.target.value as "all" | FindingCertainty
                )
              }
              className="mrl-input min-h-8 px-2.5 py-1 text-xs"
            >
              <option value="all">All Categories</option>
              <option value="confirmed_structural_error">
                Confirmed Structural Error (
                {result.counts.confirmed_structural_errors})
              </option>
              <option value="inconsistency_indicator">
                Inconsistency Indicator ({result.counts.inconsistency_indicators})
              </option>
              <option value="informational_observation">
                Informational Observation (
                {result.counts.informational_observations})
              </option>
            </select>
          </div>
        </div>

        <div className="p-4 sm:p-5">
          {result.findings.length === 0 ? (
            <p className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/50 p-4 text-center text-xs text-[var(--mrl-ink-secondary)]">
              No structural errors, inconsistencies, or notable anomalies were
              flagged for this file.
            </p>
          ) : filteredFindings.length === 0 ? (
            <p className="p-4 text-center text-xs text-[var(--mrl-ink-secondary)]">
              No findings match the selected severity/certainty filters.
            </p>
          ) : (
            <div className="space-y-3">
              {filteredFindings.map((finding) => {
                const sev = getFindingSeverityPresentation(finding.severity);
                const cert = getFindingCertaintyPresentation(finding.certainty);
                return (
                  <article
                    key={finding.id}
                    className={`rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)] p-4 text-xs ${cert.cardBorderClass}`}
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="min-w-0">
                        <h3 className="text-sm font-semibold text-[var(--mrl-ink)]">
                          {finding.title}
                        </h3>
                        <p className="mt-0.5 text-[11px] text-[var(--mrl-ink-secondary)]">
                          Category: {getFindingCategoryLabel(finding.category)}
                          {finding.byte_offset !== null &&
                            ` · Byte offset ${finding.byte_offset.toLocaleString()}`}
                        </p>
                      </div>

                      <div className="flex flex-wrap items-center gap-1.5">
                        <span
                          className={`inline-flex items-center rounded border px-2 py-0.5 text-[10.5px] font-medium ${cert.chipClass}`}
                        >
                          {cert.label}
                        </span>
                        <span
                          className={`inline-flex items-center rounded border px-2 py-0.5 text-[10.5px] font-medium ${sev.chipClass}`}
                        >
                          {sev.label}
                        </span>
                      </div>
                    </div>

                    <div className="mt-3 space-y-2">
                      <p className="rounded border border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/50 px-3 py-2 font-mono text-[11.5px] text-[var(--mrl-ink)]">
                        {finding.evidence}
                      </p>
                      <p className="leading-5 text-[var(--mrl-ink-secondary)]">
                        <span className="font-semibold text-[var(--mrl-ink)]">
                          Explanation:
                        </span>{" "}
                        {finding.technical_explanation}
                      </p>
                      <p className="leading-5 text-[var(--mrl-ink-secondary)]">
                        <span className="font-semibold text-[var(--mrl-ink)]">
                          Limitation:
                        </span>{" "}
                        {finding.limitation_note}
                      </p>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </div>
      </section>

      {/* 6. Metadata Anomaly Analysis */}
      <section
        aria-labelledby="forensics-anomalies-heading"
        className="mrl-panel overflow-hidden"
      >
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--mrl-border)] px-5 py-3.5">
          <div>
            <div className="flex items-center gap-2">
              <span className="inline-flex h-5 items-center rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-1.5 font-mono text-[11px] font-semibold text-[var(--mrl-ink)]">
                06
              </span>
              <h2
                id="forensics-anomalies-heading"
                className="text-sm font-semibold text-[var(--mrl-ink)]"
              >
                Metadata Anomaly Analysis
              </h2>
            </div>
            <p className="mt-0.5 text-xs text-[var(--mrl-ink-secondary)]">
              Cross-checks container headers against EXIF, XMP, IPTC, and GPS
              metadata values.
            </p>
          </div>
          <StatusBadge
            variant={
              result.metadata_anomalies.exiftool_checked
                ? "available"
                : "checking"
            }
            label={
              result.metadata_anomalies.exiftool_checked
                ? "Metadata Checked"
                : "Metadata Check Failed"
            }
          />
        </div>

        <div className="space-y-3 p-4 sm:p-5">
          <AnomalyCategoryCard
            title="Dimension Discrepancies"
            items={result.metadata_anomalies.dimension_discrepancies}
            emptyLabel="No container vs. EXIF dimension discrepancies detected."
            exiftoolChecked={result.metadata_anomalies.exiftool_checked}
          />
          <AnomalyCategoryCard
            title="Timestamp Inconsistencies"
            items={result.metadata_anomalies.timestamp_inconsistencies}
            emptyLabel="No EXIF, XMP, or GPS timestamp inconsistencies detected."
            exiftoolChecked={result.metadata_anomalies.exiftool_checked}
          />
          <AnomalyCategoryCard
            title="Identity and Software Conflicts"
            items={result.metadata_anomalies.identity_and_software_conflicts}
            emptyLabel="No conflicting creator or software declarations across groups."
            exiftoolChecked={result.metadata_anomalies.exiftool_checked}
          />
          <AnomalyCategoryCard
            title="Orientation Conflicts"
            items={result.metadata_anomalies.orientation_conflicts}
            emptyLabel="No orientation conflicts detected across IFD0, IFD1, or XMP."
            exiftoolChecked={result.metadata_anomalies.exiftool_checked}
          />
        </div>
      </section>

      {/* 7. Warnings and Limitations */}
      <section
        aria-labelledby="forensics-warnings-heading"
        className="mrl-panel overflow-hidden"
      >
        <div className="border-b border-[var(--mrl-border)] px-5 py-3.5">
          <h2
            id="forensics-warnings-heading"
            className="text-sm font-semibold text-[var(--mrl-ink)]"
          >
            Warnings and Limitations
          </h2>
        </div>

        <div className="space-y-4 p-4 text-xs sm:p-5">
          {result.warnings.length > 0 && (
            <div className="rounded-md border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] p-3.5 text-[var(--mrl-ink)]">
              <p className="font-semibold">Analysis Warnings</p>
              <ul className="mt-1.5 list-disc space-y-1 pl-4">
                {result.warnings.map((warning) => (
                  <li key={warning}>{warning}</li>
                ))}
              </ul>
            </div>
          )}

          <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/60 p-3.5 text-[var(--mrl-ink-secondary)]">
            <p className="font-semibold text-[var(--mrl-ink)]">Forensic Scope</p>
            <ul className="mt-1.5 list-disc space-y-1 pl-4">
              {result.limitations.map((limitation) => (
                <li key={limitation}>{limitation}</li>
              ))}
              <li>
                Pixel-level forensic techniques such as Error Level Analysis
                (ELA), clone detection, and PRNU sensor noise analysis are not
                included in this analysis.
              </li>
            </ul>
          </div>
        </div>
      </section>
    </div>
  );
}
