import type { Metadata } from "next";
import { ImageCompareView } from "@/components/compare/image-compare-view";

export const metadata: Metadata = {
  title: "File Comparison",
};

export default function ComparePage() {
  return <ImageCompareView />;
}
