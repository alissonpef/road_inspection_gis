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
      const raw = err instanceof Error ? err.message : "Erro ao carregar dados";
      setError(
        raw.toLowerCase().includes("fetch")
          ? "Não foi possível conectar à API local. Verifique se o backend FastAPI está em execução."
          : raw
      );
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
      const raw = err instanceof Error ? err.message : "Erro ao carregar fila HITL";
      setError(
        raw.toLowerCase().includes("fetch")
          ? "Não foi possível conectar à fila HITL. Verifique se a API FastAPI está ativa."
          : raw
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
        isp_definition: "Índice próprio ViaSight (0-100) — não substitui PCI ASTM D6433",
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
    a.download = `viasight_camada_${new Date().toISOString().slice(0, 10)}.geojson`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }, [filteredDefects.features, segments.features]);

  const isLoading = tab === "map" ? loadingMap : tab === "review" ? loadingReview : false;
  const statusState = error ? "is-error" : isLoading ? "is-loading" : "is-ready";
  const statusLabel = error ? "API indisponível" : isLoading ? "Atualizando..." : "Conectado";

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <BrandRoadMark size={26} />
          <div className="brand-text">
            <h1 className="brand-title">ViaSight</h1>
          </div>
        </div>

        <nav className="tabs" aria-label="Áreas de trabalho">
          <button
            type="button"
            className={`tab-btn ${tab === "map" ? "active" : ""}`}
            aria-current={tab === "map" ? "page" : undefined}
            onClick={() => setTab("map")}
          >
            <MapIcon size={16} />
            <span>Mapa &amp; ISP</span>
            <span className="tab-count">{filteredDefects.features.length}</span>
          </button>
          <button
            type="button"
            className={`tab-btn ${tab === "review" ? "active" : ""}`}
            aria-current={tab === "review" ? "page" : undefined}
            onClick={() => setTab("review")}
          >
            <ReviewCheckIcon size={16} />
            <span>Revisão HITL</span>
            {reviewItems.length > 0 && <span className="tab-count">{reviewItems.length}</span>}
          </button>
          <button
            type="button"
            className={`tab-btn ${tab === "predict" ? "active" : ""}`}
            aria-current={tab === "predict" ? "page" : undefined}
            onClick={() => setTab("predict")}
          >
            <ScanIcon size={16} />
            <span>Testar Imagem</span>
          </button>
        </nav>

        <div className="topbar-right">
          <span
            className={`api-status ${statusState}`}
            aria-live="polite"
            title={`Status da API: ${statusLabel}`}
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
            <span>Atualizar</span>
          </button>
        </div>
      </header>

      {tab === "map" && (
        <section className="filter-bar" aria-label="Filtros do mapa">
          <div className="filter-group">
            <div className="filter-field">
              <label htmlFor="filter-cls" className="filter-label">
                Classe
              </label>
              <select
                id="filter-cls"
                name="cls"
                aria-label="Filtrar por classe"
                className={`select-control ${clsFilter ? "is-filtered" : ""}`}
                value={clsFilter}
                onChange={(e) => setClsFilter(e.target.value)}
              >
                <option value="">Todas as classes</option>
                <option value="pothole">D40 · Buraco</option>
                <option value="crack_alligator">D20 · Trinca jacaré</option>
                <option value="crack_longitudinal">D00 · Trinca longitudinal</option>
                <option value="crack_transverse">D10 · Trinca transversal</option>
              </select>
            </div>

            <div className="filter-field">
              <label htmlFor="filter-status" className="filter-label">
                Status
              </label>
              <select
                id="filter-status"
                name="status"
                aria-label="Filtrar por status"
                className={`select-control ${statusFilter ? "is-filtered" : ""}`}
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
              >
                <option value="">Todos os status</option>
                <option value="open">Aberto</option>
                <option value="confirmed">Confirmado</option>
                <option value="repaired_suspected">Reparo suspeito</option>
              </select>
            </div>

            <div className="filter-field">
              <label htmlFor="filter-severity" className="filter-label">
                Severidade
              </label>
              <select
                id="filter-severity"
                name="severity"
                aria-label="Filtrar por severidade"
                className={`select-control ${severityFilter ? "is-filtered" : ""}`}
                value={severityFilter}
                onChange={(e) => setSeverityFilter(e.target.value as "" | Severity)}
              >
                <option value="">Todas</option>
                <option value="high">Alta</option>
                <option value="medium">Média</option>
                <option value="low">Baixa</option>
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
              Incluir sintéticos
            </label>
          </div>

          <div className="filter-actions">
            {hasActiveFilters && (
              <button type="button" className="btn btn-accent-subtle" onClick={handleResetFilters}>
                Limpar filtros
              </button>
            )}
            <button
              type="button"
              className="btn"
              disabled={filteredDefects.features.length === 0 && segments.features.length === 0}
              onClick={handleExportGeoJSON}
            >
              <DownloadIcon size={14} />
              Exportar GeoJSON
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
              Tentar novamente
            </button>
            <button
              type="button"
              className="btn btn-ghost"
              style={{ height: 30, fontSize: "0.75rem" }}
              onClick={() => setError(null)}
            >
              Dispensar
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
        <span>Map data © OpenStreetMap contributors · Vector tiles: OpenFreeMap</span>
        <span>ISP é índice próprio ViaSight (0–100) — não substitui PCI ASTM D6433.</span>
      </footer>
    </div>
  );
}
