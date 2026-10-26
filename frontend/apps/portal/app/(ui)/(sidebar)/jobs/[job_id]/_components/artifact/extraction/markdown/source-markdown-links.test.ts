import { describe, expect, it } from "vitest";
import { resolveSourceMarkdownFile } from "./markdown-links";

const SOURCE = "s3://bucket/input/자료/100%/readme.md";
describe("original Markdown asset paths", () => {
  it("resolves images and files relative to the actual original, preserving literal source keys", () => {
    expect(resolveSourceMarkdownFile("./images/a%20b.png", SOURCE)).toEqual({
      filename: "input/자료/100%/images/a b.png",
      fragment: "",
      storageUri: "s3://bucket/input/자료/100%/images/a b.png",
    });
  });
  it("handles parent and bucket-root references and fragments", () => {
    expect(resolveSourceMarkdownFile("../manual.pdf#page=2", SOURCE)?.storageUri).toBe(
      "s3://bucket/input/자료/manual.pdf",
    );
    expect(resolveSourceMarkdownFile("/common/a.pdf#page=2", SOURCE)).toEqual({
      filename: "common/a.pdf",
      fragment: "#page=2",
      storageUri: "s3://bucket/common/a.pdf",
    });
  });
  it("handles explicit S3 destinations without rebasing them", () => {
    expect(resolveSourceMarkdownFile("s3://other/a%20b.pdf#page=1", SOURCE)).toEqual({
      filename: "a b.pdf",
      fragment: "#page=1",
      storageUri: "s3://other/a b.pdf",
    });
  });
  it("leaves document fragments and external protocols to the Markdown URL filter", () => {
    expect(resolveSourceMarkdownFile("#note", SOURCE)).toBeNull();
    expect(resolveSourceMarkdownFile("mailto:reader@example.com", SOURCE)).toBeNull();
    expect(resolveSourceMarkdownFile("//example.com/file", SOURCE)).toBeNull();
  });
  it.each(["../../../../escape.png", "images/%2Fescape.png", "%zz.png"])(
    "rejects invalid original-relative path %s",
    (href) => {
      expect(() => resolveSourceMarkdownFile(href, SOURCE)).toThrow();
    },
  );
});
