import assert from "node:assert/strict";
import test from "node:test";
import {
  buildProvenanceExportFilename,
  formatDigitalSourceTypeLabel,
  formatProvenanceActionName,
  getCertificateTrustPresentation,
  getProvenanceErrorHeading,
  getSignatureStatusPresentation,
  getVerificationStatusPresentation,
} from "../src/lib/provenance-format";
import type {
  ImageProvenanceResponse,
  ProvenanceVerificationStatus,
} from "../src/lib/provenance-types";

function makeProvenanceResponse(
  overrides: Partial<ImageProvenanceResponse> = {}
): ImageProvenanceResponse {
  return {
    status: "ok",
    engine: { name: "c2pa-python", version: "0.39.0", sdk_version: "0.92.0", status: "ok" },
    file: {
      filename: "signed.jpg",
      declared_extension: ".jpg",
      detected_format: "JPEG",
      mime_type: "image/jpeg",
      size_bytes: 12345,
      width: 100,
      height: 100,
    },
    sha256: "a".repeat(64),
    c2pa_present: true,
    is_embedded: true,
    remote_manifest_url: null,
    verification_status: "valid_trusted",
    verdict_summary: "Valid signature and trusted certificate.",
    signature: {
      status: "valid",
      claim_signature_valid: true,
      data_hash_valid: true,
      algorithm: "Es256",
      signed_at: "2026-10-12T10:15:00Z",
      timestamp_authority: null,
    },
    certificate_trust: {
      trust_status: "trusted",
      trust_mode: "offline_configured_anchors",
      revocation_status: "ocsp_skipped_offline",
      network_ocsp_enabled: false,
      remote_manifest_fetch_enabled: false,
      issuer: "Root CA",
      subject: null,
      common_name: "Signer",
      serial_number: "123456",
      valid_from: null,
      valid_to: null,
      validation_codes: [],
    },
    manifest: {
      active_manifest_id: "urn:c2pa:test",
      manifest_count: 2,
      title: "signed.jpg",
      format: "image/jpeg",
      claim_version: 2,
      claim_generator: "Editorial Studio (5.0)",
      software_agents: ["Editorial Studio (5.0)"],
      creators: ["Morgan Editor"],
      actions: [
        {
          action: "c2pa.opened",
          when: null,
          software_agent: "Editorial Studio (5.0)",
          digital_source_type: null,
          description: null,
          parameters: { ingredientIds: ["parent-ing"] },
        },
        {
          action: "c2pa.edited",
          when: "2026-10-12T10:15:00Z",
          software_agent: "Editorial Studio (5.0)",
          digital_source_type:
            "http://cv.iptc.org/newscodes/digitalsourcetype/trainedAlgorithmicMedia",
          description: null,
          parameters: {},
        },
      ],
      ai_assertions: {
        has_ai_declarations: true,
        digital_source_types: [
          "http://cv.iptc.org/newscodes/digitalsourcetype/trainedAlgorithmicMedia",
        ],
        training_mining_preferences: [
          {
            label: "c2pa.training-mining",
            entries: { "c2pa.ai_generative_training": { use: "notAllowed" } },
          },
        ],
        generative_software_indicators: [
          "http://cv.iptc.org/newscodes/digitalsourcetype/trainedAlgorithmicMedia",
        ],
        interpretation_note:
          "Assertions reflect manifest declarations embedded by signing software and do not independently prove whether an image is AI-generated or human-created.",
      },
      ingredients: [
        {
          title: "parent.jpg",
          format: "image/jpeg",
          relationship: "parentOf",
          instance_id: "xmp.iid:parent",
          active_manifest_id: "urn:c2pa:parent",
          has_manifest: true,
          depth: 1,
          validation_status: "valid_trusted",
          validation_codes: [],
        },
      ],
      ingredients_truncated: false,
      assertions: [],
      raw_manifest_truncated: false,
      raw_manifest_store: null,
    },
    supplementary_metadata_signals: {
      checked: true,
      source: "ExifTool",
      signals: [],
      note: "Unsigned metadata only.",
    },
    warnings: [],
    limitations: [],
    ...overrides,
  };
}

test("all seven verification statuses map to expected user-facing labels and badge variants", () => {
  const cases: Array<[ProvenanceVerificationStatus, string, string]> = [
    ["not_present", "No C2PA manifest", "planned"],
    ["valid_trusted", "Valid signature (trusted certificate)", "connected"],
    [
      "valid_untrusted",
      "Valid signature (untrusted certificate)",
      "checking",
    ],
    ["invalid", "Invalid verification", "offline"],
    ["malformed", "Malformed manifest", "offline"],
    ["unsupported", "Unsupported format", "checking"],
    ["unverifiable", "Verification unavailable", "checking"],
  ];

  for (const [status, expectedLabel, expectedVariant] of cases) {
    const pres = getVerificationStatusPresentation(status);
    assert.equal(pres.label, expectedLabel);
    assert.equal(pres.variant, expectedVariant);
  }
});

