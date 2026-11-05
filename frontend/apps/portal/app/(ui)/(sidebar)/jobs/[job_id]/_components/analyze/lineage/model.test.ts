import { describe, expect, it } from "vitest";

import type { LineageDocument, LineageRun } from "@/lib/api/lineage";

import { stepGraph } from "./lineage-layout";
import { documentName, toDocumentView } from "./model";

function run(overrides: Partial<LineageRun>): LineageRun {
  return {
    run_id: "run-1",
    stage_id: "extract",
    sequence_no: 2,
    component_nm: "ardp-extractor",
    module_nm: "main",
    run_type: "1-file",
    status: "COMPLETED",
    attempt_seq: 1,
    input_uri: "s3://ardp/job/1/3/root/a.pdf",
    output_uri: null,
    component_version: "0.1.0",
    dispatch_engine_run_id: null,
    requested_at: "2026-10-13T10:47:34Z",
    completed_at: "2026-10-13T10:48:39Z",
    status_msg: null,
    lineage_info: null,
    ...overrides,
  };
}

function doc(chain: LineageRun[], overrides: Partial<LineageDocument> = {}): LineageDocument {
  return {
    source_id: "root",
    source_path: "/docs/An+Ising+solver+chip.pdf",
    source_name: "An+Ising+solver+chip.pdf",
    job_connection_id: 1,
    source_hash: null,
    byte_size: 10,
    status: "COMPLETED",
    last_stage_id: "package",
    lineage_coverage: "EXPLICIT",
    chain,
    ...overrides,
  };
}

const step = (name: string, parameters: Record<string, unknown>, extra = {}) => ({
  name,
  tool: "extractor/0.1.0",
  models: [],
  parameters,
  started_at: "2026-10-13T10:47:47Z",
  ended_at: "2026-10-13T10:47:48Z",
  ...extra,
});

describe("documentName", () => {
  it("keeps plus signs and falls back to the path and then the source id", () => {
    expect(documentName(doc([]))).toBe("An+Ising+solver+chip.pdf");
    expect(documentName(doc([], { source_name: null }))).toBe("An+Ising+solver+chip.pdf");
    expect(documentName(doc([], { source_name: null, source_path: "" }))).toBe("root");
  });
});

