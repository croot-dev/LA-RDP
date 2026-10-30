import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { buildExtractionModel } from "../model";
import { SourceMarkdown } from "./source-markdown";
import { SourceTextDocument } from "./source-text-document";
import { mapSourceText } from "./text-source";

function mappingOf(text: string, blockTexts: string[]) {
  const blocks = buildExtractionModel({
    run_id: "run",
    blocks: blockTexts
      .map((text, i) => JSON.stringify({ block_id: `block-${i + 1}`, text }))
      .join("\n"),
  }).blocks;
  return mapSourceText(text, blocks);
}

function render(text: string, blockTexts: string[] = [], selectedBlockId: string | null = null) {
  const client = new QueryClient();
  const html = renderToStaticMarkup(
    createElement(
      QueryClientProvider,
      { client },
      createElement(SourceMarkdown, {
        jobId: 7,
        runId: "run",
        sourceUri: "s3://bucket/inputs/readme.md",
        text,
        mapping: mappingOf(text, blockTexts),
        selectedBlockId,
        selectionVersion: 0,
        onSelectBlock: () => undefined,
      }),
    ),
  );
  const queries = client
    .getQueryCache()
    .getAll()
    .map((query) => ({ key: query.queryKey, status: query.state.fetchStatus }));
  client.clear();
  return { html, queries };
}

