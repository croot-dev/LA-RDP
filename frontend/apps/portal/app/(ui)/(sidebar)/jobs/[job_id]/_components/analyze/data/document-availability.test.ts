import { describe, expect, it } from "vitest";
import type { LineageRun } from "@/lib/api/lineage";
import { documentAnalysisAvailability } from "./document-availability";
import type { AnalysisDocument } from "./types";
const document: AnalysisDocument = {
  id: "source",
  name: "문서",
  semanticRun: { run_id: "latest", stage_id: "semantic", status: "COMPLETED" } as LineageRun,
  lineage: {
    source_id: "source",
    source_path: "/document.md",
    chain: [],
    status: "COMPLETED",
    last_stage_id: "semantic",
    lineage_coverage: "EXPLICIT",
    byte_size: null,
    source_hash: null,
    job_connection_id: null,
  },
};

describe("document semantic analysis availability", () => {
  it("makes a completed run available without a semantic document ID", () => {
    expect(documentAnalysisAvailability(document)).toMatchObject({
      available: true,
      label: "조회 가능",
    });
  });
  it.each([
    ["REGISTERED", "분석 대기"],
    ["REQUESTED", "분석 대기"],
    ["STANDBY", "분석 대기"],
    ["RUNNING", "분석 중"],
    ["FAILED", "분석 실패"],
    ["ABORTED", "분석 중지"],
  ])("uses the latest %s run status", (status, label) => {
    expect(
      documentAnalysisAvailability({
        ...document,
        semanticRun: { ...document.semanticRun!, status: status as LineageRun["status"] },
      }),
    ).toMatchObject({ available: false, label });
  });
  it("distinguishes unprocessed documents from missing execution records", () => {
    expect(documentAnalysisAvailability({ ...document, semanticRun: null })).toMatchObject({
      available: false,
      label: "미분석",
    });
    expect(
      documentAnalysisAvailability({
        ...document,
        semanticRun: null,
        lineage: { ...document.lineage, lineage_coverage: "UNRECORDED" },
      }),
    ).toMatchObject({ available: null, label: "확인 필요" });
  });
});
