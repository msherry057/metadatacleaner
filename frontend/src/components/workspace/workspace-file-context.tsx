"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import type { ImageCleanResponse } from "@/lib/clean-types";
import type { ImageCompareResponse } from "@/lib/compare-types";
import type {
  DocxCleanResponse,
  DocxCompareResponse,
  DocxForensicsResponse,
  DocxInspectionResponse,
} from "@/lib/docx-types";
import {
  buildFileIdentityKey,
  computeFileSha256,
  extractBasicFileInfo,
  type StagedFileMetadata,
} from "@/lib/file-utils";
import type { ImageForensicsResponse } from "@/lib/forensics-types";
import type { ImageInspectionResponse } from "@/lib/inspect-types";
import type {
  PdfCleanResponse,
  PdfCompareResponse,
  PdfForensicsResponse,
  PdfInspectionResponse,
} from "@/lib/pdf-types";
import type { ImageProvenanceResponse } from "@/lib/provenance-types";

interface IdentityBoundResult<T> {
  file: File;
  identity: string;
  data: T;
}

interface ComparePairState {
  fileA: File | null;
  fileB: File | null;
}

interface StagedDigestEntry {
  file: File;
  identity: string;
  sha256: string | null;
}

interface WorkspaceFileContextValue {
  stagedFile: File | null;
  stagedFileIdentity: string | null;
  stagedFileSha256: string | null;
  fileInfo: StagedFileMetadata | null;
  inspectionResult: ImageInspectionResponse | null;
  cleanResult: ImageCleanResponse | null;
  provenanceResult: ImageProvenanceResponse | null;
  forensicsResult: ImageForensicsResponse | null;
  pdfInspectionResult: PdfInspectionResponse | null;
  pdfForensicsResult: PdfForensicsResponse | null;
  pdfCleanResult: PdfCleanResponse | null;
  docxInspectionResult: DocxInspectionResponse | null;
  docxForensicsResult: DocxForensicsResponse | null;
  docxCleanResult: DocxCleanResponse | null;
  compareFileA: File | null;
  compareFileB: File | null;
  compareResult: ImageCompareResponse | null;
  pdfCompareResult: PdfCompareResponse | null;
  docxCompareResult: DocxCompareResponse | null;
  selectFile: (file: File) => void;
  clearFile: () => void;
  setInspectionResult: (result: ImageInspectionResponse | null, targetFile?: File) => void;
  setCleanResult: (result: ImageCleanResponse | null, targetFile?: File) => void;
  setProvenanceResult: (result: ImageProvenanceResponse | null, targetFile?: File) => void;
  setForensicsResult: (result: ImageForensicsResponse | null, targetFile?: File) => void;
  setPdfInspectionResult: (result: PdfInspectionResponse | null, targetFile?: File) => void;
  setPdfForensicsResult: (result: PdfForensicsResponse | null, targetFile?: File) => void;
  setPdfCleanResult: (result: PdfCleanResponse | null, targetFile?: File) => void;
  setDocxInspectionResult: (result: DocxInspectionResponse | null, targetFile?: File) => void;
  setDocxForensicsResult: (result: DocxForensicsResponse | null, targetFile?: File) => void;
  setDocxCleanResult: (result: DocxCleanResponse | null, targetFile?: File) => void;
  setCompareFileA: (file: File | null) => void;
  setCompareFileB: (file: File | null) => void;
  stageComparisonPair: (fileA: File, fileB: File) => void;
  swapCompareFiles: () => void;
  clearComparison: () => void;
  setCompareResult: (result: ImageCompareResponse | null) => void;
  setPdfCompareResult: (result: PdfCompareResponse | null) => void;
  setDocxCompareResult: (result: DocxCompareResponse | null) => void;
}

const WorkspaceFileContext = createContext<WorkspaceFileContextValue | null>(
  null
);

