import { describe, expect, it } from "vitest";

import { parseMarkdown } from "./markdown/markdown";
import { buildExtractionModel, sourceFileType } from "./model";

describe("recorded review status", () => {
  const block = (review: object | undefined, confidence: number) =>
    buildExtractionModel({
      run_id: "run-x",
      blocks: JSON.stringify({ block_id: "block-0001", text: "content", confidence, review }),
    }).blocks[0];

  it("uses review.status even when confidence suggests another status", () => {
    expect(block({ status: "red" }, 1).auto).toEqual({ status: "red", basis: "recorded" });
    expect(block({ status: "green" }, 0.1).auto).toEqual({ status: "green", basis: "recorded" });
  });

  it("keeps a missing review.status unknown regardless of confidence", () => {
    expect(block(undefined, 1).auto).toEqual({ status: null, basis: "none" });
  });
});
describe("block document source", () => {
  it("uses blocks.jsonl text in document order without document.json", () => {
    const model = buildExtractionModel({
      run_id: "run-x",
      blocks: [
        { block_id: "block-0001", text: "First paragraph" },
        { block_id: "block-0002", text: "Second paragraph" },
      ]
        .map((block) => JSON.stringify(block))
        .join("\n"),
    });
    expect(model.blocks.map((block) => block.text)).toEqual([
      "First paragraph",
      "Second paragraph",
    ]);
    expect(model.dataWarnings.some((warning) => warning.message.includes("document.json"))).toBe(
      false,
    );
  });
});

describe("extraction source file type", () => {
  it.each([
    ["s3://ardp/input/issue.md", "Wifi information does not include 5GHz range", "md"],
    ["s3://ardp/input/issue.md", "display.pdf", "md"],
    [undefined, "source.pdf", "pdf"],
    ["s3://ardp/archive.md/source", "extensionless document", null],
    ["s3://ardp/archive.pdf/", "extensionless document", null],
  ])("resolves %s with display name %s to %s", (inputUri, inputName, fileType) => {
    expect(sourceFileType(inputUri, inputName)).toBe(fileType);
  });
});

describe("markdown block links", () => {
  it("keeps source text and extracts block markers from the library syntax tree", () => {
    const [segment] = parseMarkdown(
      "<!-- sec-0003 block-0036 -->\n<script>alert(1)</script>a<br>b",
    );
    expect(segment.blockIds).toEqual(["block-0036"]);
    expect(segment.unknownTokens).toEqual([]);
    expect(segment.content).toBe("\n<script>alert(1)</script>a<br>b");
  });
  it("does not treat marker text inside fenced code as a block link", () => {
    const [segment] = parseMarkdown("~~~html\n<!-- block-0036 -->\n~~~");
    expect(segment.blockIds).toEqual([]);
    expect(segment.content).toContain("<!-- block-0036 -->");
  });
});
