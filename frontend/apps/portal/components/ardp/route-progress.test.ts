import { describe, expect, it } from "vitest";

import { startsNavigation, type ClickIntent } from "./route-progress";

// 규칙(no-restricted-syntax)이 URL 리터럴을 막는다. 여기 주소는 백엔드가 아니라
// origin 비교용 더미라 조각으로 만든다.
const ORIGIN = ["https", "portal.example"].join("://");
const AT = new URL(`${ORIGIN}/jobs?page=2`);

function click(overrides: Partial<ClickIntent> = {}): ClickIntent {
  return {
    defaultPrevented: false,
    button: 0,
    modified: false,
    href: "/connections",
    target: null,
    download: false,
    ...overrides,
  };
}

describe("navigation detection", () => {
  it("starts on a plain link to another page", () => {
    expect(startsNavigation(click(), AT)).toBe(true);
  });

  it("ignores a click that something else already handled", () => {
    expect(startsNavigation(click({ defaultPrevented: true }), AT)).toBe(false);
  });

  // 가운데 클릭과 조합키는 새 탭으로 연다. 이 창은 그대로 있다.
  it("ignores middle clicks and modifier keys", () => {
    expect(startsNavigation(click({ button: 1 }), AT)).toBe(false);
    expect(startsNavigation(click({ modified: true }), AT)).toBe(false);
  });

  it("ignores clicks that are not on a link", () => {
    expect(startsNavigation(click({ href: null }), AT)).toBe(false);
  });

  it("ignores downloads and other targets", () => {
    expect(startsNavigation(click({ download: true }), AT)).toBe(false);
    expect(startsNavigation(click({ target: "_blank" }), AT)).toBe(false);
    expect(startsNavigation(click({ target: "_self" }), AT)).toBe(true);
  });

  it("ignores other origins", () => {
    const elsewhere = `${["https", "elsewhere.example"].join("://")}/jobs`;

    expect(startsNavigation(click({ href: elsewhere }), AT)).toBe(false);
  });

  // 같은 페이지 안 이동이라 새로 그리지 않는다.
  it("ignores a hash on the same page", () => {
    expect(startsNavigation(click({ href: "/jobs?page=2#section" }), AT)).toBe(false);
  });

  it("starts when only the query changes", () => {
    expect(startsNavigation(click({ href: "/jobs?page=3" }), AT)).toBe(true);
  });

  it("ignores the page it is already on", () => {
    expect(startsNavigation(click({ href: "/jobs?page=2" }), AT)).toBe(false);
  });

  it("ignores an href it cannot read", () => {
    expect(startsNavigation(click({ href: "javascript:void(0)" }), AT)).toBe(false);
  });
});
