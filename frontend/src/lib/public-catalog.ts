import type { NavIconKey } from "./navigation";

export interface PublicToolInfo {
  id: string;
  title: string;
  href: string;
  icon: NavIconKey;
  eyebrow: string;
  description: string;
  highlights: readonly string[];
  ctaLabel: string;
}

export interface FormatCapabilityGroup {
  id: "images" | "documents" | "limited";
  tabLabel: string;
  badge: string;
  badgeTone: "supported" | "documents" | "limited";
  formats: readonly string[];
  headline: string;
  summary: string;
  capabilities: readonly {
    label: string;
    detail: string;
    available: boolean;
  }[];
  caveat: string;
}

export interface ProcessingStepInfo {
  step: string;
  title: string;
  description: string;
}

export const PUBLIC_PRIMARY_NAV = [
  { label: "Home", href: "/" },
  { label: "Workspace", href: "/workspace" },
  { label: "Inspector", href: "/inspector" },
  { label: "Cleaner", href: "/cleaner" },
  { label: "Compare", href: "/compare" },
  { label: "Forensics", href: "/forensics" },
  { label: "Provenance", href: "/provenance" },
  { label: "Reports", href: "/reports" },
] as const;

export const FLAGSHIP_TOOLS: readonly PublicToolInfo[] = [
  {
    id: "inspector",
    title: "Metadata Inspector",
    href: "/inspector",
    icon: "inspector",
    eyebrow: "Inspect before sharing",
    description:
      "Read EXIF, XMP, IPTC, GPS coordinates, software tags, and document properties with clear risk flags before a file leaves your machine.",
    highlights: [
      "Extracts camera, lens, timestamps, GPS, and ICC fields on JPEG, PNG, and WebP",
      "Reads PDF catalog/XMP fields and DOCX core, app, comment, and revision metadata",
      "Flags potentially identifying tags with severity context",
    ],
    ctaLabel: "Open Inspector",
  },
  {
    id: "cleaner",
    title: "Metadata Cleaner",
    href: "/cleaner",
    icon: "cleaner",
    eyebrow: "Strip hidden fields",
    description:
      "Produce a sanitized copy for publication by removing identifying tags, embedded author history, and location metadata, then verify or download immediately.",
    highlights: [
      "Pixel-normalized metadata removal for JPEG, PNG, and WebP with optional ICC profile retention",
      "PDF Info/XMP sanitization with optional annotation and link stripping, plus DOCX package cleaning",
      "One-click handoff into Compare or Audit Reports right after cleaning",
    ],
    ctaLabel: "Open Cleaner",
  },
];

export const COMPANION_TOOLS: readonly PublicToolInfo[] = [
  {
    id: "compare",
    title: "File Comparison",
    href: "/compare",
    icon: "compare",
    eyebrow: "Before & after verification",
    description:
      "Compare metadata fields, file hashes, and removed entries side by side to confirm sensitive properties were cleared.",
    highlights: [
      "Original vs. cleaned tag diff",
      "SHA-256 fingerprint verification",
    ],
    ctaLabel: "Compare Files",
  },
  {
    id: "forensics",
    title: "Digital Forensics",
    href: "/forensics",
    icon: "forensics",
    eyebrow: "Container & byte checks",
    description:
      "Inspect file signatures, trailing data after EOF markers, embedded thumbnails, and structural anomalies across supported files.",
    highlights: [
      "JPEG/PNG/WebP/PDF/DOCX structural checks",
      "Limited read-only checks for TIFF & HEIC/HEIF",
    ],
    ctaLabel: "Run Forensics",
  },
  {
    id: "provenance",
    title: "AI & Provenance",
    href: "/provenance",
    icon: "provenance",
    eyebrow: "Content Credentials",
    description:
      "Examine C2PA manifests, signer details, assertion trees, and software provenance markers present in supported image files.",
    highlights: [
      "Supports C2PA manifests in image uploads",
      "Detects generator & software tags without guessing",
    ],
    ctaLabel: "Check Provenance",
  },
  {
    id: "reports",
    title: "Audit Reports",
    href: "/reports",
    icon: "reports",
    eyebrow: "Export documentation",
    description:
      "Download reproducible JSON, formatted HTML, or printable PDF reports summarizing inspection, cleaning, or forensic verification results.",
    highlights: [
      "JSON, HTML, and PDF export formats",
      "Includes before/after comparison when cleaned",
    ],
    ctaLabel: "Create Report",
  },
];

