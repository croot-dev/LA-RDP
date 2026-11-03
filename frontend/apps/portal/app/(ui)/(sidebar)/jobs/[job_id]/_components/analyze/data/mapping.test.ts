import { describe, expect, it } from "vitest";
import { applyManifests } from "../use-analysis-data";
import type { AnalysisData, AnalysisDocument, Manifest } from "./types";

const document: AnalysisDocument = {
  id: "source-0",
  name: "Document",
  docId: "semantic-0",
  manifest: null,
  error: null,
  semanticRun: {
    run_id: "run-0",
    stage_id: "semantic",
    sequence_no: 1,
    attempt_seq: 1,
    status: "COMPLETED",
    requested_at: null,
    completed_at: null,
    component_nm: "test",
    component_version: "1",
    module_nm: "test",
    run_type: "1-file",
    input_uri: "",
    output_uri: null,
    dispatch_engine_run_id: null,
    status_msg: null,
  },
  lineage: {
    source_id: "source-0",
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
describe("lazy document mapping", () => {
  it("only applies lazy manifests to the same run and attempt", () => {
    const data: AnalysisData = {
      documents: [document],
      total: 1,
      warnings: [],
    };
    const manifest: Manifest = {
      docId: "semantic-0",
      status: "COMPLETED",
      sectionIds: [],
      itemCount: 0,
      startedAt: null,
      endedAt: null,
      model: null,
    };
    const update = {
      id: document.id,
      runId: document.semanticRun!.run_id,
      attempt: 1,
      manifest,
      error: null,
    };
    expect(applyManifests(data, [{ ...update, attempt: 2 }])).toBe(data);
    expect(applyManifests(data, [{ ...update, runId: "old-run" }])).toBe(data);
    const next = applyManifests(data, [update])!;
    expect(next.documents[0].manifest).toBe(manifest);
    expect(applyManifests(next, [update])).toBe(next);
  });
});
