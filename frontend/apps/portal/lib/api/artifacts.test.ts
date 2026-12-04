import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  getRunArtifactResponse,
  getRunArtifactUrl,
  getRunFileResponse,
  getRunFileUrl,
  getStorageDownloadUrl,
  getStorageTextPreview,
  type RunArtifactUrl,
} from "./artifacts";
import { fetchPresignedFile } from "./client";

// GET은 제네릭 함수이므로 mock 응답에는 이 테스트에서 사용하는 성공/실패 타입을 명시한다.
const { getUrl } = vi.hoisted(() => ({
  getUrl: vi.fn<
    (...args: unknown[]) => Promise<{
      data?: RunArtifactUrl;
      error?: { ok: false; error: string };
      response: Response;
    }>
  >(),
}));

vi.mock("./client", () => ({
  artifactApiClient: { GET: getUrl },
  fetchPresignedFile: vi.fn(),
  detailOf: (error: { error?: string } | undefined) => error?.error ?? "응답 본문 없음",
}));
const getFile = vi.mocked(fetchPresignedFile);
beforeEach(() => {
  vi.resetAllMocks();
  getUrl.mockResolvedValue({
    data: { url: "signed-file", expires_in: 300 },
    response: new Response(),
  });
});
describe("API artifact downloads", () => {
  it("reads original text through a freshly issued storage URL, renewing expired signatures", async () => {
    getFile
      .mockResolvedValueOnce(new Response("RequestExpired", { status: 403 }))
      .mockResolvedValueOnce(new Response("# 원본\n"));
    const uri = "s3://bucket/job/7/3/run-1/original.md";
    const controller = new AbortController();
    expect((await getStorageTextPreview(uri, controller.signal)).text).toBe("# 원본\n");
    expect(getUrl).toHaveBeenCalledTimes(2);
    expect(getUrl).toHaveBeenLastCalledWith(
      "/api/v1/jobs/definitions/jobs/{job_id}/runs/{run_id}/download",
      {
        params: { path: { job_id: 7, run_id: "run-1" }, query: { filename: "original.md" } },
        signal: controller.signal,
      },
    );
    expect(getFile).toHaveBeenLastCalledWith("signed-file", controller.signal);
  });

  it("does not display failed original downloads as document text", async () => {
    getFile.mockResolvedValue(new Response("AccessDenied", { status: 403 }));
    await expect(
      getStorageTextPreview("s3://bucket/job/7/3/run-1/input.txt"),
    ).rejects.toMatchObject({
      status: 403,
    });
    expect(getUrl).toHaveBeenCalledTimes(1);
  });
  it("resolves a run artifact URI to the run download API", async () => {
    await getStorageDownloadUrl("s3://bucket/job/7/6/run-1/docs/# 가이드.md");
    expect(getUrl).toHaveBeenCalledWith(
      expect.any(String),
      expect.objectContaining({
        params: {
          path: { job_id: 7, run_id: "run-1" },
          query: { filename: "docs/# 가이드.md" },
        },
      }),
    );
  });
  it("rejects a URI outside a run folder", async () => {
    await expect(getStorageDownloadUrl("s3://bucket/common/a.pdf")).rejects.toMatchObject({
      status: 400,
    });
    expect(getUrl).not.toHaveBeenCalled();
  });
  it("loads MD through the download API from the run folder", async () => {
    getFile.mockResolvedValue(new Response("markdown"));
    const controller = new AbortController();
    expect(
      await (await getRunArtifactResponse(7, "run-1", "extracted.md", controller.signal)).text(),
    ).toBe("markdown");
    expect(getUrl).toHaveBeenCalledWith(
      "/api/v1/jobs/definitions/jobs/{job_id}/runs/{run_id}/download",
      {
        params: {
          path: { job_id: 7, run_id: "run-1" },
          query: { filename: "extracted.md" },
        },
        signal: controller.signal,
      },
    );
    expect(getFile).toHaveBeenCalledWith("signed-file", controller.signal);
  });
  it("requests image paths relative to the run without adding the extraction prefix twice", async () => {
    await getRunFileUrl(7, "run-1", "data/extract/images/한글 파일.png");
    expect(getUrl).toHaveBeenCalledWith(
      expect.any(String),
      expect.objectContaining({
        params: {
          path: { job_id: 7, run_id: "run-1" },
          query: { filename: "data/extract/images/한글 파일.png" },
        },
      }),
    );
  });
  it("distinguishes missing files from unknown jobs and runs", async () => {
    getUrl.mockResolvedValueOnce({
      error: { ok: false, error: "그 run 에 없는 파일: a.png" },
      response: new Response(null, { status: 404 }),
    });
    await expect(getRunFileUrl(7, "run-1", "a.png")).rejects.toMatchObject({
      missing: true,
      status: 404,
    });
    getUrl.mockResolvedValueOnce({
      error: { ok: false, error: "그 job 에 없는 run" },
      response: new Response(null, { status: 404 }),
    });
    await expect(getRunFileUrl(7, "run-1", "a.png")).rejects.toMatchObject({
      missing: false,
      status: 404,
    });
  });
  it("reads run files without the extraction prefix", async () => {
    getFile.mockResolvedValue(new Response("pdf"));
    expect(await (await getRunFileResponse(7, "run-1", "manual.pdf")).text()).toBe("pdf");
    expect(getUrl).toHaveBeenCalledWith(
      expect.any(String),
      expect.objectContaining({
        params: { path: { job_id: 7, run_id: "run-1" }, query: { filename: "manual.pdf" } },
      }),
    );
  });
  it("renews an expired signature once", async () => {
    getFile
      .mockResolvedValueOnce(new Response("ExpiredToken", { status: 403 }))
      .mockResolvedValueOnce(new Response("blocks"));
    expect(await (await getRunArtifactResponse(7, "run-1", "blocks.jsonl")).text()).toBe("blocks");
    expect(getUrl).toHaveBeenCalledTimes(2);
  });
  it("does not retry arbitrary forbidden responses", async () => {
    getFile.mockResolvedValue(new Response("AccessDenied", { status: 403 }));
    await expect(getRunArtifactResponse(7, "run-1", "blocks.jsonl")).rejects.toMatchObject({
      status: 403,
    });
    expect(getUrl).toHaveBeenCalledTimes(1);
  });
  it("rejects invalid paths, identifiers and cancellation before requesting", async () => {
    await expect(getRunArtifactUrl(7, "run-1", "../a.json")).rejects.toThrow();
    await expect(getRunFileUrl(7, "run-1", "../a.png")).rejects.toThrow();
    await expect(getRunArtifactUrl(0, "run-1", "blocks.jsonl")).rejects.toThrow();
    await expect(getRunArtifactUrl(7, " ", "blocks.jsonl")).rejects.toThrow();
    const controller = new AbortController();
    controller.abort();
    await expect(
      getRunArtifactUrl(7, "run-1", "blocks.jsonl", controller.signal),
    ).rejects.toThrow();
    expect(getUrl).not.toHaveBeenCalled();
  });
});
