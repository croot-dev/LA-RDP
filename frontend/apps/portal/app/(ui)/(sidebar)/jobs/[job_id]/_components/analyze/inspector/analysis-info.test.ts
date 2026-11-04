import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement, type ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, expect, it, vi } from "vitest";
import { getRunFileResponse } from "@/lib/api/artifacts";
import type { LineageRun } from "@/lib/api/lineage";
import { analysisInfoQueryOptions } from "../data/queries";
import type { AnalysisDocument } from "../data/types";
import { AnalysisInfo } from "./analysis-info";
import { DocumentSummary } from "./document-summary";

vi.mock("@/lib/api/artifacts", () => ({ getRunFileResponse: vi.fn() }));

const run = {
  run_id: "semantic-run",
  attempt_seq: 1,
  status: "COMPLETED",
  requested_at: "2026-10-29T04:49:00Z",
  completed_at: "2026-10-29T04:51:00Z",
} as LineageRun;
const manifest = {
  record_version: "internal-version",
  doc_id: "internal-document-id",
  status: "COMPLETED",
  analysis_type: "document",
  chunk_type: "section",
  analysis_model: "Analysis Model",
  router_model: "Router Model",
  embedding_model: null,
  parameters: { enrichment: true, domain_expert: true, governance: false, parquet: true },
  processing: {
    started_at: "2026-10-29T04:49:19Z",
    ended_at: "2026-10-29T04:50:49Z",
    warnings: [{ code: "domain_terms_not_found", message: "참조할 전문 용어가 없습니다." }],
  },
  chunks: [{ id: "hidden-chunk", items: [] }],
  files: [{ name: "hidden-file", sha256: "hidden-hash" }],
};
const options = analysisInfoQueryOptions(251, run.run_id, run.attempt_seq);
const render = (client: QueryClient, child: ReactNode) =>
  renderToStaticMarkup(createElement(QueryClientProvider, { client }, child));

beforeEach(() => {
  vi.resetAllMocks();
  vi.mocked(getRunFileResponse).mockImplementation(
    async () => new Response(JSON.stringify(manifest)),
  );
});

it("does not create a manifest query while analysis information is collapsed", () => {
  const client = new QueryClient();
  const document = { id: "source", name: "Document", semanticRun: run } as AnalysisDocument;
  const html = render(
    client,
    createElement(DocumentSummary, {
      jobId: 251,
      document,
      items: [],
      onSelectItem: vi.fn(),
    }),
  );
  expect(html).toContain("분석 정보");
  expect(html).not.toContain("분석 모델");
  expect(client.getQueryCache().find({ queryKey: options.queryKey })).toBeUndefined();
  expect(getRunFileResponse).not.toHaveBeenCalled();
});

it("loads useful details on demand, reuses the cache, and excludes internal file structure", async () => {
  const client = new QueryClient();
  const info = await client.fetchQuery(options);
  expect(getRunFileResponse).toHaveBeenCalledWith(
    251,
    run.run_id,
    "semantic_manifest.json",
    expect.any(AbortSignal),
  );
  const html = render(client, createElement(AnalysisInfo, { jobId: 251, run }));
  for (const value of [
    "완료",
    "문서 단위",
    "Analysis Model",
    "Router Model",
    "시작",
    "1분 30초",
    "의미 보강",
    "도메인 지식",
    "거버넌스",
    "사용 안 함",
    "참조할 전문 용어가 없습니다.",
  ])
    expect(html).toContain(value);
  for (const value of [
    "internal-document-id",
    "internal-version",
    "hidden-chunk",
    "hidden-file",
    "hidden-hash",
    "chunks",
    "files",
    "parquet",
    "임베딩 모델",
  ])
    expect(html).not.toContain(value);
  expect(info).not.toHaveProperty("chunks");
  expect(info).not.toHaveProperty("files");
  expect(await client.fetchQuery(options)).toEqual(info);
  expect(getRunFileResponse).toHaveBeenCalledTimes(1);
  await client.fetchQuery(analysisInfoQueryOptions(251, run.run_id, 2));
  expect(getRunFileResponse).toHaveBeenCalledTimes(2);
});

it("shows a retry action and the existing run times when detail loading fails", async () => {
  const client = new QueryClient({ defaultOptions: { queries: { retryOnMount: false } } });
  vi.mocked(getRunFileResponse).mockRejectedValue(new Error("분석 정보 조회 실패"));
  await expect(client.fetchQuery(options)).rejects.toThrow("분석 정보 조회 실패");
  const html = render(client, createElement(AnalysisInfo, { jobId: 251, run }));
  expect(html).toContain("분석 정보 조회 실패");
  expect(html).toContain("다시 시도");
  expect(html).toContain("요청");
  expect(html).toContain("종료");
});
