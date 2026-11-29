import { describe, expect, it } from "vitest";

import type { TimelineAttempt } from "@/lib/api/performance";

import { attemptBars } from "./timing-stats";

const minute = (value: number) => new Date(Date.UTC(2026, 10, 26, 6, value)).toISOString();

function attempt(patch: Partial<TimelineAttempt>): TimelineAttempt {
  return {
    attempt_seq: 1,
    status: "COMPLETED",
    reason: null,
    ready_at: minute(0),
    sent_at: minute(1),
    first_step_at: null,
    last_step_at: null,
    completed_at: minute(66),
    component_version: null,
    segments: { queue_ms: null, inner_ms: null, steps_ms: null, tail_ms: null, failed_ms: null },
    ...patch,
  };
}

const span = (bars: ReturnType<typeof attemptBars>) =>
  bars.map((bar) => [bar.kind, (bar.end - bar.start) / 60_000]);

describe("attemptBars", () => {
  it("보냄 ~ 첫 step 을 컴포넌트 안 대기로 나눔", () => {
    const bars = attemptBars(
      attempt({ first_step_at: minute(41), last_step_at: minute(65) }),
      Number.NaN,
    );
    expect(span(bars)).toEqual([
      ["queue", 1],
      ["inner", 40],
      ["steps", 24],
      ["tail", 1],
    ]);
  });

  it("실패 시도는 보낸 뒤 전부를 실패로 표시", () => {
    const bars = attemptBars(attempt({ status: "FAILED", completed_at: minute(121) }), Number.NaN);
    expect(span(bars)).toEqual([
      ["queue", 1],
      ["failed", 120],
    ]);
  });
});
