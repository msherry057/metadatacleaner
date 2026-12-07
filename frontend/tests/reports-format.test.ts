import assert from "node:assert/strict";
import test from "node:test";
import type {
  DocxCleanResponse,
  DocxForensicsResponse,
  DocxInspectionResponse,
} from "../src/lib/docx-types";
import type { ImageInspectionResponse } from "../src/lib/inspect-types";
import type {
  PdfCleanResponse,
  PdfForensicsResponse,
  PdfInspectionResponse,
} from "../src/lib/pdf-types";
import type { ImageProvenanceResponse } from "../src/lib/provenance-types";
import {
  buildClientReportFilename,
  buildReportExportPayload,
  canExportReportType,
  extractDocxContextMismatch,
  extractPdfContextMismatch,
  extractPrimaryInspectionContextMismatch,
  formatBytesCompact,
  getDocxModuleStatuses,
  getIncludedAnyModules,
  getIncludedModules,
  getModuleStatuses,
  getPdfModuleStatuses,
  getReportAvailabilityReason,
  getUnexecutedAnyModules,
  getUnexecutedModules,
  isDocxReportType,
  isPdfReportType,
  parseContentDispositionFilename,
  resolveReportPrimaryIdentity,
} from "../src/lib/reports-format";
import type {
  WorkspaceAllReportResults,
  WorkspaceReportResults,
} from "../src/lib/reports-types";

