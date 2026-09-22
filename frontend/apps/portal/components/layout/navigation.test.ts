import { describe, expect, it } from "vitest";
import { activeChild, matchesPath, navigation } from "./navigation";

describe("navigation", () => {
  // Job·Connection 은 생성을 목록에서 시작한다. 메뉴에 하위 항목을 두지 않는다.
  it.each(["/jobs", "/connections"])("%s: 상세 경로에서도 그 항목 하나만 짚는다", (href) => {
    const item = navigation.find((entry) => entry.href === href)!;

    expect(item.items).toBeUndefined();
    expect(activeChild(`${href}/123`, item)).toBeUndefined();
    expect(matchesPath(`${href}/123`, item.href)).toBe(true);
    expect(matchesPath(`${href}/new`, item.href)).toBe(true);
  });

  it("다른 경로의 접두사와 혼동하지 않는다", () => {
    expect(matchesPath("/jobs-archive", "/jobs")).toBe(false);
    expect(matchesPath("/jobs", "/")).toBe(false);
  });

  it("Governance 상세에서도 해당 하위 메뉴를 활성화한다", () => {
    const item = navigation.find((entry) => entry.label === "Governance")!;

    expect(activeChild("/governance/terms/123", item)).toBe("/governance/terms");
    expect(activeChild("/governance/policies", item)).toBe("/governance/policies");
  });
});
