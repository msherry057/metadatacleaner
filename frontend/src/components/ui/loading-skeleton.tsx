"use client";

export type LoadingSkeletonVariant =
  | "inspector"
  | "cleaner"
  | "compare"
  | "forensics"
  | "provenance"
  | "reports"
  | "generic";

function SkeletonBar({ className = "h-4 w-full" }: { className?: string }) {
  return <div aria-hidden="true" className={`mrl-skeleton rounded-sm ${className}`} />;
}

export function LoadingSkeleton({
  variant = "generic",
  className = "",
}: {
  variant?: LoadingSkeletonVariant;
  className?: string;
}) {
  if (variant === "compare") {
    return (
      <div
        aria-hidden="true"
        className={`grid gap-4 sm:grid-cols-2 ${className}`}
      >
        {[0, 1].map((col) => (
          <div key={col} className="mrl-panel space-y-3 p-4">
            <SkeletonBar className="h-3 w-28" />
            <SkeletonBar className="h-5 w-3/4" />
            <div className="space-y-2 pt-2">
              <SkeletonBar className="h-3.5 w-full" />
              <SkeletonBar className="h-3.5 w-5/6" />
              <SkeletonBar className="h-3.5 w-2/3" />
            </div>
          </div>
        ))}
      </div>
    );
  }

  if (variant === "cleaner") {
    return (
      <div aria-hidden="true" className={`mrl-panel space-y-4 p-5 ${className}`}>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <SkeletonBar className="h-5 w-48" />
          <SkeletonBar className="h-6 w-24 rounded-full" />
        </div>
        <div className="grid gap-3 sm:grid-cols-3">
          <SkeletonBar className="h-16 w-full" />
          <SkeletonBar className="h-16 w-full" />
          <SkeletonBar className="h-16 w-full" />
        </div>
        <SkeletonBar className="h-10 w-44" />
      </div>
    );
  }

  if (variant === "forensics" || variant === "provenance") {
    return (
      <div aria-hidden="true" className={`space-y-3 ${className}`}>
        <div className="grid gap-3 sm:grid-cols-3">
          <SkeletonBar className="h-20 w-full" />
          <SkeletonBar className="h-20 w-full" />
          <SkeletonBar className="h-20 w-full" />
        </div>
        <div className="mrl-panel space-y-2.5 p-4">
          <SkeletonBar className="h-4 w-40" />
          <SkeletonBar className="h-3.5 w-full" />
          <SkeletonBar className="h-3.5 w-11/12" />
          <SkeletonBar className="h-3.5 w-4/5" />
        </div>
      </div>
    );
  }

  if (variant === "reports") {
    return (
      <div aria-hidden="true" className={`mrl-panel space-y-3 p-5 ${className}`}>
        <div className="flex items-center justify-between gap-4">
          <SkeletonBar className="h-5 w-56" />
          <SkeletonBar className="h-8 w-32" />
        </div>
        <SkeletonBar className="h-3.5 w-full" />
        <SkeletonBar className="h-3.5 w-5/6" />
        <SkeletonBar className="h-28 w-full" />
      </div>
    );
  }

  return (
    <div aria-hidden="true" className={`space-y-3 ${className}`}>
      <div className="grid gap-3 sm:grid-cols-4">
        <SkeletonBar className="h-16 w-full" />
        <SkeletonBar className="h-16 w-full" />
        <SkeletonBar className="h-16 w-full" />
        <SkeletonBar className="h-16 w-full" />
      </div>
      <div className="mrl-panel space-y-2.5 p-4">
        <SkeletonBar className="h-4 w-44" />
        <SkeletonBar className="h-3.5 w-full" />
        <SkeletonBar className="h-3.5 w-5/6" />
        <SkeletonBar className="h-3.5 w-3/4" />
      </div>
    </div>
  );
}
