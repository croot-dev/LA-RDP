import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { JobRow } from "@/lib/api/job-list";

import { JobCard } from "./job-card";

const noop = () => undefined;

const running: JobRow = {
  job_id: "job-1",
  title: "계약서 조항 의미분석",
  state: "running",
  created_at: "2026-08-31T08:10:00Z",
  progress: { percent: 58, at: "2026-08-31T09:38:00Z" },
  current_stage: "semantic",
  stages: [
    { id: "target", status: "completed", percent: 100 },
    { id: "semantic", status: "running", percent: 55 },
  ],
  issues: { error: null, failed_files: 0, governance_reviews: 0 },
  scan: null,
};

const scanning: JobRow = {
  ...running,
  state: "scanning",
  progress: null,
  current_stage: null,
  stages: [],
  scan: { discovered: 2140, connections: 3, elapsed_minutes: 12 },
};

function render(job: JobRow) {
  return renderToStaticMarkup(
    createElement(
      QueryClientProvider,
      { client: new QueryClient({ defaultOptions: { queries: { retry: false } } }) },
      createElement(JobCard, { job, defaultOpen: true, onMenu: noop, onAction: noop }),
    ),
  );
}

/** `<p>` 가 닫히기 전에 블록 요소가 열리면 브라우저가 문단을 끊어 hydration 이 깨진다. */
function blockInsideParagraph(markup: string): string | null {
  const open = /<p\b[^>]*>/g;
  let match: RegExpExecArray | null;

  while ((match = open.exec(markup)) !== null) {
    const rest = markup.slice(match.index + match[0].length);
    const body = rest.slice(0, rest.indexOf("</p>"));
    const block = body.match(/<(div|p|ul|ol|li|section|table)\b/);
    if (block) return `${match[0]} … ${block[0]}`;
  }

  return null;
}

describe("JobCard markup nesting", () => {
  it.each([
    ["expanded running job", running],
    ["expanded scanning job", scanning],
  ])("puts no block element inside a paragraph — %s", (_name, job) => {
    expect(blockInsideParagraph(render(job))).toBeNull();
  });
});
