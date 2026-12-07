type BadgeVariant = "available" | "planned" | "connected" | "offline" | "checking";

const VARIANT_CLASSES: Record<BadgeVariant, string> = {
  available: "border-[var(--mrl-accent-fill)] bg-[var(--mrl-accent-fill)] text-[var(--mrl-accent-ink)]",
  connected: "border-[var(--mrl-solid-bg)] bg-[var(--mrl-solid-bg)] text-[var(--mrl-solid-text)]",
  planned:
    "border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] text-[var(--mrl-ink-secondary)]",
  checking:
    "border-[var(--mrl-border-strong)] bg-[var(--mrl-surface)] text-[var(--mrl-ink)]",
  offline: "border-[var(--mrl-ink)] bg-[var(--mrl-surface)] text-[var(--mrl-ink)]",
};

const DOT_CLASSES: Record<BadgeVariant, string> = {
  available: "bg-[var(--mrl-surface)]",
  connected: "bg-[var(--mrl-surface)]",
  planned: "bg-[var(--mrl-ink-secondary)]",
  checking: "bg-[var(--mrl-accent)] animate-pulse",
  offline: "bg-[var(--mrl-ink)]",
};

export function StatusBadge({
  variant,
  label,
  className = "",
  showDot = false,
}: {
  variant: BadgeVariant;
  label: string;
  className?: string;
  showDot?: boolean;
}) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-[4px] border px-2 py-0.5 text-[11px] font-medium leading-4 tracking-[0.01em] tabular-nums ${VARIANT_CLASSES[variant]} ${className}`}
    >
      {showDot && (
        <span
          aria-hidden="true"
          className={`h-1.5 w-1.5 rounded-full ${DOT_CLASSES[variant]}`}
        />
      )}
      {label}
    </span>
  );
}
