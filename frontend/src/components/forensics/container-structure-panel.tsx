"use client";

import { useState } from "react";
import { formatPngChunkCrcStatus } from "@/lib/forensics-format";
import type { ContainerStructureReport } from "@/lib/forensics-types";
import { StatusBadge } from "@/components/ui/status-badge";

const INITIAL_ROW_LIMIT = 100;

export function ContainerStructurePanel({
  structure,
}: {
  structure: ContainerStructureReport;
}) {
  const [tableExpanded, setTableExpanded] = useState(true);
  const [rowLimit, setRowLimit] = useState(INITIAL_ROW_LIMIT);

  const jpeg = structure.jpeg;
  const png = structure.png;
  const bounded = structure.container_summary;

  return (
    <section
      aria-labelledby="forensics-container-heading"
      className="mrl-panel overflow-hidden"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--mrl-border)] px-5 py-3.5">
        <div>
          <div className="flex items-center gap-2">
            <span className="inline-flex h-5 items-center rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-1.5 font-mono text-[11px] font-semibold text-[var(--mrl-ink)]">
              04
            </span>
            <h2
              id="forensics-container-heading"
              className="text-sm font-semibold text-[var(--mrl-ink)]"
            >
              Container Structure Explorer ({structure.format})
            </h2>
          </div>
          <p className="mt-0.5 text-xs text-[var(--mrl-ink-secondary)]">
            Byte-level container markers, chunks, boundaries, and structural
            integrity metrics.
          </p>
        </div>

        {(jpeg || png) && (
          <button
            type="button"
            onClick={() => setTableExpanded((prev) => !prev)}
            aria-expanded={tableExpanded}
            className="mrl-btn-secondary min-h-8 px-2.5 py-1 text-xs"
          >
            {tableExpanded
              ? `Hide ${jpeg ? "Segment" : "Chunk"} Table`
              : `Show ${jpeg ? "Segment" : "Chunk"} Table (${structure.total_segments_or_chunks})`}
          </button>
        )}
      </div>

      <div className="space-y-4 p-4 sm:p-5">
        {structure.segments_truncated && (
          <p className="rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-3 py-2 text-xs text-[var(--mrl-ink)]">
            Total {structure.total_segments_or_chunks} entries were parsed; the
            returned table is capped at the first{" "}
            {(jpeg?.segments.length ?? png?.chunks.length ?? 512).toLocaleString()}{" "}
            items for safety.
          </p>
        )}

        {/* JPEG Summary + Expandable Segment Table */}
        {jpeg && (
          <>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
              <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)] p-3">
                <p className="mrl-section-kicker">SOI / EOI</p>
                <p className="mt-1 font-mono text-xs font-semibold text-[var(--mrl-ink)]">
                  {jpeg.has_soi ? "SOI OK" : "No SOI"} ·{" "}
                  {jpeg.has_eoi ? `EOI @ ${jpeg.eoi_offset}` : "Missing EOI"}
                </p>
              </div>
              <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)] p-3">
                <p className="mrl-section-kicker">APP Segments</p>
                <p className="mt-1 font-mono text-xs font-semibold text-[var(--mrl-ink)]">
                  {Object.keys(jpeg.app_segments_summary).length > 0
                    ? Object.entries(jpeg.app_segments_summary)
                        .map(([k, v]) => `${k}:${v}`)
                        .join(", ")
                    : "None"}
                </p>
              </div>
              <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)] p-3">
                <p className="mrl-section-kicker">COM Comments</p>
                <p className="mt-1 font-mono text-sm font-semibold tabular-nums text-[var(--mrl-ink)]">
                  {jpeg.com_comment_count}
                </p>
              </div>
              <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)] p-3">
                <p className="mrl-section-kicker">DQT / DHT / DRI</p>
                <p className="mt-1 font-mono text-xs font-semibold tabular-nums text-[var(--mrl-ink)]">
                  {jpeg.dqt_count} / {jpeg.dht_count} / {jpeg.dri_count}
                </p>
              </div>
              <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)] p-3">
                <p className="mrl-section-kicker">SOF / Scans</p>
                <p className="mt-1 font-mono text-xs font-semibold text-[var(--mrl-ink)]">
                  {jpeg.sof_markers.join(", ") || "None"} · {jpeg.scan_count}{" "}
                  scan{jpeg.scan_count === 1 ? "" : "s"}
                </p>
              </div>
              <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)] p-3">
                <p className="mrl-section-kicker">Trailing Bytes</p>
                <p className="mt-1 font-mono text-sm font-semibold tabular-nums text-[var(--mrl-ink)]">
                  {jpeg.trailing_bytes_after_eoi} B
                </p>
              </div>
            </div>

            {jpeg.app_classifications.length > 0 && (
              <div className="flex flex-wrap items-center gap-1.5 text-xs">
                <span className="font-medium text-[var(--mrl-ink-secondary)]">
                  Classified payloads:
                </span>
                {jpeg.app_classifications.map((cls) => (
                  <span
                    key={cls}
                    className="rounded border border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)] px-2 py-0.5 text-[11px] font-medium text-[var(--mrl-ink-secondary)]"
                  >
                    {cls}
                  </span>
                ))}
              </div>
            )}

            {tableExpanded && jpeg.segments.length > 0 && (
              <div className="overflow-hidden rounded-md border border-[var(--mrl-border)]">
                {/* Mobile stacked view */}
                <div className="divide-y divide-[var(--mrl-border)] md:hidden">
                  {jpeg.segments.slice(0, rowLimit).map((seg) => (
                    <div
                      key={`${seg.index}-${seg.offset}`}
                      className="space-y-1 bg-[var(--mrl-surface)] px-3.5 py-2.5 text-xs"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono font-semibold text-[var(--mrl-ink)]">
                          #{seg.index} {seg.name} ({seg.marker})
                        </span>
                        <span className="font-mono text-[11px] tabular-nums text-[var(--mrl-ink-secondary)]">
                          @{seg.offset} · {seg.length} B
                        </span>
                      </div>
                      {(seg.classification || seg.detail) && (
                        <p className="text-[11px] text-[var(--mrl-ink-secondary)]">
                          {[seg.classification, seg.detail]
                            .filter(Boolean)
                            .join(" - ")}
                        </p>
                      )}
                    </div>
                  ))}
                </div>

                {/* Desktop table */}
                <div className="hidden overflow-x-auto md:block">
                  <table className="w-full border-collapse text-left text-xs">
                    <thead className="border-b border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/75 text-[11px] font-semibold uppercase tracking-wider text-[var(--mrl-ink-secondary)]">
                      <tr>
                        <th scope="col" className="w-16 px-3.5 py-2">
                          #
                        </th>
                        <th scope="col" className="w-28 px-3 py-2">
                          Marker
                        </th>
                        <th scope="col" className="w-40 px-3 py-2">
                          Classification
                        </th>
                        <th scope="col" className="w-28 px-3 py-2">
                          Offset
                        </th>
                        <th scope="col" className="w-28 px-3 py-2">
                          Length
                        </th>
                        <th scope="col" className="px-3.5 py-2">
                          Detail
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--mrl-border)] bg-[var(--mrl-surface)]">
                      {jpeg.segments.slice(0, rowLimit).map((seg) => (
                        <tr key={`${seg.index}-${seg.offset}`}>
                          <td className="px-3.5 py-2 font-mono tabular-nums text-[var(--mrl-ink-secondary)]">
                            {seg.index}
                          </td>
                          <td className="px-3 py-2 font-mono font-semibold text-[var(--mrl-ink)]">
                            {seg.name}{" "}
                            <span className="font-normal text-[var(--mrl-ink-secondary)]">
                              ({seg.marker})
                            </span>
                          </td>
                          <td className="px-3 py-2 text-[var(--mrl-ink-secondary)]">
                            {seg.classification ?? "-"}
                          </td>
                          <td className="px-3 py-2 font-mono tabular-nums text-[var(--mrl-ink-secondary)]">
                            {seg.offset.toLocaleString()}
                          </td>
                          <td className="px-3 py-2 font-mono tabular-nums text-[var(--mrl-ink-secondary)]">
                            {seg.length.toLocaleString()} B
                          </td>
                          <td className="px-3.5 py-2 text-[var(--mrl-ink-secondary)]">
                            {seg.detail ?? "-"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                {jpeg.segments.length > rowLimit && (
                  <div className="flex items-center justify-between border-t border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/50 px-4 py-2.5 text-xs">
                    <span className="text-[var(--mrl-ink-secondary)]">
                      Showing {rowLimit} of {jpeg.segments.length} segments
                    </span>
                    <button
                      type="button"
                      onClick={() => setRowLimit(jpeg.segments.length)}
                      className="mrl-btn-secondary min-h-7 px-2.5 py-1 text-xs"
                    >
                      Show all segments
                    </button>
                  </div>
                )}
              </div>
            )}
          </>
        )}

        {/* PNG Summary + Expandable Chunk Table */}
        {png && (
          <>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
              <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)] p-3">
                <p className="mrl-section-kicker">IHDR</p>
                <p className="mt-1 font-mono text-xs font-semibold text-[var(--mrl-ink)]">
                  {png.has_ihdr
                    ? png.ihdr_first
                      ? "Present (First)"
                      : "Present (Not First)"
                    : "Missing"}
                </p>
              </div>
              <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)] p-3">
                <p className="mrl-section-kicker">PLTE / IDAT</p>
                <p className="mt-1 font-mono text-xs font-semibold tabular-nums text-[var(--mrl-ink)]">
                  {png.chunk_type_counts["PLTE"] ?? 0} PLTE · {png.idat_count}{" "}
                  IDAT
                </p>
              </div>
              <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)] p-3">
                <p className="mrl-section-kicker">IEND</p>
                <p className="mt-1 font-mono text-xs font-semibold text-[var(--mrl-ink)]">
                  {png.has_iend ? `Present @ ${png.iend_offset}` : "Missing"}
                </p>
              </div>
              <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)] p-3">
                <p className="mrl-section-kicker">CRC Failures</p>
                <p
                  className={`mt-1 font-mono text-sm font-semibold tabular-nums ${
                    png.crc_failure_count > 0
                      ? "text-[var(--mrl-ink)]"
                      : "text-[var(--mrl-ink)]"
                  }`}
                >
                  {png.crc_failure_count}
                </p>
              </div>
              <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)] p-3">
                <p className="mrl-section-kicker">Zlib Checked</p>
                <p className="mt-1 font-mono text-sm font-semibold tabular-nums text-[var(--mrl-ink)]">
                  {png.compressed_chunks_checked}
                </p>
              </div>
              <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)] p-3">
                <p className="mrl-section-kicker">Trailing Bytes</p>
                <p className="mt-1 font-mono text-sm font-semibold tabular-nums text-[var(--mrl-ink)]">
                  {png.trailing_bytes_after_iend} B
                </p>
              </div>
            </div>

            {tableExpanded && png.chunks.length > 0 && (
              <div className="overflow-hidden rounded-md border border-[var(--mrl-border)]">
                {/* Mobile stacked view */}
                <div className="divide-y divide-[var(--mrl-border)] md:hidden">
                  {png.chunks.slice(0, rowLimit).map((chunk) => {
                    const crc = formatPngChunkCrcStatus(chunk);
                    return (
                      <div
                        key={`${chunk.index}-${chunk.offset}`}
                        className="space-y-1.5 bg-[var(--mrl-surface)] px-3.5 py-3 text-xs"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-mono font-semibold text-[var(--mrl-ink)]">
                            #{chunk.index} {chunk.chunk_type}
                          </span>
                          <StatusBadge variant={crc.variant} label={crc.label} />
                        </div>
                        <p className="font-mono text-[11px] tabular-nums text-[var(--mrl-ink-secondary)]">
                          offset {chunk.offset} · {chunk.length} B ·{" "}
                          {chunk.critical ? "Critical" : "Ancillary"}
                        </p>
                        <p className="text-[11px] text-[var(--mrl-ink-secondary)]">
                          {chunk.detail ?? crc.detail}
                        </p>
                      </div>
                    );
                  })}
                </div>

                {/* Desktop table */}
                <div className="hidden overflow-x-auto md:block">
                  <table className="w-full border-collapse text-left text-xs">
                    <thead className="border-b border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/75 text-[11px] font-semibold uppercase tracking-wider text-[var(--mrl-ink-secondary)]">
                      <tr>
                        <th scope="col" className="w-16 px-3.5 py-2">
                          #
                        </th>
                        <th scope="col" className="w-28 px-3 py-2">
                          Chunk
                        </th>
                        <th scope="col" className="w-28 px-3 py-2">
                          Offset
                        </th>
                        <th scope="col" className="w-28 px-3 py-2">
                          Length
                        </th>
                        <th scope="col" className="w-40 px-3 py-2">
                          CRC32 Status
                        </th>
                        <th scope="col" className="px-3.5 py-2">
                          Detail
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--mrl-border)] bg-[var(--mrl-surface)]">
                      {png.chunks.slice(0, rowLimit).map((chunk) => {
                        const crc = formatPngChunkCrcStatus(chunk);
                        return (
                          <tr key={`${chunk.index}-${chunk.offset}`}>
                            <td className="px-3.5 py-2 font-mono tabular-nums text-[var(--mrl-ink-secondary)]">
                              {chunk.index}
                            </td>
                            <td className="px-3 py-2">
                              <span className="font-mono font-semibold text-[var(--mrl-ink)]">
                                {chunk.chunk_type}
                              </span>
                              <span className="ml-1.5 text-[10.5px] text-[var(--mrl-ink-secondary)]">
                                ({chunk.critical ? "Critical" : "Ancillary"})
                              </span>
                            </td>
                            <td className="px-3 py-2 font-mono tabular-nums text-[var(--mrl-ink-secondary)]">
                              {chunk.offset.toLocaleString()}
                            </td>
                            <td className="px-3 py-2 font-mono tabular-nums text-[var(--mrl-ink-secondary)]">
                              {chunk.length.toLocaleString()} B
                            </td>
                            <td className="px-3 py-2">
                              <StatusBadge
                                variant={crc.variant}
                                label={crc.label}
                              />
                              <p className="mt-0.5 font-mono text-[10.5px] text-[var(--mrl-ink-secondary)]">
                                {crc.detail}
                              </p>
                            </td>
                            <td className="px-3.5 py-2 text-[var(--mrl-ink-secondary)]">
                              {chunk.detail ?? "-"}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>

                {png.chunks.length > rowLimit && (
                  <div className="flex items-center justify-between border-t border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/50 px-4 py-2.5 text-xs">
                    <span className="text-[var(--mrl-ink-secondary)]">
                      Showing {rowLimit} of {png.chunks.length} chunks
                    </span>
                    <button
                      type="button"
                      onClick={() => setRowLimit(png.chunks.length)}
                      className="mrl-btn-secondary min-h-7 px-2.5 py-1 text-xs"
                    >
                      Show all chunks
                    </button>
                  </div>
                )}
              </div>
            )}
          </>
        )}

        {/* TIFF, WebP, HEIC Bounded Structural Summary */}
        {bounded && (
          <div className="space-y-4">
            <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/60 p-3.5 text-xs text-[var(--mrl-ink-secondary)]">
              Bounded structural checks are performed for{" "}
              <span className="font-semibold text-[var(--mrl-ink)]">
                {bounded.container_type}
              </span>
              . Items outside the listed scope below are intentionally not
              decoded.
            </div>

            {Object.keys(bounded.details).length > 0 && (
              <dl className="grid grid-cols-1 gap-3 rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)] p-3.5 text-xs sm:grid-cols-2 lg:grid-cols-3">
                {Object.entries(bounded.details).map(([key, val]) => (
                  <div key={key} className="min-w-0">
                    <dt className="mrl-section-kicker">
                      {key.replace(/_/g, " ")}
                    </dt>
                    <dd className="mt-1 break-words font-mono text-[var(--mrl-ink)]">
                      {Array.isArray(val)
                        ? val.join(", ") || "None"
                        : val === null || val === undefined
                          ? "-"
                          : String(val)}
                    </dd>
                  </div>
                ))}
              </dl>
            )}

            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)] p-3.5 text-xs">
                <p className="mrl-section-kicker text-[var(--mrl-ink)]">
                  Checks Performed
                </p>
                <ul className="mt-2 list-disc space-y-1 pl-4 text-[var(--mrl-ink-secondary)]">
                  {bounded.checks_performed.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </div>

              <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/55 p-3.5 text-xs">
                <p className="mrl-section-kicker text-[var(--mrl-ink-secondary)]">
                  Checks Not Performed
                </p>
                <ul className="mt-2 list-disc space-y-1 pl-4 text-[var(--mrl-ink-secondary)]">
                  {bounded.checks_not_performed.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </div>
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
