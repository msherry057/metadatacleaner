import type { Metadata } from "next";
import { LegalDocumentLayout } from "@/components/content/legal-document-layout";
import { TERMS_SECTIONS } from "@/lib/site-pages";

export const metadata: Metadata = {
  title: "Terms of Service",
  description:
    "Terms governing use of Metadata Cleaner tools, digital signature invalidation disclosures, and service availability.",
};

export default function TermsPage() {
  return (
    <LegalDocumentLayout
      kicker="Usage Terms"
      title="Terms of Service"
      description="Conditions for using Metadata Cleaner inspection, cleaning, comparison, forensic, provenance, and reporting tools."
      sections={TERMS_SECTIONS}
      factsTitle="Terms Summary"
      facts={[
        { label: "Rate Limit", value: "120 req / 60s" },
        { label: "Download Window", value: "10 minutes" },
        { label: "Signed Docs", value: "Consent required" },
      ]}
    />
  );
}
