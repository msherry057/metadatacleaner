import type { Metadata } from "next";
import { ImageProvenanceView } from "@/components/provenance/image-provenance-view";

export const metadata: Metadata = {
  title: "AI & Provenance",
};

export default function ProvenancePage() {
  return <ImageProvenanceView />;
}
