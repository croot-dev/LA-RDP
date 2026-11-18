import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement, type ComponentProps } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { JobOverview, JobPipelineStage, JobState } from "@/lib/api/jobs";
import { JobProcessingStatus } from "./processing-status";

const { buttons, confirm, toast } = vi.hoisted(() => ({
  buttons: [] as ComponentProps<"button">[],
  confirm: vi.fn(),
  toast: vi.fn(),
}));
vi.mock("@/components/ardp/toast-provider", () => ({ useToast: () => ({ toast }) }));
vi.mock("@/hooks/use-confirm", () => ({ useConfirm: () => confirm }));
vi.mock("@/components/ui/button", () => ({
  Button: (props: ComponentProps<"button">) => {
    buttons.push(props);
    return createElement("button", props);
  },
}));
vi.mock("./job-summary", () => ({ JobSummary: () => null }));
vi.mock("./output-browser", () => ({ OutputBrowser: () => null }));
vi.mock("../../../_components/job-errors-dialog", () => ({ JobErrorsDialog: () => null }));

const API_HOST = "gateway.test";
const API_PORT = "8080";
const fetchMock = vi.fn();
let client: QueryClient;
const job: JobOverview = {
  job_id: 42,
  title: "단계 실행 작업",
  status: "RUNNING",
  file_count: 3,
  parameters: {},
  delivered_uri: null,
  package_artifact_uri: null,
  status_msg: null,
  supersedes_job_id: null,
  pipeline: [],
  priority: 0,
  holds: [],
};

function stage(status: JobState, id = "extract"): JobPipelineStage {
  return {
    id,
    status,
    percent: 0,
    held: false,
    standby: false,
    review: false,
    standby_kind: "pass",
    counts: {
      total: 3,
      registered: 0,
      requested: 0,
      aborted: 0,
      completed: status === "DONE" ? 3 : 0,
      running: status === "RUNNING" ? 1 : 0,
      failed: status === "FAILED" ? 3 : 0,
      standby: status === "STANDBY" ? 3 : 0,
    },
  };
}

