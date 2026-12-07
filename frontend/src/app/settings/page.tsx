import type { Metadata } from "next";
import { SystemStatus } from "@/components/system-status";
import { getPublicApiDisplayLabel } from "@/lib/env";

export const metadata: Metadata = {
  title: "Settings",
};

export default function SettingsPage() {
  const publicApiUrl = getPublicApiDisplayLabel();

  return (
    <div className="mrl-animate-enter space-y-8">
      <section className="mrl-page-header">
        <p className="mrl-section-kicker">System</p>
        <h1 className="mt-1.5 text-3xl text-[var(--mrl-ink)] sm:text-4xl">
          Service Status &amp; Limits
        </h1>
      </section>

      <SystemStatus />

      <section
        aria-label="Processing and API limits"
        className="mrl-panel overflow-hidden"
      >
        <div className="border-b border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)] px-5 py-3">
          <h2 className="text-xs font-semibold tracking-wider text-[var(--mrl-ink-secondary)] uppercase">
            Configuration &amp; Limits
          </h2>
        </div>

        <dl className="grid grid-cols-1 divide-y divide-[var(--mrl-border)] text-xs sm:grid-cols-3 sm:divide-x sm:divide-y-0">
          <div className="min-w-0 p-5">
            <dt className="mrl-section-kicker">API Origin</dt>
            <dd className="mt-1.5 break-all tabular-nums text-[var(--mrl-ink)]">
              {publicApiUrl}
            </dd>
          </div>

          <div className="min-w-0 p-5">
            <dt className="mrl-section-kicker">Max Upload</dt>
            <dd className="mt-1.5 font-medium tabular-nums text-[var(--mrl-ink)]">
              10 MB per file
            </dd>
          </div>

          <div className="min-w-0 p-5">
            <dt className="mrl-section-kicker">Download Window</dt>
            <dd className="mt-1.5 tabular-nums text-[var(--mrl-ink)]">
              10 minutes (temporary memory)
            </dd>
          </div>
        </dl>
      </section>
    </div>
  );
}
