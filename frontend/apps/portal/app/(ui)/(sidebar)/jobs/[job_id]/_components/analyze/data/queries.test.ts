import { beforeEach, expect, it, vi } from "vitest";
import { getRunFileResponse } from "@/lib/api/artifacts";
import { getJobLineageDocuments, type LineageDocument, type LineageRun } from "@/lib/api/lineage";
import { loadAnalysis } from "./queries";

vi.mock("@/lib/api/lineage", () => ({ getJobLineageDocuments: vi.fn() }));
vi.mock("@/lib/api/artifacts", () => ({ getRunFileResponse: vi.fn() }));
const run = (id: string, stage: string): LineageRun => ({
  run_id: id,
  stage_id: stage,
  sequence_no: stage === "semantic" ? 5 : 6,
  attempt_seq: 1,
  status: "COMPLETED",
  requested_at: "2026-10-29T00:00:00Z",
  completed_at: "2026-10-29T00:01:00Z",
  component_nm: "domain-agent",
  component_version: "0.1.10",
  module_nm: stage,
  run_type: "1-file",
  input_uri: "",
  output_uri: null,
  dispatch_engine_run_id: null,
  status_msg: null,
});
const documents: LineageDocument[] = Array.from({ length: 3 }, (_, i) => ({
  source_id: `root-${i}`,
  source_name: `Document ${i}`,
  source_path: `/${i}.pdf`,
  source_hash: null,
  byte_size: null,
  job_connection_id: null,
  lineage_coverage: "EXPLICIT",
  status: "COMPLETED",
  last_stage_id: "relation",
  chain: [run(`semantic-run-${i}`, "semantic"), run("shared-relation", "relation")],
}));

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(getJobLineageDocuments).mockImplementation(async (_id, query) => ({
    job_id: 251,
    page: query.page ?? 1,
    size: 2,
    total: 3,
    total_pages: 2,
    documents_truncated: false,
    edges_truncated: false,
    documents: query.page === 1 ? documents.slice(0, 2) : documents.slice(2),
  }));
  vi.mocked(getRunFileResponse).mockImplementation(
    async (_id, runId) =>
      new Response(
        JSON.stringify({
          doc_id: `semantic-${runId.split("-").at(-1)}`,
          status: "COMPLETED",
          chunks: [],
        }),
      ),
  );
});

it("loads every lineage page without fetching relation artifacts", async () => {
  const result = await loadAnalysis(251);
  expect(result.documents).toHaveLength(3);
  expect(result.warnings).toEqual([]);
  expect(getJobLineageDocuments).toHaveBeenCalledTimes(2);
  expect(
    vi.mocked(getRunFileResponse).mock.calls.filter((call) => call[2] === "relations.jsonl"),
  ).toHaveLength(0);
  expect(result.documents[0].manifest?.docId).toBe("semantic-0");
  expect(result.documents[0].id).toBe("root-0");
});

it("records missing document mappings instead of replacing IDs with root run IDs", async () => {
  const read = vi.mocked(getRunFileResponse).getMockImplementation()!;
  vi.mocked(getRunFileResponse).mockImplementation((...args) =>
    args[1] === "semantic-run-0" ? Promise.reject(new Error("manifest 없음")) : read(...args),
  );
  const result = await loadAnalysis(251);
  expect(result.documents[0]).toMatchObject({ manifest: null, error: "manifest 없음" });
  expect(result.warnings).toHaveLength(1);
});

it("does not conceal a failed page as a complete job graph", async () => {
  vi.mocked(getJobLineageDocuments).mockRejectedValueOnce(new Error("문서 조회 실패"));
  await expect(loadAnalysis(251)).rejects.toThrow("문서 조회 실패");
  expect(getRunFileResponse).not.toHaveBeenCalled();
});

it("returns 1,500 documents without eagerly requesting 1,500 manifests", async () => {
  const data = Array.from({ length: 1500 }, (_, i): LineageDocument => ({
    ...documents[0],
    source_id: `source-${i}`,
    source_path: `/${i}.md`,
    chain: [
      { ...run(`run-${i}`, "semantic"), lineage_info: { doc_id: `semantic-${i}` } },
      run("shared-relation", "relation"),
    ],
  }));
  vi.mocked(getJobLineageDocuments).mockImplementation(async (_id, query) => ({
    job_id: 251,
    page: query.page ?? 1,
    size: 200,
    total: 1500,
    total_pages: 8,
    documents_truncated: false,
    edges_truncated: false,
    documents: data.slice(((query.page ?? 1) - 1) * 200, (query.page ?? 1) * 200),
  }));
  vi.mocked(getRunFileResponse).mockResolvedValue(new Response(""));
  const result = await loadAnalysis(251);
  expect(result.documents).toHaveLength(1500);
  expect(result.documents[0]).toMatchObject({ manifest: null, docId: "semantic-0" });
  expect(getJobLineageDocuments).toHaveBeenCalledTimes(8);
  expect(getRunFileResponse).not.toHaveBeenCalled();
});
