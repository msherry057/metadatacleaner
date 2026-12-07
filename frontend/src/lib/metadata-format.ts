import type {
  ImageInspectionResponse,
  RawMetadataTag,
  TagClassification,
} from "./inspect-types";

export interface ParsedBinaryInfo {
  isBinary: boolean;
  byteCount: number | null;
  summary: string;
  rawText: string;
}

const BINARY_DATA_PATTERN =
  /^\(Binary data\s+(\d+)\s+bytes(?:,\s*use\s+-b\s+option\s+to\s+extract)?\)$/i;

export function parseBinaryPayload(value: unknown): ParsedBinaryInfo | null {
  if (typeof value !== "string") {
    return null;
  }
  const trimmed = value.trim();
  const match = BINARY_DATA_PATTERN.exec(trimmed);
  if (!match) {
    return null;
  }

  const byteCount = Number.parseInt(match[1], 10);
  const formattedBytes = Number.isFinite(byteCount)
    ? byteCount.toLocaleString()
    : match[1];

  return {
    isBinary: true,
    byteCount: Number.isFinite(byteCount) ? byteCount : null,
    summary: `Binary payload (${formattedBytes} bytes, raw bytes not decoded)`,
    rawText: value,
  };
}

export function serializeRawValue(value: unknown): string {
  if (value === null || value === undefined) {
    return "-";
  }
  if (
    typeof value === "string" ||
    typeof value === "number" ||
    typeof value === "boolean"
  ) {
    return String(value);
  }
  if (Array.isArray(value)) {
    if (value.length === 0) {
      return "[]";
    }
    return value.map((item) => serializeRawValue(item)).join(", ");
  }
  try {
    return JSON.stringify(value, null, 2);
  } catch {
    return String(value);
  }
}

export function getTagValueSearchText(value: unknown): string {
  if (value === null) {
    return "null";
  }
  if (value === undefined) {
    return "";
  }
  if (Array.isArray(value) && value.length === 0) {
    return "[] empty";
  }
  return serializeRawValue(value).toLowerCase();
}

export function formatValuePreview(value: unknown, maxLength = 120): {
  preview: string;
  fullText: string;
  isExpandable: boolean;
  binaryInfo: ParsedBinaryInfo | null;
  itemCount: number | null;
  isEmptyArray: boolean;
} {
  const binaryInfo = parseBinaryPayload(value);
  if (binaryInfo) {
    return {
      preview: binaryInfo.summary,
      fullText: binaryInfo.rawText,
      isExpandable: false,
      binaryInfo,
      itemCount: null,
      isEmptyArray: false,
    };
  }

  if (Array.isArray(value)) {
    if (value.length === 0) {
      return {
        preview: "[] (empty list)",
        fullText: "[]",
        isExpandable: false,
        binaryInfo: null,
        itemCount: 0,
        isEmptyArray: true,
      };
    }

    const fullText = serializeRawValue(value);
    const isLong = value.length > 4 || fullText.length > maxLength;
    const preview = isLong
      ? `${value
          .slice(0, 3)
          .map((item) => serializeRawValue(item))
          .join(", ")} … (${value.length} items)`
      : fullText;

    return {
      preview,
      fullText,
      isExpandable: isLong,
      binaryInfo: null,
      itemCount: value.length,
      isEmptyArray: false,
    };
  }

  if (value !== null && typeof value === "object") {
    const fullText = serializeRawValue(value);
    const keys = Object.keys(value);
    const isLong = fullText.length > maxLength || keys.length > 3;
    const preview = isLong
      ? `Structured object (${keys.length} ${keys.length === 1 ? "field" : "fields"})`
      : fullText;

    return {
      preview,
      fullText,
      isExpandable: isLong,
      binaryInfo: null,
      itemCount: keys.length,
      isEmptyArray: false,
    };
  }

  const fullText = serializeRawValue(value);
  const hasNewlines = fullText.includes("\n");
  const isLong = fullText.length > maxLength || hasNewlines;
  const normalizedSingleLine = fullText.replace(/\s+/g, " ").trim();
  const preview = isLong
    ? `${normalizedSingleLine.slice(0, maxLength)}… (${fullText.length.toLocaleString()} chars)`
    : fullText;

  return {
    preview,
    fullText,
    isExpandable: isLong,
    binaryInfo: null,
    itemCount: null,
    isEmptyArray: false,
  };
}

