"use client";

import { useState } from "react";
import { useManagedBlobDownload } from "@/lib/blob-download";
import { formatFileSize } from "@/lib/file-utils";
import {
  buildProvenanceExportFilename,
  formatDigitalSourceTypeLabel,
  formatProvenanceActionName,
  getCertificateTrustPresentation,
  getSignatureStatusPresentation,
  getVerificationStatusPresentation,
} from "@/lib/provenance-format";
import type {
  ImageProvenanceResponse,
  ValidationCodeEntry,
} from "@/lib/provenance-types";
import { MetadataValueDisplay } from "@/components/inspector/metadata-value-display";
import { CopyButton } from "@/components/ui/copy-button";
import { DownloadIcon } from "@/components/ui/icons";
import { StatusBadge } from "@/components/ui/status-badge";

function InfoRow({
  label,
  value,
  mono = false,
  copyable = false,
}: {
  label: string;
  value: string | number | null | undefined;
  mono?: boolean;
  copyable?: boolean;
}) {
  const display =
    value === null || value === undefined || value === ""
      ? "-"
      : String(value);

  return (
    <div className="min-w-0">
      <dt className="mrl-section-kicker">{label}</dt>
      <dd className="mt-1 flex flex-wrap items-center gap-2">
        <span
          className={`break-words text-xs text-[var(--mrl-ink)] ${
            mono ? "font-mono tabular-nums" : ""
          }`}
        >
          {display}
        </span>
        {copyable && display !== "-" && (
          <CopyButton value={display} label={`Copy ${label}`} />
        )}
      </dd>
    </div>
  );
}

function ValidationCodesList({ codes }: { codes: ValidationCodeEntry[] }) {
  if (codes.length === 0) {
    return (
      <p className="text-xs text-[var(--mrl-ink-secondary)]">
        No SDK validation codes reported.
      </p>
    );
  }

  return (
    <ul className="divide-y divide-[var(--mrl-border)] rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)]">
      {codes.map((entry, idx) => {
        const badgeClass =
          entry.outcome === "success"
            ? "border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] text-[var(--mrl-ink)]"
            : entry.outcome === "failure"
              ? "border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] text-[var(--mrl-ink)]"
              : "border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)] text-[var(--mrl-ink-secondary)]";

        return (
          <li
            key={`${entry.code}-${entry.outcome}-${idx}`}
            className="flex flex-col gap-1 px-3.5 py-2.5 text-xs sm:flex-row sm:items-start sm:justify-between"
          >
            <div className="min-w-0 flex-1">
              <p className="break-all font-mono text-[11.5px] font-semibold text-[var(--mrl-ink)]">
                {entry.code}
              </p>
              {entry.explanation && (
                <p className="mt-0.5 text-[var(--mrl-ink-secondary)]">{entry.explanation}</p>
              )}
            </div>
            <span
              className={`inline-flex w-fit shrink-0 items-center rounded border px-2 py-0.5 text-[10.5px] font-medium ${badgeClass}`}
            >
              {entry.outcome}
            </span>
          </li>
        );
      })}
    </ul>
  );
}

