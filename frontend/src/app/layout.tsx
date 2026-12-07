import type { Metadata } from "next";
import localFont from "next/font/local";
import { AppShell } from "@/components/layout/app-shell";
import { ThemeProvider } from "@/components/theme/theme-provider";
import { NAV_ITEMS, PLATFORM_BUILD_INFO } from "@/lib/navigation";
import "./globals.css";
import "./surface.css";

const geist = localFont({
  src: [
    {
      path: "./fonts/geist-normal.woff2",
      weight: "100 900",
      style: "normal",
    },
    {
      path: "./fonts/geist-italic.woff2",
      weight: "100 900",
      style: "italic",
    },
  ],
  variable: "--font-geist",
  display: "swap",
});

const inter = localFont({
  src: [
    {
      path: "./fonts/inter-normal.woff2",
      weight: "100 900",
      style: "normal",
    },
    {
      path: "./fonts/inter-italic.woff2",
      weight: "100 900",
      style: "italic",
    },
  ],
  variable: "--font-inter",
  display: "swap",
});

const THEME_INIT_SCRIPT = `(() => {
  try {
    var s = localStorage.getItem("mrl-theme");
    var t = (s === "dark" || s === "light")
      ? s
      : (window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
    document.documentElement.dataset.theme = t;
    document.documentElement.style.colorScheme = t;
  } catch (e) {
    document.documentElement.dataset.theme = "light";
  }
})();`;

export const metadata: Metadata = {
  title: {
    default: "Metadata Cleaner | Metadata Inspection, Cleaning & Forensics",
    template: "%s · Metadata Cleaner",
  },
  description:
    "Inspect, compare, verify, and remove hidden metadata from images, PDFs, and Word documents.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      suppressHydrationWarning
      className={`h-full antialiased ${geist.variable} ${inter.variable}`}
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
      </head>
      <body className="min-h-full bg-[var(--mrl-bg)] font-sans text-[var(--mrl-ink)]">
        <ThemeProvider>
          <AppShell navItems={NAV_ITEMS} platformInfo={PLATFORM_BUILD_INFO}>
            {children}
          </AppShell>
        </ThemeProvider>
      </body>
    </html>
  );
}
