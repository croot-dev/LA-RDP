import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { BlockView } from "../model";
import { BlockDocument } from "./block-document";

function render(text: string, client = new QueryClient()) {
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
        textEdits: new Map(),
        onStartEdit: () => {},
        onApplyText: () => {},
      }),
    ),
  );
}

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
  it("groups information and edit controls after the block content", () => {
    const html = render("Block content");
    const actions = html.slice(html.indexOf('aria-label="block-0001 작업"'));
    expect(html.indexOf('aria-label="block-0001 작업"')).toBeGreaterThan(
      html.indexOf("Block content"),
    );
    expect(actions).toContain("상세 정보");
    expect(actions).toContain('aria-label="block-0001 내용 수정"');
  });
});
