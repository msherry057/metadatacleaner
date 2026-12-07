"""Image metadata normalization, GPS validation, and inspection orchestration."""

import hashlib
import math
import re
from typing import Any

from app.core.config import Settings
from app.schemas.inspect import (
    AdditionalMetadataSummary,
    EngineInfo,
    ExifSummary,
    FileInfo,
    GpsSummary,
    ImageInspectionResponse,
    IptcSummary,
    MetadataCategories,
    MetadataCounts,
    RawMetadataTag,
    TechnicalSummary,
    XmpSummary,
)
from app.services.exiftool_runner import ExifToolRawResult, ExifToolRunner
from app.services.file_validation import ValidatedImageUpload, validate_uploaded_image
from app.services.metadata_anomalies import analyze_metadata_anomalies
from app.services.tag_classification import (
    classify_tag,
    is_icc_group,
    is_maker_notes_group,
    is_other_descriptive_tag,
    is_technical_tag,
    is_xmp_group,
)

# Temp-filesystem keys produced by ExifTool about the temporary disk file rather than
# the uploaded image content; excluded to avoid leaking temp paths or misleading timestamps.
EXCLUDED_EXIFTOOL_KEYS = {
    "SourceFile",
    "ExifTool:ExifToolVersion",
    "ExifTool:Warning",
    "File:Directory",
    "File:FileName",
    "File:FileModifyDate",
    "File:FileAccessDate",
    "File:FileCreateDate",
    "File:FilePermissions",
    "File:FileInodeChangeDate",
}

EXCLUDED_GROUP_PREFIXES = ("System",)

DMS_PATTERN = re.compile(
    r"""^\s*([+-]?\d+(?:\.\d+)?)\s*deg\s*(\d+(?:\.\d+)?)'\s*(\d+(?:\.\d+)?)"\s*([NSEW])?\s*$""",
    re.IGNORECASE,
)


def _split_qualified_key(key: str) -> tuple[str, str]:
    if ":" in key:
        group, name = key.split(":", 1)
        return group, name
    return "General", key


def _as_optional_str(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, list):
        items = [str(item).strip() for item in value if item is not None and str(item).strip()]
        return ", ".join(items) if items else None
    text = str(value).strip()
    return text or None


def _as_optional_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and math.isfinite(value):
        return int(value)
    if isinstance(value, str):
        try:
            return int(float(value.strip()))
        except ValueError:
            return None
    return None


def _parse_coordinate(raw_value: Any, ref_value: Any, *, is_latitude: bool) -> float | None:
    if raw_value is None or isinstance(raw_value, bool):
        return None

    coord: float | None = None
    hemisphere: str | None = None

    if isinstance(raw_value, (int, float)):
        coord = float(raw_value)
    elif isinstance(raw_value, str):
        text = raw_value.strip()
        if not text:
            return None
        dms_match = DMS_PATTERN.match(text)
        if dms_match:
            deg = float(dms_match.group(1))
            minutes = float(dms_match.group(2))
            seconds = float(dms_match.group(3))
            hemisphere = (dms_match.group(4) or "").upper() or None
            sign = -1.0 if deg < 0 else 1.0
            coord = sign * (abs(deg) + minutes / 60.0 + seconds / 3600.0)
        else:
            # Handle strings like "+37.774900" or "37.7749 N"
            parts = text.split()
            try:
                coord = float(parts[0])
            except ValueError:
                return None
            if len(parts) == 2 and parts[1].upper() in {"N", "S", "E", "W"}:
                hemisphere = parts[1].upper()

    if coord is None or not math.isfinite(coord):
        return None

    ref_text = (_as_optional_str(ref_value) or "").upper()
    if not hemisphere and ref_text:
        if is_latitude and ref_text in {"S", "SOUTH"}:
            hemisphere = "S"
        elif is_latitude and ref_text in {"N", "NORTH"}:
            hemisphere = "N"
        elif not is_latitude and ref_text in {"W", "WEST"}:
            hemisphere = "W"
        elif not is_latitude and ref_text in {"E", "EAST"}:
            hemisphere = "E"

    if hemisphere in {"S", "W"} and coord > 0:
        coord = -coord

    return coord


