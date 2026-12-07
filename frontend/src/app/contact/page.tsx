import type { Metadata } from "next";
import Link from "next/link";
import { ContentPageHeader } from "@/components/content/content-page-header";
import { PUBLIC_CONTACT_CONFIG } from "@/lib/site-pages";
import { ArrowRightIcon } from "@/components/ui/icons";

export const metadata: Metadata = {
  title: "Contact",
  description:
    "Support channel status for Metadata Cleaner, issue reporting checklist, and documentation links.",
};

export default function ContactPage() {
  const hasPublishedEmail = Boolean(PUBLIC_CONTACT_CONFIG.email);

  return (
    <div className="mrl-animate-enter space-y-8">
      <ContentPageHeader
        kicker="Support"
        title="Contact Metadata Cleaner"
        description="Support channel status, issue checklist, and policy references."
      />

      <div className="grid gap-6 lg:grid-cols-12">
        <section
          aria-labelledby="contact-status-heading"
          className="mrl-panel flex flex-col justify-between p-6 lg:col-span-7"
        >
          <div>
            <p className="mrl-section-kicker">Contact Status</p>
            <h2
              id="contact-status-heading"
              className="mt-1.5 text-lg font-medium tracking-tight text-[var(--mrl-ink)]"
            >
              {hasPublishedEmail
                ? "Direct Support Channel"
                : "Support Contact Pending Publication"}
            </h2>

            {hasPublishedEmail && PUBLIC_CONTACT_CONFIG.email ? (
              <div className="mt-4 space-y-3 text-sm leading-relaxed text-[var(--mrl-ink-secondary)]">
                <p>
                  Reach Metadata Cleaner support for technical feedback or
                  policy inquiries:
                </p>
                <div className="rounded-sm border border-[var(--mrl-ink)] bg-[var(--mrl-surface-subtle)] px-4 py-3">
                  <a
                    href={`mailto:${PUBLIC_CONTACT_CONFIG.email}`}
                    className="text-sm font-medium text-[var(--mrl-ink)] underline underline-offset-4"
                  >
                    {PUBLIC_CONTACT_CONFIG.email}
                  </a>
                </div>
              </div>
            ) : (
              <div className="mt-4 space-y-3.5 text-sm leading-relaxed text-[var(--mrl-ink-secondary)]">
                <p>{PUBLIC_CONTACT_CONFIG.responseExpectation}</p>
                <p>
                  Once an official support address is published, it will appear
                  here.
                </p>

                <div className="rounded-sm border border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)] px-4 py-3 text-xs text-[var(--mrl-ink-secondary)]">
                  <p className="font-medium text-[var(--mrl-ink)]">Self-service checks</p>
                  <p className="mt-1">
                    Review upload behavior and format support in{" "}
                    <Link
                      href="/faq"
                      className="font-medium text-[var(--mrl-ink)] underline underline-offset-2"
                    >
                      FAQ
                    </Link>{" "}
                    or{" "}
                    <Link
                      href="/tools"
                      className="font-medium text-[var(--mrl-ink)] underline underline-offset-2"
                    >
                      Tools Overview
                    </Link>
                    .
                  </p>
                </div>
              </div>
            )}
          </div>
        </section>

        <aside className="space-y-4 lg:col-span-5">
          <section className="mrl-panel p-5">
            <h2 className="text-sm font-medium text-[var(--mrl-ink)]">
              Before Reporting an Issue
            </h2>
            <ul className="mt-3 space-y-2 text-xs text-[var(--mrl-ink-secondary)]">
              <li>1. File format and approximate size.</li>
              <li>2. Active tool name (Inspector, Cleaner, Compare, etc.).</li>
              <li>3. Any error code displayed in the error banner.</li>
            </ul>
          </section>

          <section className="mrl-panel p-5">
            <h2 className="text-sm font-medium text-[var(--mrl-ink)]">Documentation</h2>
            <div className="mt-3 space-y-2 text-xs">
              <Link
                href="/privacy"
                className="flex items-center justify-between rounded-sm border border-[var(--mrl-border)] px-3 py-2 font-medium text-[var(--mrl-ink-secondary)] transition-colors hover:border-[var(--mrl-ink)] hover:text-[var(--mrl-ink)]"
              >
                <span>Privacy Policy</span>
                <ArrowRightIcon className="h-3.5 w-3.5" />
              </Link>
              <Link
                href="/terms"
                className="flex items-center justify-between rounded-sm border border-[var(--mrl-border)] px-3 py-2 font-medium text-[var(--mrl-ink-secondary)] transition-colors hover:border-[var(--mrl-ink)] hover:text-[var(--mrl-ink)]"
              >
                <span>Terms of Service</span>
                <ArrowRightIcon className="h-3.5 w-3.5" />
              </Link>
              <Link
                href="/disclaimer"
                className="flex items-center justify-between rounded-sm border border-[var(--mrl-border)] px-3 py-2 font-medium text-[var(--mrl-ink-secondary)] transition-colors hover:border-[var(--mrl-ink)] hover:text-[var(--mrl-ink)]"
              >
                <span>Disclaimer</span>
                <ArrowRightIcon className="h-3.5 w-3.5" />
              </Link>
            </div>
          </section>
        </aside>
      </div>
    </div>
  );
}
