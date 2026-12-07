import type { Metadata } from "next";
import Link from "next/link";
import { ContentPageHeader } from "@/components/content/content-page-header";
import { ToolsOverviewView } from "@/components/content/tools-overview-view";

export const metadata: Metadata = {
  title: "Tools Overview",
  description:
    "Explore Metadata Cleaner tools: Metadata Inspector, Metadata Cleaner, File Comparison, Digital Forensics, AI & Provenance, and Audit Reports.",
};

export default function ToolsOverviewPage() {
  return (
    <div className="mrl-animate-enter space-y-8">
      <ContentPageHeader
        kicker="Capabilities & Workflows"
        title="Tools Overview"
        description="Inspect hidden tags read-only, sanitize files into clean copies, compare original vs. cleaned outputs, check container integrity, inspect offline C2PA credentials, and export reports."
        actions={
          <Link href="/workspace" className="mrl-btn-primary">
            Stage a File
          </Link>
        }
      />

      <ToolsOverviewView />
    </div>
  );
}
