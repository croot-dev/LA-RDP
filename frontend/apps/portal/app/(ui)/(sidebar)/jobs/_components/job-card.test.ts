import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

vi.mock("@/components/ardp/toast-provider", () => ({ useToast: () => ({ toast: vi.fn() }) }));
vi.mock("@/hooks/use-confirm", () => ({ useConfirm: () => vi.fn().mockResolvedValue(true) }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));

import type { JobPipelineDetails, JobRow } from "@/lib/api/jobs";

import { JobCard } from "./job-card";
import { JobListRow } from "./job-list-row";
import { STAGE_LABEL, type JobPresentation } from "./job-ui";

const pipelineDetails: JobPipelineDetails = {
  job_id: 1,
  stages: [
    {
      id: "ingest",
      status: "DONE",
      percent: 100,
      held: false,
      standby: false,
      standby_kind: "pass",
      counts: {
        total: 120,
        registered: 0,
        requested: 0,
        running: 0,
        standby: 0,
        completed: 120,
        failed: 0,
        aborted: 0,
      },
    },
    {
      id: "extract",
      status: "RUNNING",
      percent: 69,
      held: false,
      standby: false,
      standby_kind: "pass",
      counts: {
        total: 120,
        registered: 0,
        requested: 1,
        running: 3,
        standby: 0,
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
  held: false,
  priority: 0,
  progress: { percent: 42, at: "2026-08-28T01:03:00Z" },
  stages: [
    { id: "ingest", status: "DONE", failed: 0 },
    { id: "extract", status: "RUNNING", failed: 0 },
  ],
};

const noop = () => undefined;

/**
 * 두 보기 중 하나를 그린다.
 *
 * @param seeded - 상세 조회 결과. 지정 시 캐시에 미리 넣어 이미 받은 보기가 된다
 * @param open - `false` 면 목록형. 목록형은 `<tr>` 이라 `<tbody>` 로 감싼다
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

  const props = { job, presentation: options.presentation, onAction: noop };
  const view =
    options.open === false
      ? createElement("table", null, createElement("tbody", null, createElement(JobListRow, props)))
      : createElement(JobCard, props);

  return renderToStaticMarkup(createElement(QueryClientProvider, { client }, view));
}

describe("JobCard views", () => {
  it.each([true, false])("uses the review tag instead of an icon button in expanded=%s", (open) => {
    const html = renderCard({ ...runningJob, status: "STANDBY" }, { open });
    expect(html).toContain(`aria-label="${runningJob.title} 검토필요 항목 보기"`);
    expect(html).toContain(">검토필요</span></button>");
    expect(html).not.toContain(`aria-label="${runningJob.title} 검토하기"`);
  });

  it.each([true, false])("stops progress motion when the Job is held in expanded=%s", (open) => {
    const active = renderCard(runningJob, { open, seeded: pipelineDetails });
    const held = renderCard({ ...runningJob, held: true }, { open, seeded: pipelineDetails });

    expect(active).toContain("ardp-scan-sweep");
    expect(held).toContain("보류");
    expect(held).toContain('aria-valuenow="42"');
    expect(held).not.toContain("ardp-scan-sweep");
    expect(held).not.toContain("animate-spin");
  });

  it.each([true, false])("preserves queue counts and failure guidance in expanded=%s", (open) => {
    const seeded = {
      ...pipelineDetails,
      stages: pipelineDetails.stages.map((stage) => ({
        ...stage,
        counts: {
          ...stage.counts,
          requested: stage.id === "extract" ? 37 : 91,
          failed: stage.id === "extract" ? 3 : 0,
        },
      })),
    };
    const html = renderCard(runningJob, { open, seeded });
    if (open) expect(html).toContain('aria-label="수집 대기 Queue 91건"');
    else expect(html).not.toContain("Queue 91건");
    expect(html).toContain(open ? "일부 파일 처리 실패" : 'aria-label="오류 상세: 추출 3건"');
    expect(html).toContain("추출 3건");
    if (open) expect(html).toContain('aria-label="추출 실패 3건"');
    expect(html).not.toContain("상세히 보기");
    expect(html).not.toContain("간단히 보기");
  });

  it("renders flat stages with server percentages and completed counts", () => {
    const html = renderCard(runningJob, { seeded: pipelineDetails });
    expect(html).toContain('aria-label="전체 파일 120개"');
    expect(html).toContain('aria-label="수집 대기 Queue 0건"');
    expect(html).toContain(">69%<");
    expect(html).toContain("83 / 120");
    expect(html).toContain(">42%<");
    expect(html).toContain('role="progressbar"');
    expect(html).toContain('aria-valuenow="42"');
    expect(html).toContain('aria-haspopup="dialog"');
    expect(html).toContain('data-slot="popover-trigger"');
    expect(html).not.toContain('title="추출:');
    expect(html).toContain(STAGE_LABEL.ingest);
  });

  it("uses a table row in list mode with accessible stage summaries", () => {
    const html = renderCard(runningJob, { open: false, seeded: pipelineDetails });
    expect(html).toContain('data-slot="table-row"');
    expect(html).not.toContain('aria-label="전체 파일 120개"');
    expect(html).toContain("#1");
    expect(html).toContain('role="progressbar"');
    expect(html).toContain('aria-valuenow="42"');
    expect(html).toContain("진행률 69%");
    expect(html).not.toContain(">69%<");
  });

  it("uses list failure counts before details arrive", () => {
    const html = renderCard({
      ...runningJob,
      stages: [{ id: "extract", status: "RUNNING", failed: 4 }],
    });
    expect(html).toContain("추출 4건");
    expect(html).toContain('aria-label="추출 실패 4건"');
    expect(html).toContain('data-slot="skeleton"');
  });

  it("keeps scan controls available without user review actions", () => {
    expect(renderCard(runningJob)).not.toContain("후보 검토");
    expect(
      renderCard(runningJob, {
        presentation: { scan: { discovered: 2140, connections: 3, elapsed_minutes: 12 } },
      }),
    ).toContain("스캔 중단");
  });
});
