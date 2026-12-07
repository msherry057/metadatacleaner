"use client";

import type { RefObject } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { getNavItemByPath, NAV_ITEMS, type NavItem } from "@/lib/navigation";
import { MenuIcon, SidebarToggleIcon } from "@/components/ui/icons";
import { useWorkspaceFile } from "@/components/workspace/workspace-file-context";

export function TopHeader({
  navItems = NAV_ITEMS,
  sidebarCollapsed,
  mobileOpen,
  menuButtonRef,
  onToggleDesktopSidebar,
  onOpenMobileSidebar,
}: {
  navItems?: readonly NavItem[];
  sidebarCollapsed: boolean;
  mobileOpen: boolean;
  menuButtonRef?: RefObject<HTMLButtonElement | null>;
  onToggleDesktopSidebar: () => void;
  onOpenMobileSidebar: () => void;
}) {
  const pathname = usePathname();
  const current = getNavItemByPath(pathname, navItems);
  const { fileInfo } = useWorkspaceFile();

  const quickAction =
    pathname === "/inspector"
      ? { href: "/cleaner", label: "Clean" }
      : pathname === "/cleaner"
        ? { href: "/inspector", label: "Inspect" }
        : { href: "/inspector", label: "Inspect" };

  return (
    <div className="sticky top-0 z-20 shrink-0 bg-[var(--mrl-surface)]">
      <header className="flex h-14 items-center justify-between gap-2.5 border-b border-[var(--mrl-border)] px-3.5 sm:gap-4 sm:px-6">
        <div className="flex min-w-0 flex-1 items-center gap-2.5 sm:gap-3">
          <button
            ref={menuButtonRef}
            type="button"
            onClick={onOpenMobileSidebar}
            aria-label="Open navigation menu"
            aria-expanded={mobileOpen}
            aria-controls="mobile-navigation-drawer"
            className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)] text-[var(--mrl-ink-secondary)] transition-colors hover:border-[var(--mrl-border-strong)] hover:bg-[var(--mrl-bg)] hover:text-[var(--mrl-ink)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)] lg:hidden"
          >
            <MenuIcon className="h-4 w-4" />
          </button>

          <button
            type="button"
            onClick={onToggleDesktopSidebar}
            aria-label={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
            aria-expanded={!sidebarCollapsed}
            title={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
            className="hidden h-8 w-8 shrink-0 items-center justify-center rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)] text-[var(--mrl-ink-secondary)] transition-colors hover:border-[var(--mrl-border-strong)] hover:bg-[var(--mrl-bg)] hover:text-[var(--mrl-ink)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)] lg:inline-flex"
          >
            <SidebarToggleIcon className="h-4 w-4" />
          </button>

          <div className="min-w-0 flex-1">
            <nav
              aria-label="Breadcrumb"
              className="flex min-w-0 items-center gap-1.5 text-[11px] font-medium text-[var(--mrl-ink-secondary)]"
            >
              <Link
                href="/"
                className="truncate rounded transition-colors hover:text-[var(--mrl-ink)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)]"
              >
                Metadata Cleaner
              </Link>
              <span aria-hidden="true" className="shrink-0 text-[var(--mrl-border-strong)]">
                /
              </span>
              <span className="truncate text-[var(--mrl-ink-secondary)]">
                {current.breadcrumb}
              </span>
            </nav>
            <p className="truncate text-sm font-semibold tracking-tight text-[var(--mrl-ink)]">
              {current.label}
            </p>
          </div>
        </div>

        <div className="flex shrink-0 items-center gap-2 sm:gap-2.5">
          {fileInfo && (
            <Link
              href="/"
              title={`Active staged file: ${fileInfo.name} (${fileInfo.formattedSize})`}
              aria-label={`Staged file: ${fileInfo.name}. Open Dashboard staging.`}
              className="hidden max-w-[230px] items-center gap-2 rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)] px-2.5 py-1 text-xs text-[var(--mrl-ink-secondary)] transition-colors hover:border-[var(--mrl-border-strong)] hover:bg-[var(--mrl-surface-subtle)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)] sm:inline-flex"
            >
              <span
                aria-hidden="true"
                className="h-1.5 w-1.5 shrink-0 rounded-full bg-[var(--mrl-ink)]"
              />
              <span className="truncate font-mono text-[11px] font-medium">
                {fileInfo.name}
              </span>
            </Link>
          )}
        </div>
      </header>

      {/* Mobile compact staged-file bar (prevents header squeeze on 360px-639px viewports) */}
      {fileInfo && (
        <div className="flex items-center justify-between gap-2 border-b border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/85 px-3.5 py-1.5 sm:hidden">
          <Link
            href="/"
            aria-label={`Staged file ${fileInfo.name}. Open workspace staging.`}
            className="flex min-w-0 flex-1 items-center gap-2 rounded py-0.5 text-xs text-[var(--mrl-ink)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)]"
          >
            <span
              aria-hidden="true"
              className="h-1.5 w-1.5 shrink-0 rounded-full bg-[var(--mrl-ink)]"
            />
            <span className="shrink-0 text-[11px] font-medium text-[var(--mrl-ink-secondary)]">
              Staged:
            </span>
            <span className="truncate font-mono text-[11px] font-medium text-[var(--mrl-ink)]">
              {fileInfo.name}
            </span>
            <span className="shrink-0 font-mono text-[10.5px] tabular-nums text-[var(--mrl-ink-secondary)]">
              ({fileInfo.formattedSize})
            </span>
          </Link>

          <Link
            href={quickAction.href}
            className="inline-flex min-h-7 shrink-0 items-center rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface)] px-2.5 py-0.5 text-[11px] font-medium text-[var(--mrl-ink)] transition-colors hover:bg-[var(--mrl-surface-subtle)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)]"
          >
            {quickAction.label}
          </Link>
        </div>
      )}
    </div>
  );
}
