import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { buildDomainTree, domainPath, domainSubtreeCodes, domainTreeRows } from "./domain-tree";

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
const parents: Record<string, string> = {
  "IND-01": "IND-A",
  "IND-011": "IND-01",
  "IND-0111": "IND-011",
  "IND-01110": "IND-0111",
  "IND-05": "IND-B",
  "TEC-1004": "TEC-1",
  "TEC-100410": "TEC-1004",
  "BFN-0101": "BFN-01",
  "BFN-010101": "BFN-0101",
};
const domains = codes.map((code) => ({
  code,
  name: `이름 ${code}`,
  parent_cd: parents[code] ?? null,
}));

describe("domain hierarchy", () => {
  it("follows stored parents even when codes have unrelated syntax", () => {
    const options = [
      { code: "CUSTOM-ROOT", name: "Root", parent_cd: null },
      { code: "CUSTOM-TEC-A", name: "Child", parent_cd: "CUSTOM-ROOT" },
      { code: "CUSTOM-leaf", name: "Leaf", parent_cd: "CUSTOM-TEC-A" },
    ];
    expect(domainSubtreeCodes(options, "CUSTOM-ROOT")).toEqual(
      new Set(["CUSTOM-ROOT", "CUSTOM-TEC-A", "CUSTOM-leaf"]),
    );
  });

  it("keeps cyclic and self-parent records reachable without recursing forever", () => {
    const { roots } = buildDomainTree([
      { code: "A", name: "A", parent_cd: "B" },
      { code: "B", name: "B", parent_cd: "A" },
      { code: "SELF", name: "Self", parent_cd: "SELF" },
    ]);
    expect(domainTreeRows(roots, new Set(), "")).toHaveLength(1);
    expect(domainTreeRows(roots, new Set(), "a").map((row) => row.node.id)).toEqual(["A"]);
  });

  it("does not infer parenthood from similar codes when the stored parent is null", () => {
    const { byCode } = buildDomainTree([
      { code: "IND-01", name: "Root", parent_cd: null },
      { code: "IND-011", name: "Another root", parent_cd: null },
    ]);
    expect(byCode.get("IND-011")?.parent?.id).toBe("@prefix:IND");
  });
  it("builds ancestors independently of input order and preserves leading zeroes", () => {
    const { byCode } = buildDomainTree(domains);
    expect(domainPath(byCode.get("IND-01110")!).map((node) => node.id)).toEqual([
      "@prefix:IND",
      "IND-A",
      "IND-01",
      "IND-011",
      "IND-0111",
      "IND-01110",
    ]);
  });

  it("keeps an orphan selectable without inventing a parent", () => {
    const tree = buildDomainTree([{ code: "IND-01110", name: "orphan", parent_cd: null }]);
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
    expect(domainTreeRows(roots, new Set(["@prefix:IND"]), "").map((row) => row.node.id)).toContain(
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
        "../../../backend/ardp-governance/schema/013_domain_metadata.sql",
      ),
      "utf8",
    );
    const records = [...sql.matchAll(/^    \(E'([^']+)', (NULL|E'([^']+)')\)[,;]?$/gm)].map(
      (match) => ({
        code: match[1],
        name: match[1],
        parent_cd: match[3] ?? null,
      }),
    );
    expect(records).toHaveLength(3123);
    const { roots, byCode } = buildDomainTree(records);
    expect(roots.map((root) => [root.id, root.children.length])).toEqual([
      ["@prefix:IND", 21],
      ["@prefix:TEC", 8],
      ["@prefix:BFN", 24],
    ]);
    for (const record of records) {
      const parent = record.parent_cd;
      if (parent) expect(byCode.get(record.code)?.parent?.id).toBe(parent);
    }
  });

  it("groups known and custom prefixes without stored classification", () => {
    const { roots } = buildDomainTree([
      { code: "CUSTOM-1", name: "custom", parent_cd: null },
      { code: "TEAM", name: "team", parent_cd: null },
      { code: "IND-A", name: "industry", parent_cd: null },
    ]);
    expect(roots.map((node) => node.id)).toEqual(["@prefix:IND", "@prefix:", "@prefix:CUSTOM"]);
  });

  it("does not attach a code to a parent with a different prefix", () => {
    const options = [
      { code: "IND-A", name: "section", parent_cd: null },
      { code: "TEC-01", name: "other prefix", parent_cd: "IND-A" },
    ];
    const { byCode } = buildDomainTree(options);
    expect(byCode.get("TEC-01")?.parent?.id).toBe("@prefix:TEC");
    expect(domainSubtreeCodes(options, "IND-A")).toEqual(new Set(["IND-A"]));
  });
});
