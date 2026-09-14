import { describe, expect, it } from "vitest";

import { toggleValue } from "./multi-select";

const values = ["A", "B", "C"];

describe("toggleValue", () => {
  it("adds and removes a single value without touching the rest", () => {
    expect(toggleValue(values, [], "B")).toEqual(["B"]);
    expect(toggleValue(values, ["A", "B"], "B")).toEqual(["A"]);
  });

  it("keeps the option order regardless of click order", () => {
    const clickedLast = toggleValue(values, ["C", "B"], "A");
    expect(clickedLast).toEqual(["A", "B", "C"]);
  });
});
