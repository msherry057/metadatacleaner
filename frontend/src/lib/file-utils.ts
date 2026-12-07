export type FileCategory =
  | "Image"
  | "Document"
  | "Video"
  | "Audio"
  | "Other";

export const MAX_UPLOAD_SIZE_BYTES = 10 * 1024 * 1024;

export interface StagedFileMetadata {
  name: string;
  sizeBytes: number;
  formattedSize: string;
  mimeType: string;
  extension: string;
  category: FileCategory;
  lastModifiedIso: string;
  lastModifiedDisplay: string;
}

export type SupportedUploadKind = "image" | "pdf" | "docx";

export type UploadValidationCode =
  | "EMPTY_FILE"
  | "FILE_TOO_LARGE"
  | "UNSUPPORTED_LEGACY_WORD"
  | "UNSUPPORTED_MEDIA"
  | "UNSUPPORTED_FILE_TYPE";

export type UploadValidationResult =
  | { valid: true; kind: SupportedUploadKind }
  | { valid: false; code: UploadValidationCode; message: string };

const SUPPORTED_IMAGE_EXTENSIONS = new Set([
  "jpg",
  "jpeg",
  "jpe",
  "png",
  "webp",
  "tif",
  "tiff",
  "heic",
  "heif",
  "hif",
]);

const LEGACY_OR_MACRO_WORD_EXTENSIONS = new Set([
  "doc",
  "docm",
  "dot",
  "dotm",
  "dotx",
]);

const IMAGE_EXTENSIONS = new Set([
  ...SUPPORTED_IMAGE_EXTENSIONS,
  "gif",
  "bmp",
  "avif",
]);

const DOCUMENT_EXTENSIONS = new Set([
  "pdf",
  "doc",
  "docx",
  "xls",
  "xlsx",
  "ppt",
  "pptx",
  "odt",
  "ods",
  "odp",
  "rtf",
]);

const VIDEO_EXTENSIONS = new Set([
  "mp4",
  "mov",
  "mkv",
  "webm",
  "avi",
  "m4v",
]);

const AUDIO_EXTENSIONS = new Set([
  "mp3",
  "wav",
  "flac",
  "m4a",
  "aac",
  "ogg",
  "opus",
]);

const BROWSER_PREVIEW_IMAGE_EXTENSIONS = new Set([
  "jpg",
  "jpeg",
  "jpe",
  "png",
  "webp",
  "gif",
  "bmp",
  "avif",
  "ico",
]);

const BROWSER_PREVIEW_IMAGE_MIME_TYPES = new Set([
  "image/jpeg",
  "image/jpg",
  "image/png",
  "image/webp",
  "image/gif",
  "image/bmp",
  "image/avif",
  "image/x-icon",
  "image/vnd.microsoft.icon",
]);

/**
 * Returns true only for raster formats browsers decode reliably in `<img>`.
 * Formats like TIFF, HEIC/HEIF, and RAW require server-side processing or
 * specialized decoders and intentionally fall back to a format badge.
 */
export function isBrowserPreviewableImage(file: {
  name: string;
  type?: string;
}): boolean {
  const mime = (file.type ?? "").toLowerCase().trim();
  const ext = extractExtension(file.name);

  if (BROWSER_PREVIEW_IMAGE_MIME_TYPES.has(mime)) {
    return true;
  }
  if (mime.startsWith("image/") && mime !== "image/tiff" && mime !== "image/heic" && mime !== "image/heif") {
    return BROWSER_PREVIEW_IMAGE_EXTENSIONS.has(ext);
  }
  return !mime && BROWSER_PREVIEW_IMAGE_EXTENSIONS.has(ext);
}

export function isPdfFile(file: {
  name: string;
  type?: string;
}): boolean {
  const mime = (file.type ?? "").toLowerCase().trim();
  const ext = extractExtension(file.name);
  if (mime === "application/pdf" || mime === "application/x-pdf") {
    return true;
  }
  return ext === "pdf";
}

export const DOCX_MIME_TYPE =
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document";

export function isDocxFile(file: {
  name: string;
  type?: string;
}): boolean {
  const mime = (file.type ?? "").toLowerCase().trim();
  const ext = extractExtension(file.name);
  if (mime === DOCX_MIME_TYPE) {
    return true;
  }
  return ext === "docx";
}

export function extractExtension(filename: string): string {
  const lastDot = filename.lastIndexOf(".");
  if (lastDot <= 0 || lastDot === filename.length - 1) {
    return "";
  }
  return filename.slice(lastDot + 1).toLowerCase();
}

export function formatFileSize(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) {
    return "0 B";
  }
  if (bytes < 1024) {
    return `${bytes} B`;
  }
  const units = ["KB", "MB", "GB", "TB"];
  let value = bytes / 1024;
  let unitIndex = 0;
  while (value >= 1024 && unitIndex < units.length - 1) {
    value /= 1024;
    unitIndex += 1;
  }
  return `${value.toFixed(value >= 100 ? 0 : value >= 10 ? 1 : 2)} ${units[unitIndex]}`;
}

export function classifyFileCategory(
  mimeType: string,
  extension: string
): FileCategory {
  if (mimeType.startsWith("image/") || IMAGE_EXTENSIONS.has(extension)) {
    return "Image";
  }
  if (mimeType.startsWith("video/") || VIDEO_EXTENSIONS.has(extension)) {
    return "Video";
  }
  if (mimeType.startsWith("audio/") || AUDIO_EXTENSIONS.has(extension)) {
    return "Audio";
  }
  if (
    mimeType === "application/pdf" ||
    mimeType.includes("officedocument") ||
    mimeType.includes("msword") ||
    DOCUMENT_EXTENSIONS.has(extension)
  ) {
    return "Document";
  }
  return "Other";
}

