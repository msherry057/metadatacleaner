import type { Metadata } from "next";
import { ContentPageHeader } from "@/components/content/content-page-header";
import { FaqExplorer } from "@/components/content/faq-explorer";

export const metadata: Metadata = {
  title: "Frequently Asked Questions",
  description:
    "Answers about Metadata Cleaner upload limits (10 MB), supported formats vs. limited TIFF/HEIC checks, file processing, 10-minute downloads, and offline C2PA verification.",
};

export default function FaqPage() {
  return (
    <div className="mrl-animate-enter space-y-8">
      <ContentPageHeader
        kicker="Questions & Answers"
        title="Frequently Asked Questions"
        description="Straightforward answers on how Metadata Cleaner handles uploaded files, supported containers, signature behavior, and temporary download expiry."
        metaChip="Updated Coverage"
      />

      <FaqExplorer />
    </div>
  );
}
