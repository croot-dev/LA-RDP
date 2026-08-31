import type { JobCounts, JobFilter } from "@/lib/api/job-list";

/**
 * Job 목록의 필터 규칙.
 *
 * @remarks
 * 칩 정의와 화면 상태 → 질의 변환을 컴포넌트에서 분리. 컴포넌트 안에 두면 칩 추가와
 * 빈 목록 문구 수정이 같은 파일 변경을 유발.
 *
 * @packageDocumentation
 */

/** `전체` 칩의 key. 상태 미선택과 동일하며 질의에서는 빈 값으로 전송. */
export const ALL = "all";

/** 필터 칩 하나. 화면설계서의 다섯 칸에 대응. */
export type JobChip = {
  key: string;
  label: string;
  /** 칩에 표시할 건수. 현재 필터와 무관한 전체 집계 */
  count: (counts: JobCounts) => number;
  /** 글자 색 클래스. `전체` 는 빈 문자열 */
  tone: string;
};

export const CHIPS: readonly JobChip[] = [
  { key: ALL, label: "전체", count: (c) => c.total, tone: "" },
  { key: "scanning", label: "스캔 중", count: (c) => c.scanning, tone: "text-status-running" },
  { key: "running", label: "실행 중", count: (c) => c.running, tone: "text-status-running" },
  { key: "failed", label: "실패", count: (c) => c.failed, tone: "text-status-error" },
  { key: "inactive", label: "비활성", count: (c) => c.inactive, tone: "text-muted-foreground" },
];

export const EMPTY_COUNTS: JobCounts = {
  total: 0,
  scanning: 0,
  running: 0,
  failed: 0,
  inactive: 0,
};

/** 화면이 보유한 필터 값. */
export type JobFilterState = {
  keyword: string;
  state: string;
  page: number;
  pageSize: number;
};

/** 화면 필터 상태를 API 질의로 변환. `전체` 는 상태 미전송. */
export function toQuery(filter: JobFilterState): JobFilter {
  return {
    q: filter.keyword.trim(),
    state: filter.state === ALL ? "" : filter.state,
    page: filter.page,
    size: filter.pageSize,
  };
}

/**
 * 필터 적용 여부.
 *
 * @remarks
 * 빈 목록 문구 분기에 사용. 등록된 Job 이 없는 경우와 조건에 맞는 Job 이 없는 경우는
 * 사용자가 취할 조치가 상이.
 */
export function isFiltered(filter: JobFilterState): boolean {
  return filter.keyword.trim() !== "" || filter.state !== ALL;
}