test("missing C2PA manifest and malformed manifest states stay accurately distinguished", () => {
  const missing = makeProvenanceResponse({
    c2pa_present: false,
    verification_status: "not_present",
    signature: {
      status: "not_present",
      claim_signature_valid: false,
      data_hash_valid: null,
      algorithm: null,
      signed_at: null,
      timestamp_authority: null,
    },
    certificate_trust: {
      ...makeProvenanceResponse().certificate_trust,
      trust_status: "not_present",
      revocation_status: "not_applicable",
    },
    manifest: null,
  });
  assert.equal(
    getVerificationStatusPresentation(missing.verification_status).label,
    "No C2PA manifest"
  );
  assert.equal(
    getSignatureStatusPresentation(missing.signature).label,
    "No Signature Present"
  );
  assert.equal(
    getCertificateTrustPresentation(missing.certificate_trust).label,
    "No Certificate Present"
  );

  const malformed = makeProvenanceResponse({
    verification_status: "malformed",
    signature: {
      status: "unverifiable",
      claim_signature_valid: false,
      data_hash_valid: null,
      algorithm: null,
      signed_at: null,
      timestamp_authority: null,
    },
    manifest: null,
  });
  assert.equal(
    getVerificationStatusPresentation(malformed.verification_status).label,
    "Malformed manifest"
  );
  assert.equal(
    getSignatureStatusPresentation(malformed.signature).label,
    "Signature Unverifiable"
  );
});

test("valid signature with untrusted certificate, invalid asset hash, and expired certificate presentations", () => {
  const untrusted = makeProvenanceResponse({
    verification_status: "valid_untrusted",
    certificate_trust: {
      ...makeProvenanceResponse().certificate_trust,
      trust_status: "untrusted",
      trust_mode: "default_sdk_trust",
    },
  });
  assert.equal(
    getVerificationStatusPresentation(untrusted.verification_status).label,
    "Valid signature (untrusted certificate)"
  );
  assert.equal(
    getSignatureStatusPresentation(untrusted.signature).variant,
    "connected"
  );
  assert.equal(
    getCertificateTrustPresentation(untrusted.certificate_trust).label,
    "Untrusted Certificate"
  );

  const tampered = makeProvenanceResponse({
    verification_status: "invalid",
    signature: {
      status: "invalid",
      claim_signature_valid: true,
      data_hash_valid: false,
      algorithm: "Es256",
      signed_at: null,
      timestamp_authority: null,
    },
  });
  const sigMismatch = getSignatureStatusPresentation(tampered.signature);
  assert.equal(sigMismatch.variant, "offline");
  assert.equal(sigMismatch.claimLabel, "Valid");
  assert.match(sigMismatch.hashLabel, /Mismatch/);

  const expired = makeProvenanceResponse({
    verification_status: "invalid",
    signature: {
      status: "invalid",
      claim_signature_valid: false,
      data_hash_valid: true,
      algorithm: "Es256",
      signed_at: null,
      timestamp_authority: null,
    },
    certificate_trust: {
      ...makeProvenanceResponse().certificate_trust,
      trust_status: "expired",
    },
  });
  assert.equal(
    getCertificateTrustPresentation(expired.certificate_trust).label,
    "Expired Certificate"
  );
  assert.match(getSignatureStatusPresentation(expired.signature).hashLabel, /Valid/);
});

test("manifest actions, AI assertions, ingredients, API errors, and unavailable engine", () => {
  const resp = makeProvenanceResponse();
  assert.equal(resp.manifest?.actions.length, 2);
  assert.equal(
    formatProvenanceActionName(resp.manifest!.actions[0].action),
    "Opened"
  );
  assert.equal(
    formatProvenanceActionName(resp.manifest!.actions[1].action),
    "Edited"
  );
  assert.equal(
    formatDigitalSourceTypeLabel(resp.manifest!.ai_assertions.digital_source_types[0]),
    "Trained Algorithmic Media (AI Generation)"
  );
  assert.equal(resp.manifest?.ingredients[0].title, "parent.jpg");
  assert.equal(resp.manifest?.ingredients[0].relationship, "parentOf");
  assert.equal(
    getVerificationStatusPresentation(resp.manifest!.ingredients[0].validation_status).label,
    "Valid signature (trusted certificate)"
  );

  assert.equal(
    getProvenanceErrorHeading("C2PA_UNAVAILABLE", 503),
    "C2PA Verification Engine Unavailable"
  );
  assert.equal(
    getProvenanceErrorHeading("EMPTY_FILE", 400),
    "Empty File Uploaded"
  );
  assert.equal(
    getProvenanceErrorHeading("EXTENSION_CONTENT_MISMATCH", 400),
    "Filename Extension Mismatch"
  );
  assert.equal(
    getProvenanceErrorHeading(undefined, undefined),
    "Backend Connection Error"
  );
  assert.equal(
    buildProvenanceExportFilename("sample photo.jpg"),
    "sample_photo_provenance.json"
  );
});
