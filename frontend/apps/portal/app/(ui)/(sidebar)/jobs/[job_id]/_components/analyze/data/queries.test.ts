import { QueryClient } from "@tanstack/react-query";
import { beforeEach, expect, it, vi } from "vitest";
import { getRunFileResponse } from "@/lib/api/artifacts";
import { getJobLineageDocuments, type LineageDocument, type LineageRun } from "@/lib/api/lineage";
import { buildAnalysisGraph } from "./graph";
import { itemsQueryOptions, loadAnalysis, relationsQueryOptions } from "./queries";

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
  vi.resetAllMocks();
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
});

it("loads every lineage page without fetching artifacts even for a small job", async () => {
  const result = await loadAnalysis(251);
  expect(result.documents).toHaveLength(3);
  expect(result.warnings).toEqual([]);
  expect(getJobLineageDocuments).toHaveBeenCalledTimes(2);
  expect(getRunFileResponse).not.toHaveBeenCalled();
  expect(result.documents[0]).toMatchObject({
    id: "root-0",
    semanticRun: { run_id: "semantic-run-0", status: "COMPLETED" },
  });
});

it("fetches the shared relation result once and refreshes it for a new attempt without manifests", async () => {
  vi.mocked(getRunFileResponse).mockImplementation(
    async () =>
      new Response(
        JSON.stringify({
          relation_id: "r",
          source_id: "root-0",
          target_id: "root-1",
          source_type: "document",
          target_type: "document",
          predicate: "supports",
          success: true,
        }),
      ),
  );
  const client = new QueryClient();
  const options = relationsQueryOptions(251, "shared-relation", 1);
  const first = await client.fetchQuery(options);
  expect(first.relations).toHaveLength(1);
  expect(await client.fetchQuery(options)).toEqual(first);
  expect(getRunFileResponse).toHaveBeenCalledTimes(1);
  await client.fetchQuery(relationsQueryOptions(251, "shared-relation", 2));
  expect(getRunFileResponse).toHaveBeenCalledTimes(2);
  for (const call of vi.mocked(getRunFileResponse).mock.calls)
    expect(call[2]).toBe("relations.jsonl");
  expect(relationsQueryOptions(251, "", 0).enabled).toBe(false);
});

it("loads and caches items per run without a document ID lookup", async () => {
  vi.mocked(getRunFileResponse).mockImplementation(
    async (_jobId, runId) =>
      new Response(
        JSON.stringify({
          item_id: "item-0",
          doc_id: `doc-${runId}`,
          text: `Item from ${runId}`,
          type: "claim",
          success: true,
        }),
      ),
  );
  const client = new QueryClient();
  const data = await loadAnalysis(251);
  const [first, second] = data.documents;
  const firstOptions = itemsQueryOptions(251, first.semanticRun!.run_id);
  const firstResult = await client.fetchQuery(firstOptions);
  const secondResult = await client.fetchQuery(itemsQueryOptions(251, second.semanticRun!.run_id));
  expect(firstResult.items[0]).toMatchObject({
    docId: "doc-semantic-run-0",
    text: "Item from semantic-run-0",
  });
  expect(secondResult.items[0]).toMatchObject({
    docId: "doc-semantic-run-1",
    text: "Item from semantic-run-1",
  });
  expect(await client.fetchQuery(firstOptions)).toEqual(firstResult);
  expect(getRunFileResponse).toHaveBeenCalledTimes(2);
  for (const document of [first, second])
    expect(getRunFileResponse).toHaveBeenCalledWith(
      251,
      document.semanticRun!.run_id,
      "items.jsonl",
      expect.any(AbortSignal),
    );
  const graph = buildAnalysisGraph(data, {
    selectedId: first.id,
    items: firstResult.items,
    query: "Item",
  });
  expect(graph.nodes.map((node) => node.id)).toEqual([first.id, "item:item-0"]);
});

it("does not conceal a failed page as a complete job graph", async () => {
  vi.mocked(getJobLineageDocuments).mockRejectedValueOnce(new Error("문서 조회 실패"));
  await expect(loadAnalysis(251)).rejects.toThrow("문서 조회 실패");
  expect(getRunFileResponse).not.toHaveBeenCalled();
});

it("returns 1,500 documents without requesting artifacts", async () => {
  const data = Array.from({ length: 1500 }, (_, i): LineageDocument => ({
    ...documents[0],
    source_id: `source-${i}`,
    source_path: `/${i}.md`,
    chain: [run(`run-${i}`, "semantic"), run("shared-relation", "relation")],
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
  const result = await loadAnalysis(251);
  expect(result.documents).toHaveLength(1500);
  expect(result.documents[0].semanticRun?.run_id).toBe("run-0");
  expect(getJobLineageDocuments).toHaveBeenCalledTimes(8);
  expect(getRunFileResponse).not.toHaveBeenCalled();
});
