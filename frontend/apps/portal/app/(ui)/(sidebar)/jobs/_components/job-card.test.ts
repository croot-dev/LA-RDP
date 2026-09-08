import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { JobPipelineDetails, JobRow } from "@/lib/api/jobs";

import { STAGE_LABEL } from "../_lib/job-view";
import { JobCard } from "./job-card";

const pipelineDetails: JobPipelineDetails = {
  stages: [
    {
      id: "ingest",
      done: 120,
      total: 120,
      unit: "FILE",
      in_flight: 0,
      failed: 0,
    },
    {
      id: "extract",
      done: 83,
      total: 120,
      unit: "FILE",
      in_flight: 4,
      failed: 0,
    },
  ],
  queues: [{ from: "ingest", to: "extract", count: 37 }],
  scan: null,
};

const runningJob: JobRow = {
  job_id: "job-1",
  title: "고객 상담 데이터 분석",
  state: "RUNNING",
  created_at: "2026-08-28T01:00:00Z",
  progress: { percent: 42, at: "2026-08-28T01:03:00Z" },
  current_stage: "extract",
  stages: [
    { id: "ingest", status: "completed", percent: 100 },
    { id: "extract", status: "running", percent: 69 },
  ],
  issues: { error: null, failed_files: 0, governance_reviews: 0 },
  scan: null,
};

/** 스캔 중 Job. 상태는 `RUNNING` 이고 `scan` 이 채워진 것으로 가른다. */
const scanningJob: JobRow = {
  ...runningJob,
  state: "RUNNING",
  progress: null,
  current_stage: null,
  stages: [],
  scan: { discovered: 2140, connections: 3, elapsed_minutes: 12 },
};

/** 스캔 Job 을 펼쳤을 때 오는 상세. 같은 영역에 Connection 내역과 파일 유형이 더해진다. */
const scanDetails: JobPipelineDetails = {
  stages: [],
  queues: [],
  scan: {
    connections: { total: 8, done: 5, running: 3 },
    discovered: 321,
    file_types: [{ ext: ".csv", count: 210 }],
    more_types: 2,
    elapsed_minutes: 7,
    healthy: true,
  },
};

const noop = () => undefined;

/**
 * 카드 한 장을 그린다.
 *
 * @param seeded - 상세 조회 결과. 주면 캐시에 미리 넣어 「이미 받은 펼친 카드」가 된다
 */
function renderCard(job: JobRow, options: { open?: boolean; seeded?: JobPipelineDetails } = {}) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: Infinity } },
  });

  if (options.seeded) {
    client.setQueryData(["jobs", "details", job.job_id], options.seeded);
  }

  return renderToStaticMarkup(
    createElement(
      QueryClientProvider,
      { client },
      createElement(JobCard, {
        job,
        defaultOpen: options.open ?? Boolean(options.seeded),
        onMenu: noop,
        onAction: noop,
      }),
    ),
  );
}

