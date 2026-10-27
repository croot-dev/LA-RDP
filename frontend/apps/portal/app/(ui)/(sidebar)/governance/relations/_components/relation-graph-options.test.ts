import { init } from "echarts";
import type { GraphSeriesOption } from "echarts";
import { describe, expect, it, vi } from "vitest";

import type { RelationEdge, RelationNode } from "@/lib/api/governance-relations";

import { createRelationGraphLayout } from "./relation-graph-layout";
import { createRelationGraphOption, RELATION_NODE_STYLE } from "./relation-graph-options";

function node(kind: RelationNode["kind"], entityId: string, label = "동일한 이름"): RelationNode {
  return {
    id: `${kind}:${entityId}`,
    kind,
    entity_id: entityId,
    label,
    description: "설명",
    domain_cd: "TEC-1",
    status: "ACTIVE",
    origin: "EXPERT",
    metadata: {},
  };
}
function edge(source: string, target: string, label = "대상 용어"): RelationEdge {
  return { id: `${source}->${target}`, source, target, kind: "term_rule", label };
}
type GraphNode = Extract<NonNullable<GraphSeriesOption["data"]>[number], { id?: string }> & {
  tooltip: { formatter: () => string };
};
function graphData(option: ReturnType<typeof createRelationGraphOption>) {
  return option.series[0].data! as GraphNode[];
}

