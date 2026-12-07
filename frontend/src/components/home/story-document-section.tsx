const DOC_EXTRACTED_TAGS = [
  { group: "PDF /Info", label: "Author", value: "R. Henderson" },
  { group: "PDF XMP", label: "Creator Tool", value: "Editorial Layout 2025" },
  { group: "DOCX Core", label: "Revision", value: "Rev 14 · 4 prior saves" },
  { group: "DOCX App", label: "Company", value: "Northgate Press" },
  { group: "DOCX Custom", label: "Custom Property", value: "ProjectCode: B-409" },
] as const;

export function StoryDocumentSection() {
  return (
    <section
      id="story-documents"
      aria-labelledby="story-documents-heading"
      data-testid="story-section-documents"
      className="relative bg-[var(--mrl-bg)] py-14 sm:py-20 lg:py-24"
    >
      <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8">
        <div className="mb-12 border-t border-[var(--mrl-border)]/70 sm:mb-16" />
        <div className="grid items-center gap-10 lg:grid-cols-12 lg:gap-14">
          {/* Realistic Document Specimens (Left on Desktop for Asymmetric Rhythm) */}
          <div className="order-2 lg:order-1 lg:col-span-7">
            <div className="space-y-5">
              {/* Two Paired Specimens: PDF + DOCX */}
              <div className="grid gap-5 sm:grid-cols-2">
                {/* Realistic PDF Specimen */}
                <div
                  data-doc-specimen
                  className="rounded-[6px] border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface)] p-5"
                >
                  <div className="flex items-center justify-between border-b border-[var(--mrl-border)] pb-3 text-xs">
                    <span className="font-medium text-[var(--mrl-ink)]">
                      quarterly_brief.pdf
                    </span>
                    <span className="rounded-[3px] border border-[var(--mrl-border)] bg-[var(--mrl-bg)] px-1.5 py-0.5 text-[10px] font-medium text-[var(--mrl-ink-secondary)]">
                      PDF 1.7
                    </span>
                  </div>

                  {/* Minimalist miniature document page representation */}
                  <div className="mt-4 space-y-2.5 rounded-[4px] border border-[var(--mrl-border)] bg-[var(--mrl-bg)]/55 p-3.5">
                    <div className="h-2.5 w-2/3 rounded-[1px] bg-[var(--mrl-ink)]/85" />
                    <div className="h-1.5 w-full rounded-[1px] bg-[var(--mrl-ink-secondary)]/30" />
                    <div className="h-1.5 w-11/12 rounded-[1px] bg-[var(--mrl-ink-secondary)]/30" />
                    <div className="h-1.5 w-4/5 rounded-[1px] bg-[var(--mrl-ink-secondary)]/30" />
                    <div className="mt-3 flex flex-wrap gap-1.5 border-t border-[var(--mrl-border)] pt-2.5">
                      <span className="rounded-[3px] bg-[var(--mrl-surface)] px-2 py-0.5 text-[10px] text-[var(--mrl-ink-secondary)]">
                        /Info catalog
                      </span>
                      <span className="rounded-[3px] bg-[var(--mrl-surface)] px-2 py-0.5 text-[10px] text-[var(--mrl-ink-secondary)]">
                        XMP stream
                      </span>
                    </div>
                  </div>
                </div>

                {/* Realistic DOCX Specimen */}
                <div
                  data-doc-specimen
                  className="rounded-[6px] border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface)] p-5"
                >
                  <div className="flex items-center justify-between border-b border-[var(--mrl-border)] pb-3 text-xs">
                    <span className="font-medium text-[var(--mrl-ink)]">
                      agreement_draft.docx
                    </span>
                    <span className="rounded-[3px] border border-[var(--mrl-border)] bg-[var(--mrl-bg)] px-1.5 py-0.5 text-[10px] font-medium text-[var(--mrl-ink-secondary)]">
                      OOXML
                    </span>
                  </div>

                  <div className="mt-4 space-y-2.5 rounded-[4px] border border-[var(--mrl-border)] bg-[var(--mrl-bg)]/55 p-3.5">
                    <div className="h-2.5 w-1/2 rounded-[1px] bg-[var(--mrl-ink)]/85" />
                    <div className="h-1.5 w-full rounded-[1px] bg-[var(--mrl-ink-secondary)]/30" />
                    <div className="h-1.5 w-10/12 rounded-[1px] bg-[var(--mrl-ink-secondary)]/30" />
                    <div className="h-1.5 w-3/4 rounded-[1px] bg-[var(--mrl-ink-secondary)]/30" />
                    <div className="mt-3 flex flex-wrap gap-1.5 border-t border-[var(--mrl-border)] pt-2.5">
                      <span className="rounded-[3px] bg-[var(--mrl-surface)] px-2 py-0.5 text-[10px] text-[var(--mrl-ink-secondary)]">
                        core.xml
                      </span>
                      <span className="rounded-[3px] bg-[var(--mrl-surface)] px-2 py-0.5 text-[10px] text-[var(--mrl-ink-secondary)]">
                        app.xml
                      </span>
                      <span className="rounded-[3px] bg-[var(--mrl-surface)] px-2 py-0.5 text-[10px] text-[var(--mrl-ink-secondary)]">
                        custom.xml
                      </span>
                    </div>
                  </div>
                </div>
              </div>

              {/* Unboxed Metadata Removal List */}
              <div className="relative border-t border-[var(--mrl-border)] pt-4">
                <div className="flex items-center justify-end text-xs">
                  <span data-doc-status className="font-medium text-[var(--mrl-accent)]">
                    Cleaned copy verified
                  </span>
                </div>

                <div className="mt-2.5 divide-y divide-[var(--mrl-border)] border-y border-[var(--mrl-border)]">
                  {DOC_EXTRACTED_TAGS.map((tag) => (
                    <div
                      key={tag.label}
                      data-doc-chip
                      className="flex items-center justify-between gap-2 py-2 text-sm"
                    >
                      <span className="text-[var(--mrl-ink-secondary)]">
                        <span className="font-medium text-[var(--mrl-ink)]">
                          {tag.label}
                        </span>{" "}
                        <span className="text-xs">({tag.group})</span>
                      </span>
                      <span className="truncate text-xs tabular-nums text-[var(--mrl-ink-secondary)]">
                        {tag.value}
                      </span>
                    </div>
                  ))}
                </div>

                {/* Before vs After Comparison Result Row */}
                <div
                  data-doc-compare
                  className="mt-3 flex flex-wrap items-center justify-between gap-3 text-xs tabular-nums"
                >
                  <span className="text-[var(--mrl-ink-secondary)]">
                    Original vs. Cleaned Comparison:{" "}
                    <strong className="font-medium text-[var(--mrl-ink)]">
                      5 identifying tags removed
                    </strong>
                  </span>
                  <span className="text-xs text-[var(--mrl-accent)]">
                    Document body structure preserved
                  </span>
                </div>
              </div>
            </div>
          </div>

          {/* Editorial Right Column */}
          <div
            className="order-1 space-y-5 lg:order-2 lg:col-span-5"
            data-story-reveal
            data-story-lr="right"
          >
            <p className="mrl-section-kicker tracking-[0.12em]">
              02 · Document Metadata
            </p>
            <h2
              id="story-documents-heading"
              className="mrl-display text-3xl leading-[1.06] tracking-[-0.025em] text-[var(--mrl-ink)] sm:text-[2.65rem] lg:text-[3.05rem]"
            >
              Documents, without unnecessary metadata.
            </h2>
            <p className="mrl-supporting max-w-md text-base leading-[1.68] text-[var(--mrl-ink-secondary)] sm:text-[1.125rem]">
              PDF and DOCX workflows include inspection, cleaning, before/after
              comparison, structural forensics, and audit reports. Clear author
              names, creators, revision history, custom XML fields, PDF Info,
              and XMP streams cleanly.
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}
