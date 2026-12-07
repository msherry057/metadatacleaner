"""Provenance normalization, signature vs. trust separation, and supplementary metadata signals."""

import hashlib
import json
from typing import Any

from app.core.config import Settings
from app.schemas.inspect import FileInfo
from app.schemas.provenance import (
    AiAssertionsSummary,
    CertificateTrustInfo,
    CertificateTrustStatus,
    ImageProvenanceResponse,
    ManifestAssertionSummary,
    ManifestDetails,
    ProvenanceAction,
    ProvenanceEngineInfo,
    ProvenanceIngredient,
    ProvenanceVerificationStatus,
    RevocationCheckMode,
    SignatureInfo,
    SupplementaryMetadataSignal,
    SupplementaryMetadataSignals,
    ValidationCodeEntry,
)
from app.services.c2pa_runner import C2paInspectionResult, C2paRunner
from app.services.exiftool_runner import ExifToolError, ExifToolRunner
from app.services.file_validation import validate_uploaded_image
from app.services.image_inspector import build_inspection_response

MAX_EXTRACTED_ACTIONS = 200
MAX_EXTRACTED_ASSERTIONS = 200
MAX_EXTRACTED_INGREDIENTS = 100
MAX_SINGLE_ASSERTION_BYTES = 64 * 1024

AI_DIGITAL_SOURCE_INDICATORS = (
    "trainedalgorithmicmedia",
    "compositewithtrainedalgorithmicmedia",
    "algorithmicmedia",
    "synthetic",
)

SUPPLEMENTARY_AI_TAG_NAMES = {
    "DigitalSourceType",
    "Prompt",
    "NegativePrompt",
    "Parameters",
    "Model",
    "Sampler",
    "Seed",
    "AI",
    "C2PA",
    "JUMBF",
}

SUPPLEMENTARY_TOOL_TAG_NAMES = {
    "CreatorTool",
    "Software",
    "Artist",
    "Creator",
    "By-line",
    "Credit",
    "HistorySoftwareAgent",
}

STANDARD_LIMITATIONS = [
    "Absence of C2PA Content Credentials does not indicate whether an image is human-created, AI-generated, or altered.",
    "Presence of AI-related assertions reflects declarations embedded in metadata and does not independently prove image origin.",
    "Cryptographic signature validation (mathematical integrity) and certificate trust validation (trust-anchor chain) are evaluated separately.",
]


def _extract_validation_codes(
    validation_results: dict[str, Any] | None,
) -> list[ValidationCodeEntry]:
    if not isinstance(validation_results, dict):
        return []

    active = validation_results.get("activeManifest")
    if not isinstance(active, dict):
        return []

    entries: list[ValidationCodeEntry] = []
    for bucket in ("success", "informational", "failure"):
        raw_items = active.get(bucket)
        if not isinstance(raw_items, list):
            continue
        for item in raw_items:
            if not isinstance(item, dict):
                continue
            code = str(item.get("code") or "").strip()
            if not code:
                continue
            entries.append(
                ValidationCodeEntry(
                    code=code,
                    outcome=bucket,  # type: ignore[arg-type]
                    explanation=str(item["explanation"]).strip()
                    if item.get("explanation")
                    else None,
                    url=str(item["url"]).strip() if item.get("url") else None,
                )
            )
    return entries


