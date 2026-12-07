import assert from "node:assert/strict";
import test from "node:test";
import {
  DOCX_MIME_TYPE,
  isBrowserPreviewableImage,
  isDocxFile,
  isPdfFile,
} from "../src/lib/file-utils";
import {
  buildDocxCleanFormData,
  buildDocxComparisonExportFilename,
  buildDocxForensicsExportFilename,
  buildDocxInspectionExportFilename,
  filterDocxForensicFindings,
  filterDocxMetadataDiffEntries,
  filterDocxRawTags,
  formatDocxCompareValue,
  formatDocxDiffEntryLabel,
  getDocxCategoryStatusPresentation,
  getDocxCleanErrorHeading,
  getDocxCleaningStatusPresentation,
  getDocxCompareErrorHeading,
  getDocxCompareVerdictPresentation,
  getDocxFindingCategoryLabel,
  getDocxForensicsErrorHeading,
  getDocxInspectErrorHeading,
  getDocxStructuralStatusPresentation,
  getDocxVerificationStatusPresentation,
  serializeDocxTagValue,
} from "../src/lib/docx-format";
import type {
  DocxCleanResponse,
  DocxCleanVerificationResult,
  DocxCompareResponse,
  DocxForensicFinding,
  DocxMetadataDiffEntry,
  DocxRawTag,
} from "../src/lib/docx-types";

test("isDocxFile distinguishes DOCX files from images, PDFs, DOCM, and legacy DOC", () => {
  assert.equal(
    isDocxFile({ name: "briefing.docx", type: DOCX_MIME_TYPE }),
    true
  );
  assert.equal(isDocxFile({ name: "REPORT.DOCX", type: "" }), true);
  assert.equal(
    isDocxFile({ name: "legacy.doc", type: "application/msword" }),
    false
  );
  assert.equal(
    isDocxFile({
      name: "macros.docm",
      type: "application/vnd.ms-word.document.macroEnabled.12",
    }),
    false
  );
  assert.equal(
    isDocxFile({ name: "case.pdf", type: "application/pdf" }),
    false
  );
  assert.equal(
    isPdfFile({ name: "briefing.docx", type: DOCX_MIME_TYPE }),
    false
  );
  assert.equal(
    isBrowserPreviewableImage({ name: "briefing.docx", type: DOCX_MIME_TYPE }),
    false
  );
});

test("DOCX category and structural status presentations map all states cleanly", () => {
  assert.equal(getDocxCategoryStatusPresentation("found").label, "Detected");
  assert.equal(
    getDocxCategoryStatusPresentation("not_present").label,
    "Not Present"
  );
  assert.equal(
    getDocxCategoryStatusPresentation("parse_error").variant,
    "offline"
  );
  assert.equal(
    getDocxCategoryStatusPresentation("truncated").variant,
    "checking"
  );

  assert.equal(getDocxStructuralStatusPresentation("intact").variant, "connected");
  assert.equal(
    getDocxStructuralStatusPresentation("minor_anomalies").variant,
    "checking"
  );
  assert.equal(
    getDocxStructuralStatusPresentation("corrupted_or_truncated").variant,
    "offline"
  );
  assert.equal(
    getDocxStructuralStatusPresentation("encrypted_locked").label,
    "Encrypted / Password-Protected"
  );
  assert.equal(
    getDocxStructuralStatusPresentation("signature_mismatch").label,
    "Extension or MIME Mismatch"
  );
  assert.equal(
    getDocxStructuralStatusPresentation("unsafe_archive").variant,
    "offline"
  );

  assert.equal(
    getDocxFindingCategoryLabel("active_content_indicators"),
    "Active Content"
  );
  assert.equal(
    getDocxFindingCategoryLabel("external_relationships"),
    "External Links"
  );
  assert.equal(
    getDocxFindingCategoryLabel("collaboration_artifacts"),
    "Collaboration Metadata"
  );
});

