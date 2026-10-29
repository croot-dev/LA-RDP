import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { getJobOverview, type JobOverview } from "@/lib/api/jobs";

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

function renderDetail(search: string, overview: JobOverview = job, refreshError?: Error) {
  navigation.search = search;
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, retryOnMount: false, gcTime: Infinity } },
  });
  const queryKey = ["job-overview", String(overview.job_id)];
  client.setQueryData(queryKey, overview);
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

  it("opens candidate review from its URL alongside the status and analysis tabs", () => {
    const markup = renderDetail("tab=review");
    const tabs = tabButtons(markup);

    expect(tabs).toHaveLength(3);
    expect(tabs[0]).toContain("작업 현황");
    expect(tabs[1]).toContain("작업 분석");
    expect(tabs[2]).toContain("후보 검토");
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
});
