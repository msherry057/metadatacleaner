import Link from "next/link";
import { ArrowRight } from "lucide-react";

const WORKFLOW_STAGES = [
  {
    step: "01",
    title: "Upload",
    caption: "File enters workspace",
    specimenTitle: "photo_export.jpg",
    specimenMeta: "4.2 MB · Staged",
  },
  {
    step: "02",
    title: "Inspect",
    caption: "Metadata becomes visible",
    specimenTitle: "14 Fields",
    specimenMeta: "EXIF · GPS · Software",
  },
  {
    step: "03",
    title: "Clean",
    caption: "Identifying tags detach",
    specimenTitle: "Sanitized",
    specimenMeta: "Re-encoded copy",
  },
  {
    step: "04",
    title: "Compare",
    caption: "Before & after delta",
    specimenTitle: "14 -> 0",
    specimenMeta: "Verified SHA-256 diff",
  },
  {
    step: "05",
    title: "Report",
    caption: "Clean audit summary",
    specimenTitle: "Audit Report",
    specimenMeta: "PDF · CSV · JSON",
  },
] as const;

export function StoryWorkflowSection() {
  return (
    <section
      id="story-workflow"
      aria-labelledby="story-workflow-heading"
      data-testid="story-section-workflow"
      className="relative bg-[var(--mrl-bg)] py-14 sm:py-20 lg:py-24"
    >
      <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8">
        <div className="mb-12 border-t border-[var(--mrl-border)]/70 sm:mb-16" />
        <div className="max-w-2xl space-y-4" data-story-reveal data-story-lr="left">
          <p className="mrl-section-kicker tracking-[0.12em]">
            04 · Complete Workflow
          </p>
          <h2
            id="story-workflow-heading"
            className="mrl-display text-3xl leading-[1.06] tracking-[-0.025em] text-[var(--mrl-ink)] sm:text-[2.65rem] lg:text-[3.05rem]"
          >
            Upload. Inspect. Clean. Compare. Report.
          </h2>
          <p className="mrl-supporting text-base leading-[1.68] text-[var(--mrl-ink-secondary)] sm:text-[1.125rem]">
            Illustrative walkthrough of how files move through Metadata Cleaner
            from browser staging to verified audit output.
          </p>
        </div>

        {/* Slow-Motion Cinematic Timeline Track & 5-Stage Sequence */}
        <div className="relative mt-12">
          {/* Desktop Continuous SVG Timeline Visualization */}
          <div
            aria-hidden="true"
            className="pointer-events-none absolute top-[12px] right-10 left-10 hidden lg:block"
          >
            <svg
              viewBox="0 0 1000 12"
              preserveAspectRatio="none"
              className="h-3 w-full overflow-visible"
            >
              <line
                x1="0"
                y1="6"
                x2="1000"
                y2="6"
                stroke="var(--mrl-border)"
                strokeWidth="1.5"
              />
              <line
                x1="0"
                y1="6"
                x2="1000"
                y2="6"
                stroke="var(--mrl-ink-secondary)"
                strokeOpacity="0.22"
                strokeWidth="1.25"
                strokeDasharray="3 5"
              />
              <line
                data-workflow-rail
                x1="0"
                y1="6"
                x2="1000"
                y2="6"
                stroke="var(--mrl-accent)"
                strokeWidth="2.25"
                strokeLinecap="round"
              />
              <circle
                data-workflow-pulse-ring
                cx="0"
                cy="6"
                r="7"
                fill="none"
                stroke="var(--mrl-accent)"
                strokeOpacity="0.35"
                strokeWidth="1.25"
              />
              <circle
                data-workflow-pulse
                cx="0"
                cy="6"
                r="3.5"
                fill="var(--mrl-accent)"
              />
            </svg>
          </div>

          <ol className="relative grid gap-8 lg:grid-cols-5 lg:gap-5">
            {WORKFLOW_STAGES.map((stage) => (
              <li
                key={stage.step}
                data-workflow-step
                className="relative flex flex-col gap-3"
              >
                {/* Stage Marker Node */}
                <div className="flex items-center gap-3">
                  <span
                    data-workflow-dot
                    data-active="false"
                    className="relative z-10 flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-[var(--mrl-accent)]/40 bg-[var(--mrl-surface)] text-xs font-medium tabular-nums text-[var(--mrl-ink)] transition-colors duration-300 data-[active=true]:border-[var(--mrl-accent)] data-[active=true]:text-[var(--mrl-accent)]"
                  >
                    {stage.step}
                  </span>
                  <div className="relative z-10 bg-[var(--mrl-bg)] px-2">
                    <h3 className="text-base font-medium text-[var(--mrl-ink)]">
                      {stage.title}
                    </h3>
                    <p className="text-xs text-[var(--mrl-ink-secondary)]">
                      {stage.caption}
                    </p>
                  </div>
                </div>

                {/* Unboxed Minimal Stage Detail */}
                <div className="ml-[17px] border-l border-[var(--mrl-border)] pl-4 py-1 text-sm">
                  {stage.step === "01" && (
                    <div className="space-y-1">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-medium text-[var(--mrl-ink)]">
                          {stage.specimenTitle}
                        </span>
                        <span className="h-1.5 w-1.5 rounded-full bg-[var(--mrl-accent)]" />
                      </div>
                      <p className="text-xs tabular-nums text-[var(--mrl-ink-secondary)]">
                        {stage.specimenMeta}
                      </p>
                    </div>
                  )}

                  {stage.step === "02" && (
                    <div className="space-y-1">
                      <div className="flex items-center justify-between font-medium text-[var(--mrl-ink)]">
                        <span>{stage.specimenTitle}</span>
                        <span className="text-xs text-[var(--mrl-ink-secondary)]">Read</span>
                      </div>
                      <p className="text-xs text-[var(--mrl-ink-secondary)]">
                        EXIF · GPS · Software
                      </p>
                    </div>
                  )}

                  {stage.step === "03" && (
                    <div className="space-y-1">
                      <div className="flex items-center justify-between font-medium text-[var(--mrl-ink)]">
                        <span>{stage.specimenTitle}</span>
                        <span className="text-xs text-[var(--mrl-accent)]">
                          Stripped
                        </span>
                      </div>
                      <div className="flex items-center gap-2 text-xs text-[var(--mrl-ink-secondary)]">
                        <span className="line-through opacity-50">
                          GPS · Author
                        </span>
                        <span className="text-[var(--mrl-ink)]">Clean file</span>
                      </div>
                    </div>
                  )}

                  {stage.step === "04" && (
                    <div className="space-y-1.5 tabular-nums">
                      <div className="flex items-center justify-between font-medium text-[var(--mrl-ink)]">
                        <span>{stage.specimenTitle}</span>
                        <span className="text-xs text-[var(--mrl-accent)]">
                          Diff
                        </span>
                      </div>
                      <div className="h-1 w-full overflow-hidden rounded-full bg-[var(--mrl-surface-subtle)]">
                        <div className="h-full w-4/5 bg-[var(--mrl-accent)]" />
                      </div>
                    </div>
                  )}

                  {stage.step === "05" && (
                    <div className="space-y-1">
                      <div className="flex items-center justify-between font-medium text-[var(--mrl-ink)]">
                        <span>{stage.specimenTitle}</span>
                        <span className="text-xs font-medium text-[var(--mrl-accent)]">
                          Verified
                        </span>
                      </div>
                      <p className="text-xs text-[var(--mrl-ink-secondary)]">
                        {stage.specimenMeta}
                      </p>
                    </div>
                  )}
                </div>
              </li>
            ))}
          </ol>
        </div>

        {/* Single Clear Workflow CTA */}
        <div className="mt-12 flex flex-col items-start justify-between gap-6 border-t border-[var(--mrl-border)] pt-8 sm:flex-row sm:items-center">
          <p className="max-w-lg text-base text-[var(--mrl-ink-secondary)]">
            Ready to inspect or sanitize a file? Stage images, PDFs, or DOCX
            files in browser memory inside the workspace.
          </p>
          <Link href="/workspace" className="mrl-btn-primary group shrink-0">
            <span>Open Workspace</span>
            <ArrowRight
              strokeWidth={1.5}
              aria-hidden="true"
              className="h-4 w-4 transition-transform duration-150 group-hover:translate-x-0.5"
            />
          </Link>
        </div>
      </div>
    </section>
  );
}
