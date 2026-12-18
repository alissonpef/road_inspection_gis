import type {
  DefectsGeoJSON,
  GeoFeature,
  PointGeom,
  DefectProperties,
  PredictResponse,
  ReviewDecisionPayload,
  ReviewItem,
  SegmentsGeoJSON,
} from "./types";

export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://localhost:8000";

export async function fetchDefects(params: {
  bbox: string;
  cls?: string;
  status?: string;
  includeSynthetic?: boolean;
}): Promise<DefectsGeoJSON> {
  const qs = new URLSearchParams({
    bbox: params.bbox,
    include_synthetic: String(Boolean(params.includeSynthetic)),
  });
  if (params.cls) qs.set("cls", params.cls);
  if (params.status) qs.set("status", params.status);
  const res = await fetch(`${API_BASE}/v1/defects?${qs.toString()}`);
  if (!res.ok) throw new Error(`Failed to fetch defects (${res.status})`);
  return (await res.json()) as DefectsGeoJSON;
}

export async function fetchDefectDetail(
  defectId: string
): Promise<GeoFeature<PointGeom, DefectProperties>> {
  const res = await fetch(`${API_BASE}/v1/defects/${defectId}`);
  if (!res.ok) throw new Error(`Failed to fetch defect ${defectId}`);
  return (await res.json()) as GeoFeature<PointGeom, DefectProperties>;
}

export async function fetchSegments(bbox: string): Promise<SegmentsGeoJSON> {
  const qs = new URLSearchParams({ bbox });
  const res = await fetch(`${API_BASE}/v1/segments?${qs.toString()}`);
  if (!res.ok) throw new Error(`Failed to fetch segments (${res.status})`);
  return (await res.json()) as SegmentsGeoJSON;
}

export async function fetchReviewQueue(limit = 20): Promise<ReviewItem[]> {
  const res = await fetch(`${API_BASE}/v1/review/queue?limit=${limit}`);
  if (!res.ok) throw new Error(`Failed to fetch review queue (${res.status})`);
  return (await res.json()) as ReviewItem[];
}

export async function submitReview(
  observationId: string,
  payload: ReviewDecisionPayload,
  apiKey?: string
): Promise<{ observation_id: string; review_status: string; defect_status: string | null }> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (apiKey) headers["X-API-Key"] = apiKey;
  const res = await fetch(`${API_BASE}/v1/review/${observationId}`, {
    method: "POST",
    headers,
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(`Failed to submit review (${res.status})`);
  return (await res.json()) as {
    observation_id: string;
    review_status: string;
    defect_status: string | null;
  };
}

export interface ModelVariant {
  id: string;
  family: string;
  license: string;
}

export async function fetchPredictVariants(): Promise<{
  detectors: ModelVariant[];
}> {
  const res = await fetch(`${API_BASE}/v1/predict/variants`);
  if (!res.ok) return { detectors: [] };
  return (await res.json()) as {
    detectors: ModelVariant[];
  };
}

export async function predictImage(
  file: Blob,
  filename: string,
  scoreThreshold?: number,
  detector?: string
): Promise<PredictResponse> {
  const form = new FormData();
  form.append("image", file, filename);
  const qs = new URLSearchParams();
  if (typeof scoreThreshold === "number") qs.set("score_threshold", scoreThreshold.toFixed(2));
  if (detector) qs.set("detector", detector);
  const query = qs.toString() ? `?${qs.toString()}` : "";
  const res = await fetch(`${API_BASE}/v1/predict${query}`, {
    method: "POST",
    body: form,
  });
  if (!res.ok) throw new Error(`Inference failed (${res.status})`);
  return (await res.json()) as PredictResponse;
}
