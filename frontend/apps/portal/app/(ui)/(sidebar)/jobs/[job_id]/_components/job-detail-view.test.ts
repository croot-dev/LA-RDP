import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { getJobOverview, type JobOverview, type JobPipelineStage } from "@/lib/api/jobs";

import { JobDetailView } from "./job-detail-view";

const navigation = vi.hoisted(() => ({
  search: "",
  replace: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: navigation.replace }),
  usePathname: () => "/jobs/42",
  useSearchParams: () => new URLSearchParams(navigation.search),
}));

vi.mock("@/hooks/use-confirm", () => ({
  useConfirm: () => vi.fn().mockResolvedValue(true),
}));

vi.mock("@/lib/api/jobs", async (importOriginal) => ({
  ...(await importOriginal<Record<string, unknown>>()),
  getJobOverview: vi.fn(),
}));

vi.mock("../../_components/job-execution-actions", () => ({
  JobExecutionMenu: () => null,
}));

vi.mock("./overview/processing-status", () => ({
  JobProcessingStatus: ({ job }: { job: JobOverview }) =>
    createElement("section", { "aria-label": "status-panel", "data-job-id": job.job_id }),
}));

vi.mock("./analyze/analyze-view", () => ({
  AnalyzeView: ({ jobId }: { jobId: number }) =>
    createElement("section", { "aria-label": "analyze-panel", "data-job-id": jobId }),
}));

vi.mock("./review/candidate-review-view", () => ({
  CandidateReviewView: ({ jobId, live }: { jobId: number; live: boolean }) =>
    createElement("section", {
      "aria-label": "review-panel",
      "data-job-id": jobId,
      "data-live": String(live),
    }),
}));

const job: JobOverview = {
  job_id: 42,
  title: "거버넌스 검토 작업",
  status: "DRAFT",
  file_count: 36,
  parameters: {},
  delivered_uri: null,
  package_artifact_uri: null,
  status_msg: null,
  supersedes_job_id: null,
  pipeline: [],
  priority: 0,
};

const semantic: JobPipelineStage = {
  id: "semantic",
  status: "DONE",
  held: false,
  standby: false,
  review: false,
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
  started_at: null,
  finished_at: null,
  elapsed_seconds: null,
};

function renderDetail(
  search: string,
  overview: JobOverview = job,
  refreshError?: Error,
  stages: JobPipelineStage[] | null = [semantic],
) {
  navigation.search = search;
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, retryOnMount: false, gcTime: Infinity } },
  });
  const queryKey = ["job-overview", String(overview.job_id)];
  client.setQueryData(queryKey, overview);
  if (stages)
    client.setQueryData(["jobs", "details", overview.job_id], { job_id: overview.job_id, stages });
  if (refreshError) {
    client.getQueryCache().find({ queryKey })!.setState({
      error: refreshError,
      status: "error",
    });
  }
  try {
    return renderToStaticMarkup(
      createElement(
        QueryClientProvider,
        { client },
        createElement(JobDetailView, { jobId: String(overview.job_id) }),
      ),
    );
  } finally {
    client.clear();
  }
}

function tabButtons(markup: string) {
  return [...markup.matchAll(/<button\b[^>]*role="tab"[^>]*>[\s\S]*?<\/button>/g)].map(
    ([button]) => button,
  );
}

