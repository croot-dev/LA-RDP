import type { components } from "@ardp/api-client";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type * as ApiClientModule from "@/lib/api/client";

import {
  approveJobStage,
  continueJob,
  holdJob,
  releaseJob,
  createJob,
  getJobConnections,
  getJobDetails,
  getJobErrors,
  getJobOverview,
  getJobOutputs,
  getStageOutputs,
  listJobs,
  rerunJob,
  rerunJobStage,
  retryJobStage,
  startJob,
  toJobListQuery,
  toJobErrorsQuery,
} from "./jobs";

const { get, post, remove } = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), remove: vi.fn() }));
// `detailOf` 는 실제 구현을 쓴다. 오류 문구를 검증하는 테스트가 그 결과를 본다.
vi.mock("@/lib/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof ApiClientModule>()),
  apiClient: { GET: get, POST: post, DELETE: remove },
}));
beforeEach(() => {
  get.mockReset();
  post.mockReset();
  remove.mockReset();
});

describe("Job holds and stage approval", () => {
  it("holds only the requested stage", async () => {
    post.mockResolvedValue({ response: { ok: true } });
    await holdJob(42, "extract");
    expect(post).toHaveBeenCalledWith("/api/v1/jobs/definitions/jobs/{job_id}/holds", {
      params: { path: { job_id: 42 } },
      body: { stage_id: "extract" },
    });
  });
  it("holds the entire Job explicitly", async () => {
    post.mockResolvedValue({ response: { ok: true } });
    await holdJob(42);
    expect(post).toHaveBeenCalledWith("/api/v1/jobs/definitions/jobs/{job_id}/holds", {
      params: { path: { job_id: 42 } },
      body: { stage_id: null },
    });
  });

  it.each(["all", "extract", "package"])(
    "releases only the requested %s scope",
    async (stageId) => {
      remove.mockResolvedValue({ response: { ok: true } });
      await releaseJob(42, stageId);
      expect(remove).toHaveBeenCalledOnce();
      expect(remove).toHaveBeenCalledWith(
        "/api/v1/jobs/definitions/jobs/{job_id}/holds/{stage_id}",
        {
          params: { path: { job_id: 42, stage_id: stageId } },
        },
      );
      expect(post).not.toHaveBeenCalled();
    },
  );

  it("approves the selected stage without starting or releasing the Job", async () => {
    const result = { job_id: 42, stage_id: "relation", job_status: "RUNNING", moved: 12 };
    post.mockResolvedValue({ data: result });
    await expect(approveJobStage(42, "relation")).resolves.toEqual(result);
    expect(post).toHaveBeenCalledOnce();
    expect(post).toHaveBeenCalledWith(
      "/api/v1/jobs/definitions/jobs/{job_id}/steps/{stage_id}/approve",
      {
        params: { path: { job_id: 42, stage_id: "relation" } },
      },
    );
    expect(remove).not.toHaveBeenCalled();
  });

  it("refuses an approval response for a different stage", async () => {
    post.mockResolvedValue({ data: { job_id: 42, stage_id: "package", moved: 1 } });
    await expect(approveJobStage(42, "relation")).rejects.toThrow("승인 응답이 다릅니다");
  });

  it("does not send requests without an explicit target", async () => {
    await expect(releaseJob(42, "")).rejects.toThrow("범위");
    await expect(approveJobStage(42, "all")).rejects.toThrow("단계");
    expect(remove).not.toHaveBeenCalled();
    expect(post).not.toHaveBeenCalled();
  });
});