def _evaluate_signature_and_trust(
    *,
    c2pa_result: C2paInspectionResult,
    active_manifest: dict[str, Any] | None,
) -> tuple[ProvenanceVerificationStatus, str, SignatureInfo, CertificateTrustInfo]:
    sig_meta = (
        active_manifest.get("signature_info")
        if isinstance(active_manifest, dict) and isinstance(active_manifest.get("signature_info"), dict)
        else {}
    )
    codes = _extract_validation_codes(c2pa_result.validation_results)

    algorithm = str(sig_meta["alg"]).strip() if sig_meta.get("alg") else None
    signed_at = str(sig_meta["time"]).strip() if sig_meta.get("time") else None
    issuer = str(sig_meta["issuer"]).strip() if sig_meta.get("issuer") else None
    subject = str(sig_meta["subject"]).strip() if sig_meta.get("subject") else None
    common_name = (
        str(sig_meta["common_name"]).strip() if sig_meta.get("common_name") else None
    )
    serial_number = (
        str(sig_meta["cert_serial_number"]).strip()
        if sig_meta.get("cert_serial_number")
        else None
    )
    valid_from = (
        str(sig_meta["cert_valid_from"]).strip()
        if sig_meta.get("cert_valid_from")
        else None
    )
    valid_to = (
        str(sig_meta["cert_valid_to"]).strip()
        if sig_meta.get("cert_valid_to")
        else None
    )
    tsa = (
        str(sig_meta["timestamp_authority"]).strip()
        if sig_meta.get("timestamp_authority")
        else None
    )

    if c2pa_result.outcome == "not_present":
        return (
            "not_present",
            "No C2PA Content Credentials or JUMBF manifest were detected in this image.",
            SignatureInfo(status="not_present", claim_signature_valid=False, data_hash_valid=None),
            CertificateTrustInfo(
                trust_status="not_present",
                trust_mode=c2pa_result.trust_mode,
                revocation_status="not_applicable",
                network_ocsp_enabled=c2pa_result.network_ocsp_enabled,
                remote_manifest_fetch_enabled=c2pa_result.remote_manifest_fetch_enabled,
            ),
        )

    if c2pa_result.outcome == "malformed":
        return (
            "malformed",
            "Embedded C2PA data is structurally malformed and could not be decoded safely.",
            SignatureInfo(status="unverifiable", claim_signature_valid=False, data_hash_valid=None),
            CertificateTrustInfo(
                trust_status="unverifiable",
                trust_mode=c2pa_result.trust_mode,
                revocation_status="unavailable",
                network_ocsp_enabled=c2pa_result.network_ocsp_enabled,
                remote_manifest_fetch_enabled=c2pa_result.remote_manifest_fetch_enabled,
            ),
        )

    if c2pa_result.outcome == "unsupported":
        return (
            "unsupported",
            "The uploaded image format or manifest encoding is not supported by the installed C2PA reader.",
            SignatureInfo(status="unverifiable", claim_signature_valid=False, data_hash_valid=None),
            CertificateTrustInfo(
                trust_status="unverifiable",
                trust_mode=c2pa_result.trust_mode,
                revocation_status="unavailable",
                network_ocsp_enabled=c2pa_result.network_ocsp_enabled,
                remote_manifest_fetch_enabled=c2pa_result.remote_manifest_fetch_enabled,
            ),
        )

    if c2pa_result.outcome == "unverifiable":
        return (
            "unverifiable",
            "A provenance claim was referenced or encountered, but verification could not be completed offline.",
            SignatureInfo(status="unverifiable", claim_signature_valid=False, data_hash_valid=None),
            CertificateTrustInfo(
                trust_status="unverifiable",
                trust_mode=c2pa_result.trust_mode,
                revocation_status="unavailable",
                network_ocsp_enabled=c2pa_result.network_ocsp_enabled,
                remote_manifest_fetch_enabled=c2pa_result.remote_manifest_fetch_enabled,
            ),
        )

    success_codes = {entry.code for entry in codes if entry.outcome == "success"}
    info_codes = {entry.code for entry in codes if entry.outcome == "informational"}
    failure_codes = {entry.code for entry in codes if entry.outcome == "failure"}

    has_hash_mismatch = any(
        code.endswith(".mismatch") and ("Hash" in code or "hash" in code)
        for code in failure_codes
    )
    has_hash_match = any(
        code.endswith(".match") and ("Hash" in code or "hash" in code)
        for code in success_codes
    )
    data_hash_valid: bool | None = (
        False if has_hash_mismatch else (True if has_hash_match else None)
    )

    signature_failure_codes = {
        code
        for code in failure_codes
        if code.startswith("claimSignature.") and code != "claimSignature.expired"
    } | {
        code
        for code in failure_codes
        if code.startswith("claim.") or code.startswith("assertion.")
    }

    claim_signature_valid = (
        "claimSignature.validated" in success_codes
        and not any(
            code in failure_codes
            for code in (
                "claimSignature.mismatch",
                "claimSignature.invalid",
                "claimSignature.outsideValidity",
            )
        )
    )

    if "signingCredential.revoked" in failure_codes or "signingCredential.ocsp.revoked" in failure_codes:
        revocation_status: RevocationCheckMode = "revoked"
    elif "signingCredential.ocsp.skipped" in info_codes:
        revocation_status = "ocsp_skipped_offline"
    elif any(code.startswith("signingCredential.ocsp.validated") for code in success_codes):
        revocation_status = (
            "network_ocsp_checked"
            if c2pa_result.network_ocsp_enabled
            else "stapled_ocsp_checked"
        )
    elif any("ocsp.inaccessible" in code or "ocsp.error" in code for code in info_codes | failure_codes):
        revocation_status = "unavailable"
    else:
        revocation_status = "unavailable"

    trust_status: CertificateTrustStatus
    if revocation_status == "revoked":
        trust_status = "revoked"
    elif "signingCredential.expired" in failure_codes or "claimSignature.expired" in failure_codes:
        trust_status = "expired"
    elif "signingCredential.untrusted" in failure_codes:
        trust_status = "untrusted"
    elif c2pa_result.trust_mode == "trust_verification_disabled":
        trust_status = "not_checked"
    elif "signingCredential.trusted" in success_codes or c2pa_result.validation_state == "Trusted":
        trust_status = "trusted"
    elif any(code.startswith("signingCredential.") for code in failure_codes):
        trust_status = "unverifiable"
    else:
        trust_status = "not_checked"

    sig_intact = claim_signature_valid and (data_hash_valid is not False) and not signature_failure_codes
    sig_status = "valid" if sig_intact else "invalid"

    if not sig_intact or c2pa_result.validation_state == "Invalid":
        if revocation_status == "revoked":
            verdict_status: ProvenanceVerificationStatus = "invalid"
            verdict_summary = (
                "Manifest signature or hash verified structurally, but the signing certificate "
                "was flagged as revoked."
            )
        elif trust_status == "expired" and data_hash_valid is not False:
            if claim_signature_valid:
                verdict_status = "unverifiable"
                verdict_summary = (
                    "Cryptographic signature and content hash match, but the signing certificate "
                    "is expired without a valid trusted timestamp proving signing time."
                )
            else:
                verdict_status = "invalid"
                verdict_summary = (
                    "Asset content hash matches, but signature verification rejected the expired "
                    "signing certificate (no valid trusted timestamp within certificate validity)."
                )
        elif data_hash_valid is False:
            verdict_status = "invalid"
            verdict_summary = (
                "C2PA manifest signature is invalidated because image content or bound assertions "
                "do not match the signed asset hash (tampered or modified after signing)."
            )
        else:
            verdict_status = "invalid"
            verdict_summary = (
                "C2PA manifest validation failed cryptographic signature or claim integrity checks."
            )
    elif trust_status == "revoked":
        verdict_status = "invalid"
        verdict_summary = (
            "Cryptographic signature is intact, but the signing certificate is revoked."
        )
    elif trust_status == "expired":
        verdict_status = "unverifiable"
        verdict_summary = (
            "Cryptographic signature and hash binding are valid, but the signing certificate has expired."
        )
    elif trust_status == "trusted":
        verdict_status = "valid_trusted"
        verdict_summary = (
            "C2PA cryptographic signature and asset hash binding are valid, and the signing "
            "certificate chains to a trusted root anchor."
        )
    elif trust_status in {"untrusted", "not_checked"}:
        verdict_status = "valid_untrusted"
        verdict_summary = (
            "C2PA cryptographic signature and asset hash binding are valid, but the signing "
            "certificate is not anchored in the configured trust list."
            if trust_status == "untrusted"
            else "C2PA cryptographic signature and asset hash binding are valid; certificate trust validation was skipped."
        )
    else:
        verdict_status = "unverifiable"
        verdict_summary = (
            "C2PA manifest is present, but verification could not establish a complete trust verdict."
        )

    return (
        verdict_status,
        verdict_summary,
        SignatureInfo(
            status=sig_status,
            claim_signature_valid=claim_signature_valid,
            data_hash_valid=data_hash_valid,
            algorithm=algorithm,
            signed_at=signed_at,
            timestamp_authority=tsa,
        ),
        CertificateTrustInfo(
            trust_status=trust_status,
            trust_mode=c2pa_result.trust_mode,
            revocation_status=revocation_status,
            network_ocsp_enabled=c2pa_result.network_ocsp_enabled,
            remote_manifest_fetch_enabled=c2pa_result.remote_manifest_fetch_enabled,
            issuer=issuer,
            subject=subject,
            common_name=common_name,
            serial_number=serial_number,
            valid_from=valid_from,
            valid_to=valid_to,
            validation_codes=codes,
        ),
    )


