"use client";

import React, { useCallback, useEffect, useState } from "react";
import { CheckIcon, CloseIcon, ImageOffIcon, MapIcon, RefreshIcon } from "@/components/Icons";
import { API_BASE } from "@/lib/api";
import { formatCoords, formatDateTimeBR, formatScore, getDefectMeta } from "@/lib/domain";
import { PT_BR_REVIEW_STRINGS } from "@/lib/locales/pt-BR";
import type { DefectClass, ReviewDecisionPayload, ReviewItem } from "@/lib/types";

const RELABEL_KEYS: Record<string, DefectClass> = {
  "1": "crack_longitudinal",
  "2": "crack_transverse",
  "3": "crack_alligator",
  "4": "pothole",
};

interface ReviewQueueProps {
  items: ReviewItem[];
  reviewer?: string;
  loading?: boolean;
  onRefresh?: () => void;
  onBackToMap?: () => void;
  onDecision: (observationId: string, payload: ReviewDecisionPayload) => Promise<void> | void;
}

export function ReviewQueue({
  items,
  reviewer = PT_BR_REVIEW_STRINGS.defaultReviewer,
  loading = false,
  onRefresh,
  onBackToMap,
  onDecision,
}: ReviewQueueProps) {
  const t = PT_BR_REVIEW_STRINGS;
  const [index, setIndex] = useState(0);
  const [busy, setBusy] = useState(false);
  const [imgFailed, setImgFailed] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [lastFeedback, setLastFeedback] = useState<string | null>(null);
  const [tallies, setTallies] = useState({ accepted: 0, relabeled: 0, rejected: 0 });

  const firstId = items[0]?.observation_id ?? null;
  useEffect(() => {
    setIndex(0);
    setSubmitError(null);
  }, [firstId]);

  const current = items[index] ?? null;

  useEffect(() => {
    setImgFailed(false);
    setSubmitError(null);
  }, [current?.observation_id]);

  const dispatch = useCallback(
    async (action: "accept" | "reject" | "relabel", newCls?: DefectClass) => {
      if (!current || busy) return;
      setBusy(true);
      setSubmitError(null);
      try {
        await onDecision(current.observation_id, {
          action,
          new_cls: newCls,
          reviewer,
        });
        setTallies((prev) => ({
          accepted: prev.accepted + (action === "accept" ? 1 : 0),
          relabeled: prev.relabeled + (action === "relabel" ? 1 : 0),
          rejected: prev.rejected + (action === "reject" ? 1 : 0),
        }));
        if (action === "accept") {
          setLastFeedback(`${t.feedbackAcceptedPrefix} ${getDefectMeta(current.cls).label}.`);
        } else if (action === "reject") {
          setLastFeedback(t.feedbackRejected);
        } else if (newCls) {
          setLastFeedback(`${t.feedbackRelabeledPrefix} ${getDefectMeta(newCls).label}.`);
        }
        setIndex((prev) => prev + 1);
      } catch (err) {
        setSubmitError(
          err instanceof Error ? `${t.submitErrorPrefix} ${err.message}` : t.submitErrorFallback
        );
      } finally {
        setBusy(false);
      }
    },
    [current, busy, onDecision, reviewer, t]
  );

  useEffect(() => {
    const onKeyDown = (ev: KeyboardEvent) => {
      if (!current || ev.ctrlKey || ev.metaKey || ev.altKey) return;
      const target = ev.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.tagName === "SELECT" ||
          target.isContentEditable)
      ) {
        return;
      }

      const key = ev.key.toLowerCase();
      if (key === "a") {
        ev.preventDefault();
        void dispatch("accept");
      } else if (key === "r") {
        ev.preventDefault();
        void dispatch("reject");
      } else if (key in RELABEL_KEYS) {
        ev.preventDefault();
        void dispatch("relabel", RELABEL_KEYS[key]);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [current, dispatch]);

  if (loading && items.length === 0) {
    return (
      <div className="review-workspace">
        <div className="review-panel" aria-busy="true" aria-label={t.loadingLabel}>
          <div className="skeleton-row" style={{ height: 68 }} />
          <div className="review-grid">
            <div className="skeleton-row" style={{ height: 420 }} />
            <div className="skeleton-row" style={{ height: 420 }} />
          </div>
        </div>
      </div>
    );
  }

  if (!current) {
    const reviewedCount = tallies.accepted + tallies.relabeled + tallies.rejected;
    return (
      <div className="review-workspace">
        <section className="review-empty" data-testid="review-empty">
          <div className="review-empty-icon">
            <CheckIcon size={22} />
          </div>
          <h2>{t.emptyTitle}</h2>
          <p>
            {reviewedCount > 0
              ? `${t.emptySessionPrefix} ${reviewedCount} ${reviewedCount === 1 ? t.obsSingular : t.obsPlural} ${t.emptySessionMid} (${tallies.accepted} ${t.acceptedWord}, ${tallies.relabeled} ${t.relabeledWord}, ${tallies.rejected} ${t.rejectedWord}).`
              : t.emptyIdleDesc}
          </p>
          <div className="review-empty-actions">
            {onBackToMap && (
              <button type="button" className="btn btn-primary" onClick={onBackToMap}>
                <MapIcon size={15} />
                {t.backToMapBtn}
              </button>
            )}
            {onRefresh && (
              <button type="button" className="btn" onClick={onRefresh}>
                <RefreshIcon size={14} />
                {t.checkQueueBtn}
              </button>
            )}
          </div>
        </section>
      </div>
    );
  }

  const meta = getDefectMeta(current.cls);
  const progressPct = items.length > 0 ? Math.round(((index + 1) / items.length) * 100) : 0;
  const isUncertainBand = current.score >= 0.25 && current.score <= 0.6;

  return (
    <div className="review-workspace">
      <section className="review-panel" aria-label={t.ariaLabel}>
        <div className="review-topbar">
          <div className="review-progress-block">
            <h2 className="review-heading">
              {t.itemWord} {index + 1} {t.ofWord} {items.length} — {meta.label} ({current.cls})
            </h2>
            <div className="progress-track" aria-hidden="true">
              <div className="progress-fill" style={{ width: `${progressPct}%` }} />
            </div>
          </div>

          <div className="session-tallies" aria-label={t.talliesLabel}>
            <span className="tally-item">
              <span className="dot" style={{ background: "var(--tone-success)" }} />
              {t.acceptedLabel} <strong>{tallies.accepted}</strong>
            </span>
            <span className="tally-item">
              <span className="dot" style={{ background: "var(--tone-info)" }} />
              {t.relabeledLabel} <strong>{tallies.relabeled}</strong>
            </span>
            <span className="tally-item">
              <span className="dot" style={{ background: "var(--tone-danger)" }} />
              {t.rejectedLabel} <strong>{tallies.rejected}</strong>
            </span>
          </div>
        </div>

        <div className="review-grid">
          <div className="review-media-card">
            <div className="review-viewport">
              {!imgFailed ? (
                <img
                  src={`${API_BASE}${current.image_url}`}
                  alt={`${t.obsAltPrefix} ${current.observation_id} — ${meta.label}`}
                  className="review-image"
                  onError={() => setImgFailed(true)}
                />
              ) : (
                <div className="photo-fallback">
                  <ImageOffIcon size={28} />
                  <span>{t.imageLoadError}</span>
                </div>
              )}
            </div>

            <div className="review-telemetry">
              <span className="telemetry-pair">
                <span className="telemetry-key">{t.obsTelemetryKey}</span>
                <span className="mono">{current.observation_id.slice(0, 8)}</span>
              </span>
              <span className="telemetry-pair">
                <span className="telemetry-key">{t.capturedTelemetryKey}</span>
                <span className="tabular">{formatDateTimeBR(current.captured_at)}</span>
              </span>
              <span className="telemetry-pair">
                <span className="telemetry-key">{t.coordsTelemetryKey}</span>
                <span className="mono">
                  {current.lat !== null && current.lon !== null
                    ? formatCoords(current.lat, current.lon)
                    : t.noGpsLabel}
                </span>
              </span>
            </div>
          </div>

          <div className="review-console">
            <div className="prediction-summary">
              <div className="prediction-row">
                <div className="prediction-class-title">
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
                  <span className="prediction-class-name">{meta.label}</span>
                </div>
                <span className="badge badge-neutral mono">Score: {current.score.toFixed(2)}</span>
              </div>

              <div className="confidence-box">
                <div className="confidence-header">
                  <span>{t.confidenceLabel}</span>
                  <strong className="mono">{formatScore(current.score)}</strong>
                </div>
                <div className="score-bar-track" aria-hidden="true">
                  <div
                    className="score-bar-fill"
                    style={{
                      width: `${Math.min(100, Math.max(4, current.score * 100))}%`,
                      background: isUncertainBand ? "var(--tone-warning)" : "var(--accent-primary)",
                    }}
                  />
                </div>
                {isUncertainBand && <p className="confidence-note">{t.uncertainBandNote}</p>}
              </div>
            </div>

            <div>
              <h3 className="console-section-title">{t.quickDecisionTitle}</h3>
              <div className="primary-decision-row">
                <button
                  type="button"
                  className="btn-decision btn-accept"
                  disabled={busy}
                  onClick={() => void dispatch("accept")}
                >
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                    <CheckIcon size={16} />
                    {t.acceptBtn}
                  </span>
                  <kbd>A</kbd>
                </button>
                <button
                  type="button"
                  className="btn-decision btn-reject"
                  disabled={busy}
                  onClick={() => void dispatch("reject")}
                >
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                    <CloseIcon size={15} />
                    {t.rejectBtn}
                  </span>
                  <kbd>R</kbd>
                </button>
              </div>
            </div>

            <div>
              <h3 className="console-section-title">{t.relabelTitle}</h3>
              <div className="relabel-grid">
                {Object.entries(RELABEL_KEYS).map(([k, clsName]) => {
                  const clsMeta = getDefectMeta(clsName);
                  const isPredicted = current.cls === clsName;
                  return (
                    <button
                      key={k}
                      type="button"
                      className={`btn-relabel ${isPredicted ? "is-current-cls" : ""}`}
                      disabled={busy}
                      onClick={() => void dispatch("relabel", clsName)}
                    >
                      <div className="relabel-top">
                        <span
                          className="code-chip"
                          style={{
                            background: clsMeta.softBg,
                            color: clsMeta.color,
                            borderColor: `${clsMeta.color}33`,
                          }}
                        >
                          {clsMeta.code}
                        </span>
                        <kbd>{k}</kbd>
                      </div>
                      <span className="relabel-label">{clsMeta.label}</span>
                      <span className="relabel-canonical">
                        {clsName}
                        {isPredicted ? ` ${t.currentSuffix}` : ""}
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>

            {submitError && (
              <div role="alert" className="inline-error">
                {submitError}
              </div>
            )}

            <div aria-live="polite" className={lastFeedback ? "inline-feedback" : "sr-only"}>
              {lastFeedback}
            </div>

            <p className="shortcut-hint">
              <span>{t.shortcutsPrefix}</span>
              <span>
                <kbd>A</kbd> {t.acceptBtn}
              </span>
              <span>
                <kbd>R</kbd> {t.rejectBtn}
              </span>
              <span>
                <kbd>1</kbd>–<kbd>4</kbd> {t.shortcutsRelabel}
              </span>
            </p>
          </div>
        </div>
      </section>
    </div>
  );
}
