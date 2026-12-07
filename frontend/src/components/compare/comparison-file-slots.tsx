"use client";

import {
  useEffect,
  useRef,
  useState,
  type ChangeEvent,
  type DragEvent,
} from "react";
import type { DocxFileInfo } from "@/lib/docx-types";
import {
  extractBasicFileInfo,
  isBrowserPreviewableImage,
  isDocxFile,
  isPdfFile,
  validateUploadFile,
} from "@/lib/file-utils";
import type { InspectedFileInfo } from "@/lib/inspect-types";
import type { PdfFileInfo } from "@/lib/pdf-types";
import { DropzoneArtwork } from "@/components/workspace/dropzone-artwork";
import { CompareIcon, UploadIcon } from "@/components/ui/icons";
import { Spinner } from "@/components/ui/spinner";
import { StatusBadge } from "@/components/ui/status-badge";
import { useWorkspaceFile } from "@/components/workspace/workspace-file-context";

const ACCEPT_COMPARE_FILES =
  "image/*,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,.jpg,.jpeg,.jpe,.png,.tif,.tiff,.webp,.heic,.heif,.hif,.pdf,.docx";

function getCompareFileKind(file: File): "docx" | "pdf" | "image" {
  if (isDocxFile(file)) {
    return "docx";
  }
  if (isPdfFile(file)) {
    return "pdf";
  }
  return "image";
}

interface LocalPreviewState {
  file: File;
  url: string;
  failed: boolean;
  naturalWidth?: number;
  naturalHeight?: number;
}

function formatDimensionsText(
  backendFile: InspectedFileInfo | undefined,
  preview: LocalPreviewState | null
): string | null {
  if (backendFile?.width != null && backendFile?.height != null) {
    return `${backendFile.width} × ${backendFile.height}`;
  }
  if (preview?.naturalWidth && preview?.naturalHeight) {
    return `${preview.naturalWidth} × ${preview.naturalHeight}`;
  }
  return null;
}

