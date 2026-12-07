import assert from "node:assert/strict";
import test from "node:test";
import { isBrowserPreviewableImage, isPdfFile } from "../src/lib/file-utils";
import {
  buildPdfCleanFormData,
  buildPdfComparisonExportFilename,
  buildPdfForensicsExportFilename,
  buildPdfInspectionExportFilename,
  filterPdfForensicFindings,
  filterPdfMetadataDiffEntries,
  filterPdfRawTags,
  formatPdfCompareValue,
  getPdfCategoryStatusPresentation,
  getPdfCleanErrorHeading,
  getPdfCleaningStatusPresentation,
  getPdfCompareErrorHeading,
  getPdfCompareVerdictPresentation,
  getPdfFindingCategoryLabel,
  getPdfForensicsErrorHeading,
  getPdfInspectErrorHeading,
  getPdfStructuralStatusPresentation,
  getPdfVerificationStatusPresentation,
  serializePdfTagValue,
} from "../src/lib/pdf-format";
import type {
  PdfCleanResponse,
  PdfCleanVerificationResult,
  PdfCompareResponse,
  PdfForensicFinding,
  PdfMetadataDiffEntry,
  PdfRawTag,
} from "../src/lib/pdf-types";

test("isPdfFile identifies PDF files and prevents browser raster preview", () => {
  assert.equal(isPdfFile({ name: "doc.pdf", type: "application/pdf" }), true);
  assert.equal(isPdfFile({ name: "CASE.PDF", type: "" }), true);
  assert.equal(isPdfFile({ name: "scan.jpg", type: "image/jpeg" }), false);
  assert.equal(
    isBrowserPreviewableImage({ name: "doc.pdf", type: "application/pdf" }),
    false
  );
});

test("PDF category and structural status presentations distinguish locked, absent, and corrupted states", () => {
  assert.equal(getPdfCategoryStatusPresentation("found").label, "Detected");
  assert.equal(
    getPdfCategoryStatusPresentation("not_present").label,
    "Not Present"
  );
  assert.equal(
    getPdfCategoryStatusPresentation("locked_encrypted").label,
    "Encrypted / Locked"
  );
  assert.equal(
    getPdfCategoryStatusPresentation("truncated").label,
    "Truncated (Bounded)"
  );

  assert.equal(
    getPdfStructuralStatusPresentation("intact").variant,
    "connected"
  );
  assert.equal(
    getPdfStructuralStatusPresentation("corrupted_or_truncated").variant,
    "offline"
  );
  assert.equal(
    getPdfStructuralStatusPresentation("encrypted_locked").label,
    "Password-Locked PDF"
  );
  assert.equal(
    getPdfStructuralStatusPresentation("signature_mismatch").label,
    "Extension or MIME Mismatch"
  );
});

test("filterPdfRawTags filters cleanly by group, classification, and query", () => {
  const tags: PdfRawTag[] = [
    {
      group: "DocInfo",
      name: "Author",
      qualified_name: "DocInfo:Author",
      value: "Alice Analyst",
      classification: "identifying",
      source: "pikepdf",
    },
    {
      group: "PDF",
      name: "PageCount",
      qualified_name: "PDF:PageCount",
      value: 12,
      classification: "technical",
      source: "pikepdf",
    },
    {
      group: "XMP-dc",
      name: "title",
      qualified_name: "XMP-dc:title",
      value: "Briefing Note",
      classification: "identifying",
      source: "pikepdf",
    },
  ];

  assert.equal(filterPdfRawTags(tags, { classification: "identifying" }).length, 2);
  assert.equal(filterPdfRawTags(tags, { group: "PDF" }).length, 1);
  assert.equal(filterPdfRawTags(tags, { query: "alice" }).length, 1);
  assert.equal(
    filterPdfRawTags(tags, { classification: "technical", query: "alice" }).length,
    0
  );
});

test("filterPdfForensicFindings filters by severity, certainty, and category", () => {
  const findings: PdfForensicFinding[] = [
    {
      id: "PDF_MISSING_EOF_MARKER",
      category: "pdf_structure",
      severity: "critical",
      certainty: "confirmed_structural_error",
      title: "Missing %%EOF",
      evidence: "No %%EOF",
      byte_offset: null,
      technical_explanation: "Truncated",
      limitation_note: "Note",
    },
    {
      id: "PDF_JAVASCRIPT_KEYS_PRESENT",
      category: "active_content_indicators",
      severity: "warning",
      certainty: "inconsistency_indicator",
      title: "JS Keys",
      evidence: "/JS found",
      byte_offset: 120,
      technical_explanation: "Non-executing indicator",
      limitation_note: "Not proof of malice",
    },
  ];

  assert.equal(
    filterPdfForensicFindings(findings, { severity: "critical" }).length,
    1
  );
  assert.equal(
    filterPdfForensicFindings(findings, {
      certainty: "inconsistency_indicator",
    }).length,
    1
  );
  assert.equal(
    getPdfFindingCategoryLabel("active_content_indicators"),
    "Action Indicators"
  );
});

