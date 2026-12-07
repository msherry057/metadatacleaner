"""Non-accusatory metadata consistency and anomaly analyzer for Stage 7 forensics."""

from datetime import datetime, timedelta, timezone
import math
import re
from typing import Any

from app.schemas.forensics import ForensicFinding, MetadataAnomaliesReport
from app.schemas.inspect import ImageInspectionResponse, RawMetadataTag
from app.services.tag_classification import parse_exif_orientation_code

EXIF_DT_PATTERN = re.compile(
    r"^(\d{4}):(\d{2}):(\d{2})[ T](\d{2}):(\d{2}):(\d{2})(?:\.\d+)?(?:([+-])(\d{2}):?(\d{2})|(Z))?$",
    re.IGNORECASE,
)
ISO_DT_PATTERN = re.compile(
    r"^(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{2}):(\d{2}):(\d{2})(?:\.\d+)?(?:([+-])(\d{2}):?(\d{2})|(Z))?)?$",
    re.IGNORECASE,
)
OFFSET_PATTERN = re.compile(r"^([+-])(\d{2}):?(\d{2})$")


def _find_tag(
    tags: list[RawMetadataTag],
    *,
    group: str,
    name: str,
) -> Any:
    for tag in tags:
        if tag.group == group and tag.name == name:
            return tag.value
    return None


def _as_clean_str(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, list):
        items = [str(item).strip() for item in value if item is not None and str(item).strip()]
        return ", ".join(items) if items else None
    text = str(value).strip()
    return text or None


def _as_positive_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int) and value > 0:
        return value
    if isinstance(value, float) and math.isfinite(value) and value > 0:
        return int(value)
    if isinstance(value, str):
        try:
            parsed = int(float(value.strip()))
            return parsed if parsed > 0 else None
        except ValueError:
            return None
    return None


def _parse_tz_offset(
    sign: str | None,
    hours_str: str | None,
    mins_str: str | None,
    z_flag: str | None,
) -> tuple[timezone | None, bool]:
    if z_flag:
        return timezone.utc, True
    if sign and hours_str is not None and mins_str is not None:
        tz_h = int(hours_str)
        tz_m = int(mins_str)
        if tz_h > 23 or tz_m > 59:
            return None, False
        delta = timedelta(hours=tz_h, minutes=tz_m)
        return timezone(-delta if sign == "-" else delta), True
    return None, True


def _parse_metadata_timestamp(
    raw: str,
    *,
    fallback_offset: str | None = None,
) -> tuple[datetime | None, str | None]:
    """Parse EXIF/XMP/GPS timestamps into UTC-normalized naive datetime preserving timezone offsets."""
    cleaned = raw.strip()
    if not cleaned:
        return None, None
    if cleaned.startswith("0000:00:00") or cleaned.startswith("0000-00-00"):
        return None, "zero_placeholder"

    fallback_tz: timezone | None = None
    if fallback_offset:
        off_match = OFFSET_PATTERN.match(fallback_offset.strip())
        if off_match:
            fallback_tz, valid_off = _parse_tz_offset(
                off_match.group(1),
                off_match.group(2),
                off_match.group(3),
                None,
            )
            if not valid_off:
                fallback_tz = None

    m_exif = EXIF_DT_PATTERN.match(cleaned)
    if m_exif:
        year, month, day, hour, minute, second = map(int, m_exif.groups()[:6])
        tz_info, tz_valid = _parse_tz_offset(
            m_exif.group(7),
            m_exif.group(8),
            m_exif.group(9),
            m_exif.group(10),
        )
        if not tz_valid:
            return None, "invalid_timezone_offset"
        effective_tz = tz_info or fallback_tz
        try:
            dt = datetime(year, month, day, hour, minute, second, tzinfo=effective_tz)
            if effective_tz is not None:
                dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
            return dt, None
        except ValueError:
            return None, "invalid_calendar_date"

    m_iso = ISO_DT_PATTERN.match(cleaned)
    if m_iso:
        year, month, day = map(int, m_iso.groups()[:3])
        hour = int(m_iso.group(4) or 0)
        minute = int(m_iso.group(5) or 0)
        second = int(m_iso.group(6) or 0)
        tz_info, tz_valid = _parse_tz_offset(
            m_iso.group(7),
            m_iso.group(8),
            m_iso.group(9),
            m_iso.group(10),
        )
        if not tz_valid:
            return None, "invalid_timezone_offset"
        effective_tz = tz_info or fallback_tz
        try:
            dt = datetime(year, month, day, hour, minute, second, tzinfo=effective_tz)
            if effective_tz is not None:
                dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
            return dt, None
        except ValueError:
            return None, "invalid_calendar_date"

    return None, "unparseable_format"


