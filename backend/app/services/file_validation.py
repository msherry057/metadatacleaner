"""Binary signature, structural header, size, and extension validation for image uploads."""

from dataclasses import dataclass
from pathlib import Path
import struct
from typing import Literal, Protocol
import zlib

ImageFormat = Literal["JPEG", "PNG", "TIFF", "WebP", "HEIC"]

FORMAT_MIME_TYPES: dict[ImageFormat, str] = {
    "JPEG": "image/jpeg",
    "PNG": "image/png",
    "TIFF": "image/tiff",
    "WebP": "image/webp",
    "HEIC": "image/heic",
}

FORMAT_SAFE_EXTENSIONS: dict[ImageFormat, str] = {
    "JPEG": ".jpg",
    "PNG": ".png",
    "TIFF": ".tiff",
    "WebP": ".webp",
    "HEIC": ".heic",
}

EXTENSION_TO_FORMAT: dict[str, ImageFormat] = {
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
    ".jpe": "JPEG",
    ".png": "PNG",
    ".tif": "TIFF",
    ".tiff": "TIFF",
    ".webp": "WebP",
    ".heic": "HEIC",
    ".heif": "HEIC",
    ".hif": "HEIC",
}

HEIC_BRANDS = {
    b"heic",
    b"heix",
    b"hevc",
    b"hevx",
    b"heim",
    b"heis",
    b"hevm",
    b"hevs",
    b"mif1",
    b"msf1",
}

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


