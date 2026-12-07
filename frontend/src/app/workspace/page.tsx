import type { Metadata } from "next";
import { WorkspaceHubView } from "@/components/workspace/workspace-hub-view";

export const metadata: Metadata = {
  title: "Workspace",
  description:
    "Stage a supported image or document in browser memory and run Metadata Cleaner inspection, sanitization, comparison, forensics, or report exports.",
};

export default function WorkspacePage() {
  return <WorkspaceHubView />;
}
