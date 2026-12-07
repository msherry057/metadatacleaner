"""Archival PDF, CSV, and JSON report generation service for Stage 8 Reports & Exports."""

import csv
from dataclasses import dataclass
from datetime import datetime, timezone
import io
import json
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as xml_escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from pydantic import BaseModel

from app.schemas.reports import ReportExportRequest, ReportFormat, ReportType
from app.services.file_validation import sanitize_filename

MODULE_ORDER: tuple[str, ...] = (
    "inspection",
    "cleaning",
    "comparison",
    "provenance",
    "forensics",
)

PDF_MODULE_ORDER: tuple[str, ...] = (
    "pdf_inspection",
    "pdf_cleaning",
    "pdf_comparison",
    "pdf_forensics",
)

DOCX_MODULE_ORDER: tuple[str, ...] = (
    "docx_inspection",
    "docx_cleaning",
    "docx_comparison",
    "docx_forensics",
)

PDF_REPORT_TYPES: frozenset[str] = frozenset({"pdf_combined", *PDF_MODULE_ORDER})
DOCX_REPORT_TYPES: frozenset[str] = frozenset({"docx_combined", *DOCX_MODULE_ORDER})

MODULE_DISPLAY_LABELS: dict[str, str] = {
    "inspection": "Inspection",
    "cleaning": "Cleaning",
    "comparison": "Comparison",
    "provenance": "Provenance",
    "forensics": "Forensics",
    "pdf_inspection": "PDF Inspection",
    "pdf_cleaning": "PDF Cleaning",
    "pdf_comparison": "PDF Comparison",
    "pdf_forensics": "PDF Forensics",
    "docx_inspection": "DOCX Inspection",
    "docx_cleaning": "DOCX Cleaning",
    "docx_comparison": "DOCX Comparison",
    "docx_forensics": "DOCX Forensics",
}

REPORT_TYPE_DISPLAY_LABELS: dict[str, str] = {
    "combined": "Combined",
    "inspection": "Inspection",
    "cleaning": "Cleaning",
    "comparison": "Comparison",
    "provenance": "Provenance",
    "forensics": "Forensics",
    "pdf_combined": "Combined PDF",
    "pdf_inspection": "PDF Inspection",
    "pdf_cleaning": "PDF Cleaning",
    "pdf_comparison": "PDF Comparison",
    "pdf_forensics": "PDF Forensics",
    "docx_combined": "Combined DOCX",
    "docx_inspection": "DOCX Inspection",
    "docx_cleaning": "DOCX Cleaning",
    "docx_comparison": "DOCX Comparison",
    "docx_forensics": "DOCX Forensics",
}

FORMAT_MEDIA_TYPES: dict[ReportFormat, str] = {
    "pdf": "application/pdf",
    "json": "application/json",
    "csv": "text/csv; charset=utf-8",
}

PDF_MAX_RAW_TAGS = 150
PDF_MAX_DIFF_ROWS = 150
PDF_MAX_CONTAINER_ROWS = 120
PDF_MAX_FINDINGS = 100
PDF_MAX_ACTIONS = 100
PDF_MAX_CELL_CHARS = 280

MAX_REPORT_WARNINGS = 250
MAX_REPORT_LIMITATIONS = 100
MAX_REPORT_RAW_TAGS = 2500
MAX_REPORT_DIFF_ENTRIES = 2500
MAX_REPORT_FINDINGS = 500
MAX_REPORT_NESTED_ITEMS = 1000
MAX_REPORT_NESTING_DEPTH = 24

_FIELD_COLLECTION_LIMITS: dict[str, int] = {
    "warnings": MAX_REPORT_WARNINGS,
    "limitations": MAX_REPORT_LIMITATIONS,
    "raw_tags": MAX_REPORT_RAW_TAGS,
    "metadata_diff": MAX_REPORT_DIFF_ENTRIES,
    "differences": MAX_REPORT_DIFF_ENTRIES,
    "findings": MAX_REPORT_FINDINGS,
}

CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

REPORT_EXPORT_LIMITATIONS = [
    "Exported reports reflect only the analysis modules executed and supplied at generation time; unexecuted modules are excluded.",
    "Metadata inspection, C2PA verification, and structural forensics findings do not by themselves prove authenticity, human/AI origin, or malicious intent.",
]


