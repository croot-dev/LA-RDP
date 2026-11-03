import { init } from "echarts";
import { expect, it } from "vitest";
import {
  getGraphViewport,
  getRuntimeNodePositions,
  zoomGraphViewport,
} from "@/lib/charts/graph-runtime";
import { graphOption } from "./options";
import { highlightMeaningSelection } from "./selection";

interface GraphRuntime {
  getModel(): {
    getSeriesByIndex(index: number): {
      getEdgeData(): {
        getItemGraphicEl(index: number): { hoverState: number };
      };
    };
  };
}

it("replaces node and edge emphasis without moving the viewport or force coordinates", () => {
  const chart = init(null, undefined, { renderer: "svg", ssr: true, width: 800, height: 600 });
  try {
    chart.setOption(
      graphOption(
        {
          nodes: [
            { id: "a", kind: "item", label: "주장" },
            { id: "b", kind: "item", label: "근거" },
            { id: "c", kind: "item", label: "반박" },
          ],
          edges: [
            { id: "ab", source: "b", target: "a", label: "지지", kind: "meaning", directed: true },
            { id: "ac", source: "c", target: "a", label: "반박", kind: "meaning", directed: true },
          ],
        },
        "a",
        false,
        true,
      ),
    );
    zoomGraphViewport(chart, 1.4);
    const viewport = getGraphViewport(chart),
      nodes = getRuntimeNodePositions(chart);
    const edges = (chart as unknown as GraphRuntime).getModel().getSeriesByIndex(0).getEdgeData();
    for (const [node, edge] of [
      ["b", null],
      [null, "ab"],
      [null, "ac"],
      ["b", null],
      [null, "ab"],
      [null, null],
    ]) {
      highlightMeaningSelection(chart, node, edge);
      chart.renderToSVGString();
      expect(getGraphViewport(chart)).toEqual(viewport);
      expect(getRuntimeNodePositions(chart)).toEqual(nodes);
      // ECharts marks the actual graphic's emphasis before the next paint frame.
      for (const [index, id] of ["ab", "ac"].entries())
        expect(
          edges.getItemGraphicEl(index).hoverState === 2,
          `selection ${node ?? edge}: ${id}`,
        ).toBe(id === edge);
    }
  } finally {
    chart.dispose();
  }
});
