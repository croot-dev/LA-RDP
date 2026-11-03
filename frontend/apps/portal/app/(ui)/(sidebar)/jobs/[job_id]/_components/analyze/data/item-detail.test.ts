import { expect, it } from "vitest";
import type { LineageRun } from "@/lib/api/lineage";
import { itemConnections, itemSourceRun } from "./item-detail";
import type { AnalysisDocument, MeaningItem } from "./types";

function run(id: string, stage: string, input: string, output: string): LineageRun {
  return {
    run_id: id,
    stage_id: stage,
    input_uri: input,
    output_uri: output,
    status: "COMPLETED",
  } as LineageRun;
}
const original = run("original", "extract", "source", "s3://bucket/original/document.json");
const newer = run("newer", "extract", "source", "s3://bucket/newer/document.json");
const semantic = run(
  "semantic",
  "semantic",
  original.output_uri!,
  "s3://bucket/semantic/manifest.json",
);
const document = (chain: LineageRun[], input = semantic.input_uri) =>
  ({
    semanticRun: { ...semantic, input_uri: input },
    lineage: { chain },
  }) as AnalysisDocument;

it("uses the extraction that the semantic run actually consumed, even after another extraction", () => {
  expect(itemSourceRun(document([original, newer, semantic]))?.run_id).toBe("original");
});

it("does not guess the source when the extraction is missing, failed or ambiguous", () => {
  expect(itemSourceRun(document([newer, semantic]))).toBeNull();
  expect(itemSourceRun(document([original], ""))).toBeNull();
  expect(itemSourceRun(document([{ ...original, status: "FAILED" }]))).toBeNull();
  expect(itemSourceRun(document([original, { ...original, run_id: "duplicate" }]))).toBeNull();
});

function item(id: string, type = "term", relations: MeaningItem["relations"] = []): MeaningItem {
  return {
    id,
    type,
    relations,
    docId: "doc",
    text: id,
    section: null,
    description: null,
    domains: [],
    sources: [],
  };
}
const relation = (targetId: string, predicate = "about", targetType = "item") => ({
  targetId,
  predicate,
  targetType,
});

it("keeps incoming and outgoing relationships across all item types without inferred or duplicate links", () => {
  const a = item("a", "term", [
    relation("b"),
    relation("b"),
    relation("a"),
    relation("claim"),
    relation("unreferenced"),
    relation("c", "about", "gm_term"),
  ]);
  const b = item("b", "entity", [relation("a", "supports")]);
  const items = [
    item(
      "brief",
      "brief",
      ["a", "b", "c", "claim"].map((id) => relation(id)),
    ),
    a,
    b,
    item("c"),
    item("claim", "claim"),
    item("unreferenced"),
  ];
  expect(itemConnections(a, items).map(({ item, ...link }) => ({ id: item.id, ...link }))).toEqual([
    { id: "b", predicate: "about", incoming: false },
    { id: "claim", predicate: "about", incoming: false },
    { id: "unreferenced", predicate: "about", incoming: false },
    { id: "b", predicate: "supports", incoming: true },
  ]);
  expect(itemConnections(items[5], items)).toMatchObject([{ item: { id: "a" }, incoming: true }]);
  expect(itemConnections(a, [a, { ...b, docId: "other-document" }])).toEqual([]);
});
