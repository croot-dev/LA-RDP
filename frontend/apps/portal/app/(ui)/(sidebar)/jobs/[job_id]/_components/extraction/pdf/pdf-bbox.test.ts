import { describe, expect, it } from "vitest";
import { bboxToViewportRect } from "./pdf-bbox";

type Viewport = Parameters<typeof bboxToViewportRect>[2];

describe("PDF bbox coordinates", () => {
  const view = [10, 20, 610, 820];
  const viewport = {
    convertToViewportPoint: (x: number, y: number) => [(x - 10) * 2, (820 - y) * 2],
  } as Viewport;

  it("maps top-left page points to the rendered page at the same scale", () => {
    expect(bboxToViewportRect([20, 30, 60, 70], view, viewport)).toEqual({
      x: 40,
      y: 60,
      width: 80,
      height: 80,
    });
  });

  it("rejects boxes outside the PDF page", () => {
    expect(bboxToViewportRect([20, 30, 610, 70], view, viewport)).toBeNull();
  });

  it("accepts rounded page-edge coordinates", () => {
    expect(bboxToViewportRect([0, 0, 600.3, 800.2], view, viewport)).toEqual({
      x: 0,
      y: 0,
      width: 1200,
      height: 1600,
    });
  });
});
