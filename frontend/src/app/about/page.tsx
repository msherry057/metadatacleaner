import type { Metadata } from "next";
import { LegalDocumentLayout } from "@/components/content/legal-document-layout";
import { ABOUT_SECTIONS } from "@/lib/site-pages";

export const metadata: Metadata = {
  title: "About",
  description:
    "About Metadata Cleaner: why inspect-first metadata sanitization matters, transparent format boundaries, and transient server handling.",
};

export default function AboutPage() {
  return (
    <LegalDocumentLayout
      kicker="About Metadata Cleaner"
      title="Built for verifiable metadata cleanup."
      description="Metadata Cleaner combines read-only inspection, format-aware sanitization, and verification tools so you can check what a file carries before sharing it."
      sections={ABOUT_SECTIONS}
      factsTitle="Platform Profile"
      facts={[
        { label: "Product", value: "Metadata Cleaner" },
        { label: "Full Workflows", value: "JPEG, PNG, WebP, PDF, DOCX" },
        { label: "Limited Checks", value: "TIFF & HEIC (Read-only)" },
      ]}
      relatedLinks={[
        { label: "Tools Overview", href: "/tools" },
        { label: "FAQ", href: "/faq" },
        { label: "Privacy Policy", href: "/privacy" },
        { label: "Contact", href: "/contact" },
      ]}
    />
  );
}
