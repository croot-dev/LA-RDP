"use client";

import type { ECharts } from "echarts";
import { GraphChart } from "echarts/charts";
import { CanvasRenderer } from "echarts/renderers";
import { useCallback, useEffect, useMemo, useRef, useState, type RefObject } from "react";
import { EChart } from "@/components/ardp/echarts";
import {
  GRAPH_SURFACE_CLASS,
  GraphBackdrop,
  GraphZoomControls,
} from "@/components/ardp/graph-controls";
import { Button } from "@/components/ui/button";
import { useGraphPreferences } from "@/hooks/use-graph-preferences";
import { echarts } from "@/lib/charts/echarts";
import {
  enableGraphCanvasWheelZoom,
  getGraphViewport,
  GRAPH_ZOOM_STEP,
  pinGraphNode,
  setGraphVisibleKinds,
  zoomGraphViewport,
} from "@/lib/charts/graph-runtime";
import type { AnalysisGraph } from "../data/types";
import { expansionPositions } from "./expansion";
import { GraphLegend } from "./graph-legend";
import { graphOption } from "./options";
import { RelationGroupCircles } from "./relation-group-circles";
import {
  isRelationGroupNode,
  relationGroupNodeId,
  visibleRelationGroups,
} from "./relation-group-layout";
import { highlightMeaningSelection } from "./selection";
import { detailLevel, semanticCategories } from "./semantic-visibility";
import { useEdgeLabels } from "./use-edge-labels";
import {
  fitSemanticGraph,
  rememberGraphView,
  restoreSemanticGraph,
  type GraphViewState,
} from "./viewport";

echarts.use([GraphChart, CanvasRenderer]);

/** 기억하는 화면 위치 개수 상한. 넘으면 가장 오래된 것부터 삭제. */
const VIEW_CACHE_LIMIT = 20;
function cacheView(cache: Map<string, GraphViewState>, key: string, view: GraphViewState) {
  cache.set(key, view);
  if (cache.size > VIEW_CACHE_LIMIT) cache.delete(cache.keys().next().value!);
}

interface Props {
  graph: AnalysisGraph;
  focusedId: string | null;
  hiddenTypes: string[];
  onToggleType: (type: string) => void;
  onNode: (id: string) => void;
  onEdge: (id: string) => void;
  selectedItem: string | null;
  selectedEdge: string | null;
  onShowAll: () => void;
  captureView: RefObject<(() => void) | null>;
}

