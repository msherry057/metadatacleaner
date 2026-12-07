import assert from "node:assert/strict";
import test from "node:test";
import {
  buildFileIdentityKey,
  isBrowserPreviewableImage,
  MAX_UPLOAD_SIZE_BYTES,
  validateUploadFile,
} from "../src/lib/file-utils";

test("isBrowserPreviewableImage accepts browser-renderable raster images", () => {
  assert.equal(
    isBrowserPreviewableImage({ name: "photo.jpg", type: "image/jpeg" }),
    true
  );
  assert.equal(
    isBrowserPreviewableImage({ name: "scan.png", type: "image/png" }),
    true
  );
  assert.equal(
    isBrowserPreviewableImage({ name: "graphic.webp", type: "image/webp" }),
    true
  );
  assert.equal(
    isBrowserPreviewableImage({ name: "untyped.jpeg", type: "" }),
    true
  );
});

test("isBrowserPreviewableImage rejects TIFF, HEIC/HEIF, RAW, and non-image formats", () => {
  assert.equal(
    isBrowserPreviewableImage({ name: "archival.tiff", type: "image/tiff" }),
    false
  );
  assert.equal(
    isBrowserPreviewableImage({ name: "iphone.heic", type: "image/heic" }),
    false
  );
  assert.equal(
    isBrowserPreviewableImage({ name: "iphone.heif", type: "" }),
    false
  );
  assert.equal(
    isBrowserPreviewableImage({ name: "sensor.dng", type: "" }),
    false
  );
  assert.equal(
    isBrowserPreviewableImage({ name: "report.pdf", type: "application/pdf" }),
    false
  );
  assert.equal(
    isBrowserPreviewableImage({ name: "clip.mp4", type: "video/mp4" }),
    false
  );
});

test("buildFileIdentityKey distinguishes identically named files with different attributes", () => {
  const keyA = buildFileIdentityKey({
    name: "sample.jpg",
    size: 1024,
    lastModified: 1700000000000,
    type: "image/jpeg",
  });
  const keyB = buildFileIdentityKey({
    name: "sample.jpg",
    size: 2048,
    lastModified: 1700000000000,
    type: "image/jpeg",
  });
  const keyC = buildFileIdentityKey({
    name: "sample.jpg",
    size: 1024,
    lastModified: 1700000009999,
    type: "image/jpeg",
  });

  assert.notEqual(keyA, keyB);
  assert.notEqual(keyA, keyC);
  assert.equal(
    keyA,
    buildFileIdentityKey({
      name: "sample.jpg",
      size: 1024,
      lastModified: 1700000000000,
      type: "image/jpeg",
    })
  );
});

test("validateUploadFile rejects empty, oversized, legacy Word, media, and unsupported files", () => {
  const emptyRes = validateUploadFile({
    name: "empty.jpg",
    size: 0,
    type: "image/jpeg",
  });
  assert.equal(emptyRes.valid, false);
  if (!emptyRes.valid) {
    assert.equal(emptyRes.code, "EMPTY_FILE");
  }

  assert.equal(MAX_UPLOAD_SIZE_BYTES, 10 * 1024 * 1024);

  const bigRes = validateUploadFile({
    name: "huge.png",
    size: MAX_UPLOAD_SIZE_BYTES + 1,
    type: "image/png",
  });
  assert.equal(bigRes.valid, false);
  if (!bigRes.valid) {
    assert.equal(bigRes.code, "FILE_TOO_LARGE");
    assert.match(bigRes.message, /Maximum file size: 10 MB/);
  }

  const docRes = validateUploadFile({
    name: "legacy.doc",
    size: 1024,
    type: "application/msword",
  });
  assert.equal(docRes.valid, false);
  if (!docRes.valid) {
    assert.equal(docRes.code, "UNSUPPORTED_LEGACY_WORD");
  }

  const docmRes = validateUploadFile({
    name: "macro.docm",
    size: 2048,
    type: "",
  });
  assert.equal(docmRes.valid, false);
  if (!docmRes.valid) {
    assert.equal(docmRes.code, "UNSUPPORTED_LEGACY_WORD");
  }

  const mediaRes = validateUploadFile({
    name: "video.mp4",
    size: 2048,
    type: "video/mp4",
  });
  assert.equal(mediaRes.valid, false);
  if (!mediaRes.valid) {
    assert.equal(mediaRes.code, "UNSUPPORTED_MEDIA");
  }

  const xlsxRes = validateUploadFile({
    name: "sheet.xlsx",
    size: 2048,
    type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  });
  assert.equal(xlsxRes.valid, false);
  if (!xlsxRes.valid) {
    assert.equal(xlsxRes.code, "UNSUPPORTED_FILE_TYPE");
  }

  const rawRes = validateUploadFile({
    name: "camera.dng",
    size: 4096,
    type: "image/x-adobe-dng",
  });
  assert.equal(rawRes.valid, false);
  if (!rawRes.valid) {
    assert.equal(rawRes.code, "UNSUPPORTED_FILE_TYPE");
  }
});

test("validateUploadFile accepts valid image, PDF, and DOCX uploads", () => {
  assert.deepEqual(
    validateUploadFile({ name: "photo.jpg", size: 512, type: "image/jpeg" }),
    { valid: true, kind: "image" }
  );
  assert.deepEqual(
    validateUploadFile({ name: "doc.pdf", size: 1024, type: "application/pdf" }),
    { valid: true, kind: "pdf" }
  );
  assert.deepEqual(
    validateUploadFile({
      name: "brief.docx",
      size: 4096,
      type: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    }),
    { valid: true, kind: "docx" }
  );
});
