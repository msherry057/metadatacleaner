"use client";

import { useEffect, useState } from "react";

const HERO_PHRASES = [
  "Your files. Your metadata. Your control.",
  "Inspect hidden fields before you share.",
  "Clean records cleanly. Verify every bit.",
] as const;

/**
 * Calm, hydration-safe typing introduction headline.
 * Renders the initial phrase verbatim on SSR/initial paint and respects
 * `prefers-reduced-motion: reduce`.
 */
export function AnimatedPhrase({ className = "" }: { className?: string }) {
  const [phraseIndex, setPhraseIndex] = useState(0);
  const [visibleChars, setVisibleChars] = useState<number>(HERO_PHRASES[0].length);
  const [phase, setPhase] = useState<"idle" | "pausing" | "deleting" | "typing">("idle");
  const [reducedMotion, setReducedMotion] = useState(false);

  useEffect(() => {
    const query = window.matchMedia("(prefers-reduced-motion: reduce)");
    const syncMotion = () => {
      const reduced = query.matches;
      setReducedMotion(reduced);
      if (reduced) {
        setPhraseIndex(0);
        setVisibleChars(HERO_PHRASES[0].length);
        setPhase("idle");
      }
    };
    syncMotion();
    query.addEventListener("change", syncMotion);

    let startTimer: ReturnType<typeof setTimeout> | null = null;
    if (!query.matches) {
      startTimer = setTimeout(() => {
        setPhase("pausing");
      }, 1900);
    }

    return () => {
      query.removeEventListener("change", syncMotion);
      if (startTimer) {
        clearTimeout(startTimer);
      }
    };
  }, []);

  useEffect(() => {
    if (reducedMotion || phase === "idle") {
      return;
    }

    const currentPhrase = HERO_PHRASES[phraseIndex];

    if (phase === "pausing") {
      const timer = setTimeout(() => {
        setPhase("deleting");
      }, 2400);
      return () => clearTimeout(timer);
    }

    if (phase === "deleting") {
      if (visibleChars > 0) {
        const timer = setTimeout(() => {
          setVisibleChars((prev) => Math.max(0, prev - 1));
        }, 22);
        return () => clearTimeout(timer);
      }
      const nextIndex = (phraseIndex + 1) % HERO_PHRASES.length;
      const timer = setTimeout(() => {
        setPhraseIndex(nextIndex);
        setPhase("typing");
      }, 280);
      return () => clearTimeout(timer);
    }

    if (phase === "typing") {
      if (visibleChars < currentPhrase.length) {
        const timer = setTimeout(() => {
          setVisibleChars((prev) => Math.min(currentPhrase.length, prev + 1));
        }, 42);
        return () => clearTimeout(timer);
      }
      const timer = setTimeout(() => {
        setPhase("pausing");
      }, 120);
      return () => clearTimeout(timer);
    }
  }, [phase, phraseIndex, visibleChars, reducedMotion]);

  const currentPhrase = HERO_PHRASES[phraseIndex];
  const displayText = reducedMotion
    ? HERO_PHRASES[0]
    : currentPhrase.slice(0, visibleChars);

  return (
    <span
      data-testid="animated-hero-phrase"
      aria-label={HERO_PHRASES[0]}
      className={`inline-block min-h-[2.3em] align-top ${className}`}
    >
      <span aria-hidden="true">{displayText}</span>
      {!reducedMotion && (
        <span
          aria-hidden="true"
          className="mrl-typing-cursor ml-1 inline-block h-[0.82em] w-[2px] translate-y-[0.06em] bg-[var(--mrl-accent)]"
        />
      )}
    </span>
  );
}
