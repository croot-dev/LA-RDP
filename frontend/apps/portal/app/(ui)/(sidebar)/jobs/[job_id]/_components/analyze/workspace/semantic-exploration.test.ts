import { expect, it } from "vitest";
import {
  explorationReducer,
  initialExploration,
  type ExplorationAction,
  type SemanticExplorationState,
} from "./semantic-exploration";
function apply(state: SemanticExplorationState, action: ExplorationAction, documentId = "doc") {
  return explorationReducer(state, { action, documentId });
}

it("keeps graph scope and selection stable while cumulatively expanding", () => {
  let state = apply(initialExploration("doc"), { type: "focus", id: "center" });
  state = apply(state, { type: "depth", value: 2 });
  state = apply(state, { type: "inspect", value: { kind: "edge", id: "ab" } });
  for (const count of [75, 100, 125, 150, 150]) {
    const selected = state.selected;
    state = apply(state, { type: "expand" });
    expect(state.focus).toMatchObject({ id: "center", depth: 2, visibleCount: count });
    expect(state.selected).toBe(selected);
  }
});

it("expands only a centered relationship scope, never the overview or search results", () => {
  const overview = initialExploration("doc");
  expect(apply(overview, { type: "expand" })).toBe(overview);
  const search = apply(overview, { type: "search", value: "wifi" });
  expect(apply(search, { type: "expand" })).toBe(search);
});

it("changes only the inspector when paging its item list", () => {
  let state = initialExploration("doc");
  const { browse, focus, history } = state;
  for (const page of [2, 30, 1]) {
    state = apply(state, { type: "list-page", page });
    expect(state.listPage).toBe(page);
    expect(state.browse).toBe(browse);
    expect(state.focus).toBe(focus);
    expect(state.history).toBe(history);
  }
});

it("restores expanded scope, filters and list position when navigating back", () => {
  let state = apply(initialExploration("doc"), { type: "search", value: "wifi" });
  state = apply(state, { type: "toggle", value: "field" });
  state = apply(state, { type: "list-page", page: 7 });
  const browse = state.browse;
  state = apply(state, { type: "focus", id: "a" });
  state = apply(state, { type: "depth", value: 3 });
  state = apply(state, { type: "expand" });
  state = apply(state, { type: "focus", id: "b" });
  state = apply(state, { type: "back" });
  expect(state.focus).toMatchObject({ id: "a", depth: 3, visibleCount: 75 });
  state = apply(state, { type: "back" });
  expect(state.browse).toEqual(browse);
  expect(state.listPage).toBe(7);
});

it("closes item and relationship details without changing the list or graph context", () => {
  let state = apply(initialExploration("doc"), { type: "focus", id: "center" });
  state = apply(state, { type: "list-page", page: 4 });
  const { browse, focus, history } = state;
  for (const value of [
    { kind: "item" as const, id: "term" },
    { kind: "edge" as const, id: "relationship" },
  ]) {
    state = apply(state, { type: "inspect", value });
    state = apply(state, { type: "close-detail" });
    expect(state.selected).toBeNull();
    expect(state.listPage).toBe(4);
    expect(state.browse).toBe(browse);
    expect(state.focus).toBe(focus);
    expect(state.history).toBe(history);
  }
  expect(apply(state, { type: "close-detail" })).toBe(state);
});

it("closes a selected item directly to the default summary and list", () => {
  const state = apply(initialExploration("doc"), {
    type: "inspect",
    value: { kind: "item", id: "preview" },
  });
  expect(apply(state, { type: "close-detail" })).toEqual(initialExploration("doc"));
});

it("keeps detail closure independent from graph exploration history", () => {
  let state = apply(initialExploration("doc"), { type: "search", value: "wifi" });
  state = apply(state, { type: "list-page", page: 2 });
  state = apply(state, { type: "inspect", value: { kind: "item", id: "center" } });
  const origin = state;
  state = apply(state, { type: "focus", id: "center" });
  state = apply(state, { type: "depth", value: 2 });
  state = apply(state, { type: "expand" });
  const focus = state.focus;
  state = apply(state, { type: "close-detail" });
  expect(state.selected).toBeNull();
  expect(state.focus).toBe(focus);
  expect(state.focus).toMatchObject({ id: "center", depth: 2, visibleCount: 75 });
  expect(apply(state, { type: "close-detail" })).toBe(state);
  state = apply(state, { type: "back" });
  expect(state).toEqual(origin);
});

it("inspects nodes, relationships and documents without changing the graph", () => {
  let state = apply(initialExploration("doc"), { type: "focus", id: "center" });
  const { browse, focus, history } = state;
  for (const value of [
    { kind: "item" as const, id: "neighbor" },
    { kind: "item" as const, id: "another-neighbor" },
    { kind: "edge" as const, id: "edge" },
    { kind: "document" as const, id: "doc" },
    null,
  ]) {
    state = apply(state, { type: "inspect", value });
    expect(state.selected).toEqual(value);
    expect(state.browse).toBe(browse);
    expect(state.focus).toBe(focus);
    expect(state.history).toBe(history);
  }
});

it("resets the list for new scopes without shrinking an expanded graph on depth changes", () => {
  let state = apply(initialExploration("doc"), { type: "focus", id: "center" });
  state = apply(state, { type: "expand" });
  state = apply(state, { type: "list-page", page: 4 });
  state = apply(state, { type: "depth", value: 3 });
  expect(state.listPage).toBe(1);
  expect(state.focus?.visibleCount).toBe(75);
  state = apply(state, { type: "search", value: "wifi" });
  expect(state.browse).toMatchObject({ query: "wifi", visibleCount: 50 });
  state = apply(state, { type: "reset" }, "new-doc");
  expect(state).toEqual(initialExploration("new-doc"));
});
