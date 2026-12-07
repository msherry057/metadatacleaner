"use client";

import { useEffect, useState } from "react";
import {
  isBrowserPreviewableImage,
  isDocxFile,
  isPdfFile,
} from "@/lib/file-utils";

interface LocalObjectUrlState {
  file: File;
  url: string;
  failed: boolean;
  naturalWidth?: number;
  naturalHeight?: number;
}

function getExtensionLabel(file: File, fallbackLabel?: string): string {
  const dotIndex = file.name.lastIndexOf(".");
  if (dotIndex > 0 && dotIndex < file.name.length - 1) {
    return file.name.slice(dotIndex + 1).toUpperCase();
  }
  if (isPdfFile(file)) return "PDF";
  if (isDocxFile(file)) return "DOCX";
  return fallbackLabel ?? "FILE";
}

function OfficialFileIcon({
  extension,
  compact = false,
  subtitle,
}: {
  extension: string;
  compact?: boolean;
  subtitle?: string;
}) {
  const ext = extension.toUpperCase();
  const isPdf = ext === "PDF";
  const isWord = ext === "DOCX" || ext === "DOC";
  const isImage = [
    "JPG",
    "JPEG",
    "JPE",
    "PNG",
    "WEBP",
    "GIF",
    "TIF",
    "TIFF",
    "HEIC",
    "HEIF",
    "HIF",
  ].includes(ext);

  const iconSize = compact ? "h-10 w-10" : "h-16 w-16";

  if (isPdf) {
    return (
      <div className="flex flex-col items-center justify-center text-center">
        <svg
          viewBox="0 0 64 64"
          aria-hidden="true"
          className={iconSize}
          fill="none"
        >
          <path
            d="M14 6h24l14 14v36a4 4 0 0 1-4 4H14a4 4 0 0 1-4-4V10a4 4 0 0 1 4-4Z"
            fill="#FFFFFF"
            stroke="#D6D3D1"
            strokeWidth="2"
          />
          <path d="M38 6v14h14L38 6Z" fill="#E7E5E4" />
          <path
            d="M32 23c-1.1 0-1.9.8-2 2.2-.2 2.4.7 6.3 2.5 9.8-1.5 3.6-3.7 7.6-5.7 10.1-2.8 1.2-6.5 3-7.1 5.1-.4 1.3.5 2.5 1.9 2.5 2.1 0 4.5-2.7 6.6-6.2 3.1-1.1 7-2.2 10.2-2.7 2.5 1.8 5.2 2.9 6.9 2.9 1.6 0 2.5-1.1 2.3-2.5-.3-1.8-2.8-2.6-6.2-2.4-2.5-1.9-4.9-4.7-6.6-7.8.9-2.8 1.4-5.7 1.1-7.8-.2-2-.9-3.2-2-3.2Z"
            stroke="#B91C1C"
            strokeWidth="2.1"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <rect x="8" y="42" width="32" height="14" rx="3" fill="#B91C1C" />
          <text
            x="24"
            y="52.2"
            textAnchor="middle"
            fill="#FFFFFF"
            fontSize="9.5"
            fontWeight="700"
            fontFamily="system-ui, -apple-system, sans-serif"
          >
            PDF
          </text>
        </svg>
        {!compact && subtitle && (
          <span className="mt-2.5 text-xs font-medium text-[var(--mrl-ink-secondary)]">
            {subtitle}
          </span>
        )}
      </div>
    );
  }

  if (isWord) {
    return (
      <div className="flex flex-col items-center justify-center text-center">
        <svg
          viewBox="0 0 64 64"
          aria-hidden="true"
          className={iconSize}
          fill="none"
        >
          <path
            d="M18 6h24l14 14v36a4 4 0 0 1-4 4H18a4 4 0 0 1-4-4V10a4 4 0 0 1 4-4Z"
            fill="#FFFFFF"
            stroke="#CBD5E1"
            strokeWidth="2"
          />
          <path d="M42 6v14h14L42 6Z" fill="#E2E8F0" />
          <path
            d="M27 25h21M27 32h21M27 39h16M27 46h13"
            stroke="#94A3B8"
            strokeWidth="2.2"
            strokeLinecap="round"
          />
          <rect x="6" y="18" width="26" height="28" rx="4" fill="#185ABD" />
          <path
            d="M12.5 25.5 15.8 39l3.2-10.2L22.2 39l3.3-13.5"
            stroke="#FFFFFF"
            strokeWidth="2.4"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
        {!compact && (
          <div className="mt-2.5 flex flex-col items-center gap-1">
            <span className="rounded-[5px] bg-[#185ABD]/12 px-2 py-0.5 text-[11px] font-semibold tracking-wide text-[#185ABD] dark:bg-[#3b82f6]/18 dark:text-[#7cb2ff]">
              {ext}
            </span>
            {subtitle && (
              <span className="text-xs text-[var(--mrl-ink-secondary)]">
                {subtitle}
              </span>
            )}
          </div>
        )}
      </div>
    );
  }

  if (isImage) {
    const badgeColor =
      ext === "PNG"
        ? "#0F766E"
        : ext === "WEBP"
          ? "#2563EB"
          : ext === "TIF" || ext === "TIFF" || ext === "HEIC" || ext === "HEIF" || ext === "HIF"
            ? "#B45309"
            : "#1D4ED8";

    return (
      <div className="flex flex-col items-center justify-center text-center">
        <svg
          viewBox="0 0 64 64"
          aria-hidden="true"
          className={iconSize}
          fill="none"
        >
          <rect
            x="8"
            y="10"
            width="48"
            height="44"
            rx="6"
            fill="#FFFFFF"
            stroke="#CBD5E1"
            strokeWidth="2"
          />
          <circle cx="22" cy="24" r="4.5" fill="#F59E0B" />
          <path
            d="m14 45 12-13 8 8 6-6 10 11H14Z"
            fill={badgeColor}
            opacity="0.85"
          />
          <rect x="14" y="42" width="36" height="14" rx="3" fill={badgeColor} />
          <text
            x="32"
            y="52"
            textAnchor="middle"
            fill="#FFFFFF"
            fontSize="8.5"
            fontWeight="700"
            fontFamily="system-ui, -apple-system, sans-serif"
          >
            {ext.slice(0, 5)}
          </text>
        </svg>
        {!compact && subtitle && (
          <span className="mt-2.5 text-xs text-[var(--mrl-ink-secondary)]">
            {subtitle}
          </span>
        )}
      </div>
    );
  }

  return (
    <div className="flex flex-col items-center justify-center text-center">
      <svg
        viewBox="0 0 64 64"
        aria-hidden="true"
        className={iconSize}
        fill="none"
      >
        <path
          d="M14 6h24l14 14v36a4 4 0 0 1-4 4H14a4 4 0 0 1-4-4V10a4 4 0 0 1 4-4Z"
          fill="#FFFFFF"
          stroke="#CBD5E1"
          strokeWidth="2"
        />
        <path d="M38 6v14h14L38 6Z" fill="#E2E8F0" />
        <rect x="12" y="38" width="40" height="14" rx="3" fill="#475569" />
        <text
          x="32"
          y="48"
          textAnchor="middle"
          fill="#FFFFFF"
          fontSize="9"
          fontWeight="700"
          fontFamily="system-ui, -apple-system, sans-serif"
        >
          {ext.slice(0, 5)}
        </text>
      </svg>
      {!compact && subtitle && (
        <span className="mt-2.5 text-xs text-[var(--mrl-ink-secondary)]">
          {subtitle}
        </span>
      )}
    </div>
  );
}

