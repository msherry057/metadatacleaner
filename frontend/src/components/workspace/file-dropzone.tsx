"use client";

import Link from "next/link";
import {
  useEffect,
  useRef,
  useState,
  type ChangeEvent,
  type DragEvent,
} from "react";
import {
  isBrowserPreviewableImage,
  isDocxFile,
  isPdfFile,
  validateUploadFile,
} from "@/lib/file-utils";
import { DropzoneArtwork } from "@/components/workspace/dropzone-artwork";
import { ArrowRightIcon, UploadIcon } from "@/components/ui/icons";
import { Spinner } from "@/components/ui/spinner";
import { StatusBadge } from "@/components/ui/status-badge";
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

interface LocalPreviewState {
  file: File;
  url: string;
  failed: boolean;
}

interface DropzoneNotice {
  kind: "info" | "error";
  label?: string;
  text: string;
}

export function FileDropzone({
  showInspectorLink = true,
  showCleanerLink = true,
  accept,
  stepNumber,
  title = "Source File",
  subtitle = "Select a file to stage.",
  stagedNote,
  supportedChips = DEFAULT_SUPPORTED_CHIPS,
  dropHeadline = "Drop a file here, or select from your device",
  dropSummary = "Maximum 10 MB per upload",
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
  const [previewState, setPreviewState] = useState<LocalPreviewState | null>(
    null
  );

  const busy = isProcessing || processingStatus === "processing" || isValidating;
  const canPreviewInBrowser = stagedFile
    ? isBrowserPreviewableImage(stagedFile)
    : false;

  useEffect(() => {
    if (!stagedFile || !canPreviewInBrowser) {
      return;
    }

    let cancelled = false;
    const objectUrl = URL.createObjectURL(stagedFile);

    Promise.resolve().then(() => {
      if (!cancelled) {
        setPreviewState({ file: stagedFile, url: objectUrl, failed: false });
      }
    });

    return () => {
      cancelled = true;
      URL.revokeObjectURL(objectUrl);
    };
  }, [stagedFile, canPreviewInBrowser]);

  const activePreviewUrl =
    stagedFile &&
    canPreviewInBrowser &&
    previewState?.file === stagedFile &&
    !previewState.failed
      ? previewState.url
      : null;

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

  const statusBadge = busy ? (
    <StatusBadge
      variant="checking"
      label={isValidating ? "Validating" : "Processing"}
      showDot
    />
  ) : processingStatus === "error" || processingError ? (
    <StatusBadge variant="offline" label="Failed" showDot />
  ) : processingStatus === "success" ? (
    <StatusBadge variant="available" label="Completed" showDot />
  ) : fileInfo ? (
    <StatusBadge variant="available" label="Staged" showDot />
  ) : (
    <StatusBadge variant="planned" label="Awaiting File" showDot />
  );

  return (
    <section
      aria-labelledby="file-staging-heading"
      className="mrl-panel overflow-hidden"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)] px-5 py-3">
        <div className="flex items-center gap-2.5">
          {stepNumber && (
            <span className="inline-flex h-5 shrink-0 items-center rounded-[4px] border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface)] px-1.5 text-[11px] font-medium tabular-nums text-[var(--mrl-ink)]">
              {stepNumber}
            </span>
          )}
          <div>
            <h2
              id="file-staging-heading"
              className="text-sm font-medium tracking-tight text-[var(--mrl-ink)]"
            >
              {title}
            </h2>
            {subtitle && (
              <p className="mt-0.5 text-xs text-[var(--mrl-ink-secondary)]">{subtitle}</p>
            )}
          </div>
        </div>
        {statusBadge}
      </div>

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
            onClick={openFilePicker}
            onDragEnter={handleDragEnter}
            onDragOver={handleDragOver}
            onDragLeave={handleDragLeave}
            onDrop={handleDrop}
            aria-label="File upload dropzone. Drag and drop a file here or click Select File."
            className={`group relative flex cursor-pointer flex-col items-center justify-center overflow-hidden rounded-[10px] border-[1.5px] border-dashed px-6 py-11 text-center transition-all duration-200 sm:px-10 sm:py-13 ${
              isDragging
                ? "border-[var(--mrl-accent)] bg-[var(--mrl-accent-soft)]"
                : "border-[var(--mrl-border-strong)] bg-[var(--mrl-bg)] hover:border-[var(--mrl-accent)] hover:bg-[var(--mrl-surface-subtle)]"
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

            <DropzoneArtwork dragging={isDragging} busy={busy} />

            <p className="mt-4 text-[15px] font-medium tracking-tight text-[var(--mrl-ink)] sm:text-base">
              {isDragging
                ? "Release to stage file"
                : isValidating
                  ? "Validating file..."
                  : dropHeadline}
            </p>

            {isValidating ? (
              <div
                role="status"
                aria-live="polite"
                className="mt-2 inline-flex items-center gap-2 text-xs font-medium text-[var(--mrl-accent)]"
              >
                <Spinner className="h-3.5 w-3.5" />
                <span>Checking file format and preparing local preview...</span>
              </div>
            ) : (
              <p className="mt-1.5 text-xs text-[var(--mrl-ink-secondary)]">
                {isDragging
                  ? "Local validation begins immediately on drop"
                  : dropSummary}
              </p>
            )}

            <button
              type="button"
              disabled={busy}
              onClick={(event) => {
                event.stopPropagation();
                openFilePicker();
              }}
              className="mrl-btn-accent mt-6 min-h-11 rounded-[10px] px-7 py-2.5 text-sm"
            >
              <UploadIcon className="h-4 w-4" />
              <span>{isValidating ? "Validating..." : "Select File"}</span>
            </button>

            <div className="mt-6 flex flex-wrap items-center justify-center gap-1.5">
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
        ) : (
          <div
            onDragEnter={handleDragEnter}
            onDragOver={handleDragOver}
            onDragLeave={handleDragLeave}
            onDrop={handleDrop}
            className={`mrl-panel-reveal relative overflow-hidden rounded-[10px] border p-4 transition-all duration-200 ${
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
            <div className="space-y-4 border-b border-[var(--mrl-border)] pb-4">
              <div className="flex min-w-0 items-start gap-3.5">
                <div className="shrink-0">
                  {activePreviewUrl ? (
                    <div className="overflow-hidden rounded-[4px] border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface)]">
                      <div className="flex h-20 w-24 items-center justify-center bg-[var(--mrl-surface-subtle)] p-1">
                        {/* eslint-disable-next-line @next/next/no-img-element */}
                        <img
                          src={activePreviewUrl}
                          alt={`Local preview of ${fileInfo.name}`}
                          onError={() =>
                            setPreviewState((prev) =>
                              prev && prev.file === stagedFile
                                ? { ...prev, failed: true }
                                : prev
                            )
                          }
                          className="max-h-full max-w-full object-contain"
                        />
                      </div>
                      <div className="border-t border-[var(--mrl-border)] bg-[var(--mrl-surface)] px-1.5 py-0.5 text-center text-[10px] font-medium text-[var(--mrl-ink-secondary)]">
                        Preview
                      </div>
                    </div>
                  ) : (
                    <div className="flex h-[102px] w-24 flex-col items-center justify-center rounded-[4px] border border-[var(--mrl-border)] bg-[var(--mrl-surface)] px-2 text-center">
                      <span className="rounded-[3px] border border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)] px-2 py-0.5 text-[11px] font-medium text-[var(--mrl-ink)]">
                        {formatBadgeLabel}
                      </span>
                      <span className="mt-1.5 text-[10px] leading-tight text-[var(--mrl-ink-secondary)]">
                        No preview
                      </span>
                    </div>
                  )}
                </div>

                <div className="min-w-0 flex-1 pt-0.5">
                  <p
                    title={fileInfo.name}
                    className="break-all text-sm font-medium text-[var(--mrl-ink)] sm:truncate sm:break-normal"
                  >
                    {fileInfo.name}
                  </p>
                  <p className="mt-1 whitespace-nowrap text-xs tabular-nums text-[var(--mrl-ink-secondary)]">
                    {fileInfo.category} · {fileInfo.formattedSize}
                  </p>
                  {busy && (
                    <p
                      role="status"
                      className="mt-2 inline-flex items-center gap-1.5 text-xs font-medium text-[var(--mrl-accent)]"
                    >
                      <Spinner className="h-3.5 w-3.5" />
                      <span>{processingLabel ?? "Processing file..."}</span>
                    </p>
                  )}
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                {showInspectorLink && (
                  <Link href="/inspector" className="mrl-btn-primary text-xs">
                    Inspect Metadata
                    <ArrowRightIcon className="h-3.5 w-3.5" />
                  </Link>
                )}
                {stagedFile && isPdfFile(stagedFile) && showInspectorLink && (
                  <Link href="/forensics" className="mrl-btn-secondary">
                    PDF Forensics
                  </Link>
                )}
                {stagedFile && isDocxFile(stagedFile) && showInspectorLink && (
                  <Link href="/forensics" className="mrl-btn-secondary">
                    DOCX Forensics
                  </Link>
                )}
                {showCleanerLink && (
                  <Link href="/cleaner" className="mrl-btn-secondary">
                    Clean Metadata
                  </Link>
                )}
                <button
                  type="button"
                  disabled={busy}
                  onClick={openFilePicker}
                  className="mrl-btn-secondary"
                >
                  Replace
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={handleClear}
                  className="mrl-btn-danger"
                >
                  Clear
                </button>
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
            className={`mrl-panel-reveal mt-3 flex flex-wrap items-center justify-between gap-3 rounded-[4px] border px-3.5 py-2.5 text-xs ${
              notice?.kind === "error" || processingError
                ? "border-[var(--mrl-ink)] bg-[var(--mrl-surface-subtle)] text-[var(--mrl-ink)]"
                : "border-[var(--mrl-accent)] bg-[var(--mrl-accent-soft)] text-[var(--mrl-ink)]"
            }`}
          >
            <div className="space-y-0.5">
              {(notice?.label || processingError) && (
                <p className="font-medium text-[var(--mrl-ink)]">
                  {processingError ? "Processing failed" : notice?.label}
                </p>
              )}
              <p className="text-[var(--mrl-ink-secondary)]">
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
