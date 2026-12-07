import type { Metadata } from "next";
import { LegalDocumentLayout } from "@/components/content/legal-document-layout";
import { PRIVACY_SECTIONS } from "@/lib/site-pages";

export const metadata: Metadata = {
  title: "Privacy Policy",
  description:
    "How Metadata Cleaner handles browser staging, transient HTTP(S) processing, 10-minute ephemeral download storage, logging, and cookies.",
};

export default function PrivacyPolicyPage() {
  return (
    <LegalDocumentLayout
      kicker="Privacy & Handling"
      title="Privacy Policy"
      description="Transparent explanation of what happens in browser memory, during transient backend processing, and in short-lived download storage."
      sections={PRIVACY_SECTIONS}
      factsTitle="Verified Handling Facts"
      facts={[
        { label: "Download Expiry", value: "10 minutes (RAM)" },
        { label: "Permanent Archive", value: "None" },
        { label: "Tracking Cookies", value: "None currently used" },
      ]}
    />
  );
}
