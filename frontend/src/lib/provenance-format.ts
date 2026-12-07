import type {
  CertificateTrustInfo,
  CertificateTrustStatus,
  ProvenanceVerificationStatus,
  RevocationCheckMode,
  SignatureInfo,
  TrustMode,
} from "./provenance-types";

export type BadgeVariant =
  | "available"
  | "planned"
  | "connected"
  | "offline"
  | "checking";

export function getVerificationStatusPresentation(
  status: ProvenanceVerificationStatus
): {
  label: string;
  variant: BadgeVariant;
} {
  switch (status) {
    case "not_present":
      return { label: "No C2PA manifest", variant: "planned" };
    case "valid_trusted":
      return {
        label: "Valid signature (trusted certificate)",
        variant: "connected",
      };
    case "valid_untrusted":
      return {
        label: "Valid signature (untrusted certificate)",
        variant: "checking",
      };
    case "invalid":
      return { label: "Invalid verification", variant: "offline" };
    case "malformed":
      return { label: "Malformed manifest", variant: "offline" };
    case "unsupported":
      return { label: "Unsupported format", variant: "checking" };
    case "unverifiable":
      return { label: "Verification unavailable", variant: "checking" };
  }
}

export function getSignatureStatusPresentation(signature: SignatureInfo): {
  label: string;
  variant: BadgeVariant;
  claimLabel: string;
  hashLabel: string;
} {
  let label: string;
  let variant: BadgeVariant;

  switch (signature.status) {
    case "valid":
      label = "Cryptographic Signature Valid";
      variant = "connected";
      break;
    case "invalid":
      label = "Cryptographic Signature / Hash Invalid";
      variant = "offline";
      break;
    case "not_present":
      label = "No Signature Present";
      variant = "planned";
      break;
    case "unverifiable":
      label = "Signature Unverifiable";
      variant = "checking";
      break;
  }

  const claimLabel =
    signature.status === "not_present"
      ? "Not present"
      : signature.claim_signature_valid
        ? "Valid"
        : "Invalid / Not validated";

  const hashLabel =
    signature.data_hash_valid === true
      ? "Valid (matches image content)"
      : signature.data_hash_valid === false
        ? "Mismatch (content altered or corrupt)"
        : "Not verified";

  return { label, variant, claimLabel, hashLabel };
}

export function getCertificateTrustPresentation(
  trust: CertificateTrustInfo
): {
  label: string;
  variant: BadgeVariant;
  trustModeLabel: string;
  revocationLabel: string;
} {
  const statusMap: Record<
    CertificateTrustStatus,
    { label: string; variant: BadgeVariant }
  > = {
    trusted: { label: "Trusted Certificate Anchor", variant: "connected" },
    untrusted: { label: "Untrusted Certificate", variant: "checking" },
    expired: { label: "Expired Certificate", variant: "offline" },
    revoked: { label: "Revoked Certificate", variant: "offline" },
    not_checked: { label: "Trust Check Disabled", variant: "planned" },
    not_present: { label: "No Certificate Present", variant: "planned" },
    unverifiable: { label: "Trust Unverifiable", variant: "checking" },
  };

  const modeMap: Record<TrustMode, string> = {
    offline_configured_anchors: "Offline configured trust anchors (PEM)",
    default_sdk_trust: "Default SDK offline trust rules",
    trust_verification_disabled: "Trust verification disabled",
  };

  const revocationMap: Record<RevocationCheckMode, string> = {
    stapled_ocsp_checked: "Stapled OCSP checked offline",
    ocsp_skipped_offline: "OCSP skipped (offline privacy policy)",
    network_ocsp_checked: "Online OCSP checked",
    revoked: "Revoked certificate detected",
    unavailable: "Revocation status unavailable",
    not_applicable: "Not applicable",
  };

  const statusEntry = statusMap[trust.trust_status];
  return {
    label: statusEntry.label,
    variant: statusEntry.variant,
    trustModeLabel: modeMap[trust.trust_mode],
    revocationLabel: revocationMap[trust.revocation_status],
  };
}

export function formatDigitalSourceTypeLabel(raw: string): string {
  const slug = raw.split("/").pop()?.trim() || raw;
  const known: Record<string, string> = {
    digitalCapture: "Digital Capture (Camera / Sensor)",
    trainedAlgorithmicMedia: "Trained Algorithmic Media (AI Generation)",
    compositeWithTrainedAlgorithmicMedia:
      "Composite With Trained Algorithmic Media",
    algorithmicMedia: "Algorithmic Media",
    compositeCapture: "Composite Capture",
    dataDrivenMedia: "Data-Driven Media",
    humanEdits: "Human Edits",
  };
  return known[slug] ?? slug;
}

export function formatProvenanceActionName(rawAction: string): string {
  const cleaned = rawAction.replace(/^c2pa\./i, "").replace(/[._-]+/g, " ");
  if (!cleaned) {
    return rawAction;
  }
  return cleaned.charAt(0).toUpperCase() + cleaned.slice(1);
}

import { getCommonHttpErrorHeading } from "./http-error-utils";

export function getProvenanceErrorHeading(
  code?: string,
  statusCode?: number
): string {
  switch (code) {
    case "UNSUPPORTED_FILE_TYPE":
      return "Unsupported File Format";
    case "EXTENSION_CONTENT_MISMATCH":
      return "Filename Extension Mismatch";
    case "EMPTY_FILE":
      return "Empty File Uploaded";
    case "FILE_TOO_LARGE":
      return "File Exceeds 10 MB Limit";
    case "MALFORMED_IMAGE":
      return "Invalid or Malformed Image";
    case "C2PA_UNAVAILABLE":
      return "C2PA Verification Engine Unavailable";
    case "C2PA_TRUST_CONFIG_ERROR":
      return "C2PA Trust Anchor Configuration Error";
    default: {
      const common = getCommonHttpErrorHeading(code, statusCode);
      if (common) {
        return common;
      }
      return statusCode
        ? `Provenance Verification Failed (HTTP ${statusCode})`
        : "Backend Connection Error";
    }
  }
}

export function buildProvenanceExportFilename(filename: string): string {
  const stem =
    (filename.replace(/\.[^.]+$/, "") || "image")
      .replace(/[^a-zA-Z0-9._-]+/g, "_")
      .slice(0, 60);
  return `${stem}_provenance.json`;
}
