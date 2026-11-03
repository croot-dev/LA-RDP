"use client";

import { useQueryClient } from "@tanstack/react-query";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useReducer, useState } from "react";
import { invalidateAnalysis } from "../data/queries";
import { isMeaning, itemIdOf, itemNodeId } from "../data/types";
import { useAnalysisGraph } from "../graph/use-analysis-graph";
import { useAnalysisData } from "../use-analysis-data";
import {
  explorationReducer,
  initialExploration,
  type ExplorationAction,
} from "./semantic-exploration";

export type AnalysisMode = "semantic" | "lineage";

export function useAnalysisController(jobId: number, revision: string, narrow: boolean) {
  const router = useRouter(),
    pathname = usePathname(),
    params = useSearchParams();
  const client = useQueryClient();
  const update = useCallback(
    (patch: Record<string, string | null>) => {
      const next = new URLSearchParams(params.toString());
      for (const [key, value] of Object.entries(patch)) {
        if (value) next.set(key, value);
        else next.delete(key);
      }
      router.replace(`${pathname}?${next}`, { scroll: false });
    },
    [params, pathname, router],
  );
  const docId = params.get("doc"),
    runId = params.get("run");
  const mode: AnalysisMode =
    params.get("view") === "lineage" || (!params.has("view") && runId) ? "lineage" : "semantic";
  const [lineageVisited, setLineageVisited] = useState(mode === "lineage");
  const [state, dispatch] = useReducer(explorationReducer, docId, initialExploration);
  const exploration = state.documentId === docId ? state : initialExploration(docId);
  const { browse, focus } = exploration;
  const selectedItem =
    exploration.selected?.kind === "item" ? itemNodeId(exploration.selected.id) : null;
  const selectedEdge = exploration.selected?.kind === "edge" ? exploration.selected.id : null;
  const hiddenTypes = (focus ?? browse).hiddenTypes;
  const [listOpen, setListOpen] = useState(true),
    [inspectorOpen, setInspectorOpen] = useState(true);
  const [overlayListOpen, setOverlayListOpen] = useState(false);
  const analysis = useAnalysisData(jobId, docId, revision);
  const model = useAnalysisGraph({
    jobId,
    data: analysis.data,
    selectedId: docId,
    enabled: mode === "semantic",
    listPage: exploration.listPage,
    request: {
      ...browse,
      selectedItemId: focus?.id,
      depth: focus?.depth,
      hiddenTypes,
      limit: (focus ?? browse).visibleCount,
    },
  });
  const { index, selected, graph } = model;
  const explore = (action: ExplorationAction, openInspector = true) => {
    dispatch({ documentId: docId, action });
    setOverlayListOpen(false);
    if (openInspector) setInspectorOpen(true);
  };
  const selectDocument = (id: string | null) => {
    update({ view: mode, doc: id, domain: null, run: null });
    dispatch({ documentId: id, action: { type: "reset" } });
    setOverlayListOpen(false);
    if (id) setInspectorOpen(true);
  };
  const hasItem = (id: string) =>
    Boolean(model.items.data?.items.some((item) => item.id === id && isMeaning(item)));
  const selectItem = (id: string) => {
    if (hasItem(id)) explore({ type: "inspect", value: { kind: "item", id } });
  };
  const focusItem = (id: string) => {
    if (hasItem(id)) explore({ type: "focus", id });
  };
  const selectNode = (id: string) => {
    if (index.has(id)) explore({ type: "inspect", value: { kind: "document", id } });
    else if (graph.nodes.some((node) => node.id === id && node.kind === "item"))
      selectItem(itemIdOf(id));
  };
  const selectEdge = (id: string) => {
    const edge = graph.edges.find((edge) => edge.id === id);
    if (edge?.kind === "contains") selectNode(edge.target);
    else if (edge?.kind === "meaning") explore({ type: "inspect", value: { kind: "edge", id } });
  };
  const changeMode = (value: AnalysisMode) => {
    setLineageVisited((visited) => visited || mode === "lineage");
    setOverlayListOpen(false);
    update({ view: value });
  };
  const refresh = () => void invalidateAnalysis(client, jobId);
  return {
    route: {
      mode,
      docId,
      runId,
      search: params.get("q") ?? "",
      page: Math.max(1, Number(params.get("page")) || 1),
    },
    selection: {
      selectedItem,
      selectedEdge,
      hiddenTypes,
      meaningSearch: browse.query,
      lineageMounted: mode === "lineage" || lineageVisited,
    },
    panels: {
      listOpen,
      inspectorOpen,
      overlayListOpen,
      openList: () => (narrow ? setOverlayListOpen(true) : setListOpen(true)),
      collapseList: () => (narrow ? setOverlayListOpen(false) : setListOpen(false)),
      openInspector: () => setInspectorOpen(true),
      collapseInspector: () => {
        setInspectorOpen(false);
        setOverlayListOpen(false);
      },
    },
    analysis: {
      ...analysis,
      ...model,
      missingDocument: Boolean(docId && !selected && analysis.query.isSuccess),
      warnings: analysis.data.warnings,
    },
    actions: {
      selectDocument,
      selectEdge,
      selectNode,
      selectItem,
      focusItem,
      closeDetail: () => explore({ type: "close-detail" }),
      changeMode,
      refresh,
      showAllItems: () => explore({ type: "reset" }),
      backToMeanings: () => explore({ type: "back" }),
      toggleType: (type: string) => explore({ type: "toggle", value: type }, false),
      changeMeaningSearch: (value: string) => explore({ type: "search", value }),
      changeListPage: (page: number) => explore({ type: "list-page", page }, false),
      expandMeanings: () => explore({ type: "expand" }, false),
      changeRelationDepth: (value: number) => explore({ type: "depth", value }, false),
      changeSearch: (q: string) => update({ q, page: null }),
      changePage: (page: number) => update({ page: page > 1 ? String(page) : null }),
      selectRun: (id: string) => update({ doc: selected?.id ?? null, run: id }),
      retry: () => void analysis.query.refetch(),
      retryItems: () => void model.items.refetch(),
    },
  };
}
