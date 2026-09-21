import type { JobConnectionRow, StageCounts } from "@/lib/api/jobs";
import { ECHARTS_THEME } from "@/lib/charts/theme";

import type { JobTone } from "../../../_components/job-ui";

/**
 * 화면의 STEP 식별자를 API 의 단계 식별자로.
 *
 * @remarks
 * 수집만 이름이 갈린다 — 화면은 mock 의 `collect`, API 는 `ingest`. 상세가 mock 을
 * 벗어나면 양쪽 모두 `ingest` 가 되므로 이 함수는 사라진다.
 */
export function stageIdOf(stepId: string): string {
  return stepId === "collect" ? "ingest" : stepId;
}

/** Pipeline 상태 한 줄. `id` 는 `lib/charts/theme.ts` 의 색 키와 같다. */
export interface PipelineStatusRow {
  id: string;
  label: string;
  value: number;
}

/**
 * 단계 진행을 화면에 그릴 여섯 줄로.
 *
 * @remarks
 * 순서는 run 이 지나는 순서다 — 등록 → 요청 → 처리 중 → 완료·실패·중단.
 *
 * `id` 를 대문자로 두는 이유는 `lib/charts/theme.ts` 의 색 키와 맞추기 위함이다.
 */
export function pipelineStatusRows(counts: StageCounts): PipelineStatusRow[] {
  return [
    { id: "REGISTERED", label: "등록", value: counts.registered },
    { id: "REQUESTED", label: "요청", value: counts.requested },
    { id: "RUNNING", label: "처리 중", value: counts.running },
    { id: "COMPLETED", label: "완료", value: counts.completed },
    { id: "FAILED", label: "실패", value: counts.failed },
    { id: "ABORTED", label: "중단", value: counts.aborted },
  ];
}

/** `orc_run.status` 를 `theme.ts` 의 색 키로. */
const STATUS_NODE: Record<string, string> = {
  REGISTERED: "input",
  REQUESTED: "source",
  RUNNING: "scan",
  COMPLETED: "success",
  FAILED: "failed",
  ABORTED: "excluded",
};

/**
 * `orc_run.status` 의 표시 색.
 *
 * @remarks
 * 상태 목록의 점과 산출물 목록의 점이 모두 이것을 쓴다. 두 곳이 각자 색을 정하면 같은
 * 상태가 화면마다 다른 색이 된다.
 *
 * @param status - `REGISTERED` · `REQUESTED` · `RUNNING` · `COMPLETED` · `FAILED` · `ABORTED`,
 * 또는 `theme.ts` 의 색 키
 * @returns CSS 색상값. 모르는 값이면 중단과 같은 색
 */
export function statusColor(status: string): string {
  const colors = ECHARTS_THEME.sankey;
  const key = STATUS_NODE[status] ?? status;
  const color = colors[key as keyof typeof colors];
  return typeof color === "string" ? color : colors.excluded;
}

/** `orc_run.status` 의 한글 표기. 상태 목록의 낱말과 같아야 한다. */
const STATUS_LABEL: Record<string, string> = {
  REGISTERED: "등록",
  REQUESTED: "요청",
  RUNNING: "처리 중",
  COMPLETED: "완료",
  FAILED: "실패",
  ABORTED: "중단",
};

/** 그 상태의 표기. 모르는 값은 그대로 보여준다 — 빈 칸보다 낫다. */
export function statusLabel(status: string): string {
  return STATUS_LABEL[status] ?? status;
}

/** `orc_run.status` 의 배지 톤. `statusColor` 와 달리 {@link StatusBadge} 가 쓴다. */
const STATUS_TONE: Record<string, JobTone> = {
  COMPLETED: "success",
  FAILED: "error",
  RUNNING: "running",
};

/** 그 상태의 배지 톤. 모르는 값은 대기로 본다. */
export function statusTone(status: string): JobTone {
  return STATUS_TONE[status] ?? "waiting";
}

/**
 * `orc_run.status` 의 전체 목록. 순서는 run 이 지나는 순서다.
 *
 * @remarks
 * 상태 필터의 선택지가 이것을 쓴다. `pipelineStatusRows` 와 순서가 같아야 상태
 * 목록에서 본 차례대로 고를 수 있다.
 */
export const RUN_STATUSES = [
  "REGISTERED",
  "REQUESTED",
  "RUNNING",
  "COMPLETED",
  "FAILED",
  "ABORTED",
] as const;

/**
 * 더 이상 바뀌지 않는 run 상태.
 *
 * @remarks
 * 목록에서 실제로 찾는 것은 「끝났는가」다. 색이 여섯이라 색만으로는 훑을 때 구분되지
 * 않으므로, 산출물 목록이 이 집합으로 칠하기와 테두리를 가른다.
 */
export const SETTLED_STATUS: ReadonlySet<string> = new Set(["COMPLETED", "FAILED", "ABORTED"]);

