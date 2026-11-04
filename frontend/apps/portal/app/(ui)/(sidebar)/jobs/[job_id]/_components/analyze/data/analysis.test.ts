import { describe, expect, it } from "vitest";
import type { LineageDocument, LineageRun } from "@/lib/api/lineage";
import { parseJsonLines } from "@/lib/jsonl";
import { itemDomains } from "./domains";
import { buildAnalysisGraph } from "./graph";
import { selectMeaningItems } from "./meaning-groups";
import { parseItems, parseValidation } from "./parse";
import { latestRun } from "./queries";
import type { AnalysisData, AnalysisDocument, MeaningItem } from "./types";

const outputs = Array.from({ length: 3 }, (_, index) => {
  const docId = `semantic-${index}`;
  const items = Array.from({ length: 3 }, (_, item) => ({
    doc_id: docId,
    item_id: `item-${item}`,
    sec_id: "sec-0001",
    type: "claim",
    text: `주장 ${item}`,
    success: true,
    domain_cds: [{ domain_axis: "technology", domain_cd: "1", domain_nm: "기술" }],
    sources: [{ source_id: `block-${item}`, source_type: "block", location: { page: 1 } }],
  }));
  return { items };
});
const documents: AnalysisDocument[] = outputs.map((_, index) => ({
  id: `source-${index}`,
  name: `Document ${index}`,
  lineage: {
    source_id: `source-${index}`,
    source_path: `/${index}.pdf`,
    chain: [],
    status: "COMPLETED",
    last_stage_id: "semantic",
    lineage_coverage: "EXPLICIT",
    byte_size: null,
    source_hash: null,
    job_connection_id: null,
  },
  semanticRun: null,
}));
const lines = (values: unknown[]) =>
  parseJsonLines(values.map((v) => JSON.stringify(v)).join("\n"));
const data: AnalysisData = {
  documents,
  warnings: [],
  total: 3,
};

