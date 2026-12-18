"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { CrosshairIcon, MinusIcon, PlusIcon } from "@/components/Icons";
import { CLASS_COLORS, ISP_COLORS } from "@/lib/domain";
import { PT_BR_MAP_STRINGS } from "@/lib/locales/pt-BR";
import type {
  DefectProperties,
  DefectsGeoJSON,
  GeoFeature,
  PointGeom,
  SegmentsGeoJSON,
} from "@/lib/types";

const MAP_STYLE_URL =
  process.env.NEXT_PUBLIC_MAP_STYLE_URL || "https://tiles.openfreemap.org/styles/liberty";
const DEFAULT_CENTER: [number, number] = [-46.652, -23.564];
const DEFAULT_ZOOM = 14;

interface RoadMapCanvasProps {
  defects: DefectsGeoJSON;
  segments: SegmentsGeoJSON;
  selectedDefectId: string | null;
  onSelectDefect: (feature: GeoFeature<PointGeom, DefectProperties>) => void;
}

export function RoadMapCanvas({
  defects,
  segments,
  selectedDefectId,
  onSelectDefect,
}: RoadMapCanvasProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<import("maplibre-gl").Map | null>(null);
  const loadedRef = useRef(false);
  const hasAutoFittedRef = useRef(false);
  const defectsRef = useRef(defects);
  const segmentsRef = useRef(segments);
  const onSelectRef = useRef(onSelectDefect);

  const [showSegments, setShowSegments] = useState(true);
  const [showDefects, setShowDefects] = useState(true);

  defectsRef.current = defects;
  segmentsRef.current = segments;
  onSelectRef.current = onSelectDefect;

  const fitDataBounds = useCallback(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current) return;

    const coords: [number, number][] = [];
    for (const f of defectsRef.current.features) {
      coords.push(f.geometry.coordinates);
    }
    for (const s of segmentsRef.current.features) {
      for (const c of s.geometry.coordinates) {
        coords.push(c);
      }
    }
    if (coords.length === 0) return;

    let minLon = coords[0][0];
    let maxLon = coords[0][0];
    let minLat = coords[0][1];
    let maxLat = coords[0][1];
    for (const [lon, lat] of coords) {
      if (lon < minLon) minLon = lon;
      if (lon > maxLon) maxLon = lon;
      if (lat < minLat) minLat = lat;
      if (lat > maxLat) maxLat = lat;
    }

    if (Math.abs(maxLon - minLon) < 0.0005 && Math.abs(maxLat - minLat) < 0.0005) {
      map.easeTo({ center: [minLon, minLat], zoom: 16, duration: 350 });
      return;
    }

    map.fitBounds(
      [
        [minLon, minLat],
        [maxLon, maxLat],
      ],
      { padding: 56, maxZoom: 17, duration: 400 }
    );
  }, []);

  useEffect(() => {
    if (!containerRef.current || typeof window === "undefined") return;
    if (navigator.userAgent.includes("jsdom")) return;

    let cancelled = false;
    let mapInstance: import("maplibre-gl").Map | null = null;

    import("maplibre-gl").then((maplibregl) => {
      if (cancelled || !containerRef.current) return;
      const map = new maplibregl.Map({
        container: containerRef.current,
        style: MAP_STYLE_URL,
        center: DEFAULT_CENTER,
        zoom: DEFAULT_ZOOM,
        attributionControl: false,
      });
      mapInstance = map;
      mapRef.current = map;

      map.on("styleimagemissing", (ev) => {
        if (!map.hasImage(ev.id)) {
          map.addImage(ev.id, { width: 1, height: 1, data: new Uint8Array([0, 0, 0, 0]) });
        }
      });

      map.on("load", () => {
        if (cancelled) return;
        loadedRef.current = true;

        map.addSource("segments", {
          type: "geojson",
          data: segmentsRef.current as unknown as GeoJSON.FeatureCollection,
        });
        map.addLayer({
          id: "segments-casing",
          type: "line",
          source: "segments",
          layout: { "line-cap": "round", "line-join": "round" },
          paint: { "line-width": 8.5, "line-color": "#ffffff", "line-opacity": 0.85 },
        });
        map.addLayer({
          id: "segments-line",
          type: "line",
          source: "segments",
          layout: { "line-cap": "round", "line-join": "round" },
          paint: {
            "line-width": 5.5,
            "line-color": [
              "match",
              ["get", "isp_class"],
              "good",
              ISP_COLORS.good,
              "fair",
              ISP_COLORS.fair,
              "poor",
              ISP_COLORS.poor,
              "#5f6871",
            ],
          },
        });

        map.addSource("defects", {
          type: "geojson",
          data: defectsRef.current as unknown as GeoJSON.FeatureCollection,
        });
        map.addLayer({
          id: "defects-circle",
          type: "circle",
          source: "defects",
          paint: {
            "circle-stroke-color": "#ffffff",
            "circle-stroke-width": 2,
            "circle-radius": ["match", ["get", "max_severity"], "high", 9.5, "medium", 7.5, 6],
            "circle-color": [
              "match",
              ["get", "cls"],
              "pothole",
              CLASS_COLORS.pothole,
              "crack_alligator",
              CLASS_COLORS.crack_alligator,
              "crack_longitudinal",
              CLASS_COLORS.crack_longitudinal,
              "crack_transverse",
              CLASS_COLORS.crack_transverse,
              "patch",
              CLASS_COLORS.patch,
              "#5f6871",
            ],
          },
        });

        map.addSource("selected-defect", {
          type: "geojson",
          data: { type: "FeatureCollection", features: [] },
        });
        map.addLayer({
          id: "defects-selected-ring",
          type: "circle",
          source: "selected-defect",
          paint: {
            "circle-radius": 15,
            "circle-color": "rgba(200, 90, 23, 0.16)",
            "circle-stroke-color": "#c85a17",
            "circle-stroke-width": 2.5,
          },
        });

        map.on("mouseenter", "defects-circle", () => {
          map.getCanvas().style.cursor = "pointer";
        });
        map.on("mouseleave", "defects-circle", () => {
          map.getCanvas().style.cursor = "";
        });
        map.on("click", "defects-circle", (ev) => {
          const clicked = ev.features?.[0];
          if (!clicked) return;
          const found = defectsRef.current.features.find(
            (f) => String(f.id) === String(clicked.id)
          );
          if (found) onSelectRef.current(found);
        });

        if (
          !hasAutoFittedRef.current &&
          (defectsRef.current.features.length > 0 || segmentsRef.current.features.length > 0)
        ) {
          hasAutoFittedRef.current = true;
          fitDataBounds();
        }
      });
    });

    return () => {
      cancelled = true;
      loadedRef.current = false;
      mapRef.current = null;
      mapInstance?.remove();
    };
  }, [fitDataBounds]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current) return;
    const segSource = map.getSource("segments") as import("maplibre-gl").GeoJSONSource | undefined;
    segSource?.setData(segments as unknown as GeoJSON.FeatureCollection);
    const defSource = map.getSource("defects") as import("maplibre-gl").GeoJSONSource | undefined;
    defSource?.setData(defects as unknown as GeoJSON.FeatureCollection);
    if (
      !hasAutoFittedRef.current &&
      (defects.features.length > 0 || segments.features.length > 0)
    ) {
      hasAutoFittedRef.current = true;
      fitDataBounds();
    }
  }, [defects, segments, fitDataBounds]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current) return;
    const selSource = map.getSource("selected-defect") as
      import("maplibre-gl").GeoJSONSource | undefined;
    const selected = selectedDefectId
      ? (defects.features.find((f) => f.id === selectedDefectId) ?? null)
      : null;
    selSource?.setData({
      type: "FeatureCollection",
      features: selected ? [selected as unknown as GeoJSON.Feature] : [],
    });
    if (selected) {
      map.easeTo({
        center: selected.geometry.coordinates,
        zoom: Math.max(map.getZoom(), 15.5),
        duration: 320,
      });
    }
  }, [selectedDefectId, defects]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current) return;
    const segVis = showSegments ? "visible" : "none";
    const defVis = showDefects ? "visible" : "none";
    if (map.getLayer("segments-line")) map.setLayoutProperty("segments-line", "visibility", segVis);
    if (map.getLayer("segments-casing")) {
      map.setLayoutProperty("segments-casing", "visibility", segVis);
    }
    if (map.getLayer("defects-circle"))
      map.setLayoutProperty("defects-circle", "visibility", defVis);
    if (map.getLayer("defects-selected-ring")) {
      map.setLayoutProperty("defects-selected-ring", "visibility", defVis);
    }
  }, [showSegments, showDefects]);

  const t = PT_BR_MAP_STRINGS;
  return (
    <div className="map-stage">
      <div
        ref={containerRef}
        data-testid="maplibre-canvas"
        className="map-canvas"
        aria-label={t.canvasLabel}
      />

      <div className="map-layer-pill" role="group" aria-label={t.layersGroupLabel}>
        <button
          type="button"
          className={`layer-toggle ${showSegments ? "is-on" : ""}`}
          aria-pressed={showSegments}
          onClick={() => setShowSegments((prev) => !prev)}
        >
          <span className="layer-swatch line" style={{ background: ISP_COLORS.good }} />
          {t.layerSegments}
        </button>
        <button
          type="button"
          className={`layer-toggle ${showDefects ? "is-on" : ""}`}
          aria-pressed={showDefects}
          onClick={() => setShowDefects((prev) => !prev)}
        >
          <span className="layer-swatch" style={{ background: CLASS_COLORS.pothole }} />
          {t.layerDefects}
        </button>
      </div>

      <div className="map-controls" role="group" aria-label={t.controlsGroupLabel}>
        <div className="map-control-group">
          <button
            type="button"
            className="map-ctrl-btn"
            aria-label={t.zoomInLabel}
            title={t.zoomInTitle}
            onClick={() => mapRef.current?.zoomIn({ duration: 220 })}
          >
            <PlusIcon />
          </button>
          <button
            type="button"
            className="map-ctrl-btn"
            aria-label={t.zoomOutLabel}
            title={t.zoomOutTitle}
            onClick={() => mapRef.current?.zoomOut({ duration: 220 })}
          >
            <MinusIcon />
          </button>
        </div>
        <div className="map-control-group">
          <button
            type="button"
            className="map-ctrl-btn"
            aria-label={t.fitDataLabel}
            title={t.fitDataTitle}
            onClick={fitDataBounds}
          >
            <CrosshairIcon />
          </button>
        </div>
      </div>

      <div className="map-float-legend" aria-label={t.legendLabel}>
        <span className="map-float-legend-title">{t.legendTitle}</span>
        <span className="legend-item">
          <span className="dot dot-square" style={{ background: ISP_COLORS.good }} />
          {t.goodRange}
        </span>
        <span className="legend-item">
          <span className="dot dot-square" style={{ background: ISP_COLORS.fair }} />
          {t.fairRange}
        </span>
        <span className="legend-item">
          <span className="dot dot-square" style={{ background: ISP_COLORS.poor }} />
          {t.poorRange}
        </span>
      </div>
    </div>
  );
}
