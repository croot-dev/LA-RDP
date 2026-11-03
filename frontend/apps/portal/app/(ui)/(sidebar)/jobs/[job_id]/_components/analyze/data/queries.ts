import { queryOptions, type QueryClient } from "@tanstack/react-query";

import { getRunFileResponse } from "@/lib/api/artifacts";
import { getJobLineageDocuments, type LineageDocument } from "@/lib/api/lineage";
import { readJsonLines } from "@/lib/jsonl";
import { readTextPreview } from "@/lib/text-preview";
import { documentName } from "../lineage/model";
import { MANIFEST_EAGER_LIMIT } from "./limits";
import { parseItems, parseManifest, parseValidation, record, text } from "./parse";
import type { AnalysisData, AnalysisDocument } from "./types";

export function latestRun(document: LineageDocument, stage: string) {
  return (
    document.chain
      .filter((run) => run.stage_id === stage)
      .sort(
        (a, b) =>
          (b.requested_at ?? "").localeCompare(a.requested_at ?? "") ||
          b.attempt_seq - a.attempt_seq,
      )[0] ?? null
  );
}

/** 산출물 조회를 제한된 동시성으로 실행해 큰 Job에서도 요청이 한꺼번에 몰리지 않게 한다. */
async function mapLimited<T, R>(values: T[], fn: (value: T) => Promise<R>): Promise<R[]> {
  const result: R[] = new Array(values.length);
  let cursor = 0;
  await Promise.all(
    Array.from({ length: Math.min(4, values.length) }, async () => {
      while (cursor < values.length) {
        const index = cursor++;
        result[index] = await fn(values[index]);
      }
    }),
  );
  return result;
}

async function artifactJson(
  jobId: number,
  runId: string,
  file: string,
  signal?: AbortSignal,
): Promise<unknown> {
  const response = await getRunFileResponse(jobId, runId, file, signal);
  const { text } = await readTextPreview(response, signal);
  return JSON.parse(text) as unknown;
}

async function artifactLines(jobId: number, runId: string, file: string, signal?: AbortSignal) {
  return readJsonLines(
    await getRunFileResponse(jobId, runId, file, signal),
    signal,
    20 * 1024 * 1024,
  );
}

export async function loadAnalysis(jobId: number, signal?: AbortSignal): Promise<AnalysisData> {
  const first = await getJobLineageDocuments(jobId, { page: 1, size: 200 }, signal);
  const rest = await mapLimited(
    Array.from({ length: Math.max(0, Math.min(first.total_pages, 25) - 1) }, (_, i) => i + 2),
    (page) => getJobLineageDocuments(jobId, { page, size: 200 }, signal),
  );
  const pages = [first, ...rest];
  const sources = [
    ...new Map(pages.flatMap((page) => page.documents).map((doc) => [doc.source_id, doc])).values(),
  ];
  const warnings: string[] = [];
  if (sources.some((document) => document.lineage_coverage === "UNRECORDED"))
    warnings.push("일부 문서의 실행 연결 기록이 없어 분석 산출물 연결이 제한됩니다.");
  if (pages.some((p) => p.documents_truncated) || sources.length < first.total)
    warnings.push(`문서 ${sources.length.toLocaleString()}개 표시 · 조회 범위 제한`);
  if (pages.some((p) => p.edges_truncated))
    warnings.push("일부 실행 계보가 생략되어 산출물 연결이 제한될 수 있습니다.");
  const documents = await mapLimited(sources, async (lineage): Promise<AnalysisDocument> => {
    const semanticRun = latestRun(lineage, "semantic");
    const base = {
      id: lineage.source_id,
      name: documentName(lineage),
      lineage,
      semanticRun,
      manifest: null,
      docId: text(record(semanticRun?.lineage_info).doc_id),
      error: null,
    };
    if (!semanticRun || semanticRun.status !== "COMPLETED" || sources.length > MANIFEST_EAGER_LIMIT)
      return base;
    try {
      const manifest = parseManifest(
        await artifactJson(jobId, semanticRun.run_id, "semantic_manifest.json", signal),
      );
      return { ...base, manifest };
    } catch (error) {
      signal?.throwIfAborted();
      return {
        ...base,
        error: error instanceof Error ? error.message : "의미 분석 정보 조회 실패",
      };
    }
  });
  const failed = documents.filter((doc) => doc.error).length;
  if (failed) warnings.push(`문서 ${failed}개의 의미 분석 정보를 불러오지 못했습니다.`);
  return {
    documents,
    warnings,
    total: first.total,
  };
}

const ANALYSIS = "job-analysis";
const ARTIFACT = "job-analysis-artifact";
const policy = { staleTime: 60_000, retry: false, refetchOnWindowFocus: false } as const;

/** 문서 목록과 모든 산출물 조회의 재조회. */
export function invalidateAnalysis(client: QueryClient, jobId: number) {
  return Promise.all([
    client.invalidateQueries({ queryKey: [ANALYSIS, jobId] }),
    client.invalidateQueries({ queryKey: [ARTIFACT, jobId] }),
  ]);
}

export const analysisQueryOptions = (jobId: number) =>
  queryOptions({
    queryKey: [ANALYSIS, jobId],
    queryFn: ({ signal }) => loadAnalysis(jobId, signal),
    ...policy,
  });
export const manifestQueryOptions = (jobId: number, runId: string, attempt: number) =>
  queryOptions({
    queryKey: [ARTIFACT, jobId, runId, "manifest", attempt],
    queryFn: async ({ signal }) =>
      parseManifest(await artifactJson(jobId, runId, "semantic_manifest.json", signal)),
    enabled: Boolean(runId),
    ...policy,
  });
export const itemsQueryOptions = (jobId: number, runId: string, docId: string) =>
  queryOptions({
    queryKey: [ARTIFACT, jobId, runId, "items", docId],
    queryFn: async ({ signal }) =>
      parseItems(await artifactLines(jobId, runId, "items.jsonl", signal), docId),
    enabled: Boolean(runId && docId),
    ...policy,
  });
export const validationQueryOptions = (jobId: number, runId: string) =>
  queryOptions({
    queryKey: [ARTIFACT, jobId, runId, "validation"],
    queryFn: async ({ signal }) =>
      parseValidation(await artifactJson(jobId, runId, "validation_report.json", signal)),
    enabled: Boolean(runId),
    ...policy,
  });
