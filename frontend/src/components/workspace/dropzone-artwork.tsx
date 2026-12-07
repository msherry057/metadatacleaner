interface DropzoneArtworkProps {
  dragging?: boolean;
  busy?: boolean;
  compact?: boolean;
}

export function DropzoneArtwork({
  dragging = false,
  busy = false,
  compact = false,
}: DropzoneArtworkProps) {
  const sizeClass = compact ? "h-12 w-14" : "h-16 w-20";

  return (
    <div
      aria-hidden="true"
      className={`relative flex items-center justify-center transition-transform duration-200 ease-out ${
        dragging
          ? "-translate-y-1.5 scale-[1.06]"
          : "group-hover:-translate-y-0.5"
      }`}
    >
      <svg
        viewBox="0 0 80 64"
        fill="none"
        className={sizeClass}
        xmlns="http://www.w3.org/2000/svg"
      >
        <g
          transform={
            dragging
              ? "translate(10 6) rotate(-7 18 24)"
              : "translate(11 7) rotate(-4 18 24)"
          }
          className="transition-transform duration-200 ease-out"
        >
          <rect
            x="0"
            y="0"
            width="34"
            height="44"
            rx="4"
            fill="var(--mrl-surface-subtle)"
            stroke="var(--mrl-border-strong)"
            strokeWidth="1.4"
          />
          <line
            x1="8"
            y1="14"
            x2="22"
            y2="14"
            stroke="var(--mrl-border-strong)"
            strokeWidth="1.5"
            strokeLinecap="round"
          />
          <line
            x1="8"
            y1="21"
            x2="26"
            y2="21"
            stroke="var(--mrl-border-strong)"
            strokeWidth="1.5"
            strokeLinecap="round"
          />
        </g>

        <g
          transform={dragging ? "translate(25 4)" : "translate(24 5)"}
          className="transition-transform duration-200 ease-out"
        >
          <rect
            x="0"
            y="0"
            width="38"
            height="48"
            rx="5"
            fill="var(--mrl-surface)"
            stroke={dragging ? "var(--mrl-accent)" : "var(--mrl-ink)"}
            strokeWidth="1.5"
          />
          <path
            d="M27 0V9.5C27 10.3284 27.6716 11 28.5 11H38"
            stroke={dragging ? "var(--mrl-accent)" : "var(--mrl-border-strong)"}
            strokeWidth="1.4"
          />
          <line
            x1="9"
            y1="13"
            x2="20"
            y2="13"
            stroke="var(--mrl-ink-muted)"
            strokeWidth="1.4"
            strokeLinecap="round"
          />
        </g>

        <g
          transform={
            dragging
              ? "translate(32 23)"
              : busy
                ? "translate(32 24)"
                : "translate(32 25)"
          }
          className="transition-transform duration-200 ease-out"
        >
          <path
            d="M11 16V4M11 4L6.2 8.8M11 4L15.8 8.8"
            stroke="var(--mrl-accent)"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <path
            d="M3.5 19H18.5"
            stroke={dragging ? "var(--mrl-accent)" : "var(--mrl-ink)"}
            strokeWidth="1.75"
            strokeLinecap="round"
          />
        </g>
      </svg>
    </div>
  );
}
