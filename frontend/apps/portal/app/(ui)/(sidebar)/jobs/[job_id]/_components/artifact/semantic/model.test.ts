import { describe, expect, it } from "vitest";

import { parseJsonLines } from "@/lib/jsonl";

import { buildSemanticModel, collapseDomainCodes } from "./model";

const LINE = {
  document_id: "bc68b6d0-85c1-514a-b552-0a83c8de953e",
  sec_id: "sec-0001",
  domain_cds: [
    { domain_axis: "business_function", domain_cd: "20" },
    { domain_axis: "business_function", domain_cd: "2001" },
    { domain_axis: "business_function", domain_cd: "200103" },
    { domain_axis: "business_function", domain_cd: "200104" },
    { domain_axis: "industry", domain_cd: "J" },
    { domain_axis: "industry", domain_cd: "58" },
    { domain_axis: "industry", domain_cd: "582" },
    { domain_axis: "industry", domain_cd: "5822" },
    { domain_axis: "industry", domain_cd: "58222" },
    { domain_axis: "technology", domain_cd: "3" },
    { domain_axis: "technology", domain_cd: "3001" },
    { domain_axis: "technology", domain_cd: "3008" },
    { domain_axis: "technology", domain_cd: "300104" },
    { domain_axis: "technology", domain_cd: "300802" },
  ],
  text: "ARD NET100 성능 사양서 B",
  enrichment: "This section is the performance specification document B for the ARD NET100.",
  success: true,
  error: null,
  source_ids: [
    { source_type: "block", source_id: "block-0001" },
    { source_type: "block", source_id: "block-0002" },
  ],
  expansion_ratio: 13.4,
};

describe("collapseDomainCodes", () => {
  it("keeps only the deepest code of each chain with its path", () => {
    expect(collapseDomainCodes(["3", "3001", "3008", "300104", "300802"])).toEqual([
      { code: "300104", path: ["3", "3001", "300104"] },
      { code: "300802", path: ["3", "3008", "300802"] },
    ]);
  });

  it("puts a single letter section in front of every chain", () => {
    expect(collapseDomainCodes(["J", "58", "582", "5822", "58222"])).toEqual([
      { code: "58222", path: ["J", "58", "582", "5822", "58222"] },
    ]);
  });

  it("shows a letter section alone when nothing else is there", () => {
    expect(collapseDomainCodes(["J"])).toEqual([{ code: "J", path: ["J"] }]);
  });

  it("does not guess which chain two letter sections belong to", () => {
    expect(collapseDomainCodes(["J", "M", "58"]).map((leaf) => leaf.code)).toEqual([
      "58",
      "J",
      "M",
    ]);
  });
});

describe("buildSemanticModel", () => {
  it("turns a line into a section with domains grouped by axis", () => {
    const model = buildSemanticModel(parseJsonLines(JSON.stringify(LINE)));
    expect(model.warnings).toEqual([]);
    const [section] = model.sections;
    expect(section?.secId).toBe("sec-0001");
    expect(
      section?.domains.map((axis) => [axis.label, axis.leaves.map((leaf) => leaf.code)]),
    ).toEqual([
      ["산업", ["58222"]],
      ["기술", ["300104", "300802"]],
      ["기능", ["200103", "200104"]],
    ]);
    expect(section?.sources).toEqual([
      { type: "block", id: "block-0001" },
      { type: "block", id: "block-0002" },
    ]);
  });

  it("keeps a failed section with its error", () => {
    const failed = { ...LINE, success: false, error: "LLM timeout", enrichment: "" };
    const [section] = buildSemanticModel(parseJsonLines(JSON.stringify(failed))).sections;
    expect(section?.success).toBe(false);
    expect(section?.error).toBe("LLM timeout");
  });

  it("warns about lines it cannot read", () => {
    const model = buildSemanticModel(parseJsonLines(`${JSON.stringify(LINE)}\n{}\nnot-json`));
    expect(model.sections).toHaveLength(1);
    expect(model.warnings).toHaveLength(2);
  });
});