def _format_dms(value: float, *, is_latitude: bool) -> str:
    """Format decimal degrees into readable degrees-minutes-seconds with hemisphere."""
    hemisphere = ("N" if value >= 0 else "S") if is_latitude else ("E" if value >= 0 else "W")
    abs_val = abs(value)
    deg = int(abs_val)
    rem_min = (abs_val - deg) * 60.0
    mins = int(rem_min)
    secs = round((rem_min - mins) * 60.0, 2)
    if secs >= 60.0:
        secs -= 60.0
        mins += 1
    if mins >= 60:
        mins -= 60
        deg += 1
    return f"{deg}\u00b0 {mins:02d}' {secs:05.2f}\" {hemisphere}"


def _parse_coordinate_pair(raw_value: Any) -> tuple[float | None, float | None]:
    """Parse combined lat/lon coordinate strings from Composite:GPSPosition or QuickTime:GPSCoordinates."""
    if raw_value is None or isinstance(raw_value, bool):
        return None, None
    if isinstance(raw_value, (list, tuple)) and len(raw_value) >= 2:
        return (
            _parse_coordinate(raw_value[0], None, is_latitude=True),
            _parse_coordinate(raw_value[1], None, is_latitude=False),
        )
    if not isinstance(raw_value, str):
        return None, None
    text = raw_value.strip()
    if not text:
        return None, None
    if "," in text:
        parts = [p.strip() for p in text.split(",") if p.strip()]
        if len(parts) >= 2:
            return (
                _parse_coordinate(parts[0], None, is_latitude=True),
                _parse_coordinate(parts[1], None, is_latitude=False),
            )
    tokens = text.split()
    if len(tokens) >= 2:
        lat = _parse_coordinate(tokens[0], None, is_latitude=True)
        lon = _parse_coordinate(tokens[1], None, is_latitude=False)
        if lat is not None and lon is not None:
            return lat, lon
    return None, None


def _find_first(tags: list[RawMetadataTag], names: tuple[str, ...], groups: tuple[str, ...] | None = None) -> Any:
    for name in names:
        for tag in tags:
            if groups is not None and tag.group not in groups:
                continue
            if tag.name == name:
                return tag.value
    return None


def _build_exif_summary(tags: list[RawMetadataTag]) -> ExifSummary:
    exif_groups = ("IFD0", "IFD1", "ExifIFD", "InteropIFD")
    exif_tags = [
        tag for tag in tags if tag.group in exif_groups and not is_technical_tag(tag)
    ]
    if not exif_tags:
        return ExifSummary(status="not_present")

    iso_raw = _find_first(tags, ("ISO", "ISOSpeedRatings"), exif_groups)
    iso_val: int | str | None = _as_optional_int(iso_raw)
    if iso_val is None:
        iso_val = _as_optional_str(iso_raw)

    return ExifSummary(
        status="found",
        camera_make=_as_optional_str(_find_first(tags, ("Make",), exif_groups)),
        camera_model=_as_optional_str(_find_first(tags, ("Model",), exif_groups)),
        lens_info=_as_optional_str(
            _find_first(
                tags,
                ("LensModel", "LensInfo", "Lens", "LensID"),
                exif_groups + ("Composite",),
            )
        ),
        exposure_time=_as_optional_str(
            _find_first(tags, ("ExposureTime", "ShutterSpeedValue"), exif_groups)
        ),
        aperture=_as_optional_str(
            _find_first(tags, ("FNumber", "ApertureValue"), exif_groups)
        ),
        iso=iso_val,
        focal_length=_as_optional_str(
            _find_first(tags, ("FocalLength", "FocalLengthIn35mmFormat"), exif_groups)
        ),
        flash=_as_optional_str(_find_first(tags, ("Flash",), exif_groups)),
        white_balance=_as_optional_str(_find_first(tags, ("WhiteBalance",), exif_groups)),
        metering_mode=_as_optional_str(_find_first(tags, ("MeteringMode",), exif_groups)),
        orientation=_as_optional_str(_find_first(tags, ("Orientation",), exif_groups)),
        exposure_program=_as_optional_str(_find_first(tags, ("ExposureProgram",), exif_groups)),
        date_time_original=_as_optional_str(_find_first(tags, ("DateTimeOriginal",), exif_groups)),
        create_date=_as_optional_str(_find_first(tags, ("CreateDate",), exif_groups)),
        modify_date=_as_optional_str(_find_first(tags, ("ModifyDate",), exif_groups)),
        offset_time=_as_optional_str(
            _find_first(tags, ("OffsetTimeOriginal", "OffsetTimeDigitized", "OffsetTime"), exif_groups)
        ),
        software=_as_optional_str(_find_first(tags, ("Software",), exif_groups)),
        artist=_as_optional_str(_find_first(tags, ("Artist",), exif_groups)),
        copyright=_as_optional_str(_find_first(tags, ("Copyright",), exif_groups)),
        user_comment=_as_optional_str(_find_first(tags, ("UserComment",), exif_groups)),
        image_description=_as_optional_str(_find_first(tags, ("ImageDescription",), exif_groups)),
        serial_number=_as_optional_str(
            _find_first(
                tags,
                ("SerialNumber", "BodySerialNumber", "CameraSerialNumber", "InternalSerialNumber"),
                exif_groups,
            )
        ),
    )


