import { getPublicApiBaseUrl } from "./env";
import { buildCleanFormData } from "./clean-format";
import { buildCompareFormData } from "./compare-format";
import type { ImageCleanResponse } from "./clean-types";
import type { ImageCompareResponse } from "./compare-types";
import type {
  DocxCleanRequestOptions,
  DocxCleanResponse,
  DocxCompareResponse,
  DocxForensicsResponse,
  DocxInspectionResponse,
} from "./docx-types";
import { buildDocxCleanFormData } from "./docx-format";
import type { ImageForensicsResponse } from "./forensics-types";
import type { ImageInspectionResponse } from "./inspect-types";
import type {
  PdfCleanRequestOptions,
  PdfCleanResponse,
  PdfCompareResponse,
  PdfForensicsResponse,
  PdfInspectionResponse,
} from "./pdf-types";
import { buildPdfCleanFormData } from "./pdf-format";
import type { ImageProvenanceResponse } from "./provenance-types";
import {
  buildClientReportFilename,
  getIncludedAnyModules,
  parseContentDispositionFilename,
  REPORT_FORMAT_METADATA,
  resolveReportPrimaryIdentity,
} from "./reports-format";
import type {
  ReportExportRequest,
  ReportExportResult,
} from "./reports-types";

export const API_TIMEOUTS = {
  HEALTH_MS: 5_000,
  DOWNLOAD_MS: 30_000,
  INSPECT_MS: 30_000,
  FORENSICS_MS: 30_000,
  PROVENANCE_MS: 30_000,
  CLEAN_MS: 45_000,
  COMPARE_MS: 60_000,
  REPORT_EXPORT_MS: 45_000,
} as const;

export interface HealthResponse {
  status: "ok";
  service: string;
  version: string;
  environment: string;
  timestamp: string;
}

export class ApiClientError extends Error {
  readonly statusCode?: number;
  readonly code?: string;
  readonly details?: Record<string, unknown>;

  constructor(
    message: string,
    statusCode?: number,
    code?: string,
    details?: Record<string, unknown>
  ) {
    super(message);
    this.name = "ApiClientError";
    this.statusCode = statusCode;
    this.code = code;
    this.details = details;
  }
}

export function isCancelledApiError(error: unknown): boolean {
  return error instanceof ApiClientError && error.code === "REQUEST_CANCELLED";
}

export { getCommonHttpErrorHeading } from "./http-error-utils";

interface RequestOptions {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  body?: BodyInit;
  timeoutMs?: number;
  signal?: AbortSignal;
  headers?: Record<string, string>;
}

function buildSafeEndpointUrl(baseUrl: string, path: string): string {
  if (!path.startsWith("/") || path.startsWith("//")) {
    throw new ApiClientError("API path must be a relative path starting with '/'.");
  }
  return new URL(path, baseUrl).toString();
}

function defaultHttpErrorForStatus(
  status: number,
  retryAfterHeader: string | null
): { message: string; code?: string; details?: Record<string, unknown> } {
  const retryHint =
    retryAfterHeader && retryAfterHeader.trim()
      ? ` Retry after ${retryAfterHeader.trim()}s.`
      : "";

  switch (status) {
    case 413:
      return {
        code: "FILE_TOO_LARGE",
        message:
          "Uploaded file or request body exceeds the server limit. Maximum file size: 10 MB.",
      };
    case 422:
      return {
        code: "VALIDATION_ERROR",
        message:
          "The server rejected the submitted parameters or file payload (HTTP 422).",
      };
    case 429:
      return {
        code: "RATE_LIMIT_EXCEEDED",
        message: `Too many requests sent to the backend.${retryHint || " Please wait a moment and try again."}`,
        details: retryAfterHeader ? { retry_after: retryAfterHeader } : undefined,
      };
    case 503:
      return {
        code: "SERVICE_UNAVAILABLE",
        message: `The backend service is temporarily busy or unavailable.${retryHint || " Please retry shortly."}`,
        details: retryAfterHeader ? { retry_after: retryAfterHeader } : undefined,
      };
    default:
      return {
        message: `Backend responded with status ${status}.`,
      };
  }
}

function isAbortLikeError(error: unknown): boolean {
  if (typeof DOMException !== "undefined" && error instanceof DOMException) {
    return error.name === "AbortError";
  }
  return error instanceof Error && error.name === "AbortError";
}

