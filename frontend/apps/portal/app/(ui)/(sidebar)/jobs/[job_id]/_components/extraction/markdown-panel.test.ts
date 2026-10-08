import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { MarkdownPanel } from "./markdown-panel";
import { buildExtractionModel } from "./model";

function render(markdown: string, mode: "rendered" | "text") {
  const client = new QueryClient();
  const html = renderToStaticMarkup(
    createElement(
      QueryClientProvider,
      { client },
      createElement(MarkdownPanel, {
        model: buildExtractionModel({ run_id: "run", markdown }),
        mode,
        jobId: 7,
        selectedBlockId: null,
        scrollRequest: null,
        onSelectBlock: () => undefined,
      }),
    ),
  );
  client.clear();
  return html;
}

describe("Markdown display modes", () => {
  it("renders standard inline syntax, ordered lists and GFM tables using the library", () => {
    const html = render(
      "# Title\n\n**bold** and *italic*\n\n1. first\n2. second\n\n| a | b \\| c |\n|---|---|\n| 1 | 2 |",
      "rendered",
    );
    expect(html).toContain("<h1>Title</h1>");
    expect(html).toContain("<strong>bold</strong>");
    expect(html).toContain("<em>italic</em>");
    expect(html).toContain("<ol>");
    expect(html).toContain("<table>");
    expect(html).toContain("b | c");
  });
  it("shows the complete original text including comments without rendering Markdown", () => {
    const html = render("<!-- block-0001 -->\n# Title\n\n**bold**", "text");
    expect(html).toContain("&lt;!-- block-0001 --&gt;");
    expect(html).toContain("# Title");
    expect(html).toContain("**bold**");
    expect(html).not.toContain("<strong>");
  });
  it("keeps HTML inactive and rejects dangerous link destinations", () => {
    const html = render("<script>alert(1)</script>\n\n[x](javascript:alert(1))", "rendered");
    expect(html).not.toContain("<script>");
    expect(html).not.toContain('href="javascript:');
  });
});

describe("signed Markdown assets", () => {
  it("keeps relative images lazy and renders local file links as on-demand actions", () => {
    const client = new QueryClient();
    const html = renderToStaticMarkup(
      createElement(
        QueryClientProvider,
        { client },
        createElement(MarkdownPanel, {
          model: buildExtractionModel({
            run_id: "run",
            markdown: "![figure](images/a.png)\n\n[document](../a.pdf)",
          }),
          mode: "rendered",
          jobId: 7,
          selectedBlockId: null,
          scrollRequest: null,
          onSelectBlock: () => undefined,
        }),
      ),
    );
    expect(html).toContain("이미지 로딩 대기");
    expect(html).not.toContain("<img");
    expect(html).not.toContain('href="../a.pdf"');
    expect(html).toContain('type="button"');
    expect(html).toContain("document");
    expect(
      client
        .getQueryCache()
        .getAll()
        .every((query) => query.state.fetchStatus === "idle"),
    ).toBe(true);
    client.clear();
  });
});

describe("document-wide references", () => {
  it("resolves reference links defined in another block segment", () => {
    const html = render(
      "<!-- block-0001 -->\n[자료][ref]\n\n<!-- block-0002 -->\n[ref]: files/document.pdf",
      "rendered",
    );
    expect(html).not.toContain("[자료][ref]");
    expect(html).toContain('type="button"');
    expect(html).toContain("자료");
    expect(html).toContain('data-segment="0"');
    expect(html).toContain('data-segment="1"');
  });
  it("resolves reference images and footnotes across block markers", () => {
    const html = render(
      "<!-- block-0001 -->\n![figure][image]\n\nA note[^one]\n\n<!-- block-0002 -->\n[image]: images/a.png\n[^one]: footnote content",
      "rendered",
    );
    expect(html).not.toContain("![figure][image]");
    expect(html).toContain("이미지 로딩 대기");
    expect(html).toContain("footnote content");
    expect(html).toContain('href="#user-content-fn-one"');
  });
});
