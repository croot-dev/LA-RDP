import type { components } from "@ardp/api-client";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { getJobDetails, listJobs, toJobListQuery } from "./jobs";

const { get } = vi.hoisted(() => ({ get: vi.fn() }));
vi.mock("@/lib/api/client", () => ({ apiClient: { GET: get } }));
beforeEach(() => get.mockReset());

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
  counts: { total: 5, draft: 1, running: 1, done: 2, failed: 1 },
  items: [
    {
      job_id: 42,
      title: "실제 Job",
      status: "RUNNING",
      created_at: null,
      file_count: 150,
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
      counts: {
        total: 150,
        registered: 8,
        requested: 2,
        running: 3,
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
    await expect(listJobs({})).rejects.toThrow("no data");
    await expect(getJobDetails(42)).rejects.toThrow("비어");
  });

  it.each([0, -1, 1.5, NaN, Infinity])("rejects invalid id %s before requesting", async (id) => {
    await expect(getJobDetails(id)).rejects.toThrow("Job 번호");
    expect(get).not.toHaveBeenCalled();
  });
});
