import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

vi.mock("@/components/ardp/toast-provider", () => ({ useToast: () => ({ toast: vi.fn() }) }));
vi.mock("@/hooks/use-confirm", () => ({ useConfirm: () => vi.fn().mockResolvedValue(true) }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));

import type { JobRow } from "@/lib/api/jobs";

import { JobCard } from "./job-card";

const noop = () => undefined;

const running: JobRow = {
  job_id: 1,
  title: "계약서 조항 의미분석",
  status: "RUNNING",
  created_at: "2026-08-31T08:10:00Z",
  progress: { percent: 58, at: "2026-08-31T09:38:00Z" },
  file_count: 120,
  held: false,
  priority: 0,
  stages: [
    { id: "ingest", status: "DONE", failed: 0 },
    { id: "semantic", status: "RUNNING", failed: 0 },
  ],
};

function render(job: JobRow) {
  return renderToStaticMarkup(
    createElement(
      QueryClientProvider,
      { client: new QueryClient({ defaultOptions: { queries: { retry: false } } }) },
      createElement(JobCard, { job, onAction: noop }),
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
    ["empty stage list", { ...running, stages: [] }],
  ])("puts no block element inside a paragraph — %s", (_name, job) => {
    expect(blockInsideParagraph(render(job))).toBeNull();
  });
});