describe("stage execution APIs", () => {
  it("retries failed or missing items in exactly one stage", async () => {
    const result = {
      job_id: 42,
      stage_id: "extract",
      reopened: 2,
      opened: 1,
      skipped: 3,
      held: false,
    };
    post.mockResolvedValue({ data: result });
    await expect(retryJobStage(42, "extract")).resolves.toEqual(result);
    expect(post).toHaveBeenCalledOnce();
    expect(post).toHaveBeenCalledWith(
      "/api/v1/jobs/definitions/jobs/{job_id}/steps/{stage_id}/retry",
      {
        params: { path: { job_id: 42, stage_id: "extract" } },
      },
    );
  });

  it("recomputes only the selected completed stage in the same Job", async () => {
    const result = { job_id: 42, from: "extract", to: "extract", reopened: 3 };
    post.mockResolvedValue({ data: result });
    await expect(rerunJobStage(42, "extract")).resolves.toEqual(result);
    expect(post).toHaveBeenCalledOnce();
    expect(post).toHaveBeenCalledWith("/api/v1/jobs/definitions/jobs/{job_id}/steps/rerun-range", {
      params: { path: { job_id: 42 } },
      body: { from: "extract", to: "extract" },
    });
  });

  it.each([retryJobStage, rerunJobStage, holdJob])(
    "rejects invalid stage targets before requesting",
    async (execute) => {
      for (const stageId of ["", " ", "all"])
        await expect(execute(42, stageId)).rejects.toThrow("단계");
      expect(post).not.toHaveBeenCalled();
    },
  );

  it("rejects responses for a different stage or wider execution range", async () => {
    post.mockResolvedValue({ data: { job_id: 42, stage_id: "package", reopened: 1 } });
    await expect(retryJobStage(42, "extract")).rejects.toThrow("실행 응답이 다릅니다");
    post.mockResolvedValue({ data: { job_id: 42, from: "extract", to: "package", reopened: 1 } });
    await expect(rerunJobStage(42, "extract")).rejects.toThrow("재시작 응답이 다릅니다");
  });

  it.each([retryJobStage, rerunJobStage])("surfaces server execution failures", async (execute) => {
    post.mockResolvedValue({ error: { detail: "unavailable" } });
    await expect(execute(42, "extract")).rejects.toThrow("unavailable");
  });
});

describe("continueJob", () => {
  it("continues only the requested stage without looking up review targets", async () => {
    post.mockResolvedValue({ data: { job_id: 42, stage_id: "extract", moved: 3 } });
    await expect(continueJob(42, "extract")).resolves.toBe(3);
    expect(get).not.toHaveBeenCalled();
    expect(post).toHaveBeenCalledOnce();
    expect(post).toHaveBeenCalledWith(
      "/api/v1/jobs/definitions/jobs/{job_id}/steps/{stage_id}/approve",
      { params: { path: { job_id: 42, stage_id: "extract" } } },
    );
    expect(remove).not.toHaveBeenCalled();
  });

  it("continues current waiting stages and ignores standby configuration alone", async () => {
    get.mockResolvedValue({
      data: {
        job_id: 42,
        stages: [
          { id: "extract", standby: false, counts: { standby: 2 } },
          { id: "relation", standby: false, counts: { standby: 1 } },
          { id: "package", standby: true, counts: { standby: 0 } },
        ],
      },
    });
    post
      .mockResolvedValueOnce({ data: { job_id: 42, stage_id: "extract", moved: 2 } })
      .mockResolvedValueOnce({ data: { job_id: 42, stage_id: "relation", moved: 1 } });
    await expect(continueJob(42)).resolves.toBe(3);
    expect(get).toHaveBeenCalledOnce();
    expect(post.mock.calls.map((call) => call[1].params.path.stage_id)).toEqual([
      "extract",
      "relation",
    ]);
    expect(remove).not.toHaveBeenCalled();
  });

  it("does not execute anything when there are no waiting runs", async () => {
    get.mockResolvedValue({ data: { job_id: 42, stages: [] } });
    await expect(continueJob(42)).rejects.toThrow("계속 진행할 대기 항목이 없습니다");
    expect(post).not.toHaveBeenCalled();
  });

  it("does not execute anything if the current stages cannot be read", async () => {
    get.mockResolvedValue({ error: { detail: "unavailable" } });
    await expect(continueJob(42)).rejects.toThrow("unavailable");
    expect(post).not.toHaveBeenCalled();
  });

  it("reports partial progress and stops after a failed stage", async () => {
    get.mockResolvedValue({
      data: {
        job_id: 42,
        stages: ["extract", "relation", "package"].map((id) => ({ id, counts: { standby: 1 } })),
      },
    });
    post
      .mockResolvedValueOnce({ data: { job_id: 42, stage_id: "extract", moved: 1 } })
      .mockResolvedValueOnce({ error: { detail: "unavailable" } });
    await expect(continueJob(42)).rejects.toThrow("1건은 진행되었으나 나머지 요청에 실패했습니다");
    expect(post).toHaveBeenCalledTimes(2);
  });
});

