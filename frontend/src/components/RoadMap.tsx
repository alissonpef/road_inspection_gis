"use client";

import React from "react";
import { CorridorSidebar } from "@/components/CorridorSidebar";
import { RoadMapCanvas } from "@/components/RoadMapCanvas";
import { PT_BR_MAP_STRINGS } from "@/lib/locales/pt-BR";
import type {
  DefectProperties,
  DefectsGeoJSON,
  GeoFeature,
  PointGeom,
  SegmentsGeoJSON,
} from "@/lib/types";

interface RoadMapProps {
  defects: DefectsGeoJSON;
  segments: SegmentsGeoJSON;
  onSelectDefect: (feature: GeoFeature<PointGeom, DefectProperties>) => void;
  selectedDefectId?: string | null;
  loading?: boolean;
  hasActiveFilters?: boolean;
  onResetFilters?: () => void;
  drawerContent?: React.ReactNode;
}

export function RoadMap({
  defects,
  segments,
  onSelectDefect,
  selectedDefectId = null,
  loading = false,
  hasActiveFilters = false,
  onResetFilters,
  drawerContent,
}: RoadMapProps) {
  return (
    <div className="map-wrapper">
      <RoadMapCanvas
        defects={defects}
        segments={segments}
        selectedDefectId={selectedDefectId}
        onSelectDefect={onSelectDefect}
      />

      <aside className="inspector-rail" aria-label={PT_BR_MAP_STRINGS.railLabel}>
        {drawerContent ?? (
          <CorridorSidebar
            defects={defects}
            segments={segments}
            selectedDefectId={selectedDefectId}
            loading={loading}
            hasActiveFilters={hasActiveFilters}
            onResetFilters={onResetFilters}
            onSelectDefect={onSelectDefect}
          />
        )}
      </aside>
    </div>
  );
}
