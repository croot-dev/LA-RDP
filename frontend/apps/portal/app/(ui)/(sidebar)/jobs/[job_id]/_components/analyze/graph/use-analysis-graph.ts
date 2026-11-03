"use client";

import { useQuery } from "@tanstack/react-query";
import { useMemo } from "react";
import { documentIndex, semanticId } from "../data/documents";
import { buildAnalysisScope } from "../data/graph";
import { meaningList } from "../data/meaning-list";
import type { MeaningScopeRequest } from "../data/meaning-scope";
import { itemsQueryOptions } from "../data/queries";
import { itemNodeId, type AnalysisData, type MeaningItem } from "../data/types";

interface Options {
  jobId: number;
  data: AnalysisData;
  selectedId: string | null;
  enabled: boolean;
  request: MeaningScopeRequest;
  listPage: number;
}
const EMPTY_ITEMS: MeaningItem[] = [];

export function useAnalysisGraph({ jobId, data, selectedId, enabled, request, listPage }: Options) {
  const index = documentIndex(data.documents);
  const selected = selectedId ? (index.get(selectedId) ?? null) : null;
  const docId = selected ? semanticId(selected) : null;
  const ready = selected?.semanticRun?.status === "COMPLETED" && Boolean(docId);
  const items = useQuery({
    ...itemsQueryOptions(jobId, selected?.semanticRun?.run_id ?? "", docId ?? ""),
    enabled: enabled && ready,
  });
  const visibleItems = ready ? (items.data?.items ?? EMPTY_ITEMS) : EMPTY_ITEMS;
  const { type, query, selectedItemId, depth, expanded, hiddenTypes, limit } = request;
  const { graph, eligible } = useMemo(
    () =>
      buildAnalysisScope(data, {
        selectedId: selected?.id,
        items: visibleItems,
        type,
        query,
        selectedItemId,
        depth,
        expanded,
        hiddenTypes,
        limit,
      }),
    [
      data,
      selected?.id,
      visibleItems,
      type,
      query,
      selectedItemId,
      depth,
      expanded,
      hiddenTypes,
      limit,
    ],
  );
  const graphItems = useMemo(() => {
    const byId = new Map(visibleItems.map((item) => [itemNodeId(item.id), item]));
    return graph.nodes.flatMap((node) => (byId.has(node.id) ? [byId.get(node.id)!] : []));
  }, [visibleItems, graph]);
  const listing = useMemo(() => meaningList(eligible, listPage), [eligible, listPage]);
  return { index, selected, items, graph, graphItems, listing };
}
