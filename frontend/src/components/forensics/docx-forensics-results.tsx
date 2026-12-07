"use client";

import { useMemo, useState } from "react";
import { useManagedBlobDownload } from "@/lib/blob-download";
import { formatFileSize } from "@/lib/file-utils";
import {
  getFindingCertaintyPresentation,
  getFindingSeverityPresentation,
} from "@/lib/forensics-format";
import {
  buildDocxForensicsExportFilename,
  filterDocxForensicFindings,
  getDocxFindingCategoryLabel,
  getDocxStructuralStatusPresentation,
} from "@/lib/docx-format";
import type {
  DocxFindingCertainty,
  DocxFindingSeverity,
  DocxForensicsResponse,
} from "@/lib/docx-types";
import { CopyButton } from "@/components/ui/copy-button";
import { DownloadIcon } from "@/components/ui/icons";
import { StatusBadge } from "@/components/ui/status-badge";

export function DocxForensicsResults({
  result,
}: {
  result: DocxForensicsResponse;
}) {
  const { triggerDownload } = useManagedBlobDownload();
  const [severityFilter, setSeverityFilter] = useState<
    "all" | DocxFindingSeverity
  >("all");
  const [certaintyFilter, setCertaintyFilter] = useState<
    "all" | DocxFindingCertainty
  >("all");

  const statusPres = getDocxStructuralStatusPresentation(
    result.structural_status
  );

  const filteredFindings = useMemo(
    () =>
      filterDocxForensicFindings(result.findings, {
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
      buildDocxForensicsExportFilename(result.file.filename)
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
                DOCX Forensic Overview
              </h2>
            </div>
            <p className="mt-0.5 text-xs text-[var(--mrl-ink-secondary)]">
              {result.status === "ok"
                ? "Static ZIP/OPC container and metadata anomaly checks complete"
                : "Encrypted, damaged, or bounded DOCX forensic inspection"}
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

        <div className="border-b border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)] px-5 py-3 text-xs text-[var(--mrl-ink-secondary)]">
          {statusPres.description}
        </div>

        <div className="grid grid-cols-2 gap-4 p-4 sm:grid-cols-3 lg:grid-cols-6 sm:p-5">
          <div>
            <p className="mrl-section-kicker">Confirmed Errors</p>
            <p className="mt-1 font-mono text-lg font-semibold text-[var(--mrl-ink)] tabular-nums">
              {result.counts.confirmed_structural_errors}
            </p>
          </div>
          <div>
            <p className="mrl-section-kicker">Inconsistencies</p>
            <p className="mt-1 font-mono text-lg font-semibold text-[var(--mrl-ink)] tabular-nums">
              {result.counts.inconsistency_indicators}
            </p>
          </div>
          <div>
            <p className="mrl-section-kicker">Observations</p>
            <p className="mt-1 font-mono text-lg font-semibold text-[var(--mrl-ink-secondary)] tabular-nums">
              {result.counts.informational_observations}
            </p>
          </div>
          <div>
            <p className="mrl-section-kicker">Critical / Warning / Info</p>
            <p className="mt-1 font-mono text-sm font-semibold text-[var(--mrl-ink)] tabular-nums">
              {result.counts.critical_count} / {result.counts.warning_count} /{" "}
              {result.counts.info_count}
            </p>
          </div>
          <div>
            <p className="mrl-section-kicker">ZIP Entries / Max Ratio</p>
            <p className="mt-1 font-mono text-sm font-semibold text-[var(--mrl-ink)] tabular-nums">
              {result.zip_structure.entry_count} ({result.zip_structure.max_entry_ratio.toFixed(1)}:1)
            </p>
          </div>
          <div>
            <p className="mrl-section-kicker">CRC Errors</p>
            <p className="mt-1 font-mono text-lg font-semibold text-[var(--mrl-ink)] tabular-nums">
              {result.zip_structure.crc_errors.length}
            </p>
          </div>
        </div>

        <div className="border-t border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/45 px-5 py-3 text-xs">
          <span className="mrl-section-kicker mr-2">SHA-256:</span>
          <span className="break-all font-mono text-[var(--mrl-ink)]">
            {result.file.sha256}
          </span>
          <span className="ml-2 inline-block align-middle">
            <CopyButton value={result.file.sha256} label="Copy" />
          </span>
        </div>
      </section>

      {/* ZIP Integrity & OPC Package Topology */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section className="mrl-panel overflow-hidden">
          <div className="border-b border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)] px-5 py-3">
            <h3 className="text-sm font-semibold text-[var(--mrl-ink)]">
              ZIP Package Integrity &amp; Boundaries
            </h3>
          </div>
          <dl className="grid grid-cols-1 gap-4 p-4 text-xs sm:grid-cols-2 sm:p-5">
            <div>
              <dt className="mrl-section-kicker">Magic Header Hex</dt>
              <dd className="mt-1 font-mono text-[var(--mrl-ink)]">
                {result.zip_structure.magic_bytes_hex}
              </dd>
            </div>
            <div>
              <dt className="mrl-section-kicker">Extension / MIME Match</dt>
              <dd className="mt-1 font-mono text-[var(--mrl-ink)]">
                Ext={result.zip_structure.extension_matches ? "Match" : "Mismatch"} · MIME=
                {result.zip_structure.declared_mime_matches === null
                  ? "Neutral"
                  : result.zip_structure.declared_mime_matches
                    ? "Match"
                    : "Mismatch"}
              </dd>
            </div>
            <div>
              <dt className="mrl-section-kicker">Compressed / Uncompressed</dt>
              <dd className="mt-1 font-mono text-[var(--mrl-ink)] tabular-nums">
                {formatFileSize(result.zip_structure.total_compressed_bytes)} /{" "}
                {formatFileSize(result.zip_structure.total_uncompressed_bytes)}
              </dd>
            </div>
            <div>
              <dt className="mrl-section-kicker">Prefix / Trailing Bytes</dt>
              <dd className="mt-1 font-mono text-[var(--mrl-ink)] tabular-nums">
                {result.zip_structure.leading_bytes_before_zip} B leading ·{" "}
                {result.zip_structure.trailing_bytes_after_eocd} B trailing
              </dd>
            </div>
            <div>
              <dt className="mrl-section-kicker">Encrypted Entries</dt>
              <dd className="mt-1 font-mono text-[var(--mrl-ink)]">
                {result.zip_structure.has_encrypted_entries ? "Yes" : "No"}
              </dd>
            </div>
            <div>
              <dt className="mrl-section-kicker">CRC-32 Stream Errors</dt>
              <dd className="mt-1 font-mono text-[var(--mrl-ink)]">
                {result.zip_structure.crc_errors.length}
              </dd>
            </div>
          </dl>
          {result.zip_structure.crc_errors.length > 0 && (
            <div className="border-t border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-5 py-3 text-xs text-[var(--mrl-ink)]">
              <p className="font-semibold">Detected CRC / Stream Errors:</p>
              <ul className="mt-1 list-disc space-y-0.5 pl-4 font-mono text-[11px]">
                {result.zip_structure.crc_errors.map((err, i) => (
                  <li key={i}>{err}</li>
                ))}
              </ul>
            </div>
          )}
        </section>

        <section className="mrl-panel overflow-hidden">
          <div className="border-b border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)] px-5 py-3">
            <h3 className="text-sm font-semibold text-[var(--mrl-ink)]">
              OPC Structure &amp; Relationships Topology
            </h3>
          </div>
          <dl className="grid grid-cols-1 gap-4 p-4 text-xs sm:grid-cols-2 sm:p-5">
            <div>
              <dt className="mrl-section-kicker">Core OPC Parts</dt>
              <dd className="mt-1 font-mono text-[var(--mrl-ink)]">
                [Content_Types]={result.opc_topology.has_content_types ? "Yes" : "Missing"} · _rels/.rels=
                {result.opc_topology.has_root_rels ? "Yes" : "Missing"}
              </dd>
            </div>
            <div>
              <dt className="mrl-section-kicker">Main Document</dt>
              <dd className="mt-1 break-all font-mono text-[var(--mrl-ink)]">
                {result.opc_topology.has_main_document
                  ? result.opc_topology.main_part_path ?? "Present"
                  : "Missing"}
              </dd>
            </div>
            <div>
              <dt className="mrl-section-kicker">Property Parts Present</dt>
              <dd className="mt-1 font-mono text-[var(--mrl-ink)]">
                Core: {result.opc_topology.core_props_present ? "Yes" : "No"} ·{" "}
                App: {result.opc_topology.app_props_present ? "Yes" : "No"} ·{" "}
                Custom: {result.opc_topology.custom_props_present ? "Yes" : "No"}
              </dd>
            </div>
            <div>
              <dt className="mrl-section-kicker">CustomXML / Signatures</dt>
              <dd className="mt-1 font-mono text-[var(--mrl-ink)] tabular-nums">
                {result.opc_topology.custom_xml_parts} customXml ·{" "}
                {result.opc_topology.signature_parts.length} signature part(s)
              </dd>
            </div>
            <div>
              <dt className="mrl-section-kicker">Missing Rel Targets</dt>
              <dd className="mt-1 break-all font-mono text-[var(--mrl-ink)]">
                {result.opc_topology.missing_relationship_targets.length > 0
                  ? result.opc_topology.missing_relationship_targets.join(", ")
                  : "None"}
              </dd>
            </div>
            <div>
              <dt className="mrl-section-kicker">Orphan Unreferenced Parts</dt>
              <dd className="mt-1 break-all font-mono text-[var(--mrl-ink)]">
                {result.opc_topology.orphan_parts.length > 0
                  ? result.opc_topology.orphan_parts.join(", ")
                  : "None"}
              </dd>
            </div>
          </dl>
        </section>
      </div>

      {/* Active Content & Collaboration Indicators (Static, Non-Executing) */}
      <section className="mrl-panel overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)] px-5 py-3">
          <h3 className="text-sm font-semibold text-[var(--mrl-ink)]">
            Active-Content &amp; Collaboration Indicators (Non-Executing)
          </h3>
          <span className="text-[11px] text-[var(--mrl-ink-secondary)]">
            Presence of an indicator is not proof of malicious activity.
          </span>
        </div>

        <div className="grid grid-cols-2 gap-3 p-4 sm:grid-cols-3 lg:grid-cols-5 sm:p-5">
          {[
            ["VBA / Macros", result.indicators.has_macros_or_vba],
            ["ActiveX Parts", result.indicators.has_activex],
            ["External Links", result.indicators.has_external_relationships],
            ["UNC / Local Paths", result.indicators.has_unc_external_targets],
            ["Remote Template", result.indicators.has_remote_template],
            ["DDE / Field Codes", result.indicators.has_dde_or_external_fields],
            [
              `OLE Objects (${result.indicators.embedded_object_count})`,
              result.indicators.embedded_object_count > 0,
            ],
            ["XML Signatures", result.indicators.has_signatures],
            [
              `Comments (${result.indicators.comment_count})`,
              result.indicators.comment_count > 0,
            ],
            [
              `Revisions (${result.indicators.tracked_change_count})`,
              result.indicators.tracked_change_count > 0,
            ],
          ].map(([label, present]) => (
            <div
              key={String(label)}
              className={`rounded-md border px-3 py-2.5 text-xs ${
                present
                  ? "border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] text-[var(--mrl-ink)]"
                  : "border-[var(--mrl-border)] bg-[var(--mrl-surface)] text-[var(--mrl-ink-secondary)]"
              }`}
            >
              <p className="font-medium">{String(label)}</p>
              <p className="mt-1 font-mono text-[11px] font-semibold">
                {present ? "Detected" : "None"}
              </p>
            </div>
          ))}
        </div>
      </section>

      {/* Forensic Findings List */}
      <section className="mrl-panel overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)] px-5 py-3">
          <h3 className="text-sm font-semibold text-[var(--mrl-ink)]">
            Forensic Findings ({filteredFindings.length} of {result.findings.length})
          </h3>
          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Filter DOCX findings by severity"
              value={severityFilter}
              onChange={(e) =>
                setSeverityFilter(e.target.value as "all" | DocxFindingSeverity)
              }
              className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)] px-2.5 py-1 text-xs text-[var(--mrl-ink)]"
            >
              <option value="all">All Severities</option>
              <option value="critical">Critical Only</option>
              <option value="warning">Warning Only</option>
              <option value="info">Info Only</option>
            </select>

            <select
              aria-label="Filter DOCX findings by certainty"
              value={certaintyFilter}
              onChange={(e) =>
                setCertaintyFilter(e.target.value as "all" | DocxFindingCertainty)
              }
              className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)] px-2.5 py-1 text-xs text-[var(--mrl-ink)]"
            >
              <option value="all">All Certainty Levels</option>
              <option value="confirmed_structural_error">
                Confirmed Structural Errors
              </option>
              <option value="inconsistency_indicator">
                Inconsistency Indicators
              </option>
              <option value="informational_observation">
                Informational Observations
              </option>
            </select>
          </div>
        </div>

        <div className="divide-y divide-[var(--mrl-border)]">
          {filteredFindings.length > 0 ? (
            filteredFindings.map((finding) => {
              const sev = getFindingSeverityPresentation(finding.severity);
              const cert = getFindingCertaintyPresentation(finding.certainty);
              return (
                <article key={finding.id} className="p-4 sm:p-5">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span
                          className={`rounded border px-2 py-0.5 text-[10.5px] font-medium ${sev.chipClass}`}
                        >
                          {sev.label}
                        </span>
                        <span
                          className={`rounded border px-2 py-0.5 text-[10.5px] font-medium ${cert.chipClass}`}
                        >
                          {cert.label}
                        </span>
                        <span className="rounded border border-[var(--mrl-border)] bg-[var(--mrl-bg)] px-2 py-0.5 text-[10.5px] font-medium text-[var(--mrl-ink-secondary)]">
                          {getDocxFindingCategoryLabel(finding.category)}
                        </span>
                      </div>
                      <h4 className="text-sm font-semibold text-[var(--mrl-ink)]">
                        {finding.title}
                      </h4>
                    </div>

                    {finding.part_path && (
                      <span className="rounded border border-[var(--mrl-border)] bg-[var(--mrl-bg)] px-2 py-0.5 font-mono text-[11px] text-[var(--mrl-ink-secondary)]">
                        {finding.part_path}
                      </span>
                    )}
                  </div>

                  <p className="mt-2 break-words rounded border border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/55 px-3 py-2 font-mono text-[11px] text-[var(--mrl-ink)]">
                    {finding.evidence}
                  </p>

                  <details className="mt-2.5 text-xs text-[var(--mrl-ink-secondary)]">
                    <summary className="cursor-pointer font-medium text-[var(--mrl-ink)] hover:text-[var(--mrl-ink)]">
                      Technical explanation &amp; limitation notes
                    </summary>
                    <div className="mt-2 space-y-1.5 border-l-2 border-[var(--mrl-border)] pl-3 leading-5">
                      <p>{finding.technical_explanation}</p>
                      <p className="text-[var(--mrl-ink-secondary)]">
                        <strong>Limitation:</strong> {finding.limitation_note}
                      </p>
                    </div>
                  </details>
                </article>
              );
            })
          ) : (
            <div className="p-6 text-center text-xs text-[var(--mrl-ink-secondary)]">
              {result.findings.length === 0
                ? "No forensic anomalies, active-content flags, or structural errors detected."
                : "No findings match the current severity or certainty filters."}
            </div>
          )}
        </div>
      </section>

      {/* Warnings & Limitations */}
      <section className="mrl-panel p-4 sm:p-5">
        <h3 className="text-sm font-semibold text-[var(--mrl-ink)]">
          Warnings &amp; Scope Limitations
        </h3>
        {result.warnings.length > 0 && (
          <div className="mt-3 rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] p-3 text-xs text-[var(--mrl-ink)]">
            <ul className="list-disc space-y-1 pl-4">
              {result.warnings.map((w, i) => (
                <li key={i}>{w}</li>
              ))}
            </ul>
          </div>
        )}
        <ul className="mt-3 list-disc space-y-1.5 pl-4 text-xs leading-5 text-[var(--mrl-ink-secondary)]">
          {result.limitations.map((lim, i) => (
            <li key={i}>{lim}</li>
          ))}
        </ul>
      </section>
    </div>
  );
}