def _build_gps_summary(tags: list[RawMetadataTag]) -> GpsSummary:
    gps_tags = [tag for tag in tags if tag.group == "GPS"]

    raw_lat = _find_first(tags, ("GPSLatitude",), ("GPS",))
    raw_lon = _find_first(tags, ("GPSLongitude",), ("GPS",))
    lat_ref = _find_first(tags, ("GPSLatitudeRef",), ("GPS",))
    lon_ref = _find_first(tags, ("GPSLongitudeRef",), ("GPS",))
    altitude = _find_first(tags, ("GPSAltitude",), ("GPS",))
    gps_date = _as_optional_str(_find_first(tags, ("GPSDateStamp",), ("GPS",)))
    gps_time = _as_optional_str(_find_first(tags, ("GPSTimeStamp",), ("GPS",)))
    gps_datetime = _as_optional_str(_find_first(tags, ("GPSDateTime",), ("GPS", "Composite")))
    direction = _find_first(tags, ("GPSImgDirection", "GPSTrack"), ("GPS",))

    combined_timestamp = gps_datetime or (
        f"{gps_date} {gps_time}".strip() if (gps_date or gps_time) else None
    )
    alt_val: float | str | None = (
        float(altitude) if isinstance(altitude, (int, float)) and not isinstance(altitude, bool) else _as_optional_str(altitude)
    )
    dir_val: float | str | None = (
        float(direction) if isinstance(direction, (int, float)) and not isinstance(direction, bool) else _as_optional_str(direction)
    )

    coordinate_source: str | None = "EXIF GPS" if (raw_lat is not None or raw_lon is not None) else None
    fallback_notes: list[str] = []

    lat = _parse_coordinate(raw_lat, lat_ref, is_latitude=True) if raw_lat is not None else None
    lon = _parse_coordinate(raw_lon, lon_ref, is_latitude=False) if raw_lon is not None else None
    has_raw_coords = raw_lat is not None or raw_lon is not None

    # Check fallback sources (Composite, XMP, QuickTime) when primary EXIF GPS coords are absent.
    xmp_gps_tags = [tag for tag in tags if is_xmp_group(tag.group) and tag.name in {"GPSLatitude", "GPSLongitude"}]
    qt_coords = _find_first(tags, ("GPSCoordinates",), ("QuickTime",))
    comp_lat = _find_first(tags, ("GPSLatitude",), ("Composite",))
    comp_lon = _find_first(tags, ("GPSLongitude",), ("Composite",))
    comp_pos = _find_first(tags, ("GPSPosition",), ("Composite",))

    if not gps_tags and not xmp_gps_tags and qt_coords is None and comp_lat is None and comp_lon is None and comp_pos is None:
        return GpsSummary(status="not_present", validation_status="not_present")

    if not has_raw_coords:
        if comp_lat is not None or comp_lon is not None:
            has_raw_coords = True
            coordinate_source = "Composite GPS"
            lat = _parse_coordinate(comp_lat, lat_ref, is_latitude=True)
            lon = _parse_coordinate(comp_lon, lon_ref, is_latitude=False)
            fallback_notes.append("Coordinates extracted from Composite GPS summary tags.")
        elif comp_pos is not None:
            has_raw_coords = True
            coordinate_source = "Composite GPS"
            lat, lon = _parse_coordinate_pair(comp_pos)
            fallback_notes.append("Coordinates extracted from Composite GPSPosition tag.")
        elif xmp_gps_tags:
            xmp_lat = _find_first(xmp_gps_tags, ("GPSLatitude",))
            xmp_lon = _find_first(xmp_gps_tags, ("GPSLongitude",))
            has_raw_coords = True
            coordinate_source = "XMP GPS"
            lat = _parse_coordinate(xmp_lat, None, is_latitude=True)
            lon = _parse_coordinate(xmp_lon, None, is_latitude=False)
            fallback_notes.append("Coordinates extracted from XMP GPS tags (not EXIF GPS IFD).")
        elif qt_coords is not None:
            has_raw_coords = True
            coordinate_source = "QuickTime GPS"
            lat, lon = _parse_coordinate_pair(qt_coords)
            fallback_notes.append("Coordinates extracted from QuickTime GPSCoordinates container tag.")

    if not has_raw_coords:
        return GpsSummary(
            status="found",
            validation_status="not_present",
            altitude=alt_val,
            gps_timestamp=combined_timestamp,
            direction=dir_val,
            validation_notes=[
                "GPS metadata tags exist, but no latitude or longitude coordinates are present."
            ],
        )

    if lat is None or lon is None:
        return GpsSummary(
            status="unreadable",
            validation_status="invalid",
            coordinate_source=coordinate_source,
            altitude=alt_val,
            gps_timestamp=combined_timestamp,
            direction=dir_val,
            validation_notes=[
                "GPS coordinate tags are incomplete or could not be parsed into valid decimal degrees."
            ],
        )

    if not (-90.0 <= lat <= 90.0) or not (-180.0 <= lon <= 180.0):
        return GpsSummary(
            status="found",
            validation_status="invalid",
            coordinate_source=coordinate_source,
            altitude=alt_val,
            gps_timestamp=combined_timestamp,
            direction=dir_val,
            validation_notes=[
                "GPS coordinates fall outside valid geographic bounds (latitude [-90, 90], longitude [-180, 180])."
            ],
        )

    if abs(lat) < 1e-9 and abs(lon) < 1e-9:
        return GpsSummary(
            status="found",
            validation_status="zero_placeholder",
            coordinate_source=coordinate_source,
            altitude=alt_val,
            gps_timestamp=combined_timestamp,
            direction=dir_val,
            validation_notes=[
                "GPS coordinates (0, 0) detected and withheld as a likely null/placeholder location."
            ],
        )

    # Check if secondary XMP/QuickTime coordinates conflict significantly with EXIF GPS
    if coordinate_source == "EXIF GPS" and xmp_gps_tags:
        xmp_lat = _parse_coordinate(_find_first(xmp_gps_tags, ("GPSLatitude",)), None, is_latitude=True)
        xmp_lon = _parse_coordinate(_find_first(xmp_gps_tags, ("GPSLongitude",)), None, is_latitude=False)
        if (
            xmp_lat is not None
            and xmp_lon is not None
            and -90.0 <= xmp_lat <= 90.0
            and -180.0 <= xmp_lon <= 180.0
            and (abs(xmp_lat - lat) > 0.01 or abs(xmp_lon - lon) > 0.01)
        ):
            fallback_notes.append(
                f"XMP GPS coordinates ({xmp_lat:.5f}, {xmp_lon:.5f}) differ from EXIF GPS coordinates ({lat:.5f}, {lon:.5f})."
            )

    rounded_lat = round(lat, 7)
    rounded_lon = round(lon, 7)

    return GpsSummary(
        status="found",
        validation_status="valid",
        latitude=rounded_lat,
        longitude=rounded_lon,
        latitude_dms=_format_dms(rounded_lat, is_latitude=True),
        longitude_dms=_format_dms(rounded_lon, is_latitude=False),
        coordinate_source=coordinate_source,
        altitude=alt_val,
        gps_timestamp=combined_timestamp,
        direction=dir_val,
        validation_notes=fallback_notes,
    )


