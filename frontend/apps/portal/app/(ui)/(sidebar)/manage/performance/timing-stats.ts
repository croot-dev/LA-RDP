import type { StageTiming, TimingPoint } from "@/lib/api/performance";

/** 단계 식별자의 표시 이름. 모르는 식별자는 호출부가 `?? id` 로 그대로 표시. */
const STAGE_LABEL: Readonly<Record<string, string>> = {
  ingest: "수집",
  extract: "추출",
  semantic: "의미분석",
  relation: "관계분석",
  package: "패키지",
};

export const STAGE_STATUS_LABEL: Readonly<Record<string, string>> = {
  completed: "완료",
  failed: "실패",
  running: "실행 중",
  standby: "검수 대기",
  adopted: "기존 결과 채택",
  not_run: "실행 없음",
};

/** 시간이 확정값이 아닌 상태. 완료된 단계와 같은 값으로 비교 불가. */
export function isOpen(stage: StageTiming): boolean {
  return stage.status === "running" || stage.status === "standby";
}

export function stageLabel(stageId: string): string {
  return STAGE_LABEL[stageId] ?? stageId;
}

/**
 * 동시 처리 수의 표시 이름. 서버가 계보 step 시각으로 센 값이라 단위가 단계마다 다르다.
 *
 * @remarks
 * 의미 분석은 컴포넌트가 청크를 한꺼번에 열고 안에서 차례를 기다리므로, 실제 처리가 아니라
 * 대기를 포함해 진행 중이던 청크 수다.
 */
export function concurrencyLabel(point: Pick<TimingPoint, "stage">): string {
  if (point.stage === "semantic") return "동시 진행 청크 수(대기 포함)";
  if (point.stage === "relation") return "동시 처리 작업 수";
  return "동시 처리 문서 수";
}

/** 단계의 기록 단위. 의미 분석만 Chunk 단위이고 그 앞 단계는 문서 단위. */
export function unitOf(stageId: string): "chunk" | "document" {
  return stageId === "semantic" ? "chunk" : "document";
}

export function seconds(ms: number): string {
  return `${(ms / 1000).toLocaleString("ko-KR", { maximumFractionDigits: ms < 10_000 ? 2 : 1 })}초`;
}

/** 경과 시간의 읽기 쉬운 표기. 1분 이상이면 분·초. */
export function duration(ms: number): string {
  if (ms < 60_000) return seconds(ms);
  const total = Math.round(ms / 1000);
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const rest = total % 60;
  return hours ? `${hours}시간 ${minutes}분` : `${minutes}분 ${rest}초`;
}

/**
 * 선형 보간 분위수.
 *
 * @param sorted - 오름차순으로 정렬된 값
 * @param fraction - 0~1
 */
export function quantile(sorted: number[], fraction: number): number {
  if (!sorted.length) return 0;
  const position = (sorted.length - 1) * fraction;
  const low = Math.floor(position);
  const high = sorted[Math.ceil(position)] ?? sorted[low];
  return sorted[low] + (high - sorted[low]) * (position - low);
}

/** 같은 Chunk(또는 문서)를 가리키는 키. 재시도·step 과 무관하게 같음. */
export function unitKey(point: TimingPoint): string {
  if (point.chunk_no === null) return `${point.job_id}:${point.doc_id}`;
  return [point.job_id, point.doc_id, point.section_id, point.chunk_no, point.section_piece].join(
    ":",
  );
}

/** 의미분석 File 보기: 파일별 동일 Step의 Chunk 처리시간 합계(경과시간 아님). */
export function fileTimingPoints(points: TimingPoint[]): TimingPoint[] {
  const grouped = new Map<string, TimingPoint>();
  for (const point of points) {
    if (point.stage !== "semantic" || point.chunk_no === null) continue;
    const key = JSON.stringify([point.job_id, point.doc_id, point.stage, point.step]);
    const previous = grouped.get(key);
    if (previous) {
      previous.duration_ms += point.duration_ms;
      previous.step_seq = Math.min(previous.step_seq, point.step_seq);
      // 문서의 청크 중 가장 붐빌 때. 청크마다 값이 달라 합계나 평균은 뜻이 없음.
      if (point.concurrent_count != null)
        previous.concurrent_count = Math.max(
          previous.concurrent_count ?? 0,
          point.concurrent_count,
        );
    } else {
      grouped.set(key, {
        ...point,
        chunk_no: null,
        section_id: null,
        section_piece: null,
        started_at: null,
        ended_at: null,
        chunk_length: null,
        chunk_retry_count: null,
      });
    }
  }
  return [
    ...points.filter((point) => point.chunk_no === null && point.stage !== "semantic"),
    ...grouped.values(),
  ];
}

