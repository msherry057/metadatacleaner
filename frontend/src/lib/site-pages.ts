export interface ContentSection {
  id: string;
  title: string;
  paragraphs: readonly string[];
  bullets?: readonly string[];
  callout?: {
    title: string;
    body: string;
  };
}

export interface FaqItem {
  id: string;
  category: "General" | "Privacy & Storage" | "Formats & Cleaning" | "Forensics & C2PA";
  question: string;
  answer: string;
}

export interface ContentRouteMeta {
  href: string;
  label: string;
  kicker: string;
  title: string;
  description: string;
}

/**
 * Contact configuration point.
 * Set `email` once an official support channel is published;
 * `/contact` will automatically reflect it without changing page layout code.
 */
export const PUBLIC_CONTACT_CONFIG: {
  email: string | null;
  responseExpectation: string;
} = {
  email: null,
  responseExpectation:
    "A dedicated public support email address has not yet been published.",
};

export const CONTENT_ROUTES: readonly ContentRouteMeta[] = [
  {
    href: "/tools",
    label: "Tools Overview",
    kicker: "Capabilities & Workflows",
    title: "Tools Overview",
    description:
      "Explore every Metadata Cleaner module, supported formats, and how inspection, sanitization, comparison, forensics, provenance, and reporting work together.",
  },
  {
    href: "/about",
    label: "About",
    kicker: "Platform Purpose",
    title: "About Metadata Cleaner",
    description:
      "Why Metadata Cleaner exists, how it separates inspection from cleaning and verification, and how uploaded files are handled.",
  },
  {
    href: "/faq",
    label: "FAQ",
    kicker: "Questions & Answers",
    title: "Frequently Asked Questions",
    description:
      "Clear answers on the 10 MB upload limit, supported formats, temporary processing, C2PA provenance, and PDF/DOCX cleaning behavior.",
  },
  {
    href: "/contact",
    label: "Contact",
    kicker: "Support & Reporting",
    title: "Contact Metadata Cleaner",
    description:
      "Current support channel status, helpful diagnostic checks before reporting an issue, and disclosure updates.",
  },
  {
    href: "/privacy",
    label: "Privacy Policy",
    kicker: "Data & File Handling",
    title: "Privacy Policy",
    description:
      "Exact disclosure of browser file staging, temporary server processing, 10-minute cleaned download retention, logging, and cookies.",
  },
  {
    href: "/terms",
    label: "Terms of Service",
    kicker: "Usage Terms",
    title: "Terms of Service",
    description:
      "Terms governing lawful use, 10 MB upload limits, rate limiting, signature invalidation awareness, and service availability.",
  },
  {
    href: "/disclaimer",
    label: "Disclaimer",
    kicker: "Scope & Limitations",
    title: "Disclaimer",
    description:
      "Technical limitations, read-only TIFF/HEIC boundaries, and advisory nature of metadata and forensic outputs.",
  },
] as const;

export function getContentRouteMeta(pathname: string): ContentRouteMeta | null {
  return (
    CONTENT_ROUTES.find(
      (route) =>
        pathname === route.href || pathname.startsWith(`${route.href}/`)
    ) ?? null
  );
}

