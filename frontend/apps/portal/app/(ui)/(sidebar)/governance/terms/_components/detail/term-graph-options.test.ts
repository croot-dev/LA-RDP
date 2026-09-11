import { init } from "echarts";
import { describe, expect, it } from "vitest";

import type { Expression, TermDetail } from "@/lib/api/terms";

import {
  createTermGraphOption,
  getTermGraphHeight,
  getTermGraphLayout,
} from "./term-graph-options";

function makeTerm(expressionCount: number): TermDetail {
  const expressions: Expression[] = Array.from({ length: expressionCount }, (_, index) => ({
    expression_id: index + 1,
    term_id: 1,
    expression: `표현 ${index + 1}`,
    expression_type: "SYNONYM",
    status: "ACTIVE",
    origin: "EXPERT",
  }));

  return {
    term_id: 1,
    domain_cd: "COMMON",
    term_nm: "표준용어",
    description: "",
    status: "ACTIVE",
    origin: "EXPERT",
    expression_count: expressionCount,
    updated_at: "2026-09-08T00:00:00",
    updated_by: "tester",
    matched_expressions: [],
    expressions,
  };
}

describe("createTermGraphOption", () => {
  it.each(
    [1, 2, 3, 8, 9, 20].flatMap((count) =>
      [360, 720].flatMap((width) => [0.4, 1, 2.4].map((zoom) => ({ count, width, zoom }))),
    ),
  )(
    "표현 $count개, 너비 $width, 배율 $zoom에서 박스 비율과 텍스트 여백을 유지한다",
    ({ count, width, zoom }) => {
      const chart = init(null, undefined, { renderer: "svg", ssr: true, width, height: 300 });
      try {
        const option = createTermGraphOption(makeTerm(count));
        option.animation = false;
        option.series[0].zoom = zoom;
        option.series[0].force = { ...option.series[0].force, layoutAnimation: false };
        chart.setOption(option);
        chart.renderToSVGString();
        const elements = chart.getZr().storage.getDisplayList(true);
        const boxes = elements.filter(
          (element) => element.type === "path" && element.getTextContent(),
        );
        expect(boxes).toHaveLength(count + 1);
        for (const box of boxes) {
          const bounds = box.getBoundingRect().clone();
          bounds.applyTransform(box.getComputedTransform()!);
          // 좌표계가 박스를 세로로 압축하거나 늘려서는 안 된다.
          const expectedRatio =
            box.getTextContent()!.style.text === "표준용어" ? 124 / 52 : 112 / 44;
          expect(bounds.width / bounds.height).toBeCloseTo(expectedRatio, 1);
          const label = box.getTextContent()!;
          const textBounds = label.getBoundingRect().clone();
          textBounds.applyTransform(label.getComputedTransform()!);
          // 좌표계 배율이 달라도 실제 박스 안에 텍스트와 상하 여백이 들어가야 한다.
          expect(textBounds.y - bounds.y).toBeGreaterThanOrEqual(4);
          expect(
            bounds.y + bounds.height - textBounds.y - textBounds.height,
          ).toBeGreaterThanOrEqual(4);
        }
      } finally {
        chart.dispose();
      }
    },
  );

  it.each([1, 2])("표현이 %i개면 고정 배치와 대칭 앵커를 사용한다", (count) => {
    const option = createTermGraphOption(makeTerm(count));
    const series = option.series[0];

    expect(series.layout).toBe("none");
    expect(series.data).toHaveLength(count + 5);
  });

  it("표현이 많으면 힘 배치를 사용하고 관계 라벨을 숨긴다", () => {
    const option = createTermGraphOption(makeTerm(9));
    const series = option.series[0];

    expect(series.layout).toBe("force");
    expect(series.edgeLabel?.show).toBe(false);
  });

  it.each([1, 2, 5, 8, 23, 50])(
    "표현 %i개의 초기 박스는 읽기 크기와 간격을 유지한다",
    (count) => {
      const height = Math.min(440, getTermGraphHeight(count));
      const width = 560;
      const chart = init(null, undefined, { renderer: "svg", ssr: true, width, height });
      try {
        const option = createTermGraphOption(makeTerm(count), { width, height });
        option.animation = false;
        option.series[0].force = { ...option.series[0].force, layoutAnimation: false };
        chart.setOption(option);
        chart.renderToSVGString();
        const bounds = chart
          .getZr()
          .storage.getDisplayList(true)
          .filter((element) => element.type === "path" && element.getTextContent())
          .map((element) => {
            const rect = element.getBoundingRect().clone();
            rect.applyTransform(element.getComputedTransform()!);
            return rect;
          });
        expect(bounds).toHaveLength(count + 1);
        bounds.forEach((box, index) => {
          expect(box.height).toBeGreaterThanOrEqual(40);
          // 소수 표현은 한 화면에 표시하고, 밀집 그래프는 글씨 크기를 유지하며 pan으로 탐색한다.
          if (count <= 8) {
            expect(box.x).toBeGreaterThanOrEqual(0);
            expect(box.y).toBeGreaterThanOrEqual(0);
            expect(box.x + box.width).toBeLessThanOrEqual(width);
            expect(box.y + box.height).toBeLessThanOrEqual(height);
          }
          for (const other of bounds.slice(index + 1)) expect(box.intersect(other)).toBe(false);
        });
      } finally {
        chart.dispose();
      }
    },
  );
});
