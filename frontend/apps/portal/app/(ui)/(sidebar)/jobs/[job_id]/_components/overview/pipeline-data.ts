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

/** Pipeline 상태 한 줄. `id` 는 sankey 의 색 키와 같아야 두 그림의 색이 맞는다. */
export interface PipelineStatusRow {
  id: string;
  label: string;
  value: number;
  /** `progress` 는 아직 도는 것, `result` 는 끝난 것. sankey 는 `result` 만 그린다 */
  role: "progress" | "result";
}

/**
 * 단계 진행을 화면에 그릴 여섯 줄로.
 *
 * @remarks
 * 순서는 run 이 지나는 순서다 — 등록 → 요청 → 처리 중 → 완료·실패·중단. 상태 목록과
 * sankey 가 같은 배열을 쓰므로 둘의 수치가 어긋날 수 없다.
 *
 * `id` 를 대문자로 두는 이유는 `lib/charts/theme.ts` 의 색 키와 맞추기 위함이다.
 */
export function pipelineStatusRows(counts: StageCounts): PipelineStatusRow[] {
  return [
    { id: "REGISTERED", label: "등록", value: counts.registered, role: "progress" },
    { id: "REQUESTED", label: "요청", value: counts.requested, role: "progress" },
    { id: "RUNNING", label: "처리 중", value: counts.running, role: "progress" },
    { id: "COMPLETED", label: "완료", value: counts.completed, role: "result" },
    { id: "FAILED", label: "실패", value: counts.failed, role: "result" },
    { id: "ABORTED", label: "중단", value: counts.aborted, role: "result" },
  ];
}

/** sankey 의 칸 하나. */
export interface SankeyNode {
  id: string;
  label: string;
  value: number;
  role?: "source" | "process" | "result";
  color?: string;
  /** 툴팁에 한 줄 덧붙일 설명. 칸 이름만으로 부족할 때만 채운다 */
  detail?: string;
}

/** sankey 의 이음선 하나. */
export interface SankeyLink {
  source: string;
  target: string;
  value: number;
}

export interface SankeyData {
  nodes: SankeyNode[];
  links: SankeyLink[];
}

/**
 * 상태를 sankey 의 색 키로. 색은 `theme.ts` 의 `sankey` 가 갖는다.
 *
 * @remarks
 * 진행 중인 상태도 칸으로 만든다. `counts` 의 여섯 값은 서로 겹치지 않아(run 하나는
 * 한 상태에만 있다) 합이 `total` 이므로, 빠뜨리면 그만큼 흐름이 사라진다.
 */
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
 * 상태 목록의 점 · sankey 의 칸 · 산출물 목록의 점이 모두 이것을 쓴다. 세 곳이 각자
 * 색을 정하면 같은 상태가 화면마다 다른 색이 된다.
 *
 * @param status - `REGISTERED` · `REQUESTED` · `RUNNING` · `COMPLETED` · `FAILED` · `ABORTED`,
 * 또는 sankey 의 색 키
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

/**
 * 수집 단계의 흐름: 원천 여럿 → 수집 → 결과 셋.
 *
 * @remarks
 * 두 응답이 각자 아는 것만 낸다. 왼쪽(어느 원천에서 몇 건인가)은 `connections` 가,
 * 오른쪽(그 건들이 지금 어느 상태인가)은 `counts` 가 정본이다. 오른쪽을 `connections`
 * 의 합으로 내면 상태 목록과 같은 수를 두 곳에서 따로 세게 되고, 둘이 어긋나면 어느
 * 쪽이 맞는지 화면만 보고는 알 수 없다.
 *
 * 끝난 것만이 아니라 **아직 도는 상태도 칸으로 만든다.** `counts` 의 여섯 값은 서로
 * 겹치지 않아 합이 `total` 이다 — 진행 중을 빼면 그만큼 오른쪽이 비어 흐름이 새 나간
 * 것처럼 보인다.
 *
 * 값이 0 인 상태는 칸도 이음선도 만들지 않는다. echarts 가 두께 0 인 선을 그리면
 * 칸만 남고 흐름이 없는 것처럼 보인다.
 *
 * @param rows - 원천별 수집 결과. 흐름의 왼쪽
 * @param counts - 수집 단계의 진행. 흐름의 오른쪽
 * @returns 칸과 이음선. 원천이 없으면 둘 다 빈 배열
 */
export function collectSankeyData(
  rows: readonly JobConnectionRow[],
  counts: StageCounts | undefined,
): SankeyData {
  if (rows.length === 0 || !counts) return { nodes: [], links: [] };

  const sources: SankeyNode[] = rows.map((row) => ({
    id: `connection-${row.job_connection_id}`,
    label: row.connection_nm,
    value: row.total,
    role: "source",
  }));

  // 칸의 순서와 이름을 상태 목록과 한 곳에서 가져온다. 따로 적으면 둘이 갈린다.
  const results: SankeyNode[] = pipelineStatusRows(counts)
    .filter((status) => status.value > 0)
    .map((status) => ({
      id: STATUS_NODE[status.id],
      label: status.label,
      value: status.value,
      role: "result",
    }));

  const collected = results.reduce((total, result) => total + result.value, 0);

  const links: SankeyLink[] = [];
  rows.forEach((row) => {
    const from = `connection-${row.job_connection_id}`;
    if (row.total > 0) links.push({ source: from, target: "collection", value: row.total });
  });
  results.forEach((result) => {
    links.push({ source: "collection", target: result.id, value: result.value });
  });

  return {
    nodes: [
      ...sources,
      { id: "collection", label: "수집", value: collected, role: "process" },
      ...results,
    ],
    links,
  };
}
