"use client";

import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type FocusEvent,
  type RefObject,
} from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  MOBILE_DRAWER_RESOURCE_LINKS,
  PUBLIC_PRIMARY_NAV,
} from "@/lib/public-catalog";
import { AnimatedMenuIcon } from "@/components/layout/animated-menu-icon";
import { ThemeToggle } from "@/components/theme/theme-toggle";
import { BrandMark } from "@/components/ui/icons";
import { useWorkspaceFile } from "@/components/workspace/workspace-file-context";

interface RectState {
  left: number;
  width: number;
  visible: boolean;
}

const INDICATOR_DURATION_MS = 280;

function easeInOutCubic(t: number): number {
  return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
}

export function SiteHeader({
  mobileOpen,
  menuButtonRef,
  onOpenMobileMenu,
  onCloseMobileMenu,
}: {
  mobileOpen: boolean;
  menuButtonRef: RefObject<HTMLButtonElement | null>;
  onOpenMobileMenu: () => void;
  onCloseMobileMenu: () => void;
}) {
  const pathname = usePathname();
  const { fileInfo } = useWorkspaceFile();
  const firstMobileLinkRef = useRef<HTMLAnchorElement>(null);
  const wasOpenRef = useRef(false);

  const navRef = useRef<HTMLElement>(null);
  const linkRefs = useRef<Record<string, HTMLAnchorElement | null>>({});
  const indicatorRef = useRef<HTMLSpanElement>(null);

  const curRectRef = useRef<RectState>({ left: 0, width: 0, visible: false });
  const rafRef = useRef<number | null>(null);

  const [hoveredHref, setHoveredHref] = useState<string | null>(null);
  const [focusedHref, setFocusedHref] = useState<string | null>(null);

  useEffect(() => {
    if (mobileOpen) {
      firstMobileLinkRef.current?.focus();
    } else if (wasOpenRef.current) {
      menuButtonRef.current?.focus();
    }
    wasOpenRef.current = mobileOpen;
  }, [mobileOpen, menuButtonRef]);

  const activeHref =
    PUBLIC_PRIMARY_NAV.find((item) =>
      item.href === "/"
        ? pathname === "/"
        : pathname === item.href || pathname.startsWith(`${item.href}/`)
    )?.href ?? null;

  const targetHref = hoveredHref ?? focusedHref ?? activeHref;

  const paintIndicator = useCallback((left: number, width: number, visible: boolean) => {
    curRectRef.current = { left, width, visible };
    const el = indicatorRef.current;
    if (!el) return;
    el.style.width = `${Math.max(0, width)}px`;
    el.style.transform = `translate3d(${left}px, 0, 0) scaleX(${visible ? 1 : 0})`;
    el.style.opacity = visible ? "1" : "0";
  }, []);

  const stopAnimation = useCallback(() => {
    if (rafRef.current !== null) {
      window.cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
  }, []);

  const moveIndicator = useCallback(
    (href: string | null, immediate = false) => {
      stopAnimation();

      const navEl = navRef.current;
      const linkEl = href ? linkRefs.current[href] : null;
      if (!navEl || !linkEl) {
        paintIndicator(curRectRef.current.left, curRectRef.current.width, false);
        return;
      }

      const toLeft = linkEl.offsetLeft;
      const toWidth = linkEl.offsetWidth;
      const prev = curRectRef.current;

      const reducedMotion =
        typeof window !== "undefined" &&
        window.matchMedia("(prefers-reduced-motion: reduce)").matches;

      if (immediate || reducedMotion || !prev.visible) {
        paintIndicator(toLeft, toWidth, true);
        return;
      }

      const fromLeft = prev.left;
      const fromWidth = prev.width;

      if (
        Math.abs(toLeft - fromLeft) < 0.5 &&
        Math.abs(toWidth - fromWidth) < 0.5
      ) {
        paintIndicator(toLeft, toWidth, true);
        return;
      }

      const fromCenter = fromLeft + fromWidth / 2;
      const toCenter = toLeft + toWidth / 2;
      const travel = Math.abs(toCenter - fromCenter);
      const minTransitWidth = Math.max(
        14,
        Math.min(fromWidth, toWidth) * (1 - Math.min(0.48, travel / 220))
      );

      let startTime: number | null = null;

      const tick = (now: number) => {
        if (startTime === null) {
          startTime = now;
        }
        const rawT = Math.min(1, (now - startTime) / INDICATOR_DURATION_MS);
        const eased = easeInOutCubic(rawT);

        const center = fromCenter + (toCenter - fromCenter) * eased;
        const baseWidth = fromWidth + (toWidth - fromWidth) * eased;
        const contractBlend =
          travel > 8 ? Math.pow(Math.sin(Math.PI * rawT), 1.15) : 0;
        const nextWidth =
          baseWidth + (minTransitWidth - baseWidth) * contractBlend;
        const nextLeft = center - nextWidth / 2;

        paintIndicator(nextLeft, nextWidth, true);

        if (rawT < 1) {
          rafRef.current = window.requestAnimationFrame(tick);
        } else {
          rafRef.current = null;
          paintIndicator(toLeft, toWidth, true);
        }
      };

      rafRef.current = window.requestAnimationFrame(tick);
    },
    [paintIndicator, stopAnimation]
  );

  useLayoutEffect(() => {
    moveIndicator(targetHref, !curRectRef.current.visible);
  }, [targetHref, moveIndicator]);

  useEffect(() => {
    const navEl = navRef.current;
    if (!navEl) {
      return;
    }

    let cancelled = false;
    const remeasure = () => {
      if (!cancelled) {
        moveIndicator(targetHref, true);
      }
    };

    const observer =
      typeof ResizeObserver !== "undefined"
        ? new ResizeObserver(remeasure)
        : null;
    observer?.observe(navEl);
    window.addEventListener("resize", remeasure);

    if (typeof document !== "undefined" && document.fonts?.ready) {
      void document.fonts.ready.then(remeasure);
    }

    return () => {
      cancelled = true;
      stopAnimation();
      observer?.disconnect();
      window.removeEventListener("resize", remeasure);
    };
  }, [targetHref, moveIndicator, stopAnimation]);

  const handleNavBlur = (event: FocusEvent<HTMLElement>) => {
    if (!event.currentTarget.contains(event.relatedTarget as Node | null)) {
      setFocusedHref(null);
    }
  };

  return (
    <>
      <header className="sticky top-0 z-40 border-b border-[var(--mrl-border)]/75 bg-[var(--mrl-surface-glass)] backdrop-blur-xl backdrop-saturate-150 supports-[backdrop-filter]:bg-[var(--mrl-surface-glass)] shadow-[0_1px_16px_rgba(0,0,0,0.04)] dark:shadow-[0_1px_18px_rgba(0,0,0,0.45)]">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-4 px-4 sm:px-6 lg:px-8">
          <Link
            href="/"
            onClick={mobileOpen ? onCloseMobileMenu : undefined}
            className="group inline-flex shrink-0 items-center gap-2.5 rounded-[4px] py-1 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)]"
          >
            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-[5px] border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface)] transition-colors duration-150 group-hover:border-[var(--mrl-accent)]">
              <BrandMark tone="auto" animated className="h-5 w-5" />
            </span>
            <span className="text-[1.25rem] font-semibold tracking-[-0.02em] whitespace-nowrap text-[var(--mrl-ink)]">
              Metadata Cleaner
            </span>
          </Link>

          <nav
            ref={navRef}
            aria-label="Primary navigation"
            onMouseLeave={() => setHoveredHref(null)}
            onBlur={handleNavBlur}
            className="relative hidden items-center gap-4 lg:flex xl:gap-5"
          >
            {PUBLIC_PRIMARY_NAV.map((item) => {
              const active = activeHref === item.href;
              return (
                <Link
                  key={item.href}
                  ref={(el) => {
                    linkRefs.current[item.href] = el;
                  }}
                  href={item.href}
                  onMouseEnter={() => setHoveredHref(item.href)}
                  onFocus={() => setFocusedHref(item.href)}
                  aria-current={active ? "page" : undefined}
                  className={`relative whitespace-nowrap py-2 text-[16.5px] transition-colors duration-150 focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[var(--mrl-accent)] ${
                    active
                      ? "font-medium text-[var(--mrl-ink)]"
                      : "font-normal text-[var(--mrl-ink-secondary)] hover:text-[var(--mrl-ink)]"
                  }`}
                >
                  {item.label}
                </Link>
              );
            })}

            <span
              ref={indicatorRef}
              aria-hidden="true"
              data-testid="nav-active-indicator"
              style={{ width: 0, opacity: 0, transformOrigin: "left center" }}
              className="pointer-events-none absolute bottom-0.5 left-0 h-[2px] rounded-full bg-[var(--mrl-accent)] transition-[opacity,transform] duration-250 ease-[cubic-bezier(0.22,1,0.36,1)] will-change-[transform,width,opacity]"
            />
          </nav>

          <div className="flex shrink-0 items-center gap-2.5">
            <ThemeToggle />
            <button
              ref={menuButtonRef}
              type="button"
              data-testid="mobile-menu-toggle"
              onClick={() =>
                mobileOpen ? onCloseMobileMenu() : onOpenMobileMenu()
              }
              aria-label={
                mobileOpen ? "Close navigation menu" : "Open navigation menu"
              }
              aria-expanded={mobileOpen}
              aria-controls="mobile-navigation-drawer"
              className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-transparent text-[var(--mrl-ink)] transition-colors duration-150 hover:text-[var(--mrl-accent)] active:scale-[0.94] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)] lg:hidden"
            >
              <AnimatedMenuIcon open={mobileOpen} />
            </button>
          </div>
        </div>
      </header>

      {mobileOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Navigation menu"
          id="mobile-navigation-drawer"
          className="fixed inset-x-0 top-16 bottom-0 z-30 lg:hidden"
        >
          <div
            aria-hidden="true"
            onClick={onCloseMobileMenu}
            className="mrl-backdrop-enter fixed inset-x-0 top-16 bottom-0 bg-[var(--mrl-backdrop)] backdrop-blur-[1px]"
          />

          <div className="mrl-drawer-enter relative z-10 ml-auto flex h-full w-full max-w-xs flex-col border-l border-[var(--mrl-border)] bg-[var(--mrl-surface)]">
            <nav
              aria-label="Mobile navigation"
              className="flex-1 overflow-y-auto px-5 py-4"
            >
              <div className="divide-y divide-[var(--mrl-border)]/70">
                {PUBLIC_PRIMARY_NAV.map((item, idx) => {
                  const active = activeHref === item.href;
                  return (
                    <Link
                      key={item.href}
                      ref={idx === 0 ? firstMobileLinkRef : undefined}
                      href={item.href}
                      onClick={onCloseMobileMenu}
                      aria-current={active ? "page" : undefined}
                      className={`flex items-center justify-between py-3 text-[15px] transition-colors duration-200 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)] ${
                        active
                          ? "font-semibold text-[var(--mrl-accent)]"
                          : "font-normal text-[var(--mrl-ink)] hover:text-[var(--mrl-accent)]"
                      }`}
                    >
                      <span>{item.label}</span>
                      {active && (
                        <span
                          aria-hidden="true"
                          className="h-1.5 w-1.5 rounded-full bg-[var(--mrl-accent)]"
                        />
                      )}
                    </Link>
                  );
                })}
              </div>

              <div className="mt-5 border-t border-[var(--mrl-border)] pt-4">
                <p className="mrl-section-kicker pb-2">Information</p>
                <div className="divide-y divide-[var(--mrl-border)]/60">
                  {MOBILE_DRAWER_RESOURCE_LINKS.map((item) => {
                    const active =
                      pathname === item.href ||
                      pathname.startsWith(`${item.href}/`);
                    return (
                      <Link
                        key={item.href}
                        href={item.href}
                        onClick={onCloseMobileMenu}
                        aria-current={active ? "page" : undefined}
                        className={`flex items-center justify-between py-2.5 text-sm transition-colors duration-200 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)] ${
                          active
                            ? "font-medium text-[var(--mrl-accent)]"
                            : "text-[var(--mrl-ink-secondary)] hover:text-[var(--mrl-ink)]"
                        }`}
                      >
                        <span>{item.label}</span>
                        {active && (
                          <span
                            aria-hidden="true"
                            className="h-1.5 w-1.5 rounded-full bg-[var(--mrl-accent)]"
                          />
                        )}
                      </Link>
                    );
                  })}
                </div>
              </div>
            </nav>

            <div className="space-y-3 border-t border-[var(--mrl-border)] px-5 py-4">
              {fileInfo && (
                <div className="border-b border-[var(--mrl-border)]/70 pb-3">
                  <p className="mrl-section-kicker">Staged file</p>
                  <p className="mt-0.5 truncate text-xs font-medium text-[var(--mrl-ink)]">
                    {fileInfo.name}
                  </p>
                  <p className="text-[11px] tabular-nums text-[var(--mrl-ink-secondary)]">
                    {fileInfo.formattedSize}
                  </p>
                </div>
              )}

              <Link
                href={fileInfo ? "/cleaner" : "/workspace"}
                onClick={onCloseMobileMenu}
                className="mrl-btn-primary flex w-full justify-center"
              >
                {fileInfo ? "Open Cleaner" : "Open Workspace"}
              </Link>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
