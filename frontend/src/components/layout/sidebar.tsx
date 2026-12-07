"use client";

import { useEffect, useRef, type RefObject } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  NAV_ITEMS,
  PLATFORM_BUILD_INFO,
  SECTION_LABELS,
  type NavItem,
  type NavSection,
  type PlatformBuildInfo,
} from "@/lib/navigation";
import { BrandMark, CloseIcon, NavIcon } from "@/components/ui/icons";

const SECTION_ORDER: readonly NavSection[] = ["workspace", "analysis", "system"];

function isRouteActive(pathname: string, href: string): boolean {
  if (href === "/") {
    return pathname === "/";
  }
  return pathname === href || pathname.startsWith(`${href}/`);
}

function SidebarNavItem({
  item,
  active,
  collapsed,
  onNavigate,
}: {
  item: NavItem;
  active: boolean;
  collapsed: boolean;
  onNavigate?: () => void;
}) {
  return (
    <Link
      href={item.href}
      onClick={onNavigate}
      title={collapsed ? item.label : undefined}
      aria-current={active ? "page" : undefined}
      className={`group flex items-center gap-2.5 rounded-md px-2.5 py-2 text-[13px] font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)] ${
        collapsed ? "justify-center px-2" : ""
      } ${
        active
          ? "bg-[var(--mrl-surface-subtle)] text-[var(--mrl-ink)] ring-1 ring-inset ring-[var(--mrl-accent)]/25"
          : "text-[var(--mrl-ink-secondary)] hover:bg-[var(--mrl-surface-subtle)] hover:text-[var(--mrl-ink)]"
      }`}
    >
      <NavIcon
        name={item.id}
        className={`h-4 w-4 shrink-0 transition-colors ${
          active
            ? "text-[var(--mrl-ink)]"
            : "text-[var(--mrl-ink-secondary)] group-hover:text-[var(--mrl-ink-secondary)]"
        }`}
      />
      {!collapsed && (
        <>
          <span className="truncate">{item.label}</span>
          {item.status === "planned" && (
            <span className="ml-auto shrink-0 rounded border border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)] px-1.5 py-0.5 font-mono text-[10px] font-medium text-[var(--mrl-ink-secondary)]">
              Soon
            </span>
          )}
        </>
      )}
    </Link>
  );
}

