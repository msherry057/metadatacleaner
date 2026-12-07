import type { Metadata } from "next";
import { LegalDocumentLayout } from "@/components/content/legal-document-layout";
import { DISCLAIMER_SECTIONS } from "@/lib/site-pages";

export const metadata: Metadata = {
  title: "Disclaimer",
  description:
    "Technical limitations, read-only TIFF/HEIC boundaries, and advisory scope of Metadata Cleaner metadata, forensics, and C2PA outputs.",
};

export default function DisclaimerPage() {
  return (
    <LegalDocumentLayout
      kicker="Scope & Limitations"
      title="Disclaimer"
      description="Important boundaries regarding metadata stripping completeness, read-only TIFF/HEIC checks, offline C2PA verification, and forensic diagnostics."
      metaChip="Diagnostic Tooling Only"
      sections={DISCLAIMER_SECTIONS}
      factsTitle="Technical Boundaries"
      facts={[
        { label: "Full Workflows", value: "JPEG, PNG, WebP, PDF, DOCX" },
        { label: "TIFF / HEIC", value: "Read-only forensics only" },
        { label: "C2PA Scope", value: "Images only (offline)" },
        { label: "Legal Advice", value: "Not provided" },
      ]}
    />
  );
}
