import type { JobCounts, JobFilter, JobState } from "@/lib/api/jobs";

/**
 * Job 목록의 필터 규칙.
 *
 * @remarks
 * 선택지 정의와 화면 상태 → 질의 변환을 컴포넌트에서 분리. 컴포넌트 안에 두면 선택지
 * 추가와 빈 목록 문구 수정이 같은 파일 변경을 유발.
 *
 * @packageDocumentation
 */

/** 상태 필터의 선택지 하나. */
export type JobStateOption = {
  key: JobState;
  label: string;
  /** 선택지에 표시할 건수. 현재 필터와 무관한 전체 집계 */
  count: (counts: JobCounts) => number;
  /** 글자 색 클래스 */
  tone: string;
};

/**
 * 상태 필터의 선택지. 순서는 Job 이 거치는 차례.
 *
 * @remarks
 * `전체` 는 선택지가 아니라 선택 없음이므로 제외. 값으로 두면 `전체 + 실패` 같은 모순된
 * 선택이 가능. 화면의 `전체` 칩은 {@link ALL}.
 */
export const STATE_OPTIONS: readonly JobStateOption[] = [
  { key: "DRAFT", label: "대기", count: (c) => c.draft, tone: "text-muted-foreground" },
  { key: "RUNNING", label: "실행 중", count: (c) => c.running, tone: "text-status-running" },
  { key: "STANDBY", label: "검토필요", count: (c) => c.standby, tone: "text-status-review" },
  { key: "DONE", label: "완료", count: (c) => c.done, tone: "text-status-success" },
  { key: "FAILED", label: "실패", count: (c) => c.failed, tone: "text-status-error" },
];

/** `전체` 칩. 상태가 아니라 선택 없음이므로 {@link STATE_OPTIONS} 밖에 위치. */
export const ALL = {
  label: "전체",
  count: (counts: JobCounts) => counts.total,
  tone: "",
} as const;

/**
 * 칩 하나를 켜고 끈 결과.
 *
 * @remarks
 * 반환 순서는 선택한 차례가 아니라 {@link STATE_OPTIONS} 순서. 같은 선택이 항상 같은
 * 배열이어야 질의 키가 일정하며, 순서가 다르면 동일 조건에 캐시가 중복 생성.
 *
 * @param states - 현재 선택된 상태
 * @param target - 누른 칩
 * @returns 선택지 순서로 정렬된 상태
 */
export function toggleState(states: JobState[], target: JobState): JobState[] {
  const next = new Set(states);
  if (!next.delete(target)) next.add(target);
  return STATE_OPTIONS.map((option) => option.key).filter((key) => next.has(key));
}

export const EMPTY_COUNTS: JobCounts = {
  total: 0,
  draft: 0,
  running: 0,
  standby: 0,
  done: 0,
  failed: 0,
};

/** 화면이 보유한 필터 값. */
export type JobFilterState = {
  keyword: string;
  /** 선택한 상태. 빈 배열이 전체 */
  states: JobState[];
  page: number;
  pageSize: number;
};

/**
 * 화면 필터 상태를 API 질의로 변환.
 *
 * @remarks
 * 상태 여럿은 쉼표로 연결. 빈 배열은 빈 문자열이 되어 전체 조회.
 * 필터링은 서버 담당 — 화면에서 수신 후 거르면 페이지 분할 결과와 불일치.
 */
export function toQuery(filter: JobFilterState): JobFilter {
  return {
    q: filter.keyword.trim(),
    state: filter.states.join(","),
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
  return filter.keyword.trim() !== "" || filter.states.length > 0;
}