function ComparisonSlotCard({
  slotId,
  slotLabel,
  slotRole,
  file,
  backendFileInfo,
  backendPdfInfo,
  backendDocxInfo,
  hasError,
  disabled,
  stagedFile,
  onSelectFile,
  onClearFile,
}: {
  slotId: "file_a" | "file_b";
  slotLabel: string;
  slotRole: string;
  file: File | null;
  backendFileInfo?: InspectedFileInfo;
  backendPdfInfo?: PdfFileInfo;
  backendDocxInfo?: DocxFileInfo;
  hasError: boolean;
  disabled: boolean;
  stagedFile: File | null;
  onSelectFile: (file: File) => void;
  onClearFile: () => void;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const dragDepthRef = useRef(0);
  const [isDragging, setIsDragging] = useState(false);
  const [dropNotice, setDropNotice] = useState<{
    kind: "info" | "error";
    text: string;
  } | null>(null);
  const [previewState, setPreviewState] = useState<LocalPreviewState | null>(
    null
  );

  const fileInfo = file ? extractBasicFileInfo(file) : null;
  const canPreviewInBrowser = file ? isBrowserPreviewableImage(file) : false;

  useEffect(() => {
    if (!file || !canPreviewInBrowser) {
      return;
    }

    let cancelled = false;
    const objectUrl = URL.createObjectURL(file);

    Promise.resolve().then(() => {
      if (!cancelled) {
        setPreviewState({ file, url: objectUrl, failed: false });
      }
    });

    return () => {
      cancelled = true;
      URL.revokeObjectURL(objectUrl);
    };
  }, [file, canPreviewInBrowser]);

  const activePreview =
    file && canPreviewInBrowser && previewState?.file === file
      ? previewState
      : null;

  const activePreviewUrl =
    activePreview && !activePreview.failed ? activePreview.url : null;

  const dimensionsText = formatDimensionsText(backendFileInfo, activePreview);
  const formatLabel =
    backendFileInfo?.detected_format ??
    (fileInfo && fileInfo.extension !== "None"
      ? fileInfo.extension.replace(/^\./, "").toUpperCase()
      : fileInfo?.category ?? "IMAGE");

  const openPicker = () => {
    if (!disabled) {
      inputRef.current?.click();
    }
  };

  const handleFiles = (files: FileList | null) => {
    if (disabled || !files || files.length === 0) {
      return;
    }
    const candidate = files[0];
    const validation = validateUploadFile(candidate, { roleLabel: slotLabel });
    if (!validation.valid) {
      setDropNotice({ kind: "error", text: validation.message });
      return;
    }

    if (files.length > 1) {
      setDropNotice({
        kind: "info",
        text: `Multiple files dropped. Selected "${candidate.name}" for ${slotLabel}.`,
      });
    } else {
      setDropNotice(null);
    }
    onSelectFile(candidate);
  };

  const handleInputChange = (event: ChangeEvent<HTMLInputElement>) => {
    handleFiles(event.target.files);
    event.target.value = "";
  };

  const handleDragEnter = (event: DragEvent<HTMLDivElement>) => {
    if (disabled) {
      return;
    }
    event.preventDefault();
    event.stopPropagation();
    dragDepthRef.current += 1;
    if (event.dataTransfer.types.includes("Files")) {
      setIsDragging(true);
    }
  };

  const handleDragOver = (event: DragEvent<HTMLDivElement>) => {
    if (disabled) {
      return;
    }
    event.preventDefault();
    event.stopPropagation();
    event.dataTransfer.dropEffect = "copy";
  };

  const handleDragLeave = (event: DragEvent<HTMLDivElement>) => {
    if (disabled) {
      return;
    }
    event.preventDefault();
    event.stopPropagation();
    dragDepthRef.current = Math.max(0, dragDepthRef.current - 1);
    if (dragDepthRef.current === 0) {
      setIsDragging(false);
    }
  };

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    if (disabled) {
      return;
    }
    event.preventDefault();
    event.stopPropagation();
    dragDepthRef.current = 0;
    setIsDragging(false);

    if (event.dataTransfer.files.length === 0) {
      setDropNotice({
        kind: "error",
        text: "Only local image, PDF, or Word (.docx) files can be selected here.",
      });
      return;
    }
    handleFiles(event.dataTransfer.files);
  };

  return (
    <div
      className={`flex min-w-0 flex-col rounded-sm border bg-[var(--mrl-surface)] p-4 transition-colors duration-150 ${
        hasError
          ? "border-[var(--mrl-ink)] ring-2 ring-inset ring-[var(--mrl-ink)]/15"
          : isDragging
            ? "border-[var(--mrl-accent)] bg-[var(--mrl-accent-soft)]"
            : "border-[var(--mrl-border)]"
      }`}
      onDragEnter={handleDragEnter}
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      onDrop={handleDrop}
    >
      <input
        ref={inputRef}
        id={`compare-input-${slotId}`}
        type="file"
        accept={ACCEPT_COMPARE_FILES}
        onChange={handleInputChange}
        disabled={disabled}
        aria-label={`Select image, PDF, or DOCX for ${slotLabel}`}
        className="sr-only"
      />

      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--mrl-border)] pb-2.5">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <span className="inline-flex h-5 items-center rounded border border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)] px-1.5 font-mono text-[11px] font-semibold text-[var(--mrl-ink-secondary)]">
              {slotId === "file_a" ? "A" : "B"}
            </span>
            <h3 className="text-sm font-semibold text-[var(--mrl-ink)]">
              {slotLabel}
            </h3>
          </div>
          <p className="mt-0.5 text-[11px] text-[var(--mrl-ink-secondary)]">{slotRole}</p>
        </div>

        <StatusBadge
          variant={hasError ? "offline" : file ? "available" : "planned"}
          label={hasError ? "Validation Error" : file ? "Ready" : "Empty"}
          showDot
        />
      </div>

      {!fileInfo ? (
        <div
          onClick={openPicker}
          onDragEnter={handleDragEnter}
          onDragOver={handleDragOver}
          onDragLeave={handleDragLeave}
          onDrop={handleDrop}
          className={`group mt-3 flex flex-1 cursor-pointer flex-col items-center justify-center rounded-[10px] border-[1.5px] border-dashed px-4 py-8 text-center transition-all duration-200 ${
            isDragging
              ? "border-[var(--mrl-accent)] bg-[var(--mrl-accent-soft)]"
              : "border-[var(--mrl-border-strong)] bg-[var(--mrl-bg)] hover:border-[var(--mrl-accent)] hover:bg-[var(--mrl-surface-subtle)]"
          }`}
        >
          <DropzoneArtwork dragging={isDragging} busy={disabled} compact />

          <p className="mt-3 text-[13px] font-medium text-[var(--mrl-ink)]">
            {isDragging ? `Release for ${slotLabel}` : `Drop ${slotLabel} here`}
          </p>
          <p className="mt-1 text-[11px] text-[var(--mrl-ink-secondary)]">
            {isDragging
              ? "Ready to validate local file"
              : "or choose from your device (max 10 MB)"}
          </p>

          <button
            type="button"
            disabled={disabled}
            onClick={(e) => {
              e.stopPropagation();
              openPicker();
            }}
            className="mrl-btn-secondary mt-4 min-h-9 px-4 py-1.5 text-xs"
          >
            <UploadIcon className="h-3.5 w-3.5" />
            <span>Choose {slotLabel}</span>
          </button>

          <div className="mt-4 flex flex-wrap items-center justify-center gap-1">
            {["JPEG", "PNG", "WebP", "PDF", "DOCX"].map((tag) => (
              <span key={tag} className="mrl-chip">
                {tag}
              </span>
            ))}
          </div>
        </div>
      ) : (
        <div className="mrl-panel-reveal mt-3 flex flex-1 flex-col justify-between gap-3">
          <div className="flex min-w-0 items-start gap-3">
            <div className="shrink-0">
              {activePreviewUrl ? (
                <div className="flex h-16 w-20 items-center justify-center overflow-hidden rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] p-1">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={activePreviewUrl}
                    alt={`Local preview of ${fileInfo.name}`}
                    onLoad={(event) => {
                      const img = event.currentTarget;
                      setPreviewState((prev) =>
                        prev && prev.file === file
                          ? {
                              ...prev,
                              naturalWidth: img.naturalWidth,
                              naturalHeight: img.naturalHeight,
                            }
                          : prev
                      );
                    }}
                    onError={() =>
                      setPreviewState((prev) =>
                        prev && prev.file === file
                          ? { ...prev, failed: true }
                          : prev
                      )
                    }
                    className="max-h-full max-w-full object-contain"
                  />
                </div>
              ) : (
                <div className="flex h-16 w-20 flex-col items-center justify-center rounded border border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)] px-1.5 text-center">
                  <span className="font-mono text-[10px] font-semibold text-[var(--mrl-ink-secondary)]">
                    {formatLabel}
                  </span>
                  <span className="mt-0.5 text-[10px] text-[var(--mrl-ink-secondary)]">
                    No preview
                  </span>
                </div>
              )}
            </div>

            <div className="min-w-0 flex-1">
              <p
                title={fileInfo.name}
                className="break-all font-mono text-xs font-semibold text-[var(--mrl-ink)] sm:truncate sm:break-normal"
              >
                {fileInfo.name}
              </p>

              <dl className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1.5 text-[11px]">
                <div className="min-w-0">
                  <dt className="text-[var(--mrl-ink-secondary)]">Format</dt>
                  <dd className="font-mono font-medium text-[var(--mrl-ink)]">
                    {formatLabel}
                  </dd>
                </div>
                <div className="min-w-0">
                  <dt className="text-[var(--mrl-ink-secondary)]">Size</dt>
                  <dd className="font-mono tabular-nums font-medium text-[var(--mrl-ink)]">
                    {fileInfo.formattedSize}
                  </dd>
                </div>
                <div className="col-span-2 min-w-0">
                  <dt className="text-[var(--mrl-ink-secondary)]">
                    {file && isDocxFile(file)
                      ? "DOCX Package"
                      : file && isPdfFile(file)
                        ? "PDF Structure"
                        : "Dimensions"}
                  </dt>
                  <dd className="font-mono tabular-nums font-medium text-[var(--mrl-ink)]">
                    {file && isDocxFile(file)
                      ? backendDocxInfo
                        ? `${backendDocxInfo.entry_count} ZIP entries · ${backendDocxInfo.main_part_path}`
                        : "Verified on comparison"
                      : file && isPdfFile(file)
                        ? backendPdfInfo
                          ? `${backendPdfInfo.page_count ?? "?"} page(s) · PDF ${backendPdfInfo.pdf_version ?? "?"}`
                          : "Verified on comparison"
                        : dimensionsText ?? "Verified on comparison"}
                  </dd>
                </div>
              </dl>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 border-t border-[var(--mrl-border)] pt-2.5">
            <button
              type="button"
              onClick={openPicker}
              disabled={disabled}
              className="mrl-btn-secondary min-h-8 px-2.5 py-1 text-xs"
            >
              Replace
            </button>
            <button
              type="button"
              onClick={() => {
                setDropNotice(null);
                onClearFile();
              }}
              disabled={disabled}
              className="mrl-btn-danger min-h-8 px-2.5 py-1 text-xs"
            >
              Remove
            </button>
          </div>
        </div>
      )}

      {stagedFile && stagedFile !== file && (
        <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 rounded border border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/60 px-2.5 py-1.5 text-[11px]">
          <span className="min-w-0 truncate text-[var(--mrl-ink-secondary)]">
            Workspace file:{" "}
            <span className="font-mono text-[var(--mrl-ink)]">{stagedFile.name}</span>
          </span>
          <button
            type="button"
            disabled={disabled}
            onClick={() => {
              setDropNotice(null);
              onSelectFile(stagedFile);
            }}
            className="shrink-0 font-medium text-[var(--mrl-accent)] hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)] disabled:opacity-50"
          >
            Use staged
          </button>
        </div>
      )}

      {dropNotice && (
        <p
          role={dropNotice.kind === "error" ? "alert" : "status"}
          aria-live="polite"
          className={`mt-2 rounded border px-2.5 py-1.5 text-[11px] ${
            dropNotice.kind === "error"
              ? "border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] text-[var(--mrl-ink)]"
              : "border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] text-[var(--mrl-ink)]"
          }`}
        >
          {dropNotice.text}
        </p>
      )}
    </div>
  );
}