export const PRIVACY_SECTIONS: readonly ContentSection[] = [
  {
    id: "overview",
    title: "1. Scope",
    paragraphs: [
      "This Privacy Policy describes how Metadata Cleaner handles uploaded files, metadata extracted from those files, diagnostic telemetry, and browser data when you use our web application.",
      "Because the service is designed for inspecting and cleaning files rather than user accounts, we do not offer user registration, login profiles, or persistent personal libraries.",
    ],
  },
  {
    id: "browser-staging",
    title: "2. Browser Staging Before Processing",
    paragraphs: [
      "When you select or drop a file inside the dropzone, the file is held temporarily in browser memory inside your active session so you can preview supported images (JPEG, PNG, WebP) and switch across workspace tools without re-selecting it.",
      "No file bytes are uploaded to our backend servers until you actively trigger an analysis, clean, compare, provenance, forensics, or report export action.",
    ],
  },
  {
    id: "server-processing",
    title: "3. Transient Server-Side File Processing",
    paragraphs: [
      "Metadata Cleaner does not execute deep extraction, image re-encoding, or document reconstruction exclusively inside your browser. When you submit a tool request, the selected file (up to 10 MB per upload) is sent over HTTP(S) to our processing backend.",
    ],
    bullets: [
      "PDF and DOCX inspection, cleaning, comparison, and structural checks parse uploaded bytes in memory without executing embedded scripts or macros.",
      "Image metadata tools (ExifTool) and provenance checks isolate payloads into short-lived temporary directories or files that are deleted immediately once processing finishes.",
      "C2PA Content Credentials verification operates strictly offline; remote manifest fetching and network OCSP certificate checks remain disabled.",
    ],
    callout: {
      title: "Important processing distinction",
      body: "While we avoid persistent storage and delete temporary processing files right after completion, uploaded payloads briefly traverse server memory and (for image/provenance tools) short-lived isolated temporary storage during processing.",
    },
  },
  {
    id: "download-retention",
    title: "4. Temporary Storage of Cleaned Downloads",
    paragraphs: [
      "When you clean an image, PDF, or DOCX file, the sanitized output is held in a bounded, process-local in-memory download store under a random opaque token so you can download it or inspect/compare it immediately.",
      "No permanent database or file archive is maintained. Each downloadable output expires automatically after 10 minutes (600 seconds) and may be evicted earlier if the store reaches its bounded capacity (32 items or 128 MB total across active entries).",
    ],
  },
  {
    id: "logs-and-telemetry",
    title: "5. Request Logs & Diagnostics",
    paragraphs: [
      "Our backend records structured operational logs to maintain availability, protect against abuse via rate limiting, and diagnose unexpected errors.",
    ],
    bullets: [
      "Recorded HTTP log fields are limited to timestamp, log level, request ID (X-Request-ID), HTTP method, route path, response status code, and processing duration.",
      "Filesystem paths are redacted from error messages, and raw file contents or extracted metadata payloads are not written into permanent request logs.",
    ],
  },
  {
    id: "cookies-analytics",
    title: "6. Cookies, Browser Storage & Third-Party Services",
    paragraphs: [
      "The current Metadata Cleaner frontend uses bundled self-hosted fonts and does not set tracking cookies or run third-party analytics scripts.",
      "Uploaded files and extracted metadata are never saved to localStorage or sessionStorage. Only your interface appearance preference (light or dark theme under the key \"mrl-theme\") is persisted locally in localStorage across navigation and browser restarts.",
      "If analytics tools or third-party advertising networks (such as cookies used by ad partners) are introduced in a future release, this Privacy Policy will be updated before those technologies are activated.",
    ],
  },
  {
    id: "policy-updates",
    title: "7. Policy Updates",
    paragraphs: [
      "We may update this notice when platform capabilities, infrastructure, or disclosure requirements change. Any update takes effect upon publication on this page.",
    ],
  },
] as const;

export const TERMS_SECTIONS: readonly ContentSection[] = [
  {
    id: "acceptance",
    title: "1. Acceptance of Terms",
    paragraphs: [
      "By accessing or using Metadata Cleaner, you agree to follow these Terms of Service. If you do not agree with these terms, do not upload files or use the tools provided on this website.",
    ],
  },
  {
    id: "lawful-use",
    title: "2. Lawful & Authorized Use",
    paragraphs: [
      "You represent and confirm that you own or have legal permission to inspect, process, clean, or verify every file you submit to Metadata Cleaner.",
      "You must not upload malicious payloads intended to exploit server parsers, disrupt service availability, bypass upload size limits, or violate applicable law.",
    ],
  },
  {
    id: "service-limits",
    title: "3. Upload Limits & Fair-Use Controls",
    paragraphs: [
      "To keep processing predictable for all visitors, Metadata Cleaner enforces technical limits across all tools:",
    ],
    bullets: [
      "Maximum upload size is capped at 10 MB per file across supported image, PDF, and DOCX routes.",
      "Requests are protected by rate limits (currently 120 requests per 60-second window per worker) and concurrency caps.",
      "Cleaned output files expire automatically from temporary server memory after 10 minutes; you are responsible for downloading cleaned files before expiration.",
    ],
  },
  {
    id: "format-and-signature-impact",
    title: "4. Format Capabilities & Digital Signature Impact",
    paragraphs: [
      "Full inspection and cleaning workflows apply to JPEG, PNG, WebP, PDF, and DOCX files. TIFF and HEIC/HEIF uploads are restricted to limited read-only structural forensics and do not produce cleaned output files.",
      "Cleaning metadata from digitally signed PDF or DOCX documents alters file structure and invalidates cryptographic signatures or seal bindings. Where detected, Metadata Cleaner prompts for explicit acknowledgment before proceeding.",
    ],
  },
  {
    id: "availability-warranty",
    title: "5. Service Availability & No Warranty",
    paragraphs: [
      "Metadata Cleaner is provided on an 'as-is' and 'as-available' basis without warranties of uninterrupted uptime or fitness for a particular regulatory or legal purpose.",
      "While every cleaning request runs an automated post-clean re-inspection check, you remain responsible for reviewing results (using Metadata Inspector or File Comparison) before publishing or distributing files.",
    ],
  },
  {
    id: "terms-updates",
    title: "6. Changes to Terms",
    paragraphs: [
      "We may revise these terms at any time by updating this page; continued use after changes take effect constitutes acceptance of the updated terms.",
    ],
  },
] as const;

