import React from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { RoadMap } from "@/components/RoadMap";
import type { DefectsGeoJSON, SegmentsGeoJSON } from "@/lib/types";

const FIXTURE_DEFECTS: DefectsGeoJSON = {
  type: "FeatureCollection",
  features: [
    {
      type: "Feature",
      id: "def-1",
      geometry: { type: "Point", coordinates: [-46.6565, -23.5614] },
      properties: {
        kind: "defect",
        cls: "pothole",
        super_cls: "pothole",
        status: "confirmed",
        max_severity: "high",
        max_score: 0.89,
        n_observations: 3,
        first_seen_at: "2026-12-10T10:00:00Z",
        last_seen_at: "2026-12-13T12:00:00Z",
        geo_source: "exif",
        is_synthetic: false,
        segment_id: "seg-1",
        thumbnail_url: "/v1/frames/f1/image?overlay=true",
      },
    },
  ],
};

const FIXTURE_SEGMENTS: SegmentsGeoJSON = {
  type: "FeatureCollection",
  features: [
    {
      type: "Feature",
      id: "seg-1",
      geometry: {
        type: "LineString",
        coordinates: [
          [-46.6565, -23.5614],
          [-46.656, -23.5618],
        ],
      },
      properties: {
        kind: "segment",
        inspection_id: "insp-1",
        source: "trajectory",
        seq: 0,
        length_m: 50,
        isp: 62.4,
        isp_class: "fair",
        n_defects: 1,
      },
    },
  ],
};

describe("RoadMap", () => {
  it("renders GeoJSON defects and ISP segments with non-PCI disclaimer", () => {
    const onSelect = vi.fn();
    render(
      <RoadMap defects={FIXTURE_DEFECTS} segments={FIXTURE_SEGMENTS} onSelectDefect={onSelect} />
    );

    expect(screen.getByTestId("maplibre-canvas")).toBeInTheDocument();
    expect(screen.getByTestId("map-counts")).toHaveTextContent("1 defeitos · 1 trechos");
    expect(screen.getByText(/não é PCI ASTM D6433/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /pothole/i }));
    expect(onSelect).toHaveBeenCalledWith(FIXTURE_DEFECTS.features[0]);
  });
});
