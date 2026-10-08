import { describe, expect, it } from "vitest";
import { resolveMarkdownFile } from "./markdown-links";
describe("Markdown relative file references", () => {
  it("resolves paths against the downloaded MD directory", () => {
    expect(resolveMarkdownFile("./images/a%20b.png")).toEqual({
      filename: "data/extract/images/a b.png",
      fragment: "",
    });
    expect(resolveMarkdownFile("../images/한글.png")).toEqual({
      filename: "data/images/한글.png",
      fragment: "",
    });
    expect(resolveMarkdownFile("/data/extract/a.pdf#page=2")).toEqual({
      filename: "data/extract/a.pdf",
      fragment: "#page=2",
    });
  });
  it("keeps external URLs and document anchors outside the download API", () => {
    for (const href of [
      "",
      "#part",
      // eslint-disable-next-line no-restricted-syntax -- 외부 링크 분류를 검증하는 테스트 입력.
      "https://example.test/a.png",
      "//example.test/a.png",
      "mailto:user@example.test",
    ])
      expect(resolveMarkdownFile(href)).toBeNull();
  });
  it("rejects encoded traversal and malformed paths", () => {
    expect(() => resolveMarkdownFile("images/%2e%2e%2fa.png")).toThrow();
    expect(() => resolveMarkdownFile("images/%E0%A4%A.png")).toThrow();
  });
});