export function ProvenanceResults({
  result,
}: {
  result: ImageProvenanceResponse;
}) {
  const { triggerDownload } = useManagedBlobDownload();
  const [showValidationCodes, setShowValidationCodes] = useState(
    result.certificate_trust.validation_codes.some(
      (c) => c.outcome === "failure"
    )
  );
  const [showRawManifest, setShowRawManifest] = useState(false);

  const overviewPres = getVerificationStatusPresentation(
    result.verification_status
  );
  const sigPres = getSignatureStatusPresentation(result.signature);
  const trustPres = getCertificateTrustPresentation(result.certificate_trust);
  const manifest = result.manifest;

  const handleExportJson = () => {
    const jsonText = JSON.stringify(result, null, 2);
    const blob = new Blob([jsonText], { type: "application/json" });
    triggerDownload(blob, buildProvenanceExportFilename(result.file.filename));
  };

  return (
    <div className="space-y-6">
      {/* 1. Verification Overview */}
      <section
        aria-labelledby="provenance-overview-heading"
        className="mrl-panel overflow-hidden"
      >
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--mrl-border)] px-5 py-3.5">
          <div>
            <div className="flex items-center gap-2">
              <span className="inline-flex h-5 items-center rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-1.5 font-mono text-[11px] font-semibold text-[var(--mrl-ink)]">
                02
              </span>
              <h2
                id="provenance-overview-heading"
                className="text-sm font-semibold text-[var(--mrl-ink)]"
              >
                Verification Overview
              </h2>
            </div>
            <p className="mt-0.5 text-xs text-[var(--mrl-ink-secondary)]">
              C2PA Content Credentials verification
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge
              variant={overviewPres.variant}
              label={overviewPres.label}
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
          <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/60 p-3.5">
            <p className="text-xs font-medium text-[var(--mrl-ink)]">
              {result.verdict_summary}
            </p>
            <p className="mt-1.5 text-[11px] leading-4 text-[var(--mrl-ink-secondary)]">
              C2PA verification checks cryptographic claim bindings and
              certificate chains. A valid signature confirms structural manifest
              integrity rather than truthfulness of assertions, and absent
              credentials do not prove human creation or lack of editing.
            </p>
          </div>

          <dl className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <InfoRow label="Filename" value={result.file.filename} mono />
            <InfoRow
              label="Format & Dimensions"
              value={
                result.file.width && result.file.height
                  ? `${result.file.detected_format} · ${result.file.width} × ${result.file.height}`
                  : result.file.detected_format
              }
              mono
            />
            <InfoRow
              label="File Size"
              value={`${formatFileSize(result.file.size_bytes)} (${result.file.size_bytes.toLocaleString()} bytes)`}
              mono
            />
            <InfoRow
              label="C2PA Manifest"
              value={
                result.c2pa_present
                  ? result.is_embedded === false
                    ? "Referenced (Remote)"
                    : "Present (Embedded)"
                  : "Not present"
              }
            />
          </dl>

          <div className="flex flex-wrap items-center gap-2 rounded border border-[var(--mrl-border)] bg-[var(--mrl-surface)] px-3 py-2">
            <span className="mrl-section-kicker">SHA-256</span>
            <code className="min-w-0 flex-1 break-all font-mono text-[11px] text-[var(--mrl-ink)]">
              {result.sha256}
            </code>
            <CopyButton value={result.sha256} label="Copy SHA-256" />
          </div>
        </div>
      </section>

      {/* 2 & 3. Signature Verification & Certificate Trust (explicitly separated) */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* 2. Signature Verification */}
        <section
          aria-labelledby="provenance-signature-heading"
          className="mrl-panel flex flex-col overflow-hidden"
        >
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--mrl-border)] px-5 py-3.5">
            <h2
              id="provenance-signature-heading"
              className="text-sm font-semibold text-[var(--mrl-ink)]"
            >
              Signature Verification
            </h2>
            <StatusBadge
              variant={sigPres.variant}
              label={sigPres.label}
              showDot
            />
          </div>

          <div className="flex-1 space-y-4 p-4 sm:p-5">
            <dl className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <InfoRow
                label="Claim Signature Validity"
                value={sigPres.claimLabel}
              />
              <InfoRow
                label="Asset Data-Hash Validity"
                value={sigPres.hashLabel}
              />
              <InfoRow
                label="Signing Algorithm"
                value={result.signature.algorithm}
                mono
              />
              <InfoRow
                label="Signing Date"
                value={result.signature.signed_at}
                mono
              />
              <div className="sm:col-span-2">
                <InfoRow
                  label="Timestamp Authority"
                  value={result.signature.timestamp_authority}
                />
              </div>
            </dl>

            {result.certificate_trust.trust_status === "expired" && (
              <p className="rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-3 py-2 text-xs text-[var(--mrl-ink)]">
                Certificate expiration is evaluated separately from raw asset
                hashing: review data-hash validity above alongside certificate
                validity in Certificate Trust.
              </p>
            )}
          </div>
        </section>

        {/* 3. Certificate Trust */}
        <section
          aria-labelledby="provenance-trust-heading"
          className="mrl-panel flex flex-col overflow-hidden"
        >
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--mrl-border)] px-5 py-3.5">
            <h2
              id="provenance-trust-heading"
              className="text-sm font-semibold text-[var(--mrl-ink)]"
            >
              Certificate Trust
            </h2>
            <StatusBadge
              variant={trustPres.variant}
              label={trustPres.label}
              showDot
            />
          </div>

          <div className="flex-1 space-y-4 p-4 sm:p-5">
            <dl className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <InfoRow label="Trust Mode" value={trustPres.trustModeLabel} />
              <InfoRow
                label="Revocation Status"
                value={trustPres.revocationLabel}
              />
              <InfoRow label="Issuer" value={result.certificate_trust.issuer} />
              <InfoRow
                label="Subject / Common Name"
                value={
                  result.certificate_trust.subject ??
                  result.certificate_trust.common_name
                }
              />
              <InfoRow
                label="Valid From"
                value={result.certificate_trust.valid_from}
                mono
              />
              <InfoRow
                label="Valid To"
                value={result.certificate_trust.valid_to}
                mono
              />
              <InfoRow
                label="Network OCSP Lookups"
                value={
                  result.certificate_trust.network_ocsp_enabled
                    ? "Enabled"
                    : "Disabled (offline privacy policy)"
                }
              />
              <InfoRow
                label="Remote Manifest Fetch"
                value={
                  result.certificate_trust.remote_manifest_fetch_enabled
                    ? "Enabled"
                    : "Disabled (offline privacy policy)"
                }
              />
            </dl>

            {result.certificate_trust.validation_codes.length > 0 && (
              <div className="border-t border-[var(--mrl-border)] pt-3">
                <button
                  type="button"
                  onClick={() => setShowValidationCodes((prev) => !prev)}
                  aria-expanded={showValidationCodes}
                  className="mrl-btn-secondary min-h-8 px-2.5 py-1 text-xs"
                >
                  {showValidationCodes
                    ? `Hide SDK Validation Codes (${result.certificate_trust.validation_codes.length})`
                    : `Show SDK Validation Codes (${result.certificate_trust.validation_codes.length})`}
                </button>
                {showValidationCodes && (
                  <div className="mt-3">
                    <ValidationCodesList
                      codes={result.certificate_trust.validation_codes}
                    />
                  </div>
                )}
              </div>
            )}
          </div>
        </section>
      </div>

      {/* 4. Manifest Information */}
      <section
        aria-labelledby="provenance-manifest-heading"
        className="mrl-panel overflow-hidden"
      >
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--mrl-border)] px-5 py-3.5">
          <h2
            id="provenance-manifest-heading"
            className="text-sm font-semibold text-[var(--mrl-ink)]"
          >
            Manifest Information
          </h2>
          {manifest && (
            <span className="font-mono text-xs tabular-nums text-[var(--mrl-ink-secondary)]">
              {manifest.manifest_count} manifest
              {manifest.manifest_count === 1 ? "" : "s"} in store
            </span>
          )}
        </div>

        <div className="space-y-4 p-4 sm:p-5">
          {!manifest ? (
            <p className="text-xs text-[var(--mrl-ink-secondary)]">
              No decoded C2PA manifest store is available for this file.
            </p>
          ) : (
            <>
              <dl className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
                <div className="sm:col-span-2 lg:col-span-2">
                  <InfoRow
                    label="Active Manifest ID"
                    value={manifest.active_manifest_id}
                    mono
                    copyable
                  />
                </div>
                <InfoRow
                  label="Manifest Count"
                  value={manifest.manifest_count}
                  mono
                />
                <InfoRow label="Title" value={manifest.title} />
                <InfoRow
                  label="Manifest Media Type"
                  value={manifest.format}
                  mono
                />
                <InfoRow
                  label="Claim Version"
                  value={manifest.claim_version}
                  mono
                />
                <InfoRow
                  label="Claim Generator"
                  value={manifest.claim_generator}
                />
                <InfoRow
                  label="Creators"
                  value={
                    manifest.creators.length > 0
                      ? manifest.creators.join(", ")
                      : null
                  }
                />
                <InfoRow
                  label="Software Agents"
                  value={
                    manifest.software_agents.length > 0
                      ? manifest.software_agents.join(", ")
                      : null
                  }
                />
              </dl>

              <div className="border-t border-[var(--mrl-border)] pt-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <button
                    type="button"
                    onClick={() => setShowRawManifest((prev) => !prev)}
                    aria-expanded={showRawManifest}
                    className="mrl-btn-secondary min-h-8 px-2.5 py-1 text-xs"
                  >
                    {showRawManifest
                      ? "Hide Raw Assertions & Manifest Store"
                      : `Inspect Assertions (${manifest.assertions.length}) & Raw Store`}
                  </button>
                  {manifest.raw_manifest_truncated && (
                    <span className="text-[11px] font-medium text-[var(--mrl-ink)]">
                      Raw manifest store omitted due to size bound.
                    </span>
                  )}
                </div>

                {showRawManifest && (
                  <div className="mt-3 space-y-3">
                    {manifest.assertions.length > 0 && (
                      <div className="space-y-2">
                        <p className="mrl-section-kicker">
                          Manifest Assertions
                        </p>
                        <div className="divide-y divide-[var(--mrl-border)] rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)]">
                          {manifest.assertions.map((assertion, idx) => (
                            <div
                              key={`${assertion.label}-${idx}`}
                              className="space-y-1.5 p-3"
                            >
                              <p className="break-all font-mono text-xs font-semibold text-[var(--mrl-ink)]">
                                {assertion.label}
                              </p>
                              <MetadataValueDisplay
                                value={assertion.data}
                                maxPreviewLength={160}
                              />
                            </div>
                          ))}
                        </div>
                      </div>
                    )}

                    {manifest.raw_manifest_store && (
                      <div className="space-y-1.5">
                        <p className="mrl-section-kicker">
                          Raw Manifest Store JSON
                        </p>
                        <MetadataValueDisplay
                          value={manifest.raw_manifest_store}
                          maxPreviewLength={180}
                        />
                      </div>
                    )}
                  </div>
                )}
              </div>
            </>
          )}
        </div>
      </section>

      {/* 5 & 6. Content History + AI & Content Assertions */}
      {manifest && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          {/* 5. Content History */}
          <section
            aria-labelledby="provenance-history-heading"
            className="mrl-panel overflow-hidden"
          >
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--mrl-border)] px-5 py-3.5">
              <h2
                id="provenance-history-heading"
                className="text-sm font-semibold text-[var(--mrl-ink)]"
              >
                Content History
              </h2>
              <span className="font-mono text-xs tabular-nums text-[var(--mrl-ink-secondary)]">
                {manifest.actions.length} action
                {manifest.actions.length === 1 ? "" : "s"}
              </span>
            </div>

            <div className="p-4 sm:p-5">
              {manifest.actions.length === 0 ? (
                <p className="text-xs text-[var(--mrl-ink-secondary)]">
                  No C2PA action records were declared in this manifest.
                </p>
              ) : (
                <ol className="divide-y divide-[var(--mrl-border)] rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)]">
                  {manifest.actions.map((act, idx) => (
                    <li
                      key={`${act.action}-${idx}`}
                      className="space-y-1.5 px-3.5 py-3 text-xs"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-semibold text-[var(--mrl-ink)]">
                          {formatProvenanceActionName(act.action)}
                        </span>
                        <span className="font-mono text-[11px] text-[var(--mrl-ink-secondary)]">
                          {act.action}
                        </span>
                      </div>

                      {(act.software_agent || act.when) && (
                        <p className="text-[11px] text-[var(--mrl-ink-secondary)]">
                          {[act.software_agent, act.when]
                            .filter(Boolean)
                            .join(" · ")}
                        </p>
                      )}

                      {act.digital_source_type && (
                        <p className="text-[11px] text-[var(--mrl-ink-secondary)]">
                          Source Type:{" "}
                          <span className="font-medium">
                            {formatDigitalSourceTypeLabel(
                              act.digital_source_type
                            )}
                          </span>
                        </p>
                      )}

                      {act.description && (
                        <p className="text-[11px] text-[var(--mrl-ink-secondary)]">
                          {act.description}
                        </p>
                      )}
                    </li>
                  ))}
                </ol>
              )}
            </div>
          </section>

          {/* 6. AI and Content Assertions */}
          <section
            aria-labelledby="provenance-ai-heading"
            className="mrl-panel overflow-hidden"
          >
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--mrl-border)] px-5 py-3.5">
              <h2
                id="provenance-ai-heading"
                className="text-sm font-semibold text-[var(--mrl-ink)]"
              >
                AI and Content Assertions
              </h2>
              <StatusBadge
                variant={
                  manifest.ai_assertions.has_ai_declarations
                    ? "checking"
                    : "planned"
                }
                label={
                  manifest.ai_assertions.has_ai_declarations
                    ? "AI Declarations Present"
                    : "No AI Declarations Found"
                }
              />
            </div>

            <div className="space-y-4 p-4 sm:p-5">
              <p className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/60 p-3 text-xs text-[var(--mrl-ink-secondary)]">
                {manifest.ai_assertions.interpretation_note}
              </p>

              <div className="space-y-3 text-xs">
                <div>
                  <p className="mrl-section-kicker">
                    Declared Digital Source Types
                  </p>
                  {manifest.ai_assertions.digital_source_types.length === 0 ? (
                    <p className="mt-1 text-[var(--mrl-ink-secondary)]">
                      None declared in C2PA actions.
                    </p>
                  ) : (
                    <ul className="mt-1.5 space-y-1.5">
                      {manifest.ai_assertions.digital_source_types.map(
                        (dst) => (
                          <li
                            key={dst}
                            className="rounded border border-[var(--mrl-border)] bg-[var(--mrl-surface)] px-3 py-2"
                          >
                            <p className="font-medium text-[var(--mrl-ink)]">
                              {formatDigitalSourceTypeLabel(dst)}
                            </p>
                            <p className="mt-0.5 break-all font-mono text-[10.5px] text-[var(--mrl-ink-secondary)]">
                              {dst}
                            </p>
                          </li>
                        )
                      )}
                    </ul>
                  )}
                </div>

                <div>
                  <p className="mrl-section-kicker">
                    Training / Mining Preferences
                  </p>
                  {manifest.ai_assertions.training_mining_preferences.length ===
                  0 ? (
                    <p className="mt-1 text-[var(--mrl-ink-secondary)]">
                      No training or mining assertions declared.
                    </p>
                  ) : (
                    <div className="mt-1.5 space-y-2">
                      {manifest.ai_assertions.training_mining_preferences.map(
                        (pref, idx) => (
                          <div
                            key={idx}
                            className="rounded border border-[var(--mrl-border)] bg-[var(--mrl-surface)] p-2.5"
                          >
                            <MetadataValueDisplay
                              value={pref}
                              maxPreviewLength={160}
                            />
                          </div>
                        )
                      )}
                    </div>
                  )}
                </div>
              </div>
            </div>
          </section>
        </div>
      )}

      {/* 7. Ingredients */}
      {manifest && (
        <section
          aria-labelledby="provenance-ingredients-heading"
          className="mrl-panel overflow-hidden"
        >
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--mrl-border)] px-5 py-3.5">
            <h2
              id="provenance-ingredients-heading"
              className="text-sm font-semibold text-[var(--mrl-ink)]"
            >
              Ingredients
            </h2>
            <span className="font-mono text-xs tabular-nums text-[var(--mrl-ink-secondary)]">
              {manifest.ingredients.length} ingredient
              {manifest.ingredients.length === 1 ? "" : "s"}
            </span>
          </div>

          <div className="space-y-3 p-4 sm:p-5">
            {manifest.ingredients_truncated && (
              <p className="rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-3 py-2 text-xs text-[var(--mrl-ink)]">
                Ingredient list was truncated due to depth or item safety
                limits.
              </p>
            )}

            {manifest.ingredients.length === 0 ? (
              <p className="text-xs text-[var(--mrl-ink-secondary)]">
                No source asset ingredients are recorded in this manifest.
              </p>
            ) : (
              <div className="divide-y divide-[var(--mrl-border)] rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)]">
                {manifest.ingredients.map((ing, idx) => {
                  const ingPres = getVerificationStatusPresentation(
                    ing.validation_status
                  );
                  return (
                    <div
                      key={`${ing.instance_id ?? ing.title ?? idx}-${idx}`}
                      className="space-y-2 p-3.5 text-xs"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="min-w-0">
                          <p className="break-all font-semibold text-[var(--mrl-ink)]">
                            {ing.title ?? "Unnamed Ingredient"}
                          </p>
                          <p className="mt-0.5 font-mono text-[11px] text-[var(--mrl-ink-secondary)]">
                            {[
                              ing.relationship ?? "component",
                              ing.format,
                              `depth ${ing.depth}`,
                            ]
                              .filter(Boolean)
                              .join(" · ")}
                          </p>
                        </div>

                        <StatusBadge
                          variant={ingPres.variant}
                          label={ingPres.label}
                        />
                      </div>

                      {ing.active_manifest_id && (
                        <p className="break-all font-mono text-[11px] text-[var(--mrl-ink-secondary)]">
                          Manifest: {ing.active_manifest_id}
                        </p>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </section>
      )}

      {/* 8. Supplementary Metadata (ExifTool - explicitly unsigned) */}
      <section
        aria-labelledby="provenance-supplementary-heading"
        className="mrl-panel overflow-hidden"
      >
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--mrl-border)] px-5 py-3.5">
          <div>
            <h2
              id="provenance-supplementary-heading"
              className="text-sm font-semibold text-[var(--mrl-ink)]"
            >
              Supplementary Metadata
            </h2>
            <p className="mt-0.5 text-xs text-[var(--mrl-ink-secondary)]">
              Optional descriptive XMP/IPTC/JUMBF fields read from embedded
              image metadata.
            </p>
          </div>
          <StatusBadge variant="planned" label="Unsigned Metadata" />
        </div>

        <div className="space-y-3 p-4 sm:p-5">
          <p className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/60 p-3 text-xs text-[var(--mrl-ink-secondary)]">
            {result.supplementary_metadata_signals.note}
          </p>

          {!result.supplementary_metadata_signals.checked ? (
            <p className="text-xs text-[var(--mrl-ink-secondary)]">
              Supplementary metadata inspection was unavailable for this file.
            </p>
          ) : result.supplementary_metadata_signals.signals.length === 0 ? (
            <p className="text-xs text-[var(--mrl-ink-secondary)]">
              No supplementary AI or creator metadata tags were detected in the
              file.
            </p>
          ) : (
            <div className="divide-y divide-[var(--mrl-border)] rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)]">
              {result.supplementary_metadata_signals.signals.map((sig, idx) => (
                <div
                  key={`${sig.qualified_name}-${idx}`}
                  className="flex flex-col gap-1.5 px-3.5 py-2.5 text-xs sm:flex-row sm:items-start sm:justify-between"
                >
                  <div className="min-w-0">
                    <span className="inline-block rounded border border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)] px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[var(--mrl-ink-secondary)]">
                      {sig.group}
                    </span>
                    <span className="ml-2 break-all font-mono font-medium text-[var(--mrl-ink)]">
                      {sig.name}
                    </span>
                  </div>
                  <div className="min-w-0 sm:max-w-md sm:text-right">
                    <MetadataValueDisplay
                      value={sig.value}
                      maxPreviewLength={120}
                    />
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </section>

      {/* 9. Warnings and Limitations */}
      <section
        aria-labelledby="provenance-warnings-heading"
        className="mrl-panel overflow-hidden"
      >
        <div className="border-b border-[var(--mrl-border)] px-5 py-3.5">
          <h2
            id="provenance-warnings-heading"
            className="text-sm font-semibold text-[var(--mrl-ink)]"
          >
            Warnings and Limitations
          </h2>
        </div>

        <div className="space-y-4 p-4 text-xs sm:p-5">
          {result.warnings.length > 0 && (
            <div className="rounded-md border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] p-3.5 text-[var(--mrl-ink)]">
              <p className="font-semibold">Verification Warnings</p>
              <ul className="mt-1.5 list-disc space-y-1 pl-4">
                {result.warnings.map((warning) => (
                  <li key={warning}>{warning}</li>
                ))}
              </ul>
            </div>
          )}

          <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/60 p-3.5 text-[var(--mrl-ink-secondary)]">
            <p className="font-semibold text-[var(--mrl-ink)]">Scope &amp; Policy</p>
            <ul className="mt-1.5 list-disc space-y-1 pl-4">
              {result.limitations.map((limitation) => (
                <li key={limitation}>{limitation}</li>
              ))}
            </ul>
          </div>
        </div>
      </section>
    </div>
  );
}
