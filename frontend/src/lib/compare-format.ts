import { formatFileSize } from "./file-utils";
import { serializeRawValue } from "./metadata-format";
import type {
  IccComparisonStatus,
  ImageCompareResponse,
  MetadataDiffEntry,
  MetadataDiffGroups,
  TagChangeType,
  TagClassification,
  TechnicalDiffStatus,
} from "./compare-types";

export type DiffChangeFilter =
  | "all"
  | "differences"
  | "added"
  | "removed"
  | "changed"
  | "identical";

export type DiffClassificationFilter = "all" | TagClassification;

export function buildCompareFormData(fileA: File, fileB: File): FormData {
  const formData = new FormData();
  formData.append("file_a", fileA);
  formData.append("file_b", fileB);
  return formData;
}

export function getCompareErrorSlotLabel(
  details?: Record<string, unknown>
): "File A" | "File B" | null {
  const field = details?.field;
  if (field === "file_a") {
    return "File A";
  }
  if (field === "file_b") {
    return "File B";
  }
  return null;
}

export function getComparisonVerdictPresentation(result: ImageCompareResponse): {
  label: string;
  variant: "connected" | "available" | "checking";
  description: string;
} {
  if (result.verdict === "binary_identical") {
    return {
      label: "Binary Identical",
      variant: "connected",
      description:
        "File A and File B are byte-for-byte identical and share the exact same SHA-256 digest.",
    };
  }

  if (result.verdict === "different_files_same_format_and_dimensions") {
    return {
      label: "Different Bytes · Matching Format & Dimensions",
      variant: "available",
      description:
        "File A and File B are distinct binary files with the same image format and pixel dimensions. Matching dimensions or metadata does not prove pixel-by-pixel equivalence.",
    };
  }

  return {
    label: "Different Format or Dimensions",
    variant: "checking",
    description:
      "File A and File B differ in image format, dimensions, or container structure as well as binary digest.",
  };
}

export function getIccComparisonPresentation(status: IccComparisonStatus): {
  label: string;
  variant: "connected" | "available" | "checking" | "planned";
} {
  switch (status) {
    case "both_present_identical":
      return { label: "Preserved / Identical", variant: "connected" };
    case "both_present_different":
      return { label: "Changed Profile", variant: "checking" };
    case "removed_in_b":
      return { label: "Removed in File B", variant: "checking" };
    case "added_in_b":
      return { label: "Added in File B", variant: "available" };
    case "not_present":
      return { label: "Not Present", variant: "planned" };
  }
}

export function getTechnicalStatusPresentation(status: TechnicalDiffStatus): {
  label: string;
  variant: "connected" | "checking" | "available" | "planned";
} {
  switch (status) {
    case "same":
      return { label: "Match", variant: "connected" };
    case "changed":
      return { label: "Changed", variant: "checking" };
    case "only_in_a":
      return { label: "Only in File A", variant: "checking" };
    case "only_in_b":
      return { label: "Only in File B", variant: "available" };
    case "not_present":
      return { label: "Not Present", variant: "planned" };
  }
}

export function getTagChangePresentation(changeType: TagChangeType): {
  label: string;
  chipClass: string;
} {
  switch (changeType) {
    case "removed":
      return {
        label: "Removed",
        chipClass: "border-[var(--mrl-solid-bg)] bg-[var(--mrl-solid-bg)] text-[var(--mrl-solid-text)]",
      };
    case "added":
      return {
        label: "Added",
        chipClass: "border-[var(--mrl-accent)] bg-[var(--mrl-accent-soft)] text-[var(--mrl-accent)]",
      };
    case "changed":
      return {
        label: "Changed",
        chipClass: "border-[var(--mrl-accent-fill)] bg-[var(--mrl-accent-fill)] text-[var(--mrl-accent-ink)]",
      };
    case "identical":
      return {
        label: "Identical",
        chipClass: "border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)] text-[var(--mrl-ink-secondary)]",
      };
  }
}

export function formatCompareByteDelta(deltaBytes: number): string {
  if (deltaBytes === 0) {
    return "0 B (no size change)";
  }
  const absFormatted = formatFileSize(Math.abs(deltaBytes));
  return deltaBytes < 0 ? `-${absFormatted} smaller` : `+${absFormatted} larger`;
}

export function flattenDiffEntries(
  diff: MetadataDiffGroups
): MetadataDiffEntry[] {
  return [...diff.removed, ...diff.added, ...diff.changed, ...diff.identical];
}

export function collectDiffGroups(diff: MetadataDiffGroups): string[] {
  const groups = new Set<string>();
  for (const entry of flattenDiffEntries(diff)) {
    groups.add(entry.group);
  }
  return Array.from(groups).sort((a, b) => a.localeCompare(b));
}

export function filterDiffEntries(
  diff: MetadataDiffGroups,
  options: {
    changeFilter: DiffChangeFilter;
    classificationFilter: DiffClassificationFilter;
    groupFilter: string;
    searchQuery: string;
  }
): MetadataDiffEntry[] {
  const { changeFilter, classificationFilter, groupFilter, searchQuery } =
    options;

  let pool: MetadataDiffEntry[];
  switch (changeFilter) {
    case "added":
      pool = diff.added;
      break;
    case "removed":
      pool = diff.removed;
      break;
    case "changed":
      pool = diff.changed;
      break;
    case "identical":
      pool = diff.identical;
      break;
    case "differences":
      pool = [...diff.removed, ...diff.added, ...diff.changed];
      break;
    case "all":
      pool = flattenDiffEntries(diff);
      break;
  }

  const normalizedQuery = searchQuery.trim().toLowerCase();

  return pool.filter((entry) => {
    if (
      classificationFilter !== "all" &&
      entry.classification !== classificationFilter
    ) {
      return false;
    }

    if (groupFilter !== "ALL" && entry.group !== groupFilter) {
      return false;
    }

    if (!normalizedQuery) {
      return true;
    }

    const valA =
      entry.value_a === null || entry.value_a === undefined
        ? ""
        : serializeRawValue(entry.value_a).toLowerCase();
    const valB =
      entry.value_b === null || entry.value_b === undefined
        ? ""
        : serializeRawValue(entry.value_b).toLowerCase();

    return (
      entry.qualified_name.toLowerCase().includes(normalizedQuery) ||
      entry.group.toLowerCase().includes(normalizedQuery) ||
      entry.name.toLowerCase().includes(normalizedQuery) ||
      valA.includes(normalizedQuery) ||
      valB.includes(normalizedQuery)
    );
  });
}

export function buildComparisonExportFilename(
  filenameA: string,
  filenameB: string
): string {
  const cleanPart = (raw: string) =>
    (raw.replace(/\.[^.]+$/, "") || "image")
      .replace(/[^a-zA-Z0-9._-]+/g, "_")
      .slice(0, 32);

  return `${cleanPart(filenameA)}_vs_${cleanPart(filenameB)}_comparison.json`;
}
