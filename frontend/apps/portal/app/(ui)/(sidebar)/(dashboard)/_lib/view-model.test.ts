import { describe, expect, it } from "vitest";

import type { ComponentKpis, Queues } from "@/lib/api/dashboard";
import type { JobPipelineDetails, JobRow } from "@/lib/api/jobs";

import {
  formatKpi,
  toActionItems,
  toBottleneck,
  toComponentKpis,
  toOpsMetrics,
  toPipeline,
  toSummary,
  UNKNOWN,
} from "./view-model";

const card = (
  component: string,
  kpis: ComponentKpis["components"][number]["kpis"],
): ComponentKpis["components"][number] => ({
  component,
  component_nms: [`ardp-${component}`],
  component_version: "0.1.0",
  completed: 4,
  failed: 1,
  running: 2,
  waiting: 0,
  kpis,
});

const kpis = (...components: ComponentKpis["components"]): ComponentKpis => ({
  at: "2026-11-11T00:00:00Z",
  components,
});

const queue = (stage_id: string, waiting: number) =>
  ({
    stage_id,
    counts: { waiting, claimed: 0, held: 0, running: 0, failed_1h: 0 },
  }) as Queues["queues"][number];

const job = (overrides: Partial<JobRow> = {}): JobRow =>
  ({
    job_id: 7,
    title: "xcal",
    status: "DONE",
    created_at: null,
    file_count: 10,
    progress: { percent: 100, at: "2026-11-10T01:00:00Z" },
    stages: [],
    priority: 0,
    held: false,
    ...overrides,
  }) as JobRow;

describe("formatKpi", () => {
  it("세지 못한 값은 0 이 아니라 미상으로 표기", () => {
    expect(formatKpi({ value: null, unit: "count" })).toBe(UNKNOWN);
    expect(formatKpi({ value: 0, unit: "count" })).toBe("0");
  });

  it("단위에 맞춰 표기", () => {
    expect(formatKpi({ value: 10697, unit: "count" })).toBe("10,697");
    expect(formatKpi({ value: 55.94, unit: "percent" })).toBe("55.9%");
    expect(formatKpi({ value: 100, unit: "percent" })).toBe("100%");
    expect(formatKpi({ value: 133, unit: "ratio" })).toBe("133");
    expect(formatKpi({ value: 10.974, unit: "ratio" })).toBe("10.97");
    expect(formatKpi({ value: 125, unit: "seconds" })).toBe("2분 5초");
    expect(formatKpi({ value: 2048, unit: "bytes" })).toMatch(/KB$/);
    expect(formatKpi({ value: 3, unit: "새 단위" })).toBe("3");
  });
});

describe("toComponentKpis", () => {
  it("고른 지표만 정한 순서로 표시", () => {
    const [item] = toComponentKpis(
      kpis(
        card("connector", [
          { key: "success_rate", value: 100, unit: "percent" },
          { key: "documents_collected", value: 4, unit: "count" },
          { key: "bytes_collected", value: null, unit: "bytes" },
          { key: "숨길 지표", value: 1, unit: "count" },
        ]),
      ),
    );
    expect(item).toMatchObject({ name: "Data Connector", health: "ok" });
    expect(item?.metrics).toEqual([
      { label: "수집 문서", value: "4" },
      { label: "수집 용량", value: UNKNOWN },
      { label: "성공률", value: "100%" },
    ]);
  });

  it("모르는 컴포넌트는 서버가 준 그대로 표시", () => {
    const [item] = toComponentKpis(kpis(card("새것", [{ key: "x", value: 1, unit: "count" }])));
    expect(item).toMatchObject({ name: "새것", metrics: [{ label: "x", value: "1" }] });
  });

  it("조회 실패 시 네 카드 모두 수집 불가", () => {
    const items = toComponentKpis(null);
    expect(items).toHaveLength(4);
    expect(items.every((item) => item.health === "unreachable")).toBe(true);
  });
});

