import { describe, expect, it } from "vitest";

import { parseMarkdown } from "./markdown/markdown";
import { buildExtractionModel } from "./model";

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
      input_name: "source.pdf",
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
    expect(model.documentName).toBe("source.pdf");
    expect(model.fileType).toBe("pdf");
    expect(model.dataWarnings.some((warning) => warning.message.includes("document.json"))).toBe(
      false,
    );
  });
});

describe("extraction source file type", () => {
  it("recognizes an extensionless display title from the actual Markdown input URI", () => {
    const title = "XCAL Mobile Lite - Wifi information does not include 5GHz range";
    const model = buildExtractionModel({
      run_id: "8af994a5-ebe5-5033-a613-60f40676d472",
      input_name: title,
      input_uri: "s3://ardp/job/252/3/00ab95d6-8049-57de-bf7a-c34286ed26a9/issue.md",
    });

    expect(model.fileType).toBe("md");
    expect(model.documentName).toBe(title);
  });

  it.each([
    ["display.pdf", "s3://ardp/input/issue.md", "md"],
    ["display.md", "s3://ardp/input/source.pdf", "pdf"],
  ])("prefers the actual input URI over %s", (inputName, inputUri, fileType) => {
    const model = buildExtractionModel({
      run_id: "run-source",
      input_name: inputName,
      input_uri: inputUri,
    });

    expect(model.fileType).toBe(fileType);
    expect(model.documentName).toBe(inputName);
  });

  it.each([
    ["source.pdf", "pdf"],
    ["readme.md", "md"],
  ])("keeps the %s fallback when the input URI is unavailable", (inputName, fileType) => {
    expect(buildExtractionModel({ run_id: "run-source", input_name: inputName }).fileType).toBe(
      fileType,
    );
  });

  it.each(["s3://ardp/archive.md/source", "s3://ardp/archive.pdf/"])(
    "does not infer a file extension from a directory in %s",
    (inputUri) => {
      const model = buildExtractionModel({
        run_id: "run-source",
        input_name: "extensionless document",
        input_uri: inputUri,
      });

      expect(model.fileType).toBeNull();
    },
  );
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
