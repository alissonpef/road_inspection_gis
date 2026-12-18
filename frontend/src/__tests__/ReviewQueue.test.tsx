import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ReviewQueue } from "@/components/ReviewQueue";
import type { ReviewItem } from "@/lib/types";

const QUEUE_FIXTURE: ReviewItem[] = [
  {
    observation_id: "obs-1",
    defect_id: "def-1",
    frame_id: "frame-1",
    image_url: "/v1/frames/frame-1/image?overlay=true",
    cls: "crack_longitudinal",
    score: 0.44,
    bbox: { x1: 0.2, y1: 0.5, x2: 0.4, y2: 0.8 },
    captured_at: "2026-12-13T12:00:00Z",
    lat: -23.5614,
    lon: -46.6565,
  },
  {
    observation_id: "obs-2",
    defect_id: "def-2",
    frame_id: "frame-2",
    image_url: "/v1/frames/frame-2/image?overlay=true",
    cls: "pothole",
    score: 0.52,
    bbox: { x1: 0.3, y1: 0.6, x2: 0.5, y2: 0.8 },
    captured_at: "2026-12-13T12:05:00Z",
    lat: -23.5619,
    lon: -46.656,
  },
];

describe("ReviewQueue", () => {
  it("supports keyboard shortcuts (A=accept, 4=relabel pothole) and advances queue", async () => {
    const onDecision = vi.fn().mockResolvedValue(undefined);
    render(<ReviewQueue items={QUEUE_FIXTURE} reviewer="qa" onDecision={onDecision} />);

    expect(screen.getByText(/Item 1 de 2/i)).toBeInTheDocument();

    // Press '4' to relabel first item as pothole
    fireEvent.keyDown(window, { key: "4" });
    await waitFor(() => {
      expect(onDecision).toHaveBeenCalledWith("obs-1", {
        action: "relabel",
        new_cls: "pothole",
        reviewer: "qa",
      });
    });

    // Queue advances to item 2; press 'A' to accept
    expect(await screen.findByText(/Item 2 de 2/i)).toBeInTheDocument();
    fireEvent.keyDown(window, { key: "a" });
    await waitFor(() => {
      expect(onDecision).toHaveBeenCalledWith("obs-2", {
        action: "accept",
        new_cls: undefined,
        reviewer: "qa",
      });
    });

    expect(await screen.findByTestId("review-empty")).toBeInTheDocument();
  });
});
