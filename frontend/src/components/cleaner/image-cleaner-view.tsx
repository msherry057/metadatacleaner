"use client";

import { useEffect, useRef, useState } from "react";
import {
  ApiClientError,
  cleanDocx,
  cleanImage,
  cleanPdf,
  getCommonHttpErrorHeading,
  inspectDocx,
  isCancelledApiError,
} from "@/lib/api-client";
import { formatFileSize, isDocxFile, isPdfFile } from "@/lib/file-utils";
import { getDocxCleanErrorHeading } from "@/lib/docx-format";
import { getPdfCleanErrorHeading } from "@/lib/pdf-format";
import { LoadingSkeleton } from "@/components/ui/loading-skeleton";
import { Spinner } from "@/components/ui/spinner";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { FileDropzone } from "@/components/workspace/file-dropzone";
import { useWorkspaceFile } from "@/components/workspace/workspace-file-context";
import { DocxCleanerResults } from "@/components/cleaner/docx-cleaner-results";
import { MetadataCleanerResults } from "@/components/cleaner/metadata-cleaner-results";
import { PdfCleanerResults } from "@/components/cleaner/pdf-cleaner-results";

interface CleaningErrorState {
  file: File;
  message: string;
  code?: string;
  statusCode?: number;
}

function getCleanErrorHeading(error: CleaningErrorState): string {
  switch (error.code) {
    case "UNSUPPORTED_FILE_TYPE":
      return "Unsupported File Format";
    case "EXTENSION_CONTENT_MISMATCH":
      return "Filename Extension Mismatch";
    case "EMPTY_FILE":
      return "Empty File Uploaded";
    case "FILE_TOO_LARGE":
      return "File Exceeds 10 MB Limit";
    case "MALFORMED_IMAGE":
    case "UNREADABLE_IMAGE_METADATA":
      return "Invalid or Malformed Image";
    case "EXIFTOOL_UNAVAILABLE":
      return "Metadata Engine Unavailable";
    case "EXIFTOOL_TIMEOUT":
      return "Cleaning Timed Out";
    case "EXIFTOOL_CLEANING_FAILED":
      return "Metadata Cleaning Failed";
    case "POST_CLEAN_VERIFICATION_FAILED":
      return "Post-Clean Verification Failed";
    default: {
      const commonHeading = getCommonHttpErrorHeading(
        error.code,
        error.statusCode
      );
      if (commonHeading) {
        return commonHeading;
      }
      return error.statusCode
        ? `Cleaning Failed (HTTP ${error.statusCode})`
        : "Backend Connection Error";
    }
  }
}

