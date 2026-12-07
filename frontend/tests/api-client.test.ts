import assert from "node:assert/strict";
import test from "node:test";
import {
  API_TIMEOUTS,
  ApiClientError,
  compareDocx,
  downloadCleanedImage,
  downloadCleanedPdf,
  exportReport,
  fetchBackendHealth,
  getCommonHttpErrorHeading,
  inspectImage,
  isCancelledApiError,
} from "../src/lib/api-client";

test("performFetch distinguishes user AbortController cancellation from timeout", async () => {
  const originalFetch = globalThis.fetch;
  const externalController = new AbortController();

  globalThis.fetch = (async (_url, init) => {
    const internalSignal = init?.signal;
    return await new Promise<Response>((_resolve, reject) => {
      internalSignal?.addEventListener(
        "abort",
        () => reject(new DOMException("Aborted", "AbortError")),
        { once: true }
      );
    });
  }) as typeof fetch;

  try {
    const promise = fetchBackendHealth(externalController.signal);
    externalController.abort();

    await assert.rejects(
      promise,
      (error: unknown) =>
        error instanceof ApiClientError &&
        isCancelledApiError(error) &&
        error.code === "REQUEST_CANCELLED" &&
        error.message === "Request was cancelled."
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("performFetch reports internal AbortError without external abort as REQUEST_TIMEOUT", async () => {
  const originalFetch = globalThis.fetch;

  globalThis.fetch = (async () => {
    throw new DOMException("The operation timed out.", "AbortError");
  }) as typeof fetch;

  try {
    const fakeFile = new File(["jpg-bytes"], "photo.jpg", { type: "image/jpeg" });
    await assert.rejects(
      inspectImage(fakeFile),
      (error: unknown) =>
        error instanceof ApiClientError &&
        !isCancelledApiError(error) &&
        error.code === "REQUEST_TIMEOUT" &&
        error.statusCode === 408 &&
        error.message.includes("timed out")
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("parseErrorResponse preserves HTTP 413, 422, 429, and 503 status codes and codes", async () => {
  const originalFetch = globalThis.fetch;

  try {
    const cases: Array<{
      status: number;
      body: Record<string, unknown> | null;
      headers: Record<string, string>;
      expectedCode: string;
      expectedHeading: string;
    }> = [
      {
        status: 413,
        body: null,
        headers: {},
        expectedCode: "FILE_TOO_LARGE",
        expectedHeading: "File or Payload Exceeds Size Limit (HTTP 413)",
      },
      {
        status: 422,
        body: { detail: [{ loc: ["body", "format"], msg: "Input should be valid" }] },
        headers: {},
        expectedCode: "VALIDATION_ERROR",
        expectedHeading: "Validation Error (HTTP 422)",
      },
      {
        status: 429,
        body: null,
        headers: { "Retry-After": "12" },
        expectedCode: "RATE_LIMIT_EXCEEDED",
        expectedHeading: "Rate Limit Exceeded (HTTP 429)",
      },
      {
        status: 503,
        body: { detail: { code: "BACKEND_OVERLOADED", message: "Worker queue busy" } },
        headers: { "Retry-After": "5" },
        expectedCode: "BACKEND_OVERLOADED",
        expectedHeading: "Backend Service Temporarily Busy (HTTP 503)",
      },
    ];

    for (const tc of cases) {
      globalThis.fetch = (async () =>
        new Response(tc.body ? JSON.stringify(tc.body) : "error", {
          status: tc.status,
          headers: tc.headers,
        })) as typeof fetch;

      let caught: unknown;
      try {
        await fetchBackendHealth();
      } catch (err) {
        caught = err;
      }

      assert.ok(caught instanceof ApiClientError);
      assert.equal(caught.statusCode, tc.status);
      assert.equal(caught.code, tc.expectedCode);
      assert.equal(
        getCommonHttpErrorHeading(caught.code, caught.statusCode),
        tc.expectedHeading
      );
    }

    // Also verify standardized DOCX/PDF/Image compare timeout constant is 60s.
    assert.equal(API_TIMEOUTS.COMPARE_MS, 60_000);
    assert.equal(typeof compareDocx, "function");
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("performFetch reports browser/network fetch TypeError without assuming backend is offline", async () => {
  const originalFetch = globalThis.fetch;

  globalThis.fetch = (async () => {
    throw new TypeError("Failed to fetch");
  }) as typeof fetch;

  try {
    let caught: unknown;
    try {
      await fetchBackendHealth();
    } catch (err) {
      caught = err;
    }

    assert.ok(caught instanceof ApiClientError);
    assert.equal(caught.code, "NETWORK_OR_BROWSER_ERROR");
    assert.doesNotMatch(
      caught.message,
      /Ensure the FastAPI server is running/i
    );
    assert.match(caught.message, /Network or browser error/i);
    assert.equal(
      getCommonHttpErrorHeading(caught.code, caught.statusCode),
      "Network or Browser Transfer Failed"
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("exportReport uses encoding=base64 for PDF and preserves binary Blob export for CSV and JSON", async () => {
  const originalFetch = globalThis.fetch;
  const pdfSample = "%PDF-1.4\n%test-pdf-bytes\n%%EOF";
  const pdfBase64 = Buffer.from(pdfSample, "utf8").toString("base64");
  const requests: Array<{ url: string; accept: string | null }> = [];

  globalThis.fetch = (async (input, init) => {
    const url = String(input);
    const headers = new Headers(init?.headers);
    requests.push({ url, accept: headers.get("Accept") });

    if (url.includes("encoding=base64")) {
      return new Response(
        JSON.stringify({
          filename: "report_test.pdf",
          media_type: "application/pdf",
          content_base64: pdfBase64,
        }),
        {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }
      );
    }

    if (headers.get("Accept")?.includes("text/csv")) {
      return new Response("Section,Field,Value\nOverview,File,a.jpg\n", {
        status: 200,
        headers: {
          "Content-Type": "text/csv; charset=utf-8",
          "Content-Disposition": 'attachment; filename="a_combined_report.csv"',
        },
      });
    }

    return new Response(JSON.stringify({ ok: true }), {
      status: 200,
      headers: {
        "Content-Type": "application/json",
        "Content-Disposition": 'attachment; filename="a_combined_report.json"',
      },
    });
  }) as typeof fetch;

  try {
    const pdfRes = await exportReport({
      report_type: "combined",
      format: "pdf",
    });
    assert.equal(pdfRes.filename, "report_test.pdf");
    assert.equal(pdfRes.mimeType, "application/pdf");
    assert.equal(pdfRes.blob.type, "application/pdf");
    assert.equal(await pdfRes.blob.text(), pdfSample);
    assert.match(requests[0].url, /\/api\/v1\/reports\/export\?encoding=base64$/);
    assert.equal(requests[0].accept, "application/json");

    const csvRes = await exportReport({
      report_type: "combined",
      format: "csv",
    });
    assert.equal(csvRes.filename, "a_combined_report.csv");
    assert.match(csvRes.mimeType, /text\/csv/);
    assert.equal(requests[1].url.endsWith("/api/v1/reports/export"), true);

    const jsonRes = await exportReport({
      report_type: "combined",
      format: "json",
    });
    assert.equal(jsonRes.filename, "a_combined_report.json");
    assert.equal(jsonRes.mimeType, "application/json");
    assert.equal(requests[2].url.endsWith("/api/v1/reports/export"), true);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("downloadCleanedPdf uses encoding=base64 and preserves binary downloadCleanedImage for image/DOCX", async () => {
  const originalFetch = globalThis.fetch;
  const pdfSample = "%PDF-1.7\n%cleaned-pdf-bytes\n%%EOF";
  const pdfBase64 = Buffer.from(pdfSample, "utf8").toString("base64");
  const requests: Array<{ url: string; method: string | undefined; accept: string | null }> = [];

  globalThis.fetch = (async (input, init) => {
    const url = String(input);
    const headers = new Headers(init?.headers);
    requests.push({ url, method: init?.method, accept: headers.get("Accept") });

    if (url.includes("token_pdf?encoding=base64")) {
      return new Response(
        JSON.stringify({
          filename: "contract_cleaned.pdf",
          media_type: "application/pdf",
          content_base64: pdfBase64,
        }),
        {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }
      );
    }

    if (url.includes("token_bad_b64?encoding=base64")) {
      return new Response(
        JSON.stringify({
          filename: "broken.pdf",
          media_type: "application/pdf",
          content_base64: "%%%not-valid-base64%%%",
        }),
        {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }
      );
    }

    return new Response("binary-image-or-docx-bytes", {
      status: 200,
      headers: { "Content-Type": "image/jpeg" },
    });
  }) as typeof fetch;

  try {
    const pdfRes = await downloadCleanedPdf("token_pdf", {
      fallbackFilename: "fallback.pdf",
    });
    assert.equal(pdfRes.filename, "contract_cleaned.pdf");
    assert.equal(pdfRes.mimeType, "application/pdf");
    assert.equal(pdfRes.blob.type, "application/pdf");
    assert.equal(await pdfRes.blob.text(), pdfSample);
    assert.match(requests[0].url, /\/api\/v1\/clean\/download\/token_pdf\?encoding=base64$/);
    assert.equal(requests[0].method, "GET");
    assert.equal(requests[0].accept, "application/json");

    const binaryBlob = await downloadCleanedImage("token_img");
    assert.equal(await binaryBlob.text(), "binary-image-or-docx-bytes");
    assert.match(requests[1].url, /\/api\/v1\/clean\/download\/token_img$/);
    assert.equal(requests[1].accept, "*/*");

    await assert.rejects(
      downloadCleanedPdf("token_bad_b64"),
      (err: unknown) =>
        err instanceof ApiClientError &&
        err.code === "INVALID_CLEANED_PDF_PAYLOAD"
    );

    await assert.rejects(
      downloadCleanedPdf("../bad"),
      (err: unknown) =>
        err instanceof ApiClientError &&
        err.message === "Invalid cleaned file download token."
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});