export function formatDmsCoordinate(
  value: number,
  isLatitude: boolean
): string {
  const hemisphere = isLatitude
    ? value >= 0
      ? "N"
      : "S"
    : value >= 0
      ? "E"
      : "W";
  const absVal = Math.abs(value);
  let deg = Math.floor(absVal);
  const remMin = (absVal - deg) * 60;
  let mins = Math.floor(remMin);
  let secs = Math.round((remMin - mins) * 60 * 100) / 100;
  if (secs >= 60) {
    secs -= 60;
    mins += 1;
  }
  if (mins >= 60) {
    mins -= 60;
    deg += 1;
  }
  const minsStr = String(mins).padStart(2, "0");
  const secsStr = secs.toFixed(2).padStart(5, "0");
  return `${deg}° ${minsStr}' ${secsStr}" ${hemisphere}`;
}

export function buildOpenStreetMapUrl(
  latitude: number,
  longitude: number
): string {
  return `https://www.openstreetmap.org/?mlat=${encodeURIComponent(String(latitude))}&mlon=${encodeURIComponent(String(longitude))}#map=15/${encodeURIComponent(String(latitude))}/${encodeURIComponent(String(longitude))}`;
}

export interface FormattedResolution {
  display: string;
  unitSpecified: boolean;
  sourceGroup?: string;
}

export function formatResolution(
  resolution: Record<string, unknown>
): FormattedResolution | null {
  const x = resolution.x_resolution;
  const y = resolution.y_resolution;
  const rawUnit =
    typeof resolution.resolution_unit === "string"
      ? resolution.resolution_unit
      : undefined;
  const backendUnitSpecified =
    typeof resolution.unit_specified === "boolean"
      ? resolution.unit_specified
      : undefined;
  const backendUnitLabel =
    typeof resolution.unit_label === "string"
      ? resolution.unit_label
      : undefined;
  const sourceGroup =
    typeof resolution.source_group === "string"
      ? resolution.source_group
      : undefined;

  if (x === undefined && y === undefined) {
    return null;
  }

  const pair =
    x !== undefined && y !== undefined ? `${x} × ${y}` : String(x ?? y);

  if (backendUnitSpecified !== undefined && backendUnitLabel) {
    return {
      display: `${pair} (${backendUnitLabel})`,
      unitSpecified: backendUnitSpecified,
      sourceGroup,
    };
  }

  const unitLower = rawUnit?.trim().toLowerCase() ?? "";
  if (
    !unitLower ||
    unitLower === "none" ||
    unitLower === "1" ||
    unitLower === "unknown" ||
    unitLower === "not defined" ||
    unitLower === "undefined"
  ) {
    return {
      display: `${pair} (Unit not specified)`,
      unitSpecified: false,
      sourceGroup,
    };
  }

  let label = rawUnit!.trim();
  if (
    unitLower === "inches" ||
    unitLower === "inch" ||
    unitLower === "in" ||
    unitLower === "2" ||
    unitLower === "dpi"
  ) {
    label = "inches (DPI)";
  } else if (
    unitLower === "cm" ||
    unitLower === "centimeter" ||
    unitLower === "centimeters" ||
    unitLower === "3"
  ) {
    label = "pixels/cm";
  } else if (
    unitLower === "meters" ||
    unitLower === "meter" ||
    unitLower === "m"
  ) {
    label = "pixels/meter";
  }

  return {
    display: `${pair} (${label})`,
    unitSpecified: true,
    sourceGroup,
  };
}

const ICC_PRIMARY_KEYS: readonly string[] = [
  "ProfileDescription",
  "ProfileCMMType",
  "ProfileVersion",
  "ProfileClass",
  "ColorSpaceData",
  "ProfileConnectionSpace",
  "ProfileDateTime",
  "ProfileCreator",
  "ProfileCopyright",
  "DeviceManufacturer",
  "DeviceModel",
  "RenderingIntent",
];

export function partitionIccProfileEntries(iccProfile: Record<string, unknown>): {
  summaryEntries: Array<[string, unknown]>;
  detailedEntries: Array<[string, unknown]>;
} {
  const entries = Object.entries(iccProfile);
  const summaryMap = new Map(entries);
  const summaryEntries: Array<[string, unknown]> = [];
  const usedKeys = new Set<string>();

  for (const key of ICC_PRIMARY_KEYS) {
    if (summaryMap.has(key)) {
      summaryEntries.push([key, summaryMap.get(key)]);
      usedKeys.add(key);
    }
  }

  const detailedEntries = entries.filter(([key]) => !usedKeys.has(key));
  return { summaryEntries, detailedEntries };
}

