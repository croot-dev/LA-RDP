"use client";

import type { ECharts } from "echarts";
import { GraphChart } from "echarts/charts";
import {
  Check,
  EyeOff,
  Focus,
  LocateFixed,
  Maximize,
  Minus,
  MousePointer2,
  Plus,
  RotateCcw,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";

import { EChart } from "@/components/ardp/echarts";
import { Button } from "@/components/ui/button";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import type { RelationEdge, RelationNode } from "@/lib/api/governance-relations";
import { echarts } from "@/lib/charts/echarts";
import { cn } from "@/lib/utils";

import { createRelationGraphLayout } from "./relation-graph-layout";
import {
  createRelationGraphOption,
  MAX_RELATION_ZOOM,
  MIN_RELATION_ZOOM,
  RELATION_GRAPH_HEIGHT,
  RELATION_NODE_STYLE,
} from "./relation-graph-options";
import {
  fitGraphViewport,
  focusGraphNode,
  getGraphViewport,
  SERIES_ID,
  setGraphVisibleKinds,
  zoomGraphViewport,
} from "./relation-graph-runtime";
import { RELATION_KINDS, visibleRelations } from "./relation-selection";

echarts.use([GraphChart]);

interface RelationGraphProps {
  nodes: readonly RelationNode[];
  edges: readonly RelationEdge[];
  visibleKinds: readonly RelationNode["kind"][];
  onVisibleKindsChange: (kinds: readonly RelationNode["kind"][]) => void;
  selectedId: string | null;
  onSelect: (id: string) => void;
  onExplore: (id: string) => void;
}

function GraphControl({
  label,
  children,
  ...props
}: React.ComponentProps<typeof Button> & { label: string }) {
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <Button type="button" variant="ghost" size="icon-sm" aria-label={label} {...props}>
          {children}
        </Button>
      </TooltipTrigger>
      <TooltipContent side="top">{label}</TooltipContent>
    </Tooltip>
  );
}

/** 선택은 가벼운 state action만 사용해 force 배치와 사용자의 드래그 위치를 보존한다. */
function syncSelection(
  chart: ECharts,
  nodes: readonly RelationNode[],
  edges: readonly RelationEdge[],
  id: string | null,
) {
  if (chart.isDisposed()) return;
  const index = nodes.findIndex((node) => node.id === id);
  chart.dispatchAction({
    type: "downplay",
    seriesId: SERIES_ID,
    dataType: "edge",
    highlightKey: "selected-links",
  });
  if (index < 0) {
    chart.dispatchAction({
      type: "unselect",
      seriesId: SERIES_ID,
      dataType: "node",
      dataIndex: nodes.map((_, i) => i),
    });
    return;
  }
  chart.dispatchAction({ type: "select", seriesId: SERIES_ID, dataType: "node", dataIndex: index });
  const nodeIds = new Set(nodes.map((node) => node.id));
  const connected = edges
    .filter((edge) => nodeIds.has(edge.source) && nodeIds.has(edge.target))
    .flatMap((edge, i) => (edge.source === id || edge.target === id ? [i] : []));
  if (connected.length)
    chart.dispatchAction({
      type: "highlight",
      seriesId: SERIES_ID,
      dataType: "edge",
      dataIndex: connected,
      highlightKey: "selected-links",
      notBlur: true,
    });
}

