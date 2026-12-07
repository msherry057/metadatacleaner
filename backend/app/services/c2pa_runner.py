"""Privacy-preserving C2PA SDK adapter with offline-by-default verification settings."""

from dataclasses import dataclass
import io
import json
from pathlib import Path
import re
from typing import Any, Literal

from app.core.config import Settings
from app.schemas.provenance import TrustMode

OutcomeKind = Literal[
    "present",
    "not_present",
    "malformed",
    "unsupported",
    "unverifiable",
]


class ProvenanceError(Exception):
    """Base exception for C2PA provenance service errors."""

    def __init__(self, message: str, *, code: str, status_code: int) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


class C2paUnavailableError(ProvenanceError):
    """Raised when the c2pa-python SDK or native library cannot be loaded."""

    def __init__(self, detail: str | None = None) -> None:
        message = "C2PA verification library (c2pa-python) is unavailable in this environment."
        if detail:
            message = f"{message} ({detail})"
        super().__init__(
            message,
            code="C2PA_UNAVAILABLE",
            status_code=503,
        )


class C2paTrustConfigurationError(ProvenanceError):
    """Raised when configured C2PA trust anchor settings cannot be loaded safely."""

    def __init__(self) -> None:
        super().__init__(
            "Configured C2PA trust anchor file could not be loaded.",
            code="C2PA_TRUST_CONFIG_ERROR",
            status_code=500,
        )


@dataclass(frozen=True)
class C2paInspectionResult:
    """Normalized output returned by C2paRunner."""

    sdk_package_version: str
    native_sdk_version: str
    outcome: OutcomeKind
    trust_mode: TrustMode
    network_ocsp_enabled: bool
    remote_manifest_fetch_enabled: bool
    manifest_store: dict[str, Any] | None = None
    validation_state: str | None = None
    validation_results: dict[str, Any] | None = None
    is_embedded: bool | None = None
    remote_manifest_url: str | None = None
    error_message: str | None = None
    warnings: list[str] | None = None


def _sanitize_sdk_message(message: str) -> str:
    """Strip any filesystem path segments from SDK diagnostic messages."""
    sanitized = re.sub(r"[A-Za-z]:\\[^\s'\"]+", "<local-path>", message)
    sanitized = re.sub(r"/(?:tmp|var|home|Users|mnt)/[^\s'\"]+", "<local-path>", sanitized)
    return sanitized.strip()


def _import_c2pa_module():
    try:
        import c2pa  # type: ignore[import-untyped]
        return c2pa
    except Exception as exc:  # noqa: BLE001
        raise C2paUnavailableError(str(exc)) from exc


def build_c2pa_settings_dict(settings: Settings) -> tuple[dict[str, Any], TrustMode]:
    """Construct c2pa-rs Settings dict with strict offline and trust separation controls."""
    verify_cfg: dict[str, Any] = {
        "verify_after_reading": True,
        "verify_trust": settings.c2pa_verify_trust,
        "verify_timestamp_trust": settings.c2pa_verify_trust,
        "ocsp_fetch": settings.c2pa_allow_network_ocsp,
        "remote_manifest_fetch": settings.c2pa_allow_remote_manifest_fetch,
    }

    config: dict[str, Any] = {
        "version": 1,
        "verify": verify_cfg,
    }

    # Prevent any unexpected outbound HTTP calls unless remote manifest or OCSP fetching is explicitly enabled.
    if not settings.c2pa_allow_remote_manifest_fetch and not settings.c2pa_allow_network_ocsp:
        config["core"] = {"allowed_network_hosts": []}

    trust_mode: TrustMode = "trust_verification_disabled"
    if settings.c2pa_verify_trust:
        if settings.c2pa_trust_anchors_path:
            anchor_path = Path(settings.c2pa_trust_anchors_path)
            try:
                if not anchor_path.is_file():
                    raise FileNotFoundError("Configured trust anchor path is not a file.")
                anchors_pem = anchor_path.read_text(encoding="utf-8")
            except OSError as exc:
                raise C2paTrustConfigurationError() from exc

            if not anchors_pem.strip():
                raise C2paTrustConfigurationError()

            config["trust"] = {"trust_anchors": anchors_pem}
            trust_mode = "offline_configured_anchors"
        else:
            trust_mode = "default_sdk_trust"

    return config, trust_mode