class ReportValidationError(Exception):
    """Raised when requested report_type does not match or lacks required analysis payloads."""

    def __init__(self, message: str, *, code: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


@dataclass(frozen=True)
class GeneratedReport:
    """In-memory generated report payload ready for HTTP response streaming."""

    content: bytes
    media_type: str
    filename: str


def _sanitize_text(value: Any, *, max_chars: int | None = None) -> str:
    """Convert any scalar/structured value to safe printable text without control characters."""
    if value is None:
        return "—"
    if isinstance(value, bool):
        text = "Yes" if value else "No"
    elif isinstance(value, (int, float)):
        text = str(value)
    elif isinstance(value, str):
        text = value
    elif isinstance(value, list):
        text = ", ".join(_sanitize_text(item) for item in value) if value else "—"
    else:
        try:
            text = json.dumps(value, ensure_ascii=False)
        except (TypeError, ValueError):
            text = str(value)

    cleaned = "".join(
        ch if (ord(ch) >= 32 or ch in "\n\t") else " "
        for ch in text
    ).strip()
    if not cleaned:
        return "—"
    if max_chars is not None and len(cleaned) > max_chars:
        return f"{cleaned[:max_chars]}... [truncated; see JSON/CSV export]"
    return cleaned


def _pdf_escape(value: Any, *, max_chars: int = PDF_MAX_CELL_CHARS) -> str:
    """Escape XML special characters cleanly before constructing ReportLab Paragraphs."""
    return xml_escape(_sanitize_text(value, max_chars=max_chars), entities={"'": "&apos;", '"': "&quot;"})


def sanitize_csv_cell(value: Any) -> str:
    """Normalize value and neutralize leading formula characters (=, +, -, @, tab, CR) for spreadsheets."""
    if value is None:
        return ""
    if isinstance(value, bool):
        text = "true" if value else "false"
    elif isinstance(value, (int, float)):
        text = str(value)
    elif isinstance(value, str):
        text = value
    elif isinstance(value, list):
        text = ", ".join(sanitize_csv_cell(item) for item in value)
    else:
        try:
            text = json.dumps(value, ensure_ascii=False)
        except (TypeError, ValueError):
            text = str(value)

    cleaned = text.replace("\r\n", "\n").replace("\r", "\n")
    if cleaned and (
        cleaned[0] in CSV_FORMULA_PREFIXES
        or cleaned.lstrip(" \t")[:1] in ("=", "+", "-", "@")
    ):
        return f"'{cleaned}"
    return cleaned


def _scope_module_order(report_type: ReportType) -> tuple[str, ...]:
    if report_type in DOCX_REPORT_TYPES:
        return DOCX_MODULE_ORDER
    if report_type in PDF_REPORT_TYPES:
        return PDF_MODULE_ORDER
    return MODULE_ORDER


def _validate_report_collection_bounds(
    request: ReportExportRequest,
    included: list[str],
) -> None:
    """Enforce explicit collection size and nesting bounds across included report payloads."""
    stack: list[tuple[str, Any, int]] = [
        (section, getattr(request, section), 0)
        for section in included
        if getattr(request, section) is not None
    ]
    while stack:
        path, value, depth = stack.pop()
        if depth > MAX_REPORT_NESTING_DEPTH:
            raise ReportValidationError(
                f"Report payload nesting depth exceeds limit ({MAX_REPORT_NESTING_DEPTH}) at '{path}'.",
                code="REPORT_PAYLOAD_LIMIT_EXCEEDED",
                status_code=422,
            )

        if isinstance(value, BaseModel):
            for field_name in type(value).model_fields:
                field_val = getattr(value, field_name)
                if field_val is not None:
                    stack.append((f"{path}.{field_name}", field_val, depth + 1))
            continue

        if isinstance(value, (list, tuple, set)):
            leaf_name = path.rsplit(".", 1)[-1].split("[", 1)[0]
            limit = _FIELD_COLLECTION_LIMITS.get(leaf_name, MAX_REPORT_NESTED_ITEMS)
            if len(value) > limit:
                raise ReportValidationError(
                    f"Report payload collection '{path}' has {len(value)} entries, exceeding maximum allowed limit ({limit}).",
                    code="REPORT_PAYLOAD_LIMIT_EXCEEDED",
                    status_code=422,
                )
            for idx, item in enumerate(value):
                if isinstance(item, (BaseModel, dict, list, tuple, set)):
                    stack.append((f"{path}[{idx}]", item, depth + 1))
            continue

        if isinstance(value, dict):
            leaf_name = path.rsplit(".", 1)[-1].split("[", 1)[0]
            limit = _FIELD_COLLECTION_LIMITS.get(leaf_name, MAX_REPORT_NESTED_ITEMS)
            if len(value) > limit:
                raise ReportValidationError(
                    f"Report payload mapping '{path}' has {len(value)} entries, exceeding maximum allowed limit ({limit}).",
                    code="REPORT_PAYLOAD_LIMIT_EXCEEDED",
                    status_code=422,
                )
            for key, item in value.items():
                if isinstance(item, (BaseModel, dict, list, tuple, set)):
                    stack.append((f"{path}.{key}", item, depth + 1))


def validate_and_resolve_modules(request: ReportExportRequest) -> list[str]:
    """Validate report_type consistency against supplied module payloads and SHA-256 digests."""
    present_image = [
        name for name in MODULE_ORDER if getattr(request, name) is not None
    ]
    present_pdf = [
        name for name in PDF_MODULE_ORDER if getattr(request, name) is not None
    ]
    present_docx = [
        name for name in DOCX_MODULE_ORDER if getattr(request, name) is not None
    ]

    if request.report_type in DOCX_REPORT_TYPES:
        disallowed = present_image + present_pdf
        if disallowed:
            raise ReportValidationError(
                f"DOCX report type '{request.report_type}' cannot include non-DOCX analysis section(s): {', '.join(disallowed)}.",
                code="REPORT_TYPE_DATA_MISMATCH",
                status_code=422,
            )
        if request.report_type == "docx_combined":
            if not present_docx:
                raise ReportValidationError(
                    "At least one completed DOCX analysis result is required to export a combined DOCX report.",
                    code="MISSING_REPORT_DATA",
                    status_code=422,
                )
            included = present_docx
        else:
            required_payload = getattr(request, request.report_type)
            if required_payload is None:
                raise ReportValidationError(
                    f"Report type '{request.report_type}' requires '{request.report_type}' analysis data.",
                    code="MISSING_REPORT_DATA",
                    status_code=422,
                )
            unexpected = [name for name in present_docx if name != request.report_type]
            if unexpected:
                raise ReportValidationError(
                    f"Report type '{request.report_type}' received mismatched payload section(s): {', '.join(unexpected)}.",
                    code="REPORT_TYPE_DATA_MISMATCH",
                    status_code=422,
                )
            included = [request.report_type]
    elif request.report_type in PDF_REPORT_TYPES:
        disallowed = present_image + present_docx
        if disallowed:
            raise ReportValidationError(
                f"PDF report type '{request.report_type}' cannot include non-PDF analysis section(s): {', '.join(disallowed)}.",
                code="REPORT_TYPE_DATA_MISMATCH",
                status_code=422,
            )
        if request.report_type == "pdf_combined":
            if not present_pdf:
                raise ReportValidationError(
                    "At least one completed PDF analysis result is required to export a combined PDF report.",
                    code="MISSING_REPORT_DATA",
                    status_code=422,
                )
            included = present_pdf
        else:
            required_payload = getattr(request, request.report_type)
            if required_payload is None:
                raise ReportValidationError(
                    f"Report type '{request.report_type}' requires '{request.report_type}' analysis data.",
                    code="MISSING_REPORT_DATA",
                    status_code=422,
                )
            unexpected = [name for name in present_pdf if name != request.report_type]
            if unexpected:
                raise ReportValidationError(
                    f"Report type '{request.report_type}' received mismatched payload section(s): {', '.join(unexpected)}.",
                    code="REPORT_TYPE_DATA_MISMATCH",
                    status_code=422,
                )
            included = [request.report_type]
    else:
        disallowed = present_pdf + present_docx
        if disallowed:
            raise ReportValidationError(
                f"Image report type '{request.report_type}' cannot include non-image analysis section(s): {', '.join(disallowed)}.",
                code="REPORT_TYPE_DATA_MISMATCH",
                status_code=422,
            )
        if request.report_type == "combined":
            if not present_image:
                raise ReportValidationError(
                    "At least one completed analysis result is required to export a combined report.",
                    code="MISSING_REPORT_DATA",
                    status_code=422,
                )
            included = present_image
        else:
            required_payload = getattr(request, request.report_type)
            if required_payload is None:
                raise ReportValidationError(
                    f"Report type '{request.report_type}' requires '{request.report_type}' analysis data.",
                    code="MISSING_REPORT_DATA",
                    status_code=422,
                )
            unexpected = [name for name in present_image if name != request.report_type]
            if unexpected:
                raise ReportValidationError(
                    f"Report type '{request.report_type}' received mismatched payload section(s): {', '.join(unexpected)}.",
                    code="REPORT_TYPE_DATA_MISMATCH",
                    status_code=422,
                )
            included = [request.report_type]

    # Verify supplied primary_file_sha256 does not contradict single-file module hashes
    if request.primary_file_sha256:
        single_file_hashes: dict[str, str] = {}
        if request.cleaning is not None and "cleaning" in included:
            single_file_hashes["cleaning.original_sha256"] = request.cleaning.original_sha256.lower()
        if request.provenance is not None and "provenance" in included:
            single_file_hashes["provenance.sha256"] = request.provenance.sha256.lower()
        if request.forensics is not None and "forensics" in included:
            single_file_hashes["forensics.integrity.sha256"] = request.forensics.integrity.sha256.lower()
        if request.pdf_inspection is not None and "pdf_inspection" in included:
            single_file_hashes["pdf_inspection.file.sha256"] = request.pdf_inspection.file.sha256.lower()
        if request.pdf_cleaning is not None and "pdf_cleaning" in included:
            single_file_hashes["pdf_cleaning.original_sha256"] = request.pdf_cleaning.original_sha256.lower()
        if request.pdf_forensics is not None and "pdf_forensics" in included:
            single_file_hashes["pdf_forensics.file.sha256"] = request.pdf_forensics.file.sha256.lower()
        if request.docx_inspection is not None and "docx_inspection" in included:
            single_file_hashes["docx_inspection.file.sha256"] = request.docx_inspection.file.sha256.lower()
        if request.docx_cleaning is not None and "docx_cleaning" in included:
            single_file_hashes["docx_cleaning.original_sha256"] = request.docx_cleaning.original_sha256.lower()
        if request.docx_forensics is not None and "docx_forensics" in included:
            single_file_hashes["docx_forensics.file.sha256"] = request.docx_forensics.file.sha256.lower()

        for label, digest in single_file_hashes.items():
            if digest != request.primary_file_sha256:
                raise ReportValidationError(
                    f"Supplied primary_file_sha256 does not match {label}.",
                    code="REPORT_SHA256_MISMATCH",
                    status_code=422,
                )

    _validate_report_collection_bounds(request, included)
    return included


def _resolve_primary_identity(
    request: ReportExportRequest,
    included: list[str],
) -> tuple[str, str | None]:
    """Resolve safe primary filename and verified SHA-256 without fabricating unavailable digests."""
    filename = (
        "document"
        if (request.report_type in PDF_REPORT_TYPES or request.report_type in DOCX_REPORT_TYPES)
        else "image"
    )
    if "inspection" in included and request.inspection is not None:
        filename = request.inspection.file.filename
    elif "cleaning" in included and request.cleaning is not None:
        filename = request.cleaning.original_filename
    elif "provenance" in included and request.provenance is not None:
        filename = request.provenance.file.filename
    elif "forensics" in included and request.forensics is not None:
        filename = request.forensics.file.filename
    elif "comparison" in included and request.comparison is not None:
        filename = (
            f"{Path(request.comparison.file_a.file.filename).stem}_vs_"
            f"{Path(request.comparison.file_b.file.filename).stem}"
        )
    elif "pdf_inspection" in included and request.pdf_inspection is not None:
        filename = request.pdf_inspection.file.filename
    elif "pdf_cleaning" in included and request.pdf_cleaning is not None:
        filename = request.pdf_cleaning.original_filename
    elif "pdf_forensics" in included and request.pdf_forensics is not None:
        filename = request.pdf_forensics.file.filename
    elif "pdf_comparison" in included and request.pdf_comparison is not None:
        filename = (
            f"{Path(request.pdf_comparison.file_a.file.filename).stem}_vs_"
            f"{Path(request.pdf_comparison.file_b.file.filename).stem}"
        )
    elif "docx_inspection" in included and request.docx_inspection is not None:
        filename = request.docx_inspection.file.filename
    elif "docx_cleaning" in included and request.docx_cleaning is not None:
        filename = request.docx_cleaning.original_filename
    elif "docx_forensics" in included and request.docx_forensics is not None:
        filename = request.docx_forensics.file.filename
    elif "docx_comparison" in included and request.docx_comparison is not None:
        filename = (
            f"{Path(request.docx_comparison.file_a.file.filename).stem}_vs_"
            f"{Path(request.docx_comparison.file_b.file.filename).stem}"
        )

    sha256 = request.primary_file_sha256
    if not sha256:
        if "forensics" in included and request.forensics is not None:
            sha256 = request.forensics.integrity.sha256
        elif "provenance" in included and request.provenance is not None:
            sha256 = request.provenance.sha256
        elif "cleaning" in included and request.cleaning is not None:
            sha256 = request.cleaning.original_sha256
        elif "comparison" in included and request.comparison is not None:
            sha256 = request.comparison.file_a.sha256
        elif "pdf_inspection" in included and request.pdf_inspection is not None:
            sha256 = request.pdf_inspection.file.sha256
        elif "pdf_forensics" in included and request.pdf_forensics is not None:
            sha256 = request.pdf_forensics.file.sha256
        elif "pdf_cleaning" in included and request.pdf_cleaning is not None:
            sha256 = request.pdf_cleaning.original_sha256
        elif "pdf_comparison" in included and request.pdf_comparison is not None:
            sha256 = request.pdf_comparison.file_a.file.sha256
        elif "docx_inspection" in included and request.docx_inspection is not None:
            sha256 = request.docx_inspection.file.sha256
        elif "docx_forensics" in included and request.docx_forensics is not None:
            sha256 = request.docx_forensics.file.sha256
        elif "docx_cleaning" in included and request.docx_cleaning is not None:
            sha256 = request.docx_cleaning.original_sha256
        elif "docx_comparison" in included and request.docx_comparison is not None:
            sha256 = request.docx_comparison.file_a.file.sha256

    return sanitize_filename(filename), sha256


def build_report_filename(
    *,
    primary_filename: str,
    report_type: ReportType,
    report_format: ReportFormat,
) -> str:
    """Create a filesystem-safe download filename for the exported report."""
    stem = Path(sanitize_filename(primary_filename)).stem.strip() or "image"
    safe_stem = "".join(ch if (ch.isalnum() or ch in "._-") else "_" for ch in stem)[:64] or "image"
    return f"{safe_stem}_{report_type}_report.{report_format}"


def _collect_warnings_and_limitations(
    request: ReportExportRequest,
    included: list[str],
) -> tuple[list[str], list[str]]:
    warnings: list[str] = []
    limitations: list[str] = []

    def _add_unique(target: list[str], items: list[str], prefix: str = "") -> None:
        for item in items:
            formatted = f"{prefix}{item}" if prefix else item
            if formatted not in target:
                target.append(formatted)

    if "inspection" in included and request.inspection is not None:
        _add_unique(warnings, request.inspection.warnings, "[Inspector] ")
        _add_unique(warnings, request.inspection.unsupported_or_unreadable, "[Inspector] ")
    if "cleaning" in included and request.cleaning is not None:
        _add_unique(warnings, request.cleaning.warnings, "[Cleaner] ")
        _add_unique(limitations, request.cleaning.limitations)
    if "comparison" in included and request.comparison is not None:
        _add_unique(warnings, request.comparison.warnings, "[Compare] ")
    if "provenance" in included and request.provenance is not None:
        _add_unique(warnings, request.provenance.warnings, "[Provenance] ")
        _add_unique(limitations, request.provenance.limitations)
    if "forensics" in included and request.forensics is not None:
        _add_unique(warnings, request.forensics.warnings, "[Forensics] ")
        _add_unique(limitations, request.forensics.limitations)
    if "pdf_inspection" in included and request.pdf_inspection is not None:
        _add_unique(warnings, request.pdf_inspection.warnings, "[PDF Inspector] ")
        _add_unique(warnings, request.pdf_inspection.xmp.parse_warnings, "[PDF Inspector XMP] ")
        _add_unique(limitations, request.pdf_inspection.limitations)
    if "pdf_cleaning" in included and request.pdf_cleaning is not None:
        _add_unique(warnings, request.pdf_cleaning.warnings, "[PDF Cleaner] ")
        _add_unique(limitations, request.pdf_cleaning.limitations)
    if "pdf_comparison" in included and request.pdf_comparison is not None:
        _add_unique(warnings, request.pdf_comparison.warnings, "[PDF Compare] ")
        _add_unique(limitations, request.pdf_comparison.limitations)
    if "pdf_forensics" in included and request.pdf_forensics is not None:
        _add_unique(warnings, request.pdf_forensics.warnings, "[PDF Forensics] ")
        _add_unique(limitations, request.pdf_forensics.limitations)
    if "docx_inspection" in included and request.docx_inspection is not None:
        _add_unique(warnings, request.docx_inspection.warnings, "[DOCX Inspector] ")
        _add_unique(limitations, request.docx_inspection.limitations)
    if "docx_cleaning" in included and request.docx_cleaning is not None:
        _add_unique(warnings, request.docx_cleaning.warnings, "[DOCX Cleaner] ")
        _add_unique(limitations, request.docx_cleaning.limitations)
    if "docx_comparison" in included and request.docx_comparison is not None:
        _add_unique(warnings, request.docx_comparison.warnings, "[DOCX Compare] ")
        _add_unique(warnings, request.docx_comparison.file_a.warnings, "[DOCX Compare File A] ")
        _add_unique(warnings, request.docx_comparison.file_b.warnings, "[DOCX Compare File B] ")
        _add_unique(limitations, request.docx_comparison.limitations)
    if "docx_forensics" in included and request.docx_forensics is not None:
        _add_unique(warnings, request.docx_forensics.warnings, "[DOCX Forensics] ")
        _add_unique(limitations, request.docx_forensics.limitations)

    _add_unique(limitations, REPORT_EXPORT_LIMITATIONS)
    return warnings, limitations


# ---------------------------------------------------------------------------
# JSON Export Generator
# ---------------------------------------------------------------------------


def _generate_json_report(
    request: ReportExportRequest,
    *,
    included: list[str],
    primary_filename: str,
    primary_sha256: str | None,
    generated_at: str,
) -> bytes:
    warnings, limitations = _collect_warnings_and_limitations(request, included)
    scope_order = _scope_module_order(request.report_type)
    unexecuted = [m for m in scope_order if m not in included]

    bundle: dict[str, Any] = {
        "report_metadata": {
            "generator": "Metadata Cleaner Report Exporter",
            "generator_version": "0.1.0",
            "generated_at_utc": generated_at,
            "report_type": request.report_type,
            "included_modules": included,
            "unexecuted_modules": unexecuted,
            "primary_filename": primary_filename,
            "primary_file_sha256": primary_sha256,
            "warnings": warnings,
            "limitations": limitations,
        }
    }

    for module_name in included:
        model = getattr(request, module_name)
        if model is not None:
            bundle[module_name] = model.model_dump(mode="json")

    return json.dumps(bundle, indent=2, ensure_ascii=False).encode("utf-8")


# ---------------------------------------------------------------------------
# CSV Export Generator (7 columns + UTF-8 BOM + formula injection guard)
# ---------------------------------------------------------------------------

CSV_HEADERS = [
    "Section",
    "Category",
    "Field_Or_Tag",
    "Primary_Or_FileA",
    "Secondary_Or_FileB",
    "Status_Or_Classification",
    "Notes",
]


def _generate_csv_report(
    request: ReportExportRequest,
    *,
    included: list[str],
    primary_filename: str,
    primary_sha256: str | None,
    generated_at: str,
) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(CSV_HEADERS)

    def _row(
        section: str,
        category: str,
        field_name: str,
        val_a: Any = "",
        val_b: Any = "",
        status: Any = "",
        notes: Any = "",
    ) -> None:
        writer.writerow(
            [
                sanitize_csv_cell(section),
                sanitize_csv_cell(category),
                sanitize_csv_cell(field_name),
                sanitize_csv_cell(val_a),
                sanitize_csv_cell(val_b),
                sanitize_csv_cell(status),
                sanitize_csv_cell(notes),
            ]
        )

    _row("Report", "Metadata", "Generated_At_UTC", generated_at)
    _row("Report", "Metadata", "Report_Type", request.report_type)
    _row("Report", "Metadata", "Included_Modules", ", ".join(included))
    unexecuted = [m for m in _scope_module_order(request.report_type) if m not in included]
    _row("Report", "Metadata", "Unexecuted_Modules", ", ".join(unexecuted) or "None")
    _row("Report", "Metadata", "Primary_Filename", primary_filename)
    _row("Report", "Metadata", "Primary_File_SHA256", primary_sha256 or "Unavailable")

    if "inspection" in included and request.inspection is not None:
        insp = request.inspection
        _row("Inspection", "File", "Filename", insp.file.filename)
        _row("Inspection", "File", "Detected_Format", insp.file.detected_format, "", insp.status)
        _row("Inspection", "File", "MIME_Type", insp.file.mime_type)
        _row("Inspection", "File", "Size_Bytes", insp.file.size_bytes)
        _row(
            "Inspection",
            "File",
            "Dimensions",
            f"{insp.file.width}x{insp.file.height}" if insp.file.width and insp.file.height else "",
        )
        _row("Inspection", "Summary", "Total_Tags", insp.counts.total_tags)
        _row("Inspection", "Summary", "Categories_Present", ", ".join(insp.counts.categories_present))
        for tag in insp.raw_tags:
            _row("Inspection", f"Tag:{tag.group}", tag.qualified_name, tag.value)

    if "cleaning" in included and request.cleaning is not None:
        cln = request.cleaning
        _row("Cleaning", "Summary", "Cleaning_Status", cln.cleaning_status, "", cln.verification.status)
        _row("Cleaning", "Summary", "Filename", cln.original_filename, cln.cleaned_filename)
        _row("Cleaning", "Summary", "Size_Bytes", cln.original_size_bytes, cln.cleaned_size_bytes)
        _row("Cleaning", "Summary", "SHA256", cln.original_sha256, cln.cleaned_sha256)
        _row(
            "Cleaning",
            "ICC_Profile",
            cln.icc_profile_handling.requested_action,
            cln.icc_profile_handling.original_present,
            cln.icc_profile_handling.cleaned_present,
            cln.icc_profile_handling.status,
            cln.icc_profile_handling.note,
        )
        _row(
            "Cleaning",
            "Verification",
            "Identifying_Tags",
            cln.verification.original_identifying_tag_count,
            cln.verification.cleaned_identifying_tag_count,
            "verified" if cln.verification.verified else "unverified",
            f"Removed: {', '.join(cln.categories_removed) or 'None'}; Remaining: {', '.join(cln.categories_remaining) or 'None'}",
        )
        for tag_name in cln.verification.remaining_identifying_tags:
            _row("Cleaning", "Remaining_Identifying_Tag", tag_name, "", "", "remaining")
        for tag_name in cln.verification.technical_tags_retained:
            _row("Cleaning", "Retained_Technical_Tag", tag_name, "", "", "technical_retained")

    if "comparison" in included and request.comparison is not None:
        cmp_res = request.comparison
        _row("Comparison", "Overview", "Verdict", cmp_res.verdict)
        _row("Comparison", "Overview", "Binary_Equal", cmp_res.binary.binary_equal)
        _row("Comparison", "Overview", "SHA256", cmp_res.binary.file_a_sha256, cmp_res.binary.file_b_sha256, "match" if cmp_res.binary.sha256_match else "mismatch")
        _row("Comparison", "Overview", "Size_Bytes", cmp_res.binary.size_bytes_a, cmp_res.binary.size_bytes_b, f"delta {cmp_res.binary.size_delta_bytes}")
        _row(
            "Comparison",
            "Privacy",
            "Identifying_Tags",
            cmp_res.privacy.identifying_tags_a,
            cmp_res.privacy.identifying_tags_b,
            f"delta {cmp_res.privacy.identifying_tags_delta}",
            cmp_res.privacy.summary_note,
        )
        for prop in cmp_res.technical.properties:
            _row("Comparison", "Technical", prop.label, prop.value_a, prop.value_b, prop.status)
        for group_entries in (
            cmp_res.metadata_diff.removed,
            cmp_res.metadata_diff.added,
            cmp_res.metadata_diff.changed,
            cmp_res.metadata_diff.identical,
        ):
            for entry in group_entries:
                _row(
                    "Comparison",
                    f"TagDiff:{entry.group}",
                    f"{entry.qualified_name}#{entry.occurrence}" if entry.occurrence > 1 else entry.qualified_name,
                    entry.value_a,
                    entry.value_b,
                    f"{entry.change_type} ({entry.classification})",
                )

    if "provenance" in included and request.provenance is not None:
        prov = request.provenance
        _row("Provenance", "Overview", "Verification_Status", prov.verification_status, "", "", prov.verdict_summary)
        _row("Provenance", "Signature", "Claim_Signature", prov.signature.claim_signature_valid, "", prov.signature.status, f"Algorithm: {prov.signature.algorithm or 'N/A'}")
        _row("Provenance", "Signature", "Data_Hash_Valid", prov.signature.data_hash_valid)
        _row("Provenance", "Trust", "Trust_Status", prov.certificate_trust.trust_status, "", prov.certificate_trust.trust_mode, f"Revocation: {prov.certificate_trust.revocation_status}")
        _row("Provenance", "Trust", "Issuer_And_Subject", prov.certificate_trust.issuer, prov.certificate_trust.subject or prov.certificate_trust.common_name)
        if prov.manifest is not None:
            _row("Provenance", "Manifest", "Active_Manifest_ID", prov.manifest.active_manifest_id, "", f"{prov.manifest.manifest_count} manifests")
            _row("Provenance", "Manifest", "Claim_Generator", prov.manifest.claim_generator)
            _row("Provenance", "Manifest", "Creators", ", ".join(prov.manifest.creators))
            _row("Provenance", "AI_Assertions", "Has_AI_Declarations", prov.manifest.ai_assertions.has_ai_declarations, "", "", prov.manifest.ai_assertions.interpretation_note)
            for act in prov.manifest.actions:
                _row("Provenance", "Action", act.action, act.software_agent or "", act.when or "", act.digital_source_type or "", act.description or "")
            for ing in prov.manifest.ingredients:
                _row("Provenance", "Ingredient", ing.title or "Unnamed", ing.relationship or "", ing.format or "", ing.validation_status, ing.active_manifest_id or "")
        for sig in prov.supplementary_metadata_signals.signals:
            _row("Provenance", "Supplementary_ExifTool", sig.qualified_name, sig.value, "", sig.category, "Unsigned metadata")

    if "forensics" in included and request.forensics is not None:
        foren = request.forensics
        _row("Forensics", "Integrity", "Structural_Status", foren.integrity.structural_status, "", "complete" if foren.integrity.complete_container else "incomplete", foren.integrity.note)
        _row("Forensics", "Signature", "Magic_Bytes", foren.signature_analysis.magic_bytes_hex, foren.signature_analysis.detected_format, "ext_mismatch" if foren.signature_analysis.extension_mismatch else "ext_ok")
        if foren.structure.jpeg is not None:
            for seg in foren.structure.jpeg.segments:
                _row("Forensics", "JPEG_Segment", f"{seg.name} ({seg.marker})", f"offset {seg.offset}", f"{seg.length} bytes", seg.classification or "", seg.detail or "")
        if foren.structure.png is not None:
            for ch in foren.structure.png.chunks:
                _row("Forensics", "PNG_Chunk", ch.chunk_type, f"offset {ch.offset}", f"{ch.length} bytes", "crc_valid" if ch.crc_valid else "crc_failed", ch.detail or "")
        if foren.structure.container_summary is not None:
            cs = foren.structure.container_summary
            for k, v in cs.details.items():
                _row("Forensics", f"Container:{cs.container_type}", k, v)
            _row("Forensics", f"Container:{cs.container_type}", "Checks_Performed", cs.checks_performed)
            _row("Forensics", f"Container:{cs.container_type}", "Checks_Not_Performed", cs.checks_not_performed)
        for finding in foren.findings:
            _row(
                "Forensics",
                f"Finding:{finding.category}",
                finding.title,
                finding.evidence,
                f"offset {finding.byte_offset}" if finding.byte_offset is not None else "",
                f"{finding.severity} / {finding.certainty}",
                f"{finding.technical_explanation} Limitation: {finding.limitation_note}",
            )

    if "pdf_inspection" in included and request.pdf_inspection is not None:
        pinsp = request.pdf_inspection
        _row("PDF_Inspection", "File", "Filename", pinsp.file.filename)
        _row("PDF_Inspection", "File", "PDF_Version", pinsp.file.pdf_version or "Unknown", "", pinsp.status)
        _row("PDF_Inspection", "File", "MIME_Type", pinsp.file.mime_type)
        _row("PDF_Inspection", "File", "Size_Bytes", pinsp.file.size_bytes)
        _row("PDF_Inspection", "File", "Page_Count", pinsp.file.page_count, "", "exceeded_limit" if pinsp.file.page_count_exceeds_limit else "within_limit")
        _row("PDF_Inspection", "File", "Linearized", pinsp.file.is_linearized)
        _row("PDF_Inspection", "File", "SHA256", pinsp.file.sha256)
        _row("PDF_Inspection", "Engine", pinsp.engine.name, f"pikepdf {pinsp.engine.pikepdf_version}", f"ExifTool {pinsp.engine.exiftool_version or 'N/A'}", pinsp.engine.status)
        _row("PDF_Inspection", "Security", "Encrypted", pinsp.security.is_encrypted, f"Filter: {pinsp.security.encryption_filter or 'None'}", "password_required" if pinsp.security.password_required_to_open else "no_open_password")
        _row("PDF_Inspection", "Security", "Digital_Signatures", pinsp.security.has_digital_signatures, f"{pinsp.security.signature_count} field(s)", ", ".join(pinsp.security.signature_fields))
        for sig_entry in pinsp.security.signatures:
            _row(
                "PDF_Inspection",
                "Signature_Field",
                sig_entry.field_name,
                f"{sig_entry.filter_name or '—'} / {sig_entry.sub_filter or '—'}",
                f"ByteRange: {sig_entry.byte_range}",
                "covers_entire_file" if sig_entry.covers_entire_file else "partial_or_unknown_coverage",
                f"Trailing bytes: {sig_entry.trailing_bytes_outside_byterange if sig_entry.trailing_bytes_outside_byterange is not None else 'N/A'}",
            )
        _row("PDF_Inspection", "DocInfo", "Status", pinsp.doc_info.status, "", "", f"Title={pinsp.doc_info.title or ''}; Author={pinsp.doc_info.author or ''}; Producer={pinsp.doc_info.producer or ''}")
        _row("PDF_Inspection", "XMP", "Status", pinsp.xmp.status, f"{pinsp.xmp.packet_bytes} bytes", "truncated" if pinsp.xmp.truncated else "complete", f"Namespaces: {', '.join(pinsp.xmp.namespaces)}")
        _row("PDF_Inspection", "Embedded_Files", "Count", pinsp.embedded_files.count, "", pinsp.embedded_files.status, "truncated" if pinsp.embedded_files.truncated else "complete")
        for att in pinsp.embedded_files.files:
            _row("PDF_Inspection", "Attachment", att.filename, att.mime_type or "", att.size_bytes if att.size_bytes is not None else "", att.source, att.description or "")
        for stream_ref in pinsp.metadata_streams:
            _row("PDF_Inspection", "Metadata_Stream", stream_ref.object_ref, stream_ref.location, f"{stream_ref.byte_length} bytes", stream_ref.owner_type or "", stream_ref.subtype or "")
        _row("PDF_Inspection", "Summary", "Tag_Counts", pinsp.counts.total_tags, "", f"identifying={pinsp.counts.identifying_tags}; technical={pinsp.counts.technical_tags}", f"non_catalog_streams={pinsp.counts.non_catalog_metadata_streams}; piece_info={pinsp.counts.piece_info_count}")
        for tag in pinsp.raw_tags:
            _row("PDF_Inspection", f"Tag:{tag.group}", tag.qualified_name, tag.value, "", f"{tag.classification} ({tag.source})")

    if "pdf_cleaning" in included and request.pdf_cleaning is not None:
        pcln = request.pdf_cleaning
        _row("PDF_Cleaning", "Summary", "Cleaning_Status", pcln.cleaning_status, "", pcln.verification.status)
        _row("PDF_Cleaning", "Summary", "Filename", pcln.original_filename, pcln.cleaned_filename)
        _row("PDF_Cleaning", "Summary", "Size_Bytes", pcln.original_size_bytes, pcln.cleaned_size_bytes)
        _row("PDF_Cleaning", "Summary", "SHA256", pcln.original_sha256, pcln.cleaned_sha256)
        _row("PDF_Cleaning", "Summary", "Page_Count", pcln.verification.original_page_count, pcln.verification.cleaned_page_count, "preserved" if pcln.verification.page_count_preserved else "changed")
        _row(
            "PDF_Cleaning",
            "Verification",
            "Identifying_Tags",
            pcln.verification.original_identifying_tag_count,
            pcln.verification.cleaned_identifying_tag_count,
            "verified" if pcln.verification.verified else "unverified",
            f"non_incremental_verified={pcln.verification.non_incremental_verified}",
        )
        _row("PDF_Cleaning", "Verification", "Attachments", pcln.verification.original_attachment_count, pcln.verification.cleaned_attachment_count)
        _row("PDF_Cleaning", "Verification", "Non_Catalog_Metadata_Streams", pcln.verification.original_non_catalog_metadata_streams, pcln.verification.cleaned_non_catalog_metadata_streams)
        _row("PDF_Cleaning", "Verification", "PieceInfo_Count", pcln.verification.original_piece_info_count, pcln.verification.cleaned_piece_info_count)
        _row(
            "PDF_Cleaning",
            "Signature_Impact",
            "Had_Signatures",
            pcln.signature_impact.had_signatures,
            pcln.signature_impact.signature_count_before,
            "invalidated_or_stripped" if pcln.signature_impact.signatures_stripped_or_invalidated else "none_present",
            pcln.signature_impact.note,
        )
        _row(
            "PDF_Cleaning",
            "Options",
            "Applied_Modes",
            f"doc_info={pcln.options_applied.doc_info_cleared}; catalog_xmp={pcln.options_applied.catalog_xmp_cleared}; object_xmp={pcln.options_applied.object_xmp_streams_cleared}",
            f"piece_info={pcln.options_applied.piece_info_cleared}; remove_attachments={pcln.options_applied.embedded_files_removed}",
            "non_incremental" if pcln.options_applied.rebuilt_non_incremental else "incremental",
        )
        for tag_name in pcln.verification.remaining_identifying_tags:
            _row("PDF_Cleaning", "Remaining_Identifying_Tag", tag_name, "", "", "remaining")
        for chk in pcln.verification.unverified_checks:
            _row("PDF_Cleaning", "Unverified_Check", chk, "", "", "unverified")

    if "pdf_comparison" in included and request.pdf_comparison is not None:
        pcmp = request.pdf_comparison
        _row("PDF_Comparison", "Overview", "Verdict", pcmp.verdict, "", pcmp.status)
        _row("PDF_Comparison", "Overview", "Binary_Equal", pcmp.binary.binary_equal)
        _row("PDF_Comparison", "Overview", "SHA256", pcmp.binary.file_a_sha256, pcmp.binary.file_b_sha256, "match" if pcmp.binary.sha256_match else "mismatch")
        _row("PDF_Comparison", "Overview", "Size_Bytes", pcmp.binary.size_bytes_a, pcmp.binary.size_bytes_b, f"delta {pcmp.binary.size_delta_bytes}")
        _row("PDF_Comparison", "Overview", "Page_Count", pcmp.file_a.file.page_count, pcmp.file_b.file.page_count)
        _row("PDF_Comparison", "Overview", "Identifying_Tags", pcmp.file_a.counts.identifying_tags, pcmp.file_b.counts.identifying_tags, f"identifying_diff={pcmp.summary.identifying_differences_count}")
        _row("PDF_Comparison", "Overview", "Attachments", pcmp.file_a.attachment_count, pcmp.file_b.attachment_count)
        for prop in pcmp.document_properties:
            _row("PDF_Comparison", "Document_Property", prop.label, prop.value_a, prop.value_b, prop.status)
        for group_entries in (
            pcmp.metadata_diff.removed,
            pcmp.metadata_diff.added,
            pcmp.metadata_diff.changed,
            pcmp.metadata_diff.identical,
        ):
            for entry in group_entries:
                _row(
                    "PDF_Comparison",
                    f"TagDiff:{entry.group}",
                    f"{entry.qualified_name}#{entry.occurrence}" if entry.occurrence > 1 else entry.qualified_name,
                    entry.value_a,
                    entry.value_b,
                    f"{entry.change_type} ({entry.classification})",
                )

    if "pdf_forensics" in included and request.pdf_forensics is not None:
        pforen = request.pdf_forensics
        _row("PDF_Forensics", "Integrity", "Structural_Status", pforen.structural_status, "", pforen.status)
        _row("PDF_Forensics", "Signature", "Magic_And_EOF", pforen.signature_analysis.magic_bytes_hex, f"EOF={pforen.signature_analysis.eof_marker_count}; trailing={pforen.signature_analysis.trailing_bytes_after_last_eof}", f"header_offset={pforen.signature_analysis.header_offset}")
        _row("PDF_Forensics", "Topology", "XRef_And_Updates", f"xref_table={pforen.topology.has_xref_table}; xref_streams={pforen.topology.has_xref_streams}", f"object_streams={pforen.topology.has_object_streams}; incremental_updates={pforen.topology.incremental_update_count}", f"objects_scanned={pforen.topology.objects_scanned}")
        _row(
            "PDF_Forensics",
            "Indicators",
            "Security_And_Active_Keys",
            f"encrypted={pforen.indicators.is_encrypted}; signatures={pforen.indicators.has_signatures}; attachments={pforen.indicators.embedded_file_count}",
            f"js={pforen.indicators.has_javascript_keys}; open_action={pforen.indicators.has_open_action}; aa={pforen.indicators.has_additional_actions}; launch={pforen.indicators.has_launch_action}; uri={pforen.indicators.has_uri_action} ({pforen.indicators.uri_target_count})",
            f"piece_info={pforen.indicators.piece_info_objects}; metadata_streams={len(pforen.indicators.metadata_streams)}",
        )
        for finding in pforen.findings:
            _row(
                "PDF_Forensics",
                f"Finding:{finding.category}",
                finding.title,
                finding.evidence,
                f"offset {finding.byte_offset}" if finding.byte_offset is not None else "",
                f"{finding.severity} / {finding.certainty}",
                f"{finding.technical_explanation} Limitation: {finding.limitation_note}",
            )

    if "docx_inspection" in included and request.docx_inspection is not None:
        dinsp = request.docx_inspection
        _row("DOCX_Inspection", "File", "Filename", dinsp.file.filename)
        _row("DOCX_Inspection", "File", "MIME_Type", dinsp.file.mime_type, "", dinsp.status)
        _row("DOCX_Inspection", "File", "Size_And_ZIP", dinsp.file.size_bytes, dinsp.file.total_uncompressed_bytes, f"entries={dinsp.file.entry_count}", dinsp.file.main_part_path)
        _row("DOCX_Inspection", "File", "Main_Content_Type", dinsp.file.main_content_type)
        _row("DOCX_Inspection", "File", "SHA256", dinsp.file.sha256)
        _row("DOCX_Inspection", "Engine", dinsp.engine.name, f"Python {dinsp.engine.python_version}", f"defusedxml {dinsp.engine.defusedxml_version}", dinsp.engine.status)
        _row("DOCX_Inspection", "Security", "Digital_Signatures", dinsp.security.has_digital_signatures, f"{dinsp.security.signature_count} part(s)", ", ".join(dinsp.security.signature_parts))
        _row("DOCX_Inspection", "Security", "Macros_And_Protection", dinsp.security.has_macros_or_activex, ", ".join(dinsp.security.doc_protection_flags) or "None")
        _row("DOCX_Inspection", "CoreProperties", "Summary", dinsp.core_properties.status, dinsp.core_properties.title or "", dinsp.core_properties.creator or "", f"lastModifiedBy={dinsp.core_properties.last_modified_by or ''}; revision={dinsp.core_properties.revision or ''}")
        _row("DOCX_Inspection", "AppProperties", "Summary", dinsp.app_properties.status, dinsp.app_properties.application or "", dinsp.app_properties.company or "", f"manager={dinsp.app_properties.manager or ''}; template={dinsp.app_properties.template or ''}; pages={dinsp.app_properties.pages}")
        _row("DOCX_Inspection", "CustomProperties", "Count", dinsp.custom_properties.count, "", dinsp.custom_properties.status, "truncated" if dinsp.custom_properties.truncated else "complete")
        for cprop in dinsp.custom_properties.properties:
            _row("DOCX_Inspection", "CustomProperty", cprop.name, cprop.value, "", cprop.value_type or "", cprop.fmtid or "")
        _row(
            "DOCX_Inspection",
            "Collaboration",
            "Comments_And_Revisions",
            f"comments={dinsp.collaboration.comment_count} ({', '.join(dinsp.collaboration.comment_authors) or 'none'})",
            f"tracked_changes={dinsp.collaboration.tracked_change_count} ({', '.join(dinsp.collaboration.tracked_change_authors) or 'none'})",
            f"rsids={dinsp.collaboration.rsid_count}; people={dinsp.collaboration.has_people_part}; docVars={dinsp.collaboration.doc_var_count}",
            f"rsid_root={dinsp.collaboration.rsid_root or ''}",
        )
        for res in dinsp.embedded_resources:
            _row("DOCX_Inspection", f"Embedded:{res.category}", res.part_path, res.size_bytes, "", res.content_type or "")
        for rel in dinsp.external_relationships:
            _row("DOCX_Inspection", "External_Relationship", rel.source_part, rel.target, rel.rel_id or "", "unc_or_local" if rel.is_unc_or_local_path else "external", rel.rel_type)
        _row("DOCX_Inspection", "Summary", "Tag_Counts", dinsp.counts.total_tags, "", f"identifying={dinsp.counts.identifying_tags}; technical={dinsp.counts.technical_tags}", f"custom_xml={dinsp.counts.custom_xml_parts}; embedded={dinsp.counts.embedded_objects}; external_rels={dinsp.counts.external_relationships}")
        for tag in dinsp.raw_tags:
            _row("DOCX_Inspection", f"Tag:{tag.group}", tag.qualified_name, tag.value, "", f"{tag.classification} ({tag.source})")

    if "docx_cleaning" in included and request.docx_cleaning is not None:
        dcln = request.docx_cleaning
        _row("DOCX_Cleaning", "Summary", "Cleaning_Status", dcln.cleaning_status, "", dcln.verification.status)
        _row("DOCX_Cleaning", "Summary", "Filename", dcln.original_filename, dcln.cleaned_filename)
        _row("DOCX_Cleaning", "Summary", "Size_Bytes", dcln.original_size_bytes, dcln.cleaned_size_bytes)
        _row("DOCX_Cleaning", "Summary", "SHA256", dcln.original_sha256, dcln.cleaned_sha256)
        _row(
            "DOCX_Cleaning",
            "Verification",
            "Document_Text_Preserved",
            dcln.verification.main_text_preserved,
            dcln.verification.original_text_sha256 or "",
            "verified" if dcln.verification.verified else "unverified",
            f"cleaned_text_sha256={dcln.verification.cleaned_text_sha256 or ''}",
        )
        _row("DOCX_Cleaning", "Verification", "Identifying_Tags", dcln.verification.original_identifying_tag_count, dcln.verification.cleaned_identifying_tag_count)
        _row("DOCX_Cleaning", "Verification", "Custom_XML_Parts", dcln.verification.original_custom_xml_count, dcln.verification.cleaned_custom_xml_count)
        _row("DOCX_Cleaning", "Verification", "Embedded_Objects", dcln.verification.original_embedding_count, dcln.verification.cleaned_embedding_count)
        _row(
            "DOCX_Cleaning",
            "Signature_Impact",
            "Had_Signatures",
            dcln.signature_impact.had_signatures,
            dcln.signature_impact.signature_count_before,
            "invalidated_or_stripped" if dcln.signature_impact.signatures_stripped_or_invalidated else "none_present",
            dcln.signature_impact.note,
        )
        _row(
            "DOCX_Cleaning",
            "Options",
            "Applied_Modes",
            f"core={dcln.options_applied.core_properties_cleared}; app={dcln.options_applied.app_properties_cleared}; custom={dcln.options_applied.custom_properties_removed}; thumb={dcln.options_applied.thumbnail_removed}; rsids={dcln.options_applied.rsids_stripped}",
            f"custom_xml={dcln.options_applied.custom_xml_removed}; comments={dcln.options_applied.comments_removed}; anonymize_revisions={dcln.options_applied.revision_metadata_anonymized}; embeddings={dcln.options_applied.embeddings_removed}",
            "rebuilt_package" if dcln.options_applied.rebuilt_package else "unchanged",
        )
        for tag_name in dcln.verification.remaining_identifying_tags:
            _row("DOCX_Cleaning", "Remaining_Identifying_Tag", tag_name, "", "", "remaining")
        for chk in dcln.verification.unverified_checks:
            _row("DOCX_Cleaning", "Unverified_Check", chk, "", "", "unverified")

    if "docx_comparison" in included and request.docx_comparison is not None:
        dcmp = request.docx_comparison
        _row("DOCX_Comparison", "Overview", "Verdict", dcmp.verdict, "", dcmp.status, dcmp.content_comparison.equality_distinction_note)
        _row("DOCX_Comparison", "Overview", "Binary_Equal", dcmp.binary.binary_equal)
        _row("DOCX_Comparison", "Overview", "Text_Content_Equal", dcmp.content_comparison.text_content_equal, dcmp.content_comparison.document_text_digest_a or "", "metadata_equal=" + ("true" if dcmp.content_comparison.metadata_equal else "false"), f"digest_b={dcmp.content_comparison.document_text_digest_b or ''}")
        _row("DOCX_Comparison", "Overview", "SHA256", dcmp.binary.file_a_sha256, dcmp.binary.file_b_sha256, "match" if dcmp.binary.sha256_match else "mismatch")
        _row("DOCX_Comparison", "Overview", "Size_Bytes", dcmp.binary.size_bytes_a, dcmp.binary.size_bytes_b, f"delta {dcmp.binary.size_delta_bytes}")
        _row("DOCX_Comparison", "Overview", "ZIP_Entries", dcmp.file_a.file.entry_count, dcmp.file_b.file.entry_count)
        _row("DOCX_Comparison", "Overview", "Identifying_Tags", dcmp.file_a.counts.identifying_tags, dcmp.file_b.counts.identifying_tags, f"identifying_diff={dcmp.summary.identifying_differences_count}")
        _row("DOCX_Comparison", "Overview", "CustomXML_And_Embedded", f"customXml={dcmp.file_a.custom_xml_count}; embedded={dcmp.file_a.embedded_object_count}", f"customXml={dcmp.file_b.custom_xml_count}; embedded={dcmp.file_b.embedded_object_count}")
        for prop in dcmp.document_properties:
            _row("DOCX_Comparison", "Document_Property", prop.label, prop.value_a, prop.value_b, prop.status)
        for group_entries in (
            dcmp.metadata_diff.removed,
            dcmp.metadata_diff.added,
            dcmp.metadata_diff.changed,
            dcmp.metadata_diff.identical,
        ):
            for entry in group_entries:
                _row(
                    "DOCX_Comparison",
                    f"TagDiff:{entry.group}",
                    f"{entry.qualified_name}#{entry.occurrence}" if entry.occurrence > 1 else entry.qualified_name,
                    entry.value_a,
                    entry.value_b,
                    f"{entry.change_type} ({entry.classification})",
                )

    if "docx_forensics" in included and request.docx_forensics is not None:
        dforen = request.docx_forensics
        _row("DOCX_Forensics", "Integrity", "Structural_Status", dforen.structural_status, "", dforen.status)
        _row("DOCX_Forensics", "ZIP_Structure", "Container_Bounds", dforen.zip_structure.magic_bytes_hex, f"entries={dforen.zip_structure.entry_count}; max_ratio={dforen.zip_structure.max_entry_ratio:.2f}", f"ext_match={dforen.zip_structure.extension_matches}; crc_errors={len(dforen.zip_structure.crc_errors)}", f"leading={dforen.zip_structure.leading_bytes_before_zip}; trailing={dforen.zip_structure.trailing_bytes_after_eocd}")
        _row("DOCX_Forensics", "OPC_Topology", "Package_Parts", f"content_types={dforen.opc_topology.has_content_types}; root_rels={dforen.opc_topology.has_root_rels}; main={dforen.opc_topology.main_part_path or ''}", f"orphans={len(dforen.opc_topology.orphan_parts)}; missing_targets={len(dforen.opc_topology.missing_relationship_targets)}", f"signatures={len(dforen.opc_topology.signature_parts)}; custom_xml={dforen.opc_topology.custom_xml_parts}")
        _row(
            "DOCX_Forensics",
            "Indicators",
            "Active_Content_And_Collaboration",
            f"macros={dforen.indicators.has_macros_or_vba}; activex={dforen.indicators.has_activex}; remote_template={dforen.indicators.has_remote_template}; dde_fields={dforen.indicators.has_dde_or_external_fields}",
            f"external_rels={dforen.indicators.has_external_relationships} ({len(dforen.indicators.external_relationship_targets)}); unc={dforen.indicators.has_unc_external_targets}; embedded={dforen.indicators.embedded_object_count}",
            f"comments={dforen.indicators.comment_count}; tracked_changes={dforen.indicators.tracked_change_count}; rsids={dforen.indicators.rsid_count}; signatures={dforen.indicators.has_signatures}",
        )
        for finding in dforen.findings:
            _row(
                "DOCX_Forensics",
                f"Finding:{finding.category}",
                finding.title,
                finding.evidence,
                finding.part_path or "",
                f"{finding.severity} / {finding.certainty}",
                f"{finding.technical_explanation} Limitation: {finding.limitation_note}",
            )

    warnings, limitations = _collect_warnings_and_limitations(request, included)
    for w in warnings:
        _row("Warnings", "Warning", "Notice", w)
    for lim in limitations:
        _row("Limitations", "Scope", "Limitation", lim)

    return ("\ufeff" + buffer.getvalue()).encode("utf-8")


# ---------------------------------------------------------------------------
# PDF Export Generator (ReportLab archival layout + XML escaping + page numbers)
# ---------------------------------------------------------------------------


class _NumberedCanvas(canvas.Canvas):
    """Two-pass canvas adding consistent 'Page X of Y' footers without external templates."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._saved_page_states: list[dict[str, Any]] = []

    def showPage(self) -> None:
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self) -> None:
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._draw_page_footer(num_pages)
            super().showPage()
        super().save()

    def _draw_page_footer(self, page_count: int) -> None:
        self.saveState()
        self.setStrokeColor(colors.HexColor("#cbd2dd"))
        self.setLineWidth(0.5)
        self.line(0.6 * inch, 0.55 * inch, LETTER[0] - 0.6 * inch, 0.55 * inch)
        self.setFont("Helvetica", 8)
        self.setFillColor(colors.HexColor("#64748b"))
        self.drawString(0.6 * inch, 0.38 * inch, "Metadata Cleaner Forensic & Metadata Report")
        self.drawRightString(
            LETTER[0] - 0.6 * inch,
            0.38 * inch,
            f"Page {self._pageNumber} of {page_count}",
        )
        self.restoreState()


def _generate_pdf_report(
    request: ReportExportRequest,
    *,
    included: list[str],
    primary_filename: str,
    primary_sha256: str | None,
    generated_at: str,
) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=LETTER,
        leftMargin=0.6 * inch,
        rightMargin=0.6 * inch,
        topMargin=0.6 * inch,
        bottomMargin=0.75 * inch,
        title=f"Metadata Cleaner Report - {primary_filename}",
        author="Metadata Cleaner",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "MrlTitle",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=15,
        leading=19,
        textColor=colors.HexColor("#0f172a"),
        spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        "MrlSubtitle",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9,
        leading=12,
        textColor=colors.HexColor("#475569"),
        spaceAfter=10,
    )
    h2_style = ParagraphStyle(
        "MrlH2",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=11,
        leading=14,
        textColor=colors.HexColor("#1e3a8a"),
        spaceBefore=12,
        spaceAfter=5,
    )
    body_style = ParagraphStyle(
        "MrlBody",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=11.5,
        textColor=colors.HexColor("#1e293b"),
    )
    cell_style = ParagraphStyle(
        "MrlCell",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=7.8,
        leading=10,
        textColor=colors.HexColor("#0f172a"),
    )
    mono_cell_style = ParagraphStyle(
        "MrlMonoCell",
        parent=cell_style,
        fontName="Courier",
        fontSize=7.4,
        leading=9.6,
    )
    note_style = ParagraphStyle(
        "MrlNote",
        parent=styles["Normal"],
        fontName="Helvetica-Oblique",
        fontSize=8,
        leading=10.5,
        textColor=colors.HexColor("#475569"),
        spaceAfter=6,
    )

    usable_width = LETTER[0] - 1.2 * inch

    def _p(text: Any, *, mono: bool = False, max_chars: int = PDF_MAX_CELL_CHARS) -> Paragraph:
        return Paragraph(
            _pdf_escape(text, max_chars=max_chars),
            mono_cell_style if mono else cell_style,
        )

    def _make_table(
        rows: list[list[Any]],
        *,
        col_widths: list[float],
        repeat_header: bool = True,
    ) -> Table:
        table = Table(
            rows,
            colWidths=col_widths,
            repeatRows=1 if repeat_header else 0,
        )
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f1f3f7")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, 0), 8),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd2dd")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        return table

    report_type_label = REPORT_TYPE_DISPLAY_LABELS.get(
        request.report_type, request.report_type.title()
    )
    scope_order = _scope_module_order(request.report_type)
    story: list[Any] = [
        Paragraph("Metadata Cleaner Technical Analysis Report", title_style),
        Paragraph(
            _pdf_escape(
                f"Report Type: {report_type_label} | Generated (UTC): {generated_at}"
            ),
            subtitle_style,
        ),
    ]

    overview_rows = [
        [Paragraph("<b>Field</b>", cell_style), Paragraph("<b>Value</b>", cell_style)],
        [_p("Primary File"), _p(primary_filename, mono=True)],
        [_p("SHA-256 Digest"), _p(primary_sha256 or "Not computed for this module", mono=True)],
        [
            _p("Included Modules"),
            _p(", ".join(MODULE_DISPLAY_LABELS.get(m, m.title()) for m in included)),
        ],
        [
            _p("Unexecuted Modules"),
            _p(
                ", ".join(
                    MODULE_DISPLAY_LABELS.get(m, m.title())
                    for m in scope_order
                    if m not in included
                )
                or "None"
            ),
        ],
    ]
    story.append(_make_table(overview_rows, col_widths=[1.8 * inch, usable_width - 1.8 * inch]))
    story.append(Spacer(1, 8))

    # 1. Inspection Section
    if "inspection" in included and request.inspection is not None:
        insp = request.inspection
        story.append(Paragraph("1. Metadata Inspection", h2_style))
        summary_rows = [
            [Paragraph("<b>Property</b>", cell_style), Paragraph("<b>Extracted Value</b>", cell_style)],
            [_p("Format & MIME"), _p(f"{insp.file.detected_format} ({insp.file.mime_type})")],
            [
                _p("Dimensions & Size"),
                _p(
                    (f"{insp.file.width}x{insp.file.height}" if insp.file.width and insp.file.height else "Unavailable")
                    + f" | {insp.file.size_bytes} bytes"
                ),
            ],
            [_p("ExifTool Engine"), _p(f"{insp.engine.name} {insp.engine.version} ({insp.engine.status})")],
            [_p("Total Tags / Groups"), _p(f"{insp.counts.total_tags} tags across {insp.counts.group_count} groups")],
            [_p("Categories Present"), _p(", ".join(insp.counts.categories_present) or "None")],
        ]
        story.append(_make_table(summary_rows, col_widths=[1.8 * inch, usable_width - 1.8 * inch]))
        story.append(Spacer(1, 6))

        if insp.raw_tags:
            tag_rows = [
                [
                    Paragraph("<b>Group</b>", cell_style),
                    Paragraph("<b>Tag Name</b>", cell_style),
                    Paragraph("<b>Value</b>", cell_style),
                ]
            ]
            for tag in insp.raw_tags[:PDF_MAX_RAW_TAGS]:
                tag_rows.append(
                    [_p(tag.group, mono=True), _p(tag.name, mono=True), _p(tag.value, mono=True)]
                )
            story.append(
                _make_table(
                    tag_rows,
                    col_widths=[1.2 * inch, 2.0 * inch, usable_width - 3.2 * inch],
                )
            )
            if len(insp.raw_tags) > PDF_MAX_RAW_TAGS:
                story.append(
                    Paragraph(
                        f"Note: Showing first {PDF_MAX_RAW_TAGS} of {len(insp.raw_tags)} extracted tags. Export JSON or CSV for all tags.",
                        note_style,
                    )
                )

    # 2. Cleaning Section
    if "cleaning" in included and request.cleaning is not None:
        cln = request.cleaning
        story.append(Paragraph("2. Metadata Cleaning & Post-Clean Verification", h2_style))
        clean_rows = [
            [Paragraph("<b>Metric</b>", cell_style), Paragraph("<b>Original</b>", cell_style), Paragraph("<b>Cleaned Output</b>", cell_style)],
            [_p("Filename"), _p(cln.original_filename, mono=True), _p(cln.cleaned_filename, mono=True)],
            [_p("Size (Bytes)"), _p(cln.original_size_bytes, mono=True), _p(cln.cleaned_size_bytes, mono=True)],
            [_p("SHA-256"), _p(cln.original_sha256, mono=True), _p(cln.cleaned_sha256, mono=True)],
            [_p("Dimensions"), _p(cln.verification.original_dimensions), _p(cln.verification.cleaned_dimensions)],
            [_p("Total / Identifying Tags"), _p(f"{cln.verification.original_total_tags} / {cln.verification.original_identifying_tag_count}"), _p(f"{cln.verification.cleaned_total_tags} / {cln.verification.cleaned_identifying_tag_count}")],
            [_p("Cleaning & Verification"), _p(cln.cleaning_status), _p(cln.verification.status)],
            [_p("ICC Profile Policy"), _p(cln.icc_profile_handling.requested_action), _p(f"{cln.icc_profile_handling.status}: {cln.icc_profile_handling.note}")],
            [_p("Categories Removed / Remaining"), _p(", ".join(cln.categories_removed) or "None"), _p(", ".join(cln.categories_remaining) or "None")],
        ]
        story.append(
            _make_table(
                clean_rows,
                col_widths=[1.6 * inch, (usable_width - 1.6 * inch) / 2, (usable_width - 1.6 * inch) / 2],
            )
        )

    # 3. Comparison Section
    if "comparison" in included and request.comparison is not None:
        cmp_res = request.comparison
        story.append(Paragraph("3. File Comparison", h2_style))
        cmp_rows = [
            [Paragraph("<b>Property</b>", cell_style), Paragraph("<b>File A</b>", cell_style), Paragraph("<b>File B</b>", cell_style)],
            [_p("Filename"), _p(cmp_res.file_a.file.filename, mono=True), _p(cmp_res.file_b.file.filename, mono=True)],
            [_p("SHA-256"), _p(cmp_res.binary.file_a_sha256, mono=True), _p(cmp_res.binary.file_b_sha256, mono=True)],
            [_p("Verdict & Binary Equal"), _p(cmp_res.verdict), _p(f"Binary Equal: {'Yes' if cmp_res.binary.binary_equal else 'No'}")],
            [_p("Identifying Tags (Delta)"), _p(cmp_res.privacy.identifying_tags_a), _p(f"{cmp_res.privacy.identifying_tags_b} (delta {cmp_res.privacy.identifying_tags_delta})")],
            [_p("Tag Diff Summary"), _p(f"Removed: {cmp_res.summary.removed_count}, Added: {cmp_res.summary.added_count}"), _p(f"Changed: {cmp_res.summary.changed_count}, Identical: {cmp_res.summary.identical_count}")],
        ]
        story.append(
            _make_table(
                cmp_rows,
                col_widths=[1.6 * inch, (usable_width - 1.6 * inch) / 2, (usable_width - 1.6 * inch) / 2],
            )
        )
        diff_entries = (
            cmp_res.metadata_diff.removed
            + cmp_res.metadata_diff.added
            + cmp_res.metadata_diff.changed
        )
        if diff_entries:
            story.append(Spacer(1, 6))
            diff_rows = [
                [
                    Paragraph("<b>Change</b>", cell_style),
                    Paragraph("<b>Tag</b>", cell_style),
                    Paragraph("<b>File A</b>", cell_style),
                    Paragraph("<b>File B</b>", cell_style),
                ]
            ]
            for entry in diff_entries[:PDF_MAX_DIFF_ROWS]:
                diff_rows.append(
                    [
                        _p(f"{entry.change_type} ({entry.classification})"),
                        _p(entry.qualified_name, mono=True),
                        _p(entry.value_a, mono=True),
                        _p(entry.value_b, mono=True),
                    ]
                )
            story.append(
                _make_table(
                    diff_rows,
                    col_widths=[1.3 * inch, 1.8 * inch, (usable_width - 3.1 * inch) / 2, (usable_width - 3.1 * inch) / 2],
                )
            )
            if len(diff_entries) > PDF_MAX_DIFF_ROWS:
                story.append(
                    Paragraph(
                        f"Note: Showing first {PDF_MAX_DIFF_ROWS} of {len(diff_entries)} tag differences. Export JSON or CSV for complete diffs.",
                        note_style,
                    )
                )

    # 4. Provenance Section
    if "provenance" in included and request.provenance is not None:
        prov = request.provenance
        story.append(Paragraph("4. C2PA Provenance Verification", h2_style))
        prov_rows = [
            [Paragraph("<b>Field</b>", cell_style), Paragraph("<b>Verification Result</b>", cell_style)],
            [_p("Verification Status"), _p(f"{prov.verification_status} — {prov.verdict_summary}")],
            [_p("Signature Integrity"), _p(f"Status: {prov.signature.status} | Claim Valid: {prov.signature.claim_signature_valid} | Asset Hash Valid: {prov.signature.data_hash_valid} | Alg: {prov.signature.algorithm or 'N/A'}")],
            [_p("Certificate Trust"), _p(f"Trust: {prov.certificate_trust.trust_status} ({prov.certificate_trust.trust_mode}) | Revocation: {prov.certificate_trust.revocation_status}")],
            [_p("Issuer / Common Name"), _p(f"{prov.certificate_trust.issuer or '—'} / {prov.certificate_trust.common_name or prov.certificate_trust.subject or '—'}")],
        ]
        if prov.manifest is not None:
            prov_rows.extend(
                [
                    [_p("Active Manifest / Generator"), _p(f"{prov.manifest.active_manifest_id or '—'} | {prov.manifest.claim_generator or '—'}")],
                    [_p("Creators"), _p(", ".join(prov.manifest.creators) or "None declared")],
                    [_p("AI Assertions"), _p(f"Declared: {'Yes' if prov.manifest.ai_assertions.has_ai_declarations else 'No'} — {prov.manifest.ai_assertions.interpretation_note}")],
                    [_p("Ingredients"), _p(f"{len(prov.manifest.ingredients)} recorded")],
                ]
            )
        story.append(_make_table(prov_rows, col_widths=[1.8 * inch, usable_width - 1.8 * inch]))

        if prov.manifest and prov.manifest.actions:
            story.append(Spacer(1, 6))
            act_rows = [
                [
                    Paragraph("<b>Action</b>", cell_style),
                    Paragraph("<b>Software Agent</b>", cell_style),
                    Paragraph("<b>Timestamp</b>", cell_style),
                    Paragraph("<b>Source Type</b>", cell_style),
                ]
            ]
            for act in prov.manifest.actions[:PDF_MAX_ACTIONS]:
                act_rows.append(
                    [
                        _p(act.action, mono=True),
                        _p(act.software_agent),
                        _p(act.when, mono=True),
                        _p(act.digital_source_type),
                    ]
                )
            story.append(_make_table(act_rows, col_widths=[1.4 * inch, 1.8 * inch, 1.5 * inch, usable_width - 4.7 * inch]))

    # 5. Forensics Section
    if "forensics" in included and request.forensics is not None:
        foren = request.forensics
        story.append(Paragraph("5. Digital Forensics & Container Integrity", h2_style))
        foren_rows = [
            [Paragraph("<b>Check</b>", cell_style), Paragraph("<b>Observed Output</b>", cell_style)],
            [_p("Structural Status"), _p(f"{foren.integrity.structural_status} (Complete: {'Yes' if foren.integrity.complete_container else 'No'}, Truncated: {'Yes' if foren.integrity.truncated else 'No'})")],
            [_p("Signature & Mismatches"), _p(f"Magic Bytes: {foren.signature_analysis.magic_bytes_hex} -> {foren.signature_analysis.detected_format} | Ext Mismatch: {'Yes' if foren.signature_analysis.extension_mismatch else 'No'} | MIME Mismatch: {'Yes' if foren.signature_analysis.mime_mismatch else 'No'}")],
            [_p("Findings Breakdown"), _p(f"Confirmed Structural Errors: {foren.counts.confirmed_structural_errors} | Inconsistencies: {foren.counts.inconsistency_indicators} | Observations: {foren.counts.informational_observations}")],
        ]
        story.append(_make_table(foren_rows, col_widths=[1.8 * inch, usable_width - 1.8 * inch]))

        if foren.findings:
            story.append(Spacer(1, 6))
            finding_rows = [
                [
                    Paragraph("<b>Severity / Certainty</b>", cell_style),
                    Paragraph("<b>Finding</b>", cell_style),
                    Paragraph("<b>Evidence & Explanation</b>", cell_style),
                ]
            ]
            for f in foren.findings[:PDF_MAX_FINDINGS]:
                offset_note = f" (offset {f.byte_offset})" if f.byte_offset is not None else ""
                finding_rows.append(
                    [
                        _p(f"{f.severity.upper()} / {f.certainty}"),
                        _p(f.title + offset_note),
                        _p(f"{f.evidence} — {f.technical_explanation}"),
                    ]
                )
            story.append(_make_table(finding_rows, col_widths=[1.6 * inch, 1.9 * inch, usable_width - 3.5 * inch]))
            if len(foren.findings) > PDF_MAX_FINDINGS:
                story.append(
                    Paragraph(
                        f"Note: Showing first {PDF_MAX_FINDINGS} of {len(foren.findings)} findings.",
                        note_style,
                    )
                )

        if foren.structure.jpeg is not None and foren.structure.jpeg.segments:
            story.append(Spacer(1, 6))
            seg_rows = [
                [
                    Paragraph("<b>Marker</b>", cell_style),
                    Paragraph("<b>Offset</b>", cell_style),
                    Paragraph("<b>Length</b>", cell_style),
                    Paragraph("<b>Classification / Detail</b>", cell_style),
                ]
            ]
            for seg in foren.structure.jpeg.segments[:PDF_MAX_CONTAINER_ROWS]:
                seg_rows.append(
                    [
                        _p(f"{seg.name} ({seg.marker})", mono=True),
                        _p(seg.offset, mono=True),
                        _p(f"{seg.length} B", mono=True),
                        _p(f"{seg.classification or ''} {seg.detail or ''}".strip()),
                    ]
                )
            story.append(_make_table(seg_rows, col_widths=[1.5 * inch, 0.9 * inch, 0.9 * inch, usable_width - 3.3 * inch]))
            if len(foren.structure.jpeg.segments) > PDF_MAX_CONTAINER_ROWS:
                story.append(
                    Paragraph(
                        f"Note: Showing first {PDF_MAX_CONTAINER_ROWS} of {len(foren.structure.jpeg.segments)} JPEG segments.",
                        note_style,
                    )
                )

        if foren.structure.png is not None and foren.structure.png.chunks:
            story.append(Spacer(1, 6))
            chk_rows = [
                [
                    Paragraph("<b>Chunk</b>", cell_style),
                    Paragraph("<b>Offset</b>", cell_style),
                    Paragraph("<b>Length</b>", cell_style),
                    Paragraph("<b>CRC32 Status / Detail</b>", cell_style),
                ]
            ]
            for ch in foren.structure.png.chunks[:PDF_MAX_CONTAINER_ROWS]:
                crc_label = "CRC Valid" if ch.crc_valid else f"CRC Failed ({ch.expected_crc} vs {ch.actual_crc})"
                chk_rows.append(
                    [
                        _p(ch.chunk_type, mono=True),
                        _p(ch.offset, mono=True),
                        _p(f"{ch.length} B", mono=True),
                        _p(f"{crc_label} {ch.detail or ''}".strip()),
                    ]
                )
            story.append(_make_table(chk_rows, col_widths=[1.1 * inch, 0.9 * inch, 0.9 * inch, usable_width - 2.9 * inch]))
            if len(foren.structure.png.chunks) > PDF_MAX_CONTAINER_ROWS:
                story.append(
                    Paragraph(
                        f"Note: Showing first {PDF_MAX_CONTAINER_ROWS} of {len(foren.structure.png.chunks)} PNG chunks.",
                        note_style,
                    )
                )

        if foren.structure.container_summary is not None:
            cs = foren.structure.container_summary
            story.append(Spacer(1, 6))
            cs_rows = [
                [Paragraph("<b>Container Field</b>", cell_style), Paragraph("<b>Observed Value</b>", cell_style)]
            ]
            for k, v in cs.details.items():
                cs_rows.append([_p(f"{cs.container_type}: {k}"), _p(v, mono=True)])
            cs_rows.append([_p("Checks Performed"), _p("; ".join(cs.checks_performed))])
            cs_rows.append([_p("Checks Not Performed"), _p("; ".join(cs.checks_not_performed))])
            story.append(_make_table(cs_rows, col_widths=[1.8 * inch, usable_width - 1.8 * inch]))

    # PDF Section 1: PDF Inspection
    if "pdf_inspection" in included and request.pdf_inspection is not None:
        pinsp = request.pdf_inspection
        story.append(Paragraph("1. PDF Metadata Inspection", h2_style))
        pinsp_rows = [
            [Paragraph("<b>Property</b>", cell_style), Paragraph("<b>Extracted Value</b>", cell_style)],
            [_p("PDF Version & Linearized"), _p(f"PDF {pinsp.file.pdf_version or 'Unknown'} | Linearized: {'Yes' if pinsp.file.is_linearized else 'No' if pinsp.file.is_linearized is False else 'Unknown'}")],
            [_p("Pages & File Size"), _p(f"{pinsp.file.page_count if pinsp.file.page_count is not None else 'Unavailable'} pages | {pinsp.file.size_bytes} bytes" + (" (exceeds page scan limit)" if pinsp.file.page_count_exceeds_limit else ""))],
            [_p("Inspection Engine"), _p(f"{pinsp.engine.name} (pikepdf {pinsp.engine.pikepdf_version}" + (f", ExifTool {pinsp.engine.exiftool_version})" if pinsp.engine.exiftool_version else ")") + f" | Status: {pinsp.status}")],
            [_p("Encryption & Access"), _p(f"Encrypted: {'Yes' if pinsp.security.is_encrypted else 'No'} | Filter: {pinsp.security.encryption_filter or 'None'} | Open Password Required: {'Yes' if pinsp.security.password_required_to_open else 'No'}")],
            [_p("Digital Signatures"), _p(f"{pinsp.security.signature_count} signature field(s)" + (f" ({', '.join(pinsp.security.signature_fields)})" if pinsp.security.signature_fields else ""))],
            [_p("Document Info (/Info)"), _p(f"Status: {pinsp.doc_info.status} | Title: {pinsp.doc_info.title or '—'} | Author: {pinsp.doc_info.author or '—'} | Creator: {pinsp.doc_info.creator or '—'} | Producer: {pinsp.doc_info.producer or '—'}")],
            [_p("Catalog XMP"), _p(f"Status: {pinsp.xmp.status} | Bytes: {pinsp.xmp.packet_bytes}{' (truncated)' if pinsp.xmp.truncated else ''} | Namespaces: {len(pinsp.xmp.namespaces)}")],
            [_p("Embedded Attachments & Streams"), _p(f"Attachments: {pinsp.embedded_files.count} ({pinsp.embedded_files.status}) | Metadata Streams: {len(pinsp.metadata_streams)} ({pinsp.counts.non_catalog_metadata_streams} non-catalog) | PieceInfo: {pinsp.counts.piece_info_count}")],
            [_p("Tag Counts"), _p(f"Total: {pinsp.counts.total_tags} (Identifying: {pinsp.counts.identifying_tags}, Technical: {pinsp.counts.technical_tags}) | Objects Scanned: {pinsp.counts.objects_scanned}")],
        ]
        story.append(_make_table(pinsp_rows, col_widths=[1.8 * inch, usable_width - 1.8 * inch]))

        if pinsp.embedded_files.files:
            story.append(Spacer(1, 6))
            att_rows = [
                [
                    Paragraph("<b>Attachment</b>", cell_style),
                    Paragraph("<b>Source</b>", cell_style),
                    Paragraph("<b>MIME / Size</b>", cell_style),
                ]
            ]
            for att in pinsp.embedded_files.files[:PDF_MAX_CONTAINER_ROWS]:
                att_rows.append(
                    [
                        _p(att.filename, mono=True),
                        _p(att.source, mono=True),
                        _p(f"{att.mime_type or 'unknown'} | {att.size_bytes if att.size_bytes is not None else '—'} B"),
                    ]
                )
            story.append(_make_table(att_rows, col_widths=[2.3 * inch, 1.7 * inch, usable_width - 4.0 * inch]))

        if pinsp.raw_tags:
            story.append(Spacer(1, 6))
            ptag_rows = [
                [
                    Paragraph("<b>Group</b>", cell_style),
                    Paragraph("<b>Tag Name</b>", cell_style),
                    Paragraph("<b>Class</b>", cell_style),
                    Paragraph("<b>Value</b>", cell_style),
                ]
            ]
            for tag in pinsp.raw_tags[:PDF_MAX_RAW_TAGS]:
                ptag_rows.append(
                    [
                        _p(tag.group, mono=True),
                        _p(tag.name, mono=True),
                        _p(tag.classification),
                        _p(tag.value, mono=True),
                    ]
                )
            story.append(
                _make_table(
                    ptag_rows,
                    col_widths=[1.2 * inch, 1.8 * inch, 0.9 * inch, usable_width - 3.9 * inch],
                )
            )
            if len(pinsp.raw_tags) > PDF_MAX_RAW_TAGS or pinsp.counts.raw_tags_truncated:
                story.append(
                    Paragraph(
                        f"Note: Showing first {min(len(pinsp.raw_tags), PDF_MAX_RAW_TAGS)} extracted PDF tags. Export JSON or CSV for complete details.",
                        note_style,
                    )
                )

    # PDF Section 2: PDF Cleaning
    if "pdf_cleaning" in included and request.pdf_cleaning is not None:
        pcln = request.pdf_cleaning
        story.append(Paragraph("2. PDF Metadata Cleaning & Post-Clean Verification", h2_style))
        pcln_rows = [
            [Paragraph("<b>Metric</b>", cell_style), Paragraph("<b>Original PDF</b>", cell_style), Paragraph("<b>Cleaned PDF</b>", cell_style)],
            [_p("Filename"), _p(pcln.original_filename, mono=True), _p(pcln.cleaned_filename, mono=True)],
            [_p("Size (Bytes)"), _p(pcln.original_size_bytes, mono=True), _p(pcln.cleaned_size_bytes, mono=True)],
            [_p("SHA-256"), _p(pcln.original_sha256, mono=True), _p(pcln.cleaned_sha256, mono=True)],
            [_p("Page Count"), _p(pcln.verification.original_page_count), _p(f"{pcln.verification.cleaned_page_count} ({'Preserved' if pcln.verification.page_count_preserved else 'Changed'})")],
            [_p("Identifying Tags"), _p(pcln.verification.original_identifying_tag_count), _p(pcln.verification.cleaned_identifying_tag_count)],
            [_p("Embedded Attachments"), _p(pcln.verification.original_attachment_count), _p(pcln.verification.cleaned_attachment_count)],
            [_p("Non-Catalog Metadata Streams"), _p(pcln.verification.original_non_catalog_metadata_streams), _p(pcln.verification.cleaned_non_catalog_metadata_streams)],
            [_p("PieceInfo Dictionaries"), _p(pcln.verification.original_piece_info_count), _p(pcln.verification.cleaned_piece_info_count)],
            [_p("Cleaning & Verification"), _p(pcln.cleaning_status), _p(f"{pcln.verification.status} (Non-incremental: {'Yes' if pcln.verification.non_incremental_verified else 'No'})")],
            [_p("Options Applied"), _p(f"Info={pcln.options_applied.doc_info_cleared}, Catalog XMP={pcln.options_applied.catalog_xmp_cleared}, Object XMP={pcln.options_applied.object_xmp_streams_cleared}"), _p(f"PieceInfo={pcln.options_applied.piece_info_cleared}, Remove Attachments={pcln.options_applied.embedded_files_removed}")],
            [_p("Signature Impact"), _p(f"Before: {pcln.signature_impact.signature_count_before} ({'Present' if pcln.signature_impact.had_signatures else 'None'})"), _p(f"Invalidated/Stripped: {'Yes' if pcln.signature_impact.signatures_stripped_or_invalidated else 'No'} — {pcln.signature_impact.note}")],
        ]
        story.append(
            _make_table(
                pcln_rows,
                col_widths=[1.7 * inch, (usable_width - 1.7 * inch) / 2, (usable_width - 1.7 * inch) / 2],
            )
        )
        if pcln.verification.remaining_identifying_tags or pcln.verification.unverified_checks:
            story.append(Spacer(1, 4))
            if pcln.verification.remaining_identifying_tags:
                story.append(
                    Paragraph(
                        _pdf_escape(f"Remaining Identifying Tags: {', '.join(pcln.verification.remaining_identifying_tags)}"),
                        note_style,
                    )
                )
            if pcln.verification.unverified_checks:
                story.append(
                    Paragraph(
                        _pdf_escape(f"Unverified Checks: {', '.join(pcln.verification.unverified_checks)}"),
                        note_style,
                    )
                )

    # PDF Section 3: PDF Comparison
    if "pdf_comparison" in included and request.pdf_comparison is not None:
        pcmp = request.pdf_comparison
        story.append(Paragraph("3. PDF Side-by-Side Comparison", h2_style))
        pcmp_rows = [
            [Paragraph("<b>Property</b>", cell_style), Paragraph("<b>PDF File A</b>", cell_style), Paragraph("<b>PDF File B</b>", cell_style)],
            [_p("Filename"), _p(pcmp.file_a.file.filename, mono=True), _p(pcmp.file_b.file.filename, mono=True)],
            [_p("SHA-256"), _p(pcmp.binary.file_a_sha256, mono=True), _p(pcmp.binary.file_b_sha256, mono=True)],
            [_p("Verdict & Binary Equal"), _p(pcmp.verdict), _p(f"Binary Equal: {'Yes' if pcmp.binary.binary_equal else 'No'}")],
            [_p("Pages & Encryption"), _p(f"{pcmp.file_a.file.page_count} pages | Encrypted: {'Yes' if pcmp.file_a.security.is_encrypted else 'No'}"), _p(f"{pcmp.file_b.file.page_count} pages | Encrypted: {'Yes' if pcmp.file_b.security.is_encrypted else 'No'}")],
            [_p("Identifying Tags / Attachments"), _p(f"{pcmp.file_a.counts.identifying_tags} tags | {pcmp.file_a.attachment_count} attachments"), _p(f"{pcmp.file_b.counts.identifying_tags} tags | {pcmp.file_b.attachment_count} attachments")],
            [_p("Tag Diff Summary"), _p(f"Removed: {pcmp.summary.removed_count}, Added: {pcmp.summary.added_count}"), _p(f"Changed: {pcmp.summary.changed_count}, Identical: {pcmp.summary.identical_count}")],
        ]
        story.append(
            _make_table(
                pcmp_rows,
                col_widths=[1.7 * inch, (usable_width - 1.7 * inch) / 2, (usable_width - 1.7 * inch) / 2],
            )
        )
        pdiff_entries = (
            pcmp.metadata_diff.removed
            + pcmp.metadata_diff.added
            + pcmp.metadata_diff.changed
        )
        if pdiff_entries:
            story.append(Spacer(1, 6))
            pdiff_rows = [
                [
                    Paragraph("<b>Change</b>", cell_style),
                    Paragraph("<b>Tag</b>", cell_style),
                    Paragraph("<b>PDF File A</b>", cell_style),
                    Paragraph("<b>PDF File B</b>", cell_style),
                ]
            ]
            for entry in pdiff_entries[:PDF_MAX_DIFF_ROWS]:
                pdiff_rows.append(
                    [
                        _p(f"{entry.change_type} ({entry.classification})"),
                        _p(entry.qualified_name, mono=True),
                        _p(entry.value_a, mono=True),
                        _p(entry.value_b, mono=True),
                    ]
                )
            story.append(
                _make_table(
                    pdiff_rows,
                    col_widths=[1.3 * inch, 1.8 * inch, (usable_width - 3.1 * inch) / 2, (usable_width - 3.1 * inch) / 2],
                )
            )
            if len(pdiff_entries) > PDF_MAX_DIFF_ROWS:
                story.append(
                    Paragraph(
                        f"Note: Showing first {PDF_MAX_DIFF_ROWS} of {len(pdiff_entries)} PDF tag differences. Export JSON or CSV for complete diffs.",
                        note_style,
                    )
                )

    # PDF Section 4: PDF Forensics
    if "pdf_forensics" in included and request.pdf_forensics is not None:
        pforen = request.pdf_forensics
        story.append(Paragraph("4. PDF Structural Forensics & Security Indicators", h2_style))
        pforen_rows = [
            [Paragraph("<b>Check</b>", cell_style), Paragraph("<b>Observed Output</b>", cell_style)],
            [_p("Structural Status"), _p(f"{pforen.structural_status} (Status: {pforen.status}) | PDF {pforen.signature_analysis.header_version or 'Unknown'}")],
            [_p("Header, EOF & StartXref"), _p(f"Magic: {pforen.signature_analysis.magic_bytes_hex} (offset {pforen.signature_analysis.header_offset}) | %%EOF Count: {pforen.signature_analysis.eof_marker_count} | Trailing Bytes: {pforen.signature_analysis.trailing_bytes_after_last_eof}")],
            [_p("Object & XRef Topology"), _p(f"XRef Table: {'Yes' if pforen.topology.has_xref_table else 'No'} | XRef Streams: {'Yes' if pforen.topology.has_xref_streams else 'No'} | Object Streams: {'Yes' if pforen.topology.has_object_streams else 'No'} | Incremental Updates: {pforen.topology.incremental_update_count} | Scanned Objects: {pforen.topology.objects_scanned}")],
            [_p("Security & Active Indicators"), _p(f"Encrypted: {'Yes' if pforen.indicators.is_encrypted else 'No'} | Signatures: {len(pforen.indicators.signatures)} | Attachments: {pforen.indicators.embedded_file_count} | JS Keys: {'Yes' if pforen.indicators.has_javascript_keys else 'No'} | OpenAction: {'Yes' if pforen.indicators.has_open_action else 'No'} | AA: {'Yes' if pforen.indicators.has_additional_actions else 'No'} | Launch: {'Yes' if pforen.indicators.has_launch_action else 'No'} | URI Actions: {pforen.indicators.uri_target_count}")],
            [_p("Findings Breakdown"), _p(f"Confirmed Structural Errors: {pforen.counts.confirmed_structural_errors} | Inconsistencies: {pforen.counts.inconsistency_indicators} | Observations: {pforen.counts.informational_observations}")],
        ]
        story.append(_make_table(pforen_rows, col_widths=[1.8 * inch, usable_width - 1.8 * inch]))

        if pforen.findings:
            story.append(Spacer(1, 6))
            pfinding_rows = [
                [
                    Paragraph("<b>Severity / Certainty</b>", cell_style),
                    Paragraph("<b>Finding</b>", cell_style),
                    Paragraph("<b>Evidence & Explanation</b>", cell_style),
                ]
            ]
            for f in pforen.findings[:PDF_MAX_FINDINGS]:
                offset_note = f" (offset {f.byte_offset})" if f.byte_offset is not None else ""
                pfinding_rows.append(
                    [
                        _p(f"{f.severity.upper()} / {f.certainty}"),
                        _p(f.title + offset_note),
                        _p(f"{f.evidence} — {f.technical_explanation}"),
                    ]
                )
            story.append(_make_table(pfinding_rows, col_widths=[1.6 * inch, 1.9 * inch, usable_width - 3.5 * inch]))
            if len(pforen.findings) > PDF_MAX_FINDINGS:
                story.append(
                    Paragraph(
                        f"Note: Showing first {PDF_MAX_FINDINGS} of {len(pforen.findings)} PDF findings.",
                        note_style,
                    )
                )

    # DOCX Section 1: DOCX Inspection
    if "docx_inspection" in included and request.docx_inspection is not None:
        dinsp = request.docx_inspection
        story.append(Paragraph("1. DOCX Metadata Inspection", h2_style))
        dinsp_rows = [
            [Paragraph("<b>Property</b>", cell_style), Paragraph("<b>Extracted Value</b>", cell_style)],
            [_p("Package & Main Part"), _p(f"{dinsp.file.entry_count} ZIP entries | {dinsp.file.size_bytes} B compressed / {dinsp.file.total_uncompressed_bytes} B uncompressed | {dinsp.file.main_part_path}")],
            [_p("Inspection Engine"), _p(f"{dinsp.engine.name} (Python {dinsp.engine.python_version}, defusedxml {dinsp.engine.defusedxml_version}) | Status: {dinsp.status}")],
            [_p("Digital Signatures & Protection"), _p(f"Signatures: {dinsp.security.signature_count} part(s) | Macros/ActiveX: {'Yes' if dinsp.security.has_macros_or_activex else 'No'} | Protection: {', '.join(dinsp.security.doc_protection_flags) or 'None'}")],
            [_p("Core Properties (core.xml)"), _p(f"Status: {dinsp.core_properties.status} | Title: {dinsp.core_properties.title or '—'} | Creator: {dinsp.core_properties.creator or '—'} | LastModifiedBy: {dinsp.core_properties.last_modified_by or '—'} | Revision: {dinsp.core_properties.revision or '—'}")],
            [_p("App Properties (app.xml)"), _p(f"Status: {dinsp.app_properties.status} | App: {dinsp.app_properties.application or '—'} | Company: {dinsp.app_properties.company or '—'} | Manager: {dinsp.app_properties.manager or '—'} | Template: {dinsp.app_properties.template or '—'}")],
            [_p("Custom & Collaboration"), _p(f"Custom Props: {dinsp.custom_properties.count} ({dinsp.custom_properties.status}) | Comments: {dinsp.collaboration.comment_count} | Tracked Changes: {dinsp.collaboration.tracked_change_count} | RSIDs: {dinsp.collaboration.rsid_count} | docVars: {dinsp.collaboration.doc_var_count}")],
            [_p("Auxiliary & External Links"), _p(f"CustomXML: {dinsp.counts.custom_xml_parts} | Embedded Objects: {dinsp.counts.embedded_objects} | External Relationships: {dinsp.counts.external_relationships}")],
            [_p("Tag Counts"), _p(f"Total: {dinsp.counts.total_tags} (Identifying: {dinsp.counts.identifying_tags}, Technical: {dinsp.counts.technical_tags})")],
        ]
        story.append(_make_table(dinsp_rows, col_widths=[1.8 * inch, usable_width - 1.8 * inch]))

        if dinsp.embedded_resources:
            story.append(Spacer(1, 6))
            dres_rows = [
                [
                    Paragraph("<b>Package Part</b>", cell_style),
                    Paragraph("<b>Category</b>", cell_style),
                    Paragraph("<b>Content Type / Size</b>", cell_style),
                ]
            ]
            for res in dinsp.embedded_resources[:PDF_MAX_CONTAINER_ROWS]:
                dres_rows.append(
                    [
                        _p(res.part_path, mono=True),
                        _p(res.category, mono=True),
                        _p(f"{res.content_type or 'unknown'} | {res.size_bytes} B"),
                    ]
                )
            story.append(_make_table(dres_rows, col_widths=[2.3 * inch, 1.3 * inch, usable_width - 3.6 * inch]))

        if dinsp.raw_tags:
            story.append(Spacer(1, 6))
            dtag_rows = [
                [
                    Paragraph("<b>Group</b>", cell_style),
                    Paragraph("<b>Tag Name</b>", cell_style),
                    Paragraph("<b>Class</b>", cell_style),
                    Paragraph("<b>Value</b>", cell_style),
                ]
            ]
            for tag in dinsp.raw_tags[:PDF_MAX_RAW_TAGS]:
                dtag_rows.append(
                    [
                        _p(tag.group, mono=True),
                        _p(tag.name, mono=True),
                        _p(tag.classification),
                        _p(tag.value, mono=True),
                    ]
                )
            story.append(
                _make_table(
                    dtag_rows,
                    col_widths=[1.2 * inch, 1.8 * inch, 0.9 * inch, usable_width - 3.9 * inch],
                )
            )
            if len(dinsp.raw_tags) > PDF_MAX_RAW_TAGS or dinsp.counts.raw_tags_truncated:
                story.append(
                    Paragraph(
                        f"Note: Showing first {min(len(dinsp.raw_tags), PDF_MAX_RAW_TAGS)} extracted DOCX tags. Export JSON or CSV for complete details.",
                        note_style,
                    )
                )

    # DOCX Section 2: DOCX Cleaning
    if "docx_cleaning" in included and request.docx_cleaning is not None:
        dcln = request.docx_cleaning
        story.append(Paragraph("2. DOCX Metadata Cleaning & Post-Clean Verification", h2_style))
        dcln_rows = [
            [Paragraph("<b>Metric</b>", cell_style), Paragraph("<b>Original DOCX</b>", cell_style), Paragraph("<b>Cleaned DOCX</b>", cell_style)],
            [_p("Filename"), _p(dcln.original_filename, mono=True), _p(dcln.cleaned_filename, mono=True)],
            [_p("Size (Bytes)"), _p(dcln.original_size_bytes, mono=True), _p(dcln.cleaned_size_bytes, mono=True)],
            [_p("SHA-256"), _p(dcln.original_sha256, mono=True), _p(dcln.cleaned_sha256, mono=True)],
            [_p("Document Text Preservation"), _p(dcln.verification.original_text_sha256 or "—", mono=True), _p(f"{'Preserved' if dcln.verification.main_text_preserved else 'Mismatch'} ({dcln.verification.cleaned_text_sha256 or '—'})", mono=True)],
            [_p("Identifying Tags"), _p(dcln.verification.original_identifying_tag_count), _p(dcln.verification.cleaned_identifying_tag_count)],
            [_p("Custom XML Parts"), _p(dcln.verification.original_custom_xml_count), _p(dcln.verification.cleaned_custom_xml_count)],
            [_p("Embedded Objects"), _p(dcln.verification.original_embedding_count), _p(dcln.verification.cleaned_embedding_count)],
            [_p("Cleaning & Verification"), _p(dcln.cleaning_status), _p(f"{dcln.verification.status} (Rebuilt: {'Yes' if dcln.options_applied.rebuilt_package else 'No'})")],
            [_p("Options Applied"), _p(f"Core={dcln.options_applied.core_properties_cleared}, App={dcln.options_applied.app_properties_cleared}, Custom={dcln.options_applied.custom_properties_removed}, Thumb={dcln.options_applied.thumbnail_removed}, RSIDs={dcln.options_applied.rsids_stripped}"), _p(f"CustomXML={dcln.options_applied.custom_xml_removed}, Comments={dcln.options_applied.comments_removed}, RevAnon={dcln.options_applied.revision_metadata_anonymized}, Embeddings={dcln.options_applied.embeddings_removed}")],
            [_p("Signature Impact"), _p(f"Before: {dcln.signature_impact.signature_count_before} ({'Present' if dcln.signature_impact.had_signatures else 'None'})"), _p(f"Invalidated/Stripped: {'Yes' if dcln.signature_impact.signatures_stripped_or_invalidated else 'No'} — {dcln.signature_impact.note}")],
        ]
        story.append(
            _make_table(
                dcln_rows,
                col_widths=[1.7 * inch, (usable_width - 1.7 * inch) / 2, (usable_width - 1.7 * inch) / 2],
            )
        )
        if dcln.verification.remaining_identifying_tags or dcln.verification.unverified_checks:
            story.append(Spacer(1, 4))
            if dcln.verification.remaining_identifying_tags:
                story.append(
                    Paragraph(
                        _pdf_escape(f"Remaining Identifying Tags: {', '.join(dcln.verification.remaining_identifying_tags)}"),
                        note_style,
                    )
                )
            if dcln.verification.unverified_checks:
                story.append(
                    Paragraph(
                        _pdf_escape(f"Unverified Checks: {', '.join(dcln.verification.unverified_checks)}"),
                        note_style,
                    )
                )

    # DOCX Section 3: DOCX Comparison
    if "docx_comparison" in included and request.docx_comparison is not None:
        dcmp = request.docx_comparison
        story.append(Paragraph("3. DOCX Side-by-Side Comparison", h2_style))
        dcmp_rows = [
            [Paragraph("<b>Property</b>", cell_style), Paragraph("<b>DOCX File A</b>", cell_style), Paragraph("<b>DOCX File B</b>", cell_style)],
            [_p("Filename"), _p(dcmp.file_a.file.filename, mono=True), _p(dcmp.file_b.file.filename, mono=True)],
            [_p("SHA-256"), _p(dcmp.binary.file_a_sha256, mono=True), _p(dcmp.binary.file_b_sha256, mono=True)],
            [_p("Text Digest (SHA-256)"), _p(dcmp.content_comparison.document_text_digest_a or "Unavailable", mono=True), _p(dcmp.content_comparison.document_text_digest_b or "Unavailable", mono=True)],
            [_p("Verdict & Equality"), _p(dcmp.verdict), _p(f"Binary Equal: {'Yes' if dcmp.binary.binary_equal else 'No'} | Text Equal: {dcmp.content_comparison.text_content_equal} | Metadata Equal: {dcmp.content_comparison.metadata_equal}")],
            [_p("ZIP Entries & CustomXML"), _p(f"{dcmp.file_a.file.entry_count} entries | CustomXML: {dcmp.file_a.custom_xml_count} | Embedded: {dcmp.file_a.embedded_object_count}"), _p(f"{dcmp.file_b.file.entry_count} entries | CustomXML: {dcmp.file_b.custom_xml_count} | Embedded: {dcmp.file_b.embedded_object_count}")],
            [_p("Identifying Tags & Diff Summary"), _p(f"A={dcmp.file_a.counts.identifying_tags}, B={dcmp.file_b.counts.identifying_tags} ({dcmp.summary.identifying_differences_count} identifying diff)"), _p(f"Removed: {dcmp.summary.removed_count}, Added: {dcmp.summary.added_count}, Changed: {dcmp.summary.changed_count}, Identical: {dcmp.summary.identical_count}")],
        ]
        story.append(
            _make_table(
                dcmp_rows,
                col_widths=[1.7 * inch, (usable_width - 1.7 * inch) / 2, (usable_width - 1.7 * inch) / 2],
            )
        )
        story.append(Spacer(1, 4))
        story.append(Paragraph(_pdf_escape(dcmp.content_comparison.equality_distinction_note, max_chars=500), note_style))
        ddiff_entries = (
            dcmp.metadata_diff.removed
            + dcmp.metadata_diff.added
            + dcmp.metadata_diff.changed
        )
        if ddiff_entries:
            story.append(Spacer(1, 4))
            ddiff_rows = [
                [
                    Paragraph("<b>Change</b>", cell_style),
                    Paragraph("<b>Tag</b>", cell_style),
                    Paragraph("<b>DOCX File A</b>", cell_style),
                    Paragraph("<b>DOCX File B</b>", cell_style),
                ]
            ]
            for entry in ddiff_entries[:PDF_MAX_DIFF_ROWS]:
                tag_label = (
                    f"{entry.qualified_name} (#{entry.occurrence})"
                    if entry.occurrence > 1
                    else entry.qualified_name
                )
                ddiff_rows.append(
                    [
                        _p(f"{entry.change_type} ({entry.classification})"),
                        _p(tag_label, mono=True),
                        _p(entry.value_a, mono=True),
                        _p(entry.value_b, mono=True),
                    ]
                )
            story.append(
                _make_table(
                    ddiff_rows,
                    col_widths=[1.3 * inch, 1.8 * inch, (usable_width - 3.1 * inch) / 2, (usable_width - 3.1 * inch) / 2],
                )
            )
            if len(ddiff_entries) > PDF_MAX_DIFF_ROWS:
                story.append(
                    Paragraph(
                        f"Note: Showing first {PDF_MAX_DIFF_ROWS} of {len(ddiff_entries)} DOCX tag differences. Export JSON or CSV for complete diffs.",
                        note_style,
                    )
                )

    # DOCX Section 4: DOCX Forensics
    if "docx_forensics" in included and request.docx_forensics is not None:
        dforen = request.docx_forensics
        story.append(Paragraph("4. DOCX Structural Forensics & Security Indicators", h2_style))
        dforen_rows = [
            [Paragraph("<b>Check</b>", cell_style), Paragraph("<b>Observed Output</b>", cell_style)],
            [_p("Structural Status"), _p(f"{dforen.structural_status} (Status: {dforen.status})")],
            [_p("ZIP Container & Bounds"), _p(f"Magic: {dforen.zip_structure.magic_bytes_hex} | Entries: {dforen.zip_structure.entry_count} | Max Ratio: {dforen.zip_structure.max_entry_ratio:.2f} | Leading/Trailing: {dforen.zip_structure.leading_bytes_before_zip}/{dforen.zip_structure.trailing_bytes_after_eocd} B | CRC Errors: {len(dforen.zip_structure.crc_errors)}")],
            [_p("OPC Topology"), _p(f"ContentTypes={dforen.opc_topology.has_content_types}, RootRels={dforen.opc_topology.has_root_rels}, Main={dforen.opc_topology.main_part_path or '—'} | Orphans: {len(dforen.opc_topology.orphan_parts)}, Missing Targets: {len(dforen.opc_topology.missing_relationship_targets)}")],
            [_p("Active & Collaboration Indicators"), _p(f"VBA/Macros={dforen.indicators.has_macros_or_vba}, ActiveX={dforen.indicators.has_activex}, RemoteTemplate={dforen.indicators.has_remote_template}, DDE/Fields={dforen.indicators.has_dde_or_external_fields}, UNC={dforen.indicators.has_unc_external_targets} | Comments={dforen.indicators.comment_count}, Revisions={dforen.indicators.tracked_change_count}, RSIDs={dforen.indicators.rsid_count}, Signatures={dforen.indicators.has_signatures}")],
            [_p("Findings Breakdown"), _p(f"Confirmed Structural Errors: {dforen.counts.confirmed_structural_errors} | Inconsistencies: {dforen.counts.inconsistency_indicators} | Observations: {dforen.counts.informational_observations}")],
        ]
        story.append(_make_table(dforen_rows, col_widths=[1.8 * inch, usable_width - 1.8 * inch]))

        if dforen.findings:
            story.append(Spacer(1, 6))
            dfinding_rows = [
                [
                    Paragraph("<b>Severity / Certainty</b>", cell_style),
                    Paragraph("<b>Finding</b>", cell_style),
                    Paragraph("<b>Evidence & Explanation</b>", cell_style),
                ]
            ]
            for f in dforen.findings[:PDF_MAX_FINDINGS]:
                part_note = f" ({f.part_path})" if f.part_path else ""
                dfinding_rows.append(
                    [
                        _p(f"{f.severity.upper()} / {f.certainty}"),
                        _p(f.title + part_note),
                        _p(f"{f.evidence} — {f.technical_explanation}"),
                    ]
                )
            story.append(_make_table(dfinding_rows, col_widths=[1.6 * inch, 1.9 * inch, usable_width - 3.5 * inch]))
            if len(dforen.findings) > PDF_MAX_FINDINGS:
                story.append(
                    Paragraph(
                        f"Note: Showing first {PDF_MAX_FINDINGS} of {len(dforen.findings)} DOCX findings.",
                        note_style,
                    )
                )

    # 6. Warnings & Limitations
    warnings, limitations = _collect_warnings_and_limitations(request, included)
    story.append(Paragraph("Warnings & Scope Limitations", h2_style))
    if warnings:
        for w in warnings:
            story.append(Paragraph(f"• Warning: {_pdf_escape(w, max_chars=500)}", body_style))
        story.append(Spacer(1, 4))
    for lim in limitations:
        story.append(Paragraph(f"• {_pdf_escape(lim, max_chars=500)}", body_style))

    doc.build(story, canvasmaker=_NumberedCanvas)
    return buf.getvalue()


def generate_report(request: ReportExportRequest) -> GeneratedReport:
    """Validate report payload consistency and build PDF, JSON, or CSV output in memory."""
    included = validate_and_resolve_modules(request)
    primary_filename, primary_sha256 = _resolve_primary_identity(request, included)
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    export_filename = build_report_filename(
        primary_filename=primary_filename,
        report_type=request.report_type,
        report_format=request.format,
    )

    if request.format == "pdf":
        content = _generate_pdf_report(
            request,
            included=included,
            primary_filename=primary_filename,
            primary_sha256=primary_sha256,
            generated_at=generated_at,
        )
    elif request.format == "csv":
        content = _generate_csv_report(
            request,
            included=included,
            primary_filename=primary_filename,
            primary_sha256=primary_sha256,
            generated_at=generated_at,
        )
    else:
        content = _generate_json_report(
            request,
            included=included,
            primary_filename=primary_filename,
            primary_sha256=primary_sha256,
            generated_at=generated_at,
        )

    return GeneratedReport(
        content=content,
        media_type=FORMAT_MEDIA_TYPES[request.format],
        filename=export_filename,
    )