async function parseErrorResponse(response: Response): Promise<ApiClientError> {
  const retryAfter = response.headers.get("Retry-After");
  const statusDefault = defaultHttpErrorForStatus(response.status, retryAfter);

  try {
    const body = (await response.json()) as {
      detail?:
        | string
        | Array<{ loc?: unknown[]; msg?: string }>
        | {
            code?: string;
            message?: string;
            details?: Record<string, unknown>;
          };
    };

    if (typeof body?.detail === "string" && body.detail.trim()) {
      return new ApiClientError(
        body.detail,
        response.status,
        statusDefault.code,
        statusDefault.details
      );
    }

    if (Array.isArray(body?.detail) && body.detail.length > 0) {
      const firstIssue = body.detail[0];
      const msg =
        typeof firstIssue?.msg === "string" && firstIssue.msg.trim()
          ? firstIssue.msg
          : statusDefault.message;
      const loc = Array.isArray(firstIssue?.loc)
        ? firstIssue.loc.map(String).join(".")
        : undefined;
      return new ApiClientError(
        loc ? `${msg} (${loc})` : msg,
        response.status,
        statusDefault.code ?? "VALIDATION_ERROR",
        statusDefault.details
      );
    }

    if (body?.detail && typeof body.detail === "object" && !Array.isArray(body.detail)) {
      const message =
        typeof body.detail.message === "string" && body.detail.message.trim()
          ? body.detail.message
          : statusDefault.message;
      const code =
        typeof body.detail.code === "string"
          ? body.detail.code
          : statusDefault.code;
      const details =
        body.detail.details && typeof body.detail.details === "object"
          ? body.detail.details
          : statusDefault.details;
      return new ApiClientError(message, response.status, code, details);
    }
  } catch {
    // Non-JSON error body; fall back to HTTP status defaults.
  }

  return new ApiClientError(
    statusDefault.message,
    response.status,
    statusDefault.code,
    statusDefault.details
  );
}

async function performFetch(
  path: string,
  options: RequestOptions & { accept: string }
): Promise<Response> {
  const {
    method = "GET",
    body,
    timeoutMs = API_TIMEOUTS.HEALTH_MS,
    signal,
    accept,
    headers: extraHeaders,
  } = options;
  const endpointUrl = buildSafeEndpointUrl(getPublicApiBaseUrl(), path);

  if (signal?.aborted) {
    throw new ApiClientError(
      "Request was cancelled.",
      undefined,
      "REQUEST_CANCELLED"
    );
  }

  let abortReason: "timeout" | "cancelled" | null = null;
  const controller = new AbortController();
  const timer = setTimeout(() => {
    abortReason = "timeout";
    controller.abort();
  }, timeoutMs);

  const onExternalAbort = () => {
    abortReason = "cancelled";
    controller.abort();
  };
  if (signal) {
    signal.addEventListener("abort", onExternalAbort, { once: true });
  }

  try {
    // Never set Content-Type manually when sending FormData; the browser sets the multipart boundary.
    const response = await fetch(endpointUrl, {
      method,
      body,
      headers: {
        Accept: accept,
        ...extraHeaders,
      },
      cache: "no-store",
      signal: controller.signal,
    });

    if (!response.ok) {
      throw await parseErrorResponse(response);
    }

    return response;
  } catch (error) {
    if (error instanceof ApiClientError) {
      throw error;
    }
    if (signal?.aborted || abortReason === "cancelled") {
      throw new ApiClientError(
        "Request was cancelled.",
        undefined,
        "REQUEST_CANCELLED"
      );
    }
    if (abortReason === "timeout" || isAbortLikeError(error)) {
      const timeoutSeconds = Math.max(1, Math.round(timeoutMs / 1000));
      throw new ApiClientError(
        `Backend request timed out after ${timeoutSeconds}s.`,
        408,
        "REQUEST_TIMEOUT"
      );
    }
    const browserDetail =
      error instanceof Error && error.message.trim()
        ? error.message.trim()
        : null;
    const isNetworkOrBrowserAbort =
      error instanceof TypeError ||
      (browserDetail !== null &&
        /failed to fetch|networkerror|load failed/i.test(browserDetail));
    throw new ApiClientError(
      isNetworkOrBrowserAbort
        ? "Network or browser error while reading the response. Confirm the backend is running, check CORS/network rules, or inspect browser/network logs if a download or security filter interrupted the transfer."
        : browserDetail || "Unexpected browser error while executing the request.",
      undefined,
      isNetworkOrBrowserAbort
        ? "NETWORK_OR_BROWSER_ERROR"
        : "CLIENT_REQUEST_ERROR"
    );
  } finally {
    clearTimeout(timer);
    if (signal) {
      signal.removeEventListener("abort", onExternalAbort);
    }
  }
}