describe("Job analysis artifact model", () => {
  it.each([30, 50, 100])(
    "keeps connected semantic items and complete type counts within the %s item limit",
    (limit) => {
      const types = ["entity", "term", "claim", "evidence", "field"];
      const items: MeaningItem[] = Array.from({ length: 3634 }, (_, i) => ({
        id: `meaning-${i}`,
        docId: "semantic-0",
        type: types[i % types.length],
        text: `항목 ${i}`,
        section: null,
        description: null,
        domains: [],
        relations:
          i < 3633
            ? [{ predicate: "about", targetType: "item", targetId: `meaning-${i + 1}` }]
            : [],
        sources: [],
      }));
      const keywords = items
        .filter((item) => item.type === "entity" || item.type === "term")
        .slice(0, 150);
      items.push({
        ...items[0],
        id: "brief",
        type: "brief",
        relations: keywords.map((item) => ({
          predicate: "about",
          targetType: "item",
          targetId: item.id,
        })),
      });
      const graph = buildAnalysisGraph(data, {
        selectedId: "source-0",
        items,
        limit,
      });
      expect(graph.nodes.filter((node) => node.kind === "item")).toHaveLength(limit);
      expect(graph.nodes.filter((node) => node.kind === "document").map((node) => node.id)).toEqual(
        ["source-0"],
      );
      expect(graph.itemGroups).toHaveLength(5);
      expect(graph.itemGroups!.reduce((n, group) => n + group.total, 0)).toBe(3634);
      expect(graph.itemGroups!.every((group) => group.nodeIds.length > 0)).toBe(true);
      const shown = graph.nodes.filter((node) => node.kind === "item");
      expect(new Set(graph.itemGroups!.flatMap((group) => group.nodeIds))).toEqual(
        new Set(shown.map((node) => node.id)),
      );
      expect(graph.omittedNodes).toBe(3634 - shown.length);
    },
  );
  it("ranks connected items within each type, excluding duplicate IDs and summaries", () => {
    const base = parseItems(lines(outputs[0].items)).items;
    const items = [
      ...base,
      { ...base[0], id: "evidence", type: "evidence" },
      { ...base[0], id: "brief", type: "brief" },
      {
        ...base[1],
        relations: [{ predicate: "supports", targetType: "item", targetId: base[2].id }],
      },
    ];
    const selection = selectMeaningItems(items, 3);
    expect(selection.total).toBe(4);
    expect(selection.shown.map((item) => item.id)).toEqual([base[1].id, "evidence", base[2].id]);
    expect(selectMeaningItems(items, 0).shown).toEqual([]);
  });
  it("shows all semantic types and only explicit item relationships", () => {
    const items = parseItems(lines(outputs[0].items)).items;
    items[0].type = "entity";
    items[1].type = "term";
    items[0].relations = [
      { predicate: "about", targetType: "item", targetId: items[1].id },
      { predicate: "supports", targetType: "item", targetId: items[2].id },
    ];
    items.push({
      ...items[0],
      id: "brief",
      type: "brief",
      relations: items.map((item) => ({
        predicate: "about",
        targetType: "item",
        targetId: item.id,
      })),
    });
    const graph = buildAnalysisGraph(data, { selectedId: "source-0", items });
    expect(graph.nodes.filter((node) => node.kind === "item").map((node) => node.id)).toEqual([
      "item:item-0",
      "item:item-1",
      "item:item-2",
    ]);
    expect(graph.edges.filter((edge) => edge.kind === "meaning")).toMatchObject([
      { source: "item:item-0", target: "item:item-1" },
      { source: "item:item-0", target: "item:item-2" },
    ]);
    const ids = new Set(graph.nodes.map((n) => n.id));
    expect(graph.edges.every((edge) => ids.has(edge.source) && ids.has(edge.target))).toBe(true);
    expect(graph.edges.filter((edge) => edge.kind === "contains")).toHaveLength(1);
  });
  it("keeps semantic items visible even when no summary is available", () => {
    const items = parseItems(lines(outputs[0].items)).items;
    items[0].relations = items
      .slice(1)
      .map((item) => ({ predicate: "about", targetType: "item", targetId: item.id }));
    const graph = buildAnalysisGraph(data, { selectedId: "source-0", items });
    expect(graph.nodes.map((node) => node.kind)).toEqual(["document", "item", "item", "item"]);
    expect(graph.itemGroups).toMatchObject([{ type: "claim", total: 3 }]);
    expect(graph.omittedNodes).toBeUndefined();
  });
  it("does not merge domains with the same code on different axes", () => {
    const items = parseItems(
      lines([
        {
          ...outputs[0].items[0],
          domain_cds: [
            { domain_axis: "industry", domain_cd: "1", domain_nm: "A" },
            { domain_axis: "technology", domain_cd: "1", domain_nm: "B" },
          ],
        },
      ]),
    ).items;
    expect(itemDomains(items)).toHaveLength(2);
  });
  it("opens an omitted Inspector selection without inventing neighbors for an isolated item", () => {
    const items = parseItems(lines(outputs[0].items)).items;
    const graph = buildAnalysisGraph(data, {
      selectedId: "source-0",
      items,
      limit: 2,
      selectedItemId: items[2].id,
    });
    expect(graph.nodes.map((node) => node.id)).toEqual(["source-0", "item:item-2"]);
    expect(graph.itemGroups).toBeUndefined();
    expect(graph.exploration).toMatchObject({ mode: "item", total: 0, documentTotal: 3 });
    expect(graph.omittedNodes).toBeUndefined();
  });
  it("does not render run items without a selected document", () => {
    const items = parseItems(lines(outputs[0].items)).items;
    expect(buildAnalysisGraph(data, { selectedId: "missing", items })).toEqual({
      nodes: [],
      edges: [],
    });
  });
  it("reads document IDs from item rows while rejecting malformed, failed, and duplicate rows", () => {
    const [item] = outputs[0].items;
    const result = parseItems(
      lines([
        item,
        { ...item, item_id: "other", doc_id: "semantic-other" },
        item,
        { ...item, item_id: "failed", success: false },
        { ...item, item_id: "missing-doc", doc_id: null },
        { ...item, item_id: "empty-text", text: "" },
      ]),
    );
    expect(result.items.map(({ id, docId }) => ({ id, docId }))).toEqual([
      { id: "item-0", docId: "semantic-0" },
      { id: "other", docId: "semantic-other" },
    ]);
    expect(result.rejected).toBe(4);
  });
  it("preserves invalid validation status even when processing completed", () => {
    expect(
      parseValidation({
        status: "invalid",
        totals: { item: { invalid: 1, valid: 2 } },
        issues: [],
      }),
    ).toMatchObject({
      status: "invalid",
      invalid: 1,
      valid: 2,
    });
  });
  it("does not present an earlier successful attempt as the current running attempt", () => {
    const run = {
      stage_id: "semantic",
      requested_at: "2026-10-29T11:00:00Z",
      attempt_seq: 1,
      status: "COMPLETED",
    } as LineageRun;
    const document = {
      chain: [run, { ...run, status: "RUNNING", attempt_seq: 2 }],
    } as LineageDocument;
    expect(latestRun(document, "semantic")?.status).toBe("RUNNING");
  });
});