def _build_iptc_summary(tags: list[RawMetadataTag]) -> IptcSummary:
    iptc_tags = [tag for tag in tags if tag.group == "IPTC"]
    if not iptc_tags:
        return IptcSummary(status="not_present")

    raw_keywords = _find_first(tags, ("Keywords",), ("IPTC",))
    keywords: list[str] = []
    if isinstance(raw_keywords, list):
        keywords = [str(item).strip() for item in raw_keywords if str(item).strip()]
    elif isinstance(raw_keywords, str) and raw_keywords.strip():
        keywords = [part.strip() for part in raw_keywords.split(",") if part.strip()]

    iptc_date = _as_optional_str(_find_first(tags, ("DateCreated",), ("IPTC",)))
    iptc_time = _as_optional_str(_find_first(tags, ("TimeCreated",), ("IPTC",)))
    date_created = (
        f"{iptc_date} {iptc_time}".strip()
        if (iptc_date and iptc_time)
        else (iptc_date or iptc_time)
    )

    return IptcSummary(
        status="found",
        creator=_as_optional_str(_find_first(tags, ("By-line", "Creator", "Artist"), ("IPTC",))),
        copyright=_as_optional_str(_find_first(tags, ("CopyrightNotice",), ("IPTC",))),
        description=_as_optional_str(_find_first(tags, ("Caption-Abstract", "Headline"), ("IPTC",))),
        keywords=keywords,
        city=_as_optional_str(_find_first(tags, ("City",), ("IPTC",))),
        country=_as_optional_str(
            _find_first(tags, ("Country-PrimaryLocationName", "Country"), ("IPTC",))
        ),
        state=_as_optional_str(_find_first(tags, ("Province-State",), ("IPTC",))),
        date_created=date_created,
        byline_title=_as_optional_str(_find_first(tags, ("By-lineTitle",), ("IPTC",))),
        originating_program=_as_optional_str(
            _find_first(tags, ("OriginatingProgram", "ProgramVersion"), ("IPTC",))
        ),
        credit=_as_optional_str(_find_first(tags, ("Credit", "Source"), ("IPTC",))),
    )


