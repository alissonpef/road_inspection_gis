"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AlertIcon, ScanIcon } from "@/components/Icons";
import { PredictOverlayCanvas } from "@/components/PredictOverlayCanvas";
import { PredictSamplesSidebar } from "@/components/PredictSamplesSidebar";
import { type ModelVariant, fetchPredictVariants, predictImage } from "@/lib/api";
import { QUALITY_REASON_LABELS, SEVERITY_META, formatScore, getDefectMeta } from "@/lib/domain";
import { PREDICT_STRINGS, getSampleLabel } from "@/lib/locales";
import type { BlindSample, PredictResponse } from "@/lib/types";

type ViewMode = "overlay" | "original" | "split";

export function LivePredict() {
  const [samples, setSamples] = useState<BlindSample[]>([]);
  const [activeSampleId, setActiveSampleId] = useState<string | null>(null);
  const [activeFile, setActiveFile] = useState<{ blob: Blob; name: string; label: string } | null>(
    null
  );
  const [originalUrl, setOriginalUrl] = useState<string | null>(null);
  const [threshold, setThreshold] = useState(0.35);
  const [detectors, setDetectors] = useState<ModelVariant[]>([]);
  const [selectedDetector, setSelectedDetector] = useState("");
  const [viewMode, setViewMode] = useState<ViewMode>("overlay");
  const [result, setResult] = useState<PredictResponse | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    fetch("/samples/manifest.json")
      .then((res) => (res.ok ? res.json() : []))
      .then((data: BlindSample[]) => {
        if (active && Array.isArray(data)) setSamples(data);
      })
      .catch(() => {
        // Optional static gallery
      });
    fetchPredictVariants()
      .then((v) => {
        if (active && Array.isArray(v?.detectors)) setDetectors(v.detectors);
      })
      .catch(() => {
        // Optional variants list
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    return () => {
      if (originalUrl && originalUrl.startsWith("blob:")) URL.revokeObjectURL(originalUrl);
    };
  }, [originalUrl]);

  const runInference = useCallback(
    async (blob: Blob, filename: string, scoreThreshold: number, detId = selectedDetector) => {
      setRunning(true);
      setError(null);
      try {
        const pred = await predictImage(blob, filename, scoreThreshold, detId || undefined);
        setResult(pred);
      } catch (err) {
        const raw = err instanceof Error ? err.message : "Inference failed";
        setError(
          raw.toLowerCase().includes("fetch")
            ? "Could not reach inference API (/v1/predict). Verify FastAPI backend is running."
            : raw
        );
      } finally {
        setRunning(false);
      }
    },
    [selectedDetector]
  );

  const handleSelectSample = useCallback(
    async (sample: BlindSample) => {
      setActiveSampleId(sample.id);
      setOriginalUrl(sample.url);
      setResult(null);
      setRunning(true);
      setError(null);
      try {
        const res = await fetch(sample.url);
        if (!res.ok) throw new Error(`Failed to load sample ${sample.filename}`);
        const blob = await res.blob();
        setActiveFile({
          blob,
          name: sample.filename,
          label: getSampleLabel(sample.id, sample.label),
        });
        await runInference(blob, sample.filename, threshold);
      } catch (err) {
        setRunning(false);
        setError(err instanceof Error ? err.message : "Failed to load sample image");
      }
    },
    [runInference, threshold]
  );

  const handleUploadFile = useCallback(
    async (file: File) => {
      setActiveSampleId(null);
      setOriginalUrl(URL.createObjectURL(file));
      setResult(null);
      setActiveFile({ blob: file, name: file.name, label: file.name });
      await runInference(file, file.name, threshold);
    },
    [runInference, threshold]
  );

  const totalMs = result
    ? (result.timings_ms.total_ms ??
      result.timings_ms.total ??
      Object.values(result.timings_ms).reduce((acc, v) => acc + v, 0))
    : null;

  const t = PREDICT_STRINGS;
  const detections = result?.detections ?? [];

  return (
    <div className="predict-workspace">
      <div className="predict-container">
        <div className="predict-header">
          <div>
            <h2 className="predict-title">{t.title}</h2>
            <p className="predict-subtitle">
              {t.subtitlePrefix} <strong>{t.subtitleStrong}</strong> {t.subtitleSuffix}
            </p>
          </div>

          <div className="threshold-control">
            {detectors.length > 0 && (
              <div className="threshold-row" style={{ marginBottom: 4 }}>
                <select
                  id="predict-detector"
                  name="detector"
                  aria-label={t.selectDetectorLabel}
                  className="select-control"
                  value={selectedDetector}
                  onChange={(e) => {
                    const next = e.target.value;
                    setSelectedDetector(next);
                    if (activeFile) {
                      void runInference(activeFile.blob, activeFile.name, threshold, next);
                    }
                  }}
                >
                  <option value="">{t.defaultDetector}</option>
                  {detectors.map((d) => (
                    <option key={d.id} value={d.id}>
                      Det: {d.id} ({d.license})
                    </option>
                  ))}
                </select>
              </div>
            )}
            <label htmlFor="predict-threshold" className="filter-label">
              {t.thresholdLabel} <strong className="mono">{threshold.toFixed(2)}</strong>
            </label>
            <div className="threshold-row">
              <input
                id="predict-threshold"
                name="score_threshold"
                type="range"
                min={0.1}
                max={0.9}
                step={0.05}
                value={threshold}
                onChange={(e) => setThreshold(parseFloat(e.target.value))}
              />
              <button
                type="button"
                className="btn"
                disabled={!activeFile || running}
                onClick={() => {
                  if (activeFile) void runInference(activeFile.blob, activeFile.name, threshold);
                }}
              >
                {t.rerunBtn}
              </button>
            </div>
          </div>
        </div>

        <div className="predict-grid">
          <PredictSamplesSidebar
            samples={samples}
            activeSampleId={activeSampleId}
            running={running}
            onUploadFile={(file) => void handleUploadFile(file)}
            onSelectSample={(sample) => void handleSelectSample(sample)}
          />

          <section className="predict-stage" aria-label={t.stageLabel}>
            {error && (
              <div
                role="alert"
                className="inline-error"
                style={{ display: "flex", gap: 8, alignItems: "center" }}
              >
                <AlertIcon size={16} />
                <span>{error}</span>
              </div>
            )}

            {!originalUrl ? (
              <div className="predict-empty">
                <div className="predict-empty-icon">
                  <ScanIcon size={24} />
                </div>
                <h3>{t.emptyTitle}</h3>
                <p>{t.emptyDesc}</p>
              </div>
            ) : (
              <>
                <div className="compare-card">
                  <div className="compare-toolbar">
                    <div className="compare-title-wrap">
                      <strong className="compare-filename">{activeFile?.label}</strong>
                      {result && (
                        <span className="mono compare-dims">
                          {result.image_width}×{result.image_height} px
                        </span>
                      )}
                    </div>
                    <div className="compare-actions">
                      <div className="segmented-ctrl" role="group" aria-label={t.viewModeLabel}>
                        <button
                          type="button"
                          className={`seg-btn ${viewMode === "overlay" ? "is-active" : ""}`}
                          onClick={() => setViewMode("overlay")}
                        >
                          {t.overlayTab}
                        </button>
                        <button
                          type="button"
                          className={`seg-btn ${viewMode === "original" ? "is-active" : ""}`}
                          onClick={() => setViewMode("original")}
                        >
                          {t.originalTab}
                        </button>
                        <button
                          type="button"
                          className={`seg-btn ${viewMode === "split" ? "is-active" : ""}`}
                          onClick={() => setViewMode("split")}
                        >
                          {t.splitTab}
                        </button>
                      </div>
                    </div>
                  </div>

                  <div className={`compare-viewport ${viewMode === "split" ? "is-split" : ""}`}>
                    {running && (
                      <div className="compare-loading" aria-live="polite">
                        {t.runningMessage}
                      </div>
                    )}
                    {viewMode === "split" ? (
                      <>
                        <figure className="compare-figure">
                          <img src={originalUrl} alt={t.originalFig} className="compare-img" />
                          <figcaption>{t.originalFig}</figcaption>
                        </figure>
                        <figure className="compare-figure">
                          <PredictOverlayCanvas
                            imageUrl={originalUrl}
                            detections={detections}
                            alt={t.overlayFig}
                          />
                          <figcaption>{t.overlayFig}</figcaption>
                        </figure>
                      </>
                    ) : viewMode === "overlay" ? (
                      <PredictOverlayCanvas
                        imageUrl={originalUrl}
                        detections={detections}
                        alt={t.overlayFig}
                      />
                    ) : (
                      <img src={originalUrl} alt={t.originalFig} className="compare-img" />
                    )}
                  </div>
                </div>

                {result && (
                  <>
                    <div className="telemetry-grid">
                      <div className="meta-cell">
                        <dt>{t.detectionsLabel}</dt>
                        <dd className="mono">
                          <strong>{detections.length}</strong>{" "}
                          {detections.length === 1 ? t.occurrenceSingular : t.occurrencePlural}
                        </dd>
                      </div>
                      <div className="meta-cell">
                        <dt>{t.latencyLabel}</dt>
                        <dd className="mono">
                          <strong>{totalMs !== null ? `${totalMs.toFixed(1)} ms` : "—"}</strong>
                        </dd>
                      </div>
                      <div className="meta-cell">
                        <dt>{t.qualityLabel}</dt>
                        <dd>
                          <span
                            className={`badge ${
                              result.quality.is_usable ? "badge-success" : "badge-warning"
                            }`}
                          >
                            {result.quality.is_usable
                              ? t.qualityApproved
                              : result.quality.reasons
                                  .map((r) => QUALITY_REASON_LABELS[r] || r)
                                  .join(", ") || t.qualityRestricted}
                          </span>
                        </dd>
                      </div>
                    </div>

                    <div className="detections-card">
                      <div className="detections-header">
                        <h3 className="console-section-title" style={{ margin: 0 }}>
                          {t.detectionsFound} ({detections.length})
                        </h3>
                        <span
                          className="mono"
                          style={{ fontSize: "0.75rem", color: "var(--ink-muted)" }}
                        >
                          {Object.entries(result.model_versions)
                            .map(([k, v]) => `${k}: ${v}`)
                            .join(" · ") || t.localModelFallback}
                        </span>
                      </div>
                      {detections.length === 0 ? (
                        <p className="detections-empty">
                          {t.emptyDetectionsPrefix}{" "}
                          <span className="mono">{threshold.toFixed(2)}</span>.{" "}
                          {t.emptyDetectionsSuffix}
                        </p>
                      ) : (
                        <div className="table-scroll">
                          <table className="detections-table">
                            <thead>
                              <tr>
                                <th>{t.colClass}</th>
                                <th>{t.colSeverity}</th>
                                <th>{t.colConfidence}</th>
                                <th>{t.colBbox}</th>
                              </tr>
                            </thead>
                            <tbody>
                              {detections.map((det, idx) => {
                                const meta = getDefectMeta(det.cls);
                                const sev = SEVERITY_META[det.severity] ?? {
                                  label: det.severity,
                                  tone: "neutral",
                                };
                                return (
                                  <tr key={`${det.cls}-${idx}`}>
                                    <td>
                                      <span className="feature-title-group">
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
                                        <span>{meta.label}</span>
                                      </span>
                                    </td>
                                    <td>
                                      <span className={`badge badge-${sev.tone}`}>{sev.label}</span>
                                    </td>
                                    <td className="mono">{formatScore(det.score)}</td>
                                    <td className="mono" style={{ fontSize: "0.75rem" }}>
                                      [{det.bbox.x1.toFixed(2)}, {det.bbox.y1.toFixed(2)},{" "}
                                      {det.bbox.x2.toFixed(2)}, {det.bbox.y2.toFixed(2)}]
                                    </td>
                                  </tr>
                                );
                              })}
                            </tbody>
                          </table>
                        </div>
                      )}
                    </div>
                  </>
                )}
              </>
            )}
          </section>
        </div>
      </div>
    </div>
  );
}
