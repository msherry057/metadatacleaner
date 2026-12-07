import Image from "next/image";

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
                  className="group overflow-hidden rounded-[12px] border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface)] transition-all duration-500 ease-[cubic-bezier(0.22,1,0.36,1)] hover:-translate-y-1 hover:shadow-[0_14px_34px_rgba(7,16,19,0.1)] dark:hover:shadow-[0_14px_34px_rgba(0,0,0,0.55)]"
                >
                  <div className="relative aspect-[16/10] w-full overflow-hidden bg-[var(--mrl-surface-subtle)]">
                    <Image
                      src="/images/pdf-specimen.jpg"
                      alt="Editorial PDF document visual"
                      width={800}
                      height={500}
                      unoptimized
                      className="h-full w-full object-cover transition-transform duration-700 ease-[cubic-bezier(0.22,1,0.36,1)] group-hover:scale-[1.04]"
                    />
                    <span className="absolute top-3 right-3 rounded-[5px] border border-white/25 bg-black/55 px-2 py-0.5 text-[10px] font-semibold tracking-wide text-white backdrop-blur-sm">
                      PDF 1.7
                    </span>
                  </div>

                  <div className="border-t border-[var(--mrl-border)] px-4 py-3.5">
                    <p className="text-xs font-semibold text-[var(--mrl-ink)]">
                      quarterly_brief.pdf
                    </p>
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      <span className="rounded-[4px] bg-[var(--mrl-bg)] px-2 py-0.5 text-[11px] text-[var(--mrl-ink-secondary)]">
                        /Info catalog
                      </span>
                      <span className="rounded-[4px] bg-[var(--mrl-bg)] px-2 py-0.5 text-[11px] text-[var(--mrl-ink-secondary)]">
                        XMP stream
                      </span>
                    </div>
                  </div>
                </div>

                {/* Realistic DOCX Specimen */}
                <div
                  data-doc-specimen
                  className="group overflow-hidden rounded-[12px] border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface)] transition-all duration-500 ease-[cubic-bezier(0.22,1,0.36,1)] hover:-translate-y-1 hover:shadow-[0_14px_34px_rgba(7,16,19,0.1)] dark:hover:shadow-[0_14px_34px_rgba(0,0,0,0.55)]"
                >
                  <div className="relative aspect-[16/10] w-full overflow-hidden bg-[var(--mrl-surface-subtle)]">
                    <Image
                      src="/images/docx-specimen.jpg"
                      alt="Editorial Word document visual"
                      width={800}
                      height={500}
                      unoptimized
                      className="h-full w-full object-cover transition-transform duration-700 ease-[cubic-bezier(0.22,1,0.36,1)] group-hover:scale-[1.04]"
                    />
                    <span className="absolute top-3 right-3 rounded-[5px] border border-white/25 bg-black/55 px-2 py-0.5 text-[10px] font-semibold tracking-wide text-white backdrop-blur-sm">
                      OOXML
                    </span>
                  </div>

                  <div className="border-t border-[var(--mrl-border)] px-4 py-3.5">
                    <p className="text-xs font-semibold text-[var(--mrl-ink)]">
                      agreement_draft.docx
                    </p>
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      <span className="rounded-[4px] bg-[var(--mrl-bg)] px-2 py-0.5 text-[11px] text-[var(--mrl-ink-secondary)]">
                        core.xml
                      </span>
                      <span className="rounded-[4px] bg-[var(--mrl-bg)] px-2 py-0.5 text-[11px] text-[var(--mrl-ink-secondary)]">
                        app.xml
                      </span>
                      <span className="rounded-[4px] bg-[var(--mrl-bg)] px-2 py-0.5 text-[11px] text-[var(--mrl-ink-secondary)]">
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
              Inspect, clean, and compare PDF and Word (.docx) files. Remove
              author names, editing history, custom properties, and hidden
              document details in one step.
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}
