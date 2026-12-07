"""Automated tests for Stage 6 C2PA and provenance verification (POST /api/v1/provenance/inspect).

Tests are explicitly grouped into:
1. Real cryptographic C2PA SDK tests (signing and verifying via c2pa.Builder / c2pa.Signer / c2pa.Reader).
2. Controlled/mocked SDK scenarios (revocation codes, remote manifest block, unavailable SDK).
3. Validation, truncation bounds, privacy defaults, and UploadFile lifecycle tests.
"""

import asyncio
import datetime
import hashlib
from io import BytesIO
import json
from pathlib import Path
import time
from unittest.mock import AsyncMock, patch

from c2pa import Builder, C2paError, C2paSigningAlg, Context, Signer
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
from fastapi import HTTPException, Response
from fastapi.testclient import TestClient
import pytest
from starlette.datastructures import UploadFile as StarletteUploadFile

from app.api.routes.provenance import inspect_provenance
from app.core.config import Settings
from app.main import create_app
from app.services.c2pa_runner import (
    C2paInspectionResult,
    C2paRunner,
    C2paUnavailableError,
    build_c2pa_settings_dict,
)
from tests.fixtures import build_minimal_png, build_png_with_metadata, build_scannable_jpeg


def _build_test_pki(
    *,
    lifetime_seconds: int = 86400,
    not_valid_after: datetime.datetime | None = None,
) -> tuple[str, str, ec.EllipticCurvePrivateKey]:
    """Generate an ephemeral test Root CA + C2PA-compliant leaf signing keypair in memory."""
    now = datetime.datetime.now(datetime.timezone.utc)
    ca_key = ec.generate_private_key(ec.SECP256R1())
    ca_name = x509.Name(
        [
            x509.NameAttribute(NameOID.COUNTRY_NAME, "US"),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "MetadataRemoverLab Test CA"),
            x509.NameAttribute(NameOID.COMMON_NAME, "MetadataRemoverLab Test Root CA"),
        ]
    )
    ca_cert = (
        x509.CertificateBuilder()
        .subject_name(ca_name)
        .issuer_name(ca_name)
        .public_key(ca_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=5))
        .not_valid_after(now + datetime.timedelta(days=30))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()),
            critical=False,
        )
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()),
            critical=False,
        )
        .add_extension(
            x509.KeyUsage(
                digital_signature=False,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=True,
                crl_sign=True,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .sign(ca_key, hashes.SHA256())
    )

    leaf_key = ec.generate_private_key(ec.SECP256R1())
    leaf_name = x509.Name(
        [
            x509.NameAttribute(NameOID.COUNTRY_NAME, "US"),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "MetadataRemoverLab Test Studio"),
            x509.NameAttribute(NameOID.COMMON_NAME, "MRL Leaf Signer"),
        ]
    )
    leaf_not_after = (
        not_valid_after.astimezone(datetime.timezone.utc).replace(microsecond=0)
        if not_valid_after is not None
        else now + datetime.timedelta(seconds=lifetime_seconds)
    )
    leaf_cert = (
        x509.CertificateBuilder()
        .subject_name(leaf_name)
        .issuer_name(ca_name)
        .public_key(leaf_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=5))
        .not_valid_after(leaf_not_after)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(leaf_key.public_key()),
            critical=False,
        )
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_subject_key_identifier(
                ca_cert.extensions.get_extension_for_class(x509.SubjectKeyIdentifier).value
            ),
            critical=False,
        )
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=False,
                crl_sign=False,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(
            x509.ExtendedKeyUsage(
                [
                    ExtendedKeyUsageOID.EMAIL_PROTECTION,
                    x509.ObjectIdentifier("1.3.6.1.5.5.7.3.36"),
                ]
            ),
            critical=False,
        )
        .sign(ca_key, hashes.SHA256())
    )

    ca_pem = ca_cert.public_bytes(serialization.Encoding.PEM).decode("utf-8")
    chain_pem = leaf_cert.public_bytes(serialization.Encoding.PEM).decode("utf-8") + ca_pem
    return ca_pem, chain_pem, leaf_key


