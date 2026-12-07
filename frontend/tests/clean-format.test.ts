import assert from "node:assert/strict";
import test from "node:test";
import {
  buildCleanFormData,
  calculateSizeReduction,
  formatByteDelta,
  formatCategoryLabel,
  formatRemainingMetadataSummary,
  getCleaningStatusPresentation,
  getIccStatusPresentation,
  getVerificationPresentation,
} from "../src/lib/clean-format";
import type { ImageCleanResponse } from "../src/lib/clean-types";

function makeCleanResponse(
  overrides: Partial<ImageCleanResponse> = {}
): ImageCleanResponse {
  return {
    original_filename: "sample.jpg",
    cleaned_filename: "sample_cleaned.jpg",
    original_size_bytes: 2048,
    cleaned_size_bytes: 1024,
    original_sha256: "a".repeat(64),
    cleaned_sha256: "b".repeat(64),
    detected_format: "JPEG",
    cleaning_status: "cleaned_verified",
    engine: {
      name: "ExifTool",
      version: "13.64",
      status: "ok",
    },
    categories_processed: ["exif", "gps", "iptc", "xmp"],
    categories_removed: ["exif", "gps"],
    categories_remaining: [],
    categories_not_verified: [],
    icc_profile_handling: {
      requested_action: "preserve",
      original_present: true,
      cleaned_present: true,
      status: "preserved",
      note: "Embedded ICC color profile was preserved to maintain color accuracy.",
    },
    verification: {
      verified: true,
      status: "verified_clean",
      dimensions_preserved: true,
      original_dimensions: "1920x1080",
      cleaned_dimensions: "1920x1080",
      original_total_tags: 40,
      cleaned_total_tags: 11,
      original_identifying_tag_count: 29,
      cleaned_identifying_tag_count: 0,
      technical_tags_retained: ["File:ImageWidth", "File:ImageHeight"],
      remaining_identifying_tags: [],
    },
    warnings: [],
    limitations: [],
    download: {
      download_token: "token123",
      download_url: "/api/v1/clean/download/token123",
      filename: "sample_cleaned.jpg",
      mime_type: "image/jpeg",
      size_bytes: 1024,
      expires_in_seconds: 600,
    },
    ...overrides,
  };
}

test("buildCleanFormData maps preserveIcc=true to remove_icc=false and vice versa", () => {
  const file = new File([new Uint8Array([1, 2, 3])], "photo.jpg", {
    type: "image/jpeg",
  });

  const preserveForm = buildCleanFormData(file, false);
  assert.equal(preserveForm.get("file"), file);
  assert.equal(preserveForm.get("remove_icc"), "false");

  const removeForm = buildCleanFormData(file, true);
  assert.equal(removeForm.get("file"), file);
  assert.equal(removeForm.get("remove_icc"), "true");
});

test("status presentation distinguishes cleaned_verified, cleaned_partial, and verification_failed", () => {
  const verified = getCleaningStatusPresentation(makeCleanResponse());
  assert.equal(verified.label, "Cleaned and verified");
  assert.equal(verified.variant, "connected");

  const partial = getCleaningStatusPresentation(
    makeCleanResponse({
      cleaning_status: "cleaned_partial",
      categories_remaining: ["xmp"],
      verification: {
        ...makeCleanResponse().verification,
        status: "remaining_metadata_detected",
        cleaned_identifying_tag_count: 1,
        remaining_identifying_tags: ["XMP-dc:Creator"],
      },
    })
  );
  assert.equal(partial.label, "Cleaned with remaining metadata");
  assert.equal(partial.variant, "checking");

  const incomplete = getCleaningStatusPresentation(
    makeCleanResponse({
      cleaning_status: "cleaned_partial",
      categories_not_verified: ["exif"],
      verification: {
        ...makeCleanResponse().verification,
        verified: false,
        status: "verification_failed",
      },
    })
  );
  assert.equal(incomplete.label, "Verification incomplete");
  assert.equal(incomplete.variant, "offline");
});

test("verification and ICC presentation helpers format statuses accurately", () => {
  const base = makeCleanResponse();
  assert.equal(
    getVerificationPresentation(base.verification).label,
    "Verified clean"
  );
  assert.equal(
    getIccStatusPresentation(base.icc_profile_handling).label,
    "Preserved"
  );
  assert.equal(
    getIccStatusPresentation({
      ...base.icc_profile_handling,
      requested_action: "remove",
      cleaned_present: false,
      status: "removed",
    }).label,
    "Removed"
  );
  assert.equal(formatByteDelta(2048, 1024), "-1.00 KB (-50.0%)");
  assert.equal(formatByteDelta(0, 1024), "Unavailable");
  assert.equal(formatCategoryLabel("comments_and_text"), "Comments & Text");
});

test("calculateSizeReduction handles valid, zero, and uncalculable values", () => {
  const reduced = calculateSizeReduction(4096, 3072);
  assert.equal(reduced.calculable, true);
  assert.equal(reduced.direction, "reduced");
  assert.equal(reduced.deltaFormatted, "-1.00 KB");
  assert.equal(reduced.percentFormatted, "-25.0%");

  const unchanged = calculateSizeReduction(2048, 2048);
  assert.equal(unchanged.direction, "unchanged");
  assert.equal(unchanged.deltaFormatted, "0 B");

  const uncalculable = calculateSizeReduction(0, 100);
  assert.equal(uncalculable.calculable, false);
  assert.equal(uncalculable.deltaFormatted, "Unavailable");
});

test("formatRemainingMetadataSummary never reports metadata-free when structural tags remain", () => {
  const base = makeCleanResponse();
  assert.equal(
    formatRemainingMetadataSummary({
      ...base.verification,
      cleaned_identifying_tag_count: 0,
      cleaned_total_tags: 15,
      technical_tags_retained: ["File:FileType", "Composite:ImageSize"],
    }),
    "0 identifying tags · 2 technical/container tag(s) retained"
  );

  assert.equal(
    formatRemainingMetadataSummary({
      ...base.verification,
      cleaned_identifying_tag_count: 0,
      cleaned_total_tags: 0,
      technical_tags_retained: [],
    }),
    "No metadata tags detected"
  );
});
