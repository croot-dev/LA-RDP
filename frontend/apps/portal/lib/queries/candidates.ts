import { queryOptions, useQueryClient } from "@tanstack/react-query";
import {
  getCandidate,
  getCandidateEvidenceBlocks,
  listCandidates,
  type CandidateFilter,
  type CandidateRef,
} from "@/lib/api/candidates";

export const candidatesQueryOptions = (filter: CandidateFilter) =>
  queryOptions({
    queryKey: ["candidates", "list", filter],
    queryFn: ({ signal }) => listCandidates(filter, signal),
  });

export const candidateQueryOptions = (item: CandidateRef, page = 1) =>
  queryOptions({
    queryKey: ["candidates", "detail", item.candidate_type, item.subject_id, page],
    queryFn: ({ signal }) => getCandidate(item, page, signal),
  });

/** 블록 ID가 달라도 같은 파일은 한 번만 조회한다. 검토 상태 변경과 별도로 캐시한다. */
export const candidateEvidenceBlocksQueryOptions = (uri: string) =>
  queryOptions({
    queryKey: ["candidate-evidence-blocks", uri],
    queryFn: ({ signal }) => getCandidateEvidenceBlocks(uri, signal),
    staleTime: 5 * 60_000,
    gcTime: 60_000,
    retry: false,
    refetchOnWindowFocus: false,
  });

/** 승인한 항목이 용어·규칙 관리와 관계 탐색에도 즉시 나타나도록 갱신한다. */
export function useRefreshCandidates() {
  const client = useQueryClient();
  return () =>
    Promise.all(
      ["candidates", "terms", "rules", "governance-relations"].map((key) =>
        client.invalidateQueries({ queryKey: [key] }),
      ),
    );
}