def _sign_jpeg_fixture(
    raw_jpeg: bytes,
    *,
    chain_pem: str,
    leaf_key: ec.EllipticCurvePrivateKey,
    manifest_def: dict,
    ingredient_jpeg: bytes | None = None,
    ingredient_meta: dict | None = None,
    verify_after_sign: bool = True,
) -> bytes:
    def sign_callback(data: bytes) -> bytes:
        return leaf_key.sign(data, ec.ECDSA(hashes.SHA256()))

    settings_dict = {
        "version": 1,
        "verify": {"verify_after_sign": verify_after_sign},
    }
    with Signer.from_callback(sign_callback, C2paSigningAlg.ES256, chain_pem) as signer:
        with Context.from_dict(settings_dict, signer=signer) as sign_ctx:
            with Builder.from_json(json.dumps(manifest_def), context=sign_ctx) as builder:
                if ingredient_jpeg is not None:
                    builder.add_ingredient(
                        json.dumps(
                            ingredient_meta
                            or {
                                "title": "parent_source.jpg",
                                "relationship": "parentOf",
                                "label": "parent-ing",
                            }
                        ),
                        "image/jpeg",
                        BytesIO(ingredient_jpeg),
                    )
                output = BytesIO()
                builder.sign("image/jpeg", BytesIO(raw_jpeg), output)
                return output.getvalue()


@pytest.fixture
def client() -> TestClient:
    settings = Settings(
        environment="development",
        max_upload_size_bytes=25 * 1024 * 1024,
        exiftool_timeout_seconds=15,
    )
    return TestClient(create_app(settings=settings))


# ---------------------------------------------------------------------------
# 1. Real cryptographic C2PA SDK verification tests
# ---------------------------------------------------------------------------


def test_real_image_without_c2pa_credentials_reports_not_present(client: TestClient) -> None:
    """1. Image without C2PA credentials returns not_present (never invalid)."""
    jpeg_bytes = build_scannable_jpeg(include_exif=True)
    expected_sha256 = hashlib.sha256(jpeg_bytes).hexdigest()

    response = client.post(
        "/api/v1/provenance/inspect",
        files={"file": ("plain_photo.jpg", jpeg_bytes, "image/jpeg")},
    )
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"

    body = response.json()
    assert body["sha256"] == expected_sha256
    assert body["c2pa_present"] is False
    assert body["verification_status"] == "not_present"
    assert body["signature"]["status"] == "not_present"
    assert body["signature"]["claim_signature_valid"] is False
    assert body["certificate_trust"]["trust_status"] == "not_present"
    assert body["manifest"] is None
    assert any("does not indicate" in item for item in body["limitations"])
    assert hashlib.sha256(jpeg_bytes).hexdigest() == expected_sha256