describe("toSummary", () => {
  const counts = { total: 12, draft: 1, running: 2, standby: 1, done: 6, failed: 2 };

  it("비율의 분모는 닫힌 Job", () => {
    const summary = toSummary(counts, undefined, 12.5);
    expect(summary).toMatchObject({
      runningJobs: 2,
      totalJobs: 12,
      failedJobs: 2,
      retryRate: 12.5,
    });
    expect(summary.failureRate).toBe(25);
    expect(summary.completionRate).toBe(75);
  });

  it("닫힌 Job 이 없으면 비율 0, 재시도율은 미상", () => {
    const summary = toSummary({ ...counts, done: 0, failed: 0 }, undefined, undefined);
    expect([summary.failureRate, summary.completionRate, summary.retryRate]).toEqual([0, 0, null]);
  });
});

describe("toBottleneck", () => {
  it("화면 칸 기준으로 합산해 가장 많이 쌓인 단계 선택", () => {
    const queues = {
      at: "",
      queues: [queue("extract", 5), queue("package", 4), queue("package", 3)],
    } as Queues;
    expect(toBottleneck(queues)).toEqual({ stage: "패키지", waiting: 7 });
  });

  it("대기가 없으면 null", () => {
    expect(toBottleneck({ at: "", queues: [queue("extract", 0)] } as Queues)).toBeNull();
    expect(toBottleneck(undefined)).toBeNull();
  });
});

describe("toPipeline", () => {
  const details = {
    job_id: 7,
    stages: [
      {
        id: "extract",
        status: "RUNNING",
        percent: 50,
        held: false,
        counts: {
          registered: 1,
          requested: 2,
          standby: 0,
          running: 3,
          completed: 4,
          failed: 0,
          aborted: 0,
        },
      },
    ],
  } as unknown as JobPipelineDetails;

  it("Job 이 없으면 null", () => {
    expect(toPipeline(undefined, undefined)).toBeNull();
  });

  it("상세 도착 전에도 Job 과 원본데이터 표시", () => {
    const pipeline = toPipeline(job(), undefined);
    expect(pipeline?.job).toEqual({ id: 7, title: "xcal", tone: "success", statusLabel: "완료" });
    expect(pipeline?.stages.map((stage) => stage.label)).toEqual(["원본데이터"]);
    expect(pipeline?.bottleneck).toBeNull();
  });

  it("단계별 완료 · 전체 · 대기 수", () => {
    const pipeline = toPipeline(job({ status: "RUNNING" }), details);
    expect(pipeline?.stages[1]).toMatchObject({
      label: "추출",
      tone: "running",
      badge: "처리 3",
      done: 4,
      total: 10,
      waiting: 3,
    });
    expect(pipeline?.bottleneck).toEqual({ stage: "추출", waiting: 3 });
  });
});

describe("toActionItems", () => {
  it("실패 · 검토 대기 Job 과 후보를 조치 항목으로", () => {
    const items = toActionItems(
      [
        job({ job_id: 1, stages: [{ id: "extract", status: "DONE", failed: 2 }] }),
        job({ job_id: 2, status: "FAILED" }),
        job({ job_id: 3, status: "STANDBY" }),
        job({ job_id: 4 }),
      ],
      742,
    );
    expect(items.map((item) => [item.id, item.tone, item.content])).toEqual([
      ["job-failed-1", "error", "추출 2건 실패"],
      ["job-failed-2", "error", "Job 이 실패로 닫힘"],
      ["job-review-3", "review", "검토 후 승인해야 다음 단계 진행"],
      ["governance-candidates", "review", "742건 승인 대기"],
    ]);
    expect(items[0]).toMatchObject({ href: "/jobs/1", occurredAt: "2026-11-10T01:00:00Z" });
  });

  it("조치할 것이 없으면 빈 목록", () => {
    expect(toActionItems([job()], 0)).toEqual([]);
    expect(toActionItems([], null)).toEqual([]);
  });
});

describe("toOpsMetrics", () => {
  it("전 컴포넌트의 run 합계", () => {
    const metrics = toOpsMetrics(kpis(card("connector", []), card("extractor", [])));
    expect(metrics.map((metric) => metric.value)).toEqual(["8", "2", "4"]);
  });

  it("조회 전에는 미상", () => {
    expect(toOpsMetrics(undefined).every((metric) => metric.value === UNKNOWN)).toBe(true);
  });
});