def _format_software_agent(agent: Any) -> str | None:
    if isinstance(agent, str):
        return agent.strip() or None
    if isinstance(agent, dict):
        name = str(agent.get("name") or "").strip()
        version = str(agent.get("version") or "").strip()
        if name and version:
            return f"{name} ({version})"
        return name or version or None
    return None


def _extract_creators(assertions: list[dict[str, Any]]) -> list[str]:
    creators: list[str] = []

    def _add_creator(val: str | None) -> None:
        if val and val not in creators:
            creators.append(val)

    for assertion in assertions:
        label = str(assertion.get("label") or "")
        data = assertion.get("data")
        if not isinstance(data, dict):
            continue
        if label in {"stds.schema-org.CreativeWork", "c2pa.author"} or "CreativeWork" in label:
            for key in ("author", "creator", "creators"):
                raw = data.get(key)
                if isinstance(raw, list):
                    for item in raw:
                        if isinstance(item, dict):
                            _add_creator(
                                str(item.get("name") or item.get("@id") or "").strip() or None
                            )
                        elif isinstance(item, str):
                            _add_creator(item.strip() or None)
                elif isinstance(raw, dict):
                    _add_creator(str(raw.get("name") or "").strip() or None)
                elif isinstance(raw, str):
                    _add_creator(raw.strip() or None)
    return creators


