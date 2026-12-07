export function StoryLimitedSection() {
  return (
    <section
      id="story-limited-formats"
      aria-labelledby="story-limited-heading"
      data-testid="story-section-limited"
      className="relative bg-[var(--mrl-bg)] py-14 sm:py-20 lg:py-24"
    >
      <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8">
        <div className="mb-12 border-t border-[var(--mrl-border)]/70 sm:mb-16" />
        <div className="grid items-start gap-10 lg:grid-cols-12 lg:gap-14">
          {/* Minimal Editorial Narrative */}
          <div className="space-y-5 lg:col-span-5" data-story-reveal data-story-lr="left">
            <p className="mrl-section-kicker tracking-[0.12em]">
              03 · Limited Format Support
            </p>
            <h2
              id="story-limited-heading"
              className="mrl-display text-3xl leading-[1.06] tracking-[-0.025em] text-[var(--mrl-ink)] sm:text-[2.65rem] lg:text-[3.05rem]"
            >
              Structural checks for additional formats.
            </h2>
            <p className="mrl-supporting max-w-md text-base leading-[1.68] text-[var(--mrl-ink-secondary)] sm:text-[1.125rem]">
              TIFF and HEIC/HEIF uploads are scoped strictly to read-only
              structural checks rather than full metadata workflows.
            </p>

            <ul className="space-y-2 border-t border-[var(--mrl-border)] pt-4 text-sm leading-relaxed text-[var(--mrl-ink-secondary)]">
              <li>
                <span className="font-medium text-[var(--mrl-ink)]">TIFF:</span>{" "}
                structural header and IFD0 directory checks.
              </li>
              <li>
                <span className="font-medium text-[var(--mrl-ink)]">HEIC / HEIF:</span>{" "}
                ISOBMFF file signature checks.
              </li>
            </ul>

            <p className="text-sm font-medium text-[var(--mrl-accent)]">
              Convert TIFF or HEIC/HEIF images to JPEG or PNG beforehand for
              full metadata removal.
            </p>
          </div>

          {/* Unboxed Architectural Format Specs */}
          <div className="grid gap-8 sm:grid-cols-2 lg:col-span-7">
            {/* TIFF Container Spec */}
            <div data-limited-card className="border-t border-[var(--mrl-border-strong)] pt-4">
              <div className="flex items-center justify-between pb-2.5">
                <span className="text-base font-medium text-[var(--mrl-ink)]">
                  scan_archive.tiff
                </span>
                <span className="text-xs font-medium text-[var(--mrl-ink-secondary)]">
                  Read-only forensics
                </span>
              </div>

              <dl className="divide-y divide-[var(--mrl-border)] border-y border-[var(--mrl-border)] text-sm tabular-nums">
                <div className="flex items-center justify-between py-2.5">
                  <dt className="text-[var(--mrl-ink-secondary)]">Byte Order</dt>
                  <dd className="font-mono text-xs text-[var(--mrl-ink)]">
                    II* · Little Endian
                  </dd>
                </div>
                <div className="flex items-center justify-between py-2.5">
                  <dt className="text-[var(--mrl-ink-secondary)]">IFD0 Offset</dt>
                  <dd className="font-mono text-xs text-[var(--mrl-ink)]">0x00000008</dd>
                </div>
                <div className="flex items-center justify-between py-2.5">
                  <dt className="text-[var(--mrl-ink-secondary)]">Cleaning &amp; Preview</dt>
                  <dd className="text-xs text-[var(--mrl-ink-secondary)]">Unavailable</dd>
                </div>
              </dl>
            </div>

            {/* HEIC / HEIF Container Spec */}
            <div data-limited-card className="border-t border-[var(--mrl-border-strong)] pt-4">
              <div className="flex items-center justify-between pb-2.5">
                <span className="text-base font-medium text-[var(--mrl-ink)]">
                  mobile_capture.heic
                </span>
                <span className="text-xs font-medium text-[var(--mrl-ink-secondary)]">
                  Read-only forensics
                </span>
              </div>

              <dl className="divide-y divide-[var(--mrl-border)] border-y border-[var(--mrl-border)] text-sm tabular-nums">
                <div className="flex items-center justify-between py-2.5">
                  <dt className="text-[var(--mrl-ink-secondary)]">ISOBMFF Box</dt>
                  <dd className="font-mono text-xs text-[var(--mrl-ink)]">
                    ftyp · heic / mif1
                  </dd>
                </div>
                <div className="flex items-center justify-between py-2.5">
                  <dt className="text-[var(--mrl-ink-secondary)]">Container Check</dt>
                  <dd className="font-mono text-xs text-[var(--mrl-ink)]">
                    Signature verified
                  </dd>
                </div>
                <div className="flex items-center justify-between py-2.5">
                  <dt className="text-[var(--mrl-ink-secondary)]">Cleaning &amp; Preview</dt>
                  <dd className="text-xs text-[var(--mrl-ink-secondary)]">Unavailable</dd>
                </div>
              </dl>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