export async function apiRequest<T>(
  path: string,
  options: RequestOptions = {}
): Promise<T> {
  const response = await performFetch(path, {
    ...options,
    accept: "application/json",
  });
  return (await response.json()) as T;
}

export async function fetchBackendHealth(
  signal?: AbortSignal
): Promise<HealthResponse> {
  return apiRequest<HealthResponse>("/api/v1/health", {
    method: "GET",
    signal,
  });
}

export async function inspectImage(
  file: File,
  signal?: AbortSignal
): Promise<ImageInspectionResponse> {
  const formData = new FormData();
  formData.append("file", file);

  return apiRequest<ImageInspectionResponse>("/api/v1/inspect/image", {
    method: "POST",
    body: formData,
    timeoutMs: API_TIMEOUTS.INSPECT_MS,
    signal,
  });
}

export async function cleanImage(
  file: File,
  options: { removeIcc?: boolean; signal?: AbortSignal } = {}
): Promise<ImageCleanResponse> {
  const { removeIcc = false, signal } = options;
  const formData = buildCleanFormData(file, removeIcc);

  return apiRequest<ImageCleanResponse>("/api/v1/clean/image", {
    method: "POST",
    body: formData,
    timeoutMs: API_TIMEOUTS.CLEAN_MS,
    signal,
  });
}