describe("rendered Markdown original", () => {
  it("keeps continuous Markdown with inline selection and no visible block labels", () => {
    const { html } = render("# Title\n\nalpha beta", ["Title", "alpha", "beta"], "block-3");
    expect(html).toContain('<h1><span data-source-block="block-1"');
    expect(html).toContain('data-source-block="block-2"');
    expect(html).toContain('data-source-block="block-3" data-source-selected="true"');
    expect(html).toContain('aria-description="추출 결과의 해당 블록으로 이동" aria-pressed="true"');
    expect(html).not.toContain('aria-label="block-');
    expect(html).not.toContain("data-source-row");
    expect(html).not.toContain("data-source-section");
    expect(html).not.toContain("<button");
    expect(html).not.toContain('role="status"');
    expect(html.replace(/<[^>]+>/g, "")).toBe("Title\nalpha beta");
  });

  it("preserves emphasis, list structure and code while mapping their text", () => {
    const { html } = render("first **bold** last\n\n- alpha\n- beta\n\n```ts\nconst x = 1;\n```", [
      "first **bold** last",
      "alpha",
      "beta",
      "const x = 1;",
    ]);
    expect(html).toContain('<strong><span data-source-block="block-1"');
    expect(html).toContain('<li><span data-source-block="block-2"');
    expect(html).toContain('<li><span data-source-block="block-3"');
    expect(html).toContain('<pre><code class="language-ts"><span data-source-block="block-4"');
    expect(html).not.toContain("data-source-section");
  });

  it("maps reordered blocks in one paragraph to their own words", () => {
    const { html } = render("alpha beta", ["beta", "alpha"], "block-1");
    expect(html).toMatch(
      /data-source-block="block-2"[^>]*>alpha<\/span> <span data-source-block="block-1"/,
    );
    expect(html).toMatch(/data-source-selected="true"[^>]*>beta<\/span>/);
  });

  it("highlights mapped link text without stealing the file link action", () => {
    const { html } = render("[자료](files/document.pdf)", ["자료"], "block-1");
    expect(html).toContain('data-source-block="block-1" data-source-selected="true"');
    expect(html).not.toContain('role="button"');
    expect(html).toContain('<button type="button"');
    expect(html).not.toContain('aria-label="block-1 추출 블록으로 이동"');
    const fileButton = html.match(
      /<button type="button"[^>]*class="text-primary[\s\S]*?<\/button>/,
    )?.[0];
    expect(fileButton).toContain('data-source-block="block-1"');
    expect(fileButton).not.toContain('aria-label="block-1 추출 블록으로 이동"');
  });

  it("keeps raw-text mapping when block details are hidden", () => {
    const html = renderToStaticMarkup(
      createElement(SourceTextDocument, {
        mapping: mappingOf("# Title", ["Title"]),
        selectedBlockId: "block-1",
        selectionVersion: 0,
        onSelectBlock: () => undefined,
        showBlockDetails: false,
      }),
    );
    expect(html).toContain('aria-label="block-1 추출 블록으로 이동" aria-pressed="true"');
    expect(html).not.toContain('title="block-1"');
    expect(html).not.toContain('role="status"');
    expect(html).not.toContain("원본 위치로 이동");
  });

  it("renders headings, emphasis, lists, tables and fenced code without requiring a mapped block", () => {
    const { html } = render(
      "# 제목\n\n**강조**와 *기울임*\n\n1. 하나\n2. 둘\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n```ts\nconst x = 1;\n```",
    );
    for (const tag of ["h1", "strong", "em", "ol", "table", "pre"])
      expect(html).toContain(`<${tag}`);
    expect(html).toContain("const x = 1;");
  });

  it("renders the original paragraph without block labels or selection controls", () => {
    const { html } = render("alpha beta");
    expect(html).not.toContain("data-source-block");
    expect(html).not.toContain("<button");
    expect(html).toContain("<p>alpha beta</p>");
    expect(html).not.toContain('role="status"');
  });

  it("preserves unmapped text, nested lists, tables, code and footnotes without row containers", () => {
    const { html } = render(
      "unmapped introduction\n\n- alpha\n  - nested\n- beta\n\n| key | value |\n|---|---|\n| cell | 1 |\n\n```txt\nuntouched code\n```\n\n[reference][file] and note[^one]\n\n[file]: files/readme.pdf\n[^one]: original footnote\n\nunmapped ending",
      ["alpha", "nested", "cell", "original footnote"],
    );
    expect(html).toContain("<p>unmapped introduction</p>");
    expect(html).toContain("<p>unmapped ending</p>");
    expect(html).toMatch(/<ul>\n<li>[\s\S]*?<ul>\n<li>[\s\S]*?nested/);
    expect(html).toContain("<table>");
    expect(html).toContain("<thead>");
    expect(html).toContain("<tbody>");
    expect(html).toContain('<pre><code class="language-txt">untouched code\n</code></pre>');
    expect(html).toContain('href="#user-content-fn-one"');
    expect(html).toContain("original footnote");
    expect(html).not.toContain("[reference][file]");
    expect(html).not.toContain('href="files/readme.pdf"');
    expect(html).not.toContain("data-source-row");
    expect(html).not.toContain('aria-label="block-');
  });

  it("keeps document-wide reference links, footnotes and code fences intact", () => {
    const { html } = render(
      "# Title\n\n[자료][ref] and a note[^one]\n\n```txt\n# not a heading\n```\n\n[ref]: files/document.pdf\n[^one]: note content",
    );
    expect(html).toContain("<h1>Title</h1>");
    expect(html).toContain('href="#user-content-fn-one"');
    expect(html).toContain("note content");
    expect(html).toContain('class="language-txt"># not a heading');
    expect(html).not.toContain("[자료][ref]");
    expect(html).not.toContain('href="files/document.pdf"');
  });

  it("uses the original directory for lazy relative images", () => {
    const { html, queries } = render("![그림](images/figure.png)");
    expect(html).toContain("이미지 로딩 대기");
    expect(queries).toContainEqual({
      key: ["storage-file-url", "s3://bucket/inputs/images/figure.png"],
      status: "idle",
    });
    expect(queries.every((query) => query.status === "idle")).toBe(true);
  });

  it("renders absolute S3 file links as download actions", () => {
    const { html } = render("[자료](s3://bucket/documents/readme.pdf)");
    expect(html).toContain('type="button"');
    expect(html).not.toContain('href="s3:');
  });

  it("does not execute embedded HTML or unsafe links", () => {
    const { html } = render(
      "<script>alert(1)</script>\n\n[x](javascript:alert)\n\n![x](data:text/html,unsafe)",
    );
    expect(html).not.toContain("<script>");
    expect(html).not.toContain('href="javascript:');
    expect(html).not.toContain('src="data:');
  });
});
