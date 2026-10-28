import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { JobPipelineStage } from "@/lib/api/jobs";

import { STATE_VIEW } from "../../../_components/job-ui";
import { StageProgress } from "./stage-progress";

const stage: JobPipelineStage = {
  id: "extract",
  status: "DONE",
  held: false,
  standby: false,
  standby_kind: "pass",
  percent: 100,
  counts: {
    total: 3,
    completed: 3,
    registered: 0,
    requested: 0,
    running: 0,
    failed: 0,
    aborted: 0,
    standby: 0,
  },
  started_at: "2026-10-28T09:51:20",
  finished_at: "2026-10-28T09:53:50",
  elapsed_seconds: 150,
};

function render(stages: JobPipelineStage[]) {
  return renderToStaticMarkup(
    createElement(StageProgress, {
      stages,
      stateLabel: (status) => STATE_VIEW[status].label,
      onErrors: () => undefined,
    }),
  );
}

describe("단계별 시간 표시", () => {
  it("같은 날짜도 시작·종료 모두 연월일 시분초로 표시한다", () => {
    const html = render([stage]);
    expect(html).toContain("2026-10-28 09:51:20");
    expect(html).toContain("2026-10-28 09:53:50");
    expect(html).toContain("2분 30초");
  });

  it("자정을 넘긴 작업은 시작·종료 날짜를 각각 표시한다", () => {
    const html = render([
      {
        ...stage,
        started_at: "2026-10-28T23:59:00",
        finished_at: "2026-10-29T00:01:00",
        elapsed_seconds: 120,
      },
    ]);
    expect(html).not.toContain("<time");
    expect(html).toContain("2026-10-28 23:59:00");
    expect(html).toContain("2026-10-29 00:01:00");
  });

  it("서로 다른 날의 단계에서도 각각의 날짜를 보존한다", () => {
    const html = render([
      stage,
      {
        ...stage,
        id: "semantic",
        started_at: "2026-10-29T09:51:20",
        finished_at: "2026-10-29T09:53:50",
      },
    ]);
    expect(html).not.toContain("<time");
    expect(html).toContain("2026-10-28 09:51:20");
    expect(html).toContain("2026-10-29 09:51:20");
  });

  it("열린 작업의 조회 시각을 종료 시각으로 표시하지 않는다", () => {
    const html = render([
      {
        ...stage,
        status: "RUNNING",
        counts: { ...stage.counts, completed: 2, running: 1 },
        finished_at: "2026-10-29T00:01:00",
      },
    ]);
    expect(html).toContain("진행 중");
    expect(html).not.toContain("00:01:00");
    expect(html).not.toContain("2026-10-29");
    expect(html).toContain("2026-10-28 09:51:20");
  });

  it("미기록 시각은 날짜나 0초로 추정하지 않는다", () => {
    const html = render([{ ...stage, started_at: null, finished_at: null, elapsed_seconds: null }]);
    expect(html).not.toContain("<time");
    expect(html).not.toContain("0초");
    expect(html.match(/>-</g)).toHaveLength(3);
  });
});