function normalizeDownloadToken(token: string): string {
  const trimmed = token.trim();
  if (!trimmed || /[/?#\\]/.test(trimmed)) {
    throw new ApiClientError("Invalid cleaned file download token.");
  }
  return trimmed;
}

export async function downloadCleanedImage(
  token: string,
  signal?: AbortSignal
): Promise<Blob> {
  const trimmed = normalizeDownloadToken(token);

  const response = await performFetch(
    `/api/v1/clean/download/${encodeURIComponent(trimmed)}`,
    {
      method: "GET",
      accept: "*/*",
      timeoutMs: API_TIMEOUTS.DOWNLOAD_MS,
      signal,
    }
  );

  return response.blob();
}

export interface CleanedPdfDownloadResult {
  blob: Blob;
  filename: string;
  mimeType: string;
}

export async function downloadCleanedPdf(
  token: string,
  options: { fallbackFilename?: string; signal?: AbortSignal } = {}
): Promise<CleanedPdfDownloadResult> {
  const trimmed = normalizeDownloadToken(token);
  const { fallbackFilename = "cleaned.pdf", signal } = options;

  const encoded = await apiRequest<Base64BinaryEnvelope>(
    `/api/v1/clean/download/${encodeURIComponent(trimmed)}?encoding=base64`,
    {
      method: "GET",
      timeoutMs: API_TIMEOUTS.DOWNLOAD_MS,
      signal,
    }
  );

  return buildBlobFromBase64Envelope(encoded, {
    fallbackFilename,
    fallbackMimeType: "application/pdf",
    emptyMessage: "Backend returned an empty Base64 cleaned PDF payload.",
    invalidMessage: "Received invalid Base64 cleaned PDF content from the backend.",
    errorCode: "INVALID_CLEANED_PDF_PAYLOAD",
  });
}

export async function compareImages(
  fileA: File,
  fileB: File,
  signal?: AbortSignal
): Promise<ImageCompareResponse> {
  const formData = buildCompareFormData(fileA, fileB);

  return apiRequest<ImageCompareResponse>("/api/v1/compare/images", {
    method: "POST",
    body: formData,
    timeoutMs: API_TIMEOUTS.COMPARE_MS,
    signal,
  });
}

export async function inspectProvenance(
  file: File,
  signal?: AbortSignal
): Promise<ImageProvenanceResponse> {
  const formData = new FormData();
  formData.append("file", file);

  return apiRequest<ImageProvenanceResponse>("/api/v1/provenance/inspect", {
    method: "POST",
    body: formData,
    timeoutMs: API_TIMEOUTS.PROVENANCE_MS,
    signal,
  });
}

export async function analyzeForensics(
  file: File,
  signal?: AbortSignal
): Promise<ImageForensicsResponse> {
  const formData = new FormData();
  formData.append("file", file);

  return apiRequest<ImageForensicsResponse>("/api/v1/forensics/analyze", {
    method: "POST",
    body: formData,
    timeoutMs: API_TIMEOUTS.FORENSICS_MS,
    signal,
  });
}

export async function inspectPdf(
  file: File,
  signal?: AbortSignal
): Promise<PdfInspectionResponse> {
  const formData = new FormData();
  formData.append("file", file);

  return apiRequest<PdfInspectionResponse>("/api/v1/inspect/pdf", {
    method: "POST",
    body: formData,
    timeoutMs: API_TIMEOUTS.INSPECT_MS,
    signal,
  });
}

export async function analyzePdfForensics(
  file: File,
  signal?: AbortSignal
): Promise<PdfForensicsResponse> {
  const formData = new FormData();
  formData.append("file", file);

  return apiRequest<PdfForensicsResponse>("/api/v1/forensics/pdf", {
    method: "POST",
    body: formData,
    timeoutMs: API_TIMEOUTS.FORENSICS_MS,
    signal,
  });
}

export async function inspectDocx(
  file: File,
  signal?: AbortSignal
): Promise<DocxInspectionResponse> {
  const formData = new FormData();
  formData.append("file", file);

  return apiRequest<DocxInspectionResponse>("/api/v1/inspect/docx", {
    method: "POST",
    body: formData,
    timeoutMs: API_TIMEOUTS.INSPECT_MS,
    signal,
  });
}

export async function analyzeDocxForensics(
  file: File,
  signal?: AbortSignal
): Promise<DocxForensicsResponse> {
  const formData = new FormData();
  formData.append("file", file);

  return apiRequest<DocxForensicsResponse>("/api/v1/forensics/docx", {
    method: "POST",
    body: formData,
    timeoutMs: API_TIMEOUTS.FORENSICS_MS,
    signal,
  });
}

export async function cleanPdf(
  file: File,
  options: PdfCleanRequestOptions = {},
  signal?: AbortSignal
): Promise<PdfCleanResponse> {
  const formData = buildPdfCleanFormData(file, options);

  return apiRequest<PdfCleanResponse>("/api/v1/clean/pdf", {
    method: "POST",
    body: formData,
    timeoutMs: API_TIMEOUTS.CLEAN_MS,
    signal,
  });
}

export async function comparePdfs(
  fileA: File,
  fileB: File,
  signal?: AbortSignal
): Promise<PdfCompareResponse> {
  const formData = new FormData();
  formData.append("file_a", fileA);
  formData.append("file_b", fileB);

  return apiRequest<PdfCompareResponse>("/api/v1/compare/pdfs", {
    method: "POST",
    body: formData,
    timeoutMs: API_TIMEOUTS.COMPARE_MS,
    signal,
  });
}

export async function cleanDocx(
  file: File,
  options: DocxCleanRequestOptions = {},
  signal?: AbortSignal
): Promise<DocxCleanResponse> {
  const formData = buildDocxCleanFormData(file, options);

  return apiRequest<DocxCleanResponse>("/api/v1/clean/docx", {
    method: "POST",
    body: formData,
    timeoutMs: API_TIMEOUTS.CLEAN_MS,
    signal,
  });
}

export async function compareDocx(
  fileA: File,
  fileB: File,
  signal?: AbortSignal
): Promise<DocxCompareResponse> {
  const formData = new FormData();
  formData.append("file_a", fileA);
  formData.append("file_b", fileB);

  return apiRequest<DocxCompareResponse>("/api/v1/compare/docx", {
    method: "POST",
    body: formData,
    timeoutMs: API_TIMEOUTS.COMPARE_MS,
    signal,
  });
}

interface Base64BinaryEnvelope {
  filename?: string;
  media_type?: string;
  content_base64?: string;
}

function decodeBase64ToBytes(
  encoded: string,
  invalidMessage: string,
  errorCode: string
): Uint8Array<ArrayBuffer> {
  const normalized = encoded.replace(/\s+/g, "");
  try {
    const binary = atob(normalized);
    const bytes = new Uint8Array(new ArrayBuffer(binary.length));
    for (let i = 0; i < binary.length; i += 1) {
      bytes[i] = binary.charCodeAt(i);
    }
    return bytes;
  } catch {
    throw new ApiClientError(invalidMessage, undefined, errorCode);
  }
}

function buildBlobFromBase64Envelope(
  encoded: Base64BinaryEnvelope,
  options: {
    fallbackFilename: string;
    fallbackMimeType: string;
    emptyMessage: string;
    invalidMessage: string;
    errorCode: string;
  }
): { blob: Blob; filename: string; mimeType: string } {
  if (
    typeof encoded?.content_base64 !== "string" ||
    !encoded.content_base64.trim()
  ) {
    throw new ApiClientError(
      options.emptyMessage,
      undefined,
      options.errorCode
    );
  }

  const bytes = decodeBase64ToBytes(
    encoded.content_base64,
    options.invalidMessage,
    options.errorCode
  );
  const mimeType =
    typeof encoded.media_type === "string" && encoded.media_type.trim()
      ? encoded.media_type.trim()
      : options.fallbackMimeType;
  const filename =
    typeof encoded.filename === "string" && encoded.filename.trim()
      ? encoded.filename.trim()
      : options.fallbackFilename;

  return {
    blob: new Blob([bytes], { type: mimeType }),
    filename,
    mimeType,
  };
}

function buildFallbackReportFilename(payload: ReportExportRequest): string {
  const allResults = {
    inspection: payload.inspection ?? null,
    cleaning: payload.cleaning ?? null,
    comparison: payload.comparison ?? null,
    provenance: payload.provenance ?? null,
    forensics: payload.forensics ?? null,
    pdf_inspection: payload.pdf_inspection ?? null,
    pdf_cleaning: payload.pdf_cleaning ?? null,
    pdf_comparison: payload.pdf_comparison ?? null,
    pdf_forensics: payload.pdf_forensics ?? null,
    docx_inspection: payload.docx_inspection ?? null,
    docx_cleaning: payload.docx_cleaning ?? null,
    docx_comparison: payload.docx_comparison ?? null,
    docx_forensics: payload.docx_forensics ?? null,
  };
  const resolved = resolveReportPrimaryIdentity(
    allResults,
    getIncludedAnyModules(payload.report_type, allResults),
    payload.primary_file_sha256 ?? null
  );

  return buildClientReportFilename(
    resolved.filename,
    payload.report_type,
    payload.format
  );
}

export async function exportReport(
  payload: ReportExportRequest,
  signal?: AbortSignal
): Promise<ReportExportResult> {
  const formatMeta = REPORT_FORMAT_METADATA[payload.format];
  const fallbackFilename = buildFallbackReportFilename(payload);

  if (payload.format === "pdf") {
    const encoded = await apiRequest<Base64BinaryEnvelope>(
      "/api/v1/reports/export?encoding=base64",
      {
        method: "POST",
        body: JSON.stringify(payload),
        headers: {
          "Content-Type": "application/json",
        },
        timeoutMs: API_TIMEOUTS.REPORT_EXPORT_MS,
        signal,
      }
    );

    return buildBlobFromBase64Envelope(encoded, {
      fallbackFilename,
      fallbackMimeType: formatMeta.mimeType,
      emptyMessage: "Backend returned an empty Base64 report payload.",
      invalidMessage: "Received invalid Base64 report content from the backend.",
      errorCode: "INVALID_REPORT_PAYLOAD",
    });
  }

  const response = await performFetch("/api/v1/reports/export", {
    method: "POST",
    body: JSON.stringify(payload),
    headers: {
      "Content-Type": "application/json",
    },
    accept: formatMeta.mimeType,
    timeoutMs: API_TIMEOUTS.REPORT_EXPORT_MS,
    signal,
  });

  const blob = await response.blob();
  const headerFilename = parseContentDispositionFilename(
    response.headers.get("Content-Disposition")
  );

  return {
    blob,
    filename: headerFilename || fallbackFilename,
    mimeType: response.headers.get("Content-Type") || formatMeta.mimeType,
  };
}
