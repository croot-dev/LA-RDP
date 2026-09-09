import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

vi.mock("@/components/ardp/toast-provider", () => ({ useToast: () => ({ toast: vi.fn() }) }));

import type { JobPipelineDetails, JobRow } from "@/lib/api/jobs";

import { JobCard } from "./job-card";
import { STAGE_LABEL, type JobPresentation } from "./job-view";

const pipelineDetails: JobPipelineDetails = {
  job_id: 1,
  stages: [
    {
      id: "ingest",
      status: "DONE",
      percent: 100,
      counts: {
        total: 120,
        registered: 0,
        requested: 0,
        running: 0,
        completed: 120,
        failed: 0,
        aborted: 0,
      },
    },
    {
      id: "extract",
      status: "RUNNING",
      percent: 69,
      counts: {
        total: 120,
        registered: 0,
        requested: 1,
        running: 3,
        completed: 83,
        failed: 0,
        aborted: 0,
      },
    },
  ],
};

const runningJob: JobRow = {
  job_id: 1,
  title: "고객 상담 데이터 분석",
  status: "RUNNING",
  created_at: "2026-08-28T01:00:00Z",
  file_count: 120,
  progress: { percent: 42, at: "2026-08-28T01:03:00Z" },
  stages: [
    { id: "ingest", status: "DONE", failed: 0 },
    { id: "extract", status: "RUNNING", failed: 0 },
  ],
};

const noop = () => undefined;

/**
 * 카드 한 장을 그린다.
 *
 * @param seeded - 상세 조회 결과. 지정 시 캐시에 미리 넣어 이미 받은 펼친 카드가 된다
 */
function renderCard(
  job: JobRow,
  options: { open?: boolean; seeded?: JobPipelineDetails; presentation?: JobPresentation } = {},
) {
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
        presentation: options.presentation,
        defaultOpen: options.open ?? Boolean(options.seeded),
        onMenu: noop,
        onAction: noop,
      }),
    ),
  );
}

describe("JobCard", () => {
  it("restores the queued connector badge only while expanded", () => {
    const seeded = {
      ...pipelineDetails,
      stages: pipelineDetails.stages.map((stage) => ({
        ...stage,
        // 파이프는 앞 단계와 뒤 단계 사이에 하나뿐이라 extract 의 수만 배지가 된다.
        counts: { ...stage.counts, requested: stage.id === "extract" ? 37 : 91 },
      })),
    };
    const expanded = renderCard(runningJob, { seeded });
    expect(expanded).toContain(">37<");
    expect(expanded).not.toContain(">91<");
    expect(renderCard(runningJob, { seeded, open: false })).not.toContain(">37<");
  });

  it("restores the action area in both collapsed and expanded cards", () => {
    const presentation: JobPresentation = {
      issues: { error: null, failed_files: 3, governance_reviews: 2 },
    };
    for (const open of [false, true]) {
      const html = renderCard(runningJob, { open, seeded: pipelineDetails, presentation });
      expect(html).toContain("실패 파일 3건");
      expect(html).toContain("Governance 검토 2건");
      expect(html).toContain("후보 검토");
    }
  });

  it("restores scan summary, controls and expanded scan details", () => {
    const presentation: JobPresentation = {
      scan: { discovered: 2140, connections: 3, elapsed_minutes: 12 },
      scanDetails: {
        connections: { total: 8, done: 5, running: 3 },
        discovered: 321,
        file_types: [{ ext: ".csv", count: 210 }],
        more_types: 2,
        elapsed_minutes: 7,
        healthy: true,
      },
    };
    const collapsed = renderCard(runningJob, { open: false, presentation });
    const expanded = renderCard(runningJob, { open: true, seeded: pipelineDetails, presentation });
    for (const html of [collapsed, expanded]) {
      expect(html).toContain("2,140");
      expect(html).toContain("스캔 중단");
    }
    expect(collapsed).not.toContain("CONNECTION");
    expect(expanded).toContain("CONNECTION");
    expect(expanded).toContain(".csv");
  });

  it("restores the current-stage highlight and focus text", () => {
    const seeded = {
      ...pipelineDetails,
      stages: pipelineDetails.stages.map((stage) => ({
        ...stage,
        counts: { ...stage.counts, registered: 37 },
      })),
    };
    const html = renderCard(runningJob, { seeded, presentation: { currentStage: "extract" } });
    expect(html).toContain("현재 병목");
    expect(html).toContain("추출 · 대기 37");
    expect(html).toContain('aria-current="step"');
  });
  it("keeps the stage summary in compact mode without detailed queue or count content", () => {
    const markup = renderCard(runningJob);

    expect(markup).toContain(STAGE_LABEL.ingest);
    expect(markup).toContain(STAGE_LABEL.extract);
    expect(markup).toContain("진행 중");
    expect(markup).not.toContain(">37<");
    expect(markup).not.toContain(">120<");
    expect(markup).not.toContain("FILE");
  });

  it("renders per-stage percentages and counts from the detail API", () => {
    const markup = renderCard(runningJob, { seeded: pipelineDetails });

    expect(markup).not.toContain(">37<");
    expect(markup).toContain(">69%<");
    // 표시값은 도는 수(running 3)이고 완료 83 은 aria-label 이 따로 말한다.
    expect(markup).toContain("처리 3 / 120");
    expect(markup).toContain(">3 / 120<");
  });

  it("collapses back even though the fetched details stay in cache", () => {
    // 접었는데 캐시에 남은 상세를 계속 그리면 카드가 펼친 채로 굳는다.
    const collapsed = renderCard(runningJob, { open: false, seeded: pipelineDetails });

    expect(collapsed).not.toContain(">69%<");
    expect(collapsed).not.toContain(">37<");
  });

  it("holds the shape of what is coming while details are pending", () => {
    // 캐시가 비어 있으니 펼치는 순간은 조회 중이다.
    const pending = renderCard(runningJob, { open: true });
    const loaded = renderCard(runningJob, { seeded: pipelineDetails });

    // 칸은 이미 있고 값 자리만 비어 있다. 아래에 새 블록을 예고하지 않는다.
    expect(pending).toContain(STAGE_LABEL.ingest);
    expect(pending).toContain('data-slot="skeleton"');
    expect(pending).not.toContain("상세 정보를 불러오는 중");

    // 칸 수는 도착 전후가 같아야 띠가 튀지 않는다.
    const boxes = (markup: string) => markup.match(/<li(?! aria-hidden)/g)?.length;
    expect(boxes(pending)).toBe(boxes(loaded));
  });

  it("shows API status and file count without mock-only actions", () => {
    const markup = renderCard({ ...runningJob, status: "CANCELED", created_at: null });
    expect(markup).toContain("취소");
    expect(markup).toContain("대상 120건");
    expect(markup).toContain("생성 시각 미기록");
    expect(markup).not.toContain("후보 검토");
    expect(markup).not.toContain("스캔 중단");
    expect(markup).not.toContain("현재 병목");
  });
});
