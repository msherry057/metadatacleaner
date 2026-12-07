/**
 * Validated runtime environment helpers for frontend-to-backend communication.
 *
 * Security note: Only NEXT_PUBLIC_* environment variables are bundled into
 * browser code. Never store secrets or internal credentials in NEXT_PUBLIC_*.
 */

const DEFAULT_PUBLIC_API_URL = "http://localhost:8000";
const DEFAULT_INTERNAL_API_URL = "http://127.0.0.1:8000";

function normalizeHttpUrl(rawValue: string, label: string): string {
  let parsed: URL;
  try {
    parsed = new URL(rawValue.trim());
  } catch {
    throw new Error(`${label} must be a valid absolute URL.`);
  }

  if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
    throw new Error(`${label} must use http or https protocol.`);
  }

  return parsed.origin;
}

export function getPublicApiBaseUrl(): string {
  const configured = process.env.NEXT_PUBLIC_API_BASE_URL?.trim();
  if (configured) {
    return normalizeHttpUrl(configured, "NEXT_PUBLIC_API_BASE_URL");
  }

  if (process.env.NODE_ENV === "production") {
    if (typeof window !== "undefined" && window.location?.origin) {
      return window.location.origin;
    }
    // Fallback during server-side build when NEXT_PUBLIC_API_BASE_URL is omitted.
    return DEFAULT_INTERNAL_API_URL;
  }

  return DEFAULT_PUBLIC_API_URL;
}

export function getPublicApiDisplayLabel(): string {
  const configured = process.env.NEXT_PUBLIC_API_BASE_URL?.trim();
  if (configured) {
    return normalizeHttpUrl(configured, "NEXT_PUBLIC_API_BASE_URL");
  }
  if (process.env.NODE_ENV === "production") {
    return "Same-origin reverse proxy (NEXT_PUBLIC_API_BASE_URL unset)";
  }
  return DEFAULT_PUBLIC_API_URL;
}

export function getServerBackendUrl(): string {
  const configured =
    process.env.BACKEND_INTERNAL_URL?.trim() ||
    process.env.NEXT_PUBLIC_API_BASE_URL?.trim();
  if (!configured) {
    return DEFAULT_INTERNAL_API_URL;
  }
  const label = process.env.BACKEND_INTERNAL_URL?.trim()
    ? "BACKEND_INTERNAL_URL"
    : "NEXT_PUBLIC_API_BASE_URL";
  return normalizeHttpUrl(configured, label);
}
