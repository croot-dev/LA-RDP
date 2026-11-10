"use client";

import { Component, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import ForceGraph3D, { type ForceGraphMethods } from "react-force-graph-3d";

import { Button } from "@/components/ui/button";
import { useGraphPreferences } from "@/hooks/use-graph-preferences";
import { RelationGraph, type RelationGraphProps } from "./relation-graph";
import { RELATION_GRAPH_HEIGHT, RELATION_NODE_STYLE } from "./relation-graph-options";
import { RELATION_KINDS, visibleRelations } from "./relation-selection";

type SpatialNode = {
  id: string;
  label: string;
  kind: RelationGraphProps["nodes"][number]["kind"];
  x?: number;
  y?: number;
  z?: number;
};
type SpatialLink = { sourceId: string; targetId: string; label: string };

// 라이브러리가 툴팁 문자열을 HTML 로 해석하기 때문에 이스케이프 필요.
function escapeLabel(value: string) {
  return value.replace(
    /[&<>"']/g,
    (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char]!,
  );
}

class GraphBoundary extends Component<
  { children: ReactNode; fallback: ReactNode },
  { failed: boolean }
> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    return this.state.failed ? this.props.fallback : this.props.children;
  }
}

function SpatialGraph({
  nodes,
  edges,
  visibleKinds,
  onVisibleKindsChange,
  selectedId,
  onSelect,
  onExplore,
  highlightId,
  onClearHighlight,
}: RelationGraphProps) {
  const container = useRef<HTMLDivElement>(null);
  const graph = useRef<ForceGraphMethods<SpatialNode, SpatialLink> | undefined>(undefined);
  const [width, setWidth] = useState(0);
  const viewportReady = width > 0;
  const [hovered, setHovered] = useState<string | null>(null);
  const { dark, reducedMotion } = useGraphPreferences();
  const visible = useMemo(
    () => visibleRelations(nodes, edges, visibleKinds),
    [nodes, edges, visibleKinds],
  );
  // force 시뮬레이션이 객체를 직접 변경하므로 쿼리 캐시의 nodes·edges 전달 불가.
  const data = useMemo(
    () => ({
      nodes: visible.nodes.map(({ id, label, kind }) => ({ id, label, kind }) as SpatialNode),
      links: visible.edges.map((edge) => ({
        source: edge.source,
        target: edge.target,
        sourceId: edge.source,
        targetId: edge.target,
        label: edge.label,
      })),
    }),
    [visible],
  );
  const activeId = hovered ?? highlightId ?? null;
  const nodeKinds = useMemo(
    () => new Map(visible.nodes.map((node) => [node.id, node.kind])),
    [visible.nodes],
  );
  const neighbors = useMemo(() => {
    const ids = new Set([activeId]);
    for (const edge of visible.edges) {
      if (edge.source === activeId) ids.add(edge.target);
      if (edge.target === activeId) ids.add(edge.source);
    }
    return ids;
  }, [visible.edges, activeId]);
  const selected = visible.nodes.find((node) => node.id === selectedId);
  const active = visible.nodes.find((node) => node.id === activeId);
  const duration = reducedMotion ? 0 : 450;
  const fitted = useRef(false);
  useEffect(() => {
    fitted.current = false;
  }, [data]);
  useEffect(() => {
    if (!viewportReady || !graph.current) return;
    // 짧은 연결 거리와 약한 반발력으로 연결된 노드를 가깝게 배치.
    graph.current.d3Force("link")?.distance(22);
    graph.current.d3Force("charge")?.strength(-12);
    graph.current.d3ReheatSimulation();
  }, [viewportReady, data]);
  useEffect(() => {
    const element = container.current;
    if (!element) return;
    const observer = new ResizeObserver(([entry]) => setWidth(Math.floor(entry.contentRect.width)));
    observer.observe(element);
    return () => observer.disconnect();
  }, []);
  const fit = () => graph.current?.zoomToFit(duration, 60);
  const focusSelected = () => {
    const node = data.nodes.find((item) => item.id === selectedId);
    if (!node || node.x === undefined || node.y === undefined || node.z === undefined) return;
    const target = { x: node.x, y: node.y, z: node.z };
    graph.current?.cameraPosition({ ...target, z: target.z + 140 }, target, duration);
  };
  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-2 border-b px-4 py-3">
        <span className="text-sm font-medium">3D 연결 맵</span>
        <div role="group" aria-label="표시할 항목 유형" className="flex flex-wrap gap-2">
          {RELATION_KINDS.map((kind) => (
            <button
              key={kind}
              type="button"
              aria-pressed={visibleKinds.includes(kind)}
              className="flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs aria-[pressed=false]:opacity-40"
              onClick={() =>
                onVisibleKindsChange(
                  visibleKinds.includes(kind)
                    ? visibleKinds.filter((value) => value !== kind)
                    : [...visibleKinds, kind],
                )
              }
            >
              <span
                className="size-2 rounded-full"
                style={{ background: RELATION_NODE_STYLE[kind].color }}
              />
              {RELATION_NODE_STYLE[kind].label} {nodes.filter((node) => node.kind === kind).length}
            </button>
          ))}
        </div>
      </div>
      <div
        ref={container}
        className="relative overflow-hidden"
        style={{ height: RELATION_GRAPH_HEIGHT }}
        role="region"
        aria-label="3D 관계 그래프. 좌우 방향키로 항목 선택, Enter로 관계 탐색"
        tabIndex={0}
        onKeyDown={(event) => {
          if (event.target !== event.currentTarget) return;
          if (event.key === "Escape") {
            setHovered(null);
            onClearHighlight?.();
          }
          if (event.key === "Enter" && selected) {
            event.preventDefault();
            onExplore(selected.id);
          }
          if (["ArrowLeft", "ArrowRight"].includes(event.key) && visible.nodes.length) {
            event.preventDefault();
            const index = visible.nodes.findIndex((node) => node.id === selectedId);
            const next =
              (index + (event.key === "ArrowRight" ? 1 : -1) + visible.nodes.length) %
              visible.nodes.length;
            onSelect(visible.nodes[next]!.id);
          }
        }}
      >
        {width > 0 && (
          <ForceGraph3D<SpatialNode, SpatialLink>
            ref={graph}
            graphData={data}
            width={width}
            height={RELATION_GRAPH_HEIGHT}
            backgroundColor={dark ? "#0b1120" : "#f8fafc"}
            showNavInfo={false}
            controlType="orbit"
            nodeLabel={(node) => escapeLabel(node.label)}
            nodeOpacity={1}
            nodeVal={(node) => (node.id === activeId ? 5 : 2)}
            nodeColor={(node) =>
              !activeId || neighbors.has(node.id)
                ? RELATION_NODE_STYLE[node.kind].color
                : dark
                  ? "#334155"
                  : "#cbd5e1"
            }
            linkLabel={(link) => escapeLabel(link.label)}
            linkOpacity={0.65}
            linkColor={(link) =>
              !activeId
                ? RELATION_NODE_STYLE[nodeKinds.get(link.sourceId)!].color
                : link.sourceId === activeId || link.targetId === activeId
                  ? "#06b6d4"
                  : dark
                    ? "#475569"
                    : "#cbd5e1"
            }
            linkWidth={(link) =>
              link.sourceId === activeId || link.targetId === activeId ? 1.2 : 0.35
            }
            linkDirectionalArrowLength={3}
            linkDirectionalArrowRelPos={0.85}
            onNodeClick={(node) => onSelect(node.id)}
            onBackgroundClick={() => {
              setHovered(null);
              onClearHighlight?.();
            }}
            onNodeHover={(node) => setHovered(node?.id ?? null)}
            warmupTicks={reducedMotion ? 100 : 30}
            cooldownTicks={reducedMotion ? 0 : 100}
            onEngineStop={() => {
              if (!fitted.current) {
                fitted.current = true;
                graph.current?.zoomToFit(0, 60);
              }
            }}
          />
        )}
        <p className="bg-background/85 text-muted-foreground pointer-events-none absolute left-4 top-3 rounded px-2 py-1 text-xs">
          드래그로 회전 · 휠로 확대 · 빈 공간 클릭 / Esc로 강조 해제
        </p>
        <div className="absolute bottom-4 right-4 flex gap-2">
          <Button size="sm" variant="secondary" onClick={fit}>
            전체 보기
          </Button>
          <Button size="sm" variant="secondary" onClick={focusSelected} disabled={!selected}>
            선택 항목 확대
          </Button>
        </div>
        {!visible.nodes.length && (
          <div className="bg-background/90 absolute inset-0 flex flex-col items-center justify-center gap-3">
            <p className="text-sm">표시할 항목 유형을 선택해 주세요.</p>
            <Button variant="outline" onClick={() => onVisibleKindsChange(RELATION_KINDS)}>
              모든 유형 표시
            </Button>
          </div>
        )}
      </div>
    </div>
  );
}

export default function RelationGraph3D(props: RelationGraphProps) {
  return (
    <GraphBoundary
      fallback={
        <>
          <p role="status" className="text-muted-foreground border-b p-3 text-sm">
            3D 렌더링을 사용할 수 없어 2D로 표시합니다.
          </p>
          <RelationGraph {...props} />
        </>
      }
    >
      <SpatialGraph {...props} />
    </GraphBoundary>
  );
}
