import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  apiClient,
  artifactApiClient,
  detailOf,
  fetchPresignedFile,
  jobStorageStepUrl,
} from "./client";

const fetchMock = vi.fn<typeof fetch>();

beforeEach(() => {
  vi.stubEnv("NEXT_PUBLIC_API_HOST", "api.test");
  vi.stubEnv("NEXT_PUBLIC_API_PORT", "3061");
  vi.stubGlobal("fetch", fetchMock);
  fetchMock.mockReset();
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("artifact client transport", () => {
  it("builds the storage browser path for each Job step", () => {
    for (const directory of [3, 4, 5, 7] as const) {
      const url = new URL(jobStorageStepUrl(166, directory, "run-abc"));
      expect(url.host).toBe("10.240.1.10:8888");
      expect(url.pathname).toBe(`/buckets/ardp/job/166/${directory}/run-abc/`);
    }
    expect(() => jobStorageStepUrl(0, 3, "run-abc")).toThrow("올바르지 않은 Job 번호");
    expect(() => jobStorageStepUrl(166, 3, " ")).toThrow("실행 식별자가 없습니다");
  });

  it("routes the download request through the API host with job, run and encoded filename", async () => {
    fetchMock.mockResolvedValue(Response.json({ url: "signed-file", expires_in: 300 }));
    const { data } = await artifactApiClient.GET(
      "/api/v1/jobs/definitions/jobs/{job_id}/runs/{run_id}/download",
      {
        params: {
          path: { job_id: 7, run_id: "run-1" },
          query: { filename: "assets/한글 파일.png" },
        },
      },
    );
    const url = new URL(fetchMock.mock.calls[0][0] as string);
    expect(url.host).toBe("api.test:3061");
    expect(url.pathname).toBe("/api/v1/jobs/definitions/jobs/7/runs/run-1/download");
    expect(url.searchParams.get("filename")).toBe("assets/한글 파일.png");
    expect(data).toEqual({ url: "signed-file", expires_in: 300 });
  });

  it("forwards cancellation through the common API client", async () => {
    fetchMock.mockImplementation(
      (_url, options) =>
        new Promise((_resolve, reject) => {
          const signal = options?.signal;
          if (signal?.aborted) {
            reject(signal.reason);
            return;
          }
          signal?.addEventListener("abort", () => reject(signal.reason), { once: true });
        }),
    );
    const controller = new AbortController();
    const result = apiClient.GET("/api/v1/jobs/definitions/jobs/{job_id}/runs/{run_id}/download", {
      params: { path: { job_id: 7, run_id: "run-1" }, query: { filename: "blocks.jsonl" } },
      signal: controller.signal,
    });
    controller.abort();
    await expect(result).rejects.toMatchObject({ name: "AbortError" });
    expect(fetchMock.mock.calls[0][1]?.signal?.aborted).toBe(true);
  });

  it("fetches signed addresses unchanged without API headers or credentials", async () => {
    fetchMock.mockResolvedValue(new Response("file"));
    const controller = new AbortController();
    await fetchPresignedFile("signed-file?signature=fixture", controller.signal);
    expect(fetchMock).toHaveBeenCalledWith("signed-file?signature=fixture", {
      signal: controller.signal,
      credentials: "omit",
      cache: "no-store",
    });
  });

  it("reads orchestrator error messages for missing-file classification", () => {
    expect(detailOf({ ok: false, error: "그 run 에 없는 파일: extracted.md" })).toBe(
      "그 run 에 없는 파일: extracted.md",
    );
  });
});