def analyze_metadata_anomalies(
    *,
    inspection: ImageInspectionResponse,
    container_width: int | None,
    container_height: int | None,
) -> tuple[MetadataAnomaliesReport, list[ForensicFinding]]:
    """Cross-check extracted metadata against container properties without over-claiming tampering."""
    tags = inspection.raw_tags
    findings: list[ForensicFinding] = []
    dimension_discrepancies: list[str] = []
    timestamp_inconsistencies: list[str] = []
    identity_conflicts: list[str] = []
    orientation_conflicts: list[str] = []

    # 1. Container dimensions vs EXIF image dimensions (accounting for 90/270 deg orientation swaps)
    exif_w = _as_positive_int(_find_tag(tags, group="ExifIFD", name="ExifImageWidth"))
    exif_h = _as_positive_int(_find_tag(tags, group="ExifIFD", name="ExifImageHeight"))
    orient_raw = _find_tag(tags, group="IFD0", name="Orientation") or _find_tag(
        tags, group="XMP-tiff", name="Orientation"
    )
    orient_code = parse_exif_orientation_code(orient_raw)
    rotated_90_270 = orient_code in {5, 6, 7, 8}

    if (
        container_width is not None
        and container_height is not None
        and exif_w is not None
        and exif_h is not None
    ):
        matches_raw = exif_w == container_width and exif_h == container_height
        matches_rotated = rotated_90_270 and (
            exif_w == container_height and exif_h == container_width
        )
        if not matches_raw and not matches_rotated:
            msg = (
                f"Container header dimensions ({container_width}x{container_height}) differ from "
                f"ExifIFD dimensions ({exif_w}x{exif_h})."
            )
            dimension_discrepancies.append(msg)
            findings.append(
                ForensicFinding(
                    id="meta_exif_dimension_mismatch",
                    category="metadata_anomaly",
                    severity="warning",
                    certainty="inconsistency_indicator",
                    title="Container dimensions disagree with EXIF ExifImageWidth/Height",
                    evidence=msg,
                    byte_offset=None,
                    technical_explanation="Resizing, cropping, or re-encoding tools sometimes update raster frame headers without rewriting ExifIFD dimension tags.",
                    limitation_note="Common in routine image resizing or social/editor exports; not by itself evidence of forgery.",
                )
            )

    # 2. Timestamp consistency checks (incorporating inline timezones or EXIF OffsetTime* tags)
    offset_orig = _as_clean_str(_find_tag(tags, group="ExifIFD", name="OffsetTimeOriginal"))
    offset_dig = _as_clean_str(_find_tag(tags, group="ExifIFD", name="OffsetTimeDigitized"))
    offset_mod = _as_clean_str(_find_tag(tags, group="ExifIFD", name="OffsetTime"))

    ts_candidates = [
        ("ExifIFD:DateTimeOriginal", _find_tag(tags, group="ExifIFD", name="DateTimeOriginal"), offset_orig),
        ("ExifIFD:CreateDate", _find_tag(tags, group="ExifIFD", name="CreateDate"), offset_dig),
        ("IFD0:ModifyDate", _find_tag(tags, group="IFD0", name="ModifyDate"), offset_mod),
        ("XMP-xmp:CreateDate", _find_tag(tags, group="XMP-xmp", name="CreateDate"), None),
        ("XMP-xmp:ModifyDate", _find_tag(tags, group="XMP-xmp", name="ModifyDate"), None),
        ("XMP-xmp:MetadataDate", _find_tag(tags, group="XMP-xmp", name="MetadataDate"), None),
        ("GPS:GPSDateTime", _find_tag(tags, group="GPS", name="GPSDateTime"), "+00:00"),
    ]

    parsed_dates: dict[str, datetime] = {}
    now_limit = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=2)

    for label, raw_val, fallback_off in ts_candidates:
        raw_str = _as_clean_str(raw_val)
        if not raw_str:
            continue
        dt, err_kind = _parse_metadata_timestamp(raw_str, fallback_offset=fallback_off)
        if err_kind is not None:
            msg = f"{label} has {err_kind.replace('_', ' ')} value '{raw_str}'."
            timestamp_inconsistencies.append(msg)
            findings.append(
                ForensicFinding(
                    id=f"meta_bad_timestamp_{label.replace(':', '_')}",
                    category="metadata_anomaly",
                    severity="info",
                    certainty="inconsistency_indicator",
                    title=f"Malformed or placeholder timestamp in {label}",
                    evidence=msg,
                    byte_offset=None,
                    technical_explanation="Zeroed or invalid calendar timestamps often occur when camera clocks are unset or stripped partially.",
                    limitation_note="Unset device clocks and firmware quirks frequently emit placeholder dates.",
                )
            )
            continue

        if dt is not None:
            parsed_dates[label] = dt
            if dt > now_limit:
                msg = f"{label} timestamp ({raw_str}) is in the future relative to server UTC time."
                timestamp_inconsistencies.append(msg)
                findings.append(
                    ForensicFinding(
                        id=f"meta_future_timestamp_{label.replace(':', '_')}",
                        category="metadata_anomaly",
                        severity="warning",
                        certainty="inconsistency_indicator",
                        title=f"Future timestamp declared in {label}",
                        evidence=msg,
                        byte_offset=None,
                        technical_explanation="Declared capture or modification date exceeds current wall-clock time.",
                        limitation_note="Can be caused by an incorrect camera or computer system clock.",
                    )
                )

    capture_dt = parsed_dates.get("ExifIFD:DateTimeOriginal") or parsed_dates.get("ExifIFD:CreateDate")
    for mod_label in ("IFD0:ModifyDate", "XMP-xmp:ModifyDate"):
        mod_dt = parsed_dates.get(mod_label)
        if capture_dt is not None and mod_dt is not None and mod_dt < capture_dt - timedelta(minutes=5):
            msg = (
                f"{mod_label} ({mod_dt.isoformat(sep=' ')}) precedes capture timestamp "
                f"({capture_dt.isoformat(sep=' ')})."
            )
            timestamp_inconsistencies.append(msg)
            findings.append(
                ForensicFinding(
                    id=f"meta_inverted_timeline_{mod_label.replace(':', '_')}",
                    category="metadata_anomaly",
                    severity="warning",
                    certainty="inconsistency_indicator",
                    title=f"Modification timestamp precedes capture time ({mod_label})",
                    evidence=msg,
                    byte_offset=None,
                    technical_explanation="Modification time is earlier than ExifIFD capture/creation time.",
                    limitation_note="Clock changes, timezone offsets, or batch metadata editors can invert timestamps benignly.",
                )
            )

    gps_dt = parsed_dates.get("GPS:GPSDateTime")
    if capture_dt is not None and gps_dt is not None and abs((capture_dt - gps_dt).total_seconds()) > 86400:
        msg = (
            f"Exif capture timestamp ({capture_dt.isoformat(sep=' ')}) diverges from "
            f"GPS:GPSDateTime ({gps_dt.isoformat(sep=' ')}) by more than 24 hours."
        )
        timestamp_inconsistencies.append(msg)
        findings.append(
            ForensicFinding(
                id="meta_exif_gps_time_divergence",
                category="metadata_anomaly",
                severity="info",
                certainty="inconsistency_indicator",
                title="EXIF capture date differs from GPS UTC date by >24 hours",
                evidence=msg,
                byte_offset=None,
                technical_explanation="Camera local clock date and GPS UTC date differ by more than one full day.",
                limitation_note="May reflect an uncalibrated device clock or stale cached GPS fix.",
            )
        )

    # 3. Creator and software consistency
    creator_fields = {
        "IFD0:Artist": _as_clean_str(_find_tag(tags, group="IFD0", name="Artist")),
        "IPTC:By-line": _as_clean_str(_find_tag(tags, group="IPTC", name="By-line")),
        "XMP-dc:Creator": _as_clean_str(_find_tag(tags, group="XMP-dc", name="Creator")),
    }
    non_empty_creators = {k: v for k, v in creator_fields.items() if v}
    distinct_creators = {v.casefold(): v for v in non_empty_creators.values()}
    if len(distinct_creators) > 1:
        summary = "; ".join(f"{k}='{v}'" for k, v in non_empty_creators.items())
        msg = f"Conflicting creator attributions across metadata groups: {summary}."
        identity_conflicts.append(msg)
        findings.append(
            ForensicFinding(
                id="meta_creator_conflict",
                category="metadata_anomaly",
                severity="warning",
                certainty="inconsistency_indicator",
                title="Conflicting creator values across EXIF/IPTC/XMP",
                evidence=msg,
                byte_offset=None,
                technical_explanation="Creator tags in separate metadata blocks carry different strings.",
                limitation_note="Frequently arises when partial edits update XMP without syncing legacy IPTC/EXIF fields.",
            )
        )

    software_fields = {
        "IFD0:Software": _as_clean_str(_find_tag(tags, group="IFD0", name="Software")),
        "XMP-xmp:CreatorTool": _as_clean_str(_find_tag(tags, group="XMP-xmp", name="CreatorTool")),
        "PNG:Software": _as_clean_str(_find_tag(tags, group="PNG", name="Software")),
    }
    non_empty_software = {k: v for k, v in software_fields.items() if v}
    distinct_software = {v.casefold(): v for v in non_empty_software.values()}
    if len(distinct_software) > 1:
        summary = "; ".join(f"{k}='{v}'" for k, v in non_empty_software.items())
        msg = f"Multiple distinct software strings declared across metadata blocks: {summary}."
        identity_conflicts.append(msg)
        findings.append(
            ForensicFinding(
                id="meta_software_conflict",
                category="metadata_anomaly",
                severity="info",
                certainty="inconsistency_indicator",
                title="Different software identifiers across EXIF/XMP/PNG",
                evidence=msg,
                byte_offset=None,
                technical_explanation="Different metadata blocks record different software names or versions.",
                limitation_note="Normal in multi-step workflows (e.g., camera firmware in IFD0 and editor in XMP).",
            )
        )

    # 4. Orientation conflicts
    ifd0_orient = _as_clean_str(_find_tag(tags, group="IFD0", name="Orientation"))
    xmp_orient = _as_clean_str(_find_tag(tags, group="XMP-tiff", name="Orientation"))
    ifd1_orient = _as_clean_str(_find_tag(tags, group="IFD1", name="Orientation"))

    if ifd0_orient and xmp_orient and ifd0_orient.casefold() != xmp_orient.casefold():
        msg = f"IFD0:Orientation ('{ifd0_orient}') disagrees with XMP-tiff:Orientation ('{xmp_orient}')."
        orientation_conflicts.append(msg)
        findings.append(
            ForensicFinding(
                id="meta_orientation_ifd0_xmp_conflict",
                category="metadata_anomaly",
                severity="warning",
                certainty="inconsistency_indicator",
                title="Conflicting primary image orientation between IFD0 and XMP",
                evidence=msg,
                byte_offset=None,
                technical_explanation="EXIF IFD0 and XMP-tiff declare different display rotations for the primary image.",
                limitation_note="Can cause inconsistent rotation rendering across viewers; typically caused by partial tag updates.",
            )
        )
    elif ifd0_orient and ifd1_orient and ifd0_orient.casefold() != ifd1_orient.casefold():
        msg = f"IFD0 primary orientation ('{ifd0_orient}') differs from IFD1 thumbnail orientation ('{ifd1_orient}')."
        orientation_conflicts.append(msg)
        findings.append(
            ForensicFinding(
                id="meta_orientation_ifd0_ifd1_diff",
                category="metadata_anomaly",
                severity="info",
                certainty="informational_observation",
                title="Primary image orientation differs from embedded thumbnail orientation",
                evidence=msg,
                byte_offset=None,
                technical_explanation="EXIF IFD0 and thumbnail IFD1 store independent Orientation values.",
                limitation_note="Often happens when an image is auto-rotated losslessly without regenerating its EXIF thumbnail.",
            )
        )

    return (
        MetadataAnomaliesReport(
            exiftool_checked=True,
            dimension_discrepancies=dimension_discrepancies,
            timestamp_inconsistencies=timestamp_inconsistencies,
            identity_and_software_conflicts=identity_conflicts,
            orientation_conflicts=orientation_conflicts,
        ),
        findings,
    )
