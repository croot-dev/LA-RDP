import { createElement, type ComponentProps } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { estimateMarkdownHeight, LazyRender } from "./lazy-render";

describe("lazy render", () => {
  it("renders children immediately without IntersectionObserver", () => {
    const html = renderToStaticMarkup(
      createElement(
        LazyRender,
        { estimatedHeight: 100 } as ComponentProps<typeof LazyRender>,
        createElement("p", null, "본문"),
      ),
    );
    expect(html).toBe("<p>본문</p>");
  });

  it("estimates table rows without the separator including rows beyond the former table height limit", () => {
    const table = (rows: number) =>
      ["| A | B |", "|---|---|", ...Array.from({ length: rows }, () => "| 1 | 2 |")].join("\n");
    // 헤더 1행 + 본문 2행, 텍스트 줄이 없어도 최소 한 줄
    expect(estimateMarkdownHeight(table(2))).toBe(3 * 29 + 24);
    expect(estimateMarkdownHeight(table(100))).toBe(101 * 29 + 24);
  });

  it("estimates wrapped text lines", () => {
    expect(estimateMarkdownHeight("짧은 줄\n\n" + "가".repeat(130))).toBe(4 * 24);
  });
});
