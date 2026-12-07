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
          <p className="mrl-section-kicker">Metadata Sanitization</p>
          <h1 className="mrl-display mt-1.5 text-3xl tracking-[-0.02em] text-[var(--mrl-ink)] sm:text-4xl">
            Metadata Cleaner
          </h1>
        </div>

        <ol
          aria-label="Cleaning workflow progress"
          className="flex flex-wrap items-center gap-2 rounded-sm border border-[var(--mrl-border)] bg-[var(--mrl-surface)] px-3 py-2 text-[11px] font-medium"
        >
          {(
            [
              ["01", "Source", Boolean(stagedFile)],
              ["02", "Options", Boolean(stagedFile)],
              ["03", "Output", hasResults],
              ["04", "Verified", hasResults],
            ] as const
          ).map(([num, label, highlighted], index) => (
            <li key={num} className="flex items-center gap-1.5">
              <span
                className={`inline-flex items-center gap-1.5 tabular-nums ${
                  highlighted ? "font-medium text-[var(--mrl-ink)]" : "text-[var(--mrl-ink-secondary)]"
                }`}
              >
                <span
                  aria-hidden="true"
                  className={`h-1.5 w-1.5 rounded-full ${
                    highlighted ? "bg-[var(--mrl-ink)]" : "bg-[var(--mrl-surface-muted)]"
                  }`}
                />
                <span>{num}</span>
                <span>{label}</span>
              </span>
              {index < 3 && (
                <span aria-hidden="true" className="text-[var(--mrl-border-strong)]">
                  /
                </span>
              )}
            </li>
          ))}
        </ol>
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
        aria-labelledby="cleaning-policy-heading"
        className="mrl-panel overflow-hidden"
      >
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--mrl-border)] px-5 py-3.5">
          <div className="flex items-start gap-2.5">
            <span className="mt-0.5 inline-flex h-5 shrink-0 items-center rounded-sm border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-1.5 text-[11px] font-medium tabular-nums text-[var(--mrl-ink)]">
              02
            </span>
            <div>
              <h2
                id="cleaning-policy-heading"
                className="text-sm font-medium text-[var(--mrl-ink)]"
              >
                {isDocx
                  ? "DOCX Cleaning Options"
                  : isPdf
                    ? "PDF Cleaning Options"
                    : "Cleaning Options"}
              </h2>
            </div>
          </div>

          <span className="rounded-sm border border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)] px-2 py-0.5 text-[11px] text-[var(--mrl-ink-secondary)]">
            {isDocx
              ? knownSignedDocx
                ? "Signed DOCX · Confirmation Required"
                : isCheckingDocxSignatures
                  ? "Checking DOCX signatures..."
                  : "CustomXML/Comments/Embeddings: Preserve (default)"
              : isPdf
                ? removeAttachments
                  ? "Attachments: Remove"
                  : "Attachments: Preserve (default)"
                : preserveIcc
                  ? "ICC: Preserve (default)"
                  : "ICC: Remove"}
          </span>
        </div>

        <div className="space-y-4 p-5">
          {!stagedFile && (
            <div className="rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)] px-3.5 py-2.5 text-xs text-[var(--mrl-ink-secondary)]">
              Stage a <span className="font-mono font-medium text-[var(--mrl-ink)]">JPEG, PNG, WebP, PDF, or DOCX</span> file in Step 01 above to unlock format-specific cleaning options.
            </div>
          )}
          {isDocx ? (
            <div className="space-y-3">
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {(
                  [
                    [
                      "docx-remove-core",
                      "Core Properties (core.xml)",
                      "Clears Creator, Last Modified By, Title, Subject, Keywords, Description, dates, and revision.",
                      removeCoreProperties,
                      setRemoveCoreProperties,
                    ],
                    [
                      "docx-remove-app",
                      "App Properties (app.xml)",
                      "Clears Company, Manager, Template, Hyperlink Base, and editing time while leaving neutral stats empty.",
                      removeAppProperties,
                      setRemoveAppProperties,
                    ],
                    [
                      "docx-remove-custom",
                      "Custom Properties (custom.xml)",
                      "Removes user-defined property bags and custom metadata key-value pairs.",
                      removeCustomProperties,
                      setRemoveCustomProperties,
                    ],
                    [
                      "docx-remove-thumbnail",
                      "Embedded Package Thumbnail",
                      "Removes docProps/thumbnail.* preview images generated when saving the document.",
                      removeThumbnail,
                      setRemoveThumbnail,
                    ],
                    [
                      "docx-strip-rsids",
                      "Session Revision IDs (RSIDs)",
                      "Strips w:rsid* attributes and word/settings.xml RSID tables linking edits to editing sessions.",
                      stripRsids,
                      setStripRsids,
                    ],
                  ] as const
                ).map(([id, title, desc, checked, setter]) => (
                  <label
                    key={id}
                    htmlFor={id}
                    className="flex cursor-pointer items-start gap-2.5 rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/55 p-3 text-xs hover:border-[var(--mrl-border-strong)]"
                  >
                    <input
                      id={id}
                      type="checkbox"
                      checked={checked}
                      disabled={isCleaning}
                      onChange={(e) => setter(e.target.checked)}
                      className="mt-0.5 h-4 w-4 rounded border-[var(--mrl-border-strong)] text-[var(--mrl-ink)] accent-[var(--mrl-accent)]"
                    />
                    <span>
                      <span className="block font-semibold text-[var(--mrl-ink)]">
                        {title}
                      </span>
                      <span className="mt-0.5 block leading-4 text-[var(--mrl-ink-secondary)]">
                        {desc}
                      </span>
                    </span>
                  </label>
                ))}
              </div>

              <div className="grid gap-3 sm:grid-cols-2">
                {(
                  [
                    [
                      "docx-remove-custom-xml",
                      "Remove customXml parts",
                      "Preserved by default. Word templates and enterprise workflows may bind content controls to customXml data; removing them can break data-bound fields.",
                      removeCustomXml,
                      setRemoveCustomXml,
                    ],
                    [
                      "docx-remove-comments",
                      "Remove review comments",
                      "Preserved by default so discussion history stays intact. Checking this permanently deletes word/comments.xml and comment markers in document body.",
                      removeComments,
                      setRemoveComments,
                    ],
                    [
                      "docx-anonymize-revisions",
                      "Anonymize tracked revision authors/dates",
                      "Preserved by default. Scrubs w:author and w:date attributes on w:ins/w:del tracked changes without accepting or rejecting edits.",
                      anonymizeRevisionMetadata,
                      setAnonymizeRevisionMetadata,
                    ],
                    [
                      "docx-remove-embeddings",
                      "Remove embedded OLE / chart objects",
                      "Preserved by default. Checking this permanently strips word/embeddings/ payloads (embedded spreadsheets, OLE binaries) which may otherwise retain internal metadata.",
                      removeEmbeddings,
                      setRemoveEmbeddings,
                    ],
                  ] as const
                ).map(([id, title, desc, checked, setter]) => (
                  <label
                    key={id}
                    htmlFor={id}
                    className="flex cursor-pointer items-start gap-2.5 rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)] p-3.5 text-xs hover:border-[var(--mrl-border-strong)]"
                  >
                    <input
                      id={id}
                      type="checkbox"
                      checked={checked}
                      disabled={isCleaning}
                      onChange={(e) => setter(e.target.checked)}
                      className="mt-0.5 h-4 w-4 rounded border-[var(--mrl-border-strong)] text-[var(--mrl-ink)] accent-[var(--mrl-accent)]"
                    />
                    <span className="flex-1">
                      <span className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-semibold text-[var(--mrl-ink)]">
                          {title}
                        </span>
                        <span className="rounded border border-[var(--mrl-border)] bg-[var(--mrl-bg)] px-1.5 py-0.5 text-[10px] text-[var(--mrl-ink-secondary)]">
                          Preserved by default
                        </span>
                      </span>
                      <span className="mt-1 block leading-4 text-[var(--mrl-ink-secondary)]">
                        {desc}
                      </span>
                    </span>
                  </label>
                ))}
              </div>

              <div
                className={`rounded-md border p-3.5 text-xs ${
                  knownSignedDocx
                    ? "border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] text-[var(--mrl-ink)]"
                    : "border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/50 text-[var(--mrl-ink-secondary)]"
                }`}
              >
                <p className="font-semibold">
                  {knownSignedDocx
                    ? `XML Digital Signatures Detected (${docxSignatureCount || "1+"} part(s) in _xmlsignatures/)`
                    : "Digital Signature Safeguard"}
                </p>
                <p className="mt-1 leading-5">
                  {knownSignedDocx
                    ? "Reconstructing this signed DOCX invalidates existing XML digital signatures and strips _xmlsignatures/ parts. Cleaning cannot be submitted until you confirm signature invalidation below."
                    : "If a DOCX contains XML digital signatures, reconstructing its package invalidates cryptographic signatures and strips stale _xmlsignatures/ parts."}
                </p>

                <label
                  htmlFor="docx-ack-signature"
                  className="mt-2.5 flex cursor-pointer items-start gap-2.5 rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-glass)] p-2.5"
                >
                  <input
                    id="docx-ack-signature"
                    type="checkbox"
                    checked={acknowledgeSignatureInvalidation}
                    disabled={isCleaning}
                    onChange={(e) =>
                      setAcknowledgeSignatureInvalidation(e.target.checked)
                    }
                    className="mt-0.5 h-4 w-4 rounded border-[var(--mrl-border-strong)] text-[var(--mrl-ink)] accent-[var(--mrl-accent)]"
                  />
                  <span>
                    <span className="font-semibold text-[var(--mrl-ink)]">
                      Acknowledge signature invalidation
                    </span>{" "}
                    <span className="text-[var(--mrl-ink-secondary)]">
                      - I understand that if this DOCX contains XML digital
                      signatures, package reconstruction will invalidate them
                      and strip stale signature parts.
                    </span>
                  </span>
                </label>
              </div>
            </div>
          ) : isPdf ? (
            <div className="space-y-3">
              <div className="grid gap-3 sm:grid-cols-2">
                {(
                  [
                    [
                      "pdf-remove-docinfo",
                      "Document Information (/Info)",
                      "Clears Title, Author, Subject, Keywords, Creator, Producer, dates, and custom /Info fields.",
                      removeDocInfo,
                      setRemoveDocInfo,
                    ],
                    [
                      "pdf-remove-xmp",
                      "Catalog XMP Metadata",
                      "Removes top-level /Root/Metadata XMP XML packets.",
                      removeXmp,
                      setRemoveXmp,
                    ],
                    [
                      "pdf-remove-extra-xmp",
                      "Additional /Metadata Streams",
                      "Clears XMP metadata streams embedded inside pages, fonts, and Form/Image XObjects.",
                      removeAdditionalMetadataStreams,
                      setRemoveAdditionalMetadataStreams,
                    ],
                    [
                      "pdf-remove-pieceinfo",
                      "Application /PieceInfo",
                      "Strips vendor-private Illustrator/InDesign/Photoshop /PieceInfo dictionaries.",
                      removePieceInfo,
                      setRemovePieceInfo,
                    ],
                  ] as const
                ).map(([id, title, desc, checked, setter]) => (
                  <label
                    key={id}
                    htmlFor={id}
                    className="flex cursor-pointer items-start gap-2.5 rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/55 p-3 text-xs hover:border-[var(--mrl-border-strong)]"
                  >
                    <input
                      id={id}
                      type="checkbox"
                      checked={checked}
                      disabled={isCleaning}
                      onChange={(e) => setter(e.target.checked)}
                      className="mt-0.5 h-4 w-4 rounded border-[var(--mrl-border-strong)] text-[var(--mrl-ink)] accent-[var(--mrl-accent)]"
                    />
                    <span>
                      <span className="block font-semibold text-[var(--mrl-ink)]">
                        {title}
                      </span>
                      <span className="mt-0.5 block leading-4 text-[var(--mrl-ink-secondary)]">
                        {desc}
                      </span>
                    </span>
                  </label>
                ))}
              </div>

              <label
                htmlFor="pdf-remove-attachments"
                className="flex cursor-pointer items-start gap-2.5 rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface)] p-3.5 text-xs hover:border-[var(--mrl-border-strong)]"
              >
                <input
                  id="pdf-remove-attachments"
                  type="checkbox"
                  checked={removeAttachments}
                  disabled={isCleaning}
                  onChange={(e) => setRemoveAttachments(e.target.checked)}
                  className="mt-0.5 h-4 w-4 rounded border-[var(--mrl-border-strong)] text-[var(--mrl-ink)] accent-[var(--mrl-accent)]"
                />
                <span className="flex-1">
                  <span className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold text-[var(--mrl-ink)]">
                      Remove embedded file attachments
                    </span>
                    <span className="rounded border border-[var(--mrl-border)] bg-[var(--mrl-bg)] px-1.5 py-0.5 text-[10px] text-[var(--mrl-ink-secondary)]">
                      Preserved by default
                    </span>
                  </span>
                  <span className="mt-1 block leading-4 text-[var(--mrl-ink-secondary)]">
                    When unchecked (default), /Names/EmbeddedFiles and attached
                    documents remain intact. Check only if you want attachments
                    stripped from the cleaned PDF. Cleaning does not redact
                    visible text or images on pages.
                  </span>
                </span>
              </label>

              <div
                className={`rounded-md border p-3.5 text-xs ${
                  knownSignedPdf
                    ? "border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] text-[var(--mrl-ink)]"
                    : "border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] text-[var(--mrl-ink)]"
                }`}
              >
                <p className="font-semibold">
                  Digital Signature Safeguard (Non-Incremental Rewrite)
                </p>
                <p className="mt-1 leading-5">
                  Rewriting a digitally signed PDF alters object streams and
                  byte ranges, permanently invalidating any existing PDF digital
                  signatures. Password-protected or encrypted PDFs cannot be
                  cleaned without external decryption.
                </p>
                <label
                  htmlFor="pdf-ack-signature"
                  className="mt-2.5 flex cursor-pointer items-start gap-2.5 rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-glass)] p-2.5"
                >
                  <input
                    id="pdf-ack-signature"
                    type="checkbox"
                    checked={acknowledgeSignatureInvalidation}
                    disabled={isCleaning}
                    onChange={(e) =>
                      setAcknowledgeSignatureInvalidation(e.target.checked)
                    }
                    className="mt-0.5 h-4 w-4 rounded border-[var(--mrl-border-strong)] text-[var(--mrl-ink)] accent-[var(--mrl-accent)]"
                  />
                  <span>
                    <span className="font-semibold text-[var(--mrl-ink)]">
                      Acknowledge signature invalidation
                    </span>{" "}
                    <span className="text-[var(--mrl-ink-secondary)]">
                      - I understand that if this PDF contains digital
                      signatures, cleaning will invalidate them and strip stale
                      signature bindings.
                    </span>
                  </span>
                </label>
              </div>
            </div>
          ) : (
            <label
              htmlFor="preserve-icc-checkbox"
              className="flex cursor-pointer items-start gap-3 rounded-md border border-[var(--mrl-border)] bg-[var(--mrl-surface-muted)]/60 p-4 transition-colors hover:border-[var(--mrl-border-strong)] hover:bg-[var(--mrl-surface-muted)]"
            >
              <input
                id="preserve-icc-checkbox"
                type="checkbox"
                checked={preserveIcc}
                disabled={isCleaning}
                onChange={(event) => setPreserveIcc(event.target.checked)}
                className="mt-0.5 h-4 w-4 rounded border-[var(--mrl-border-strong)] text-[var(--mrl-ink)] accent-[var(--mrl-accent)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)] disabled:cursor-not-allowed"
              />
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-[13px] font-semibold text-[var(--mrl-ink)]">
                      Preserve ICC color profile
                    </span>
                    <span className="rounded border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface-subtle)] px-1.5 py-0.5 text-[10px] font-medium text-[var(--mrl-ink)]">
                      Default
                    </span>
                  </div>
                  <span className="rounded border border-[var(--mrl-border)] bg-[var(--mrl-surface)] px-2 py-0.5 font-mono text-[11px] text-[var(--mrl-ink-secondary)]">
                    {preserveIcc ? "Preserved" : "Removed"}
                  </span>
                </div>
                <p className="mt-1.5 text-xs leading-5 text-[var(--mrl-ink-secondary)]">
                  ICC profiles help preserve how colors appear across different
                  displays and applications. They are preserved by default when
                  present; uncheck this option if you want the embedded ICC
                  profile removed along with all other metadata.
                </p>
              </div>
            </label>
          )}

          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[var(--mrl-border)] pt-4">
            <p className="text-xs text-[var(--mrl-ink-secondary)]">
              {stagedFile ? (
                docxBlockedBySignature ? (
                  <span className="font-medium text-[var(--mrl-ink)]">
                    Signature acknowledgment is required above before cleaning{" "}
                    <span className="font-mono">{stagedFile.name}</span>.
                  </span>
                ) : (
                  <>
                    Ready to clean{" "}
                    <span className="font-mono font-medium text-[var(--mrl-ink)]">
                      {stagedFile.name}
                    </span>{" "}
                    <span className="tabular-nums text-[var(--mrl-ink-secondary)]">
                      ({formatFileSize(stagedFile.size)})
                    </span>
                    .
                  </>
                )
              ) : (
                "Select a file above to continue."
              )}
            </p>

            <div className="flex items-center gap-2">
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
                className="mrl-btn-primary"
              >
                {isCleaning && <Spinner className="h-3.5 w-3.5" />}
                {isCleaning
                  ? "Cleaning & Verifying..."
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