function GraphViewport({
  nodes,
  edges,
  visibleKinds,
  onVisibleKindsChange,
  selectedId,
  onSelect,
  onExplore,
}: RelationGraphProps) {
  const viewport = useRef<HTMLDivElement>(null);
  const chart = useRef<ECharts | null>(null);
  const callbacks = useRef({ onSelect, onExplore });
  callbacks.current = { onSelect, onExplore };
  const selectedRef = useRef(selectedId);
  selectedRef.current = selectedId;
  const visibleKindsRef = useRef(visibleKinds);
  visibleKindsRef.current = visibleKinds;
  const previousVisibleKinds = useRef(visibleKinds);
  const handledSelection = useRef<string | null>(null);
  const previousSelection = useRef(selectedId);
  const pointerDown = useRef<{ x: number; y: number } | null>(null);
  const dragged = useRef(false);
  const userInteracted = useRef(false);
  const initialFit = useRef<ReturnType<typeof setTimeout> | null>(null);
  const [width, setWidth] = useState(0);
  const [dark, setDark] = useState(false);
  const [reducedMotion, setReducedMotion] = useState(false);
  const [hoveredId, setHoveredId] = useState<string | null>(null);
  const [zoom, setZoom] = useState(1);
  const [layoutVersion, setLayoutVersion] = useState(0);
  const visible = useMemo(
    () => visibleRelations(nodes, edges, visibleKinds),
    [nodes, edges, visibleKinds],
  );

  useEffect(
    () => () => {
      if (initialFit.current) clearTimeout(initialFit.current);
    },
    [],
  );

  useEffect(() => {
    const element = viewport.current;
    if (!element) return;
    const update = () => setWidth(Math.max(280, element.clientWidth));
    update();
    const observer = new ResizeObserver(update);
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    const media = window.matchMedia("(prefers-reduced-motion: reduce)");
    const updateMotion = () => setReducedMotion(media.matches);
    const updateTheme = () => setDark(document.documentElement.classList.contains("dark"));
    updateMotion();
    updateTheme();
    media.addEventListener("change", updateMotion);
    const observer = new MutationObserver(updateTheme);
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
    return () => {
      media.removeEventListener("change", updateMotion);
      observer.disconnect();
    };
  }, []);

  // Hover/선택은 옵션의 의존성이 아니다. 사용자가 움직인 노드와 뷰포트를 보존한다.
  const layout = useMemo(
    () => createRelationGraphLayout(nodes, edges, reducedMotion),
    [nodes, edges, reducedMotion],
  );
  const option = useMemo(
    () =>
      createRelationGraphOption(nodes, edges, { width: width || 840, dark, reducedMotion }, layout),
    [nodes, edges, width, dark, reducedMotion, layout],
  );
  const nodeIds = useMemo(() => new Set(nodes.map((node) => node.id)), [nodes]);
  const readZoom = useCallback(() => {
    if (chart.current && !chart.current.isDisposed())
      setZoom(getGraphViewport(chart.current)?.zoom ?? 1);
  }, []);
  const onReady = useCallback(
    (instance: ECharts) => {
      chart.current = instance;
      setGraphVisibleKinds(instance, visibleKindsRef.current);
      syncSelection(instance, nodes, edges, selectedRef.current);
      readZoom();
      if (initialFit.current) clearTimeout(initialFit.current);
      // force가 자리를 잡은 뒤 한 번만 맞춘다. 사용자가 움직였다면 현재 시점을 유지한다.
      initialFit.current = setTimeout(() => {
        if (instance.isDisposed() || userInteracted.current) return;
        fitGraphViewport(instance);
        syncSelection(instance, nodes, edges, selectedRef.current);
        readZoom();
      }, 1600);
    },
    [nodes, edges, readZoom],
  );

  useEffect(() => {
    const instance = chart.current;
    if (!instance || instance.isDisposed()) return;
    const visibilityChanged = previousVisibleKinds.current !== visibleKinds;
    if (visibilityChanged) {
      userInteracted.current = true;
      setGraphVisibleKinds(instance, visibleKinds);
      previousVisibleKinds.current = visibleKinds;
      setHoveredId(null);
      readZoom();
    }
    syncSelection(instance, nodes, edges, selectedId);
    if (
      !visibilityChanged &&
      selectedId &&
      previousSelection.current !== selectedId &&
      handledSelection.current !== selectedId
    ) {
      userInteracted.current = true;
      focusGraphNode(instance, selectedId);
      readZoom();
    }
    previousSelection.current = selectedId;
    handledSelection.current = null;
  }, [selectedId, nodes, edges, visibleKinds, readZoom]);

  const onEvents = useMemo(() => {
    const resolveNode = (params: Record<string, unknown>) => {
      if (params.dataType !== "node") return null;
      const data = params.data;
      if (!data || typeof data !== "object" || !("id" in data)) return null;
      return typeof data.id === "string" && nodeIds.has(data.id) ? data.id : null;
    };
    return {
      click: (params: Record<string, unknown>) => {
        const id = resolveNode(params);
        if (!id || dragged.current) return;
        handledSelection.current = id;
        if (chart.current) syncSelection(chart.current, nodes, edges, id);
        callbacks.current.onSelect(id);
      },
      dblclick: (params: Record<string, unknown>) => {
        const id = resolveNode(params);
        if (id && !dragged.current) callbacks.current.onExplore(id);
      },
      mouseover: (params: Record<string, unknown>) => setHoveredId(resolveNode(params)),
      mouseout: () => setHoveredId(null),
      globalout: () => setHoveredId(null),
      graphroam: readZoom,
    };
  }, [nodeIds, nodes, edges, readZoom]);

  const runChartAction = (action: (instance: ECharts) => unknown) => {
    userInteracted.current = true;
    const instance = chart.current;
    if (!instance || instance.isDisposed()) return;
    action(instance);
    syncSelection(instance, nodes, edges, selectedId);
    readZoom();
  };
  const handleKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.target !== event.currentTarget || !visible.nodes.length) return;
    const direction = ["ArrowRight", "ArrowDown"].includes(event.key)
      ? 1
      : ["ArrowLeft", "ArrowUp"].includes(event.key)
        ? -1
        : 0;
    if (direction) {
      event.preventDefault();
      const index = visible.nodes.findIndex((node) => node.id === selectedId);
      const node =
        visible.nodes[
          (Math.max(0, index) + direction + visible.nodes.length) % visible.nodes.length
        ];
      callbacks.current.onSelect(node.id);
    } else if (event.key === "Enter" && selectedId) {
      event.preventDefault();
      callbacks.current.onExplore(selectedId);
    } else if (event.key === "+" || event.key === "=") {
      event.preventDefault();
      runChartAction((instance) => zoomGraphViewport(instance, 1.25));
    } else if (event.key === "-") {
      event.preventDefault();
      runChartAction((instance) => zoomGraphViewport(instance, 0.8));
    }
  };
  const active = visible.nodes.find((node) => node.id === (hoveredId ?? selectedId));
  const activeConnections = active
    ? visible.edges.filter((edge) => edge.source === active.id || edge.target === active.id).length
    : 0;

  return (
    <div className="min-w-0">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b px-5 py-3.5">
        <div className="flex items-center gap-2 text-sm font-medium">
          <span className="size-2 rounded-full bg-cyan-500" />
          연결 맵
        </div>
        <div
          role="group"
          className="flex flex-wrap items-center gap-2 text-xs"
          aria-label="표시할 항목 유형"
        >
          {RELATION_KINDS.map((kind) => {
            const palette = RELATION_NODE_STYLE[kind];
            const enabled = visibleKinds.includes(kind);
            const count = nodes.filter((node) => node.kind === kind).length;
            return (
              <Button
                key={kind}
                type="button"
                variant="outline"
                size="sm"
                aria-label={`${palette.label} 표시`}
                aria-pressed={enabled}
                title={`${palette.label} ${count}개 · 눌러서 ${enabled ? "숨기기" : "표시하기"}`}
                className={cn(
                  "h-7 gap-1.5 rounded-full px-2.5 text-xs shadow-none",
                  !enabled && "text-muted-foreground border-dashed",
                )}
                style={
                  enabled
                    ? { borderColor: `${palette.color}60`, backgroundColor: `${palette.color}0C` }
                    : undefined
                }
                onClick={() =>
                  onVisibleKindsChange(
                    enabled
                      ? visibleKinds.filter((value) => value !== kind)
                      : [...visibleKinds, kind],
                  )
                }
              >
                <span
                  aria-hidden="true"
                  className="size-2 shrink-0 rounded-full"
                  style={{ backgroundColor: palette.color, opacity: enabled ? 1 : 0.35 }}
                />
                {palette.label}
                <span className="tabular-nums opacity-65">{count}</span>
                <Check aria-hidden="true" className={cn("size-3", !enabled && "invisible")} />
              </Button>
            );
          })}
        </div>
      </div>
      <div
        ref={viewport}
        role="region"
        tabIndex={visible.nodes.length ? 0 : undefined}
        aria-label="거버넌스 관계도. 노드를 끌어 배치하고 마우스를 올려 연결을 확인합니다. 방향키로 선택, Enter로 중심 탐색."
        onKeyDown={handleKeyDown}
        onPointerDown={(event) => {
          userInteracted.current = true;
          pointerDown.current = { x: event.clientX, y: event.clientY };
          dragged.current = false;
        }}
        onPointerMove={(event) => {
          if (
            pointerDown.current &&
            event.buttons &&
            Math.hypot(
              event.clientX - pointerDown.current.x,
              event.clientY - pointerDown.current.y,
            ) > 5
          )
            dragged.current = true;
        }}
        onPointerUp={() => {
          pointerDown.current = null;
        }}
        onPointerCancel={() => {
          pointerDown.current = null;
        }}
        onWheel={() => {
          userInteracted.current = true;
        }}
        className="focus-visible:ring-ring relative min-w-0 overflow-hidden bg-[#fafcff] outline-none focus-visible:ring-2 focus-visible:ring-inset dark:bg-[#0c192c]"
      >
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 opacity-40 dark:opacity-15"
          style={{
            backgroundImage: "radial-gradient(#a5b4cc 0.8px, transparent 0.8px)",
            backgroundSize: "24px 24px",
          }}
        />
        {width > 0 ? (
          <EChart
            key={layoutVersion}
            option={option}
            height={RELATION_GRAPH_HEIGHT}
            onEvents={onEvents}
            notMerge={false}
            onChartReady={onReady}
            lazyUpdate={false}
          />
        ) : (
          <div style={{ height: RELATION_GRAPH_HEIGHT }} />
        )}
        <div className="pointer-events-none absolute inset-x-5 top-4 flex items-center justify-between gap-3 text-xs">
          <span className="text-muted-foreground inline-flex items-center gap-1.5 rounded-full bg-white/85 px-3 py-1.5 dark:bg-slate-900/85">
            <MousePointer2 className="size-3" />
            드래그로 배치 · 스크롤로 확대
          </span>
          <span className="text-muted-foreground hidden tabular-nums sm:block">
            {visible.nodes.length} / {nodes.length}개 항목 · {visible.edges.length}개 연결
          </span>
        </div>
        <div
          className="absolute bottom-5 left-5 flex items-center gap-1 rounded-full border bg-white/95 p-1.5 shadow-sm backdrop-blur dark:bg-slate-900/95"
          aria-label="관계도 화면 조작"
        >
          <GraphControl
            label="관계도 확대"
            disabled={!visible.nodes.length || zoom >= MAX_RELATION_ZOOM}
            onClick={() => runChartAction((instance) => zoomGraphViewport(instance, 1.25))}
          >
            <Plus className="size-4" />
          </GraphControl>
          <span className="text-muted-foreground w-10 text-center text-[11px] tabular-nums">
            {Math.round(zoom * 100)}%
          </span>
          <GraphControl
            label="관계도 축소"
            disabled={!visible.nodes.length || zoom <= MIN_RELATION_ZOOM}
            onClick={() => runChartAction((instance) => zoomGraphViewport(instance, 0.8))}
          >
            <Minus className="size-4" />
          </GraphControl>
          <span className="bg-border mx-1 h-4 w-px" />
          <GraphControl
            label="전체 관계 화면에 맞추기"
            disabled={!visible.nodes.length}
            onClick={() => runChartAction(fitGraphViewport)}
          >
            <Maximize className="size-4" />
          </GraphControl>
          <GraphControl
            label="선택 항목으로 이동"
            disabled={!selectedId}
            onClick={() =>
              selectedId && runChartAction((instance) => focusGraphNode(instance, selectedId))
            }
          >
            <LocateFixed className="size-4" />
          </GraphControl>
          <GraphControl
            label="노드 배치 초기화"
            disabled={!visible.nodes.length}
            onClick={() => {
              chart.current = null;
              userInteracted.current = false;
              setLayoutVersion((value) => value + 1);
            }}
          >
            <RotateCcw className="size-4" />
          </GraphControl>
        </div>
        {!visible.nodes.length && (
          <div
            className="absolute inset-0 flex flex-col items-center justify-center gap-3 bg-[#fafcff]/90 px-6 text-center dark:bg-[#0c192c]/90"
            role="status"
          >
            <EyeOff className="text-muted-foreground size-8" />
            <p className="text-sm font-medium">표시할 항목이 없습니다</p>
            <p className="text-muted-foreground text-xs">
              위에서 표시할 유형을 켜거나 전체 유형을 표시하세요.
            </p>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => onVisibleKindsChange(RELATION_KINDS)}
            >
              전체 유형 표시
            </Button>
          </div>
        )}
      </div>
      <div className="flex min-h-14 flex-wrap items-center justify-between gap-2 border-t px-5 py-3">
        <div className="min-w-0 text-xs" aria-live="polite">
          {active ? (
            <span className="flex min-w-0 items-center gap-2">
              <span
                className="size-2 shrink-0 rounded-full"
                style={{ backgroundColor: RELATION_NODE_STYLE[active.kind].color }}
              />
              <span className="max-w-60 truncate font-medium">{active.label}</span>
              <span className="text-muted-foreground shrink-0">연결 {activeConnections}개</span>
            </span>
          ) : (
            <span className="text-muted-foreground">
              노드에 마우스를 올려 연결된 항목을 확인하세요.
            </span>
          )}
        </div>
        <div className="flex items-center gap-2">
          {visibleKinds.length !== RELATION_KINDS.length && visible.nodes.length > 0 && (
            <Button
              type="button"
              size="xs"
              variant="ghost"
              onClick={() => onVisibleKindsChange(RELATION_KINDS)}
            >
              전체 유형 표시
            </Button>
          )}
          {selectedId && (
            <Button size="xs" variant="ghost" onClick={() => onExplore(selectedId)}>
              <Focus className="size-3.5" />
              선택 항목 중심으로 탐색
            </Button>
          )}
        </div>
      </div>
    </div>
  );
}

export function RelationGraph(props: RelationGraphProps) {
  const graphKey = useMemo(
    () =>
      JSON.stringify([
        props.nodes.map((node) => node.id),
        props.edges.map((edge) => [edge.id, edge.source, edge.target]),
      ]),
    [props.nodes, props.edges],
  );
  return <GraphViewport key={graphKey} {...props} />;
}
