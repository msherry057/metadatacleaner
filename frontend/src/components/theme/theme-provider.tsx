"use client";

import { flushSync } from "react-dom";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useSyncExternalStore,
  type ReactNode,
} from "react";

export type ThemeMode = "light" | "dark";

const THEME_STORAGE_KEY = "mrl-theme";
const THEME_CHANGE_EVENT = "mrl-theme-change";

type ViewTransitionDocument = Document & {
  startViewTransition?: (update: () => void) => { finished: Promise<void> };
};

interface ThemeContextValue {
  theme: ThemeMode;
  setTheme: (next: ThemeMode) => void;
  toggleTheme: () => void;
}

const ThemeContext = createContext<ThemeContextValue | null>(null);

function readActiveTheme(): ThemeMode {
  if (typeof document === "undefined") {
    return "light";
  }
  return document.documentElement.dataset.theme === "dark" ? "dark" : "light";
}

function subscribeTheme(callback: () => void): () => void {
  if (typeof window === "undefined") {
    return () => {};
  }

  const handleThemeEvent = () => callback();
  const handleStorage = (event: StorageEvent) => {
    if (event.key === THEME_STORAGE_KEY) {
      const next = event.newValue === "dark" ? "dark" : "light";
      document.documentElement.dataset.theme = next;
      document.documentElement.style.colorScheme = next;
      callback();
    }
  };

  window.addEventListener(THEME_CHANGE_EVENT, handleThemeEvent);
  window.addEventListener("storage", handleStorage);
  return () => {
    window.removeEventListener(THEME_CHANGE_EVENT, handleThemeEvent);
    window.removeEventListener("storage", handleStorage);
  };
}

function commitThemeToDom(next: ThemeMode) {
  const root = document.documentElement;
  root.dataset.theme = next;
  root.style.colorScheme = next;
  flushSync(() => {
    window.dispatchEvent(new CustomEvent(THEME_CHANGE_EVENT, { detail: next }));
  });
}

function applyThemeToDocument(next: ThemeMode, animate: boolean) {
  if (typeof document === "undefined") return;
  const root = document.documentElement;
  const reducedMotion = window.matchMedia(
    "(prefers-reduced-motion: reduce)"
  ).matches;
  const doc = document as ViewTransitionDocument;

  if (animate && !reducedMotion && typeof doc.startViewTransition === "function") {
    doc.startViewTransition(() => {
      root.classList.add("mrl-theme-snap");
      commitThemeToDom(next);
      // Force synchronous style commit before ViewTransition snapshots the new DOM state.
      void root.offsetHeight;
      root.classList.remove("mrl-theme-snap");
    });
    return;
  }

  commitThemeToDom(next);
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const theme = useSyncExternalStore(
    subscribeTheme,
    readActiveTheme,
    (): ThemeMode => "light"
  );

  // Respect system changes on first visit if user has not explicitly stored a preference yet.
  useEffect(() => {
    const query = window.matchMedia("(prefers-color-scheme: dark)");
    const syncFromSystemIfUnset = () => {
      try {
        const stored = window.localStorage.getItem(THEME_STORAGE_KEY);
        if (stored === "light" || stored === "dark") {
          if (document.documentElement.dataset.theme !== stored) {
            applyThemeToDocument(stored, false);
          }
          return;
        }
      } catch {
        // Ignore storage restrictions
      }
      applyThemeToDocument(query.matches ? "dark" : "light", false);
    };

    syncFromSystemIfUnset();
    query.addEventListener("change", syncFromSystemIfUnset);
    return () => query.removeEventListener("change", syncFromSystemIfUnset);
  }, []);

  const setTheme = useCallback((next: ThemeMode) => {
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, next);
    } catch {
      // Ignore storage quota/private mode failures cleanly
    }
    applyThemeToDocument(next, true);
  }, []);

  const toggleTheme = useCallback(() => {
    const current = readActiveTheme();
    setTheme(current === "dark" ? "light" : "dark");
  }, [setTheme]);

  return (
    <ThemeContext.Provider value={{ theme, setTheme, toggleTheme }}>
      {children}
    </ThemeContext.Provider>
  );
}

export function useTheme(): ThemeContextValue {
  const ctx = useContext(ThemeContext);
  if (!ctx) {
    throw new Error("useTheme must be used inside ThemeProvider");
  }
  return ctx;
}
