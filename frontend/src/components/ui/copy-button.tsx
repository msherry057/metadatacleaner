"use client";

import { useEffect, useRef, useState } from "react";
import { CheckIcon, CopyIcon } from "@/components/ui/icons";

export function CopyButton({
  value,
  label = "Copy",
  copiedLabel = "Copied",
  ariaLabel,
  className = "",
}: {
  value: string;
  label?: string;
  copiedLabel?: string;
  ariaLabel?: string;
  className?: string;
}) {
  const [status, setStatus] = useState<"idle" | "copied" | "error">("idle");
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    return () => {
      if (timerRef.current) {
        clearTimeout(timerRef.current);
      }
    };
  }, []);

  const handleCopy = async () => {
    if (timerRef.current) {
      clearTimeout(timerRef.current);
    }

    try {
      if (typeof navigator === "undefined" || !navigator.clipboard?.writeText) {
        throw new Error("Clipboard unavailable");
      }
      await navigator.clipboard.writeText(value);
      setStatus("copied");
    } catch {
      setStatus("error");
    }

    timerRef.current = setTimeout(() => {
      setStatus("idle");
    }, 2000);
  };

  return (
    <button
      type="button"
      onClick={() => void handleCopy()}
      aria-label={ariaLabel ?? `${label}: ${value.slice(0, 40)}`}
      className={`inline-flex min-h-7 shrink-0 items-center gap-1 rounded-[4px] border px-2.5 py-1 text-[11px] font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)] ${
        status === "copied"
          ? "border-[var(--mrl-accent-fill)] bg-[var(--mrl-accent-fill)] text-[var(--mrl-accent-ink)] hover:bg-[var(--mrl-accent-fill-hover)]"
          : status === "error"
            ? "border-[var(--mrl-ink)] bg-[var(--mrl-surface-subtle)] text-[var(--mrl-ink)]"
            : "border-[var(--mrl-border-strong)] bg-[var(--mrl-surface)] text-[var(--mrl-ink)] hover:border-[var(--mrl-accent)] hover:text-[var(--mrl-accent)]"
      } ${className}`}
    >
      {status === "copied" ? (
        <>
          <CheckIcon className="h-3 w-3 text-[var(--mrl-accent-ink)]" />
          <span>{copiedLabel}</span>
        </>
      ) : status === "error" ? (
        <span>Copy failed</span>
      ) : (
        <>
          <CopyIcon className="h-3 w-3 text-[var(--mrl-ink-secondary)]" />
          <span>{label}</span>
        </>
      )}
    </button>
  );
}
