import { describe, expect, it } from "vitest";

import { pageCount, pageSlice, pageTokens, parsePageInput } from "./pagination";

describe("pagination", () => {
  it("keeps one page even when there is nothing to show", () => {
    expect(pageCount(0, 20)).toBe(1);
  });

  it("counts a partial last page", () => {
    expect(pageCount(24, 20)).toBe(2);
    expect(pageCount(40, 20)).toBe(2);
    expect(pageCount(41, 20)).toBe(3);
  });

  // 쪽 번호는 1부터 센다 — 백엔드 계약과 화면 표기가 같아야 변환이 사라진다.
  it("lists every page while they fit in the window", () => {
    expect(pageTokens(1, 3)).toEqual([1, 2, 3]);
  });

  it("keeps first and last page reachable and drops the middle", () => {
    const tokens = pageTokens(10, 20);

    expect(tokens[0]).toBe(1);
    expect(tokens[tokens.length - 1]).toBe(20);
    expect(tokens).toContain("gap");
    expect(tokens).toContain(10);
  });

  it("does not open a gap right next to an edge", () => {
    expect(pageTokens(2, 20).slice(0, 4)).toEqual([1, 2, 3, 4]);
  });

  it("slices the requested page", () => {
    const items = Array.from({ length: 24 }, (_, index) => index);

    expect(pageSlice(items, 1, 20)).toHaveLength(20);
    expect(pageSlice(items, 2, 20)).toEqual([20, 21, 22, 23]);
  });

  it("returns nothing past the last page", () => {
    expect(pageSlice([1, 2, 3], 5, 20)).toEqual([]);
  });

  // 0 이나 음수가 흘러들어도 첫 쪽으로 다룬다. 백엔드는 그 값을 422 로 거절한다.
  it("treats a page below one as the first page", () => {
    const items = [1, 2, 3];

    expect(pageSlice(items, 0, 2)).toEqual([1, 2]);
    expect(pageTokens(0, 3)).toEqual([1, 2, 3]);
  });

  it("clamps a typed page into range", () => {
    expect(parsePageInput("3", 10)).toBe(3);
    expect(parsePageInput("0", 10)).toBe(1);
    expect(parsePageInput("-5", 10)).toBe(1);
    expect(parsePageInput("999", 10)).toBe(10);
  });

  // 빈 칸을 두고 포커스를 옮기면 `Number("")` 이 0 이라 1쪽으로 튄다.
  it("rejects input that is not a whole number", () => {
    expect(parsePageInput("", 10)).toBeNull();
    expect(parsePageInput("   ", 10)).toBeNull();
    expect(parsePageInput("2.5", 10)).toBeNull();
    expect(parsePageInput("삼", 10)).toBeNull();
  });

  it("ignores surrounding spaces", () => {
    expect(parsePageInput(" 4 ", 10)).toBe(4);
  });
});
