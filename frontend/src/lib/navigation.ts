export type NavSection = "workspace" | "analysis" | "system";

export type ModuleStatus = "available" | "planned";

export type NavIconKey =
  | "dashboard"
  | "workspace"
  | "inspector"
  | "cleaner"
  | "provenance"
  | "compare"
  | "forensics"
  | "reports"
  | "settings";

export interface NavItem {
  id: NavIconKey;
  href: string;
  label: string;
  section: NavSection;
  breadcrumb: string;
  summary: string;
  status: ModuleStatus;
  hiddenInNav?: boolean;
}

export const NAV_ITEMS: readonly NavItem[] = [
  {
    id: "dashboard",
    href: "/",
    label: "Home",
    section: "workspace",
    breadcrumb: "Overview",
    summary: "Introduction to Metadata Cleaner.",
    status: "available",
  },
  {
    id: "workspace",
    href: "/workspace",
    label: "Workspace",
    section: "workspace",
    breadcrumb: "Workspace",
    summary: "Stage a file once and run inspection, sanitization, or verification tools.",
    status: "available",
  },
  {
    id: "inspector",
    href: "/inspector",
    label: "Metadata Inspector",
    section: "analysis",
    breadcrumb: "Analysis",
    summary: "Read-only inspection of EXIF, XMP, IPTC, GPS, and container tags.",
    status: "available",
  },
  {
    id: "cleaner",
    href: "/cleaner",
    label: "Metadata Cleaner",
    section: "analysis",
    breadcrumb: "Privacy",
    summary: "Deterministic stripping and post-clean verification of embedded fields.",
    status: "available",
  },
  {
    id: "provenance",
    href: "/provenance",
    label: "AI & Provenance",
    section: "analysis",
    breadcrumb: "Verification",
    summary: "Verify C2PA Content Credentials, cryptographic signatures, and assertions.",
    status: "available",
  },
  {
    id: "compare",
    href: "/compare",
    label: "File Comparison",
    section: "analysis",
    breadcrumb: "Verification",
    summary: "Side-by-side binary, technical, privacy, and tag diff between two files.",
    status: "available",
  },
  {
    id: "forensics",
    href: "/forensics",
    label: "Digital Forensics",
    section: "analysis",
    breadcrumb: "Forensics",
    summary: "Container structure, signature checks, CRCs, and metadata anomaly analysis.",
    status: "available",
  },
  {
    id: "reports",
    href: "/reports",
    label: "Reports",
    section: "system",
    breadcrumb: "Output",
    summary: "Exportable PDF, CSV, and JSON forensic reports across completed analysis modules.",
    status: "available",
  },
  {
    id: "settings",
    href: "/settings",
    label: "Settings",
    section: "system",
    breadcrumb: "System",
    summary: "Service health, API configuration, and environment status.",
    status: "available",
    hiddenInNav: true,
  },
] as const;

export interface PlatformBuildInfo {
  label: string;
  version: string;
  shortVersion: string;
  statusSummary: string;
}

export const PLATFORM_BUILD_INFO: PlatformBuildInfo = {
  label: "Privacy Processing",
  version: "",
  shortVersion: "MC",
  statusSummary:
    "Images, PDFs, and Word documents are processed in isolated memory with no permanent storage.",
};

export const SECTION_LABELS: Record<NavSection, string> = {
  workspace: "Workspace",
  analysis: "Inspection & Privacy",
  system: "Reports",
};

export interface WorkflowStep {
  stepNumber: string;
  id: string;
  label: string;
  detail: string;
  href: string;
  status: ModuleStatus;
  targetLabel: string;
}