describe("toDocumentView", () => {
  it("shows only returned runs in sequence order without inventing missing stages", () => {
    const view = toDocumentView(
      doc([
        run({ run_id: "b", stage_id: "extract", sequence_no: 2 }),
        run({ run_id: "a", stage_id: "ingest", sequence_no: 1, component_nm: "ardp-connector" }),
      ]),
    );
    expect(view.runs.map((item) => [item.runId, item.label])).toEqual([
      ["a", "수집"],
      ["b", "추출"],
    ]);
  });

  it("preserves chain metadata for the selected run", () => {
    const view = toDocumentView(
      doc([run({ attempt_seq: 2, output_uri: "s3://ardp/job/1/output/" })]),
    );
    expect(view.runs[0]).toMatchObject({
      attemptSeq: 2,
      componentNm: "ardp-extractor",
      componentVersion: "0.1.0",
      moduleNm: "main",
      inputUri: "s3://ardp/job/1/3/root/a.pdf",
      outputUri: "s3://ardp/job/1/output/",
      status: "COMPLETED",
    });
  });

  it("separates repeated stages by module", () => {
    const view = toDocumentView(
      doc([
        run({
          run_id: "p1",
          stage_id: "package",
          sequence_no: 5,
          module_nm: "bundling",
          run_type: "n-file",
        }),
        run({
          run_id: "p2",
          stage_id: "package",
          sequence_no: 6,
          module_nm: "publishing",
          run_type: "n-file",
        }),
      ]),
    );
    expect(view.runs.map((item) => item.detail)).toEqual(["bundling", "publishing"]);
  });

  it("names unknown stages by component and module", () => {
    const view = toDocumentView(
      doc([run({ stage_id: "", component_nm: "ardp-x", module_nm: "m" })]),
    );
    expect(view.runs[0]).toMatchObject({ label: "ardp-x/m", detail: null });
  });

  it("does not fill a run without records", () => {
    const view = toDocumentView(doc([run({ lineage_info: null })]));
    expect(view.runs[0]).toMatchObject({
      recorded: false,
      steps: [],
      models: [],
      methods: [],
      fallbacks: [],
    });
  });

  it("passes parsed lineage info through instead of status message", () => {
    const lineageInfo = { source_hash: "abc", size_bytes: 42 };
    const view = toDocumentView(
      doc([run({ status_msg: "failure text", lineage_info: lineageInfo })]),
    );
    expect(view.runs[0].lineageInfo).toEqual(lineageInfo);
  });

  it("keeps API step array order despite sequence and parents, preserving details", () => {
    const view = toDocumentView(
      doc([
        run({
          lineage_info: {
            steps: [
              step("block_extraction", {
                sequence: 3,
                parent_sequence: 1,
                details: { parser: "pdfplumber" },
              }),
              step(
                "pdf_layout_detection",
                { sequence: 1, parent_sequence: null },
                { models: ["PP-DocLayout-L"] },
              ),
              step("section_structure", {
                sequence: 2,
                parent_sequence: 1,
                details: { strategy: "heading_page" },
              }),
              step(
                "section_summarization",
                {
                  sequence: 4,
                  parent_sequence: null,
                  outcome: "fallback",
                  details: { fallback_reason: "summary_generation_cut" },
                },
                { models: ["qwen3-vl:4b"] },
              ),
            ],
          },
        }),
      ]),
    );
    const [extract] = view.runs;
    expect(extract.steps[0].sequence).toBe(3);
    expect(extract.steps[0].raw).toMatchObject({
      name: "block_extraction",
      tool: "extractor/0.1.0",
    });
    expect(extract.steps.map((item) => item.name)).toEqual([
      "block_extraction",
      "pdf_layout_detection",
      "section_structure",
      "section_summarization",
    ]);
    expect(extract.models).toEqual([
      { task: "pdf_layout_detection", models: ["PP-DocLayout-L"] },
      { task: "section_summarization", models: ["qwen3-vl:4b"] },
    ]);
    expect(extract.methods).toEqual([
      { task: "block_extraction", label: "파서", value: "pdfplumber" },
      { task: "section_structure", label: "구조화 방식", value: "heading_page" },
    ]);
    expect(extract.fallbacks).toEqual([
      { task: "section_summarization", reason: "summary_generation_cut" },
    ]);
    const graph = stepGraph(extract, 0, null, () => undefined);
    expect(graph.nodes.map((node) => (node.type === "step" ? node.data.step.name : null))).toEqual(
      extract.steps.map((item) => item.name),
    );
    expect(graph.edges.map((edge) => [edge.source, edge.target])).toEqual([
      ["run-1", "run-1:step:index-0"],
      ["run-1:step:index-0", "run-1:step:index-1"],
      ["run-1:step:index-1", "run-1:step:index-2"],
      ["run-1:step:index-2", "run-1:step:index-3"],
    ]);
  });

  it("keeps every node when sequences are duplicated or absent and parents are invalid", () => {
    const view = toDocumentView(
      doc([
        run({
          lineage_info: {
            steps: [
              step("a", { sequence: 1 }),
              step("b", { sequence: 1, parent_sequence: 9 }),
              { name: "c", tool: "ardp-domain-agent/0.1.0" },
            ],
          },
        }),
      ]),
    );
    expect(view.runs[0].steps.map((item) => item.name)).toEqual(["a", "b", "c"]);
    const graph = stepGraph(view.runs[0], 0, null, () => undefined);
    expect(graph.nodes).toHaveLength(3);
    expect(new Set(graph.nodes.map((node) => node.id)).size).toBe(3);
    expect(view.runs[0].steps[2]).toMatchObject({ outcome: null, startedAt: null });
  });

  it("keeps the provided order without any sequence records", () => {
    const view = toDocumentView(
      doc([run({ lineage_info: { steps: [{ name: "fetch" }, { name: "parse" }] } })]),
    );
    expect(view.runs[0].steps.map((step) => step.name)).toEqual(["fetch", "parse"]);
  });

  it("reports unrecorded lineage coverage", () => {
    expect(toDocumentView(doc([], { lineage_coverage: "UNRECORDED" })).explicit).toBe(false);
  });
});
