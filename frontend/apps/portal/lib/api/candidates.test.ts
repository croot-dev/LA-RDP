import { QueryClient } from "@tanstack/react-query";
import { beforeEach, expect, it, vi } from "vitest";
import { parseJsonLines } from "@/lib/jsonl";
import { candidateEvidenceBlocksQueryOptions } from "@/lib/queries/candidates";
import { getStorageFileResponse } from "./artifacts";
import {
  candidateBlockReference,
  candidateEvidenceBlock,
  candidateKey,
  getCandidateEvidenceBlocks,
  listCandidates,
  reviewCandidate,
  reviewCandidates,
  type Candidate,
} from "./candidates";

const { get, post } = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));
vi.mock("./client", () => ({
  apiClient: { GET: get, POST: post },
  detailOf: (error: { detail?: string }) => error?.detail ?? "요청 실패",
}));
vi.mock("./artifacts", () => ({ getStorageFileResponse: vi.fn() }));
beforeEach(() => vi.clearAllMocks());

it("combines the Job ID with the other filters in the server request", async () => {
  get.mockResolvedValue({ data: { items: [], total: 0 } });
  const query = { job_id: 204, status: "CANDIDATE", domain_cd: "TEC-3", page: 2 } as const;
  await listCandidates(query);
  expect(get).toHaveBeenCalledWith("/api/v1/governance/candidates", {
    params: { query },
    signal: undefined,
  });
});

const candidate = (candidate_type: Candidate["candidate_type"], subject_id: number) =>
  ({
    candidate_type,
    subject_id,
    status: "CANDIDATE",
    discovered_text: `${candidate_type} ${subject_id}`,
  }) as Candidate;

it("keeps identities distinct when different masters use the same numeric id", () => {
  expect(candidateKey(candidate("TERM", 1))).not.toBe(candidateKey(candidate("EXPRESSION", 1)));
});

it("sends the review reason to the matching existing status endpoint", async () => {
  post.mockResolvedValue({ data: {} });
  await reviewCandidate(candidate("EXPRESSION", 7), "REJECTED", "  중복 표현  ");
  expect(post).toHaveBeenCalledWith("/api/v1/governance/expressions/{expression_id}/status", {
    params: { path: { expression_id: 7 } },
    body: { status: "REJECTED", review_comment: "중복 표현" },
  });
});

it("requires a rejection reason without submitting an empty decision", async () => {
  await expect(reviewCandidate(candidate("TERM", 1), "REJECTED", "  ")).rejects.toThrow(
    "반려 사유",
  );
  expect(post).not.toHaveBeenCalled();
});

it("retains failures for retry and continues processing the other selected candidates", async () => {
  post.mockResolvedValueOnce({ error: { detail: "근거 없음" } }).mockResolvedValue({ data: {} });
  const term = candidate("TERM", 1);
  const expression = candidate("EXPRESSION", 1);
  const rule = candidate("RULE", 1);
  const report = await reviewCandidates([expression, rule, term], "ACTIVE", "확인");
  expect(post.mock.calls[0][0]).toBe("/api/v1/governance/terms/{term_id}/status");
  expect(report.succeeded).toEqual([expression, rule]);
  expect(report.failed).toEqual([{ item: term, message: "근거 없음" }]);
});

it("uses the exact file URI and decoded block fragment without guessing a run path", () => {
  expect(
    candidateBlockReference({
      ref_type: "block",
      ref_id: "s3://bucket/a/blocks.jsonl#block%2D0002",
    }),
  ).toEqual({ uri: "s3://bucket/a/blocks.jsonl", blockId: "block-0002" });
  for (const ref_id of [
    "s3://bucket/a/blocks.jsonl",
    "s3://bucket/a/blocks.jsonl#",
    "s3://bucket/a/blocks.jsonl#%ZZ",
    "s3://bucket/a/sections.jsonl#block-1",
    new URL("blocks.jsonl#block-1", import.meta.url).href,
  ])
    expect(candidateBlockReference({ ref_type: "block", ref_id })).toBeNull();
  expect(
    candidateBlockReference({ ref_type: "section", ref_id: "s3://bucket/blocks.jsonl#block-1" }),
  ).toBeNull();
});

it("reads the referenced block text verbatim and keeps its generated-source marker", async () => {
  const uri = "s3://bucket/a/blocks.jsonl";
  const controller = new AbortController();
  const text = "  실제 블록\n<script>텍스트</script> 😀  ";
  vi.mocked(getStorageFileResponse).mockResolvedValue(
    new Response(
      [
        JSON.stringify({ block_id: "block-0001", text: "다른 블록" }),
        JSON.stringify({ block_id: "block-0002", text, page: 3, epistemic_status: "generated" }),
      ].join("\n"),
    ),
  );
  const file = await getCandidateEvidenceBlocks(uri, controller.signal);
  expect(getStorageFileResponse).toHaveBeenCalledWith(uri, controller.signal);
  expect(candidateEvidenceBlock(file, "block-0002")).toEqual({
    text,
    page: 3,
    generated: true,
    invalidLines: 0,
  });
});

it("does not substitute another block when the referenced block is missing, ambiguous or lacks text", () => {
  const missing = parseJsonLines('{"block_id":"other","text":"wrong text"}');
  expect(() => candidateEvidenceBlock(missing, "block-1")).toThrow("찾을 수 없습니다");
  const duplicate = parseJsonLines(
    '{"block_id":"block-1","text":"a"}\n{"block_id":"block-1","text":"b"}',
  );
  expect(() => candidateEvidenceBlock(duplicate, "block-1")).toThrow("중복");
  expect(() => candidateEvidenceBlock(parseJsonLines('{"block_id":"block-1"}'), "block-1")).toThrow(
    "text 필드",
  );
  expect(
    candidateEvidenceBlock(parseJsonLines('{"block_id":"block-1","text":""}'), "block-1").text,
  ).toBe("");
});

it("reports corrupt lines while preserving a readable matching block", () => {
  const file = parseJsonLines('invalid\n{"block_id":"block-1","text":"valid"}');
  expect(candidateEvidenceBlock(file, "block-1")).toMatchObject({ text: "valid", invalidLines: 1 });
  expect(() => candidateEvidenceBlock(file, "block-2")).toThrow("일부를 읽지 못해");
});

it("shares file downloads between block references and separates different file URIs", async () => {
  vi.mocked(getStorageFileResponse).mockImplementation(
    async () =>
      new Response('{"block_id":"block-1","text":"first"}\n{"block_id":"block-2","text":"second"}'),
  );
  const client = new QueryClient();
  try {
    const options = candidateEvidenceBlocksQueryOptions("s3://bucket/a/blocks.jsonl");
    const [first, second] = await Promise.all([
      client.fetchQuery(options),
      client.fetchQuery(options),
    ]);
    expect(candidateEvidenceBlock(first, "block-1").text).toBe("first");
    expect(candidateEvidenceBlock(second, "block-2").text).toBe("second");
    await client.fetchQuery(options);
    expect(getStorageFileResponse).toHaveBeenCalledTimes(1);
    await client.fetchQuery(candidateEvidenceBlocksQueryOptions("s3://bucket/b/blocks.jsonl"));
    expect(getStorageFileResponse).toHaveBeenCalledTimes(2);
  } finally {
    client.clear();
  }
});

it("surfaces source access failures without returning text", async () => {
  vi.mocked(getStorageFileResponse).mockRejectedValue(new Error("접근 권한이 없습니다"));
  await expect(getCandidateEvidenceBlocks("s3://bucket/a/blocks.jsonl")).rejects.toThrow(
    "접근 권한",
  );
});