export interface MetadataInterpretation {
  hasIdentifyingMetadata: boolean;
  identifyingGroupsFound: string[];
  technicalGroupsFound: string[];
  headline: string;
  detail: string;
}

const IDENTIFYING_GROUP_CHECKS: Array<{
  label: string;
  present: (res: ImageInspectionResponse) => boolean;
}> = [
  { label: "EXIF", present: (r) => r.categories.exif.status === "found" },
  { label: "GPS", present: (r) => r.categories.gps.status === "found" },
  { label: "IPTC", present: (r) => r.categories.iptc.status === "found" },
  { label: "XMP", present: (r) => r.categories.xmp.status === "found" },
  {
    label: "MakerNotes",
    present: (r) => r.categories.additional.has_maker_notes,
  },
  {
    label: "Photoshop",
    present: (r) => r.categories.additional.has_photoshop_metadata,
  },
  {
    label: "Embedded Thumbnail",
    present: (r) => r.categories.additional.has_embedded_thumbnail,
  },
];

export function interpretMetadataScope(
  result: ImageInspectionResponse
): MetadataInterpretation {
  const identifyingGroupsFound = IDENTIFYING_GROUP_CHECKS.filter((check) =>
    check.present(result)
  ).map((check) => check.label);

  const technicalGroupSet = new Set([
    "File",
    "JFIF",
    "PNG",
    "RIFF",
    "Adobe",
    "Composite",
    "ICC_Profile",
  ]);
  const technicalGroupsFound = result.tag_groups.filter((group) =>
    technicalGroupSet.has(group)
  );

  const hasOtherDescriptive = result.categories.additional.other_groups.length > 0;
  const hasIdentifyingMetadata =
    identifyingGroupsFound.length > 0 || hasOtherDescriptive;

  if (!hasIdentifyingMetadata && result.counts.total_tags > 0) {
    return {
      hasIdentifyingMetadata: false,
      identifyingGroupsFound: [],
      technicalGroupsFound,
      headline: "No personal or identifying metadata found",
      detail: `Only container or technical image structure tags were detected (${result.tag_groups.join(", ")}). Embedded EXIF, GPS, IPTC, XMP, and MakerNotes blocks are absent.`,
    };
  }

  if (hasIdentifyingMetadata) {
    const groupsList = [
      ...identifyingGroupsFound,
      ...result.categories.additional.other_groups,
    ];
    return {
      hasIdentifyingMetadata: true,
      identifyingGroupsFound: groupsList,
      technicalGroupsFound,
      headline: "Embedded descriptive or identifying metadata detected",
      detail: `Found ${groupsList.join(", ")} metadata in addition to container/technical tags. Review the sections below before sharing publicly.`,
    };
  }

  return {
    hasIdentifyingMetadata: false,
    identifyingGroupsFound: [],
    technicalGroupsFound: [],
    headline: "Minimal metadata detected",
    detail: "The extraction engine reported no embedded descriptive tags.",
  };
}

export type KeyFindingStatus = "detected" | "not_present" | "inconclusive";

export interface KeyFindingItem {
  id: "camera" | "gps" | "creator" | "software" | "icc";
  label: string;
  status: KeyFindingStatus;
  statusLabel: string;
  value: string;
  note?: string;
  copyValue?: string;
}

function cleanNonEmptyStrings(values: Array<string | null | undefined>): string[] {
  const seen = new Set<string>();
  const result: string[] = [];
  for (const val of values) {
    const trimmed = val?.trim();
    if (trimmed && !seen.has(trimmed.toLowerCase())) {
      seen.add(trimmed.toLowerCase());
      result.push(trimmed);
    }
  }
  return result;
}

export function formatCameraName(
  make: string | null | undefined,
  model: string | null | undefined
): string {
  const cleanMake = make?.trim() || "";
  const cleanModel = model?.trim() || "";
  if (cleanMake && cleanModel) {
    if (cleanModel.toLowerCase().startsWith(cleanMake.toLowerCase())) {
      return cleanModel;
    }
    return `${cleanMake} ${cleanModel}`;
  }
  return cleanMake || cleanModel;
}

function isInconclusiveStatus(status: string): boolean {
  return status === "unreadable" || status === "extraction_failed";
}

function extractStringValues(value: unknown): string[] {
  if (typeof value === "string") {
    const t = value.trim();
    return t ? [t] : [];
  }
  if (Array.isArray(value)) {
    return value.flatMap((entry) => extractStringValues(entry));
  }
  return [];
}

