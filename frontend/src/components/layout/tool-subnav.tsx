"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { getNavItemByPath, NAV_ITEMS, type NavItem } from "@/lib/navigation";
import { PUBLIC_PRIMARY_NAV } from "@/lib/public-catalog";
import { getContentRouteMeta } from "@/lib/site-pages";
import { CloseIcon } from "@/components/ui/icons";
import { useWorkspaceFile } from "@/components/workspace/workspace-file-context";

export function ToolSubnav({
  navItems = NAV_ITEMS,
}: {
  navItems?: readonly NavItem[];
}) {
  const pathname = usePathname();
  const contentMeta = getContentRouteMeta(pathname);
  const current = getNavItemByPath(pathname, navItems);
  const { fileInfo, clearFile } = useWorkspaceFile();

  if (contentMeta) {
    return (
      <div className="border-b border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)]">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-2.5 px-4 py-2 sm:px-6 lg:px-8">
          <nav
            aria-label="Breadcrumb"
            className="flex items-center gap-1.5 text-xs text-[var(--mrl-ink-secondary)]"
          >
            <Link
              href="/"
              className="rounded-[4px] px-1 py-0.5 transition-colors hover:text-[var(--mrl-accent)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)]"
            >
              Home
            </Link>
            <span aria-hidden="true" className="text-[var(--mrl-ink-secondary)]/50">
              /
            </span>
            <span className="font-medium text-[var(--mrl-ink)]">
              {contentMeta.label}
            </span>
          </nav>
        </div>
      </div>
    );
  }

  const toolItems = PUBLIC_PRIMARY_NAV.filter((item) => item.href !== "/");

  return (
    <div className="border-b border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)]">
      <div className="mx-auto flex max-w-6xl flex-col gap-2 px-4 py-2.5 sm:px-6 lg:px-8">
        <div className="flex flex-wrap items-center justify-between gap-2.5">
          <nav
            aria-label="Breadcrumb"
            className="flex items-center gap-1.5 text-xs text-[var(--mrl-ink-secondary)]"
          >
            <Link
              href="/"
              className="rounded-[4px] px-1 py-0.5 transition-colors hover:text-[var(--mrl-accent)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)]"
            >
              Home
            </Link>
            <span aria-hidden="true" className="text-[var(--mrl-ink-secondary)]/50">
              /
            </span>
            <span className="font-medium text-[var(--mrl-ink)]">{current.label}</span>
          </nav>

          {fileInfo && (
            <div className="flex max-w-full items-center gap-2 rounded-[4px] border border-[var(--mrl-border)] bg-[var(--mrl-surface)] px-2.5 py-1 text-xs">
              <span
                aria-hidden="true"
                className="h-1.5 w-1.5 shrink-0 rounded-full bg-[var(--mrl-accent)]"
              />
              <span className="max-w-[165px] truncate text-[11px] font-medium text-[var(--mrl-ink)] sm:max-w-[260px]">
                {fileInfo.name}
              </span>
              <span className="text-[11px] tabular-nums text-[var(--mrl-ink-secondary)]">
                {fileInfo.formattedSize}
              </span>
              <button
                type="button"
                onClick={clearFile}
                aria-label={`Clear staged file ${fileInfo.name}`}
                className="inline-flex items-center gap-1 rounded-[4px] px-1.5 py-0.5 text-[11px] font-medium text-[var(--mrl-ink-secondary)] transition-colors hover:bg-[var(--mrl-surface-subtle)] hover:text-[var(--mrl-ink)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)]"
              >
                <CloseIcon className="h-3 w-3" />
                Clear
              </button>
            </div>
          )}
        </div>

        <nav
          aria-label="Tool switcher"
          className="flex flex-wrap items-center gap-1.5 lg:hidden"
        >
          {toolItems.map((item) => {
            const active =
              pathname === item.href || pathname.startsWith(`${item.href}/`);
            return (
              <Link
                key={item.href}
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={`rounded-[4px] border px-2.5 py-1 text-xs font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)] ${
                  active
                    ? "border-[var(--mrl-accent-fill)] bg-[var(--mrl-accent-fill)] text-[var(--mrl-accent-ink)]"
                    : "border-[var(--mrl-border)] bg-[var(--mrl-surface)] text-[var(--mrl-ink-secondary)] hover:border-[var(--mrl-accent)] hover:text-[var(--mrl-accent)]"
                }`}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>
      </div>
    </div>
  );
}
