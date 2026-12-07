"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { usePathname } from "next/navigation";
import {
  NAV_ITEMS,
  PLATFORM_BUILD_INFO,
  type NavItem,
  type PlatformBuildInfo,
} from "@/lib/navigation";
import { SiteFooter } from "@/components/layout/site-footer";
import { SiteHeader } from "@/components/layout/site-header";
import { ToolSubnav } from "@/components/layout/tool-subnav";
import { TooltipProvider } from "@/components/ui/tooltip";
import { WorkspaceFileProvider } from "@/components/workspace/workspace-file-context";

export function AppShell({
  children,
  navItems = NAV_ITEMS,
}: {
  children: ReactNode;
  navItems?: readonly NavItem[];
  platformInfo?: PlatformBuildInfo;
}) {
  const pathname = usePathname();
  const [openForPath, setOpenForPath] = useState<string | null>(null);
  const mobileOpen = openForPath === pathname;
  const menuButtonRef = useRef<HTMLButtonElement>(null);
  const isHome = pathname === "/";

  useEffect(() => {
    if (!mobileOpen) {
      return;
    }

    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setOpenForPath(null);
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => {
      document.body.style.overflow = previousOverflow;
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [mobileOpen]);

  return (
    <WorkspaceFileProvider>
      <TooltipProvider delayDuration={250}>
        <div className="flex min-h-screen flex-col overflow-x-clip bg-[var(--mrl-bg)] text-[var(--mrl-ink)]">
          <a
            href="#main-content"
            className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 mrl-btn-primary"
          >
            Skip to main content
          </a>

          <SiteHeader
            mobileOpen={mobileOpen}
            menuButtonRef={menuButtonRef}
            onOpenMobileMenu={() => setOpenForPath(pathname)}
            onCloseMobileMenu={() => setOpenForPath(null)}
          />

          {!isHome && <ToolSubnav navItems={navItems} />}

          <main
            id="main-content"
            tabIndex={-1}
            className={
              isHome
                ? "flex-1 outline-none"
                : "mx-auto w-full min-w-0 max-w-6xl flex-1 px-4 py-6 outline-none sm:px-6 sm:py-7 lg:px-8"
            }
          >
            {children}
          </main>

          <SiteFooter />
        </div>
      </TooltipProvider>
    </WorkspaceFileProvider>
  );
}

export { PLATFORM_BUILD_INFO };