describe("Job detail tabs", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    navigation.search = "";
  });

  it("shows the shared brand loader until the initial Job information arrives", () => {
    const client = new QueryClient();
    try {
      const markup = renderToStaticMarkup(
        createElement(
          QueryClientProvider,
          { client },
          createElement(JobDetailView, { jobId: "42" }),
        ),
      );
      expect(markup).toContain("AI READY DATA PLATFORM");
      expect(markup).toContain("작업 정보를 불러오고 있습니다.");
      expect(markup).not.toContain('aria-label="status-panel"');
    } finally {
      client.clear();
    }
  });

  it.each(["analyze", "review"])(
    "keeps the brand loader while resolving the %s deep link instead of flashing another tab",
    (tab) => {
      const markup = renderDetail(`tab=${tab}`, job, undefined, null);
      expect(markup).toContain("작업 정보를 불러오고 있습니다.");
      expect(markup).not.toContain('aria-label="status-panel"');
      expect(markup).not.toContain('aria-label="analyze-panel"');
      expect(markup).not.toContain('aria-label="review-panel"');

      const ready = renderDetail(`tab=${tab}`);
      expect(ready).not.toContain("작업 정보를 불러오고 있습니다.");
      expect(ready).toContain(`aria-label="${tab}-panel"`);
    },
  );

  it("opens candidate review from its URL", () => {
    const markup = renderDetail("tab=review");
    const tabs = tabButtons(markup);

    expect(tabs[2]).toContain('aria-selected="true"');
    expect(markup).toContain('aria-label="review-panel" data-job-id="42"');
    expect(markup).not.toContain('aria-label="status-panel"');
    expect(markup).not.toContain('aria-label="analyze-panel"');
    expect(getJobOverview).not.toHaveBeenCalled();
  });

  it.each([
    ["RUNNING", "true"],
    ["DONE", "false"],
  ] as const)("passes the %s Job polling state to candidate review", (status, live) => {
    const markup = renderDetail("tab=review", { ...job, job_id: 73, status });

    expect(markup).toContain(`aria-label="review-panel" data-job-id="73" data-live="${live}"`);
  });

  it("keeps the candidate review open when refreshing the cached Job fails", () => {
    const markup = renderDetail("tab=review", job, new Error("일시적인 연결 오류"));

    expect(markup).toContain("작업 정보 갱신 실패: 일시적인 연결 오류");
    expect(tabButtons(markup)[2]).toContain('aria-selected="true"');
    expect(markup).toContain('aria-label="review-panel" data-job-id="42"');
    expect(markup).not.toContain('aria-label="status-panel"');
    expect(getJobOverview).not.toHaveBeenCalled();
  });

  it.each(["", "tab=status", "tab=unknown", "tab=logs"])(
    "shows processing status for the default or unsupported tab: %s",
    (search) => {
      const markup = renderDetail(search);

      expect(tabButtons(markup)[0]).toContain('aria-selected="true"');
      expect(markup).toContain('aria-label="status-panel" data-job-id="42"');
      expect(markup).not.toContain('aria-label="review-panel"');
      expect(markup).not.toContain('aria-label="analyze-panel"');
    },
  );

  it("preserves the existing analysis deep link and its document parameter", () => {
    const markup = renderDetail("tab=analyze&doc=document-1");

    expect(tabButtons(markup)[1]).toContain('aria-selected="true"');
    expect(markup).toContain('aria-label="analyze-panel" data-job-id="42"');
    expect(markup).not.toContain('aria-label="review-panel"');
    expect(markup).not.toContain('aria-label="status-panel"');
    expect(navigation.replace).not.toHaveBeenCalled();
  });

  it.each(["DRAFT", "RUNNING", "FAILED", "DONE"] as const)(
    "hides analysis without semantic results even when the stage is %s",
    (status) => {
      const markup = renderDetail("tab=analyze&doc=source-0", job, undefined, [
        { ...semantic, status, counts: { ...semantic.counts, completed: 0 } },
      ]);
      expect(markup).not.toContain("작업 분석");
      expect(markup).not.toContain('aria-label="analyze-panel"');
      expect(markup).toContain('aria-label="status-panel"');
    },
  );

  it.each([null, []])(
    "does not expose analysis before its stage data is available: %j",
    (stages) => {
      expect(renderDetail("tab=analyze", job, undefined, stages)).not.toContain("작업 분석");
    },
  );

  it("allows partial semantic results while the remaining documents are running", () => {
    const markup = renderDetail("tab=analyze", { ...job, status: "RUNNING" }, undefined, [
      { ...semantic, status: "RUNNING", counts: { ...semantic.counts, completed: 1, running: 2 } },
    ]);
    expect(markup).toContain('aria-label="analyze-panel"');
  });
});
