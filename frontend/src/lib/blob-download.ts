"use client";

import { useCallback, useEffect, useRef } from "react";

const BLOB_REVOKE_DELAY_MS = 5_000;

/**
 * Triggers a browser file download from an in-memory Blob while tracking
 * object URLs and cleanup timers so everything is revoked safely on unmount.
 */
export function useManagedBlobDownload() {
  const pendingRef = useRef<Map<string, ReturnType<typeof setTimeout>>>(
    new Map()
  );

  const revokeAll = useCallback(() => {
    for (const [url, timer] of pendingRef.current.entries()) {
      clearTimeout(timer);
      URL.revokeObjectURL(url);
    }
    pendingRef.current.clear();
  }, []);

  useEffect(() => revokeAll, [revokeAll]);

  const triggerDownload = useCallback((blob: Blob, filename: string) => {
    const objectUrl = URL.createObjectURL(blob);
    let anchor: HTMLAnchorElement | null = null;

    try {
      anchor = document.createElement("a");
      anchor.href = objectUrl;
      anchor.download = filename;
      anchor.style.display = "none";
      document.body.appendChild(anchor);
      anchor.click();
    } finally {
      if (anchor && anchor.parentNode) {
        anchor.parentNode.removeChild(anchor);
      }
      const timer = setTimeout(() => {
        pendingRef.current.delete(objectUrl);
        URL.revokeObjectURL(objectUrl);
      }, BLOB_REVOKE_DELAY_MS);
      pendingRef.current.set(objectUrl, timer);
    }
  }, []);

  return { triggerDownload, revokeAll };
}
