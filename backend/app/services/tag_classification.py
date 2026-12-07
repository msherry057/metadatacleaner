"""Shared classification rules separating technical/container tags from identifying metadata."""

from typing import Any

from app.schemas.inspect import (
    ImageInspectionResponse,
    RawMetadataTag,
    TagClassification,
)

PNG_STRUCTURAL_TAGS = {
    "ImageWidth",
    "ImageHeight",
    "BitDepth",
    "ColorType",
    "Compression",
    "Filter",
    "Interlace",
    "Palette",
    "Transparency",
    "Gamma",
    "SRGBRendering",
    "SignificantBits",
    "BackgroundColor",
    "PixelsPerUnitX",
    "PixelsPerUnitY",
    "PixelUnits",
}

JFIF_STRUCTURAL_TAGS = {
    "JFIFVersion",
    "ResolutionUnit",
    "XResolution",
    "YResolution",
    "ThumbnailWidth",
    "ThumbnailHeight",
}

RIFF_STRUCTURAL_TAGS = {
    "VP8Version",
    "ImageWidth",
    "ImageHeight",
    "HorizontalScale",
    "VerticalScale",
    "Alpha",
    "Animation",
    "WebPFlags",
    "WebPVersion",
}

# JPEG APP14 ("Adobe") encoding and color transform flags required for decoding.
ADOBE_APP14_TECHNICAL_TAGS = {
    "DCTEncodeVersion",
    "APP14Flags0",
    "APP14Flags1",
    "ColorTransform",
}

# ISO BMFF / HEIC container decoding descriptors under ExifTool's QuickTime group.
QUICKTIME_STRUCTURAL_TAGS = {
    "MajorBrand",
    "MinorVersion",
    "CompatibleBrands",
    "HandlerType",
    "HandlerClass",
    "ImageWidth",
    "ImageHeight",
    "ExifImageWidth",
    "ExifImageHeight",
    "BitDepth",
    "ImageSpatialExtent",
    "ImagePixelDepth",
    "ColorProfiles",
    "ColorRepresentation",
    "PixelAspectRatio",
    "CleanAperture",
    "MatrixStructure",
    "MediaDataSize",
    "MediaDataOffset",
    "PrimaryItemReference",
    "ItemLocation",
    "Rotation",
    "XResolution",
    "YResolution",
    "GraphicsMode",
    "OpColor",
    "ChromaFormat",
    "CompressorID",
    "AudioFormat",
    "AudioChannels",
    "AudioSampleRate",
    "AudioBitsPerSample",
    "TrackID",
    "TrackLayer",
    "TrackVolume",
    "Balance",
    "GenFlags",
    "GenMediaVersion",
    "GenGraphicsMode",
    "GenOpColor",
}

# Baseline TIFF IFD0 raster-layout structural tags required to decode image samples.
TIFF_IFD0_STRUCTURAL_TAGS = {
    "SubfileType",
    "ImageWidth",
    "ImageHeight",
    "BitsPerSample",
    "Compression",
    "PhotometricInterpretation",
    "FillOrder",
    "StripOffsets",
    "SamplesPerPixel",
    "RowsPerStrip",
    "StripByteCounts",
    "MinSampleValue",
    "MaxSampleValue",
    "PlanarConfiguration",
    "GrayResponseUnit",
    "GrayResponseCurve",
    "T4Options",
    "T6Options",
    "ResolutionUnit",
    "XResolution",
    "YResolution",
    "PageNumber",
    "TransferFunction",
    "Predictor",
    "TileWidth",
    "TileLength",
    "TileOffsets",
    "TileByteCounts",
    "ExtraSamples",
    "SampleFormat",
    "SMinSampleValue",
    "SMaxSampleValue",
    "ColorMap",
    "HalftoneHints",
    "YCbCrCoefficients",
    "YCbCrSubSampling",
    "YCbCrPositioning",
    "ReferenceBlackWhite",
}

# Derived Composite values that represent non-identifying geometry/optics only.
COMPOSITE_TECHNICAL_TAGS = {
    "ImageSize",
    "Megapixels",
    "Aperture",
    "ShutterSpeed",
    "CircleOfConfusion",
    "FOV",
    "FocalLength35efl",
    "HyperfocalDistance",
    "LightValue",
    "ScaleFactor35efl",
    "RedBalance",
    "BlueBalance",
    "WB_RGGBLevels",
    "CFAPattern",
    "ISO",
}

# ExifTool -G1 vendor family groups emitted for embedded camera/device MakerNotes.
MAKER_NOTES_VENDOR_GROUPS = {
    "MakerNotes",
    "MakerNoteUnknown",
    "Canon",
    "CanonCustom",
    "Nikon",
    "NikonCustom",
    "NikonSettings",
    "Sony",
    "SonyIDC",
    "Apple",
    "Samsung",
    "Google",
    "Fujifilm",
    "Olympus",
    "Panasonic",
    "Pentax",
    "Sigma",
    "Leica",
    "Ricoh",
    "Casio",
    "Minolta",
    "Kodak",
    "PhaseOne",
    "Hasselblad",
    "GoPro",
    "DJI",
    "Motorola",
    "Xiaomi",
    "OnePlus",
    "Huawei",
    "Qualcomm",
}

