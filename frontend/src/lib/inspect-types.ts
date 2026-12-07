/**
 * TypeScript interfaces matching the FastAPI POST /api/v1/inspect/image response model.
 */

export type TagClassification = "identifying" | "technical";

export type CategoryStatus =
  | "found"
  | "not_present"
  | "not_checked"
  | "unreadable"
  | "unsupported"
  | "extraction_failed";

export type GpsValidationStatus =
  | "valid"
  | "not_present"
  | "invalid"
  | "zero_placeholder";

export interface EngineInfo {
  name: "ExifTool";
  version: string;
  status: "ok" | "partial_warnings";
}

export interface InspectedFileInfo {
  filename: string;
  declared_extension: string | null;
  detected_format: "JPEG" | "PNG" | "TIFF" | "WebP" | "HEIC";
  mime_type: string;
  size_bytes: number;
  width: number | null;
  height: number | null;
  sha256?: string | null;
}

export interface ExifSummary {
  status: CategoryStatus;
  camera_make: string | null;
  camera_model: string | null;
  lens_info: string | null;
  exposure_time: string | null;
  aperture: string | null;
  iso: number | string | null;
  focal_length: string | null;
  flash: string | null;
  white_balance: string | null;
  metering_mode: string | null;
  orientation: string | null;
  exposure_program: string | null;
  date_time_original?: string | null;
  create_date?: string | null;
  modify_date?: string | null;
  offset_time?: string | null;
  software?: string | null;
  artist?: string | null;
  copyright?: string | null;
  user_comment?: string | null;
  image_description?: string | null;
  serial_number?: string | null;
}

export interface GpsSummary {
  status: CategoryStatus;
  validation_status: GpsValidationStatus;
  latitude: number | null;
  longitude: number | null;
  latitude_dms?: string | null;
  longitude_dms?: string | null;
  coordinate_source?: string | null;
  altitude: number | string | null;
  gps_timestamp: string | null;
  direction: number | string | null;
  validation_notes: string[];
}

export interface IptcSummary {
  status: CategoryStatus;
  creator: string | null;
  copyright: string | null;
  description: string | null;
  keywords: string[];
  city: string | null;
  country: string | null;
  state?: string | null;
  date_created?: string | null;
  byline_title?: string | null;
  originating_program?: string | null;
  credit?: string | null;
}

export interface XmpSummary {
  status: CategoryStatus;
  creator: string | null;
  author: string | null;
  software: string | null;
  editing_application: string | null;
  description: string | null;
  copyright: string | null;
  create_date?: string | null;
  modify_date?: string | null;
  metadata_date?: string | null;
  history: string[];
  document_properties: Record<string, unknown>;
}

export interface TechnicalSummary {
  status: CategoryStatus;
  color_space: string | null;
  icc_profile: Record<string, unknown>;
  resolution: Record<string, unknown>;
  compression: string | null;
  bit_depth: number | string | null;
  orientation: string | null;
}

export interface AdditionalMetadataSummary {
  status: CategoryStatus;
  has_maker_notes: boolean;
  maker_notes_tag_count: number;
  maker_notes_groups?: string[];
  has_photoshop_metadata: boolean;
  photoshop_tag_count: number;
  has_embedded_thumbnail: boolean;
  thumbnail_info: string | null;
  other_groups: string[];
}

export interface MetadataCategories {
  exif: ExifSummary;
  gps: GpsSummary;
  iptc: IptcSummary;
  xmp: XmpSummary;
  technical: TechnicalSummary;
  additional: AdditionalMetadataSummary;
}

export interface RawMetadataTag {
  group: string;
  name: string;
  qualified_name: string;
  value: unknown;
  classification?: TagClassification | null;
}

export interface MetadataCounts {
  total_tags: number;
  group_count: number;
  tags_by_group: Record<string, number>;
  categories_present: string[];
  identifying_tags?: number;
  technical_tags?: number;
}

export interface ImageInspectionResponse {
  status: "ok" | "partial";
  engine: EngineInfo;
  file: InspectedFileInfo;
  categories: MetadataCategories;
  tag_groups: string[];
  raw_tags: RawMetadataTag[];
  counts: MetadataCounts;
  warnings: string[];
  unsupported_or_unreadable: string[];
  advisory_warnings?: string[];
}
