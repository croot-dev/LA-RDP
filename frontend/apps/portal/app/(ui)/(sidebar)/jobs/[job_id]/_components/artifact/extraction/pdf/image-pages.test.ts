import { describe, expect, it } from "vitest";
import { imageBoxStyle, pageImageFile, pageImageCount } from "./image-pages";

describe("page images", () => {
  it("names page images by zero-padded page number", () => {
    expect(pageImageFile(3)).toBe("images/page-0003.jpg");
    expect(pageImageFile(12345)).toBe("images/page-12345.jpg");
  });

  it("places a pixel bbox as a share of the image", () => {
    expect(imageBoxStyle([100, 200, 300, 600], 1000, 2000)).toEqual({
      left: "10%",
      top: "10%",
      width: "20%",
      height: "20%",
    });
  });

  it("rejects a bbox outside the image or with no area", () => {
    expect(imageBoxStyle([1000, 0, 1100, 10], 1000, 2000)).toBeNull();
    expect(imageBoxStyle([10, 10, 10, 20], 1000, 2000)).toBeNull();
    expect(imageBoxStyle([1, 2, 3], 1000, 2000)).toBeNull();
  });
});

describe("page image count", () => {
  it("reads the document page count", () => {
    expect(pageImageCount('{"pages":{"count":10}}')).toBe(10);
  });

  it.each([undefined, "", "broken", "null", "[]", "123", "{}", '{"pages":null}', '{"pages":[]}'])(
    "handles missing or malformed metadata: %s",
    (text) => {
      expect(pageImageCount(text)).toBeNull();
    },
  );

  it.each([0, -1, 1.5, Number.MAX_SAFE_INTEGER + 1, "10", null])(
    "rejects invalid page count %s",
    (count) => {
      expect(pageImageCount(JSON.stringify({ pages: { count } }))).toBeNull();
    },
  );
});