def _build_xmp_summary(tags: list[RawMetadataTag]) -> XmpSummary:
    xmp_tags = [tag for tag in tags if is_xmp_group(tag.group)]
    if not xmp_tags:
        return XmpSummary(status="not_present")

    history: list[str] = []
    document_properties: dict[str, Any] = {}
    mapped_names = {
        "Creator",
        "Author",
        "CreatorTool",
        "Software",
        "Application",
        "Description",
        "Title",
        "Rights",
        "Copyright",
        "CreateDate",
        "ModifyDate",
        "MetadataDate",
    }

    for tag in xmp_tags:
        if tag.name.startswith("History"):
            value_str = _as_optional_str(tag.value)
            if value_str:
                history.append(f"{tag.name}: {value_str}")
        elif tag.name not in mapped_names:
            document_properties[tag.qualified_name] = tag.value

    return XmpSummary(
        status="found",
        creator=_as_optional_str(_find_first(xmp_tags, ("Creator",))),
        author=_as_optional_str(_find_first(xmp_tags, ("Author", "Creator"))),
        software=_as_optional_str(_find_first(xmp_tags, ("CreatorTool", "Software"))),
        editing_application=_as_optional_str(_find_first(xmp_tags, ("CreatorTool", "Application"))),
        description=_as_optional_str(_find_first(xmp_tags, ("Description", "Title"))),
        copyright=_as_optional_str(_find_first(xmp_tags, ("Rights", "Copyright"))),
        create_date=_as_optional_str(_find_first(xmp_tags, ("CreateDate",))),
        modify_date=_as_optional_str(_find_first(xmp_tags, ("ModifyDate",))),
        metadata_date=_as_optional_str(_find_first(xmp_tags, ("MetadataDate",))),
        history=history,
        document_properties=document_properties,
    )


