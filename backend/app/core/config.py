"""Application configuration loaded from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed runtime configuration for the FastAPI service."""

    app_name: str = "Metadata Cleaner API"
    app_version: str = "0.1.0"
    environment: Literal["development", "staging", "production"] = "development"
    api_v1_prefix: str = "/api/v1"
    host: str = "127.0.0.1"
    port: int = 8000
    cors_origins: str | list[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]
    trusted_hosts: str | list[str] = [
        "localhost",
        "127.0.0.1",
        "testserver",
    ]
    trust_proxy_headers: bool = False
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_format: Literal["auto", "json", "text"] = "auto"
    exiftool_path: str | None = None
    exiftool_timeout_seconds: int = 15
    max_upload_size_bytes: int = 10 * 1024 * 1024  # 10 MB
    max_multipart_overhead_bytes: int = 1024 * 1024  # 1 MB headroom for multipart form framing
    max_report_request_bytes: int = 16 * 1024 * 1024  # 16 MB cap for JSON report requests
    cleaned_download_ttl_seconds: int = 600
    cleaned_store_max_items: int = 32
    cleaned_store_max_bytes: int = 128 * 1024 * 1024  # 128 MB

    # Process-local concurrency and rate-limiting defaults (per worker process; not distributed)
    max_concurrent_processing: int = 4
    processing_acquire_timeout_seconds: float = 0.5
    rate_limit_enabled: bool = True
    rate_limit_requests: int = 120
    rate_limit_window_seconds: int = 60

    # Stage 6 C2PA / Provenance verification settings (strictly offline by default)
    c2pa_verify_trust: bool = True
    c2pa_trust_anchors_path: str | None = None
    c2pa_allow_remote_manifest_fetch: bool = False
    c2pa_allow_network_ocsp: bool = False
    c2pa_max_ingredient_depth: int = 8
    c2pa_max_raw_manifest_bytes: int = 256 * 1024  # 256 KB cap on serialized raw store

    # Stage 9A PDF metadata & bounded structural inspection limits
    pdf_max_pages: int = 500
    pdf_max_xmp_bytes: int = 512 * 1024  # 512 KB cap per XMP metadata packet
    pdf_max_attachments_listed: int = 100
    pdf_max_objects_scanned: int = 5000
    pdf_max_forensic_findings: int = 200
    pdf_max_raw_tags: int = 2000

    # Stage 9B DOCX metadata & ZIP/OPC bounded inspection limits
    docx_max_entries: int = 1000
    docx_max_entry_uncompressed_bytes: int = 20 * 1024 * 1024  # 20 MB per ZIP member
    docx_max_total_uncompressed_bytes: int = 100 * 1024 * 1024  # 100 MB cumulative decompressed
    docx_max_compression_ratio: int = 100
    docx_max_xml_bytes: int = 5 * 1024 * 1024  # 5 MB cap per XML package part
    docx_max_raw_tags: int = 2000
    docx_max_forensic_findings: int = 200

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @field_validator("api_v1_prefix")
    @classmethod
    def validate_api_prefix(cls, value: str) -> str:
        """Ensure the API prefix starts with a slash and has no trailing slash."""
        cleaned = value.strip()
        if not cleaned.startswith("/"):
            cleaned = f"/{cleaned}"
        return cleaned.rstrip("/") or "/api/v1"

    @field_validator("cors_origins", mode="after")
    @classmethod
    def parse_cors_origins(cls, value: str | list[str]) -> list[str]:
        """Normalize comma-separated or list CORS origins and reject unsafe wildcards."""
        if isinstance(value, str):
            origins = [item.strip().rstrip("/") for item in value.split(",") if item.strip()]
        else:
            origins = [item.strip().rstrip("/") for item in value if item.strip()]

        if "*" in origins:
            raise ValueError("Wildcard '*' is not permitted in CORS_ORIGINS; specify explicit origins.")

        return origins

    @field_validator("trusted_hosts", mode="after")
    @classmethod
    def parse_trusted_hosts(cls, value: str | list[str]) -> list[str]:
        """Normalize comma-separated or list trusted hostnames and reject wildcards."""
        if isinstance(value, str):
            hosts = [item.strip() for item in value.split(",") if item.strip()]
        else:
            hosts = [item.strip() for item in value if item.strip()]

        if "*" in hosts:
            raise ValueError("Wildcard '*' is not permitted in TRUSTED_HOSTS; specify explicit hostnames.")

        return hosts

    @field_validator("log_level", mode="before")
    @classmethod
    def normalize_log_level(cls, value: str) -> str:
        """Normalize LOG_LEVEL case before Literal validation."""
        return str(value).strip().upper()

    @field_validator("log_format", mode="before")
    @classmethod
    def normalize_log_format(cls, value: str) -> str:
        """Normalize LOG_FORMAT case before Literal validation."""
        return str(value).strip().lower()

    @field_validator("exiftool_path", mode="before")
    @classmethod
    def normalize_exiftool_path(cls, value: str | None) -> str | None:
        """Treat blank EXIFTOOL_PATH strings as unset."""
        if value is None:
            return None
        cleaned = str(value).strip()
        return cleaned or None

    @field_validator("exiftool_timeout_seconds")
    @classmethod
    def validate_exiftool_timeout(cls, value: int) -> int:
        """Keep ExifTool subprocess timeout within safe operational bounds."""
        if value < 1 or value > 120:
            raise ValueError("EXIFTOOL_TIMEOUT_SECONDS must be between 1 and 120.")
        return value

    @field_validator("max_upload_size_bytes")
    @classmethod
    def validate_max_upload_size(cls, value: int) -> int:
        """Ensure maximum upload size is positive."""
        if value <= 0:
            raise ValueError("MAX_UPLOAD_SIZE_BYTES must be greater than 0.")
        return value

    @field_validator("max_multipart_overhead_bytes")
    @classmethod
    def validate_max_multipart_overhead_bytes(cls, value: int) -> int:
        """Bound multipart framing headroom added on top of upload file limits."""
        if value < 4096 or value > 10 * 1024 * 1024:
            raise ValueError("MAX_MULTIPART_OVERHEAD_BYTES must be between 4096 and 10485760.")
        return value

    @field_validator("max_report_request_bytes")
    @classmethod
    def validate_max_report_request_bytes(cls, value: int) -> int:
        """Bound maximum JSON body size accepted by report export endpoint."""
        if value < 1024 or value > 64 * 1024 * 1024:
            raise ValueError("MAX_REPORT_REQUEST_BYTES must be between 1024 and 67108864.")
        return value

    @field_validator("cleaned_download_ttl_seconds")
    @classmethod
    def validate_cleaned_download_ttl(cls, value: int) -> int:
        """Keep ephemeral download token lifetime within operational bounds."""
        if value < 0 or value > 86_400:
            raise ValueError("CLEANED_DOWNLOAD_TTL_SECONDS must be between 0 and 86400.")
        return value

    @field_validator("cleaned_store_max_items")
    @classmethod
    def validate_cleaned_store_max_items(cls, value: int) -> int:
        """Bound maximum items stored in process-local cleaned output store."""
        if value < 1 or value > 1000:
            raise ValueError("CLEANED_STORE_MAX_ITEMS must be between 1 and 1000.")
        return value

    @field_validator("cleaned_store_max_bytes")
    @classmethod
    def validate_cleaned_store_max_bytes(cls, value: int) -> int:
        """Bound total bytes held by process-local cleaned output store."""
        if value < 1024 or value > 1024 * 1024 * 1024:
            raise ValueError("CLEANED_STORE_MAX_BYTES must be between 1024 and 1073741824.")
        return value

    @field_validator("max_concurrent_processing")
    @classmethod
    def validate_max_concurrent_processing(cls, value: int) -> int:
        """Bound concurrent CPU/subprocess requests inside each worker process."""
        if value < 1 or value > 64:
            raise ValueError("MAX_CONCURRENT_PROCESSING must be between 1 and 64.")
        return value

    @field_validator("processing_acquire_timeout_seconds")
    @classmethod
    def validate_processing_acquire_timeout(cls, value: float) -> float:
        """Keep concurrency slot wait timeout non-negative and bounded."""
        if value < 0.0 or value > 30.0:
            raise ValueError("PROCESSING_ACQUIRE_TIMEOUT_SECONDS must be between 0 and 30.")
        return value

    @field_validator("rate_limit_requests")
    @classmethod
    def validate_rate_limit_requests(cls, value: int) -> int:
        """Bound maximum requests allowed per rate-limit window per IP."""
        if value < 1 or value > 10_000:
            raise ValueError("RATE_LIMIT_REQUESTS must be between 1 and 10000.")
        return value

    @field_validator("rate_limit_window_seconds")
    @classmethod
    def validate_rate_limit_window(cls, value: int) -> int:
        """Bound sliding window duration in seconds."""
        if value < 1 or value > 3600:
            raise ValueError("RATE_LIMIT_WINDOW_SECONDS must be between 1 and 3600.")
        return value

    @field_validator("c2pa_trust_anchors_path", mode="before")
    @classmethod
    def normalize_c2pa_trust_anchors_path(cls, value: str | None) -> str | None:
        """Treat blank C2PA_TRUST_ANCHORS_PATH strings as unset."""
        if value is None:
            return None
        cleaned = str(value).strip()
        return cleaned or None

    @field_validator("c2pa_max_ingredient_depth")
    @classmethod
    def validate_c2pa_ingredient_depth(cls, value: int) -> int:
        """Bound ingredient inspection depth to safe limits."""
        if value < 1 or value > 32:
            raise ValueError("C2PA_MAX_INGREDIENT_DEPTH must be between 1 and 32.")
        return value

    @field_validator("c2pa_max_raw_manifest_bytes")
    @classmethod
    def validate_c2pa_raw_manifest_bytes(cls, value: int) -> int:
        """Ensure serialized raw manifest store budget is within safe bounds."""
        if value < 1024 or value > 5 * 1024 * 1024:
            raise ValueError("C2PA_MAX_RAW_MANIFEST_BYTES must be between 1024 and 5242880.")
        return value

    @field_validator("pdf_max_pages")
    @classmethod
    def validate_pdf_max_pages(cls, value: int) -> int:
        """Bound maximum PDF page count accepted cleanly for bounded inspection."""
        if value < 1 or value > 10_000:
            raise ValueError("PDF_MAX_PAGES must be between 1 and 10000.")
        return value

    @field_validator("pdf_max_xmp_bytes")
    @classmethod
    def validate_pdf_max_xmp_bytes(cls, value: int) -> int:
        """Bound maximum XMP XML metadata packet size parsed in memory."""
        if value < 4096 or value > 10 * 1024 * 1024:
            raise ValueError("PDF_MAX_XMP_BYTES must be between 4096 and 10485760.")
        return value

    @field_validator("pdf_max_attachments_listed")
    @classmethod
    def validate_pdf_max_attachments_listed(cls, value: int) -> int:
        """Bound maximum embedded attachments enumerated in API responses."""
        if value < 1 or value > 1000:
            raise ValueError("PDF_MAX_ATTACHMENTS_LISTED must be between 1 and 1000.")
        return value

    @field_validator("pdf_max_objects_scanned")
    @classmethod
    def validate_pdf_max_objects_scanned(cls, value: int) -> int:
        """Bound maximum indirect objects scanned per PDF inspection or forensics call."""
        if value < 100 or value > 100_000:
            raise ValueError("PDF_MAX_OBJECTS_SCANNED must be between 100 and 100000.")
        return value

    @field_validator("pdf_max_forensic_findings")
    @classmethod
    def validate_pdf_max_forensic_findings(cls, value: int) -> int:
        """Bound maximum PDF forensic findings emitted per request."""
        if value < 10 or value > 2000:
            raise ValueError("PDF_MAX_FORENSIC_FINDINGS must be between 10 and 2000.")
        return value

    @field_validator("pdf_max_raw_tags")
    @classmethod
    def validate_pdf_max_raw_tags(cls, value: int) -> int:
        """Bound maximum normalized PDF metadata tags returned in one response."""
        if value < 50 or value > 10_000:
            raise ValueError("PDF_MAX_RAW_TAGS must be between 50 and 10000.")
        return value

    @field_validator("docx_max_entries")
    @classmethod
    def validate_docx_max_entries(cls, value: int) -> int:
        """Bound maximum ZIP entries inspected inside a DOCX archive."""
        if value < 10 or value > 10_000:
            raise ValueError("DOCX_MAX_ENTRIES must be between 10 and 10000.")
        return value

    @field_validator("docx_max_entry_uncompressed_bytes")
    @classmethod
    def validate_docx_max_entry_uncompressed_bytes(cls, value: int) -> int:
        """Bound maximum decompressed size allowed for a single ZIP member."""
        if value < 65_536 or value > 200 * 1024 * 1024:
            raise ValueError("DOCX_MAX_ENTRY_UNCOMPRESSED_BYTES must be between 65536 and 209715200.")
        return value

    @field_validator("docx_max_total_uncompressed_bytes")
    @classmethod
    def validate_docx_max_total_uncompressed_bytes(cls, value: int) -> int:
        """Bound maximum cumulative decompressed size across all DOCX archive members."""
        if value < 1024 * 1024 or value > 500 * 1024 * 1024:
            raise ValueError("DOCX_MAX_TOTAL_UNCOMPRESSED_BYTES must be between 1048576 and 524288000.")
        return value

    @field_validator("docx_max_compression_ratio")
    @classmethod
    def validate_docx_max_compression_ratio(cls, value: int) -> int:
        """Bound maximum uncompressed-to-compressed ratio permitted for DEFLATE ZIP entries."""
        if value < 2 or value > 1000:
            raise ValueError("DOCX_MAX_COMPRESSION_RATIO must be between 2 and 1000.")
        return value

    @field_validator("docx_max_xml_bytes")
    @classmethod
    def validate_docx_max_xml_bytes(cls, value: int) -> int:
        """Bound maximum decompressed XML package part size passed to defusedxml."""
        if value < 16_384 or value > 50 * 1024 * 1024:
            raise ValueError("DOCX_MAX_XML_BYTES must be between 16384 and 52428800.")
        return value

    @field_validator("docx_max_raw_tags")
    @classmethod
    def validate_docx_max_raw_tags(cls, value: int) -> int:
        """Bound maximum normalized DOCX metadata tags returned in one response."""
        if value < 50 or value > 10_000:
            raise ValueError("DOCX_MAX_RAW_TAGS must be between 50 and 10000.")
        return value

    @field_validator("docx_max_forensic_findings")
    @classmethod
    def validate_docx_max_forensic_findings(cls, value: int) -> int:
        """Bound maximum DOCX forensic findings emitted per request."""
        if value < 10 or value > 2000:
            raise ValueError("DOCX_MAX_FORENSIC_FINDINGS must be between 10 and 2000.")
        return value

    @model_validator(mode="after")
    def validate_production_constraints(self) -> "Settings":
        """Enforce explicit origins and hosts in non-development environments."""
        if self.environment == "production":
            if "cors_origins" not in self.model_fields_set or not self.cors_origins:
                raise ValueError(
                    "CORS_ORIGINS must be explicitly set to non-empty frontend origin(s) when ENVIRONMENT=production."
                )
            if "trusted_hosts" not in self.model_fields_set or not self.trusted_hosts:
                raise ValueError(
                    "TRUSTED_HOSTS must be explicitly set when ENVIRONMENT=production."
                )
        elif self.environment == "staging":
            if "cors_origins" not in self.model_fields_set:
                self.cors_origins = []
        return self

    @property
    def resolved_log_format(self) -> Literal["json", "text"]:
        """Return concrete log formatter choice derived from environment if auto."""
        if self.log_format == "auto":
            return "json" if self.environment in ("staging", "production") else "text"
        return self.log_format


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
