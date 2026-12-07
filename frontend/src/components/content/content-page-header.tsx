import type { ReactNode } from "react";

export function ContentPageHeader({
  kicker,
  title,
  description,
  metaChip,
  actions,
}: {
  kicker: string;
  title: string;
  description: string;
  metaChip?: string;
  actions?: ReactNode;
}) {
  return (
    <section className="mrl-page-header flex flex-wrap items-end justify-between gap-4">
      <div className="max-w-2xl">
        <p className="mrl-section-kicker">{kicker}</p>
        <h1 className="mrl-display mt-1.5 text-3xl tracking-[-0.025em] text-[var(--mrl-ink)] sm:text-4xl">
          {title}
        </h1>
        <p className="mrl-supporting mt-2 text-sm leading-relaxed text-[var(--mrl-ink-secondary)]">
          {description}
        </p>
      </div>

      {(metaChip || actions) && (
        <div className="flex flex-wrap items-center gap-2.5">
          {metaChip && <span className="mrl-chip">{metaChip}</span>}
          {actions}
        </div>
      )}
    </section>
  );
}
