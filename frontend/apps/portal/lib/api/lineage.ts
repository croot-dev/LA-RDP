import type { components, paths } from "@ardp/api-client";

import { apiClient, detailOf } from "@/lib/api/client";

/**
 * `ardp-app-orchestrator` 의 계보 API. 게이트웨이가 `/api/v1/jobs/definitions/*` 로 중계.
 *
 * @packageDocumentation
 */

export type LineageDocuments = components["schemas"]["Orchestrator_JobDocumentsLineageOut"];
export type LineageDocument = LineageDocuments["documents"][number];
export type LineageRun = LineageDocument["chain"][number];

/** 문서 목록 조회 조건. `q` 는 `source_path` 부분일치이며 이름 검색이 아님 */
export type LineageDocumentsQuery = Pick<
  NonNullable<
    paths["/api/v1/jobs/definitions/jobs/{job_id}/lineage/documents"]["get"]["parameters"]["query"]
  >,
  "q" | "page" | "size" | "run_id"
>;

/**
 * Job 의 원천 문서별 처리 흐름.
 *
 * @param query - `run_id` 지정 시 그 문서 하나로 좁힘. 이 Job 의 1단계 run 이 아니면 404
 */
export async function getJobLineageDocuments(
  jobId: number,
  query: LineageDocumentsQuery,
  signal?: AbortSignal,
): Promise<LineageDocuments> {
  if (!Number.isSafeInteger(jobId) || jobId <= 0) throw new Error("올바르지 않은 Job 번호입니다.");
  const { data, error } = await apiClient.GET(
    "/api/v1/jobs/definitions/jobs/{job_id}/lineage/documents",
    { params: { path: { job_id: jobId }, query }, signal },
  );
  if (error || !data) throw new Error(`처리 흐름 조회 실패: ${detailOf(error)}`);
  if (data.job_id !== jobId) throw new Error("요청한 Job과 처리 흐름 응답이 다릅니다.");
  return data;
}
