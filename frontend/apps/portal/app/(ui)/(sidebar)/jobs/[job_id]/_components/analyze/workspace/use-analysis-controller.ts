"use client";

import { useQueryClient } from "@tanstack/react-query";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useMemo, useReducer, useState } from "react";
import { documentAnalysisAvailability } from "../data/document-availability";
import { documentRelationGraph } from "../data/document-relations";
import { invalidateAnalysis } from "../data/queries";
import { isMeaning, itemIdOf, itemNodeId } from "../data/types";
import { useAnalysisGraph } from "../graph/use-analysis-graph";
import { toDocumentView } from "../lineage/model";
import { useAnalysisData } from "../use-analysis-data";
import {
  explorationReducer,
  initialExploration,
  type ExplorationAction,
} from "./semantic-exploration";

export type AnalysisMode = "relation" | "semantic" | "lineage";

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
  const analysis = useAnalysisData(jobId, revision);
  // 대상 문서 목록과 동일하게 조회 가능한 문서를 먼저 선택한다.
  const firstDocument =
    analysis.data.documents.find((document) => documentAnalysisAvailability(document).available) ??
    analysis.data.documents[0];
  const docId = params.get("doc") || (!analysis.hasRelations ? (firstDocument?.id ?? null) : null),
    runId = params.get("run");
  const view = params.get("view");
  const mode: AnalysisMode =
    docId && (view === "lineage" || (!view && runId))
      ? "lineage"
      : view === "semantic"
        ? "semantic"
        : analysis.hasRelations
          ? "relation"
          : "semantic";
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
  const [relationSelection, setRelationSelection] = useState<{
    documentId: string | null;
    id: string;
  } | null>(null);
  const relationId = relationSelection?.documentId === docId ? relationSelection.id : null;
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
  const { index, selected } = model;
  const overview = !selected && analysis.hasRelations;
  const showRelations = overview || mode === "relation";
  const relationScope = useMemo(
    () =>
      selected || relationId
        ? documentRelationGraph(analysis.data.documents, analysis.relations.data?.relations ?? [], {
            documentId: selected?.id,
            relationId,
          })
        : analysis.overview,
    [analysis.data.documents, analysis.relations.data, analysis.overview, selected, relationId],
  );
  const graph = showRelations ? relationScope.graph : model.graph;
  const selectedRelation = showRelations
    ? (relationScope.relations.find((relation) => relation.id === relationId) ?? null)
    : null;
  const lineage = useMemo(
    () => (selected && mode === "lineage" ? toDocumentView(selected.lineage) : null),
    [selected, mode],
  );
  const selectedRun = lineage?.runs.find((run) => run.runId === runId) ?? lineage?.runs[0] ?? null;
  const inspectorAvailable = !overview || Boolean(selectedRelation);
  const explore = (action: ExplorationAction, openInspector = true) => {
    dispatch({ documentId: docId, action });
    setOverlayListOpen(false);
    if (openInspector) setInspectorOpen(true);
  };
  const selectDocument = (id: string | null) => {
    // Lineage 는 문서를 바꿔도 유지한다. 선택 해제 시에는 대상 문서가 없어 기본 보기로 복귀.
    const keepLineage = mode === "lineage" && id !== null;
    update({
      view: keepLineage ? "lineage" : analysis.hasRelations ? "relation" : "semantic",
      doc: id,
      domain: null,
      run: null,
    });
    dispatch({ documentId: id, action: { type: "reset" } });
    setRelationSelection(null);
    setOverlayListOpen(false);
    if (id) setInspectorOpen(true);
  };
  const hasItem = (id: string) =>
    Boolean(model.items.data?.items.some((item) => item.id === id && isMeaning(item)));
  const selectItem = (id: string) => {
    if (hasItem(id)) {
      if (mode !== "semantic") update({ view: "semantic" });
      explore({ type: "inspect", value: { kind: "item", id } });
    }
  };
  const focusItem = (id: string) => {
    if (hasItem(id)) {
      if (mode !== "semantic") update({ view: "semantic" });
      explore({ type: "focus", id });
    }
  };
  const selectNode = (id: string) => {
    if (index.has(id)) {
      if (showRelations) selectDocument(id);
      else explore({ type: "inspect", value: { kind: "document", id } });
    } else if (graph.nodes.some((node) => node.id === id && node.kind === "item"))
      selectItem(itemIdOf(id));
  };
  const selectEdge = (id: string) => {
    if (showRelations && relationScope.relations.some((relation) => relation.id === id)) {
      setRelationSelection({ documentId: docId, id });
      setOverlayListOpen(false);
      setInspectorOpen(true);
      return;
    }
    const edge = graph.edges.find((edge) => edge.id === id);
    if (edge?.kind === "contains") selectNode(edge.target);
    else if (edge?.kind === "meaning") explore({ type: "inspect", value: { kind: "edge", id } });
  };
  const changeMode = (value: AnalysisMode) => {
    setOverlayListOpen(false);
    update({ view: value, doc: docId });
  };
  const refresh = () => void invalidateAnalysis(client, jobId);
  return {
    route: {
      mode: overview ? ("relation" as const) : mode,
      docId,
      runId,
      search: params.get("q") ?? "",
      page: Math.max(1, Number(params.get("page")) || 1),
    },
    selection: {
      selectedItem: showRelations ? null : selectedItem,
      selectedEdge: showRelations ? (selectedRelation?.id ?? null) : selectedEdge,
      hiddenTypes: showRelations ? [] : hiddenTypes,
      meaningSearch: browse.query,
    },
    panels: {
      listOpen,
      inspectorOpen: inspectorAvailable && inspectorOpen,
      inspectorAvailable,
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
      graph,
      isOverview: overview,
      showRelations,
      documentRelations: relationScope.relations,
      selectedRelation,
      lineage,
      selectedRun,
      missingDocument: Boolean(docId && !selected && analysis.query.isSuccess),
      warnings: analysis.data.warnings,
    },
    actions: {
      selectDocument,
      selectEdge,
      selectNode,
      selectItem,
      focusItem,
      closeDetail: () =>
        showRelations ? setRelationSelection(null) : explore({ type: "close-detail" }),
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
      selectRun: (id: string) => {
        setInspectorOpen(true);
        setOverlayListOpen(false);
        update({ view: "lineage", doc: selected?.id ?? null, run: id });
      },
      retry: () => void analysis.query.refetch(),
      retryItems: () => void model.items.refetch(),
      retryRelations: () => void analysis.relations.refetch(),
    },
  };
}