describe("JobCard", () => {
  it("keeps the stage summary in compact mode without detailed queue or count content", () => {
    const markup = renderCard(runningJob);

    expect(markup).toContain(STAGE_LABEL.ingest);
    expect(markup).toContain(STAGE_LABEL.extract);
    expect(markup).toContain("진행 중");
    expect(markup).not.toContain(">37<");
    expect(markup).not.toContain(">120<");
    expect(markup).not.toContain("FILE");
  });

  it("renders per-stage percentages and queues from pipeline_details", () => {
    const markup = renderCard(runningJob, { seeded: pipelineDetails });

    expect(markup).toContain(">37<");
    expect(markup).toContain(">69%<");
    // 처리 수치의 상시 표시와 기존 접근성 문구 유지 검증.
    expect(markup).toContain("처리 83 / 120 FILE");
    expect(markup).toContain(">83 / 120 FILE<");
  });

  it("collapses back even though the fetched details stay in cache", () => {
    // 접었는데 캐시에 남은 상세를 계속 그리면 카드가 펼친 채로 굳는다.
    const collapsed = renderCard(runningJob, { open: false, seeded: pipelineDetails });

    expect(collapsed).not.toContain(">69%<");
    expect(collapsed).not.toContain(">37<");
    expect(collapsed).toContain("lucide-loader-circle");
  });

  it("holds the shape of what is coming while details are pending", () => {
    // 캐시가 비어 있으니 펼치는 순간은 조회 중이다.
    const pending = renderCard(runningJob, { open: true });
    const loaded = renderCard(runningJob, { seeded: pipelineDetails });

    // 칸은 이미 있고 값 자리만 비어 있다. 아래에 새 블록을 예고하지 않는다.
    expect(pending).toContain(STAGE_LABEL.ingest);
    expect(pending).toContain('data-slot="skeleton"');
    expect(pending).not.toContain("상세 정보를 불러오는 중");

    // 칸 수와 폭 규칙은 도착 전후가 같아야 띠가 튀지 않는다.
    const boxes = (markup: string) => markup.match(/<li(?! aria-hidden)/g)?.length;
    expect(boxes(pending)).toBe(boxes(loaded));
    expect(pending).toContain("pb-3.5");
  });

  it("renders snake_case scan details", () => {
    const markup = renderCard(scanningJob, { seeded: scanDetails });

    expect(markup).toContain(".csv");
    expect(markup).toContain(">210<");
    expect(markup).toContain("+2");
    expect(markup).toContain("정상 진행 중");
  });

  it("grows the one scan block instead of adding a second one", () => {
    const collapsed = renderCard(scanningJob);
    const expanded = renderCard(scanningJob, { seeded: scanDetails });

    // 머리줄과 진행 막대는 양쪽 공통. 펼쳐도 다시 그려지지 않는다.
    for (const markup of [collapsed, expanded]) {
      expect(markup).toContain("경과 12분");
      expect(markup).toContain("ardp-scan-sweep");
      // 박스는 하나. 상세가 와도 요약 아래에 절이 새로 붙지 않는다.
      expect(markup.match(/bg-muted\/40/g)).toHaveLength(1);
      expect(markup).not.toContain("animate-in");
    }

    // 접힘에는 타일이 없다.
    expect(collapsed).not.toContain("CONNECTION");
    expect(expanded).toContain("CONNECTION");
  });

  it("shows the same actions whether the card is collapsed or expanded", () => {
    const job: JobRow = {
      ...runningJob,
      issues: { error: null, failed_files: 3, governance_reviews: 2 },
    };

    for (const markup of [renderCard(job), renderCard(job, { seeded: pipelineDetails })]) {
      expect(markup).toContain("실패 파일 3건");
      expect(markup).toContain("Governance 검토 2건");
      expect(markup).toContain("후보 검토");
    }
  });

  it("shows the stop error of a collapsed card without waiting for details", () => {
    const stopped: JobRow = {
      ...runningJob,
      state: "FAILED",
      issues: {
        error: "관계분석에서 12개 Pair 처리에 실패했습니다.",
        failed_files: 0,
        governance_reviews: 0,
      },
    };

    const markup = renderCard(stopped);

    expect(markup).toContain("관계분석에서 12개 Pair 처리에 실패했습니다.");
    expect(markup).toContain("오류 상세");
  });

  it("offers scan controls from the job state alone", () => {
    const markup = renderCard(scanningJob);

    expect(markup).toContain("스캔 중단");
    expect(markup).toContain("스캔 상세 보기");
  });

  it("tells a collapsed scanning job apart from an empty card", () => {
    const markup = renderCard(scanningJob);

    // 스캔 중에는 진행률도 단계도 없다. summary 의 scan 이 없으면 제목만 남는 카드가 된다.
    expect(markup).toContain(">2,140<");
    expect(markup).toContain("경과 12분");
    expect(markup).toContain("ardp-scan-sweep");
  });

  it("shows no body box when a job has nothing to report yet", () => {
    const bare: JobRow = { ...scanningJob, scan: null };

    expect(renderCard(bare)).not.toContain("bg-muted/40");
  });
});