def _interpret_resolution_unit(raw_unit: Any) -> tuple[bool, str]:
    """Interpret ResolutionUnit without assuming DPI when the unit is absent or unspecified."""
    unit_str = _as_optional_str(raw_unit)
    if not unit_str:
        return False, "Unit not specified"

    lowered = unit_str.lower()
    if lowered in {"none", "1", "unknown", "not defined", "undefined"}:
        return False, "Unit not specified"
    if lowered in {"inches", "inch", "in", "2", "dpi"}:
        return True, "inches (DPI)"
    if lowered in {"cm", "centimeter", "centimeters", "3"}:
        return True, "pixels/cm"
    if lowered in {"meters", "meter", "m"}:
        return True, "pixels/meter"
    return True, unit_str


def _extract_resolution(tags: list[RawMetadataTag]) -> dict[str, Any]:
    """Extract XResolution, YResolution, and ResolutionUnit consistently from the same group."""
    for group in ("IFD0", "JFIF", "EXIF", "XMP-tiff"):
        group_tags = [tag for tag in tags if tag.group == group]
        if not group_tags:
            continue
        x_res = _find_first(group_tags, ("XResolution",))
        y_res = _find_first(group_tags, ("YResolution",))
        raw_unit = _find_first(group_tags, ("ResolutionUnit",))
        if x_res is not None or y_res is not None or raw_unit is not None:
            unit_specified, unit_label = _interpret_resolution_unit(raw_unit)
            resolution: dict[str, Any] = {
                "source_group": group,
                "unit_specified": unit_specified,
                "unit_label": unit_label,
            }
            if x_res is not None:
                resolution["x_resolution"] = x_res
            if y_res is not None:
                resolution["y_resolution"] = y_res
            if raw_unit is not None:
                resolution["resolution_unit"] = _as_optional_str(raw_unit)
            return resolution

    png_tags = [tag for tag in tags if tag.group == "PNG"]
    if png_tags:
        x_res = _find_first(png_tags, ("PixelsPerUnitX",))
        y_res = _find_first(png_tags, ("PixelsPerUnitY",))
        raw_unit = _find_first(png_tags, ("PixelUnits",))
        if x_res is not None or y_res is not None or raw_unit is not None:
            unit_specified, unit_label = _interpret_resolution_unit(raw_unit)
            resolution = {
                "source_group": "PNG",
                "unit_specified": unit_specified,
                "unit_label": unit_label,
            }
            if x_res is not None:
                resolution["x_resolution"] = x_res
            if y_res is not None:
                resolution["y_resolution"] = y_res
            if raw_unit is not None:
                resolution["resolution_unit"] = _as_optional_str(raw_unit)
            return resolution

    x_res = _find_first(tags, ("XResolution",))
    y_res = _find_first(tags, ("YResolution",))
    raw_unit = _find_first(tags, ("ResolutionUnit",))
    if x_res is not None or y_res is not None or raw_unit is not None:
        unit_specified, unit_label = _interpret_resolution_unit(raw_unit)
        resolution = {
            "unit_specified": unit_specified,
            "unit_label": unit_label,
        }
        if x_res is not None:
            resolution["x_resolution"] = x_res
        if y_res is not None:
            resolution["y_resolution"] = y_res
        if raw_unit is not None:
            resolution["resolution_unit"] = _as_optional_str(raw_unit)
        return resolution

    return {}


