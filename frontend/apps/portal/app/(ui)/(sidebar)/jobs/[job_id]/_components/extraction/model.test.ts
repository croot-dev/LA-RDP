import { readFileSync } from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";

import { saveReview } from "@/app/api/mock/extractor/review-store";
import type { BlockReview, ExtractionFiles } from "@/lib/api/extractions";

import { parseMarkdown } from "./markdown";
import {
  applyConfidenceThresholds,
  buildExtractionModel,
  classifyReason,
  nextReviewTarget,
  reviewProgress,
} from "./model";

const SAMPLES = path.resolve(process.cwd(), "../../../tools/samples/extractor");

function sample(name: string): ExtractionFiles {
  const read = (file: string) => readFileSync(path.join(SAMPLES, name, file), "utf8");
  return {
    run_id: `run-${name}`,
    markdown: read("extracted.md"),
    document: read("document.json"),
    blocks: read("blocks.jsonl"),
    manifest: read("구성명세.json"),
  };
}

function reviewMap(...reviews: BlockReview[]) {
  return new Map(reviews.map((review) => [review.block_id, review]));
}

function review(blockId: string, status: BlockReview["status"]): BlockReview {
  return {
    block_id: blockId,
    status,
    edited_text: null,
    edited_type: null,
    reason: null,
    reviewer: "tester",
    reviewed_at: "2026-10-02T00:00:00Z",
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

describe("screen confidence thresholds", () => {
  const base = (block: object): ExtractionFiles => ({
    run_id: "run-x",
    input_name: "source.pdf",
    markdown: "<!-- sec-0001 block-0001 -->\n## 제목\n\n<!-- block-0009 -->\n없는 블록",
    document: JSON.stringify({ document_id: "doc" }),
    blocks: JSON.stringify({ block_id: "block-0001", text: "제목", ...block }),
  });
  const thresholds = { greenMin: 0.85, yellowMin: 0.5 };

  it("keeps AI generated content as a target even at confidence 1.00", () => {
    const source = buildExtractionModel(
      base({ epistemic_status: "generated", confidence: 1, review: { status: "green" } }),
    );
    const model = applyConfidenceThresholds(source, thresholds);
    expect(model.blocks[0].target).toBe(true);
    expect(model.blocks[0].reasons[0].kind).toBe("ai");
  });

  it("updates confidence classification without overwriting original status or reparsing source", () => {
    const source = buildExtractionModel(
      base({ confidence: 0.6, review: { status: "red", reason: "OCR 확인 필요" } }),
    );
    const strict = applyConfidenceThresholds(source, thresholds);
    const relaxed = applyConfidenceThresholds(source, { yellowMin: 0.2, greenMin: 0.4 });
    expect(strict.blocks[0].auto).toEqual({ status: "yellow", basis: "confidence" });
    expect(relaxed.blocks[0].auto.status).toBe("green");
    expect(relaxed.blocks[0].recordedAuto.status).toBe("red");
    expect(relaxed.blocks[0].target).toBe(true);
    expect(source.blocks[0].auto.status).toBe("red");
    expect(relaxed.segments).toBe(source.segments);
    expect(relaxed.blocks[0].reasons).toEqual(source.blocks[0].reasons);
  });

  it("reclassifies unrecorded blocks and keeps missing scores unknown", () => {
    const source = buildExtractionModel(base({ confidence: 0.6 }));
    expect(applyConfidenceThresholds(source, thresholds).blocks[0].target).toBe(true);
    expect(
      applyConfidenceThresholds(source, { yellowMin: 0.2, greenMin: 0.4 }).blocks[0].target,
    ).toBe(false);
    const missing = applyConfidenceThresholds(
      buildExtractionModel(base({ review: { status: "yellow" } })),
      thresholds,
    );
    expect(missing.blocks[0].auto).toEqual({ status: null, basis: "none" });
    expect(missing.blocks[0].target).toBe(true);
  });

  it("does not accumulate derived reasons when thresholds are applied again", () => {
    const source = buildExtractionModel(base({ confidence: 0.1 }));
    const once = applyConfidenceThresholds(source, thresholds);
    const twice = applyConfidenceThresholds(once, thresholds);
    expect(twice.blocks[0].reasons).toEqual(once.blocks[0].reasons);
  });

  it("classifies a geometric heading guess as structure, not text", () => {
    expect(classifyReason("제목 판정이 기하 추정임")).toBe("structure");
    expect(classifyReason("알 수 없는 사유")).toBe("other");
  });

  it("reports unknown MD ids and invalid confidence, and preserves source file name", () => {
    const model = buildExtractionModel(base({ confidence: 1.2, review: { status: "green" } }));
    const messages = model.dataWarnings.map((warning) => warning.message);
    expect(messages.some((message) => message.includes("block-0009"))).toBe(true);
    expect(messages.some((message) => message.includes("0~1"))).toBe(true);
    expect(messages.some((message) => message.includes("validation_report"))).toBe(false);
    expect(model.blocks[0].confidence).toBeNull();
    expect(model.documentName).toBe("source.pdf");
  });

  it("handles corrupt lines, duplicate ids and missing block ids independently", () => {
    const model = buildExtractionModel({
      run_id: "run-x",
      blocks:
        '{"block_id":"a","text":"first"}\ninvalid\n{"text":"no id"}\n{"block_id":"a","text":"second"}',
    });
    expect(model.blocks.map((block) => block.text)).toEqual(["first"]);
    expect(model.dataWarnings).toHaveLength(3);
  });
});

describe("user review", () => {
  const model = buildExtractionModel(sample("xcal5-docx"));
  const targets = model.blocks.filter((block) => block.target);

  it("does not count held blocks as done", () => {
    const reviews = reviewMap(review(targets[0].id, "confirmed"), review(targets[1].id, "held"));
    expect(reviewProgress(model.blocks, reviews)).toEqual({
      targets: targets.length,
      done: 1,
      held: 1,
    });
  });

  it("moves to the next unfinished target in document order", () => {
    const reviews = reviewMap(review(targets[1].id, "edited"));
    expect(nextReviewTarget(model.blocks, reviews, targets[0].id)!.id).toBe(targets[2].id);
    expect(nextReviewTarget(model.blocks, reviews, null)!.id).toBe(targets[0].id);
  });

  it("stores edits separately and rejects an edit without changes", () => {
    expect(saveReview("run-store", "block-0001", { status: "edited" })).toEqual(
      expect.stringContaining("수정 시"),
    );
    const saved = saveReview("run-store", "block-0001", {
      status: "edited",
      edited_text: "고친 내용",
      reason: "오탈자",
    });
    expect(saved).toMatchObject({ status: "edited", edited_text: "고친 내용", reason: "오탈자" });
  });
});

describe("markdown", () => {
  it("keeps HTML as text and hides id comments", () => {
    const [segment] = parseMarkdown(
      "<!-- sec-0003 block-0036 -->\n<script>alert(1)</script>a<br>b",
    );
    expect(segment.blockIds).toEqual(["block-0036"]);
    expect(segment.unknownTokens).toEqual([]);
    expect(segment.nodes).toEqual([{ kind: "paragraph", text: "<script>alert(1)</script>a\nb" }]);
  });

  it("parses tables with escaped pipes", () => {
    const [segment] = parseMarkdown("| a | b \\| c |\n|---|---|\n| 1 | 2 |");
    expect(segment.nodes[0]).toEqual({ kind: "table", header: ["a", "b | c"], rows: [["1", "2"]] });
  });
});
