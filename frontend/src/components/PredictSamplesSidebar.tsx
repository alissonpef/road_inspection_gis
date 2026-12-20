"use client";

import React, { useRef, useState } from "react";
import { DownloadIcon, UploadIcon } from "@/components/Icons";
import { PREDICT_STRINGS, getSampleLabel } from "@/lib/locales";
import type { BlindSample } from "@/lib/types";

interface PredictSamplesSidebarProps {
  samples: BlindSample[];
  activeSampleId: string | null;
  running: boolean;
  onUploadFile: (file: File) => void;
  onSelectSample: (sample: BlindSample) => void;
}

export function PredictSamplesSidebar({
  samples,
  activeSampleId,
  running,
  onUploadFile,
  onSelectSample,
}: PredictSamplesSidebarProps) {
  const [dragging, setDragging] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const t = PREDICT_STRINGS;

  return (
    <aside className="predict-sidebar" aria-label={t.sidebarLabel}>
      <div
        className={`upload-dropzone ${dragging ? "is-dragging" : ""}`}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          const file = e.dataTransfer.files?.[0];
          if (file) onUploadFile(file);
        }}
      >
        <UploadIcon size={20} />
        <p className="upload-title">{t.uploadTitle}</p>
        <p className="upload-hint">{t.uploadHint}</p>
        <input
          ref={fileInputRef}
          id="predict-file-input"
          name="image"
          type="file"
          accept="image/jpeg,image/png,image/webp"
          className="sr-only"
          onChange={(e) => {
            const file = e.target.files?.[0];
            if (file) onUploadFile(file);
            e.target.value = "";
          }}
        />
        <button
          type="button"
          className="btn btn-primary"
          disabled={running}
          onClick={() => fileInputRef.current?.click()}
        >
          {t.chooseImage}
        </button>
      </div>

      <div className="samples-card">
        <div className="samples-header">
          <h3 className="console-section-title" style={{ margin: 0 }}>
            {t.samplesHeading} ({samples.length})
          </h3>
          <span className="badge badge-neutral">CC BY-SA 4.0</span>
        </div>
        <p className="samples-desc">
          {t.samplesDescPrefix} <code>test/</code> {t.samplesDescSuffix}
        </p>

        <div className="sample-grid">
          {samples.map((sample) => {
            const isSelected = activeSampleId === sample.id;
            const sampleLabel = getSampleLabel(sample.id, sample.label);
            return (
              <div key={sample.id} className={`sample-item ${isSelected ? "is-selected" : ""}`}>
                <button
                  type="button"
                  className="sample-select-btn"
                  disabled={running}
                  onClick={() => onSelectSample(sample)}
                >
                  <img src={sample.url} alt={sampleLabel} className="sample-thumb" loading="lazy" />
                  <span className="sample-info">
                    <span className="sample-name">{sampleLabel}</span>
                    <span className="sample-meta mono">
                      {sample.width}×{sample.height} · {sample.size_kb} KB
                    </span>
                  </span>
                </button>
                <a
                  href={sample.url}
                  download={sample.filename}
                  className="sample-dl-link"
                  title={`${t.downloadPrefix} ${sample.filename}`}
                  aria-label={`${t.downloadSamplePrefix} ${sampleLabel}`}
                >
                  <DownloadIcon size={13} />
                </a>
              </div>
            );
          })}
        </div>
      </div>
    </aside>
  );
}