export function extractCaptureTimestampSummary(
  result: ImageInspectionResponse
): { label: string; value: string | null; note?: string } {
  const { exif, iptc, xmp } = result.categories;
  const candidate =
    exif.date_time_original?.trim() ||
    exif.create_date?.trim() ||
    xmp.create_date?.trim() ||
    iptc.date_created?.trim() ||
    exif.modify_date?.trim() ||
    xmp.modify_date?.trim() ||
    null;

  const note = exif.offset_time?.trim()
    ? `Timezone offset: ${exif.offset_time.trim()}`
    : undefined;

  return {
    label: "Capture / Edit Timestamp",
    value: candidate,
    note,
  };
}

export function extractKeyFindings(
  result: ImageInspectionResponse
): KeyFindingItem[] {
  const { exif, gps, iptc, xmp, technical, additional } = result.categories;

  // 1. Camera / Device (deduplicate repeated Make prefix inside Model)
  const deviceText = formatCameraName(exif.camera_make, exif.camera_model);
  let cameraFinding: KeyFindingItem;
  if (deviceText) {
    const lensSuffix = exif.lens_info?.trim() ? ` · ${exif.lens_info.trim()}` : "";
    cameraFinding = {
      id: "camera",
      label: "Camera / Device",
      status: "detected",
      statusLabel: "Detected",
      value: `${deviceText}${lensSuffix}`,
    };
  } else if (exif.lens_info?.trim()) {
    cameraFinding = {
      id: "camera",
      label: "Camera / Device",
      status: "detected",
      statusLabel: "Detected",
      value: `Lens: ${exif.lens_info.trim()}`,
    };
  } else if (exif.status === "found") {
    cameraFinding = {
      id: "camera",
      label: "Camera / Device",
      status: "detected",
      statusLabel: "Detected",
      value: "EXIF capture tags present (make/model not reported)",
    };
  } else if (isInconclusiveStatus(exif.status)) {
    cameraFinding = {
      id: "camera",
      label: "Camera / Device",
      status: "inconclusive",
      statusLabel: exif.status === "unreadable" ? "Unreadable" : "Inconclusive",
      value: "EXIF metadata block could not be parsed reliably.",
    };
  } else {
    cameraFinding = {
      id: "camera",
      label: "Camera / Device",
      status: "not_present",
      statusLabel: "Not present",
      value: "No camera or lens EXIF tags detected.",
    };
  }

  // 2. GPS Location
  let gpsFinding: KeyFindingItem;
  if (
    gps.validation_status === "valid" &&
    gps.latitude !== null &&
    gps.longitude !== null
  ) {
    const coords = `${gps.latitude}, ${gps.longitude}`;
    const dmsText =
      gps.latitude_dms && gps.longitude_dms
        ? `${gps.latitude_dms}, ${gps.longitude_dms}`
        : `${formatDmsCoordinate(gps.latitude, true)}, ${formatDmsCoordinate(gps.longitude, false)}`;
    const sourcePrefix = gps.coordinate_source
      ? `${gps.coordinate_source} · `
      : "";
    gpsFinding = {
      id: "gps",
      label: "GPS Location",
      status: "detected",
      statusLabel: "Detected",
      value: coords,
      note: `${sourcePrefix}${dmsText} · Numeric bounds valid`,
      copyValue: coords,
    };
  } else if (gps.validation_status === "zero_placeholder") {
    gpsFinding = {
      id: "gps",
      label: "GPS Location",
      status: "inconclusive",
      statusLabel: "Zero placeholder",
      value: "Placeholder 0, 0 coordinates reported; not treated as a location.",
    };
  } else if (gps.validation_status === "invalid") {
    gpsFinding = {
      id: "gps",
      label: "GPS Location",
      status: "inconclusive",
      statusLabel: "Invalid",
      value: "GPS coordinates failed numeric bounds validation.",
    };
  } else if (isInconclusiveStatus(gps.status)) {
    gpsFinding = {
      id: "gps",
      label: "GPS Location",
      status: "inconclusive",
      statusLabel: "Inconclusive",
      value: "GPS metadata block could not be parsed cleanly.",
    };
  } else {
    gpsFinding = {
      id: "gps",
      label: "GPS Location",
      status: "not_present",
      statusLabel: "Not present",
      value: "No GPS coordinates detected.",
    };
  }

  // 3. Author / Creator
  const creatorNames = cleanNonEmptyStrings([
    exif.artist,
    iptc.creator,
    xmp.creator,
    xmp.author,
  ]);
  const copyrightNotices = cleanNonEmptyStrings([
    exif.copyright,
    iptc.copyright,
    xmp.copyright,
  ]);
  let creatorFinding: KeyFindingItem;
  if (creatorNames.length > 0) {
    creatorFinding = {
      id: "creator",
      label: "Author / Creator",
      status: "detected",
      statusLabel: "Detected",
      value: creatorNames.join(", "),
      note:
        copyrightNotices.length > 0
          ? `Copyright: ${copyrightNotices[0]}`
          : undefined,
    };
  } else if (copyrightNotices.length > 0) {
    creatorFinding = {
      id: "creator",
      label: "Author / Creator",
      status: "detected",
      statusLabel: "Detected",
      value: `Copyright: ${copyrightNotices[0]}`,
    };
  } else if (
    isInconclusiveStatus(iptc.status) ||
    isInconclusiveStatus(xmp.status)
  ) {
    creatorFinding = {
      id: "creator",
      label: "Author / Creator",
      status: "inconclusive",
      statusLabel: "Inconclusive",
      value: "IPTC or XMP attribution block could not be parsed cleanly.",
    };
  } else {
    creatorFinding = {
      id: "creator",
      label: "Author / Creator",
      status: "not_present",
      statusLabel: "Not present",
      value: "No creator, author, or copyright fields detected.",
    };
  }

  // 4. Software / Editing Information (supports array tags too)
  const rawSoftwareTags = cleanNonEmptyStrings(
    result.raw_tags
      .filter(
        (tag) =>
          tag.name === "Software" ||
          tag.name === "CreatorTool" ||
          tag.name === "HistorySoftwareAgent" ||
          tag.name === "OriginatingProgram"
      )
      .flatMap((tag) => extractStringValues(tag.value))
  );
  const softwareNames = cleanNonEmptyStrings([
    exif.software,
    xmp.software,
    xmp.editing_application,
    iptc.originating_program,
    ...rawSoftwareTags,
  ]);
  let softwareFinding: KeyFindingItem;
  if (softwareNames.length > 0) {
    const historyNote =
      xmp.history.length > 0
        ? `${xmp.history.length} XMP history ${xmp.history.length === 1 ? "entry" : "entries"}`
        : additional.has_photoshop_metadata
          ? `${additional.photoshop_tag_count} Photoshop tag(s)`
          : undefined;
    softwareFinding = {
      id: "software",
      label: "Software / Editing",
      status: "detected",
      statusLabel: "Detected",
      value: softwareNames.join(" · "),
      note: historyNote,
    };
  } else if (additional.has_photoshop_metadata || xmp.history.length > 0) {
    const parts: string[] = [];
    if (additional.has_photoshop_metadata) {
      parts.push(`Photoshop metadata (${additional.photoshop_tag_count} tags)`);
    }
    if (xmp.history.length > 0) {
      parts.push(`XMP history (${xmp.history.length} entries)`);
    }
    softwareFinding = {
      id: "software",
      label: "Software / Editing",
      status: "detected",
      statusLabel: "Detected",
      value: parts.join(" · "),
    };
  } else if (
    isInconclusiveStatus(xmp.status) ||
    isInconclusiveStatus(additional.status)
  ) {
    softwareFinding = {
      id: "software",
      label: "Software / Editing",
      status: "inconclusive",
      statusLabel: "Inconclusive",
      value: "Editing or software metadata could not be parsed cleanly.",
    };
  } else {
    softwareFinding = {
      id: "software",
      label: "Software / Editing",
      status: "not_present",
      statusLabel: "Not present",
      value: "No software or editing tool markers detected.",
    };
  }

  // 5. ICC Color Profile
  const iccKeys = Object.keys(technical.icc_profile);
  const iccDescription =
    typeof technical.icc_profile.ProfileDescription === "string" &&
    technical.icc_profile.ProfileDescription.trim()
      ? technical.icc_profile.ProfileDescription.trim()
      : null;
  const iccColorSpace =
    typeof technical.icc_profile.ColorSpaceData === "string" &&
    technical.icc_profile.ColorSpaceData.trim()
      ? technical.icc_profile.ColorSpaceData.trim()
      : null;

  let iccFinding: KeyFindingItem;
  if (iccKeys.length > 0 || result.tag_groups.includes("ICC_Profile")) {
    const summaryLabel =
      iccDescription ??
      (iccColorSpace ? `${iccColorSpace} profile` : "Embedded ICC profile");
    iccFinding = {
      id: "icc",
      label: "ICC Color Profile",
      status: "detected",
      statusLabel: "Detected",
      value: summaryLabel,
      note:
        iccKeys.length > 0 ? `${iccKeys.length} profile tag(s)` : undefined,
      copyValue: iccDescription ?? undefined,
    };
  } else if (isInconclusiveStatus(technical.status)) {
    iccFinding = {
      id: "icc",
      label: "ICC Color Profile",
      status: "inconclusive",
      statusLabel: "Inconclusive",
      value: "Technical color profile block could not be parsed cleanly.",
    };
  } else {
    iccFinding = {
      id: "icc",
      label: "ICC Color Profile",
      status: "not_present",
      statusLabel: "Not present",
      value: "No embedded ICC color profile detected.",
    };
  }

  return [
    cameraFinding,
    gpsFinding,
    creatorFinding,
    softwareFinding,
    iccFinding,
  ];
}