export function ComparisonFileSlots({
  fileA,
  fileB,
  backendFileA,
  backendFileB,
  backendPdfA,
  backendPdfB,
  backendDocxA,
  backendDocxB,
  errorField,
  isComparing,
  onSelectFileA,
  onSelectFileB,
  onClearFileA,
  onClearFileB,
  onSwapFiles,
  onClearBoth,
  onCompare,
  onCancel,
}: {
  fileA: File | null;
  fileB: File | null;
  backendFileA?: InspectedFileInfo;
  backendFileB?: InspectedFileInfo;
  backendPdfA?: PdfFileInfo;
  backendPdfB?: PdfFileInfo;
  backendDocxA?: DocxFileInfo;
  backendDocxB?: DocxFileInfo;
  errorField?: "file_a" | "file_b" | null;
  isComparing: boolean;
  onSelectFileA: (file: File) => void;
  onSelectFileB: (file: File) => void;
  onClearFileA: () => void;
  onClearFileB: () => void;
  onSwapFiles: () => void;
  onClearBoth: () => void;
  onCompare: () => void;
  onCancel: () => void;
}) {
  const { stagedFile } = useWorkspaceFile();
  const isMixedFileTypes = Boolean(
    fileA && fileB && getCompareFileKind(fileA) !== getCompareFileKind(fileB)
  );
  const canCompare = Boolean(fileA && fileB) && !isMixedFileTypes && !isComparing;

  return (
    <section
      aria-labelledby="compare-selection-heading"
      className="mrl-panel overflow-hidden"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--mrl-border)] px-5 py-3.5">
        <div>
          <div className="flex items-center gap-2">
            <span className="inline-flex h-5 items-center rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-1.5 font-mono text-[11px] font-semibold text-[var(--mrl-ink)]">
              01
            </span>
            <h2
              id="compare-selection-heading"
              className="text-sm font-semibold text-[var(--mrl-ink)]"
            >
              Select Files to Compare
            </h2>
          </div>
          <p className="mt-0.5 text-xs text-[var(--mrl-ink-secondary)]">
            Choose two images, two PDFs, or two Word (.docx) files (File A vs.
            File B). Original local files remain untouched.
          </p>
        </div>

        <StatusBadge
          variant={fileA && fileB ? "available" : "planned"}
          label={fileA && fileB ? "2 Files Ready" : "Select 2 Files"}
          showDot
        />
      </div>

      <div className="space-y-4 p-4 sm:p-5">
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <ComparisonSlotCard
            slotId="file_a"
            slotLabel="File A"
            slotRole="Baseline / original file"
            file={fileA}
            backendFileInfo={backendFileA}
            backendPdfInfo={backendPdfA}
            backendDocxInfo={backendDocxA}
            hasError={errorField === "file_a"}
            disabled={isComparing}
            stagedFile={stagedFile}
            onSelectFile={onSelectFileA}
            onClearFile={onClearFileA}
          />

          <ComparisonSlotCard
            slotId="file_b"
            slotLabel="File B"
            slotRole="Cleaned or comparison target file"
            file={fileB}
            backendFileInfo={backendFileB}
            backendPdfInfo={backendPdfB}
            backendDocxInfo={backendDocxB}
            hasError={errorField === "file_b"}
            disabled={isComparing}
            stagedFile={stagedFile}
            onSelectFile={onSelectFileB}
            onClearFile={onClearFileB}
          />
        </div>

        {isMixedFileTypes && (
          <div
            role="alert"
            className="rounded-md border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-3.5 py-2.5 text-xs text-[var(--mrl-ink)]"
          >
            Cannot compare files of different document types. Select two images,
            two PDF documents, or two Word (.docx) documents before running
            comparison.
          </div>
        )}

        <div className="flex flex-col gap-3 rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/60 p-3.5 sm:flex-row sm:items-center sm:justify-between">
          <p className="text-xs text-[var(--mrl-ink-secondary)]">
            Both files are validated independently (Maximum file size: 10 MB
            each) and compared read-only using structural checks and SHA-256
            hashing.
          </p>

          <div className="flex flex-wrap items-center gap-2 sm:shrink-0">
            <button
              type="button"
              onClick={onSwapFiles}
              disabled={isComparing || (!fileA && !fileB)}
              className="mrl-btn-secondary"
            >
              Swap A ↔ B
            </button>

            <button
              type="button"
              onClick={onClearBoth}
              disabled={isComparing || (!fileA && !fileB)}
              className="mrl-btn-secondary"
            >
              Clear Both
            </button>

            {isComparing ? (
              <button
                type="button"
                onClick={onCancel}
                className="mrl-btn-danger"
              >
                <Spinner className="h-3.5 w-3.5 text-[var(--mrl-ink)]" />
                Cancel Comparison
              </button>
            ) : (
              <button
                type="button"
                onClick={onCompare}
                disabled={!canCompare}
                className="mrl-btn-primary"
              >
                <CompareIcon className="h-4 w-4" />
                Compare Files
              </button>
            )}
          </div>
        </div>
      </div>
    </section>
  );
}
