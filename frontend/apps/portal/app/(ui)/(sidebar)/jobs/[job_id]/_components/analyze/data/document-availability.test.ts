import { describe, expect, it } from "vitest";
import type { LineageRun } from "@/lib/api/lineage";
import { documentAnalysisAvailability } from "./document-availability";
import type { AnalysisDocument, Manifest } from "./types";

const manifest: Manifest = {
  docId: "semantic-doc",
  status: "COMPLETED",
  sectionIds: ["section"],
  itemCount: 148,
  startedAt: null,
  endedAt: null,
  model: null,
};
const document: AnalysisDocument = {
  id: "source",
  name: "문서",
  docId: "semantic-doc",
  manifest: null,
  error: null,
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
  it("uses the completed run and lineage document ID before lazy artifact loading", () => {
    expect(documentAnalysisAvailability(document)).toMatchObject({
      available: true,
      label: "조회 가능",
    });
    expect(documentAnalysisAvailability({ ...document, docId: null, manifest })).toMatchObject({
      available: true,
    });
  });
  it.each([
    ["REGISTERED", "분석 대기"],
    ["REQUESTED", "분석 대기"],
    ["STANDBY", "분석 대기"],
    ["RUNNING", "분석 중"],
    ["FAILED", "분석 실패"],
    ["ABORTED", "분석 중지"],
  ])("prioritizes the latest %s attempt over an old successful manifest", (status, label) => {
    expect(
      documentAnalysisAvailability({
        ...document,
        manifest,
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
  it("does not declare a completed run without a document mapping unavailable", () => {
    expect(documentAnalysisAvailability({ ...document, docId: null })).toMatchObject({
      available: null,
      label: "확인 필요",
    });
  });
  it("distinguishes empty results and lookup failures from ready documents", () => {
    expect(
      documentAnalysisAvailability({ ...document, manifest: { ...manifest, itemCount: 0 } }),
    ).toMatchObject({ available: false, label: "항목 없음" });
    expect(documentAnalysisAvailability({ ...document, error: "Download failed" })).toMatchObject({
      available: null,
      label: "조회 오류",
    });
    expect(
      documentAnalysisAvailability({ ...document, manifest: { ...manifest, status: "UNKNOWN" } }),
    ).toMatchObject({ available: null, label: "확인 필요" });
  });
});
