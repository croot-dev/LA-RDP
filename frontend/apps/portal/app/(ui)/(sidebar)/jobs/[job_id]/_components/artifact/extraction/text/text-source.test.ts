import { describe, expect, it } from "vitest";
import { buildExtractionModel } from "../model";
import { isTextSource, mapSourceText, sourceTextLines, sourceTextSegments } from "./text-source";

function blocks(
  ...values: {
    text: string;
    location?: { anchor?: string; cell_range?: string };
    epistemic_status?: string;
  }[]
) {
  return buildExtractionModel({
    run_id: "extract-run",
    blocks: values
      .map((value, i) => JSON.stringify({ block_id: `block-${i + 1}`, ...value }))
      .join("\n"),
  }).blocks;
}

describe("text originals", () => {
  it.each(["md", "MD", "markdown", "txt", "csv", "tsv", "json", "jsonl", "xml", "yaml"])(
    "supports %s",
    (type) => {
      expect(isTextSource(type)).toBe(true);
    },
  );
  it.each([null, "pdf", "docx", "png", "xlsx"])("leaves %s to its own viewer", (type) => {
    expect(isTextSource(type)).toBe(false);
  });
  it("keeps empty lines, tabs and offsets for every newline convention", () => {
    expect(
      sourceTextLines("one\r\n\r\n\ttwo\rthree\n").map(({ text, start }) => ({ text, start })),
    ).toEqual([
      { text: "one", start: 0 },
      { text: "", start: 5 },
      { text: "\ttwo", start: 7 },
      { text: "three", start: 12 },
      { text: "", start: 18 },
    ]);
  });
});

describe("block to original mapping", () => {
  it("maps Markdown headings and multilingual paragraphs, preserving original offsets", () => {
    const source = "# 제목\r\n\r\n안녕 😀\r\n  세계\r\n";
    const mapped = mapSourceText(source, blocks({ text: "제목" }, { text: "안녕 😀 세계" }));
    expect(
      [...mapped.byBlockId.values()].map(({ start, end, startLine, endLine }) => [
        source.slice(start, end),
        startLine,
        endLine,
      ]),
    ).toEqual([
      ["제목", 0, 0],
      ["안녕 😀\r\n  세계", 2, 3],
    ]);
  });
  it("uses verified anchors to disambiguate repeated content", () => {
    const mapped = mapSourceText(
      "반복\n다른 내용\n반복",
      blocks({ text: "반복" }, { text: "반복", location: { anchor: "L3" } }),
    );
    expect(mapped.byBlockId.has("block-1")).toBe(false);
    expect(mapped.byBlockId.get("block-2")?.startLine).toBe(2);
  });
  it("does not trust anchors into extracted Markdown when the original content differs", () => {
    const mapped = mapSourceText(
      "원본 제목\n\n실제 본문",
      blocks({ text: "실제 본문", location: { anchor: "L1-L2" } }),
    );
    expect(mapped.byBlockId.get("block-1")?.startLine).toBe(2);
  });
  it("skips unsupported anchors, generated text, missing text and empty blocks", () => {
    const mapped = mapSourceText(
      "이미지 설명\n원문",
      blocks(
        { text: "이미지 설명", epistemic_status: "generated" },
        { text: "없는 내용", location: { anchor: "L2" } },
        { text: " " },
        { text: "원문", location: { anchor: "some-path" } },
      ),
    );
    expect([...mapped.byBlockId.keys()]).toEqual(["block-4"]);
  });
  it("matches raw CSV and JSON content without reformatting the original", () => {
    const csv = 'name,value\n"alpha",42\n';
    const json = '{"name":"alpha","value":42}';
    for (const source of [csv, json]) {
      const mapped = mapSourceText(source, blocks({ text: "alpha" }, { text: "42" }));
      expect(
        [...mapped.byBlockId.values()].map(({ start, end }) => source.slice(start, end)),
      ).toEqual(["alpha", "42"]);
    }
  });
  it("maps CSV table blocks by cell_range rows only when the first cells match", () => {
    const source = 'ts,level\n2026-01,INFO\n"2026-02",WARN\n2026-03,ERROR\n';
    const table = ([head, ...rest]: string[]) =>
      [`| ${head} | x |`, "|---|---|", ...rest.map((row) => `| ${row} | x |`)].join("\n");
    const mapped = mapSourceText(
      source,
      blocks(
        { text: table(["2026-01", "2026-02"]), location: { cell_range: "A2:B3" } },
        // 행 번호가 내용과 어긋나면 연결하지 않는다.
        { text: table(["2026-01", "2026-03"]), location: { cell_range: "A3:B4" } },
      ),
    );
    expect(mapped.byBlockId.get("block-1")).toMatchObject({ startLine: 1, endLine: 2 });
    expect(mapped.byBlockId.has("block-2")).toBe(false);
  });
  it("does not map substrings inside other words or overlapping blocks", () => {
    const mapped = mapSourceText(
      "abc 142\nhello world",
      blocks({ text: "bc" }, { text: "42" }, { text: "hello world" }, { text: "world" }),
    );
    expect([...mapped.byBlockId.keys()]).toEqual(["block-3"]);
  });
  it("uses document order only for display, not to guess ambiguous duplicates", () => {
    const mapped = mapSourceText("same\nsame", blocks({ text: "same" }, { text: "same" }));
    expect(mapped.byBlockId.size).toBe(0);
  });

  it("presents ranges in source order even when extraction blocks are reordered", () => {
    const mapped = mapSourceText("alpha beta", blocks({ text: "beta" }, { text: "alpha" }));
    expect(sourceTextSegments("alpha beta", 0, mapped.ranges)).toEqual([
      { text: "alpha", blockId: "block-2" },
      { text: " " },
      { text: "beta", blockId: "block-1" },
    ]);
    expect(mapped.lines[0].ranges).toEqual(mapped.ranges);
  });

  it("preserves indentation, Unicode and unmapped text around a block spanning lines", () => {
    const source = "# 시작: 안녕 😀\r\n\t세계! 끝";
    const mapped = mapSourceText(source, blocks({ text: "안녕 😀 세계" }));
    expect(
      mapped.lines.map((line) => sourceTextSegments(line.text, line.start, line.ranges)),
    ).toEqual([
      [{ text: "# 시작: " }, { text: "안녕 😀", blockId: "block-1" }],
      [{ text: "\t세계", blockId: "block-1" }, { text: "! 끝" }],
    ]);
    expect(
      sourceTextSegments(source, 0, mapped.ranges)
        .map(({ text }) => text)
        .join(""),
    ).toBe(source);
  });
});
