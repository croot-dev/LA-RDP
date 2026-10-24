import { describe, expect, it } from "vitest";

import type { Domain } from "@/lib/api/terms";

import { prefixOptions, filterDomains } from "./domain-filter";

const DOMAINS: Domain[] = [
  {
    code: "BFN-200103",
    name: "운영 관리",
    description: "",
    parent_cd: null,
  },
  {
    code: "IND-J",
    name: "정보통신업",
    description: "",
    parent_cd: null,
  },
  {
    code: "IND-58222",
    name: "응용 소프트웨어 개발 및 공급업",
    description: "",
    parent_cd: null,
  },
  {
    code: "TEC-300802",
    name: "인공지능",
    description: "",
    parent_cd: null,
  },
  {
    code: "LEGACY",
    name: "옛 코드",
    description: "",
    parent_cd: null,
  },
];

describe("prefixOptions", () => {
  it("lists known prefixes first, then the rest", () => {
    expect(prefixOptions(DOMAINS)).toEqual([
      { code: "IND", name: "산업" },
      { code: "TEC", name: "기술" },
      { code: "BFN", name: "기능" },
      { code: "", name: "미분류" },
    ]);
  });
});

describe("filterDomains", () => {
  it("combines subtree selection with keyword and resets to all domains", () => {
    const domains = ["IND-A", "IND-01", "IND-011", "IND-B", "IND-05"].map((code) => ({
      code,
      name: code,
      description: "",
      parent_cd:
        ({ "IND-01": "IND-A", "IND-011": "IND-01", "IND-05": "IND-B" } as Record<string, string>)[
          code
        ] ?? null,
    }));
    expect(
      filterDomains(domains, { prefix: null, keyword: "", domainCode: "IND-A" }).map(
        (domain) => domain.code,
      ),
    ).toEqual(["IND-A", "IND-01", "IND-011"]);
    expect(
      filterDomains(domains, { prefix: null, keyword: "011", domainCode: "IND-A" }).map(
        (domain) => domain.code,
      ),
    ).toEqual(["IND-011"]);
    expect(filterDomains(domains, { prefix: null, keyword: "", domainCode: null })).toEqual(
      domains,
    );
  });
  it("filters by prefix", () => {
    expect(filterDomains(DOMAINS, { prefix: "IND", keyword: "" }).map((d) => d.code)).toEqual([
      "IND-J",
      "IND-58222",
    ]);
  });

  it("matches code or name, ignoring case", () => {
    expect(filterDomains(DOMAINS, { prefix: null, keyword: "ind-j" }).map((d) => d.code)).toEqual([
      "IND-J",
    ]);
    expect(
      filterDomains(DOMAINS, { prefix: null, keyword: "소프트웨어" }).map((d) => d.code),
    ).toEqual(["IND-58222"]);
  });

  it("combines prefix and keyword", () => {
    expect(filterDomains(DOMAINS, { prefix: "TEC", keyword: "정보" })).toEqual([]);
  });

  it("recognizes custom prefixes and unclassified codes", () => {
    const domains = [
      { ...DOMAINS[0], code: "ORG-1" },
      { ...DOMAINS[0], code: "COMMON" },
    ];
    expect(filterDomains(domains, { prefix: "ORG", keyword: "" })).toEqual([domains[0]]);
    expect(filterDomains(domains, { prefix: "", keyword: "" })).toEqual([domains[1]]);
    expect(prefixOptions(domains)).toContainEqual({ code: "ORG", name: "ORG" });
  });
});
