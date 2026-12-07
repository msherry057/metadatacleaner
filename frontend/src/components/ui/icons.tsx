import type { ComponentProps } from "react";
import {
  ArrowRight,
  Binary,
  Check,
  Copy,
  Download,
  File,
  FileCheck2,
  FileText,
  GitCompareArrows,
  LayoutGrid,
  Menu,
  PanelLeft,
  Search,
  Settings,
  ShieldCheck,
  Upload,
  X,
} from "lucide-react";
import type { NavIconKey } from "@/lib/navigation";

type IconProps = Omit<ComponentProps<typeof Search>, "ref">;

/**
 * Geometric Metadata Cleaner emblem ("Clean Sheet + Separating Metadata Stratum"):
 * A verified primary document sheet anchored foreground-left while a detached
 * structured metadata layer with node peels cleanly upward-right in #2660A4 / #5A93D6.
 */
export function BrandMark({
  className = "h-6 w-6",
  tone = "auto",
  animated = false,
}: {
  className?: string;
  tone?: "auto" | "light" | "dark" | "mono";
  animated?: boolean;
}) {
  const primaryStroke =
    tone === "mono"
      ? "currentColor"
      : tone === "dark"
        ? "var(--mrl-footer-text, #F2F0E8)"
        : tone === "light"
          ? "#071013"
          : "var(--mrl-ink)";
  const accentStroke =
    tone === "mono"
      ? "currentColor"
      : tone === "dark"
        ? "#74A4DE"
        : tone === "light"
          ? "#2660A4"
          : "var(--mrl-accent)";

  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden="true"
      className={className}
    >
      {/* Verified core document silhouette & structural bars */}
      <g className={animated ? "mrl-logo-core" : undefined}>
        <path
          d="M4.5 6.5H12L16 10.5V20.5H4.5V6.5Z"
          stroke={primaryStroke}
          strokeWidth="1.75"
          strokeLinecap="square"
          strokeLinejoin="miter"
        />
        <path
          d="M7.5 13H13M7.5 16.5H11"
          stroke={primaryStroke}
          strokeWidth="1.75"
          strokeLinecap="square"
        />
      </g>

      {/* Separated document metadata layer & precision datum node */}
      <g className={animated ? "mrl-logo-detached" : undefined}>
        <path
          d="M8.5 3.5H15.5L19.5 7.5V16.5"
          stroke={accentStroke}
          strokeWidth="1.75"
          strokeLinecap="square"
          strokeLinejoin="miter"
        />
        <circle cx="15.25" cy="7.25" r="1.2" fill={accentStroke} />
      </g>
    </svg>
  );
}

export function DashboardIcon({ className = "h-4 w-4", ...props }: IconProps) {
  return <LayoutGrid strokeWidth={1.5} aria-hidden="true" className={className} {...props} />;
}

export function InspectorIcon({ className = "h-4 w-4", ...props }: IconProps) {
  return <Search strokeWidth={1.5} aria-hidden="true" className={className} {...props} />;
}

export function CleanerIcon({ className = "h-4 w-4", ...props }: IconProps) {
  return <ShieldCheck strokeWidth={1.5} aria-hidden="true" className={className} {...props} />;
}

export function ProvenanceIcon({ className = "h-4 w-4", ...props }: IconProps) {
  return <FileCheck2 strokeWidth={1.5} aria-hidden="true" className={className} {...props} />;
}

export function CompareIcon({ className = "h-4 w-4", ...props }: IconProps) {
  return <GitCompareArrows strokeWidth={1.5} aria-hidden="true" className={className} {...props} />;
}

export function ForensicsIcon({ className = "h-4 w-4", ...props }: IconProps) {
  return <Binary strokeWidth={1.5} aria-hidden="true" className={className} {...props} />;
}

export function ReportsIcon({ className = "h-4 w-4", ...props }: IconProps) {
  return <FileText strokeWidth={1.5} aria-hidden="true" className={className} {...props} />;
}

export function SettingsIcon({ className = "h-4 w-4", ...props }: IconProps) {
  return <Settings strokeWidth={1.5} aria-hidden="true" className={className} {...props} />;
}

export function UploadIcon({ className = "h-4 w-4", ...props }: IconProps) {
  return <Upload strokeWidth={1.5} aria-hidden="true" className={className} {...props} />;
}

export function DownloadIcon({ className = "h-4 w-4", ...props }: IconProps) {
  return <Download strokeWidth={1.5} aria-hidden="true" className={className} {...props} />;
}

export function FileIcon({ className = "h-4 w-4", ...props }: IconProps) {
  return <File strokeWidth={1.5} aria-hidden="true" className={className} {...props} />;
}

