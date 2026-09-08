import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { JobPipelineDetails, JobStageSummary } from "@/lib/api/jobs";

import { STAGE_LABEL } from "../_lib/job-view";
import { JobStageStrip } from "./job-stage-strip";

const stages: JobStageSummary[] = [
  { id: "ingest", status: "completed", percent: 100 },
  { id: "extract", status: "running", percent: 16 },
  { id: "semantic", status: "failed", percent: 8 },
  { id: "relation", status: "waiting", percent: 0 },
];

const job = { state: "RUNNING", current_stage: "extract", stages } as const;

const pipelineDetails: JobPipelineDetails = {
  stages: [
    { id: "ingest", done: 150, total: 150, unit: null, in_flight: 0, failed: 0 },
    { id: "extract", done: 24, total: 150, unit: null, in_flight: 5, failed: 0 },
    { id: "semantic", done: 12, total: 150, unit: null, in_flight: 0, failed: 3 },
    { id: "relation", done: null, total: null, unit: null, in_flight: 0, failed: 0 },
  ],
  queues: [{ from: "ingest", to: "extract", count: 37 }],
  scan: null,
};

function render(details?: JobPipelineDetails) {
  return renderToStaticMarkup(createElement(JobStageStrip, { job, pipelineDetails: details }));
}