export const DISCLAIMER_SECTIONS: readonly ContentSection[] = [
  {
    id: "general-scope",
    title: "1. Informational & Diagnostic Tooling Only",
    paragraphs: [
      "Metadata Cleaner provides technical metadata inspection, sanitization, container forensics, comparison, and C2PA provenance inspection outputs for informational and privacy-preparation purposes.",
      "Results, severity badges, and audit reports do not constitute legal advice, forensic certification, chain-of-custody proof, or judicial evidence authentication.",
    ],
  },
  {
    id: "no-absolute-guarantee",
    title: "2. Metadata Removal Boundaries",
    paragraphs: [
      "Visual pixels, rendered document text, comments intentionally preserved via user options, embedded watermarks baked directly into pixels, and undocumented proprietary data blocks may remain after metadata stripping.",
      "Always review the post-clean verification summary and run a side-by-side comparison before sharing sensitive materials publicly.",
    ],
    callout: {
      title: "Why we emphasize verification",
      body: "Different file formats embed attributes in different layers. Automated re-inspection flags retained identifying or technical tags transparently instead of claiming blanket erasure.",
    },
  },
  {
    id: "format-limitations",
    title: "3. Supported vs. Limited Formats",
    paragraphs: [
      "Capabilities differ materially by format container:",
    ],
    bullets: [
      "JPEG, PNG, and WebP support full browser preview, metadata inspection, pixel-normalized cleaning, comparison, forensics, provenance, and reporting.",
      "PDF and DOCX support metadata inspection, sanitization, comparison, structural forensics, and reporting (C2PA provenance applies to supported images only).",
      "TIFF and HEIC/HEIF are limited strictly to read-only header and structural signature checks in Digital Forensics; full metadata editing and cleaning are not available for those formats.",
    ],
  },
  {
    id: "provenance-and-forensics",
    title: "4. Content Credentials & Forensic Interpretation",
    paragraphs: [
      "AI & Provenance inspects C2PA manifests completely offline using bundled verification logic and without external manifest lookups. The absence of Content Credentials does not prove whether an image was captured by a camera or generated by software.",
      "Likewise, Digital Forensics highlights structural indicators such as trailing bytes or header mismatches to help you investigate a file, not as definitive proof of tampering.",
    ],
  },
  {
    id: "limitation-of-liability",
    title: "5. Limitation of Responsibility",
    paragraphs: [
      "You assume responsibility for retaining backups of original files prior to processing, verifying cleaned downloads before expiration, and ensuring your workflow meets your own security, compliance, or editorial standards.",
    ],
  },
] as const;

export const ABOUT_SECTIONS: readonly ContentSection[] = [
  {
    id: "what-we-built",
    title: "1. What Metadata Cleaner Does",
    paragraphs: [
      "Images and office documents quietly accumulate identifying details as they move across cameras, phones, scanners, and editing software: GPS coordinates, device serial strings, author names, revision IDs, and software trails.",
      "Metadata Cleaner brings inspection, metadata removal, side-by-side verification, container forensics, C2PA Content Credentials inspection, and structured reporting into one coherent web workspace.",
    ],
  },
  {
    id: "design-philosophy",
    title: "2. Inspect, Clean, and Verify Without Guesswork",
    paragraphs: [
      "Many single-purpose strippers erase tags silently and return a file with no explanation of what changed. Metadata Cleaner treats sanitization as a verifiable three-part loop:",
    ],
    bullets: [
      "Inspect first: read raw tags, GPS coordinates, and document properties read-only before deciding what needs removal.",
      "Clean transparently: generate a separate sanitized output copy (preserving ICC color profiles or optional PDF/DOCX elements when requested) and re-inspect it automatically.",
      "Verify afterward: confirm identifying tags dropped to zero and inspect SHA-256 and field diffs side by side in File Comparison or export a PDF/JSON/CSV report.",
    ],
  },
  {
    id: "honest-handling",
    title: "3. Honest Architecture & Clear Boundaries",
    paragraphs: [
      "We do not claim that server-side ExifTool extraction, PDF/DOCX reconstruction, or C2PA signature checks happen invisibly in offline browser JS. Instead, uploaded payloads (capped at 10 MB) flow through transient, isolated server processing without permanent archives, and cleaned downloads expire automatically after 10 minutes.",
      "Where format support is partial (such as TIFF and HEIC/HEIF being limited to read-only structural forensics), the interface states that limit plainly instead of overclaiming.",
    ],
  },
] as const;