def _build_technical_summary(tags: list[RawMetadataTag]) -> TechnicalSummary:
    icc_tags = [tag for tag in tags if is_icc_group(tag.group)]
    icc_profile = {tag.name: tag.value for tag in icc_tags}

    resolution = _extract_resolution(tags)

    color_space = _as_optional_str(
        _find_first(tags, ("ColorSpace", "ColorSpaceData", "ColorType", "ColorComponents"))
    )
    compression = _as_optional_str(
        _find_first(tags, ("Compression", "EncodingProcess"))
    )
    bit_depth_raw = _find_first(tags, ("BitsPerSample", "BitDepth"))
    bit_depth: int | str | None = _as_optional_int(bit_depth_raw)
    if bit_depth is None:
        bit_depth = _as_optional_str(bit_depth_raw)
    orientation = _as_optional_str(_find_first(tags, ("Orientation",)))

    has_any = any(
        [
            color_space is not None,
            bool(icc_profile),
            bool(resolution),
            compression is not None,
            bit_depth is not None,
            orientation is not None,
        ]
    )

    return TechnicalSummary(
        status="found" if has_any else "not_present",
        color_space=color_space,
        icc_profile=icc_profile,
        resolution=resolution,
        compression=compression,
        bit_depth=bit_depth,
        orientation=orientation,
    )


def _build_additional_summary(tags: list[RawMetadataTag]) -> AdditionalMetadataSummary:
    maker_notes_groups = sorted({tag.group for tag in tags if is_maker_notes_group(tag.group)})
    maker_notes_count = sum(1 for tag in tags if is_maker_notes_group(tag.group))
    photoshop_count = sum(1 for tag in tags if tag.group == "Photoshop")

    thumb_names = {"ThumbnailImage", "PreviewImage", "JpgFromRaw"}
    thumb_tag = next(
        (
            tag
            for tag in tags
            if tag.group != "Composite" and tag.name in thumb_names
        ),
        None,
    )

    other_groups = sorted(
        {
            tag.group
            for tag in tags
            if is_other_descriptive_tag(tag) and tag.name not in thumb_names
        }
    )

    has_any = (
        maker_notes_count > 0
        or photoshop_count > 0
        or thumb_tag is not None
        or len(other_groups) > 0
    )

    return AdditionalMetadataSummary(
        status="found" if has_any else "not_present",
        has_maker_notes=maker_notes_count > 0,
        maker_notes_tag_count=maker_notes_count,
        maker_notes_groups=maker_notes_groups,
        has_photoshop_metadata=photoshop_count > 0,
        photoshop_tag_count=photoshop_count,
        has_embedded_thumbnail=thumb_tag is not None,
        thumbnail_info=_as_optional_str(thumb_tag.value) if thumb_tag else None,
        other_groups=other_groups,
    )


