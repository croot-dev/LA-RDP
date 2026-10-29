import {
  candidateKey,
  type Candidate,
  type CandidateFilter,
  type CandidateRef,
} from "@/lib/api/candidates";

export const REVIEW_PAGE_SIZE = 10;
export const REVIEW_STATUSES = ["CANDIDATE", "ACTIVE", "REJECTED", "INACTIVE"] as const;

export interface CandidateReviewState {
  busy: boolean;
  dirty: boolean;
}

export interface ReviewFilters {
  status: Candidate["status"];
  kind: Candidate["candidate_type"] | "ALL";
  domain: string | null;
  query: string;
  page: number;
}

/** Job 범위는 필터 초기화·페이지 이동과 무관하게 항상 유지한다. */
export function jobCandidateFilter(jobId: number, filters: ReviewFilters): CandidateFilter {
  return {
    job_id: jobId,
    status: filters.status,
    candidate_type: filters.kind === "ALL" ? undefined : filters.kind,
    domain_cd: filters.domain ?? "",
    q: filters.query.trim(),
    page: filters.page,
    size: REVIEW_PAGE_SIZE,
  };
}

/** 승인·반려한 후보를 제외하고 다음 후보, 없으면 앞쪽의 남은 후보로 이동한다. */
export function nextReviewCandidate(
  items: CandidateRef[],
  reviewed: CandidateRef,
): CandidateRef | null {
  const index = items.findIndex((item) => candidateKey(item) === candidateKey(reviewed));
  if (index < 0) return items[0] ?? null;
  return items[index + 1] ?? items[index - 1] ?? null;
}