function makeInspectionResponse(
  filename = "evidence.jpg"
): ImageInspectionResponse {
  return {
    status: "ok",
    engine: {
      name: "ExifTool",
      version: "13.0",
      status: "ok",
    },
    file: {
      filename,
      declared_extension: ".jpg",
      detected_format: "JPEG",
      mime_type: "image/jpeg",
      size_bytes: 2048,
      width: 800,
      height: 600,
    },
    categories: {
      exif: {
        status: "found",
        camera_make: "ExampleCam",
        camera_model: "M1",
        lens_info: null,
        exposure_time: "1/100",
        aperture: "2.8",
        iso: 100,
        focal_length: "35 mm",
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
        compression: "JPEG",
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
    tag_groups: ["EXIF"],
    raw_tags: [
      {
        group: "EXIF",
        name: "Make",
        qualified_name: "EXIF:Make",
        value: "ExampleCam",
      },
    ],
    counts: {
      total_tags: 1,
      group_count: 1,
      tags_by_group: { EXIF: 1 },
      categories_present: ["exif", "technical"],
    },
    warnings: [],
    unsupported_or_unreadable: [],
  };
}

function makeProvenanceResponse(
  filename = "evidence.jpg",
  sha256 = "b".repeat(64)
): ImageProvenanceResponse {
  return {
    status: "ok",
    engine: {
      name: "c2pa-python",
      version: "0.39.0",
      sdk_version: "0.39.0",
      status: "ok",
    },
    file: {
      filename,
      declared_extension: ".jpg",
      detected_format: "JPEG",
      mime_type: "image/jpeg",
      size_bytes: 2048,
      width: 800,
      height: 600,
    },
    sha256,
    c2pa_present: false,
    is_embedded: null,
    remote_manifest_url: null,
    verification_status: "not_present",
    verdict_summary: "No C2PA Content Credentials detected.",
    signature: {
      status: "not_present",
      claim_signature_valid: false,
      data_hash_valid: null,
      algorithm: null,
      signed_at: null,
      timestamp_authority: null,
    },
    certificate_trust: {
      trust_status: "not_present",
      trust_mode: "offline_configured_anchors",
      revocation_status: "not_applicable",
      network_ocsp_enabled: false,
      remote_manifest_fetch_enabled: false,
      issuer: null,
      subject: null,
      common_name: null,
      serial_number: null,
      valid_from: null,
      valid_to: null,
      validation_codes: [],
    },
    manifest: null,
    supplementary_metadata_signals: {
      checked: true,
      source: "ExifTool",
      signals: [],
      note: "No signals",
    },
    warnings: [],
    limitations: [],
  };
}

const EMPTY_RESULTS: WorkspaceReportResults = {
  inspection: null,
  cleaning: null,
  comparison: null,
  provenance: null,
  forensics: null,
};

test("reports eligibility requires at least one module for combined and matching module for single-type", () => {
  assert.equal(canExportReportType("combined", EMPTY_RESULTS), false);
  assert.equal(canExportReportType("inspection", EMPTY_RESULTS), false);
  assert.match(
    getReportAvailabilityReason("combined", EMPTY_RESULTS) ?? "",
    /Run at least one analysis module/
  );
  assert.match(
    getReportAvailabilityReason("forensics", EMPTY_RESULTS) ?? "",
    /No Forensics result is available/
  );

  const partialResults: WorkspaceReportResults = {
    ...EMPTY_RESULTS,
    inspection: makeInspectionResponse(),
  };
  assert.equal(canExportReportType("combined", partialResults), true);
  assert.equal(canExportReportType("inspection", partialResults), true);
  assert.equal(canExportReportType("provenance", partialResults), false);
  assert.equal(getReportAvailabilityReason("combined", partialResults), null);
});

test("getIncludedModules and getUnexecutedModules preserve canonical module order", () => {
  const results: WorkspaceReportResults = {
    ...EMPTY_RESULTS,
    provenance: makeProvenanceResponse(),
    inspection: makeInspectionResponse(),
  };

  const combinedIncluded = getIncludedModules("combined", results);
  assert.deepEqual(combinedIncluded, ["inspection", "provenance"]);
  assert.deepEqual(getUnexecutedModules(combinedIncluded), [
    "cleaning",
    "comparison",
    "forensics",
  ]);

  const singleIncluded = getIncludedModules("provenance", results);
  assert.deepEqual(singleIncluded, ["provenance"]);
  assert.deepEqual(getUnexecutedModules(singleIncluded), [
    "inspection",
    "cleaning",
    "comparison",
    "forensics",
  ]);
});

test("buildReportExportPayload isolates single-module payloads and validates optional primary SHA-256", () => {
  const computedSha = "c".repeat(64);
  const results: WorkspaceReportResults = {
    ...EMPTY_RESULTS,
    inspection: makeInspectionResponse(),
    provenance: makeProvenanceResponse("evidence.jpg", "d".repeat(64)),
  };

  // Single inspection export must omit provenance and accept computed SHA-256.
  const singlePayload = buildReportExportPayload(
    "inspection",
    "pdf",
    results,
    computedSha
  );
  assert.equal(singlePayload.report_type, "inspection");
  assert.equal(singlePayload.format, "pdf");
  assert.ok(singlePayload.inspection);
  assert.equal(singlePayload.provenance, undefined);
  assert.equal(singlePayload.primary_file_sha256, computedSha);

  // Combined export prefers backend provenance SHA-256 over computed hash.
  const combinedPayload = buildReportExportPayload(
    "combined",
    "json",
    results,
    computedSha
  );
  assert.ok(combinedPayload.inspection);
  assert.ok(combinedPayload.provenance);
  assert.equal(combinedPayload.primary_file_sha256, "d".repeat(64));

  // Invalid non-hex computed SHA-256 is safely omitted.
  const inspectionOnlyPayload = buildReportExportPayload(
    "inspection",
    "csv",
    { ...EMPTY_RESULTS, inspection: makeInspectionResponse() },
    "not-a-valid-sha256"
  );
  assert.equal(inspectionOnlyPayload.primary_file_sha256, undefined);
});

test("resolveReportPrimaryIdentity falls back honestly when SHA-256 is unavailable", () => {
  const results: WorkspaceReportResults = {
    ...EMPTY_RESULTS,
    inspection: makeInspectionResponse("sample-photo.jpg"),
  };
  const identity = resolveReportPrimaryIdentity(results, ["inspection"], null);
  assert.equal(identity.filename, "sample-photo.jpg");
  assert.equal(identity.sha256, null);
});

test("getModuleStatuses reports accurate availability across all 5 modules", () => {
  const statuses = getModuleStatuses({
    ...EMPTY_RESULTS,
    inspection: makeInspectionResponse("scan.jpg"),
  });
  assert.equal(statuses.length, 5);
  assert.equal(statuses[0]?.id, "inspection");
  assert.equal(statuses[0]?.available, true);
  assert.equal(statuses[0]?.primaryFilename, "scan.jpg");
  assert.equal(statuses[2]?.id, "comparison");
  assert.equal(statuses[2]?.available, false);
});

test("extractPrimaryInspectionContextMismatch detects different filenames across session modules", () => {
  assert.equal(
    extractPrimaryInspectionContextMismatch({
      ...EMPTY_RESULTS,
      inspection: makeInspectionResponse("a.jpg"),
      provenance: makeProvenanceResponse("a.jpg"),
    }),
    false
  );
  assert.equal(
    extractPrimaryInspectionContextMismatch({
      ...EMPTY_RESULTS,
      inspection: makeInspectionResponse("a.jpg"),
      provenance: makeProvenanceResponse("b.jpg"),
    }),
    true
  );
});

test("buildClientReportFilename, parseContentDispositionFilename, and formatBytesCompact format safely", () => {
  assert.equal(
    buildClientReportFilename("vacation photo (1).jpg", "combined", "pdf"),
    "vacation_photo_1_combined_report.pdf"
  );
  assert.equal(
    parseContentDispositionFilename(
      `attachment; filename="scan_combined_report.pdf"; filename*=UTF-8''scan_combined_report.pdf`
    ),
    "scan_combined_report.pdf"
  );
  assert.equal(
    parseContentDispositionFilename('attachment; filename="plain.csv"'),
    "plain.csv"
  );
  assert.equal(parseContentDispositionFilename(null), null);
  assert.equal(formatBytesCompact(512), "512 B");
  assert.equal(formatBytesCompact(2048), "2.0 KB");
  assert.equal(formatBytesCompact(null), "-");
});

function makePdfInspectionResponse(
  filename = "document.pdf",
  sha256 = "a".repeat(64)
): PdfInspectionResponse {
  return {
    status: "ok",
    engine: {
      name: "pikepdf",
      pikepdf_version: "10.18.3",
      exiftool_version: null,
      status: "ok",
    },
    file: {
      filename,
      declared_extension: ".pdf",
      mime_type: "application/pdf",
      size_bytes: 4096,
      sha256,
      pdf_version: "1.7",
      header_offset: 0,
      page_count: 3,
      page_count_exceeds_limit: false,
      is_linearized: false,
    },
    security: {
      is_encrypted: false,
      encryption_filter: null,
      encryption_version: null,
      encryption_revision: null,
      key_length_bits: null,
      password_required_to_open: false,
      permissions: {
        accessibility: true,
        extract: true,
        modify_annotation: true,
        modify_assembly: true,
        modify_form: true,
        modify_other: true,
        print_lowres: true,
        print_highres: true,
      },
      has_digital_signatures: false,
      signature_count: 0,
      signature_fields: [],
      signatures: [],
    },
    doc_info: {
      status: "found",
      title: "Sample",
      author: "Alice",
      subject: null,
      keywords: [],
      creator: null,
      producer: null,
      creation_date: null,
      modification_date: null,
      trapped: null,
      custom_properties: {},
    },
    xmp: {
      status: "not_present",
      present: false,
      packet_bytes: 0,
      truncated: false,
      namespaces: [],
      parsed_fields: {},
      parse_warnings: [],
    },
    embedded_files: {
      status: "not_present",
      count: 0,
      truncated: false,
      files: [],
    },
    metadata_streams: [],
    raw_tags: [],
    counts: {
      total_tags: 2,
      identifying_tags: 2,
      technical_tags: 0,
      objects_scanned: 5,
      object_scan_truncated: false,
      non_catalog_metadata_streams: 0,
      piece_info_count: 0,
      raw_tags_truncated: false,
    },
    warnings: [],
    limitations: [],
  };
}

function makePdfCleanResponse(
  filename = "document.pdf",
  sha256 = "b".repeat(64)
): PdfCleanResponse {
  return {
    original_filename: filename,
    cleaned_filename: "document_cleaned.pdf",
    original_size_bytes: 4096,
    cleaned_size_bytes: 3200,
    original_sha256: sha256,
    cleaned_sha256: "c".repeat(64),
    cleaning_status: "cleaned_verified",
    engine: {
      name: "pikepdf",
      pikepdf_version: "10.18.3",
      exiftool_version: null,
      status: "ok",
    },
    options_applied: {
      doc_info_cleared: true,
      catalog_xmp_cleared: true,
      object_xmp_streams_cleared: true,
      piece_info_cleared: true,
      embedded_files_removed: false,
      rebuilt_non_incremental: true,
    },
    signature_impact: {
      had_signatures: false,
      signature_count_before: 0,
      acknowledged_invalidation: false,
      signatures_stripped_or_invalidated: false,
      note: "No digital signatures detected.",
    },
    verification: {
      verified: true,
      status: "verified_clean",
      page_count_preserved: true,
      original_page_count: 3,
      cleaned_page_count: 3,
      original_identifying_tag_count: 2,
      cleaned_identifying_tag_count: 0,
      original_attachment_count: 0,
      cleaned_attachment_count: 0,
      original_non_catalog_metadata_streams: 0,
      cleaned_non_catalog_metadata_streams: 0,
      original_piece_info_count: 0,
      cleaned_piece_info_count: 0,
      remaining_identifying_tags: [],
      non_incremental_verified: true,
      unverified_checks: [],
    },
    warnings: [],
    limitations: [],
    download: {
      download_token: "tok",
      download_url: "/api/v1/clean/download/tok",
      filename: "document_cleaned.pdf",
      mime_type: "application/pdf",
      size_bytes: 3200,
      expires_in_seconds: 600,
    },
  };
}

function makePdfForensicsResponse(
  filename = "document.pdf",
  sha256 = "e".repeat(64)
): PdfForensicsResponse {
  return {
    status: "ok",
    structural_status: "intact",
    file: {
      filename,
      declared_extension: ".pdf",
      mime_type: "application/pdf",
      size_bytes: 4096,
      sha256,
      pdf_version: "1.7",
      header_offset: 0,
      page_count: 3,
      page_count_exceeds_limit: false,
      is_linearized: false,
    },
    signature_analysis: {
      magic_bytes_hex: "255044462d",
      header_offset: 0,
      header_version: "1.7",
      extension_matches: true,
      declared_mime_matches: true,
      eof_marker_count: 1,
      startxref_offsets: [3800],
      trailing_bytes_after_last_eof: 0,
    },
    topology: {
      has_xref_table: true,
      has_xref_streams: false,
      has_object_streams: false,
      incremental_update_count: 0,
      object_count: 10,
      objects_scanned: 10,
      scan_truncated: false,
      is_linearized: false,
    },
    indicators: {
      is_encrypted: false,
      password_required_to_open: false,
      has_signatures: false,
      signatures: [],
      embedded_file_count: 0,
      embedded_file_names: [],
      metadata_streams: [],
      piece_info_objects: 0,
      has_javascript_keys: false,
      has_open_action: false,
      has_additional_actions: false,
      has_launch_action: false,
      has_uri_action: false,
      uri_target_count: 0,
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
  };
}

test("PDF report availability, domain isolation, and filename generation work properly", () => {
  const mixedResults: WorkspaceAllReportResults = {
    ...EMPTY_RESULTS,
    inspection: makeInspectionResponse("image.jpg"),
    pdf_inspection: makePdfInspectionResponse("report.pdf", "a".repeat(64)),
    pdf_cleaning: makePdfCleanResponse("report.pdf", "a".repeat(64)),
    pdf_comparison: null,
    pdf_forensics: null,
    docx_inspection: null,
    docx_cleaning: null,
    docx_comparison: null,
    docx_forensics: null,
  };

  assert.equal(isPdfReportType("pdf_combined"), true);
  assert.equal(isPdfReportType("combined"), false);

  const pdfStatuses = getPdfModuleStatuses(mixedResults);
  assert.equal(pdfStatuses.length, 4);
  assert.equal(pdfStatuses[0]?.available, true);
  assert.equal(pdfStatuses[1]?.available, true);
  assert.equal(pdfStatuses[2]?.available, false);
  assert.equal(pdfStatuses[3]?.available, false);

  const includedPdf = getIncludedAnyModules("pdf_combined", mixedResults);
  assert.deepEqual(includedPdf, ["pdf_inspection", "pdf_cleaning"]);
  assert.deepEqual(getUnexecutedAnyModules("pdf_combined", includedPdf), [
    "pdf_comparison",
    "pdf_forensics",
  ]);
  assert.equal(canExportReportType("pdf_combined", mixedResults), true);
  assert.equal(canExportReportType("pdf_forensics", mixedResults), false);
  assert.ok(
    getReportAvailabilityReason("pdf_forensics", mixedResults)?.includes(
      "PDF Forensics"
    )
  );

  // PDF combined payload must never leak image payloads, and vice versa
  const pdfPayload = buildReportExportPayload("pdf_combined", "pdf", mixedResults);
  assert.equal(pdfPayload.report_type, "pdf_combined");
  assert.ok(pdfPayload.pdf_inspection);
  assert.ok(pdfPayload.pdf_cleaning);
  assert.equal(pdfPayload.inspection, undefined);
  assert.equal(pdfPayload.primary_file_sha256, "a".repeat(64));

  const imagePayload = buildReportExportPayload("combined", "json", mixedResults);
  assert.equal(imagePayload.report_type, "combined");
  assert.ok(imagePayload.inspection);
  assert.equal(imagePayload.pdf_inspection, undefined);
  assert.equal(imagePayload.pdf_cleaning, undefined);

  assert.equal(
    extractPdfContextMismatch({
      pdf_inspection: makePdfInspectionResponse("one.pdf"),
      pdf_cleaning: makePdfCleanResponse("one.pdf"),
      pdf_comparison: null,
      pdf_forensics: makePdfForensicsResponse("two.pdf"),
    }),
    true
  );
  assert.equal(
    buildClientReportFilename("my document (v2).pdf", "pdf_combined", "pdf"),
    "my_document_v2_pdf_combined_report.pdf"
  );
});

function makeDocxInspectionResponse(
  filename = "brief.docx",
  sha256 = "d".repeat(64)
): DocxInspectionResponse {
  return {
    status: "ok",
    engine: {
      name: "zipfile+defusedxml",
      python_version: "3.12.0",
      defusedxml_version: "0.7.1",
      status: "ok",
    },
    file: {
      filename,
      declared_extension: ".docx",
      mime_type:
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
      size_bytes: 4096,
      sha256,
      entry_count: 10,
      total_uncompressed_bytes: 8192,
      main_part_path: "word/document.xml",
      main_content_type:
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml",
    },
    security: {
      has_digital_signatures: false,
      signature_count: 0,
      signature_parts: [],
      has_macros_or_activex: false,
      doc_protection_flags: [],
    },
    core_properties: {
      status: "found",
      title: "Sample",
      subject: null,
      creator: "Alice",
      keywords: [],
      description: null,
      last_modified_by: null,
      revision: null,
      created: null,
      modified: null,
      last_printed: null,
      category: null,
      content_status: null,
      identifier: null,
      language: null,
      version: null,
    },
    app_properties: {
      status: "found",
      application: "Word",
      app_version: null,
      company: "Lab",
      manager: null,
      template: null,
      total_time_minutes: null,
      pages: 1,
      words: 10,
      characters: 60,
      characters_with_spaces: null,
      lines: null,
      paragraphs: null,
      doc_security: null,
      hyperlink_base: null,
      shared_doc: null,
    },
    custom_properties: {
      status: "not_present",
      count: 0,
      truncated: false,
      properties: [],
    },
    collaboration: {
      comment_count: 0,
      comment_authors: [],
      tracked_change_count: 0,
      tracked_change_authors: [],
      rsid_count: 1,
      rsid_root: null,
      has_people_part: false,
      doc_var_count: 0,
    },
    embedded_resources: [],
    external_relationships: [],
    raw_tags: [],
    counts: {
      total_tags: 8,
      identifying_tags: 3,
      technical_tags: 5,
      custom_xml_parts: 0,
      embedded_objects: 0,
      external_relationships: 0,
      raw_tags_truncated: false,
    },
    warnings: [],
    limitations: [],
  };
}

function makeDocxCleanResponse(
  filename = "brief.docx",
  sha256 = "d".repeat(64)
): DocxCleanResponse {
  return {
    original_filename: filename,
    cleaned_filename: "brief_cleaned.docx",
    original_size_bytes: 4096,
    cleaned_size_bytes: 3200,
    original_sha256: sha256,
    cleaned_sha256: "e".repeat(64),
    cleaning_status: "cleaned_verified",
    engine: {
      name: "zipfile+defusedxml",
      python_version: "3.12.0",
      defusedxml_version: "0.7.1",
      status: "ok",
    },
    options_applied: {
      core_properties_cleared: true,
      app_properties_cleared: true,
      custom_properties_removed: true,
      thumbnail_removed: true,
      custom_xml_removed: false,
      rsids_stripped: true,
      comments_removed: false,
      revision_metadata_anonymized: false,
      embeddings_removed: false,
      rebuilt_package: true,
    },
    signature_impact: {
      had_signatures: false,
      signature_count_before: 0,
      acknowledged_invalidation: false,
      signatures_stripped_or_invalidated: false,
      note: "No XML digital signatures detected.",
    },
    verification: {
      verified: true,
      status: "verified_clean",
      main_text_preserved: true,
      original_text_sha256: "f".repeat(64),
      cleaned_text_sha256: "f".repeat(64),
      original_identifying_tag_count: 3,
      cleaned_identifying_tag_count: 0,
      original_custom_xml_count: 0,
      cleaned_custom_xml_count: 0,
      original_embedding_count: 0,
      cleaned_embedding_count: 0,
      remaining_identifying_tags: [],
      unverified_checks: [],
    },
    warnings: [],
    limitations: [],
    download: {
      download_token: "tok123",
      download_url: "/api/v1/clean/download/tok123",
      filename: "brief_cleaned.docx",
      mime_type:
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
      size_bytes: 3200,
      expires_in_seconds: 900,
    },
  };
}

function makeDocxForensicsResponse(
  filename = "brief.docx",
  sha256 = "d".repeat(64)
): DocxForensicsResponse {
  return {
    status: "ok",
    structural_status: "intact",
    file: {
      filename,
      declared_extension: ".docx",
      mime_type:
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
      size_bytes: 4096,
      sha256,
      entry_count: 10,
      total_uncompressed_bytes: 8192,
      main_part_path: "word/document.xml",
      main_content_type:
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml",
    },
    zip_structure: {
      magic_bytes_hex: "504b0304",
      extension_matches: true,
      declared_mime_matches: true,
      entry_count: 10,
      total_compressed_bytes: 3500,
      total_uncompressed_bytes: 8192,
      max_entry_ratio: 2.34,
      leading_bytes_before_zip: 0,
      trailing_bytes_after_eocd: 0,
      has_encrypted_entries: false,
      crc_errors: [],
    },
    opc_topology: {
      has_content_types: true,
      has_root_rels: true,
      has_main_document: true,
      main_part_path: "word/document.xml",
      orphan_parts: [],
      missing_relationship_targets: [],
      core_props_present: true,
      app_props_present: true,
      custom_props_present: false,
      custom_xml_parts: 0,
      signature_parts: [],
    },
    indicators: {
      has_macros_or_vba: false,
      has_activex: false,
      has_external_relationships: false,
      external_relationship_targets: [],
      has_unc_external_targets: false,
      has_remote_template: false,
      has_dde_or_external_fields: false,
      embedded_object_count: 0,
      embedded_object_paths: [],
      comment_count: 0,
      tracked_change_count: 0,
      rsid_count: 1,
      has_signatures: false,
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
  };
}

test("DOCX report availability, domain isolation, context mismatch, and filename generation work properly", () => {
  const mixedResults: WorkspaceAllReportResults = {
    ...EMPTY_RESULTS,
    inspection: makeInspectionResponse("image.jpg"),
    pdf_inspection: makePdfInspectionResponse("doc.pdf", "a".repeat(64)),
    pdf_cleaning: null,
    pdf_comparison: null,
    pdf_forensics: null,
    docx_inspection: makeDocxInspectionResponse("brief.docx", "d".repeat(64)),
    docx_cleaning: makeDocxCleanResponse("brief.docx", "d".repeat(64)),
    docx_comparison: null,
    docx_forensics: null,
  };

  assert.equal(isDocxReportType("docx_combined"), true);
  assert.equal(isDocxReportType("pdf_combined"), false);
  assert.equal(isDocxReportType("combined"), false);

  const docxStatuses = getDocxModuleStatuses(mixedResults);
  assert.equal(docxStatuses.length, 4);
  assert.equal(docxStatuses[0]?.available, true);
  assert.equal(docxStatuses[1]?.available, true);
  assert.equal(docxStatuses[2]?.available, false);
  assert.equal(docxStatuses[3]?.available, false);

  const includedDocx = getIncludedAnyModules("docx_combined", mixedResults);
  assert.deepEqual(includedDocx, ["docx_inspection", "docx_cleaning"]);
  assert.deepEqual(getUnexecutedAnyModules("docx_combined", includedDocx), [
    "docx_comparison",
    "docx_forensics",
  ]);
  assert.equal(canExportReportType("docx_combined", mixedResults), true);
  assert.equal(canExportReportType("docx_forensics", mixedResults), false);
  assert.ok(
    getReportAvailabilityReason("docx_forensics", mixedResults)?.includes(
      "DOCX Forensics"
    )
  );

  // DOCX combined payload must never leak image or PDF payloads, and vice versa
  const docxPayload = buildReportExportPayload("docx_combined", "pdf", mixedResults);
  assert.equal(docxPayload.report_type, "docx_combined");
  assert.ok(docxPayload.docx_inspection);
  assert.ok(docxPayload.docx_cleaning);
  assert.equal(docxPayload.inspection, undefined);
  assert.equal(docxPayload.pdf_inspection, undefined);
  assert.equal(docxPayload.primary_file_sha256, "d".repeat(64));

  const pdfPayload = buildReportExportPayload("pdf_combined", "csv", mixedResults);
  assert.equal(pdfPayload.report_type, "pdf_combined");
  assert.ok(pdfPayload.pdf_inspection);
  assert.equal(pdfPayload.docx_inspection, undefined);

  assert.equal(
    extractDocxContextMismatch({
      docx_inspection: makeDocxInspectionResponse("one.docx"),
      docx_cleaning: makeDocxCleanResponse("one.docx"),
      docx_comparison: null,
      docx_forensics: makeDocxForensicsResponse("two.docx"),
    }),
    true
  );
  assert.equal(
    buildClientReportFilename("client brief (v1).docx", "docx_combined", "json"),
    "client_brief_v1_docx_combined_report.json"
  );
});
