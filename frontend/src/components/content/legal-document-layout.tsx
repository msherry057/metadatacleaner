import Link from "next/link";
import type { ContentSection } from "@/lib/site-pages";
import { ContentPageHeader } from "@/components/content/content-page-header";

export function LegalDocumentLayout({
  kicker,
  title,
  description,
  metaChip,
  sections,
  factsTitle = "Key Service Facts",
  facts = [
    { label: "Permanent Archive", value: "None" },
    { label: "Download Retention", value: "10 min in server RAM" },
    { label: "Tracking Cookies", value: "None currently used" },
  ],
  relatedLinks = [
    { label: "Privacy Policy", href: "/privacy" },
    { label: "Terms of Service", href: "/terms" },
    { label: "Disclaimer", href: "/disclaimer" },
    { label: "FAQ", href: "/faq" },
  ],
}: {
  kicker: string;
  title: string;
  description: string;
  metaChip?: string;
  sections: readonly ContentSection[];
  factsTitle?: string;
  facts?: readonly { label: string; value: string }[];
  relatedLinks?: readonly { label: string; href: string }[];
}) {
  return (
    <div className="mrl-animate-enter space-y-8">
      <ContentPageHeader
        kicker={kicker}
        title={title}
        description={description}
        metaChip={metaChip}
      />

      <div className="grid gap-8 lg:grid-cols-12 lg:items-start">
        <aside className="space-y-6 lg:sticky lg:top-24 lg:col-span-4">
          <nav
            aria-label="On this page"
            className="border-t border-[var(--mrl-border-strong)] pt-4"
          >
            <p className="mrl-section-kicker pb-2">On This Page</p>
            <ul className="divide-y divide-[var(--mrl-border)]/70 text-xs">
              {sections.map((section) => (
                <li key={section.id}>
                  <a
                    href={`#${section.id}`}
                    className="block py-2 font-medium text-[var(--mrl-ink-secondary)] transition-colors hover:text-[var(--mrl-ink)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)]"
                  >
                    {section.title}
                  </a>
                </li>
              ))}
            </ul>
          </nav>

          <section className="border-t border-[var(--mrl-border)] pt-4">
            <p className="mrl-section-kicker pb-2">{factsTitle}</p>
            <dl className="divide-y divide-[var(--mrl-border)]/70 text-xs">
              {facts.map((fact) => (
                <div
                  key={fact.label}
                  className="flex items-center justify-between gap-3 py-2.5"
                >
                  <dt className="text-[var(--mrl-ink-secondary)]">{fact.label}</dt>
                  <dd className="text-right font-medium tabular-nums text-[var(--mrl-ink)]">
                    {fact.value}
                  </dd>
                </div>
              ))}
            </dl>
          </section>

          <div className="border-t border-[var(--mrl-border)] pt-4">
            <p className="mrl-section-kicker">Related Documents</p>
            <div className="mt-2.5 flex flex-wrap gap-2">
              {relatedLinks.map((link) => (
                <Link
                  key={link.href}
                  href={link.href}
                  className="rounded-[8px] border border-[var(--mrl-border)] bg-[var(--mrl-surface)] px-2.5 py-1 text-xs font-medium text-[var(--mrl-ink-secondary)] transition-colors hover:border-[var(--mrl-ink)] hover:text-[var(--mrl-ink)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)]"
                >
                  {link.label}
                </Link>
              ))}
            </div>
          </div>
        </aside>

        <div className="space-y-5 lg:col-span-8">
          {sections.map((section) => (
            <article
              key={section.id}
              id={section.id}
              className="mrl-panel scroll-mt-24 p-6 sm:p-7"
            >
              <h2 className="text-lg font-medium tracking-tight text-[var(--mrl-ink)] sm:text-xl">
                {section.title}
              </h2>

              <div className="mrl-supporting mt-3.5 space-y-3 text-sm leading-relaxed text-[var(--mrl-ink-secondary)] sm:text-[15px] sm:leading-[1.68]">
                {section.paragraphs.map((paragraph) => (
                  <p key={paragraph}>{paragraph}</p>
                ))}
              </div>

              {section.bullets && section.bullets.length > 0 && (
                <ul className="mrl-supporting mt-4 space-y-2 border-t border-[var(--mrl-border)] pt-4 text-sm leading-relaxed text-[var(--mrl-ink-secondary)]">
                  {section.bullets.map((bullet) => (
                    <li key={bullet} className="flex items-start gap-2.5">
                      <span
                        aria-hidden="true"
                        className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-[var(--mrl-ink)]"
                      />
                      <span>{bullet}</span>
                    </li>
                  ))}
                </ul>
              )}

              {section.callout && (
                <div className="mt-5 border-l-2 border-[var(--mrl-ink)] bg-[var(--mrl-surface-subtle)] px-4 py-3.5">
                  <p className="text-xs font-semibold text-[var(--mrl-ink)]">
                    {section.callout.title}
                  </p>
                  <p className="mrl-supporting mt-1 text-xs leading-relaxed text-[var(--mrl-ink-secondary)]">
                    {section.callout.body}
                  </p>
                </div>
              )}
            </article>
          ))}
        </div>
      </div>
    </div>
  );
}
