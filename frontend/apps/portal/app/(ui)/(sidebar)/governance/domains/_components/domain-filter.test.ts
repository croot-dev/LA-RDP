import { describe, expect, it } from "vitest";

import type { Domain } from "@/lib/api/terms";

import { axisOf, axisOptions, filterDomains } from "./domain-filter";

const DOMAINS: Domain[] = [
  { code: "BFN-200103", name: "운영 관리", description: "" },
  { code: "IND-J", name: "정보통신업", description: "" },
  { code: "IND-58222", name: "응용 소프트웨어 개발 및 공급업", description: "" },
  { code: "TEC-300802", name: "인공지능", description: "" },
  { code: "LEGACY", name: "옛 코드", description: "" },
];

describe("axisOf", () => {
  it("takes the prefix before the first hyphen", () => {
    expect(axisOf("IND-58222")).toBe("IND");
    expect(axisOf("LEGACY")).toBe("");
  });
});

describe("axisOptions", () => {
  it("lists known axes first, then the rest", () => {
    expect(axisOptions(DOMAINS)).toEqual([
      { code: "IND", name: "산업" },
      { code: "TEC", name: "기술" },
      { code: "BFN", name: "기능" },
      { code: "", name: "기타" },
    ]);
  });
});

describe("filterDomains", () => {
  it("combines subtree selection with keyword and resets to all domains", () => {
    const domains = ["IND-A", "IND-01", "IND-011", "IND-B", "IND-05"].map((code) => ({
      code,
      name: code,
      description: "",
    }));
    expect(
      filterDomains(domains, { axis: null, keyword: "", domainCode: "IND-A" }).map(
        (domain) => domain.code,
      ),
    ).toEqual(["IND-A", "IND-01", "IND-011"]);
    expect(
      filterDomains(domains, { axis: null, keyword: "011", domainCode: "IND-A" }).map(
        (domain) => domain.code,
      ),
    ).toEqual(["IND-011"]);
    expect(filterDomains(domains, { axis: null, keyword: "", domainCode: null })).toEqual(domains);
  });
  it("filters by axis", () => {
    expect(filterDomains(DOMAINS, { axis: "IND", keyword: "" }).map((d) => d.code)).toEqual([
      "IND-J",
      "IND-58222",
    ]);
  });

  it("matches code or name, ignoring case", () => {
    expect(filterDomains(DOMAINS, { axis: null, keyword: "ind-j" }).map((d) => d.code)).toEqual([
      "IND-J",
    ]);
    expect(
      filterDomains(DOMAINS, { axis: null, keyword: "소프트웨어" }).map((d) => d.code),
    ).toEqual(["IND-58222"]);
  });

  it("combines axis and keyword", () => {
    expect(filterDomains(DOMAINS, { axis: "TEC", keyword: "정보" })).toEqual([]);
  });
});