def build_inspection_response(
    *,
    validated: ValidatedImageUpload,
    exiftool_result: ExifToolRawResult,
) -> ImageInspectionResponse:
    """Normalize validated file metadata and ExifTool output into the API response schema."""
    raw_tags: list[RawMetadataTag] = []
    warnings: list[str] = list(exiftool_result.stderr_messages)
    unsupported_or_unreadable: list[str] = []

    raw_warning = exiftool_result.raw_metadata.get("ExifTool:Warning")
    if raw_warning:
        warnings.append(str(raw_warning))

    identifying_tags = 0
    technical_tags = 0

    for key, value in exiftool_result.raw_metadata.items():
        if key in EXCLUDED_EXIFTOOL_KEYS:
            continue
        group, name = _split_qualified_key(key)
        if group in EXCLUDED_GROUP_PREFIXES:
            continue
        preliminary = RawMetadataTag(
            group=group,
            name=name,
            qualified_name=key,
            value=value,
        )
        classification = classify_tag(preliminary)
        if classification == "identifying":
            identifying_tags += 1
        else:
            technical_tags += 1
        raw_tags.append(
            RawMetadataTag(
                group=group,
                name=name,
                qualified_name=key,
                value=value,
                classification=classification,
            )
        )

    width = _as_optional_int(_find_first(raw_tags, ("ImageWidth", "ExifImageWidth")))
    height = _as_optional_int(_find_first(raw_tags, ("ImageHeight", "ExifImageHeight")))
    detected_mime = (
        _as_optional_str(_find_first(raw_tags, ("MIMEType",), ("File",)))
        or validated.mime_type
    )
    sha256 = hashlib.sha256(validated.content).hexdigest()

    exif_summary = _build_exif_summary(raw_tags)
    gps_summary = _build_gps_summary(raw_tags)
    iptc_summary = _build_iptc_summary(raw_tags)
    xmp_summary = _build_xmp_summary(raw_tags)
    technical_summary = _build_technical_summary(raw_tags)
    additional_summary = _build_additional_summary(raw_tags)

    if gps_summary.status == "unreadable":
        unsupported_or_unreadable.extend(gps_summary.validation_notes)

    tags_by_group: dict[str, int] = {}
    for tag in raw_tags:
        tags_by_group[tag.group] = tags_by_group.get(tag.group, 0) + 1

    tag_groups = sorted(tags_by_group.keys())

    categories = MetadataCategories(
        exif=exif_summary,
        gps=gps_summary,
        iptc=iptc_summary,
        xmp=xmp_summary,
        technical=technical_summary,
        additional=additional_summary,
    )

    categories_present = [
        name
        for name, category in (
            ("exif", exif_summary),
            ("gps", gps_summary),
            ("iptc", iptc_summary),
            ("xmp", xmp_summary),
            ("technical", technical_summary),
            ("additional", additional_summary),
        )
        if category.status == "found"
    ]

    has_warnings = bool(warnings or unsupported_or_unreadable)

    response = ImageInspectionResponse(
        status="partial" if has_warnings else "ok",
        engine=EngineInfo(
            version=exiftool_result.version,
            status="partial_warnings" if has_warnings else "ok",
        ),
        file=FileInfo(
            filename=validated.filename,
            declared_extension=validated.declared_extension,
            detected_format=validated.detected_format,
            mime_type=detected_mime,
            size_bytes=validated.size_bytes,
            width=width,
            height=height,
            sha256=sha256,
        ),
        categories=categories,
        tag_groups=tag_groups,
        raw_tags=raw_tags,
        counts=MetadataCounts(
            total_tags=len(raw_tags),
            group_count=len(tag_groups),
            tags_by_group=dict(sorted(tags_by_group.items())),
            categories_present=categories_present,
            identifying_tags=identifying_tags,
            technical_tags=technical_tags,
        ),
        warnings=warnings,
        unsupported_or_unreadable=unsupported_or_unreadable,
    )

    file_width = _as_optional_int(_find_first(raw_tags, ("ImageWidth",), ("File",)))
    file_height = _as_optional_int(_find_first(raw_tags, ("ImageHeight",), ("File",)))
    advisory_warnings: list[str] = []
    _, anomaly_findings = analyze_metadata_anomalies(
        inspection=response,
        container_width=file_width if file_width is not None else width,
        container_height=file_height if file_height is not None else height,
    )
    for finding in anomaly_findings:
        if finding.severity in {"warning", "alert"}:
            advisory_warnings.append(f"{finding.title}: {finding.evidence}")
    if gps_summary.validation_status in {"invalid", "zero_placeholder"}:
        for note in gps_summary.validation_notes:
            if note not in advisory_warnings:
                advisory_warnings.append(note)

    if advisory_warnings:
        response = response.model_copy(update={"advisory_warnings": advisory_warnings})

    return response


def inspect_uploaded_image(
    *,
    raw_filename: str | None,
    data: bytes,
    settings: Settings,
) -> ImageInspectionResponse:
    """Validate an uploaded image and extract structured metadata using ExifTool."""
    validated = validate_uploaded_image(
        raw_filename=raw_filename,
        data=data,
        max_upload_size_bytes=settings.max_upload_size_bytes,
    )
    runner = ExifToolRunner(settings)
    exiftool_result = runner.extract_metadata(
        content=validated.content,
        safe_extension=validated.safe_extension,
    )
    return build_inspection_response(
        validated=validated,
        exiftool_result=exiftool_result,
    )
