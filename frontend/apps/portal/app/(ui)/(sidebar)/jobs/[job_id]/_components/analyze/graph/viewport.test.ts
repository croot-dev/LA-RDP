import { init } from "echarts";
import { expect, it } from "vitest";
import { getRuntimeNodePositions, SERIES_ID, zoomGraphViewport } from "@/lib/charts/graph-runtime";
import type { AnalysisGraph } from "../data/types";
import { expansionPositions } from "./expansion";
import { graphOption } from "./options";
import { fitSemanticGraph, rememberGraphView, restoreSemanticGraph } from "./viewport";

it("restores an explored graph's screen positions when returning from another center", () => {
  const graph: AnalysisGraph = {
    nodes: ["a", "b", "c", "d"].map((id) => ({ id, kind: "item", label: id })),
    edges: ["b", "c", "d"].map((id) => ({
      id,
      source: "a",
      target: id,
      kind: "meaning",
      label: "관련",
      directed: true,
    })),
  };
  const first = init(null, undefined, { renderer: "svg", ssr: true, width: 800, height: 600 });
  const restored = init(null, undefined, { renderer: "svg", ssr: true, width: 800, height: 600 });
  try {
    first.setOption(graphOption(graph, "a", false, true));
    fitSemanticGraph(first, "a");
    zoomGraphViewport(first, 1.4);
    const snapshot = rememberGraphView(first, 1, false)!;
    const pixels = getRuntimeNodePositions(first).map(({ position }) =>
      first.convertToPixel({ seriesId: SERIES_ID }, position),
    );
    restored.setOption(
      graphOption(
        graph,
        "a",
        false,
        true,
        new Set(snapshot.positions.keys()),
        expansionPositions(graph, "a", snapshot),
      ),
    );
    restoreSemanticGraph(restored, snapshot);
    getRuntimeNodePositions(restored).forEach(({ position }, index) => {
      const pixel = restored.convertToPixel({ seriesId: SERIES_ID }, position);
      expect(Math.hypot(pixel[0] - pixels[index][0], pixel[1] - pixels[index][1])).toBeLessThan(2);
    });
  } finally {
    first.dispose();
    restored.dispose();
  }
});

it("adds nodes while keeping existing screen positions and the user's pan and zoom", () => {
  const graph = (count: number): AnalysisGraph => ({
    nodes: Array.from({ length: count }, (_, i) => ({
      id: String(i),
      kind: "item",
      label: String(i),
    })),
    edges: Array.from({ length: count - 1 }, (_, i) => ({
      id: String(i + 1),
      source: "0",
      target: String(i + 1),
      kind: "meaning",
      label: "관련",
      directed: true,
    })),
  });
  const first = init(null, undefined, { renderer: "svg", ssr: true, width: 900, height: 700 });
  const expanded = init(null, undefined, { renderer: "svg", ssr: true, width: 900, height: 700 });
  try {
    first.setOption(graphOption(graph(50), "0", false, true));
    fitSemanticGraph(first, "0");
    zoomGraphViewport(first, 1.3);
    const snapshot = rememberGraphView(first, 1, false)!;
    const pixels = new Map(
      getRuntimeNodePositions(first).map(({ id, position }) => [
        id,
        first.convertToPixel({ seriesId: SERIES_ID }, position),
      ]),
    );
    expanded.setOption(
      graphOption(
        graph(75),
        "0",
        false,
        true,
        new Set(snapshot.positions.keys()),
        expansionPositions(graph(75), "0", snapshot),
      ),
    );
    restoreSemanticGraph(expanded, snapshot);
    expect(getRuntimeNodePositions(expanded)).toHaveLength(75);
    for (const { id, position } of getRuntimeNodePositions(expanded)) {
      const before = pixels.get(id);
      if (!before) continue;
      const pixel = expanded.convertToPixel({ seriesId: SERIES_ID }, position);
      expect(Math.hypot(pixel[0] - before[0], pixel[1] - before[1])).toBeLessThan(2);
    }
  } finally {
    first.dispose();
    expanded.dispose();
  }
});
