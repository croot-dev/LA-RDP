import type { LineageRun } from "@/lib/api/lineage";
import type { JsonLines } from "@/lib/jsonl";
import { MAX_GRAPH_EDGES, MAX_GRAPH_NODES } from "./limits";
import { array, record, text } from "./parse";
import {
  ITEM_RELATION_LABELS,
  type AnalysisDocument,
  type AnalysisGraph,
  type DocumentRelation,
} from "./types";

const LABELS: Record<string, string> = {
  ...ITEM_RELATION_LABELS,
  partially_overlaps: "부분 중첩",
  subsumes: "포함",
  same_product: "동일 제품",
  same_person: "동일 인물",
  same_kind: "동일 유형",
};
export const documentRelationLabel = (predicate: string) => LABELS[predicate] ?? predicate;
const SYMMETRIC = new Set([
  "partially_overlaps",
  "contradicts",
  "same_product",
  "same_person",
  "same_kind",
]);

/** 배리어 run은 여러 문서가 공유한다. 최신 시도가 완료된 경우에만 전체 보기를 연다. */
export function completedRelationRun(documents: AnalysisDocument[]): LineageRun | null {
  const runs = documents.flatMap((document) =>
    document.lineage.chain.filter((run) => run.stage_id === "relation"),
  );
  const latest = runs.sort(
    (a, b) =>
      (b.requested_at ?? "").localeCompare(a.requested_at ?? "") || b.attempt_seq - a.attempt_seq,
  )[0];
  return latest?.status === "COMPLETED" ? latest : null;
}

/** 구간 ID를 문서 ID로 추측하지 않는다. 지원하지 않는 범위는 따로 알린다. */
export function parseDocumentRelations(lines: JsonLines) {
  const relations: DocumentRelation[] = [];
  const ids = new Set<string>();
  let rejected = lines.errorCount;
  let sections = 0;
  for (const { value } of lines.entries) {
    const row = record(value);
    const id = text(row.relation_id),
      source = text(row.source_id),
      target = text(row.target_id),
      predicate = text(row.predicate);
    if (!id || !source || !target || !predicate || row.success !== true || ids.has(id)) {
      rejected++;
      continue;
    }
    ids.add(id);
    if (row.source_type === "section" || row.target_type === "section") {
      sections++;
      continue;
    }
    if (row.source_type !== "document" || row.target_type !== "document" || source === target) {
      rejected++;
      continue;
    }
    relations.push({
      id,
      source,
      target,
      predicate,
      reason: text(row.reason),
      evidence: array(row.evidence).flatMap((value) => {
        const item = record(value),
          docId = text(item.doc_id),
          itemId = text(item.item_id);
        return docId && itemId ? [{ docId, itemId }] : [];
      }),
    });
  }
  return { relations, rejected, sections };
}

export function documentRelationGraph(
  documents: AnalysisDocument[],
  relations: DocumentRelation[],
  options: { documentId?: string; relationId?: string | null } = {},
) {
  const ids = new Set(documents.map((document) => document.id));
  const scoped = options.documentId
    ? relations.filter(
        (relation) =>
          relation.source === options.documentId || relation.target === options.documentId,
      )
    : relations;
  const linked = scoped.filter((relation) => ids.has(relation.source) && ids.has(relation.target));
  const degree = new Map<string, number>();
  for (const relation of linked)
    for (const id of [relation.source, relation.target]) degree.set(id, (degree.get(id) ?? 0) + 1);
  const selected = linked.find((relation) => relation.id === options.relationId);
  const priority = new Set([options.documentId, selected?.source, selected?.target]);
  const candidates = options.documentId
    ? documents.filter((document) => document.id === options.documentId || degree.has(document.id))
    : documents;
  const visible = [...candidates]
    .sort(
      (a, b) =>
        Number(b.id === options.documentId) - Number(a.id === options.documentId) ||
        (degree.get(b.id) ?? 0) - (degree.get(a.id) ?? 0),
    )
    .slice(0, MAX_GRAPH_NODES);
  // 이미 표시된 관계의 선택은 배치를 유지한다. 목록에서 생략된 관계를 선택한 경우만 추가한다.
  for (const id of [selected?.source, selected?.target]) {
    if (!id || visible.some((document) => document.id === id)) continue;
    const document = candidates.find((document) => document.id === id);
    let replace = visible.length - 1;
    while (replace >= 0 && priority.has(visible[replace].id)) replace--;
    if (document && replace >= 0) visible[replace] = document;
  }
  const visibleIds = new Set(visible.map((document) => document.id));
  const edges = linked
    .filter((relation) => visibleIds.has(relation.source) && visibleIds.has(relation.target))
    .slice(0, MAX_GRAPH_EDGES);
  if (selected && !edges.some((edge) => edge.id === selected.id)) {
    if (edges.length === MAX_GRAPH_EDGES) edges[edges.length - 1] = selected;
    else edges.push(selected);
  }
  const graph: AnalysisGraph = {
    scope: "documents",
    nodes: visible.map((document) => ({ id: document.id, label: document.name, kind: "document" })),
    edges: edges.map((relation) => ({
      id: relation.id,
      source: relation.source,
      target: relation.target,
      label: documentRelationLabel(relation.predicate),
      predicate: relation.predicate,
      kind: "document-relation",
      directed: !SYMMETRIC.has(relation.predicate),
    })),
    omittedNodes: candidates.length - visible.length,
    omittedEdges: linked.length - edges.length,
  };
  return { graph, relations: linked, unresolved: scoped.length - linked.length };
}