function response(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

beforeEach(() => {
  buttons.length = 0;
  confirm.mockReset().mockResolvedValue(true);
  toast.mockReset();
  fetchMock.mockReset().mockImplementation(async () =>
    response({
      job_id: 42,
      stage_id: "extract",
      from: "extract",
      to: "extract",
      reopened: 3,
      opened: 0,
      moved: 3,
      skipped: 0,
      held: false,
      job_status: "RUNNING",
    }),
  );
  vi.stubGlobal("fetch", fetchMock);
  vi.stubEnv("NEXT_PUBLIC_API_HOST", API_HOST);
  vi.stubEnv("NEXT_PUBLIC_API_PORT", API_PORT);
  client = new QueryClient({
    defaultOptions: { queries: { staleTime: Infinity, retry: false, gcTime: Infinity } },
  });
});
afterEach(() => {
  client.clear();
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

function render(
  target: JobPipelineStage,
  jobChanges: Partial<JobOverview> = {},
  previous = stage("DONE", "ingest"),
  following: JobPipelineStage[] = [],
) {
  const currentJob = { ...job, ...jobChanges };
  const stages = [...(target.id === "ingest" ? [target] : [previous, target]), ...following];
  client.setQueryData(["jobs", "details", 42], { job_id: 42, stages });
  client.setQueryData(["job-overview", "42"], currentJob);
  return renderToStaticMarkup(
    createElement(
      QueryClientProvider,
      { client },
      createElement(JobProcessingStatus, { job: currentJob }),
    ),
  );
}

function button(label: string, stageLabel = "추출") {
  const found = buttons.find((item) => item["aria-label"] === `${stageLabel} ${label}`);
  expect(found).toBeDefined();
  return found!;
}
function click(target: ComponentProps<"button">) {
  expect(target.disabled).not.toBe(true);
  target.onClick!({} as Parameters<NonNullable<ComponentProps<"button">["onClick"]>>[0]);
}
const succeeded = () =>
  vi.waitFor(() =>
    expect(toast).toHaveBeenCalledWith(expect.objectContaining({ type: "success" })),
  );

describe("stage execution from job details", () => {
  it("starts a new Job from the collection stage", async () => {
    render(stage("DRAFT", "ingest"), { status: "DRAFT" });
    click(button("시작", "수집"));
    await succeeded();
    expect(fetchMock.mock.calls[0][0]).toBe(
      `http://${API_HOST}:${API_PORT}/api/v1/jobs/definitions/jobs/42/start`,
    );
    expect(confirm).not.toHaveBeenCalled();
  });

  it.each(["DRAFT", "FAILED"] as const)("starts/retries only %s stage items", async (status) => {
    render(stage(status));
    click(button(status === "DRAFT" ? "시작" : "재시작"));
    await succeeded();
    expect(fetchMock).toHaveBeenCalledOnce();
    expect(fetchMock.mock.calls[0][0]).toBe(
      `http://${API_HOST}:${API_PORT}/api/v1/jobs/definitions/jobs/42/steps/extract/retry`,
    );
    expect(fetchMock.mock.calls[0][1].method).toBe("POST");
    expect(confirm).not.toHaveBeenCalled();
    expect(client.getQueryState(["jobs", "details", 42])?.isInvalidated).toBe(true);
    expect(client.getQueryState(["job-overview", "42"])?.isInvalidated).toBe(true);
  });

  it("holds only the running stage", async () => {
    render(stage("RUNNING"));
    click(button("중지"));
    await succeeded();
    expect(fetchMock.mock.calls[0][0]).toBe(
      `http://${API_HOST}:${API_PORT}/api/v1/jobs/definitions/jobs/42/holds`,
    );
    expect(JSON.parse(new TextDecoder().decode(fetchMock.mock.calls[0][1].body))).toEqual({
      stage_id: "extract",
    });
  });

  it("resumes only the held stage", async () => {
    render(
      { ...stage("RUNNING"), held: true },
      {
        holds: [{ stage_id: "extract", held_at: null, held_by: null, reason: null }],
      },
    );
    click(button("재개"));
    await succeeded();
    expect(fetchMock.mock.calls[0][0]).toBe(
      `http://${API_HOST}:${API_PORT}/api/v1/jobs/definitions/jobs/42/holds/extract`,
    );
    expect(fetchMock.mock.calls[0][1].method).toBe("DELETE");
  });

  it("recomputes only the completed stage after confirming its scope", async () => {
    render(stage("DONE"), { status: "DONE" });
    click(button("재시작"));
    await succeeded();
    expect(fetchMock).toHaveBeenCalledOnce();
    expect(fetchMock.mock.calls[0][0]).toBe(
      `http://${API_HOST}:${API_PORT}/api/v1/jobs/definitions/jobs/42/steps/rerun-range`,
    );
    expect(JSON.parse(new TextDecoder().decode(fetchMock.mock.calls[0][1].body))).toEqual({
      from: "extract",
      to: "extract",
    });
    expect(confirm).toHaveBeenCalledWith(expect.objectContaining({ title: "추출 재시작" }));
  });

  it("continues without reviewing candidates or opening confirmation", async () => {
    const html = render(stage("STANDBY"), { status: "STANDBY" });
    expect(html).not.toContain("검토하기");
    click(button("계속 진행"));
    await succeeded();
    expect(fetchMock).toHaveBeenCalledOnce();
    expect(fetchMock.mock.calls[0][0]).toBe(
      `http://${API_HOST}:${API_PORT}/api/v1/jobs/definitions/jobs/42/steps/extract/approve`,
    );
    expect(confirm).not.toHaveBeenCalled();
  });

  it("restarts a completed stage while the Job is running", async () => {
    render(stage("DONE"));
    click(button("재시작"));
    await succeeded();
    expect(fetchMock).toHaveBeenCalledOnce();
    expect(fetchMock.mock.calls[0][0]).toBe(
      `http://${API_HOST}:${API_PORT}/api/v1/jobs/definitions/jobs/42/steps/rerun-range`,
    );
    expect(JSON.parse(new TextDecoder().decode(fetchMock.mock.calls[0][1].body))).toEqual({
      from: "extract",
      to: "extract",
    });
  });

  it("does not restart a completed stage while a following stage is processing", () => {
    render(stage("DONE"), {}, stage("DONE", "ingest"), [stage("RUNNING", "semantic")]);
    const target = button("재시작");
    expect(target.disabled).toBe(true);
    expect(target.title).toContain("후속 단계의 처리");
    target.onClick!({} as Parameters<NonNullable<ComponentProps<"button">["onClick"]>>[0]);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("restarts a completed stage while the Job waits for review", async () => {
    render(stage("DONE"), { status: "STANDBY" });
    click(button("재시작"));
    await succeeded();
    expect(fetchMock.mock.calls[0][0]).toBe(
      `http://${API_HOST}:${API_PORT}/api/v1/jobs/definitions/jobs/42/steps/rerun-range`,
    );
    expect(confirm).toHaveBeenCalledWith(expect.objectContaining({ title: "추출 재시작" }));
  });

  it("does not start a stage before its input exists", () => {
    render(stage("DRAFT"), {}, stage("RUNNING", "ingest"));
    expect(button("시작").disabled).toBe(true);
    expect(button("시작").title).toContain("앞 단계의 성공 결과");
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("does not implicitly release a whole-Job hold", () => {
    render(
      { ...stage("RUNNING"), held: true },
      { holds: [{ stage_id: null, held_at: null, held_by: null, reason: null }] },
    );
    expect(button("재개").disabled).toBe(true);
    expect(button("재개").title).toContain("Job 전체 보류");
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("cancels recomputation without sending a request", async () => {
    confirm.mockResolvedValue(false);
    render(stage("DONE"), { status: "DONE" });
    click(button("재시작"));
    await Promise.resolve();
    expect(confirm).toHaveBeenCalledOnce();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("blocks repeated restart clicks while confirmation is pending", async () => {
    let resolve!: (approved: boolean) => void;
    confirm.mockReturnValue(
      new Promise<boolean>((settle) => {
        resolve = settle;
      }),
    );
    render(stage("DONE"), { status: "DONE" });
    click(button("재시작"));
    click(button("재시작"));
    expect(confirm).toHaveBeenCalledOnce();
    resolve(true);
    await succeeded();
    expect(fetchMock).toHaveBeenCalledOnce();
  });

  it("blocks repeated requests and permits retry after failure", async () => {
    fetchMock.mockResolvedValueOnce(response({ detail: "unavailable" }, 503));
    render(stage("FAILED"));
    click(button("재시작"));
    click(button("재시작"));
    await vi.waitFor(() =>
      expect(toast).toHaveBeenCalledWith(expect.objectContaining({ type: "error" })),
    );
    expect(fetchMock).toHaveBeenCalledOnce();
    click(button("재시작"));
    await succeeded();
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("does not claim to start work when the retry opened no items", async () => {
    fetchMock.mockResolvedValueOnce(
      response({ job_id: 42, stage_id: "extract", reopened: 0, opened: 0, skipped: 3 }),
    );
    render(stage("DRAFT"));
    click(button("시작"));
    await vi.waitFor(() =>
      expect(toast).toHaveBeenCalledWith(expect.objectContaining({ type: "info" })),
    );
    expect(toast).not.toHaveBeenCalledWith(expect.objectContaining({ type: "success" }));
  });
});
