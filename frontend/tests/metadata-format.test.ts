import assert from "node:assert/strict";
import test from "node:test";
import type { ImageInspectionResponse } from "../src/lib/inspect-types";
import {
  buildInspectionExportFilename,
  buildOpenStreetMapUrl,
  buildRawTagsCsv,
  extractCaptureTimestampSummary,
  extractKeyFindings,
  filterAndSortRawTags,
  formatCameraName,
  formatDmsCoordinate,
  formatResolution,
  formatValuePreview,
  getTagValueSearchText,
  interpretMetadataScope,
  parseBinaryPayload,
  partitionIccProfileEntries,
  serializeRawValue,
} from "../src/lib/metadata-format";

function makeInspectionResponse(
  overrides: Partial<ImageInspectionResponse> = {}
): ImageInspectionResponse {
  return {
    status: "ok",
    engine: { name: "ExifTool", version: "13.64", status: "ok" },
    file: {
      filename: "sample.jpg",
      declared_extension: ".jpg",
      detected_format: "JPEG",
      mime_type: "image/jpeg",
      size_bytes: 2048,
      width: 1200,
      height: 800,
    },
    categories: {
      exif: {
        status: "not_present",
        camera_make: null,
        camera_model: null,
        lens_info: null,
        exposure_time: null,
        aperture: null,
        iso: null,
        focal_length: null,
        flash: null,
        white_balance: null,
        metering_mode: null,
        orientation: null,
        exposure_program: null,
      },
      gps: {
        status: "not_present",
        validation_status: "not_present",
        latitude: null,
        longitude: null,
        altitude: null,
        gps_timestamp: null,
        direction: null,
        validation_notes: [],
      },
      iptc: {
        status: "not_present",
        creator: null,
        copyright: null,
        description: null,
        keywords: [],
        city: null,
        country: null,
      },
      xmp: {
        status: "not_present",
        creator: null,
        author: null,
        software: null,
        editing_application: null,
        description: null,
        copyright: null,
        history: [],
        document_properties: {},
      },
      technical: {
        status: "found",
        color_space: "sRGB",
        icc_profile: {},
        resolution: {},
        compression: null,
        bit_depth: 8,
        orientation: null,
      },
      additional: {
        status: "not_present",
        has_maker_notes: false,
        maker_notes_tag_count: 0,
        has_photoshop_metadata: false,
        photoshop_tag_count: 0,
        has_embedded_thumbnail: false,
        thumbnail_info: null,
        other_groups: [],
      },
    },
    tag_groups: ["File", "Composite"],
    raw_tags: [],
    counts: {
      total_tags: 10,
      group_count: 2,
      tags_by_group: { File: 8, Composite: 2 },
      categories_present: ["technical"],
    },
    warnings: [],
    unsupported_or_unreadable: [],
    ...overrides,
  };
}

test("extractKeyFindings accurately distinguishes detected, not present, and inconclusive states", () => {
  const cleanRes = makeInspectionResponse();
  const cleanFindings = extractKeyFindings(cleanRes);
  assert.equal(cleanFindings.length, 5);
  assert.equal(cleanFindings.find((f) => f.id === "camera")?.status, "not_present");
  assert.equal(cleanFindings.find((f) => f.id === "gps")?.status, "not_present");
  assert.equal(cleanFindings.find((f) => f.id === "creator")?.status, "not_present");
  assert.equal(cleanFindings.find((f) => f.id === "software")?.status, "not_present");
  assert.equal(cleanFindings.find((f) => f.id === "icc")?.status, "not_present");

  const populated = makeInspectionResponse({
    categories: {
      ...cleanRes.categories,
      exif: {
        ...cleanRes.categories.exif,
        status: "found",
        camera_make: "Canon",
        camera_model: "Canon EOS R6",
        lens_info: "RF 50mm",
      },
      gps: {
        ...cleanRes.categories.gps,
        status: "found",
        validation_status: "valid",
        latitude: 37.7749,
        longitude: -122.4194,
      },
      iptc: {
        ...cleanRes.categories.iptc,
        status: "found",
        creator: "Jane Doe",
      },
      xmp: {
        ...cleanRes.categories.xmp,
        status: "found",
        creator: "Jane Doe",
        editing_application: "Darktable 4.6",
      },
      technical: {
        ...cleanRes.categories.technical,
        icc_profile: { ProfileDescription: "Display P3" },
      },
    },
  });

  const findings = extractKeyFindings(populated);
  assert.equal(findings.find((f) => f.id === "camera")?.value, "Canon EOS R6 · RF 50mm");
  const gpsFinding = findings.find((f) => f.id === "gps");
  assert.equal(gpsFinding?.status, "detected");
  assert.equal(gpsFinding?.copyValue, "37.7749, -122.4194");
  assert.equal(findings.find((f) => f.id === "creator")?.value, "Jane Doe");
  assert.equal(findings.find((f) => f.id === "software")?.value, "Darktable 4.6");
  const iccFinding = findings.find((f) => f.id === "icc");
  assert.equal(iccFinding?.value, "Display P3");
  assert.equal(iccFinding?.copyValue, "Display P3");
});