export const FORMAT_CAPABILITY_GROUPS: readonly FormatCapabilityGroup[] = [
  {
    id: "images",
    tabLabel: "JPEG, PNG & WebP",
    badge: "Full workflow support",
    badgeTone: "supported",
    formats: ["JPEG / JPG", "PNG", "WebP"],
    headline: "Complete image inspection, sanitization, provenance & forensics",
    summary:
      "Standard web and camera image formats run across every stage of Metadata Cleaner with instant local browser preview.",
    capabilities: [
      {
        label: "Metadata Inspection",
        detail: "Reads EXIF, XMP, IPTC, GPS coordinates, software tags, and ICC profiles.",
        available: true,
      },
      {
        label: "Metadata Cleaning",
        detail: "Strips identifying metadata via pixel re-encoding with optional ICC retention.",
        available: true,
      },
      {
        label: "Comparison & Reports",
        detail: "Diffs original vs. cleaned fields and exports JSON, HTML, and PDF audit reports.",
        available: true,
      },
      {
        label: "Forensics & Provenance",
        detail: "Checks markers/chunks, trailing EOF bytes, and C2PA Content Credentials.",
        available: true,
      },
    ],
    caveat:
      "Cleaned images are re-encoded cleanly; choose JPEG quality or ICC retention options inside Metadata Cleaner as needed.",
  },
  {
    id: "documents",
    tabLabel: "PDF & DOCX",
    badge: "Document workflows",
    badgeTone: "documents",
    formats: ["PDF", "DOCX"],
    headline: "Document metadata inspection, cleaning, comparison & structural checks",
    summary:
      "Inspect and sanitize author history, producer metadata, hidden document properties, and structural signals inside office and PDF files.",
    capabilities: [
      {
        label: "Metadata Inspection",
        detail: "Extracts PDF Info/XMP streams and DOCX core, app, custom, and comment metadata.",
        available: true,
      },
      {
        label: "Metadata Cleaning",
        detail: "Clears PDF metadata/trailers (plus optional annotations) and DOCX author/revision properties.",
        available: true,
      },
      {
        label: "Compare, Forensics & Reports",
        detail: "Verifies removed document properties, inspects structure, and exports audit reports.",
        available: true,
      },
      {
        label: "C2PA Content Credentials",
        detail: "Not supported for PDF or DOCX. Provenance analysis is scoped to supported images.",
        available: false,
      },
    ],
    caveat:
      "Browser preview renders a structural document summary rather than a full page canvas. Maximum file size: 10 MB.",
  },
  {
    id: "limited",
    tabLabel: "TIFF & HEIC / HEIF",
    badge: "Limited · Read-only",
    badgeTone: "limited",
    formats: ["TIFF / TIF", "HEIC / HEIF"],
    headline: "Limited read-only structural forensics only",
    summary:
      "TIFF and Apple HEIC/HEIF uploads are restricted to basic structural signature and container checks rather than full metadata editing or cleaning.",
    capabilities: [
      {
        label: "Structural Forensics (Read-Only)",
        detail: "Verifies TIFF IFD0/header bounds or ISOBMFF ftyp box signatures in Digital Forensics.",
        available: true,
      },
      {
        label: "Metadata Inspection & Cleaning",
        detail: "Full metadata inspection and sanitized output generation are not supported for TIFF or HEIC/HEIF.",
        available: false,
      },
      {
        label: "Browser Image Preview",
        detail: "TIFF and HEIC files display a file summary badge without inline pixel preview.",
        available: false,
      },
      {
        label: "Comparison & Cleaning Reports",
        detail: "Before/after cleaning comparison requires JPEG, PNG, WebP, PDF, or DOCX.",
        available: false,
      },
    ],
    caveat:
      "Convert TIFF or HEIC/HEIF images to JPEG or PNG beforehand if you need full metadata removal or Content Credentials analysis.",
  },
];

export const PROCESSING_PRIVACY_STEPS: readonly ProcessingStepInfo[] = [
  {
    step: "01",
    title: "Staged in browser memory",
    description:
      "When you select or drop a file (up to 10 MB), it stays staged inside your active workspace session so you can move smoothly between Inspector, Cleaner, Forensics, and Provenance without re-selecting it.",
  },
  {
    step: "02",
    title: "Short-lived server processing",
    description:
      "Running a tool sends the file to the analysis API over HTTP(S). Document checks process in memory, while image and provenance tools use isolated temporary files that are deleted immediately after processing finishes.",
  },
  {
    step: "03",
    title: "Verify & download before expiry",
    description:
      "Cleaned files ready for download sit in bounded temporary server memory for up to 10 minutes before automatic eviction, and you can verify removed fields in Compare or export an audit report right away.",
  },
];

export const FOOTER_TOOL_LINKS = [
  { label: "Metadata Inspector", href: "/inspector" },
  { label: "Metadata Cleaner", href: "/cleaner" },
  { label: "File Comparison", href: "/compare" },
  { label: "Digital Forensics", href: "/forensics" },
  { label: "AI & Provenance", href: "/provenance" },
  { label: "Audit Reports", href: "/reports" },
] as const;

export const FOOTER_SECTION_LINKS = [
  { label: "Image Metadata", href: "/#story-images" },
  { label: "Document Metadata", href: "/#story-documents" },
  { label: "Limited Formats", href: "/#story-limited-formats" },
  { label: "Complete Workflow", href: "/#story-workflow" },
] as const;

export const FOOTER_RESOURCE_LINKS = [
  { label: "Tools Overview", href: "/tools" },
  { label: "About", href: "/about" },
  { label: "FAQ", href: "/faq" },
  { label: "Contact", href: "/contact" },
] as const;

export const FOOTER_LEGAL_LINKS = [
  { label: "Privacy Policy", href: "/privacy" },
  { label: "Terms of Service", href: "/terms" },
  { label: "Disclaimer", href: "/disclaimer" },
] as const;

export const MOBILE_DRAWER_RESOURCE_LINKS = [
  { label: "Tools Overview", href: "/tools" },
  { label: "About", href: "/about" },
  { label: "FAQ", href: "/faq" },
  { label: "Contact", href: "/contact" },
] as const;
