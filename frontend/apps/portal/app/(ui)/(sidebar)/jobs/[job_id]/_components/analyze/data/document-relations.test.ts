import { expect, it } from "vitest";
import { parseJsonLines } from "@/lib/jsonl";
import {
  completedRelationRun,
  documentRelationGraph,
  parseDocumentRelations,
} from "./document-relations";
import { MAX_GRAPH_EDGES, MAX_GRAPH_NODES } from "./limits";
import type { AnalysisDocument, DocumentRelation } from "./types";

const document = (id: string) =>
  ({ id, name: id, lineage: { chain: [] } }) as unknown as AnalysisDocument;
const relation = (id: string, source = "a", target = "b"): DocumentRelation => ({
  id,
  source,
  target,
  predicate: "supports",
  reason: "판정 근거",
  evidence: [],
});

it("parses document relations without guessing section ownership or accepting failed rows", () => {
  const row = {
    relation_id: "r",
    source_id: "a",
    target_id: "b",
    source_type: "document",
    target_type: "document",
    predicate: "supports",
    success: true,
    reason: "두 문서의 근거",
    evidence: [{ doc_id: "a", item_id: "item" }],
  };
  const parsed = parseDocumentRelations(
    parseJsonLines(
      [
        row,
        row,
        { ...row, relation_id: "failed", success: false },
        { ...row, relation_id: "section", source_type: "section" },
        { ...row, relation_id: "unknown", source_type: "item" },
        { ...row, relation_id: "missing", target_id: null },
      ]
        .map((value) => JSON.stringify(value))
        .join("\n") + "\ninvalid",
    ),
  );
  expect(parsed).toEqual({
    relations: [
      { ...relation("r"), reason: "두 문서의 근거", evidence: [{ docId: "a", itemId: "item" }] },
    ],
    sections: 1,
    rejected: 5,
  });
});

it("uses the latest relation attempt and never presents an old completion as the current result", () => {
  const doc = document("a");
  const run = {
    stage_id: "relation",
    run_id: "shared",
    requested_at: "2026-11-04",
    attempt_seq: 1,
    status: "COMPLETED",
  };
  doc.lineage.chain = [run] as AnalysisDocument["lineage"]["chain"];
  expect(completedRelationRun([doc, doc])?.run_id).toBe("shared");
  doc.lineage.chain.push({ ...doc.lineage.chain[0], attempt_seq: 2, status: "RUNNING" });
  expect(completedRelationRun([doc])).toBeNull();
  doc.lineage.chain[1].status = "COMPLETED";
  expect(completedRelationRun([doc])?.attempt_seq).toBe(2);
  expect(completedRelationRun([document("none")])).toBeNull();
});

it("joins document identities directly, keeps isolated documents, and reports unknown endpoints", () => {
  const { graph, unresolved } = documentRelationGraph(
    [document("a"), document("b"), document("isolated")],
    [relation("r"), relation("missing", "a", "unknown")],
  );
  expect(graph.nodes.map((node) => node.id)).toEqual(["a", "b", "isolated"]);
  expect(graph.edges).toEqual([
    {
      id: "r",
      source: "a",
      target: "b",
      label: "지지",
      predicate: "supports",
      kind: "document-relation",
      directed: true,
    },
  ]);
  expect(unresolved).toBe(1);
  expect(documentRelationGraph([document("a")], []).graph.nodes).toHaveLength(1);
});

it("bounds overview rendering without edges to omitted nodes", () => {
  const docs = Array.from({ length: 500 }, (_, i) => document(String(i)));
  const relations = Array.from({ length: 1000 }, (_, i) =>
    relation(String(i), String(i % 499), String((i % 499) + 1)),
  );
  const { graph } = documentRelationGraph(docs, relations);
  expect(graph.nodes.length).toBe(MAX_GRAPH_NODES);
  expect(graph.edges.length).toBeLessThanOrEqual(MAX_GRAPH_EDGES);
  const ids = new Set(graph.nodes.map((node) => node.id));
  expect(graph.edges.every((edge) => ids.has(edge.source) && ids.has(edge.target))).toBe(true);
  expect(graph.omittedNodes).toBe(500 - MAX_GRAPH_NODES);
  expect(graph.omittedEdges).toBe(relations.length - graph.edges.length);
});

it("shows only the selected document's incoming and outgoing relations, including an isolated selection", () => {
  const documents = ["a", "b", "c", "d", "isolated"].map(document);
  const relations = [
    relation("out", "a", "b"),
    relation("in", "c", "a"),
    relation("other", "b", "d"),
  ];
  const scope = documentRelationGraph(documents, relations, { documentId: "a" });
  expect(scope.graph.nodes.map((node) => node.id)).toEqual(["a", "b", "c"]);
  expect(scope.relations.map((relation) => relation.id)).toEqual(["out", "in"]);
  expect(scope.graph.edges.map((edge) => edge.id)).toEqual(["out", "in"]);
  expect(scope.graph.omittedNodes).toBe(0);
  const isolated = documentRelationGraph(documents, relations, { documentId: "isolated" });
  expect(isolated.graph.nodes.map((node) => node.id)).toEqual(["isolated"]);
  expect(isolated.relations).toEqual([]);
  expect(
    documentRelationGraph(documents, relations, { documentId: "a", relationId: "in" }).graph,
  ).toEqual(scope.graph);
});

it("lets a relation selected from the list enter a bounded document graph", () => {
  const documents = Array.from({ length: 500 }, (_, i) => document(String(i)));
  const relations = documents.slice(1).map((document) => relation(document.id, "0", document.id));
  const scope = documentRelationGraph(documents, relations, { documentId: "0", relationId: "499" });
  expect(scope.graph.nodes).toHaveLength(MAX_GRAPH_NODES);
  expect(scope.graph.nodes[0].id).toBe("0");
  expect(scope.graph.nodes.some((node) => node.id === "499")).toBe(true);
  expect(scope.graph.edges.some((edge) => edge.id === "499")).toBe(true);
  expect(scope.relations).toHaveLength(499);
});
