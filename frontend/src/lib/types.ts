export type DefectClass =
  "crack_longitudinal" | "crack_transverse" | "crack_alligator" | "pothole" | "patch";

export type Severity = "low" | "medium" | "high";

type IspClass = "good" | "fair" | "poor";

interface ObservationHistoryItem {
  observation_id: string;
  frame_id: string;
  inspection_id: string;
  cls: DefectClass;
  score: number;
  severity: Severity;
  review_status: string;
  captured_at: string | null;
  geo_source?: string | null;
  image_url: string;
}

export interface DefectProperties {
  kind: "defect";
  cls: DefectClass;
  super_cls: string;
  status: "open" | "confirmed" | "rejected" | "repaired_suspected";
  max_severity: Severity;
  max_score: number;
  n_observations: number;
  first_seen_at: string | null;
  last_seen_at: string | null;
  geo_source: string | null;
  is_synthetic: boolean;
  segment_id: string | null;
  thumbnail_url: string | null;
  observations?: ObservationHistoryItem[];
}

interface SegmentProperties {
  kind: "segment";
  inspection_id: string | null;
  source: string;
  seq: number | null;
  length_m: number;
  isp: number | null;
  isp_class: IspClass | null;
  n_defects: number;
}

export interface GeoFeature<G, P> {
  type: "Feature";
  id: string;
  geometry: G;
  properties: P;
}

export interface PointGeom {
  type: "Point";
  coordinates: [number, number];
}

interface LineStringGeom {
  type: "LineString";
  coordinates: [number, number][];
}

interface FeatureCollection<G, P> {
  type: "FeatureCollection";
  metadata?: {
    generated_at?: string;
    isp_definition?: string;
    attribution?: string[];
  };
  features: GeoFeature<G, P>[];
}

export type DefectsGeoJSON = FeatureCollection<PointGeom, DefectProperties>;
export type SegmentsGeoJSON = FeatureCollection<LineStringGeom, SegmentProperties>;

export interface ReviewItem {
  observation_id: string;
  defect_id: string | null;
  frame_id: string;
  image_url: string;
  cls: DefectClass;
  score: number;
  bbox: { x1: number; y1: number; x2: number; y2: number };
  captured_at: string | null;
  lat: number | null;
  lon: number | null;
}

export interface ReviewDecisionPayload {
  action: "accept" | "reject" | "relabel";
  new_cls?: DefectClass;
  reviewer: string;
  comment?: string;
}

interface QualityReport {
  blur_laplacian_var: number;
  brightness_mean: number;
  saturated_ratio: number;
  is_usable: boolean;
  reasons: ("blurry" | "too_dark" | "too_bright" | "saturated")[];
}

export interface PredictDetection {
  cls: DefectClass;
  super_cls: string;
  score: number;
  bbox: { x1: number; y1: number; x2: number; y2: number };
  severity: Severity;
}

export interface PredictResponse {
  image_width: number;
  image_height: number;
  quality: QualityReport;
  detections: PredictDetection[];
  model_versions: Record<string, string>;
  timings_ms: Record<string, number>;
}

export interface BlindSample {
  id: string;
  filename: string;
  url: string;
  label: string;
  country: string;
  source_file: string;
  note: string;
  license: string;
  width: number;
  height: number;
  size_kb: number;
}