describe("createJob", () => {
  const payload = { job_name: "분석", scan_ids: [1] } as Parameters<typeof createJob>[0];

  it("returns the created job id", async () => {
    post.mockResolvedValue({ data: { job_id: 42 } });
    await expect(createJob(payload)).resolves.toBe(42);
  });

  it("refuses a response without a usable job id", async () => {
    // 그 값이 없으면 호출부가 시작도 조회도 하지 못한다. 조용히 넘기면 늦게 드러난다.
    for (const data of [{}, { job_id: 0 }, { job_id: -1 }, { job_id: "42" }, { job_id: 1.5 }]) {
      post.mockResolvedValue({ data });
      await expect(createJob(payload)).rejects.toThrow("Job 번호");
    }
  });

  it("surfaces creation failures", async () => {
    post.mockResolvedValue({ error: { detail: "생성 불가" } });
    await expect(createJob(payload)).rejects.toThrow("생성 불가");
  });
});

describe("startJob", () => {
  it("posts the created job id to the gateway start endpoint", async () => {
    post.mockResolvedValue({ response: { ok: true } });
    await startJob(42);
    expect(post).toHaveBeenCalledWith("/api/v1/jobs/definitions/jobs/{job_id}/start", {
      params: { path: { job_id: 42 } },
    });
    expect(post).toHaveBeenCalledTimes(1);
  });
  it("surfaces start failures", async () => {
    post.mockResolvedValue({ error: { error: "시작 불가" }, response: { ok: false } });
    await expect(startJob(42)).rejects.toThrow("시작 불가");
  });
  it("rejects an invalid id without sending a request", async () => {
    await expect(startJob(0)).rejects.toThrow("Job 번호");
    expect(post).not.toHaveBeenCalled();
  });
});

describe("rerunJob", () => {
  it("creates and starts a new Job through the rerun endpoint", async () => {
    post.mockResolvedValue({ data: { job_id: 43, supersedes_job_id: 42, status: "RUNNING" } });
    await expect(rerunJob(42)).resolves.toBe(43);
    expect(post).toHaveBeenCalledWith("/api/v1/jobs/definitions/jobs/{job_id}/rerun", {
      params: { path: { job_id: 42 } },
      body: {},
    });
  });

  it("reports a rerun failure", async () => {
    post.mockResolvedValue({ error: { detail: "끝난 Job만 재실행할 수 있습니다." } });
    await expect(rerunJob(42)).rejects.toThrow("끝난 Job만 재실행할 수 있습니다.");
  });
});

describe("toJobListQuery", () => {
  it("sends pagination as numbers for the generated API contract", () => {
    expect(toJobListQuery({ q: "invoice", state: "running", page: 2, size: 25 })).toEqual({
      q: "invoice",
      state: "running",
      page: 2,
      size: 25,
    });
  });

  it("fills in the defaults of an empty filter", () => {
    expect(toJobListQuery({})).toEqual({ q: "", state: "", page: 1, size: 10 });
  });
});

const serverPage: components["schemas"]["Orchestrator_JobPageOut"] = {
  total: 1,
  page: 1,
  size: 10,
  total_pages: 1,
  counts: { total: 5, draft: 1, running: 1, standby: 0, done: 2, failed: 1 },
  items: [
    {
      job_id: 42,
      title: "실제 Job",
      status: "RUNNING",
      created_at: null,
      file_count: 150,
      held: false,
      priority: 0,
      progress: { percent: 16, at: null },
      stages: [{ id: "extract", status: "RUNNING", failed: 3 }],
    },
  ],
};
const serverDetails: components["schemas"]["Orchestrator_JobDetailsOut"] = {
  job_id: 42,
  stages: [
    {
      id: "extract",
      status: "FAILED",
      percent: 16,
      held: false,
      standby: false,
      review: false,
      standby_kind: "pass",
      counts: {
        total: 150,
        registered: 8,
        requested: 2,
        running: 3,
        standby: 0,
        completed: 20,
        failed: 3,
        aborted: 1,
      },
    },
  ],
};

