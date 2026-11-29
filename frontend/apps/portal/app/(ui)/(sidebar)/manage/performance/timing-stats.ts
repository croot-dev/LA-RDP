import type { TimelineAttempt } from "@/lib/api/performance";

/** 줄 이름의 표시 이름. 사슬 밖 run(판 스냅샷 · 제안 가져오기)은 모듈 이름이 줄 이름. */
const LANE_LABEL: Readonly<Record<string, string>> = {
  ingest: "수집",
  extract: "추출",
  semantic: "의미분석",
  relation: "관계분석",
  package: "패키지",
  policy_snapshot: "판 스냅샷",
  proposal_import: "제안 가져오기",
};

/** 처리 구간 색의 순서. 색은 Stage 를 따라감. */
export const STAGE_ORDER = ["ingest", "extract", "semantic", "relation", "package"];

export function stageLabel(lane: string): string {
  return LANE_LABEL[lane] ?? lane;
}

/** 경과 시간의 읽기 쉬운 표기. 1분 이상이면 분 · 초, 1시간 이상이면 시간 · 분. 0인 뒤 단위는 생략. */
export function duration(ms: number | null | undefined): string {
  if (ms == null) return "기록없음";
  if (ms < 60_000)
    return `${(ms / 1000).toLocaleString("ko-KR", { maximumFractionDigits: ms < 10_000 ? 2 : 1 })}초`;
  const total = Math.round(ms / 1000);
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const seconds = total % 60;
  if (hours) return minutes ? `${hours}시간 ${minutes}분` : `${hours}시간`;
  return seconds ? `${minutes}분 ${seconds}초` : `${minutes}분`;
}

/** 시도의 구간 종류. 백엔드 `stages/timeline.py` 의 구간과 같은 뜻. */
export type SegmentKind = "queue" | "inner" | "steps" | "tail" | "failed";

export const SEGMENTS: Readonly<Record<SegmentKind, { label: string; note: string }>> = {
  queue: {
    label: "보내기 전 대기",
    note: "대기열 · 판 스냅샷 대기 · 재시도 백오프. * 표시 run 은 검수 대기 포함 가능",
  },
  inner: { label: "컴포넌트 안 대기", note: "컴포넌트가 받은 뒤 첫 step 을 시작하기 전" },
  steps: { label: "step 처리", note: "계보의 첫 step 시작 ~ 마지막 step 끝" },
  tail: { label: "기록 없음", note: "마지막 step 뒤 콜백까지, 또는 step 시각이 없는 시도" },
  failed: {
    label: "실패 시도",
    note: "실패 · 취소 시도가 컴포넌트에 가 있던 시간. 내부 기록 없음",
  },
};

/** 막대 하나. 시각은 epoch ms. */
export type Bar = { kind: SegmentKind; start: number; end: number };

const at = (value: string | null | undefined) => (value ? Date.parse(value) : Number.NaN);

/**
 * 시도 하나를 구간 막대로 나눔. 백엔드 `segments` 와 같은 경계.
 *
 * @param now - 끝나지 않은 시도의 끝으로 쓸 시각
 * @returns 길이가 0 이하인 구간은 제외
 */
export function attemptBars(attempt: TimelineAttempt, now: number): Bar[] {
  const ready = at(attempt.ready_at);
  const sent = at(attempt.sent_at);
  const done = Number.isFinite(at(attempt.completed_at)) ? at(attempt.completed_at) : now;
  const bars: Bar[] = [];
  const push = (kind: SegmentKind, start: number, end: number) => {
    if (Number.isFinite(start) && Number.isFinite(end) && end > start)
      bars.push({ kind, start, end });
  };
  push("queue", ready, Number.isFinite(sent) ? sent : done);
  if (!Number.isFinite(sent)) return bars;
  if (attempt.status !== "COMPLETED") {
    push(attempt.status === "RUNNING" ? "tail" : "failed", sent, done);
    return bars;
  }
  const first = at(attempt.first_step_at);
  const last = at(attempt.last_step_at);
  if (!Number.isFinite(first) || !Number.isFinite(last)) {
    push("tail", sent, done);
    return bars;
  }
  // 컴포넌트와 오케스트레이터의 시계 차이로 step 이 보냄 ~ 콜백 밖에 찍힐 수 있어 안으로 자름.
  const begin = Math.min(Math.max(first, sent), done);
  const end = Math.min(Math.max(last, begin), done);
  push("inner", sent, begin);
  push("steps", begin, end);
  push("tail", end, done);
  return bars;
}
