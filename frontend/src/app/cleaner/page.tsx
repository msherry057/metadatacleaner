import type { Metadata } from "next";
import { ImageCleanerView } from "@/components/cleaner/image-cleaner-view";

export const metadata: Metadata = {
  title: "Metadata Cleaner",
};

export default function CleanerPage() {
  return <ImageCleanerView />;
}
