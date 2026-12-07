"""Structured Pydantic request schemas for Stage 8 Reports & Exports."""

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.clean import ImageCleanResponse
from app.schemas.compare import ImageCompareResponse
from app.schemas.docx_clean import DocxCleanResponse
from app.schemas.docx_compare import DocxCompareResponse
from app.schemas.docx_forensics import DocxForensicsResponse
from app.schemas.docx_inspect import DocxInspectionResponse
from app.schemas.forensics import ImageForensicsResponse
from app.schemas.inspect import ImageInspectionResponse
from app.schemas.pdf_clean import PdfCleanResponse
from app.schemas.pdf_compare import PdfCompareResponse
from app.schemas.pdf_forensics import PdfForensicsResponse
from app.schemas.pdf_inspect import PdfInspectionResponse
from app.schemas.provenance import ImageProvenanceResponse

ReportType = Literal[
    "combined",
    "inspection",
    "cleaning",
    "comparison",
    "provenance",
    "forensics",
    "pdf_combined",
    "pdf_inspection",
    "pdf_cleaning",
    "pdf_comparison",
    "pdf_forensics",
    "docx_combined",
    "docx_inspection",
    "docx_cleaning",
    "docx_comparison",
    "docx_forensics",
]

ReportFormat = Literal["pdf", "json", "csv"]

SHA256_HEX_PATTERN = re.compile(r"^[0-9a-fA-F]{64}$")


class ReportExportRequest(BaseModel):
    """Export request bundling already-produced analysis payloads for PDF, CSV, or JSON rendering."""

    report_type: ReportType
    format: ReportFormat
    primary_file_sha256: str | None = Field(default=None)
    inspection: ImageInspectionResponse | None = None
    cleaning: ImageCleanResponse | None = None
    comparison: ImageCompareResponse | None = None
    provenance: ImageProvenanceResponse | None = None
    forensics: ImageForensicsResponse | None = None
    pdf_inspection: PdfInspectionResponse | None = None
    pdf_cleaning: PdfCleanResponse | None = None
    pdf_comparison: PdfCompareResponse | None = None
    pdf_forensics: PdfForensicsResponse | None = None
    docx_inspection: DocxInspectionResponse | None = None
    docx_cleaning: DocxCleanResponse | None = None
    docx_comparison: DocxCompareResponse | None = None
    docx_forensics: DocxForensicsResponse | None = None

    @field_validator("primary_file_sha256", mode="before")
    @classmethod
    def validate_sha256_format(cls, value: str | None) -> str | None:
        """Accept blank as None; verify 64-character hex digest when provided."""
        if value is None:
            return None
        cleaned = str(value).strip().lower()
        if not cleaned:
            return None
        if not SHA256_HEX_PATTERN.match(cleaned):
            raise ValueError("primary_file_sha256 must be a 64-character hexadecimal SHA-256 digest.")
        return cleaned