EXIF_GROUPS = {"IFD0", "IFD1", "ExifIFD", "InteropIFD"}

CORE_TRACKED_GROUPS = EXIF_GROUPS | MAKER_NOTES_VENDOR_GROUPS | {
    "GPS",
    "IPTC",
    "Photoshop",
}


def is_maker_notes_group(group: str) -> bool:
    """Return True if the ExifTool -G1 group belongs to camera/vendor MakerNotes."""
    return group in MAKER_NOTES_VENDOR_GROUPS or group.startswith("MakerNote")


def is_icc_group(group: str) -> bool:
    """Return True if the group belongs to an embedded ICC color profile."""
    return group == "ICC_Profile" or group.startswith("ICC-")


def is_xmp_group(group: str) -> bool:
    """Return True if the group belongs to XMP metadata."""
    return group == "XMP" or group.startswith("XMP-")


def is_technical_tag(tag: RawMetadataTag) -> bool:
    """Return True for file/container/encoding/derived tags rather than embedded descriptive metadata."""
    if tag.group == "File":
        # JPEG COM (0xFFFE) comment segments are surfaced by ExifTool under File:Comment.
        return tag.name != "Comment"
    if tag.group == "Composite":
        return tag.name in COMPOSITE_TECHNICAL_TAGS
    if is_icc_group(tag.group):
        return True
    if tag.group == "Adobe":
        return tag.name in ADOBE_APP14_TECHNICAL_TAGS
    if tag.group == "PNG":
        return tag.name in PNG_STRUCTURAL_TAGS
    if tag.group == "JFIF":
        return tag.name in JFIF_STRUCTURAL_TAGS
    if tag.group == "RIFF":
        return tag.name in RIFF_STRUCTURAL_TAGS
    if tag.group == "QuickTime":
        return tag.name in QUICKTIME_STRUCTURAL_TAGS
    if tag.group == "IFD0":
        return tag.name in TIFF_IFD0_STRUCTURAL_TAGS
    return False


def is_other_descriptive_tag(tag: RawMetadataTag) -> bool:
    """Return True for non-technical descriptive/comment tags outside EXIF/GPS/IPTC/XMP/MakerNotes/Photoshop."""
    if is_technical_tag(tag):
        return False
    if tag.group in CORE_TRACKED_GROUPS or is_maker_notes_group(tag.group) or is_xmp_group(tag.group):
        return False
    return True


def classify_tag(tag: RawMetadataTag) -> TagClassification:
    """Classify a raw metadata tag as 'technical' or 'identifying'."""
    return "technical" if is_technical_tag(tag) else "identifying"


def partition_tags_by_classification(
    tags: list[RawMetadataTag],
) -> tuple[list[RawMetadataTag], list[RawMetadataTag]]:
    """Split raw tags into (identifying_tags, technical_tags) preserving order."""
    identifying_tags: list[RawMetadataTag] = []
    technical_tags: list[RawMetadataTag] = []
    for tag in tags:
        if is_technical_tag(tag):
            technical_tags.append(tag)
        else:
            identifying_tags.append(tag)
    return identifying_tags, technical_tags


def has_comments_or_other_descriptive_tags(tags: list[RawMetadataTag]) -> bool:
    """Return True when any non-technical comment or unclassified descriptive tag exists."""
    return any(is_other_descriptive_tag(tag) for tag in tags)


def extract_identifying_category_presence(
    inspection: ImageInspectionResponse,
) -> dict[str, bool]:
    """Summarize presence of tracked identifying metadata categories from an inspection."""
    cats = inspection.categories
    return {
        "exif": cats.exif.status == "found",
        "gps": cats.gps.status == "found",
        "iptc": cats.iptc.status == "found",
        "xmp": cats.xmp.status == "found",
        "maker_notes": cats.additional.has_maker_notes,
        "photoshop": cats.additional.has_photoshop_metadata,
        "embedded_thumbnail": cats.additional.has_embedded_thumbnail,
        "comments_and_text": has_comments_or_other_descriptive_tags(inspection.raw_tags),
    }


_ORIENTATION_LABEL_TO_CODE: dict[str, int] = {
    "horizontal (normal)": 1,
    "normal": 1,
    "mirror horizontal": 2,
    "rotate 180": 3,
    "mirror vertical": 4,
    "mirror horizontal and rotate 270 cw": 5,
    "rotate 90 cw": 6,
    "mirror horizontal and rotate 90 cw": 7,
    "rotate 270 cw": 8,
}


def parse_exif_orientation_code(raw_orientation: Any) -> int | None:
    """Normalize numeric or ExifTool string Orientation values into EXIF code 1..8."""
    if raw_orientation is None or isinstance(raw_orientation, bool):
        return None
    if isinstance(raw_orientation, int):
        return raw_orientation if 1 <= raw_orientation <= 8 else None
    text = str(raw_orientation).strip()
    if not text:
        return None
    if text.isdigit():
        num = int(text)
        return num if 1 <= num <= 8 else None
    return _ORIENTATION_LABEL_TO_CODE.get(text.lower())