def _evaluate_ingredient_status(
    ingredient: dict[str, Any],
    *,
    ingredient_deltas: list[dict[str, Any]],
) -> tuple[ProvenanceVerificationStatus, list[ValidationCodeEntry]]:
    ing_manifest_id = ingredient.get("active_manifest")
    validation_obj = ingredient.get("validation_results")
    codes = _extract_validation_codes(
        validation_obj if isinstance(validation_obj, dict) else None
    )

    # Merge any trust/ingredient deltas from the parent manifest validation_results
    for delta in ingredient_deltas:
        if not isinstance(delta, dict):
            continue
        deltas = delta.get("validationDeltas")
        if not isinstance(deltas, dict):
            continue
        matched = False
        if ing_manifest_id:
            for bucket in ("success", "informational", "failure"):
                for item in deltas.get(bucket, []) or []:
                    if isinstance(item, dict) and ing_manifest_id in str(item.get("url") or ""):
                        matched = True
                        break
                if matched:
                    break
        if matched:
            for bucket in ("success", "informational", "failure"):
                for item in deltas.get(bucket, []) or []:
                    if not isinstance(item, dict) or not item.get("code"):
                        continue
                    code_str = str(item["code"]).strip()
                    codes = [
                        c for c in codes
                        if not (c.code == code_str and c.outcome != bucket)
                    ]
                    if not any(c.code == code_str and c.outcome == bucket for c in codes):
                        codes.append(
                            ValidationCodeEntry(
                                code=code_str,
                                outcome=bucket,  # type: ignore[arg-type]
                                explanation=str(item["explanation"]).strip()
                                if item.get("explanation")
                                else None,
                                url=str(item["url"]).strip() if item.get("url") else None,
                            )
                        )

    if not ing_manifest_id and not codes:
        return "not_present", []

    failure_codes = {c.code for c in codes if c.outcome == "failure"}
    success_codes = {c.code for c in codes if c.outcome == "success"}

    if any(
        c.endswith(".mismatch") or c.startswith("claim.") or c == "signingCredential.revoked"
        for c in failure_codes
    ):
        return "invalid", codes
    if "signingCredential.expired" in failure_codes or "claimSignature.expired" in failure_codes:
        return "unverifiable", codes
    if "signingCredential.trusted" in success_codes:
        return "valid_trusted", codes
    if "signingCredential.untrusted" in failure_codes and "claimSignature.validated" in success_codes:
        return "valid_untrusted", codes
    if "claimSignature.validated" in success_codes:
        return "valid_untrusted", codes
    return "unverifiable", codes


