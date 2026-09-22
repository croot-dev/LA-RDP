import { describe, expect, it } from "vitest";
import { activeChild, matchesPath, navigation } from "./navigation";

describe("navigation", () => {
  for (const root of ["/jobs", "/connections"]) {
    const item = navigation.find((entry) => entry.href === root)!;
    it(`${root}: 생성 메뉴와 목록 메뉴는 동시에 활성화되지 않는다`, () => {
      expect(activeChild(root, item)).toBe(root);
      expect(activeChild(`${root}/new`, item)).toBe(`${root}/new`);
      expect(activeChild(`${root}/123`, item)).toBe(root);
      expect(activeChild(`${root}/123/edit`, item)).toBe(root);
    });
  }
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