describe("createRelationGraphOption", () => {
  it("force에서는 사전 완화 계산을 생략하고 크기·테마 변경 시 준비한 좌표를 재사용한다", () => {
    const nodes = Array.from({ length: 100 }, (_, index) => node("term", String(index)));
    const edges = nodes.slice(1).map((item) => edge(nodes[0].id, item.id));
    const distance = vi.spyOn(Math, "hypot");
    try {
      const layout = createRelationGraphLayout(nodes, edges);
      expect(distance).not.toHaveBeenCalled();
      const first = createRelationGraphOption(nodes, edges, { width: 960 }, layout);
      const resized = createRelationGraphOption(nodes, edges, { width: 640, dark: true }, layout);
      expect(graphData(resized).map(({ x, y }) => [x, y])).toEqual(
        graphData(first).map(({ x, y }) => [x, y]),
      );
      expect(resized.series[0].width).not.toEqual(first.series[0].width);
      expect(graphData(resized)[0].label?.color).not.toBe(graphData(first)[0].label?.color);
      expect(distance).not.toHaveBeenCalled();

      const staticLayout = createRelationGraphLayout(nodes, edges, true);
      expect(distance).toHaveBeenCalled();
      expect(staticLayout.positions).not.toEqual(layout.positions);
      distance.mockClear();
      createRelationGraphOption(nodes, edges, { width: 800, reducedMotion: true }, staticLayout);
      expect(distance).not.toHaveBeenCalled();
    } finally {
      distance.mockRestore();
    }
  });

  it("이름과 숫자 ID가 같아도 종류를 구분하고 실제 객체와 연결만 포함한다", () => {
    const nodes = [node("term", "1"), node("expression", "1"), node("rule", "1")];
    const option = createRelationGraphOption(
      nodes,
      [edge("term:1", "expression:1"), edge("term:1", "rule:1"), edge("term:1", "rule:99")],
      { width: 720 },
    );
    expect(graphData(option).map((item) => item.id)).toEqual(nodes.map((item) => item.id));
    expect(option.series[0].links).toHaveLength(2);
    expect(option.series[0].links).toMatchObject([
      { source: "term:1", target: "expression:1" },
      { source: "term:1", target: "rule:1" },
    ]);
    expect(graphData(option)[0].symbolSize).toBeGreaterThan(
      Number(graphData(option)[1].symbolSize),
    );
  });

  it("연결 수로 원 크기를 정하고 hover·선택 상태는 ECharts의 강조 상태로 제공한다", () => {
    const nodes = [
      node("domain", "1"),
      ...Array.from({ length: 40 }, (_, index) => node("term", String(index))),
    ];
    const edges = nodes.slice(1).map((item) => edge(nodes[0].id, item.id));
    const option = createRelationGraphOption(nodes, edges, { width: 960 });
    const data = graphData(option);
    expect(data[0].symbolSize).toBe(55);
    for (const item of data) {
      expect(item.symbol).toBe("circle");
      expect(item.label).toMatchObject({ position: "bottom", fontSize: 11 });
      expect(item.select?.itemStyle?.shadowBlur).toBeGreaterThan(0);
    }
    expect(option.series[0]).toMatchObject({
      selectedMode: "single",
      draggable: true,
      emphasis: { focus: "adjacency" },
    });
    expect(data[0].itemStyle?.color).toBe(RELATION_NODE_STYLE.domain.color);
  });

  it("입력 순서와 무관하게 연결 정보로 유기적인 초기 위치를 계산한다", () => {
    const nodes = Array.from({ length: 24 }, (_, index) => node("term", String(index)));
    const edges = nodes.slice(1, 12).map((item) => edge("term:0", item.id));
    const first = graphData(createRelationGraphOption(nodes, edges, { width: 960 }));
    const reordered = graphData(
      createRelationGraphOption([...nodes].reverse(), [...edges].reverse(), { width: 960 }),
    );
    const positions = new Map(first.map((item) => [item.id, [item.x, item.y]]));
    for (const item of reordered) {
      expect(item.x).toBeCloseTo(positions.get(item.id)![0]!, 8);
      expect(item.y).toBeCloseTo(positions.get(item.id)![1]!, 8);
    }
    expect(new Set(first.map((item) => item.x)).size).toBe(nodes.length);
    expect(new Set(first.map((item) => item.y)).size).toBe(nodes.length);
    const disconnected = graphData(createRelationGraphOption(nodes, [], { width: 960 }));
    expect(disconnected.map((item) => [item.x, item.y])).not.toEqual(
      first.map((item) => [item.x, item.y]),
    );
  });

  it("툴팁의 노드와 관계 이름을 HTML로 실행하지 않는다", () => {
    const nodes = [
      node("term", "1", '<img src=x onerror="alert(1)">'),
      node("rule", "1", "<script>bad()</script>"),
    ];
    const option = createRelationGraphOption(nodes, [edge("rule:1", "term:1", "<b>관계</b>")], {
      width: 720,
    });
    const term = graphData(option)[0];
    const link = option.series[0].links![0] as { tooltip: { formatter: () => string } };
    expect(term.tooltip.formatter()).toContain("&lt;img src=x onerror=&quot;alert(1)&quot;&gt;");
    expect(term.tooltip.formatter()).not.toContain("<img");
    expect(link.tooltip.formatter()).toContain("&lt;b&gt;관계&lt;/b&gt;");
    expect(link.tooltip.formatter()).not.toContain("<script>");
  });

  it("긴 설명은 줄바꿈을 정리한 미리보기만 툴팁에 표시하고 원문을 유지한다", () => {
    const description = "<script>설명</script>\n\n" + "도메인 설명 ".repeat(100);
    const domain = { ...node("domain", "TEC-1"), description };
    const option = createRelationGraphOption([domain], [], { width: 720 });
    const html = graphData(option)[0].tooltip.formatter();
    expect(html).toContain("&lt;script&gt;설명&lt;/script&gt;");
    expect(html).not.toContain("<script>");
    expect(html).not.toContain("\n");
    expect(html).toContain("…");
    expect(html).toContain("선택하면 전체 설명을 볼 수 있습니다.");
    expect(html).not.toContain("도메인 설명 ".repeat(30));
    expect(domain.description).toBe(description);
  });

  it("짧은 설명은 생략 안내 없이 표시하고 유니코드 글자를 중간에서 자르지 않는다", () => {
    const nodes = [
      { ...node("domain", "TEC-1"), description: "간단한 설명" },
      { ...node("domain", "TEC-2"), description: "🌱".repeat(141) },
    ];
    const data = graphData(createRelationGraphOption(nodes, [], { width: 720 }));
    const short = data[0].tooltip.formatter();
    expect(short).toContain("간단한 설명");
    expect(short).not.toContain("선택하면 전체 설명");
    expect(short).not.toContain("…");
    expect(data[1].tooltip.formatter()).toContain("🌱".repeat(140) + "…");
  });

  it("유형 필터에 사용할 ECharts 카테고리를 모든 실제 노드에 지정한다", () => {
    const kinds = ["domain", "term", "expression", "rule"] as const;
    const option = createRelationGraphOption(
      kinds.map((kind) => node(kind, "1")),
      [],
      {
        width: 720,
      },
    );
    expect(graphData(option).map((item) => item.category)).toEqual(kinds);
    expect(option.series[0].categories).toEqual(kinds.map((kind) => ({ name: kind })));
  });

  it("강조된 연결선도 라벨을 고정 표시하지 않고 툴팁으로 관계를 확인한다", () => {
    const nodes = [node("term", "1"), node("rule", "1")];
    const option = createRelationGraphOption(nodes, [edge("term:1", "rule:1", "적용 규칙")], {
      width: 720,
    });
    const link = option.series[0].links![0] as NonNullable<GraphSeriesOption["links"]>[number] & {
      tooltip: { formatter: () => string };
    };
    expect(link.label?.show).toBe(false);
    expect(link.emphasis?.label?.show).toBe(false);
    expect(link.select?.label?.show).toBe(false);
    expect(link.emphasis?.lineStyle?.width).toBeGreaterThan(Number(link.lineStyle?.width));
    expect(link.tooltip.formatter()).toContain("적용 규칙");
  });

  it.each([0, 1, 2, 80, 200])(
    "동작 줄이기에서 %i개의 실제 원과 외부 라벨을 안정적인 SVG로 렌더링한다",
    (count) => {
      const nodes = Array.from({ length: count }, (_, index) =>
        node("domain", String(index), `도메인 ${index}`),
      );
      const chart = init(null, undefined, { renderer: "svg", ssr: true, width: 960, height: 640 });
      try {
        const option = createRelationGraphOption(nodes, [], { width: 960, reducedMotion: true });
        chart.setOption(option);
        const svg = chart.renderToSVGString();
        expect(svg).not.toMatch(/NaN|Infinity/);
        expect(option.animation).toBe(false);
        expect(option.series[0].layout).toBe("none");
        expect(graphData(option)).toHaveLength(count);
        const circles = chart
          .getZr()
          .storage.getDisplayList(true)
          .filter((element) => element.type === "path");
        expect(circles).toHaveLength(count);
        for (const circle of circles) {
          const bounds = circle.getBoundingRect().clone();
          bounds.applyTransform(circle.getComputedTransform()!);
          expect(bounds.width).toBeCloseTo(bounds.height, 1);
        }
        for (const item of graphData(option)) {
          expect(item.label?.fontSize).toBeGreaterThanOrEqual(11);
          expect(item.emphasis?.label?.show).toBe(true);
          expect(item.select?.label?.show).toBe(true);
        }
      } finally {
        chart.dispose();
      }
    },
  );

  it("밀집 그래프의 힘과 연결 길이를 조정하고 다크 모드에서도 라벨 대비를 유지한다", () => {
    const make = (count: number) =>
      createRelationGraphOption(
        Array.from({ length: count }, (_, index) => node("term", String(index))),
        [],
        { width: 960, dark: true },
      );
    const small = make(8);
    const large = make(200);
    expect(large.series[0]).toMatchObject({
      layout: "force",
      force: { initLayout: "none", layoutAnimation: true },
    });
    expect(large.series[0].force?.repulsion).not.toEqual(small.series[0].force?.repulsion);
    expect(large.series[0].force?.edgeLength).not.toEqual(small.series[0].force?.edgeLength);
    expect(graphData(large)[0].label?.color).toBe("#E2E8F0");
  });
});