export function CloseIcon({ className = "h-4 w-4", ...props }: IconProps) {
  return <X strokeWidth={1.5} aria-hidden="true" className={className} {...props} />;
}

export function MenuIcon({ className = "h-4 w-4", ...props }: IconProps) {
  return <Menu strokeWidth={1.5} aria-hidden="true" className={className} {...props} />;
}

export function SidebarToggleIcon({ className = "h-4 w-4", ...props }: IconProps) {
  return <PanelLeft strokeWidth={1.5} aria-hidden="true" className={className} {...props} />;
}

export function ArrowRightIcon({ className = "h-4 w-4", ...props }: IconProps) {
  return <ArrowRight strokeWidth={1.5} aria-hidden="true" className={className} {...props} />;
}

export function CopyIcon({ className = "h-4 w-4", ...props }: IconProps) {
  return <Copy strokeWidth={1.5} aria-hidden="true" className={className} {...props} />;
}

export function CheckIcon({ className = "h-4 w-4", ...props }: IconProps) {
  return <Check strokeWidth={1.5} aria-hidden="true" className={className} {...props} />;
}

export function AdobePdfIcon({
  variant = "crimson",
  className = "h-5 w-5",
}: {
  variant?: "crimson" | "inverted";
  className?: string;
}) {
  const isInverted = variant === "inverted";
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden="true"
      className={className}
      xmlns="http://www.w3.org/2000/svg"
    >
      <path
        d="M5.5 2.5H14.5L19.5 7.5V20C19.5 20.8284 18.8284 21.5 18 21.5H5.5C4.67157 21.5 4 20.8284 4 20V4C4 3.17157 4.67157 2.5 5.5 2.5Z"
        fill={isInverted ? "rgba(255, 255, 255, 0.16)" : "#C41E1E"}
        stroke={isInverted ? "rgba(255, 255, 255, 0.72)" : "#A31616"}
        strokeWidth="1.25"
      />
      <path
        d="M14.5 2.5V7.5H19.5"
        stroke={isInverted ? "rgba(255, 255, 255, 0.72)" : "#F8B4B4"}
        strokeWidth="1.25"
        strokeLinejoin="round"
      />
      {/* Classic Acrobat-inspired continuous trefoil ribbon stroke */}
      <path
        d="M11.6 8.2C11.1 10.6 10.1 13.7 8.4 16.4C7.7 17.5 8.8 18.1 9.7 17.3C11.3 15.8 13.8 14.3 15.9 14.6C16.9 14.8 16.9 13.4 15.7 13.1C13.9 12.6 12.5 10.8 12.2 8.4C12.1 7.8 11.7 7.8 11.6 8.2Z"
        stroke="#FFFFFF"
        strokeWidth="1.45"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export function ExcelCsvIcon({
  className = "h-4 w-4",
}: {
  className?: string;
}) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden="true"
      className={className}
      xmlns="http://www.w3.org/2000/svg"
    >
      <path
        d="M6 2.5H14.5L19.5 7.5V20C19.5 20.8284 18.8284 21.5 18 21.5H6C5.17157 21.5 4.5 20.8284 4.5 20V4C4.5 3.17157 5.17157 2.5 6 2.5Z"
        fill="#1D6F42"
        stroke="#145331"
        strokeWidth="1.25"
      />
      <path
        d="M14.5 2.5V7.5H19.5"
        stroke="#A7F3D0"
        strokeWidth="1.25"
        strokeLinejoin="round"
      />
      <path
        d="M8.5 10.5L12.5 16.5M12.5 10.5L8.5 16.5"
        stroke="#FFFFFF"
        strokeWidth="1.6"
        strokeLinecap="round"
      />
      <path
        d="M14.5 11.5H17M14.5 14H17M14.5 16.5H17"
        stroke="#D1FAE5"
        strokeWidth="1.25"
        strokeLinecap="round"
      />
    </svg>
  );
}

const NAV_ICON_MAP: Record<NavIconKey, (props: IconProps) => React.JSX.Element> = {
  dashboard: DashboardIcon,
  workspace: DashboardIcon,
  inspector: InspectorIcon,
  cleaner: CleanerIcon,
  provenance: ProvenanceIcon,
  compare: CompareIcon,
  forensics: ForensicsIcon,
  reports: ReportsIcon,
  settings: SettingsIcon,
};

export function NavIcon({
  name,
  className,
}: {
  name: NavIconKey;
  className?: string;
}) {
  const Component = NAV_ICON_MAP[name];
  return <Component className={className} />;
}