export const FAQ_ITEMS: readonly FaqItem[] = [
  {
    id: "file-size-limit",
    category: "General",
    question: "What is the maximum file size I can upload?",
    answer:
      "Every route in Metadata Cleaner enforces a 10 MB maximum file size per uploaded file (both in File Comparison slots and single-file tools). Oversized or empty files are rejected immediately before backend processing runs.",
  },
  {
    id: "formats-supported",
    category: "Formats & Cleaning",
    question: "Which file formats are fully supported vs. limited?",
    answer:
      "JPEG, PNG, and WebP images support every workflow (Inspector, Cleaner, Compare, Digital Forensics, AI & Provenance, and Reports). PDF and DOCX documents support Inspector, Cleaner, Compare, Digital Forensics, and Reports. TIFF and HEIC/HEIF files are limited strictly to read-only structural forensics (header and container checks) and cannot be cleaned or previewed inline.",
  },
  {
    id: "files-leave-browser",
    category: "Privacy & Storage",
    question: "Do my files leave the browser when I run a tool?",
    answer:
      "Selecting a file only stages it in browser memory so you can preview it or switch tabs. As soon as you start inspection, cleaning, comparison, forensics, provenance, or report export, the file is sent over HTTP(S) to our processing backend. PDF and DOCX parsing run in memory; image metadata and C2PA tools use isolated short-lived temp files deleted immediately after the request finishes.",
  },
  {
    id: "file-retention",
    category: "Privacy & Storage",
    question: "How long are uploaded files or cleaned downloads kept?",
    answer:
      "Original uploads are never stored in a permanent database or file archive, and temporary processing files are deleted as soon as the request completes. Cleaned files waiting to be downloaded are kept strictly in bounded server RAM for up to 10 minutes (or until evicted by the 32-item / 128 MB memory limit).",
  },
  {
    id: "tracking-cookies",
    category: "Privacy & Storage",
    question: "Does Metadata Cleaner use analytics scripts or tracking cookies?",
    answer:
      "No. At present, the frontend uses bundled self-hosted fonts and sets no analytics scripts, tracking cookies, or browser localStorage/sessionStorage entries. If analytics or advertising services are added in the future, the Privacy Policy will be updated accordingly.",
  },
  {
    id: "original-modified",
    category: "Formats & Cleaning",
    question: "Does Metadata Cleaner overwrite my original file?",
    answer:
      "No. Browser security prevents web applications from overwriting local files on disk, and cleaning always generates a separate sanitized copy (for example, filename_cleaned.jpg, .pdf, or .docx) that you inspect or download explicitly.",
  },
  {
    id: "icc-profile-option",
    category: "Formats & Cleaning",
    question: "Why does image cleaning preserve ICC color profiles by default?",
    answer:
      "ICC color profiles describe color spaces (such as Display P3 or Adobe RGB) so colors render consistently across monitors and browsers, rather than acting as personal user identifiers. You can uncheck 'Preserve ICC color profile' in Metadata Cleaner if you want ICC blocks stripped too.",
  },
  {
    id: "pdf-docx-signatures",
    category: "Formats & Cleaning",
    question: "What happens when cleaning a digitally signed PDF or DOCX document?",
    answer:
      "Stripping metadata streams or rebuilding OOXML package parts changes underlying bytes and XML structure, which invalidates cryptographic document signatures. Metadata Cleaner detects signature risks and requires explicit acknowledgment before cleaning signed PDF or DOCX files.",
  },
  {
    id: "c2pa-offline",
    category: "Forensics & C2PA",
    question: "How does AI & Provenance verify C2PA Content Credentials?",
    answer:
      "AI & Provenance inspects embedded C2PA manifests inside supported image uploads completely offline, checking claim signatures and asset hashes without contacting remote manifest repositories or network OCSP servers. If no C2PA manifest is embedded, it reports that clearly rather than guessing image origin.",
  },
  {
    id: "compare-after-clean",
    category: "General",
    question: "How can I prove metadata was actually removed before sharing a file?",
    answer:
      "Right inside Metadata Cleaner results, click 'Compare Original vs Cleaned' (or open the cleaned file in Inspector) to view SHA-256 hash differences and a tag-by-tag diff showing removed identifying fields. You can also generate a downloadable PDF, JSON, or CSV audit report under Reports.",
  },
] as const;

