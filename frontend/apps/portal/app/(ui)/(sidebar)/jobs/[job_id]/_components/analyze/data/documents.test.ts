import { describe, expect, it } from "vitest";
import type { LineageRun } from "@/lib/api/lineage";
import { semanticId } from "./documents";
import { buildAnalysisGraph } from "./graph";
import type { AnalysisData, AnalysisDocument } from "./types";

const completedRun: LineageRun = {
  run_id: "relations",
  stage_id: "relation",
  sequence_no: 1,
  attempt_seq: 1,
  status: "COMPLETED",
  requested_at: "2026-11-02T00:00:00Z",
  completed_at: "2026-11-02T00:01:00Z",
  component_nm: "test",
  component_version: "1",
  module_nm: "test",
  run_type: "1-file",
  input_uri: "",
  output_uri: null,
  dispatch_engine_run_id: null,
  status_msg: null,
};
function makeGraph(count = 1500): AnalysisData {
  const documents = Array.from({ length: count }, (_, i): AnalysisDocument => ({
    id: `source-${i}`,
    name: `Document ${String(i).padStart(4, "0")}`,
    docId: `semantic-${i}`,
    semanticRun: { ...completedRun, run_id: `run-${i}`, stage_id: "semantic" },
    manifest: null,
    error: null,
    lineage: {
      source_id: `source-${i}`,
      source_path: `/${i}.md`,
      chain: [],
      status: "COMPLETED",
      last_stage_id: "semantic",
      lineage_coverage: "EXPLICIT" as const,
      byte_size: null,
      source_hash: null,
      job_connection_id: null,
    },
  }));
  return {
    documents,
    total: count,
    warnings: [],
  };
}

describe("single document semantic analysis", () => {
  it("renders only the selected document in a 1,500-document job", () => {
    const data = makeGraph();
    const graph = buildAnalysisGraph(data);
    expect(graph.nodes).toEqual([]);
    expect(graph.edges).toEqual([]);
    expect(
      buildAnalysisGraph(data, { selectedId: "source-1499" }).nodes.map((node) => node.id),
    ).toEqual(["source-1499"]);
  });
  it("uses the lineage semantic ID before the selected manifest arrives", () => {
    expect(semanticId(makeGraph(1).documents[0])).toBe("semantic-0");
  });
});
