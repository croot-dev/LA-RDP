import { describe, expect, it } from "vitest";

import type { JobCounts } from "@/lib/api/job-list";

import { ALL, CHIPS, isFiltered, toQuery, type JobFilterState } from "./job-filter";

const COUNTS: JobCounts = { total: 24, scanning: 1, running: 3, failed: 1, inactive: 4 };

function filter(overrides: Partial<JobFilterState> = {}): JobFilterState {
  return { keyword: "", state: ALL, page: 1, pageSize: 10, ...overrides };
}

describe("job list filter", () => {
  it("keeps the five chips of the screen design", () => {
    expect(CHIPS.map((chip) => chip.key)).toEqual([
      ALL,
      "scanning",
      "running",
      "failed",
      "inactive",
    ]);
  });

  it("counts each chip from the server totals", () => {
    const counted = Object.fromEntries(CHIPS.map((chip) => [chip.key, chip.count(COUNTS)]));

    expect(counted).toEqual({ all: 24, scanning: 1, running: 3, failed: 1, inactive: 4 });
  });

  // `전체` 는 상태 미선택. 그대로 보내면 서버가 `state=all` 인 Job 을 조회한다.
  it("sends no state when everything is selected", () => {
    expect(toQuery(filter({ state: ALL })).state).toBe("");
    expect(toQuery(filter({ state: "failed" })).state).toBe("failed");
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
    expect(isFiltered(filter({ state: "inactive" }))).toBe(true);
  });
});
