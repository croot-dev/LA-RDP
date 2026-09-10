import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { JobPipelineDetails, JobStageSummary } from "@/lib/api/jobs";
import { JobStageStrip } from "./job-stage-strip";

const stages: JobStageSummary[] = [
  { id: "ingest", status: "DONE", failed: 0 },
  { id: "extract", status: "RUNNING", failed: 0 },
  { id: "semantic", status: "FAILED", failed: 3 },
  { id: "relation", status: "DRAFT", failed: 0 },
];
const job = { job_id: 42, status: "RUNNING", stages } as const;
const pipelineDetails: JobPipelineDetails = {
  job_id: 42,
  stages: [
    {
      id: "ingest",
      status: "DONE",
      percent: 100,
      counts: {
        total: 150,
        registered: 0,
        requested: 0,
        running: 0,
        completed: 150,
        failed: 0,
        aborted: 0,
      },
    },
    {
      id: "extract",
      status: "RUNNING",
      percent: 16,
      counts: {
        total: 150,
        registered: 8,
        requested: 2,
        running: 3,
        completed: 20,
        failed: 3,
        aborted: 1,
      },
    },
    {
      id: "semantic",
      status: "FAILED",
      percent: 8,
      counts: {
        total: 150,
        registered: 0,
        requested: 0,
        running: 0,
        completed: 9,
        failed: 3,
        aborted: 0,
      },
    },
    {
      id: "relation",
      status: "DRAFT",
      percent: 0,
      counts: {
        total: null,
        registered: 0,
        requested: 0,
        running: 0,
        completed: 0,
        failed: 0,
        aborted: 0,
      },
    },
  ],
};
function render(details?: JobPipelineDetails) {
  return renderToStaticMarkup(createElement(JobStageStrip, { job, pipelineDetails: details }));
}

describe("JobStageStrip", () => {
  it("shows names and status icons but no values when collapsed", () => {
    const html = render();
    for (const name of ["수집", "추출", "의미분석", "관계분석"]) expect(html).toContain(name);
    expect(html).toContain('aria-label="진행 중"');
    expect(html).not.toContain("%<");
    expect(html).not.toContain(" / 150");
  });
  it("shows server percentages and settled counts including failures and aborts", () => {
    const html = render(pipelineDetails);
    expect(html).toContain(">16%<");
    expect(html).toContain(">3 / 150<");
    expect(html).toContain("완료 20, 실패 3, 중단 1");
  });
  it("does not derive percentages from counts", () => {
    const html = render({
      ...pipelineDetails,
      stages: pipelineDetails.stages.map((stage) => ({ ...stage, percent: 7 })),
    });
    expect(html).toContain(">7%<");
    expect(html).toContain(">3 / 150<");
  });
  it("omits counts when total is null", () => {
    const html = render(pipelineDetails);
    expect(html).toMatch(/aria-label="진행률 0%"[^>]*><span[^>]*>0%<\/span><\/p>/);
  });
  it("keeps a value slot for every stage while loading", () => {
    const pending = renderToStaticMarkup(createElement(JobStageStrip, { job, pending: true }));
    expect(pending.match(/data-slot="skeleton"/g)).toHaveLength(4);
  });
  it("labels the connector with the queued count", () => {
    // extract 는 requested 2 · registered 8. 파이프 위의 수는 받아 둔 일감인 2 다.
    const html = render(pipelineDetails);
    expect(html).toContain(">2<");
    expect(html).not.toContain(">8<");
  });

  it("draws no connector badge when nothing is queued", () => {
    const html = render({
      ...pipelineDetails,
      stages: pipelineDetails.stages.map((stage) => ({
        ...stage,
        counts: { ...stage.counts, requested: 0 },
      })),
    });
    expect(html).not.toContain(">0<");
  });
  it("counts only what is running, not what finished", () => {
    const html = render({
      ...pipelineDetails,
      stages: pipelineDetails.stages.map((stage) => ({
        ...stage,
        counts: { ...stage.counts, running: 7, completed: 99 },
      })),
    });
    expect(html).toContain("처리 7 / 150");
    expect(html).not.toContain(">99 / 150<");
  });
  it("uses the list stage order and falls back to an unknown stage name", () => {
    const html = renderToStaticMarkup(
      createElement(JobStageStrip, {
        job: {
          job_id: 42,
          status: "RUNNING",
          stages: [{ id: "future-stage", status: "DRAFT", failed: 0 }],
        },
        pipelineDetails,
      }),
    );
    expect(html).toContain("future-stage");
    expect(html).not.toContain("추출");
  });
  it("renders canceled stages without treating them as running", () => {
    const html = renderToStaticMarkup(
      createElement(JobStageStrip, {
        job: {
          job_id: 42,
          status: "CANCELED",
          stages: [{ id: "extract", status: "CANCELED", failed: 0 }],
        },
      }),
    );
    expect(html).toContain('aria-label="취소"');
    expect(html).not.toContain('aria-label="진행 중"');
  });
});
