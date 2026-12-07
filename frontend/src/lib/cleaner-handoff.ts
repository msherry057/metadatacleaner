"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  ApiClientError,
  downloadCleanedImage,
  downloadCleanedPdf,
  isCancelledApiError,
} from "@/lib/api-client";
import { useManagedBlobDownload } from "@/lib/blob-download";
import { useWorkspaceFile } from "@/components/workspace/workspace-file-context";

interface UseCleanedOutputActionsParams {
  downloadToken: string;
  outputFilename: string;
  mimeType: string;
  originalFile: File | null;
  domainLabel: "image" | "PDF" | "DOCX";
}

export function useCleanedOutputActions({
  downloadToken,
  outputFilename,
  mimeType,
  originalFile,
  domainLabel,
}: UseCleanedOutputActionsParams) {
  const router = useRouter();
  const { selectFile, stageComparisonPair } = useWorkspaceFile();
  const { triggerDownload } = useManagedBlobDownload();

  const [isDownloading, setIsDownloading] = useState(false);
  const [downloadError, setDownloadError] = useState<string | null>(null);
  const [isLoadingInspector, setIsLoadingInspector] = useState(false);
  const [isLoadingCompare, setIsLoadingCompare] = useState(false);
  const [handoffError, setHandoffError] = useState<string | null>(null);

  const downloadAbortRef = useRef<AbortController | null>(null);
  const handoffAbortRef = useRef<AbortController | null>(null);
  const busyRef = useRef(false);

  useEffect(() => {
    return () => {
      downloadAbortRef.current?.abort();
      downloadAbortRef.current = null;
      handoffAbortRef.current?.abort();
      handoffAbortRef.current = null;
      busyRef.current = false;
    };
  }, []);

  const buildCleanedFile = useCallback(
    (blob: Blob) =>
      new File([blob], outputFilename, {
        type: mimeType || blob.type || "application/octet-stream",
        lastModified: Date.now(),
      }),
    [mimeType, outputFilename]
  );

  const fetchCleanedOutput = useCallback(
    async (signal: AbortSignal): Promise<{ blob: Blob; filename: string }> => {
      if (domainLabel === "PDF") {
        const result = await downloadCleanedPdf(downloadToken, {
          fallbackFilename: outputFilename,
          signal,
        });
        return {
          blob: result.blob,
          filename: result.filename || outputFilename,
        };
      }

      const blob = await downloadCleanedImage(downloadToken, signal);
      return { blob, filename: outputFilename };
    },
    [domainLabel, downloadToken, outputFilename]
  );

  const handleDownload = useCallback(async () => {
    if (isDownloading || busyRef.current) {
      return;
    }

    busyRef.current = true;
    downloadAbortRef.current?.abort();
    const controller = new AbortController();
    downloadAbortRef.current = controller;

    setIsDownloading(true);
    setDownloadError(null);

    try {
      const { blob, filename } = await fetchCleanedOutput(controller.signal);
      if (controller.signal.aborted) {
        return;
      }
      triggerDownload(blob, filename);
    } catch (error) {
      if (controller.signal.aborted || isCancelledApiError(error)) {
        return;
      }
      if (error instanceof ApiClientError) {
        if (
          error.statusCode === 404 ||
          error.code === "CLEANED_FILE_NOT_FOUND"
        ) {
          setDownloadError(
            `This cleaned ${domainLabel} download link has expired or is no longer available. Run cleaning again to generate a fresh output.`
          );
        } else {
          setDownloadError(error.message);
        }
      } else {
        setDownloadError(`Unable to download the cleaned ${domainLabel}.`);
      }
    } finally {
      if (downloadAbortRef.current === controller) {
        downloadAbortRef.current = null;
        busyRef.current = false;
        setIsDownloading(false);
      }
    }
  }, [domainLabel, fetchCleanedOutput, isDownloading, triggerDownload]);

  const runHandoff = useCallback(
    async (mode: "inspector" | "compare") => {
      if (isLoadingInspector || isLoadingCompare || busyRef.current) {
        return;
      }
      if (mode === "compare" && !originalFile) {
        setHandoffError(
          `Original ${domainLabel} file is no longer staged in memory to pair for comparison.`
        );
        return;
      }

      busyRef.current = true;
      handoffAbortRef.current?.abort();
      const controller = new AbortController();
      handoffAbortRef.current = controller;

      if (mode === "inspector") {
        setIsLoadingInspector(true);
      } else {
        setIsLoadingCompare(true);
      }
      setHandoffError(null);

      try {
        const { blob } = await fetchCleanedOutput(controller.signal);
        if (controller.signal.aborted) {
          return;
        }
        const cleanedFile = buildCleanedFile(blob);
        if (mode === "inspector") {
          selectFile(cleanedFile);
          router.push("/inspector");
        } else if (originalFile) {
          stageComparisonPair(originalFile, cleanedFile);
          router.push("/compare");
        }
      } catch (error) {
        if (controller.signal.aborted || isCancelledApiError(error)) {
          return;
        }
        if (error instanceof ApiClientError) {
          if (
            error.statusCode === 404 ||
            error.code === "CLEANED_FILE_NOT_FOUND"
          ) {
            setHandoffError(
              `The temporary cleaned ${domainLabel} download token has expired. Run cleaning again before handing off the output.`
            );
          } else {
            setHandoffError(error.message);
          }
        } else {
          setHandoffError(
            `Unable to load the cleaned ${domainLabel} output for ${mode === "inspector" ? "inspection" : "comparison"}.`
          );
        }
      } finally {
        if (handoffAbortRef.current === controller) {
          handoffAbortRef.current = null;
          busyRef.current = false;
          setIsLoadingInspector(false);
          setIsLoadingCompare(false);
        }
      }
    },
    [
      buildCleanedFile,
      domainLabel,
      fetchCleanedOutput,
      isLoadingCompare,
      isLoadingInspector,
      originalFile,
      router,
      selectFile,
      stageComparisonPair,
    ]
  );

  const handleOpenInInspector = useCallback(
    () => runHandoff("inspector"),
    [runHandoff]
  );
  const handleOpenInCompare = useCallback(
    () => runHandoff("compare"),
    [runHandoff]
  );

  return {
    isDownloading,
    downloadError,
    isLoadingInspector,
    isLoadingCompare,
    handoffError,
    setHandoffError,
    handleDownload,
    handleOpenInInspector,
    handleOpenInCompare,
  };
}