test("extractKeyFindings handles invalid GPS, zero placeholder GPS, array software tags, and unreadable blocks", () => {
  const base = makeInspectionResponse();
  const placeholder = makeInspectionResponse({
    categories: {
      ...base.categories,
      exif: { ...base.categories.exif, status: "unreadable" },
      gps: {
        ...base.categories.gps,
        status: "found",
        validation_status: "zero_placeholder",
        latitude: 0,
        longitude: 0,
      },
    },
    raw_tags: [
      {
        group: "XMP-xmpMM",
        name: "HistorySoftwareAgent",
        qualified_name: "XMP-xmpMM:HistorySoftwareAgent",
        value: ["Photoshop 25.0", "ExifTool 13.0"],
      },
    ],
  });
  const findings = extractKeyFindings(placeholder);
  assert.equal(findings.find((f) => f.id === "camera")?.status, "inconclusive");
  const gpsFinding = findings.find((f) => f.id === "gps");
  assert.equal(gpsFinding?.status, "inconclusive");
  assert.equal(gpsFinding?.statusLabel, "Zero placeholder");
  assert.equal(gpsFinding?.copyValue, undefined);
  assert.match(findings.find((f) => f.id === "software")?.value ?? "", /Photoshop 25.0/);
});

test("formatValuePreview, parseBinaryPayload, and getTagValueSearchText handle binary notices, empty arrays, and nulls", () => {
  const binary = parseBinaryPayload("(Binary data 8192 bytes, use -b option to extract)");
  assert.ok(binary);
  assert.equal(binary.byteCount, 8192);
  const binaryPreview = formatValuePreview("(Binary data 8192 bytes, use -b option to extract)");
  assert.equal(binaryPreview.isExpandable, false);

  const emptyArr = formatValuePreview([]);
  assert.equal(emptyArr.isEmptyArray, true);
  assert.equal(emptyArr.preview, "[] (empty list)");
  assert.equal(serializeRawValue([]), "[]");
  assert.equal(getTagValueSearchText(null), "null");
  assert.equal(getTagValueSearchText([]), "[] empty");
});

test("formatCameraName, formatDmsCoordinate, buildOpenStreetMapUrl, formatResolution, partitionIccProfileEntries, and interpretMetadataScope work accurately", () => {
  assert.equal(formatCameraName("Canon", "Canon EOS R5"), "Canon EOS R5");
  assert.equal(formatCameraName("Nikon", "Z9"), "Nikon Z9");

  assert.match(formatDmsCoordinate(37.7749, true), /37° 46' 29\.\d{2}" N/);
  assert.match(formatDmsCoordinate(-122.4194, false), /122° 25' 09\.\d{2}" W/);
  assert.equal(
    buildOpenStreetMapUrl(37.7749, -122.4194),
    "https://www.openstreetmap.org/?mlat=37.7749&mlon=-122.4194#map=15/37.7749/-122.4194"
  );

  const specRes = formatResolution({
    x_resolution: 300,
    y_resolution: 300,
    resolution_unit: "inches",
    source_group: "IFD0",
  });
  assert.equal(specRes?.unitSpecified, true);
  assert.equal(specRes?.display, "300 × 300 (inches (DPI))");

  const unspecRes = formatResolution({
    x_resolution: 72,
    y_resolution: 72,
    resolution_unit: "None",
  });
  assert.equal(unspecRes?.unitSpecified, false);

  const { summaryEntries, detailedEntries } = partitionIccProfileEntries({
    ProfileDescription: "sRGB IEC61966-2.1",
    RedMatrixColumn: "0.43607 0.22249 0.01392",
  });
  assert.deepEqual(summaryEntries, [["ProfileDescription", "sRGB IEC61966-2.1"]]);
  assert.deepEqual(detailedEntries, [["RedMatrixColumn", "0.43607 0.22249 0.01392"]]);

  const base = makeInspectionResponse({
    categories: {
      ...makeInspectionResponse().categories,
      exif: {
        ...makeInspectionResponse().categories.exif,
        date_time_original: "2026:05:10 12:00:00",
        offset_time: "+05:00",
      },
    },
  });
  const ts = extractCaptureTimestampSummary(base);
  assert.equal(ts.value, "2026:05:10 12:00:00");
  assert.equal(ts.note, "Timezone offset: +05:00");

  const scope = interpretMetadataScope(makeInspectionResponse());
  assert.equal(scope.hasIdentifyingMetadata, false);
  assert.deepEqual(scope.technicalGroupsFound, ["File", "Composite"]);
});

test("filterAndSortRawTags and buildRawTagsCsv filter, sort, and neutralize spreadsheet formulas safely", () => {
  const tags = [
    { group: "File", name: "ImageWidth", qualified_name: "File:ImageWidth", value: 1200, classification: "technical" as const },
    { group: "IFD0", name: "Make", qualified_name: "IFD0:Make", value: "Canon", classification: "identifying" as const },
    { group: "XMP", name: "Notes", qualified_name: "XMP:Notes", value: "=HYPERLINK(\"http://evil\")", classification: "identifying" as const },
  ];

  const identifyingOnly = filterAndSortRawTags(tags, {
    classification: "identifying",
    sort: "name_asc",
  });
  assert.deepEqual(
    identifyingOnly.map((t) => t.name),
    ["Make", "Notes"]
  );

  const csv = buildRawTagsCsv(identifyingOnly);
  assert.match(csv, /'=HYPERLINK/);
  assert.match(csv, /"IFD0","Make","IFD0:Make","identifying","Canon"/);
});

test("buildInspectionExportFilename produces safe filenames ending in _metadata.json", () => {
  assert.equal(buildInspectionExportFilename("photo.jpg"), "photo.jpg_metadata.json");
  assert.equal(
    buildInspectionExportFilename("C:\\fakepath\\my:bad*shot.png"),
    "my_bad_shot.png_metadata.json"
  );
  assert.equal(buildInspectionExportFilename(""), "image_metadata.json");
});