def _extract_manifest_details(
    *,
    c2pa_result: C2paInspectionResult,
    settings: Settings,
    warnings: list[str],
) -> ManifestDetails | None:
    store = c2pa_result.manifest_store
    if not isinstance(store, dict):
        return None

    active_id = store.get("active_manifest")
    manifests = store.get("manifests")
    if not isinstance(manifests, dict):
        manifests = {}

    active_manifest = manifests.get(active_id) if isinstance(active_id, str) else None
    if not isinstance(active_manifest, dict):
        active_manifest = {}

    # Claim generators & software agents
    software_agents: list[str] = []
    claim_generator_str: str | None = None
    cg_info = active_manifest.get("claim_generator_info")
    if isinstance(cg_info, list) and cg_info:
        formatted_cgs = [
            _format_software_agent(item) for item in cg_info
        ]
        clean_cgs = [item for item in formatted_cgs if item]
        if clean_cgs:
            claim_generator_str = ", ".join(clean_cgs)
            for item in clean_cgs:
                if item not in software_agents:
                    software_agents.append(item)
    elif isinstance(active_manifest.get("claim_generator"), str):
        claim_generator_str = active_manifest["claim_generator"].strip() or None
        if claim_generator_str:
            software_agents.append(claim_generator_str)

    raw_assertions = active_manifest.get("assertions")
    assertion_dicts = (
        [item for item in raw_assertions if isinstance(item, dict)]
        if isinstance(raw_assertions, list)
        else []
    )
    creators = _extract_creators(assertion_dicts)

    actions: list[ProvenanceAction] = []
    digital_source_types: list[str] = []
    training_mining_prefs: list[dict[str, Any]] = []
    generative_indicators: list[str] = []
    assertions_summary: list[ManifestAssertionSummary] = []

    for assertion in assertion_dicts[:MAX_EXTRACTED_ASSERTIONS]:
        label = str(assertion.get("label") or "").strip()
        kind = str(assertion.get("kind")).strip() if assertion.get("kind") else None
        data = assertion.get("data")
        bounded_data = data
        try:
            if len(json.dumps(data).encode("utf-8")) > MAX_SINGLE_ASSERTION_BYTES:
                bounded_data = {
                    "_truncated": True,
                    "reason": f"Assertion payload exceeded {MAX_SINGLE_ASSERTION_BYTES} bytes.",
                }
        except (TypeError, ValueError):
            bounded_data = None
        assertions_summary.append(
            ManifestAssertionSummary(label=label, kind=kind, data=bounded_data)
        )

        if label in {"c2pa.actions", "c2pa.actions.v2"} and isinstance(data, dict):
            raw_actions = data.get("actions")
            if isinstance(raw_actions, list):
                for act in raw_actions[:MAX_EXTRACTED_ACTIONS]:
                    if not isinstance(act, dict):
                        continue
                    action_name = str(act.get("action") or "").strip()
                    if not action_name:
                        continue
                    agent_str = _format_software_agent(act.get("softwareAgent"))
                    if agent_str and agent_str not in software_agents:
                        software_agents.append(agent_str)
                    dst = (
                        str(act.get("digitalSourceType")).strip()
                        if act.get("digitalSourceType")
                        else None
                    )
                    if dst:
                        if dst not in digital_source_types:
                            digital_source_types.append(dst)
                        lowered_dst = dst.lower()
                        if any(ind in lowered_dst for ind in AI_DIGITAL_SOURCE_INDICATORS):
                            if dst not in generative_indicators:
                                generative_indicators.append(dst)
                    actions.append(
                        ProvenanceAction(
                            action=action_name,
                            when=str(act.get("when")).strip() if act.get("when") else None,
                            software_agent=agent_str,
                            digital_source_type=dst,
                            description=str(act.get("description")).strip()
                            if act.get("description")
                            else None,
                            parameters=act.get("parameters")
                            if isinstance(act.get("parameters"), dict)
                            else {},
                        )
                    )

        if "training-mining" in label.lower() and isinstance(data, dict):
            training_mining_prefs.append({"label": label, "entries": data})

    if len(assertion_dicts) > MAX_EXTRACTED_ASSERTIONS:
        warnings.append(
            f"Manifest assertions exceeded {MAX_EXTRACTED_ASSERTIONS} entries and were truncated."
        )

    ingredient_deltas = (
        c2pa_result.validation_results.get("ingredientDeltas")
        if isinstance(c2pa_result.validation_results, dict)
        and isinstance(c2pa_result.validation_results.get("ingredientDeltas"), list)
        else []
    )
    ingredients: list[ProvenanceIngredient] = []
    ingredients_truncated = False
    max_depth = settings.c2pa_max_ingredient_depth

    visited_manifests: set[str] = set()
    if isinstance(active_id, str):
        visited_manifests.add(active_id)

    def _collect_ingredients(
        raw_list: Any,
        *,
        depth: int,
        deltas: list[dict[str, Any]],
    ) -> None:
        nonlocal ingredients_truncated
        if not isinstance(raw_list, list):
            return
        if depth > max_depth:
            if raw_list:
                ingredients_truncated = True
            return

        for ing in raw_list:
            if not isinstance(ing, dict):
                continue
            if len(ingredients) >= MAX_EXTRACTED_INGREDIENTS:
                ingredients_truncated = True
                return

            ing_status, ing_codes = _evaluate_ingredient_status(
                ing,
                ingredient_deltas=deltas,
            )
            ing_manifest_id = (
                str(ing.get("active_manifest")).strip()
                if ing.get("active_manifest")
                else None
            )
            ingredients.append(
                ProvenanceIngredient(
                    title=str(ing.get("title")).strip() if ing.get("title") else None,
                    format=str(ing.get("format")).strip() if ing.get("format") else None,
                    relationship=str(ing.get("relationship")).strip()
                    if ing.get("relationship")
                    else None,
                    instance_id=str(ing.get("instance_id")).strip()
                    if ing.get("instance_id")
                    else None,
                    active_manifest_id=ing_manifest_id,
                    has_manifest=bool(ing_manifest_id),
                    depth=depth,
                    validation_status=ing_status,
                    validation_codes=ing_codes,
                )
            )

            if (
                ing_manifest_id
                and ing_manifest_id not in visited_manifests
                and isinstance(manifests.get(ing_manifest_id), dict)
            ):
                visited_manifests.add(ing_manifest_id)
                nested_manifest = manifests[ing_manifest_id]
                _collect_ingredients(
                    nested_manifest.get("ingredients"),
                    depth=depth + 1,
                    deltas=[],
                )

    _collect_ingredients(
        active_manifest.get("ingredients"),
        depth=1,
        deltas=ingredient_deltas,
    )
    if ingredients_truncated:
        warnings.append(
            f"Manifest ingredients exceeded safe depth ({max_depth}) or item limit ({MAX_EXTRACTED_INGREDIENTS}) and were truncated."
        )

    has_ai_declarations = bool(generative_indicators or training_mining_prefs)
    ai_assertions = AiAssertionsSummary(
        has_ai_declarations=has_ai_declarations,
        digital_source_types=digital_source_types,
        training_mining_preferences=training_mining_prefs,
        generative_software_indicators=generative_indicators,
        interpretation_note=(
            "Assertions reflect manifest declarations embedded by signing software and do not "
            "independently prove whether an image is AI-generated or human-created."
        ),
    )

    serialized_store = json.dumps(store)
    raw_manifest_truncated = len(serialized_store.encode("utf-8")) > settings.c2pa_max_raw_manifest_bytes
    if raw_manifest_truncated:
        warnings.append(
            f"Raw manifest store exceeded {settings.c2pa_max_raw_manifest_bytes} bytes and was omitted from payload."
        )

    claim_version = (
        active_manifest.get("claim_version")
        if isinstance(active_manifest.get("claim_version"), int)
        else None
    )

    return ManifestDetails(
        active_manifest_id=active_id if isinstance(active_id, str) else None,
        manifest_count=len(manifests),
        title=str(active_manifest.get("title")).strip()
        if active_manifest.get("title")
        else None,
        format=str(active_manifest.get("format")).strip()
        if active_manifest.get("format")
        else None,
        claim_version=claim_version,
        claim_generator=claim_generator_str,
        software_agents=software_agents,
        creators=creators,
        actions=actions,
        ai_assertions=ai_assertions,
        ingredients=ingredients,
        ingredients_truncated=ingredients_truncated,
        assertions=assertions_summary,
        raw_manifest_truncated=raw_manifest_truncated,
        raw_manifest_store=None if raw_manifest_truncated else store,
    )


