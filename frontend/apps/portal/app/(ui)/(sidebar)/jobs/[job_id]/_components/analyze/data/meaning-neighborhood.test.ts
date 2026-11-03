import { expect, it } from "vitest";
import { buildAnalysisGraph } from "./graph";
import { MAX_GRAPH_EDGES } from "./limits";
import { meaningList } from "./meaning-list";
import { meaningNeighborhood } from "./meaning-neighborhood";
import { meaningScope } from "./meaning-scope";
import type { AnalysisData, AnalysisDocument, AnalysisGraph, MeaningItem } from "./types";

const relation = (targetId: string, predicate = "supports") => ({
  targetId,
  predicate,
  targetType: "item",
});
function item(id: string, targets: string[] = [], type = "claim"): MeaningItem {
  return {
    id,
    type,
    text: id,
    docId: "doc",
    section: null,
    description: null,
    domains: [],
    sources: [],
    relations: targets.map((id) => relation(id)),
  };
}
const data: AnalysisData = {
  documents: [{ id: "source", name: "문서", docId: "doc" } as AnalysisDocument],
  total: 1,
  warnings: [],
};
function build(items: MeaningItem[], depth: number, limit = 30, hiddenTypes: string[] = []) {
  return buildAnalysisGraph(data, {
    selectedId: "source",
    selectedItemId: "a",
    items,
    depth,
    limit,
    hiddenTypes,
  });
}
function assertConnected(graph: AnalysisGraph) {
  const reachable = new Set(["item:a"]);
  for (let step = 0; step < graph.nodes.length; step++)
    for (const edge of graph.edges.filter((edge) => edge.kind === "meaning")) {
      if (reachable.has(edge.source)) reachable.add(edge.target);
      if (reachable.has(edge.target)) reachable.add(edge.source);
    }
  expect(reachable).toEqual(
    new Set(graph.nodes.filter((node) => node.kind === "item").map((node) => node.id)),
  );
}

it("expands incoming and outgoing relations by shortest distance without cycles or external references", () => {
  const items = [
    item("a", ["b", "a", "missing"]),
    item("b", ["a", "c"]),
    item("c", ["d"]),
    item("d"),
    item("incoming", ["a"]),
    item("second-incoming", ["incoming"]),
    item("unrelated"),
    { ...item("other-document", ["a"]), docId: "other" },
    item("summary", ["a"], "brief"),
    { ...item("external"), relations: [{ ...relation("a"), targetType: "gm_term" }] },
  ];
  expect([...meaningNeighborhood(items[0], items, 1).distances]).toEqual([
    ["a", 0],
    ["b", 1],
    ["incoming", 1],
  ]);
  expect([...meaningNeighborhood(items[0], items, 2).distances]).toEqual([
    ["a", 0],
    ["b", 1],
    ["incoming", 1],
    ["c", 2],
    ["second-incoming", 2],
  ]);
  expect(meaningNeighborhood(items[0], items, 3).distances.get("d")).toBe(3);
  items[0].relations.push(relation("c"));
  expect(meaningNeighborhood(items[0], items, 3).distances.get("d")).toBe(2);
});

it("keeps original edge directions and only includes relationships within the requested number of steps", () => {
  const items = [
    item("a", ["b", "incoming"]),
    item("b", ["c"]),
    item("incoming", ["a", "b"]),
    item("c", ["d"]),
    item("d"),
  ];
  const direct = build(items, 1);
  expect(direct.exploration).toMatchObject({ depth: 1, total: 2 });
  expect(
    direct.edges.some((edge) => edge.source === "item:incoming" && edge.target === "item:b"),
  ).toBe(false);
  const second = build(items, 2);
  expect(second.exploration).toMatchObject({ depth: 2, total: 3 });
  expect(second.nodes.find((node) => node.id === "item:c")?.depth).toBe(2);
  expect(
    second.edges.some((edge) => edge.source === "item:incoming" && edge.target === "item:a"),
  ).toBe(true);
  expect(second.edges.some((edge) => edge.source === "item:b" && edge.target === "item:c")).toBe(
    true,
  );
  expect(second.nodes.some((node) => node.id === "item:d")).toBe(false);
  assertConnected(second);
  expect(build(items, 3).nodes.some((node) => node.id === "item:d")).toBe(true);
  expect(build(items, 99).exploration?.depth).toBe(1);
});

it("filters traversal through hidden types and restores a surviving alternate path", () => {
  const items = [
    item("a", ["hidden", "visible"]),
    item("hidden", ["c"], "term"),
    item("visible", ["c"]),
    item("c", ["d"]),
    item("d"),
  ];
  const graph = build(items, 3, 30, ["term"]);
  expect(graph.nodes.some((node) => node.id === "item:hidden")).toBe(false);
  expect(graph.itemGroups?.find((group) => group.type === "term")?.total).toBe(1);
  expect(graph.nodes.find((node) => node.id === "item:d")?.depth).toBe(3);
  assertConnected(graph);
  items[2].relations = [];
  const disconnected = build(items, 3, 30, ["term"]);
  expect(disconnected.nodes.filter((node) => node.kind === "item").map((node) => node.id)).toEqual([
    "item:a",
    "item:visible",
  ]);
});

it("preserves all prior nodes and paths when expanding a multistep graph", () => {
  const branches = Array.from({ length: 30 }, (_, index) => [
    item(`b${index}`, [`c${index}`]),
    item(`c${index}`, [`d${index}`]),
    item(`d${index}`),
  ]).flat();
  const items = [
    item(
      "a",
      branches.filter((value) => value.id.startsWith("b")).map((value) => value.id),
    ),
    ...branches,
  ];
  let previous: AnalysisGraph | null = null;
  for (const limit of [50, 75, 100]) {
    const graph = build(items, 3, limit);
    assertConnected(graph);
    expect(graph.nodes.filter((node) => node.kind === "item").length).toBeLessThanOrEqual(limit);
    for (const node of previous?.nodes ?? [])
      expect(graph.nodes.some((value) => value.id === node.id)).toBe(true);
    for (const edge of previous?.edges ?? [])
      expect(graph.edges.some((value) => value.id === edge.id)).toBe(true);
    previous = graph;
  }
  const scope = meaningScope(items, { selectedItemId: "a", depth: 3 });
  const listed = Array.from(
    { length: 4 },
    (_, index) => meaningList(scope.eligible, index + 1).items,
  ).flat();
  expect(new Set(listed.map((value) => value.id)).size).toBe(90);
});

it("preserves multistep paths when duplicate and cross connections exceed the edge budget", () => {
  const children = Array.from({ length: 49 }, (_, index) => item(`c${index}`));
  const parents = children.map((child, index) => ({
    ...item(`b${index}`, [child.id]),
    relations: [
      relation(child.id),
      relation(child.id, "about"),
      ...children.map((value) => relation(value.id, "qualifies")),
    ],
  }));
  const graph = build(
    [
      item(
        "a",
        parents.map((value) => value.id),
      ),
      ...parents,
      ...children,
    ],
    2,
    100,
  );
  expect(graph.nodes).toHaveLength(100);
  expect(graph.edges).toHaveLength(MAX_GRAPH_EDGES);
  expect(graph.omittedEdges).toBeGreaterThan(0);
  assertConnected(graph);
  const smaller = build(
    [
      item(
        "a",
        parents.map((value) => value.id),
      ),
      ...parents,
      ...children,
    ],
    2,
    50,
  );
  for (const edge of smaller.edges)
    expect(graph.edges.some((value) => value.id === edge.id)).toBe(true);
});