export function FilePreviewTile({
  file,
  fileName,
  fallbackLabel,
  compact = false,
  onImageDimensions,
}: {
  file: File;
  fileName: string;
  fallbackLabel?: string;
  compact?: boolean;
  onImageDimensions?: (width: number, height: number) => void;
}) {
  const isImagePreview = isBrowserPreviewableImage(file);
  const isPdf = isPdfFile(file);
  const isDocx = isDocxFile(file);
  const needsObjectUrl = isImagePreview || isPdf;
  const extension = getExtensionLabel(file, fallbackLabel);

  const [urlState, setUrlState] = useState<LocalObjectUrlState | null>(null);

  useEffect(() => {
    if (!needsObjectUrl) {
      return;
    }

    let cancelled = false;
    const objectUrl = URL.createObjectURL(file);

    Promise.resolve().then(() => {
      if (!cancelled) {
        setUrlState({ file, url: objectUrl, failed: false });
      }
    });

    return () => {
      cancelled = true;
      URL.revokeObjectURL(objectUrl);
    };
  }, [file, needsObjectUrl]);

  const activeUrl =
    needsObjectUrl && urlState?.file === file && !urlState.failed
      ? urlState.url
      : null;

  if (isImagePreview && activeUrl) {
    return (
      <div
        className={`relative overflow-hidden rounded-[8px] border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] ${
          compact ? "flex h-16 w-20 items-center justify-center p-1" : "flex h-52 w-full items-center justify-center p-2.5 sm:h-56"
        }`}
      >
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          src={activeUrl}
          alt={`Local preview of ${fileName}`}
          onLoad={(event) => {
            if (onImageDimensions) {
              onImageDimensions(
                event.currentTarget.naturalWidth,
                event.currentTarget.naturalHeight
              );
            }
          }}
          onError={() =>
            setUrlState((prev) =>
              prev && prev.file === file ? { ...prev, failed: true } : prev
            )
          }
          className="max-h-full max-w-full rounded-[4px] object-contain"
        />
        {!compact && (
          <span className="pointer-events-none absolute right-2.5 bottom-2.5 rounded-[5px] border border-[var(--mrl-border)] bg-[var(--mrl-surface)]/90 px-2 py-0.5 text-[11px] font-semibold text-[var(--mrl-ink)] backdrop-blur-xs">
            {extension}
          </span>
        )}
      </div>
    );
  }

  if (isPdf && activeUrl && !compact) {
    return (
      <div className="relative flex h-52 w-full items-center justify-center overflow-hidden rounded-[8px] border border-[var(--mrl-border-strong)] bg-white sm:h-56">
        <object
          data={`${activeUrl}#toolbar=0&navpanes=0&scrollbar=0&view=FitH`}
          type="application/pdf"
          aria-label={`PDF preview of ${fileName}`}
          className="h-full w-full"
        >
          <div className="flex h-full w-full items-center justify-center bg-[var(--mrl-surface)] p-4">
            <OfficialFileIcon
              extension="PDF"
              subtitle="PDF document ready"
            />
          </div>
        </object>
        <span className="pointer-events-none absolute right-2.5 bottom-2.5 rounded-[5px] bg-[#B91C1C] px-2 py-0.5 text-[11px] font-semibold text-white shadow-xs">
          PDF
        </span>
      </div>
    );
  }

  const subtitle = isPdf
    ? "PDF document"
    : isDocx
      ? "Word document"
      : "Preview unavailable in browser";

  return (
    <div
      className={`flex items-center justify-center rounded-[8px] border border-[var(--mrl-border)] bg-[var(--mrl-surface)] ${
        compact ? "h-16 w-20 px-1.5" : "h-52 w-full px-4 sm:h-56"
      }`}
    >
      <OfficialFileIcon
        extension={extension}
        compact={compact}
        subtitle={subtitle}
      />
    </div>
  );
}
