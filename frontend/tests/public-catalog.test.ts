import assert from "node:assert/strict";
import test from "node:test";
import { NAV_ITEMS } from "../src/lib/navigation";
import {
  COMPANION_TOOLS,
  FLAGSHIP_TOOLS,
  FOOTER_LEGAL_LINKS,
  FOOTER_RESOURCE_LINKS,
  FOOTER_SECTION_LINKS,
  FOOTER_TOOL_LINKS,
  FORMAT_CAPABILITY_GROUPS,
  MOBILE_DRAWER_RESOURCE_LINKS,
  PROCESSING_PRIVACY_STEPS,
  PUBLIC_PRIMARY_NAV,
} from "../src/lib/public-catalog";
import { CONTENT_ROUTES } from "../src/lib/site-pages";

test("PUBLIC_PRIMARY_NAV and footer links target valid existing routes or anchors", () => {
  const validRoutes = new Set([
    ...NAV_ITEMS.map((item) => item.href),
    ...CONTENT_ROUTES.map((item) => item.href),
  ]);

  for (const item of PUBLIC_PRIMARY_NAV) {
    assert.equal(
      validRoutes.has(item.href),
      true,
      `Primary nav link ${item.href} must match an existing route`
    );
  }

  for (const tool of [
    ...FLAGSHIP_TOOLS,
    ...COMPANION_TOOLS,
    ...FOOTER_TOOL_LINKS,
    ...FOOTER_RESOURCE_LINKS,
    ...FOOTER_LEGAL_LINKS,
    ...MOBILE_DRAWER_RESOURCE_LINKS,
  ]) {
    assert.equal(
      validRoutes.has(tool.href),
      true,
      `Navigation link ${tool.href} must match an existing route`
    );
  }

  for (const section of FOOTER_SECTION_LINKS) {
    assert.equal(
      section.href.startsWith("/#") || validRoutes.has(section.href),
      true,
      `Footer section link ${section.href} must match an existing route or anchor`
    );
  }
});

test("FORMAT_CAPABILITY_GROUPS distinguishes JPEG/PNG/WebP, PDF/DOCX, and limited TIFF/HEIC", () => {
  assert.equal(FORMAT_CAPABILITY_GROUPS.length, 3);

  const images = FORMAT_CAPABILITY_GROUPS.find((g) => g.id === "images");
  const documents = FORMAT_CAPABILITY_GROUPS.find((g) => g.id === "documents");
  const limited = FORMAT_CAPABILITY_GROUPS.find((g) => g.id === "limited");

  assert.ok(images);
  assert.ok(documents);
  assert.ok(limited);

  assert.equal(images.capabilities.every((c) => c.available), true);
  assert.equal(
    documents.capabilities.some((c) => c.label.includes("C2PA") && !c.available),
    true
  );
  assert.equal(
    limited.capabilities.some(
      (c) => c.label.includes("Structural Forensics") && c.available
    ),
    true
  );
  assert.equal(
    limited.capabilities.some(
      (c) => c.label.includes("Metadata Inspection & Cleaning") && !c.available
    ),
    true
  );
});

test("PROCESSING_PRIVACY_STEPS accurately documents 10 MB limit and non-local processing", () => {
  assert.equal(PROCESSING_PRIVACY_STEPS.length, 3);
  const combined = PROCESSING_PRIVACY_STEPS.map((s) => s.description).join(" ");
  assert.match(combined, /10 MB/);
  assert.match(combined, /10 minutes/);
  assert.equal(combined.toLowerCase().includes("never touch disk"), false);
  assert.equal(
    combined.toLowerCase().includes("exclusively in the browser"),
    false
  );
});
