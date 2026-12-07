"""Secure ExifTool subprocess integration with explicit configuration and temp-file cleanup."""

from dataclasses import dataclass
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from typing import Any
import uuid

from app.core.config import Settings

OFFICIAL_EXIFTOOL_INSTALL_URL = "https://exiftool.org/"
EXIFTOOL_INSTALL_GUIDANCE = (
    "ExifTool is not installed or could not be executed. "
    "Download the official Windows package from https://exiftool.org/ "
    "(rename 'exiftool(-k).exe' to 'exiftool.exe' and keep the 'exiftool_files' folder alongside it), "
    "add it to your system PATH, or set EXIFTOOL_PATH in backend/.env."
)


class ExifToolError(Exception):
    """Base exception for ExifTool integration failures."""

    def __init__(
        self,
        message: str,
        *,
        code: str,
        status_code: int,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


class ExifToolUnavailableError(ExifToolError):
    """Raised when ExifTool cannot be located or executed."""

    def __init__(self, detail: str | None = None) -> None:
        message = EXIFTOOL_INSTALL_GUIDANCE
        if detail:
            message = f"{EXIFTOOL_INSTALL_GUIDANCE} ({detail})"
        super().__init__(
            message,
            code="EXIFTOOL_UNAVAILABLE",
            status_code=503,
        )


class ExifToolTimeoutError(ExifToolError):
    """Raised when ExifTool exceeds its configured execution timeout."""

    def __init__(self, timeout_seconds: int) -> None:
        super().__init__(
            f"Metadata extraction timed out after {timeout_seconds} seconds.",
            code="EXIFTOOL_TIMEOUT",
            status_code=504,
        )


class ExifToolExecutionError(ExifToolError):
    """Raised when ExifTool exits with an error or returns unparseable output."""

    def __init__(self, message: str, *, status_code: int = 502, code: str = "EXIFTOOL_EXECUTION_ERROR") -> None:
        super().__init__(message, code=code, status_code=status_code)


@dataclass(frozen=True)
class ExifToolRawResult:
    """Raw structured output returned by a single ExifTool invocation."""

    version: str
    raw_metadata: dict[str, Any]
    stderr_messages: list[str]


@dataclass(frozen=True)
class ExifToolCleanResult:
    """Cleaned image bytes and sanitized warnings returned by ExifTool cleaning."""

    version: str
    cleaned_bytes: bytes
    stderr_messages: list[str]


def _sanitize_stderr_messages(raw_stderr: str, temp_dir: Path) -> list[str]:
    """Strip temporary filesystem paths from ExifTool stderr lines."""
    temp_variants = {
        str(temp_dir),
        temp_dir.as_posix(),
        str(temp_dir).replace("\\", "/"),
    }
    cleaned_lines: list[str] = []
    for raw_line in raw_stderr.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        for variant in temp_variants:
            line = re.sub(
                rf"\s*-\s*{re.escape(variant)}[^\s]*",
                "",
                line,
                flags=re.IGNORECASE,
            )
            line = re.sub(
                rf"{re.escape(variant)}[^\s]*",
                "<staged-file>",
                line,
                flags=re.IGNORECASE,
            )
        line = line.strip()
        if line:
            cleaned_lines.append(line)
    return cleaned_lines


def resolve_exiftool_executable(settings: Settings) -> str:
    """Resolve the ExifTool binary path from EXIFTOOL_PATH or system PATH."""
    if settings.exiftool_path:
        configured = Path(settings.exiftool_path)
        if configured.is_file():
            return str(configured)
        raise ExifToolUnavailableError(
            f"Configured EXIFTOOL_PATH does not point to a file: '{settings.exiftool_path}'."
        )

    for candidate in ("exiftool", "exiftool.exe"):
        resolved = shutil.which(candidate)
        if resolved:
            return resolved

    raise ExifToolUnavailableError("No 'exiftool' executable found on PATH.")


def get_exiftool_version(executable: str, timeout_seconds: int = 5) -> str:
    """Query the ExifTool version safely without shell execution."""
    try:
        completed = subprocess.run(
            [executable, "-ver"],
            shell=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
            check=False,
        )
    except FileNotFoundError as exc:
        raise ExifToolUnavailableError(str(exc)) from exc
    except OSError as exc:
        raise ExifToolUnavailableError(f"Failed to execute ExifTool: {exc}") from exc
    except subprocess.TimeoutExpired as exc:
        raise ExifToolTimeoutError(timeout_seconds) from exc

    version = completed.stdout.strip()
    if completed.returncode != 0 or not version:
        raise ExifToolExecutionError(
            "ExifTool failed to report its version.",
            status_code=503,
            code="EXIFTOOL_UNAVAILABLE",
        )
    return version


class ExifToolRunner:
    """Runs ExifTool safely on temporary staged files with strict cleanup."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def extract_metadata(self, content: bytes, safe_extension: str) -> ExifToolRawResult:
        """Write bytes to a secure temporary file, extract JSON metadata via ExifTool, and clean up."""
        executable = resolve_exiftool_executable(self._settings)
        version = get_exiftool_version(
            executable,
            timeout_seconds=min(self._settings.exiftool_timeout_seconds, 5),
        )

        temp_path_dir = Path()
        # Random ASCII filename inside an isolated temp directory prevents path traversal
        # and ensures user-supplied filenames never reach disk or command arguments.
        with tempfile.TemporaryDirectory(prefix="mrl_inspect_") as temp_dir:
            temp_path_dir = Path(temp_dir)
            temp_path = temp_path_dir / f"{uuid.uuid4().hex}{safe_extension}"
            temp_path.write_bytes(content)

            command = [
                executable,
                "-j",
                "-G1",
                "-a",
                "-u",
                "-c",
                "%+.6f",
                "-charset",
                "utf8",
                str(temp_path),
            ]

            try:
                completed = subprocess.run(
                    command,
                    shell=False,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=self._settings.exiftool_timeout_seconds,
                    check=False,
                )
            except FileNotFoundError as exc:
                raise ExifToolUnavailableError(str(exc)) from exc
            except OSError as exc:
                raise ExifToolUnavailableError(f"Failed to invoke ExifTool: {exc}") from exc
            except subprocess.TimeoutExpired as exc:
                raise ExifToolTimeoutError(self._settings.exiftool_timeout_seconds) from exc

        stderr_lines = _sanitize_stderr_messages(completed.stderr, temp_path_dir)

        if not completed.stdout.strip():
            detail = stderr_lines[0] if stderr_lines else f"exit code {completed.returncode}"
            raise ExifToolExecutionError(
                f"ExifTool produced no metadata output ({detail})."
            )

        try:
            parsed = json.loads(completed.stdout)
        except json.JSONDecodeError as exc:
            raise ExifToolExecutionError(
                "ExifTool returned invalid JSON output."
            ) from exc

        if not isinstance(parsed, list) or len(parsed) == 0 or not isinstance(parsed[0], dict):
            raise ExifToolExecutionError(
                "ExifTool returned an unexpected metadata structure."
            )

        raw_entry = parsed[0]
        exiftool_error = raw_entry.get("ExifTool:Error")
        if exiftool_error:
            raise ExifToolExecutionError(
                f"ExifTool could not read the image: {exiftool_error}",
                status_code=422,
                code="UNREADABLE_IMAGE_METADATA",
            )

        if completed.returncode != 0 and len(raw_entry) <= 1:
            detail = stderr_lines[0] if stderr_lines else f"exit code {completed.returncode}"
            raise ExifToolExecutionError(
                f"ExifTool exited with error ({detail})."
            )

        return ExifToolRawResult(
            version=version,
            raw_metadata=raw_entry,
            stderr_messages=stderr_lines,
        )

    def clean_metadata(
        self,
        content: bytes,
        safe_extension: str,
        *,
        preserve_icc: bool = True,
        has_icc_profile: bool = False,
    ) -> ExifToolCleanResult:
        """Strip metadata into a separate temporary output file without altering input bytes."""
        executable = resolve_exiftool_executable(self._settings)
        version = get_exiftool_version(
            executable,
            timeout_seconds=min(self._settings.exiftool_timeout_seconds, 5),
        )

        with tempfile.TemporaryDirectory(prefix="mrl_clean_") as temp_dir:
            temp_path_dir = Path(temp_dir)
            input_path = temp_path_dir / f"orig_{uuid.uuid4().hex}{safe_extension}"
            output_path = temp_path_dir / f"clean_{uuid.uuid4().hex}{safe_extension}"
            input_path.write_bytes(content)

            command = [
                executable,
                "-all=",
            ]
            if preserve_icc and has_icc_profile:
                command.extend(["-tagsfromfile", "@", "-icc_profile"])
            command.extend(["-o", str(output_path), str(input_path)])

            try:
                completed = subprocess.run(
                    command,
                    shell=False,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=self._settings.exiftool_timeout_seconds,
                    check=False,
                )
            except FileNotFoundError as exc:
                raise ExifToolUnavailableError(str(exc)) from exc
            except OSError as exc:
                raise ExifToolUnavailableError(f"Failed to invoke ExifTool: {exc}") from exc
            except subprocess.TimeoutExpired as exc:
                raise ExifToolTimeoutError(self._settings.exiftool_timeout_seconds) from exc

            stderr_lines = _sanitize_stderr_messages(completed.stderr, temp_path_dir)

            if completed.returncode != 0 or not output_path.is_file():
                detail = stderr_lines[0] if stderr_lines else f"exit code {completed.returncode}"
                raise ExifToolExecutionError(
                    f"ExifTool metadata cleaning failed ({detail}).",
                    status_code=502,
                    code="EXIFTOOL_CLEANING_FAILED",
                )

            cleaned_bytes = output_path.read_bytes()
            if not cleaned_bytes:
                raise ExifToolExecutionError(
                    "ExifTool produced an empty cleaned output file.",
                    status_code=502,
                    code="EXIFTOOL_CLEANING_FAILED",
                )

        return ExifToolCleanResult(
            version=version,
            cleaned_bytes=cleaned_bytes,
            stderr_messages=stderr_lines,
        )
