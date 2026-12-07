import type { Metadata } from "next";
import { EditorialHome } from "@/components/home/editorial-home";

export const metadata: Metadata = {
  title: {
    absolute: "Metadata Cleaner | Inspect, Clean & Verify File Metadata",
  },
  description:
    "Inspect embedded EXIF, document, and provenance metadata, then generate verified clean copies before sharing files.",
};

export default function HomePage() {
  return <EditorialHome />;
}