test("filterDocxRawTags filters by group, classification, and search query", () => {
  const tags: DocxRawTag[] = [
    {
      group: "Core",
      name: "creator",
      qualified_name: "Core:creator",
      value: "Alice Analyst",
      classification: "identifying",
      source: "opc_xml",
    },
    {
      group: "App",
      name: "Pages",
      qualified_name: "App:Pages",
      value: 4,
      classification: "technical",
      source: "opc_xml",
    },
    {
      group: "Custom",
      name: "CaseCode",
      qualified_name: "Custom:CaseCode",
      value: "MRL-42",
      classification: "identifying",
      source: "opc_xml",
    },
  ];

  assert.equal(filterDocxRawTags(tags, {}).length, 3);
  assert.equal(filterDocxRawTags(tags, { group: "Core" }).length, 1);
  assert.equal(
    filterDocxRawTags(tags, { classification: "identifying" }).length,
    2
  );
  assert.equal(
    filterDocxRawTags(tags, { classification: "technical" }).length,
    1
  );
  assert.equal(filterDocxRawTags(tags, { query: "mrl-42" }).length, 1);
  assert.equal(filterDocxRawTags(tags, { query: "alice" }).length, 1);
});

test("filterDocxForensicFindings filters by severity, certainty, and category", () => {
  const findings: DocxForensicFinding[] = [
    {
      id: "zip-crc",
      category: "zip_structure",
      severity: "critical",
      certainty: "confirmed_structural_error",
      title: "ZIP CRC-32 mismatch",
      evidence: "word/document.xml failed CRC check",
      part_path: "word/document.xml",
      technical_explanation: "ZIP CRC did not match entry bytes.",
      limitation_note: "Detected at container level.",
    },
    {
      id: "ext-unc",
      category: "external_relationships",
      severity: "warning",
      certainty: "inconsistency_indicator",
      title: "External UNC relationship target",
      evidence: "\\\\fileserver\\share\\template.dotx",
      part_path: "word/_rels/settings.xml.rels",
      technical_explanation: "UNC target detected without fetching remote content.",
      limitation_note: "Target reachability is never probed.",
    },
    {
      id: "sig-info",
      category: "digital_signatures",
      severity: "info",
      certainty: "informational_observation",
      title: "XML signature parts present",
      evidence: "_xmlsignatures/sig1.xml",
      part_path: "_xmlsignatures/sig1.xml",
      technical_explanation: "Signature structure detected in archive.",
      limitation_note: "Cryptographic certificate validation is not performed.",
    },
  ];

  assert.equal(filterDocxForensicFindings(findings, {}).length, 3);
  assert.equal(
    filterDocxForensicFindings(findings, { severity: "critical" }).length,
    1
  );
  assert.equal(
    filterDocxForensicFindings(findings, {
      certainty: "inconsistency_indicator",
    }).length,
    1
  );
  assert.equal(
    filterDocxForensicFindings(findings, { category: "digital_signatures" })
      .length,
    1
  );
});

test("DOCX error headings, filename builders, and tag serialization work safely", () => {
  assert.equal(
    getDocxInspectErrorHeading("LEGACY_DOC_UNSUPPORTED", 415),
    "Legacy Binary Word (.doc) Not Supported"
  );
  assert.equal(
    getDocxInspectErrorHeading("DOCM_UNSUPPORTED_FILE_TYPE", 415),
    "Macro-Enabled Document (.docm) Rejected"
  );
  assert.equal(
    getDocxInspectErrorHeading("DOCX_ENCRYPTED_PASSWORD_REQUIRED", 422),
    "Encrypted DOCX Requires Password"
  );
  assert.equal(
    getDocxInspectErrorHeading("DOCX_UNSAFE_XML", 422),
    "DOCX Security Guardrail Triggered"
  );
  assert.equal(
    getDocxForensicsErrorHeading("MALFORMED_DOCX", 422),
    "Malformed ZIP Container"
  );
  assert.equal(
    getDocxForensicsErrorHeading("FILE_TOO_LARGE", 413),
    "DOCX Exceeds 10 MB Limit"
  );
  assert.equal(
    buildDocxInspectionExportFilename("client contract (v2).docx"),
    "client_contract_v2_docx_metadata.json"
  );
  assert.equal(
    buildDocxForensicsExportFilename("client contract (v2).docx"),
    "client_contract_v2_docx_forensics.json"
  );
  assert.equal(serializeDocxTagValue(true), "Yes");
  assert.equal(serializeDocxTagValue(false), "No");
  assert.equal(serializeDocxTagValue(["alpha", "beta"]), "alpha, beta");
  assert.equal(serializeDocxTagValue(null), "-");
});