class C2paRunner:
    """Runs c2pa-python verification safely on in-memory uploaded image bytes."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def inspect_bytes(self, *, content: bytes, mime_type: str) -> C2paInspectionResult:
        """Read and verify C2PA Content Credentials from raw image bytes without mutating them."""
        c2pa_mod = _import_c2pa_module()
        package_version = str(getattr(c2pa_mod, "__version__", "unknown"))
        try:
            native_version = str(c2pa_mod.sdk_version())
        except Exception:  # noqa: BLE001
            native_version = "unknown"

        settings_dict, trust_mode = build_c2pa_settings_dict(self._settings)
        C2paError = c2pa_mod.C2paError

        try:
            with c2pa_mod.Context.from_dict(settings_dict) as ctx:
                stream = io.BytesIO(content)
                with c2pa_mod.Reader(mime_type, stream, context=ctx) as reader:
                    raw_json = reader.json()
                    manifest_store = json.loads(raw_json)
                    validation_state = reader.get_validation_state()
                    validation_results = reader.get_validation_results()
                    is_embedded = reader.is_embedded()
                    remote_url = reader.get_remote_url()

                    return C2paInspectionResult(
                        sdk_package_version=package_version,
                        native_sdk_version=native_version,
                        outcome="present",
                        trust_mode=trust_mode,
                        network_ocsp_enabled=self._settings.c2pa_allow_network_ocsp,
                        remote_manifest_fetch_enabled=self._settings.c2pa_allow_remote_manifest_fetch,
                        manifest_store=manifest_store if isinstance(manifest_store, dict) else None,
                        validation_state=validation_state,
                        validation_results=(
                            validation_results if isinstance(validation_results, dict) else None
                        ),
                        is_embedded=is_embedded,
                        remote_manifest_url=remote_url,
                        warnings=[],
                    )
        except C2paError.ManifestNotFound:
            return C2paInspectionResult(
                sdk_package_version=package_version,
                native_sdk_version=native_version,
                outcome="not_present",
                trust_mode=trust_mode,
                network_ocsp_enabled=self._settings.c2pa_allow_network_ocsp,
                remote_manifest_fetch_enabled=self._settings.c2pa_allow_remote_manifest_fetch,
            )
        except C2paError.NotSupported as exc:
            return C2paInspectionResult(
                sdk_package_version=package_version,
                native_sdk_version=native_version,
                outcome="unsupported",
                trust_mode=trust_mode,
                network_ocsp_enabled=self._settings.c2pa_allow_network_ocsp,
                remote_manifest_fetch_enabled=self._settings.c2pa_allow_remote_manifest_fetch,
                error_message=_sanitize_sdk_message(str(exc)),
            )
        except C2paError.RemoteManifest as exc:
            return C2paInspectionResult(
                sdk_package_version=package_version,
                native_sdk_version=native_version,
                outcome="unverifiable",
                trust_mode=trust_mode,
                network_ocsp_enabled=self._settings.c2pa_allow_network_ocsp,
                remote_manifest_fetch_enabled=self._settings.c2pa_allow_remote_manifest_fetch,
                error_message=(
                    "Asset references a remote C2PA manifest; external fetching is disabled "
                    f"by privacy policy ({_sanitize_sdk_message(str(exc))})."
                ),
            )
        except (
            C2paError.Decoding,
            C2paError.Json,
            C2paError.Manifest,
            C2paError.Assertion,
            C2paError.AssertionNotFound,
            C2paError.ResourceNotFound,
            C2paError.Encoding,
        ) as exc:
            return C2paInspectionResult(
                sdk_package_version=package_version,
                native_sdk_version=native_version,
                outcome="malformed",
                trust_mode=trust_mode,
                network_ocsp_enabled=self._settings.c2pa_allow_network_ocsp,
                remote_manifest_fetch_enabled=self._settings.c2pa_allow_remote_manifest_fetch,
                error_message=_sanitize_sdk_message(str(exc)),
            )
        except (C2paError.Signature, C2paError.Verify) as exc:
            return C2paInspectionResult(
                sdk_package_version=package_version,
                native_sdk_version=native_version,
                outcome="unverifiable",
                trust_mode=trust_mode,
                network_ocsp_enabled=self._settings.c2pa_allow_network_ocsp,
                remote_manifest_fetch_enabled=self._settings.c2pa_allow_remote_manifest_fetch,
                error_message=_sanitize_sdk_message(str(exc)),
            )
        except C2paError as exc:
            return C2paInspectionResult(
                sdk_package_version=package_version,
                native_sdk_version=native_version,
                outcome="unverifiable",
                trust_mode=trust_mode,
                network_ocsp_enabled=self._settings.c2pa_allow_network_ocsp,
                remote_manifest_fetch_enabled=self._settings.c2pa_allow_remote_manifest_fetch,
                error_message=_sanitize_sdk_message(str(exc)),
            )
        except json.JSONDecodeError:
            return C2paInspectionResult(
                sdk_package_version=package_version,
                native_sdk_version=native_version,
                outcome="malformed",
                trust_mode=trust_mode,
                network_ocsp_enabled=self._settings.c2pa_allow_network_ocsp,
                remote_manifest_fetch_enabled=self._settings.c2pa_allow_remote_manifest_fetch,
                error_message="C2PA manifest store JSON could not be parsed cleanly.",
            )