export function extractBasicFileInfo(file: File): StagedFileMetadata {
  const extension = extractExtension(file.name);
  const mimeType = file.type || "Unreported by browser";
  const modifiedDate = new Date(file.lastModified);
  const hasValidDate = !Number.isNaN(modifiedDate.getTime());

  return {
    name: file.name,
    sizeBytes: file.size,
    formattedSize: formatFileSize(file.size),
    mimeType,
    extension: extension ? `.${extension}` : "None",
    category: classifyFileCategory(file.type, extension),
    lastModifiedIso: hasValidDate ? modifiedDate.toISOString() : "",
    lastModifiedDisplay: hasValidDate
      ? modifiedDate.toLocaleString("en-US", {
          year: "numeric",
          month: "short",
          day: "2-digit",
          hour: "2-digit",
          minute: "2-digit",
          hour12: false,
        })
      : "Unknown",
  };
}

export function buildFileIdentityKey(
  file: Pick<File, "name" | "size" | "lastModified" | "type">
): string {
  return `${file.name}::${file.size}::${file.lastModified ?? 0}::${file.type || "unknown"}`;
}

export async function computeFileSha256(file: File): Promise<string | null> {
  if (
    typeof globalThis === "undefined" ||
    !globalThis.crypto?.subtle ||
    typeof file.arrayBuffer !== "function"
  ) {
    return null;
  }

  try {
    const buffer = await file.arrayBuffer();
    const digest = await globalThis.crypto.subtle.digest("SHA-256", buffer);
    return Array.from(new Uint8Array(digest))
      .map((byte) => byte.toString(16).padStart(2, "0"))
      .join("");
  } catch {
    return null;
  }
}

export function validateUploadFile(
  file: Pick<File, "name" | "size" | "type">,
  options: { allowDocuments?: boolean; roleLabel?: string } = {}
): UploadValidationResult {
  const { allowDocuments = true, roleLabel } = options;
  const prefix = roleLabel ? `${roleLabel}: ` : "";
  const fileLabel = file.name?.trim() || "Selected file";

  if (!Number.isFinite(file.size) || file.size <= 0) {
    return {
      valid: false,
      code: "EMPTY_FILE",
      message: `${prefix}"${fileLabel}" is empty (0 bytes). Select a non-empty supported file.`,
    };
  }

  if (file.size > MAX_UPLOAD_SIZE_BYTES) {
    return {
      valid: false,
      code: "FILE_TOO_LARGE",
      message: `${prefix}"${fileLabel}" (${formatFileSize(file.size)}) exceeds the limit. Maximum file size: 10 MB.`,
    };
  }

  const ext = extractExtension(fileLabel);
  const mime = (file.type || "").toLowerCase();

  if (
    LEGACY_OR_MACRO_WORD_EXTENSIONS.has(ext) ||
    mime === "application/msword" ||
    mime === "application/vnd.ms-word.document.macroenabled.12"
  ) {
    return {
      valid: false,
      code: "UNSUPPORTED_LEGACY_WORD",
      message: `${prefix}"${fileLabel}" is a legacy or macro-enabled Word file (${ext ? `.${ext}` : mime}). Only standard .docx packages are supported.`,
    };
  }

  if (
    mime.startsWith("audio/") ||
    mime.startsWith("video/") ||
    VIDEO_EXTENSIONS.has(ext) ||
    AUDIO_EXTENSIONS.has(ext)
  ) {
    return {
      valid: false,
      code: "UNSUPPORTED_MEDIA",
      message: `${prefix}"${fileLabel}" is an audio/video file, which is not supported. Upload an image, PDF, or Word (.docx) document.`,
    };
  }

  if (isDocxFile(file)) {
    if (!allowDocuments) {
      return {
        valid: false,
        code: "UNSUPPORTED_FILE_TYPE",
        message: `${prefix}"${fileLabel}" is a Word (.docx) document, which is not supported for this image-only workflow.`,
      };
    }
    return { valid: true, kind: "docx" };
  }

  if (isPdfFile(file)) {
    if (!allowDocuments) {
      return {
        valid: false,
        code: "UNSUPPORTED_FILE_TYPE",
        message: `${prefix}"${fileLabel}" is a PDF document, which is not supported for this image-only workflow.`,
      };
    }
    return { valid: true, kind: "pdf" };
  }

  const isSupportedImageByExt = SUPPORTED_IMAGE_EXTENSIONS.has(ext);
  const isSupportedImageByMime = mime.startsWith("image/") && mime !== "image/svg+xml";

  // Allow extensionless image MIME or known raster extensions (backend still enforces magic-byte truth).
  if (
    (isSupportedImageByExt && (!mime || mime.startsWith("image/") || mime === "application/octet-stream")) ||
    (!ext && isSupportedImageByMime)
  ) {
    return { valid: true, kind: "image" };
  }

  return {
    valid: false,
    code: "UNSUPPORTED_FILE_TYPE",
    message: `${prefix}"${fileLabel}" is not a supported file type. Supported formats: JPEG, PNG, TIFF, WebP, HEIC/HEIF, PDF, and Word (.docx). Maximum file size: 10 MB.`,
  };
}