def _extract_supplementary_metadata_signals(
    *,
    validated_data: bytes,
    safe_extension: str,
    validated_filename: str,
    validated_mime: str,
    validated_format: Any,
    settings: Settings,
) -> tuple[SupplementaryMetadataSignals, int | None, int | None]:
    """Use ExifTool read-only to gather optional descriptive hints & pixel dimensions."""
    try:
        runner = ExifToolRunner(settings)
        raw_result = runner.extract_metadata(
            content=validated_data,
            safe_extension=safe_extension,
        )
        validated_obj = validate_uploaded_image(
            raw_filename=validated_filename,
            data=validated_data,
            max_upload_size_bytes=settings.max_upload_size_bytes,
        )
        inspection = build_inspection_response(
            validated=validated_obj,
            exiftool_result=raw_result,
        )
    except ExifToolError:
        return (
            SupplementaryMetadataSignals(
                checked=False,
                signals=[],
                note=(
                    "ExifTool supplementary metadata inspection was unavailable; "
                    "cryptographic C2PA evaluation above is unaffected."
                ),
            ),
            None,
            None,
        )

    signals: list[SupplementaryMetadataSignal] = []
    for tag in inspection.raw_tags:
        lowered_name = tag.name.lower()
        lowered_group = tag.group.lower()
        if tag.name in SUPPLEMENTARY_AI_TAG_NAMES or "digitalsource" in lowered_name:
            category = "ai_or_source_type"
        elif "jumbf" in lowered_group or "c2pa" in lowered_group or "c2pa" in lowered_name:
            category = "c2pa_or_jumbf_tag"
        elif tag.name in SUPPLEMENTARY_TOOL_TAG_NAMES:
            category = "creator_or_tool"
        else:
            continue

        signals.append(
            SupplementaryMetadataSignal(
                group=tag.group,
                name=tag.name,
                qualified_name=tag.qualified_name,
                value=tag.value,
                category=category,
            )
        )

    return (
        SupplementaryMetadataSignals(
            checked=True,
            signals=signals,
            note=(
                "Descriptive XMP/IPTC/PNG/JUMBF signals extracted read-only via ExifTool "
                "for context only; these fields are unsigned and do not prove origin or authenticity."
            ),
        ),
        inspection.file.width,
        inspection.file.height,
    )