def test_real_c2pa_valid_signature_trusted_and_untrusted_separation(tmp_path: Path) -> None:
    """2 & 3. Real C2PA signed JPEG separates cryptographic signature validity from trust anchor evaluation."""
    ca_pem, chain_pem, leaf_key = _build_test_pki()
    raw_jpeg = build_scannable_jpeg(include_exif=False)
    signed_jpeg = _sign_jpeg_fixture(
        raw_jpeg,
        chain_pem=chain_pem,
        leaf_key=leaf_key,
        manifest_def={
            "claim_generator_info": [{"name": "MRL Camera", "version": "1.2.0"}],
            "title": "signed_camera.jpg",
            "assertions": [
                {
                    "label": "c2pa.actions",
                    "data": {
                        "actions": [
                            {
                                "action": "c2pa.created",
                                "digitalSourceType": "http://cv.iptc.org/newscodes/digitalsourcetype/digitalCapture",
                            }
                        ]
                    },
                }
            ],
        },
    )

    # 2. Trusted CA configured offline -> valid_trusted
    ca_file = tmp_path / "test_ca.pem"
    ca_file.write_text(ca_pem, encoding="utf-8")
    trusted_client = TestClient(
        create_app(
            settings=Settings(
                environment="development",
                c2pa_verify_trust=True,
                c2pa_trust_anchors_path=str(ca_file),
            )
        )
    )
    resp_trusted = trusted_client.post(
        "/api/v1/provenance/inspect",
        files={"file": ("trusted.jpg", signed_jpeg, "image/jpeg")},
    )
    assert resp_trusted.status_code == 200
    trusted_body = resp_trusted.json()
    assert trusted_body["c2pa_present"] is True
    assert trusted_body["verification_status"] == "valid_trusted"
    assert trusted_body["signature"]["status"] == "valid"
    assert trusted_body["signature"]["claim_signature_valid"] is True
    assert trusted_body["signature"]["data_hash_valid"] is True
    assert trusted_body["signature"]["algorithm"] == "Es256"
    assert trusted_body["certificate_trust"]["trust_status"] == "trusted"
    assert trusted_body["certificate_trust"]["trust_mode"] == "offline_configured_anchors"
    assert trusted_body["certificate_trust"]["revocation_status"] == "ocsp_skipped_offline"
    assert trusted_body["certificate_trust"]["network_ocsp_enabled"] is False
    assert trusted_body["certificate_trust"]["remote_manifest_fetch_enabled"] is False

    # 3. Same signed image WITHOUT our test CA -> valid_untrusted (NOT invalid!)
    untrusted_client = TestClient(
        create_app(
            settings=Settings(
                environment="development",
                c2pa_verify_trust=True,
                c2pa_trust_anchors_path=None,
            )
        )
    )
    resp_untrusted = untrusted_client.post(
        "/api/v1/provenance/inspect",
        files={"file": ("untrusted.jpg", signed_jpeg, "image/jpeg")},
    )
    assert resp_untrusted.status_code == 200
    untrusted_body = resp_untrusted.json()
    assert untrusted_body["c2pa_present"] is True
    assert untrusted_body["verification_status"] == "valid_untrusted"
    assert untrusted_body["signature"]["status"] == "valid"
    assert untrusted_body["signature"]["claim_signature_valid"] is True
    assert untrusted_body["signature"]["data_hash_valid"] is True
    assert untrusted_body["certificate_trust"]["trust_status"] == "untrusted"
    assert untrusted_body["certificate_trust"]["trust_mode"] == "default_sdk_trust"


