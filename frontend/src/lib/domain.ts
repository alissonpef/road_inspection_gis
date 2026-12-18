import type { SegmentsGeoJSON } from "@/lib/types";
import {
  PT_BR_CLASS_LABELS,
  PT_BR_GEO_SOURCE_LABELS,
  PT_BR_QUALITY_REASON_LABELS,
  PT_BR_REVIEW_STATUS_LABELS,
  PT_BR_SEVERITY_LABELS,
  PT_BR_STATUS_LABELS,
} from "@/lib/locales/pt-BR";

export type BadgeTone = "danger" | "warning" | "success" | "info" | "neutral";

export interface ClassMeta {
  code: string;
  label: string;
  shortLabel: string;
  color: string;
  softBg: string;
}

const DEFECT_CLASS_STYLE: Record<string, { color: string; softBg: string }> = {
  pothole: { color: "#b83227", softBg: "#fceceb" },
  crack_alligator: { color: "#c85a17", softBg: "#fdf3ec" },
  crack_longitudinal: { color: "#a86b14", softBg: "#fbf4e4" },
  crack_transverse: { color: "#1d5f8a", softBg: "#ebf3f9" },
  patch: { color: "#5f6871", softBg: "#eaece8" },
};

export function getDefectMeta(cls: string): ClassMeta {
  const textMeta = PT_BR_CLASS_LABELS[cls];
  const style = DEFECT_CLASS_STYLE[cls];
  if (textMeta && style) {
    return { ...textMeta, ...style };
  }
  return {
    code: cls.slice(0, 3).toUpperCase(),
    label: cls,
    shortLabel: cls,
    color: "#5f6871",
    softBg: "#eaece8",
  };
}

export const SEVERITY_META: Record<string, { label: string; tone: BadgeTone; rank: number }> = {
  high: { label: PT_BR_SEVERITY_LABELS.high, tone: "danger", rank: 3 },
  medium: { label: PT_BR_SEVERITY_LABELS.medium, tone: "warning", rank: 2 },
  low: { label: PT_BR_SEVERITY_LABELS.low, tone: "neutral", rank: 1 },
};

export const STATUS_META: Record<string, { label: string; tone: BadgeTone }> = {
  open: { label: PT_BR_STATUS_LABELS.open, tone: "warning" },
  confirmed: { label: PT_BR_STATUS_LABELS.confirmed, tone: "info" },
  rejected: { label: PT_BR_STATUS_LABELS.rejected, tone: "neutral" },
  repaired_suspected: { label: PT_BR_STATUS_LABELS.repaired_suspected, tone: "success" },
};

export const REVIEW_STATUS_LABELS: Record<string, { label: string; tone: BadgeTone }> = {
  pending: { label: PT_BR_REVIEW_STATUS_LABELS.pending, tone: "warning" },
  accepted: { label: PT_BR_REVIEW_STATUS_LABELS.accepted, tone: "success" },
  rejected: { label: PT_BR_REVIEW_STATUS_LABELS.rejected, tone: "neutral" },
  relabeled: { label: PT_BR_REVIEW_STATUS_LABELS.relabeled, tone: "info" },
  auto_accepted: { label: PT_BR_REVIEW_STATUS_LABELS.auto_accepted, tone: "success" },
};

export const GEO_SOURCE_LABELS = PT_BR_GEO_SOURCE_LABELS;

export const QUALITY_REASON_LABELS = PT_BR_QUALITY_REASON_LABELS;

export const ISP_COLORS: Record<"good" | "fair" | "poor", string> = {
  good: "#1f7a4c",
  fair: "#c87a14",
  poor: "#b83227",
};

export const CLASS_COLORS: Record<string, string> = {
  pothole: "#b83227",
  crack_alligator: "#c85a17",
  crack_longitudinal: "#a86b14",
  crack_transverse: "#1d5f8a",
  patch: "#5f6871",
};

export function formatScore(score: number): string {
  return `${Math.round(score * 100)}%`;
}

export function formatDateTimeBR(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return new Intl.DateTimeFormat("pt-BR", {
    day: "2-digit",
    month: "2-digit",
    year: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  }).format(d);
}

export function formatCoords(
  lat: number | null | undefined,
  lon: number | null | undefined
): string {
  if (lat === null || lat === undefined || lon === null || lon === undefined) return "—";
  return `${lat.toFixed(5)}, ${lon.toFixed(5)}`;
}

export interface CorridorSummary {
  averageIsp: number | null;
  totalLengthM: number;
  good: number;
  fair: number;
  poor: number;
}

export function computeCorridorSummary(segments: SegmentsGeoJSON): CorridorSummary {
  let weightedSum = 0;
  let ispLengthM = 0;
  let totalLengthM = 0;
  let good = 0;
  let fair = 0;
  let poor = 0;

  for (const feat of segments.features) {
    const len = feat.properties.length_m || 0;
    totalLengthM += len;
    if (feat.properties.isp !== null && len > 0) {
      weightedSum += feat.properties.isp * len;
      ispLengthM += len;
    }
    if (feat.properties.isp_class === "good") good += 1;
    else if (feat.properties.isp_class === "fair") fair += 1;
    else if (feat.properties.isp_class === "poor") poor += 1;
  }

  return {
    averageIsp: ispLengthM > 0 ? weightedSum / ispLengthM : null,
    totalLengthM,
    good,
    fair,
    poor,
  };
}