describe("JobStageStrip", () => {
  it("shows only stage names and statuses when collapsed", () => {
    const markup = render();

    for (const stage of stages) expect(markup).toContain(STAGE_LABEL[stage.id]);

    // 진행률도 처리 수치도 접힌 카드의 정보가 아니다.
    expect(markup).not.toContain("%<");
    expect(markup).not.toContain("FILE");
    expect(markup).not.toContain(">150<");
    expect(markup).not.toContain(">37<");
    // 진행 막대도 함께 사라진다.
    expect(markup).not.toContain("style=");
  });

  it("replaces the collapsed status text with an icon that explains itself on hover", () => {
    const collapsed = render();
    const expanded = render(pipelineDetails);

    // 접힘: 상태 문구는 지우고 아이콘과 접근성 문구만 남긴다.
    expect(collapsed).not.toContain(">진행 중<");
    expect(collapsed).toContain("lucide-loader-circle");
    expect(collapsed).toContain('aria-label="진행 중"');
    expect(collapsed).toContain('aria-label="완료"');

    // 펼침: 자리를 넓게 쓸 수 있으므로 문구 뱃지로 되돌아간다.
    expect(expanded).not.toContain("lucide-loader-circle");
  });

  it("keeps the same stages and shows a percentage per stage once expanded", () => {
    const collapsed = render();
    const expanded = render(pipelineDetails);

    for (const stage of stages) {
      expect(collapsed).toContain(STAGE_LABEL[stage.id]);
      expect(expanded).toContain(STAGE_LABEL[stage.id]);
    }

    // 펼침에서는 진행률과 처리 수치를 함께 표시.
    expect(expanded).toContain(">100%<");
    expect(expanded).toContain(">16%<");
    expect(expanded).toContain(">150 / 150<");
    expect(expanded).toContain(">24 / 150<");
    expect(expanded).toContain(">37<");
  });

  it("offers the exact counts to assistive tech without waiting for a hover", () => {
    const markup = render(pipelineDetails);

    // 마우스가 없는 환경에서 수치가 사라지면 안 된다.
    expect(markup).toContain('aria-label="진행률 16%, 처리 24 / 150"');
    expect(markup).toContain('aria-label="진행률 100%, 처리 150 / 150"');
    expect(markup).toMatch(/<span aria-hidden="true"[^>]*>24 \/ 150<\/span>/);
    expect(markup).not.toContain('tabindex="0"');
    expect(markup).not.toContain("ardp-focus-ring");
  });

  it("gives every stage box the same width rule in both view modes", () => {
    const boxes = (markup: string) =>
      [...markup.matchAll(/<li(?! aria-hidden)[^>]*class="([^"]*)"/g)].map((match) => match[1]);

    const collapsed = boxes(render());
    const expanded = boxes(render(pipelineDetails));

    expect(collapsed).toHaveLength(4);
    expect(expanded).toHaveLength(4);

    // 폭은 모드가 아니라 남는 자리가 정한다 — 모드별 고정 폭이 있으면 여기서 갈린다.
    for (const className of [...collapsed, ...expanded]) {
      expect(className).toContain("min-w-fit flex-1 basis-0");
      expect(className).not.toMatch(/min-w-\[|w-\d/);
    }
  });

  it("keeps a value line in every expanded box so the row stays level", () => {
    const markup = render(pipelineDetails);
    expect(markup).toContain(">0%<");
    expect(markup.match(/class="mt-2 flex min-h-11 /g)).toHaveLength(4);
    expect(markup.match(/absolute inset-x-0 bottom-0 h-1.5 rounded-e-md/g)).toHaveLength(4);
    expect(markup).toMatch(/aria-label="진행률 0%"[^>]*><span[^>]*>0%<\/span><\/p>/);
  });

  it("reserves the value slot while details are still on the way", () => {
    const pending = renderToStaticMarkup(createElement(JobStageStrip, { job, pending: true }));
    const loaded = render(pipelineDetails);

    // 값 자리와 막대 자리를 미리 잡는다 — 도착한 뒤 칸 높이가 늘어나면 띠가 튄다.
    expect(pending).toContain('data-slot="skeleton"');
    expect(pending.match(/class="mt-2 flex h-11 items-start sm:h-7"/g)).toHaveLength(4);
    expect(pending).toContain("pb-3.5");
    expect(loaded).toContain("pb-3.5");
    // 아직 값이 아니므로 상태색 막대를 그리지 않는다.
    expect(pending).not.toContain("bg-status-running h-1.5");
    expect(pending).toContain("animate-pulse");
  });

  it("connects stages with a plain pipe and no icon of its own", () => {
    const markup = render(pipelineDetails);

    // 칸 사이는 흐름만 보여주는 자리다. 통과·차단은 파이프 색으로만 말한다.
    expect(markup).not.toContain("lucide-check");
    expect(markup).not.toContain("lucide-triangle-alert");
    // 실패한 단계 뒤는 막힌 파이프.
    expect(markup).toContain("bg-status-error/20");
    // 계류가 걷히면 완료한 단계 뒤가 통과 색으로 바뀐다.
    expect(render({ ...pipelineDetails, queues: [] })).toContain("bg-status-success/20");
  });

  it("thins the pipe when the card is collapsed", () => {
    const pipes = (markup: string) =>
      [...markup.matchAll(/class="absolute inset-x-0 top-1\/2 -translate-y-1\/2[^"]*"/g)].map(
        (match) => match[0],
      );

    // 접힌 칸은 이름과 상태까지만 담아 낮다. 파이프도 같이 가늘어져야 칸보다 튀지 않는다.
    for (const pipe of pipes(render())) expect(pipe).toContain(" h-1 ");
    for (const pipe of pipes(render(pipelineDetails))) expect(pipe).toContain(" h-3 ");
  });

  it("animates the pipe only where work is queued", () => {
    const flowing = render(pipelineDetails);
    const idle = render({ ...pipelineDetails, queues: [] });

    // 계류 건수가 있는 자리에만 사선 무늬가 흐른다.
    expect(flowing).toContain("ardp-pipe-flow");
    expect(flowing).toContain(">37<");
    expect(idle).not.toContain("ardp-pipe-flow");
  });

  it("counts failures and in-flight work in the badge that already showed the status", () => {
    const markup = render(pipelineDetails);

    expect(markup).toContain("처리 5");
    expect(markup).toContain("실패 3");
  });

  it("omits the count for a stage with nothing to count", () => {
    const markup = render(pipelineDetails);

    // `relation`의 `done`이 `null`이면 진행률과 상태만 표시.
    expect(markup).toContain("대기");
    expect(markup).toContain('aria-label="진행률 0%"');
  });

  it("shows a dash for a stage whose percentage cannot be computed", () => {
    const markup = renderToStaticMarkup(
      createElement(JobStageStrip, {
        job: {
          state: "RUNNING",
          current_stage: "relation",
          stages: [{ id: "relation", status: "running", percent: null }],
        },
        pipelineDetails: {
          stages: [
            { id: "relation", done: 356, total: null, unit: "PAIR", in_flight: 0, failed: 0 },
          ],
          queues: [],
          scan: null,
        },
      }),
    );

    // 분모가 없어 비율을 만들 수 없다. 임의의 퍼센트는 남은 시간에 대한 오해를 부른다.
    expect(markup).toContain(">—<");
    expect(markup).not.toMatch(/>\d+%</);
    // 분모 없는 수치도 화면과 접근성 문구에 함께 표시.
    expect(markup).toContain(">356 PAIR<");
    expect(markup).toContain('aria-label="진행률 —, 처리 356 PAIR"');
  });

  it("draws only the stages the list summary declares", () => {
    const markup = render({
      ...pipelineDetails,
      stages: [
        ...pipelineDetails.stages,
        { id: "package", done: 1, total: 1, unit: "FILE", in_flight: 0, failed: 0 },
      ],
    });

    expect(markup).not.toContain(STAGE_LABEL.package);
  });
});