export const TOOLS_DETAIL_LIST = [
  {
    id: "inspector",
    title: "Metadata Inspector",
    href: "/inspector",
    kicker: "Read-Only Audit",
    formats: ["JPEG", "PNG", "WebP", "PDF", "DOCX"],
    summary:
      "Reads EXIF, GPS, IPTC, XMP, PDF catalog/DocInfo fields, and Word Core/App/Custom properties without altering your staged file.",
    outputs: [
      "Grouped category cards with Found / Not Present / Unreadable clarity",
      "Searchable raw tags table with pagination and JSON export",
      "Direct handoff to Metadata Cleaner for images, PDFs, and DOCX files",
    ],
  },
  {
    id: "cleaner",
    title: "Metadata Cleaner",
    href: "/cleaner",
    kicker: "Sanitization & Re-Verification",
    formats: ["JPEG", "PNG", "WebP", "PDF", "DOCX"],
    summary:
      "Produces a separate cleaned copy removing identifying camera, location, author, and revision properties, then runs automated post-clean verification.",
    outputs: [
      "Configurable image ICC retention, PDF attachment stripping, and DOCX part cleanup",
      "Before vs. after tag count comparison and downloadable cleaned copy (10-min TTL)",
      "One-click launch into File Comparison or Metadata Inspector on the output",
    ],
  },
  {
    id: "compare",
    title: "File Comparison",
    href: "/compare",
    kicker: "Before & After Diff",
    formats: ["JPEG", "PNG", "WebP", "PDF", "DOCX"],
    summary:
      "Compares two images, two PDFs, or two DOCX documents side by side for SHA-256 digests, container differences, and tag-by-tag removals.",
    outputs: [
      "Independent validation of File A vs. File B with type-mismatch guards",
      "Filterable diff entries (Removed, Added, Changed, Identical)",
      "Exportable JSON comparison summary",
    ],
  },
  {
    id: "forensics",
    title: "Digital Forensics",
    href: "/forensics",
    kicker: "Container & Byte Checks",
    formats: ["JPEG", "PNG", "WebP", "PDF", "DOCX", "TIFF · HEIC (Read-only)"],
    summary:
      "Examines file magic bytes, segment/chunk CRC integrity, trailing bytes after EOF markers, PDF xref/incremental indicators, and DOCX active-content flags.",
    outputs: [
      "Header signature vs. declared format checks (including limited read-only TIFF & HEIC/HEIF headers)",
      "Severity and certainty tagged structural findings without executing scripts",
      "Cross-field metadata anomaly indicators",
    ],
  },
  {
    id: "provenance",
    title: "AI & Provenance",
    href: "/provenance",
    kicker: "C2PA Verification (Images Only)",
    formats: ["JPEG", "PNG", "WebP", "TIFF · HEIC (C2PA check if present)"],
    summary:
      "Inspects embedded C2PA Content Credentials offline in supported image files, separating cryptographic signature integrity from certificate trust evaluation.",
    outputs: [
      "Manifest signature and asset hash status",
      "Offline certificate trust evaluation",
      "Declared actions, software assertions, and source ingredients",
    ],
  },
  {
    id: "reports",
    title: "Audit Reports",
    href: "/reports",
    kicker: "PDF · JSON · CSV Exports",
    formats: ["Image Session", "PDF Session", "DOCX Session"],
    summary:
      "Compiles completed inspection, cleaning, comparison, forensics, and provenance results from your current session into structured PDF, CSV, or JSON audit exports.",
    outputs: [
      "Live client-side report preview before downloading",
      "Domain-isolated Image, PDF, and DOCX report builders",
      "Combined multi-module or single-module report packages",
    ],
  },
] as const;
