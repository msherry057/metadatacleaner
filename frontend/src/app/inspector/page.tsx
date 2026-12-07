import type { Metadata } from "next";
import { ImageInspectorView } from "@/components/inspector/image-inspector-view";

export const metadata: Metadata = {
  title: "Metadata Inspector",
};

export default function InspectorPage() {
  return <ImageInspectorView />;
}
