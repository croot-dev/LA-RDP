import { describe, expect, it } from "vitest";

import type { JobCounts } from "@/lib/api/jobs";

import { isFiltered, STATE_OPTIONS, toggleState, toQuery, type JobFilterState } from "./job-filter";

const COUNTS: JobCounts = { total: 26, draft: 4, running: 3, standby: 2, done: 16, failed: 1 };

function filter(overrides: Partial<JobFilterState> = {}): JobFilterState {
  return { keyword: "", states: [], page: 1, pageSize: 10, ...overrides };
}

describe("job list filter", () => {
  // `전체` 는 선택지가 아니라 아무것도 안 고른 상태. 값으로 두면 `전체 + 실패` 가 가능해진다.
  it("offers every job state without an all option", () => {
    expect(STATE_OPTIONS.map((option) => option.key)).toEqual([
      "DRAFT",
      "RUNNING",
      "STANDBY",
      "DONE",
      "FAILED",
    ]);
  });

  it("counts each option from the server totals", () => {
    const counted = Object.fromEntries(
      STATE_OPTIONS.map((option) => [option.key, option.count(COUNTS)]),
    );

    expect(counted).toEqual({ DRAFT: 4, RUNNING: 3, STANDBY: 2, DONE: 16, FAILED: 1 });
  });

  // 빈 배열이 전체. 그대로 보내면 서버가 상태로 거르지 않는다.
  it("sends no state when nothing is selected", () => {
    expect(toQuery(filter()).state).toBe("");
  });

  // 서버가 쉼표로 나눠 읽는다. 화면에서 거르면 페이지 분할과 어긋난다.
  it("joins several states with commas", () => {
    expect(toQuery(filter({ states: ["FAILED"] })).state).toBe("FAILED");
    expect(toQuery(filter({ states: ["RUNNING", "FAILED"] })).state).toBe("RUNNING,FAILED");
  });

  it("turns a chip on and off", () => {
    expect(toggleState([], "FAILED")).toEqual(["FAILED"]);
    expect(toggleState(["FAILED"], "FAILED")).toEqual([]);
    expect(toggleState(["RUNNING"], "FAILED")).toEqual(["RUNNING", "FAILED"]);
  });

  // 고른 차례가 아니라 선택지 순서. 같은 선택이 매번 같은 배열이어야 캐시가 한 벌이다.
  it("keeps the option order no matter the click order", () => {
    expect(toggleState(["FAILED"], "DRAFT")).toEqual(["DRAFT", "FAILED"]);
    expect(toggleState(["DONE", "DRAFT"], "RUNNING")).toEqual(["DRAFT", "RUNNING", "DONE"]);
  });

  it("trims the keyword before it becomes a query", () => {
    expect(toQuery(filter({ keyword: "  상담  " })).q).toBe("상담");
  });

  it("carries the page and size through", () => {
    expect(toQuery(filter({ page: 3, pageSize: 20 }))).toMatchObject({ page: 3, size: 20 });
  });

  // 빈 목록 문구 분기용. 등록된 Job 없음 / 조건에 맞는 Job 없음.
  it("knows whether the user is filtering", () => {
    expect(isFiltered(filter())).toBe(false);
    expect(isFiltered(filter({ keyword: "   " }))).toBe(false);
    expect(isFiltered(filter({ keyword: "상담" }))).toBe(true);
    expect(isFiltered(filter({ states: ["DRAFT"] }))).toBe(true);
  });
});
