import assert from "node:assert/strict";
import test from "node:test";
import {
  ABOUT_SECTIONS,
  CONTENT_ROUTES,
  DISCLAIMER_SECTIONS,
  FAQ_ITEMS,
  getContentRouteMeta,
  PRIVACY_SECTIONS,
  PUBLIC_CONTACT_CONFIG,
  TERMS_SECTIONS,
  TOOLS_DETAIL_LIST,
} from "../src/lib/site-pages";

test("CONTENT_ROUTES covers all seven Phase 3 public pages with clean route matching", () => {
  assert.deepEqual(
    CONTENT_ROUTES.map((r) => r.href),
    ["/tools", "/about", "/faq", "/contact", "/privacy", "/terms", "/disclaimer"]
  );

  for (const route of CONTENT_ROUTES) {
    assert.equal(getContentRouteMeta(route.href)?.href, route.href);
  }
  assert.equal(getContentRouteMeta("/inspector"), null);
  assert.equal(getContentRouteMeta("/"), null);
});

test("Legal and About disclosures remain honest and exclude operator/jurisdiction blocks", () => {
  assert.equal(PUBLIC_CONTACT_CONFIG.email, null);

  const allText = [
    ...PRIVACY_SECTIONS,
    ...TERMS_SECTIONS,
    ...DISCLAIMER_SECTIONS,
    ...ABOUT_SECTIONS,
  ]
    .flatMap((section) => [
      section.title,
      ...section.paragraphs,
      ...(section.bullets ?? []),
      ...(section.callout ? [section.callout.title, section.callout.body] : []),
    ])
    .join(" ");

  assert.match(allText, /10 MB/);
  assert.match(allText, /10 minutes/);
  assert.equal(allText.includes("Pakistan"), false);
  assert.equal(/\bOperator\b/i.test(allText), false);
  assert.equal(/\bJurisdiction\b/i.test(allText), false);
  assert.equal(allText.toLowerCase().includes("metadataremoverlab"), false);
  assert.equal(allText.toLowerCase().includes("files never leave"), false);
});

test("FAQ_ITEMS covers key topics cleanly across expected categories", () => {
  assert.equal(FAQ_ITEMS.length >= 8, true);
  const categories = new Set(FAQ_ITEMS.map((item) => item.category));
  assert.equal(categories.has("General"), true);
  assert.equal(categories.has("Privacy & Storage"), true);
  assert.equal(categories.has("Formats & Cleaning"), true);
  assert.equal(categories.has("Forensics & C2PA"), true);
});

test("TOOLS_DETAIL_LIST documents exactly the 6 real application tools", () => {
  assert.deepEqual(
    TOOLS_DETAIL_LIST.map((t) => t.href),
    [
      "/inspector",
      "/cleaner",
      "/compare",
      "/forensics",
      "/provenance",
      "/reports",
    ]
  );
});
