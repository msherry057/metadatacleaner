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
      viewBox="0 0 48 36"
      fill="none"
      aria-hidden="true"
      className="pointer-events-none h-9 w-12 sm:h-10 sm:w-14"
    >
      {/* Smooth tapered brush handle */}
      <path
        d="M38.5 3.5C34.2 7.2 29.4 11.4 24.5 15.8"
        stroke="#94A3B8"
        strokeWidth="3.2"
        strokeLinecap="round"
      />
      {/* Refined cobalt metallic ferrule */}
      <path
        d="M20.2 14.2C22.4 16.4 24.8 18.8 26.8 20.8"
        stroke="#74A4DE"
        strokeWidth="3.8"
        strokeLinecap="round"
      />
      <path
        d="M18.8 15.6C21 17.8 23.4 20.2 25.4 22.2"
        stroke="#2660A4"
        strokeWidth="2"
        strokeLinecap="round"
      />
      {/* Smooth flowing bristles */}
      <path
        d="M19.2 18.4C16.2 21.8 12.6 24.6 8.2 26.2"
        stroke="#F2F0E8"
        strokeWidth="1.75"
        strokeLinecap="round"
      />
      <path
        d="M21.4 20.4C18.8 23.9 15.6 26.8 11.4 28.8"
        stroke="#F2F0E8"
        strokeWidth="1.75"
        strokeLinecap="round"
      />
      <path
        d="M23.6 22.4C21.4 25.6 18.8 28.4 15.4 30.6"
        stroke="#F2F0E8"
        strokeWidth="1.75"
        strokeLinecap="round"
      />
      {/* Smooth clean sweep motion arc */}
      <path
        d="M4.5 29.8C8.4 31.4 13.2 31.6 17.5 30.4"
        stroke="#74A4DE"
        strokeOpacity="0.75"
        strokeWidth="1.65"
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
          <div className="shrink-0 pt-9 lg:max-w-md">
            <Link
              href="/"
              className="group inline-flex items-center gap-4 rounded-[6px] py-1 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)]"
            >
              <BrandMark tone="dark" animated className="h-10 w-10 shrink-0 sm:h-11 sm:w-11" />
              <span className="text-[1.75rem] font-semibold tracking-[-0.03em] leading-none text-[var(--mrl-footer-text)] sm:text-[2.2rem] lg:text-[2.4rem]">
                MetaData{" "}
                <span className="relative inline-block">
                  <span className="absolute -top-8 left-1/2 -translate-x-1/2 transition-transform duration-300 ease-out group-hover:-rotate-6 sm:-top-9">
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
