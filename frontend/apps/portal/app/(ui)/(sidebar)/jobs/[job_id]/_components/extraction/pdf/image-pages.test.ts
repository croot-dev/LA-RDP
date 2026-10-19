import { describe, expect, it } from "vitest";
import { imageBoxStyle, pageImageFile } from "./image-pages";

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
