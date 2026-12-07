import assert from "node:assert/strict";
import test from "node:test";
import {
  buildForensicsExportFilename,
  filterForensicFindings,
  formatJpegSegmentLabel,
  formatPngChunkCrcStatus,
  getFindingCategoryLabel,
  getFindingCertaintyPresentation,
  getFindingSeverityPresentation,
  getForensicsErrorHeading,
  getPartialAnalysisSummary,
  getSignatureMismatchPresentation,
  getStructuralStatusPresentation,
} from "../src/lib/forensics-format";
import type {
  ForensicFinding,
  ImageForensicsResponse,
  PngChunkRecord,
  StructuralStatus,
} from "../src/lib/forensics-types";

function makeForensicsResponse(
  overrides: Partial<ImageForensicsResponse> = {}
): ImageForensicsResponse {
  return {
    status: "ok",
    file: {
      filename: "sample.jpg",
      declared_extension: ".jpg",
      declared_mime_type: "image/jpeg",
      detected_format: "JPEG",
      detected_mime_type: "image/jpeg",
      size_bytes: 1024,
      width: 640,
      height: 480,
    },
    integrity: {
      sha256: "a".repeat(64),
      structural_status: "intact",
      signature_matches_extension: true,
      signature_matches_declared_mime: true,
      complete_container: true,
      truncated: false,
      trailing_bytes_count: 0,
      note: "SHA-256 note.",
    },
    signature_analysis: {
      magic_bytes_hex: "ff d8 ff e1",
      detected_format: "JPEG",
      expected_format_from_extension: "JPEG",
      expected_format_from_mime: "JPEG",
      extension_mismatch: false,
      mime_mismatch: false,
    },
    structure: {
      format: "JPEG",
      total_segments_or_chunks: 4,
      segments_truncated: false,
      jpeg: null,
      png: null,
      container_summary: null,
      container_notes: [],
    },
    metadata_anomalies: {
      exiftool_checked: true,
      dimension_discrepancies: [],
      timestamp_inconsistencies: [],
      identity_and_software_conflicts: [],
      orientation_conflicts: [],
    },
    findings: [],
    counts: {
      critical_count: 0,
      warning_count: 0,
      info_count: 0,
      confirmed_structural_errors: 0,
      inconsistency_indicators: 0,
      informational_observations: 0,
    },
    warnings: [],
    limitations: [],
    ...overrides,
  };
}

test("structural status formatting covers all four statuses", () => {
  const cases: Array<[StructuralStatus, string, string]> = [
    ["intact", "Structurally Intact", "connected"],
    ["minor_anomalies", "Minor Structural or Metadata Anomalies", "checking"],
    ["corrupted_or_truncated", "Corrupted or Truncated", "offline"],
    ["signature_mismatch", "Signature / Extension Mismatch", "checking"],
  ];

  for (const [status, expectedLabel, expectedVariant] of cases) {
    const pres = getStructuralStatusPresentation(status);
    assert.equal(pres.label, expectedLabel);
    assert.equal(pres.variant, expectedVariant);
  }
});

test("finding severity, certainty, category, and filtering helpers", () => {
  assert.equal(getFindingSeverityPresentation("critical").label, "Critical");
  assert.equal(getFindingSeverityPresentation("warning").label, "Warning");
  assert.equal(getFindingSeverityPresentation("info").label, "Info");

  assert.equal(
    getFindingCertaintyPresentation("confirmed_structural_error").label,
    "Confirmed Structural Error"
  );
  assert.equal(
    getFindingCertaintyPresentation("inconsistency_indicator").label,
    "Inconsistency Indicator"
  );
  assert.equal(
    getFindingCertaintyPresentation("informational_observation").label,
    "Informational Observation"
  );
  assert.equal(getFindingCategoryLabel("png_chunks"), "PNG Chunks");

  const findings: ForensicFinding[] = [
    {
      id: "1",
      category: "png_chunks",
      severity: "critical",
      certainty: "confirmed_structural_error",
      title: "CRC mismatch",
      evidence: "Bad CRC",
      byte_offset: 42,
      technical_explanation: "Details",
      limitation_note: "Note",
    },
    {
      id: "2",
      category: "jpeg_segments",
      severity: "info",
      certainty: "informational_observation",
      title: "Duplicate APP1",
      evidence: "2 APP1",
      byte_offset: null,
      technical_explanation: "Details",
      limitation_note: "Note",
    },
  ];

  const critOnly = filterForensicFindings(findings, {
    severityFilter: "critical",
    certaintyFilter: "all",
  });
  assert.equal(critOnly.length, 1);
  assert.equal(critOnly[0].id, "1");
});

test("JPEG segment formatting, PNG chunk CRC formatting, and signature mismatch presentation", () => {
  const segText = formatJpegSegmentLabel({
    index: 1,
    marker: "0xFFE1",
    name: "APP1",
    offset: 2,
    length: 120,
    classification: "EXIF",
    detail: "EXIF block",
  });
  assert.equal(segText, "#1 APP1 (0xFFE1) - EXIF · offset 2, 120 B");

  const validChunk: PngChunkRecord = {
    index: 0,
    chunk_type: "IHDR",
    offset: 8,
    length: 13,
    critical: true,
    expected_crc: "0x12345678",
    actual_crc: "0x12345678",
    crc_valid: true,
    detail: null,
  };
  assert.equal(formatPngChunkCrcStatus(validChunk).label, "CRC Valid");

  const badChunk: PngChunkRecord = {
    ...validChunk,
    crc_valid: false,
    actual_crc: "0xABCDEF00",
  };
  const badStatus = formatPngChunkCrcStatus(badChunk);
  assert.equal(badStatus.label, "CRC Failed");
  assert.match(badStatus.detail, /0x12345678 vs computed 0xABCDEF00/);

  const bothMismatch = getSignatureMismatchPresentation({
    magic_bytes_hex: "89 50 4e 47",
    detected_format: "PNG",
    expected_format_from_extension: "JPEG",
    expected_format_from_mime: "JPEG",
    extension_mismatch: true,
    mime_mismatch: true,
  });
  assert.equal(bothMismatch.label, "Extension & MIME Mismatch");
});

test("API error headings, partial analysis summary, and export filename helpers", () => {
  assert.equal(
    getForensicsErrorHeading("EMPTY_FILE", 400),
    "Empty File Uploaded"
  );
  assert.equal(
    getForensicsErrorHeading("FILE_TOO_LARGE", 413),
    "File Exceeds 10 MB Limit"
  );
  assert.equal(
    getForensicsErrorHeading("UNSUPPORTED_FILE_TYPE", 415),
    "Unrecognized or Unsupported File Type"
  );

  const partial = getPartialAnalysisSummary(
    makeForensicsResponse({
      status: "partial",
      metadata_anomalies: {
        exiftool_checked: false,
        dimension_discrepancies: [],
        timestamp_inconsistencies: [],
        identity_and_software_conflicts: [],
        orientation_conflicts: [],
      },
    })
  );
  assert.equal(partial.isPartial, true);
  assert.match(partial.label, /Image metadata extraction could not complete/i);

  assert.equal(
    buildForensicsExportFilename("corrupt shot.jpg"),
    "corrupt_shot_forensics.json"
  );
});
