import { readFileSync } from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";

import type { ExtractionFiles } from "@/lib/api/extractions";

import { parseMarkdown } from "./markdown/markdown";
import { buildExtractionModel } from "./model";

const SAMPLES = path.resolve(process.cwd(), "../../../tools/samples/extractor");

function sample(name: string): ExtractionFiles {
  const read = (file: string) => readFileSync(path.join(SAMPLES, name, file), "utf8");
  return {
    run_id: `run-${name}`,
    markdown: read("extracted.md"),
    blocks: read("blocks.jsonl"),
    manifest: read("구성명세.json"),
  };
}

describe.each(["travel-hwp", "tour-hwpx", "aoi-xlsm", "xcal5-docx"])("sample %s", (name) => {
  const files = sample(name);
  const model = buildExtractionModel(files);
  const lines =
    typeof files.blocks === "string"
      ? files.blocks.split("\n").filter((line) => line.trim()).length
      : 0;

  it("keeps every block from blocks.jsonl in document order", () => {
    expect(model.blocks).toHaveLength(lines);
    expect(model.blocks.every((block, index) => block.order === index)).toBe(true);
  });

  it("links MD segments and blocks consistently", () => {
    for (const block of model.blocks) {
      if (block.segmentIndex !== null) {
        expect(model.segments[block.segmentIndex].blockIds).toContain(block.id);
      }
    }
    for (const segment of model.segments) {
      for (const id of segment.blockIds) expect(model.blockById.has(id)).toBe(true);
    }
  });

  it("accepts section ids in MD comments without reporting them", () => {
    expect(model.segments.every((segment) => segment.unknownTokens.length === 0)).toBe(true);
  });
});

describe("sample specifics", () => {
  it("hwp: anchor location and non-original rendering", () => {
    const model = buildExtractionModel(sample("travel-hwp"));
    const block = model.blockById.get("block-0004")!;
    expect(block.location).toEqual([{ label: "앵커", value: "L6" }]);
    expect(model.renderIsOriginal).toBe(false);
  });

  it("xlsm: table header and sheet location", () => {
    const model = buildExtractionModel(sample("aoi-xlsm"));
    const table = model.blocks.find((block) => block.table?.header)!;
    expect(table.table!.header!.length).toBeGreaterThan(1);
    expect(table.location.map((entry) => entry.label)).toEqual(["시트", "셀 범위"]);
  });

  it("hwpx: processing warning without a block", () => {
    const model = buildExtractionModel(sample("tour-hwpx"));
    expect(model.processingWarnings[0].message).toContain("heading 0건");
    expect(model.blocks[0].location[0].label).toBe("앵커");
  });

  it("docx: block reasons and generated content without validation report", () => {
    const model = buildExtractionModel(sample("xcal5-docx"));
    const generated = model.blocks.filter((block) => block.generated);
    expect(generated.length).toBeGreaterThan(0);
    expect(generated.every((block) => block.target)).toBe(true);
    expect(generated.every((block) => block.reasons.some((reason) => reason.kind === "ai"))).toBe(
      true,
    );

    // 레이아웃 점수만 낮은 블록. 텍스트 문제가 아니라 분류 문제
    const layout = model.blockById.get("block-0008")!;
    expect(layout.reasons.map((reason) => reason.kind)).toEqual(["structure"]);
    expect(layout.location).toEqual([{ label: "페이지", value: "3" }]);
    expect(layout.bbox).toHaveLength(4);

    const messages = model.dataWarnings.map((warning) => warning.message);
    expect(messages.some((message) => message.includes("validation_report"))).toBe(false);
    expect(model.processingWarnings.some((warning) => warning.page !== null)).toBe(true);
  });
});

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
