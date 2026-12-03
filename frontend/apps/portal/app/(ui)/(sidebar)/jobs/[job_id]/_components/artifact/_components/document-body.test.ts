import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { DocumentBody } from "./document-body";

describe("shared document body", () => {
  it("routes Mermaid fences to the viewer with selectable diagram and text modes", () => {
    const html = renderToStaticMarkup(
      createElement(DocumentBody, {
        mode: "rendered",
        text: "```mermaid\nflowchart LR\n  A --> B\n```",
      }),
    );
    expect(html).toContain("Mermaid 보기");
    expect(html).toContain("텍스트 보기");
    expect(html).not.toContain("A --&gt; B");
    expect(html).not.toContain('class="language-mermaid"');
  });
  it("keeps ordinary code fences and inline code as code", () => {
    const html = renderToStaticMarkup(
      createElement(DocumentBody, {
        mode: "rendered",
        text: "`mermaid`\n\n```js\nconst a = 1;\n```",
      }),
    );
    expect(html).toContain("<code>mermaid</code>");
    expect(html).toContain('<pre><code class="language-js">');
    expect(html).not.toContain("Mermaid 보기");
  });
  it("renders headings and GFM tables in document mode", () => {
    const html = renderToStaticMarkup(
      createElement(DocumentBody, {
        mode: "rendered",
        text: "# Title\n\n| A | B |\n|---|---|\n| 1 | 2 |",
      }),
    );
    expect(html).toContain("<h1>Title</h1>");
    expect(html).toContain("<table>");
  });
  it("marks numeric cells for right alignment without native titles", () => {
    const html = renderToStaticMarkup(
      createElement(DocumentBody, {
        mode: "rendered",
        text: "| 항목 | 금액 |\n|---|---|\n| **긴** 설명 | 1,234.5 |\n| 비율 | 48.3% |\n| 날짜 | 2025.11.07 |",
      }),
    );
    expect(html).toContain("<td><strong>긴</strong> 설명</td>");
    expect(html).toContain('<td data-numeric="true">1,234.5</td>');
    expect(html).toContain('<td data-numeric="true">48.3%</td>');
    expect(html).toContain("<td>2025.11.07</td>");
    expect(html).not.toContain("title=");
  });
  it("shows untouched text rather than the generated block markdown in text mode", () => {
    const html = renderToStaticMarkup(
      createElement(DocumentBody, {
        mode: "text",
        text: "<script>raw</script>",
        markdown: "# Generated",
      }),
    );
    expect(html).toContain("&lt;script&gt;raw&lt;/script&gt;");
    expect(html).not.toContain("Generated");
  });
  it("preserves caller-supplied image resolution and prevents navigation links", () => {
    const html = renderToStaticMarkup(
      createElement(DocumentBody, {
        mode: "rendered",
        text: "![asset](relative.png)\n\n[read](https://example.com)",
        urlTransform: (url) => `https://assets.example/${url}`,
        components: { img: ({ src }) => createElement("span", { "data-image": src }) },
      }),
    );
    expect(html).toContain('data-image="https://assets.example/relative.png"');
    expect(html).toContain("read");
    expect(html).not.toContain("<a ");
  });
});