test("buildDocxCleanFormData preserves customXml, comments, tracked changes, embeddings, and signature ack by default", () => {
  const file = new File([new Uint8Array([80, 75, 3, 4])], "contract.docx", {
    type: DOCX_MIME_TYPE,
  });
  const defaults = buildDocxCleanFormData(file);
  assert.equal(defaults.get("file"), file);
  assert.equal(defaults.get("remove_core_properties"), "true");
  assert.equal(defaults.get("remove_app_properties"), "true");
  assert.equal(defaults.get("remove_custom_properties"), "true");
  assert.equal(defaults.get("remove_thumbnail"), "true");
  assert.equal(defaults.get("strip_rsids"), "true");
  assert.equal(defaults.get("remove_custom_xml"), "false");
  assert.equal(defaults.get("remove_comments"), "false");
  assert.equal(defaults.get("anonymize_revision_metadata"), "false");
  assert.equal(defaults.get("remove_embeddings"), "false");
  assert.equal(defaults.get("acknowledge_signature_invalidation"), "false");

  const custom = buildDocxCleanFormData(file, {
    remove_core_properties: false,
    remove_custom_xml: true,
    remove_comments: true,
    anonymize_revision_metadata: true,
    remove_embeddings: true,
    acknowledge_signature_invalidation: true,
  });
  assert.equal(custom.get("remove_core_properties"), "false");
  assert.equal(custom.get("remove_custom_xml"), "true");
  assert.equal(custom.get("remove_comments"), "true");
  assert.equal(custom.get("anonymize_revision_metadata"), "true");
  assert.equal(custom.get("remove_embeddings"), "true");
  assert.equal(custom.get("acknowledge_signature_invalidation"), "true");
});

test("DOCX cleaning status, verification status, and error headings distinguish partial, clean, and signed errors", () => {
  const cleanVerified = {
    cleaning_status: "cleaned_verified",
  } as unknown as DocxCleanResponse;
  const cleanPartial = {
    cleaning_status: "cleaned_partial",
  } as unknown as DocxCleanResponse;
  assert.equal(
    getDocxCleaningStatusPresentation(cleanVerified).variant,
    "connected"
  );
  assert.equal(
    getDocxCleaningStatusPresentation(cleanPartial).variant,
    "checking"
  );

  const baseVerif: DocxCleanVerificationResult = {
    verified: true,
    status: "verified_clean",
    main_text_preserved: true,
    original_text_sha256: "a".repeat(64),
    cleaned_text_sha256: "a".repeat(64),
    original_identifying_tag_count: 8,
    cleaned_identifying_tag_count: 0,
    original_custom_xml_count: 1,
    cleaned_custom_xml_count: 1,
    original_embedding_count: 0,
    cleaned_embedding_count: 0,
    remaining_identifying_tags: [],
    unverified_checks: [],
  };
  assert.equal(
    getDocxVerificationStatusPresentation(baseVerif).label,
    "Verified Clean"
  );
  assert.equal(
    getDocxVerificationStatusPresentation({
      ...baseVerif,
      verified: false,
      status: "remaining_metadata_detected",
    }).variant,
    "checking"
  );
  assert.equal(
    getDocxVerificationStatusPresentation({
      ...baseVerif,
      verified: false,
      status: "verification_inconclusive",
    }).variant,
    "checking"
  );
  assert.equal(
    getDocxVerificationStatusPresentation({
      ...baseVerif,
      verified: false,
      status: "verification_failed",
    }).variant,
    "offline"
  );

  assert.equal(
    getDocxCleanErrorHeading("DOCX_SIGNED_REQUIRES_ACKNOWLEDGMENT", 422),
    "Digital Signature Confirmation Required"
  );
  assert.equal(
    getDocxCleanErrorHeading("DOCX_ENCRYPTED_PASSWORD_REQUIRED", 422),
    "Encrypted DOCX Cannot Be Cleaned"
  );
  assert.equal(
    getDocxCleanErrorHeading("POST_CLEAN_VERIFICATION_FAILED", 502),
    "DOCX Cleaning Failed"
  );
});

