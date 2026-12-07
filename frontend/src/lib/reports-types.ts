import type { ImageCleanResponse } from "./clean-types";
import type { ImageCompareResponse } from "./compare-types";
import type {
  DocxCleanResponse,
  DocxCompareResponse,
  DocxForensicsResponse,
  DocxInspectionResponse,
} from "./docx-types";
import type { ImageForensicsResponse } from "./forensics-types";
import type { ImageInspectionResponse } from "./inspect-types";
import type {
  PdfCleanResponse,
  PdfCompareResponse,
  PdfForensicsResponse,
  PdfInspectionResponse,
} from "./pdf-types";
import type { ImageProvenanceResponse } from "./provenance-types";

export type ReportScope = "image" | "pdf" | "docx";

export type ImageReportType =
  | "combined"
  | "inspection"
  | "cleaning"
  | "comparison"
  | "provenance"
  | "forensics";

export type PdfReportType =
  | "pdf_combined"
  | "pdf_inspection"
  | "pdf_cleaning"
  | "pdf_comparison"
  | "pdf_forensics";

export type DocxReportType =
  | "docx_combined"
  | "docx_inspection"
  | "docx_cleaning"
  | "docx_comparison"
  | "docx_forensics";

export type ReportType = ImageReportType | PdfReportType | DocxReportType;

export type ReportFormat = "pdf" | "json" | "csv";

export type ReportModuleId = Exclude<ImageReportType, "combined">;
export type PdfReportModuleId = Exclude<PdfReportType, "pdf_combined">;
export type DocxReportModuleId = Exclude<DocxReportType, "docx_combined">;
export type AnyReportModuleId =
  | ReportModuleId
  | PdfReportModuleId
  | DocxReportModuleId;

export interface ReportExportRequest {
  report_type: ReportType;
  format: ReportFormat;
  primary_file_sha256?: string | null;
  inspection?: ImageInspectionResponse | null;
  cleaning?: ImageCleanResponse | null;
  comparison?: ImageCompareResponse | null;
  provenance?: ImageProvenanceResponse | null;
  forensics?: ImageForensicsResponse | null;
  pdf_inspection?: PdfInspectionResponse | null;
  pdf_cleaning?: PdfCleanResponse | null;
  pdf_comparison?: PdfCompareResponse | null;
  pdf_forensics?: PdfForensicsResponse | null;
  docx_inspection?: DocxInspectionResponse | null;
  docx_cleaning?: DocxCleanResponse | null;
  docx_comparison?: DocxCompareResponse | null;
  docx_forensics?: DocxForensicsResponse | null;
}

export interface WorkspaceReportResults {
  inspection: ImageInspectionResponse | null;
  cleaning: ImageCleanResponse | null;
  comparison: ImageCompareResponse | null;
  provenance: ImageProvenanceResponse | null;
  forensics: ImageForensicsResponse | null;
}

export interface WorkspacePdfReportResults {
  pdf_inspection: PdfInspectionResponse | null;
  pdf_cleaning: PdfCleanResponse | null;
  pdf_comparison: PdfCompareResponse | null;
  pdf_forensics: PdfForensicsResponse | null;
}

export interface WorkspaceDocxReportResults {
  docx_inspection: DocxInspectionResponse | null;
  docx_cleaning: DocxCleanResponse | null;
  docx_comparison: DocxCompareResponse | null;
  docx_forensics: DocxForensicsResponse | null;
}

export interface WorkspaceAllReportResults
  extends WorkspaceReportResults,
    WorkspacePdfReportResults,
    WorkspaceDocxReportResults {}

export interface ReportExportResult {
  blob: Blob;
  filename: string;
  mimeType: string;
}

export interface ReportModuleStatus<
  TModule extends AnyReportModuleId = ReportModuleId,
> {
  id: TModule;
  label: string;
  route: string;
  available: boolean;
  summary: string;
  primaryFilename: string | null;
  warningCount: number;
}
