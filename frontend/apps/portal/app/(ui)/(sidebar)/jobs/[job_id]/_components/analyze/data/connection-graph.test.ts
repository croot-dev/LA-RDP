import { expect, it } from "vitest";
import { buildAnalysisGraph } from "./graph";
import { meaningScope } from "./meaning-scope";
import { relationGroups } from "./relation-groups";
import type { AnalysisData, AnalysisDocument, GraphEdge, MeaningItem } from "./types";

function item(id: string, targets: string[] = [], type = "field"): MeaningItem {
  return {
    id,
    type,
    text: id,
    docId: "doc",
    section: null,
    description: null,
    domains: [],
    sources: [],
    relations: targets.map((targetId) => ({ targetId, targetType: "item", predicate: "about" })),
  };
}
const data: AnalysisData = {
  documents: [{ id: "source", name: "문서" } as AnalysisDocument],
  total: 1,
  warnings: [],
};
const build = (items: MeaningItem[], limit = 100) =>
  buildAnalysisGraph(data, { selectedId: "source", items, limit });

it("shows connected components first, then unrelated items, each with one document membership", () => {
  const items = [
    item("unrelated-claim", [], "claim"),
    item("leaf-a"),
    item("leaf-b"),
    item("hub", ["leaf-a", "leaf-b"]),
    item("other", ["other-leaf"]),
    item("other-leaf"),
  ];
  const graph = build(items);
  expect(graph.nodes.map((node) => node.id)).toEqual([
    "source",
    "item:hub",
    "item:leaf-a",
    "item:leaf-b",
    "item:other",
    "item:other-leaf",
    "item:unrelated-claim",
  ]);
  expect(graph.edges.filter((edge) => edge.kind === "contains").map((edge) => edge.target)).toEqual(
    ["item:hub", "item:other", "item:unrelated-claim"],
  );
  expect(graph.exploration).toMatchObject({
    shown: 6,
    total: 6,
    documentTotal: 6,
    canExpand: false,
  });
  expect(graph.relationGroups).toBeUndefined();
  const cutoff = build(items, 4);
  expect(cutoff.nodes.map((node) => node.id)).toEqual([
    "source",
    "item:hub",
    "item:leaf-a",
    "item:leaf-b",
  ]);
});

it("shows isolated and invalid-reference items in the graph without inventing relations", () => {
  const items = [
    item("alone", ["missing", "alone"]),
    { ...item("foreign", ["alone"]), docId: "other" },
    {
      ...item("external"),
      relations: [{ targetId: "alone", targetType: "gm_term", predicate: "about" }],
    },
  ];
  const meaningEdges = (graph: ReturnType<typeof build>) =>
    graph.edges.filter((edge) => edge.kind === "meaning");
  const graph = build(items);
  expect(graph.nodes.map((node) => node.id)).toEqual([
    "source",
    "item:alone",
    "item:foreign",
    "item:external",
  ]);
  expect(meaningEdges(graph)).toEqual([]);
  expect(graph.exploration).toMatchObject({ total: 3, shown: 3, documentTotal: 3 });
  expect(meaningScope(items).eligible).toHaveLength(3);
  const search = buildAnalysisGraph(data, { selectedId: "source", items, query: "alone" });
  expect(search.nodes.map((node) => node.id)).toEqual(["source", "item:alone"]);
  expect(meaningEdges(search)).toEqual([]);
});

function denseDocument() {
  const anchor = item("anchor", []);
  const branches = [
    ...Array.from({ length: 8 }, (_, i) => ({
      ...item(`support-${i}`, [], i % 2 ? "evidence" : "claim"),
      relations: [{ targetId: anchor.id, targetType: "item", predicate: "supports" }],
    })),
    ...Array.from({ length: 4 }, (_, i) => ({
      ...item(`refute-${i}`),
      relations: [{ targetId: anchor.id, targetType: "item", predicate: "refutes" }],
    })),
    ...Array.from({ length: 6 }, (_, i) => item(`outgoing-${i}`)),
    ...Array.from({ length: 30 }, (_, i) => item(`about-${i}`)),
  ];
  anchor.relations = branches
    .filter((value) => value.id.startsWith("outgoing-") || value.id.startsWith("about-"))
    .map((value) => ({
      targetId: value.id,
      targetType: "item",
      predicate: value.id.startsWith("outgoing-") ? "supports" : "about",
    }));
  return [anchor, ...branches];
}

it("only clusters dense leaf siblings sharing the same center, relation, and direction", () => {
  const graph = build(denseDocument());
  expect(
    graph.relationGroups?.map(({ anchorId, predicate, incoming, nodeIds }) => ({
      anchorId,
      predicate,
      incoming,
      count: nodeIds.length,
    })),
  ).toEqual([
    { anchorId: "item:anchor", predicate: "supports", incoming: true, count: 8 },
    { anchorId: "item:anchor", predicate: "refutes", incoming: true, count: 4 },
    { anchorId: "item:anchor", predicate: "supports", incoming: false, count: 6 },
    { anchorId: "item:anchor", predicate: "about", incoming: false, count: 30 },
  ]);
  expect(build(denseDocument().slice(0, 15)).relationGroups).toBeUndefined();
  const edgeIds = new Set(graph.edges.map((edge) => edge.id));
  expect(graph.relationGroups?.every((group) => group.edgeIds.every((id) => edgeIds.has(id)))).toBe(
    true,
  );
});

it("does not hide a selected leaf or an omitted additional connection inside a group", () => {
  const graph = build(denseDocument());
  const extra: GraphEdge = {
    id: "extra",
    source: "item:support-1",
    target: "item:outside",
    label: "관련",
    kind: "meaning",
    directed: true,
    predicate: "about",
  };
  const groups = relationGroups(
    graph.nodes,
    graph.edges,
    [...graph.edges, extra],
    "item:support-0",
  );
  const support = groups.find((group) => group.predicate === "supports" && group.incoming)!;
  expect(support.nodeIds).toHaveLength(6);
  expect(support.nodeIds).not.toContain("item:support-0");
  expect(support.nodeIds).not.toContain("item:support-1");
});