export const WORKFLOW_STEPS: readonly WorkflowStep[] = [
  {
    stepNumber: "01",
    id: "inspect",
    label: "Inspect",
    detail: "Extract raw and structured tags read-only",
    href: "/inspector",
    status: "available",
    targetLabel: "Metadata Inspector",
  },
  {
    stepNumber: "02",
    id: "understand",
    label: "Understand",
    detail: "Separate personal metadata from technical specs",
    href: "/inspector",
    status: "available",
    targetLabel: "Metadata Inspector",
  },
  {
    stepNumber: "03",
    id: "verify",
    label: "Verify",
    detail: "Content Credentials (C2PA) & trust checks",
    href: "/provenance",
    status: "available",
    targetLabel: "AI & Provenance",
  },
  {
    stepNumber: "04",
    id: "compare",
    label: "Compare",
    detail: "Binary, technical, privacy, and tag diff",
    href: "/compare",
    status: "available",
    targetLabel: "File Comparison",
  },
  {
    stepNumber: "05",
    id: "forensics",
    label: "Forensics",
    detail: "Container segments, CRCs, and anomalies",
    href: "/forensics",
    status: "available",
    targetLabel: "Digital Forensics",
  },
  {
    stepNumber: "06",
    id: "clean",
    label: "Clean",
    detail: "Strip identifying tags & verify clean output",
    href: "/cleaner",
    status: "available",
    targetLabel: "Metadata Cleaner",
  },
  {
    stepNumber: "07",
    id: "report",
    label: "Report",
    detail: "Export PDF, CSV, and JSON forensic audit reports",
    href: "/reports",
    status: "available",
    targetLabel: "Reports",
  },
] as const;

export interface SupportedCategory {
  id: string;
  name: string;
  formats: string;
  scope: string;
  status: ModuleStatus;
}

export const SUPPORTED_IMAGE_FORMATS: readonly {
  name: string;
  extensions: string;
  notes: string;
}[] = [
  {
    name: "JPEG",
    extensions: ".jpg, .jpeg, .jpe",
    notes: "EXIF, GPS, IPTC, XMP, MakerNotes, APP14, ICC, embedded thumbnails",
  },
  {
    name: "PNG",
    extensions: ".png",
    notes: "tEXt / zTXt / iTXt chunks, eXIf, XMP, ICC profile, resolution",
  },
  {
    name: "TIFF",
    extensions: ".tif, .tiff",
    notes: "IFD / EXIF tags, IPTC, XMP, GPS, color profiles",
  },
  {
    name: "WebP",
    extensions: ".webp",
    notes: "RIFF EXIF, XMP, and ICC profile chunks",
  },
  {
    name: "HEIC / HEIF",
    extensions: ".heic, .heif, .hif",
    notes: "ISOBMFF EXIF, XMP, GPS, Apple MakerNotes, ICC profiles",
  },
] as const;

export const SUPPORTED_CATEGORIES: readonly SupportedCategory[] = [
  {
    id: "images",
    name: "Standard Images",
    formats: "JPEG, PNG, TIFF, WebP, HEIC / HEIF",
    scope:
      "Inspect, clean, compare, verify Content Credentials, and run container forensics. Maximum file size: 10 MB.",
    status: "available",
  },
  {
    id: "raw",
    name: "Camera RAW",
    formats: "DNG, CR2, NEF, ARW",
    scope:
      "Sidecar XMP, MakerNotes, sensor serials, and TIFF-based RAW headers.",
    status: "planned",
  },
  {
    id: "pdf",
    name: "PDF Documents",
    formats: "PDF",
    scope:
      "Inspect, clean, compare, run structural forensics, and export reports. Maximum file size: 10 MB.",
    status: "available",
  },
  {
    id: "docx",
    name: "Word Documents",
    formats: "DOCX",
    scope:
      "Inspect, clean, compare, run structural forensics, and export reports. Maximum file size: 10 MB.",
    status: "available",
  },
  {
    id: "documents",
    name: "Other Office Documents",
    formats: "XLSX, PPTX",
    scope:
      "Author fields, revision history, embedded XML properties, producer software.",
    status: "planned",
  },
  {
    id: "video",
    name: "Video Containers",
    formats: "MP4, MOV, MKV, WebM",
    scope:
      "Container atoms, encoder signatures, creation timestamps, track tags.",
    status: "planned",
  },
  {
    id: "audio",
    name: "Audio",
    formats: "MP3, WAV, FLAC, M4A",
    scope:
      "ID3 frames, Vorbis comments, broadcast extensions, encoder strings.",
    status: "planned",
  },
] as const;

export function getNavItemByPath(
  pathname: string,
  items: readonly NavItem[] = NAV_ITEMS
): NavItem {
  const exact = items.find((item) => item.href === pathname);
  if (exact) {
    return exact;
  }
  const prefix = items.find(
    (item) => item.href !== "/" && pathname.startsWith(item.href)
  );
  return prefix ?? items[0];
}
