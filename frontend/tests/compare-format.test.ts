import assert from "node:assert/strict";
import test from "node:test";
import {
  buildCompareFormData,
  buildComparisonExportFilename,
  collectDiffGroups,
  filterDiffEntries,
  formatCompareByteDelta,
  getCompareErrorSlotLabel,
  getComparisonVerdictPresentation,
} from "../src/lib/compare-format";
import type { ImageCompareResponse } from "../src/lib/compare-types";

function makeCompareResponse(
  overrides: Partial<ImageCompareResponse> = {}
): ImageCompareResponse {
  return {
    status: "ok",
    engine: { name: "ExifTool", version: "13.64", status: "ok" },
    verdict: "different_files_same_format_and_dimensions",
    binary: {
      binary_equal: false,
      sha256_match: false,
      file_a_sha256: "a".repeat(64),
      file_b_sha256: "b".repeat(64),
      size_bytes_a: 2048,
      size_bytes_b: 1024,
      size_delta_bytes: -1024,
    },
    file_a: {
      file: {
        filename: "orig.jpg",
        declared_extension: ".jpg",
        detected_format: "JPEG",
        mime_type: "image/jpeg",
        size_bytes: 2048,
        width: 800,
        height: 600,
      },
      sha256: "a".repeat(64),
      counts: {
        total_tags: 4,
        identifying_tags: 2,
        technical_tags: 2,
        group_count: 3,
      },
      categories_present: ["exif", "gps", "technical"],
      identifying_categories_present: ["exif", "gps"],
      warnings: [],
    },
    file_b: {
      file: {
        filename: "cleaned.jpg",
        declared_extension: ".jpg",
        detected_format: "JPEG",
        mime_type: "image/jpeg",
        size_bytes: 1024,
        width: 800,
        height: 600,
      },
      sha256: "b".repeat(64),
      counts: {
        total_tags: 2,
        identifying_tags: 0,
        technical_tags: 2,
        group_count: 1,
      },
      categories_present: ["technical"],
      identifying_categories_present: [],
      warnings: [],
    },
    summary: {
      total_unique_tags_compared: 4,
      added_count: 1,
      removed_count: 2,
      changed_count: 1,
      identical_count: 1,
      difference_count: 4,
      identifying_differences_count: 2,
      technical_differences_count: 2,
    },
    technical: {
      format_match: true,
      mime_type_match: true,
      dimensions_match: true,
      color_space_match: true,
      icc_profile_match: true,
      icc_profile_status: "not_present",
      properties: [],
    },
    privacy: {
      identifying_tags_a: 2,
      identifying_tags_b: 0,
      identifying_tags_delta: -2,
      categories_removed: ["exif", "gps"],
      categories_added: [],
      categories_still_present: [],
      categories_unchanged_absent: ["iptc", "xmp"],
      gps_present_a: true,
      gps_present_b: false,
      gps_removed: true,
      all_identifying_metadata_removed: true,
      identifying_metadata_reduced: true,
      identifying_metadata_increased: false,
      icc_profile_change: "not_present",
      summary_note: "All 2 identifying tags were removed.",
    },
    metadata_diff: {
      removed: [
        {
          group: "GPS",
          name: "GPSLatitude",
          qualified_name: "GPS:GPSLatitude",
          occurrence: 1,
          change_type: "removed",
          classification: "identifying",
          value_a: 37.7749,
          value_b: null,
        },
        {
          group: "IFD0",
          name: "Make",
          qualified_name: "IFD0:Make",
          occurrence: 1,
          change_type: "removed",
          classification: "identifying",
          value_a: "Canon",
          value_b: null,
        },
      ],
      added: [
        {
          group: "File",
          name: "Comment",
          qualified_name: "File:Comment",
          occurrence: 1,
          change_type: "added",
          classification: "identifying",
          value_a: null,
          value_b: "Added note",
        },
      ],
      changed: [
        {
          group: "File",
          name: "FileSize",
          qualified_name: "File:FileSize",
          occurrence: 1,
          change_type: "changed",
          classification: "technical",
          value_a: "2.0 kB",
          value_b: "1.0 kB",
        },
      ],
      identical: [
        {
          group: "File",
          name: "ImageWidth",
          qualified_name: "File:ImageWidth",
          occurrence: 1,
          change_type: "identical",
          classification: "technical",
          value_a: 800,
          value_b: 800,
        },
      ],
    },
    warnings: [],
    ...overrides,
  };
}

test("buildCompareFormData sends exact file_a and file_b multipart fields", () => {
  const fileA = new File([new Uint8Array([1, 2])], "a.jpg", {
    type: "image/jpeg",
  });
  const fileB = new File([new Uint8Array([3, 4])], "b.jpg", {
    type: "image/jpeg",
  });

  const form = buildCompareFormData(fileA, fileB);
  assert.equal(form.get("file_a"), fileA);
  assert.equal(form.get("file_b"), fileB);
});

test("getCompareErrorSlotLabel resolves slot attribution from backend details", () => {
  assert.equal(getCompareErrorSlotLabel({ field: "file_a" }), "File A");
  assert.equal(getCompareErrorSlotLabel({ field: "file_b" }), "File B");
  assert.equal(getCompareErrorSlotLabel({}), null);
  assert.equal(getCompareErrorSlotLabel(undefined), null);
});

test("verdict presentation never claims pixel equivalence for different files", () => {
  const diffPres = getComparisonVerdictPresentation(makeCompareResponse());
  assert.equal(diffPres.variant, "available");
  assert.match(diffPres.description, /does not prove pixel-by-pixel equivalence/i);

  const identicalPres = getComparisonVerdictPresentation(
    makeCompareResponse({ verdict: "binary_identical" })
  );
  assert.equal(identicalPres.label, "Binary Identical");
  assert.equal(identicalPres.variant, "connected");
});

test("filterDiffEntries filters by change type, classification, group, and query", () => {
  const diff = makeCompareResponse().metadata_diff;

  assert.deepEqual(collectDiffGroups(diff), ["File", "GPS", "IFD0"]);

  const diffsOnly = filterDiffEntries(diff, {
    changeFilter: "differences",
    classificationFilter: "all",
    groupFilter: "ALL",
    searchQuery: "",
  });
  assert.equal(diffsOnly.length, 4);

  const identRemoved = filterDiffEntries(diff, {
    changeFilter: "removed",
    classificationFilter: "identifying",
    groupFilter: "GPS",
    searchQuery: "37.77",
  });
  assert.equal(identRemoved.length, 1);
  assert.equal(identRemoved[0].qualified_name, "GPS:GPSLatitude");

  const techIdentical = filterDiffEntries(diff, {
    changeFilter: "identical",
    classificationFilter: "technical",
    groupFilter: "ALL",
    searchQuery: "800",
  });
  assert.equal(techIdentical.length, 1);
  assert.equal(techIdentical[0].qualified_name, "File:ImageWidth");
});

test("formatCompareByteDelta and buildComparisonExportFilename format cleanly", () => {
  assert.equal(formatCompareByteDelta(0), "0 B (no size change)");
  assert.equal(formatCompareByteDelta(-1024), "-1.00 KB smaller");
  assert.equal(formatCompareByteDelta(2048), "+2.00 KB larger");

  assert.equal(
    buildComparisonExportFilename("camera shot.jpg", "camera shot_cleaned.jpg"),
    "camera_shot_vs_camera_shot_cleaned_comparison.json"
  );
});