describe("Orchestrator contracts", () => {
  it("returns the unchanged list response and sends multi-state query parameters", async () => {
    get.mockResolvedValue({ data: serverPage });
    const page = await listJobs({ state: "RUNNING,FAILED", page: 2, size: 20 });
    expect(get).toHaveBeenCalledWith("/api/v1/jobs/definitions/jobs", {
      params: { query: { q: "", state: "RUNNING,FAILED", page: 2, size: 20 } },
    });
    expect(page).toBe(serverPage);
    expect(page.items[0].job_id).toBe(42);
    expect(page.items[0].status).toBe("RUNNING");
    expect(page.counts.total).toBe(5);
  });

  it("returns detail counts and status without a legacy adapter", async () => {
    get.mockResolvedValue({ data: serverDetails });
    expect(await getJobDetails(42)).toBe(serverDetails);
    expect(get).toHaveBeenCalledWith("/api/v1/jobs/definitions/jobs/{job_id}/details", {
      params: { path: { job_id: 42 } },
    });
  });

  it("rejects details belonging to a different job", async () => {
    get.mockResolvedValue({ data: serverDetails });
    await expect(getJobDetails(43)).rejects.toThrow("요청한 Job");
  });

  it("surfaces failures and missing responses", async () => {
    get.mockResolvedValue({ error: { detail: "조회 실패" } });
    await expect(listJobs({})).rejects.toThrow("조회 실패");
    await expect(getJobDetails(42)).rejects.toThrow("조회 실패");
    get.mockResolvedValue({});
    await expect(listJobs({})).rejects.toThrow("조회 실패");
    await expect(getJobDetails(42)).rejects.toThrow("조회 실패");
  });

  it.each([0, -1, 1.5, NaN, Infinity])("rejects invalid id %s before requesting", async (id) => {
    await expect(getJobDetails(id)).rejects.toThrow("Job 번호");
    expect(get).not.toHaveBeenCalled();
  });
});

describe("Job detail API integration", () => {
  it("loads overview and uncontracted destination fields from the real gateway", async () => {
    const response = {
      job_id: 81,
      title: "실제 Job",
      status: "RUNNING",
      destination: { connection_type: "ftp", config: { host: "files.internal", port: 21 } },
    };
    get.mockResolvedValue({ data: response });
    await expect(getJobOverview("81")).resolves.toEqual(response);
    expect(get).toHaveBeenCalledWith("/api/v1/jobs/definitions/jobs/{job_id}", {
      params: { path: { job_id: 81 } },
    });
  });
  it.each(["bad", "0", "-1", "1.5"])("rejects invalid Job ID %s without a request", async (id) => {
    await expect(getJobOverview(id)).rejects.toThrow("Job 번호");
    expect(get).not.toHaveBeenCalled();
  });
  it("rejects an overview from a different Job", async () => {
    get.mockResolvedValue({ data: { job_id: 82 } });
    await expect(getJobOverview("81")).rejects.toThrow("개요 응답이 다릅니다");
  });
  it("surfaces backend errors instead of using sample data", async () => {
    get.mockResolvedValue({ error: { detail: "Job not found" } });
    await expect(getJobOverview("81")).rejects.toThrow("Job not found");
  });
  it("rejects an empty overview", async () => {
    get.mockResolvedValue({});
    await expect(getJobOverview("81")).rejects.toThrow("개요 조회 실패");
  });
  it("loads step counts and source rows through their individual endpoints", async () => {
    const details = { job_id: 81, stages: [] };
    const connections = { job_id: 81, items: [] };
    get.mockResolvedValueOnce({ data: details }).mockResolvedValueOnce({ data: connections });
    await expect(getJobDetails(81)).resolves.toEqual(details);
    await expect(getJobConnections(81)).resolves.toEqual(connections);
    expect(get).toHaveBeenNthCalledWith(1, "/api/v1/jobs/definitions/jobs/{job_id}/details", {
      params: { path: { job_id: 81 } },
    });
    expect(get).toHaveBeenNthCalledWith(2, "/api/v1/jobs/definitions/jobs/{job_id}/connections", {
      params: { path: { job_id: 81 } },
    });
  });
  it("sends output filters and page size to the server and keeps the server total", async () => {
    const result = {
      items: [{ run_id: "run-1", name: "매뉴얼.pdf", status: "FAILED", output_uri: null }],
      total: 67,
      page: 2,
      size: 10,
    };
    const query = { q: "매뉴얼", status: "FAILED", page: 2, size: 10 };
    get.mockResolvedValue({ data: result });
    await expect(getStageOutputs(81, "extract", query)).resolves.toEqual(result);
    expect(get).toHaveBeenCalledWith(
      "/api/v1/jobs/definitions/jobs/{job_id}/steps/{stage_id}/outputs",
      { params: { path: { job_id: 81, stage_id: "extract" }, query } },
    );
  });
  it("loads file stages from the Job outputs endpoint", async () => {
    const result = {
      job_id: 81,
      items: [
        {
          run_id: "run-1",
          input_name: "manual.pdf",
          connection_nm: "Source",
          stages: [
            {
              id: "ingest",
              run_id: "run-1",
              status: "COMPLETED",
              started_at: "2026-10-02T00:00:00Z",
              finished_at: "2026-10-02T00:00:05Z",
              elapsed_seconds: 5,
            },
            {
              id: "extract",
              run_id: null,
              status: null,
              started_at: null,
              finished_at: null,
              elapsed_seconds: null,
            },
          ],
        },
      ],
      total: 67,
      page: 2,
      size: 10,
      total_pages: 7,
    };
    const query = { q: "manual", page: 2, size: 10 };
    get.mockResolvedValue({ data: result });
    await expect(getJobOutputs(81, query)).resolves.toEqual(result);
    expect(get).toHaveBeenCalledWith("/api/v1/jobs/definitions/jobs/{job_id}/outputs", {
      params: { path: { job_id: 81 }, query },
    });
  });
  it("rejects Job outputs for a different Job", async () => {
    get.mockResolvedValue({ data: { job_id: 82, items: [] } });
    await expect(getJobOutputs(81, { page: 1, size: 10 })).rejects.toThrow("요청한 Job");
  });
});

