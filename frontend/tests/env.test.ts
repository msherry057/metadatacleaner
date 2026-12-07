import assert from "node:assert/strict";
import test from "node:test";
import {
  getPublicApiBaseUrl,
  getPublicApiDisplayLabel,
  getServerBackendUrl,
} from "../src/lib/env";

test("env helpers resolve development vs production origins cleanly without leaking non-HTTP schemes", () => {
  const prevEnv = process.env.NODE_ENV;
  const prevPublic = process.env.NEXT_PUBLIC_API_BASE_URL;
  const prevInternal = process.env.BACKEND_INTERNAL_URL;

  try {
    (process.env as Record<string, string | undefined>).NODE_ENV = "development";
    delete process.env.NEXT_PUBLIC_API_BASE_URL;
    delete process.env.BACKEND_INTERNAL_URL;

    assert.equal(getPublicApiBaseUrl(), "http://localhost:8000");
    assert.equal(getServerBackendUrl(), "http://127.0.0.1:8000");

    process.env.NEXT_PUBLIC_API_BASE_URL = "https://api.example.com/custom/";
    assert.equal(getPublicApiBaseUrl(), "https://api.example.com");
    assert.equal(getPublicApiDisplayLabel(), "https://api.example.com");

    (process.env as Record<string, string | undefined>).NODE_ENV = "production";
    delete process.env.NEXT_PUBLIC_API_BASE_URL;
    assert.match(
      getPublicApiDisplayLabel(),
      /Same-origin reverse proxy/i
    );

    process.env.NEXT_PUBLIC_API_BASE_URL = "ftp://invalid.example.com";
    assert.throws(() => getPublicApiBaseUrl(), /http or https/i);
  } finally {
    (process.env as Record<string, string | undefined>).NODE_ENV = prevEnv;
    if (prevPublic === undefined) {
      delete process.env.NEXT_PUBLIC_API_BASE_URL;
    } else {
      process.env.NEXT_PUBLIC_API_BASE_URL = prevPublic;
    }
    if (prevInternal === undefined) {
      delete process.env.BACKEND_INTERNAL_URL;
    } else {
      process.env.BACKEND_INTERNAL_URL = prevInternal;
    }
  }
});
