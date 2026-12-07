export function getCommonHttpErrorHeading(
  code?: string,
  statusCode?: number
): string | null {
  if (code === "NETWORK_OR_BROWSER_ERROR") {
    return "Network or Browser Transfer Failed";
  }
  if (code === "CLIENT_REQUEST_ERROR" || code === "INVALID_REPORT_PAYLOAD") {
    return "Client Export Error";
  }
  if (code === "REQUEST_TIMEOUT" || statusCode === 408) {
    return "Request Timed Out";
  }
  if (code === "FILE_TOO_LARGE" || statusCode === 413) {
    return "File or Payload Exceeds Size Limit (HTTP 413)";
  }
  if (code === "VALIDATION_ERROR" || statusCode === 422) {
    return "Validation Error (HTTP 422)";
  }
  if (code === "RATE_LIMIT_EXCEEDED" || statusCode === 429) {
    return "Rate Limit Exceeded (HTTP 429)";
  }
  if (code === "SERVICE_UNAVAILABLE" || statusCode === 503) {
    return "Backend Service Temporarily Busy (HTTP 503)";
  }
  return null;
}