def inspect_image_provenance(
    *,
    raw_filename: str | None,
    data: bytes,
    settings: Settings,
) -> ImageProvenanceResponse:
    """Validate an uploaded image, inspect & verify C2PA credentials, and gather safe context."""
    validated = validate_uploaded_image(
        raw_filename=raw_filename,
        data=data,
        max_upload_size_bytes=settings.max_upload_size_bytes,
    )
    sha256_digest = hashlib.sha256(validated.content).hexdigest()

    c2pa_runner = C2paRunner(settings)
    c2pa_result = c2pa_runner.inspect_bytes(
        content=validated.content,
        mime_type=validated.mime_type,
    )

    warnings: list[str] = list(c2pa_result.warnings or [])
    if c2pa_result.error_message:
        warnings.append(c2pa_result.error_message)

    store = c2pa_result.manifest_store
    active_manifest: dict[str, Any] | None = None
    if isinstance(store, dict) and isinstance(store.get("manifests"), dict):
        active_id = store.get("active_manifest")
        if isinstance(active_id, str) and isinstance(store["manifests"].get(active_id), dict):
            active_manifest = store["manifests"][active_id]

    verification_status, verdict_summary, sig_info, trust_info = _evaluate_signature_and_trust(
        c2pa_result=c2pa_result,
        active_manifest=active_manifest,
    )

    manifest_details = (
        _extract_manifest_details(
            c2pa_result=c2pa_result,
            settings=settings,
            warnings=warnings,
        )
        if c2pa_result.outcome == "present"
        else None
    )

    supplementary, width, height = _extract_supplementary_metadata_signals(
        validated_data=validated.content,
        safe_extension=validated.safe_extension,
        validated_filename=validated.filename,
        validated_mime=validated.mime_type,
        validated_format=validated.detected_format,
        settings=settings,
    )

    limitations = list(STANDARD_LIMITATIONS)
    if not settings.c2pa_allow_network_ocsp or not settings.c2pa_allow_remote_manifest_fetch:
        limitations.append(
            "Remote manifest fetching and live online OCSP revocation checks are disabled by default to prevent outbound metadata leakage."
        )

    c2pa_present = c2pa_result.outcome in {"present", "malformed", "unverifiable"}

    engine_status = "partial_warnings" if warnings else "ok"

    return ImageProvenanceResponse(
        status="partial" if warnings else "ok",
        engine=ProvenanceEngineInfo(
            version=c2pa_result.sdk_package_version,
            sdk_version=c2pa_result.native_sdk_version,
            status=engine_status,
        ),
        file=FileInfo(
            filename=validated.filename,
            declared_extension=validated.declared_extension,
            detected_format=validated.detected_format,
            mime_type=validated.mime_type,
            size_bytes=validated.size_bytes,
            width=width,
            height=height,
        ),
        sha256=sha256_digest,
        c2pa_present=c2pa_present,
        is_embedded=c2pa_result.is_embedded,
        remote_manifest_url=c2pa_result.remote_manifest_url,
        verification_status=verification_status,
        verdict_summary=verdict_summary,
        signature=sig_info,
        certificate_trust=trust_info,
        manifest=manifest_details,
        supplementary_metadata_signals=supplementary,
        warnings=warnings,
        limitations=limitations,
    )
