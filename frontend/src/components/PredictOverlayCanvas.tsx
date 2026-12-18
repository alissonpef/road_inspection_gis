"use client";

import React, { useEffect, useRef } from "react";
import { CLASS_COLORS, getDefectMeta } from "@/lib/domain";
import type { PredictDetection } from "@/lib/types";

interface PredictOverlayCanvasProps {
  imageUrl: string;
  detections: PredictDetection[];
  alt: string;
}

function drawBoundingBoxes(
  ctx: CanvasRenderingContext2D,
  width: number,
  height: number,
  detections: PredictDetection[]
) {
  const lineWidth = Math.max(2, Math.round(Math.min(width, height) / 280));
  const fontSize = Math.max(12, Math.round(width / 52));
  ctx.font = `600 ${fontSize}px ui-monospace, SFMono-Regular, Consolas, monospace`;

  for (const det of detections) {
    const color = CLASS_COLORS[det.cls] ?? "#c85a17";
    const meta = getDefectMeta(det.cls);
    const x1 = det.bbox.x1 * width;
    const y1 = det.bbox.y1 * height;
    const x2 = det.bbox.x2 * width;
    const y2 = det.bbox.y2 * height;

    ctx.strokeStyle = color;
    ctx.lineWidth = lineWidth;
    ctx.strokeRect(x1, y1, x2 - x1, y2 - y1);

    const label = `${meta.code} ${Math.round(det.score * 100)}%`;
    const padX = 5;
    const textW = ctx.measureText(label).width;
    const tagH = fontSize + 6;
    const tagY = Math.max(0, y1 - tagH);

    ctx.fillStyle = color;
    ctx.fillRect(x1, tagY, textW + padX * 2, tagH);
    ctx.fillStyle = "#ffffff";
    ctx.textBaseline = "top";
    ctx.fillText(label, x1 + padX, tagY + 3);
  }
}

export function PredictOverlayCanvas({ imageUrl, detections, alt }: PredictOverlayCanvasProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || typeof Image === "undefined") return;

    let cancelled = false;
    const img = new Image();
    img.crossOrigin = "anonymous";
    img.onload = () => {
      if (cancelled || !canvasRef.current) return;
      const w = img.naturalWidth || 640;
      const h = img.naturalHeight || 480;
      canvas.width = w;
      canvas.height = h;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;
      ctx.clearRect(0, 0, w, h);
      ctx.drawImage(img, 0, 0, w, h);
      drawBoundingBoxes(ctx, w, h, detections);
    };
    img.src = imageUrl;

    return () => {
      cancelled = true;
    };
  }, [imageUrl, detections]);

  return (
    <canvas
      ref={canvasRef}
      aria-label={alt}
      role="img"
      className="compare-img"
      data-testid="predict-overlay-canvas"
    />
  );
}
