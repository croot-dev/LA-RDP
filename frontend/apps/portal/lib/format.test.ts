import { describe, expect, it } from "vitest";

import { formatDuration } from "./format";

describe("formatDuration", () => {
  it("drops zero units", () => {
    expect(formatDuration(3903)).toBe("1시간 5분 3초");
    expect(formatDuration(120)).toBe("2분");
    expect(formatDuration(3600)).toBe("1시간");
  });

  it("keeps hours past a day", () => {
    expect(formatDuration(90_000)).toBe("25시간");
  });

  it("rounds unit conversion residue", () => {
    expect(formatDuration(3599.9999)).toBe("1시간");
  });

  it("handles zero and invalid input", () => {
    expect(formatDuration(0)).toBe("0초");
    expect(formatDuration(-1)).toBe("-");
    expect(formatDuration(Number.NaN)).toBe("-");
  });
});
