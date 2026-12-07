import assert from "node:assert/strict";
import test from "node:test";
import { resolveRovingIndex } from "../src/lib/a11y-utils";
import { paginateItems } from "../src/lib/pagination";

test("paginateItems slices pages cleanly and clamps out-of-range page numbers", () => {
  const items = Array.from({ length: 125 }, (_, i) => `tag-${i + 1}`);

  const page1 = paginateItems(items, 1, 50);
  assert.equal(page1.currentPage, 1);
  assert.equal(page1.totalPages, 3);
  assert.equal(page1.startIndex, 1);
  assert.equal(page1.endIndex, 50);
  assert.equal(page1.pageItems.length, 50);
  assert.equal(page1.pageItems[0], "tag-1");

  const page3 = paginateItems(items, 99, 50);
  assert.equal(page3.currentPage, 3);
  assert.equal(page3.startIndex, 101);
  assert.equal(page3.endIndex, 125);
  assert.equal(page3.pageItems.length, 25);
  assert.equal(page3.pageItems[24], "tag-125");

  const empty = paginateItems([], 2, 50);
  assert.equal(empty.currentPage, 1);
  assert.equal(empty.totalPages, 1);
  assert.equal(empty.startIndex, 0);
  assert.equal(empty.endIndex, 0);
  assert.deepEqual(empty.pageItems, []);
});

test("resolveRovingIndex handles arrow, Home, and End navigation with wrap-around", () => {
  assert.equal(resolveRovingIndex("ArrowRight", 0, 3), 1);
  assert.equal(resolveRovingIndex("ArrowRight", 2, 3), 0);
  assert.equal(resolveRovingIndex("ArrowLeft", 0, 3), 2);
  assert.equal(resolveRovingIndex("Home", 2, 3), 0);
  assert.equal(resolveRovingIndex("End", 0, 3), 2);
  assert.equal(resolveRovingIndex("Enter", 1, 3), null);
});
