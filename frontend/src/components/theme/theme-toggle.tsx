"use client";

import { useEffect, useState } from "react";
import { Moon, Sun } from "lucide-react";
import { useTheme } from "@/components/theme/theme-provider";

export function ThemeToggle() {
  const { theme, toggleTheme } = useTheme();
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    const id = window.requestAnimationFrame(() => setMounted(true));
    return () => window.cancelAnimationFrame(id);
  }, []);

  const nextModeLabel =
    mounted && theme === "dark"
      ? "Switch to light mode"
      : "Switch to dark mode";

  return (
    <button
      type="button"
      data-testid="theme-toggle"
      onClick={toggleTheme}
      aria-label={mounted ? nextModeLabel : "Toggle color theme"}
      aria-pressed={mounted ? theme === "dark" : undefined}
      title={mounted ? nextModeLabel : "Toggle color theme"}
      className="relative inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-transparent text-[var(--mrl-ink-secondary)] transition-colors duration-150 hover:text-[var(--mrl-ink)] active:scale-[0.94] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)] motion-reduce:active:scale-100"
    >
      {/* Minimal Sun (visible in dark mode to switch to light) */}
      <Sun
        strokeWidth={1.65}
        aria-hidden="true"
        className="mrl-theme-icon-sun absolute h-[18px] w-[18px] transition-[opacity,transform] duration-[200ms] ease-[cubic-bezier(0.22,1,0.36,1)]"
      />
      {/* Minimal Moon (visible in light mode to switch to dark) */}
      <Moon
        strokeWidth={1.65}
        aria-hidden="true"
        className="mrl-theme-icon-moon absolute h-[18px] w-[18px] transition-[opacity,transform] duration-[200ms] ease-[cubic-bezier(0.22,1,0.36,1)]"
      />
    </button>
  );
}
