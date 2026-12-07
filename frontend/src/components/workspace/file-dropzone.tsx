"use client";

import Link from "next/link";
import {
  useRef,
  useState,
  type ChangeEvent,
  type DragEvent,
} from "react";
import {
  isDocxFile,
  isPdfFile,
  validateUploadFile,
} from "@/lib/file-utils";
import { DropzoneArtwork } from "@/components/workspace/dropzone-artwork";
import { FilePreviewTile } from "@/components/workspace/file-preview-tile";
import { ArrowRightIcon, UploadIcon } from "@/components/ui/icons";
import { Spinner } from "@/components/ui/spinner";
import { useWorkspaceFile } from "@/components/workspace/workspace-file-context";

export interface DropzoneFormatChip {
  label: string;
  limited?: boolean;
}

const DEFAULT_SUPPORTED_CHIPS: readonly DropzoneFormatChip[] = [
  { label: "JPEG" },
  { label: "PNG" },
  { label: "WebP" },
  { label: "PDF" },
  { label: "DOCX" },
  { label: "TIFF · HEIC (Read-only)", limited: true },
];

interface DropzoneNotice {
  kind: "info" | "error";
  label?: string;
  text: string;
}

export function FileDropzone({
  showInspectorLink = true,
  showCleanerLink = true,
  accept,
  stagedNote,
  supportedChips = DEFAULT_SUPPORTED_CHIPS,
  dropHeadline = "Drop a file here, or choose from your device",
  dropSummary = "Maximum 10 MB per file",
  isProcessing = false,
  processingStatus = "idle",
  processingLabel,
  processingError,
  onRetry,
}: {
  showInspectorLink?: boolean;
  showCleanerLink?: boolean;
  accept?: string;
  stepNumber?: string;
  title?: string;
  subtitle?: string;
  stagedNote?: string;
  supportedChips?: readonly DropzoneFormatChip[];
  dropHeadline?: string;
  dropSummary?: string;
  isProcessing?: boolean;
  processingStatus?: "idle" | "processing" | "success" | "error";
  processingLabel?: string;
  processingError?: string | null;
  onRetry?: () => void;
}) {
  const { stagedFile, fileInfo, selectFile, clearFile } = useWorkspaceFile();
  const inputRef = useRef<HTMLInputElement>(null);
  const dragDepthRef = useRef(0);
  const [isDragging, setIsDragging] = useState(false);
  const [isValidating, setIsValidating] = useState(false);
  const [notice, setNotice] = useState<DropzoneNotice | null>(null);

  const busy = isProcessing || processingStatus === "processing" || isValidating;

  const formatBadgeLabel = fileInfo
    ? fileInfo.extension !== "None"
      ? fileInfo.extension.replace(/^\./, "").toUpperCase()
      : fileInfo.category.toUpperCase()
    : "FILE";

  const openFilePicker = () => {
    if (busy) {
      return;
    }
    inputRef.current?.click();
  };

  const handleIncomingFiles = (files: FileList | null) => {
    if (!files || files.length === 0 || busy) {
      return;
    }

    setIsValidating(true);
    const firstFile = files[0];
    const validation = validateUploadFile(firstFile);

    if (!validation.valid) {
      const reasonLabel =
        validation.code === "FILE_TOO_LARGE"
          ? "File Too Large"
          : validation.code === "EMPTY_FILE"
            ? "Empty File"
            : "Unsupported Format";
      setNotice({ kind: "error", label: reasonLabel, text: validation.message });
      setIsValidating(false);
      return;
    }

    if (files.length > 1) {
      setNotice({
        kind: "info",
        label: "Single File Staged",
        text: `Staged "${firstFile.name}". One file can be active at a time.`,
      });
    } else {
      setNotice(null);
    }

    selectFile(firstFile);
    setIsValidating(false);
  };

  const handleInputChange = (event: ChangeEvent<HTMLInputElement>) => {
    handleIncomingFiles(event.target.files);
    event.target.value = "";
  };

  const handleDragEnter = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    event.stopPropagation();
    if (busy) return;
    dragDepthRef.current += 1;
    if (event.dataTransfer.types.includes("Files")) {
      setIsDragging(true);
    }
  };

  const handleDragOver = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    event.stopPropagation();
    event.dataTransfer.dropEffect = busy ? "none" : "copy";
  };

  const handleDragLeave = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    event.stopPropagation();
    dragDepthRef.current = Math.max(0, dragDepthRef.current - 1);
    if (dragDepthRef.current === 0) {
      setIsDragging(false);
    }
  };

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    event.stopPropagation();
    dragDepthRef.current = 0;
    setIsDragging(false);
    if (busy) return;

    if (event.dataTransfer.files.length === 0) {
      setNotice({
        kind: "error",
        label: "Invalid Drop",
        text: "Only local files can be staged here.",
      });
      return;
    }

    handleIncomingFiles(event.dataTransfer.files);
  };

  const handleClear = () => {
    if (busy) return;
    clearFile();
    setNotice(null);
    if (inputRef.current) {
      inputRef.current.value = "";
    }
  };

  return (
    <section
      aria-label="File staging"
      className="mrl-panel overflow-hidden"
    >
      <div className="p-5">
        <input
          ref={inputRef}
          type="file"
          accept={accept}
          onChange={handleInputChange}
          aria-label="Choose a file to stage"
          className="sr-only"
        />

        {!fileInfo ? (
          <div
            data-testid="file-dropzone-area"
            onDragEnter={handleDragEnter}
            onDragOver={handleDragOver}
            onDragLeave={handleDragLeave}
            onDrop={handleDrop}
            aria-label="File upload dropzone. Drag and drop a file here or click Select File."
            className={`group relative overflow-hidden rounded-[10px] border-[1.5px] border-dashed p-6 transition-all duration-200 sm:p-8 ${
              isDragging
                ? "border-[var(--mrl-accent)] bg-[var(--mrl-accent-soft)]"
                : "border-[var(--mrl-border-strong)] bg-[var(--mrl-bg)] hover:border-[var(--mrl-accent)]"
            }`}
          >
            {isValidating && (
              <div
                aria-hidden="true"
                className="mrl-upload-progress absolute inset-x-0 top-0 h-[3px]"
              >
                <span />
              </div>
            )}

            <div className="grid items-center gap-6 md:grid-cols-12">
              <div className="flex flex-col items-start text-left md:col-span-7">
                <DropzoneArtwork dragging={isDragging} busy={busy} />

                <p className="mt-4 text-base font-semibold tracking-tight text-[var(--mrl-ink)] sm:text-lg">
                  {isDragging
                    ? "Drop file to add"
                    : isValidating
                      ? "Checking file..."
                      : dropHeadline}
                </p>

                {isValidating ? (
                  <div
                    role="status"
                    aria-live="polite"
                    className="mt-1.5 inline-flex items-center gap-2 text-xs font-medium text-[var(--mrl-accent)]"
                  >
                    <Spinner className="h-3.5 w-3.5" />
                    <span>Reading file details...</span>
                  </div>
                ) : (
                  <p className="mt-1.5 text-sm text-[var(--mrl-ink-secondary)]">
                    {isDragging ? "Drop now to open preview" : dropSummary}
                  </p>
                )}

                <button
                  type="button"
                  disabled={busy}
                  onClick={openFilePicker}
                  className="mrl-btn-accent mt-5 min-h-11 rounded-[10px] px-7 py-2.5"
                >
                  <UploadIcon className="h-4 w-4" />
                  <span>{isValidating ? "Checking..." : "Select File"}</span>
                </button>
              </div>

              <div className="rounded-[10px] border border-[var(--mrl-border)] bg-[var(--mrl-surface)] p-4 text-left md:col-span-5">
                <p className="mrl-section-kicker">Supported Formats</p>
                <div className="mt-3 flex flex-wrap gap-1.5">
                  {supportedChips.map((chip) => (
                    <span
                      key={chip.label}
                      className={
                        chip.limited ? "mrl-chip mrl-chip-limited" : "mrl-chip"
                      }
                    >
                      {chip.label}
                    </span>
                  ))}
                </div>
              </div>
            </div>
          </div>
        ) : (
          <div
            onDragEnter={handleDragEnter}
            onDragOver={handleDragOver}
            onDragLeave={handleDragLeave}
            onDrop={handleDrop}
            className={`mrl-panel-reveal relative overflow-hidden rounded-[10px] border p-5 transition-all duration-200 ${
              isDragging
                ? "border-[var(--mrl-accent)] bg-[var(--mrl-accent-soft)]"
                : "border-[var(--mrl-border)] bg-[var(--mrl-bg)]"
            }`}
          >
            {busy && (
              <div
                aria-hidden="true"
                className="mrl-upload-progress absolute inset-x-0 top-0 h-[3px]"
              >
                <span />
              </div>
            )}
            <div className="grid gap-6 border-b border-[var(--mrl-border)] pb-5 md:grid-cols-12 md:items-center">
              <div className="md:col-span-5">
                {stagedFile && (
                  <FilePreviewTile
                    file={stagedFile}
                    fileName={fileInfo.name}
                    fallbackLabel={formatBadgeLabel}
                  />
                )}
              </div>

              <div className="min-w-0 space-y-4 md:col-span-7">
                <div>
                  <p
                    title={fileInfo.name}
                    className="break-all text-base font-semibold text-[var(--mrl-ink)] sm:truncate sm:break-normal"
                  >
                    {fileInfo.name}
                  </p>
                  <p className="mt-1 text-sm tabular-nums text-[var(--mrl-ink-secondary)]">
                    {fileInfo.category} · {fileInfo.formattedSize}
                  </p>
                  {busy && (
                    <p
                      role="status"
                      className="mt-2 inline-flex items-center gap-1.5 text-xs font-medium text-[var(--mrl-accent)]"
                    >
                      <Spinner className="h-3.5 w-3.5" />
                      <span>{processingLabel ?? "Working on your file..."}</span>
                    </p>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-2.5">
                  {showInspectorLink && (
                    <Link href="/inspector" className="mrl-btn-primary">
                      Inspect Metadata
                      <ArrowRightIcon className="h-4 w-4" />
                    </Link>
                  )}
                  {stagedFile && isPdfFile(stagedFile) && showInspectorLink && (
                    <Link href="/forensics" className="mrl-btn-indigo">
                      PDF Checks
                    </Link>
                  )}
                  {stagedFile && isDocxFile(stagedFile) && showInspectorLink && (
                    <Link href="/forensics" className="mrl-btn-indigo">
                      DOCX Checks
                    </Link>
                  )}
                  {showCleanerLink && (
                    <Link href="/cleaner" className="mrl-btn-accent">
                      Clean Metadata
                    </Link>
                  )}
                  <button
                    type="button"
                    disabled={busy}
                    onClick={openFilePicker}
                    className="mrl-btn-forest"
                  >
                    Replace
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={handleClear}
                    className="mrl-btn-danger"
                  >
                    Remove
                  </button>
                </div>
              </div>
            </div>

            <dl className="mt-4 grid grid-cols-1 gap-x-6 gap-y-3 sm:grid-cols-2 lg:grid-cols-3">
              <div>
                <dt className="mrl-section-kicker">Category</dt>
                <dd className="mt-1 text-xs font-medium text-[var(--mrl-ink)]">
                  {fileInfo.category}
                </dd>
              </div>

              <div>
                <dt className="mrl-section-kicker">Size</dt>
                <dd className="mt-1 text-xs tabular-nums text-[var(--mrl-ink)]">
                  {fileInfo.formattedSize} ({fileInfo.sizeBytes.toLocaleString()}{" "}
                  bytes)
                </dd>
              </div>

              <div>
                <dt className="mrl-section-kicker">Extension</dt>
                <dd className="mt-1 text-xs text-[var(--mrl-ink)]">
                  {fileInfo.extension}
                </dd>
              </div>

              <div>
                <dt className="mrl-section-kicker">MIME Type</dt>
                <dd className="mt-1 truncate text-xs text-[var(--mrl-ink)]">
                  {fileInfo.mimeType}
                </dd>
              </div>

              <div className="sm:col-span-2">
                <dt className="mrl-section-kicker">Last Modified</dt>
                <dd className="mt-1 text-xs tabular-nums text-[var(--mrl-ink)]">
                  {fileInfo.lastModifiedDisplay}
                </dd>
              </div>
            </dl>

            {stagedNote && (
              <p className="mt-4 border-t border-[var(--mrl-border)] pt-3 text-xs text-[var(--mrl-ink-secondary)]">
                {stagedNote}
              </p>
            )}
          </div>
        )}

        {(notice || processingError) && (
          <div
            role={notice?.kind === "error" || processingError ? "alert" : "status"}
            aria-live="polite"
            className={`mrl-panel-reveal mt-4 flex flex-wrap items-center justify-between gap-3 rounded-[8px] border px-4 py-3 text-sm ${
              notice?.kind === "error" || processingError
                ? "border-red-500/45 border-l-4 border-l-red-600 bg-red-500/10 text-red-700 dark:text-red-300"
                : "border-[var(--mrl-accent)] bg-[var(--mrl-accent-soft)] text-[var(--mrl-ink)]"
            }`}
          >
            <div className="space-y-0.5">
              {(notice?.label || processingError) && (
                <p className="font-semibold">
                  {processingError ? "Could not read file" : notice?.label}
                </p>
              )}
              <p className={notice?.kind === "error" || processingError ? "opacity-90" : "text-[var(--mrl-ink-secondary)]"}>
                {processingError ?? notice?.text}
              </p>
            </div>

            <div className="flex shrink-0 items-center gap-2">
              {processingError && onRetry && (
                <button
                  type="button"
                  onClick={onRetry}
                  className="mrl-btn-accent min-h-7 px-2.5 py-1 text-xs"
                >
                  Retry
                </button>
              )}
              {notice?.kind === "error" && fileInfo && (
                <button
                  type="button"
                  onClick={openFilePicker}
                  className="mrl-btn-secondary min-h-7 px-2.5 py-1 text-xs"
                >
                  Select another file
                </button>
              )}
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
