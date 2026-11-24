import { describe, expect, it } from "vitest";
import { buildExtractionModel } from "../model";
import { applyBlockTextEdits, updateBlockTextEdit } from "./block-edits";

function sourceModel() {
  return buildExtractionModel({
    run_id: "extract-run",
    input_name: "sample.pdf",
    document: JSON.stringify({
      sections: [
        { sec_id: "sec-0001", title: "원래 제목", block_range: ["block-0001", "block-0001"] },
        { sec_id: "sec-0002", title: null, block_range: ["block-0002", "block-0002"] },
      ],
    }),
    blocks: [
      {
        block_id: "block-0001",
        type: "paragraph",
        text: "Original text",
        page: 2,
        bbox: [10, 20, 100, 200],
        confidence: 0.8,
        review: { status: "yellow", reason: "텍스트 확인 필요" },
      },
      { block_id: "block-0002", type: "paragraph", text: "Other text" },
    ]
      .map((block) => JSON.stringify(block))
      .join("\n"),
  });
}

describe("local block text edits", () => {
  it("updates displayed text and selection lookup without mutating the source or bbox", () => {
    const source = sourceModel();
    const original = source.blocks[0];
    const edits = updateBlockTextEdit(new Map(), original, "**Corrected** text");
    const model = applyBlockTextEdits(source, edits);

    expect(model.blocks[0]).toEqual({ ...original, text: "**Corrected** text" });
    expect(model.blockById.get(original.id)).toBe(model.blocks[0]);
    expect(model.blocks[0].bbox).toBe(original.bbox);
    expect(model.blocks[0].auto).toBe(original.auto);
    expect(model.sections[0].blocks[0]).toBe(model.blocks[0]);
    expect(model.blocks[1]).toBe(source.blocks[1]);
    expect(source.blockById.get(original.id)?.text).toBe("Original text");
  });

  it("keeps an intentionally empty edit", () => {
    const source = sourceModel();
    const edits = updateBlockTextEdit(new Map(), source.blocks[0], "");
    expect(applyBlockTextEdits(source, edits).blocks[0].text).toBe("");
    expect(edits.has("block-0001")).toBe(true);
  });

  it("removes the edit when restoring the original text and preserves other edits", () => {
    const source = sourceModel();
    const edits = new Map([
      ["block-0001", "Edited first"],
      ["block-0002", "Edited second"],
    ]);
    const restored = updateBlockTextEdit(edits, source.blocks[0], source.blocks[0].text);
    expect(restored.has("block-0001")).toBe(false);
    expect(restored.get("block-0002")).toBe("Edited second");
    expect(edits.get("block-0001")).toBe("Edited first");
    expect(applyBlockTextEdits(source, restored).blocks[0]).toBe(source.blocks[0]);
  });
});
