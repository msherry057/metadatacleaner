"use client";

import Link from "next/link";
import { WORKFLOW_STEPS } from "@/lib/navigation";

export function WorkflowStrip() {
  return (
    <section aria-labelledby="workflow-strip-heading" className="mrl-panel p-4 sm:px-5 sm:py-4">
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <div>
          <h2 id="workflow-strip-heading" className="mrl-section-kicker">
            Forensic Workflow
          </h2>
        </div>
        <p className="text-[11px] text-[var(--mrl-ink-secondary)]">
          Inspect, understand, verify, compare, analyze, clean, and export
          reports.
        </p>
      </div>

      <ol className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-7">
        {WORKFLOW_STEPS.map((step, index) => {
          const isAvailable = step.status === "available";
          const isLast = index === WORKFLOW_STEPS.length - 1;

          return (
            <li key={step.id} className="relative flex items-stretch">
              <Link
                href={step.href}
                aria-label={`${step.label}: ${step.detail}`}
                title={
                  isAvailable
                    ? `Open ${step.targetLabel}`
                    : `${step.targetLabel} (Planned)`
                }
                className={`group flex w-full flex-col justify-between rounded-md border px-3 py-2.5 transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)] ${
                  isAvailable
                    ? "border-[var(--mrl-border-strong)] bg-[var(--mrl-surface)] hover:border-[var(--mrl-ink)] hover:bg-[var(--mrl-bg)]"
                    : "border-dashed border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/70 hover:border-[var(--mrl-border-strong)] hover:bg-[var(--mrl-surface-muted)]"
                }`}
              >
                <div>
                  <div className="flex items-center justify-between gap-1.5">
                    <span
                      className={`font-mono text-[10px] font-semibold tabular-nums ${
                        isAvailable ? "text-[var(--mrl-ink)]" : "text-[var(--mrl-ink-secondary)]"
                      }`}
                    >
                      {step.stepNumber}
                    </span>
                  </div>

                  <p
                    className={`mt-1.5 text-[13px] font-semibold tracking-tight transition-colors ${
                      isAvailable
                        ? "text-[var(--mrl-ink)] group-hover:text-[var(--mrl-ink)]"
                        : "text-[var(--mrl-ink-secondary)] group-hover:text-[var(--mrl-ink)]"
                    }`}
                  >
                    {step.label}
                  </p>
                  <p
                    className={`mt-0.5 text-[11px] leading-4 ${
                      isAvailable ? "text-[var(--mrl-ink-secondary)]" : "text-[var(--mrl-ink-secondary)]"
                    }`}
                  >
                    {step.detail}
                  </p>
                </div>

                <div className="mt-2 flex items-center justify-between border-t border-[var(--mrl-border)] pt-1.5 text-[10.5px]">
                  <span
                    className={
                      isAvailable
                        ? "font-medium text-[var(--mrl-ink)]"
                        : "text-[var(--mrl-ink-secondary)]"
                    }
                  >
                    {step.targetLabel}
                  </span>
                  {isAvailable && (
                    <span
                      aria-hidden="true"
                      className="text-[var(--mrl-ink-secondary)] transition-transform group-hover:translate-x-0.5 group-hover:text-[var(--mrl-ink)]"
                    >
                      →
                    </span>
                  )}
                </div>
              </Link>

              {!isLast && (
                <span
                  aria-hidden="true"
                  className="hidden items-center pl-1.5 text-xs text-[var(--mrl-border-strong)] lg:flex"
                >
                  →
                </span>
              )}
            </li>
          );
        })}
      </ol>
    </section>
  );
}
