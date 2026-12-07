import { Loader2 } from "lucide-react";

export function Spinner({
  className = "h-4 w-4",
}: {
  className?: string;
}) {
  return (
    <Loader2
      strokeWidth={1.5}
      aria-hidden="true"
      className={`animate-spin ${className}`}
    />
  );
}
