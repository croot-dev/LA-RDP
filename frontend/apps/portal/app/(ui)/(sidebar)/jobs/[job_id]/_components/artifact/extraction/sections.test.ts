import { describe, expect, it } from "vitest";
import { buildExtractionModel } from "./model";
import { groupExtractionSections } from "./sections";

function group(rows: Record<string, unknown>[]) {
  const model = buildExtractionModel({
    run_id: "test",
    input_name: "test.pdf",
    blocks: rows.map((row, i) => JSON.stringify({ block_id: `b${i}`, ...row })).join("\n"),
  });
  return groupExtractionSections(model.blocks);
}

describe("extraction sections", () => {
  it("uses recorded section IDs without splitting multiple headings in one section", () => {
    const sections = group([
      { section_id: "sec-1", type: "heading", text: "## First", page: 1 },
      { section_id: "sec-1", type: "heading", text: "Subheading" },
      { section_id: "sec-1", type: "paragraph", text: "Body" },
      { section_id: "sec-2", type: "heading", text: "Next", page: 2 },
    ]);
    expect(sections.map((s) => [s.sourceId, s.title, s.blocks.length, s.page])).toEqual([
      ["sec-1", "First", 3, "1"],
      ["sec-2", "Next", 1, "2"],
    ]);
  });

  it("falls back to headings and preserves the preamble and untitled documents", () => {
    const sections = group([
      { type: "paragraph", text: "Preamble" },
      { type: "heading", text: "First" },
      { type: "paragraph", text: "Body" },
      { type: "heading", text: "Second" },
    ]);
    expect(sections.map((s) => s.blocks.length)).toEqual([1, 2, 1]);
    expect(sections.flatMap((s) => s.blocks.map((b) => b.id))).toEqual(["b0", "b1", "b2", "b3"]);
    expect(group([{ text: "Body" }])).toHaveLength(1);
    expect(group([])).toEqual([]);
  });

  it("does not reorder noncontiguous section IDs or conflate their collapse state", () => {
    const sections = group([{ section_id: "a" }, { section_id: "b" }, { section_id: "a" }]);
    expect(sections.map((s) => s.sourceId)).toEqual(["a", "b", "a"]);
    expect(new Set(sections.map((s) => s.id)).size).toBe(3);
  });
});