export function ImageCleanerView() {
  const {
    stagedFile,
    stagedFileSha256,
    cleanResult,
    setCleanResult,
    pdfCleanResult,
    setPdfCleanResult,
    pdfInspectionResult,
    docxCleanResult,
    setDocxCleanResult,
    docxInspectionResult,
    setDocxInspectionResult,
  } = useWorkspaceFile();
  const [preserveIcc, setPreserveIcc] = useState(true);

  // PDF-specific cleaning options
  const [removeDocInfo, setRemoveDocInfo] = useState(true);
  const [removeXmp, setRemoveXmp] = useState(true);
  const [removeAdditionalMetadataStreams, setRemoveAdditionalMetadataStreams] =
    useState(true);
  const [removePieceInfo, setRemovePieceInfo] = useState(true);
  const [removeAttachments, setRemoveAttachments] = useState(false);

  // DOCX-specific cleaning options (matches backend DocxCleanOptions defaults)
  const [removeCoreProperties, setRemoveCoreProperties] = useState(true);
  const [removeAppProperties, setRemoveAppProperties] = useState(true);
  const [removeCustomProperties, setRemoveCustomProperties] = useState(true);
  const [removeThumbnail, setRemoveThumbnail] = useState(true);
  const [stripRsids, setStripRsids] = useState(true);
  const [removeCustomXml, setRemoveCustomXml] = useState(false);
  const [removeComments, setRemoveComments] = useState(false);
  const [anonymizeRevisionMetadata, setAnonymizeRevisionMetadata] =
    useState(false);
  const [removeEmbeddings, setRemoveEmbeddings] = useState(false);

  const [acknowledgeSignatureInvalidation, setAcknowledgeSignatureInvalidation] =
    useState(false);

  const [isCleaning, setIsCleaning] = useState(false);
  const [optionsModalOpen, setOptionsModalOpen] = useState(false);
  const [isCheckingDocxSignatures, setIsCheckingDocxSignatures] =
    useState(false);
  const [errorState, setErrorState] = useState<CleaningErrorState | null>(null);
  const [cancelledNotice, setCancelledNotice] = useState<string | null>(null);
  const activeAbortRef = useRef<AbortController | null>(null);
  const isSubmittingRef = useRef(false);

  const isDocx = stagedFile ? isDocxFile(stagedFile) : false;
  const isPdf = stagedFile ? !isDocx && isPdfFile(stagedFile) : false;

  // Cancel any in-flight cleaning request if the staged file changes or component unmounts.
  useEffect(() => {
    isSubmittingRef.current = false;
    Promise.resolve().then(() => {
      setIsCleaning(false);
      setAcknowledgeSignatureInvalidation(false);
      setCancelledNotice(null);
    });
    return () => {
      activeAbortRef.current?.abort();
      activeAbortRef.current = null;
      isSubmittingRef.current = false;
    };
  }, [stagedFile]);

  const docxPreflightMatched = Boolean(
    isDocx &&
      stagedFile &&
      docxInspectionResult &&
      docxInspectionResult.file.filename === stagedFile.name &&
      docxInspectionResult.file.size_bytes === stagedFile.size &&
      (!stagedFileSha256 || docxInspectionResult.file.sha256 === stagedFileSha256)
  );

  // Read-only preflight inspection for DOCX files so signed packages are detected before submission.
  useEffect(() => {
    if (!stagedFile || !isDocx || docxPreflightMatched) {
      Promise.resolve().then(() => setIsCheckingDocxSignatures(false));
      return;
    }

    const targetFile = stagedFile;
    const controller = new AbortController();
    Promise.resolve().then(() => setIsCheckingDocxSignatures(true));

    inspectDocx(targetFile, controller.signal)
      .then((res) => {
        if (!controller.signal.aborted) {
          setDocxInspectionResult(res, targetFile);
        }
      })
      .catch(() => {
        // Preflight check fails silently (e.g., malformed archive); explicit clean reports validation error.
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setIsCheckingDocxSignatures(false);
        }
      });

    return () => {
      controller.abort();
    };
  }, [stagedFile, isDocx, docxPreflightMatched, setDocxInspectionResult]);

  const activeError =
    stagedFile && errorState?.file === stagedFile ? errorState : null;

  const knownSignedPdf = Boolean(
    isPdf &&
      stagedFile &&
      ((pdfInspectionResult &&
        pdfInspectionResult.file.filename === stagedFile.name &&
        pdfInspectionResult.file.size_bytes === stagedFile.size &&
        (!stagedFileSha256 ||
          pdfInspectionResult.file.sha256 === stagedFileSha256) &&
        pdfInspectionResult.security.has_digital_signatures) ||
        activeError?.code === "PDF_SIGNED_REQUIRES_ACKNOWLEDGMENT")
  );

  const knownSignedDocx =
    isDocx &&
    ((docxPreflightMatched &&
      Boolean(docxInspectionResult?.security.has_digital_signatures)) ||
      activeError?.code === "DOCX_SIGNED_REQUIRES_ACKNOWLEDGMENT");

  const docxSignatureCount = docxPreflightMatched
    ? (docxInspectionResult?.security.signature_count ?? 0)
    : 0;

  const docxBlockedBySignature =
    knownSignedDocx && !acknowledgeSignatureInvalidation;

  const handleCleanImage = async () => {
    if (
      !stagedFile ||
      isCleaning ||
      isSubmittingRef.current ||
      docxBlockedBySignature
    ) {
      return;
    }

    isSubmittingRef.current = true;
    const targetFile = stagedFile;
    const targetIsDocx = isDocxFile(targetFile);
    const targetIsPdf = !targetIsDocx && isPdfFile(targetFile);
    activeAbortRef.current?.abort();
    const controller = new AbortController();
    activeAbortRef.current = controller;

    setIsCleaning(true);
    setErrorState(null);
    setCancelledNotice(null);
    if (targetIsDocx) {
      setDocxCleanResult(null);
    } else if (targetIsPdf) {
      setPdfCleanResult(null);
    } else {
      setCleanResult(null);
    }

    try {
      if (targetIsDocx) {
        const response = await cleanDocx(
          targetFile,
          {
            remove_core_properties: removeCoreProperties,
            remove_app_properties: removeAppProperties,
            remove_custom_properties: removeCustomProperties,
            remove_thumbnail: removeThumbnail,
            remove_custom_xml: removeCustomXml,
            strip_rsids: stripRsids,
            remove_comments: removeComments,
            anonymize_revision_metadata: anonymizeRevisionMetadata,
            remove_embeddings: removeEmbeddings,
            acknowledge_signature_invalidation:
              acknowledgeSignatureInvalidation,
          },
          controller.signal
        );
        if (!controller.signal.aborted) {
          setDocxCleanResult(response, targetFile);
        }
      } else if (targetIsPdf) {
        const response = await cleanPdf(
          targetFile,
          {
            remove_doc_info: removeDocInfo,
            remove_xmp: removeXmp,
            remove_additional_metadata_streams: removeAdditionalMetadataStreams,
            remove_piece_info: removePieceInfo,
            remove_attachments: removeAttachments,
            acknowledge_signature_invalidation:
              acknowledgeSignatureInvalidation,
          },
          controller.signal
        );
        if (!controller.signal.aborted) {
          setPdfCleanResult(response, targetFile);
        }
      } else {
        const response = await cleanImage(targetFile, {
          removeIcc: !preserveIcc,
          signal: controller.signal,
        });
        if (!controller.signal.aborted) {
          setCleanResult(response, targetFile);
        }
      }
    } catch (error) {
      if (controller.signal.aborted || isCancelledApiError(error)) {
        return;
      }
      if (error instanceof ApiClientError) {
        setErrorState({
          file: targetFile,
          message: error.message,
          code: error.code,
          statusCode: error.statusCode,
        });
      } else {
        setErrorState({
          file: targetFile,
          message: targetIsDocx
            ? "Unexpected error while cleaning the uploaded DOCX."
            : targetIsPdf
              ? "Unexpected error while cleaning the uploaded PDF."
              : "Unexpected error while cleaning the uploaded image.",
        });
      }
    } finally {
      if (activeAbortRef.current === controller) {
        activeAbortRef.current = null;
        isSubmittingRef.current = false;
        setIsCleaning(false);
      }
    }
  };

  const handleCancel = () => {
    if (!isCleaning) {
      return;
    }
    activeAbortRef.current?.abort();
    activeAbortRef.current = null;
    isSubmittingRef.current = false;
    setIsCleaning(false);
    setCancelledNotice("Metadata cleaning request was cancelled.");
  };

  const hasResults = Boolean(
    (isDocx ? docxCleanResult : isPdf ? pdfCleanResult : cleanResult) &&
      !isCleaning
  );

  return (
    <div className="mrl-animate-enter space-y-6">
      <section className="mrl-page-header flex flex-wrap items-end justify-between gap-4">
        <div className="max-w-2xl">
          <p className="mrl-section-kicker">Clean Files</p>
          <h1 className="mrl-display mt-1.5 text-3xl tracking-[-0.02em] text-[var(--mrl-ink)] sm:text-4xl">
            Metadata Cleaner
          </h1>
        </div>
      </section>

      <FileDropzone
        stepNumber="01"
        title={
          isDocx
            ? "Source DOCX"
            : isPdf
              ? "Source PDF"
              : "Source File"
        }
        subtitle="Select a file to clean."
        stagedNote="Original file stays untouched; cleaning outputs a separate copy."
        isProcessing={isCleaning}
        processingStatus={
          isCleaning
            ? "processing"
            : activeError
              ? "error"
              : hasResults
                ? "success"
                : "idle"
        }
        processingLabel="Cleaning metadata..."
        processingError={activeError?.message ?? null}
        supportedChips={[
          { label: "JPEG" },
          { label: "PNG" },
          { label: "WebP" },
          { label: "PDF" },
          { label: "DOCX" },
          { label: "TIFF · HEIC (Forensics only)", limited: true },
        ]}
        dropSummary="Maximum 10 MB · Cleaned files stay downloadable for 10 minutes."
        showInspectorLink={true}
        showCleanerLink={false}
        accept=".jpg,.jpeg,.jpe,.png,.tif,.tiff,.webp,.heic,.heif,.hif,.pdf,.docx,image/*,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
      />

      <section
        aria-label="Cleaning options"
        className="mrl-panel p-5"
      >
        <div className="space-y-4">
          {isDocx ? (
            <div className="space-y-3">
              <div className="flex flex-wrap gap-3">
                {(
                  [
                    ["docx-remove-core", "Core properties", removeCoreProperties, setRemoveCoreProperties],
                    ["docx-remove-app", "App properties", removeAppProperties, setRemoveAppProperties],
                    ["docx-remove-custom", "Custom properties", removeCustomProperties, setRemoveCustomProperties],
                    ["docx-remove-thumbnail", "Thumbnail", removeThumbnail, setRemoveThumbnail],
                    ["docx-strip-rsids", "Revision IDs", stripRsids, setStripRsids],
                  ] as const
                ).map(([id, title, checked, setter]) => (
                  <label
                    key={id}
                    htmlFor={id}
                    className="inline-flex cursor-pointer items-center gap-2 rounded-[8px] border border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)]/60 px-3 py-2 text-sm text-[var(--mrl-ink)] hover:border-[var(--mrl-border-strong)]"
                  >
                    <input
                      id={id}
                      type="checkbox"
                      checked={checked}
                      disabled={isCleaning}
                      onChange={(e) => setter(e.target.checked)}
                      className="h-4 w-4 rounded border-[var(--mrl-border-strong)] accent-[var(--mrl-accent)]"
                    />
                    <span className="font-medium">{title}</span>
                  </label>
                ))}
              </div>

              {(knownSignedDocx || isCheckingDocxSignatures) && (
                <label
                  htmlFor="docx-ack-signature"
                  className="flex cursor-pointer items-center gap-2.5 rounded-[8px] border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-3.5 py-2.5 text-sm"
                >
                  <input
                    id="docx-ack-signature"
                    type="checkbox"
                    checked={acknowledgeSignatureInvalidation}
                    disabled={isCleaning}
                    onChange={(e) =>
                      setAcknowledgeSignatureInvalidation(e.target.checked)
                    }
                    className="h-4 w-4 rounded border-[var(--mrl-border-strong)] accent-[var(--mrl-accent)]"
                  />
                  <span className="font-medium text-[var(--mrl-ink)]">
                    {isCheckingDocxSignatures
                      ? "Checking document signatures..."
                      : `Confirm signature removal (${docxSignatureCount || "1+"})`}
                  </span>
                </label>
              )}
            </div>
          ) : isPdf ? (
            <div className="space-y-3">
              <div className="flex flex-wrap gap-3">
                {(
                  [
                    ["pdf-remove-docinfo", "Document Info", removeDocInfo, setRemoveDocInfo],
                    ["pdf-remove-xmp", "XMP Metadata", removeXmp, setRemoveXmp],
                    ["pdf-remove-extra-xmp", "Page Metadata Streams", removeAdditionalMetadataStreams, setRemoveAdditionalMetadataStreams],
                    ["pdf-remove-pieceinfo", "App Private Data", removePieceInfo, setRemovePieceInfo],
                    ["pdf-remove-attachments", "Remove Attachments", removeAttachments, setRemoveAttachments],
                  ] as const
                ).map(([id, title, checked, setter]) => (
                  <label
                    key={id}
                    htmlFor={id}
                    className="inline-flex cursor-pointer items-center gap-2 rounded-[8px] border border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)]/60 px-3 py-2 text-sm text-[var(--mrl-ink)] hover:border-[var(--mrl-border-strong)]"
                  >
                    <input
                      id={id}
                      type="checkbox"
                      checked={checked}
                      disabled={isCleaning}
                      onChange={(e) => setter(e.target.checked)}
                      className="h-4 w-4 rounded border-[var(--mrl-border-strong)] accent-[var(--mrl-accent)]"
                    />
                    <span className="font-medium">{title}</span>
                  </label>
                ))}
              </div>

              {knownSignedPdf && (
                <label
                  htmlFor="pdf-ack-signature"
                  className="flex cursor-pointer items-center gap-2.5 rounded-[8px] border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-3.5 py-2.5 text-sm"
                >
                  <input
                    id="pdf-ack-signature"
                    type="checkbox"
                    checked={acknowledgeSignatureInvalidation}
                    disabled={isCleaning}
                    onChange={(e) =>
                      setAcknowledgeSignatureInvalidation(e.target.checked)
                    }
                    className="h-4 w-4 rounded border-[var(--mrl-border-strong)] accent-[var(--mrl-accent)]"
                  />
                  <span className="font-medium text-[var(--mrl-ink)]">
                    Confirm removing digital signatures
                  </span>
                </label>
              )}
            </div>
          ) : (
            <label
              htmlFor="preserve-icc-checkbox"
              className="inline-flex cursor-pointer items-center gap-2.5 rounded-[8px] border border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)]/60 px-3.5 py-2.5 text-sm hover:border-[var(--mrl-border-strong)]"
            >
              <input
                id="preserve-icc-checkbox"
                type="checkbox"
                checked={preserveIcc}
                disabled={isCleaning}
                onChange={(event) => setPreserveIcc(event.target.checked)}
                className="h-4 w-4 rounded border-[var(--mrl-border-strong)] accent-[var(--mrl-accent)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)] disabled:cursor-not-allowed"
              />
              <span className="font-medium text-[var(--mrl-ink)]">
                Keep ICC color profile
              </span>
            </label>
          )}

          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[var(--mrl-border)] pt-4">
            <div className="flex flex-wrap items-center gap-3">
              <button
                type="button"
                onClick={() => setOptionsModalOpen(true)}
                className="mrl-btn-secondary"
              >
                All Options
              </button>
              {stagedFile && (
                <span className="text-sm text-[var(--mrl-ink-secondary)]">
                  <span className="font-mono font-medium text-[var(--mrl-ink)]">
                    {stagedFile.name}
                  </span>{" "}
                  ({formatFileSize(stagedFile.size)})
                </span>
              )}
            </div>

            <div className="flex items-center gap-2.5">
              {isCleaning && (
                <button
                  type="button"
                  onClick={handleCancel}
                  className="mrl-btn-secondary"
                >
                  Cancel
                </button>
              )}
              <button
                type="button"
                onClick={() => void handleCleanImage()}
                disabled={!stagedFile || isCleaning || docxBlockedBySignature}
                className="mrl-btn-accent"
              >
                {isCleaning && <Spinner className="h-4 w-4" />}
                {isCleaning
                  ? "Cleaning..."
                  : isDocx
                    ? docxCleanResult
                      ? "Clean DOCX Again"
                      : "Clean DOCX"
                    : isPdf
                      ? pdfCleanResult
                        ? "Clean PDF Again"
                        : "Clean PDF"
                      : cleanResult
                        ? "Clean Image Again"
                        : "Clean Image"}
              </button>
            </div>
          </div>
        </div>
      </section>

      <Dialog open={optionsModalOpen} onOpenChange={setOptionsModalOpen}>
        <DialogContent className="max-w-lg rounded-[12px]">
          <DialogHeader>
            <DialogTitle className="text-lg font-semibold">
              {isDocx
                ? "DOCX Cleaning Options"
                : isPdf
                  ? "PDF Cleaning Options"
                  : "Image Cleaning Options"}
            </DialogTitle>
          </DialogHeader>

          <div className="mt-4 space-y-2.5">
            {isDocx ? (
              <>
                {(
                  [
                    ["modal-docx-core", "Core properties", removeCoreProperties, setRemoveCoreProperties],
                    ["modal-docx-app", "App properties", removeAppProperties, setRemoveAppProperties],
                    ["modal-docx-custom", "Custom properties", removeCustomProperties, setRemoveCustomProperties],
                    ["modal-docx-thumb", "Thumbnail image", removeThumbnail, setRemoveThumbnail],
                    ["modal-docx-rsid", "Session revision IDs", stripRsids, setStripRsids],
                    ["modal-docx-customxml", "Remove custom XML", removeCustomXml, setRemoveCustomXml],
                    ["modal-docx-comments", "Remove comments", removeComments, setRemoveComments],
                    ["modal-docx-revisions", "Clear revision authors & dates", anonymizeRevisionMetadata, setAnonymizeRevisionMetadata],
                    ["modal-docx-embeddings", "Remove embedded charts & files", removeEmbeddings, setRemoveEmbeddings],
                    ["modal-docx-sig", "Confirm signature removal", acknowledgeSignatureInvalidation, setAcknowledgeSignatureInvalidation],
                  ] as const
                ).map(([id, label, checked, setter]) => (
                  <label
                    key={id}
                    htmlFor={id}
                    className="flex cursor-pointer items-center gap-3 rounded-[8px] border border-[var(--mrl-border)] px-3.5 py-2.5 text-sm hover:border-[var(--mrl-border-strong)]"
                  >
                    <input
                      id={id}
                      type="checkbox"
                      checked={checked}
                      disabled={isCleaning}
                      onChange={(e) => setter(e.target.checked)}
                      className="h-4 w-4 rounded border-[var(--mrl-border-strong)] accent-[var(--mrl-accent)]"
                    />
                    <span className="font-medium text-[var(--mrl-ink)]">{label}</span>
                  </label>
                ))}
              </>
            ) : isPdf ? (
              <>
                {(
                  [
                    ["modal-pdf-docinfo", "Clear Document Info (/Info)", removeDocInfo, setRemoveDocInfo],
                    ["modal-pdf-xmp", "Remove XMP Metadata", removeXmp, setRemoveXmp],
                    ["modal-pdf-extra", "Remove Page Metadata Streams", removeAdditionalMetadataStreams, setRemoveAdditionalMetadataStreams],
                    ["modal-pdf-piece", "Remove App Private Data", removePieceInfo, setRemovePieceInfo],
                    ["modal-pdf-att", "Remove Embedded Attachments", removeAttachments, setRemoveAttachments],
                    ["modal-pdf-sig", "Confirm removing digital signatures", acknowledgeSignatureInvalidation, setAcknowledgeSignatureInvalidation],
                  ] as const
                ).map(([id, label, checked, setter]) => (
                  <label
                    key={id}
                    htmlFor={id}
                    className="flex cursor-pointer items-center gap-3 rounded-[8px] border border-[var(--mrl-border)] px-3.5 py-2.5 text-sm hover:border-[var(--mrl-border-strong)]"
                  >
                    <input
                      id={id}
                      type="checkbox"
                      checked={checked}
                      disabled={isCleaning}
                      onChange={(e) => setter(e.target.checked)}
                      className="h-4 w-4 rounded border-[var(--mrl-border-strong)] accent-[var(--mrl-accent)]"
                    />
                    <span className="font-medium text-[var(--mrl-ink)]">{label}</span>
                  </label>
                ))}
              </>
            ) : (
              <label
                htmlFor="modal-img-icc"
                className="flex cursor-pointer items-center gap-3 rounded-[8px] border border-[var(--mrl-border)] px-3.5 py-2.5 text-sm hover:border-[var(--mrl-border-strong)]"
              >
                <input
                  id="modal-img-icc"
                  type="checkbox"
                  checked={preserveIcc}
                  disabled={isCleaning}
                  onChange={(e) => setPreserveIcc(e.target.checked)}
                  className="h-4 w-4 rounded border-[var(--mrl-border-strong)] accent-[var(--mrl-accent)]"
                />
                <span className="font-medium text-[var(--mrl-ink)]">
                  Keep ICC color profile
                </span>
              </label>
            )}
          </div>

          <div className="mt-5 flex justify-end gap-2.5 border-t border-[var(--mrl-border)] pt-4">
            <button
              type="button"
              onClick={() => setOptionsModalOpen(false)}
              className="mrl-btn-accent min-h-10 px-6"
            >
              Done
            </button>
          </div>
        </DialogContent>
      </Dialog>

      {/* Active loading state */}
      {isCleaning && stagedFile && (
        <section
          role="status"
          aria-live="polite"
          className="mrl-animate-enter mrl-panel border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] p-5"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2.5 text-[var(--mrl-ink)]">
              <Spinner className="h-4 w-4 text-[var(--mrl-ink)]" />
              <h2 className="text-sm font-semibold">
                {isDocx
                  ? "Reconstructing fresh DOCX ZIP/OPC archive and verifying..."
                  : isPdf
                    ? "Rewriting PDF non-incrementally and verifying..."
                    : "Cleaning metadata and verifying output..."}
              </h2>
            </div>
            <button
              type="button"
              onClick={handleCancel}
              className="mrl-btn-danger min-h-7 px-2.5 py-0.5 text-xs"
            >
              Cancel
            </button>
          </div>
          <p className="mt-1.5 text-xs leading-5 text-[var(--mrl-ink)]">
            Processing{" "}
            <span className="font-mono font-medium">{stagedFile.name}</span>.{" "}
            {isDocx
              ? "Building a fresh Word (.docx) package and verifying text preservation and requested property removal."
              : isPdf
                ? "Rebuilding into a separate clean PDF document and re-inspecting requested metadata targets."
                : "Copying the image, stripping metadata into a clean copy, and re-inspecting the output."}
          </p>

          <LoadingSkeleton variant="cleaner" className="mt-4" />
        </section>
      )}

      {cancelledNotice && !isCleaning && (
        <section
          role="status"
          className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-bg)] px-4 py-3 text-xs text-[var(--mrl-ink-secondary)]"
        >
          {cancelledNotice}
        </section>
      )}

      {/* Actionable error state */}
      {activeError && (
        <section
          role="alert"
          className="mrl-animate-enter rounded-sm border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] p-5"
        >
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-sm font-semibold text-[var(--mrl-ink)]">
                  {isDocx
                    ? getDocxCleanErrorHeading(
                        activeError.code,
                        activeError.statusCode
                      )
                    : isPdf
                      ? getPdfCleanErrorHeading(
                          activeError.code,
                          activeError.statusCode
                        )
                      : getCleanErrorHeading(activeError)}
                </h2>
                {activeError.code && (
                  <span className="rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface)] px-1.5 py-0.5 font-mono text-[11px] text-[var(--mrl-ink)]">
                    {activeError.code}
                  </span>
                )}
              </div>
              <p className="mt-1.5 text-xs leading-5 text-[var(--mrl-ink)]">
                {activeError.message}
              </p>
            </div>

            <button
              type="button"
              onClick={() => void handleCleanImage()}
              disabled={!stagedFile || isCleaning || docxBlockedBySignature}
              className="mrl-btn-danger shrink-0 border-[var(--mrl-ink)] text-[var(--mrl-ink)]"
            >
              Retry
            </button>
          </div>
        </section>
      )}

      {/* Steps 03 & 04: Cleaning Results & Verification */}
      {!isPdf && !isDocx && cleanResult && !isCleaning && (
        <MetadataCleanerResults
          result={cleanResult}
          originalFile={stagedFile}
          onRecleanRequested={() => void handleCleanImage()}
        />
      )}

      {isPdf && pdfCleanResult && !isCleaning && (
        <PdfCleanerResults
          result={pdfCleanResult}
          originalFile={stagedFile}
          onRecleanRequested={() => void handleCleanImage()}
        />
      )}

      {isDocx && docxCleanResult && !isCleaning && (
        <DocxCleanerResults
          result={docxCleanResult}
          originalFile={stagedFile}
          onRecleanRequested={() => void handleCleanImage()}
        />
      )}
    </div>
  );
}