function GraphViewport(
  props: Props & {
    viewCache: Map<string, GraphViewState>;
    scopeCache: Map<string, GraphViewState>;
  },
) {
  const { graph, focusedId, hiddenTypes, selectedItem, selectedEdge } = props;
  const host = useRef<HTMLDivElement>(null),
    chart = useRef<ECharts | null>(null);
  const latest = useRef(props);
  latest.current = props;
  const drag = useRef<{ x: number; y: number; moved: boolean } | null>(null);
  const draggedId = useRef<string | null>(null),
    pinned = useRef(new Set<string>());
  const interacted = useRef(false),
    baseZoom = useRef<number | null>(null),
    expandedRef = useRef(false);
  const [size, setSize] = useState({ width: 0, height: 0 });
  const { dark, reducedMotion } = useGraphPreferences();
  const [zoom, setZoom] = useState(1),
    [expanded, setExpanded] = useState(false);
  const openedRef = useRef(new Set<string>());
  const [openedGroups, setOpenedGroups] = useState<ReadonlySet<string>>(openedRef.current);
  const [instance, setInstance] = useState<ECharts | null>(null);
  useEffect(() => {
    const element = host.current;
    if (!element) return;
    const resize = () => setSize({ width: element.clientWidth, height: element.clientHeight });
    const observer = new ResizeObserver(resize);
    observer.observe(element);
    resize();
    return () => observer.disconnect();
  }, []);

  const payload = JSON.stringify(graph);
  const renderedGraph = useMemo(() => JSON.parse(payload) as AnalysisGraph, [payload]);
  const groups = useMemo(
    () => visibleRelationGroups(renderedGraph.relationGroups ?? []),
    [renderedGraph],
  );
  const expandedGroups = useMemo(
    () => groups.filter((group) => expanded || openedGroups.has(group.id)),
    [groups, expanded, openedGroups],
  );
  const topology = [
    renderedGraph.scope ?? "semantic",
    focusedId,
    ...renderedGraph.nodes.map((node) => node.id),
    ...groups.map((group) => [relationGroupNodeId(group.id), ...group.nodeIds].join(",")),
    ...renderedGraph.edges.map((edge) => edge.id),
    ...hiddenTypes,
  ].join("|");
  const scopeKey = [
    graph.scope ?? "semantic",
    focusedId,
    graph.exploration?.mode,
    graph.exploration?.type,
    graph.exploration?.query,
    ...hiddenTypes,
  ].join("|");
  const savedView = useMemo(() => {
    const exact = props.viewCache.get(topology);
    if (exact) return exact;
    const previous = props.scopeCache.get(scopeKey);
    const ids = new Set([
      ...renderedGraph.nodes.map((node) => node.id),
      ...groups.map((group) => relationGroupNodeId(group.id)),
    ]);
    return previous &&
      previous.positions.size > 1 &&
      [...previous.positions.keys()].every((id) => isRelationGroupNode(id) || ids.has(id))
      ? previous
      : undefined;
  }, [props.viewCache, props.scopeCache, topology, scopeKey, renderedGraph, groups]);
  const remember = useCallback(() => {
    if (!chart.current || chart.current.isDisposed() || !baseZoom.current) return;
    const snapshot = rememberGraphView(
      chart.current,
      baseZoom.current,
      expandedRef.current,
      openedRef.current,
    );
    if (snapshot) {
      cacheView(props.viewCache, topology, snapshot);
      cacheView(props.scopeCache, scopeKey, snapshot);
    }
  }, [props.viewCache, props.scopeCache, topology, scopeKey]);
  useEffect(() => {
    props.captureView.current = remember;
    return () => {
      props.captureView.current = null;
    };
  }, [props.captureView, remember]);
  const option = useMemo(
    () =>
      graphOption(
        renderedGraph,
        focusedId,
        dark,
        reducedMotion,
        new Set([...pinned.current, ...(savedView?.positions.keys() ?? [])]),
        expansionPositions(renderedGraph, focusedId, savedView),
      ),
    [renderedGraph, focusedId, dark, reducedMotion, savedView],
  );
  const applyVisibility = useCallback((detail: boolean) => {
    expandedRef.current = detail;
    setExpanded(detail);
    const current = latest.current;
    if (chart.current)
      setGraphVisibleKinds(
        chart.current,
        semanticCategories(current.graph, current.hiddenTypes, detail, openedRef.current),
      );
  }, []);
  const openGroups = useCallback(
    (ids: string[]) => {
      if (ids.every((id) => openedRef.current.has(id))) return;
      openedRef.current = new Set([...openedRef.current, ...ids]);
      setOpenedGroups(openedRef.current);
      applyVisibility(expandedRef.current);
    },
    [applyVisibility],
  );
  const readZoom = useCallback(() => {
    if (!chart.current) return;
    const value = getGraphViewport(chart.current)?.zoom ?? 1;
    setZoom(value);
    if (
      baseZoom.current &&
      visibleRelationGroups(latest.current.graph.relationGroups ?? []).length
    ) {
      const detail = detailLevel(value / baseZoom.current, expandedRef.current);
      if (detail !== expandedRef.current) applyVisibility(detail);
    }
  }, [applyVisibility]);
  const fit = useCallback(
    (instance: ECharts) => {
      baseZoom.current = null;
      applyVisibility(false);
      fitSemanticGraph(instance, latest.current.focusedId ?? undefined);
      baseZoom.current = getGraphViewport(instance)?.zoom ?? 1;
      readZoom();
    },
    [applyVisibility, readZoom],
  );
  const ready = useCallback((instance: ECharts) => {
    chart.current = instance;
    enableGraphCanvasWheelZoom(instance);
    baseZoom.current = null;
    expandedRef.current = false;
    setExpanded(false);
    setInstance(instance);
    setGraphVisibleKinds(
      instance,
      semanticCategories(latest.current.graph, latest.current.hiddenTypes, false),
    );
  }, []);
  useEffect(() => {
    applyVisibility(expandedRef.current);
  }, [hiddenTypes, applyVisibility]);
  useEffect(() => {
    if (!instance || instance.isDisposed()) return;
    interacted.current = Boolean(savedView);
    const frame = requestAnimationFrame(() => {
      if (instance.isDisposed()) return;
      if (savedView) {
        baseZoom.current = null;
        openedRef.current = new Set(savedView.openedGroups);
        setOpenedGroups(openedRef.current);
        applyVisibility(savedView.expanded);
        baseZoom.current = restoreSemanticGraph(instance, savedView);
        readZoom();
      } else fit(instance);
      remember();
    });
    const timer = setTimeout(() => {
      if (!instance.isDisposed() && !interacted.current) {
        fit(instance);
        remember();
      }
    }, 1000);
    return () => {
      cancelAnimationFrame(frame);
      clearTimeout(timer);
    };
  }, [instance, topology, fit, savedView, applyVisibility, readZoom, remember]);
  useEffect(() => {
    if (!instance || instance.isDisposed()) return;
    const frame = requestAnimationFrame(() => {
      if (instance.isDisposed()) return;
      if (selectedItem || selectedEdge) {
        interacted.current = true;
        openGroups(
          groups
            .filter(
              (group) =>
                group.nodeIds.includes(selectedItem ?? "") ||
                group.edgeIds.includes(selectedEdge ?? ""),
            )
            .map((group) => group.id),
        );
      }
      highlightMeaningSelection(instance, selectedItem, selectedEdge);
      remember();
    });
    return () => cancelAnimationFrame(frame);
  }, [instance, renderedGraph, selectedItem, selectedEdge, groups, openGroups, remember]);

  useEdgeLabels(instance, baseZoom);

  const selectGroup = useCallback(
    (id: string) => {
      interacted.current = true;
      openGroups([id]);
      remember();
    },
    [openGroups, remember],
  );
  const events = useMemo(
    () => ({
      mousedown: (params: Record<string, unknown>) => {
        const data = params.data as { id?: unknown } | undefined;
        draggedId.current =
          params.dataType === "node" && typeof data?.id === "string" ? data.id : null;
      },
      click: (params: Record<string, unknown>) => {
        if (drag.current?.moved) return;
        const data = params.data as { id?: unknown } | undefined;
        if (typeof data?.id !== "string") return;
        remember();
        const group = latest.current.graph.relationGroups?.find(
          (group) =>
            relationGroupNodeId(group.id) === data.id || `aggregate:${group.id}` === data.id,
        );
        if (group) selectGroup(group.id);
        else if (params.dataType === "node") latest.current.onNode(data.id);
        else if (params.dataType === "edge") latest.current.onEdge(data.id);
      },
      graphroam: () => {
        readZoom();
        remember();
      },
    }),
    [readZoom, selectGroup, remember],
  );
  const action = (fn: (chart: ECharts) => unknown) => {
    interacted.current = true;
    if (chart.current) {
      fn(chart.current);
      readZoom();
      remember();
    }
  };
  const hasNodes = graph.nodes.length > 0;
  return (
    <div
      ref={host}
      className={`${GRAPH_SURFACE_CLASS} h-full min-h-0`}
      role="region"
      aria-label={graph.scope === "documents" ? "문서 관계 그래프" : "의미 분석 그래프"}
      tabIndex={0}
      onKeyDown={(event) => {
        if (event.target !== event.currentTarget) return;
        if (event.key === "+" || event.key === "=")
          action((c) => zoomGraphViewport(c, GRAPH_ZOOM_STEP));
        if (event.key === "-") action((c) => zoomGraphViewport(c, 1 / GRAPH_ZOOM_STEP));
      }}
      onPointerDown={(event) => {
        interacted.current = true;
        drag.current = { x: event.clientX, y: event.clientY, moved: false };
      }}
      onPointerUp={() => {
        const id = draggedId.current;
        if (!id || !drag.current?.moved) return;
        pinned.current.add(id);
        setTimeout(() => {
          if (chart.current && !chart.current.isDisposed()) {
            pinGraphNode(chart.current, id);
            remember();
          }
        }, 0);
      }}
      onPointerMove={(event) => {
        if (
          event.buttons &&
          drag.current &&
          Math.hypot(event.clientX - drag.current.x, event.clientY - drag.current.y) > 5
        )
          drag.current.moved = true;
      }}
      onWheel={() => {
        interacted.current = true;
      }}
    >
      <GraphBackdrop />
      {expandedGroups.length > 0 && (
        <RelationGroupCircles chart={instance} groups={expandedGroups} />
      )}
      {size.width > 0 && size.height > 0 && (
        // 비동기 노드 추가 시 fixed anchor의 NaN 좌표를 방지한다. 확대·범례 변경은 재생성하지 않는다.
        <EChart
          key={topology}
          renderer="canvas"
          option={option}
          height={size.height}
          onChartReady={ready}
          onEvents={events}
          notMerge={false}
          lazyUpdate={false}
        />
      )}
      {(!hasNodes || (graph.exploration?.total === 0 && !graph.exploration.itemId)) && (
        <div className="pointer-events-none absolute inset-0 grid place-items-center p-6 text-center text-sm">
          <div className="bg-background/90 space-y-2 rounded-lg p-4">
            <p className="text-muted-foreground">
              {!hasNodes
                ? graph.scope === "documents"
                  ? "표시할 문서가 없습니다."
                  : "대상 문서를 선택해 주세요."
                : graph.exploration?.query
                  ? "검색 결과가 없습니다."
                  : graph.exploration?.documentTotal
                    ? "표시할 의미 항목 간 관계가 없습니다."
                    : "의미 항목이 없습니다."}
            </p>
            {Boolean(graph.exploration?.documentTotal) && (
              <Button
                className="pointer-events-auto"
                size="xs"
                variant="outline"
                onClick={props.onShowAll}
              >
                의미 항목 보기
              </Button>
            )}
          </div>
        </div>
      )}
      <GraphZoomControls
        subject="분석 그래프"
        zoom={zoom}
        disabled={!hasNodes}
        onZoom={(factor) => action((c) => zoomGraphViewport(c, factor))}
        onFit={() => action(fit)}
      />
      <GraphLegend
        groups={graph.itemGroups ?? []}
        hiddenTypes={hiddenTypes}
        onToggleType={(type) => {
          interacted.current = true;
          latest.current.onToggleType(type);
        }}
      />
    </div>
  );
}

export function SemanticGraph(props: Props) {
  const cache = useRef(new Map<string, GraphViewState>());
  const scopes = useRef(new Map<string, GraphViewState>());
  return (
    <GraphViewport
      key={props.focusedId ?? "overview"}
      {...props}
      viewCache={cache.current}
      scopeCache={scopes.current}
    />
  );
}
