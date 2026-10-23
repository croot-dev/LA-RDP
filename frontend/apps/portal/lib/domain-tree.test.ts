import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import {
  buildDomainTree,
  domainParentCode,
  domainPath,
  domainSubtreeCodes,
  domainTreeRows,
} from "./domain-tree";

const codes = [
  "IND-01110",
  "IND-01",
  "IND-A",
  "IND-011",
  "IND-0111",
  "IND-B",
  "IND-05",
  "TEC-1",
  "TEC-1004",
  "TEC-100410",
  "BFN-01",
  "BFN-0101",
  "BFN-010101",
  "LEGACY",
];
const domains = codes.map((code) => ({ code, name: `이름 ${code}` }));

describe("domain hierarchy", () => {
  it.each([
    ["IND-01", "IND-A"],
    ["IND-05", "IND-B"],
    ["IND-99", "IND-U"],
    ["IND-01110", "IND-0111"],
    ["TEC-1004", "TEC-1"],
    ["TEC-100410", "TEC-1004"],
    ["BFN-0101", "BFN-01"],
    ["BFN-010101", "BFN-0101"],
    ["IND-A", null],
    ["TEC-1", null],
    ["BFN-01", null],
    ["IND-04", null],
    ["LEGACY", null],
  ])("maps %s to %s", (code, parent) => {
    expect(domainParentCode(code)).toBe(parent);
  });

  it("builds ancestors independently of input order and preserves leading zeroes", () => {
    const { byCode } = buildDomainTree(domains);
    expect(domainPath(byCode.get("IND-01110")!).map((node) => node.id)).toEqual([
      "@axis:IND",
      "IND-A",
      "IND-01",
      "IND-011",
      "IND-0111",
      "IND-01110",
    ]);
  });

  it("keeps an orphan selectable without inventing a parent", () => {
    const tree = buildDomainTree([{ code: "IND-01110", name: "orphan" }]);
    expect(tree.roots[0].children[0].id).toBe("IND-01110");
  });

  it("selects the whole industry section and excludes other branches", () => {
    expect(domainSubtreeCodes(domains, "IND-A")).toEqual(
      new Set(["IND-A", "IND-01", "IND-011", "IND-0111", "IND-01110"]),
    );
    expect(domainSubtreeCodes(domains, "missing").size).toBe(0);
  });

  it("only shows expanded branches and searches collapsed descendants", () => {
    const { roots } = buildDomainTree(domains);
    expect(domainTreeRows(roots, new Set(), "").every((row) => row.depth === 0)).toBe(true);
    expect(domainTreeRows(roots, new Set(["@axis:IND"]), "").map((row) => row.node.id)).toContain(
      "IND-A",
    );
    const results = domainTreeRows(roots, new Set(), " ind-01110 ");
    expect(results.map((row) => row.node.id)).toEqual(["IND-01110"]);
    expect(domainTreeRows(roots, new Set(), "없는 도메인")).toEqual([]);
  });

  it("connects the complete repository classification without orphaned numeric codes", () => {
    const sql = readFileSync(
      path.resolve(
        process.cwd(),
        "../../../backend/ardp-governance/schema/010_domain_classification.sql",
      ),
      "utf8",
    );
    const records = [...sql.matchAll(/^    \('((?:IND|TEC|BFN)-[^']+)', '((?:''|[^'])*)'/gm)].map(
      (match) => ({ code: match[1], name: match[2] }),
    );
    expect(records).toHaveLength(3123);
    const { roots, byCode } = buildDomainTree(records);
    expect(roots.map((root) => [root.id, root.children.length])).toEqual([
      ["@axis:IND", 21],
      ["@axis:TEC", 8],
      ["@axis:BFN", 24],
    ]);
    for (const record of records) {
      const parent = domainParentCode(record.code);
      if (parent) expect(byCode.get(record.code)?.parent?.id).toBe(parent);
    }
  });
});
