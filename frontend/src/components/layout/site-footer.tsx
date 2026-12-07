import Link from "next/link";
import {
  FOOTER_LEGAL_LINKS,
  FOOTER_RESOURCE_LINKS,
  FOOTER_TOOL_LINKS,
} from "@/lib/public-catalog";
import { BrandMark } from "@/components/ui/icons";

function FooterBrushMark() {
  return (
    <svg
      viewBox="0 0 36 28"
      fill="none"
      aria-hidden="true"
      className="pointer-events-none h-7 w-9"
    >
      {/* Sleek swept metadata brush handle */}
      <path
        d="M27.5 3.5L18.5 12.5"
        stroke="#94A3B8"
        strokeWidth="2.6"
        strokeLinecap="round"
      />
      {/* Premium cobalt metallic ferrule */}
      <path
        d="M15.2 11.2L20.2 16.2"
        stroke="#74A4DE"
        strokeWidth="2.8"
        strokeLinecap="round"
      />
      <path
        d="M14.2 12.2L19.2 17.2"
        stroke="#2660A4"
        strokeWidth="1.6"
        strokeLinecap="round"
      />
      {/* Sculpted fine bristles */}
      <path
        d="M14.8 14.5C12.8 17 10.6 19.2 7.5 20.6M16.5 16.2C14.8 18.8 13.1 21 10.4 22.8M18.2 17.8C16.8 20.2 15.6 22.1 13.5 24"
        stroke="#F2F0E8"
        strokeWidth="1.45"
        strokeLinecap="round"
      />
      {/* Subtle clean sweep stroke */}
      <path
        d="M4 23.5C6.2 24.4 8.8 24.7 11.2 24.2"
        stroke="#74A4DE"
        strokeOpacity="0.7"
        strokeWidth="1.35"
        strokeLinecap="round"
      />
    </svg>
  );
}

export function SiteFooter() {
  return (
    <footer className="border-t border-[var(--mrl-footer-border)] bg-[var(--mrl-footer-bg)] text-[var(--mrl-footer-text)]">
      <div className="mx-auto max-w-6xl px-4 py-12 sm:px-6 lg:px-8">
        <div className="flex flex-col justify-between gap-12 lg:flex-row lg:items-start lg:gap-16">
          <div className="shrink-0 pt-6 lg:max-w-sm">
            <Link
              href="/"
              className="group inline-flex items-center gap-3.5 rounded-[6px] py-1 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)]"
            >
              <BrandMark tone="dark" animated className="h-9 w-9 shrink-0" />
              <span className="text-2xl font-semibold tracking-[-0.03em] leading-none text-[var(--mrl-footer-text)] sm:text-[1.85rem]">
                MetaData{" "}
                <span className="relative inline-block">
                  <span className="absolute -top-7 left-1/2 -translate-x-1/2 transition-transform duration-300 ease-out group-hover:-rotate-6">
                    <FooterBrushMark />
                  </span>
                  <span>Cleaner</span>
                </span>
              </span>
            </Link>
            <p className="mt-4 max-w-xs text-xs leading-relaxed text-[var(--mrl-footer-muted)]">
              Private metadata inspection, removal, verification, and audit
              reporting.
            </p>
          </div>

          <div className="grid grid-cols-2 gap-8 sm:grid-cols-3 sm:gap-14">
            <div>
              <h2 className="text-xs font-semibold tracking-[0.08em] text-[var(--mrl-footer-muted)] uppercase">
                Tools
              </h2>
              <ul className="mt-3 space-y-2.5 text-sm">
                <li>
                  <Link
                    href="/workspace"
                    className="rounded-[3px] text-[var(--mrl-footer-link)] underline-offset-4 transition-colors hover:text-[var(--mrl-footer-text)] hover:underline hover:decoration-[var(--mrl-accent)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)]"
                  >
                    Workspace
                  </Link>
                </li>
                {FOOTER_TOOL_LINKS.map((link) => (
                  <li key={link.href}>
                    <Link
                      href={link.href}
                      className="rounded-[3px] text-[var(--mrl-footer-link)] underline-offset-4 transition-colors hover:text-[var(--mrl-footer-text)] hover:underline hover:decoration-[var(--mrl-accent)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)]"
                    >
                      {link.label}
                    </Link>
                  </li>
                ))}
              </ul>
            </div>

            <div>
              <h2 className="text-xs font-semibold tracking-[0.08em] text-[var(--mrl-footer-muted)] uppercase">
                Resources
              </h2>
              <ul className="mt-3 space-y-2.5 text-sm">
                {FOOTER_RESOURCE_LINKS.map((link) => (
                  <li key={link.href}>
                    <Link
                      href={link.href}
                      className="rounded-[3px] text-[var(--mrl-footer-link)] underline-offset-4 transition-colors hover:text-[var(--mrl-footer-text)] hover:underline hover:decoration-[var(--mrl-accent)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)]"
                    >
                      {link.label}
                    </Link>
                  </li>
                ))}
              </ul>
            </div>

            <div>
              <h2 className="text-xs font-semibold tracking-[0.08em] text-[var(--mrl-footer-muted)] uppercase">
                Legal
              </h2>
              <ul className="mt-3 space-y-2.5 text-sm">
                {FOOTER_LEGAL_LINKS.map((link) => (
                  <li key={link.href}>
                    <Link
                      href={link.href}
                      className="rounded-[3px] text-[var(--mrl-footer-link)] underline-offset-4 transition-colors hover:text-[var(--mrl-footer-text)] hover:underline hover:decoration-[var(--mrl-accent)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)]"
                    >
                      {link.label}
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </div>

        <div className="mt-10 border-t border-[var(--mrl-footer-border)] pt-6 text-center">
          <p className="text-xs text-[var(--mrl-footer-muted)]">
            &copy; 2026 Metadata Cleaner. All rights reserved.
          </p>
        </div>
      </div>
    </footer>
  );
}
