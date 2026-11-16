import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { JobOutputStage } from "@/lib/api/jobs";

import { OutputPipeline } from "./output-pipeline";

const stage: JobOutputStage = {
  id: "extract",
  status: "COMPLETED",
  run_id: "run-extract",
  started_at: "2026-10-28T09:51:20",
  finished_at: "2026-10-28T09:53:50",
  elapsed_seconds: 150,
};

function render(stages: JobOutputStage[]) {
  return renderToStaticMarkup(
    createElement(OutputPipeline, { stages, held: false, onError: () => undefined }),
  );
}

describe("산출물 단계의 처리 시간", () => {
  it("도달한 단계에만 처리 시간을 적는다", () => {
    const html = render([stage]);
    expect(html.match(/2분 30초/g)).toHaveLength(2);
    expect(html).toContain('aria-label="추출: 완료 · 2분 30초"');
    expect(html).toContain('aria-label="수집: 미도달"');
  });

  it("시작 전인 단계는 처리 시간을 추정하지 않는다", () => {
    const html = render([
      { ...stage, status: "REQUESTED", started_at: null, elapsed_seconds: null },
    ]);
    expect(html).not.toContain("초<");
  });
});
