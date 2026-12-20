import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { LivePredict } from "@/components/LivePredict";

const SAMPLE_MANIFEST = [
  {
    id: "rdd_japan_01",
    filename: "rdd_japan_01.jpg",
    url: "/samples/rdd_japan_01.jpg",
    label: "Japão · Via Urbana #1",
    country: "Japan",
    source_file: "Japan_000010.jpg",
    note: "RDD2022 test/",
    license: "CC BY-SA 4.0",
    width: 600,
    height: 600,
    size_kb: 95.4,
  },
];

const PREDICT_FIXTURE = {
  image_width: 600,
  image_height: 600,
  quality: {
    blur_laplacian_var: 185.2,
    brightness_mean: 122.4,
    saturated_ratio: 0.01,
    is_usable: true,
    reasons: [],
  },
  detections: [
    {
      cls: "pothole",
      super_cls: "pothole",
      score: 0.87,
      bbox: { x1: 0.2, y1: 0.6, x2: 0.45, y2: 0.85 },
      severity: "high",
    },
  ],
  model_versions: { detector: "0.1.0-smoke" },
  timings_ms: { total_ms: 42.3 },
};

describe("LivePredict", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("loads blind-test gallery and runs live ONNX prediction on sample click", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/samples/manifest.json")) {
        return new Response(JSON.stringify(SAMPLE_MANIFEST), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      if (url.endsWith("/samples/rdd_japan_01.jpg")) {
        // Return a same-realm Blob so jsdom's FormData.append accepts it under Node 22
        return {
          ok: true,
          status: 200,
          blob: async () => new window.Blob(["fake-jpg"], { type: "image/jpeg" }),
        } as Response;
      }
      if (url.includes("/v1/predict/variants")) {
        return new Response(JSON.stringify({ detectors: [] }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      if (url.includes("/v1/predict/overlay")) {
        throw new Error("Unexpected duplicate inference request to /v1/predict/overlay");
      }
      if (url.includes("/v1/predict")) {
        return new Response(JSON.stringify(PREDICT_FIXTURE), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      return new Response("Not found", { status: 404 });
    });

    URL.createObjectURL = vi.fn().mockReturnValue("blob:mock-overlay");
    URL.revokeObjectURL = vi.fn();

    render(<LivePredict />);

    const sampleBtn = await screen.findByRole("button", { name: /Japão · Via Urbana #1/i });
    fireEvent.click(sampleBtn);

    await waitFor(() => {
      expect(screen.getByText(/Detecções encontradas \(1\)/i)).toBeInTheDocument();
    });
    expect(screen.getByText("Buraco")).toBeInTheDocument();
    expect(screen.getByText("87%")).toBeInTheDocument();
    expect(screen.getByText("42.3 ms")).toBeInTheDocument();
    expect(screen.getByTestId("predict-overlay-canvas")).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalled();
  });
});