describe("current job errors", () => {
  const response = {
    items: [
      {
        run_id: "failed-1",
        stage_id: "extract",
        file_name: "manual.pdf",
        error_msg: "OCR 실패",
        retry_count: 0,
        completed_at: null,
      },
      {
        run_id: "failed-2",
        stage_id: "package",
        file_name: "",
        error_msg: "봉인 실패",
        retry_count: 2,
        completed_at: "2026-10-08T00:00:00Z",
      },
    ],
    total: 2,
    page: 2,
    size: 10,
    total_pages: 3,
  };

  it("preserves failure run counts and missing n-file names while forwarding filters and cancellation", async () => {
    get.mockResolvedValue({ data: response });
    const controller = new AbortController();
    expect(
      await getJobErrors(
        42,
        { stage_id: "extract,ingest", file_name: "manual", page: 2, size: 10 },
        controller.signal,
      ),
    ).toBe(response);
    expect(get).toHaveBeenCalledWith("/api/v1/jobs/definitions/jobs/{job_id}/errors", {
      params: {
        path: { job_id: 42 },
        query: { stage_id: "extract,ingest", file_name: "manual", run_id: "", page: 2, size: 10 },
      },
      signal: controller.signal,
    });
  });

  it("normalizes equivalent filters without discarding unknown stage identifiers", () => {
    expect(
      toJobErrorsQuery({
        stage_id: "ingest, extract,ingest",
        file_name: " manual ",
        page: 0,
        size: 500,
      }),
    ).toEqual({ stage_id: "extract,ingest", file_name: "manual", run_id: "", page: 1, size: 100 });
    expect(toJobErrorsQuery({})).toEqual({
      stage_id: "",
      file_name: "",
      run_id: "",
      page: 1,
      size: 10,
    });
    expect(toJobErrorsQuery({ run_id: " target " }).run_id).toBe("target");
    expect(toJobErrorsQuery({ stage_id: "new-stage" }).stage_id).toBe("new-stage");
  });

  it("reports endpoint failures rather than displaying an empty errors table", async () => {
    get.mockResolvedValue({ error: { ok: false, error: "존재하지 않는 job 입니다" } });
    await expect(getJobErrors(42, {})).rejects.toThrow("존재하지 않는 job");
    get.mockResolvedValue({});
    await expect(getJobErrors(42, {})).rejects.toThrow("오류 내역 조회 실패");
  });

  it("rejects an invalid Job before fetching errors", async () => {
    await expect(getJobErrors(0, {})).rejects.toThrow("Job 번호");
    expect(get).not.toHaveBeenCalled();
  });
});