export type RawTagSortMode =
  | "default"
  | "group_asc"
  | "name_asc"
  | "classification";

export function inferTagClassification(
  tag: RawMetadataTag
): TagClassification {
  if (tag.classification === "identifying" || tag.classification === "technical") {
    return tag.classification;
  }
  if (
    tag.group === "ICC_Profile" ||
    tag.group.startsWith("ICC-") ||
    tag.group === "JFIF" ||
    tag.group === "PNG" ||
    tag.group === "RIFF" ||
    tag.group === "Adobe" ||
    (tag.group === "File" && tag.name !== "Comment")
  ) {
    return "technical";
  }
  return "identifying";
}

export function filterAndSortRawTags(
  rawTags: readonly RawMetadataTag[],
  options: {
    group?: string;
    classification?: "ALL" | TagClassification;
    searchQuery?: string;
    sort?: RawTagSortMode;
  }
): RawMetadataTag[] {
  const group = options.group ?? "ALL";
  const classification = options.classification ?? "ALL";
  const query = (options.searchQuery ?? "").trim().toLowerCase();
  const sort = options.sort ?? "default";

  const filtered = rawTags.filter((tag) => {
    if (group !== "ALL" && tag.group !== group) {
      return false;
    }
    if (
      classification !== "ALL" &&
      inferTagClassification(tag) !== classification
    ) {
      return false;
    }
    if (!query) {
      return true;
    }
    const valText = getTagValueSearchText(tag.value);
    return (
      tag.qualified_name.toLowerCase().includes(query) ||
      tag.name.toLowerCase().includes(query) ||
      tag.group.toLowerCase().includes(query) ||
      valText.includes(query)
    );
  });

  if (sort === "default") {
    return filtered;
  }

  const copy = [...filtered];
  if (sort === "group_asc") {
    copy.sort(
      (a, b) =>
        a.group.localeCompare(b.group) || a.name.localeCompare(b.name)
    );
  } else if (sort === "name_asc") {
    copy.sort(
      (a, b) =>
        a.name.localeCompare(b.name) || a.group.localeCompare(b.group)
    );
  } else if (sort === "classification") {
    copy.sort((a, b) => {
      const ca = inferTagClassification(a);
      const cb = inferTagClassification(b);
      if (ca !== cb) {
        return ca === "identifying" ? -1 : 1;
      }
      return a.group.localeCompare(b.group) || a.name.localeCompare(b.name);
    });
  }
  return copy;
}

function escapeCsvCell(raw: string): string {
  const neutralized = /^[=+\-@\t\r]/.test(raw) ? `'${raw}` : raw;
  const escaped = neutralized.replace(/"/g, '""');
  return `"${escaped}"`;
}

export function buildRawTagsCsv(tags: readonly RawMetadataTag[]): string {
  const header = ["Group", "Tag Name", "Qualified Name", "Classification", "Value"].join(
    ","
  );
  const rows = tags.map((tag) =>
    [
      escapeCsvCell(tag.group),
      escapeCsvCell(tag.name),
      escapeCsvCell(tag.qualified_name),
      escapeCsvCell(inferTagClassification(tag)),
      escapeCsvCell(serializeRawValue(tag.value)),
    ].join(",")
  );
  return `\uFEFF${[header, ...rows].join("\r\n")}`;
}

export function buildInspectionExportFilename(originalFilename: string): string {
  const leaf = originalFilename.split(/[/\\]/).pop()?.trim() || "image";
  const safe = leaf.replace(/[<>:"/\\|?*\x00-\x1f]/g, "_").replace(/\s+/g, " ").trim();
  const base = safe || "image";
  return `${base}_metadata.json`;
}
