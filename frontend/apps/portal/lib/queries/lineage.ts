import { queryOptions } from "@tanstack/react-query";

import { getJobLineageDocuments } from "@/lib/api/lineage";

/** 계보 조회의 캐시 키. 키를 아는 유일한 자리. */
const LINEAGE = "lineage";

/**
 * Job 의 원천 문서 목록과 각 문서의 처리 흐름.
 *
 * @remarks
 * 폴링하지 않음. 문서마다 `lineage_info` 를 실어 응답이 커서, 갱신은 명시적 새로고침으로만.
 * 페이지 이동 중에는 이전 목록을 유지해 목록 높이가 무너지지 않게 함.
 */
export function lineageDocumentsQueryOptions(
  jobId: number,
  query: { q: string; page: number; size: number },
) {
  return queryOptions({
    queryKey: [LINEAGE, "documents", jobId, query],
    queryFn: ({ signal }) => getJobLineageDocuments(jobId, query, signal),
    placeholderData: (previous) => previous,
  });
}

/**
 * 원천 문서 하나의 처리 흐름. 목록의 현재 페이지에 없는 문서를 직접 링크로 열 때만 사용.
 *
 * @param sourceId - 문서의 `source_id`. 1단계 run 의 `run_id`
 * @returns 문서와 간선 상한 초과 여부. 응답에 문서가 없으면 `document` 가 `null`
 */
export function lineageDocumentQueryOptions(jobId: number, sourceId: string) {
  return queryOptions({
    queryKey: [LINEAGE, "document", jobId, sourceId],
    queryFn: async ({ signal }) => {
      const result = await getJobLineageDocuments(
        jobId,
        { run_id: sourceId, page: 1, size: 1 },
        signal,
      );
      return {
        document: result.documents.find((item) => item.source_id === sourceId) ?? null,
        edgesTruncated: result.edges_truncated,
      };
    },
    retry: false,
  });
}