/** 실행 한 건의 키. 재시도는 `attempt_seq` 가 달라 다른 키. */
export function executionKey(point: TimingPoint): string {
  return [point.run_id, point.attempt_seq, unitKey(point), point.step, point.step_seq].join(":");
}

export function modelsOf(point: TimingPoint): string[] {
  return point.models === "UNRECORDED" ? [] : point.models.split(" | ");
}

export type StepStats = {
  step: string;
  /** 계보에 처음 나온 순서. 실행 순서 정렬 기준. */
  order: number;
  units: number;
  executions: number;
  median: number;
  p95: number;
  max: number;
};

/**
 * 개별 실행 기록에서 계산한 분포 요약.
 *
 * @remarks
 * 요약값을 다시 평균내지 않기 위해 언제나 개별 실행 기록에서 계산.
 */
export function summarize(points: TimingPoint[]): Omit<StepStats, "step" | "order"> {
  const values = points.map((point) => point.duration_ms).sort((a, b) => a - b);
  return {
    units: new Set(points.map(unitKey)).size,
    executions: values.length,
    median: quantile(values, 0.5),
    p95: quantile(values, 0.95),
    max: values.at(-1) ?? 0,
  };
}

/**
 * 실행 한 건이 같은 step 실행들 사이에서 차지하는 위치.
 *
 * @returns `slowerThan` 은 이 실행보다 빠른 실행의 비율(%), `ratio` 는 중앙값 대비 배수.
 *   중앙값이 0 이면 `ratio` 는 `null`
 */
export function standing(
  point: TimingPoint,
  points: TimingPoint[],
): { slowerThan: number; ratio: number | null } {
  const faster = points.filter((other) => other.duration_ms < point.duration_ms).length;
  const median = summarize(points).median;
  return {
    slowerThan: points.length ? (faster / points.length) * 100 : 0,
    ratio: median > 0 ? point.duration_ms / median : null,
  };
}

/** step 별 요약. 계보의 실행 순서대로 정렬. */
export function stepStats(points: TimingPoint[]): StepStats[] {
  const groups = new Map<string, { order: number; points: TimingPoint[] }>();
  for (const point of points) {
    const group = groups.get(point.step);
    if (group) {
      group.points.push(point);
      group.order = Math.min(group.order, point.step_seq);
    } else {
      groups.set(point.step, { order: point.step_seq, points: [point] });
    }
  }
  return [...groups]
    .map(([step, group]) => ({ step, order: group.order, ...summarize(group.points) }))
    .sort((a, b) => a.order - b.order || a.step.localeCompare(b.step));
}

/** ISO 시각의 epoch ms. 없거나 읽을 수 없으면 `NaN`. */
export function epoch(value: string | null | undefined): number {
  return value ? Date.parse(value) : Number.NaN;
}

/** run 시도 하나의 키. 같은 run 의 재시도는 다른 키. */
export function runKey(point: TimingPoint): string {
  return `${point.run_id}:${point.attempt_seq}`;
}

/**
 * run 시도마다 가장 이른 step 시작 시각(epoch ms).
 *
 * @remarks
 * run 의 컴포넌트 수신 시각은 계보 밖이라 첫 step 시작을 run 시작으로 사용.
 */
export function runStartsOf(points: TimingPoint[]): Map<string, number> {
  const starts = new Map<string, number>();
  for (const point of points) {
    const at = epoch(point.started_at);
    if (!Number.isFinite(at)) continue;
    const key = runKey(point);
    const current = starts.get(key);
    if (current === undefined || at < current) starts.set(key, at);
  }
  return starts;
}