class FileValidationError(Exception):
    """Base error for rejected file uploads."""

    def __init__(
        self,
        message: str,
        *,
        code: str,
        status_code: int,
        details: dict[str, str | int | None] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.details = details or {}


class EmptyFileError(FileValidationError):
    """Raised when an uploaded file has zero bytes."""

    def __init__(self) -> None:
        super().__init__(
            "Uploaded file is empty (0 bytes).",
            code="EMPTY_FILE",
            status_code=400,
        )


class FileTooLargeError(FileValidationError):
    """Raised when an uploaded file exceeds the configured upload limit."""

    def __init__(self, size_bytes: int, max_bytes: int) -> None:
        max_mb = round(max_bytes / (1024 * 1024), 2)
        max_mb_display = int(max_mb) if max_mb == int(max_mb) else max_mb
        super().__init__(
            f"Uploaded file exceeds the limit. Maximum file size: {max_mb_display} MB ({max_bytes} bytes).",
            code="FILE_TOO_LARGE",
            status_code=413,
            details={"size_bytes": size_bytes, "max_bytes": max_bytes},
        )


class CleanedFileTooLargeError(FileValidationError, ValueError):
    """Raised when a cleaned output exceeds CleanedFileStore capacity limits."""

    def __init__(self, size_bytes: int, max_total_bytes: int) -> None:
        super().__init__(
            f"Cleaned output ({size_bytes} bytes) exceeds the temporary download store byte budget ({max_total_bytes} bytes).",
            code="CLEANED_FILE_TOO_LARGE",
            status_code=413,
            details={"size_bytes": size_bytes, "max_total_bytes": max_total_bytes},
        )


class UnsupportedFileTypeError(FileValidationError):
    """Raised when the file content does not match any supported image format."""

    def __init__(self, message: str = "Unsupported file type. Supported formats: JPEG, PNG, TIFF, WebP, HEIC/HEIF.") -> None:
        super().__init__(
            message,
            code="UNSUPPORTED_FILE_TYPE",
            status_code=415,
        )


class MalformedImageError(FileValidationError):
    """Raised when file bytes match an image signature but have a corrupt or truncated structure."""

    def __init__(self, fmt: ImageFormat, reason: str) -> None:
        super().__init__(
            f"Malformed {fmt} image: {reason}",
            code="MALFORMED_IMAGE",
            status_code=422,
            details={"detected_format": fmt},
        )


class ExtensionMismatchError(FileValidationError):
    """Raised when the filename extension conflicts with the detected file format."""

    def __init__(self, declared_extension: str, detected_format: ImageFormat) -> None:
        super().__init__(
            (
                f"Filename extension '{declared_extension}' does not match "
                f"detected file format '{detected_format}'."
            ),
            code="EXTENSION_CONTENT_MISMATCH",
            status_code=400,
            details={
                "declared_extension": declared_extension,
                "detected_format": detected_format,
            },
        )


@dataclass(frozen=True)
class ValidatedImageUpload:
    """Validated upload payload ready for secure temporary staging."""

    filename: str
    declared_extension: str | None
    detected_format: ImageFormat
    mime_type: str
    safe_extension: str
    size_bytes: int
    content: bytes


def sanitize_filename(raw_filename: str | None) -> str:
    """Return a safe display-only basename with path segments and control characters removed."""
    if not raw_filename:
        return "unnamed_upload"
    basename = Path(raw_filename.replace("\\", "/")).name
    cleaned = "".join(ch for ch in basename if ord(ch) >= 32 and ch not in '<>:"/|?*')
    cleaned = cleaned.strip()
    return cleaned or "unnamed_upload"


def _validate_jpeg(data: bytes) -> None:
    if len(data) < 4:
        raise MalformedImageError("JPEG", "file is truncated before first marker.")

    marker = data[3]
    if marker == 0x00 or marker == 0xFF:
        raise MalformedImageError("JPEG", "invalid JPEG marker following SOI.")

    # Standalone markers (no 2-byte length) vs length-prefixed markers
    if marker not in {0x01, 0xD8, 0xD9} and not (0xD0 <= marker <= 0xD7):
        if len(data) < 6:
            raise MalformedImageError("JPEG", "truncated JPEG marker segment header.")
        seg_len = struct.unpack(">H", data[4:6])[0]
        if seg_len < 2 or 4 + seg_len > len(data):
            raise MalformedImageError("JPEG", "marker segment length is invalid or truncated.")


def _validate_png(data: bytes) -> None:
    if len(data) < 33:
        raise MalformedImageError("PNG", "file is shorter than minimum PNG IHDR structure.")
    ihdr_len = struct.unpack(">I", data[8:12])[0]
    chunk_type = data[12:16]
    if chunk_type != b"IHDR" or ihdr_len != 13:
        raise MalformedImageError("PNG", "missing or invalid IHDR chunk.")

    ihdr_payload = data[16:29]
    width, height = struct.unpack(">II", ihdr_payload[:8])
    if width == 0 or height == 0:
        raise MalformedImageError("PNG", "IHDR declares zero width or height.")

    expected_crc = struct.unpack(">I", data[29:33])[0]
    actual_crc = zlib.crc32(data[12:29]) & 0xFFFFFFFF
    if expected_crc != actual_crc:
        raise MalformedImageError("PNG", "IHDR CRC checksum verification failed.")


def _validate_tiff(data: bytes) -> None:
    if len(data) < 10:
        raise MalformedImageError("TIFF", "file is shorter than minimum TIFF header.")
    endian = "<" if data[:2] == b"II" else ">"
    ifd_offset = struct.unpack(f"{endian}I", data[4:8])[0]
    if ifd_offset < 8 or ifd_offset + 2 > len(data):
        raise MalformedImageError("TIFF", "IFD0 offset points outside file bounds.")
    entry_count = struct.unpack(f"{endian}H", data[ifd_offset : ifd_offset + 2])[0]
    if entry_count == 0 or ifd_offset + 2 + entry_count * 12 > len(data):
        raise MalformedImageError("TIFF", "IFD0 directory entries are truncated or empty.")


def _validate_webp(data: bytes) -> None:
    if len(data) < 20:
        raise MalformedImageError("WebP", "file is shorter than minimum RIFF/WEBP header.")
    riff_size = struct.unpack("<I", data[4:8])[0]
    if riff_size < 12:
        raise MalformedImageError("WebP", "invalid RIFF container size.")
    chunk_fourcc = data[12:16]
    if chunk_fourcc not in {b"VP8 ", b"VP8L", b"VP8X"}:
        raise MalformedImageError("WebP", "missing valid VP8/VP8L/VP8X bitstream chunk.")
    chunk_size = struct.unpack("<I", data[16:20])[0]
    if 20 + chunk_size > len(data):
        raise MalformedImageError("WebP", "primary WebP chunk is truncated.")


def _detect_heic_container(data: bytes) -> bool:
    if len(data) < 16 or data[4:8] != b"ftyp":
        return False
    box_size = struct.unpack(">I", data[:4])[0]
    if box_size < 16:
        return False
    major_brand = data[8:12]
    if major_brand in HEIC_BRANDS:
        return True
    compatible_end = min(box_size, len(data))
    for offset in range(16, compatible_end - 3, 4):
        if data[offset : offset + 4] in HEIC_BRANDS:
            return True
    return False


def _validate_heic(data: bytes) -> None:
    box_size = struct.unpack(">I", data[:4])[0]
    if box_size > len(data):
        raise MalformedImageError("HEIC", "ftyp box exceeds file bounds.")


def detect_and_validate_format(data: bytes) -> ImageFormat:
    """Detect the true image format from file bytes and verify basic structural integrity."""
    if data.startswith(b"\xff\xd8\xff"):
        _validate_jpeg(data)
        return "JPEG"

    if data.startswith(PNG_SIGNATURE):
        _validate_png(data)
        return "PNG"

    if data[:4] in {b"II*\x00", b"MM\x00*"}:
        _validate_tiff(data)
        return "TIFF"

    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        _validate_webp(data)
        return "WebP"

    if _detect_heic_container(data):
        _validate_heic(data)
        return "HEIC"

    # Detect truncated prefixes that look like partial PNG/JPEG signatures
    if data[:2] == b"\xff\xd8":
        raise MalformedImageError("JPEG", "file is truncated at SOI header.")
    if data[:4] == b"\x89PNG":
        raise MalformedImageError("PNG", "corrupt PNG file signature.")

    raise UnsupportedFileTypeError()


def validate_uploaded_image(
    *,
    raw_filename: str | None,
    data: bytes,
    max_upload_size_bytes: int,
) -> ValidatedImageUpload:
    """Validate size, content magic bytes/headers, and filename extension consistency."""
    size_bytes = len(data)
    if size_bytes == 0:
        raise EmptyFileError()

    if size_bytes > max_upload_size_bytes:
        raise FileTooLargeError(size_bytes=size_bytes, max_bytes=max_upload_size_bytes)

    filename = sanitize_filename(raw_filename)
    ext = Path(filename).suffix.lower() or None

    detected_format = detect_and_validate_format(data)

    if ext is not None:
        expected_format = EXTENSION_TO_FORMAT.get(ext)
        if expected_format != detected_format:
            raise ExtensionMismatchError(
                declared_extension=ext,
                detected_format=detected_format,
            )

    return ValidatedImageUpload(
        filename=filename,
        declared_extension=ext,
        detected_format=detected_format,
        mime_type=FORMAT_MIME_TYPES[detected_format],
        safe_extension=FORMAT_SAFE_EXTENSIONS[detected_format],
        size_bytes=size_bytes,
        content=data,
    )


class AsyncReadableUpload(Protocol):
    """Protocol for multipart upload objects supporting async chunked reads."""

    async def read(self, size: int = -1) -> bytes: ...


READ_CHUNK_BYTES = 1024 * 1024


async def read_upload_with_limit(
    upload: AsyncReadableUpload,
    max_bytes: int,
) -> bytes:
    """Read uploaded bytes incrementally and abort early if max_bytes is exceeded."""
    chunks: list[bytes] = []
    total_read = 0

    while True:
        chunk = await upload.read(READ_CHUNK_BYTES)
        if not chunk:
            break
        total_read += len(chunk)
        if total_read > max_bytes:
            raise FileTooLargeError(size_bytes=total_read, max_bytes=max_bytes)
        chunks.append(chunk)

    return b"".join(chunks)
