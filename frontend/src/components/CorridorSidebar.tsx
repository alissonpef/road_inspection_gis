"use client";

import React, { useMemo, useState } from "react";
import { ChevronRightIcon, SearchIcon } from "@/components/Icons";
import {
  ISP_COLORS,
  SEVERITY_META,
  STATUS_META,
  computeCorridorSummary,
  formatScore,
  getDefectMeta,
} from "@/lib/domain";
import { PT_BR_MAP_STRINGS } from "@/lib/locales/pt-BR";
import type {
  DefectProperties,
  DefectsGeoJSON,
  GeoFeature,
  PointGeom,
  SegmentsGeoJSON,
} from "@/lib/types";

type SortKey = "severity" | "score" | "observations";
const INITIAL_VISIBLE_LIMIT = 30;

interface CorridorSidebarProps {
  defects: DefectsGeoJSON;
  segments: SegmentsGeoJSON;
  selectedDefectId: string | null;
  loading: boolean;
  hasActiveFilters: boolean;
  onResetFilters?: () => void;
  onSelectDefect: (feature: GeoFeature<PointGeom, DefectProperties>) => void;
}

export function CorridorSidebar({
  defects,
  segments,
  selectedDefectId,
  loading,
  hasActiveFilters,
  onResetFilters,
  onSelectDefect,
}: CorridorSidebarProps) {
  const [searchQuery, setSearchQuery] = useState("");
  const [sortBy, setSortBy] = useState<SortKey>("severity");
  const [visibleLimit, setVisibleLimit] = useState(INITIAL_VISIBLE_LIMIT);

  const corridor = useMemo(() => computeCorridorSummary(segments), [segments]);

  const filteredAndSortedDefects = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    const list = defects.features.filter((feat) => {
      if (!q) return true;
      const meta = getDefectMeta(feat.properties.cls);
      return (
        meta.label.toLowerCase().includes(q) ||
        meta.code.toLowerCase().includes(q) ||
        feat.properties.cls.toLowerCase().includes(q) ||
        feat.id.toLowerCase().includes(q)
      );
    });

    return [...list].sort((a, b) => {
      if (sortBy === "severity") {
        const diff =
          (SEVERITY_META[b.properties.max_severity]?.rank ?? 0) -
          (SEVERITY_META[a.properties.max_severity]?.rank ?? 0);
        if (diff !== 0) return diff;
        return b.properties.max_score - a.properties.max_score;
      }
      if (sortBy === "score") {
        return b.properties.max_score - a.properties.max_score;
      }
      return b.properties.n_observations - a.properties.n_observations;
    });
  }, [defects.features, searchQuery, sortBy]);

  const visibleDefects = filteredAndSortedDefects.slice(0, visibleLimit);
  const remainingCount = filteredAndSortedDefects.length - visibleDefects.length;

  const classifiedTotal = corridor.good + corridor.fair + corridor.poor;
  const goodPct = classifiedTotal > 0 ? (corridor.good / classifiedTotal) * 100 : 0;
  const fairPct = classifiedTotal > 0 ? (corridor.fair / classifiedTotal) * 100 : 0;
  const poorPct = classifiedTotal > 0 ? (corridor.poor / classifiedTotal) * 100 : 0;

  const t = PT_BR_MAP_STRINGS;
  return (
    <>
      <div className="rail-section">
        <div className="rail-section-header">
          <h2 className="rail-title">{t.inventoryTitle}</h2>
          {corridor.totalLengthM > 0 && (
            <span className="mono" style={{ fontSize: "0.75rem", color: "var(--ink-muted)" }}>
              {(corridor.totalLengthM / 1000).toFixed(2)} km
            </span>
          )}
        </div>
        <p className="rail-counts" data-testid="map-counts">
          {defects.features.length} {t.defectsWord} · {segments.features.length} {t.segmentsWord}
        </p>

        <div className="corridor-isp-card">
          <div className="corridor-isp-top">
            <span className="corridor-isp-label">{t.ispHealthLabel}</span>
            <span className="corridor-isp-avg">
              {corridor.averageIsp !== null ? `${corridor.averageIsp.toFixed(1)} / 100` : "—"}
            </span>
          </div>
          <div
            className="isp-bar-track"
            role="img"
            aria-label={`ISP: ${corridor.good} ${t.goodShort}, ${corridor.fair} ${t.fairShort}, ${corridor.poor} ${t.poorShort}`}
          >
            {goodPct > 0 && (
              <span
                className="isp-bar-seg"
                style={{ width: `${goodPct}%`, background: ISP_COLORS.good }}
              />
            )}
            {fairPct > 0 && (
              <span
                className="isp-bar-seg"
                style={{ width: `${fairPct}%`, background: ISP_COLORS.fair }}
              />
            )}
            {poorPct > 0 && (
              <span
                className="isp-bar-seg"
                style={{ width: `${poorPct}%`, background: ISP_COLORS.poor }}
              />
            )}
          </div>
          <div className="isp-breakdown">
            <span className="legend-item">
              <span className="dot" style={{ background: ISP_COLORS.good }} />
              {t.goodShort}: <strong>{corridor.good}</strong>
            </span>
            <span className="legend-item">
              <span className="dot" style={{ background: ISP_COLORS.fair }} />
              {t.fairShort}: <strong>{corridor.fair}</strong>
            </span>
            <span className="legend-item">
              <span className="dot" style={{ background: ISP_COLORS.poor }} />
              {t.poorShort}: <strong>{corridor.poor}</strong>
            </span>
          </div>
        </div>

        <p className="isp-note">{t.ispDisclaimer}</p>
      </div>

      <div className="inventory-controls">
        <div className="search-wrap">
          <SearchIcon className="search-icon" />
          <input
            id="inventory-search"
            name="inventory-search"
            type="search"
            className="search-input"
            aria-label={t.searchLabel}
            placeholder={t.searchPlaceholder}
            value={searchQuery}
            onChange={(e) => {
              setSearchQuery(e.target.value);
              setVisibleLimit(INITIAL_VISIBLE_LIMIT);
            }}
          />
        </div>
        <select
          id="inventory-sort"
          name="inventory-sort"
          aria-label={t.sortLabel}
          className="select-control sort-select"
          value={sortBy}
          onChange={(e) => setSortBy(e.target.value as SortKey)}
        >
          <option value="severity">{t.sortSeverity}</option>
          <option value="score">{t.sortScore}</option>
          <option value="observations">{t.sortObservations}</option>
        </select>
      </div>

      <div className="inventory-scroll">
        {loading && defects.features.length === 0 ? (
          <div className="skeleton-list" aria-busy="true" aria-label={t.loadingDefects}>
            <div className="skeleton-row" />
            <div className="skeleton-row" />
            <div className="skeleton-row" />
            <div className="skeleton-row" />
          </div>
        ) : filteredAndSortedDefects.length === 0 ? (
          <div className="empty-state">
            <p className="empty-state-title">
              {searchQuery || hasActiveFilters ? t.emptyFilteredTitle : t.emptyLoadedTitle}
            </p>
            <p className="empty-state-desc">
              {searchQuery || hasActiveFilters ? t.emptyFilteredDesc : t.emptyLoadedDesc}
            </p>
            {(searchQuery || hasActiveFilters) && (
              <button
                type="button"
                className="btn btn-accent-subtle"
                onClick={() => {
                  setSearchQuery("");
                  onResetFilters?.();
                }}
              >
                {t.clearFilters}
              </button>
            )}
          </div>
        ) : (
          <>
            <ul className="feature-list">
              {visibleDefects.map((feat) => {
                const meta = getDefectMeta(feat.properties.cls);
                const sev = SEVERITY_META[feat.properties.max_severity] ?? {
                  label: feat.properties.max_severity,
                  tone: "neutral",
                };
                const st = STATUS_META[feat.properties.status] ?? {
                  label: feat.properties.status,
                  tone: "neutral",
                };
                const isSelected = selectedDefectId === feat.id;

                return (
                  <li key={feat.id}>
                    <button
                      type="button"
                      className={`feature-btn ${isSelected ? "is-selected" : ""}`}
                      aria-current={isSelected ? "true" : undefined}
                      onClick={() => onSelectDefect(feat)}
                    >
                      <div className="feature-row-top">
                        <div className="feature-title-group">
                          <span
                            className="code-chip"
                            style={{
                              background: meta.softBg,
                              color: meta.color,
                              borderColor: `${meta.color}33`,
                            }}
                          >
                            {meta.code}
                          </span>
                          <span className="feature-name">{meta.label}</span>
                          <span className="feature-canonical">({feat.properties.cls})</span>
                        </div>
                        <ChevronRightIcon />
                      </div>
                      <div className="feature-row-bottom">
                        <div className="feature-metrics">
                          <span className={`badge badge-${sev.tone}`}>{sev.label}</span>
                          <span className={`badge badge-${st.tone}`}>{st.label}</span>
                        </div>
                        <div className="feature-metrics mono">
                          <span>{formatScore(feat.properties.max_score)}</span>
                          <span>·</span>
                          <span>{feat.properties.n_observations}x</span>
                        </div>
                      </div>
                    </button>
                  </li>
                );
              })}
            </ul>
            {remainingCount > 0 && (
              <button
                type="button"
                className="btn show-more-btn"
                onClick={() => setVisibleLimit((prev) => prev + 30)}
              >
                {t.showMorePrefix} ({remainingCount} {t.remainingSuffix})
              </button>
            )}
          </>
        )}
      </div>
    </>
  );
}