test("DOCX comparison verdicts, duplicate occurrence labels, value formatting, and filters behave accurately", () => {
  assert.equal(
    getDocxCompareVerdictPresentation({
      verdict: "binary_identical",
    } as unknown as DocxCompareResponse).variant,
    "connected"
  );
  assert.equal(
    getDocxCompareVerdictPresentation({
      verdict: "different_files_same_text_same_metadata",
    } as unknown as DocxCompareResponse).label,
    "Different Bytes · Same Text & Metadata"
  );
  assert.equal(
    getDocxCompareVerdictPresentation({
      verdict: "different_files_same_text_different_metadata",
    } as unknown as DocxCompareResponse).variant,
    "checking"
  );
  assert.equal(
    getDocxCompareVerdictPresentation({
      verdict: "different_files_different_text_different_metadata",
    } as unknown as DocxCompareResponse).label,
    "Different Text & Different Metadata"
  );

  assert.equal(
    getDocxCompareErrorHeading("MALFORMED_DOCX", 422, "File A"),
    "File A: Malformed or Corrupt DOCX"
  );
  assert.equal(
    getDocxCompareErrorHeading("DOCX_UNSAFE_XML", 422, "File B"),
    "File B: DOCX Security Guardrail Triggered"
  );

  assert.equal(formatDocxCompareValue(null), "Missing");
  assert.equal(formatDocxCompareValue(""), '"" (empty string)');
  assert.equal(formatDocxCompareValue("abc"), '"abc"');
  assert.equal(formatDocxCompareValue(false), "No");
  assert.equal(formatDocxCompareValue(["tag1", "tag2"]), '"tag1", "tag2"');

  const entries: DocxMetadataDiffEntry[] = [
    {
      group: "Collaboration",
      name: "CommentAuthor",
      qualified_name: "Collaboration:CommentAuthor",
      occurrence: 1,
      change_type: "removed",
      classification: "identifying",
      value_a: "Alice",
      value_b: null,
    },
    {
      group: "Collaboration",
      name: "CommentAuthor",
      qualified_name: "Collaboration:CommentAuthor",
      occurrence: 2,
      change_type: "changed",
      classification: "identifying",
      value_a: "Bob",
      value_b: "Carol",
    },
    {
      group: "App",
      name: "Pages",
      qualified_name: "App:Pages",
      occurrence: 1,
      change_type: "identical",
      classification: "technical",
      value_a: 3,
      value_b: 3,
    },
  ];

  assert.equal(
    formatDocxDiffEntryLabel(entries[0]),
    "Collaboration:CommentAuthor"
  );
  assert.equal(
    formatDocxDiffEntryLabel(entries[1]),
    "Collaboration:CommentAuthor (#2)"
  );
  assert.equal(filterDocxMetadataDiffEntries(entries, {}).length, 3);
  assert.equal(
    filterDocxMetadataDiffEntries(entries, { classification: "identifying" })
      .length,
    2
  );
  assert.equal(
    filterDocxMetadataDiffEntries(entries, { query: "(#2)" }).length,
    1
  );
  assert.equal(
    buildDocxComparisonExportFilename("draft (v1).docx", "cleaned.docx"),
    "draft_v1_vs_cleaned_docx_comparison.json"
  );
});
