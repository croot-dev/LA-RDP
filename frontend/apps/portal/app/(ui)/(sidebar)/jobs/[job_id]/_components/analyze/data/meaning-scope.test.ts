import { expect, it } from "vitest";
import { buildAnalysisGraph } from "./graph";
import { meaningList } from "./meaning-list";
import { meaningScope } from "./meaning-scope";
import type { AnalysisData, AnalysisDocument, MeaningItem } from "./types";

function item(id: string, type = "claim", targets: string[] = []): MeaningItem {
  return {
    id,
    type,
    text: id,
    docId: "document",
    section: null,
    description: null,
    domains: [],
    sources: [],
    relations: targets.map((targetId) => ({ targetId, targetType: "item", predicate: "supports" })),
  };
}
const data: AnalysisData = {
  documents: [{ id: "source", name: "문서", docId: "document" } as AnalysisDocument],
  total: 1,
  warnings: [],
};

it("expands a stable prefix without dropping existing graph nodes", () => {
  const items = Array.from({ length: 1000 }, (_, i) => item(String(i), i < 650 ? "claim" : "term"));
  items[0].relations = items
    .slice(1)
    .map((value) => ({ targetId: value.id, targetType: "item", predicate: "about" }));
  let previous: string[] = [];
  for (const limit of [50, 100, 150]) {
    const scope = meaningScope(items, { limit, selectedItemId: "0" });
    const ids = scope.shown.map((value) => value.id);
    expect(ids.slice(0, previous.length)).toEqual(previous);
    expect(scope.info).toMatchObject({ shown: limit - 1, total: 999, canExpand: limit < 150 });
    previous = ids;
  }
  expect(meaningScope(items, { limit: 9999 }).shown).toHaveLength(150);
  expect(meaningScope(items).info.canExpand).toBe(false);
});

it("makes every one of 1,000 items accessible through the independent list without changing the graph", () => {
  const items = Array.from({ length: 1000 }, (_, i) => item(String(i)));
  const scope = meaningScope(items);
  const graph = buildAnalysisGraph(data, { selectedId: "source", items });
  const ids: string[] = [];
  for (let page = 1; page <= 40; page++) {
    const listing = meaningList(scope.eligible, page);
    // 뒤쪽 페이지에서도 접힌 미리보기는 주요 5개와 전체 개수를 유지한다.
    expect(listing.preview.map((value) => value.id)).toEqual(["0", "1", "2", "3", "4"]);
    expect(listing.total).toBe(1000);
    ids.push(...listing.items.map((value) => value.id));
  }
  expect(ids).toHaveLength(1000);
  expect(new Set(ids)).toEqual(new Set(items.map((value) => value.id)));
  expect(buildAnalysisGraph(data, { selectedId: "source", items })).toEqual(graph);
  expect(meaningList(scope.eligible, 999).page).toBe(40);
});

it("searches and inspects items beyond the graph budget, then explores them as the new center", () => {
  const items = Array.from({ length: 1000 }, (_, i) => item(String(i), i < 650 ? "claim" : "term"));
  items[999].description = "Hidden Search Target";
  const scope = meaningScope(items, { type: "claim", query: " hidden search TARGET " });
  expect(scope.shown.map((item) => item.id)).toEqual(["999"]);
  expect(scope.info).toMatchObject({ mode: "search", total: 1, shown: 1 });
  expect(meaningList(scope.eligible).preview.map((item) => item.id)).toEqual(["999"]);
  const centered = buildAnalysisGraph(data, { selectedId: "source", items, selectedItemId: "999" });
  expect(centered.nodes.some((node) => node.id === "item:999")).toBe(true);
  expect(meaningList(meaningScope(items, { query: "no match" }).eligible)).toMatchObject({
    total: 0,
    page: 1,
    preview: [],
  });
});

it("retains type counts and the center when filtering graph and list scope", () => {
  const items = [item("a", "claim", ["b", "c"]), item("b"), item("c", "term")];
  const scope = meaningScope(items, { hiddenTypes: ["claim"] });
  expect(scope.shown).toEqual([]);
  expect(scope.eligible.map((value) => value.id)).toEqual(["c"]);
  expect(scope.groups.map(({ type, total }) => ({ type, total }))).toEqual([
    { type: "claim", total: 2 },
    { type: "term", total: 1 },
  ]);
  expect(
    meaningScope(items, { selectedItemId: "a", hiddenTypes: ["claim", "term"] }).shown.map(
      (value) => value.id,
    ),
  ).toEqual(["a"]);
});