def test_real_c2pa_tampered_image_triggers_invalid_hash_binding(tmp_path: Path) -> None:
    """4. Flipping a byte in the JPEG image payload invalidates asset hash binding."""
    ca_pem, chain_pem, leaf_key = _build_test_pki()
    ca_file = tmp_path / "ca.pem"
    ca_file.write_text(ca_pem, encoding="utf-8")

    signed_jpeg = _sign_jpeg_fixture(
        build_scannable_jpeg(include_exif=False),
        chain_pem=chain_pem,
        leaf_key=leaf_key,
        manifest_def={
            "claim_generator_info": [{"name": "MRL Signer", "version": "1.0"}],
            "title": "tamper_target.jpg",
            "assertions": [
                {
                    "label": "c2pa.actions",
                    "data": {
                        "actions": [
                            {
                                "action": "c2pa.created",
                                "digitalSourceType": "http://cv.iptc.org/newscodes/digitalsourcetype/digitalCapture",
                            }
                        ]
                    },
                }
            ],
        },
    )

    tampered = bytearray(signed_jpeg)
    tampered[-4] ^= 0xFF

    test_client = TestClient(
        create_app(
            settings=Settings(
                environment="development",
                c2pa_verify_trust=True,
                c2pa_trust_anchors_path=str(ca_file),
            )
        )
    )
    response = test_client.post(
        "/api/v1/provenance/inspect",
        files={"file": ("tampered.jpg", bytes(tampered), "image/jpeg")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["c2pa_present"] is True
    assert body["verification_status"] == "invalid"
    assert body["signature"]["status"] == "invalid"
    assert body["signature"]["claim_signature_valid"] is True
    assert body["signature"]["data_hash_valid"] is False
    failure_codes = {
        entry["code"]
        for entry in body["certificate_trust"]["validation_codes"]
        if entry["outcome"] == "failure"
    }
    assert "assertion.dataHash.mismatch" in failure_codes


def test_real_c2pa_expired_certificate_detected(tmp_path: Path) -> None:
    """5. Real asset signed with a short-lived certificate reports expired after validity lapses."""
    # X.509 UTCTime has 1-second resolution; pick a whole-second notAfter >=2s ahead so signing
    # succeeds deterministically, then wait strictly past notAfter + 2s before verifying.
    target_not_after = (
        datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
        + datetime.timedelta(seconds=3)
    )
    ca_pem, chain_pem, leaf_key = _build_test_pki(not_valid_after=target_not_after)
    ca_file = tmp_path / "exp_ca.pem"
    ca_file.write_text(ca_pem, encoding="utf-8")
    leaf_not_after = x509.load_pem_x509_certificate(chain_pem.encode("utf-8")).not_valid_after_utc

    signed_jpeg = _sign_jpeg_fixture(
        build_scannable_jpeg(include_exif=False),
        chain_pem=chain_pem,
        leaf_key=leaf_key,
        manifest_def={
            "claim_generator_info": [{"name": "MRL Ephemeral Signer", "version": "1.0"}],
            "title": "short_lived.jpg",
            "assertions": [
                {
                    "label": "c2pa.actions",
                    "data": {
                        "actions": [
                            {
                                "action": "c2pa.created",
                                "digitalSourceType": "http://cv.iptc.org/newscodes/digitalsourcetype/digitalCapture",
                            }
                        ]
                    },
                }
            ],
        },
    )

    expiry_cutoff = leaf_not_after + datetime.timedelta(seconds=2)
    while True:
        remaining = (
            expiry_cutoff - datetime.datetime.now(datetime.timezone.utc)
        ).total_seconds()
        if remaining <= 0:
            break
        time.sleep(remaining)

    test_client = TestClient(
        create_app(
            settings=Settings(
                environment="development",
                c2pa_verify_trust=True,
                c2pa_trust_anchors_path=str(ca_file),
            )
        )
    )
    response = test_client.post(
        "/api/v1/provenance/inspect",
        files={"file": ("expired.jpg", signed_jpeg, "image/jpeg")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["c2pa_present"] is True
    assert body["certificate_trust"]["trust_status"] == "expired"
    assert body["verification_status"] == "invalid"
    assert "expired" in body["verdict_summary"].lower()
    assert body["signature"]["data_hash_valid"] is True


def test_real_c2pa_ai_declarations_creators_software_actions_and_ingredients(
    tmp_path: Path,
) -> None:
    """7, 8, 9, 10. Real multi-manifest asset extracts AI declarations, creators, software, actions, and ingredients."""
    ca_pem, chain_pem, leaf_key = _build_test_pki()
    ca_file = tmp_path / "ca_chain.pem"
    ca_file.write_text(ca_pem, encoding="utf-8")
    raw_jpeg = build_scannable_jpeg(include_exif=False)

    parent_signed = _sign_jpeg_fixture(
        raw_jpeg,
        chain_pem=chain_pem,
        leaf_key=leaf_key,
        manifest_def={
            "claim_generator_info": [{"name": "Synthesis Engine", "version": "2.4"}],
            "title": "base_synthetic.jpg",
            "assertions": [
                {
                    "label": "c2pa.actions",
                    "data": {
                        "actions": [
                            {
                                "action": "c2pa.created",
                                "digitalSourceType": "http://cv.iptc.org/newscodes/digitalsourcetype/trainedAlgorithmicMedia",
                                "softwareAgent": {"name": "Synthesis Engine", "version": "2.4"},
                            }
                        ]
                    },
                }
            ],
        },
    )

    child_signed = _sign_jpeg_fixture(
        raw_jpeg,
        chain_pem=chain_pem,
        leaf_key=leaf_key,
        ingredient_jpeg=parent_signed,
        ingredient_meta={
            "title": "base_synthetic.jpg",
            "relationship": "parentOf",
            "label": "parent-ing",
        },
        manifest_def={
            "claim_generator_info": [{"name": "Editorial Studio", "version": "5.0"}],
            "title": "edited_output.jpg",
            "assertions": [
                {
                    "label": "c2pa.actions",
                    "data": {
                        "actions": [
                            {
                                "action": "c2pa.opened",
                                "softwareAgent": {"name": "Editorial Studio", "version": "5.0"},
                                "parameters": {"ingredientIds": ["parent-ing"]},
                            },
                            {
                                "action": "c2pa.edited",
                                "when": "2026-10-12T10:15:00Z",
                                "softwareAgent": {"name": "Editorial Studio", "version": "5.0"},
                                "digitalSourceType": "http://cv.iptc.org/newscodes/digitalsourcetype/compositeWithTrainedAlgorithmicMedia",
                            },
                        ]
                    },
                },
                {
                    "label": "stds.schema-org.CreativeWork",
                    "data": {
                        "@context": "https://schema.org",
                        "@type": "CreativeWork",
                        "author": [{"@type": "Person", "name": "Morgan Editor"}],
                    },
                },
                {
                    "label": "c2pa.training-mining",
                    "data": {
                        "entries": {
                            "c2pa.ai_generative_training": {"use": "notAllowed"},
                            "c2pa.ai_inference": {"use": "notAllowed"},
                        }
                    },
                },
            ],
        },
    )

    test_client = TestClient(
        create_app(
            settings=Settings(
                environment="development",
                c2pa_verify_trust=True,
                c2pa_trust_anchors_path=str(ca_file),
            )
        )
    )
    response = test_client.post(
        "/api/v1/provenance/inspect",
        files={"file": ("edited_output.jpg", child_signed, "image/jpeg")},
    )
    assert response.status_code == 200
    body = response.json()

    assert body["verification_status"] == "valid_trusted"
    manifest = body["manifest"]
    assert manifest["manifest_count"] == 2
    assert "Editorial Studio (5.0)" in manifest["claim_generator"]
    assert "Editorial Studio (5.0)" in manifest["software_agents"]
    assert "Morgan Editor" in manifest["creators"]

    action_names = [act["action"] for act in manifest["actions"]]
    assert "c2pa.opened" in action_names
    assert "c2pa.edited" in action_names

    ai = manifest["ai_assertions"]
    assert ai["has_ai_declarations"] is True
    assert any("compositeWithTrainedAlgorithmicMedia" in s for s in ai["digital_source_types"])
    assert len(ai["training_mining_preferences"]) == 1
    assert "do not independently prove" in ai["interpretation_note"]

    assert len(manifest["ingredients"]) >= 1
    parent_ing = manifest["ingredients"][0]
    assert parent_ing["title"] == "base_synthetic.jpg"
    assert parent_ing["relationship"] == "parentOf"
    assert parent_ing["has_manifest"] is True
    assert parent_ing["depth"] == 1
    assert parent_ing["validation_status"] in {"valid_trusted", "valid_untrusted"}


def test_real_c2pa_malformed_embedded_claim_returns_malformed(tmp_path: Path) -> None:
    """11. Corrupting bytes inside an embedded C2PA claim triggers malformed or invalid safely."""
    ca_pem, chain_pem, leaf_key = _build_test_pki()
    signed_jpeg = _sign_jpeg_fixture(
        build_scannable_jpeg(include_exif=False),
        chain_pem=chain_pem,
        leaf_key=leaf_key,
        manifest_def={
            "claim_generator_info": [{"name": "MRL", "version": "1.0"}],
            "title": "corrupt_claim.jpg",
            "assertions": [
                {
                    "label": "c2pa.actions",
                    "data": {
                        "actions": [
                            {
                                "action": "c2pa.created",
                                "digitalSourceType": "http://cv.iptc.org/newscodes/digitalsourcetype/digitalCapture",
                            }
                        ]
                    },
                }
            ],
        },
    )

    # Corrupt bytes inside the C2PA claim payload after the "c2pa.claim" box marker
    marker_idx = signed_jpeg.find(b"c2pa.claim")
    assert marker_idx != -1
    corrupted = bytearray(signed_jpeg)
    for idx in range(marker_idx + 12, min(len(corrupted) - 10, marker_idx + 40)):
        corrupted[idx] ^= 0xAA

    test_client = TestClient(create_app(settings=Settings(environment="development")))
    response = test_client.post(
        "/api/v1/provenance/inspect",
        files={"file": ("corrupt_claim.jpg", bytes(corrupted), "image/jpeg")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["c2pa_present"] is True
    assert body["verification_status"] in {"malformed", "invalid", "unverifiable"}
    assert body["verification_status"] not in {"valid_trusted", "valid_untrusted", "not_present"}


# ---------------------------------------------------------------------------
# 2. Controlled / mocked SDK scenarios (revocation, remote block, unavailable SDK)
# ---------------------------------------------------------------------------


def test_mocked_revoked_and_unavailable_revocation_statuses(client: TestClient) -> None:
    """6. Distinguish revoked certificate from unavailable revocation status."""
    jpeg_bytes = build_scannable_jpeg(include_exif=False)

    revoked_result = C2paInspectionResult(
        sdk_package_version="0.39.0",
        native_sdk_version="0.92.0",
        outcome="present",
        trust_mode="offline_configured_anchors",
        network_ocsp_enabled=False,
        remote_manifest_fetch_enabled=False,
        validation_state="Invalid",
        validation_results={
            "activeManifest": {
                "success": [
                    {"code": "claimSignature.validated", "explanation": "ok"},
                    {"code": "assertion.dataHash.match", "explanation": "ok"},
                ],
                "informational": [],
                "failure": [
                    {"code": "signingCredential.revoked", "explanation": "revoked via OCSP"}
                ],
            }
        },
        manifest_store={
            "active_manifest": "urn:c2pa:mock",
            "manifests": {
                "urn:c2pa:mock": {
                    "signature_info": {"alg": "Es256", "issuer": "Mock CA"},
                    "assertions": [],
                }
            },
        },
        is_embedded=True,
    )

    with patch.object(C2paRunner, "inspect_bytes", return_value=revoked_result):
        resp_revoked = client.post(
            "/api/v1/provenance/inspect",
            files={"file": ("revoked.jpg", jpeg_bytes, "image/jpeg")},
        )
    assert resp_revoked.status_code == 200
    body_revoked = resp_revoked.json()
    assert body_revoked["certificate_trust"]["trust_status"] == "revoked"
    assert body_revoked["certificate_trust"]["revocation_status"] == "revoked"
    assert body_revoked["verification_status"] == "invalid"

    ocsp_unavail_result = C2paInspectionResult(
        sdk_package_version="0.39.0",
        native_sdk_version="0.92.0",
        outcome="present",
        trust_mode="offline_configured_anchors",
        network_ocsp_enabled=False,
        remote_manifest_fetch_enabled=False,
        validation_state="Trusted",
        validation_results={
            "activeManifest": {
                "success": [
                    {"code": "signingCredential.trusted", "explanation": "trusted"},
                    {"code": "claimSignature.validated", "explanation": "ok"},
                    {"code": "assertion.dataHash.match", "explanation": "ok"},
                ],
                "informational": [
                    {"code": "signingCredential.ocsp.inaccessible", "explanation": "no stapled OCSP"}
                ],
                "failure": [],
            }
        },
        manifest_store={
            "active_manifest": "urn:c2pa:mock",
            "manifests": {
                "urn:c2pa:mock": {
                    "signature_info": {"alg": "Es256", "issuer": "Mock CA"},
                    "assertions": [],
                }
            },
        },
        is_embedded=True,
    )

    with patch.object(C2paRunner, "inspect_bytes", return_value=ocsp_unavail_result):
        resp_unavail = client.post(
            "/api/v1/provenance/inspect",
            files={"file": ("ocsp_unavail.jpg", jpeg_bytes, "image/jpeg")},
        )
    assert resp_unavail.status_code == 200
    assert resp_unavail.json()["certificate_trust"]["revocation_status"] == "unavailable"


def test_mocked_c2pa_decoding_error_and_missing_sdk_dependency(client: TestClient) -> None:
    """11b & 15. C2paError.Decoding returns malformed; missing c2pa library returns 503 C2PA_UNAVAILABLE."""
    jpeg_bytes = build_scannable_jpeg(include_exif=False)

    with patch("c2pa.Reader", side_effect=C2paError.Decoding("corrupt C:\\secret\\tmp\\manifest CBOR")):
        resp_malformed = client.post(
            "/api/v1/provenance/inspect",
            files={"file": ("bad_cbor.jpg", jpeg_bytes, "image/jpeg")},
        )
    assert resp_malformed.status_code == 200
    mal_body = resp_malformed.json()
    assert mal_body["verification_status"] == "malformed"
    assert "C:\\secret" not in json.dumps(mal_body)

    with patch.object(C2paRunner, "inspect_bytes", side_effect=C2paUnavailableError("missing wheel")):
        resp_unavail = client.post(
            "/api/v1/provenance/inspect",
            files={"file": ("missing_sdk.jpg", jpeg_bytes, "image/jpeg")},
        )
    assert resp_unavail.status_code == 503
    assert resp_unavail.json()["detail"]["code"] == "C2PA_UNAVAILABLE"


def test_network_access_remains_disabled_by_default_and_remote_manifest_blocked(
    client: TestClient,
) -> None:
    """17. Remote manifest fetch & OCSP network access default to disabled; RemoteManifest stays offline."""
    cfg, trust_mode = build_c2pa_settings_dict(Settings())
    assert cfg["verify"]["remote_manifest_fetch"] is False
    assert cfg["verify"]["ocsp_fetch"] is False
    assert cfg["core"]["allowed_network_hosts"] == []
    assert trust_mode == "default_sdk_trust"

    jpeg_bytes = build_scannable_jpeg(include_exif=False)
    with patch("c2pa.Reader", side_effect=C2paError.RemoteManifest("https://example.com/manifest.c2pa")):
        resp = client.post(
            "/api/v1/provenance/inspect",
            files={"file": ("remote_ref.jpg", jpeg_bytes, "image/jpeg")},
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body["verification_status"] == "unverifiable"
    assert body["certificate_trust"]["network_ocsp_enabled"] is False
    assert body["certificate_trust"]["remote_manifest_fetch_enabled"] is False
    assert any("privacy policy" in w for w in body["warnings"])


# ---------------------------------------------------------------------------
# 3. Validation, size bounds, supplementary ExifTool signals, and UploadFile closing
# ---------------------------------------------------------------------------


def test_provenance_validation_errors_and_raw_manifest_size_cap() -> None:
    """12, 13, 14. Empty, unsupported, oversized, extension mismatch, and raw manifest cap."""
    valid_png = build_png_with_metadata(width=4, height=4)
    small_app = create_app(
        settings=Settings(
            environment="development",
            max_upload_size_bytes=512,
            c2pa_max_raw_manifest_bytes=1024,
        )
    )
    small_client = TestClient(small_app)

    # Empty upload
    r_empty = small_client.post(
        "/api/v1/provenance/inspect",
        files={"file": ("empty.png", b"", "image/png")},
    )
    assert r_empty.status_code == 400
    assert r_empty.json()["detail"]["code"] == "EMPTY_FILE"

    # Unsupported file type
    r_unsup = small_client.post(
        "/api/v1/provenance/inspect",
        files={"file": ("script.txt", b"hello world", "text/plain")},
    )
    assert r_unsup.status_code == 415
    assert r_unsup.json()["detail"]["code"] == "UNSUPPORTED_FILE_TYPE"

    # Oversized upload
    r_big = small_client.post(
        "/api/v1/provenance/inspect",
        files={"file": ("big.png", b"\x89PNG\r\n\x1a\n" + (b"X" * 700), "image/png")},
    )
    assert r_big.status_code == 413
    assert r_big.json()["detail"]["code"] == "FILE_TOO_LARGE"

    # Extension/content mismatch
    r_mis = small_client.post(
        "/api/v1/provenance/inspect",
        files={"file": ("spoof.jpg", valid_png, "image/jpeg")},
    )
    assert r_mis.status_code == 400
    assert r_mis.json()["detail"]["code"] == "EXTENSION_CONTENT_MISMATCH"

    # Raw manifest truncation bound enforcement
    bounded_client = TestClient(
        create_app(
            settings=Settings(
                environment="development",
                c2pa_max_raw_manifest_bytes=1024,
            )
        )
    )
    large_store = {
        "active_manifest": "urn:c2pa:big",
        "manifests": {
            "urn:c2pa:big": {
                "signature_info": {"alg": "Es256"},
                "assertions": [{"label": "custom.blob", "data": {"text": "A" * 2000}}],
            }
        },
    }
    mocked_big = C2paInspectionResult(
        sdk_package_version="0.39.0",
        native_sdk_version="0.92.0",
        outcome="present",
        trust_mode="default_sdk_trust",
        network_ocsp_enabled=False,
        remote_manifest_fetch_enabled=False,
        validation_state="Valid",
        validation_results={
            "activeManifest": {
                "success": [{"code": "claimSignature.validated"}, {"code": "assertion.dataHash.match"}],
                "failure": [{"code": "signingCredential.untrusted"}],
                "informational": [],
            }
        },
        manifest_store=large_store,
        is_embedded=True,
    )
    with patch.object(C2paRunner, "inspect_bytes", return_value=mocked_big):
        resp_trunc = bounded_client.post(
            "/api/v1/provenance/inspect",
            files={"file": ("big_manifest.png", build_minimal_png(), "image/png")},
        )
    assert resp_trunc.status_code == 200
    trunc_body = resp_trunc.json()
    assert trunc_body["manifest"]["raw_manifest_truncated"] is True
    assert trunc_body["manifest"]["raw_manifest_store"] is None
    assert any("omitted from payload" in w for w in trunc_body["warnings"])


def test_provenance_endpoint_always_closes_upload_file() -> None:
    """16. UploadFile handle is always closed on both success and validation error."""
    valid_png = build_minimal_png(width=4, height=4)

    async def _exercise_closing() -> None:
        # Case A: oversized failure -> close still awaited
        bad_upload = StarletteUploadFile(filename="huge.png", file=BytesIO(b"A" * 700))
        with patch.object(bad_upload, "close", new=AsyncMock()) as close_bad:
            with pytest.raises(HTTPException) as exc_info:
                await inspect_provenance(
                    response=Response(),
                    file=bad_upload,
                    settings=Settings(environment="development", max_upload_size_bytes=512),
                )
            assert exc_info.value.status_code == 413
            close_bad.assert_awaited_once()

        # Case B: success -> close awaited
        good_upload = StarletteUploadFile(filename="ok.png", file=BytesIO(valid_png))
        with patch.object(good_upload, "close", new=AsyncMock()) as close_good:
            result = await inspect_provenance(
                response=Response(),
                file=good_upload,
                settings=Settings(environment="development"),
            )
            assert result.verification_status == "not_present"
            close_good.assert_awaited_once()

    asyncio.run(_exercise_closing())