test("error headings, filename builders, and tag serialization behave safely", () => {
  assert.equal(
    getPdfInspectErrorHeading("MALFORMED_PDF", 422),
    "Malformed or Corrupt PDF"
  );
  assert.equal(
    getPdfForensicsErrorHeading("FILE_TOO_LARGE", 413),
    "PDF Exceeds 10 MB Limit"
  );
  assert.equal(
    buildPdfInspectionExportFilename("my brief (v1).pdf"),
    "my_brief_v1_pdf_metadata.json"
  );
  assert.equal(
    buildPdfForensicsExportFilename("my brief (v1).pdf"),
    "my_brief_v1_pdf_forensics.json"
  );
  assert.equal(serializePdfTagValue(true), "Yes");
  assert.equal(serializePdfTagValue(["a", "b"]), "a, b");
  assert.equal(serializePdfTagValue(null), "-");
});

test("buildPdfCleanFormData defaults preserve attachments and never silently acknowledge signatures", () => {
  const file = new File([new Uint8Array([37, 80, 68, 70])], "sample.pdf", {
    type: "application/pdf",
  });
  const defaults = buildPdfCleanFormData(file);
  assert.equal(defaults.get("file"), file);
  assert.equal(defaults.get("remove_doc_info"), "true");
  assert.equal(defaults.get("remove_xmp"), "true");
  assert.equal(defaults.get("remove_additional_metadata_streams"), "true");
  assert.equal(defaults.get("remove_piece_info"), "true");
  assert.equal(defaults.get("remove_attachments"), "false");
  assert.equal(defaults.get("acknowledge_signature_invalidation"), "false");

  const custom = buildPdfCleanFormData(file, {
    remove_doc_info: false,
    remove_attachments: true,
    acknowledge_signature_invalidation: true,
  });
  assert.equal(custom.get("remove_doc_info"), "false");
  assert.equal(custom.get("remove_attachments"), "true");
  assert.equal(custom.get("acknowledge_signature_invalidation"), "true");
});

test("PDF cleaning and verification presentations distinguish verified, partial, and failed states", () => {
  const baseVerif: PdfCleanVerificationResult = {
    verified: true,
    status: "verified",
    page_count_preserved: true,
    original_page_count: 2,
    cleaned_page_count: 2,
    original_identifying_tag_count: 5,
    cleaned_identifying_tag_count: 0,
    original_attachment_count: 1,
    cleaned_attachment_count: 1,
    original_non_catalog_metadata_streams: 0,
    cleaned_non_catalog_metadata_streams: 0,
    original_piece_info_count: 0,
    cleaned_piece_info_count: 0,
    remaining_identifying_tags: [],
    non_incremental_verified: true,
    unverified_checks: [],
  };

  assert.equal(getPdfVerificationStatusPresentation(baseVerif).label, "Verified");
  assert.equal(
    getPdfVerificationStatusPresentation({
      ...baseVerif,
      verified: false,
      status: "partially_verified",
    }).variant,
    "checking"
  );
  assert.equal(
    getPdfVerificationStatusPresentation({
      ...baseVerif,
      verified: false,
      status: "failed",
    }).variant,
    "offline"
  );

  const mockClean = {
    cleaning_status: "cleaned_partial",
  } as unknown as PdfCleanResponse;
  assert.equal(
    getPdfCleaningStatusPresentation(mockClean).variant,
    "checking"
  );
  assert.equal(
    getPdfCleanErrorHeading("PDF_SIGNED_REQUIRES_ACKNOWLEDGMENT", 422),
    "Digital Signature Confirmation Required"
  );
  assert.equal(
    getPdfCleanErrorHeading("PDF_ENCRYPTED_PASSWORD_REQUIRED", 422),
    "Password-Protected PDF Cannot Be Cleaned"
  );
});

test("PDF compare helpers distinguish missing vs empty string and filter diffs accurately", () => {
  assert.equal(formatPdfCompareValue(null), "Missing");
  assert.equal(formatPdfCompareValue(undefined), "Missing");
  assert.equal(formatPdfCompareValue(""), '"" (empty string)');
  assert.equal(formatPdfCompareValue(false), "No");

  const entries: PdfMetadataDiffEntry[] = [
    {
      group: "DocInfo",
      name: "Author",
      qualified_name: "DocInfo:Author",
      occurrence: 1,
      change_type: "removed",
      classification: "identifying",
      value_a: "Alice",
      value_b: null,
    },
    {
      group: "PDF",
      name: "PageCount",
      qualified_name: "PDF:PageCount",
      occurrence: 1,
      change_type: "changed",
      classification: "technical",
      value_a: 1,
      value_b: 3,
    },
  ];
  assert.equal(
    filterPdfMetadataDiffEntries(entries, { classification: "identifying" })
      .length,
    1
  );
  assert.equal(
    filterPdfMetadataDiffEntries(entries, { group: "PDF" }).length,
    1
  );
  assert.equal(
    filterPdfMetadataDiffEntries(entries, { query: "alice" }).length,
    1
  );

  const mockComp = {
    verdict: "different_files_matching_structure",
  } as unknown as PdfCompareResponse;
  assert.match(
    getPdfCompareVerdictPresentation(mockComp).description,
    /does not establish identical visual page content/
  );
  assert.equal(
    getPdfCompareErrorHeading("MALFORMED_PDF", 422, "File B"),
    "File B: Malformed or Corrupt PDF"
  );
  assert.equal(
    buildPdfComparisonExportFilename("orig (1).pdf", "clean (2).pdf"),
    "orig_1_vs_clean_2_pdf_comparison.json"
  );
});