export function WorkspaceFileProvider({ children }: { children: ReactNode }) {
  const [stagedFile, setStagedFile] = useState<File | null>(null);
  const stagedFileRef = useRef<File | null>(null);
  const [stagedDigestEntry, setStagedDigestEntry] =
    useState<StagedDigestEntry | null>(null);

  const [inspectionEntry, setInspectionEntry] =
    useState<IdentityBoundResult<ImageInspectionResponse> | null>(null);
  const [cleanEntry, setCleanEntry] =
    useState<IdentityBoundResult<ImageCleanResponse> | null>(null);
  const [provenanceEntry, setProvenanceEntry] =
    useState<IdentityBoundResult<ImageProvenanceResponse> | null>(null);
  const [forensicsEntry, setForensicsEntry] =
    useState<IdentityBoundResult<ImageForensicsResponse> | null>(null);
  const [pdfInspectionEntry, setPdfInspectionEntry] =
    useState<IdentityBoundResult<PdfInspectionResponse> | null>(null);
  const [pdfForensicsEntry, setPdfForensicsEntry] =
    useState<IdentityBoundResult<PdfForensicsResponse> | null>(null);
  const [pdfCleanEntry, setPdfCleanEntry] =
    useState<IdentityBoundResult<PdfCleanResponse> | null>(null);
  const [docxInspectionEntry, setDocxInspectionEntry] =
    useState<IdentityBoundResult<DocxInspectionResponse> | null>(null);
  const [docxForensicsEntry, setDocxForensicsEntry] =
    useState<IdentityBoundResult<DocxForensicsResponse> | null>(null);
  const [docxCleanEntry, setDocxCleanEntry] =
    useState<IdentityBoundResult<DocxCleanResponse> | null>(null);

  const [comparePair, setComparePair] = useState<ComparePairState>({
    fileA: null,
    fileB: null,
  });
  const [compareResult, setCompareResult] =
    useState<ImageCompareResponse | null>(null);
  const [pdfCompareResult, setPdfCompareResult] =
    useState<PdfCompareResponse | null>(null);
  const [docxCompareResult, setDocxCompareResult] =
    useState<DocxCompareResponse | null>(null);

  const stagedFileIdentity = useMemo(
    () => (stagedFile ? buildFileIdentityKey(stagedFile) : null),
    [stagedFile]
  );

  // Compute local SHA-256 fingerprint for staged file so reports & cached entries match by content identity too.
  useEffect(() => {
    stagedFileRef.current = stagedFile;
    if (!stagedFile || !stagedFileIdentity) {
      return;
    }

    let cancelled = false;
    const targetFile = stagedFile;
    const targetIdentity = stagedFileIdentity;

    void computeFileSha256(targetFile).then((sha256) => {
      if (!cancelled && stagedFileRef.current === targetFile) {
        setStagedDigestEntry({
          file: targetFile,
          identity: targetIdentity,
          sha256,
        });
      }
    });

    return () => {
      cancelled = true;
    };
  }, [stagedFile, stagedFileIdentity]);

  const stagedFileSha256 =
    stagedFile &&
    stagedDigestEntry &&
    stagedDigestEntry.file === stagedFile &&
    stagedDigestEntry.identity === stagedFileIdentity
      ? stagedDigestEntry.sha256
      : null;

  const unwrapBoundResult = useCallback(
    <T,>(entry: IdentityBoundResult<T> | null): T | null => {
      if (!entry || !stagedFile || !stagedFileIdentity) {
        return null;
      }
      if (entry.file !== stagedFile || entry.identity !== stagedFileIdentity) {
        return null;
      }
      return entry.data;
    },
    [stagedFile, stagedFileIdentity]
  );

  const makeBoundSetter = useCallback(
    <T,>(
      setter: (entry: IdentityBoundResult<T> | null) => void
    ) =>
      (result: T | null, targetFile?: File) => {
        if (result === null) {
          setter(null);
          return;
        }
        const active = stagedFileRef.current;
        if (!active) {
          return;
        }
        if (targetFile && targetFile !== active) {
          // Ignore stale async writes from superseded uploads.
          return;
        }
        const boundFile = targetFile ?? active;
        setter({
          file: boundFile,
          identity: buildFileIdentityKey(boundFile),
          data: result,
        });
      },
    []
  );

  const setInspectionResult = useMemo(
    () => makeBoundSetter(setInspectionEntry),
    [makeBoundSetter]
  );
  const setCleanResult = useMemo(
    () => makeBoundSetter(setCleanEntry),
    [makeBoundSetter]
  );
  const setProvenanceResult = useMemo(
    () => makeBoundSetter(setProvenanceEntry),
    [makeBoundSetter]
  );
  const setForensicsResult = useMemo(
    () => makeBoundSetter(setForensicsEntry),
    [makeBoundSetter]
  );
  const setPdfInspectionResult = useMemo(
    () => makeBoundSetter(setPdfInspectionEntry),
    [makeBoundSetter]
  );
  const setPdfForensicsResult = useMemo(
    () => makeBoundSetter(setPdfForensicsEntry),
    [makeBoundSetter]
  );
  const setPdfCleanResult = useMemo(
    () => makeBoundSetter(setPdfCleanEntry),
    [makeBoundSetter]
  );
  const setDocxInspectionResult = useMemo(
    () => makeBoundSetter(setDocxInspectionEntry),
    [makeBoundSetter]
  );
  const setDocxForensicsResult = useMemo(
    () => makeBoundSetter(setDocxForensicsEntry),
    [makeBoundSetter]
  );
  const setDocxCleanResult = useMemo(
    () => makeBoundSetter(setDocxCleanEntry),
    [makeBoundSetter]
  );

  const inspectionResult = unwrapBoundResult(inspectionEntry);
  const cleanResult = unwrapBoundResult(cleanEntry);
  const provenanceResult = unwrapBoundResult(provenanceEntry);
  const forensicsResult = unwrapBoundResult(forensicsEntry);
  const pdfInspectionResult = unwrapBoundResult(pdfInspectionEntry);
  const pdfForensicsResult = unwrapBoundResult(pdfForensicsEntry);
  const pdfCleanResult = unwrapBoundResult(pdfCleanEntry);
  const docxInspectionResult = unwrapBoundResult(docxInspectionEntry);
  const docxForensicsResult = unwrapBoundResult(docxForensicsEntry);
  const docxCleanResult = unwrapBoundResult(docxCleanEntry);

  const resetStagedResults = useCallback(() => {
    setInspectionEntry(null);
    setCleanEntry(null);
    setProvenanceEntry(null);
    setForensicsEntry(null);
    setPdfInspectionEntry(null);
    setPdfForensicsEntry(null);
    setPdfCleanEntry(null);
    setDocxInspectionEntry(null);
    setDocxForensicsEntry(null);
    setDocxCleanEntry(null);
  }, []);

  const selectFile = useCallback(
    (file: File) => {
      stagedFileRef.current = file;
      setStagedFile(file);
      setStagedDigestEntry(null);
      resetStagedResults();
    },
    [resetStagedResults]
  );

  const clearFile = useCallback(() => {
    stagedFileRef.current = null;
    setStagedFile(null);
    setStagedDigestEntry(null);
    resetStagedResults();
  }, [resetStagedResults]);

  const clearComparisonResults = useCallback(() => {
    setCompareResult(null);
    setPdfCompareResult(null);
    setDocxCompareResult(null);
  }, []);

  const setCompareFileA = useCallback(
    (file: File | null) => {
      setComparePair((prev) => ({ ...prev, fileA: file }));
      clearComparisonResults();
    },
    [clearComparisonResults]
  );

  const setCompareFileB = useCallback(
    (file: File | null) => {
      setComparePair((prev) => ({ ...prev, fileB: file }));
      clearComparisonResults();
    },
    [clearComparisonResults]
  );

  const stageComparisonPair = useCallback(
    (fileA: File, fileB: File) => {
      setComparePair({ fileA, fileB });
      clearComparisonResults();
    },
    [clearComparisonResults]
  );

  const swapCompareFiles = useCallback(() => {
    setComparePair((prev) => ({ fileA: prev.fileB, fileB: prev.fileA }));
    clearComparisonResults();
  }, [clearComparisonResults]);

  const clearComparison = useCallback(() => {
    setComparePair({ fileA: null, fileB: null });
    clearComparisonResults();
  }, [clearComparisonResults]);

  const fileInfo = useMemo(
    () => (stagedFile ? extractBasicFileInfo(stagedFile) : null),
    [stagedFile]
  );

  const value = useMemo(
    () => ({
      stagedFile,
      stagedFileIdentity,
      stagedFileSha256,
      fileInfo,
      inspectionResult,
      cleanResult,
      provenanceResult,
      forensicsResult,
      pdfInspectionResult,
      pdfForensicsResult,
      pdfCleanResult,
      docxInspectionResult,
      docxForensicsResult,
      docxCleanResult,
      compareFileA: comparePair.fileA,
      compareFileB: comparePair.fileB,
      compareResult,
      pdfCompareResult,
      docxCompareResult,
      selectFile,
      clearFile,
      setInspectionResult,
      setCleanResult,
      setProvenanceResult,
      setForensicsResult,
      setPdfInspectionResult,
      setPdfForensicsResult,
      setPdfCleanResult,
      setDocxInspectionResult,
      setDocxForensicsResult,
      setDocxCleanResult,
      setCompareFileA,
      setCompareFileB,
      stageComparisonPair,
      swapCompareFiles,
      clearComparison,
      setCompareResult,
      setPdfCompareResult,
      setDocxCompareResult,
    }),
    [
      stagedFile,
      stagedFileIdentity,
      stagedFileSha256,
      fileInfo,
      inspectionResult,
      cleanResult,
      provenanceResult,
      forensicsResult,
      pdfInspectionResult,
      pdfForensicsResult,
      pdfCleanResult,
      docxInspectionResult,
      docxForensicsResult,
      docxCleanResult,
      comparePair.fileA,
      comparePair.fileB,
      compareResult,
      pdfCompareResult,
      docxCompareResult,
      selectFile,
      clearFile,
      setInspectionResult,
      setCleanResult,
      setProvenanceResult,
      setForensicsResult,
      setPdfInspectionResult,
      setPdfForensicsResult,
      setPdfCleanResult,
      setDocxInspectionResult,
      setDocxForensicsResult,
      setDocxCleanResult,
      setCompareFileA,
      setCompareFileB,
      stageComparisonPair,
      swapCompareFiles,
      clearComparison,
    ]
  );

  return (
    <WorkspaceFileContext.Provider value={value}>
      {children}
    </WorkspaceFileContext.Provider>
  );
}

export function useWorkspaceFile(): WorkspaceFileContextValue {
  const context = useContext(WorkspaceFileContext);
  if (!context) {
    throw new Error(
      "useWorkspaceFile must be used within a WorkspaceFileProvider."
    );
  }
  return context;
}
