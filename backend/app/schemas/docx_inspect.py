"""Structured Pydantic response models for Microsoft Word (.docx) metadata inspection."""

from typing import Any, Literal

from pydantic import BaseModel, Field

DocxInspectionEngineName = Literal["zipfile+defusedxml"]
DocxMetadataClassification = Literal["identifying", "technical"]
DocxCategoryStatus = Literal[
    "found",
    "not_present",
    "parse_error",
    "truncated",
]


class DocxEngineInfo(BaseModel):
    """Extraction engine details for DOCX OPC/XML inspection."""

    name: DocxInspectionEngineName = "zipfile+defusedxml"
    python_version: str
    defusedxml_version: str
    status: Literal["ok", "partial_warnings"] = "ok"


class DocxFileInfo(BaseModel):
    """Validated DOCX file descriptors and ZIP/OPC container traits."""

    filename: str
    declared_extension: str | None = None
    mime_type: Literal[
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    ] = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    size_bytes: int = Field(ge=0)
    sha256: str = Field(min_length=64, max_length=64)
    entry_count: int = Field(ge=0)
    total_uncompressed_bytes: int = Field(ge=0)
    main_part_path: str
    main_content_type: str


class DocxCorePropertiesSummary(BaseModel):
    """Normalized OPC Core Properties extracted from docProps/core.xml."""

    status: DocxCategoryStatus
    title: str | None = None
    subject: str | None = None
    creator: str | None = None
    keywords: list[str] = Field(default_factory=list)
    description: str | None = None
    last_modified_by: str | None = None
    revision: str | None = None
    created: str | None = None
    modified: str | None = None
    last_printed: str | None = None
    category: str | None = None
    content_status: str | None = None
    identifier: str | None = None
    language: str | None = None
    version: str | None = None


class DocxAppPropertiesSummary(BaseModel):
    """Normalized Extended Properties extracted from docProps/app.xml."""

    status: DocxCategoryStatus
    application: str | None = None
    app_version: str | None = None
    company: str | None = None
    manager: str | None = None
    template: str | None = None
    total_time_minutes: int | None = Field(default=None, ge=0)
    pages: int | None = Field(default=None, ge=0)
    words: int | None = Field(default=None, ge=0)
    characters: int | None = Field(default=None, ge=0)
    characters_with_spaces: int | None = Field(default=None, ge=0)
    lines: int | None = Field(default=None, ge=0)
    paragraphs: int | None = Field(default=None, ge=0)
    doc_security: int | None = None
    hyperlink_base: str | None = None
    shared_doc: bool | None = None
    has_heading_pairs: bool = False
    titles_of_parts: list[str] = Field(default_factory=list)


class DocxCustomPropertyEntry(BaseModel):
    """Single user-defined property extracted from docProps/custom.xml."""

    name: str
    value_type: str | None = None
    value: Any = None
    fmtid: str | None = None


class DocxCustomPropertiesSummary(BaseModel):
    """Bounded summary of custom properties in docProps/custom.xml."""

    status: DocxCategoryStatus
    count: int = Field(default=0, ge=0)
    truncated: bool = False
    properties: list[DocxCustomPropertyEntry] = Field(default_factory=list)


class DocxCollaborationSummary(BaseModel):
    """Summary of authorship/revision leakage across comments, tracked changes, and RSIDs."""

    comment_count: int = Field(default=0, ge=0)
    comment_authors: list[str] = Field(default_factory=list)
    tracked_change_count: int = Field(default=0, ge=0)
    tracked_change_authors: list[str] = Field(default_factory=list)
    rsid_count: int = Field(default=0, ge=0)
    rsid_root: str | None = None
    has_people_part: bool = False
    doc_var_count: int = Field(default=0, ge=0)


class DocxEmbeddedResourceEntry(BaseModel):
    """Inventory descriptor for an embedded/auxiliary package part inside DOCX."""

    part_path: str
    category: Literal[
        "embedding",
        "media",
        "custom_xml",
        "thumbnail",
        "signature",
        "other",
    ]
    content_type: str | None = None
    size_bytes: int = Field(ge=0)


class DocxExternalRelationshipEntry(BaseModel):
    """Non-executed external target declared in an OPC .rels part."""

    source_part: str
    rel_id: str | None = None
    rel_type: str
    target: str
    is_unc_or_local_path: bool = False
    is_public_https_hyperlink: bool = False


class DocxSecuritySummary(BaseModel):
    """Digital signature, macro/ActiveX presence, and document protection flags."""

    has_digital_signatures: bool = False
    signature_count: int = Field(default=0, ge=0)
    signature_parts: list[str] = Field(default_factory=list)
    has_macros_or_activex: bool = False
    doc_protection_flags: list[str] = Field(default_factory=list)


class DocxRawTag(BaseModel):
    """Normalized DOCX metadata entry with explicit identifying/technical classification."""

    group: str
    name: str
    qualified_name: str
    value: Any
    classification: DocxMetadataClassification
    source: Literal["opc_xml", "package"] = "opc_xml"


class DocxInspectionCounts(BaseModel):
    """Aggregate tag and resource counts for DOCX metadata inspection."""

    total_tags: int = Field(default=0, ge=0)
    identifying_tags: int = Field(default=0, ge=0)
    technical_tags: int = Field(default=0, ge=0)
    custom_xml_parts: int = Field(default=0, ge=0)
    embedded_objects: int = Field(default=0, ge=0)
    external_relationships: int = Field(default=0, ge=0)
    raw_tags_truncated: bool = False


class DocxInspectionResponse(BaseModel):
    """Complete structured response for future POST /api/v1/inspect/docx."""

    status: Literal["ok", "partial"]
    engine: DocxEngineInfo
    file: DocxFileInfo
    security: DocxSecuritySummary
    core_properties: DocxCorePropertiesSummary
    app_properties: DocxAppPropertiesSummary
    custom_properties: DocxCustomPropertiesSummary
    collaboration: DocxCollaborationSummary
    embedded_resources: list[DocxEmbeddedResourceEntry] = Field(default_factory=list)
    external_relationships: list[DocxExternalRelationshipEntry] = Field(default_factory=list)
    raw_tags: list[DocxRawTag] = Field(default_factory=list)
    counts: DocxInspectionCounts
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
