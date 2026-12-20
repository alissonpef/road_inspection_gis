"use client";

import React, { useEffect, useState } from "react";
import { ArrowLeftIcon, CheckIcon, CloseIcon, CopyIcon, ImageOffIcon } from "@/components/Icons";
import { API_BASE } from "@/lib/api";
import {
  GEO_SOURCE_LABELS,
  REVIEW_STATUS_LABELS,
  SEVERITY_META,
  STATUS_META,
  formatCoords,
  formatDateTimeBR,
  formatScore,
  getDefectMeta,
} from "@/lib/domain";
import { PT_BR_DRAWER_STRINGS } from "@/lib/locales/pt-BR";
import type { DefectProperties, GeoFeature, PointGeom } from "@/lib/types";

interface DefectDrawerProps {
  defect: GeoFeature<PointGeom, DefectProperties> | null;
  onClose: () => void;
  loadingDetail?: boolean;
}

export function DefectDrawer({ defect, onClose, loadingDetail = false }: DefectDrawerProps) {
  const [imgFailed, setImgFailed] = useState(false);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    setImgFailed(false);
    setCopied(false);
  }, [defect?.id]);

  useEffect(() => {
    if (!defect) return;
    const onKeyDown = (ev: KeyboardEvent) => {
      if (ev.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [defect, onClose]);

  if (!defect) return null;

  const t = PT_BR_DRAWER_STRINGS;
  const p = defect.properties;
  const meta = getDefectMeta(p.cls);
  const sev = SEVERITY_META[p.max_severity] ?? { label: p.max_severity, tone: "neutral" };
  const st = STATUS_META[p.status] ?? { label: p.status, tone: "neutral" };
  const resolvedGeoSource = p.geo_source || p.observations?.[0]?.geo_source || null;
  const geoLabel = resolvedGeoSource
    ? (GEO_SOURCE_LABELS[resolvedGeoSource] ?? resolvedGeoSource)
    : t.unknownGeoSource;
  const resolvedImageUrl = p.thumbnail_url || p.observations?.[0]?.image_url || null;
  const coordsText = formatCoords(defect.geometry.coordinates[1], defect.geometry.coordinates[0]);

  const handleCopyCoords = async () => {
    try {
      await navigator.clipboard.writeText(coordsText);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      // Clipboard API unavailable in restricted context
    }
  };

  return (
    <div className="drawer" aria-label={t.ariaLabel}>
      <div className="drawer-topbar">
        <button type="button" className="btn btn-ghost" onClick={onClose}>
          <ArrowLeftIcon />
          {t.backToList}
        </button>
        <button
          type="button"
          className="btn btn-ghost btn-icon"
          onClick={onClose}
          aria-label={t.closeAria}
          title={t.closeTitle}
        >
          <CloseIcon />
        </button>
      </div>

      <div className="drawer-scroll">
        <div className="drawer-title-block">
          <div className="drawer-heading-row">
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
            <h2 className="drawer-heading">{meta.label}</h2>
          </div>
          <p className="drawer-sub">
            {p.cls} · ID {defect.id.slice(0, 8)}
          </p>
          <div className="drawer-badges">
            <span className={`badge badge-${st.tone}`}>{st.label}</span>
            <span className={`badge badge-${sev.tone}`}>
              {t.severityPrefix} {sev.label.toLowerCase()}
            </span>
            {p.is_synthetic && <span className="badge badge-neutral">{t.syntheticBadge}</span>}
          </div>
        </div>

        <div className="photo-frame">
          {resolvedImageUrl && !imgFailed ? (
            <img
              src={`${API_BASE}${resolvedImageUrl}`}
              alt={`${t.overlayAltPrefix} ${meta.label} (${defect.id})`}
              className="drawer-img"
              onError={() => setImgFailed(true)}
            />
          ) : (
            <div className="photo-fallback">
              <ImageOffIcon />
              <span>{t.overlayUnavailable}</span>
            </div>
          )}
        </div>

        <dl className="drawer-meta">
          <div className="meta-cell">
            <dt>{t.maxConfidenceLabel}</dt>
            <dd>
              <div className="score-bar-wrap">
                <div className="score-bar-track" aria-hidden="true">
                  <div
                    className="score-bar-fill"
                    style={{ width: `${Math.min(100, Math.max(4, p.max_score * 100))}%` }}
                  />
                </div>
                <span className="mono">{formatScore(p.max_score)}</span>
              </div>
            </dd>
          </div>

          <div className="meta-cell">
            <dt>{t.observationsLabel}</dt>
            <dd className="mono">
              {p.n_observations} {p.n_observations === 1 ? t.recordSingular : t.recordPlural}
            </dd>
          </div>

          <div className="meta-cell">
            <dt>{t.geoSourceLabel}</dt>
            <dd>{geoLabel}</dd>
          </div>

          <div className="meta-cell">
            <dt>{t.lastSeenLabel}</dt>
            <dd className="tabular">{formatDateTimeBR(p.last_seen_at || p.first_seen_at)}</dd>
          </div>

          <div className="meta-cell meta-cell-wide">
            <dt>{t.coordsLabel}</dt>
            <dd className="coords-row">
              <span className="mono">{coordsText}</span>
              <button
                type="button"
                className="btn"
                style={{ height: 28, padding: "0 8px", fontSize: "0.75rem" }}
                onClick={() => void handleCopyCoords()}
              >
                {copied ? <CheckIcon size={13} /> : <CopyIcon size={13} />}
                {copied ? t.copiedBtn : t.copyBtn}
              </button>
            </dd>
          </div>
        </dl>

        <div className="drawer-history">
          <h3>
            {t.historyHeading} ({p.observations?.length ?? p.n_observations})
          </h3>
          {loadingDetail && !p.observations ? (
            <div className="skeleton-list" aria-busy="true">
              <div className="skeleton-row" style={{ height: 48 }} />
              <div className="skeleton-row" style={{ height: 48 }} />
            </div>
          ) : p.observations && p.observations.length > 0 ? (
            <ul className="history-list">
              {p.observations.map((obs) => {
                const obsMeta = getDefectMeta(obs.cls);
                const rev = REVIEW_STATUS_LABELS[obs.review_status] ?? {
                  label: obs.review_status,
                  tone: "neutral",
                };
                return (
                  <li key={obs.observation_id} className="history-item">
                    <div className="history-item-top">
                      <span style={{ fontWeight: 600, fontSize: "0.8125rem" }}>
                        {obsMeta.code} · {obsMeta.shortLabel}
                      </span>
                      <span className={`badge badge-${rev.tone}`}>{rev.label}</span>
                    </div>
                    <div className="history-item-meta">
                      <span className="tabular">{formatDateTimeBR(obs.captured_at)}</span>
                      <span className="mono">Score {obs.score.toFixed(2)}</span>
                    </div>
                  </li>
                );
              })}
            </ul>
          ) : (
            <p className="isp-note" style={{ marginTop: 0 }}>
              {t.emptyHistory}
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
