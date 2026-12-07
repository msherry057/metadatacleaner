import type { Metadata } from "next";
import { ImageForensicsView } from "@/components/forensics/image-forensics-view";

export const metadata: Metadata = {
  title: "Digital Forensics",
};

export default function ForensicsPage() {
  return <ImageForensicsView />;
}
