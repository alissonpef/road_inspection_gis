"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { DefectDrawer } from "@/components/DefectDrawer";
import {
  AlertIcon,
  BrandRoadMark,
  DownloadIcon,
  MapIcon,
  RefreshIcon,
  ReviewCheckIcon,
  ScanIcon,
} from "@/components/Icons";
import { LivePredict } from "@/components/LivePredict";
import { ReviewQueue } from "@/components/ReviewQueue";
import { RoadMap } from "@/components/RoadMap";
import {
  fetchDefectDetail,
  fetchDefects,
  fetchReviewQueue,
  fetchSegments,
  submitReview,
} from "@/lib/api";
import { PT_BR_APP_STRINGS, PT_BR_CLASS_LABELS } from "@/lib/locales/pt-BR";
import type {
  DefectProperties,
  DefectsGeoJSON,
  GeoFeature,
  PointGeom,
  ReviewDecisionPayload,
  ReviewItem,
  SegmentsGeoJSON,
  Severity,
} from "@/lib/types";

const EMPTY_DEFECTS: DefectsGeoJSON = { type: "FeatureCollection", features: [] };
const EMPTY_SEGMENTS: SegmentsGeoJSON = { type: "FeatureCollection", features: [] };

export default function HomePage() {
  const [tab, setTab] = useState<"map" | "review" | "predict">("map");
  const [clsFilter, setClsFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [severityFilter, setSeverityFilter] = useState<"" | Severity>("");
  const [includeSynthetic, setIncludeSynthetic] = useState(true);

  const [defects, setDefects] = useState<DefectsGeoJSON>(EMPTY_DEFECTS);
  const [segments, setSegments] = useState<SegmentsGeoJSON>(EMPTY_SEGMENTS);
  const [selectedDefect, setSelectedDefect] = useState<GeoFeature<
    PointGeom,
    DefectProperties
  > | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);

  const [reviewItems, setReviewItems] = useState<ReviewItem[]>([]);
  const [loadingMap, setLoadingMap] = useState(false);
  const [loadingReview, setLoadingReview] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadMapData = useCallback(async () => {
    setLoadingMap(true);
    setError(null);
    try {
      const [defs, segs] = await Promise.all([
        fetchDefects({
          bbox: "-180,-90,180,90",
          cls: clsFilter || undefined,
          status: statusFilter || undefined,
          includeSynthetic,
        }),
        fetchSegments("-180,-90,180,90"),
      ]);
      setDefects(defs);
      setSegments(segs);
    } catch (err) {
      const raw = err instanceof Error ? err.message : PT_BR_APP_STRINGS.errorLoadDataFallback;
      setError(raw.toLowerCase().includes("fetch") ? PT_BR_APP_STRINGS.errorLoadDataOffline : raw);
    } finally {
      setLoadingMap(false);
    }
  }, [clsFilter, statusFilter, includeSynthetic]);

  const loadReview = useCallback(async () => {
    setLoadingReview(true);
    setError(null);
    try {
      const items = await fetchReviewQueue(50);
      setReviewItems(items);
    } catch (err) {
      const raw = err instanceof Error ? err.message : PT_BR_APP_STRINGS.errorLoadReviewFallback;
      setError(
        raw.toLowerCase().includes("fetch") ? PT_BR_APP_STRINGS.errorLoadReviewOffline : raw
      );
    } finally {
      setLoadingReview(false);
    }
  }, []);

  useEffect(() => {
    if (tab === "map") {
      void loadMapData();
    } else if (tab === "review") {
      void loadReview();
    }
  }, [tab, loadMapData, loadReview]);

  // Prefetch pending HITL count silently on initial load so the tab badge is immediately accurate
  useEffect(() => {
    let active = true;
    fetchReviewQueue(50)
      .then((items) => {
        if (active) setReviewItems(items);
      })
      .catch(() => {
        // Silently ignored; explicit tab visit handles error feedback
      });
    return () => {
      active = false;
    };
  }, []);

  const filteredDefects: DefectsGeoJSON = useMemo(() => {
    if (!severityFilter) return defects;
    return {
      ...defects,
      features: defects.features.filter((f) => f.properties.max_severity === severityFilter),
    };
  }, [defects, severityFilter]);

  const hasActiveFilters = Boolean(
    clsFilter || statusFilter || severityFilter || !includeSynthetic
  );

  const handleResetFilters = useCallback(() => {
    setClsFilter("");
    setStatusFilter("");
    setSeverityFilter("");
    setIncludeSynthetic(true);
  }, []);

  const handleSelectDefect = useCallback(
    async (feature: GeoFeature<PointGeom, DefectProperties>) => {
      setSelectedDefect(feature);
      setLoadingDetail(true);
      try {
        const detailed = await fetchDefectDetail(feature.id);
        setSelectedDefect({
          ...detailed,
          properties: {
            ...detailed.properties,
            thumbnail_url:
              detailed.properties.thumbnail_url ||
              feature.properties.thumbnail_url ||
              detailed.properties.observations?.[0]?.image_url ||
              null,
            geo_source:
              detailed.properties.geo_source ||
              feature.properties.geo_source ||
              detailed.properties.observations?.[0]?.geo_source ||
              null,
          },
        });
      } catch {
        // Keep summary feature if detail request fails
      } finally {
        setLoadingDetail(false);
      }
    },
    []
  );

  const handleReviewDecision = useCallback(
    async (observationId: string, payload: ReviewDecisionPayload) => {
      await submitReview(observationId, payload);
    },
    []
  );

  const handleExportGeoJSON = useCallback(() => {
    const payload = {
      type: "FeatureCollection",
      metadata: {
        exported_at: new Date().toISOString(),
        isp_definition: PT_BR_APP_STRINGS.ispDefinitionExport,
        attribution: ["Map data © OpenStreetMap contributors"],
      },
      features: [...filteredDefects.features, ...segments.features],
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], {
      type: "application/geo+json",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${PT_BR_APP_STRINGS.exportFilenamePrefix}${new Date().toISOString().slice(0, 10)}.geojson`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }, [filteredDefects.features, segments.features]);

  const t = PT_BR_APP_STRINGS;
  const isLoading = tab === "map" ? loadingMap : tab === "review" ? loadingReview : false;
  const statusState = error ? "is-error" : isLoading ? "is-loading" : "is-ready";
  const statusLabel = error ? t.statusError : isLoading ? t.statusLoading : t.statusReady;

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <BrandRoadMark size={26} />
          <div className="brand-text">
            <h1 className="brand-title">{t.brandTitle}</h1>
          </div>
        </div>

        <nav className="tabs" aria-label={t.navLabel}>
          <button
            type="button"
            className={`tab-btn ${tab === "map" ? "active" : ""}`}
            aria-current={tab === "map" ? "page" : undefined}
            onClick={() => setTab("map")}
          >
            <MapIcon size={16} />
            <span>{t.tabMap}</span>
            <span className="tab-count">{filteredDefects.features.length}</span>
          </button>
          <button
            type="button"
            className={`tab-btn ${tab === "review" ? "active" : ""}`}
            aria-current={tab === "review" ? "page" : undefined}
            onClick={() => setTab("review")}
          >
            <ReviewCheckIcon size={16} />
            <span>{t.tabReview}</span>
            {reviewItems.length > 0 && <span className="tab-count">{reviewItems.length}</span>}
          </button>
          <button
            type="button"
            className={`tab-btn ${tab === "predict" ? "active" : ""}`}
            aria-current={tab === "predict" ? "page" : undefined}
            onClick={() => setTab("predict")}
          >
            <ScanIcon size={16} />
            <span>{t.tabPredict}</span>
          </button>
        </nav>

        <div className="topbar-right">
          <span
            className={`api-status ${statusState}`}
            aria-live="polite"
            title={`${t.apiStatusTitlePrefix} ${statusLabel}`}
          >
            <span className="api-status-dot" aria-hidden="true" />
            <span className="api-status-text">{statusLabel}</span>
          </span>
          <button
            type="button"
            className="topbar-action"
            disabled={isLoading || tab === "predict"}
            onClick={() => void (tab === "map" ? loadMapData() : loadReview())}
          >
            <RefreshIcon size={14} />
            <span>{t.refreshBtn}</span>
          </button>
        </div>
      </header>

      {tab === "map" && (
        <section className="filter-bar" aria-label={t.filterBarLabel}>
          <div className="filter-group">
            <div className="filter-field">
              <label htmlFor="filter-cls" className="filter-label">
                {t.filterClassLabel}
              </label>
              <select
                id="filter-cls"
                name="cls"
                aria-label={t.filterClassAria}
                className={`select-control ${clsFilter ? "is-filtered" : ""}`}
                value={clsFilter}
                onChange={(e) => setClsFilter(e.target.value)}
              >
                <option value="">{t.filterClassAll}</option>
                <option value="pothole">
                  {PT_BR_CLASS_LABELS.pothole.code} · {PT_BR_CLASS_LABELS.pothole.label}
                </option>
                <option value="crack_alligator">
                  {PT_BR_CLASS_LABELS.crack_alligator.code} ·{" "}
                  {PT_BR_CLASS_LABELS.crack_alligator.label}
                </option>
                <option value="crack_longitudinal">
                  {PT_BR_CLASS_LABELS.crack_longitudinal.code} ·{" "}
                  {PT_BR_CLASS_LABELS.crack_longitudinal.label}
                </option>
                <option value="crack_transverse">
                  {PT_BR_CLASS_LABELS.crack_transverse.code} ·{" "}
                  {PT_BR_CLASS_LABELS.crack_transverse.label}
                </option>
              </select>
            </div>

            <div className="filter-field">
              <label htmlFor="filter-status" className="filter-label">
                {t.filterStatusLabel}
              </label>
              <select
                id="filter-status"
                name="status"
                aria-label={t.filterStatusAria}
                className={`select-control ${statusFilter ? "is-filtered" : ""}`}
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
              >
                <option value="">{t.filterStatusAll}</option>
                <option value="open">{t.filterStatusOpen}</option>
                <option value="confirmed">{t.filterStatusConfirmed}</option>
                <option value="repaired_suspected">{t.filterStatusRepaired}</option>
              </select>
            </div>

            <div className="filter-field">
              <label htmlFor="filter-severity" className="filter-label">
                {t.filterSeverityLabel}
              </label>
              <select
                id="filter-severity"
                name="severity"
                aria-label={t.filterSeverityAria}
                className={`select-control ${severityFilter ? "is-filtered" : ""}`}
                value={severityFilter}
                onChange={(e) => setSeverityFilter(e.target.value as "" | Severity)}
              >
                <option value="">{t.filterSeverityAll}</option>
                <option value="high">{t.filterSeverityHigh}</option>
                <option value="medium">{t.filterSeverityMedium}</option>
                <option value="low">{t.filterSeverityLow}</option>
              </select>
            </div>

            <label htmlFor="filter-synthetic" className="switch-label">
              <input
                id="filter-synthetic"
                name="include_synthetic"
                type="checkbox"
                checked={includeSynthetic}
                onChange={(e) => setIncludeSynthetic(e.target.checked)}
              />
              {t.includeSyntheticLabel}
            </label>
          </div>

          <div className="filter-actions">
            {hasActiveFilters && (
              <button type="button" className="btn btn-accent-subtle" onClick={handleResetFilters}>
                {t.clearFiltersBtn}
              </button>
            )}
            <button
              type="button"
              className="btn"
              disabled={filteredDefects.features.length === 0 && segments.features.length === 0}
              onClick={handleExportGeoJSON}
            >
              <DownloadIcon size={14} />
              {t.exportGeoJsonBtn}
            </button>
          </div>
        </section>
      )}

      {error && (
        <div role="alert" className="alert-banner">
          <div className="alert-banner-content">
            <AlertIcon size={16} />
            <span>{error}</span>
          </div>
          <div className="alert-banner-actions">
            <button
              type="button"
              className="btn"
              style={{ height: 30, fontSize: "0.75rem" }}
              onClick={() => void (tab === "map" ? loadMapData() : loadReview())}
            >
              {t.retryBtn}
            </button>
            <button
              type="button"
              className="btn btn-ghost"
              style={{ height: 30, fontSize: "0.75rem" }}
              onClick={() => setError(null)}
            >
              {t.dismissBtn}
            </button>
          </div>
        </div>
      )}

      <main className="workspace-body">
        {tab === "map" ? (
          <RoadMap
            defects={filteredDefects}
            segments={segments}
            selectedDefectId={selectedDefect?.id ?? null}
            loading={loadingMap}
            hasActiveFilters={hasActiveFilters}
            onResetFilters={handleResetFilters}
            onSelectDefect={(f) => void handleSelectDefect(f)}
            drawerContent={
              selectedDefect ? (
                <DefectDrawer
                  defect={selectedDefect}
                  loadingDetail={loadingDetail}
                  onClose={() => setSelectedDefect(null)}
                />
              ) : null
            }
          />
        ) : tab === "review" ? (
          <ReviewQueue
            items={reviewItems}
            loading={loadingReview}
            onRefresh={() => void loadReview()}
            onBackToMap={() => setTab("map")}
            onDecision={handleReviewDecision}
          />
        ) : (
          <LivePredict />
        )}
      </main>

      <footer className="footer">
        <span>{t.footerAttribution}</span>
        <span>{t.footerIspDisclaimer}</span>
      </footer>
    </div>
  );
}
