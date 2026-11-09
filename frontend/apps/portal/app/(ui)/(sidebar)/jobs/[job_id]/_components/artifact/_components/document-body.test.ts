import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { DocumentBody } from "./document-body";

describe("shared document body", () => {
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
