import { describe, expect, it } from "vitest";
import { buildExtractionModel } from "./model";
import { extractionSectionTitle } from "./sections";

function model(rows: Record<string, unknown>[], sections?: unknown) {
  return buildExtractionModel({
    run_id: "test",
    blocks: rows.map((row, i) => JSON.stringify({ block_id: `b${i}`, ...row })).join("\n"),
    document: sections === undefined ? undefined : JSON.stringify({ sections }),
  });
}

describe("document section display", () => {
  it("displays every supplied section and its title, including the whole-document section", () => {
    const result = model(
      [
        { type: "heading", text: "Parent", page: 1 },
        { type: "heading", text: "Child" },
        { type: "footer", text: "Footer", section_id: "recorded-id" },
        { type: "paragraph", text: "Body" },
      ],
      [
        { section_id: "sec-0000", title: null, block_range: ["b0", "b3"] },
        { section_id: "sec-0003", title: "  Recorded title  ", block_range: ["b0", "b2"] },
        { section_id: "sec-0004", title: null, block_range: ["b3", "b3"] },
      ],
    );
    expect(result.sections.map((s) => [s.id, s.title, s.blocks.map((b) => b.id)])).toEqual([
      ["sec-0000", null, ["b0", "b1", "b2", "b3"]],
      ["sec-0003", "  Recorded title  ", ["b0", "b1", "b2"]],
      ["sec-0004", null, ["b3"]],
    ]);
    expect(result.blocks[2].sectionId).toBe("recorded-id");
    expect(result.dataWarnings).toEqual([]);
    expect(extractionSectionTitle(result.sections[2])).toBe("sec-0004");
  });

  it("does not generate sections or titles when they are absent", () => {
    for (const sections of [undefined, []]) {
      const result = model([{ type: "heading", text: "Title" }, { text: "Body" }], sections);
      expect(result.sections).toEqual([]);
      expect(result.blocks.map((b) => b.text)).toEqual(["Title", "Body"]);
    }
  });

  it("keeps the supplied section order without rejecting or filling gaps", () => {
    const result = model(
      [{ text: "First" }, { text: "Outside" }, { text: "Last" }],
      [
        { section_id: "last", title: "Last", block_range: ["b2", "b2"] },
        { section_id: "first", title: "First", block_range: ["b0", "b0"] },
      ],
    );
    expect(result.sections.map((s) => s.id)).toEqual(["last", "first"]);
    expect(result.sections.map((s) => s.blocks.map((b) => b.id))).toEqual([["b2"], ["b0"]]);
    expect(result.blocks).toHaveLength(3);
    expect(result.dataWarnings).toEqual([]);
  });
});