export function Sidebar({
  navItems = NAV_ITEMS,
  platformInfo = PLATFORM_BUILD_INFO,
  collapsed,
  mobileOpen,
  onCloseMobile,
  returnFocusRef,
}: {
  navItems?: readonly NavItem[];
  platformInfo?: PlatformBuildInfo;
  collapsed: boolean;
  mobileOpen: boolean;
  onCloseMobile: () => void;
  returnFocusRef?: RefObject<HTMLButtonElement | null>;
}) {
  const pathname = usePathname();
  const drawerRef = useRef<HTMLElement>(null);
  const closeButtonRef = useRef<HTMLButtonElement>(null);
  const wasMobileOpenRef = useRef(false);
  const shouldRestoreFocusRef = useRef(true);

  useEffect(() => {
    if (mobileOpen && !wasMobileOpenRef.current) {
      shouldRestoreFocusRef.current = true;
      const frame = requestAnimationFrame(() => {
        closeButtonRef.current?.focus();
      });
      wasMobileOpenRef.current = true;
      return () => cancelAnimationFrame(frame);
    }

    if (!mobileOpen && wasMobileOpenRef.current) {
      wasMobileOpenRef.current = false;
      if (shouldRestoreFocusRef.current) {
        const frame = requestAnimationFrame(() => {
          returnFocusRef?.current?.focus();
        });
        return () => cancelAnimationFrame(frame);
      }
    }
  }, [mobileOpen, returnFocusRef]);

  useEffect(() => {
    if (!mobileOpen) {
      return;
    }

    const handleTabTrap = (event: KeyboardEvent) => {
      if (event.key !== "Tab" || !drawerRef.current) {
        return;
      }

      const focusable = Array.from(
        drawerRef.current.querySelectorAll<HTMLElement>(
          'a[href], button:not([disabled]), [tabindex]:not([tabindex="-1"])'
        )
      ).filter((el) => el.offsetParent !== null);

      if (focusable.length === 0) {
        return;
      }

      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      const active = document.activeElement;

      if (event.shiftKey && (active === first || !drawerRef.current.contains(active))) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && (active === last || !drawerRef.current.contains(active))) {
        event.preventDefault();
        first.focus();
      }
    };

    document.addEventListener("keydown", handleTabTrap);
    return () => document.removeEventListener("keydown", handleTabTrap);
  }, [mobileOpen]);

  const handleMobileRouteNavigate = () => {
    shouldRestoreFocusRef.current = false;
    onCloseMobile();
  };

  const navContent = (isMobileDrawer: boolean) => {
    const isCollapsed = isMobileDrawer ? false : collapsed;

    return (
      <div className="flex h-full flex-col bg-[var(--mrl-surface)]">
        <div
          className={`flex h-14 shrink-0 items-center border-b border-[var(--mrl-border)] ${
            isCollapsed ? "justify-center px-2" : "justify-between px-4"
          }`}
        >
          <Link
            href="/"
            onClick={isMobileDrawer ? handleMobileRouteNavigate : undefined}
            className="flex items-center gap-2.5 rounded text-[var(--mrl-ink)] focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--mrl-accent)]"
            title="Metadata Cleaner"
          >
            <BrandMark className="h-5 w-5 shrink-0 text-[var(--mrl-ink)]" />
            {!isCollapsed && (
              <div className="flex flex-col leading-none">
                <span className="text-[13.5px] font-semibold tracking-tight text-[var(--mrl-ink)]">
                  Metadata Cleaner
                </span>
                <span className="mt-0.5 text-[10.5px] font-medium text-[var(--mrl-ink-secondary)]">
                  Privacy &amp; Forensics
                </span>
              </div>
            )}
          </Link>

          {isMobileDrawer && (
            <button
              ref={closeButtonRef}
              type="button"
              onClick={onCloseMobile}
              aria-label="Close navigation menu"
              className="inline-flex min-h-9 min-w-9 items-center justify-center rounded-md border border-transparent p-1.5 text-[var(--mrl-ink-secondary)] transition-colors hover:bg-[var(--mrl-surface-subtle)] hover:text-[var(--mrl-ink)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)]"
            >
              <CloseIcon className="h-4 w-4" />
            </button>
          )}
        </div>

        <nav
          aria-label="Primary navigation"
          className="flex-1 space-y-5 overflow-y-auto px-3 py-4"
        >
          {SECTION_ORDER.map((section) => {
            const items = navItems.filter(
              (item) => item.section === section && !item.hiddenInNav
            );
            if (items.length === 0) {
              return null;
            }
            return (
              <div key={section}>
                {!isCollapsed && (
                  <p className="mb-1.5 px-2.5 text-[11px] font-semibold uppercase tracking-wider text-[var(--mrl-ink-secondary)]">
                    {SECTION_LABELS[section]}
                  </p>
                )}
                <ul className="space-y-0.5">
                  {items.map((item) => (
                    <li key={item.id}>
                      <SidebarNavItem
                        item={item}
                        active={isRouteActive(pathname, item.href)}
                        collapsed={isCollapsed}
                        onNavigate={
                          isMobileDrawer ? handleMobileRouteNavigate : undefined
                        }
                      />
                    </li>
                  ))}
                </ul>
              </div>
            );
          })}
        </nav>

        <div className="shrink-0 border-t border-[var(--mrl-border)] p-3">
          {isCollapsed ? (
            <div
              className="flex justify-center py-1 font-mono text-[10px] font-medium tabular-nums text-[var(--mrl-ink-secondary)]"
              title="Metadata Cleaner"
            >
              {platformInfo.shortVersion}
            </div>
          ) : (
            <div className="mrl-panel-muted px-3 py-2.5">
              <div className="flex items-center justify-between text-[11px] font-medium text-[var(--mrl-ink-secondary)]">
                <span>{platformInfo.label}</span>
                {platformInfo.version && (
                  <span className="font-mono tabular-nums text-[var(--mrl-ink-secondary)]">
                    {platformInfo.version}
                  </span>
                )}
              </div>
              <p className="mt-1 text-[11px] leading-4 text-[var(--mrl-ink-secondary)]">
                {platformInfo.statusSummary}
              </p>
            </div>
          )}
        </div>
      </div>
    );
  };

  return (
    <>
      <aside
        className={`hidden shrink-0 border-r border-[var(--mrl-border)] bg-[var(--mrl-surface)] transition-[width] duration-150 lg:block ${
          collapsed ? "w-16" : "w-64"
        }`}
      >
        {navContent(false)}
      </aside>

      {mobileOpen && (
        <div
          className="fixed inset-0 z-40 flex lg:hidden"
          role="dialog"
          aria-modal="true"
          aria-label="Navigation menu"
        >
          <div
            className="fixed inset-0 bg-[var(--mrl-backdrop)]"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <aside
            id="mobile-navigation-drawer"
            ref={drawerRef}
            className="relative z-50 flex w-72 max-w-[85vw] flex-col border-r border-[var(--mrl-border)] bg-[var(--mrl-surface)]"
          >
            {navContent(true)}
          </aside>
        </div>
      )}
    </>
  );
}
