import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { BlockView } from "../model";
import { BlockDocument } from "./block-document";

function render(text: string, client = new QueryClient(), overrides: Partial<BlockView> = {}) {
  const block: BlockView = {
    id: "block-0001",
    order: 0,
    type: "paragraph",
    text,
    generated: false,
    confidence: 1,
    source: { parser: null, model: null },
    location: [],
    bbox: null,
    table: null,
    auto: { status: "green", basis: "recorded" },
    reasons: [],
    target: false,
    segmentIndex: null,
    ...overrides,
  };
  return renderToStaticMarkup(
    createElement(
      QueryClientProvider,
      { client },
      createElement(BlockDocument, {
        jobId: 178,
        runId: "extraction-run",
        blocks: [block],
        mode: "rendered",
        selectedBlockId: null,
        detailBlockId: null,
        onSelectBlock: () => {},
        onOpenDetail: () => {},
        onStartEdit: () => {},
        onApplyText: () => {},
      }),
    ),
  );
}

describe("block types", () => {
  it.each([1, 2, 3, 4, 5, 6])("renders heading level %i", (level) => {
    const html = render("Title", undefined, { type: "heading", level });
    expect(html).toContain(`<h${level}>Title</h${level}>`);
  });

  it("uses h2 for a heading without a level", () => {
    expect(render("Title", undefined, { type: "heading" })).toContain("<h2>Title</h2>");
  });

  it("does not duplicate existing heading markers", () => {
    expect(render("## Title", undefined, { type: "heading", level: 1 })).toContain(
      "<h1>Title</h1>",
    );
  });

  it("keeps ordinary paragraphs as paragraphs", () => {
    expect(render("Body")).toContain("<p>Body</p>");
  });
});

describe("block markdown images", () => {
  it.each(["![image]()", "![image](javascript:alert)"])(
    "keeps alt text without an image element for %s",
    (markdown) => {
      const html = render(markdown);
      expect(html).not.toContain("<img");
      expect(html).toContain("<span>image</span>");
    },
  );

  it("renders images with a valid URL", () => {
    const html = render("![image](https://example.com/image.png)");
    expect(html).toContain('src="https://example.com/image.png"');
    expect(html).toContain('alt="image"');
  });

  it("resolves relative images against the extraction run instead of the page URL", () => {
    const client = new QueryClient();
    const html = render("![image](./images/a%20b.png)", client);
    expect(html).not.toContain("<img");
    expect(
      client.getQueryCache().find({
        queryKey: ["run-file-url", 178, "extraction-run", "images/a b.png"],
        exact: true,
      }),
    ).toBeDefined();
    client.clear();
  });

  it("preserves S3 image references for the storage download loader", () => {
    const client = new QueryClient();
    const html = render("![image](s3://ardp/job/178/3/source-run/files/a%20b.png)", client);
    expect(html).not.toContain("<img");
    expect(
      client.getQueryCache().find({
        queryKey: ["storage-file-url", "s3://ardp/job/178/3/source-run/files/a b.png"],
        exact: true,
      }),
    ).toBeDefined();
    client.clear();
  });
});

describe("block actions", () => {
  it("groups information and edit controls above the block content", () => {
    const html = render("Block content");
    const actions = html.slice(html.indexOf('aria-label="block-0001 작업"'));
    expect(html.indexOf('aria-label="block-0001 작업"')).toBeLessThan(
      html.indexOf("Block content"),
    );
    expect(actions).toContain("상세 정보");
    expect(actions).toContain('aria-label="block-0001 내용 수정"');
  });
});
